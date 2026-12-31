"""Tests for the helpers module."""

from __future__ import annotations

from enum import Enum
from typing import Any
from unittest.mock import Mock, patch

from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.firmware.note import parse_firmware_note
from asusrouter.modules.port_forwarding import ARPortForwardingProtocol
from asusrouter.tools.identifiers import (
    Hostname,
    IpAddress,
    MacAddress,
    Serial,
)
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
import pytest

from custom_components.asusrouter import helpers
from custom_components.asusrouter.const import (
    CONF_MACS,
    CONF_VPN_PROFILES,
    DOMAIN,
    SUBENTRY_CLIENT,
    SUBENTRY_OTHER_CLIENTS,
)
from custom_components.asusrouter.helpers import (
    get_client_subentry,
    get_connected,
    get_device_macs,
    get_disconnected,
    get_filled,
    get_item,
    get_monitored,
    get_monitored_profiles,
    get_monitored_subentry,
    get_new,
    get_other_subentry,
    get_subentry_device,
    get_whole,
    is_client_device,
    is_monitored_subentry,
    mask_macs,
    to_identifier,
    to_mac,
    to_markdown,
    to_option,
    to_options,
    to_serial,
    to_str,
    to_unique_id,
    to_value,
    to_version,
)


class _State(Enum):
    """Test enum with an unknown member."""

    UNKNOWN = -999
    ON = 1
    OFF_LINE = 2


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        (None, None),
        # A paragraph keeps its lines
        ("One, two.\nThree.", "One, two.  \nThree."),
        (
            "Intro, one.\nFixes:\n- A\n2. B\nThanks, C.",
            "Intro, one.\n\n**Fixes:**\n\n- A\n- B\n\nThanks, C.",
        ),
        # Nothing in a note is formatting
        ("*A* <b> [c] _d_", "\\*A\\* \\<b\\> \\[c\\] \\_d\\_"),
        ("# One", "\\# One"),
        ("1.2 GHz", "1\\.2 GHz"),
        # Links stay links
        ("https://example.com/a_b-c", "https://example.com/a_b-c"),
    ],
)
def test_to_markdown(note: str | None, expected: str | None) -> None:
    """Test that a release note keeps its structure and characters."""

    assert to_markdown(parse_firmware_note(note)) == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (None, None),
        ({}, None),
        ([1], None),
        ({"key": 1}, {"key": 1}),
    ],
)
def test_get_filled(data: Any, expected: Any) -> None:
    """Test that only filled data is returned."""

    assert get_filled(data) == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (None, None),
        ([1], None),
        ({}, None),
        ({"key": 1}, 1),
    ],
)
def test_get_item(data: Any, expected: Any) -> None:
    """Test that an item is read only from a dict."""

    assert get_item(data, "key") == expected


@pytest.mark.parametrize("data", [None, {}, {"key": 1}, False])
def test_get_whole(data: Any) -> None:
    """Test that the whole data is returned as read."""

    assert get_whole(data) is data


def test_mask_macs() -> None:
    """Test that every MAC is masked and anything else is kept."""

    mac = MacAddress.from_value("aa:bb:cc:dd:ee:01")
    masked = str(mac.mask())

    assert mask_macs(
        {
            "macs": (str(mac),),
            "nested": [{"mac": str(mac)}],
            "ports": [f"{mac}_L2"],
            "title": "TV",
            "type": "other_clients",
            "version": 6,
        }
    ) == {
        "macs": [masked],
        "nested": [{"mac": masked}],
        "ports": [f"{masked}_L2"],
        "title": "TV",
        "type": "other_clients",
        "version": 6,
    }


def test_to_identifier() -> None:
    """Test that a MAC is converted to a device identifier."""

    mac = MacAddress.from_value("AA:BB:CC:DD:EE:01")

    assert to_identifier(mac) == (DOMAIN, "aa:bb:cc:dd:ee:01")


def test_to_mac() -> None:
    """Test that a MAC is converted to its Home Assistant format."""

    mac = MacAddress.from_value("AA:BB:CC:DD:EE:01")

    assert to_mac(mac) == "aa:bb:cc:dd:ee:01"


