"""AsusRouter monitored clients module."""

from __future__ import annotations

from operator import attrgetter
from typing import Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.network import ARNetworkType
from asusrouter.modules.parental_control import (
    ARParentalControlAction,
    ARParentalControlCommand,
    ARParentalControlField,
)
from asusrouter.modules.ports import ARPortsSourceUniversal
from asusrouter.modules.vpn import ARVpnProtocol
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
)

from ..const import SUBENTRY_CLIENT
from ..entity import (
    ARLastSeenDescription,
    ARSelectDescription,
    ARSensorDescription,
    ARTrackerDescription,
)
from ..helpers import (
    MLO_OPTION,
    WIRELESS_OPTIONS,
    get_whole,
    get_wireless_option,
    to_mac,
    to_option,
    to_str,
)
from ..monitored import ARMonitoredClient, get_monitored_client, get_port_label

# Every monitored client entity reads its active MAC from the clients
_MONITORED: dict[str, Any] = {
    "source": ARClientsSourceUniversal,
    "data_fn": get_whole,
    "subentry_type": SUBENTRY_CLIENT,
    "subentry_item_fn": get_monitored_client,
    "supported_fn": attrgetter("serves_itself"),
}

# Same names as the rule types of the parental control
_INTERNET_OPTIONS: dict[ARInternetMode, str] = {
    ARInternetMode.ALLOW: "allow",
    ARInternetMode.BLOCK: "block",
    ARInternetMode.TIME: "schedule",
}

# The rule type each option writes
_RULE_TYPES: dict[str, ARParentalControlType] = {
    "off": ARParentalControlType.DISABLE,
    "block": ARParentalControlType.BLOCK,
    "schedule": ARParentalControlType.TIME,
}


def _get_client(item: ARMonitoredClient) -> ARClient | None:
    """Get the active client, None when every MAC is offline."""

    return item.group.client


def _get_connection(item: ARMonitoredClient) -> ARClientConnection | None:
    """Get the connection of the active client."""

    client = item.group.client
    return None if client is None else client.connection


def _get_link(item: ARMonitoredClient) -> ARClientLink | None:
    """Get the active wireless link, None when wired or offline."""

    return item.group.link


def _get_ip(item: ARMonitoredClient) -> str | None:
    """Get the IP address of the active client."""

    connection = _get_connection(item)
    return None if connection is None else to_str(connection.ip)


def _get_address(item: ARMonitoredClient) -> str | None:
    """Get the IP address of the client, the one of its VPN while away."""

    return _get_ip(item) if item.vpn is None else item.vpn.address


def _get_public_ip(item: ARMonitoredClient) -> str | None:
    """Get the address the client reaches the VPN server from."""

    return None if item.vpn is None else item.vpn.remote_address


def _get_tracker_attributes(item: ARMonitoredClient) -> dict[str, Any]:
    """Get the attributes of the tracker of a monitored client."""

    client = _get_client(item)
    return {"active_mac": None if client is None else to_mac(client.mac)}


def _get_connection_type(item: ARMonitoredClient) -> str | None:
    """Get how the active client is connected, the band when wireless."""

    if item.vpn is not None:
        return item.vpn.protocol.value
    connection = _get_connection(item)
    if connection is None:
        return None
    if connection.type is ARConnectionType.WIRED:
        return ARConnectionType.WIRED.value
    if connection.mlo:
        return MLO_OPTION

    link = _get_link(item)
    if link is None or link.band is None:
        return None
    option = get_wireless_option(link.band)
    return option if option in WIRELESS_OPTIONS else None


def _get_internet(item: ARMonitoredClient) -> str | None:
    """Get the internet access of the active client."""

    client = _get_client(item)
    return (
        None if client is None else _INTERNET_OPTIONS.get(client.internet_mode)
    )


def _get_rule(item: ARMonitoredClient) -> str | None:
    """Get the rule type every MAC shares, None when they differ."""

    rule = item.group.parental_control
    # No rule disables it the same way
    if rule is None:
        return "off"
    return next(
        (option for option, value in _RULE_TYPES.items() if value is rule),
        None,
    )


def _set_rule(option: str, item: ARMonitoredClient) -> ARParentalControlAction:
    """Build the action writing the rule type of every MAC."""

    return ARParentalControlAction(
        command=ARParentalControlCommand.MODE,
        rules=[
            {
                ARParentalControlField.MAC: mac,
                ARParentalControlField.TYPE: _RULE_TYPES[option],
                ARParentalControlField.NAME: item.name,
            }
            for mac in item.macs
        ],
    )


def _get_network(item: ARMonitoredClient) -> str | None:
    """Get the network the client is connected to, its VPN while away."""

    if item.vpn is not None:
        return item.vpn.name
    connection = _get_connection(item)
    return None if connection is None else to_str(connection.ssid)


def _get_network_attributes(item: ARMonitoredClient) -> dict[str, Any]:
    """Get the attributes of the network of the active client."""

    connection = _get_connection(item)
    if connection is None:
        return {"guest": None, "sdn": None}

    return {
        "guest": connection.guest,
        "sdn": to_option(connection.sdn, ARNetworkType),
    }


