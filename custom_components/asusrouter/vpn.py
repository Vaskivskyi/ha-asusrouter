"""AsusRouter VPN server profiles module."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Any

from asusrouter.modules.clients import ARClientsSourceUniversal
from asusrouter.modules.vpn import (
    ARVpnPeerField,
    ARVpnProtocol,
    ARVpnServerField,
    ARVpnServerSourceUniversal,
    ARVpnState,
)
from asusrouter.tools.identifiers import Username
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .helpers import get_item, get_monitored_profiles, to_str

if TYPE_CHECKING:
    from . import ARConfigEntry
    from .coordinator import ARCoordinator

# Names of the protocols
VPN_LABELS: dict[ARVpnProtocol, str] = {
    ARVpnProtocol.OPENVPN: "OpenVPN",
    ARVpnProtocol.WIREGUARD: "WireGuard",
}

# An idle client misses a handshake, the device then reports it as off
_GRACE = timedelta(minutes=3)
_NEVER = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True, kw_only=True)
class ARVpnConnection:
    """The connection of a client to the VPN server of the device."""

    protocol: ARVpnProtocol
    name: str
    address: str | None = None
    remote_address: str | None = None


@dataclass
class _Profile:
    """The state of a followed profile."""

    connection: ARVpnConnection | None = None
    # When the connection was found
    since: datetime = _NEVER
    # The latest sign of the client
    seen: datetime | None = None
    # Cancels the pending end of the connection
    cancel: CALLBACK_TYPE | None = None


def get_profiles(data: Any, protocol: ARVpnProtocol) -> dict[Any, Any]:
    """Get the units of the protocol, empty when none is reported."""

    profiles = get_item(data, protocol)
    return profiles if isinstance(profiles, dict) else {}


def get_peers(data: Any, protocol: ARVpnProtocol) -> dict[Any, Any]:
    """Get the peers of the servers of the protocol by their key."""

    peers: dict[Any, Any] = {}
    for profile in get_profiles(data, protocol).values():
        if isinstance(clients := profile.get(ARVpnServerField.CLIENTS), dict):
            peers.update(clients)
    return peers


def get_peer_key(key: Any) -> str:
    """Get the text of a peer key, a username unredacted."""

    return key.value if isinstance(key, Username) else str(key)


def get_peer_address(peer: dict[Any, Any]) -> str | None:
    """Get the first VPN address of a peer."""

    addresses = peer.get(ARVpnPeerField.ADDRESS)
    return to_str(addresses[0].ip) if addresses else None


def _get_coordinator(config_entry: ARConfigEntry) -> ARCoordinator[Any] | None:
    """Get the coordinator of the VPN servers, None without one."""

    return config_entry.runtime_data.coordinators.get(
        ARVpnServerSourceUniversal
    )


def _get_reported(data: Any) -> dict[str, dict[Any, Any]]:
    """Get the peers of every protocol by their saved value."""

    return {
        f"{protocol.value}_{get_peer_key(key)}": peer
        for protocol in VPN_LABELS
        for key, peer in get_peers(data, protocol).items()
    }


def _get_protocol(value: str) -> ARVpnProtocol:
    """Get the protocol of a saved profile."""

    return ARVpnProtocol(value.partition("_")[0])


def _get_label(value: str, peer: dict[Any, Any]) -> str:
    """Get the label of a profile, its key when it has no name."""

    name = to_str(peer.get(ARVpnPeerField.NAME)) or value.partition("_")[2]
    return f"{VPN_LABELS[_get_protocol(value)]} {name}"


async def async_refresh_profiles(config_entry: ARConfigEntry) -> None:
    """Read the profiles, they are not polled until one is used."""

    if (
        config_entry.state is ConfigEntryState.LOADED
        and (coordinator := _get_coordinator(config_entry)) is not None
    ):
        await coordinator.async_refresh()


def get_profile_options(
    config_entry: ARConfigEntry, saved: list[str], own: str | None
) -> dict[str, str]:
    """Get the label of every profile a client can connect with.

    The saved ones stay, even when the device does not report them.
    """

    coordinator = (
        _get_coordinator(config_entry)
        if config_entry.state is ConfigEntryState.LOADED
        else None
    )
    reported = {} if coordinator is None else _get_reported(coordinator.data)
    monitored = get_monitored_profiles(config_entry)
    return {
        value: _get_label(value, reported.get(value, {}))
        for value in dict.fromkeys((*reported, *saved))
        # Those of the other monitored clients are taken
        if monitored.get(value, own) == own
    }


class ARVpnFollower:
    """Follows the VPN profiles of the monitored clients."""

    def __init__(self) -> None:
        """Initialize without anything to follow."""

        self._profiles: dict[str, _Profile] = {}
        self._remove_listener: CALLBACK_TYPE | None = None

    def get_connection(self, values: Iterable[str]) -> ARVpnConnection | None:
        """Get the connection of the profile used last, None when off."""

        connected = [
            profile
            for value in values
            if (profile := self._profiles.get(value)) is not None
            and profile.connection is not None
        ]
        if not connected:
            return None
        # One about to end never hides one still connected
        return max(
            connected,
            key=lambda profile: (
                profile.cancel is None,
                profile.seen or profile.since,
            ),
        ).connection

    def get_seen(self, values: Iterable[str]) -> datetime | None:
        """Get the latest sign of the client on any of the profiles."""

        return max(
            (
                profile.seen
                for value in values
                if (profile := self._profiles.get(value)) is not None
                and profile.seen is not None
            ),
            default=None,
        )

    @callback
    def async_follow(
        self, hass: HomeAssistant, config_entry: ARConfigEntry
    ) -> bool:
        """Follow the profiles in use, True when the reading just started."""

        coordinator = _get_coordinator(config_entry)
        wanted = get_monitored_profiles(config_entry).keys()
        for value in self._profiles.keys() - wanted:
            self._cancel(self._profiles.pop(value))
        if coordinator is None or not wanted:
            self.async_stop()
            return False

        for value in wanted:
            self._profiles.setdefault(value, _Profile())
        # Listening keeps the source read, so only while a client needs it
        started = self._remove_listener is None
        if started:
            self._remove_listener = coordinator.async_add_listener(
                partial(self._async_update, hass, config_entry, coordinator)
            )
        self._async_update(hass, config_entry, coordinator)
        return started

    @callback
    def async_stop(self) -> None:
        """Stop following."""

        if self._remove_listener is not None:
            self._remove_listener()
            self._remove_listener = None
        for profile in self._profiles.values():
            self._cancel(profile)
        self._profiles.clear()

    @staticmethod
    def _cancel(profile: _Profile) -> None:
        """Cancel the pending end of a connection."""

        if profile.cancel is not None:
            profile.cancel()
            profile.cancel = None

    @callback
    def _async_update(
        self,
        hass: HomeAssistant,
        config_entry: ARConfigEntry,
        coordinator: ARCoordinator[Any],
    ) -> None:
        """Take the current state of every followed profile."""

        # After a failed read nothing is known to be connected
        reported = (
            _get_reported(coordinator.data)
            if coordinator.last_update_success
            else {}
        )
        changed = False
        for value, profile in self._profiles.items():
            peer = reported.get(value, {})
            if peer.get(ARVpnPeerField.STATE) is ARVpnState.CONNECTED:
                if profile.connection is None or profile.cancel is not None:
                    profile.since = dt_util.utcnow()
                self._cancel(profile)
                profile.seen = peer.get(ARVpnPeerField.LATEST_HANDSHAKE)
                connection = ARVpnConnection(
                    protocol=_get_protocol(value),
                    name=_get_label(value, peer),
                    address=get_peer_address(peer),
                    remote_address=to_str(
                        peer.get(ARVpnPeerField.REMOTE_ADDRESS)
                    ),
                )
                changed |= connection != profile.connection
                profile.connection = connection
            elif profile.connection is not None and profile.cancel is None:
                # OpenVPN has no handshakes
                profile.seen = profile.seen or dt_util.utcnow()
                profile.cancel = async_call_later(
                    hass,
                    _GRACE,
                    partial(self._async_expire, config_entry, profile),
                )
        if changed:
            self._async_notify(config_entry)

    @callback
    def _async_expire(
        self, config_entry: ARConfigEntry, profile: _Profile, _now: datetime
    ) -> None:
        """End a connection which did not come back."""

        profile.cancel = None
        profile.connection = None
        self._async_notify(config_entry)

    @staticmethod
    @callback
    def _async_notify(config_entry: ARConfigEntry) -> None:
        """Update the entities, which read the clients."""

        clients = config_entry.runtime_data.coordinators.get(
            ARClientsSourceUniversal
        )
        if clients is not None:
            clients.async_update_listeners()
