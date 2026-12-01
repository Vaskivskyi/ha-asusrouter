"""Tests for the port forwarding module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

from asusrouter.modules.port_forwarding import (
    ARPortForwardingAction,
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingSourceUniversal,
)
from homeassistant.const import EntityCategory
import pytest

from custom_components.asusrouter.helpers import get_filled
from custom_components.asusrouter.modules.port_forwarding import SWITCHES

DESCRIPTION = SWITCHES[0]

DATA: dict[ARPortForwardingField, Any] = {
    ARPortForwardingField.STATE: True,
}


def test_description() -> None:
    """Test that the port forwarding keeps its unique_id and default."""

    assert DESCRIPTION.translation_key == "port_forwarding"
    assert DESCRIPTION.unique_id_name == "Port forwarding"
    assert DESCRIPTION.source is ARPortForwardingSourceUniversal
    assert DESCRIPTION.entity_category is EntityCategory.CONFIG
    assert DESCRIPTION.entity_registry_enabled_default is False


@pytest.mark.parametrize("is_router", [True, False])
def test_supported(is_router: bool) -> None:
    """Test that only a router has the port forwarding."""

    assert DESCRIPTION.supported_fn is not None
    assert DESCRIPTION.supported_fn(Mock(is_router=is_router)) is is_router


def test_data() -> None:
    """Test that nothing is read before the port forwarding state is."""

    assert DESCRIPTION.data_fn is get_filled


@pytest.mark.parametrize("state", [True, False])
def test_value(state: bool) -> None:
    """Test that the port forwarding reports its state."""

    assert (
        DESCRIPTION.value_fn({**DATA, ARPortForwardingField.STATE: state})
        is state
    )


@pytest.mark.parametrize("state", [True, False])
def test_action(state: bool) -> None:
    """Test that the port forwarding is switched by its library action."""

    assert DESCRIPTION.action_fn(state, DATA) == ARPortForwardingAction(
        command=ARPortForwardingCommand.STATE, state=state
    )


def test_no_attributes() -> None:
    """Test that the port forwarding lists no rules."""

    assert DESCRIPTION.attributes_fn is None
