"""Tests for the services module."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.error import AsusRouterConnectionError, AsusRouterError
from asusrouter.modules.ai import (
    ARAIAnswer,
    ARAICapability,
    ARAIQuestionAction,
    ARAISuggestion,
)
from asusrouter.modules.clients import (
    ARClientRemoveAction,
    ARClientsSourceUniversal,
)
from asusrouter.modules.service.action import ARServiceError, ARServiceResult
from asusrouter.modules.support import ARSupportType
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
import probatio
import pytest

from custom_components.asusrouter import async_setup
from custom_components.asusrouter.const import DOMAIN, SUBENTRY_CLIENT
from custom_components.asusrouter.services import _SUGGESTIONS, _get_text

QUESTION = "How do I turn off the LED?"

_REMOVED = ARServiceResult(success=True)
_ONLINE = ARServiceResult(success=False, error=ARServiceError.CLIENT_ONLINE)


@pytest.fixture
async def hass(tmp_path: Path) -> AsyncIterator[HomeAssistant]:
    """Create a Home Assistant instance."""

    instance = HomeAssistant(str(tmp_path))
    yield instance
    await instance.async_stop(force=True)


def _get_entry(answer: Any, *, supported: bool = True) -> Mock:
    """Create a config entry with a bridge mocked."""

    entry = Mock(title="Router")
    bridge = entry.runtime_data.bridge
    bridge.identity.support = {
        ARSupportType.AI: True,
        ARSupportType.AI_CAPABILITIES: [ARAICapability.SLM]
        if supported
        else [],
    }
    bridge.api.async_run_action = AsyncMock(side_effect=[answer])
    return entry


async def _async_ask(
    hass: HomeAssistant, entry: Mock, question: str = QUESTION
) -> Any:
    """Ask the assistant of the entry."""

    assert await async_setup(hass, {})
    with patch(
        "custom_components.asusrouter.services.service.async_get_config_entry",
        return_value=entry,
    ):
        return await hass.services.async_call(
            DOMAIN,
            "ask_assistant",
            {"question": question},
            blocking=True,
            return_response=True,
        )


async def test_ask(hass: HomeAssistant) -> None:
    """Test that the suggestion is returned, but not run."""

    entry = _get_entry(
        ARAIAnswer(
            match=88.2,
            # A code the library does not know is of no use
            suggestions=(ARAISuggestion.LED_OFF, ARAISuggestion.UNKNOWN),
        )
    )

    assert await _async_ask(hass, entry, f" {QUESTION} ") == {
        "answer": "Suggestion: turn off the LED",
        "match": 88.2,
        "suggestions": ["led_off"],
    }
    entry.runtime_data.bridge.api.async_run_action.assert_awaited_once_with(
        ARAIQuestionAction(QUESTION)
    )


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (ARAIAnswer(text="Text"), "Text"),
        (
            ARAIAnswer(text="Text", suggestions=(ARAISuggestion.REBOOT,)),
            "Text\nSuggestion: reboot the router",
        ),
        (ARAIAnswer(suggestions=(ARAISuggestion.UNKNOWN,)), None),
        # Not a match
        (ARAIAnswer(match=3.0), None),
    ],
)
def test_get_text(answer: ARAIAnswer, expected: str | None) -> None:
    """Test that the suggestions are a readable part of the answer."""

    assert _get_text(answer) == expected


def test_suggestions() -> None:
    """Test that every known suggestion has a text."""

    assert set(_SUGGESTIONS) == set(ARAISuggestion) - {ARAISuggestion.UNKNOWN}


@pytest.mark.parametrize("answer", [None, AsusRouterConnectionError("Off")])
async def test_no_answer(hass: HomeAssistant, answer: Any) -> None:
    """Test that a missing answer is an error."""

    with pytest.raises(HomeAssistantError) as error:
        await _async_ask(hass, _get_entry(answer))

    assert error.value.translation_key == "assistant_no_answer"


async def test_not_supported(hass: HomeAssistant) -> None:
    """Test that a router without the assistant is not asked."""

    entry = _get_entry(None, supported=False)

    with pytest.raises(ServiceValidationError) as error:
        await _async_ask(hass, entry)

    assert error.value.translation_key == "assistant_not_supported"
    entry.runtime_data.bridge.api.async_run_action.assert_not_awaited()


@pytest.mark.parametrize("question", [" ", "a" * 501])
async def test_invalid_question(hass: HomeAssistant, question: str) -> None:
    """Test that an empty and a too long question are refused."""

    with pytest.raises(probatio.Invalid):
        await _async_ask(hass, _get_entry(None), question)


def _get_device(number: int, **changes: Any) -> Mock:
    """Create the device of a client."""

    device = Mock(
        id=f"device{number}",
        connections={(CONNECTION_NETWORK_MAC, f"aa:bb:cc:dd:ee:1{number}")},
        identifiers=set(),
        config_entry_id="entry",
        config_subentry_id=None,
        name_by_user=None,
    )
    device.name = f"Client {number}"
    device.configure_mock(**changes)
    return device


class _Removal:
    """A router with two clients and a registry following the calls."""

    def __init__(
        self, hass: HomeAssistant, *results: Any, **changes: Any
    ) -> None:
        """Set up the entry and the registry."""

        self.hass = hass
        self.calls: list[str] = []
        self.devices = {
            "device1": _get_device(1),
            "device2": _get_device(2, **changes),
        }
        self.coordinators = {
            ARClientsSourceUniversal: Mock(
                async_refresh=AsyncMock(
                    side_effect=lambda: self.calls.append("refresh")
                )
            )
        }
        answers = iter(results)

        async def run(action: ARClientRemoveAction) -> Any:
            """Answer the next removal."""

            self.calls.append(action.mac.as_asus()[-2:])
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.entry = Mock(
            domain=DOMAIN,
            subentries={"client": Mock(subentry_type=SUBENTRY_CLIENT)},
        )
        self.entry.runtime_data.coordinators = self.coordinators
        self.entry.runtime_data.bridge.api.async_run_action = run

    async def async_remove(self, *device_ids: str) -> None:
        """Call the action."""

        registry = Mock(
            async_get=lambda device_id, **_: self.devices.get(device_id),
            async_remove_device=self.calls.append,
        )
        assert await async_setup(self.hass, {})
        with (
            patch(
                "custom_components.asusrouter.services.dr.async_get",
                return_value=registry,
            ),
            patch(
                "custom_components.asusrouter.services.service"
                ".async_get_config_entry",
                return_value=self.entry,
            ),
            patch.object(
                self.hass,
                "config_entries",
                Mock(async_get_entry=lambda _: self.entry),
            ),
        ):
            await self.hass.services.async_call(
                DOMAIN,
                "remove_client",
                {"device_id": list(device_ids)},
                blocking=True,
            )


async def test_remove_client(hass: HomeAssistant) -> None:
    """Test that the router goes first and a refresh before the devices."""

    removal = _Removal(hass, _REMOVED, _REMOVED)
    await removal.async_remove("device1", "device2", "device1")

    assert removal.calls == ["11", "12", "refresh", "device1", "device2"]


async def test_remove_client_without_list(hass: HomeAssistant) -> None:
    """Test that a device left from an earlier client list is removed."""

    removal = _Removal(hass, _REMOVED)
    removal.coordinators.clear()
    await removal.async_remove("device1")

    assert removal.calls == ["11", "device1"]


@pytest.mark.parametrize(
    ("answer", "key"),
    [
        (_ONLINE, "client_online"),
        (ARServiceResult(success=False), "client_not_removed"),
        (AsusRouterError("Off"), "client_not_removed"),
    ],
)
async def test_remove_client_fails(
    hass: HomeAssistant, answer: Any, key: str
) -> None:
    """Test that only the clients the router removed leave Home Assistant."""

    removal = _Removal(hass, _REMOVED, answer)
    with pytest.raises(HomeAssistantError) as error:
        await removal.async_remove("device1", "device2")

    assert error.value.translation_key == key
    assert error.value.translation_placeholders == {"device": "Client 2"}
    assert removal.calls == ["11", "12", "refresh", "device1"]


@pytest.mark.parametrize(
    ("device_id", "changes", "key"),
    [
        ("missing", {}, "not_a_client"),
        ("device2", {"identifiers": {(DOMAIN, "router")}}, "not_a_client"),
        ("device2", {"config_subentry_id": "client"}, "monitored_client"),
    ],
)
async def test_remove_client_refused(
    hass: HomeAssistant, device_id: str, changes: dict[str, Any], key: str
) -> None:
    """Test that one wrong device keeps all the clients."""

    removal = _Removal(hass, **changes)
    with pytest.raises(ServiceValidationError) as error:
        await removal.async_remove("device1", device_id)

    assert error.value.translation_key == key
    assert removal.calls == []


async def test_remove_client_other_integration(hass: HomeAssistant) -> None:
    """Test that the device of another integration is refused."""

    removal = _Removal(hass)
    removal.entry.domain = "other"
    with pytest.raises(ServiceValidationError) as error:
        await removal.async_remove("device1")

    assert error.value.translation_key == "not_a_client"


async def test_remove_client_nothing(hass: HomeAssistant) -> None:
    """Test that an empty selection is refused."""

    with pytest.raises(probatio.Invalid):
        await _Removal(hass).async_remove()
