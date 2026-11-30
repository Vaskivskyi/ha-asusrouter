"""Tests for the sensor module."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import Mock

import pytest

from custom_components.asusrouter import sensor
from custom_components.asusrouter.modules import SENSORS
from custom_components.asusrouter.sensor import ARSensor
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

pytestmark = pytest.mark.asyncio

VALUE = 42


async def test_setup_entry() -> None:
    """Test that every sensor of the device and its nodes is added."""

    await assert_setup_entry(sensor, SENSORS, ARSensor)


async def test_native_value() -> None:
    """Test that the value is read from the device data."""

    value_fn = Mock(return_value=VALUE)
    description = replace(SENSORS[0], value_fn=value_fn, data_fn=None)
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))

    entity = ARSensor(coordinator, description, MAC)

    assert entity.native_value == VALUE
    value_fn.assert_called_once_with(DEVICE_DATA)
