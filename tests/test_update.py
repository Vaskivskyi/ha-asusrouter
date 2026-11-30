"""Tests for the update module."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.firmware import ARFirmwareSourceUniversal
from homeassistant.components.update import UpdateEntityFeature
import pytest

from custom_components.asusrouter import update
from custom_components.asusrouter.entity import ARUpdateDescription
from custom_components.asusrouter.modules import UPDATES
from custom_components.asusrouter.update import ARUpdate
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

pytestmark = pytest.mark.asyncio


async def test_setup_entry() -> None:
    """Test that every update of the device and its nodes is added."""

    await assert_setup_entry(update, UPDATES, ARUpdate)


def _get_update(data: Any = DEVICE_DATA, **kwargs: Any) -> ARUpdate:
    """Create an update of the test device."""

    description = ARUpdateDescription(
        key="test",
        translation_key="test",
        source=ARFirmwareSourceUniversal,
        update_interval=timedelta(seconds=30),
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

    release_notes_fn = Mock(return_value="Notes")
    entity = _get_update(release_notes_fn=release_notes_fn)

    assert entity.supported_features == UpdateEntityFeature.RELEASE_NOTES
    assert await entity.async_release_notes() == "Notes"
    release_notes_fn.assert_called_once_with(DEVICE_DATA)


async def test_no_data() -> None:
    """Test that nothing is read without the device data."""

    release_notes_fn = Mock()
    entity = _get_update(None, release_notes_fn=release_notes_fn)

    assert entity.installed_version is None
    assert entity.latest_version is None
    assert await entity.async_release_notes() is None
    release_notes_fn.assert_not_called()
