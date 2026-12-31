"""AsusRouter diagnostics module."""

from __future__ import annotations

from typing import Any

from asusrouter.tools.export import to_plain
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import ARConfigEntry
from .const import CONF_VPN_PROFILES
from .helpers import mask_macs

# Entry data identifying the user or the device
TO_REDACT_ENTRY = {
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    # Holds the usernames of OpenVPN
    CONF_VPN_PROFILES,
    "title",
    "unique_id",
}
# Free text of the device data, which the library cannot mask
TO_REDACT_DATA = {
    "name",
    "names",
    "password",
    "private_key",
    "public_key",
    "serial",
    "ssid",
    "ssid_fh",
    "ssid_parent",
    "username",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of a config entry."""

    runtime_data = config_entry.runtime_data
    identity = runtime_data.bridge.identity

    return {
        "entry": mask_macs(
            async_redact_data(config_entry.as_dict(), TO_REDACT_ENTRY)
        ),
        "device": {
            "brand": identity.brand,
            "firmware": str(identity.firmware),
            "model": identity.model,
            "model_original": identity.model_original,
            "operation_mode": to_plain(identity.operation_mode),
            "support": to_plain(identity.support),
            "wifi": to_plain(identity.wifi),
        },
        "nodes": len(runtime_data.nodes),
        "sources": [
            {
                "source": type(source).__name__,
                "last_update_success": coordinator.last_update_success,
                "data": async_redact_data(
                    to_plain(coordinator.data), TO_REDACT_DATA
                ),
            }
            for source, coordinator in runtime_data.coordinators.items()
        ],
    }
