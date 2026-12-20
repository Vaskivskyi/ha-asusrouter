"""Tests for the event module."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import Mock, patch

from custom_components.asusrouter import event
from custom_components.asusrouter.event import AREvent
from custom_components.asusrouter.helpers import get_filled
from custom_components.asusrouter.modules import EVENTS
from tests.helpers import MAC, assert_setup_entry

# Fires for every key added since the previous read
DESCRIPTION = replace(
    EVENTS[0],
    data_fn=get_filled,
    changes_fn=lambda previous, current: [
        key for key in current if key not in previous
    ],
    event_attributes_fn=lambda key: {"key": key},
)
EVENT_TYPE = "new"


async def test_setup_entry() -> None:
    """Test that every event is added."""

    await assert_setup_entry(event, EVENTS, AREvent)


async def _get_event(data: Any, success: bool = True) -> AREvent:
    """Create the event added to Home Assistant with the data read so far."""

    coordinator = Mock(data=data, last_update_success=success)
    entity = AREvent(coordinator, DESCRIPTION, MAC)
    await entity.async_added_to_hass()

    return entity


def _update(
    entity: AREvent, data: Any, success: bool = True
) -> tuple[Mock, Mock]:
    """Pass a new read to the event, return its trigger and write mocks."""

    entity.coordinator.data = data
    entity.coordinator.last_update_success = success
    with (
        patch.object(AREvent, "_trigger_event") as trigger,
        patch.object(AREvent, "async_write_ha_state") as write,
    ):
        entity._handle_coordinator_update()

    return trigger, write


async def test_fires_changes() -> None:
    """Test that every change fires its own written event."""

    entity = await _get_event({"a": 1})

    trigger, write = _update(entity, {"a": 1, "b": 2, "c": 3})

    assert [call.args for call in trigger.call_args_list] == [
        (EVENT_TYPE, {"key": "b"}),
        (EVENT_TYPE, {"key": "c"}),
    ]
    # Each event, then the state of the entity
    assert write.call_count == trigger.call_count + 1


async def test_compares_with_last_read() -> None:
    """Test that a change fires once, compared with the read before."""

    entity = await _get_event({"a": 1})
    _update(entity, {"a": 1, "b": 2})

    trigger, _ = _update(entity, {"a": 1, "b": 2})

    trigger.assert_not_called()


async def test_first_read_is_start() -> None:
    """Test that nothing fires for the data read before the event."""

    entity = await _get_event(None, success=False)

    trigger, write = _update(entity, {"a": 1})
    assert trigger.call_count == 0
    write.assert_called_once()

    trigger, _ = _update(entity, {"a": 1, "b": 2})
    assert [call.args for call in trigger.call_args_list] == [
        (EVENT_TYPE, {"key": "b"})
    ]


async def test_skips_failed_read() -> None:
    """Test that a failed read neither fires nor replaces the last read."""

    entity = await _get_event({"a": 1})

    trigger, _ = _update(entity, {"b": 2}, success=False)
    assert trigger.call_count == 0

    trigger, _ = _update(entity, {"a": 1, "c": 3})
    assert [call.args for call in trigger.call_args_list] == [
        (EVENT_TYPE, {"key": "c"})
    ]


async def test_skips_empty_read() -> None:
    """Test that an empty read neither fires nor replaces the last read."""

    entity = await _get_event({"a": 1})

    trigger, _ = _update(entity, {})
    assert trigger.call_count == 0

    trigger, _ = _update(entity, {"a": 1})
    assert trigger.call_count == 0
