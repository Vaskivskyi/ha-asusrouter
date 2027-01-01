"""Tests for the button module."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

from asusrouter.modules.firmware import ARFirmwareCommand

from custom_components.asusrouter import button
from custom_components.asusrouter.button import ARButton
from custom_components.asusrouter.modules import BUTTONS, aimesh
from tests.helpers import MAC, assert_setup_entry


async def test_setup_entry() -> None:
    """Test that every button of the device is added."""

    await assert_setup_entry(button, BUTTONS, ARButton)


async def test_press() -> None:
    """Test that pressing runs the action without reading anything back."""

    action_fn = Mock()
    description = replace(
        aimesh.BUTTONS[0], action_fn=action_fn, press_fn=None
    )
    entity = ARButton(Mock(), description, MAC)
    data = Mock()

    with (
        patch.object(ARButton, "_async_run_action", AsyncMock()) as run,
        patch.object(
            ARButton, "_device_data", new_callable=PropertyMock
        ) as device_data,
    ):
        device_data.return_value = data
        await entity.async_press()

    # The action is built from the data of the button
    action_fn.assert_called_once_with(data)
    run.assert_awaited_once_with(action_fn.return_value, refresh=False)


async def test_press_fn() -> None:
    """Test that a button of Home Assistant runs there, not on the device."""

    press_fn = Mock()
    description = replace(aimesh.BUTTONS[0], action_fn=None, press_fn=press_fn)
    coordinator = Mock()
    entity = ARButton(coordinator, description, MAC)
    entity.hass = Mock()

    with patch.object(ARButton, "_async_run_action", AsyncMock()) as run:
        await entity.async_press()

    press_fn.assert_called_once_with(entity.hass, coordinator.config_entry)
    run.assert_not_awaited()


async def test_press_install() -> None:
    """Test that a button installing a firmware runs no action itself."""

    description = replace(
        aimesh.BUTTONS[0],
        action_fn=None,
        press_fn=None,
        install_command=ARFirmwareCommand.INSTALL_ALL,
    )
    entity = ARButton(Mock(), description, MAC)

    with patch.object(
        ARButton, "_async_install_firmware", AsyncMock()
    ) as install:
        await entity.async_press()

    install.assert_awaited_once_with(ARFirmwareCommand.INSTALL_ALL)


async def test_press_run() -> None:
    """Test that a button running a task gives it the coordinator."""

    run_fn = AsyncMock()
    description = replace(
        aimesh.BUTTONS[0], action_fn=None, press_fn=None, run_fn=run_fn
    )
    coordinator = Mock()
    entity = ARButton(coordinator, description, MAC)

    await entity.async_press()

    run_fn.assert_awaited_once_with(coordinator)


async def test_press_nothing() -> None:
    """Test that a button with neither runs nothing."""

    description = replace(aimesh.BUTTONS[0], action_fn=None, press_fn=None)
    entity = ARButton(Mock(), description, MAC)

    with patch.object(ARButton, "_async_run_action", AsyncMock()) as run:
        await entity.async_press()

    run.assert_not_awaited()


def test_no_value() -> None:
    """Test that a button reads no value from its source."""

    assert aimesh.BUTTONS[0].value_fn({"key": "value"}) is None
