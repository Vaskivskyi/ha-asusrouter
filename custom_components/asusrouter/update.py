"""AsusRouter update module."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from asusrouter import AsusRouterError
from asusrouter.modules.action import ARAction
from asusrouter.modules.firmware.action import ARFirmwareNoteAction
from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .const import DOMAIN
from .entity import AREntity, ARUpdateDescription, async_setup_entities
from .helpers import to_markdown
from .install import INSTALL_TIMEOUT, POLL_INTERVAL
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
        # Set while the router installs the update on this node or AI board
        self._installing_node = False
        self._installing_version: str | None = None

    @property
    def _installable(self) -> bool:
        """Return whether the device can install the update."""

        description = self.entity_description
        if description.installable_fn is None or not (
            description.installable_fn(
                self.coordinator.config_entry.runtime_data.bridge
            )
        ):
            return False

        # A restarting node is offline, so its update is not offered
        return (
            description.installable_data_fn is None
            or self._installing_node
            or description.installable_data_fn(
                self.coordinator.data, self._mac
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Follow the progress of the installation."""

        # Kept while the board restarts, it reports none then
        if self._installing_node and (
            progress := self._read(self.entity_description.install_progress_fn)
        ):
            self._attr_update_percentage = progress
        super()._handle_coordinator_update()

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

        # No longer offered once installed, before the new version is reported
        return self._installing_version or self._read(
            self.entity_description.latest_fn
        )

    @property
    def supported_features(self) -> UpdateEntityFeature:
        """Return the features the update supports."""

        features = UpdateEntityFeature(0)
        if (
            self.entity_description.release_notes_fn is not None
            or self.entity_description.release_notes_action_fn is not None
        ):
            features |= UpdateEntityFeature.RELEASE_NOTES
        if self.entity_description.install_progress_fn is not None:
            features |= UpdateEntityFeature.PROGRESS
        if self._installable:
            # Without a percentage to report, `PROGRESS` would only show
            # the update as being prepared
            features |= UpdateEntityFeature.INSTALL
        return features

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install the update on this device only."""

        description = self.entity_description
        if description.install_command is not None:
            await self._async_install_firmware(description.install_command)
        elif description.install_action_fn is not None:
            await self._async_install_node(
                description.install_action_fn(self._mac)
            )

    async def _async_install_node(self, action: ARAction) -> None:
        """Install the update through the router and wait for its version."""

        if self.coordinator.config_entry.runtime_data.bridge.installing:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="firmware_installing",
            )

        description = self.entity_description
        failed_fn = description.install_failed_fn
        version = self.installed_version
        self._installing_version = self.latest_version
        self._installing_node = True
        self._attr_in_progress = True
        self._attr_update_percentage = None
        if description.install_progress_fn is not None:
            # Shown at once, the router takes seconds to start
            self.async_write_ha_state()
        try:
            # The data can have the failure of an earlier installation
            await self._async_run_action(action, refresh=failed_fn is not None)

            loop = asyncio.get_running_loop()
            deadline = loop.time() + INSTALL_TIMEOUT.total_seconds()
            while loop.time() < deadline:
                # The coordinator keeps reading the version from the router
                await asyncio.sleep(POLL_INTERVAL.total_seconds())
                if self.removed or self.installed_version not in (
                    None,
                    version,
                ):
                    return
                if failed_fn is not None and self._read(failed_fn):
                    break
        finally:
            self._installing_node = False
            self._installing_version = None
            self._attr_in_progress = False

        if failed_fn is not None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="firmware_board_not_installed",
            )
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="firmware_node_timeout",
        )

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
