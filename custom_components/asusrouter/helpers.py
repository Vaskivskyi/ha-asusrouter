"""AsusRouter helpers module."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import Enum, StrEnum
from itertools import groupby
import re
from typing import Any

from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.firmware import (
    ARFirmware,
    ARFirmwareNoteLine,
    ARFirmwareNoteType,
)
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress, Serial
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceEntry,
    format_mac,
)

from .const import (
    CONF_MACS,
    CONF_VPN_PROFILES,
    DOMAIN,
    ENTRY_KEPT_SETTINGS,
    SUBENTRY_CLIENT,
    SUBENTRY_OTHER_CLIENTS,
)

# Label of every band in the unique_id names
BAND_LABELS: dict[ARWiFiBand, str] = {
    ARWiFiBand.BAND_2G1: "2.4 GHz",
    ARWiFiBand.BAND_2G2: "2.4 GHz-2",
    ARWiFiBand.BAND_5G1: "5 GHz",
    ARWiFiBand.BAND_5G2: "5 GHz-2",
    ARWiFiBand.BAND_6G1: "6 GHz",
    ARWiFiBand.BAND_6G2: "6 GHz-2",
}


def get_wireless_option(band: ARWiFiBand) -> str:
    """Get the option of a wireless connection on a band."""

    return f"{ARConnectionType.WIRELESS.value}_{band.value}"


# Several bands at once, the fastest one keeps changing
MLO_OPTION = "mlo"

# Wireless options carry the band, so a band switch changes the state
WIRELESS_OPTIONS = [
    get_wireless_option(band)
    for band in ARWiFiBand
    if band is not ARWiFiBand.UNKNOWN
]


def get_filled(data: Any) -> Any:
    """Get the data of a source, None when nothing was read."""

    return data if isinstance(data, dict) and data else None


def get_item(data: Any, key: Any) -> Any:
    """Get an item of the data, None when not reported."""

    return data.get(key) if isinstance(data, dict) else None


def get_whole(data: Any) -> Any:
    """Get the whole data of a source not keyed by the device MAC."""

    return data


def _is_online(item: Any) -> bool:
    """Check whether an item is reported online, False when missing."""

    return item is not None and bool(item.online)


def get_new(
    previous: Mapping[Any, Any], current: Mapping[Any, Any]
) -> list[Any]:
    """Get the items online and absent from the previous read."""

    return [
        item
        for key, item in current.items()
        if key not in previous and item.online
    ]


def get_connected(
    previous: Mapping[Any, Any], current: Mapping[Any, Any]
) -> list[Any]:
    """Get the items which came online, from offline or absent."""

    return [
        item
        for key, item in current.items()
        if item.online and not _is_online(previous.get(key))
    ]


def get_disconnected(
    previous: Mapping[Any, Any], current: Mapping[Any, Any]
) -> list[Any]:
    """Get the items which went offline, the last known one when gone."""

    return [
        current.get(key, item)
        for key, item in previous.items()
        if item.online and not _is_online(current.get(key))
    ]


def mask_macs(value: Any) -> Any:
    """Mask every MAC of the entry as the library masks its own."""

    if isinstance(value, Mapping):
        return {key: mask_macs(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [mask_macs(item) for item in value]
    if isinstance(value, str):
        # A port is saved with the MAC of its node first
        text, separator, rest = value.partition("_")
        if (mac := MacAddress.from_value_safe(text)) is not None:
            return f"{mac.mask()}{separator}{rest}"

    return value


def to_identifier(mac: MacAddress) -> tuple[str, str]:
    """Convert a MAC to a device identifier."""

    return (DOMAIN, to_mac(mac))


def to_mac(mac: MacAddress) -> str:
    """Convert a MAC to its Home Assistant format."""

    return format_mac(str(mac))


def to_serial(serial: Serial | None) -> str | None:
    """Convert a serial number to plain text, None when missing."""

    return str(serial) if serial is not None else None


def get_entry_unique_id(
    serial: Serial | None, mac: MacAddress | None
) -> str | None:
    """Get the unique ID of an entry: the serial number, else the MAC."""

    # Some devices report no serial number
    if serial is not None:
        return str(serial)
    return to_mac(mac) if mac is not None else None


def get_settings(config_entry: ConfigEntry) -> dict[str, Any]:
    """Get the connection settings of an entry."""

    return {
        key: config_entry.data.get(key)
        for key in (CONF_HOST, *ENTRY_KEPT_SETTINGS)
    }


def _escape_markdown(text: str) -> str:
    """Escape a plain text which Markdown has to show unchanged."""

    # Underscores inside a word are no emphasis, mostly parts of a link
    text = re.sub(r"[\\`*\[\]<>~|]|(?<!\w)_|_(?!\w)", r"\\\g<0>", text)
    # Headings, lists and rulers
    return re.sub(r"^(\d*)([#+=.)-])", r"\1\\\2", text)


def to_markdown(lines: Iterable[ARFirmwareNoteLine]) -> str | None:
    """Convert a release note to Markdown."""

    blocks: list[str] = []
    for line_type, group in groupby(lines, key=lambda line: line.type):
        texts = [_escape_markdown(line.text) for line in group]
        if line_type is ARFirmwareNoteType.HEADING:
            blocks.extend(f"**{text}**" for text in texts)
        elif line_type is ARFirmwareNoteType.ITEM:
            blocks.append("\n".join(f"- {text}" for text in texts))
        else:
            # Markdown joins the lines without a hard break
            blocks.append("  \n".join(texts))

    return "\n\n".join(blocks) or None


def to_option(value: Any, enum: type[Enum]) -> str | None:
    """Convert an enum member to its option, None when missing or unknown."""

    return (
        value.name.lower()
        if isinstance(value, enum) and value.name != "UNKNOWN"
        else None
    )


def to_options(enum: type[Enum]) -> list[str]:
    """Get the options of every known member of an enum."""

    return [member.name.lower() for member in enum if member.name != "UNKNOWN"]


def to_str(value: Any) -> str | None:
    """Convert a value to string, None when missing."""

    return None if value is None else str(value)


def to_value(value: Any, enum: type[StrEnum]) -> str | None:
    """Convert an enum member to its value, None when missing or unknown."""

    return (
        value.value
        if isinstance(value, enum) and value.name != "UNKNOWN"
        else None
    )


def to_unique_id(raw: str) -> str:
    """Convert string to unique_id."""

    # Frozen: changing the output orphans every existing entity
    string = (
        re.sub(r"(?<=[a-z0-9:_])(?=[A-Z])|[^a-zA-Z0-9:_]", " ", raw)
        .strip()
        .replace(" ", "_")
    )
    result = string.lower()
    while "__" in result:
        result = result.replace("__", "_")

    return result


def to_version(firmware: ARFirmware | None) -> str | None:
    """Convert a firmware to its version, None when not reported."""

    return (
        None if firmware is None or firmware.major is None else str(firmware)
    )


def is_client_device(device: DeviceEntry) -> bool:
    """Check whether the device is a client, not a device of ours."""

    return all(domain != DOMAIN for domain, *_ in device.identifiers)


def is_monitored_subentry(
    config_entry: ConfigEntry, subentry_id: str | None
) -> bool:
    """Check whether a subentry is one of a monitored client."""

    subentry = config_entry.subentries.get(subentry_id or "")
    return subentry is not None and subentry.subentry_type == SUBENTRY_CLIENT


def get_device_macs(device: DeviceEntry) -> set[str]:
    """Get the MACs a device holds as connections."""

    return {
        value
        for kind, value in device.connections
        if kind == CONNECTION_NETWORK_MAC
    }


def get_monitored(config_entry: ConfigEntry) -> dict[str, str]:
    """Get the subentry of every monitored client MAC."""

    return {
        mac: subentry_id
        for subentry_id, subentry in config_entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_CLIENT
        for mac in subentry.data[CONF_MACS]
    }


def get_monitored_profiles(config_entry: ConfigEntry) -> dict[str, str]:
    """Get the subentry of every VPN profile of a monitored client."""

    return {
        profile: subentry_id
        for subentry_id, subentry in config_entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_CLIENT
        for profile in subentry.data.get(CONF_VPN_PROFILES, [])
    }


def get_client_subentry(config_entry: ConfigEntry, key: Any) -> str | None:
    """Get the subentry of a client MAC, its monitored one first."""

    return get_monitored_subentry(config_entry, key) or get_other_subentry(
        config_entry
    )


def get_monitored_subentry(config_entry: ConfigEntry, key: Any) -> str | None:
    """Get the subentry monitoring a client MAC, None when not monitored."""

    return get_monitored(config_entry).get(to_mac(key))


def get_other_subentry(config_entry: ConfigEntry) -> str | None:
    """Get the subentry of the clients not monitored."""

    return next(
        (
            subentry_id
            for subentry_id, subentry in config_entry.subentries.items()
            if subentry.subentry_type == SUBENTRY_OTHER_CLIENTS
        ),
        None,
    )


def get_subentry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, subentry_id: str
) -> DeviceEntry | None:
    """Get the device of a subentry, None when it has none."""

    return next(
        (
            device
            for device in dr.async_entries_for_config_entry(
                dr.async_get(hass), config_entry.entry_id
            )
            if device.config_subentry_id == subentry_id
        ),
        None,
    )
