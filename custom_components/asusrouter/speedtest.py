"""AsusRouter speed test module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter import AsusRouterError
from asusrouter.modules.speedtest import (
    ARSpeedTestError,
    ARSpeedTestResult,
    ARSpeedTestSourceUniversal,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import ARCoordinator


async def async_run_speedtest(coordinator: ARCoordinator[Any]) -> None:
    """Run a speed test and show its result, one at a time."""

    config_entry = coordinator.config_entry
    bridge = config_entry.runtime_data.bridge
    if bridge.testing_speed:
        return

    previous = coordinator.data
    bridge.testing_speed = True
    coordinator.async_update_listeners()
    try:
        # The device keeps only the last result, the web panel saves its own
        result = await bridge.async_fetch(
            ARSpeedTestSourceUniversal, force=True, refresh=True, save=True
        )
    except AsusRouterError as ex:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="speedtest_failed",
        ) from ex
    finally:
        bridge.testing_speed = False
        coordinator.async_update_listeners()

    if not isinstance(result, ARSpeedTestResult):
        result = ARSpeedTestResult()
    if result.error is ARSpeedTestError.QUOTA_EXCEEDED:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="speedtest_quota_exceeded",
        )
    # A run that did not finish leaves no result or the last one
    if (
        result.error is not None
        or result.result_id is None
        or (
            isinstance(previous, ARSpeedTestResult)
            and result.result_id == previous.result_id
        )
    ):
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="speedtest_failed",
        )

    if config_entry.state is ConfigEntryState.LOADED:
        coordinator.async_set_updated_data(result)
