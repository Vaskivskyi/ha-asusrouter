"""Tests for the WAN module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

from asusrouter.modules.common.connection import (
    ARConnectionMethod,
    ARConnectionStatus,
)
from asusrouter.modules.wan import (
    ARDualWan,
    ARDualWanMode,
    ARWan,
    ARWanAction,
    ARWanAddress,
    ARWanAggregation,
    ARWanAuxState,
    ARWanCommand,
    ARWanRealIpAction,
    ARWanSourceUniversal,
    ARWanState,
    ARWanStopReason,
    ARWanUnit,
)
from asusrouter.tools.identifiers.ip import IpAddress
from homeassistant.const import EntityCategory
import pytest

from custom_components.asusrouter.entity import AREntityDescription
from custom_components.asusrouter.modules.wan import (
    BINARY_SENSORS,
    BUTTONS,
    SENSORS,
    SWITCHES,
)


def _get_ip(value: str) -> IpAddress:
    """Create an IP address."""

    ip = IpAddress.from_value_safe(value)
    assert ip is not None
    return ip


def _get_address(prefix: str) -> ARWanAddress:
    """Create a WAN address in the given network."""

    return ARWanAddress(
        ip=_get_ip(f"{prefix}.10"),
        gateway=_get_ip(f"{prefix}.1"),
        mask=_get_ip("255.255.255.0"),
        dns=[_get_ip(f"{prefix}.53")],
        lease=86400,
        expires=3600,
    )


WAN = ARWan(
    active_unit=0,
    units={
        0: ARWanUnit(
            index=0,
            enable=True,
            primary=True,
            protocol=ARConnectionMethod.PPPOE,
            state=ARWanState.CONNECTED,
            stop_reason=ARWanStopReason.NONE,
            aux_state=ARWanAuxState.NONE,
            link=True,
            real_ip=_get_ip("203.0.113.1"),
            main=_get_address("192.0.2"),
            extra=_get_address("198.51.100"),
        ),
        1: ARWanUnit(index=1, state=ARWanState.DISCONNECTED),
    },
    dualwan=ARDualWan(
        mode=ARDualWanMode.LOAD_BALANCE, priority=["wan", "usb"], state=True
    ),
    aggregation=ARWanAggregation(state=False, ports=["wan", "lan1"]),
    internet_status=ARConnectionStatus.CONNECTED,
)

DESCRIPTIONS: dict[str, AREntityDescription] = {
    description.key: description for description in (*BINARY_SENSORS, *SENSORS)
}


def _get_description(key: str) -> AREntityDescription:
    """Get a description, checking that it reads the whole WAN state."""

    description = DESCRIPTIONS[key]
    assert description.data_fn is not None
    assert description.data_fn(WAN) is WAN

    return description


@pytest.mark.parametrize("data", [None, {}])
def test_data_unread(data: Any) -> None:
    """Test that nothing is read before the WAN state is."""

    for description in DESCRIPTIONS.values():
        assert description.data_fn is not None
        assert description.data_fn(data) is None


@pytest.mark.parametrize(
    ("key", "unique_id_name", "enabled"),
    [
        ("dual_wan", "Dual WAN", False),
        ("internet", "Internet", True),
        ("wan", "WAN", False),
        ("wan_aggregation", "WAN Aggregation", False),
        ("wan_ip", "WAN IP", False),
        ("wan_ip_extra", "WAN IP (Extra)", False),
        ("wan_ip_secondary", "WAN IP (Secondary)", False),
        ("wan_ip_secondary_extra", "WAN IP (Secondary) (Extra)", False),
        ("wan_secondary", "WAN (Secondary)", False),
    ],
)
def test_description(key: str, unique_id_name: str, enabled: bool) -> None:
    """Test that every entity keeps its unique_id and default."""

    description = _get_description(key)

    assert description.translation_key == key
    assert description.unique_id_name == unique_id_name
    assert description.entity_registry_enabled_default is enabled
    assert description.source is ARWanSourceUniversal


@pytest.mark.parametrize(
    ("status", "active_unit", "value", "available"),
    [
        (ARConnectionStatus.CONNECTED, 0, True, True),
        (ARConnectionStatus.CONNECTING, 0, False, True),
        (ARConnectionStatus.DISCONNECTED, 0, False, True),
        # Stale internet status
        (ARConnectionStatus.CONNECTED, 1, False, True),
        (ARConnectionStatus.UNKNOWN, 0, False, False),
        (ARConnectionStatus.CONNECTED, None, False, False),
    ],
)
def test_internet(
    status: ARConnectionStatus,
    active_unit: int | None,
    value: bool,
    available: bool,
) -> None:
    """Test that the internet connection reports the library state."""

    description = _get_description("internet")
    wan = ARWan(
        active_unit=active_unit, units=WAN.units, internet_status=status
    )

    assert description.value_fn(wan) is value
    assert description.available_fn is not None
    assert description.available_fn(wan) is available


@pytest.mark.parametrize(
    ("active_unit", "attributes"),
    [
        (0, {"ip_address": "192.0.2.10", "wan_unit": 0}),
        (1, {"ip_address": None, "wan_unit": 1}),
        (None, {"ip_address": None, "wan_unit": None}),
    ],
)
def test_internet_attributes(
    active_unit: int | None, attributes: dict[str, Any]
) -> None:
    """Test that the internet connection reports its WAN unit."""

    description = _get_description("internet")
    wan = ARWan(active_unit=active_unit, units=WAN.units)

    assert description.attributes_fn is not None
    assert description.attributes_fn(wan) == attributes


@pytest.mark.parametrize(
    ("key", "value", "available", "attributes"),
    [
        (
            "wan",
            True,
            True,
            {
                "link": True,
                "primary": True,
                "protocol": "pppoe",
                "public_ip": "203.0.113.1",
            },
        ),
        (
            "wan_secondary",
            False,
            True,
            {
                "link": False,
                "primary": False,
                "protocol": None,
                "public_ip": None,
            },
        ),
    ],
)
def test_unit(
    key: str, value: bool, available: bool, attributes: dict[str, Any]
) -> None:
    """Test that every WAN unit reports its connection."""

    description = _get_description(key)

    assert description.value_fn(WAN) is value
    assert description.available_fn is not None
    assert description.available_fn(WAN) is available
    assert description.attributes_fn is not None
    assert description.attributes_fn(WAN) == attributes


def test_unit_unknown() -> None:
    """Test that a WAN unit with an unknown status is unavailable."""

    description = _get_description("wan")
    wan = ARWan(units={0: ARWanUnit(index=0)})

    assert description.available_fn is not None
    assert description.available_fn(wan) is False


@pytest.mark.parametrize(
    "key",
    [
        "wan",
        "wan_ip",
        "wan_ip_extra",
        "wan_ip_secondary",
        "wan_ip_secondary_extra",
        "wan_secondary",
    ],
)
def test_unit_missing(key: str) -> None:
    """Test that an entity of a unit missing from the data is unavailable."""

    description = _get_description(key)

    assert description.available_fn is not None
    assert description.available_fn(ARWan()) is False


@pytest.mark.parametrize(
    ("key", "value", "attributes"),
    [
        (
            "wan_ip",
            "192.0.2.10",
            {
                "dns": ["192.0.2.53"],
                "gateway": "192.0.2.1",
                "mask": "255.255.255.0",
            },
        ),
        (
            "wan_ip_extra",
            "198.51.100.10",
            {
                "dns": ["198.51.100.53"],
                "gateway": "198.51.100.1",
                "mask": "255.255.255.0",
            },
        ),
        # Nothing reported for the unit
        (
            "wan_ip_secondary",
            None,
            {
                "dns": [],
                "gateway": None,
                "mask": None,
            },
        ),
        (
            "wan_ip_secondary_extra",
            None,
            {
                "dns": [],
                "gateway": None,
                "mask": None,
            },
        ),
    ],
)
def test_address(
    key: str, value: str | None, attributes: dict[str, Any]
) -> None:
    """Test that every WAN address reports its IP and its network."""

    description = _get_description(key)

    assert description.value_fn(WAN) == value
    assert description.attributes_fn is not None
    assert description.attributes_fn(WAN) == attributes


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (ARDualWanMode.FAILOVER, "failover"),
        (ARDualWanMode.FALLBACK, "fallback"),
        (ARDualWanMode.LOAD_BALANCE, "load_balance"),
        (ARDualWanMode.UNKNOWN, None),
    ],
)
def test_dual_wan(mode: ARDualWanMode, expected: str | None) -> None:
    """Test that the dual WAN reports its state and its mode."""

    description = _get_description("dual_wan")
    wan = ARWan(dualwan=ARDualWan(mode=mode, priority=["wan"], state=True))

    assert description.value_fn(wan) is True
    assert description.attributes_fn is not None
    assert description.attributes_fn(wan) == {
        "mode": expected,
        "priority": ["wan"],
    }


def test_wan_aggregation() -> None:
    """Test that the WAN aggregation reports its state and its ports."""

    description = _get_description("wan_aggregation")

    assert description.value_fn(WAN) is False
    assert description.attributes_fn is not None
    assert description.attributes_fn(WAN) == {"ports": ["wan", "lan1"]}


@pytest.mark.parametrize("key", ["dual_wan", "wan_aggregation"])
@pytest.mark.parametrize(("wan", "expected"), [(WAN, True), (ARWan(), False)])
def test_reported(key: str, wan: ARWan, expected: bool) -> None:
    """Test that a feature exists only when the device reports it."""

    description = _get_description(key)

    assert description.exists_fn is not None
    assert description.exists_fn(wan) is expected
    assert description.available_fn is not None
    assert description.available_fn(wan) is expected


@pytest.mark.parametrize("is_router", [True, False])
@pytest.mark.parametrize(
    "description",
    [*BINARY_SENSORS, *SENSORS, *SWITCHES, *BUTTONS[:2]],
    ids=lambda item: item.key,
)
def test_supported(
    description: AREntityDescription, *, is_router: bool
) -> None:
    """Test that the WAN entities exist only on a router."""

    assert description.supported_fn is not None
    assert description.supported_fn(Mock(is_router=is_router)) is is_router


@pytest.mark.parametrize(
    ("index", "key", "unique_id_name"),
    [
        (0, "wan_enable", "WAN enable"),
        (1, "wan_enable_secondary", "WAN enable (Secondary)"),
    ],
)
@pytest.mark.parametrize("state", [True, False])
def test_switch(
    index: int, key: str, unique_id_name: str, state: bool
) -> None:
    """Test that a unit switch reads and toggles its own unit, disabled."""

    description = SWITCHES[index]
    wan = ARWan(units={index: ARWanUnit(index=index, enable=state)})

    assert description.key == key
    assert description.translation_key == key
    assert description.unique_id_name == unique_id_name
    assert description.source is ARWanSourceUniversal
    assert description.entity_category is EntityCategory.CONFIG
    assert description.entity_registry_enabled_default is False
    assert description.data_fn is not None
    assert description.data_fn(wan) is wan
    assert description.value_fn(wan) is state
    assert description.action_fn(not state, wan) == ARWanAction(
        unit=index,
        command=ARWanCommand.DISABLE if state else ARWanCommand.ENABLE,
    )
    assert description.available_fn is not None
    assert description.available_fn(wan) is True
    assert description.available_fn(ARWan()) is False


@pytest.mark.parametrize(
    ("index", "key", "unique_id_name"),
    [
        (0, "wan_reconnect", "WAN reconnect"),
        (1, "wan_reconnect_secondary", "WAN reconnect (Secondary)"),
    ],
)
def test_reconnect_button(index: int, key: str, unique_id_name: str) -> None:
    """Test that a unit button restarts its own unit, disabled."""

    description = BUTTONS[index]
    wan = ARWan(units={index: ARWanUnit(index=index)})

    assert description.key == key
    assert description.translation_key == key
    assert description.unique_id_name == unique_id_name
    assert description.source is ARWanSourceUniversal
    assert description.entity_category is EntityCategory.CONFIG
    assert description.entity_registry_enabled_default is False
    assert description.action_fn is not None
    assert description.action_fn(wan) == ARWanAction(
        unit=index, command=ARWanCommand.RESTART
    )
    assert description.available_fn is not None
    assert description.available_fn(wan) is True
    assert description.available_fn(ARWan()) is False


def test_public_ip_button() -> None:
    """Test that the public IP button runs the router-level check."""

    description = BUTTONS[2]

    assert description.key == "check_public_ip"
    assert description.translation_key == "check_public_ip"
    assert description.unique_id_name == "Check public IP"
    assert description.source is ARWanSourceUniversal
    assert description.entity_category is EntityCategory.CONFIG
    assert description.entity_registry_enabled_default is False
    assert description.action_fn is not None
    assert isinstance(description.action_fn(ARWan()), ARWanRealIpAction)


@pytest.mark.parametrize(
    ("is_router", "supported", "expected"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_public_ip_supported(
    monkeypatch: pytest.MonkeyPatch,
    *,
    is_router: bool,
    supported: bool,
    expected: bool,
) -> None:
    """Test that the public IP button needs a router with realip support."""

    monkeypatch.setattr(
        "custom_components.asusrouter.modules.wan.real_ip_supported",
        lambda _: supported,
    )
    description = BUTTONS[2]

    assert description.supported_fn is not None
    assert description.supported_fn(Mock(is_router=is_router)) is expected
