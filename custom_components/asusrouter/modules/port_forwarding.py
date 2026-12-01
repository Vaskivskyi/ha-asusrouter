"""AsusRouter port forwarding module."""

from __future__ import annotations

from operator import attrgetter

from asusrouter.modules.port_forwarding import (
    ARPortForwardingAction,
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingSourceUniversal,
)
from homeassistant.const import EntityCategory

from ..entity import ARSwitchDescription
from ..helpers import get_filled

SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="port_forwarding",
        translation_key="port_forwarding",
        source=ARPortForwardingSourceUniversal,
        unique_id_name="Port forwarding",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARPortForwardingField.STATE),
        action_fn=lambda state, _: ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=state
        ),
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)
