"""Tests for the monitored clients module."""

from __future__ import annotations

from collections.abc import Iterator
from types import MappingProxyType
from typing import Any
from unittest.mock import Mock, call, patch

from asusrouter.modules.aimesh import (
    ARAiMeshNode,
    ARAiMeshSourceUniversal,
    ARAiMeshTopology,
)
from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.parental_control import ARParentalControlField
from asusrouter.modules.ports import (
    ARPortCapability,
    ARPortProperty,
    ARPortsData,
    ARPortSpeed,
    ARPortsSourceUniversal,
    ARPortType,
)
from asusrouter.modules.vpn import ARVpnProtocol
from asusrouter.tools.identifiers import MacAddress
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
from homeassistant.helpers.typing import Undefined
import pytest

from custom_components.asusrouter import monitored
from custom_components.asusrouter.const import (
    CONF_MACS,
    CONF_PORTS,
    CONF_VPN_PROFILES,
    DATA_ADOPTED,
    DOMAIN,
    SUBENTRY_CLIENT,
    SUBENTRY_OTHER_CLIENTS,
)
from custom_components.asusrouter.monitored import (
    async_adopt_rules,
    async_sync_monitored,
    get_monitored_client,
    get_port_label,
    get_port_options,
    get_reported_clients,
)
from custom_components.asusrouter.vpn import ARVpnConnection
from tests.helpers import ENTRY_ID

ROUTER_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
PHONE = "aa:bb:cc:dd:ee:10"
PHONE_5G = "aa:bb:cc:dd:ee:11"
LAPTOP = "aa:bb:cc:dd:ee:12"


def _get_subentry(
    macs: list[str], subentry_id: str = "phone", title: str = "Phone"
) -> ConfigSubentry:
    """Create the subentry of a monitored client."""

    return ConfigSubentry(
        data=MappingProxyType({CONF_MACS: macs}),
        subentry_id=subentry_id,
        subentry_type=SUBENTRY_CLIENT,
        title=title,
        unique_id=None,
    )


def _get_entry(
    *subentries: ConfigSubentry,
    clients: dict[str, ARClient] | None = None,
    mac: MacAddress | None = ROUTER_MAC,
) -> Mock:
    """Create a router entry with its monitored clients."""

    entry = Mock(
        entry_id=ENTRY_ID,
        data={},
        subentries={subentry.subentry_id: subentry for subentry in subentries},
    )
    coordinator = Mock(
        data={
            MacAddress.from_value(client_mac): client
            for client_mac, client in (clients or {}).items()
        }
    )
    entry.runtime_data.coordinators = {ARClientsSourceUniversal: coordinator}
    entry.runtime_data.bridge.identity.mac = mac

    return entry


def _get_device(
    device_id: str,
    macs: list[str],
    subentry_id: str | None = None,
    identifiers: set[tuple[str, str]] | None = None,
) -> Mock:
    """Create a device holding client MACs."""

    return Mock(
        id=device_id,
        connections={(CONNECTION_NETWORK_MAC, mac) for mac in macs},
        config_subentry_id=subentry_id,
        identifiers=identifiers or set(),
    )


OTHERS = ConfigSubentry(
    data=MappingProxyType({}),
    subentry_id="others",
    subentry_type=SUBENTRY_OTHER_CLIENTS,
    title="Other clients",
    unique_id=SUBENTRY_OTHER_CLIENTS,
)


def _get_registry_entry(entity_id: str) -> Mock:
    """Create the registry entry of an entity of a client."""

    return Mock(entity_id=entity_id)


class _Registries:
    """Mocked registries of a sync."""

    def __init__(
        self,
        devices: list[Mock],
        entries: dict[str, list[Mock]],
        subentry_device: Mock | None,
    ) -> None:
        """Mock the registries holding the given devices and entities."""

        self.devices = devices
        self.entries = entries
        self.subentry_device = subentry_device
        self.dr = Mock()
        self.dr.async_entries_for_config_entry = Mock(
            side_effect=lambda *_: list(self.devices)
        )
        self.dr.async_get_device_id_by_identifier = Mock(return_value="router")
        self.device_registry = self.dr.async_get.return_value
        self.device_registry.async_remove_device = Mock(
            side_effect=self._remove
        )
        self.device_registry.async_get_or_create_from_info = Mock(
            return_value=Mock(id="own")
        )
        self.er = Mock(RegistryEntryDisabler=er.RegistryEntryDisabler)
        self.entity_registry = self.er.async_get.return_value

    def _remove(self, device_id: str) -> None:
        """Remove a device."""

        self.devices = [
            device for device in self.devices if device.id != device_id
        ]


