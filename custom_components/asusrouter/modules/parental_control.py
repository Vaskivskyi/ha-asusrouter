"""AsusRouter parental control module."""

from __future__ import annotations

from operator import attrgetter

from asusrouter.modules.parental_control import (
    ARBlockAllAction,
    ARBlockAllSourceUniversal,
    ARParentalControlAction,
    ARParentalControlCommand,
    ARParentalControlField,
    ARParentalControlSourceUniversal,
)
from homeassistant.const import EntityCategory

from ..entity import ARSwitchDescription
from ..helpers import get_filled

SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="block_internet",
        translation_key="block_internet",
        source=ARBlockAllSourceUniversal,
        unique_id_name="Block Internet",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARParentalControlField.BLOCK_ALL),
        action_fn=lambda state, _: ARBlockAllAction(state=state),
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
    ),
    ARSwitchDescription(
        key="parental_control",
        translation_key="parental_control",
        source=ARParentalControlSourceUniversal,
        unique_id_name="Parental control",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARParentalControlField.STATE),
        action_fn=lambda state, _: ARParentalControlAction(
            command=ARParentalControlCommand.STATE, state=state
        ),
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)
