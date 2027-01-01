"""Tests for the update module."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

from asusrouter import AsusRouterError
from asusrouter.modules.firmware import (
    ARFirmwareCommand,
    ARFirmwareSourceUniversal,
)
from asusrouter.modules.firmware.action import (
    ARFirmwareNodeInstallAction,
    ARFirmwareNoteAction,
    ARFirmwareNoteResult,
)
from asusrouter.modules.firmware.note import parse_firmware_note
from homeassistant.components.update import UpdateEntityFeature
from homeassistant.exceptions import HomeAssistantError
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


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            [
                ARFirmwareNoteResult(
                    success=True, lines=parse_firmware_note("- One")
                )
            ],
            "- One",
        ),
        ([ARFirmwareNoteResult(success=False)], None),
        (AsusRouterError("failed"), None),
    ],
    ids=["note", "no_note", "error"],
)
async def test_release_notes_requested(
    answer: Any, expected: str | None
) -> None:
    """Test that the release notes are requested only when opened."""

    entity = _get_update(
        release_notes_action_fn=lambda mac: ARFirmwareNoteAction(node=mac)
    )
    run_action = AsyncMock(side_effect=answer)
    bridge: Any = entity.coordinator.config_entry.runtime_data.bridge
    bridge.api.async_run_action = run_action

    assert entity.supported_features == UpdateEntityFeature.RELEASE_NOTES
    run_action.assert_not_awaited()
    assert await entity.async_release_notes() == expected
    run_action.assert_awaited_once_with(ARFirmwareNoteAction(node=MAC))


def _get_requested(answer: Any, latest_fn: Any) -> tuple[ARUpdate, AsyncMock]:
    """Create an update with requested release notes and its request."""

    entity = _get_update(
        latest_fn=latest_fn,
        release_notes_action_fn=lambda mac: ARFirmwareNoteAction(node=mac),
    )
    run_action = AsyncMock(side_effect=answer)
    bridge: Any = entity.coordinator.config_entry.runtime_data.bridge
    bridge.api.async_run_action = run_action

    return entity, run_action


def _get_note(text: str) -> ARFirmwareNoteResult:
    """Get the answer with a release note."""

    return ARFirmwareNoteResult(
        success=True, lines=parse_firmware_note(f"- {text}")
    )


async def test_release_notes_remembered() -> None:
    """Test that the release notes are requested once for each version."""

    latest_fn = Mock(return_value="2.0")
    answers = [_get_note("One"), _get_note("Two")]
    entity, run_action = _get_requested(answers, latest_fn)

    # Opened by two users at once
    first, second = await asyncio.gather(
        entity.async_release_notes(), entity.async_release_notes()
    )
    assert first == second == "- One"
    run_action.assert_awaited_once()

    latest_fn.return_value = "3.0"
    assert await entity.async_release_notes() == "- Two"
    assert await entity.async_release_notes() == "- Two"
    assert run_action.await_count == len(answers)


async def test_release_notes_missing_requested_again() -> None:
    """Test that a failed request is not remembered."""

    answers = [
        AsusRouterError("failed"),
        ARFirmwareNoteResult(success=False),
        _get_note("One"),
    ]
    entity, run_action = _get_requested(answers, Mock(return_value="2.0"))

    assert await entity.async_release_notes() is None
    assert await entity.async_release_notes() is None
    assert await entity.async_release_notes() == "- One"
    assert run_action.await_count == len(answers)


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


@pytest.mark.parametrize("alone", [True, False])
def test_installable_data(alone: bool) -> None:
    """Test that a node offers its update only when the data allows it."""

    installable_data_fn = Mock(return_value=alone)
    entity = _get_update(
        installable_fn=Mock(return_value=True),
        installable_data_fn=installable_data_fn,
    )

    assert (UpdateEntityFeature.INSTALL in entity.supported_features) is alone
    installable_data_fn.assert_called_once_with(entity.coordinator.data, MAC)


def _get_node_update(
    versions: Any, *, installing: bool = False, result: bool = True
) -> tuple[ARUpdate, AsyncMock]:
    """Create an update of a node reporting the versions in turn."""

    entity = _get_update(
        value_fn=Mock(side_effect=versions),
        install_action_fn=lambda mac: ARFirmwareNodeInstallAction(node=mac),
        installable_fn=Mock(return_value=True),
        installable_data_fn=Mock(return_value=False),
    )
    entity.entity_id = "update.test"
    run_action = AsyncMock(return_value=result)
    bridge: Any = entity.coordinator.config_entry.runtime_data.bridge
    bridge.installing = installing
    bridge.api.async_run_action = run_action

    return entity, run_action


@pytest.fixture
def _no_wait() -> Iterator[None]:
    """Poll without waiting."""

    with patch.object(update, "POLL_INTERVAL", timedelta()):
        yield


@pytest.mark.usefixtures("_no_wait")
async def test_install_node() -> None:
    """Test that the installation lasts until the new version is reported."""

    offered: list[bool] = []

    def _read(_: Any) -> str | None:
        """Take the next version, the update is offered meanwhile."""

        offered.append(
            UpdateEntityFeature.INSTALL in entity.supported_features
        )
        return next(versions)

    versions = iter(["1.0", "1.0", None, "2.0"])
    entity, run_action = _get_node_update(_read)

    await entity.async_install(None, False)

    run_action.assert_awaited_once_with(ARFirmwareNodeInstallAction(node=MAC))
    assert offered == [False, True, True, True]
    assert next(versions, "read") == "read"
    assert UpdateEntityFeature.INSTALL not in entity.supported_features


@pytest.mark.usefixtures("_no_wait")
async def test_install_node_removed() -> None:
    """Test that a removed entity is not waited for."""

    entity, run_action = _get_node_update(["1.0"])
    entity.removed = True

    await entity.async_install(None, False)

    run_action.assert_awaited_once()


@pytest.mark.parametrize(
    ("kwargs", "translation_key", "calls"),
    [
        ({"installing": True}, "firmware_installing", 0),
        ({"result": False}, "action_not_applied", 1),
        ({}, "firmware_node_timeout", 1),
    ],
    ids=["router_installing", "refused", "timeout"],
)
async def test_install_node_failed(
    kwargs: dict[str, Any], translation_key: str, calls: int
) -> None:
    """Test that a failed installation raises and is over."""

    entity, run_action = _get_node_update(["1.0"], **kwargs)

    with (
        patch.object(update, "INSTALL_TIMEOUT", timedelta()),
        pytest.raises(HomeAssistantError) as error,
    ):
        await entity.async_install(None, False)

    assert error.value.translation_key == translation_key
    assert run_action.await_count == calls
    assert UpdateEntityFeature.INSTALL not in entity.supported_features


@pytest.mark.usefixtures("_no_wait")
async def test_install_progress() -> None:
    """Test that the progress and the version are kept until the end."""

    shown: list[tuple[Any, ...]] = []

    def _read(_: Any) -> str:
        """Take the next version, after the next data of the board."""

        if not entity.in_progress:
            return "1.0"
        entity._handle_coordinator_update()
        return next(versions)

    versions = iter(["1.0", "1.0", "2.0"])
    entity = _get_update(
        value_fn=_read,
        # No longer offered once it is written
        latest_fn=Mock(side_effect=["2.0", "1.0"]),
        install_action_fn=lambda mac: ARFirmwareNodeInstallAction(node=mac),
        install_progress_fn=Mock(side_effect=[None, 19, None]),
    )
    bridge: Any = entity.coordinator.config_entry.runtime_data.bridge
    bridge.installing = False
    bridge.api.async_run_action = AsyncMock(return_value=True)
    entity.entity_id = "update.test"

    def _write() -> None:
        """Remember what is shown."""

        shown.append(
            (
                entity.in_progress,
                entity.update_percentage,
                entity.latest_version,
            )
        )

    with (
        patch.object(entity, "async_write_ha_state", _write),
        patch.object(entity, "_update_name"),
    ):
        await entity.async_install(None, False)
        assert entity.in_progress is False
        # No installation, so the progress is not read again
        entity._handle_coordinator_update()

    assert shown[:-1] == [
        (True, None, "2.0"),
        (True, None, "2.0"),
        (True, 19, "2.0"),
        (True, 19, "2.0"),
    ]
    assert shown[-1][0] is False
    assert UpdateEntityFeature.PROGRESS in entity.supported_features


@pytest.mark.usefixtures("_no_wait")
async def test_install_reported_failure() -> None:
    """Test that a reported failure ends the installation at once."""

    entity = _get_update(
        value_fn=Mock(return_value="1.0"),
        install_action_fn=lambda mac: ARFirmwareNodeInstallAction(node=mac),
        install_failed_fn=Mock(side_effect=[False, True]),
    )
    entity.entity_id = "update.test"
    bridge: Any = entity.coordinator.config_entry.runtime_data.bridge
    bridge.installing = False
    bridge.api.async_run_action = AsyncMock(return_value=True)
    refresh = AsyncMock()

    with (
        patch.object(entity.coordinator, "async_refresh", refresh),
        pytest.raises(HomeAssistantError) as error,
    ):
        await entity.async_install(None, False)

    assert error.value.translation_key == "firmware_board_not_installed"
    refresh.assert_awaited_once_with()
