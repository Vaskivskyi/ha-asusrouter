"""AsusRouter LED module."""

from __future__ import annotations

from asusrouter.modules.led import (
    ARLedAction,
    ARLedField,
    ARLedSourceUniversal,
)
from homeassistant.const import EntityCategory

from ..entity import ARLightDescription
from ..helpers import get_whole

LIGHTS: tuple[ARLightDescription, ...] = (
    ARLightDescription(
        key="led",
        translation_key="led",
        source=ARLedSourceUniversal,
        unique_id_name="LED",
        data_fn=get_whole,
        value_fn=lambda data: data.get(ARLedField.STATE),
        action_fn=lambda state, _: ARLedAction(state=state),
        entity_category=EntityCategory.CONFIG,
    ),
)
