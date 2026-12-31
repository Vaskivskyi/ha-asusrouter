"""Tests for the monitored clients module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientGroupState,
    ARClientLink,
    ARClientLinkRate,
    ARClientPort,
    ARClientsSourceUniversal,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.network import ARNetworkType
from asusrouter.modules.parental_control import (
    ARParentalControlAction,
    ARParentalControlCommand,
    ARParentalControlField,
)
from asusrouter.modules.vpn import ARVpnProtocol
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid
import pytest

from custom_components.asusrouter.const import SUBENTRY_CLIENT
from custom_components.asusrouter.entity import AREntityDescription
from custom_components.asusrouter.helpers import WIRELESS_OPTIONS
from custom_components.asusrouter.modules.monitored import (
    SELECTS,
    SENSORS,
    TRACKERS,
)
from custom_components.asusrouter.monitored import (
    ARMonitoredClient,
    get_monitored_client,
)
from custom_components.asusrouter.vpn import ARVpnConnection

DESCRIPTIONS = {
    description.key: description
    for description in (*SELECTS, *SENSORS, *TRACKERS)
}
SINCE = datetime(2026, 12, 6, tzinfo=UTC)
WIRED = ARMonitoredClient(
    ARClientGroupState(
        client=ARClient(
            mac=MacAddress.from_value("AA:BB:CC:DD:EE:10"),
            online=True,
            name="Laptop",
            internet_mode=ARInternetMode.TIME,
            connection=ARClientConnection(
                type=ARConnectionType.WIRED,
                ip=IpAddress.from_value("192.168.1.10"),
                connected_since=SINCE,
            ),
        )
    ),
    node="Office",
    link_rate=ARClientLinkRate(
        rate=2.5e9,
        port=ARClientPort(MacAddress.from_value("AA:BB:CC:DD:EE:01"), "L2"),
    ),
)
LINK = ARClientLink(
    band=ARWiFiBand.BAND_5G1, rssi=-52, rx_speed=866e6, tx_speed=650e6
)
WIRELESS = ARMonitoredClient(
    ARClientGroupState(
        client=ARClient(
            mac=MacAddress.from_value("AA:BB:CC:DD:EE:11"),
            online=True,
            internet_mode=ARInternetMode.BLOCK,
            connection=ARClientConnection(
                type=ARConnectionType.WIRELESS,
                ssid=Ssid.from_value("Home"),
                guest=True,
                sdn=ARNetworkType.GUEST,
                links=[LINK],
            ),
        ),
        link=LINK,
    ),
    link_rate=ARClientLinkRate(rate=650e6),
)
# On several bands at once, the link is the fastest one
MLO = ARMonitoredClient(
    ARClientGroupState(
        client=ARClient(
            mac=MacAddress.from_value("AA:BB:CC:DD:EE:13"),
            online=True,
            connection=ARClientConnection(
                type=ARConnectionType.WIRELESS,
                mlo=True,
                links=[LINK, ARClientLink(band=ARWiFiBand.BAND_6G1)],
            ),
        ),
        link=LINK,
    )
)
# Wireless, but without a link of a known band
UNLINKED = ARMonitoredClient(
    ARClientGroupState(
        client=ARClient(
            mac=MacAddress.from_value("AA:BB:CC:DD:EE:12"),
            online=True,
            connection=ARClientConnection(type=ARConnectionType.WIRELESS),
        ),
        link=ARClientLink(),
    )
)
OFFLINE = ARMonitoredClient(ARClientGroupState())
AWAY = ARMonitoredClient(
    ARClientGroupState(),
    vpn=ARVpnConnection(
        protocol=ARVpnProtocol.WIREGUARD,
        name="WireGuard Phone",
        address="10.6.0.2",
        remote_address="192.0.2.10",
    ),
)


@pytest.mark.parametrize(
    "description",
    [*SELECTS, *SENSORS, *TRACKERS],
    ids=lambda description: description.key,
)
def test_descriptions(description: AREntityDescription) -> None:
    """Test that every entity is one of each monitored client."""

    assert description.source is ARClientsSourceUniversal
    assert description.subentry_type == SUBENTRY_CLIENT
    assert description.subentry_item_fn is get_monitored_client
    assert description.unique_id_fn is not None


def test_unique_ids() -> None:
    """Test that the unique_ids are built from the subentry."""

    unique_ids = {
        key: description.unique_id_fn("sub")
        for key, description in DESCRIPTIONS.items()
        if description.unique_id_fn is not None
    }

    assert unique_ids["monitored_client"] == "sub"
    assert unique_ids["monitored_connection"] == "sub Connection"


@pytest.mark.parametrize(
    ("key", "item", "expected"),
    [
        ("monitored_client", WIRED, True),
        ("monitored_client", OFFLINE, False),
        ("monitored_connection", WIRED, "wired"),
        ("monitored_connection", WIRELESS, "wireless_5g1"),
        ("monitored_connection", MLO, "mlo"),
        ("monitored_connection", UNLINKED, None),
        ("monitored_connection", OFFLINE, None),
        ("monitored_node", WIRED, "Office"),
        ("monitored_internet_access", WIRED, "schedule"),
        ("monitored_internet_access", WIRELESS, "block"),
        ("monitored_internet_access", UNLINKED, None),
        ("monitored_internet_access", OFFLINE, None),
        ("monitored_ip_address", WIRED, "192.168.1.10"),
        ("monitored_ip_address", OFFLINE, None),
        ("monitored_connected_since", WIRED, SINCE),
        ("monitored_connected_since", OFFLINE, None),
        ("monitored_network", WIRELESS, "Home"),
        ("monitored_network", OFFLINE, None),
        ("monitored_signal", WIRELESS, -52),
        ("monitored_signal", WIRED, None),
        ("monitored_link_rate", WIRED, 2.5e9),
        ("monitored_link_rate", WIRELESS, 650e6),
        ("monitored_link_rate", OFFLINE, None),
        ("monitored_rx_rate", WIRELESS, 866e6),
        ("monitored_tx_rate", WIRELESS, 650e6),
        ("monitored_rx_rate", WIRED, None),
        ("monitored_public_ip", WIRED, None),
        # Away, but on the VPN
        ("monitored_client", AWAY, False),
        ("monitored_connection", AWAY, "wireguard"),
        ("monitored_ip_address", AWAY, "10.6.0.2"),
        ("monitored_network", AWAY, "WireGuard Phone"),
        ("monitored_public_ip", AWAY, "192.0.2.10"),
        ("monitored_node", AWAY, None),
        ("monitored_internet_access", AWAY, None),
        ("monitored_connected_since", AWAY, None),
        ("monitored_signal", AWAY, None),
        ("monitored_link_rate", AWAY, None),
        # Its sensor follows the client
        ("monitored_last_seen", AWAY, None),
    ],
)
def test_values(key: str, item: ARMonitoredClient, expected: Any) -> None:
    """Test that every entity reads the active MAC of the client."""

    assert DESCRIPTIONS[key].value_fn(item) == expected


def test_connection_options() -> None:
    """Test that a connection is wired, MLO or the band of the wireless one."""

    (connection,) = (
        description
        for description in SENSORS
        if description.key == "monitored_connection"
    )

    assert connection.options == [
        "mlo",
        "openvpn",
        "wired",
        "wireguard",
        *WIRELESS_OPTIONS,
    ]


@pytest.mark.parametrize(
    ("key", "item", "expected"),
    [
        ("monitored_link_rate", WIRED, {"port": "LAN 2"}),
        ("monitored_link_rate", WIRELESS, {"port": None}),
        ("monitored_network", WIRELESS, {"guest": True, "sdn": "guest"}),
        ("monitored_network", OFFLINE, {"guest": None, "sdn": None}),
        (
            "monitored_client",
            WIRED,
            {"active_mac": "aa:bb:cc:dd:ee:10"},
        ),
        ("monitored_client", OFFLINE, {"active_mac": None}),
    ],
)
def test_attributes(key: str, item: ARMonitoredClient, expected: Any) -> None:
    """Test that the attributes come from the active MAC."""

    attributes_fn = DESCRIPTIONS[key].attributes_fn
    assert attributes_fn is not None
    assert attributes_fn(item) == expected


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (WIRED, ("192.168.1.10", "Laptop")),
        (OFFLINE, (None, None)),
        (AWAY, (None, None)),
    ],
)
def test_tracker(item: ARMonitoredClient, expected: Any) -> None:
    """Test that the tracker reports the active MAC."""

    (tracker,) = TRACKERS

    assert (tracker.ip_fn(item), tracker.hostname_fn(item)) == expected


def _get_rule_item(
    rule: ARParentalControlType | None,
) -> ARMonitoredClient:
    """Create a monitored client whose MACs share the given rule type."""

    return ARMonitoredClient(ARClientGroupState(parental_control=rule))


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (None, "off"),
        (ARParentalControlType.DISABLE, "off"),
        (ARParentalControlType.BLOCK, "block"),
        (ARParentalControlType.TIME, "schedule"),
        # The MACs differ
        (ARParentalControlType.UNKNOWN, None),
    ],
)
def test_parental_control(
    rule: ARParentalControlType | None, expected: str | None
) -> None:
    """Test that the select shows the rule type every MAC shares."""

    (parental_control,) = SELECTS

    assert parental_control.options == ["off", "block", "schedule"]
    assert parental_control.value_fn(_get_rule_item(rule)) == expected


@pytest.mark.parametrize(
    ("option", "rule"),
    [
        ("off", ARParentalControlType.DISABLE),
        ("block", ARParentalControlType.BLOCK),
        ("schedule", ARParentalControlType.TIME),
    ],
)
def test_parental_control_select(
    option: str, rule: ARParentalControlType
) -> None:
    """Test that selecting writes the rule type of every MAC at once."""

    (parental_control,) = SELECTS
    macs = (
        MacAddress.from_value("AA:BB:CC:DD:EE:10"),
        MacAddress.from_value("AA:BB:CC:DD:EE:11"),
    )
    item = ARMonitoredClient(ARClientGroupState(), macs, "Laptop")

    assert parental_control.select_fn is not None
    assert parental_control.select_fn(option, item) == ARParentalControlAction(
        command=ARParentalControlCommand.MODE,
        rules=[
            {
                ARParentalControlField.MAC: mac,
                ARParentalControlField.TYPE: rule,
                ARParentalControlField.NAME: "Laptop",
            }
            for mac in macs
        ],
    )
