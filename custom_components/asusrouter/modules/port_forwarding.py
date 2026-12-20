"""AsusRouter port forwarding module."""

from __future__ import annotations

from operator import attrgetter
from typing import Any

from asusrouter.modules.port_forwarding import (
    ARPortForwardingAction,
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingRuleKey,
    ARPortForwardingSourceUniversal,
    read_external,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from ..const import DOMAIN
from ..entity import ARSensorDescription, ARSwitchDescription
from ..helpers import get_filled, get_item, get_whole, to_mac, to_str


def _get_device_info(
    mac: MacAddress, via_device_id: str | None, *_: Any
) -> DeviceInfo:
    """Get the device of the port forwarding, a service of the router."""

    return DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, f"{to_mac(mac)}_port_forwarding")},
        translation_key="port_forwarding",
        via_device_id=via_device_id,
    )


def _get_rules(data: Any) -> dict[ARPortForwardingRuleKey, Any]:
    """Get the rules by their keys, empty when not reported."""

    rules = get_item(data, ARPortForwardingField.RULES)
    return rules if isinstance(rules, dict) else {}


def _get_rule_name(rule: dict[ARPortForwardingField, Any]) -> str:
    """Get the name of a rule, its protocol and external port without one."""

    if name := rule.get(ARPortForwardingField.NAME):
        return str(name)
    protocol, external = read_external(rule)
    return f"{protocol} {external}"


SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="port_forwarding_rule",
        translation_key="port_forwarding_rule",
        source=ARPortForwardingSourceUniversal,
        unique_id_fn=lambda key: f"Port forwarding {key}",
        data_fn=get_whole,
        keys_fn=_get_rules,
        item_fn=lambda data, key: _get_rules(data).get(key),
        # The key names a rule until the rule is read
        placeholders_fn=lambda key: {"name": str(key)},
        name_fn=_get_rule_name,
        value_fn=lambda rule: to_str(
            rule.get(ARPortForwardingField.INTERNAL_IP)
        ),
        device_info_fn=_get_device_info,
        remove_missing=True,
        supported_fn=attrgetter("is_router"),
        entity_registry_enabled_default=False,
    ),
)

SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="port_forwarding",
        translation_key="port_forwarding",
        # Named by its device
        name=None,
        source=ARPortForwardingSourceUniversal,
        unique_id_name="Port forwarding",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARPortForwardingField.STATE),
        action_fn=lambda state, _: ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=state
        ),
        device_info_fn=_get_device_info,
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)
