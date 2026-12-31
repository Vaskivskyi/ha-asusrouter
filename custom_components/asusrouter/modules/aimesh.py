"""AsusRouter AiMesh module."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from operator import attrgetter
from typing import Any

from asusrouter.modules.aimesh import (
    ARAiMeshAction,
    ARAiMeshCommand,
    ARAiMeshFeature,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshRadioAction,
    ARAiMeshRole,
    ARAiMeshSourceUniversal,
    ARAiMeshTopology,
)
from asusrouter.modules.firmware.action import (
    ARFirmwareNodeInstallAction,
    ARFirmwareNoteAction,
)
from asusrouter.modules.firmware.support import firmware_install_all_supported
from asusrouter.modules.ports import ARPortSpeed
from asusrouter.modules.wifi import ARWiFiBand
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.button import ButtonDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.components.update import UpdateDeviceClass
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
)

from ..entity import (
    ARBinarySensorDescription,
    ARButtonDescription,
    AREventDescription,
    ARSensorDescription,
    ARSwitchDescription,
    ARUpdateDescription,
)
from ..helpers import (
    BAND_LABELS,
    WIRELESS_OPTIONS,
    get_connected,
    get_disconnected,
    get_new,
    get_whole,
    get_wireless_option,
    to_mac,
    to_str,
    to_version,
)

# Every AiMesh entity is read from the topology of the router
_MESH: dict[str, Any] = {
    "source": ARAiMeshSourceUniversal,
    "supported_fn": attrgetter("serves_mesh"),
}
_NODE: dict[str, Any] = {
    **_MESH,
    "node_source": lambda _: ARAiMeshSourceUniversal,
    "covers_mesh": True,
}


_BACKHAUL_OPTIONS = [
    *(
        medium.value
        for medium in ARAiMeshMedium
        if medium not in (ARAiMeshMedium.UNKNOWN, ARAiMeshMedium.WIRELESS)
    ),
    *WIRELESS_OPTIONS,
]


def _get_aimesh_attributes(topology: ARAiMeshTopology) -> dict[str, Any]:
    """Get the AiMesh attributes of the topology."""

    return {"total": len(topology.nodes)}


def _get_backhaul(node: ARAiMeshNode) -> str | None:
    """Get the backhaul of the node, None when not a known option."""

    backhaul = node.backhaul
    if backhaul is None:
        return None
    if backhaul.medium is not ARAiMeshMedium.WIRELESS:
        value = backhaul.medium.value
    elif backhaul.band is None:
        return None
    else:
        value = get_wireless_option(backhaul.band)

    return value if value in _BACKHAUL_OPTIONS else None


def _get_backhaul_attributes(node: ARAiMeshNode) -> dict[str, Any]:
    """Get the backhaul attributes of the node."""

    backhaul = node.backhaul
    parent = None if backhaul is None else backhaul.mac_parent

    return {"parent": None if parent is None else to_mac(parent)}


def _get_event_attributes(node: ARAiMeshNode) -> dict[str, Any]:
    """Get the attributes of an event of a node."""

    # An alias never set by the user is reported as the node MAC
    alias = node.alias if isinstance(node.alias, str) else None

    return {
        "mac": to_mac(node.mac),
        "ip_address": to_str(node.ip),
        "name": alias,
        "model": node.model_display or node.model,
    }


def _on_nodes(
    changes_fn: Callable[[Mapping[Any, Any], Mapping[Any, Any]], list[Any]],
) -> Callable[[ARAiMeshTopology, ARAiMeshTopology], list[Any]]:
    """Compare the nodes of two topologies."""

    return lambda previous, current: changes_fn(previous.nodes, current.nodes)


def _get_link_rate(node: ARAiMeshNode) -> int | None:
    """Get the backhaul link rate of the node in Mbit/s."""

    backhaul = node.backhaul
    if backhaul is None or backhaul.link_rate is ARPortSpeed.UNKNOWN:
        return None

    return backhaul.link_rate.value


def _get_link_rate_attributes(node: ARAiMeshNode) -> dict[str, Any]:
    """Get the wired backhaul attributes of the node."""

    return {"port": None if node.backhaul is None else node.backhaul.port}


def _get_rssi(node: ARAiMeshNode) -> int | None:
    """Get the backhaul signal strength of the node."""

    return None if node.backhaul is None else node.backhaul.rssi


def _has_link_rate(node: ARAiMeshNode) -> bool:
    """Check whether the node is online over a backhaul with a link rate."""

    return node.online and _get_link_rate(node) is not None


def _has_rssi(node: ARAiMeshNode) -> bool:
    """Check whether the node is online over a wireless backhaul."""

    backhaul = node.backhaul
    return (
        node.online
        and backhaul is not None
        and backhaul.medium is ARAiMeshMedium.WIRELESS
    )


def _is_online(node: ARAiMeshNode) -> bool:
    """Check whether the node is online."""

    return node.online


def _can_run(feature: ARAiMeshFeature) -> Callable[[ARAiMeshNode], bool]:
    """Check whether a node reports it can run a command."""

    return lambda node: (
        node.role is ARAiMeshRole.NODE and feature in node.features
    )


def _any_can_run(
    feature: ARAiMeshFeature,
) -> Callable[[ARAiMeshTopology], bool]:
    """Check whether any node of the mesh can run a command."""

    can_run = _can_run(feature)
    return lambda topology: any(map(can_run, topology.nodes.values()))


def _for_node(command: ARAiMeshCommand) -> Callable[[Any], ARAiMeshAction]:
    """Build the action running a command on the node of the data."""

    return lambda node: ARAiMeshAction(command=command, nodes=(node.mac,))


def _for_nodes(command: ARAiMeshCommand) -> Callable[[Any], ARAiMeshAction]:
    """Build the action running a command on every node able to."""

    return lambda _: ARAiMeshAction(command=command)


def _get_radio_switch(band: ARWiFiBand, label: str) -> ARSwitchDescription:
    """Get the description of the switch of a radio of a node."""

    def _get_state(node: ARAiMeshNode) -> bool | None:
        """Get the state of the radio, None while not reported."""

        radio = node.get_switchable_radio(band)
        return None if radio is None else radio.state

    return ARSwitchDescription(
        key=f"node_wifi_{band.value}",
        translation_key=f"wifi_{band.value}",
        # The same entity a node gets from its own entry
        unique_id_name=f"Wireless {label}",
        value_fn=_get_state,
        action_fn=lambda state, node: ARAiMeshRadioAction(
            node=node.mac, band=band, state=state
        ),
        exists_fn=lambda node: node.can_switch_radio(band),
        available_fn=lambda node: node.online and _get_state(node) is not None,
        # The router switches its own radios
        on_device=False,
        entity_category=EntityCategory.CONFIG,
        **_MESH,
        node_source=lambda _: ARAiMeshSourceUniversal,
    )


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="connected",
        translation_key="connected",
        unique_id_name="Connected",
        value_fn=_is_online,
        # The router is online whenever its topology is read
        on_device=False,
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        **_NODE,
    ),
)

BUTTONS: tuple[ARButtonDescription, ...] = (
    ARButtonDescription(
        key="node_reboot",
        translation_key="node_reboot",
        unique_id_name="Reboot node",
        action_fn=_for_node(ARAiMeshCommand.REBOOT),
        exists_fn=_can_run(ARAiMeshFeature.MANUAL_REBOOT),
        available_fn=_is_online,
        # Never the router: its own reboot is a service button
        on_device=False,
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        **_NODE,
    ),
    ARButtonDescription(
        key="node_reconnect",
        translation_key="node_reconnect",
        unique_id_name="Reconnect node",
        action_fn=_for_node(ARAiMeshCommand.RECONNECT),
        exists_fn=_can_run(ARAiMeshFeature.MANUAL_RECONN),
        available_fn=_is_online,
        on_device=False,
        entity_category=EntityCategory.CONFIG,
        **_NODE,
    ),
    ARButtonDescription(
        key="reboot_nodes",
        translation_key="reboot_nodes",
        unique_id_name="Reboot nodes",
        action_fn=_for_nodes(ARAiMeshCommand.REBOOT),
        data_fn=get_whole,
        exists_fn=_any_can_run(ARAiMeshFeature.MANUAL_REBOOT),
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        **_MESH,
    ),
    ARButtonDescription(
        key="reconnect_nodes",
        translation_key="reconnect_nodes",
        unique_id_name="Reconnect nodes",
        action_fn=_for_nodes(ARAiMeshCommand.RECONNECT),
        data_fn=get_whole,
        exists_fn=_any_can_run(ARAiMeshFeature.MANUAL_RECONN),
        entity_category=EntityCategory.CONFIG,
        **_MESH,
    ),
)

EVENTS: tuple[AREventDescription, ...] = (
    AREventDescription(
        key="new_node",
        translation_key="new_node",
        unique_id_name="New AiMesh node",
        event_types=["new"],
        data_fn=get_whole,
        changes_fn=_on_nodes(get_new),
        event_attributes_fn=_get_event_attributes,
        **_MESH,
    ),
    AREventDescription(
        key="node_connected",
        translation_key="node_connected",
        unique_id_name="AiMesh node connected",
        event_types=["connected"],
        data_fn=get_whole,
        changes_fn=_on_nodes(get_connected),
        event_attributes_fn=_get_event_attributes,
        **_MESH,
    ),
    AREventDescription(
        key="node_disconnected",
        translation_key="node_disconnected",
        unique_id_name="AiMesh node disconnected",
        event_types=["disconnected"],
        data_fn=get_whole,
        changes_fn=_on_nodes(get_disconnected),
        event_attributes_fn=_get_event_attributes,
        **_MESH,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="aimesh",
        translation_key="aimesh",
        unique_id_name="AiMesh",
        data_fn=get_whole,
        value_fn=attrgetter("online"),
        attributes_fn=_get_aimesh_attributes,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_MESH,
    ),
    ARSensorDescription(
        key="backhaul",
        translation_key="backhaul",
        unique_id_name="Backhaul",
        value_fn=_get_backhaul,
        attributes_fn=_get_backhaul_attributes,
        # An offline node has no backhaul
        available_fn=_is_online,
        # The router has no backhaul
        on_device=False,
        device_class=SensorDeviceClass.ENUM,
        options=_BACKHAUL_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_NODE,
    ),
    ARSensorDescription(
        key="backhaul_link_rate",
        translation_key="backhaul_link_rate",
        unique_id_name="Backhaul link rate",
        value_fn=_get_link_rate,
        attributes_fn=_get_link_rate_attributes,
        # Only a wired backhaul reports its link rate
        available_fn=_has_link_rate,
        on_device=False,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_NODE,
    ),
    ARSensorDescription(
        key="backhaul_rssi",
        translation_key="backhaul_rssi",
        unique_id_name="Backhaul RSSI",
        value_fn=_get_rssi,
        # Only a wireless backhaul reports its signal
        available_fn=_has_rssi,
        on_device=False,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_NODE,
    ),
    ARSensorDescription(
        key="ip_address",
        translation_key="ip_address",
        unique_id_name="IP address",
        value_fn=lambda node: to_str(node.ip),
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_NODE,
    ),
)

SWITCHES: tuple[ARSwitchDescription, ...] = tuple(
    _get_radio_switch(band, label) for band, label in BAND_LABELS.items()
)

UPDATES: tuple[ARUpdateDescription, ...] = (
    ARUpdateDescription(
        key="aimesh_firmware",
        translation_key="firmware",
        # The same entity a node gets from its own entry
        unique_id_name="Firmware update",
        value_fn=lambda node: to_version(node.firmware),
        latest_fn=lambda node: to_version(node.latest),
        release_notes_action_fn=lambda mac: ARFirmwareNoteAction(node=mac),
        install_action_fn=lambda mac: ARFirmwareNodeInstallAction(node=mac),
        installable_fn=lambda bridge: firmware_install_all_supported(
            bridge.identity
        ),
        # The router can only update all its nodes at once
        installable_data_fn=lambda topology, mac: topology.is_only_update(mac),
        # The router reads its own firmware
        on_device=False,
        device_class=UpdateDeviceClass.FIRMWARE,
        **_MESH,
        node_source=lambda _: ARAiMeshSourceUniversal,
    ),
)
