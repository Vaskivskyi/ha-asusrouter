"""Tests for the clients module."""

from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
    ARClientsCount,
    ARClientsCountSourceUniversal,
    ARClientsRescanAction,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory
import pytest

from custom_components.asusrouter import clients
from custom_components.asusrouter.clients import (
    async_clean_up_clients,
    get_client_device_info,
    is_client_added,
)
from custom_components.asusrouter.helpers import (
    get_client_subentry,
    get_connected,
    get_disconnected,
    get_filled,
    get_new,
    get_whole,
)
from custom_components.asusrouter.modules.clients import (
    BUTTONS,
    EVENTS,
    SENSORS,
    TRACKERS,
)

CLIENT_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:10")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
COUNT = 3
CLEAN_UP, RESCAN = BUTTONS
NEW, ONLINE, OFFLINE = EVENTS
CONNECTED, GUEST, LATEST, NODE_CONNECTED, ROUTER_CONNECTED = SENSORS
SINCE = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 1, 11, 0, tzinfo=UTC)
(TRACKER,) = TRACKERS


@pytest.mark.parametrize("serves_itself", [True, False])
@pytest.mark.parametrize(
    "description",
    [
        CLEAN_UP,
        RESCAN,
        NEW,
        ONLINE,
        OFFLINE,
        CONNECTED,
        GUEST,
        LATEST,
        TRACKER,
    ],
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


def test_rescan() -> None:
    """Test that the button asks the device to rescan its clients."""

    assert RESCAN.unique_id_name == "Rescan clients"
    assert RESCAN.source is ARClientsSourceUniversal
    assert RESCAN.action_fn is not None
    assert isinstance(RESCAN.action_fn(None), ARClientsRescanAction)
    assert RESCAN.press_fn is None
    assert RESCAN.entity_category is EntityCategory.CONFIG
    assert RESCAN.entity_registry_enabled_default is False
    assert RESCAN.data_fn is get_filled


@pytest.mark.parametrize(
    ("nodes", "expected"),
    [({NODE_MAC: 3, CLIENT_MAC: 4}, 7), ({NODE_MAC: 0}, 0), ({}, None)],
)
def test_connected_devices(
    nodes: dict[MacAddress, int], expected: int | None
) -> None:
    """Test that the total of every node is reported."""

    assert CONNECTED.unique_id_name == "Connected Devices"
    assert CONNECTED.source is ARClientsCountSourceUniversal
    assert CONNECTED.data_fn is get_whole
    assert CONNECTED.value_fn(ARClientsCount(nodes=nodes)) == expected


def _get_client(
    mac: str, *, online: bool = True, guest: bool = False, since: Any = None
) -> ARClient:
    """Get a client connected at the given time."""

    return ARClient(
        mac=MacAddress.from_value(mac),
        online=online,
        connection=ARClientConnection(guest=guest, connected_since=since),
    )


@pytest.mark.parametrize(
    ("description", "unique_id_name"),
    [
        (GUEST, "Connected GuestNetwork Devices"),
        (LATEST, "Latest Connected"),
    ],
)
def test_summary_sensor(description: Any, unique_id_name: str) -> None:
    """Test that the client list summary sensors are disabled."""

    assert description.unique_id_name == unique_id_name
    assert description.source is ARClientsSourceUniversal
    assert description.data_fn is get_filled
    assert description.entity_registry_enabled_default is False
    assert description.entity_category is EntityCategory.DIAGNOSTIC


def test_guest_connected_devices() -> None:
    """Test that only the online guests are counted."""

    clients = [
        _get_client("AA:BB:CC:DD:EE:10", guest=True),
        _get_client("AA:BB:CC:DD:EE:11", guest=True, online=False),
        _get_client("AA:BB:CC:DD:EE:12"),
    ]

    assert GUEST.value_fn({c.mac: c for c in clients}) == 1


@pytest.mark.parametrize(
    ("clients", "expected"),
    [
        (
            [
                _get_client("AA:BB:CC:DD:EE:10", since=SINCE),
                _get_client("AA:BB:CC:DD:EE:11", since=LATER),
            ],
            LATER,
        ),
        ([_get_client("AA:BB:CC:DD:EE:10")], None),
        ([], None),
    ],
)
def test_latest_connected(
    clients: list[ARClient], expected: datetime | None
) -> None:
    """Test that the latest connection time is the state."""

    assert LATEST.device_class is SensorDeviceClass.TIMESTAMP
    assert LATEST.value_fn({c.mac: c for c in clients}) == expected


@pytest.mark.parametrize("serves_mesh", [True, False])
@pytest.mark.parametrize("description", [NODE_CONNECTED, ROUTER_CONNECTED])
def test_own_connected_devices_supported(
    description: Any, serves_mesh: bool
) -> None:
    """Test that the clients of each device are counted only with AiMesh."""

    bridge = Mock(serves_mesh=serves_mesh)

    assert description.supported_fn(bridge) is serves_mesh


@pytest.mark.parametrize("description", [NODE_CONNECTED, ROUTER_CONNECTED])
def test_own_connected_devices(description: Any) -> None:
    """Test that a device reports the count of its own clients."""

    assert description.translation_key == "connected_devices"
    assert description.source is ARClientsCountSourceUniversal
    # The count of the device is read from the counts of every node
    assert description.data_fn is None
    assert description.value_fn(COUNT) == COUNT


def test_node_connected_devices() -> None:
    """Test that the router serves the count of every node."""

    assert NODE_CONNECTED.unique_id_name == "Connected Devices"
    assert NODE_CONNECTED.on_device is False
    assert NODE_CONNECTED.covers_mesh is True
    assert NODE_CONNECTED.node_source is not None
    assert (
        NODE_CONNECTED.node_source(NODE_MAC) is ARClientsCountSourceUniversal
    )


def test_router_connected_devices() -> None:
    """Test that the router counts its own clients apart from the total."""

    assert ROUTER_CONNECTED.unique_id_name == "Own Connected Devices"
    assert ROUTER_CONNECTED.on_device is True
    assert ROUTER_CONNECTED.node_source is None
    assert CONNECTED.translation_key == "total_connected_devices"


def test_tracker() -> None:
    """Test that a reported client gets a disabled tracker."""

    client = ARClient(
        mac=CLIENT_MAC,
        online=True,
        name="Phone",
        connection=ARClientConnection(ip=IpAddress.from_value("192.0.2.10")),
    )
    data = {
        CLIENT_MAC: client,
        # Kept from an earlier read
        NODE_MAC: ARClient(mac=NODE_MAC, reported=False),
    }

    assert TRACKER.source is ARClientsSourceUniversal
    assert TRACKER.entity_registry_enabled_default is False
    assert TRACKER.remove_missing is False
    assert TRACKER.device_info_fn is not None
    assert TRACKER.device_info_fn(
        NODE_MAC, "router", CLIENT_MAC, client
    ) == get_client_device_info("router", CLIENT_MAC, client)
    assert TRACKER.subentry_fn is get_client_subentry
    assert TRACKER.data_fn is get_whole
    assert TRACKER.keys_fn is not None
    assert TRACKER.item_fn is not None
    assert TRACKER.unique_id_fn is not None
    assert set(TRACKER.keys_fn(data)) == {CLIENT_MAC}
    assert TRACKER.new_key_fn is is_client_added
    assert TRACKER.item_fn(data, CLIENT_MAC) is client
    assert TRACKER.unique_id_fn(CLIENT_MAC) == "aa:bb:cc:dd:ee:10"
    assert TRACKER.value_fn(client) is True
    assert TRACKER.ip_fn(client) == "192.0.2.10"
    assert TRACKER.hostname_fn(client) == "Phone"


def test_tracker_offline() -> None:
    """Test that an offline client has no IP address."""

    assert TRACKER.ip_fn(ARClient(mac=CLIENT_MAC)) is None


@pytest.mark.parametrize(
    ("description", "key", "enabled", "event_type", "changes_fn"),
    [
        (NEW, "New client", True, "new", get_new),
        (ONLINE, "Client connected", False, "connected", get_connected),
        (
            OFFLINE,
            "Client disconnected",
            False,
            "disconnected",
            get_disconnected,
        ),
    ],
)
def test_event(
    description: Any,
    key: str,
    enabled: bool,
    event_type: str,
    changes_fn: Any,
) -> None:
    """Test that every client event follows the clients of the device."""

    assert description.unique_id_name == key
    assert description.source is ARClientsSourceUniversal
    assert description.event_types == [event_type]
    assert description.entity_registry_enabled_default is enabled
    assert description.changes_fn is changes_fn
    # An empty list is no proof that every client is gone
    assert description.data_fn is get_filled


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
            ssid=Ssid.from_value("Home"),
            guest=True,
            connected_since=since,
            links=[ARClientLink(band=ARWiFiBand.BAND_5G1)],
        ),
    )

    assert description.event_attributes_fn(client) == {
        "mac": "aa:bb:cc:dd:ee:10",
        "ip_address": "192.0.2.10",
        "name": "Phone",
        "connection_type": "wireless",
        "band": "5g1",
        "ssid": "Home",
        "node": "aa:bb:cc:dd:ee:02",
        "guest": True,
        "connected_since": since,
    }


