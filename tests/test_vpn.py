"""Tests for the VPN server profiles module."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.modules.clients import ARClientsSourceUniversal
from asusrouter.modules.vpn import (
    ARVpnPeerField,
    ARVpnProtocol,
    ARVpnServerField,
    ARVpnServerSourceUniversal,
    ARVpnState,
)
from asusrouter.tools.identifiers import IpAddress, IpInterface, Username
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
import pytest

from custom_components.asusrouter import vpn
from custom_components.asusrouter.const import (
    CONF_MACS,
    CONF_VPN_PROFILES,
    SUBENTRY_CLIENT,
)
from custom_components.asusrouter.vpn import (
    ARVpnConnection,
    ARVpnFollower,
    async_refresh_profiles,
    get_profile_options,
)

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
HANDSHAKE = NOW - timedelta(minutes=1)
PHONE = "wireguard_1"
TABLET = "wireguard_2"
WORK = "openvpn_worker"
CONNECTION = ARVpnConnection(
    protocol=ARVpnProtocol.WIREGUARD,
    name="WireGuard Phone",
    address="10.6.0.2",
    remote_address="192.0.2.10",
)


def _get_peer(connected: bool = True, **changes: Any) -> dict[Any, Any]:
    """Create a WireGuard peer of the server."""

    return {
        ARVpnPeerField.NAME: "Phone",
        ARVpnPeerField.STATE: (
            ARVpnState.CONNECTED if connected else ARVpnState.DISCONNECTED
        ),
        ARVpnPeerField.ADDRESS: [IpInterface.from_value("10.6.0.2/32")],
        ARVpnPeerField.REMOTE_ADDRESS: IpAddress.from_value("192.0.2.10"),
        ARVpnPeerField.LATEST_HANDSHAKE: HANDSHAKE,
        **{ARVpnPeerField(key): value for key, value in changes.items()},
    }


def _get_data(
    wireguard: dict[int, Any], openvpn: dict[Any, Any] | None = None
) -> dict[Any, Any]:
    """Create the data of the VPN servers."""

    return {
        ARVpnProtocol.WIREGUARD: {1: {ARVpnServerField.CLIENTS: wireguard}},
        ARVpnProtocol.OPENVPN: {1: {ARVpnServerField.CLIENTS: openvpn or {}}},
    }


def _get_subentry(name: str, *profiles: str) -> ConfigSubentry:
    """Create a monitored client with the given profiles."""

    return ConfigSubentry(
        data=MappingProxyType({CONF_MACS: [], CONF_VPN_PROFILES: profiles}),
        subentry_id=name,
        subentry_type=SUBENTRY_CLIENT,
        title=name,
        unique_id=None,
    )


class _Setup:
    """An entry with a followed VPN server and a mocked timer."""

    def __init__(self, data: Any, *profiles: str) -> None:
        """Create the entry with one monitored client."""

        self.hass = Mock()
        self.server = Mock(
            data=data, last_update_success=True, async_refresh=AsyncMock()
        )
        self.clients = Mock()
        self.entry = Mock(state=ConfigEntryState.LOADED)
        self.entry.runtime_data.coordinators = {
            ARVpnServerSourceUniversal: self.server,
            ARClientsSourceUniversal: self.clients,
        }
        self.pick(*profiles)
        self.follower = ARVpnFollower()

    def pick(self, *profiles: str) -> None:
        """Change the profiles of the monitored client."""

        self.entry.subentries = {"phone": _get_subentry("phone", *profiles)}

    def follow(self) -> bool:
        """Follow the current profiles."""

        return self.follower.async_follow(self.hass, self.entry)

    def read(self, data: Any, success: bool = True) -> None:
        """Take a new read of the server."""

        self.server.data = data
        self.server.last_update_success = success
        self.server.async_add_listener.call_args.args[0]()


@pytest.fixture(autouse=True)
def later() -> Iterator[Mock]:
    """Mock the timer and the current time."""

    with (
        patch.object(
            vpn, "async_call_later", side_effect=lambda *_: Mock()
        ) as mock,
        patch.object(vpn.dt_util, "utcnow", return_value=NOW),
    ):
        yield mock


def test_follow_nothing() -> None:
    """Test that the server is not read without a profile in use."""

    setup = _Setup(_get_data({1: _get_peer()}))

    assert setup.follow() is False
    setup.server.async_add_listener.assert_not_called()
    assert setup.follower.get_connection([PHONE]) is None
    assert setup.follower.get_seen([PHONE]) is None


def test_follow_without_server() -> None:
    """Test that a device without a VPN server has nothing to follow."""

    setup = _Setup({}, PHONE)
    del setup.entry.runtime_data.coordinators[ARVpnServerSourceUniversal]

    assert setup.follow() is False
    assert setup.follower.get_connection([PHONE]) is None


def test_follow_connected() -> None:
    """Test that a connected profile is known at once."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)

    assert setup.follow() is True
    assert setup.follower.get_connection([PHONE]) == CONNECTION
    assert setup.follower.get_seen([PHONE]) == HANDSHAKE
    setup.clients.async_update_listeners.assert_called_once_with()

    # Followed already
    assert setup.follow() is False
    setup.server.async_add_listener.assert_called_once()


