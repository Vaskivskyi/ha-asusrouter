"""Tests for the tracker attributes module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.ip import ARIPMethod
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
import pytest

from custom_components.asusrouter.const import CONF_TRACKER_ATTRIBUTES
from custom_components.asusrouter.tracker_attributes import (
    TRACKER_ATTRIBUTES,
    get_enabled_attributes,
    get_tracker_attributes,
)

CLIENT_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:10")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
SINCE = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def _get_client(online: bool = True, **connection: Any) -> ARClient:
    """Create a client with the given connection."""

    return ARClient(
        mac=CLIENT_MAC,
        online=online,
        name="Phone",
        vendor="Vendor",
        internet_mode=ARInternetMode.ALLOW,
        connection=ARClientConnection(**connection),
    )


def _get_attributes(client: ARClient, *names: str) -> dict[str, Any]:
    """Get the attributes of a client, all of them enabled without names."""

    entry = Mock(
        options={CONF_TRACKER_ATTRIBUTES: names or TRACKER_ATTRIBUTES}
    )
    return get_tracker_attributes(entry, client)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, []),
        ({CONF_TRACKER_ATTRIBUTES: []}, []),
        (
            {CONF_TRACKER_ATTRIBUTES: ["rssi", "gone", "node"]},
            ["node", "rssi"],
        ),
    ],
    ids=["default", "cleared", "unknown"],
)
def test_get_enabled_attributes(
    options: dict[str, Any], expected: list[str]
) -> None:
    """Test that only known attributes picked by the user are enabled."""

    assert get_enabled_attributes(options) == expected


def test_get_tracker_attributes_default() -> None:
    """Test that a tracker has no attributes by default."""

    assert get_tracker_attributes(Mock(options={}), _get_client()) == {}


def test_get_tracker_attributes_picked() -> None:
    """Test that only the picked attributes are read."""

    assert _get_attributes(_get_client(), "vendor") == {"vendor": "Vendor"}


def test_get_tracker_attributes_wireless() -> None:
    """Test the attributes of a wireless client."""

    client = _get_client(
        type=ARConnectionType.WIRELESS,
        ip_method=ARIPMethod.MANUAL,
        internet_access=True,
        node=NODE_MAC,
        guest=False,
        connected_since=SINCE,
        links=[
            ARClientLink(
                band=ARWiFiBand.BAND_5G1,
                rssi=-50,
                rx_speed=866_700_000,
                tx_speed=1_200_000_000,
            )
        ],
    )

    assert _get_attributes(client) == {
        "connected": SINCE,
        "connection_type": "5ghz",
        "guest": False,
        "internet": True,
        "internet_mode": "allow",
        "ip_type": "static",
        "name": "Phone",
        "node": "aa:bb:cc:dd:ee:02",
        "rssi": -50,
        "rx_speed": pytest.approx(866.7),
        "tx_speed": pytest.approx(1200),
        "vendor": "Vendor",
    }


def test_get_tracker_attributes_wired() -> None:
    """Test that a wired client has no wireless attributes."""

    client = _get_client(type=ARConnectionType.WIRED)

    assert _get_attributes(client) == {
        "connection_type": "wired",
        "internet_mode": "allow",
        "name": "Phone",
        "vendor": "Vendor",
    }


@pytest.mark.parametrize("fastest", [ARWiFiBand.BAND_5G1, ARWiFiBand.BAND_6G1])
def test_get_tracker_attributes_mlo(fastest: ARWiFiBand) -> None:
    """Test that an MLO client keeps its type whichever link is faster."""

    client = _get_client(
        type=ARConnectionType.WIRELESS,
        mlo=True,
        links=[
            ARClientLink(band=band, tx_speed=2.0 if band is fastest else 1.0)
            for band in (ARWiFiBand.BAND_5G1, ARWiFiBand.BAND_6G1)
        ],
    )

    assert _get_attributes(client, "connection_type") == {
        "connection_type": "mlo"
    }


@pytest.mark.parametrize(
    "links", [[], [ARClientLink()]], ids=["no link", "no band"]
)
def test_get_tracker_attributes_unknown_band(links: list[Any]) -> None:
    """Test that an unknown band is not reported."""

    client = _get_client(type=ARConnectionType.WIRELESS, links=links)

    assert _get_attributes(client, "connection_type") == {}


@pytest.mark.parametrize(
    "client",
    [
        ARClient(mac=CLIENT_MAC),
        _get_client(
            online=False,
            type=ARConnectionType.WIRED,
            node=NODE_MAC,
            guest=True,
        ),
    ],
    ids=["no connection", "last connection"],
)
def test_get_tracker_attributes_offline(client: ARClient) -> None:
    """Test that an offline client is disconnected without its details."""

    names = ("connection_type", "connected", "guest", "node", "rssi")

    assert _get_attributes(client, *names) == {
        "connection_type": "disconnected"
    }