def test_event_attributes_offline() -> None:
    """Test that a client without a connection reports no connection."""

    assert NEW.event_attributes_fn(ARClient(mac=CLIENT_MAC)) == {
        "mac": "aa:bb:cc:dd:ee:10",
        "ip_address": None,
        "name": None,
        "connection_type": None,
        "band": None,
        "ssid": None,
        "node": None,
        "guest": False,
        "connected_since": None,
    }


@pytest.mark.parametrize(
    ("connection", "expected"),
    [
        (ARClientConnection(type=ARConnectionType.WIRED), None),
        (ARClientConnection(links=[ARClientLink()]), None),
        (
            ARClientConnection(links=[ARClientLink(band=ARWiFiBand.UNKNOWN)]),
            None,
        ),
        (
            ARClientConnection(
                mlo=True, links=[ARClientLink(band=ARWiFiBand.BAND_6G1)]
            ),
            "mlo",
        ),
    ],
    ids=["wired", "no_band", "unknown", "mlo"],
)
def test_event_band(connection: ARClientConnection, expected: Any) -> None:
    """Test that only a wireless client with a known band reports one."""

    client = ARClient(mac=CLIENT_MAC, online=True, connection=connection)

    assert NEW.event_attributes_fn(client)["band"] == expected


def test_event_band_strings() -> None:
    """Test that every band an event can report has a name."""

    path = Path(clients.__file__).parent / "strings.json"
    events = json.loads(path.read_text(encoding="utf-8"))["entity"]["event"]
    bands = {band.value for band in ARWiFiBand if band.name != "UNKNOWN"}

    for description in EVENTS:
        attributes = events[description.translation_key]["state_attributes"]
        assert set(attributes["band"]["state"]) == {*bands, "mlo"}
