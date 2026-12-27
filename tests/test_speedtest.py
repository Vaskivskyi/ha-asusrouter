"""Tests for running a speed test."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

from asusrouter import AsusRouterError
from asusrouter.modules.speedtest import (
    ARSpeedTestError,
    ARSpeedTestResult,
    ARSpeedTestSourceUniversal,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.asusrouter.speedtest import async_run_speedtest

OLD = ARSpeedTestResult(result_id="old")
NEW = ARSpeedTestResult(result_id="new")


def _get_coordinator(
    content: Any = NEW,
    side_effect: Any = None,
    data: Any = OLD,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> Mock:
    """Create a coordinator of a device answering a run."""

    bridge = Mock(testing_speed=False)
    bridge.async_fetch = AsyncMock(
        return_value=content, side_effect=side_effect
    )
    coordinator = Mock(data=data, shown=[])
    coordinator.config_entry.state = state
    coordinator.config_entry.runtime_data.bridge = bridge
    # The state of the run at every update of the entities
    coordinator.async_update_listeners.side_effect = lambda: (
        coordinator.shown.append(bridge.testing_speed)
    )

    return coordinator


@pytest.mark.parametrize("data", [OLD, ARSpeedTestResult(), None])
async def test_run(data: Any) -> None:
    """Test that a run shows its result."""

    coordinator = _get_coordinator(data=data)
    bridge = coordinator.config_entry.runtime_data.bridge

    async def _fetch(*_: Any, **__: Any) -> ARSpeedTestResult:
        assert bridge.testing_speed is True
        return NEW

    bridge.async_fetch.side_effect = _fetch
    await async_run_speedtest(coordinator)

    bridge.async_fetch.assert_awaited_once_with(
        ARSpeedTestSourceUniversal, force=True, refresh=True, save=True
    )
    coordinator.async_set_updated_data.assert_called_once_with(NEW)
    assert coordinator.shown == [True, False]
    assert bridge.testing_speed is False


async def test_run_running() -> None:
    """Test that a second press during a run starts nothing."""

    coordinator = _get_coordinator()
    bridge = coordinator.config_entry.runtime_data.bridge
    bridge.testing_speed = True

    await async_run_speedtest(coordinator)

    bridge.async_fetch.assert_not_awaited()
    coordinator.async_set_updated_data.assert_not_called()
    assert coordinator.shown == []
    assert bridge.testing_speed is True


async def test_run_unloaded() -> None:
    """Test that a run ending after the unload updates nothing."""

    coordinator = _get_coordinator(state=ConfigEntryState.NOT_LOADED)

    await async_run_speedtest(coordinator)

    coordinator.async_set_updated_data.assert_not_called()


@pytest.mark.parametrize(
    ("content", "side_effect", "key"),
    [
        (None, AsusRouterError("Device timed out"), "speedtest_failed"),
        (None, None, "speedtest_failed"),
        (ARSpeedTestResult(), None, "speedtest_failed"),
        # The last result is no result of this run
        (OLD, None, "speedtest_failed"),
        (
            ARSpeedTestResult(error=ARSpeedTestError.UNKNOWN),
            None,
            "speedtest_failed",
        ),
        (
            ARSpeedTestResult(error=ARSpeedTestError.QUOTA_EXCEEDED),
            None,
            "speedtest_quota_exceeded",
        ),
    ],
)
async def test_run_failed(content: Any, side_effect: Any, key: str) -> None:
    """Test that a failed run raises and keeps the last result."""

    coordinator = _get_coordinator(content=content, side_effect=side_effect)

    with pytest.raises(HomeAssistantError) as error:
        await async_run_speedtest(coordinator)

    assert error.value.translation_key == key
    coordinator.async_set_updated_data.assert_not_called()
    assert coordinator.shown == [True, False]
    bridge = coordinator.config_entry.runtime_data.bridge
    assert bridge.testing_speed is False
