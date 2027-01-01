"""Tests for the sensor module."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.asusrouter import sensor
from custom_components.asusrouter.modules import SENSORS, aimesh
from custom_components.asusrouter.sensor import (
    ARLastSeenSensor,
    ARSensor,
    get_sensor,
)
from tests.helpers import DEVICE_DATA, MAC, assert_setup_entry

VALUE = 42


async def test_setup_entry() -> None:
    """Test that every sensor of the device and its nodes is added."""

    await assert_setup_entry(sensor, SENSORS, get_sensor)


def test_native_value() -> None:
    """Test that the value is read from the device data."""

    value_fn = Mock(return_value=VALUE)
    description = replace(aimesh.SENSORS[0], value_fn=value_fn, data_fn=None)
    coordinator = Mock(get_device=Mock(return_value=DEVICE_DATA))

    entity = ARSensor(coordinator, description, MAC)

    assert entity.native_value == VALUE
    value_fn.assert_called_once_with(DEVICE_DATA)


NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
HANDSHAKE = NOW - timedelta(minutes=5)
RESTORED = NOW - timedelta(days=1)
LAST_SEEN = next(item for item in SENSORS if item.key == "monitored_last_seen")


def _get_client(
    online: bool = False, vpn: bool = False, seen: datetime | None = None
) -> Any:
    """Create the state of a monitored client."""

    return SimpleNamespace(
        group=SimpleNamespace(online=online),
        vpn=object() if vpn else None,
        vpn_seen=seen,
    )


def test_get_sensor() -> None:
    """Test that only the last seen sensor has a class of its own."""

    coordinator = Mock(config_entry=Mock(subentries={}))

    assert type(get_sensor(coordinator, aimesh.SENSORS[0], MAC)) is ARSensor
    assert isinstance(
        get_sensor(coordinator, LAST_SEEN, MAC, "phone"), ARLastSeenSensor
    )


@pytest.mark.parametrize(
    ("clients", "expected"),
    [
        # Never seen since the start
        ([_get_client()], RESTORED),
        ([_get_client(online=True)], None),
        ([_get_client(vpn=True)], None),
        ([None], RESTORED),
        # Left home without the VPN
        ([_get_client(online=True), _get_client()], NOW),
        # Left home, then the VPN
        (
            [
                _get_client(vpn=True),
                _get_client(online=True),
                _get_client(vpn=True, seen=HANDSHAKE),
            ],
            None,
        ),
        # Off the VPN, the handshake was the last sign
        (
            [_get_client(vpn=True), _get_client(seen=HANDSHAKE)],
            HANDSHAKE,
        ),
        # Both ended at home, the later one counts
        (
            [
                _get_client(online=True),
                _get_client(vpn=True, seen=HANDSHAKE),
                _get_client(seen=HANDSHAKE),
            ],
            NOW,
        ),
        # The time stays until the client is back
        (
            [_get_client(online=True), _get_client(), _get_client()],
            NOW,
        ),
        # Its profile was taken away
        ([_get_client(vpn=True), _get_client()], None),
    ],
)
async def test_last_seen(
    clients: list[Any], expected: datetime | None
) -> None:
    """Test that the time is set once the client is on neither network."""

    entity = ARLastSeenSensor(
        Mock(config_entry=Mock(subentries={})), LAST_SEEN, MAC, "phone"
    )
    with (
        patch.object(
            ARLastSeenSensor, "_device_data", clients[0], create=True
        ),
        patch.object(sensor.dt_util, "utcnow", return_value=NOW),
        patch.object(
            entity,
            "async_get_last_sensor_data",
            AsyncMock(return_value=Mock(native_value=RESTORED)),
        ),
        patch.object(entity, "async_write_ha_state") as write,
    ):
        await entity.async_added_to_hass()
        for client in clients[1:]:
            with patch.object(ARLastSeenSensor, "_device_data", client):
                entity._handle_coordinator_update()

    assert entity.native_value == expected
    assert write.call_count == len(clients) - 1


@pytest.mark.parametrize("data", [None, Mock(native_value="text")])
async def test_last_seen_not_restored(data: Any) -> None:
    """Test that only a saved time is restored."""

    entity = ARLastSeenSensor(
        Mock(config_entry=Mock(subentries={})), LAST_SEEN, MAC, "phone"
    )
    with (
        patch.object(ARLastSeenSensor, "_device_data", _get_client()),
        patch.object(
            entity, "async_get_last_sensor_data", AsyncMock(return_value=data)
        ),
    ):
        await entity.async_added_to_hass()

    assert entity.native_value is None