@pytest.fixture(name="registries")
def fixture_registries(
    request: pytest.FixtureRequest,
) -> Iterator[_Registries]:
    """Mock the registries with the devices and entities of the test."""

    devices, entries, subentry_device = getattr(
        request, "param", ([], {}, None)
    )
    registries = _Registries(devices, entries, subentry_device)

    with (
        patch.object(monitored, "dr", registries.dr),
        patch.object(monitored, "er", registries.er),
        patch.object(
            monitored,
            "get_client_entries",
            Mock(return_value=registries.entries),
        ),
        patch.object(
            monitored,
            "get_subentry_device",
            Mock(side_effect=lambda *_: registries.subentry_device),
        ),
    ):
        yield registries


def test_get_reported_clients() -> None:
    """Test that the reported clients are keyed by MAC text."""

    client = ARClient(mac=MacAddress.from_value(PHONE))

    assert get_reported_clients(_get_entry(clients={PHONE: client})) == {
        PHONE: client
    }


@pytest.mark.parametrize("coordinator", [None, Mock(data=None)])
def test_get_reported_clients_unread(coordinator: Mock | None) -> None:
    """Test that unread clients are none."""

    entry = _get_entry()
    entry.runtime_data.coordinators = (
        {} if coordinator is None else {ARClientsSourceUniversal: coordinator}
    )

    assert get_reported_clients(entry) == {}


def test_sync_without_mac(registries: _Registries) -> None:
    """Test that a device without a MAC has nothing to sync."""

    async_sync_monitored(Mock(), _get_entry(_get_subentry([PHONE]), mac=None))

    registries.device_registry.async_get_or_create_from_info.assert_not_called()


def test_sync_creates_device(registries: _Registries) -> None:
    """Test that a client not seen yet gets its device in the subentry."""

    phone = ARClient(mac=MacAddress.from_value(PHONE), vendor="Vendor")
    entry = _get_entry(
        _get_subentry([PHONE, PHONE_5G]), clients={PHONE: phone}
    )

    async_sync_monitored(Mock(), entry)

    call = registries.device_registry.async_get_or_create_from_info.call_args
    assert call.kwargs["config_entry_id"] == ENTRY_ID
    assert call.kwargs["config_subentry_id"] == "phone"
    info = call.kwargs["device_info"]
    assert info.connections == {
        (CONNECTION_NETWORK_MAC, PHONE),
        (CONNECTION_NETWORK_MAC, PHONE_5G),
    }
    assert info.name == "Phone"
    assert info.manufacturer == "Vendor"
    assert info.via_device_id == "router"


TRACKER = _get_registry_entry("device_tracker.phone")
USER_TRACKER = _get_registry_entry("device_tracker.phone_5g")
SENSOR = _get_registry_entry("sensor.phone")


@pytest.mark.parametrize(
    ("registries", "subentries"),
    [
        (
            (
                [_get_device("client", [PHONE])],
                {PHONE: [TRACKER, SENSOR]},
                None,
            ),
            (),
        ),
        (
            (
                [_get_device("client", [PHONE], "others")],
                {PHONE: [TRACKER, SENSOR]},
                None,
            ),
            (OTHERS,),
        ),
    ],
    indirect=["registries"],
    ids=["no_subentry", "other_clients"],
)
def test_sync_takes_over_device(
    registries: _Registries, subentries: tuple[ConfigSubentry, ...]
) -> None:
    """Test that the first client device becomes the monitored one."""

    moved = Mock(id="client", connections=set())
    registries.device_registry.async_update_device.side_effect = [moved, None]

    async_sync_monitored(
        Mock(), _get_entry(_get_subentry([PHONE]), *subentries)
    )

    # Moved as it is, a disabled tracker stays disabled
    registries.entity_registry.async_update_entity.assert_any_call(
        "device_tracker.phone", config_subentry_id="phone"
    )
    registries.entity_registry.async_update_entity.assert_any_call(
        "sensor.phone", config_subentry_id="phone"
    )
    update = registries.device_registry.async_update_device
    update.assert_any_call("client", new_config_subentry_id="phone")
    update.assert_called_with(
        "client",
        new_connections={(CONNECTION_NETWORK_MAC, PHONE)},
        name="Phone",
        manufacturer=Undefined,
    )
    registries.device_registry.async_remove_device.assert_not_called()


