"""Tests for the update module."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

from asusrouter.modules.firmware import (
    ARFirmwareCommand,
    ARFirmwareSourceUniversal,
)
from asusrouter.modules.firmware.note import parse_firmware_note
from homeassistant.components.update import UpdateEntityFeature
import pytest

from custom_components.asusrouter import update
from custom_components.asusrouter.entity import AREntity, ARUpdateDescription
from custom_components.asusrouter.modules import UPDATES
from custom_components.asusrouter.update import ARUpdate
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry


async def test_setup_entry() -> None:
    """Test that every update of the device and its nodes is added."""

    await assert_setup_entry(update, UPDATES, ARUpdate)


def _get_update(data: Any = DEVICE_DATA, **kwargs: Any) -> ARUpdate:
    """Create an update of the test device."""

    description = ARUpdateDescription(
        key="test",
        translation_key="test",
        source=ARFirmwareSourceUniversal,
        unique_id_name="Test Name",
        **{
            "value_fn": Mock(return_value="1.0"),
            "latest_fn": Mock(return_value="2.0"),
            **kwargs,
        },
    )
    coordinator = Mock(get_device=Mock(return_value=data))

    return ARUpdate(coordinator, description, MAC)


async def test_versions() -> None:
    """Test that the versions are read from the device data."""

    entity = _get_update()

    assert entity.installed_version == "1.0"
    assert entity.latest_version == "2.0"
    assert entity.supported_features == UpdateEntityFeature(0)
    assert await entity.async_release_notes() is None


async def test_release_notes() -> None:
    """Test that the release notes are read from the device data."""

    release_notes_fn = Mock(
        return_value=parse_firmware_note("Fixes:\n- One\n- Two")
    )
    entity = _get_update(release_notes_fn=release_notes_fn)

    assert entity.supported_features == UpdateEntityFeature.RELEASE_NOTES
    assert await entity.async_release_notes() == ("**Fixes:**\n\n- One\n- Two")
    release_notes_fn.assert_called_once_with(DEVICE_DATA)


async def test_no_data() -> None:
    """Test that nothing is read without the device data."""

    release_notes_fn = Mock()
    entity = _get_update(None, release_notes_fn=release_notes_fn)

    assert entity.installed_version is None
    assert entity.latest_version is None
    assert await entity.async_release_notes() is None
    release_notes_fn.assert_not_called()


@pytest.mark.parametrize("installable", [True, False])
def test_installable(installable: bool) -> None:
    """Test that only a device which can install the update offers it."""

    entity = _get_update(installable_fn=Mock(return_value=installable))

    assert entity.supported_features == (
        UpdateEntityFeature.INSTALL if installable else UpdateEntityFeature(0)
    )


@pytest.mark.parametrize(
    ("installing", "installable", "expected"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_available_installing(
    installing: bool, installable: bool, expected: bool
) -> None:
    """Test that the installed update stays available without an answer."""

    entity = _get_update(installable_fn=Mock(return_value=installable))
    coordinator: Any = entity.coordinator
    coordinator.config_entry.runtime_data.bridge.installing = installing

    with patch.object(
        AREntity, "available", new_callable=PropertyMock, return_value=False
    ):
        assert entity.available is expected


@pytest.mark.parametrize("command", [ARFirmwareCommand.INSTALL, None])
async def test_install(command: ARFirmwareCommand | None) -> None:
    """Test that the update runs its own command, if any."""

    entity = _get_update(install_command=command)

    with patch.object(
        ARUpdate, "_async_install_firmware", AsyncMock()
    ) as install:
        await entity.async_install(None, False)

    assert [call.args for call in install.await_args_list] == (
        [] if command is None else [(command,)]
    )
