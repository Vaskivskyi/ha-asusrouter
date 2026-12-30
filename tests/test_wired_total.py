"""Tests for the wired total module."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from asusrouter.modules.traffic import ARTrafficWiredTotal
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
import pytest

from custom_components.asusrouter.wired_total import (
    ARWiredTotalStore,
    async_load_wired_total,
    async_remove_wired_total,
)
from tests.helpers import ENTRY_ID

_TOTAL = 100
_PORT_DOWN = {"L1": False, "L2": True}
_PORT_UP = {"L1": True, "L2": True}


@pytest.fixture
async def hass(tmp_path: Path) -> AsyncIterator[HomeAssistant]:
    """Create a Home Assistant instance with its own storage."""

    instance = HomeAssistant(str(tmp_path))
    yield instance
    await instance.async_stop(force=True)


def _update(
    store: ARWiredTotalStore,
    wired: int,
    bridge: int,
    links: dict[str, bool] | None = None,
) -> int:
    """Take a sample of the counters and return the wired total."""

    counters = {"WIRED": {"rx": wired}, "BRIDGE": {"rx": bridge}}
    return store.total.update(counters, links)["WIRED"]["rx"]


async def _async_is_saved(hass: HomeAssistant) -> bool:
    """Check if there is a saved total."""

    storage = Path(hass.config.path(".storage"))
    return await asyncio.to_thread(
        lambda: storage.exists() and any(storage.iterdir())
    )


async def test_load_new(hass: HomeAssistant) -> None:
    """Test that an entry without a saved total starts a new one."""

    store = await async_load_wired_total(hass, ENTRY_ID)

    assert store.total.to_dict() == ARTrafficWiredTotal().to_dict()


@pytest.mark.parametrize("port_returns", [False, True])
async def test_restart_with_port_down(
    hass: HomeAssistant, port_returns: bool
) -> None:
    """Test that the total goes on after a restart with a port down."""

    store = await async_load_wired_total(hass, ENTRY_ID)
    _update(store, _TOTAL, 10)
    assert _update(store, 40, 11, _PORT_DOWN) == _TOTAL
    await store.async_save()

    restored = await async_load_wired_total(hass, ENTRY_ID)

    if port_returns:
        assert _update(restored, 101, 12, _PORT_UP) == _TOTAL + 1
    else:
        assert _update(restored, 41, 12, _PORT_DOWN) == _TOTAL + 1


@pytest.mark.parametrize(
    "data", [{}, {"last": 1, "lost": []}, {"last": {}, "lost": [1]}, []]
)
async def test_load_damaged(
    hass: HomeAssistant, data: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a damaged saved total does not stop the setup."""

    saved: Store[Any] = Store(hass, 1, f"asusrouter.wired_total.{ENTRY_ID}")
    await saved.async_save(data)

    store = await async_load_wired_total(hass, ENTRY_ID)

    assert store.total.to_dict() == ARTrafficWiredTotal().to_dict()
    assert "Cannot read the saved wired total" in caplog.text


async def test_save_changes(hass: HomeAssistant) -> None:
    """Test that only a disconnected or returned port saves the total."""

    store = await async_load_wired_total(hass, ENTRY_ID)
    _update(store, 100, 10)
    await store.async_save_changes()
    _update(store, 101, 11)
    await store.async_save_changes()
    assert not await _async_is_saved(hass)

    _update(store, 40, 12, _PORT_DOWN)
    await store.async_save_changes()
    down = await async_load_wired_total(hass, ENTRY_ID)
    assert down.total.to_dict() == store.total.to_dict()

    _update(store, 41, 13, _PORT_DOWN)
    await store.async_save_changes()
    same = await async_load_wired_total(hass, ENTRY_ID)
    assert same.total.to_dict() == down.total.to_dict()

    _update(store, 102, 14, _PORT_UP)
    await store.async_save_changes()
    returned = await async_load_wired_total(hass, ENTRY_ID)
    assert returned.total.to_dict() == store.total.to_dict()


async def test_remove(hass: HomeAssistant) -> None:
    """Test that the saved total is removed."""

    store = await async_load_wired_total(hass, ENTRY_ID)
    await store.async_save()
    assert await _async_is_saved(hass)

    await async_remove_wired_total(hass, ENTRY_ID)

    assert not await _async_is_saved(hass)
