"""AsusRouter firmware module."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from asusrouter.modules.firmware import (
    ARFirmwareCommand,
    ARFirmwareSourceUniversal,
    ARFirmwareState,
)
from asusrouter.modules.firmware.support import (
    firmware_install_all_supported,
    firmware_install_supported,
)
from homeassistant.components.button import ButtonDeviceClass
from homeassistant.components.update import UpdateDeviceClass
from homeassistant.const import EntityCategory

from ..entity import ARButtonDescription, ARUpdateDescription
from ..helpers import to_version

FIRMWARE_INTERVAL = timedelta(minutes=5)


def _get_firmware(data: Any) -> ARFirmwareState | None:
    """Get the firmware state, None when nothing was read."""

    return data if isinstance(data, ARFirmwareState) else None


BUTTONS: tuple[ARButtonDescription, ...] = (
    ARButtonDescription(
        key="update_all",
        translation_key="update_all",
        source=ARFirmwareSourceUniversal,
        update_interval=FIRMWARE_INTERVAL,
        unique_id_name="Update router and nodes",
        # The device reports its firmware, not keyed by its MAC
        data_fn=_get_firmware,
        # A node reports the group too, only the router updates it
        supported_fn=lambda bridge: (
            bridge.serves_mesh
            and firmware_install_all_supported(bridge.identity)
        ),
        install_command=ARFirmwareCommand.INSTALL_ALL,
        device_class=ButtonDeviceClass.UPDATE,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)

UPDATES: tuple[ARUpdateDescription, ...] = (
    ARUpdateDescription(
        key="firmware",
        translation_key="firmware",
        source=ARFirmwareSourceUniversal,
        update_interval=FIRMWARE_INTERVAL,
        unique_id_name="Firmware update",
        # The device reports its firmware, not keyed by its MAC
        data_fn=_get_firmware,
        value_fn=lambda firmware: to_version(firmware.current),
        latest_fn=lambda firmware: to_version(firmware.latest),
        release_notes_fn=lambda firmware: firmware.web.release_note_lines,
        # The nodes are updated by their own button only
        install_command=ARFirmwareCommand.INSTALL,
        installable_fn=lambda bridge: firmware_install_supported(
            bridge.identity
        ),
        device_class=UpdateDeviceClass.FIRMWARE,
    ),
    ARUpdateDescription(
        key="firmware_beta",
        translation_key="firmware_beta",
        source=ARFirmwareSourceUniversal,
        update_interval=FIRMWARE_INTERVAL,
        unique_id_name="Firmware update (Beta)",
        # The device reports its firmware, not keyed by its MAC
        data_fn=_get_firmware,
        value_fn=lambda firmware: to_version(firmware.current),
        latest_fn=lambda firmware: to_version(firmware.latest_beta),
        device_class=UpdateDeviceClass.FIRMWARE,
        entity_registry_enabled_default=False,
    ),
)