def test_follow_no_longer_used() -> None:
    """Test that the reading stops with the last profile."""

    setup = _Setup(_get_data({1: _get_peer(), 2: _get_peer()}), PHONE, TABLET)
    setup.follow()

    setup.pick(TABLET)
    setup.follow()
    assert setup.follower.get_connection([PHONE]) is None
    assert setup.follower.get_connection([TABLET]) is not None

    setup.pick()
    assert setup.follow() is False
    setup.server.async_add_listener.return_value.assert_called_once_with()
    assert setup.follower.get_connection([TABLET]) is None


def test_update_unchanged() -> None:
    """Test that only a changed connection updates the entities."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)
    setup.follow()
    setup.clients.async_update_listeners.reset_mock()

    setup.read(_get_data({1: _get_peer(latest_handshake=NOW)}))
    setup.clients.async_update_listeners.assert_not_called()
    assert setup.follower.get_seen([PHONE]) == NOW

    address = IpAddress.from_value("192.0.2.20")
    setup.read(_get_data({1: _get_peer(remote_address=address)}))
    setup.clients.async_update_listeners.assert_called_once_with()


@pytest.mark.parametrize(
    ("data", "success"),
    [
        (_get_data({1: _get_peer(connected=False)}), True),
        # The server is off
        ({}, True),
        # A failed read keeps the old data
        (_get_data({1: _get_peer()}), False),
    ],
    ids=["off", "missing", "failed"],
)
def test_short_gap(later: Mock, data: Any, success: bool) -> None:
    """Test that a profile coming back in time never left."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)
    setup.follow()
    setup.clients.async_update_listeners.reset_mock()
    cancel = Mock()
    later.side_effect = lambda *_: cancel

    setup.read(data, success)
    setup.read(data, success)
    # One timer from the first read without the profile
    later.assert_called_once()
    assert later.call_args.args[1] == timedelta(minutes=3)
    assert setup.follower.get_connection([PHONE]) == CONNECTION

    setup.read(_get_data({1: _get_peer()}))
    cancel.assert_called_once_with()
    assert setup.follower.get_connection([PHONE]) == CONNECTION
    setup.clients.async_update_listeners.assert_not_called()


def test_disconnected(later: Mock) -> None:
    """Test that a profile staying off leaves with its last handshake."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)
    setup.follow()
    setup.clients.async_update_listeners.reset_mock()

    off = _get_data({1: _get_peer(connected=False)})
    setup.read(off)
    later.call_args.args[2](NOW)

    assert setup.follower.get_connection([PHONE]) is None
    assert setup.follower.get_seen([PHONE]) == HANDSHAKE
    setup.clients.async_update_listeners.assert_called_once_with()

    # Off already, nothing to wait for
    setup.read(off)
    later.assert_called_once()


def test_disconnected_without_clients(later: Mock) -> None:
    """Test that a device without clients has no entities to update."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)
    del setup.entry.runtime_data.coordinators[ARClientsSourceUniversal]

    setup.follow()

    assert setup.follower.get_connection([PHONE]) == CONNECTION


