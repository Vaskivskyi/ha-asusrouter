"""Tests for the CSI entities."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

from asusrouter.modules.csi import ARCsiMotion, ARCsiMotionConfig
from homeassistant.helpers.device_registry import DeviceEntryType
import pytest

from custom_components.asusrouter.csi import CSI_OFF, ARCsiData
from custom_components.asusrouter.modules.csi import (
    BINARY_SENSORS,
    NUMBERS,
    SELECTS,
    SENSORS,
)
from tests.helpers import MAC

DESCRIPTIONS: dict[str, Any] = {
    description.key: description
    for description in (*BINARY_SENSORS, *NUMBERS, *SELECTS, *SENSORS)
}

DATA = ARCsiData(
    supported=True,
    name="Lamp",
    names=(CSI_OFF, "Lamp"),
    motion=ARCsiMotion(motion=True, level=0.0274, threshold=0.004),
    config=ARCsiMotionConfig(hold=10, threshold=0.02),
    port=30000,
)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("csi_motion", True),
        ("csi_hold", 10),
        ("csi_port", 30000),
        ("csi_threshold", 2),
        ("csi_target", "Lamp"),
        ("csi_level", 2.74),
        ("csi_threshold_used", 0.4),
    ],
)
def test_values(key: str, value: Any) -> None:
    """Test the value of every entity."""

    description = DESCRIPTIONS[key]

    assert description.data_fn(DATA) is DATA
    assert description.value_fn(DATA) == pytest.approx(value)


def test_no_results() -> None:
    """Test the entities without fresh results."""

    data = ARCsiData(supported=True)

    for key in ("csi_motion", "csi_level", "csi_threshold_used"):
        assert DESCRIPTIONS[key].value_fn(data) is None
        assert not DESCRIPTIONS[key].available_fn(data)
        assert DESCRIPTIONS[key].available_fn(DATA)
    assert DESCRIPTIONS["csi_threshold"].value_fn(data) == 0
    assert DESCRIPTIONS["csi_target"].value_fn(data) == CSI_OFF
    assert DESCRIPTIONS["csi_target"].options_fn(DATA) == (CSI_OFF, "Lamp")


@pytest.mark.parametrize("description", DESCRIPTIONS.values())
def test_support(description: Any) -> None:
    """Test that only a router with the monitor has the entities."""

    assert description.supported_fn(Mock(is_router=True))
    assert not description.supported_fn(Mock(is_router=False))
    assert description.data_fn({}) is None
    assert description.exists_fn(DATA)
    assert not description.exists_fn(ARCsiData())

    info = description.device_info_fn(MAC, "router", None, None)
    assert info["entry_type"] is DeviceEntryType.SERVICE
    assert info["via_device_id"] == "router"


async def test_set() -> None:
    """Test that the settings reach the monitor."""

    csi = Mock(
        async_configure=AsyncMock(),
        async_select=AsyncMock(),
        async_set_port=AsyncMock(),
    )
    coordinator = Mock()
    coordinator.config_entry.runtime_data.csi = csi

    await DESCRIPTIONS["csi_target"].run_fn(coordinator, "Lamp")
    csi.async_select.assert_awaited_once_with("Lamp")

    await DESCRIPTIONS["csi_hold"].set_fn(coordinator, 5)
    csi.async_configure.assert_awaited_with(hold=5)
    await DESCRIPTIONS["csi_port"].set_fn(coordinator, 30000.0)
    csi.async_set_port.assert_awaited_once_with(30000)
    await DESCRIPTIONS["csi_threshold"].set_fn(coordinator, 2)
    csi.async_configure.assert_awaited_with(threshold=0.02)
    await DESCRIPTIONS["csi_threshold"].set_fn(coordinator, 0)
    csi.async_configure.assert_awaited_with(threshold=None)
