"""AsusRouter event module."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import AREntity, AREventDescription, async_setup_entities
from .modules import EVENTS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter events."""

    async_setup_entities(config_entry, EVENTS, AREvent, async_add_entities)


class AREvent(AREntity, EventEntity):
    """AsusRouter event fired on changes between two reads."""

    entity_description: AREventDescription

    # The data of the last read compared, None before the first one
    _previous: Any = None

    async def async_added_to_hass(self) -> None:
        """Start from the data read so far, nothing to fire for it."""

        await super().async_added_to_hass()

        self._previous = self._read_data()

    def _read_data(self) -> Any:
        """Read the data to compare, None when the last read failed."""

        if not self.coordinator.last_update_success:
            return None

        return self._device_data

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fire an event for every item changed since the previous read."""

        # A failed or empty read is no proof that anything changed
        if (data := self._read_data()) is not None:
            description = self.entity_description
            if self._previous is not None:
                event_type = self.event_types[0]
                for item in description.changes_fn(self._previous, data):
                    self._trigger_event(
                        event_type, description.event_attributes_fn(item)
                    )
                    # Every event is written, not only the last one
                    self.async_write_ha_state()
            self._previous = data

        super()._handle_coordinator_update()
