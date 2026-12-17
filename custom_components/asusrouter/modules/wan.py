"""AsusRouter WAN module."""

from __future__ import annotations

from operator import attrgetter
from typing import TYPE_CHECKING, Any

from asusrouter.modules.common.connection import ARConnectionMethod
from asusrouter.modules.wan import (
    ARDualWanMode,
    ARWan,
    ARWanAction,
    ARWanAddress,
    ARWanCommand,
    ARWanRealIpAction,
    ARWanSourceUniversal,
    ARWanUnit,
    real_ip_supported,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory

from ..entity import (
    ARBinarySensorDescription,
    ARButtonDescription,
    ARSensorDescription,
    ARSwitchDescription,
)
from ..helpers import to_option, to_str, to_value

if TYPE_CHECKING:
    from ..bridge import ARBridge

# Index of the unit, its key and its unique_id label
_UNITS = ((0, "", ""), (1, "_secondary", " (Secondary)"))


def _get_wan(data: Any) -> ARWan | None:
    """Get the WAN state, None when nothing was read."""

    return data if isinstance(data, ARWan) else None


# The device reports its WAN, not keyed by its MAC
_WAN: dict[str, Any] = {
    "source": ARWanSourceUniversal,
    "data_fn": _get_wan,
    "entity_category": EntityCategory.DIAGNOSTIC,
    # Only a router has a WAN connection of its own
    "supported_fn": attrgetter("is_router"),
}
# The WAN switches change the device, so they are configuration
_WAN_CONFIG: dict[str, Any] = {
    **_WAN,
    "entity_category": EntityCategory.CONFIG,
}


def _has_aggregation(wan: ARWan) -> bool:
    """Get whether the device reports WAN aggregation."""

    return wan.aggregation is not None


def _has_dual_wan(wan: ARWan) -> bool:
    """Get whether the device reports dual WAN."""

    return wan.dualwan is not None


def _get_internet_attributes(wan: ARWan) -> dict[str, Any]:
    """Get the attributes of the internet connection."""

    unit = wan.active

    return {
        "ip_address": None if unit is None else to_str(unit.main.ip),
        "wan_unit": wan.active_unit,
    }


def _get_unit_attributes(unit: ARWanUnit) -> dict[str, Any]:
    """Get the attributes of a WAN unit."""

    return {
        "link": unit.link,
        "primary": unit.primary,
        "protocol": to_value(unit.protocol, ARConnectionMethod),
        "public_ip": to_str(unit.real_ip),
    }


def _get_address_attributes(address: ARWanAddress) -> dict[str, Any]:
    """Get the attributes of a WAN address."""

    return {
        "dns": [str(dns) for dns in address.dns],
        "gateway": to_str(address.gateway),
        "mask": to_str(address.mask),
    }


def _get_unit_sensor(
    index: int, key: str, label: str
) -> ARBinarySensorDescription:
    """Get the description of the binary sensor of a WAN unit."""

    return ARBinarySensorDescription(
        key=f"wan{key}",
        translation_key=f"wan{key}",
        unique_id_name=f"WAN{label}",
        value_fn=lambda wan: wan.units[index].connected is True,
        attributes_fn=lambda wan: _get_unit_attributes(wan.units[index]),
        available_fn=lambda wan: (
            index in wan.units and wan.units[index].connected is not None
        ),
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_registry_enabled_default=False,
        **_WAN,
    )


def _get_address_sensor(
    index: int, key: str, label: str, *, extra: bool
) -> ARSensorDescription:
    """Get the description of the sensor of a WAN unit address."""

    def _get_address(wan: ARWan) -> ARWanAddress:
        """Get the address of the unit."""

        unit = wan.units[index]
        return unit.extra if extra else unit.main

    suffix = "_extra" if extra else ""

    return ARSensorDescription(
        key=f"wan_ip{key}{suffix}",
        translation_key=f"wan_ip{key}{suffix}",
        unique_id_name=f"WAN IP{label}{' (Extra)' if extra else ''}",
        value_fn=lambda wan: to_str(_get_address(wan).ip),
        attributes_fn=lambda wan: _get_address_attributes(_get_address(wan)),
        available_fn=lambda wan: index in wan.units,
        entity_registry_enabled_default=False,
        **_WAN,
    )


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="dual_wan",
        translation_key="dual_wan",
        unique_id_name="Dual WAN",
        value_fn=lambda wan: wan.dualwan.state,
        attributes_fn=lambda wan: {
            "mode": to_option(wan.dualwan.mode, ARDualWanMode),
            "priority": wan.dualwan.priority,
        },
        available_fn=_has_dual_wan,
        exists_fn=_has_dual_wan,
        entity_registry_enabled_default=False,
        **_WAN,
    ),
    ARBinarySensorDescription(
        key="internet",
        translation_key="internet",
        unique_id_name="Internet",
        value_fn=lambda wan: wan.internet is True,
        attributes_fn=_get_internet_attributes,
        available_fn=lambda wan: wan.internet is not None,
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        **_WAN,
    ),
    *(_get_unit_sensor(*unit) for unit in _UNITS),
    ARBinarySensorDescription(
        key="wan_aggregation",
        translation_key="wan_aggregation",
        unique_id_name="WAN Aggregation",
        value_fn=lambda wan: wan.aggregation.state,
        attributes_fn=lambda wan: {"ports": wan.aggregation.ports},
        available_fn=_has_aggregation,
        exists_fn=_has_aggregation,
        entity_registry_enabled_default=False,
        **_WAN,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = tuple(
    _get_address_sensor(*unit, extra=extra)
    for extra in (False, True)
    for unit in _UNITS
)


def _get_unit_switch(index: int, key: str, label: str) -> ARSwitchDescription:
    """Get the description of the switch of a WAN unit."""

    return ARSwitchDescription(
        key=f"wan_enable{key}",
        translation_key=f"wan_enable{key}",
        unique_id_name=f"WAN enable{label}",
        value_fn=lambda wan: wan.units[index].enable,
        action_fn=lambda state, _: ARWanAction(
            unit=index,
            command=ARWanCommand.ENABLE if state else ARWanCommand.DISABLE,
        ),
        available_fn=lambda wan: index in wan.units,
        # Turning a WAN off cuts the internet, also for remote access to HA
        entity_registry_enabled_default=False,
        **_WAN_CONFIG,
    )


SWITCHES: tuple[ARSwitchDescription, ...] = tuple(
    _get_unit_switch(*unit) for unit in _UNITS
)


def _get_unit_button(index: int, key: str, label: str) -> ARButtonDescription:
    """Get the description of the reconnect button of a WAN unit."""

    return ARButtonDescription(
        key=f"wan_reconnect{key}",
        translation_key=f"wan_reconnect{key}",
        unique_id_name=f"WAN reconnect{label}",
        action_fn=lambda _: ARWanAction(
            unit=index, command=ARWanCommand.RESTART
        ),
        available_fn=lambda wan: index in wan.units,
        # Reconnecting drops the internet for a while
        entity_registry_enabled_default=False,
        **_WAN_CONFIG,
    )


def _has_real_ip(bridge: ARBridge) -> bool:
    """Check whether the router can check its public IP."""

    return bridge.is_router and real_ip_supported(bridge.identity)


BUTTONS: tuple[ARButtonDescription, ...] = (
    *(_get_unit_button(*unit) for unit in _UNITS),
    ARButtonDescription(
        key="check_public_ip",
        translation_key="check_public_ip",
        unique_id_name="Check public IP",
        action_fn=lambda _: ARWanRealIpAction(),
        entity_registry_enabled_default=False,
        **{**_WAN_CONFIG, "supported_fn": _has_real_ip},
    ),
)
