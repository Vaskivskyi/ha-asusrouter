"""AsusRouter tracker attributes module."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from operator import attrgetter
from typing import Any

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
    summarize_client_group,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.ip import ARIPMethod
from asusrouter.modules.wifi import ARWiFiBand
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfDataRate
from homeassistant.util.unit_conversion import DataRateConverter

from .const import CONF_TRACKER_ATTRIBUTES
from .helpers import MLO_OPTION, to_mac, to_value

_DISCONNECTED = "disconnected"

# Values of the removed attributes, templates compare with them
_BANDS: dict[ARWiFiBand, str] = {
    ARWiFiBand.BAND_2G1: "2ghz",
    ARWiFiBand.BAND_2G2: "2ghz2",
    ARWiFiBand.BAND_5G1: "5ghz",
    ARWiFiBand.BAND_5G2: "5ghz2",
    ARWiFiBand.BAND_6G1: "6ghz",
    ARWiFiBand.BAND_6G2: "6ghz2",
}
_IP_TYPES: dict[ARIPMethod, str] = {
    ARIPMethod.DHCP: "dhcp",
    ARIPMethod.MANUAL: "static",
}


def _get_link(client: ARClient) -> ARClientLink | None:
    """Get the active wireless link, None when wired or offline."""

    return summarize_client_group({client.mac: client}, [client.mac]).link


def _get_connection_type(client: ARClient) -> str | None:
    """Get how the client is connected, the band when wireless."""

    connection = client.connection
    if not client.online or connection is None:
        return _DISCONNECTED
    if connection.type is ARConnectionType.WIRED:
        return ARConnectionType.WIRED.value
    if connection.mlo:
        return MLO_OPTION

    link = _get_link(client)
    return None if link is None or link.band is None else _BANDS.get(link.band)


def _read_connection(
    read_fn: Callable[[ARClientConnection], Any],
) -> Callable[[ARClient], Any]:
    """Build the reader of a connection value, None when offline."""

    def _read(client: ARClient) -> Any:
        """Read the value from the connection of an online client."""

        connection = client.connection
        if not client.online or connection is None:
            return None
        return read_fn(connection)

    return _read


def _read_rate(name: str) -> Callable[[ARClient], float | None]:
    """Build the reader of a link rate in Mbit/s."""

    def _read(client: ARClient) -> float | None:
        """Read the link rate of the active link."""

        link = _get_link(client)
        rate = None if link is None else getattr(link, name)
        return (
            None
            if rate is None
            else DataRateConverter.convert(
                rate,
                UnitOfDataRate.BITS_PER_SECOND,
                UnitOfDataRate.MEGABITS_PER_SECOND,
            )
        )

    return _read


def _get_guest(connection: ARClientConnection) -> bool | None:
    """Get whether a wireless client is a guest, None when wired."""

    return (
        None if connection.type is ARConnectionType.WIRED else connection.guest
    )


def _get_node(connection: ARClientConnection) -> str | None:
    """Get the MAC of the node the client is connected to."""

    return None if connection.node is None else to_mac(connection.node)


def _get_rssi(client: ARClient) -> int | None:
    """Get the signal strength of the active link."""

    link = _get_link(client)
    return None if link is None else link.rssi


# Names of the removed attributes, templates read them
_READERS: dict[str, Callable[[ARClient], Any]] = {
    "connected": _read_connection(attrgetter("connected_since")),
    "connection_type": _get_connection_type,
    "guest": _read_connection(_get_guest),
    "internet": _read_connection(attrgetter("internet_access")),
    "internet_mode": lambda client: to_value(
        client.internet_mode, ARInternetMode
    ),
    "ip_type": _read_connection(
        lambda connection: _IP_TYPES.get(connection.ip_method)
    ),
    "name": attrgetter("name"),
    "node": _read_connection(_get_node),
    "rssi": _get_rssi,
    "rx_speed": _read_rate("rx_speed"),
    "tx_speed": _read_rate("tx_speed"),
    "vendor": attrgetter("vendor"),
}

TRACKER_ATTRIBUTES = tuple(_READERS)


def get_enabled_attributes(options: Mapping[str, Any]) -> list[str]:
    """Get the enabled tracker attributes, none by default."""

    enabled = options.get(CONF_TRACKER_ATTRIBUTES, ())
    return [name for name in TRACKER_ATTRIBUTES if name in enabled]


def get_tracker_attributes(
    config_entry: ConfigEntry, client: ARClient
) -> dict[str, Any]:
    """Get the enabled attributes of a client which have a value."""

    return {
        name: value
        for name in get_enabled_attributes(config_entry.options)
        if (value := _READERS[name](client)) is not None
    }
