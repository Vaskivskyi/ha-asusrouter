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

    @property
    def options(self) -> list[str]:
        """Return the options, the ones of the data when it has them."""

        options_fn = self.entity_description.options_fn
        if options_fn is None:
            return super().options
        return list(self._read(options_fn) or ())

    async def async_select_option(self, option: str) -> None:
        """Select an option."""

        description = self.entity_description
        if description.run_fn is not None:
            await description.run_fn(self.coordinator, option)
        if description.select_fn is not None:
            await self._async_run_action(
                description.select_fn(option, self._device_data)
            )
