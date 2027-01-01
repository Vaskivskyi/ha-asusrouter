"""Tests for the AI board entities."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import Mock

from asusrouter.modules.ai import (
    ARAIBoardApp,
    ARAIBoardInstallAction,
    ARAIBoardRebootAction,
    ARAIBoardState,
)
from asusrouter.modules.ports import (
    ARPortProperty,
    ARPortsData,
    ARPortSpeed,
    ARPortType,
)
from asusrouter.modules.support import ARSupportType
import pytest

from custom_components.asusrouter.helpers import to_unique_id
from custom_components.asusrouter.modules.ai import (
    BINARY_SENSORS,
    BUTTONS,
    SENSORS,
    UPDATES,
)
from tests.helpers import MAC

DESCRIPTIONS: dict[str, Any] = {
    description.key: description
    for description in (*BINARY_SENSORS, *BUTTONS, *SENSORS, *UPDATES)
}

STATE = ARAIBoardState(
    online=True,
    hardware="R01",
    firmware="1.0_137",
    firmware_available="1.0_171",
    apps=(
        ARAIBoardApp(name="formal-portainer-asus", running=True),
        ARAIBoardApp(name="own"),
    ),
)


def _get_ports(role: ARPortType) -> ARPortsData:
    """Get the ports of a device with a single one."""

    return ARPortsData(
        info={},
        ports=[
            {
                ARPortProperty.NATIVE_NAME: "AI",
                ARPortProperty.ROLE: role,
                ARPortProperty.LINK_RATE: ARPortSpeed.MBPS_1000,
                ARPortProperty.MAX_RATE: ARPortSpeed.MBPS_1000,
            }
        ],
    )


def test_apps() -> None:
    """Test that every app gets its sensor and a readable name."""

    description = DESCRIPTIONS["ai_app"]

    assert description.keys_fn(STATE) == ["formal-portainer-asus", "own"]
    assert [
        description.value_fn(description.item_fn(STATE, name))
        for name in description.keys_fn(STATE)
    ] == [True, False]
    assert description.item_fn(STATE, "gone") is None
    assert description.placeholders_fn("formal-portainer-asus") == {
        "app": "Portainer"
    }
    assert description.placeholders_fn("own") == {"app": "own"}


def test_app_attributes() -> None:
    """Test that an app shows the container it runs in."""

    app = ARAIBoardApp(name="slm-asus", image="asusnw/slm", tag="latest")

    assert DESCRIPTIONS["ai_app"].attributes_fn(app) == {
        "container": "slm-asus",
        "image": "asusnw/slm",
        "tag": "latest",
    }


def test_app_unique_id() -> None:
    """Test that similar names of containers do not share an unique_id."""

    names = ("my-App-asus", "my-app-asus", "my_app-asus", "my.app-asus")
    unique_id_fn = DESCRIPTIONS["ai_app"].unique_id_fn

    assert len({to_unique_id(unique_id_fn(name)) for name in names}) == len(
        names
    )


def test_deleted_app() -> None:
    """Test that only the entity of a deleted app is removed."""

    description = DESCRIPTIONS["ai_app"]
    stopped = replace(STATE, apps=(ARAIBoardApp(name="own"),))

    assert description.remove_missing
    assert description.keys_fn(stopped) == ["own"]


def test_board() -> None:
    """Test the entities of the board itself."""

    assert DESCRIPTIONS["ai_board_connected"].value_fn(STATE)
    assert isinstance(
        DESCRIPTIONS["ai_board_reboot"].action_fn(STATE), ARAIBoardRebootAction
    )


def test_firmware() -> None:
    """Test that the update shows the installed version without a new one."""

    description = DESCRIPTIONS["ai_board_firmware"]

    assert description.value_fn(STATE) == "1.0_137"
    assert description.latest_fn(STATE) == "1.0_171"
    latest = description.latest_fn(replace(STATE, firmware_available=None))
    assert latest == "1.0_137"


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (ARAIBoardState(online=True), True),
        (ARAIBoardState(online=True, installing=True), False),
        (ARAIBoardState(online=False), False),
        (ARAIBoardState(), False),
    ],
)
def test_firmware_install(state: ARAIBoardState, expected: bool) -> None:
    """Test that only a board which answers gets the firmware."""

    description = DESCRIPTIONS["ai_board_firmware"]

    assert description.installable_data_fn(state, MAC) is expected
    assert isinstance(
        description.install_action_fn(MAC), ARAIBoardInstallAction
    )
    assert not description.install_failed_fn(state)
    assert description.install_progress_fn(state) is None


def test_port() -> None:
    """Test the link rate of the port of the board."""

    description = DESCRIPTIONS["ai_board_port"]
    data = _get_ports(ARPortType.AI)
    other = _get_ports(ARPortType.LAN)

    assert description.exists_fn(data)
    assert description.value_fn(data) == ARPortSpeed.MBPS_1000.value
    assert description.attributes_fn(data)["role"] == "ai"
    assert description.node_source(MAC) is description.source
    # The port can disappear later
    assert not description.exists_fn(other)
    assert description.value_fn(other) is None
    assert description.attributes_fn(other)["max_rate"] is None


@pytest.mark.parametrize("description", DESCRIPTIONS.values())
def test_device(description: Any) -> None:
    """Test that every entity belongs to the device of the board."""

    data = STATE if description.key != "ai_app" else STATE.apps[0]
    info = description.device_info_fn(MAC, "router", None, data)

    assert info["via_device_id"] == "router"
    assert info["translation_key"] == "ai_board"
    assert info.get("sw_version") == (
        None if description.key == "ai_app" else "1.0_137"
    )
    if description.data_fn is not None:
        assert description.data_fn(STATE) is STATE
        assert description.data_fn({}) is None


@pytest.mark.parametrize("supported", [True, False])
def test_support(supported: bool) -> None:
    """Test that only a device with the board is asked for it."""

    bridge = Mock()
    bridge.identity.support = {ARSupportType.AI: supported}

    for description in DESCRIPTIONS.values():
        if description.key != "ai_board_port":
            assert description.supported_fn(bridge) is supported
