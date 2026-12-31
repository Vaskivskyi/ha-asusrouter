"""Tests for the integration setup module."""

from __future__ import annotations

from collections.abc import Iterator
from functools import partial
from typing import Any
from unittest.mock import AsyncMock, Mock, call, patch

from asusrouter import AsusRouterError
from asusrouter.modules.aimesh import ARAiMeshSourceUniversal
from asusrouter.modules.aimesh.enums import ARAiMeshCapability
from asusrouter.modules.clients import ARClientsSourceUniversal
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.common.device import AROperationMode
from asusrouter.modules.firmware import (
    ARFirmware,
    ARFirmwareCapability,
    ARFirmwareSourceUniversal,
)
from asusrouter.modules.parental_control import (
    ARParentalControlSourceUniversal,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.system_status import ARSystemStatusSourceUniversal
from asusrouter.modules.traffic import ARTrafficType
from asusrouter.modules.wan import ARWANCapability
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from homeassistant.const import CONF_HOST
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
import pytest

from custom_components.asusrouter import (
    PLATFORMS,
    ARRuntimeData,
    async_migrate_entry,
    async_remove_config_entry_device,
    async_remove_entry,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.asusrouter.const import DOMAIN, ENTRY_VERSION
from custom_components.asusrouter.coordinator import ARTopologyCoordinator
from custom_components.asusrouter.helpers import get_settings
from custom_components.asusrouter.modules import (
    DESCRIPTIONS,
    aimesh,
    clients,
    csi as csi_module,
    ddns,
    firewall,
    firmware,
    monitored,
    network,
    parental_control,
    port_forwarding,
    speedtest,
    vpn,
    wan,
)
from tests.helpers import ENTRY_DATA, ENTRY_ID, HOST, SERIAL, access_error

COORDINATORS: dict[ARDataSource, Any] = {ARSystemStatusSourceUniversal: Mock()}
# Every band, so every radio is supported
BANDS = [band for band in ARWiFiBand if band is not ARWiFiBand.UNKNOWN]

NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
OWNED_NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
INTERFACES = frozenset({ARTrafficType.WAN})
CAPABILITIES: dict[ARSupportType, Any] = {
    ARSupportType.AIMESH_CAPABILITIES: ARAiMeshCapability,
    ARSupportType.FIRMWARE_CAPABILITIES: ARFirmwareCapability,
    ARSupportType.WAN_CAPABILITIES: ARWANCapability,
}
FIRMWARE = "3.0.0.6.102_40000-g1a2b3c4"


@pytest.fixture(autouse=True)
def setup_coordinators() -> Iterator[AsyncMock]:
    """Mock the coordinators setup."""

    with patch(
        "custom_components.asusrouter.async_setup_coordinators",
        AsyncMock(return_value=COORDINATORS),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def owned_devices() -> Iterator[Mock]:
    """Mock the lookup of nodes owned by other entries."""

    with patch(
        "custom_components.asusrouter.get_owned_devices",
        Mock(return_value={}),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def register_devices() -> Iterator[Mock]:
    """Mock the registration of the device and its nodes."""

    with patch(
        "custom_components.asusrouter.async_register_devices", Mock()
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def remove_stale_devices() -> Iterator[Mock]:
    """Mock the removal of the devices of the nodes that left."""

    with patch(
        "custom_components.asusrouter.async_remove_stale_devices", Mock()
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def sync_monitored() -> Iterator[Mock]:
    """Mock the sync of the monitored client devices."""

    with patch("custom_components.asusrouter.async_sync_monitored") as mock:
        yield mock


@pytest.fixture(autouse=True)
def adopt_rules() -> Iterator[Mock]:
    """Mock the adoption of the parental control rules."""

    with patch("custom_components.asusrouter.async_adopt_rules") as mock:
        yield mock


@pytest.fixture(autouse=True)
def take_over() -> Iterator[AsyncMock]:
    """Mock the take over of entities of other entries."""

    with patch(
        "custom_components.asusrouter.async_take_over", AsyncMock()
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def wired_total() -> Iterator[Mock]:
    """Mock the saved wired total."""

    store = Mock(async_save=AsyncMock())
    with patch(
        "custom_components.asusrouter.async_load_wired_total",
        AsyncMock(return_value=store),
    ):
        yield store


@pytest.fixture(autouse=True)
def csi() -> Iterator[Mock]:
    """Mock the CSI monitor."""

    monitor = Mock(async_close=AsyncMock())
    with patch(
        "custom_components.asusrouter.async_load_csi",
        AsyncMock(return_value=monitor),
    ):
        yield monitor


def _get_hass(unload: bool = True) -> Mock:
    """Create a Home Assistant instance with the used parts mocked."""

    hass = Mock()
    hass.bus.async_listen_once = Mock(return_value=Mock())
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=unload)

    return hass


def _get_entry() -> Mock:
    """Create a config entry with the used parts mocked."""

    return Mock(
        data=ENTRY_DATA,
        entry_id=ENTRY_ID,
        async_on_unload=Mock(),
        subentries={},
    )


def _get_bridge(
    connect: Any = None, nodes: Any = (), serves_mesh: bool = True
) -> Mock:
    """Create a bridge with the used parts mocked."""

    bridge = Mock(
        async_connect=AsyncMock(side_effect=connect),
        async_close=AsyncMock(),
        async_get_interfaces=AsyncMock(return_value=INTERFACES),
        get_nodes=Mock(return_value=[Mock(mac=mac) for mac in nodes]),
        serves_mesh=serves_mesh,
        # A node is not a router
        is_router=serves_mesh,
        is_node=not serves_mesh,
        serves_itself=serves_mesh,
    )
    # A device not serving the mesh is a node, which is not a router
    bridge.identity.operation_mode = (
        AROperationMode.ROUTER if serves_mesh else AROperationMode.AIMESH_NODE
    )
    # The device lists itself among the nodes
    bridge.identity.aimesh.nodes = {"device": Mock()}
    bridge.identity.wifi = {band: unit for unit, band in enumerate(BANDS)}
    bridge.identity.firmware = ARFirmware.from_string(FIRMWARE)
    # Every boolean support flag and capability set
    bridge.identity.support = Mock(
        get=Mock(
            side_effect=lambda key: (
                dict.fromkeys(CAPABILITIES[key], True)
                if key in CAPABILITIES
                else True
            )
        )
    )

    return bridge


# ---------------------------
# SETUP -->
# ---------------------------


async def _async_setup(
    bridge: Mock | None = None, hass: Mock | None = None
) -> tuple[Mock, Mock, Mock]:
    """Set up an entry connecting through the bridge.

    Returns Home Assistant, the entry and the bridge class.
    """

    hass = _get_hass() if hass is None else hass
    entry = _get_entry()

    with patch(
        "custom_components.asusrouter.ARBridge",
        Mock(return_value=_get_bridge() if bridge is None else bridge),
    ) as bridge_class:
        assert await async_setup_entry(hass, entry) is True

    return hass, entry, bridge_class


async def test_setup_entry(
    setup_coordinators: AsyncMock, csi: Mock, wired_total: Mock
) -> None:
    """Test that the entry connects and stores its runtime data."""

    bridge = _get_bridge()

    hass, entry, bridge_class = await _async_setup(bridge)

    bridge_class.assert_called_once_with(hass, ENTRY_DATA)
    bridge.async_connect.assert_awaited_once()
    setup_coordinators.assert_awaited_once_with(
        hass, entry, list(DESCRIPTIONS)
    )
    bridge.async_get_interfaces.assert_awaited_once_with(wired_total.total)
    assert entry.runtime_data == ARRuntimeData(
        bridge=bridge,
        wired_total=wired_total,
        csi=csi,
        coordinators=COORDINATORS,
        topology=bridge.identity.aimesh,
        interfaces=INTERFACES,
        settings=get_settings(entry),
    )
    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry, PLATFORMS
    )
    # An entry with a unique ID keeps it
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.usefixtures("setup_coordinators")
@pytest.mark.parametrize("stored", [None, ""])
@pytest.mark.parametrize(
    ("serial", "expected"), [(SERIAL, SERIAL), (None, None)]
)
async def test_setup_entry_fills_unique_id(
    stored: str | None, serial: str | None, expected: str | None
) -> None:
    """Test that an entry without a unique ID gets one from its device."""

    hass = _get_hass()
    entry = _get_entry()
    entry.unique_id = stored
    bridge = _get_bridge()
    bridge.identity.serial = serial
    bridge.identity.mac = None

    with patch(
        "custom_components.asusrouter.ARBridge", Mock(return_value=bridge)
    ):
        assert await async_setup_entry(hass, entry) is True

    if expected is None:
        hass.config_entries.async_update_entry.assert_not_called()
    else:
        hass.config_entries.async_update_entry.assert_called_once_with(
            entry, unique_id=expected
        )


async def test_setup_entry_aimesh_node(setup_coordinators: AsyncMock) -> None:
    """Test that a node never follows the topology."""

    hass, entry, _ = await _async_setup(_get_bridge(serves_mesh=False))

    # Nothing of the AiMesh is set up, nor of a router or its networks
    excluded = [
        *aimesh.BINARY_SENSORS,
        *aimesh.BUTTONS,
        *aimesh.EVENTS,
        *aimesh.SENSORS,
        *aimesh.SWITCHES,
        *aimesh.UPDATES,
        *clients.BUTTONS,
        *clients.EVENTS,
        *clients.SENSORS,
        *clients.TRACKERS,
        *csi_module.BINARY_SENSORS,
        *csi_module.NUMBERS,
        *csi_module.SELECTS,
        *csi_module.SENSORS,
        *ddns.BINARY_SENSORS,
        *firewall.SWITCHES,
        *monitored.SELECTS,
        *monitored.SENSORS,
        *monitored.TRACKERS,
        *network.BINARY_SENSORS,
        *network.SWITCHES,
        *parental_control.SWITCHES,
        *firmware.BUTTONS,
        *port_forwarding.SENSORS,
        *port_forwarding.SWITCHES,
        *speedtest.BINARY_SENSORS,
        *speedtest.BUTTONS,
        *speedtest.SENSORS,
        *vpn.BINARY_SENSORS,
        *vpn.SENSORS,
        *vpn.SWITCHES,
        *wan.BINARY_SENSORS,
        *wan.BUTTONS,
        *wan.SENSORS,
        *wan.SWITCHES,
    ]
    setup_coordinators.assert_awaited_once_with(
        hass,
        entry,
        [d for d in DESCRIPTIONS if d not in excluded],
    )


async def test_setup_entry_nodes(
    setup_coordinators: AsyncMock,
    owned_devices: Mock,
    register_devices: Mock,
    remove_stale_devices: Mock,
    take_over: AsyncMock,
) -> None:
    """Test that nodes owned by no other entry are served as devices."""

    bridge = _get_bridge(nodes=[NODE_MAC, OWNED_NODE_MAC])
    owned_devices.return_value = {OWNED_NODE_MAC: Mock(id="owned")}

    hass, entry, _ = await _async_setup(bridge)

    nodes = bridge.get_nodes.return_value
    bridge.get_nodes.assert_called_once_with(bridge.identity.aimesh)
    assert list(owned_devices.call_args.args[2]) == [NODE_MAC, OWNED_NODE_MAC]
    assert entry.runtime_data.mesh == {NODE_MAC, OWNED_NODE_MAC}
    assert entry.runtime_data.nodes == [NODE_MAC]
    setup_coordinators.assert_awaited_once_with(
        hass, entry, list(DESCRIPTIONS)
    )

    device = register_devices.return_value
    register_devices.assert_called_once_with(
        hass, entry, nodes, owned_devices.return_value
    )
    remove_stale_devices.assert_called_once_with(hass, entry, device, nodes)
    take_over.assert_awaited_once_with(hass, entry, device)


async def test_setup_entry_empty_topology(remove_stale_devices: Mock) -> None:
    """Test that a failed topology read never removes node devices."""

    bridge = _get_bridge()
    bridge.identity.aimesh.nodes = {}

    await _async_setup(bridge)

    remove_stale_devices.assert_not_called()


async def test_setup_entry_follows_topology(
    setup_coordinators: AsyncMock,
) -> None:
    """Test that topology updates are followed until the entry unloads."""

    coordinator = Mock(spec=ARTopologyCoordinator)
    setup_coordinators.return_value = {ARAiMeshSourceUniversal: coordinator}

    with patch(
        "custom_components.asusrouter.async_sync_topology"
    ) as sync_topology:
        hass, entry, _ = await _async_setup()

        listener = coordinator.async_add_listener.call_args.args[0]
        listener()

    sync_topology.assert_called_once_with(hass, entry, coordinator)
    entry.async_on_unload.assert_any_call(
        coordinator.async_add_listener.return_value
    )


@pytest.mark.parametrize(
    "topology", [True, False], ids=["topology", "no_topology"]
)
async def test_setup_entry_follows_firmware(
    setup_coordinators: AsyncMock, register_devices: Mock, topology: bool
) -> None:
    """Test that the firmware is followed only when no topology is."""

    firmware = Mock()
    coordinators: dict[ARDataSource, Any] = {
        ARFirmwareSourceUniversal: firmware
    }
    if topology:
        coordinators[ARAiMeshSourceUniversal] = Mock(
            spec=ARTopologyCoordinator
        )
    setup_coordinators.return_value = coordinators

    with patch(
        "custom_components.asusrouter.async_sync_firmware"
    ) as sync_firmware:
        hass, entry, _ = await _async_setup()

        if topology:
            firmware.async_add_listener.assert_not_called()
            return

        listener = firmware.async_add_listener.call_args.args[0]
        listener()

    sync_firmware.assert_called_once_with(
        hass, entry, firmware, register_devices.return_value.id
    )
    entry.async_on_unload.assert_any_call(
        firmware.async_add_listener.return_value
    )


@pytest.mark.parametrize("nodes", [True, False], ids=["nodes", "no_nodes"])
async def test_setup_entry_follows_clients(
    setup_coordinators: AsyncMock, register_devices: Mock, nodes: bool
) -> None:
    """Test that the clients are followed, with and without nodes."""

    clients = Mock()
    setup_coordinators.return_value = {ARClientsSourceUniversal: clients}
    bridge = _get_bridge()
    bridge.get_nodes.return_value = [Mock(mac=NODE_MAC)] if nodes else []

    with patch(
        "custom_components.asusrouter.async_sync_clients"
    ) as sync_clients:
        hass, entry, _ = await _async_setup(bridge)

        expected = call(hass, entry, clients, register_devices.return_value.id)
        assert sync_clients.call_args_list == [expected]

        clients.async_add_listener.call_args.args[0]()

    assert sync_clients.call_args_list == [expected] * 2
    entry.async_on_unload.assert_any_call(
        clients.async_add_listener.return_value
    )


async def test_setup_entry_registers_stop_listener() -> None:
    """Test that the stop listener is removed together with the entry."""

    hass, entry, _ = await _async_setup()

    entry.async_on_unload.assert_any_call(
        hass.bus.async_listen_once.return_value
    )


async def test_setup_entry_syncs_monitored(sync_monitored: Mock) -> None:
    """Test that the monitored clients follow every change of the entry."""

    hass, entry, _ = await _async_setup()

    sync_monitored.assert_called_once_with(hass, entry)
    entry.async_on_unload.assert_any_call(
        entry.add_update_listener.return_value
    )
    listener = entry.add_update_listener.call_args.args[0]

    clients = Mock()
    entry.runtime_data.coordinators = {ARClientsSourceUniversal: clients}
    entry.runtime_data.settings = get_settings(entry)
    await listener(hass, entry)

    assert sync_monitored.call_args_list == [call(hass, entry)] * 2
    # A new monitored client gets its entities at once
    clients.async_update_listeners.assert_called_once_with()

    entry.runtime_data.coordinators = {}
    await listener(hass, entry)


@pytest.mark.parametrize("started", [False, True])
async def test_setup_entry_follows_vpn(started: bool) -> None:
    """Test that the VPN profiles are followed, read at once when new."""

    follower = Mock(async_follow=Mock(return_value=started))
    with (
        patch(
            "custom_components.asusrouter.ARRuntimeData",
            side_effect=partial(ARRuntimeData, vpn=follower),
        ),
        patch(
            "custom_components.asusrouter.async_refresh_profiles", AsyncMock()
        ) as refresh,
    ):
        hass, entry, _ = await _async_setup()

        follower.async_follow.assert_called_once_with(hass, entry)
        entry.async_on_unload.assert_any_call(follower.async_stop)
        # The first read of the setup is recent
        refresh.assert_not_awaited()

        await entry.add_update_listener.call_args.args[0](hass, entry)

    assert follower.async_follow.call_args_list == [call(hass, entry)] * 2
    assert refresh.await_args_list == [call(entry)] * started


async def test_setup_entry_reloads_on_new_settings(
    sync_monitored: Mock,
) -> None:
    """Test that new connection settings reload the entry."""

    hass, entry, _ = await _async_setup()
    listener = entry.add_update_listener.call_args.args[0]
    entry.runtime_data.settings = {**get_settings(entry), CONF_HOST: "old"}

    await listener(hass, entry)

    hass.config_entries.async_schedule_reload.assert_called_once_with(ENTRY_ID)
    # The monitored clients follow after the reload
    sync_monitored.assert_called_once_with(hass, entry)


async def test_setup_entry_adopts_rules(
    setup_coordinators: AsyncMock, adopt_rules: Mock
) -> None:
    """Test that the rules are adopted at setup and on every read."""

    rules = Mock()
    setup_coordinators.return_value = {ARParentalControlSourceUniversal: rules}

    hass, entry, _ = await _async_setup()

    adopt_rules.assert_called_once_with(hass, entry, rules)
    adopt = rules.async_add_listener.call_args.args[0]
    entry.async_on_unload.assert_any_call(
        rules.async_add_listener.return_value
    )
    adopt()
    assert adopt_rules.call_args_list == [call(hass, entry, rules)] * 2


@pytest.mark.parametrize(
    ("exception", "raised"),
    [
        (AsusRouterError(), ConfigEntryNotReady),
        # The device lifts this lock on its own, so reconnecting is right
        (access_error(ARAccessError.TRY_AGAIN), ConfigEntryNotReady),
        (access_error(ARAccessError.CREDENTIALS), ConfigEntryAuthFailed),
    ],
)
async def test_setup_entry_cannot_connect(
    exception: Exception, raised: type[Exception]
) -> None:
    """Test that a failed connection defers the setup or asks the user."""

    bridge = _get_bridge(connect=exception)

    with pytest.raises(raised, match=HOST):
        await _async_setup(bridge)

    bridge.async_close.assert_awaited_once()


@pytest.mark.parametrize(
    "exception", [ConfigEntryNotReady, ConfigEntryAuthFailed]
)
async def test_setup_entry_first_refresh_failed(
    setup_coordinators: AsyncMock, exception: type[Exception]
) -> None:
    """Test that a failed first refresh closes the connection."""

    hass = _get_hass()
    bridge = _get_bridge()
    setup_coordinators.side_effect = exception

    with pytest.raises(exception):
        await _async_setup(bridge, hass)

    bridge.async_close.assert_awaited_once()
    hass.config_entries.async_forward_entry_setups.assert_not_awaited()


async def test_setup_entry_closes_on_stop(
    csi: Mock, wired_total: Mock
) -> None:
    """Test that HA stopping closes the connection and saves the total."""

    bridge = _get_bridge()

    hass, _, _ = await _async_setup(bridge)

    close_connection = hass.bus.async_listen_once.call_args.args[1]
    await close_connection(Mock())

    csi.async_close.assert_awaited_once()
    bridge.async_close.assert_awaited_once()
    wired_total.async_save.assert_awaited_once_with()


# ---------------------------
# <-- SETUP
# ---------------------------

# ---------------------------
# LIFECYCLE -->
# ---------------------------


async def test_unload_entry(csi: Mock, wired_total: Mock) -> None:
    """Test that unloading closes the connection and saves the total."""

    bridge = _get_bridge()
    entry = _get_entry()
    entry.runtime_data = ARRuntimeData(
        bridge=bridge, csi=csi, wired_total=wired_total
    )

    hass = _get_hass()

    assert await async_unload_entry(hass, entry) is True

    hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        entry, PLATFORMS
    )
    csi.async_close.assert_awaited_once()
    bridge.async_close.assert_awaited_once()
    wired_total.async_save.assert_awaited_once_with()


async def test_unload_entry_platforms_failed(
    csi: Mock, wired_total: Mock
) -> None:
    """Test that the connection stays open while platforms are loaded."""

    bridge = _get_bridge()
    entry = _get_entry()
    entry.runtime_data = ARRuntimeData(
        bridge=bridge, csi=csi, wired_total=wired_total
    )

    assert await async_unload_entry(_get_hass(unload=False), entry) is False

    csi.async_close.assert_not_awaited()
    bridge.async_close.assert_not_awaited()
    wired_total.async_save.assert_not_awaited()


@pytest.mark.parametrize(
    ("identifiers", "checked"),
    [
        ({(DOMAIN, "aa:bb:cc:dd:ee:02")}, "can_remove_device"),
        # A client device has no identifier of ours
        ({("other", "id")}, "can_remove_client"),
        (set(), "can_remove_client"),
    ],
)
async def test_remove_config_entry_device(
    identifiers: set[tuple[str, str]], checked: str
) -> None:
    """Test that a node or a client device is checked by its own rule."""

    entry = _get_entry()
    device = Mock(identifiers=identifiers)

    with (
        patch(
            "custom_components.asusrouter.can_remove_device",
            Mock(return_value=True),
        ) as can_remove_device,
        patch(
            "custom_components.asusrouter.can_remove_client",
            Mock(return_value=True),
        ) as can_remove_client,
    ):
        assert await async_remove_config_entry_device(
            _get_hass(), entry, device
        )

    can_remove = {
        "can_remove_device": can_remove_device,
        "can_remove_client": can_remove_client,
    }
    can_remove.pop(checked).assert_called_once_with(entry, device)
    for other in can_remove.values():
        other.assert_not_called()


async def test_remove_entry() -> None:
    """Test that a removed entry hands its device back and is forgotten."""

    hass = _get_hass()
    entry = _get_entry()

    with (
        patch("custom_components.asusrouter.async_hand_back") as hand_back,
        patch(
            "custom_components.asusrouter.async_remove_wired_total"
        ) as remove_wired_total,
        patch("custom_components.asusrouter.async_remove_csi") as remove_csi,
    ):
        await async_remove_entry(hass, entry)

    hand_back.assert_called_once_with(hass, entry)
    remove_csi.assert_awaited_once_with(hass, ENTRY_ID)
    remove_wired_total.assert_awaited_once_with(hass, ENTRY_ID)


# ---------------------------
# <-- LIFECYCLE
# ---------------------------


@pytest.mark.parametrize(
    ("covers_mesh", "expected"),
    [(True, {NODE_MAC, OWNED_NODE_MAC}), (False, {NODE_MAC})],
)
def test_get_node_macs(covers_mesh: bool, expected: set[MacAddress]) -> None:
    """Test that only a source of the whole mesh serves every node."""

    runtime_data = ARRuntimeData(
        csi=Mock(),
        wired_total=Mock(),
        bridge=Mock(),
        mesh=frozenset({NODE_MAC, OWNED_NODE_MAC}),
        nodes=[NODE_MAC],
    )
    description = Mock(covers_mesh=covers_mesh)

    assert set(runtime_data.get_node_macs(description)) == expected


async def test_migrate_entry_from_0x() -> None:
    """A 0.x entry keeps its connection settings and drops the options."""

    hass = Mock()
    entry = Mock(
        version=5,
        data={CONF_HOST: HOST},
        options={
            **{
                key: value
                for key, value in ENTRY_DATA.items()
                if key != CONF_HOST
            },
            "interval_network": 30,
            "interfaces": ["WAN"],
        },
    )

    assert await async_migrate_entry(hass, entry) is True

    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data=ENTRY_DATA, options={}, version=ENTRY_VERSION
    )


async def test_migrate_entry_missing_settings() -> None:
    """Settings a 0.x entry does not have are left to their defaults."""

    hass = Mock()
    entry = Mock(version=4, data={CONF_HOST: HOST}, options={})

    assert await async_migrate_entry(hass, entry) is True

    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data={CONF_HOST: HOST}, options={}, version=ENTRY_VERSION
    )


@pytest.mark.parametrize(
    ("version", "result"),
    [(ENTRY_VERSION, True), (ENTRY_VERSION + 1, False)],
)
async def test_migrate_entry_current_or_newer(
    version: int, result: bool
) -> None:
    """A current entry is left as it is, a newer one is refused."""

    hass = Mock()
    entry = Mock(version=version)

    assert await async_migrate_entry(hass, entry) is result

    hass.config_entries.async_update_entry.assert_not_called()
