"""AsusRouter integration."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import partial
import logging
from typing import TYPE_CHECKING, Any

from asusrouter import AsusRouterError
from asusrouter.modules.aimesh import ARAiMeshSourceUniversal, ARAiMeshTopology
from asusrouter.modules.clients import ARClientsSourceUniversal
from asusrouter.modules.firmware import ARFirmwareSourceUniversal
from asusrouter.modules.parental_control import (
    ARParentalControlSourceUniversal,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.traffic import ARTrafficLink
from asusrouter.tools.identifiers import MacAddress
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
)
from homeassistant.helpers.typing import ConfigType

from .bridge import ARBridge
from .clients import async_sync_clients, can_remove_client
from .const import DOMAIN, ENTRY_KEPT_SETTINGS, ENTRY_VERSION
from .coordinator import (
    ARCoordinator,
    ARTopologyCoordinator,
    async_setup_coordinators,
)
from .csi import ARCsiMonitor, async_load_csi, async_remove_csi
from .entity import get_supported
from .errors import is_auth_error
from .helpers import get_entry_unique_id, get_settings, is_client_device
from .modules import DESCRIPTIONS
from .monitored import async_adopt_rules, async_sync_monitored
from .ownership import async_hand_back, async_take_over, get_owned_devices
from .services import async_setup_services
from .topology import (
    async_register_devices,
    async_remove_stale_devices,
    async_sync_firmware,
    async_sync_topology,
    can_remove_device,
)
from .vpn import ARVpnFollower, async_refresh_profiles
from .wired_total import (
    ARWiredTotalStore,
    async_load_wired_total,
    async_remove_wired_total,
)

if TYPE_CHECKING:
    from .entity import AREntityDescription

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
    Platform.EVENT,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]


@dataclass
class ARRuntimeData:
    """Runtime data of an AsusRouter config entry."""

    bridge: ARBridge
    wired_total: ARWiredTotalStore
    csi: ARCsiMonitor
    coordinators: dict[ARDataSource, ARCoordinator[Any]] = field(
        default_factory=dict
    )
    # Every AiMesh node at setup, including the ones other entries serve
    mesh: frozenset[MacAddress] = frozenset()
    # AiMesh nodes served through this entry
    nodes: list[MacAddress] = field(default_factory=list)
    # The AiMesh topology at setup
    topology: ARAiMeshTopology = field(default_factory=ARAiMeshTopology)
    # Traffic links of the device's own interfaces at setup
    interfaces: frozenset[ARTrafficLink] = frozenset()
    # Sources the device did not answer for at their last read
    unreachable: set[ARDataSource] = field(default_factory=set)
    # Connection settings in use, a change needs a reload
    settings: dict[str, Any] = field(default_factory=dict)
    # VPN profiles of the monitored clients
    vpn: ARVpnFollower = field(default_factory=ARVpnFollower, compare=False)

    def get_node_macs(
        self, description: AREntityDescription
    ) -> Iterable[MacAddress]:
        """Get the AiMesh nodes the description serves."""

        return self.mesh if description.covers_mesh else self.nodes


type ARConfigEntry = ConfigEntry[ARRuntimeData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions, available without a loaded entry too."""

    async_setup_services(hass)
    return True


async def async_migrate_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
) -> bool:
    """Move a 0.x entry to the connection settings in the entry data."""

    if config_entry.version > ENTRY_VERSION:
        # Written by a newer version of the integration
        return False

    if config_entry.version < ENTRY_VERSION:
        options = config_entry.options
        data = {
            CONF_HOST: config_entry.data[CONF_HOST],
            **{
                key: options[key]
                for key in ENTRY_KEPT_SETTINGS
                if key in options
            },
        }
        # Every other 0.x option is gone in 1.0
        hass.config_entries.async_update_entry(
            config_entry, data=data, options={}, version=ENTRY_VERSION
        )
        _LOGGER.debug(
            "Migrated entry `%s` to version %s",
            config_entry.title,
            ENTRY_VERSION,
        )

    return True