def test_openvpn(later: Mock) -> None:
    """Test that a client without handshakes was seen until it went off."""

    user = Username.from_value("worker")
    peer = {ARVpnPeerField.STATE: ARVpnState.CONNECTED}
    setup = _Setup(_get_data({}, {user: peer}), WORK)
    setup.follow()

    assert setup.follower.get_connection([WORK]) == ARVpnConnection(
        protocol=ARVpnProtocol.OPENVPN, name="OpenVPN worker"
    )
    assert setup.follower.get_seen([WORK]) is None

    setup.read(_get_data({}))
    assert setup.follower.get_seen([WORK]) == NOW


def test_several_profiles() -> None:
    """Test that the profile with the latest handshake is shown."""

    tablet = _get_peer(name="Tablet", latest_handshake=NOW)
    setup = _Setup(_get_data({1: _get_peer(), 2: tablet}), PHONE, TABLET)
    setup.follow()

    connection = setup.follower.get_connection([PHONE, TABLET])
    assert connection is not None
    assert connection.name == "WireGuard Tablet"
    assert setup.follower.get_seen([PHONE, TABLET]) == NOW


@pytest.mark.parametrize("still_on", [True, False])
def test_switch_to_wireguard(still_on: bool) -> None:
    """Test that a new handshake wins over OpenVPN, on or just ended."""

    user = Username.from_value("worker")
    openvpn = {user: {ARVpnPeerField.STATE: ARVpnState.CONNECTED}}
    setup = _Setup(_get_data({}, openvpn), PHONE, WORK)
    setup.follow()

    # OpenVPN is found off after the handshake
    later = NOW + timedelta(minutes=5)
    peer = _get_peer(latest_handshake=later - timedelta(seconds=10))
    with patch.object(vpn.dt_util, "utcnow", return_value=later):
        setup.read(_get_data({1: peer}, openvpn if still_on else None))

    connection = setup.follower.get_connection([PHONE, WORK])
    assert connection is not None
    assert connection.protocol is ARVpnProtocol.WIREGUARD


@pytest.mark.parametrize("still_on", [True, False])
def test_switch_to_openvpn(still_on: bool) -> None:
    """Test that a new OpenVPN connection wins over an old handshake."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE, WORK)
    setup.follow()

    user = Username.from_value("worker")
    openvpn = {user: {ARVpnPeerField.STATE: ARVpnState.CONNECTED}}
    setup.read(_get_data({1: _get_peer(still_on)}, openvpn))

    connection = setup.follower.get_connection([PHONE, WORK])
    assert connection is not None
    assert connection.protocol is ARVpnProtocol.OPENVPN


def test_stop(later: Mock) -> None:
    """Test that nothing runs after the entry was unloaded."""

    setup = _Setup(_get_data({1: _get_peer()}), PHONE)
    setup.follow()
    cancel = Mock()
    later.side_effect = lambda *_: cancel
    setup.read({})

    setup.follower.async_stop()

    cancel.assert_called_once_with()
    setup.server.async_add_listener.return_value.assert_called_once_with()


def test_get_profile_options() -> None:
    """Test that free, own and saved profiles are offered by name."""

    data = _get_data(
        {1: _get_peer(), 2: _get_peer(name="Tablet"), 3: _get_peer(name=None)},
        {Username.from_value("worker"): {}},
    )
    setup = _Setup(data, PHONE)
    setup.entry.subentries["tablet"] = _get_subentry("tablet", TABLET)

    assert get_profile_options(setup.entry, [PHONE], "phone") == {
        WORK: "OpenVPN worker",
        PHONE: "WireGuard Phone",
        "wireguard_3": "WireGuard 3",
    }
    assert PHONE not in get_profile_options(setup.entry, [], None)

    # The saved ones stay while nothing is known
    setup.entry.state = ConfigEntryState.NOT_LOADED
    assert get_profile_options(setup.entry, [PHONE], "phone") == {
        PHONE: "WireGuard 1"
    }


async def test_refresh_profiles() -> None:
    """Test that the profiles are read only from a device set up."""

    setup = _Setup({})
    await async_refresh_profiles(setup.entry)
    setup.server.async_refresh.assert_awaited_once_with()

    setup.entry.state = ConfigEntryState.NOT_LOADED
    await async_refresh_profiles(setup.entry)
    setup.server.async_refresh.assert_awaited_once_with()

    setup.entry.state = ConfigEntryState.LOADED
    setup.entry.runtime_data.coordinators = {}
    await async_refresh_profiles(setup.entry)