def _get_since(item: ARMonitoredClient) -> Any:
    """Get when the active client connected."""

    connection = _get_connection(item)
    return None if connection is None else connection.connected_since


def _get_rate(name: str) -> Any:
    """Build the reader of a link rate in bit/s."""

    def _read(item: ARMonitoredClient) -> float | None:
        """Read the link rate of the active link."""

        link = _get_link(item)
        return None if link is None else getattr(link, name)

    return _read


def _get_link_rate_attributes(item: ARMonitoredClient) -> dict[str, Any]:
    """Get the attributes of the link rate, the port in use when wired."""

    port = item.link_rate.port
    return {"port": None if port is None else get_port_label(port.name)}


def _get_rssi(item: ARMonitoredClient) -> int | None:
    """Get the signal strength of the active link."""

    link = _get_link(item)
    return None if link is None else link.rssi


def _unique_id(name: str) -> Any:
    """Build the unique_id name of a monitored client entity."""

    return lambda subentry_id: f"{subentry_id} {name}".strip()


_RATE: dict[str, Any] = {
    "device_class": SensorDeviceClass.DATA_RATE,
    "state_class": SensorStateClass.MEASUREMENT,
    "native_unit_of_measurement": UnitOfDataRate.BITS_PER_SECOND,
    "suggested_unit_of_measurement": UnitOfDataRate.MEGABITS_PER_SECOND,
    "suggested_display_precision": 0,
    "entity_category": EntityCategory.DIAGNOSTIC,
    "entity_registry_enabled_default": False,
}

SELECTS: tuple[ARSelectDescription, ...] = (
    ARSelectDescription(
        key="monitored_parental_control",
        translation_key="monitored_parental_control",
        unique_id_fn=_unique_id("Parental control"),
        value_fn=_get_rule,
        select_fn=_set_rule,
        options=list(_RULE_TYPES),
        entity_category=EntityCategory.CONFIG,
        **{**_MONITORED, "supported_fn": attrgetter("is_router")},
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="monitored_connection",
        translation_key="monitored_connection",
        unique_id_fn=_unique_id("Connection"),
        value_fn=_get_connection_type,
        device_class=SensorDeviceClass.ENUM,
        options=[
            MLO_OPTION,
            ARVpnProtocol.OPENVPN.value,
            ARConnectionType.WIRED.value,
            ARVpnProtocol.WIREGUARD.value,
            *WIRELESS_OPTIONS,
        ],
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_node",
        translation_key="monitored_node",
        unique_id_fn=_unique_id("Node"),
        value_fn=attrgetter("node"),
        **{**_MONITORED, "supported_fn": attrgetter("serves_mesh")},
    ),
    ARSensorDescription(
        key="monitored_internet_access",
        translation_key="monitored_internet_access",
        unique_id_fn=_unique_id("Internet access"),
        value_fn=_get_internet,
        device_class=SensorDeviceClass.ENUM,
        options=list(_INTERNET_OPTIONS.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_ip_address",
        translation_key="ip_address",
        unique_id_fn=_unique_id("IP address"),
        value_fn=_get_address,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_public_ip",
        translation_key="monitored_public_ip",
        unique_id_fn=_unique_id("Public IP"),
        value_fn=_get_public_ip,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_MONITORED,
    ),
    ARLastSeenDescription(
        key="monitored_last_seen",
        translation_key="monitored_last_seen",
        unique_id_fn=_unique_id("Last seen"),
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_connected_since",
        translation_key="monitored_connected_since",
        unique_id_fn=_unique_id("Connected since"),
        value_fn=_get_since,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_network",
        translation_key="monitored_network",
        unique_id_fn=_unique_id("Network"),
        value_fn=_get_network,
        attributes_fn=_get_network_attributes,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_signal",
        translation_key="monitored_signal",
        unique_id_fn=_unique_id("Signal"),
        value_fn=_get_rssi,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_link_rate",
        translation_key="monitored_link_rate",
        unique_id_fn=_unique_id("Link rate"),
        value_fn=lambda item: item.link_rate.rate,
        attributes_fn=_get_link_rate_attributes,
        also_source=ARPortsSourceUniversal,
        **{**_RATE, "entity_registry_enabled_default": True},
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_rx_rate",
        translation_key="monitored_rx_rate",
        unique_id_fn=_unique_id("Link rate RX"),
        value_fn=_get_rate("rx_speed"),
        **_RATE,
        **_MONITORED,
    ),
    ARSensorDescription(
        key="monitored_tx_rate",
        translation_key="monitored_tx_rate",
        unique_id_fn=_unique_id("Link rate TX"),
        value_fn=_get_rate("tx_speed"),
        **_RATE,
        **_MONITORED,
    ),
)

TRACKERS: tuple[ARTrackerDescription, ...] = (
    ARTrackerDescription(
        key="monitored_client",
        translation_key="client",
        unique_id_fn=_unique_id(""),
        value_fn=lambda item: item.group.online,
        ip_fn=_get_ip,
        hostname_fn=lambda item: (
            None if (client := _get_client(item)) is None else client.name
        ),
        attributes_fn=_get_tracker_attributes,
        **_MONITORED,
    ),
)
