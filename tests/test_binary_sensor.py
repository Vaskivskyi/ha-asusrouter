"""Tests for the binary sensor module."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import Mock

import pytest

from custom_components.asusrouter import binary_sensor
from custom_components.asusrouter.binary_sensor import ARBinarySensor
from custom_components.asusrouter.modules import BINARY_SENSORS
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

pytestmark = pytest.mark.asyncio

VALUE = True


async def test_setup_entry() -> None:
    """Test that every binary sensor of the device and its nodes is added."""

    await assert_setup_entry(binary_sensor, BINARY_SENSORS, ARBinarySensor)


async def test_is_on() -> None:
    """Test that the state is read from the device data."""

    value_fn = Mock(return_value=VALUE)
    description = replace(BINARY_SENSORS[0], value_fn=value_fn, data_fn=None)
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))

    entity = ARBinarySensor(coordinator, description, MAC)

    assert entity.is_on is VALUE
    value_fn.assert_called_once_with(DEVICE_DATA)
