"""AsusRouter services module."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter import AsusRouterError
from asusrouter.modules.ai import (
    ARAIAnswer,
    ARAIQuestionAction,
    ARAISuggestion,
    ai_assistant_supported,
)
from homeassistant.const import ATTR_CONFIG_ENTRY_ID, ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    service,
)
import probatio

from .clients import async_remove_clients
from .const import DOMAIN
from .helpers import is_client_device, is_monitored_subentry

if TYPE_CHECKING:
    from . import ARConfigEntry

ATTR_QUESTION = "question"
SERVICE_ASK_ASSISTANT = "ask_assistant"
SERVICE_REMOVE_CLIENT = "remove_client"

# It is sent in the URL, the limit of the device is not known
_QUESTION_MAX = 500


# The assistant speaks only English
_SUGGESTIONS: dict[ARAISuggestion, str] = {
    ARAISuggestion.AI_BOARD_IP: "look up the IP address of the AI board",
    ARAISuggestion.CLIENT_COUNT: "look up the number of connected devices",
    ARAISuggestion.FEEDBACK: "send feedback to ASUS",
    ARAISuggestion.FIRMWARE_UPDATE: "update the firmware",
    ARAISuggestion.FIRMWARE_VERSION: "look up the firmware version",
    ARAISuggestion.GUEST_PORTAL_OFF: "turn off the guest portal",
    ARAISuggestion.GUEST_PORTAL_ON: "turn on the guest portal",
    ARAISuggestion.INTERNET_PAUSE: "pause the internet",
    ARAISuggestion.INTERNET_RESUME: "resume the internet",
    ARAISuggestion.LED_OFF: "turn off the LED",
    ARAISuggestion.LED_ON: "turn on the LED",
    ARAISuggestion.OPERATION_MODE: "open the operation mode settings",
    ARAISuggestion.QOS_GAME_OFF: "turn off the QoS game mode",
    ARAISuggestion.QOS_GAME_ON: "turn on the QoS game mode",
    ARAISuggestion.QOS_MEDIA_OFF: "turn off the QoS media mode",
    ARAISuggestion.QOS_MEDIA_ON: "turn on the QoS media mode",
    ARAISuggestion.QOS_WORK_OFF: "turn off the QoS work from home mode",
    ARAISuggestion.QOS_WORK_ON: "turn on the QoS work from home mode",
    ARAISuggestion.REBOOT: "reboot the router",
    ARAISuggestion.SYSTEM_STATUS: "look up the system status",
    ARAISuggestion.SYSTEM_TIME: "look up the time of the router",
    ARAISuggestion.SYSTEM_USAGE: "look up the CPU and RAM usage",
    ARAISuggestion.VPN_SETTINGS: "open the VPN settings",
    ARAISuggestion.WAN_IP: "look up the WAN IP address",
    ARAISuggestion.WAN_SETTINGS: "open the WAN settings",
    ARAISuggestion.WAN_TYPE: "look up the WAN type",
    ARAISuggestion.WIFI_11B_OFF: "turn off the 802.11b mode",
    ARAISuggestion.WIFI_11B_ON: "turn on the 802.11b mode",
    ARAISuggestion.WIFI_SETTINGS: "open the WiFi settings",
    ARAISuggestion.WIFI_SHARE: "share the WiFi with a QR code",
    ARAISuggestion.WIFI_STATUS: "look up the WiFi status",
}


def _get_text(answer: ARAIAnswer) -> str | None:
    """Get the answer to read, with the suggestions as in the web panel."""

    lines = [answer.text] if answer.text else []
    lines.extend(
        f"Suggestion: {_SUGGESTIONS[suggestion]}"
        for suggestion in answer.suggestions
        if suggestion in _SUGGESTIONS
    )
    return "\n".join(lines) or None


async def _async_ask_assistant(call: ServiceCall) -> ServiceResponse:
    """Ask the router assistant, its suggestions are never run."""

    config_entry: ARConfigEntry = service.async_get_config_entry(
        call.hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID)
    )
    bridge = config_entry.runtime_data.bridge
    if not ai_assistant_supported(bridge.identity):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="assistant_not_supported",
            translation_placeholders={"device": config_entry.title},
        )

    error: AsusRouterError | None = None
    answer: ARAIAnswer | None = None
    try:
        answer = await bridge.api.async_run_action(
            ARAIQuestionAction(call.data[ATTR_QUESTION])
        )
    except AsusRouterError as ex:
        error = ex
    if answer is None:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="assistant_no_answer",
        ) from error

    return {
        "answer": _get_text(answer),
        "match": answer.match,
        "suggestions": [
            suggestion.name.lower()
            for suggestion in answer.suggestions
            if suggestion is not ARAISuggestion.UNKNOWN
        ],
    }


def _get_client_device(hass: HomeAssistant, device_id: str) -> dr.DeviceEntry:
    """Get the device of a client which can be removed."""

    device = dr.async_get(hass).async_get(
        device_id, include_child_devices=False, include_composite_devices=False
    )
    config_entry = (
        None
        if device is None
        else hass.config_entries.async_get_entry(device.config_entry_id)
    )
    if (
        device is None
        or config_entry is None
        or config_entry.domain != DOMAIN
        or not is_client_device(device)
    ):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="not_a_client",
            translation_placeholders={
                "device": device_id
                if device is None
                else device.name_by_user or device.name or device_id
            },
        )
    # Its subentry owns the device of a monitored client
    if is_monitored_subentry(config_entry, device.config_subentry_id):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="monitored_client"
        )
    return device


async def _async_remove_client(call: ServiceCall) -> None:
    """Remove offline clients, checking all of them before the first."""

    clients: dict[str, list[dr.DeviceEntry]] = {}
    for device_id in dict.fromkeys(call.data[ATTR_DEVICE_ID]):
        device = _get_client_device(call.hass, device_id)
        clients.setdefault(device.config_entry_id, []).append(device)

    entries: dict[str, ARConfigEntry] = {
        entry_id: service.async_get_config_entry(call.hass, DOMAIN, entry_id)
        for entry_id in clients
    }
    for entry_id, devices in clients.items():
        await async_remove_clients(call.hass, entries[entry_id], devices)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Set up the actions of the integration."""

    hass.services.async_register(
        DOMAIN,
        SERVICE_ASK_ASSISTANT,
        _async_ask_assistant,
        schema=probatio.Schema(
            {
                probatio.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
                probatio.Required(ATTR_QUESTION): probatio.All(
                    cv.string,
                    probatio.Strip,
                    probatio.Length(min=1, max=_QUESTION_MAX),
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_CLIENT,
        _async_remove_client,
        schema=probatio.Schema(
            {
                probatio.Required(ATTR_DEVICE_ID): probatio.All(
                    cv.ensure_list, [cv.string], probatio.Length(min=1)
                ),
            }
        ),
    )