MONITORED = _get_device("monitored", [PHONE], "phone")


@pytest.mark.parametrize(
    "registries",
    [
        (
            [
                MONITORED,
                _get_device("client", [PHONE_5G]),
                _get_device("laptop", [LAPTOP], "laptop"),
            ],
            {PHONE_5G: [USER_TRACKER]},
            MONITORED,
        )
    ],
    indirect=True,
)
def test_sync_gathers_macs(registries: _Registries) -> None:
    """Test that the other MACs join the device, but another client's."""

    async_sync_monitored(
        Mock(),
        _get_entry(
            _get_subentry([LAPTOP, PHONE, PHONE_5G]),
            _get_subentry([LAPTOP], "laptop", "Laptop"),
        ),
    )

    registries.entity_registry.async_update_entity.assert_called_once_with(
        "device_tracker.phone_5g",
        config_subentry_id="phone",
        device_id="monitored",
    )
    registries.device_registry.async_remove_device.assert_called_once_with(
        "client"
    )
    registries.device_registry.async_update_device.assert_any_call(
        "monitored",
        new_connections={
            (CONNECTION_NETWORK_MAC, PHONE),
            (CONNECTION_NETWORK_MAC, PHONE_5G),
        },
        name="Phone",
        manufacturer=Undefined,
    )


LEAVING = _get_device("monitored", [PHONE, PHONE_5G], "phone")


@pytest.mark.parametrize(
    "registries",
    [
        (
            [LEAVING, _get_device("gone", [LAPTOP], "deleted")],
            {PHONE_5G: [USER_TRACKER]},
            LEAVING,
        )
    ],
    indirect=True,
)
def test_sync_releases_macs(registries: _Registries) -> None:
    """Test that a leaving MAC gets its own device back."""

    phone_5g = ARClient(mac=MacAddress.from_value(PHONE_5G), name="Phone 5G")

    async_sync_monitored(
        Mock(),
        _get_entry(_get_subentry([PHONE]), clients={PHONE_5G: phone_5g}),
    )

    registries.device_registry.async_update_device.assert_any_call(
        "monitored", new_connections={(CONNECTION_NETWORK_MAC, PHONE)}
    )
    call = registries.device_registry.async_get_or_create_from_info.call_args
    assert call.kwargs["config_subentry_id"] is None
    assert call.kwargs["device_info"].name == "Phone 5G"
    assert call.kwargs["device_info"].via_device_id == "router"
    registries.entity_registry.async_update_entity.assert_called_once_with(
        "device_tracker.phone_5g", config_subentry_id=None, device_id="own"
    )


def _follow_connections(registries: _Registries) -> None:
    """Let the device updates change the connections of the devices."""

    def update(device_id: str, **changes: Any) -> None:
        for device in registries.devices:
            if device.id == device_id and "new_connections" in changes:
                device.connections = changes["new_connections"]

    registries.device_registry.async_update_device.side_effect = update


REPLACED = _get_device("monitored", [PHONE], "phone")


@pytest.mark.parametrize(
    "registries",
    [
        (
            [
                REPLACED,
                _get_device("client", [PHONE_5G]),
            ],
            {PHONE: [TRACKER], PHONE_5G: [USER_TRACKER]},
            REPLACED,
        )
    ],
    indirect=True,
)
def test_sync_replaces_macs(registries: _Registries) -> None:
    """Test that the only MAC leaves after the new one joined."""

    _follow_connections(registries)

    async_sync_monitored(Mock(), _get_entry(_get_subentry([PHONE_5G])))

    update = registries.device_registry.async_update_device
    assert update.call_args_list[-1] == call(
        "monitored", new_connections={(CONNECTION_NETWORK_MAC, PHONE_5G)}
    )
    registries.entity_registry.async_update_entity.assert_any_call(
        "device_tracker.phone_5g",
        config_subentry_id="phone",
        device_id="monitored",
    )
    registries.entity_registry.async_update_entity.assert_called_with(
        "device_tracker.phone", config_subentry_id=None, device_id="own"
    )


STUCK = _get_device("monitored", [PHONE], "phone")


