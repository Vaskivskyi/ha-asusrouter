"""AsusRouter DDNS module."""

from __future__ import annotations

from operator import attrgetter
from typing import Any

from asusrouter.modules.ddns import (
    ACTIVE_STATUSES,
    ARDdnsField,
    ARDdnsServer,
    ARDdnsSourceUniversal,
    ARDdnsStatus,
)
from homeassistant.const import EntityCategory

from ..entity import ARBinarySensorDescription
from ..helpers import get_filled, to_str, to_value


def _get_status(status: ARDdnsStatus | None) -> str | None:
    """Get the device code of the DDNS status."""

    if status in (None, ARDdnsStatus.NONE, ARDdnsStatus.UNKNOWN):
        return None
    return status.value


def _get_attributes(ddns: dict[ARDdnsField, Any]) -> dict[str, Any]:
    """Get the attributes of the DDNS."""

    return {
        "enabled": ddns.get(ARDdnsField.STATE),
        "hostname": to_str(ddns.get(ARDdnsField.HOSTNAME)),
        "ip_address": to_str(ddns.get(ARDdnsField.IP_ADDRESS)),
        "old_name": to_str(ddns.get(ARDdnsField.HOSTNAME_OLD)),
        "replace_status": ddns.get(ARDdnsField.REPLACE_STATUS),
        "server": to_value(ddns.get(ARDdnsField.SERVER), ARDdnsServer),
        "status": _get_status(ddns.get(ARDdnsField.STATUS)),
        "updated": ddns.get(ARDdnsField.UPDATED),
    }


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="ddns",
        translation_key="ddns",
        source=ARDdnsSourceUniversal,
        unique_id_name="DDNS",
        data_fn=get_filled,
        value_fn=lambda ddns: bool(
            ddns.get(ARDdnsField.STATE)
            and ddns.get(ARDdnsField.STATUS) in ACTIVE_STATUSES
        ),
        attributes_fn=_get_attributes,
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)
