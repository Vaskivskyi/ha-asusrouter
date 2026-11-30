"""AsusRouter helpers module."""

from __future__ import annotations

from enum import StrEnum
import re
from typing import Any

from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from homeassistant.helpers.device_registry import DeviceEntry, format_mac

from .const import DOMAIN

# Label of every band in the unique_id names
BAND_LABELS: dict[ARWiFiBand, str] = {
    ARWiFiBand.BAND_2G1: "2.4 GHz",
    ARWiFiBand.BAND_2G2: "2.4 GHz-2",
    ARWiFiBand.BAND_5G1: "5 GHz",
    ARWiFiBand.BAND_5G2: "5 GHz-2",
    ARWiFiBand.BAND_6G1: "6 GHz",
    ARWiFiBand.BAND_6G2: "6 GHz-2",
}


def to_identifier(mac: MacAddress) -> tuple[str, str]:
    """Convert a MAC to a device identifier."""

    return (DOMAIN, format_mac(str(mac)))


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
