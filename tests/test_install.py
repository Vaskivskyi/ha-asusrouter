"""Tests for the firmware installation module."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from unittest.mock import Mock, patch

from asusrouter import AsusRouterError
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.firmware import ARFirmware
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.asusrouter import install
from custom_components.asusrouter.install import (
    SETTLE_READS,
    async_wait_installed,
)
from tests.helpers import access_error

NEW = ARFirmware.from_string("3.0.0.6.102_40931-g1a2b3c4")
OLD = ARFirmware.from_string("3.0.0.6.102_40000-g1a2b3c4")
UPTIME = 5000


@pytest.fixture(autouse=True)
def _no_wait() -> Iterator[None]:
    """Poll without waiting."""

    with patch.object(install, "POLL_INTERVAL", timedelta()):
        yield


def _get_entry(*reads: Any) -> Mock:
    """Create an entry whose device answers with the given reads.

    A read is an error, or the firmware and the uptime.
    """

    identity = Mock(firmware=OLD, uptime=UPTIME)
    queue = iter(reads)

    async def fetch(_: Any) -> None:
        """Take the next read, the entry is unloaded after the last one."""

        read = next(queue, None)
        if read is None:
            entry.state = ConfigEntryState.NOT_LOADED
        elif isinstance(read, Exception):
            raise read
        else:
            identity.firmware, identity.uptime = read

    entry = Mock(state=ConfigEntryState.LOADED, title="Router")
    entry.runtime_data.bridge = Mock(
        identity=identity, async_fetch=Mock(side_effect=fetch)
    )

    return entry


async def test_installed() -> None:
    """Test that the wait survives the downtime and ends on the new version."""

    reads = [
        (OLD, UPTIME + 10),
        AsusRouterError(),
        TimeoutError(),
        # The firmware is read after the restart is seen
        (OLD, 10),
        (None, None),
        (NEW, 20),
    ]
    entry = _get_entry(*reads, (NEW, 30))

    await async_wait_installed(entry)

    assert entry.runtime_data.bridge.async_fetch.call_count == len(reads)
    assert entry.state is ConfigEntryState.LOADED


async def test_not_installed() -> None:
    """Test that a restart with the old version is a failure."""

    entry = _get_entry(
        *((OLD, uptime) for uptime in range(10, 10 + SETTLE_READS + 1))
    )

    with pytest.raises(HomeAssistantError) as error:
        await async_wait_installed(entry)

    assert error.value.translation_key == "firmware_not_installed"
    assert entry.runtime_data.bridge.async_fetch.call_count == SETTLE_READS


async def test_refused_login() -> None:
    """Test that a refused login is not repeated."""

    entry = _get_entry(access_error(ARAccessError.CREDENTIALS), (NEW, 20))

    await async_wait_installed(entry)

    entry.runtime_data.bridge.async_fetch.assert_called_once()


async def test_timeout() -> None:
    """Test that a device which never comes back is a failure."""

    with (
        patch.object(install, "INSTALL_TIMEOUT", timedelta()),
        pytest.raises(HomeAssistantError) as error,
    ):
        await async_wait_installed(_get_entry())

    assert error.value.translation_key == "firmware_timeout"


async def test_unloaded() -> None:
    """Test that an unloaded entry ends the wait."""

    entry = _get_entry()

    await async_wait_installed(entry)

    entry.runtime_data.bridge.async_fetch.assert_called_once()
