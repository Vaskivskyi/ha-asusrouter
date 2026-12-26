"""AsusRouter clients module."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientsSourceUniversal,
    summarize_client_group,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
)

from .const import DOMAIN
from .helpers import (
    get_device_macs,
    get_monitored,
    is_client_device,
    is_monitored_subentry,
    to_identifier,
    to_mac,
)

if TYPE_CHECKING:
    from . import ARConfigEntry
    from .coordinator import ARCoordinator


def get_client_device_info(
    via_device_id: str | None, key: Any, client: ARClient | None
) -> DeviceInfo:
    """Get the device of a client, linked to the device reporting it."""

    client_mac = to_mac(key)
    return DeviceInfo(
        connections={(CONNECTION_NETWORK_MAC, client_mac)},
        name=(client.name if client is not None else None) or client_mac,
        via_device_id=via_device_id,
    )


def get_client_link(
    hass: HomeAssistant, config_entry: ARConfigEntry, mac: str
) -> str | None:
    """Get the device a known client is linked to."""

    device = dr.async_get(hass).async_get_device_by_connection(
        (CONNECTION_NETWORK_MAC, mac), config_entry.entry_id
    )
    return None if device is None else device.via_device_id


def _get_reported(config_entry: ARConfigEntry) -> set[str] | None:
    """Get the MACs of the reported clients, None when not read."""

    coordinator = config_entry.runtime_data.coordinators.get(
        ARClientsSourceUniversal
    )
    if (
        coordinator is None
        or not coordinator.last_update_success
        or not coordinator.data
    ):
        return None

    # An empty list is no proof that every client is gone
    return {
        to_mac(mac)
        for mac, client in coordinator.data.items()
        if client.reported
    } or None


def _get_client_mac(unique_id: str, prefix: str) -> str | None:
    """Get the client MAC of an entity of a client, None for another one."""

    if not unique_id.startswith(prefix):
        return None

    # The client MAC follows the device MAC, a suffix names the entity
    candidate = unique_id[len(prefix) :].partition("_")[0]
    mac = MacAddress.from_value_safe(candidate)
    return None if mac is None else to_mac(mac)


def get_client_entries(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> dict[str, list[er.RegistryEntry]]:
    """Get the registry entries of the entities of every client."""

    mac = config_entry.runtime_data.bridge.identity.mac
    if mac is None:
        return {}

    prefix = f"{to_mac(mac)}_"
    clients: dict[str, list[er.RegistryEntry]] = {}
    for entry in er.async_entries_for_config_entry(
        er.async_get(hass), config_entry.entry_id
    ):
        if (
            client_mac := _get_client_mac(entry.unique_id, prefix)
        ) is not None:
            clients.setdefault(client_mac, []).append(entry)

    return clients


def _get_name(
    clients: dict[MacAddress, ARClient], macs: Iterable[MacAddress]
) -> str | None:
    """Get the first name the device reports for the MACs of a client."""

    return next(
        (
            client.name
            for mac in macs
            if (client := clients.get(mac)) is not None and client.name
        ),
        None,
    )


@callback
def async_sync_clients(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    coordinator: ARCoordinator[Any],
    router_id: str,
) -> None:
    """Follow the names of the clients and the AiMesh nodes they are on."""

    # Listeners are called on failures too, with nothing new to follow
    if not coordinator.last_update_success or not coordinator.data:
        return

    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(
        registry, config_entry.entry_id
    ):
        if not is_client_device(device):
            continue

        macs = [
            MacAddress.from_value(mac)
            for mac in sorted(get_device_macs(device))
        ]
        # A monitored client is named by its subentry
        if not is_monitored_subentry(config_entry, device.config_subentry_id):
            name = _get_name(coordinator.data, macs)
            if name is not None and name != device.name:
                registry.async_update_device(device.id, name=name)

        client = summarize_client_group(coordinator.data, macs).client
        connection = None if client is None else client.connection
        node = None if connection is None else connection.node
        # An offline client keeps its last node
        if node is None and device.via_device_id is not None:
            continue

        node_device = (
            None
            if node is None
            else registry.async_get_device_by_identifier(
                to_identifier(node), config_entry.entry_id
            )
        )
        via_device_id = router_id if node_device is None else node_device.id
        if via_device_id != device.via_device_id:
            registry.async_update_device(
                device.id, via_device_id=via_device_id
            )


@callback
def async_clean_up_clients(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> None:
    """Remove the clients no longer reported, but the monitored ones."""

    if (reported := _get_reported(config_entry)) is None:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="clients_unread"
        )

    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    kept = reported | get_monitored(config_entry).keys()
    for client_mac, entries in get_client_entries(hass, config_entry).items():
        if client_mac not in kept:
            for entry in entries:
                entity_registry.async_remove(entry.entity_id)

    # A device can be left without any entity
    for device in dr.async_entries_for_config_entry(
        device_registry, config_entry.entry_id
    ):
        if (
            is_client_device(device)
            and not is_monitored_subentry(
                config_entry, device.config_subentry_id
            )
            and (macs := get_device_macs(device))
            and macs.isdisjoint(kept)
        ):
            device_registry.async_remove_device(device.id)


def can_remove_client(
    config_entry: ARConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Check whether a client device is no longer reported."""

    # Its subentry owns the device of a monitored client
    if is_monitored_subentry(config_entry, device.config_subentry_id):
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="monitored_client"
        )

    reported = _get_reported(config_entry)
    if reported is None:
        return False

    return all(
        connection[1] not in reported
        for connection in device.connections
        if connection[0] == CONNECTION_NETWORK_MAC
    )
