"""Tests for the device tracker module."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any
from unittest.mock import Mock, patch

from asusrouter.modules.clients import ARClient, ARClientConnection
from asusrouter.tools.identifiers import IpAddress, MacAddress
from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.asusrouter import (
    device_tracker,
    entity as entity_module,
)
from custom_components.asusrouter.const import (
    CONF_TRACKER_ATTRIBUTES,
    SUBENTRY_CLIENT,
)
from custom_components.asusrouter.device_tracker import ARTracker
from custom_components.asusrouter.modules import TRACKERS
from custom_components.asusrouter.modules.monitored import (
    TRACKERS as MONITORED_TRACKERS,
)
from custom_components.asusrouter.tracker_attributes import TRACKER_ATTRIBUTES
from tests.helpers import COMPONENT, assert_setup_entry

ROUTER = MacAddress.from_value("AA:BB:CC:DD:EE:01")
CLIENT_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:10")
(MONITORED_TRACKER,) = MONITORED_TRACKERS
CLIENT = ARClient(
    mac=CLIENT_MAC,
    online=True,
    name="Phone",
    connection=ARClientConnection(ip=IpAddress.from_value("192.168.1.10")),
)


async def test_setup_entry() -> None:
    """Test that every client tracker is added."""

    await assert_setup_entry(device_tracker, TRACKERS, ARTracker)


def _get_tracker(
    data: Any,
    success: bool = True,
    link: str | None = None,
    options: dict[str, Any] | None = None,
) -> ARTracker:
    """Create the tracker of the test client."""

    coordinator = Mock(data=data, last_update_success=success)
    coordinator.config_entry.subentries = {}
    coordinator.config_entry.options = options or {}
    with (
        patch(
            "custom_components.asusrouter.entity.dr."
            "async_get_device_id_by_identifier",
            return_value="router",
        ),
        patch.object(device_tracker, "get_client_link", return_value=link),
    ):
        return ARTracker(coordinator, TRACKERS[0], ROUTER, CLIENT_MAC)


def test_tracker() -> None:
    """Test that a tracker reports its client."""

    tracker = _get_tracker({CLIENT_MAC: CLIENT})

    # The same unique_id as before, not the MAC alone
    assert tracker.unique_id == "aa:bb:cc:dd:ee:01_aa:bb:cc:dd:ee:10"
    assert tracker.available is True
    assert tracker.is_connected is True
    assert tracker.ip_address == "192.168.1.10"
    assert tracker.mac_address == "aa:bb:cc:dd:ee:10"
    assert tracker.hostname == "Phone"
    assert tracker.name is None
    assert isinstance(tracker.device_info, DeviceInfo)
    assert tracker.device_info.via_device_id == "router"


def test_tracker_attributes() -> None:
    """Test that only the attributes enabled in the options are added."""

    data = {CLIENT_MAC: CLIENT}
    options = {CONF_TRACKER_ATTRIBUTES: ["name"]}

    assert _get_tracker(data).extra_state_attributes == {}
    assert _get_tracker(data, options=options).extra_state_attributes == {
        "name": "Phone"
    }
    assert _get_tracker({}, options=options).extra_state_attributes == {}
    assert ARTracker._unrecorded_attributes == set(TRACKER_ATTRIBUTES)


def test_tracker_linked() -> None:
    """Test that a known client keeps the link to its node."""

    tracker = _get_tracker({CLIENT_MAC: CLIENT}, link="node")

    assert isinstance(tracker.device_info, DeviceInfo)
    assert tracker.device_info.via_device_id == "node"


def test_tracker_offline() -> None:
    """Test that an offline client is away without an IP address."""

    tracker = _get_tracker(
        {CLIENT_MAC: ARClient(mac=CLIENT_MAC, online=False)}
    )

    assert tracker.is_connected is False
    assert tracker.ip_address is None
    assert tracker.hostname is None


def test_tracker_forgotten() -> None:
    """Test that a client the device no longer reports is away."""

    tracker = _get_tracker({})

    assert tracker.available is True
    assert tracker.is_connected is False
    assert tracker.ip_address is None
    assert tracker.hostname is None


def test_tracker_unread() -> None:
    """Test that a failed read makes the tracker unavailable."""

    assert _get_tracker({CLIENT_MAC: CLIENT}, success=False).available is False


def test_tracker_icons() -> None:
    """Test that a tracker has an icon for its state."""

    icons = json.loads((COMPONENT / "icons.json").read_text("utf-8"))

    assert icons["entity"]["device_tracker"]["client"] == {
        "default": "mdi:lan-disconnect",
        "state": {"home": "mdi:lan-connect"},
    }


def test_tracker_monitored() -> None:
    """Test that the tracker of a monitored MAC is named by its MAC."""

    coordinator = Mock(data={CLIENT_MAC: CLIENT})
    coordinator.config_entry.subentries = {
        "subentry": Mock(subentry_type=SUBENTRY_CLIENT)
    }
    with patch.object(
        entity_module, "get_subentry_device", return_value=Mock(id="monitored")
    ):
        tracker = ARTracker(
            coordinator,
            replace(TRACKERS[0], subentry_fn=lambda *_: "subentry"),
            ROUTER,
            CLIENT_MAC,
        )

    assert tracker.subentry_id == "subentry"
    # Only the MAC, so the device is never renamed
    assert tracker.device_info == DeviceInfo(
        connections={("mac", "aa:bb:cc:dd:ee:10")}
    )
    assert tracker.name == "aa:bb:cc:dd:ee:10"
    # The whole client is the one turned on
    assert tracker.entity_registry_enabled_default is False


def test_tracker_whole_client() -> None:
    """Test that the tracker of a whole monitored client has no MAC."""

    coordinator = Mock(data={CLIENT_MAC: CLIENT})
    coordinator.config_entry.subentries = {
        "sub": Mock(subentry_type=SUBENTRY_CLIENT)
    }
    with patch.object(entity_module, "get_subentry_device"):
        tracker = ARTracker(coordinator, MONITORED_TRACKER, ROUTER, "sub")

    assert tracker.mac_address is None
    assert tracker.device_info is None
    assert tracker.unique_id == "aa:bb:cc:dd:ee:01_sub"

    # Its own attributes only, the options are for the single MACs
    coordinator.config_entry.options = {CONF_TRACKER_ATTRIBUTES: ["name"]}
    with patch.object(
        ARTracker, "_device_data", Mock(group=Mock(client=CLIENT))
    ):
        assert tracker.extra_state_attributes == {
            "active_mac": "aa:bb:cc:dd:ee:10"
        }
