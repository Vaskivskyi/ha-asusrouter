"""AsusRouter button module."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import ARButtonDescription, AREntity, async_setup_entities
from .modules import BUTTONS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter buttons."""

    async_setup_entities(config_entry, BUTTONS, ARButton, async_add_entities)


class ARButton(AREntity, ButtonEntity):
    """AsusRouter button."""

    entity_description: ARButtonDescription

    async def async_press(self) -> None:
        """Run the action of the button."""

        description = self.entity_description
        if description.press_fn is not None:
            description.press_fn(self.hass, self.coordinator.config_entry)
            return

        if description.install_command is not None:
            await self._async_install_firmware(description.install_command)
            return

        if description.run_fn is not None:
            await description.run_fn(self.coordinator)
            return

        if description.action_fn is not None:
            # A restart leaves nothing to read back right away
            await self._async_run_action(
                description.action_fn(self._device_data), refresh=False
            )