@pytest.mark.parametrize(
    "registries",
    [
        (
            [
                STUCK,
                _get_device("laptop", [LAPTOP], "laptop"),
            ],
            {},
            STUCK,
        )
    ],
    indirect=True,
)
def test_sync_keeps_last_mac(registries: _Registries) -> None:
    """Test that a device never loses its last MAC."""

    _follow_connections(registries)

    async_sync_monitored(
        Mock(),
        _get_entry(
            _get_subentry([LAPTOP]),
            _get_subentry([LAPTOP], "laptop", "Laptop"),
        ),
    )

    for update in registries.device_registry.async_update_device.mock_calls:
        assert update.kwargs.get("new_connections") != set()
    registries.device_registry.async_get_or_create_from_info.assert_not_called()


def test_sync_adds_other_subentry(registries: _Registries) -> None:
    """Test that the subentry of the other clients is added once."""

    hass = Mock()

    async_sync_monitored(hass, _get_entry())

    add = hass.config_entries.async_add_subentry
    add.assert_called_once()
    subentry = add.call_args.args[1]
    assert subentry.subentry_type == SUBENTRY_OTHER_CLIENTS
    assert subentry.unique_id == SUBENTRY_OTHER_CLIENTS
    assert subentry.title == "Other clients"


def test_sync_keeps_other_subentry(registries: _Registries) -> None:
    """Test that an existing subentry of the other clients is kept."""

    hass = Mock()

    async_sync_monitored(hass, _get_entry(OTHERS))

    hass.config_entries.async_add_subentry.assert_not_called()


@pytest.mark.parametrize(
    "registries",
    [
        (
            [
                _get_device("client", [LAPTOP]),
                _get_device("router", [], identifiers={(DOMAIN, "router")}),
                _get_device("moved", [PHONE_5G], "others"),
            ],
            {},
            None,
        )
    ],
    indirect=True,
)
def test_sync_collects_clients(registries: _Registries) -> None:
    """Test that a client not monitored moves to the other clients."""

    registries.er.async_entries_for_device.return_value = [TRACKER]

    async_sync_monitored(Mock(), _get_entry(OTHERS))

    registries.er.async_entries_for_device.assert_called_once_with(
        registries.entity_registry, "client", include_disabled_entities=True
    )
    registries.entity_registry.async_update_entity.assert_called_once_with(
        "device_tracker.phone", config_subentry_id="others"
    )
    registries.device_registry.async_update_device.assert_called_once_with(
        "client", new_config_subentry_id="others"
    )


@pytest.mark.parametrize(
    "registries",
    [
        (
            [LEAVING],
            {PHONE_5G: [USER_TRACKER]},
            LEAVING,
        )
    ],
    indirect=True,
)
def test_sync_releases_to_others(registries: _Registries) -> None:
    """Test that a leaving MAC moves back to the other clients."""

    registries.er.async_entries_for_device.return_value = []

    async_sync_monitored(Mock(), _get_entry(_get_subentry([PHONE]), OTHERS))

    call = registries.device_registry.async_get_or_create_from_info.call_args
    assert call.kwargs["config_subentry_id"] == "others"
    registries.entity_registry.async_update_entity.assert_called_once_with(
        "device_tracker.phone_5g", config_subentry_id="others", device_id="own"
    )


def _get_rules_coordinator(rules: list[Any], success: bool = True) -> Mock:
    """Create the parental control coordinator with the given rules."""

    return Mock(
        data={
            ARParentalControlField.RULES: {
                rule[ARParentalControlField.MAC]: rule for rule in rules
            }
        },
        last_update_success=success,
    )


def _get_rule(mac: Any, name: str = "") -> dict[ARParentalControlField, Any]:
    """Create a parental control rule."""

    return {
        ARParentalControlField.MAC: mac,
        ARParentalControlField.NAME: name,
    }


@pytest.mark.parametrize(
    "coordinator",
    [
        _get_rules_coordinator(
            [_get_rule(MacAddress.from_value(PHONE))], False
        ),
        Mock(data={}, last_update_success=True),
    ],
)
def test_adopt_rules_unread(coordinator: Mock) -> None:
    """Test that nothing is adopted without a read."""

    hass = Mock()

    async_adopt_rules(hass, _get_entry(), coordinator)

    hass.config_entries.async_add_subentry.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


