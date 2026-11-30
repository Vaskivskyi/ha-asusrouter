"""Tests for the switch module."""

from __future__ import annotations

import pytest

from custom_components.asusrouter import switch
from custom_components.asusrouter.modules import SWITCHES
from custom_components.asusrouter.switch import ARSwitch
from tests.helpers import assert_setup_entry

pytestmark = pytest.mark.asyncio


async def test_setup_entry() -> None:
    """Test that every switch of the device and its nodes is added."""

    await assert_setup_entry(switch, SWITCHES, ARSwitch)
