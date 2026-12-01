"""AsusRouter clients module."""

from __future__ import annotations

from operator import attrgetter
from typing import Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsCountSourceUniversal,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import EntityCategory

from ..clients import async_clean_up_clients, get_client_device_info
from ..entity import (
    ARButtonDescription,
    AREventDescription,
    ARSensorDescription,
    ARTrackerDescription,
)
from ..helpers import get_filled, get_whole, to_mac, to_option, to_str


def _get_ip(client: ARClient) -> str | None:
    """Get the IP address of a connected client."""

    connection = client.connection
    return None if connection is None else to_str(connection.ip)


def _is_online(client: ARClient | None) -> bool:
    """Check whether a client is reported online."""

    return client is not None and client.online


def _get_new(
    previous: dict[MacAddress, ARClient], current: dict[MacAddress, ARClient]
) -> list[ARClient]:
    """Get the clients online for the first time."""

    return [
        client
        for mac, client in current.items()
        if mac not in previous and client.online
    ]


def _get_connected(
    previous: dict[MacAddress, ARClient], current: dict[MacAddress, ARClient]
) -> list[ARClient]:
    """Get the clients which came online."""

    return [
        client
        for mac, client in current.items()
        if client.online and not _is_online(previous.get(mac))
    ]


def _get_disconnected(
    previous: dict[MacAddress, ARClient], current: dict[MacAddress, ARClient]
) -> list[ARClient]:
    """Get the clients which went offline, the last known one when gone."""

    return [
        current.get(mac, client)
        for mac, client in previous.items()
        if client.online and not _is_online(current.get(mac))
    ]


def _get_event_attributes(client: ARClient) -> dict[str, Any]:
    """Get the attributes of an event of a client."""

    connection = client.connection
    if connection is None:
        connection = ARClientConnection()

    return {
        "mac": to_mac(client.mac),
        "ip": to_str(connection.ip),
        "name": client.name,
        "connection_type": to_option(connection.type, ARConnectionType),
        "node": None if connection.node is None else to_mac(connection.node),
        "guest": connection.guest,
        "connected_since": connection.connected_since,
    }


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
        changes_fn=_get_new,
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
        changes_fn=_get_connected,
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
        changes_fn=_get_disconnected,
        event_attributes_fn=_get_event_attributes,
        supported_fn=attrgetter("serves_itself"),
        entity_registry_enabled_default=False,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="connected_devices",
        translation_key="connected_devices",
        source=ARClientsCountSourceUniversal,
        unique_id_name="Connected Devices",
        # The device reports the clients of every node it serves
        data_fn=get_filled,
        value_fn=lambda counts: sum(counts.values()),
        supported_fn=attrgetter("serves_itself"),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

TRACKERS: tuple[ARTrackerDescription, ...] = (
    ARTrackerDescription(
        key="client",
        translation_key="client",
        source=ARClientsSourceUniversal,
        data_fn=get_whole,
        keys_fn=lambda clients: clients,
        item_fn=lambda clients, mac: clients.get(mac),
        unique_id_fn=to_mac,
        device_info_fn=get_client_device_info,
        value_fn=lambda client: client.online,
        ip_fn=_get_ip,
        hostname_fn=lambda client: client.name,
        supported_fn=attrgetter("serves_itself"),
        entity_registry_enabled_default=False,
    ),
)