def test_adopt_rules_first_read() -> None:
    """Test that the first read adopts every rule not monitored yet."""

    hass = Mock()
    entry = _get_entry(_get_subentry([LAPTOP], "laptop", "Laptop"))
    coordinator = _get_rules_coordinator(
        [
            _get_rule(MacAddress.from_value(PHONE), "Phone"),
            _get_rule(MacAddress.from_value(PHONE_5G)),
            _get_rule(MacAddress.from_value(LAPTOP), "Laptop"),
        ]
    )

    async_adopt_rules(hass, entry, coordinator)

    added = [
        call.args[1]
        for call in hass.config_entries.async_add_subentry.call_args_list
    ]
    assert [(subentry.title, dict(subentry.data)) for subentry in added] == [
        ("Phone", {CONF_MACS: [PHONE]}),
        (PHONE_5G, {CONF_MACS: [PHONE_5G]}),
    ]
    assert all(subentry.subentry_type == SUBENTRY_CLIENT for subentry in added)
    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data={DATA_ADOPTED: [PHONE, PHONE_5G, LAPTOP]}
    )


def test_adopt_rules_seen() -> None:
    """Test that a seen rule is never adopted again, a gone one dropped."""

    hass = Mock()
    entry = _get_entry()
    entry.data = {DATA_ADOPTED: [PHONE, LAPTOP]}

    async_adopt_rules(
        hass,
        entry,
        _get_rules_coordinator([_get_rule(MacAddress.from_value(PHONE))]),
    )

    hass.config_entries.async_add_subentry.assert_not_called()
    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data={DATA_ADOPTED: [PHONE]}
    )


def test_adopt_rules_unchanged() -> None:
    """Test that unchanged rules leave the entry alone."""

    hass = Mock()
    entry = _get_entry()
    entry.data = {DATA_ADOPTED: [PHONE]}

    async_adopt_rules(
        hass,
        entry,
        _get_rules_coordinator([_get_rule(MacAddress.from_value(PHONE))]),
    )

    hass.config_entries.async_update_entry.assert_not_called()


NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
NODE = ARAiMeshNode(mac=NODE_MAC, alias="Office")


def _get_client(
    online: bool = True, node: MacAddress | None = NODE_MAC
) -> Any:
    """Create the reported clients with the phone on the given node."""

    mac = MacAddress.from_value(PHONE)
    return {
        mac: ARClient(
            mac=mac,
            online=online,
            connection=ARClientConnection(node=node) if online else None,
        )
    }


@pytest.mark.parametrize(
    ("aimesh", "clients", "expected"),
    [
        # The latest topology read names the node
        (
            {
                ARAiMeshSourceUniversal: Mock(
                    data=ARAiMeshTopology(nodes={NODE_MAC: NODE})
                )
            },
            _get_client(),
            "Office",
        ),
        # The topology of the setup until read
        ({}, _get_client(), "Setup"),
        ({}, _get_client(node=None), None),
        ({}, _get_client(online=False), None),
        ({}, _get_client(node=MacAddress.from_value(LAPTOP)), None),
    ],
)
def test_get_monitored_client(
    aimesh: dict[Any, Mock], clients: Any, expected: str | None
) -> None:
    """Test that the active MAC and the name of its node are found."""

    entry = _get_entry()
    entry.runtime_data.coordinators = aimesh
    entry.runtime_data.topology = ARAiMeshTopology(
        nodes={NODE_MAC: ARAiMeshNode(mac=NODE_MAC, alias="Setup")}
    )
    entry.runtime_data.bridge.get_node_naming = Mock(
        side_effect=lambda node: (None, node.alias)
    )

    result = get_monitored_client(entry, clients, _get_subentry([PHONE]))

    assert result.node == expected
    assert result.macs == (MacAddress.from_value(PHONE),)
    assert result.name == "Phone"
    assert result.group.online is (
        clients[MacAddress.from_value(PHONE)].online
    )


@pytest.mark.parametrize("online", [True, False])
def test_get_monitored_client_vpn(online: bool) -> None:
    """Test that the VPN is used only while the client is not at home."""

    connection = ARVpnConnection(
        protocol=ARVpnProtocol.WIREGUARD, name="WireGuard Phone"
    )
    entry = _get_entry()
    entry.runtime_data.topology = ARAiMeshTopology()
    follower = entry.runtime_data.vpn
    follower.get_connection.return_value = connection
    subentry = ConfigSubentry(
        data=MappingProxyType(
            {CONF_MACS: [PHONE], CONF_VPN_PROFILES: ["wireguard_1"]}
        ),
        subentry_type=SUBENTRY_CLIENT,
        title="Phone",
        unique_id=None,
    )

    result = get_monitored_client(entry, _get_client(online), subentry)

    # Never at home because of the VPN
    assert result.group.online is online
    if online:
        assert result.vpn is None
        assert result.vpn_seen is None
    else:
        assert result.vpn is connection
        assert result.vpn_seen is follower.get_seen.return_value
        follower.get_connection.assert_called_once_with(["wireguard_1"])