def _async_fill_unique_id(
    hass: HomeAssistant, config_entry: ARConfigEntry, bridge: ARBridge
) -> None:
    """Give an entry without a unique ID the one of its device."""

    # An entry of a device without a serial number had no unique ID
    if config_entry.unique_id:
        return
    identity = bridge.identity
    unique_id = get_entry_unique_id(identity.serial, identity.mac)
    if unique_id is not None:
        hass.config_entries.async_update_entry(
            config_entry, unique_id=unique_id
        )


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
) -> bool:
    """Set up AsusRouter platform."""

    bridge = ARBridge(hass, config_entry.data)

    try:
        await bridge.async_connect()
    except AsusRouterError as ex:
        await bridge.async_close()
        host = config_entry.data[CONF_HOST]
        if is_auth_error(ex):
            # Reconnecting cannot help, requires new credentials
            raise ConfigEntryAuthFailed(
                f"Device `{host}` refused the saved credentials"
            ) from ex
        raise ConfigEntryNotReady(f"Cannot connect to `{host}`") from ex

    _async_fill_unique_id(hass, config_entry, bridge)

    runtime_data = config_entry.runtime_data = ARRuntimeData(
        bridge=bridge,
        wired_total=await async_load_wired_total(hass, config_entry.entry_id),
        csi=await async_load_csi(hass, config_entry),
        settings=get_settings(config_entry),
    )

    topology = bridge.identity.aimesh
    nodes = bridge.get_nodes(topology)
    # A node added as its own entry is served by that entry only
    owned = get_owned_devices(hass, config_entry, (node.mac for node in nodes))
    runtime_data.mesh = frozenset(node.mac for node in nodes)
    runtime_data.nodes = [node.mac for node in nodes if node.mac not in owned]
    runtime_data.topology = topology

    # Platforms cannot ask for new credentials and create only what the
    # device reports, so every read needed at setup runs here
    try:
        runtime_data.interfaces = await bridge.async_get_interfaces(
            runtime_data.wired_total.total
        )
        runtime_data.coordinators = await async_setup_coordinators(
            hass, config_entry, get_supported(DESCRIPTIONS, bridge)
        )
    except Exception:
        # A failed setup is never unloaded
        await bridge.async_close()
        raise

    device = async_register_devices(hass, config_entry, nodes, owned)
    # The device lists itself, so an empty topology is a failed read
    if topology.nodes:
        async_remove_stale_devices(hass, config_entry, device, nodes)
    await async_take_over(hass, config_entry, device)

    # Rules adopted and devices synced before the platforms add the
    # entities of monitored clients to their devices
    rules = runtime_data.coordinators.get(ARParentalControlSourceUniversal)
    if rules is not None:
        adopt = partial(async_adopt_rules, hass, config_entry, rules)
        adopt()
        config_entry.async_on_unload(rules.async_add_listener(adopt))
    async_sync_monitored(hass, config_entry)
    runtime_data.vpn.async_follow(hass, config_entry)
    config_entry.async_on_unload(runtime_data.vpn.async_stop)
    config_entry.async_on_unload(
        config_entry.add_update_listener(_async_update_listener)
    )

    _async_follow_clients(hass, config_entry, device.id)

    coordinator = runtime_data.coordinators.get(ARAiMeshSourceUniversal)
    if isinstance(coordinator, ARTopologyCoordinator):
        config_entry.async_on_unload(
            coordinator.async_add_listener(
                partial(async_sync_topology, hass, config_entry, coordinator)
            )
        )
    # The topology refreshes the whole device, else follow the firmware
    elif (
        firmware := runtime_data.coordinators.get(ARFirmwareSourceUniversal)
    ) is not None:
        config_entry.async_on_unload(
            firmware.async_add_listener(
                partial(
                    async_sync_firmware,
                    hass,
                    config_entry,
                    firmware,
                    device.id,
                )
            )
        )

    async def async_close_connection(event: Event) -> None:
        """Close router connection on HA stop."""

        await runtime_data.csi.async_close()
        await bridge.async_close()
        await runtime_data.wired_total.async_save()

    config_entry.async_on_unload(
        hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, async_close_connection
        )
    )

    await hass.config_entries.async_forward_entry_setups(
        config_entry, PLATFORMS
    )

    return True


@callback
def _async_follow_clients(
    hass: HomeAssistant, config_entry: ARConfigEntry, device_id: str
) -> None:
    """Keep the clients named and linked to the nodes they are on."""

    runtime_data = config_entry.runtime_data
    clients = runtime_data.coordinators.get(ARClientsSourceUniversal)
    if clients is None:
        return

    sync = partial(async_sync_clients, hass, config_entry, clients, device_id)
    # Before the platforms, the clients of a removed node have no link
    sync()
    config_entry.async_on_unload(clients.async_add_listener(sync))


async def _async_update_listener(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> None:
    """Reload on new connection settings, else follow the monitored clients."""

    if get_settings(config_entry) != config_entry.runtime_data.settings:
        hass.config_entries.async_schedule_reload(config_entry.entry_id)
        return

    async_sync_monitored(hass, config_entry)
    # A new monitored client gets its entities without waiting for a read
    clients = config_entry.runtime_data.coordinators.get(
        ARClientsSourceUniversal
    )
    if clients is not None:
        clients.async_update_listeners()
    # The profiles were not polled before the first one was picked
    if config_entry.runtime_data.vpn.async_follow(hass, config_entry):
        await async_refresh_profiles(config_entry)


async def async_unload_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
) -> bool:
    """Unload AsusRouter config entry."""

    if not await hass.config_entries.async_unload_platforms(
        config_entry, PLATFORMS
    ):
        return False

    await config_entry.runtime_data.csi.async_close()
    await config_entry.runtime_data.bridge.async_close()
    await config_entry.runtime_data.wired_total.async_save()

    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Allow removing a node that left the AiMesh or a forgotten client."""

    if is_client_device(device_entry):
        return can_remove_client(config_entry, device_entry)

    return can_remove_device(config_entry, device_entry)


async def async_remove_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
) -> None:
    """Remove AsusRouter config entry."""

    async_hand_back(hass, config_entry)
    await async_remove_csi(hass, config_entry.entry_id)
    await async_remove_wired_total(hass, config_entry.entry_id)
