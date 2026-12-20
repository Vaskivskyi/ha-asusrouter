"""Tests for the port forwarding module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

from asusrouter.modules.port_forwarding import (
    ARPortForwardingAction,
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingProtocol,
    ARPortForwardingRuleKey,
    ARPortForwardingSourceUniversal,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
import pytest

from custom_components.asusrouter.const import DOMAIN
from custom_components.asusrouter.entity import AREntityDescription
from custom_components.asusrouter.helpers import get_filled, get_whole
from custom_components.asusrouter.modules.port_forwarding import (
    SENSORS,
    SWITCHES,
)

DESCRIPTION = SWITCHES[0]
RULE = SENSORS[0]

KEY = ARPortForwardingRuleKey(
    wan_unit=0, protocol=ARPortForwardingProtocol.TCP, external="8080"
)

DATA: dict[ARPortForwardingField, Any] = {
    ARPortForwardingField.STATE: True,
}

RULE_DATA: dict[ARPortForwardingField, Any] = {
    ARPortForwardingField.NAME: "Web",
    ARPortForwardingField.PROTOCOL: ARPortForwardingProtocol.TCP,
    ARPortForwardingField.EXTERNAL_PORT: "8080",
    ARPortForwardingField.INTERNAL_IP: "192.168.1.10",
    ARPortForwardingField.INTERNAL_PORT: "80",
    ARPortForwardingField.WAN_UNIT: 0,
}

RULES_DATA: dict[ARPortForwardingField, Any] = {
    **DATA,
    ARPortForwardingField.RULES: {KEY: RULE_DATA},
}


def test_description() -> None:
    """Test that the port forwarding keeps its unique_id and default."""

    assert DESCRIPTION.translation_key == "port_forwarding"
    assert DESCRIPTION.unique_id_name == "Port forwarding"
    assert DESCRIPTION.source is ARPortForwardingSourceUniversal
    assert DESCRIPTION.entity_category is EntityCategory.CONFIG
    assert DESCRIPTION.entity_registry_enabled_default is False


@pytest.mark.parametrize("description", [DESCRIPTION, RULE])
@pytest.mark.parametrize("is_router", [True, False])
def test_supported(description: AREntityDescription, is_router: bool) -> None:
    """Test that only a router has the port forwarding."""

    assert description.supported_fn is not None
    assert description.supported_fn(Mock(is_router=is_router)) is is_router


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


@pytest.mark.parametrize("description", [DESCRIPTION, RULE])
def test_device(description: AREntityDescription) -> None:
    """Test that the switch and the rules share a service device."""

    mac = MacAddress.from_value("AA:BB:CC:DD:EE:01")
    device_info_fn = description.device_info_fn

    assert device_info_fn is not None
    assert device_info_fn(mac, "router", KEY, None) == DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, "aa:bb:cc:dd:ee:01_port_forwarding")},
        translation_key="port_forwarding",
        via_device_id="router",
    )


def test_rule_description() -> None:
    """Test that a rule sensor is keyed, removable and disabled."""

    assert RULE.translation_key == "port_forwarding_rule"
    assert RULE.source is ARPortForwardingSourceUniversal
    assert RULE.data_fn is get_whole
    assert RULE.remove_missing is True
    assert RULE.entity_category is None
    assert RULE.entity_registry_enabled_default is False
    assert RULE.attributes_fn is None


def test_rule_unique_id() -> None:
    """Test that a rule is identified by its key."""

    assert RULE.unique_id_fn is not None
    assert RULE.unique_id_fn(KEY) == "Port forwarding 0_TCP_8080"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (RULES_DATA, {KEY}),
        (DATA, set()),
        ({ARPortForwardingField.RULES: None}, set()),
        (None, set()),
    ],
)
def test_rule_keys(data: Any, expected: set[ARPortForwardingRuleKey]) -> None:
    """Test that the rules are found by their keys."""

    assert RULE.keys_fn is not None
    assert set(RULE.keys_fn(data)) == expected


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (KEY, RULE_DATA),
        (
            ARPortForwardingRuleKey(
                wan_unit=0,
                protocol=ARPortForwardingProtocol.UDP,
                external="53",
            ),
            None,
        ),
    ],
)
def test_rule_item(key: ARPortForwardingRuleKey, expected: Any) -> None:
    """Test that a rule is read by its key."""

    assert RULE.item_fn is not None
    assert RULE.item_fn(RULES_DATA, key) == expected


def test_rule_placeholder() -> None:
    """Test that the key names a rule until it is read."""

    assert RULE.placeholders_fn is not None
    assert RULE.placeholders_fn(KEY) == {"name": "0_TCP_8080"}


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (RULE_DATA, "Web"),
        ({**RULE_DATA, ARPortForwardingField.NAME: ""}, "TCP 8080"),
        (
            {
                ARPortForwardingField.PROTOCOL: ARPortForwardingProtocol.OTHER,
                ARPortForwardingField.PROTOCOL_NUMBER: 47,
            },
            "OTHER 47",
        ),
    ],
)
def test_rule_name(
    rule: dict[ARPortForwardingField, Any], expected: str
) -> None:
    """Test that a rule is named, by its protocol and port without a name."""

    assert RULE.name_fn is not None
    assert RULE.name_fn(rule) == expected


@pytest.mark.parametrize(
    ("rule", "expected"),
    [(RULE_DATA, "192.168.1.10"), ({}, None)],
)
def test_rule_value(
    rule: dict[ARPortForwardingField, Any], expected: Any
) -> None:
    """Test that a rule reports its internal IP."""

    assert RULE.value_fn(rule) == expected
