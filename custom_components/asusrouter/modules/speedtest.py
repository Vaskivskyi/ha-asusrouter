"""AsusRouter speed test module."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.speedtest import (
    ARSpeedTestQuota,
    ARSpeedTestQuotaSourceUniversal,
    ARSpeedTestResult,
    ARSpeedTestSourceUniversal,
)
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfTime,
)
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..entity import (
    ARBinarySensorDescription,
    ARButtonDescription,
    ARSensorDescription,
)
from ..helpers import to_mac
from ..speedtest import async_run_speedtest

if TYPE_CHECKING:
    from ..bridge import ARBridge


def _get_device_info(
    mac: MacAddress, via_device_id: str | None, *_: Any
) -> DeviceInfo:
    """Get the device of the speed test, a service of the router."""

    return DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, f"{to_mac(mac)}_speedtest")},
        translation_key="speedtest",
        via_device_id=via_device_id,
    )


def _get_metric(
    metric: ARMetricType,
) -> Callable[[ARSpeedTestResult], float | int | None]:
    """Get the reader of a metric of the result."""

    return lambda result: result.metrics.get(metric)


def _get_quota(data: Any) -> ARSpeedTestQuota | None:
    """Get the quota, None when nothing was read."""

    return data if isinstance(data, ARSpeedTestQuota) else None


def _get_result(data: Any) -> ARSpeedTestResult | None:
    """Get the last result, None when nothing was read."""

    return data if isinstance(data, ARSpeedTestResult) else None


def _get_time(result: ARSpeedTestResult) -> datetime | None:
    """Get the time of the last run, None before the first one."""

    time = dt_util.parse_datetime(result.timestamp or "")
    return None if time is None else dt_util.as_utc(time)


def _has_quota(quota: ARSpeedTestQuota) -> bool:
    """Check whether the firmware limits the runs."""

    return quota.remaining is not None


def _is_supported(bridge: ARBridge) -> bool:
    """Check whether the device can test its connection."""

    return bridge.is_router and speedtest_supported(bridge.identity)


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="speedtest_running",
        translation_key="speedtest_running",
        source=ARSpeedTestSourceUniversal,
        unique_id_name="Speed test running",
        data_fn=_get_result,
        # Only the runs started here, the device cannot be trusted on others
        bridge_fn=lambda bridge: bridge.testing_speed,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
)

BUTTONS: tuple[ARButtonDescription, ...] = (
    ARButtonDescription(
        key="speedtest_run",
        translation_key="speedtest_run",
        source=ARSpeedTestSourceUniversal,
        unique_id_name="Speed test run",
        data_fn=_get_result,
        run_fn=async_run_speedtest,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = (
    *(
        ARSensorDescription(
            key=f"speedtest_{name}",
            translation_key=f"speedtest_{name}",
            source=ARSpeedTestSourceUniversal,
            unique_id_name=f"Speed test {name}",
            data_fn=_get_result,
            value_fn=_get_metric(metric),
            device_info_fn=_get_device_info,
            supported_fn=_is_supported,
            device_class=SensorDeviceClass.DATA_RATE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfDataRate.BITS_PER_SECOND,
            suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
            suggested_display_precision=1,
        )
        for name, metric in (
            ("download", ARMetricType.DOWNLOAD_SPEED),
            ("upload", ARMetricType.UPLOAD_SPEED),
        )
    ),
    *(
        ARSensorDescription(
            key=f"speedtest_{name}",
            translation_key=f"speedtest_{name}",
            source=ARSpeedTestSourceUniversal,
            unique_id_name=f"Speed test {name}",
            data_fn=_get_result,
            value_fn=_get_metric(metric),
            device_info_fn=_get_device_info,
            supported_fn=_is_supported,
            device_class=SensorDeviceClass.DURATION,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfTime.MILLISECONDS,
            suggested_display_precision=1,
            entity_registry_enabled_default=enabled,
        )
        for name, metric, enabled in (
            ("jitter", ARMetricType.JITTER, False),
            ("latency", ARMetricType.LATENCY, True),
        )
    ),
    ARSensorDescription(
        key="speedtest_last",
        translation_key="speedtest_last",
        source=ARSpeedTestSourceUniversal,
        unique_id_name="Speed test last",
        data_fn=_get_result,
        value_fn=_get_time,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    ARSensorDescription(
        key="speedtest_packet_loss",
        translation_key="speedtest_packet_loss",
        source=ARSpeedTestSourceUniversal,
        unique_id_name="Speed test packet loss",
        data_fn=_get_result,
        value_fn=_get_metric(ARMetricType.PACKET_LOSS),
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
    ),
    ARSensorDescription(
        key="speedtest_quota",
        translation_key="speedtest_quota",
        source=ARSpeedTestQuotaSourceUniversal,
        unique_id_name="Speed test quota",
        data_fn=_get_quota,
        value_fn=lambda quota: quota.remaining,
        exists_fn=_has_quota,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    ARSensorDescription(
        key="speedtest_quota_reset",
        translation_key="speedtest_quota_reset",
        source=ARSpeedTestQuotaSourceUniversal,
        unique_id_name="Speed test quota reset",
        data_fn=_get_quota,
        value_fn=lambda quota: quota.reset_in,
        exists_fn=_has_quota,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)
