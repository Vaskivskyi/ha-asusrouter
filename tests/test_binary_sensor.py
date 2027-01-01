"""Tests for the binary sensor module."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import Mock

import pytest

from custom_components.asusrouter import binary_sensor
from custom_components.asusrouter.binary_sensor import ARBinarySensor
from custom_components.asusrouter.modules import BINARY_SENSORS, aimesh
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

VALUE = True


async def test_setup_entry() -> None:
    """Test that every binary sensor of the device and its nodes is added."""

    await assert_setup_entry(binary_sensor, BINARY_SENSORS, ARBinarySensor)


@pytest.mark.parametrize("state", [True, False])
def test_is_on_bridge(state: bool) -> None:
    """Test that the state is read from the bridge instead of the data."""

    description = replace(
        aimesh.BINARY_SENSORS[0], bridge_fn=lambda bridge: bridge.testing_speed
    )
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))
    coordinator.config_entry.runtime_data.bridge.testing_speed = state

    entity = ARBinarySensor(coordinator, description, MAC)

    assert entity.is_on is state


def test_is_on() -> None:
    """Test that the state is read from the device data."""

    value_fn = Mock(return_value=VALUE)
    description = replace(
        aimesh.BINARY_SENSORS[0], value_fn=value_fn, data_fn=None
    )
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))

    entity = ARBinarySensor(coordinator, description, MAC)

    assert entity.is_on is VALUE
    value_fn.assert_called_once_with(DEVICE_DATA)
