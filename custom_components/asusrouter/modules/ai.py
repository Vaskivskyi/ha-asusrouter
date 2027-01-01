"""AsusRouter AI board module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.ai import (
    ARAIBoardApp,
    ARAIBoardAppType,
    ARAIBoardInstallAction,
    ARAIBoardRebootAction,
    ARAIBoardSourceUniversal,
    ARAIBoardState,
    ai_board_supported,
)
from asusrouter.modules.ports import (
    ARPortProperty,
    ARPortsData,
    ARPortsSourceUniversal,
    ARPortType,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.button import ButtonDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.components.update import UpdateDeviceClass
from homeassistant.const import EntityCategory, UnitOfDataRate
from homeassistant.helpers.device_registry import DeviceInfo

from ..const import DOMAIN
from ..entity import (
    ARBinarySensorDescription,
    ARButtonDescription,
    ARSensorDescription,
    ARUpdateDescription,
)
from ..helpers import to_mac
from .ports import get_port_attributes, get_port_rate

if TYPE_CHECKING:
    from ..bridge import ARBridge

# Names of the apps the device itself can install, others keep their own
_APP_NAMES: dict[ARAIBoardAppType, str] = {
    ARAIBoardAppType.ADGUARD: "AdGuard Home",
    ARAIBoardAppType.ASSISTANT: "Router assistant",
    ARAIBoardAppType.ASSISTANT_CN: "Router assistant (CN)",
    ARAIBoardAppType.DPANEL: "DPanel",
    ARAIBoardAppType.FRIGATE: "Frigate",
    ARAIBoardAppType.HOME_ASSISTANT: "Home Assistant",
    ARAIBoardAppType.PORTAINER: "Portainer",
}


def _get_app(data: ARAIBoardState, name: str) -> ARAIBoardApp | None:
    """Get an app by its name."""

    return next((app for app in data.apps if app.name == name), None)


def _get_app_attributes(app: ARAIBoardApp) -> dict[str, Any]:
    """Get the container of an app."""

    # Its status has the uptime, so it would change with every read
    return {"container": app.name, "image": app.image, "tag": app.tag}


def _get_app_name(name: str) -> str:
    """Get the name to show for an app."""

    return _APP_NAMES.get(ARAIBoardAppType.from_value(name), name)


def _get_board(data: Any) -> ARAIBoardState | None:
    """Get the state of the board, None when nothing was read."""

    return data if isinstance(data, ARAIBoardState) else None


def _get_device_info(
    mac: MacAddress, via_device_id: str | None, _: Any, data: Any
) -> DeviceInfo:
    """Get the device of the board, a computer inside the router."""

    versions: dict[str, Any] = {}
    # An app does not know them, None would remove them from the device
    if (board := _get_board(data)) is not None:
        versions = {
            "hw_version": board.hardware,
            "sw_version": board.firmware,
        }
    return DeviceInfo(
        identifiers={(DOMAIN, f"{to_mac(mac)}_ai_board")},
        translation_key="ai_board",
        via_device_id=via_device_id,
        **versions,
    )


def _get_port(data: ARPortsData) -> dict[ARPortProperty, Any] | None:
    """Get the port the board is connected to."""

    return next(
        (
            port
            for port in data.ports
            if port.get(ARPortProperty.ROLE) is ARPortType.AI
        ),
        None,
    )


def _is_supported(bridge: ARBridge) -> bool:
    """Check whether the device has the board."""

    return ai_board_supported(bridge.identity)


BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    ARBinarySensorDescription(
        key="ai_app",
        translation_key="ai_app",
        source=ARAIBoardSourceUniversal,
        data_fn=_get_board,
        keys_fn=lambda data: [app.name for app in data.apps],
        item_fn=_get_app,
        # Names can differ only in the case or in a separator, hex keeps both
        unique_id_fn=lambda name: f"AI app {name.encode().hex()}",
        placeholders_fn=lambda name: {"app": _get_app_name(name)},
        value_fn=lambda app: app.running,
        attributes_fn=_get_app_attributes,
        device_info_fn=lambda mac, via, _, app: _get_device_info(
            mac, via, None, None
        ),
        supported_fn=_is_supported,
        # A stopped app is still reported
        remove_missing=True,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    ARBinarySensorDescription(
        key="ai_board_connected",
        translation_key="connected",
        source=ARAIBoardSourceUniversal,
        unique_id_name="AI board connected",
        data_fn=_get_board,
        value_fn=lambda data: data.online,
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

BUTTONS: tuple[ARButtonDescription, ...] = (
    ARButtonDescription(
        key="ai_board_reboot",
        translation_key="reboot",
        source=ARAIBoardSourceUniversal,
        unique_id_name="AI board reboot",
        data_fn=_get_board,
        action_fn=lambda _: ARAIBoardRebootAction(),
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        # Stops every app on the board for some minutes
        entity_registry_enabled_default=False,
    ),
)

SENSORS: tuple[ARSensorDescription, ...] = (
    ARSensorDescription(
        key="ai_board_port",
        translation_key="ai_board_port",
        source=ARPortsSourceUniversal,
        # A node can have the board as well
        node_source=lambda _: ARPortsSourceUniversal,
        # The port was an entity of the router before
        unique_id_name="Port AI",
        # A port that is down reports 0
        value_fn=lambda data: get_port_rate(
            _get_port(data), ARPortProperty.LINK_RATE
        ),
        attributes_fn=lambda data: get_port_attributes(_get_port(data) or {}),
        exists_fn=lambda data: _get_port(data) is not None,
        device_info_fn=_get_device_info,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

UPDATES: tuple[ARUpdateDescription, ...] = (
    ARUpdateDescription(
        key="ai_board_firmware",
        translation_key="firmware",
        source=ARAIBoardSourceUniversal,
        unique_id_name="AI board firmware",
        data_fn=_get_board,
        value_fn=lambda data: data.firmware,
        latest_fn=lambda data: data.firmware_available or data.firmware,
        install_action_fn=lambda _: ARAIBoardInstallAction(),
        install_progress_fn=lambda data: data.install_progress,
        install_failed_fn=lambda data: data.install_failed,
        installable_fn=_is_supported,
        # The board has to take the firmware from the router
        installable_data_fn=lambda data, _: bool(
            data.online and not data.installing
        ),
        device_info_fn=_get_device_info,
        supported_fn=_is_supported,
        device_class=UpdateDeviceClass.FIRMWARE,
    ),
)
