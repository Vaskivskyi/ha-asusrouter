"""AsusRouter binary sensor module."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import ARBinarySensorDescription, AREntity, async_setup_entities
from .modules import BINARY_SENSORS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter binary sensors."""

    async_setup_entities(
        config_entry, BINARY_SENSORS, ARBinarySensor, async_add_entities
    )


class ARBinarySensor(AREntity, BinarySensorEntity):
    """AsusRouter binary sensor."""

    entity_description: ARBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return the sensor state."""

        if (bridge_fn := self.entity_description.bridge_fn) is not None:
            return bridge_fn(self.coordinator.config_entry.runtime_data.bridge)

        value: bool | None = self._value
        return value
