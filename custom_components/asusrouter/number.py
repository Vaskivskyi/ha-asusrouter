"""AsusRouter number module."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import AREntity, ARNumberDescription, async_setup_entities
from .modules import NUMBERS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter numbers."""

    async_setup_entities(config_entry, NUMBERS, ARNumber, async_add_entities)


class ARNumber(AREntity, NumberEntity):
    """AsusRouter number."""

    entity_description: ARNumberDescription

    @property
    def native_value(self) -> float | None:
        """Return the value."""

        value: float | None = self._value
        return value

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""

        await self.entity_description.set_fn(self.coordinator, value)
