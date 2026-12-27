"""AsusRouter update module."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from asusrouter import AsusRouterError
from asusrouter.modules.firmware.action import ARFirmwareNoteAction
from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .entity import AREntity, ARUpdateDescription, async_setup_entities
from .helpers import to_markdown
from .modules import UPDATES

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter updates."""

    async_setup_entities(config_entry, UPDATES, ARUpdate, async_add_entities)


class ARUpdate(AREntity, UpdateEntity):
    """AsusRouter update."""

    entity_description: ARUpdateDescription

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the update."""

        super().__init__(*args, **kwargs)

        # The requested release notes and the version they are of
        self._requested_notes: tuple[str | None, str] | None = None
        self._request_lock = asyncio.Lock()

    @property
    def _installable(self) -> bool:
        """Return whether the device can install the update."""

        installable_fn = self.entity_description.installable_fn
        return installable_fn is not None and installable_fn(
            self.coordinator.config_entry.runtime_data.bridge
        )

    @property
    def available(self) -> bool:
        """Return whether the device answers or installs the update."""

        bridge = self.coordinator.config_entry.runtime_data.bridge
        return (bridge.installing and self._installable) or super().available

    @property
    def installed_version(self) -> str | None:
        """Return the installed version."""

        version: str | None = self._value
        return version

    @property
    def latest_version(self) -> str | None:
        """Return the latest version."""

        return self._read(self.entity_description.latest_fn)

    @property
    def supported_features(self) -> UpdateEntityFeature:
        """Return the features the update supports."""

        features = UpdateEntityFeature(0)
        if (
            self.entity_description.release_notes_fn is not None
            or self.entity_description.release_notes_action_fn is not None
        ):
            features |= UpdateEntityFeature.RELEASE_NOTES
        if self._installable:
            # Without a percentage to report, `PROGRESS` would only show
            # the update as being prepared
            features |= UpdateEntityFeature.INSTALL
        return features

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install the update on this device only."""

        if (command := self.entity_description.install_command) is not None:
            await self._async_install_firmware(command)

    async def async_release_notes(self) -> str | None:
        """Return the release notes."""

        if (
            action_fn := self.entity_description.release_notes_action_fn
        ) is not None:
            async with self._request_lock:
                return await self._async_request_notes(action_fn(self._mac))

        return to_markdown(
            self._read(self.entity_description.release_notes_fn) or ()
        )

    async def _async_request_notes(
        self, action: ARFirmwareNoteAction
    ) -> str | None:
        """Request the release notes, once for each version."""

        version = self.latest_version
        if self._requested_notes and self._requested_notes[0] == version:
            return self._requested_notes[1]

        api = self.coordinator.config_entry.runtime_data.bridge.api
        try:
            result = await api.async_run_action(action)
        except AsusRouterError as ex:
            _LOGGER.debug("Cannot get the release notes: %s", ex)
            return None

        notes = to_markdown(result.lines)
        # Missing notes are requested again the next time
        if notes is not None:
            self._requested_notes = (version, notes)
        return notes
