"""Tests for the clients module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsCountSourceUniversal,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.tools.identifiers import IpAddress, MacAddress
from homeassistant.const import EntityCategory
import pytest

from custom_components.asusrouter.clients import (
    async_clean_up_clients,
    get_client_device_info,
)
from custom_components.asusrouter.helpers import get_filled, get_whole
from custom_components.asusrouter.modules.clients import (
    BUTTONS,
    EVENTS,
    SENSORS,
    TRACKERS,
)

CLIENT_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:10")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
(CLEAN_UP,) = BUTTONS
NEW, ONLINE, OFFLINE = EVENTS
(CONNECTED,) = SENSORS
(TRACKER,) = TRACKERS


@pytest.mark.parametrize("serves_itself", [True, False])
@pytest.mark.parametrize(
    "description", [CLEAN_UP, NEW, ONLINE, OFFLINE, CONNECTED, TRACKER]
)
def test_supported(description: Any, serves_itself: bool) -> None:
    """Test that every client entity is served by its device only."""

    bridge = Mock(serves_itself=serves_itself)

    assert description.supported_fn(bridge) is serves_itself


def test_clean_up() -> None:
    """Test that the button cleans up the clients in Home Assistant."""

    assert CLEAN_UP.unique_id_name == "Clean up clients"
    assert CLEAN_UP.source is ARClientsSourceUniversal
    assert CLEAN_UP.press_fn is async_clean_up_clients
    assert CLEAN_UP.action_fn is None
    assert CLEAN_UP.entity_category is EntityCategory.CONFIG
    assert CLEAN_UP.data_fn is get_filled


@pytest.mark.parametrize(
    ("data", "expected"),
    [({NODE_MAC: 3, CLIENT_MAC: 4}, 7), ({NODE_MAC: 0}, 0)],
)
def test_connected_devices(data: dict[MacAddress, int], expected: int) -> None:
    """Test that the clients of every node are added up."""

    assert CONNECTED.unique_id_name == "Connected Devices"
    assert CONNECTED.source is ARClientsCountSourceUniversal
    assert CONNECTED.value_fn(data) == expected


def test_connected_devices_unread() -> None:
    """Test that nothing is counted before the clients are read."""

    assert CONNECTED.data_fn is get_filled


def test_tracker() -> None:
    """Test that every reported client gets a disabled tracker."""

    client = ARClient(
        mac=CLIENT_MAC,
        online=True,
        name="Phone",
        connection=ARClientConnection(ip=IpAddress.from_value("192.0.2.10")),
    )
    data = {CLIENT_MAC: client}

    assert TRACKER.source is ARClientsSourceUniversal
    assert TRACKER.entity_registry_enabled_default is False
    assert TRACKER.remove_missing is False
    assert TRACKER.device_info_fn is get_client_device_info
    assert TRACKER.data_fn is get_whole
    assert TRACKER.keys_fn is not None
    assert TRACKER.item_fn is not None
    assert TRACKER.unique_id_fn is not None
    assert set(TRACKER.keys_fn(data)) == {CLIENT_MAC}
    assert TRACKER.item_fn(data, CLIENT_MAC) is client
    assert TRACKER.unique_id_fn(CLIENT_MAC) == "aa:bb:cc:dd:ee:10"
    assert TRACKER.value_fn(client) is True
    assert TRACKER.ip_fn(client) == "192.0.2.10"
    assert TRACKER.hostname_fn(client) == "Phone"


def test_tracker_offline() -> None:
    """Test that an offline client has no IP address."""

    assert TRACKER.ip_fn(ARClient(mac=CLIENT_MAC)) is None


OTHER_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:11")
GONE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:12")


def _client(mac: MacAddress, online: bool) -> ARClient:
    """Create a client with the given state."""

    return ARClient(mac=mac, online=online)


@pytest.mark.parametrize(
    ("description", "key", "enabled", "event_type"),
    [
        (NEW, "New client", True, "new"),
        (ONLINE, "Client connected", False, "connected"),
        (OFFLINE, "Client disconnected", False, "disconnected"),
    ],
)
def test_event(
    description: Any, key: str, enabled: bool, event_type: str
) -> None:
    """Test that every client event follows the clients of the device."""

    assert description.unique_id_name == key
    assert description.source is ARClientsSourceUniversal
    assert description.event_types == [event_type]
    assert description.entity_registry_enabled_default is enabled
    # An empty list is no proof that every client is gone
    assert description.data_fn is get_filled


# Previous read: online, offline and gone (online) clients
PREVIOUS = {
    CLIENT_MAC: _client(CLIENT_MAC, online=True),
    OTHER_MAC: _client(OTHER_MAC, online=False),
    GONE_MAC: _client(GONE_MAC, online=True),
}


@pytest.mark.parametrize(
    ("description", "current", "expected"),
    [
        # A client never seen before, only when online
        (NEW, {NODE_MAC: _client(NODE_MAC, online=True)}, [NODE_MAC]),
        (NEW, {NODE_MAC: _client(NODE_MAC, online=False)}, []),
        # An offline client coming online is no new one
        (NEW, {OTHER_MAC: _client(OTHER_MAC, online=True)}, []),
        # Coming online from offline or from nowhere
        (
            ONLINE,
            {
                OTHER_MAC: _client(OTHER_MAC, online=True),
                NODE_MAC: _client(NODE_MAC, online=True),
            },
            [OTHER_MAC, NODE_MAC],
        ),
        (ONLINE, PREVIOUS, []),
        # Going offline or gone from the list
        (
            OFFLINE,
            {CLIENT_MAC: _client(CLIENT_MAC, online=False)},
            [CLIENT_MAC, GONE_MAC],
        ),
        (OFFLINE, PREVIOUS, []),
    ],
)
def test_event_changes(
    description: Any,
    current: dict[MacAddress, ARClient],
    expected: list[MacAddress],
) -> None:
    """Test that every event fires for its own changes of the clients."""

    changes = description.changes_fn(PREVIOUS, current)

    assert [client.mac for client in changes] == expected


def test_event_disconnected_last_known() -> None:
    """Test that a gone client reports its last known data."""

    offline = _client(CLIENT_MAC, online=False)

    changes = OFFLINE.changes_fn(PREVIOUS, {CLIENT_MAC: offline})

    assert changes == [offline, PREVIOUS[GONE_MAC]]


@pytest.mark.parametrize("description", EVENTS)
def test_event_attributes(description: Any) -> None:
    """Test that an event reports the client and its connection."""

    since = datetime(2026, 12, 1, 8, 30, tzinfo=UTC)
    client = ARClient(
        mac=CLIENT_MAC,
        online=True,
        name="Phone",
        connection=ARClientConnection(
            type=ARConnectionType.WIRELESS,
            ip=IpAddress.from_value("192.0.2.10"),
            node=NODE_MAC,
            guest=True,
            connected_since=since,
        ),
    )

    assert description.event_attributes_fn(client) == {
        "mac": "aa:bb:cc:dd:ee:10",
        "ip": "192.0.2.10",
        "name": "Phone",
        "connection_type": "wireless",
        "node": "aa:bb:cc:dd:ee:02",
        "guest": True,
        "connected_since": since,
    }


def test_event_attributes_offline() -> None:
    """Test that a client without a connection reports no connection."""

    assert NEW.event_attributes_fn(_client(CLIENT_MAC, online=False)) == {
        "mac": "aa:bb:cc:dd:ee:10",
        "ip": None,
        "name": None,
        "connection_type": None,
        "node": None,
        "guest": False,
        "connected_since": None,
    }
