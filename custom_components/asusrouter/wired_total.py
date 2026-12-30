"""AsusRouter wired total module."""

from __future__ import annotations

import logging
from typing import Any

from asusrouter.modules.traffic import ARTrafficWiredTotal
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_STORAGE_VERSION = 1

# Bytes of the disconnected ports in the saved total
_KEY_LOST = "lost"


def _get_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Get the storage of the wired total of an entry."""

    return Store(hass, _STORAGE_VERSION, f"{DOMAIN}.wired_total.{entry_id}")


class ARWiredTotalStore:
    """Wired total of a device, saved across restarts."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, total: ARTrafficWiredTotal
    ) -> None:
        """Initialize the store."""

        self._store = _get_store(hass, entry_id)
        self.total = total
        self._saved_lost = self._lost

    @property
    def _lost(self) -> Any:
        """Get a copy of the bytes missing from the raw total."""

        return self.total.to_dict()[_KEY_LOST]

    async def async_save(self) -> None:
        """Save the total."""

        self._saved_lost = self._lost
        await self._store.async_save(self.total.to_dict())

    async def async_save_changes(self) -> None:
        """Save the total when a port disconnected or returned."""

        # The counters change with every read, too often to save them
        if self._lost != self._saved_lost:
            await self.async_save()


async def async_load_wired_total(
    hass: HomeAssistant, entry_id: str
) -> ARWiredTotalStore:
    """Load the saved wired total, a new one if there is none."""

    data = await _get_store(hass, entry_id).async_load()
    total = ARTrafficWiredTotal()
    if data is not None:
        try:
            total = ARTrafficWiredTotal.from_dict(data)
        except AttributeError, KeyError, TypeError, ValueError:
            _LOGGER.warning("Cannot read the saved wired total, starting over")
    return ARWiredTotalStore(hass, entry_id, total)


async def async_remove_wired_total(hass: HomeAssistant, entry_id: str) -> None:
    """Remove the saved wired total."""

    await _get_store(hass, entry_id).async_remove()