ROUTER_PORT = "aa:bb:cc:dd:ee:01_L1"
NODE_PORT = "aa:bb:cc:dd:ee:02_L2"
PORTS = {
    ROUTER_MAC: ARPortsData(
        info={},
        ports=[
            {
                ARPortProperty.NATIVE_NAME: "L1",
                ARPortProperty.KIND: ARPortType.ETHERNET,
                ARPortProperty.LINK_RATE: ARPortSpeed.MBPS_1000,
            },
            {
                ARPortProperty.NATIVE_NAME: "U1",
                ARPortProperty.KIND: ARPortType.USB,
            },
            {
                ARPortProperty.NATIVE_NAME: "L9",
                ARPortProperty.KIND: ARPortType.ETHERNET,
                ARPortProperty.CAPABILITIES: [ARPortCapability.INTRAMODULE],
            },
        ],
    ),
    NODE_MAC: ARPortsData(
        info={},
        ports=[
            {
                ARPortProperty.NATIVE_NAME: "L2",
                ARPortProperty.KIND: ARPortType.ETHERNET,
                ARPortProperty.LINK_RATE: ARPortSpeed.MBPS_2500,
            }
        ],
    ),
}


def _get_ports_entry(
    *, success: bool = True, state: ConfigEntryState = ConfigEntryState.LOADED
) -> Mock:
    """Create an entry with the ports of the router and a node."""

    entry = _get_entry()
    entry.state = state
    entry.title = "Router"
    entry.runtime_data.topology = ARAiMeshTopology(nodes={NODE_MAC: NODE})
    entry.runtime_data.bridge.get_node_naming = Mock(
        side_effect=lambda node: (None, node.alias)
    )
    entry.runtime_data.coordinators[ARPortsSourceUniversal] = Mock(
        data=PORTS, last_update_success=success
    )
    return entry


@pytest.mark.parametrize(
    ("success", "rate", "port"),
    [(True, 2.5e9, "L2"), (False, None, None)],
    ids=["read", "failed_read"],
)
def test_get_monitored_client_link_rate(
    success: bool, rate: float | None, port: str | None
) -> None:
    """Test that a wired client has the rate of its port in use."""

    clients = _get_client()
    connection = clients[MacAddress.from_value(PHONE)].connection
    connection.type = ARConnectionType.WIRED
    subentry = ConfigSubentry(
        data=MappingProxyType(
            {CONF_MACS: [PHONE], CONF_PORTS: [ROUTER_PORT, NODE_PORT]}
        ),
        subentry_type=SUBENTRY_CLIENT,
        title="Phone",
        unique_id=None,
    )

    result = get_monitored_client(
        _get_ports_entry(success=success), clients, subentry
    ).link_rate

    assert result.rate == rate
    assert (None if result.port is None else result.port.name) == port


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("L2", "LAN 2"),
        ("L16", "LAN 16"),
        ("W0", "WAN"),
        ("W1", "WAN 1"),
        ("AI", "AI"),
        ("L", "L"),
    ],
)
def test_get_port_label(name: str, expected: str) -> None:
    """Test that a port is labelled as on the device."""

    assert get_port_label(name) == expected


def test_get_port_options() -> None:
    """Test that every Ethernet port and the saved ones are offered."""

    offline = "aa:bb:cc:dd:ee:03_L4"

    assert get_port_options(_get_ports_entry(), [ROUTER_PORT, offline]) == {
        ROUTER_PORT: "Router - LAN 1",
        NODE_PORT: "Office - LAN 2",
        offline: "aa:bb:cc:dd:ee:03 - LAN 4",
    }


def test_get_port_options_not_loaded() -> None:
    """Test that a device not set up keeps the saved ports."""

    entry = _get_ports_entry(state=ConfigEntryState.NOT_LOADED)

    assert get_port_options(entry, [ROUTER_PORT]) == {
        ROUTER_PORT: "aa:bb:cc:dd:ee:01 - LAN 1"
    }