@pytest.mark.parametrize(
    ("serial", "expected"),
    [(Serial("R2FAKE000000ABC"), "R2FAKE000000ABC"), (None, None)],
    ids=["serial", "missing"],
)
def test_to_serial(serial: Serial | None, expected: str | None) -> None:
    """Test that a serial is converted to plain text."""

    result = to_serial(serial)

    assert result == expected
    assert result is None or type(result) is str


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("on", None),
        (_State.UNKNOWN, None),
        (_State.ON, "on"),
        (_State.OFF_LINE, "off_line"),
    ],
)
def test_to_option(value: Any, expected: str | None) -> None:
    """Test that an enum member is converted to its option."""

    assert to_option(value, _State) == expected


def test_to_options() -> None:
    """Test that every known member is an option."""

    assert to_options(_State) == ["on", "off_line"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (Hostname("example.com"), "example.com"),
        (IpAddress.from_value("192.0.2.10"), "192.0.2.10"),
    ],
)
def test_to_str(value: Any, expected: str | None) -> None:
    """Test that a value is converted to string."""

    assert to_str(value) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Unique ids of existing entities, which must never change
        ("aa:bb:cc:dd:ee:01_CPU", "aa:bb:cc:dd:ee:01_cpu"),
        ("aa:bb:cc:dd:ee:01_RAM", "aa:bb:cc:dd:ee:01_ram"),
        (
            "aa:bb:cc:dd:ee:01_DSL Datarate Up",
            "aa:bb:cc:dd:ee:01_dsl_datarate_up",
        ),
        # A capital after a lower case letter starts a new word
        ("aa:bb:cc:dd:ee:01_WireGuard", "aa:bb:cc:dd:ee:01_wire_guard"),
        # Separators collapse into a single underscore
        ("aa:bb:cc:dd:ee:01_A - B", "aa:bb:cc:dd:ee:01_a_b"),
    ],
)
def test_to_unique_id(raw: str, expected: str) -> None:
    """Test that a raw name is converted to its frozen unique_id."""

    assert to_unique_id(raw) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("TCP", None),
        (ARPortForwardingProtocol.TCP, "TCP"),
        (ARPortForwardingProtocol.UNKNOWN, None),
    ],
)
def test_to_value(value: Any, expected: str | None) -> None:
    """Test that an enum member is converted to its value."""

    assert to_value(value, ARPortForwardingProtocol) == expected


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [
        (None, None),
        # The library renders an empty firmware as a template
        (ARFirmware(), None),
        (ARFirmware.from_string("3.0.0.4.388.24000_0"), "3.0.0.4.388.24000_0"),
    ],
)
def test_to_version(firmware: ARFirmware | None, expected: str | None) -> None:
    """Test that a firmware is converted to its version."""

    assert to_version(firmware) == expected


@pytest.mark.parametrize(
    ("identifiers", "expected"),
    [
        (set(), True),
        ({("other", "id")}, True),
        ({(DOMAIN, "aa:bb:cc:dd:ee:01")}, False),
        ({("other", "id"), (DOMAIN, "aa:bb:cc:dd:ee:01")}, False),
    ],
)
def test_is_client_device(
    identifiers: set[tuple[str, str]], expected: bool
) -> None:
    """Test that a device without an identifier of ours is a client."""

    assert is_client_device(Mock(identifiers=identifiers)) is expected


def _item(online: bool) -> Mock:
    """Create an item reported online or offline."""

    return Mock(online=online)


# Previous read: online, offline and gone (online) items
ONLINE = _item(online=True)
OFFLINE = _item(online=False)
GONE = _item(online=True)
PREVIOUS = {"online": ONLINE, "offline": OFFLINE, "gone": GONE}


@pytest.mark.parametrize(
    ("subentry_id", "expected"),
    [("phone", True), ("others", False), ("x", False), (None, False)],
)
def test_is_monitored_subentry(
    subentry_id: str | None, expected: bool
) -> None:
    """Test that only a subentry of a monitored client is monitored."""

    assert (
        is_monitored_subentry(_get_monitored_entry(), subentry_id) is expected
    )


def test_get_new() -> None:
    """Test that only an online item absent before is new."""

    added = _item(online=True)
    current = {
        **PREVIOUS,
        "offline": _item(online=True),
        "added": added,
        "added_offline": _item(online=False),
    }

    assert get_new(PREVIOUS, current) == [added]


