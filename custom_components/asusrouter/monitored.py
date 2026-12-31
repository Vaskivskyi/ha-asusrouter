"""AsusRouter monitored clients module."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from asusrouter.modules.aimesh import ARAiMeshSourceUniversal, ARAiMeshTopology
from asusrouter.modules.clients import (
    ARClient,
    ARClientGroupState,
    ARClientLinkRate,
    ARClientPort,
    ARClientsSourceUniversal,
    read_link_rate,
    summarize_client_group,
)
from asusrouter.modules.parental_control import ARParentalControlField
from asusrouter.modules.ports import (
    ARPortCapability,
    ARPortProperty,
    ARPortsData,
    ARPortsSourceUniversal,
    ARPortType,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
)
from homeassistant.helpers.typing import Undefined

from .clients import get_client_device_info, get_client_entries
from .const import (
    CONF_MACS,
    CONF_PORTS,
    CONF_VPN_PROFILES,
    DATA_ADOPTED,
    SUBENTRY_CLIENT,
    SUBENTRY_OTHER_CLIENTS,
)
from .helpers import (
    get_device_macs,
    get_monitored,
    get_other_subentry,
    get_subentry_device,
    is_client_device,
    is_monitored_subentry,
    to_identifier,
    to_mac,
)
from .vpn import ARVpnConnection

if TYPE_CHECKING:
    from . import ARConfigEntry
    from .coordinator import ARCoordinator


@dataclass
class ARMonitoredClient:
    """The state of a monitored client, from its active MAC."""

    group: ARClientGroupState
    # Every MAC of the client, written together
    macs: tuple[MacAddress, ...] = ()
    # Title of the subentry, names a new parental control rule
    name: str | None = None
    # Name of the AiMesh node the active MAC is connected to
    node: str | None = None
    link_rate: ARClientLinkRate = ARClientLinkRate()
    # Only while away, the local connection comes first
    vpn: ARVpnConnection | None = None
    # The latest sign of the client on the VPN
    vpn_seen: datetime | None = None


# Port labels as printed on the device
_PORT_LABELS = {"L": "LAN", "W": "WAN"}


def _get_linked_ports(subentry: ConfigSubentry) -> list[ARClientPort]:
    """Get the ports a monitored client is plugged into."""

    return [_get_port(value) for value in subentry.data.get(CONF_PORTS, [])]


def _get_port(value: str) -> ARClientPort:
    """Get a port from its saved value."""

    mac, _, name = value.partition("_")
    return ARClientPort(node=MacAddress.from_value(mac), name=name)


def get_port_label(name: str) -> str:
    """Get the label of a port from its native name."""

    label = _PORT_LABELS.get(name[:1])
    if label is None or not (number := name[1:]).isdigit():
        return name
    # As the web panel shows it
    return label if name == "W0" else f"{label} {number}"


def _get_ports(config_entry: ARConfigEntry) -> dict[MacAddress, ARPortsData]:
    """Get the ports of the last read, empty when it failed."""

    coordinator = config_entry.runtime_data.coordinators.get(
        ARPortsSourceUniversal
    )
    if coordinator is None or not coordinator.last_update_success:
        return {}

    ports: dict[MacAddress, ARPortsData] = coordinator.data or {}
    return ports


def _get_node_name(config_entry: ARConfigEntry, mac: MacAddress) -> str:
    """Get the name of a node, its MAC when not known."""

    runtime_data = config_entry.runtime_data
    if (node := _get_topology(config_entry).get(mac)) is not None:
        _, name = runtime_data.bridge.get_node_naming(node)
        return name

    # A device without AiMesh reports no nodes
    if mac == runtime_data.bridge.identity.mac:
        return config_entry.title
    return to_mac(mac)


def get_port_options(
    config_entry: ARConfigEntry, saved: list[str]
) -> dict[str, str]:
    """Get the label of every port a client can be plugged into.

    The saved ones stay, even when their node is not reported.
    """

    loaded = config_entry.state is ConfigEntryState.LOADED
    reported = [
        f"{to_mac(mac)}_{port[ARPortProperty.NATIVE_NAME]}"
        for mac, data in (_get_ports(config_entry) if loaded else {}).items()
        for port in data.ports
        if port.get(ARPortProperty.KIND) is ARPortType.ETHERNET
        # Inside of the device
        and ARPortCapability.INTRAMODULE
        not in port.get(ARPortProperty.CAPABILITIES, [])
    ]

    options: dict[str, str] = {}
    for value in dict.fromkeys((*reported, *saved)):
        port = _get_port(value)
        node = (
            _get_node_name(config_entry, port.node)
            if loaded
            else to_mac(port.node)
        )
        options[value] = f"{node} - {get_port_label(port.name)}"
    return options


def _get_topology(config_entry: ARConfigEntry) -> ARAiMeshTopology:
    """Get the latest AiMesh topology, the one of the setup until read."""

    runtime_data = config_entry.runtime_data
    coordinator = runtime_data.coordinators.get(ARAiMeshSourceUniversal)
    data = None if coordinator is None else coordinator.data
    return (
        data if isinstance(data, ARAiMeshTopology) else runtime_data.topology
    )


def get_monitored_client(
    config_entry: ARConfigEntry,
    clients: dict[MacAddress, ARClient],
    subentry: ConfigSubentry,
) -> ARMonitoredClient:
    """Get the state of a monitored client from the reported clients."""

    macs = tuple(
        MacAddress.from_value(mac) for mac in subentry.data[CONF_MACS]
    )
    item = ARMonitoredClient(
        summarize_client_group(clients, macs), macs, subentry.title
    )
    item.link_rate = read_link_rate(
        item.group, _get_linked_ports(subentry), _get_ports(config_entry)
    )
    profiles = subentry.data.get(CONF_VPN_PROFILES, [])
    if profiles and not item.group.online:
        follower = config_entry.runtime_data.vpn
        item.vpn = follower.get_connection(profiles)
        item.vpn_seen = follower.get_seen(profiles)
    client = item.group.client
    connection = None if client is None else client.connection
    if connection is None or connection.node is None:
        return item

    node = _get_topology(config_entry).get(connection.node)
    if node is not None:
        _, item.node = config_entry.runtime_data.bridge.get_node_naming(node)
    return item


def get_reported_clients(config_entry: ARConfigEntry) -> dict[str, ARClient]:
    """Get the clients of the last read by MAC, empty when not read."""

    coordinator = config_entry.runtime_data.coordinators.get(
        ARClientsSourceUniversal
    )
    if coordinator is None or not coordinator.data:
        return {}

    return {to_mac(mac): client for mac, client in coordinator.data.items()}


def _get_vendor(clients: dict[str, ARClient], macs: list[str]) -> str | None:
    """Get the vendor of the first reported MAC naming one."""

    return next(
        (
            client.vendor
            for mac in macs
            if (client := clients.get(mac)) is not None and client.vendor
        ),
        None,
    )


class _Sync:
    """Sync of the monitored client devices of an entry."""

    def __init__(
        self, hass: HomeAssistant, config_entry: ARConfigEntry, router_id: str
    ) -> None:
        """Read the registries and the reported clients."""

        self._hass = hass
        self._config_entry = config_entry
        self._devices = dr.async_get(hass)
        self._entities = er.async_get(hass)
        self._router_id = router_id
        self._clients = get_reported_clients(config_entry)
        self._entries = get_client_entries(hass, config_entry)
        self._other_id = get_other_subentry(config_entry)

    def get_devices(self) -> list[dr.DeviceEntry]:
        """Get the current devices of the entry."""

        return dr.async_entries_for_config_entry(
            self._devices, self._config_entry.entry_id
        )

    def _get_held(self, mac: str) -> dr.DeviceEntry | None:
        """Get the device of the entry holding a client MAC."""

        return next(
            (
                device
                for device in self.get_devices()
                if mac in get_device_macs(device)
            ),
            None,
        )

    def _move_entities(self, mac: str, **changes: Any) -> None:
        """Move the entities of a client MAC."""

        for entry in self._entries.get(mac, []):
            self._entities.async_update_entity(entry.entity_id, **changes)

    def release(self, device: dr.DeviceEntry, macs: set[str]) -> bool:
        """Give the MACs leaving a monitored client their own devices back."""

        remaining = {
            connection
            for connection in device.connections
            if connection[1] not in macs
        }
        # A device needs a MAC, it waits for the new ones to join
        if not remaining:
            return False

        self._devices.async_update_device(device.id, new_connections=remaining)
        for mac in macs:
            own = self._devices.async_get_or_create_from_info(
                config_entry_id=self._config_entry.entry_id,
                config_subentry_id=self._other_id,
                device_info=get_client_device_info(
                    self._router_id, mac, self._clients.get(mac)
                ),
            )
            self._move_entities(
                mac, config_subentry_id=self._other_id, device_id=own.id
            )
        return True

    def collect(self) -> None:
        """Move the clients not monitored to their subentry."""

        if self._other_id is None:
            return
        for device in self.get_devices():
            if device.config_subentry_id is not None or not is_client_device(
                device
            ):
                continue
            # The entities move first, else moving the device removes them
            for entry in er.async_entries_for_device(
                self._entities, device.id, include_disabled_entities=True
            ):
                self._entities.async_update_entity(
                    entry.entity_id, config_subentry_id=self._other_id
                )
            self._devices.async_update_device(
                device.id, new_config_subentry_id=self._other_id
            )

    def gather(self, subentry: ConfigSubentry) -> None:
        """Gather the MACs of a monitored client on its device."""

        subentry_id = subentry.subentry_id
        macs: list[str] = subentry.data[CONF_MACS]
        device = get_subentry_device(
            self._hass, self._config_entry, subentry_id
        )
        free: list[str] = []
        for mac in macs:
            held = self._get_held(mac)
            if held is None or (device is not None and held.id == device.id):
                free.append(mac)
                continue
            # Another monitored client keeps it
            if is_monitored_subentry(
                self._config_entry, held.config_subentry_id
            ):
                continue
            free.append(mac)
            # The entities move first, else moving or removing the device
            # removes them
            if device is None:
                self._move_entities(mac, config_subentry_id=subentry_id)
                device = self._devices.async_update_device(
                    held.id, new_config_subentry_id=subentry_id
                )
                continue
            self._move_entities(
                mac, config_subentry_id=subentry_id, device_id=device.id
            )
            self._devices.async_remove_device(held.id)

        connections = {(CONNECTION_NETWORK_MAC, mac) for mac in free}
        vendor = _get_vendor(self._clients, macs)
        if device is None:
            self._devices.async_get_or_create_from_info(
                config_entry_id=self._config_entry.entry_id,
                config_subentry_id=subentry_id,
                device_info=DeviceInfo(
                    connections=connections,
                    manufacturer=vendor,
                    name=subentry.title,
                    via_device_id=self._router_id,
                ),
            )
            return

        # An unreported client keeps the vendor it had
        self._devices.async_update_device(
            device.id,
            new_connections=device.connections | connections,
            name=subentry.title,
            manufacturer=Undefined if vendor is None else vendor,
        )


@callback
def async_sync_monitored(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> None:
    """Keep one device for every monitored client, holding all its MACs."""

    mac = config_entry.runtime_data.bridge.identity.mac
    if mac is None:
        return
    router_id = dr.async_get_device_id_by_identifier(
        hass, to_identifier(mac), config_entry_id=config_entry.entry_id
    )

    _async_add_other_subentry(hass, config_entry)
    sync = _Sync(hass, config_entry, router_id)
    subentries = {
        subentry_id: subentry
        for subentry_id, subentry in config_entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_CLIENT
    }
    # Home Assistant removes the device of a deleted subentry itself
    waiting: dict[str, set[str]] = {}
    for device in sync.get_devices():
        subentry = subentries.get(device.config_subentry_id or "")
        if subentry is None:
            continue
        leaving = get_device_macs(device) - set(subentry.data[CONF_MACS])
        if leaving and not sync.release(device, leaving):
            waiting[device.id] = leaving

    for subentry in subentries.values():
        sync.gather(subentry)

    # Every MAC replaced, the old ones leave after the new ones joined
    for device in sync.get_devices():
        if device.id in waiting:
            sync.release(device, waiting[device.id])
    sync.collect()


@callback
def _async_add_other_subentry(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> None:
    """Add the subentry of the clients not monitored, once."""

    if get_other_subentry(config_entry) is not None:
        return
    hass.config_entries.async_add_subentry(
        config_entry,
        ConfigSubentry(
            data=MappingProxyType({}),
            subentry_type=SUBENTRY_OTHER_CLIENTS,
            title="Other clients",
            unique_id=SUBENTRY_OTHER_CLIENTS,
        ),
    )


@callback
def async_adopt_rules(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    coordinator: ARCoordinator[Any],
) -> None:
    """Monitor the client of every new parental control rule."""

    # Listeners are called on failures too, with nothing new to adopt
    if not coordinator.last_update_success or not coordinator.data:
        return

    # The rules are keyed by the MAC of their client
    names: dict[str, str | None] = {
        to_mac(mac): rule.get(ARParentalControlField.NAME) or None
        for mac, rule in coordinator.data.get(
            ARParentalControlField.RULES, {}
        ).items()
    }

    adopted = config_entry.data.get(DATA_ADOPTED)
    # The first read adopts every rule, those of the previous version too
    new = (
        names.keys() - set(adopted or ()) - get_monitored(config_entry).keys()
    )
    for mac in sorted(new):
        hass.config_entries.async_add_subentry(
            config_entry,
            ConfigSubentry(
                data=MappingProxyType({CONF_MACS: [mac]}),
                subentry_type=SUBENTRY_CLIENT,
                title=names[mac] or mac,
                unique_id=None,
            ),
        )

    # A rule removed from the device is adopted again when recreated
    current = sorted(names)
    if adopted != current:
        hass.config_entries.async_update_entry(
            config_entry, data={**config_entry.data, DATA_ADOPTED: current}
        )
