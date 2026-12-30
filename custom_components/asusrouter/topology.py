"""AsusRouter AiMesh topology module."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from asusrouter.modules.aimesh import ARAiMeshNode
from asusrouter.tools.identifiers import MacAddress
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .helpers import is_client_device, to_identifier, to_version
from .ownership import get_device_info, get_owned_devices

if TYPE_CHECKING:
    from asusrouter.modules.firmware import ARFirmwareState

    from . import ARConfigEntry
    from .coordinator import ARCoordinator, ARTopologyCoordinator


@callback
def async_register_devices(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    nodes: Sequence[ARAiMeshNode],
    owned: Mapping[MacAddress, dr.DeviceEntry],
) -> dr.DeviceEntry:
    """Register the device and its AiMesh nodes, named after the topology."""

    bridge = config_entry.runtime_data.bridge
    registry = dr.async_get(hass)

    device = registry.async_get_or_create_from_info(
        config_entry_id=config_entry.entry_id,
        device_info=get_device_info(hass, config_entry, bridge),
    )
    for node in nodes:
        owned_device = owned.get(node.mac)
        if owned_device is not None:
            # Only the router knows the name of its node
            model, name = bridge.get_node_naming(node)
            registry.async_update_device(
                owned_device.id, model=model, name=name
            )
        # Each entry links its entities to a device of its own
        registry.async_get_or_create_from_info(
            config_entry_id=config_entry.entry_id,
            device_info=bridge.get_node_device_info(node, device.id),
        )

    return device


@callback
def async_remove_stale_devices(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    device: dr.DeviceEntry,
    nodes: Sequence[ARAiMeshNode],
) -> None:
    """Remove the devices of the nodes that left the AiMesh."""

    identifiers = {to_identifier(node.mac) for node in nodes}
    registry = dr.async_get(hass)

    for node_device in dr.async_entries_for_config_entry(
        registry, config_entry.entry_id
    ):
        # A client device of the router has no identifier of ours, a service
        # of the router is no node
        if (
            node_device.via_device_id == device.id
            and not is_client_device(node_device)
            and node_device.entry_type is not dr.DeviceEntryType.SERVICE
            and node_device.identifiers.isdisjoint(identifiers)
        ):
            registry.async_remove_device(node_device.id)


def _has_new_links(known: ARAiMeshNode | None, node: ARAiMeshNode) -> bool:
    """Check whether the node reports links it did not have at setup."""

    if known is None:
        return False

    return (node.backhaul is not None and known.backhaul is None) or any(
        # The traffic of a radio is read by its address
        band not in known.radios and (radio.mac_fh or radio.mac_ap) is not None
        for band, radio in node.radios.items()
    )


@callback
def async_sync_topology(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    coordinator: ARTopologyCoordinator,
) -> None:
    """Follow the AiMesh topology of the device."""

    # Listeners are called on failures too, with nothing new to follow
    if not coordinator.last_update_success:
        return

    runtime_data = config_entry.runtime_data
    nodes = runtime_data.bridge.get_nodes(coordinator.data)
    macs = frozenset(node.mac for node in nodes)

    # A node joined, left or came online, set every node up again
    if macs != runtime_data.mesh or any(
        _has_new_links(runtime_data.topology.get(node.mac), node)
        for node in nodes
        if node.mac in runtime_data.nodes
    ):
        hass.config_entries.async_schedule_reload(config_entry.entry_id)
        return

    async_register_devices(
        hass, config_entry, nodes, get_owned_devices(hass, config_entry, macs)
    )


@callback
def async_sync_firmware(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    coordinator: ARCoordinator[ARFirmwareState],
    device_id: str,
) -> None:
    """Follow the firmware of a device no topology follows."""

    # Listeners are called on failures too, with nothing new to follow
    if not coordinator.last_update_success:
        return

    version = to_version(config_entry.runtime_data.bridge.identity.firmware)
    if version is not None:
        dr.async_get(hass).async_update_device(device_id, sw_version=version)


def can_remove_device(
    config_entry: ARConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Check whether the device is a node no longer in the AiMesh."""

    # The device itself is never linked to another one
    return device.via_device_id is not None and not any(
        to_identifier(mac) in device.identifiers
        for mac in config_entry.runtime_data.mesh
    )
