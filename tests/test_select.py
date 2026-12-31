"""Tests for the select module."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.modules.clients import ARClientsSourceUniversal

from custom_components.asusrouter import select
from custom_components.asusrouter.entity import ARSelectDescription
from custom_components.asusrouter.modules import SELECTS
from custom_components.asusrouter.select import ARSelect
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry


async def test_setup_entry() -> None:
    """Test that every select of the device is added."""

    await assert_setup_entry(select, SELECTS, ARSelect)


def _get_select(value_fn: Mock, select_fn: Mock) -> ARSelect:
    """Create a select of the test device."""

    description = ARSelectDescription(
        key="test",
        translation_key="test",
        source=ARClientsSourceUniversal,
        unique_id_name="Test Name",
        value_fn=value_fn,
        select_fn=select_fn,
        options=["one", "two"],
    )
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))

    return ARSelect(coordinator, description, MAC)


def test_current_option() -> None:
    """Test that the current option is the value of the data."""

    value_fn = Mock(return_value="two")
    entity = _get_select(value_fn, Mock())

    assert entity.current_option == "two"
    value_fn.assert_called_once_with(DEVICE_DATA)


async def test_select_option() -> None:
    """Test that selecting runs the action built from the option."""

    select_fn = Mock()
    entity = _get_select(Mock(), select_fn)

    with patch.object(ARSelect, "_async_run_action", AsyncMock()) as run:
        await entity.async_select_option("one")

    select_fn.assert_called_once_with("one", DEVICE_DATA)
    run.assert_awaited_once_with(select_fn.return_value)


def test_options() -> None:
    """Test that the options are the fixed ones or read from the data."""

    entity = _get_select(Mock(), Mock())
    assert entity.options == ["one", "two"]

    entity.entity_description = replace(
        entity.entity_description, options_fn=lambda _: ("three",)
    )
    assert entity.options == ["three"]


async def test_select_option_run() -> None:
    """Test that a select can do more than a single action."""

    run_fn = AsyncMock()
    entity = _get_select(Mock(), Mock())
    entity.entity_description = replace(
        entity.entity_description, run_fn=run_fn, select_fn=None
    )

    with patch.object(ARSelect, "_async_run_action", AsyncMock()) as run:
        await entity.async_select_option("one")

    run_fn.assert_awaited_once_with(entity.coordinator, "one")
    run.assert_not_awaited()
