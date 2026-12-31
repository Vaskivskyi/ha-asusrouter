"""Tests for the number module."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

from asusrouter.modules.csi import ARCsiSourceUniversal

from custom_components.asusrouter import number
from custom_components.asusrouter.entity import ARNumberDescription
from custom_components.asusrouter.modules import NUMBERS
from custom_components.asusrouter.number import ARNumber
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

VALUE = 5.0


async def test_setup_entry() -> None:
    """Test that every number of the device is added."""

    await assert_setup_entry(number, NUMBERS, ARNumber)


async def test_value() -> None:
    """Test that the value is read from the data and set."""

    set_fn = AsyncMock()
    description = ARNumberDescription(
        key="test",
        translation_key="test",
        source=ARCsiSourceUniversal,
        unique_id_name="Test Name",
        value_fn=lambda _: VALUE,
        set_fn=set_fn,
    )
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))
    entity = ARNumber(coordinator, description, MAC)

    assert entity.native_value == VALUE

    await entity.async_set_native_value(7)
    set_fn.assert_awaited_once_with(coordinator, 7)
