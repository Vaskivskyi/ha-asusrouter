"""AsusRouter VPN module."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import Enum
from operator import attrgetter
from typing import Any, NamedTuple

from asusrouter.modules.vpn import (
    ARVpnClientAction,
    ARVpnClientField,
    ARVpnClientSourceUniversal,
    ARVpnPeerField,
    ARVpnProtocol,
    ARVpnServerAction,
    ARVpnServerField,
    ARVpnServerSourceUniversal,
    ARVpnState,
)
from asusrouter.tools.identifiers import MacAddress, Username
from asusrouter.tools.security import ARSensitive
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfInformation
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from ..const import DOMAIN
from ..entity import (
    ARBinarySensorDescription,
    ARSensorDescription,
    ARSwitchDescription,
)
from ..helpers import (
    get_item,
    get_whole,
    to_mac,
    to_option,
    to_options,
    to_str,
)

# Names of the protocols in the unique_id names
_LABELS: dict[ARVpnProtocol, str] = {
    ARVpnProtocol.OPENVPN: "OpenVPN",
    ARVpnProtocol.WIREGUARD: "WireGuard",
}

_STATE_OPTIONS = to_options(ARVpnState)
# Attributes of the state of a client or server by protocol
_CLIENT_ATTRIBUTES: dict[ARVpnProtocol, tuple[ARVpnClientField, ...]] = {
    ARVpnProtocol.OPENVPN: (
        ARVpnClientField.ADDRESS,
        ARVpnClientField.CONNECTED_SINCE,
        ARVpnClientField.REMOTE_ADDRESS,
        ARVpnClientField.STATE_REASON,
    ),
    ARVpnProtocol.WIREGUARD: (
        ARVpnClientField.ADDRESS,
        ARVpnClientField.STATE_REASON,
    ),
}
# Protocols sharing the client units of a protocol
_CLIENT_PROTOCOLS: dict[ARVpnProtocol, tuple[ARVpnProtocol, ...]] = {
    ARVpnProtocol.OPENVPN: (
        ARVpnProtocol.CYBERGHOST,
        ARVpnProtocol.OPENVPN,
    ),
    ARVpnProtocol.WIREGUARD: (
        ARVpnProtocol.NORDVPN,
        ARVpnProtocol.SURFSHARK,
        ARVpnProtocol.WIREGUARD,
    ),
}
# A WireGuard server reports only the state of its peers
_SERVER_ATTRIBUTES: dict[ARVpnProtocol, tuple[ARVpnServerField, ...]] = {
    ARVpnProtocol.OPENVPN: (ARVpnServerField.ERRNO,),
}


class _Unit(NamedTuple):
    """A client or server profile with the unit it is controlled by."""

    unit: int
    profile: dict[Any, Any]


def _get_attributes(
    data: dict[Any, Any], fields: Iterable[Any]
) -> dict[str, Any]:
    """Get the attributes of the fields, enums by their option."""

    return {field.value: _to_attribute(data.get(field)) for field in fields}


def _to_attribute(value: Any) -> Any:
    """Convert a value to an attribute, an enum to its option."""

    if isinstance(value, Enum):
        return to_option(value, type(value))
    # An address is shown as text
    if isinstance(value, ARSensitive):
        return to_str(value)
    return value


def _get_profiles(data: Any, protocol: ARVpnProtocol) -> dict[Any, Any]:
    """Get the profiles of the protocol, empty when none is reported."""

    profiles = get_item(data, protocol)
    return profiles if isinstance(profiles, dict) else {}


def _get_clients(data: Any, protocol: ARVpnProtocol) -> dict[int, _Unit]:
    """Get the clients of the protocol by their unit."""

    clients: dict[int, _Unit] = {}
    for source in _CLIENT_PROTOCOLS[protocol]:
        for profile in _get_profiles(data, source).values():
            if isinstance(unit := profile.get(ARVpnClientField.UNIT), int):
                clients[unit] = _Unit(unit, profile)
    return clients


def _get_servers(data: Any, protocol: ARVpnProtocol) -> dict[int, _Unit]:
    """Get the servers of the protocol by their unit."""

    return {
        unit: _Unit(unit, profile)
        for unit, profile in _get_profiles(data, protocol).items()
        if isinstance(unit, int) and profile
    }


def _get_peers(data: Any, protocol: ARVpnProtocol) -> dict[Any, Any]:
    """Get the peers of the servers of the protocol by their key."""

    peers: dict[Any, Any] = {}
    for profile in _get_profiles(data, protocol).values():
        if isinstance(clients := profile.get(ARVpnServerField.CLIENTS), dict):
            peers.update(clients)
    return peers


def _get_peer_key(key: Any) -> str:
    """Get the text of a peer key, a username unredacted."""

    return key.value if isinstance(key, Username) else str(key)


def _get_peer_address(peer: dict[Any, Any]) -> str | None:
    """Get the first VPN address of a peer."""

    addresses = peer.get(ARVpnPeerField.ADDRESS)
    return to_str(addresses[0].ip) if addresses else None


def _get_server_device(
    protocol: ARVpnProtocol,
) -> Callable[[MacAddress, str | None, Any, Any], DeviceInfo]:
    """Get the builder of the device of the servers of the protocol."""

    def _get_device_info(
        mac: MacAddress, via_device_id: str | None, *_: Any
    ) -> DeviceInfo:
        """Get the device of the servers, a service of the router."""

        return DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, f"{to_mac(mac)}_{protocol.value}_server")},
            translation_key=f"{protocol.value}_server",
            via_device_id=via_device_id,
        )

    return _get_device_info


def _get_client_args(protocol: ARVpnProtocol) -> dict[str, Any]:
    """Get the arguments shared by the entities of the clients."""

    return {
        "source": ARVpnClientSourceUniversal,
        "data_fn": get_whole,
        "keys_fn": lambda data: _get_clients(data, protocol),
        "item_fn": lambda data, unit: _get_clients(data, protocol).get(unit),
        # The unit names a client until its profile name is read
        "placeholders_fn": lambda unit: {"name": str(unit)},
        "name_fn": lambda client: to_str(
            client.profile.get(ARVpnClientField.NAME)
        ),
        "remove_missing": True,
        "supported_fn": attrgetter("is_router"),
        "entity_registry_enabled_default": False,
    }


def _get_server_args(protocol: ARVpnProtocol) -> dict[str, Any]:
    """Get the arguments shared by the entities of the servers."""

    return {
        "source": ARVpnServerSourceUniversal,
        "data_fn": get_whole,
        "keys_fn": lambda data: _get_servers(data, protocol),
        "item_fn": lambda data, unit: _get_servers(data, protocol).get(unit),
        "placeholders_fn": lambda unit: {"unit": str(unit)},
        "device_info_fn": _get_server_device(protocol),
        "remove_missing": True,
        "supported_fn": attrgetter("is_router"),
        "entity_registry_enabled_default": False,
    }


def _get_peer_args(protocol: ARVpnProtocol) -> dict[str, Any]:
    """Get the arguments shared by the entities of the server peers."""

    return {
        "source": ARVpnServerSourceUniversal,
        "data_fn": get_whole,
        "keys_fn": lambda data: _get_peers(data, protocol),
        "item_fn": lambda data, key: _get_peers(data, protocol).get(key),
        # The key names a peer until its name is read
        "placeholders_fn": lambda key: {"name": _get_peer_key(key)},
        "name_fn": lambda peer: to_str(peer.get(ARVpnPeerField.NAME)),
        "device_info_fn": _get_server_device(protocol),
        "remove_missing": True,
        "supported_fn": attrgetter("is_router"),
        "entity_registry_enabled_default": False,
    }


def _get_client_switch(protocol: ARVpnProtocol) -> ARSwitchDescription:
    """Get the description of the switches of the clients."""

    label = _LABELS[protocol]
    return ARSwitchDescription(
        key=f"{protocol.value}_client",
        translation_key=f"{protocol.value}_client",
        unique_id_fn=lambda unit: f"{label} Client {unit}",
        value_fn=lambda client: client.profile.get(ARVpnClientField.ENABLED),
        action_fn=lambda state, client: ARVpnClientAction(
            client.profile.get(ARVpnClientField.PROTOCOL, protocol),
            state,
            unit=client.unit,
        ),
        entity_category=EntityCategory.CONFIG,
        **_get_client_args(protocol),
    )


def _get_client_state(protocol: ARVpnProtocol) -> ARSensorDescription:
    """Get the description of the state sensors of the clients."""

    label = _LABELS[protocol]
    fields = _CLIENT_ATTRIBUTES[protocol]
    return ARSensorDescription(
        key=f"{protocol.value}_client_state",
        translation_key=f"{protocol.value}_client_state",
        unique_id_fn=lambda unit: f"{label} Client {unit} State",
        value_fn=lambda client: to_option(
            client.profile.get(ARVpnClientField.STATE), ARVpnState
        ),
        attributes_fn=lambda client: _get_attributes(client.profile, fields),
        device_class=SensorDeviceClass.ENUM,
        options=_STATE_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_get_client_args(protocol),
    )


def _get_server_switch(protocol: ARVpnProtocol) -> ARSwitchDescription:
    """Get the description of the switches of the servers."""

    label = _LABELS[protocol]
    return ARSwitchDescription(
        key=f"{protocol.value}_server",
        translation_key=f"{protocol.value}_server",
        # Named by the server device, unless the protocol has more servers
        name=None,
        unique_id_fn=lambda unit: f"{label} Server {unit}",
        value_fn=lambda server: server.profile.get(ARVpnServerField.ENABLED),
        action_fn=lambda state, server: ARVpnServerAction(
            protocol, state, unit=server.unit
        ),
        entity_category=EntityCategory.CONFIG,
        **_get_server_args(protocol),
    )


def _get_server_state(protocol: ARVpnProtocol) -> ARSensorDescription:
    """Get the description of the state sensors of the servers."""

    label = _LABELS[protocol]
    fields = _SERVER_ATTRIBUTES[protocol]
    return ARSensorDescription(
        key=f"{protocol.value}_server_state",
        translation_key=f"{protocol.value}_server_state",
        unique_id_fn=lambda unit: f"{label} Server {unit} State",
        value_fn=lambda server: to_option(
            server.profile.get(ARVpnServerField.STATE), ARVpnState
        ),
        attributes_fn=lambda server: _get_attributes(server.profile, fields),
        device_class=SensorDeviceClass.ENUM,
        options=_STATE_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_get_server_args(protocol),
    )


def _get_peer_connected(protocol: ARVpnProtocol) -> ARBinarySensorDescription:
    """Get the description of the connected sensors of the server peers."""

    label = _LABELS[protocol]
    return ARBinarySensorDescription(
        key=f"{protocol.value}_peer",
        translation_key=f"{protocol.value}_peer",
        unique_id_fn=lambda key: f"{label} Server Peer {_get_peer_key(key)}",
        value_fn=lambda peer: (
            peer.get(ARVpnPeerField.STATE) is ARVpnState.CONNECTED
        ),
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        **_get_peer_args(protocol),
    )


def _get_peer_address_sensor(protocol: ARVpnProtocol) -> ARSensorDescription:
    """Get the description of the VPN address sensors of the server peers."""

    label = _LABELS[protocol]
    return ARSensorDescription(
        key=f"{protocol.value}_peer_address",
        translation_key=f"{protocol.value}_peer_address",
        unique_id_fn=lambda key: (
            f"{label} Server Peer {_get_peer_key(key)} Address"
        ),
        value_fn=_get_peer_address,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_get_peer_args(protocol),
    )


def _get_peer_traffic_sensor(
    name: str, field: ARVpnPeerField
) -> ARSensorDescription:
    """Get the description of a traffic sensor of the WireGuard peers."""

    return ARSensorDescription(
        key=f"wireguard_peer_{name}",
        translation_key=f"wireguard_peer_{name}",
        unique_id_fn=lambda key: (
            f"WireGuard Server Peer {_get_peer_key(key)} {name.capitalize()}"
        ),
        value_fn=lambda peer: peer.get(field),
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=2,
        **_get_peer_args(ARVpnProtocol.WIREGUARD),
    )


_OPENVPN_PEER_REMOTE = ARSensorDescription(
    key="openvpn_peer_remote_address",
    translation_key="openvpn_peer_remote_address",
    unique_id_fn=lambda key: (
        f"OpenVPN Server Peer {_get_peer_key(key)} Remote address"
    ),
    value_fn=lambda peer: to_str(peer.get(ARVpnPeerField.REMOTE_ADDRESS)),
    entity_category=EntityCategory.DIAGNOSTIC,
    **_get_peer_args(ARVpnProtocol.OPENVPN),
)
_WIREGUARD_PEER_HANDSHAKE = ARSensorDescription(
    key="wireguard_peer_latest_handshake",
    translation_key="wireguard_peer_latest_handshake",
    unique_id_fn=lambda key: (
        f"WireGuard Server Peer {_get_peer_key(key)} Latest handshake"
    ),
    value_fn=lambda peer: peer.get(ARVpnPeerField.LATEST_HANDSHAKE),
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
    **_get_peer_args(ARVpnProtocol.WIREGUARD),
)
_WIREGUARD_PEER_TRAFFIC: tuple[ARSensorDescription, ...] = (
    _get_peer_traffic_sensor("download", ARVpnPeerField.DOWNLOAD),
    _get_peer_traffic_sensor("upload", ARVpnPeerField.UPLOAD),
)

BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = tuple(
    _get_peer_connected(protocol) for protocol in _LABELS
)
SENSORS: tuple[ARSensorDescription, ...] = (
    *(_get_client_state(protocol) for protocol in _LABELS),
    *(_get_server_state(protocol) for protocol in _SERVER_ATTRIBUTES),
    *(_get_peer_address_sensor(protocol) for protocol in _LABELS),
    _OPENVPN_PEER_REMOTE,
    _WIREGUARD_PEER_HANDSHAKE,
    *_WIREGUARD_PEER_TRAFFIC,
)
SWITCHES: tuple[ARSwitchDescription, ...] = (
    *(_get_client_switch(protocol) for protocol in _LABELS),
    *(_get_server_switch(protocol) for protocol in _LABELS),
)
