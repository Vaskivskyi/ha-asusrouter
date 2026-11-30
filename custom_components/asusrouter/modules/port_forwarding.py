"""AsusRouter port forwarding module."""

from __future__ import annotations

from operator import attrgetter
from typing import Any

from asusrouter.modules.port_forwarding import (
    ARPortForwardingAction,
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingProtocol,
    ARPortForwardingSourceUniversal,
)
from homeassistant.const import EntityCategory

from ..entity import ARSwitchDescription
from ..helpers import get_filled, to_str, to_value


def _get_rule(rule: dict[ARPortForwardingField, Any]) -> dict[str, Any]:
    """Get a rule as plain values."""

    return {
        "external_port": rule.get(ARPortForwardingField.EXTERNAL_PORT),
        "internal_ip": to_str(rule.get(ARPortForwardingField.INTERNAL_IP)),
        "internal_port": rule.get(ARPortForwardingField.INTERNAL_PORT),
        "name": rule.get(ARPortForwardingField.NAME),
        "protocol": to_value(
            rule.get(ARPortForwardingField.PROTOCOL), ARPortForwardingProtocol
        ),
        "protocol_number": rule.get(ARPortForwardingField.PROTOCOL_NUMBER),
        "source_ip": to_str(rule.get(ARPortForwardingField.SOURCE_IP)),
        "wan_unit": rule.get(ARPortForwardingField.WAN_UNIT),
    }


SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="port_forwarding",
        translation_key="port_forwarding",
        source=ARPortForwardingSourceUniversal,
        unique_id_name="Port forwarding",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARPortForwardingField.STATE),
        attributes_fn=lambda data: {
            "rules": [
                _get_rule(rule)
                for rule in data.get(ARPortForwardingField.RULES, [])
            ]
        },
        action_fn=lambda state, _: ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=state
        ),
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)
