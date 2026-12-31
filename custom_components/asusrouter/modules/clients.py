"""AsusRouter clients module."""

from __future__ import annotations

from datetime import datetime
from operator import attrgetter
from typing import Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsCountSourceUniversal,
    ARClientsRescanAction,
    ARClientsSourceUniversal,
    active_link,
    summarize_clients,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.wifi import ARWiFiBand
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory

from ..clients import (
    async_clean_up_clients,
    get_client_device_info,
    is_client_added,
)
from ..entity import (
    ARButtonDescription,
    AREventDescription,
    ARSensorDescription,
    ARTrackerDescription,
)
from ..helpers import (
    MLO_OPTION,
    get_client_subentry,
    get_connected,
    get_disconnected,
    get_filled,
    get_new,
    get_whole,
    to_mac,
    to_option,
    to_str,
    to_value,
)
from ..tracker_attributes import get_tracker_attributes


def _get_ip(client: ARClient) -> str | None:
    """Get the IP address of a connected client."""

    connection = client.connection
    return None if connection is None else to_str(connection.ip)


def _get_band(connection: ARClientConnection) -> str | None:
    """Get the band of a connection, None when wired or not reported."""

    if connection.mlo:
        return MLO_OPTION
    link = active_link(connection)
    return None if link is None else to_value(link.band, ARWiFiBand)


def _get_event_attributes(client: ARClient) -> dict[str, Any]:
    """Get the attributes of an event of a client."""

    connection = client.connection
    if connection is None:
        connection = ARClientConnection()

    return {
        "mac": to_mac(client.mac),
        "ip_address": to_str(connection.ip),
        "name": client.name,
        "connection_type": to_option(connection.type, ARConnectionType),
        "band": _get_band(connection),
        "ssid": to_str(connection.ssid),
        "node": None if connection.node is None else to_mac(connection.node),
        "guest": connection.guest,
        "connected_since": connection.connected_since,
    }


def _get_guest(clients: dict[Any, ARClient]) -> int:
    """Get the number of online guest clients."""

    return summarize_clients(clients).guest


def _get_latest(clients: dict[Any, ARClient]) -> datetime | None:
    """Get when the latest connected client connected."""

    latest = summarize_clients(clients).latest
    if latest is None or latest.connection is None:
        return None
    return latest.connection.connected_since


BUTTONS: tuple[ARButtonDescription, ...] = (
    ARButtonDescription(
        key="clean_up_clients",
        translation_key="clean_up_clients",
        source=ARClientsSourceUniversal,
        unique_id_name="Clean up clients",
        data_fn=get_filled,
        press_fn=async_clean_up_clients,
        supported_fn=attrgetter("serves_itself"),
        entity_category=EntityCategory.CONFIG,
    ),
    ARButtonDescription(
        key="rescan_clients",
        translation_key="rescan_clients",
        source=ARClientsSourceUniversal,
        unique_id_name="Rescan clients",
        data_fn=get_filled,
        action_fn=lambda _: ARClientsRescanAction(),
        supported_fn=attrgetter("serves_itself"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)

EVENTS: tuple[AREventDescription, ...] = (
    AREventDescription(
        key="new_client",
        translation_key="new_client",
        source=ARClientsSourceUniversal,
        unique_id_name="New client",
        event_types=["new"],
        # An empty list is no proof that every client is gone
        data_fn=get_filled,
        changes_fn=get_new,
        event_attributes_fn=_get_event_attributes,
        supported_fn=attrgetter("serves_itself"),
    ),
    AREventDescription(
        key="client_connected",
        translation_key="client_connected",
        source=ARClientsSourceUniversal,
        unique_id_name="Client connected",
        event_types=["connected"],
        data_fn=get_filled,
        changes_fn=get_connected,
        event_attributes_fn=_get_event_attributes,
        supported_fn=attrgetter("serves_itself"),
        entity_registry_enabled_default=False,
    ),
    AREventDescription(
        key="client_disconnected",
        translation_key="client_disconnected",
        source=ARClientsSourceUniversal,
        unique_id_name="Client disconnected",
        event_types=["disconnected"],
        data_fn=get_filled,
        changes_fn=get_disconnected,
        event_attributes_fn=_get_event_attributes,
        supported_fn=attrgetter("serves_itself"),
        entity_registry_enabled_default=False,
    ),
)

# The clients of a single device, read from the counts of every node
_OWN: dict[str, Any] = {
    "translation_key": "connected_devices",
    "source": ARClientsCountSourceUniversal,
    "value_fn": lambda count: count,
    # Without AiMesh the total covers the device alone
    "supported_fn": attrgetter("serves_mesh"),
    "state_class": SensorStateClass.MEASUREMENT,
    "entity_category": EntityCategory.DIAGNOSTIC,
}

SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="connected_devices",
        translation_key="total_connected_devices",
        source=ARClientsCountSourceUniversal,
        unique_id_name="Connected Devices",
        # The device reports the clients of every node it serves
        data_fn=get_whole,
        value_fn=attrgetter("total"),
        supported_fn=attrgetter("serves_itself"),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    ARSensorDescription(
        key="guest_connected_devices",
        translation_key="guest_connected_devices",
        source=ARClientsSourceUniversal,
        unique_id_name="Connected GuestNetwork Devices",
        data_fn=get_filled,
        value_fn=_get_guest,
        supported_fn=attrgetter("serves_itself"),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    ARSensorDescription(
        key="latest_connected",
        translation_key="latest_connected",
        source=ARClientsSourceUniversal,
        unique_id_name="Latest Connected",
        data_fn=get_filled,
        value_fn=_get_latest,
        supported_fn=attrgetter("serves_itself"),
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    ARSensorDescription(
        key="node_connected_devices",
        # The same entity a node had from its own entry
        unique_id_name="Connected Devices",
        on_device=False,
        node_source=lambda _: ARClientsCountSourceUniversal,
        covers_mesh=True,
        **_OWN,
    ),
    ARSensorDescription(
        key="router_connected_devices",
        # The total keeps the unique_id of the device
        unique_id_name="Own Connected Devices",
        **_OWN,
    ),
)

TRACKERS: tuple[ARTrackerDescription, ...] = (
    ARTrackerDescription(
        key="client",
        translation_key="client",
        source=ARClientsSourceUniversal,
        data_fn=get_whole,
        # A client kept from an earlier read never brings its tracker back
        keys_fn=lambda clients: [
            mac for mac, client in clients.items() if client.reported
        ],
        new_key_fn=is_client_added,
        item_fn=lambda clients, mac: clients.get(mac),
        unique_id_fn=to_mac,
        device_info_fn=lambda _, via_device_id, mac, client: (
            get_client_device_info(via_device_id, mac, client)
        ),
        subentry_fn=get_client_subentry,
        value_fn=lambda client: client.online,
        ip_fn=_get_ip,
        hostname_fn=lambda client: client.name,
        option_attributes_fn=get_tracker_attributes,
        supported_fn=attrgetter("serves_itself"),
        entity_registry_enabled_default=False,
    ),
)
