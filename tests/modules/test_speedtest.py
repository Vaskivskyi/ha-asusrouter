"""Tests for the speed test module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock, patch

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.speedtest import (
    ARSpeedTestQuota,
    ARSpeedTestQuotaSourceUniversal,
    ARSpeedTestResult,
    ARSpeedTestSourceUniversal,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
import pytest

from custom_components.asusrouter.const import DOMAIN, UPDATE_INTERVAL
from custom_components.asusrouter.entity import AREntityDescription
from custom_components.asusrouter.modules import speedtest
from custom_components.asusrouter.modules.speedtest import (
    BINARY_SENSORS,
    BUTTONS,
    SENSORS,
)
from custom_components.asusrouter.speedtest import async_run_speedtest
from tests.helpers import MAC

ALL: tuple[AREntityDescription, ...] = (
    *BINARY_SENSORS,
    *BUTTONS,
    *SENSORS,
)
BY_KEY = {description.key: description for description in SENSORS}
QUOTA_KEYS = {"speedtest_quota", "speedtest_quota_reset"}

QUOTA = ARSpeedTestQuota(remaining=2, reset_in=3600)
RESULT = ARSpeedTestResult(
    result_id="id",
    timestamp="2026-12-01T10:00:00Z",
    metrics={
        ARMetricType.DOWNLOAD_SPEED: 480000000.0,
        ARMetricType.JITTER: 0.2,
        ARMetricType.LATENCY: 1.5,
        ARMetricType.PACKET_LOSS: 0.0,
        ARMetricType.UPLOAD_SPEED: 90000000.0,
    },
)


def test_button() -> None:
    """Test that the button runs a speed test and is enabled."""

    (button,) = BUTTONS

    assert button.run_fn is async_run_speedtest
    assert button.source is ARSpeedTestSourceUniversal
    assert button.entity_registry_enabled_default is True


@pytest.mark.parametrize("running", [True, False])
def test_running(running: bool) -> None:
    """Test that the binary sensor shows a run and is enabled."""

    (sensor,) = BINARY_SENSORS

    assert sensor.bridge_fn is not None
    assert sensor.bridge_fn(Mock(testing_speed=running)) is running
    assert sensor.device_class is BinarySensorDeviceClass.RUNNING
    assert sensor.entity_registry_enabled_default is True


def test_enabled() -> None:
    """Test which sensors are enabled by default."""

    assert {
        description.key
        for description in SENSORS
        if description.entity_registry_enabled_default
    } == {
        "speedtest_download",
        "speedtest_last",
        "speedtest_latency",
        "speedtest_quota",
        "speedtest_upload",
    }


@pytest.mark.parametrize("description", ALL, ids=lambda item: item.key)
def test_device(description: AREntityDescription) -> None:
    """Test that every entity belongs to the service device."""

    assert description.device_info_fn is not None
    assert description.device_info_fn(MAC, "router", None, None) == DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, "aa:bb:cc:dd:ee:01_speedtest")},
        translation_key="speedtest",
        via_device_id="router",
    )


@pytest.mark.parametrize("description", ALL, ids=lambda item: item.key)
def test_interval(description: AREntityDescription) -> None:
    """Test that the speed test is read at the common interval."""

    assert description.update_interval == UPDATE_INTERVAL


@pytest.mark.parametrize("description", ALL, ids=lambda item: item.key)
@pytest.mark.parametrize(
    ("is_router", "supported", "expected"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_supported(
    description: AREntityDescription,
    is_router: bool,
    supported: bool,
    expected: bool,
) -> None:
    """Test that only a router with the speed test has the entities."""

    assert description.supported_fn is not None
    with patch.object(
        speedtest, "speedtest_supported", return_value=supported
    ):
        assert description.supported_fn(Mock(is_router=is_router)) is expected


@pytest.mark.parametrize("description", ALL, ids=lambda item: item.key)
def test_data(description: AREntityDescription) -> None:
    """Test that every entity reads only the data of its source."""

    is_quota = description.key in QUOTA_KEYS
    data, other = (QUOTA, RESULT) if is_quota else (RESULT, QUOTA)

    assert description.source is (
        ARSpeedTestQuotaSourceUniversal
        if is_quota
        else ARSpeedTestSourceUniversal
    )
    assert description.data_fn is not None
    assert description.data_fn(data) is data
    assert description.data_fn(other) is None
    assert description.data_fn({}) is None


@pytest.mark.parametrize(
    ("key", "data", "expected"),
    [
        ("speedtest_download", RESULT, 480000000.0),
        ("speedtest_jitter", RESULT, 0.2),
        ("speedtest_last", RESULT, datetime(2026, 12, 1, 10, tzinfo=UTC)),
        ("speedtest_latency", RESULT, 1.5),
        ("speedtest_packet_loss", RESULT, 0.0),
        ("speedtest_quota", QUOTA, 2),
        ("speedtest_quota_reset", QUOTA, 3600),
        ("speedtest_upload", RESULT, 90000000.0),
        # Never run
        ("speedtest_download", ARSpeedTestResult(), None),
        ("speedtest_last", ARSpeedTestResult(), None),
        # No reset planned
        ("speedtest_quota_reset", ARSpeedTestQuota(remaining=100), None),
    ],
)
def test_value(key: str, data: Any, expected: Any) -> None:
    """Test that every sensor reads its value."""

    assert BY_KEY[key].value_fn(data) == expected


@pytest.mark.parametrize("key", sorted(QUOTA_KEYS))
@pytest.mark.parametrize(
    ("quota", "expected"),
    [
        (QUOTA, True),
        (ARSpeedTestQuota(remaining=0), True),
        (ARSpeedTestQuota(), False),
    ],
)
def test_quota_exists(
    key: str, quota: ARSpeedTestQuota, expected: bool
) -> None:
    """Test that a firmware without the quota has no quota sensors."""

    exists_fn = BY_KEY[key].exists_fn

    assert exists_fn is not None
    assert exists_fn(quota) is expected