def test_get_connected() -> None:
    """Test that an item coming online from offline or absent is connected."""

    back = _item(online=True)
    added = _item(online=True)
    current = {**PREVIOUS, "offline": back, "added": added}

    assert get_connected(PREVIOUS, current) == [back, added]
    assert get_connected(PREVIOUS, PREVIOUS) == []


def test_get_disconnected() -> None:
    """Test that an item going offline or gone reports its latest data."""

    gone_offline = _item(online=False)
    current = {"online": gone_offline, "offline": OFFLINE}

    assert get_disconnected(PREVIOUS, current) == [gone_offline, GONE]
    assert get_disconnected(PREVIOUS, PREVIOUS) == []


def test_get_device_macs() -> None:
    """Test that only the MAC connections of a device are read."""

    device = Mock(
        connections={
            (CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:10"),
            ("other", "connection"),
        }
    )

    assert get_device_macs(device) == {"aa:bb:cc:dd:ee:10"}


def _get_monitored_entry() -> Mock:
    """Create an entry with a monitored client and another subentry."""

    return Mock(
        subentries={
            "phone": Mock(
                subentry_type=SUBENTRY_CLIENT,
                data={
                    CONF_MACS: ["aa:bb:cc:dd:ee:10", "aa:bb:cc:dd:ee:11"],
                    CONF_VPN_PROFILES: ["wireguard_1"],
                },
            ),
            # Saved before the profiles were added
            "laptop": Mock(
                subentry_type=SUBENTRY_CLIENT, data={CONF_MACS: []}
            ),
            "other": Mock(subentry_type="other", data={}),
            "others": Mock(subentry_type=SUBENTRY_OTHER_CLIENTS, data={}),
        }
    )


@pytest.mark.parametrize(
    ("mac", "expected"),
    [
        (MacAddress.from_value("AA:BB:CC:DD:EE:11"), "phone"),
        (MacAddress.from_value("AA:BB:CC:DD:EE:12"), "others"),
    ],
)
def test_get_client_subentry(mac: MacAddress, expected: str) -> None:
    """Test that a client is monitored first, else one of the others."""

    assert get_client_subentry(_get_monitored_entry(), mac) == expected


def test_get_monitored() -> None:
    """Test that every MAC of a monitored client maps to its subentry."""

    assert get_monitored(_get_monitored_entry()) == {
        "aa:bb:cc:dd:ee:10": "phone",
        "aa:bb:cc:dd:ee:11": "phone",
    }


def test_get_monitored_profiles() -> None:
    """Test that every VPN profile of a client maps to its subentry."""

    assert get_monitored_profiles(_get_monitored_entry()) == {
        "wireguard_1": "phone"
    }


@pytest.mark.parametrize(
    ("mac", "expected"),
    [
        (MacAddress.from_value("AA:BB:CC:DD:EE:11"), "phone"),
        (MacAddress.from_value("AA:BB:CC:DD:EE:12"), None),
    ],
)
def test_get_monitored_subentry(mac: MacAddress, expected: str | None) -> None:
    """Test that a client MAC finds the subentry monitoring it."""

    assert get_monitored_subentry(_get_monitored_entry(), mac) == expected


@pytest.mark.parametrize(
    ("subentries", "expected"),
    [
        ({"others": Mock(subentry_type=SUBENTRY_OTHER_CLIENTS)}, "others"),
        ({"phone": Mock(subentry_type=SUBENTRY_CLIENT)}, None),
    ],
)
def test_get_other_subentry(
    subentries: dict[str, Mock], expected: str | None
) -> None:
    """Test that the subentry of the clients not monitored is found."""

    assert get_other_subentry(Mock(subentries=subentries)) == expected


@pytest.mark.parametrize(
    ("subentry_id", "found"), [("phone", True), ("x", False)]
)
def test_get_subentry_device(subentry_id: str, found: bool) -> None:
    """Test that the device of a subentry is found by its subentry."""

    device = Mock(config_subentry_id="phone")
    entry = Mock(entry_id="entry")

    with patch.object(helpers, "dr") as dr:
        dr.async_entries_for_config_entry.return_value = [
            Mock(config_subentry_id=None),
            device,
        ]
        result = get_subentry_device(Mock(), entry, subentry_id)

    assert result is (device if found else None)
