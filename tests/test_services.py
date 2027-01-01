"""Tests for the services module."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.error import AsusRouterConnectionError
from asusrouter.modules.ai import (
    ARAIAnswer,
    ARAICapability,
    ARAIQuestionAction,
    ARAISuggestion,
)
from asusrouter.modules.support import ARSupportType
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import probatio
import pytest

from custom_components.asusrouter import async_setup
from custom_components.asusrouter.const import DOMAIN
from custom_components.asusrouter.services import _SUGGESTIONS, _get_text

QUESTION = "How do I turn off the LED?"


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
