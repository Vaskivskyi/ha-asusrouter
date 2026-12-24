"""Tests for the VPN module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.common.wan import ARWanStopReason
from asusrouter.modules.vpn import (
    ARVpnClientAction,
    ARVpnClientField,
    ARVpnClientSourceUniversal,
    ARVpnError,
    ARVpnPeerField,
    ARVpnProtocol,
    ARVpnServerAction,
    ARVpnServerField,
    ARVpnServerSourceUniversal,
    ARVpnState,
)
from asusrouter.tools.identifiers import (
    IpAddress,
    IpInterface,
    MacAddress,
    Username,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfInformation
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
import pytest

from custom_components.asusrouter.const import DOMAIN
from custom_components.asusrouter.modules import vpn
from custom_components.asusrouter.modules.vpn import (
    BINARY_SENSORS,
    SENSORS,
    SWITCHES,
)

DESCRIPTIONS: dict[str, Any] = {
    description.key: description
    for description in (*BINARY_SENSORS, *SENSORS, *SWITCHES)
}

# A VPN Fusion client, placed by its unit
FUSION_CLIENT: dict[ARVpnClientField, Any] = {
    ARVpnClientField.ADDRESS: IpInterface.from_value("10.0.0.2/32"),
    ARVpnClientField.ALLOWED_IPS: [IpInterface.from_value("0.0.0.0/0")],
    ARVpnClientField.DEFAULT_WAN: False,
    ARVpnClientField.ENABLED: True,
    ARVpnClientField.ENDPOINT_ADDRESS: IpAddress.from_value("192.0.2.1"),
    ARVpnClientField.ENDPOINT_PORT: 51820,
    ARVpnClientField.NAME: "Example",
    ARVpnClientField.PRIVATE_KEY: "secret",
    ARVpnClientField.POSITION: 0,
    ARVpnClientField.PROTOCOL: ARVpnProtocol.WIREGUARD,
    ARVpnClientField.STATE: ARVpnState.CONNECTED,
    ARVpnClientField.UNIT: 2,
    ARVpnClientField.VPNC_INDEX: 5,
}
# A classic client, placed by its unit with its server host
CLASSIC_CLIENT: dict[ARVpnClientField, Any] = {
    ARVpnClientField.ADDRESS: IpAddress.from_value("10.8.0.6"),
    ARVpnClientField.ENABLED: False,
    ARVpnClientField.PASSWORD: "secret",
    ARVpnClientField.PROTOCOL: ARVpnProtocol.OPENVPN,
    ARVpnClientField.REMOTE_ADDRESS: IpAddress.from_value("198.51.100.7"),
    ARVpnClientField.SERVER: "vpn.example.com",
    ARVpnClientField.STATE: ARVpnState.ERROR,
    ARVpnClientField.STATE_REASON: ARVpnError.SSL,
    ARVpnClientField.UNIT: 3,
}
# A client the device reports without a unit
UNPLACED_CLIENT: dict[ARVpnClientField, Any] = {
    ARVpnClientField.ENABLED: False,
}
CLIENTS: dict[ARVpnProtocol, dict[int, dict[ARVpnClientField, Any]]] = {
    ARVpnProtocol.OPENVPN: {3: CLASSIC_CLIENT, 4: UNPLACED_CLIENT},
    ARVpnProtocol.WIREGUARD: {5: FUSION_CLIENT},
}

HANDSHAKE = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
PEER: dict[ARVpnPeerField, Any] = {
    ARVpnPeerField.ADDRESS: [IpInterface.from_value("10.6.0.2/32")],
    ARVpnPeerField.DOWNLOAD: 2000,
    ARVpnPeerField.ENABLED: True,
    ARVpnPeerField.LATEST_HANDSHAKE: HANDSHAKE,
    ARVpnPeerField.NAME: "Phone",
    ARVpnPeerField.STATE: ARVpnState.DISCONNECTED,
    ARVpnPeerField.UPLOAD: 1000,
}
SERVER: dict[ARVpnServerField, Any] = {
    ARVpnServerField.ADDRESS: IpInterface.from_value("10.6.0.1/24"),
    ARVpnServerField.CLIENTS: {1: PEER},
    ARVpnServerField.ENABLED: True,
    ARVpnServerField.PORT: 51820,
    ARVpnServerField.PRIVATE_KEY: "secret",
    ARVpnServerField.STATE: ARVpnState.UNKNOWN,
}
# A connected account and one which is not
OPENVPN_PEER: dict[ARVpnPeerField, Any] = {
    ARVpnPeerField.ADDRESS: [IpInterface.from_value("10.8.0.2")],
    ARVpnPeerField.NAME: "dave",
    ARVpnPeerField.REMOTE_ADDRESS: IpAddress.from_value("203.0.113.5"),
    ARVpnPeerField.STATE: ARVpnState.CONNECTED,
}
OPENVPN_ACCOUNT: dict[ARVpnPeerField, Any] = {ARVpnPeerField.NAME: "erin"}
OPENVPN_SERVER: dict[ARVpnServerField, Any] = {
    ARVpnServerField.CLIENTS: {
        Username("dave"): OPENVPN_PEER,
        Username("erin"): OPENVPN_ACCOUNT,
    },
    ARVpnServerField.ERRNO: ARVpnError.IP_CONFLICT,
    ARVpnServerField.STATE: ARVpnState.CONNECTED,
}
SERVERS: dict[ARVpnProtocol, dict[int, dict[ARVpnServerField, Any]]] = {
    # An empty server is not reported
    ARVpnProtocol.OPENVPN: {1: {}, 2: OPENVPN_SERVER},
    ARVpnProtocol.WIREGUARD: {1: SERVER},
}


def _get_item(key: str, data: Any, unit: int) -> Any:
    """Get the item of a unit from the data of a description."""

    description = DESCRIPTIONS[key]
    return description.item_fn(description.data_fn(data), unit)


@pytest.mark.parametrize(
    ("key", "unique_id_name", "placeholders", "source", "category"),
    [
        (
            "openvpn_client",
            "OpenVPN Client 3",
            {"name": "3"},
            ARVpnClientSourceUniversal,
            EntityCategory.CONFIG,
        ),
        (
            "wireguard_client",
            "WireGuard Client 3",
            {"name": "3"},
            ARVpnClientSourceUniversal,
            EntityCategory.CONFIG,
        ),
        (
            "openvpn_server",
            "OpenVPN Server 3",
            {"unit": "3"},
            ARVpnServerSourceUniversal,
            EntityCategory.CONFIG,
        ),
        (
            "wireguard_server",
            "WireGuard Server 3",
            {"unit": "3"},
            ARVpnServerSourceUniversal,
            EntityCategory.CONFIG,
        ),
        (
            "openvpn_client_state",
            "OpenVPN Client 3 State",
            {"name": "3"},
            ARVpnClientSourceUniversal,
            EntityCategory.DIAGNOSTIC,
        ),
        (
            "openvpn_server_state",
            "OpenVPN Server 3 State",
            {"unit": "3"},
            ARVpnServerSourceUniversal,
            EntityCategory.DIAGNOSTIC,
        ),
    ],
)
def test_description(
    key: str,
    unique_id_name: str,
    placeholders: dict[str, str],
    source: Any,
    category: EntityCategory,
) -> None:
    """Test that every VPN entity keeps its unique_id and default."""

    description = DESCRIPTIONS[key]

    assert description.unique_id_fn(3) == unique_id_name
    assert description.placeholders_fn(3) == placeholders
    assert description.source is source
    assert description.remove_missing is True
    assert description.entity_category is category
    assert description.entity_registry_enabled_default is False


def test_descriptions() -> None:
    """Test that the clients and servers of every protocol are described."""

    # A WireGuard server reports no state of its own
    assert set(DESCRIPTIONS) == {
        "openvpn_client",
        "openvpn_client_state",
        "openvpn_peer",
        "openvpn_peer_address",
        "openvpn_peer_remote_address",
        "openvpn_server",
        "openvpn_server_state",
        "wireguard_client",
        "wireguard_client_state",
        "wireguard_peer",
        "wireguard_peer_address",
        "wireguard_peer_download",
        "wireguard_peer_latest_handshake",
        "wireguard_peer_upload",
        "wireguard_server",
    }


@pytest.mark.parametrize("is_router", [True, False])
@pytest.mark.parametrize("description", DESCRIPTIONS.values(), ids=str)
def test_supported(description: Any, is_router: bool) -> None:
    """Test that only a router has the VPN."""

    assert description.supported_fn is not None
    assert description.supported_fn(Mock(is_router=is_router)) is is_router


@pytest.mark.parametrize(
    ("key", "data", "keys"),
    [
        # A VPN Fusion client is keyed by its server
        ("wireguard_client", CLIENTS, {2}),
        # A classic client is keyed by its unit, one without a unit is not
        ("openvpn_client", CLIENTS, {3}),
        ("openvpn_server", SERVERS, {2}),
        ("wireguard_server", SERVERS, {1}),
        ("openvpn_client", {}, set()),
        ("openvpn_client", {ARVpnProtocol.OPENVPN: None}, set()),
        ("openvpn_server", None, set()),
    ],
)
def test_keys(key: str, data: Any, keys: set[int]) -> None:
    """Test that every description reads the units the device reports."""

    for description in (DESCRIPTIONS[key], DESCRIPTIONS.get(f"{key}_state")):
        if description is None:
            continue
        assert set(description.keys_fn(description.data_fn(data))) == keys


@pytest.mark.parametrize(
    ("key", "data", "unit", "profile"),
    [
        ("wireguard_client", CLIENTS, 2, FUSION_CLIENT),
        ("openvpn_client", CLIENTS, 3, CLASSIC_CLIENT),
        ("wireguard_server", SERVERS, 1, SERVER),
        ("openvpn_server", SERVERS, 2, OPENVPN_SERVER),
    ],
)
def test_item(key: str, data: Any, unit: int, profile: Any) -> None:
    """Test that every unit finds its profile."""

    item = _get_item(key, data, unit)

    assert item.unit == unit
    assert item.profile is profile
    assert _get_item(key, data, 9) is None


@pytest.mark.parametrize(
    ("key", "data", "unit", "state"),
    [
        ("wireguard_client", CLIENTS, 2, True),
        ("openvpn_client", CLIENTS, 3, False),
        ("wireguard_server", SERVERS, 1, True),
        ("openvpn_server", SERVERS, 2, None),
    ],
)
def test_value(key: str, data: Any, unit: int, state: bool | None) -> None:
    """Test that every switch reports whether its unit is enabled."""

    item = _get_item(key, data, unit)

    assert DESCRIPTIONS[key].value_fn(item) is state


def test_client_name() -> None:
    """Test that a client is named by its profile."""

    for key in ("wireguard_client", "wireguard_client_state"):
        description = DESCRIPTIONS[key]
        assert description.name_fn is not None
        assert description.name_fn(_get_item(key, CLIENTS, 2)) == "Example"
    # A classic client has no profile name
    description = DESCRIPTIONS["openvpn_client"]
    assert description.name_fn is not None
    assert description.name_fn(_get_item("openvpn_client", CLIENTS, 3)) is None
    assert DESCRIPTIONS["wireguard_server"].name_fn is None
    assert DESCRIPTIONS["openvpn_server_state"].name_fn is None


@pytest.mark.parametrize("state", [True, False])
@pytest.mark.parametrize(
    ("key", "data", "action_type", "protocol", "unit"),
    [
        (
            "wireguard_client",
            CLIENTS,
            ARVpnClientAction,
            ARVpnProtocol.WIREGUARD,
            2,
        ),
        (
            "openvpn_client",
            CLIENTS,
            ARVpnClientAction,
            ARVpnProtocol.OPENVPN,
            3,
        ),
        (
            "openvpn_server",
            SERVERS,
            ARVpnServerAction,
            ARVpnProtocol.OPENVPN,
            2,
        ),
        (
            "wireguard_server",
            SERVERS,
            ARVpnServerAction,
            ARVpnProtocol.WIREGUARD,
            1,
        ),
    ],
)
def test_action(
    key: str,
    data: Any,
    action_type: type[Any],
    protocol: ARVpnProtocol,
    unit: int,
    state: bool,
) -> None:
    """Test that every switch toggles its own unit."""

    item = _get_item(key, data, unit)
    action = DESCRIPTIONS[key].action_fn(state, item)

    assert isinstance(action, action_type)
    assert action.protocol is protocol
    assert action.unit == unit
    assert action.state is state


def test_switch_no_attributes() -> None:
    """Test that no switch exposes attributes."""

    for description in SWITCHES:
        assert description.attributes_fn is None


@pytest.mark.parametrize(
    ("key", "data", "unit", "state"),
    [
        ("wireguard_client_state", CLIENTS, 2, "connected"),
        ("openvpn_client_state", CLIENTS, 3, "error"),
        ("openvpn_server_state", SERVERS, 2, "connected"),
    ],
)
def test_state(key: str, data: Any, unit: int, state: str | None) -> None:
    """Test that every state sensor reports its option."""

    description = DESCRIPTIONS[key]

    assert description.device_class is SensorDeviceClass.ENUM
    assert description.options == [
        "error",
        "disconnected",
        "connecting",
        "connected",
    ]
    assert description.value_fn(_get_item(key, data, unit)) == state


def test_state_unknown() -> None:
    """Test that an unknown state reports no option."""

    description = DESCRIPTIONS["openvpn_server_state"]
    item = _get_item(
        "openvpn_server_state",
        {ARVpnProtocol.OPENVPN: {1: {ARVpnServerField.ENABLED: True}}},
        1,
    )

    assert description.value_fn(item) is None


@pytest.mark.parametrize(
    ("key", "data", "unit", "attributes"),
    [
        (
            "wireguard_client_state",
            CLIENTS,
            2,
            {"address": "10.0.0.2/32", "state_reason": None},
        ),
        (
            "openvpn_client_state",
            CLIENTS,
            3,
            {
                "address": "10.8.0.6",
                "connected_since": None,
                "remote_address": "198.51.100.7",
                "state_reason": "ssl",
            },
        ),
        ("openvpn_server_state", SERVERS, 2, {"errno": "ip_conflict"}),
    ],
)
def test_state_attributes(
    key: str, data: Any, unit: int, attributes: dict[str, Any]
) -> None:
    """Test that a state reports why, never keys or settings."""

    description = DESCRIPTIONS[key]

    assert description.attributes_fn is not None
    assert description.attributes_fn(_get_item(key, data, unit)) == attributes


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (ARWanStopReason.PPP_AUTH_FAIL, "ppp_auth_fail"),
        (ARVpnError.UNKNOWN, None),
        (IpAddress.from_value("192.0.2.5"), "192.0.2.5"),
        (IpInterface.from_value("10.0.0.2/32"), "10.0.0.2/32"),
        (None, None),
    ],
)
def test_to_attribute(value: Any, expected: str | None) -> None:
    """Test that an enum attribute is its option."""

    assert vpn._to_attribute(value) == expected


_PEER_KEYS = (
    "openvpn_peer",
    "openvpn_peer_address",
    "openvpn_peer_remote_address",
    "wireguard_peer",
    "wireguard_peer_address",
    "wireguard_peer_download",
    "wireguard_peer_latest_handshake",
    "wireguard_peer_upload",
)


@pytest.mark.parametrize(
    ("key", "unique_id_name", "category"),
    [
        ("openvpn_peer", "OpenVPN Server Peer dave", None),
        (
            "openvpn_peer_address",
            "OpenVPN Server Peer dave Address",
            EntityCategory.DIAGNOSTIC,
        ),
        (
            "openvpn_peer_remote_address",
            "OpenVPN Server Peer dave Remote address",
            EntityCategory.DIAGNOSTIC,
        ),
        ("wireguard_peer", "WireGuard Server Peer dave", None),
        (
            "wireguard_peer_address",
            "WireGuard Server Peer dave Address",
            EntityCategory.DIAGNOSTIC,
        ),
        (
            "wireguard_peer_download",
            "WireGuard Server Peer dave Download",
            None,
        ),
        (
            "wireguard_peer_latest_handshake",
            "WireGuard Server Peer dave Latest handshake",
            EntityCategory.DIAGNOSTIC,
        ),
        (
            "wireguard_peer_upload",
            "WireGuard Server Peer dave Upload",
            None,
        ),
    ],
)
def test_peer_description(
    key: str, unique_id_name: str, category: EntityCategory | None
) -> None:
    """Test that every peer entity is keyed and disabled by default."""

    description = DESCRIPTIONS[key]

    assert description.unique_id_fn(Username("dave")) == unique_id_name
    assert description.unique_id_fn("dave") == unique_id_name
    assert description.placeholders_fn(1) == {"name": "1"}
    assert description.placeholders_fn(Username("dave")) == {"name": "dave"}
    assert description.source is ARVpnServerSourceUniversal
    assert description.remove_missing is True
    assert description.entity_category is category
    assert description.entity_registry_enabled_default is False


@pytest.mark.parametrize(
    ("protocol", "keys"),
    [
        ("openvpn", {Username("dave"), Username("erin")}),
        ("wireguard", {1}),
    ],
)
def test_peer_keys(protocol: str, keys: set[Any]) -> None:
    """Test that the peers are keyed by the key the server reports."""

    for key in _PEER_KEYS:
        if not key.startswith(protocol):
            continue
        description = DESCRIPTIONS[key]
        assert set(description.keys_fn(description.data_fn(SERVERS))) == keys


@pytest.mark.parametrize(
    "data",
    [
        None,
        {ARVpnProtocol.WIREGUARD: {1: {ARVpnServerField.ENABLED: True}}},
        {ARVpnProtocol.WIREGUARD: {1: {ARVpnServerField.CLIENTS: None}}},
    ],
)
def test_peer_keys_none(data: Any) -> None:
    """Test that a server without peers has no peer keys."""

    description = DESCRIPTIONS["wireguard_peer"]

    assert set(description.keys_fn(description.data_fn(data))) == set()


@pytest.mark.parametrize(
    ("key", "peer_key", "peer"),
    [
        ("openvpn_peer", Username("dave"), OPENVPN_PEER),
        ("openvpn_peer", Username("erin"), OPENVPN_ACCOUNT),
        ("wireguard_peer", 1, PEER),
    ],
)
def test_peer_item(key: str, peer_key: Any, peer: Any) -> None:
    """Test that every peer key finds its peer and names it."""

    description = DESCRIPTIONS[key]
    item = _get_item(key, SERVERS, peer_key)

    assert item is peer
    assert description.name_fn(item) == peer[ARVpnPeerField.NAME]
    assert _get_item(key, SERVERS, 9) is None


@pytest.mark.parametrize(
    ("key", "peer_key", "state"),
    [
        ("openvpn_peer", "dave", True),
        # An account reports no state until it connects
        ("openvpn_peer", "erin", False),
        ("wireguard_peer", 1, False),
    ],
)
def test_peer_connected(key: str, peer_key: Any, state: bool) -> None:
    """Test that a peer is connected only in the connected state."""

    description = DESCRIPTIONS[key]

    assert description.device_class is BinarySensorDeviceClass.CONNECTIVITY
    assert description.value_fn(_get_item(key, SERVERS, peer_key)) is state


@pytest.mark.parametrize(
    ("key", "peer_key", "value"),
    [
        ("openvpn_peer_address", "dave", "10.8.0.2"),
        ("openvpn_peer_address", "erin", None),
        ("openvpn_peer_remote_address", "dave", "203.0.113.5"),
        ("openvpn_peer_remote_address", "erin", None),
        ("wireguard_peer_address", 1, "10.6.0.2"),
    ],
)
def test_peer_sensor(key: str, peer_key: Any, value: str | None) -> None:
    """Test that the peer sensors report the address without its prefix."""

    item = _get_item(key, SERVERS, peer_key)

    assert DESCRIPTIONS[key].value_fn(item) == value


def test_peer_latest_handshake() -> None:
    """Test that a peer reports when its latest handshake happened."""

    description = DESCRIPTIONS["wireguard_peer_latest_handshake"]

    assert description.device_class is SensorDeviceClass.TIMESTAMP
    assert description.value_fn(PEER) == HANDSHAKE
    # A peer which never connected has none
    assert description.value_fn({ARVpnPeerField.NAME: "Phone"}) is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("wireguard_peer_download", 2000),
        ("wireguard_peer_upload", 1000),
    ],
)
def test_peer_traffic(key: str, value: int) -> None:
    """Test that the traffic sensors report the data of the peer."""

    description = DESCRIPTIONS[key]

    assert description.device_class is SensorDeviceClass.DATA_SIZE
    assert description.state_class is SensorStateClass.TOTAL_INCREASING
    assert description.native_unit_of_measurement is UnitOfInformation.BYTES
    assert description.value_fn(PEER) == value
    assert description.value_fn({ARVpnPeerField.NAME: "Phone"}) is None


@pytest.mark.parametrize(
    ("protocol", "keys"),
    [
        (
            "openvpn",
            (
                "openvpn_peer",
                "openvpn_peer_address",
                "openvpn_peer_remote_address",
                "openvpn_server",
                "openvpn_server_state",
            ),
        ),
        (
            "wireguard",
            (
                "wireguard_peer",
                "wireguard_peer_address",
                "wireguard_peer_download",
                "wireguard_peer_latest_handshake",
                "wireguard_peer_upload",
                "wireguard_server",
            ),
        ),
    ],
)
def test_server_device(protocol: str, keys: tuple[str, ...]) -> None:
    """Test that a server and its peers share a service device."""

    mac = MacAddress.from_value("AA:BB:CC:DD:EE:01")
    expected = DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, f"aa:bb:cc:dd:ee:01_{protocol}_server")},
        translation_key=f"{protocol}_server",
        via_device_id="router",
    )

    for key in keys:
        device_info_fn = DESCRIPTIONS[key].device_info_fn
        assert device_info_fn is not None
        assert device_info_fn(mac, "router", 1, None) == expected


def test_client_device() -> None:
    """Test that a client stays on the device of its router."""

    for key in ("openvpn_client", "wireguard_client_state"):
        assert DESCRIPTIONS[key].device_info_fn is None


@pytest.mark.parametrize("state", [True, False])
@pytest.mark.parametrize(
    ("provider", "protocol"),
    [
        (ARVpnProtocol.CYBERGHOST, ARVpnProtocol.OPENVPN),
        (ARVpnProtocol.NORDVPN, ARVpnProtocol.WIREGUARD),
        (ARVpnProtocol.SURFSHARK, ARVpnProtocol.WIREGUARD),
    ],
)
def test_provider_clients(
    provider: ARVpnProtocol, protocol: ARVpnProtocol, state: bool
) -> None:
    """Test that a provider profile is a client of its base protocol."""

    profiles = {
        5: {
            ARVpnClientField.PROTOCOL: provider,
            ARVpnClientField.UNIT: 5,
            ARVpnClientField.ENABLED: False,
        },
        6: {
            ARVpnClientField.PROTOCOL: provider,
            ARVpnClientField.UNIT: 4,
            ARVpnClientField.ENABLED: True,
            ARVpnClientField.STATE: ARVpnState.CONNECTED,
        },
    }
    data = {**CLIENTS, provider: profiles}
    switch = DESCRIPTIONS[f"{protocol.value}_client"]
    sensor = DESCRIPTIONS[f"{protocol.value}_client_state"]
    native = set(switch.keys_fn(CLIENTS))
    assert native
    assert set(switch.keys_fn(data)) == native | {4, 5}
    assert set(sensor.keys_fn(data)) == native | {4, 5}
    client = _get_item(switch.key, data, 4)
    assert switch.value_fn(client) is True
    assert sensor.value_fn(_get_item(sensor.key, data, 4)) == "connected"
    action = switch.action_fn(state, client)
    assert action.protocol is provider
    assert action.unit == profiles[6][ARVpnClientField.UNIT]
    assert action.state is state
    for unit in native:
        item = _get_item(switch.key, data, unit)
        assert switch.action_fn(state, item).protocol is protocol
