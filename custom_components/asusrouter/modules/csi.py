"""AsusRouter CSI module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.csi import ARCsiSourceUniversal
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.number import NumberMode
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from ..const import DOMAIN
from ..coordinator import ARCoordinator
from ..csi import ARCsiData
from ..entity import (
    ARBinarySensorDescription,
    ARNumberDescription,
    ARSelectDescription,
    ARSensorDescription,
)
from ..helpers import to_mac

if TYPE_CHECKING:
    from ..bridge import ARBridge

# The library reports the level as a part of 1
_PERCENT = 100


def _get_device_info(
    mac: MacAddress, via_device_id: str | None, *_: Any
) -> DeviceInfo:
    """Get the device of the motion detection, a service of the router."""

    return DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, f"{to_mac(mac)}_csi")},
        translation_key="csi",
        via_device_id=via_device_id,
    )


def _get_data(data: Any) -> ARCsiData | None:
    """Get the data, None when nothing was read."""

    return data if isinstance(data, ARCsiData) else None


def _get_level(data: ARCsiData) -> float | None:
    """Get the movement level."""

    return None if data.motion is None else data.motion.level * _PERCENT


def _get_threshold(data: ARCsiData) -> float:
    """Get the set threshold, 0 when it is automatic."""

    return (data.config.threshold or 0) * _PERCENT


def _get_threshold_used(data: ARCsiData) -> float | None:
    """Get the threshold in use, set or automatic."""

    return None if data.motion is None else data.motion.threshold * _PERCENT


def _has_motion(data: ARCsiData) -> bool:
    """Check whether there are fresh results."""

    return data.motion is not None


def _is_router(bridge: ARBridge) -> bool:
    """Check whether the device can have the monitor."""

    return bridge.is_router


def _is_supported(data: ARCsiData) -> bool:
    """Check whether the firmware has the monitor."""

    return data.supported


async def _async_select(coordinator: ARCoordinator[Any], option: str) -> None:
    """Select the target."""

    await coordinator.config_entry.runtime_data.csi.async_select(option)


async def _async_set_hold(
    coordinator: ARCoordinator[Any], value: float
) -> None:
    """Set the time motion stays on."""

    await coordinator.config_entry.runtime_data.csi.async_configure(hold=value)


async def _async_set_port(
    coordinator: ARCoordinator[Any], value: float
) -> None:
    """Set the port the data comes to."""

    await coordinator.config_entry.runtime_data.csi.async_set_port(int(value))


async def _async_set_threshold(
    coordinator: ARCoordinator[Any], value: float
) -> None:
    """Set the threshold, 0 makes it automatic."""

    await coordinator.config_entry.runtime_data.csi.async_configure(
        threshold=value / _PERCENT if value else None
    )


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="csi_motion",
        translation_key="csi_motion",
        source=ARCsiSourceUniversal,
        unique_id_name="CSI motion",
        data_fn=_get_data,
        value_fn=lambda data: data.motion and data.motion.motion,
        available_fn=_has_motion,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
        device_class=BinarySensorDeviceClass.MOTION,
    ),
)

NUMBERS: tuple[ARNumberDescription, ...] = (
    ARNumberDescription(
        key="csi_hold",
        translation_key="csi_hold",
        source=ARCsiSourceUniversal,
        unique_id_name="CSI hold",
        data_fn=_get_data,
        value_fn=lambda data: data.config.hold,
        set_fn=_async_set_hold,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
        entity_category=EntityCategory.CONFIG,
        mode=NumberMode.BOX,
        native_max_value=600,
        native_min_value=1,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.SECONDS,
    ),
    ARNumberDescription(
        key="csi_port",
        translation_key="csi_port",
        source=ARCsiSourceUniversal,
        unique_id_name="CSI port",
        data_fn=_get_data,
        value_fn=lambda data: data.port,
        set_fn=_async_set_port,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
        entity_category=EntityCategory.CONFIG,
        # Needed only when the default port is taken
        entity_registry_enabled_default=False,
        mode=NumberMode.BOX,
        native_max_value=65500,
        native_min_value=1024,
        native_step=1,
    ),
    ARNumberDescription(
        key="csi_threshold",
        translation_key="csi_threshold",
        source=ARCsiSourceUniversal,
        unique_id_name="CSI threshold",
        data_fn=_get_data,
        value_fn=_get_threshold,
        set_fn=_async_set_threshold,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
        entity_category=EntityCategory.CONFIG,
        mode=NumberMode.BOX,
        native_max_value=100,
        native_min_value=0,
        native_step=0.01,
        native_unit_of_measurement=PERCENTAGE,
    ),
)

SELECTS: tuple[ARSelectDescription, ...] = (
    ARSelectDescription(
        key="csi_target",
        translation_key="csi_target",
        source=ARCsiSourceUniversal,
        unique_id_name="CSI target",
        data_fn=_get_data,
        value_fn=lambda data: data.name,
        options_fn=lambda data: data.names,
        run_fn=_async_select,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = tuple(
    ARSensorDescription(
        key=f"csi_{key}",
        translation_key=f"csi_{key}",
        source=ARCsiSourceUniversal,
        unique_id_name=f"CSI {name}",
        data_fn=_get_data,
        value_fn=value_fn,
        available_fn=_has_motion,
        exists_fn=_is_supported,
        device_info_fn=_get_device_info,
        supported_fn=_is_router,
        entity_category=EntityCategory.DIAGNOSTIC,
        # Changes all the time, needed only to pick a threshold
        entity_registry_enabled_default=False,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
    )
    for key, name, value_fn in (
        ("level", "level", _get_level),
        ("threshold_used", "threshold used", _get_threshold_used),
    )
)
