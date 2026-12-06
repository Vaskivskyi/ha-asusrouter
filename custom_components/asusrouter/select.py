"""AsusRouter select module."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import AREntity, ARSelectDescription, async_setup_entities
from .modules import SELECTS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter selects."""

    async_setup_entities(config_entry, SELECTS, ARSelect, async_add_entities)


class ARSelect(AREntity, SelectEntity):
    """AsusRouter select."""

    entity_description: ARSelectDescription

    @property
    def current_option(self) -> str | None:
        """Return the selected option."""

        option: str | None = self._value
        return option

    async def async_select_option(self, option: str) -> None:
        """Select an option."""

        await self._async_run_action(
            self.entity_description.select_fn(option, self._device_data)
        )
