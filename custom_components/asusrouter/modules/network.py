"""AsusRouter network module."""

from __future__ import annotations

from collections.abc import Callable
from operator import attrgetter
from typing import Any, NamedTuple

from asusrouter.modules.network import (
    ARNetworkAction,
    ARNetworkBackend,
    ARNetworkField,
    ARNetworkKey,
    ARNetworkSchedule,
    ARNetworkSourceUniversal,
    ARNetworkType,
)
from asusrouter.modules.wifi import ARWiFiMacFilterMode
from homeassistant.const import EntityCategory

from ..entity import ARBinarySensorDescription, ARSwitchDescription
from ..helpers import get_item, get_whole, to_option, to_str, to_value


class _Network(NamedTuple):
    """A network profile with its type."""

    type: ARNetworkType
    profile: dict[ARNetworkField, Any]


def _has_switch(key: ARNetworkKey) -> bool:
    """Whether a network gets a switch, by its key."""

    if key.index is None:
        return False
    # The main network of the legacy firmware has no slot and is switched by
    # its radio
    return key.backend is ARNetworkBackend.SDN or key.slot is not None


def _has_hidden_switch(key: ARNetworkKey) -> bool:
    """Whether a network gets a hidden switch, by its key."""

    # Every band of the legacy main network hides its own SSID
    return key.index is not None


def _get_networks(
    data: Any, has_switch: Callable[[ARNetworkKey], bool] = _has_switch
) -> dict[ARNetworkKey, _Network]:
    """Get the networks with a switch by their key."""

    networks: dict[ARNetworkKey, _Network] = {}
    if not isinstance(data, dict):
        return networks

    for network_type, profiles in data.items():
        # Changing the backhaul breaks the AiMesh
        if network_type is ARNetworkType.MAINBH:
            continue
        for key, profile in profiles.items():
            if isinstance(key, ARNetworkKey) and has_switch(key):
                networks[key] = _Network(network_type, profile)

    return networks


def _get_hidden_networks(data: Any) -> dict[ARNetworkKey, _Network]:
    """Get the networks with a hidden switch by their key."""

    return _get_networks(data, _has_hidden_switch)


def _get_label(key: ARNetworkKey) -> str:
    """Get the label of a network key."""

    if key.backend is ARNetworkBackend.SDN:
        return f"SDN {key.index}"
    # The legacy main network of a band has no slot
    if key.slot is None:
        return f"{key.index}"

    return f"{key.index}.{key.slot}"


def _get_name(network: _Network) -> str | None:
    """Get the SSID of a network."""

    return to_str(network.profile.get(ARNetworkField.SSID))


def _get_backhaul(data: Any) -> _Network | None:
    """Get the backhaul network, None when not reported."""

    profiles = get_item(data, ARNetworkType.MAINBH)
    if not profiles:
        return None

    return _Network(ARNetworkType.MAINBH, next(iter(profiles.values())))


def _get_attributes(network: _Network) -> dict[str, Any]:
    """Get the attributes of a network."""

    profile = network.profile

    return {
        "ap_isolate": profile.get(ARNetworkField.AP_ISOLATE),
        "bands": [
            band.value for band in profile.get(ARNetworkField.BANDS, [])
        ],
        "hidden": profile.get(ARNetworkField.HIDDEN),
        "lan_access": profile.get(ARNetworkField.LAN_ACCESS),
        "mac_filter_mode": to_value(
            profile.get(ARNetworkField.MAC_FILTER_MODE), ARWiFiMacFilterMode
        ),
        "schedule_mode": to_option(
            profile.get(ARNetworkField.SCHEDULE_MODE), ARNetworkSchedule
        ),
        "type": to_value(network.type, ARNetworkType),
        "wifi7": profile.get(ARNetworkField.WIFI7),
    }


def _get_action(state: bool, network: _Network) -> ARNetworkAction:
    """Get the action turning a network on or off."""

    return ARNetworkAction(
        handle=network.profile[ARNetworkField.HANDLE], state=state
    )


def _get_hidden_action(hidden: bool, network: _Network) -> ARNetworkAction:
    """Get the action hiding or showing the SSID of a network."""

    return ARNetworkAction(
        handle=network.profile[ARNetworkField.HANDLE], hidden=hidden
    )


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="backhaul_network",
        translation_key="backhaul_network",
        source=ARNetworkSourceUniversal,
        unique_id_name="Backhaul network",
        # The device reports its networks, not keyed by its MAC
        data_fn=_get_backhaul,
        value_fn=lambda network: network.profile.get(ARNetworkField.ENABLED),
        attributes_fn=_get_attributes,
        supported_fn=attrgetter("serves_itself"),
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="network",
        translation_key="network",
        source=ARNetworkSourceUniversal,
        data_fn=get_whole,
        keys_fn=_get_networks,
        item_fn=lambda data, key: _get_networks(data).get(key),
        unique_id_fn=lambda key: f"Network {_get_label(key)}",
        # The handle names the network until its SSID is read
        placeholders_fn=lambda key: {"name": _get_label(key)},
        value_fn=lambda network: network.profile.get(ARNetworkField.ENABLED),
        attributes_fn=_get_attributes,
        name_fn=_get_name,
        action_fn=_get_action,
        remove_missing=True,
        supported_fn=attrgetter("serves_itself"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    ARSwitchDescription(
        key="network_hidden",
        translation_key="network_hidden",
        source=ARNetworkSourceUniversal,
        data_fn=get_whole,
        keys_fn=_get_hidden_networks,
        item_fn=lambda data, key: _get_hidden_networks(data).get(key),
        unique_id_fn=lambda key: f"Network {_get_label(key)} hidden",
        placeholders_fn=lambda key: {"name": _get_label(key)},
        value_fn=lambda network: network.profile.get(ARNetworkField.HIDDEN),
        name_fn=_get_name,
        action_fn=_get_hidden_action,
        remove_missing=True,
        supported_fn=attrgetter("serves_itself"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)
