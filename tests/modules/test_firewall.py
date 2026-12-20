"""Tests for the firewall module."""

from __future__ import annotations

from unittest.mock import Mock

from asusrouter.modules.firewall import (
    ARFirewallAction,
    ARFirewallField,
    ARFirewallSourceUniversal,
)
from homeassistant.const import EntityCategory
import pytest

from custom_components.asusrouter.helpers import get_filled
from custom_components.asusrouter.modules.firewall import SWITCHES

FIREWALL = SWITCHES[0]


def test_description() -> None:
    """Test that the switch keeps its unique_id and is enabled."""

    assert len(SWITCHES) == 1
    assert FIREWALL.key == "firewall"
    assert FIREWALL.unique_id_name == "Firewall"
    assert FIREWALL.source is ARFirewallSourceUniversal
    assert FIREWALL.data_fn is get_filled
    assert FIREWALL.entity_category is EntityCategory.CONFIG
    assert FIREWALL.entity_registry_enabled_default is True


@pytest.mark.parametrize("is_router", [True, False])
def test_supported(is_router: bool) -> None:
    """Test that only a router has the firewall switch."""

    assert FIREWALL.supported_fn is not None
    assert FIREWALL.supported_fn(Mock(is_router=is_router)) is is_router


@pytest.mark.parametrize("state", [True, False])
def test_firewall(state: bool) -> None:
    """Test that the switch reports and switches its state."""

    data = {ARFirewallField.STATE: state}

    assert FIREWALL.value_fn(data) is state
    assert FIREWALL.action_fn(state, data) == ARFirewallAction(state=state)
