"""AsusRouter clients module."""

from __future__ import annotations

from operator import attrgetter

from asusrouter.modules.clients import (
    ARClient,
    ARClientsCountSourceUniversal,
    ARClientsSourceUniversal,
)
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import EntityCategory

from ..clients import async_clean_up_clients, get_client_device_info
from ..entity import (
    ARButtonDescription,
    ARSensorDescription,
    ARTrackerDescription,
)
from ..helpers import get_filled, get_whole, to_mac, to_str


def _get_ip(client: ARClient) -> str | None:
    """Get the IP address of a connected client."""

    connection = client.connection
    return None if connection is None else to_str(connection.ip)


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
