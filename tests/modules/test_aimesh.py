"""Tests for the AiMesh module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock, patch

from asusrouter.modules.aimesh import (
    ARAiMeshAction,
    ARAiMeshBackhaul,
    ARAiMeshCommand,
    ARAiMeshFeature,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshRadio,
    ARAiMeshRadioAction,
    ARAiMeshRole,
    ARAiMeshSourceUniversal,
    ARAiMeshTopology,
)
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.firmware.action import (
    ARFirmwareNodeInstallAction,
    ARFirmwareNoteAction,
)
from asusrouter.modules.ports import ARPortSpeed
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress, MacAddress
import pytest

from custom_components.asusrouter.helpers import (
    get_connected,
    get_disconnected,
    get_new,
    get_whole,
)
from custom_components.asusrouter.modules.aimesh import (
    BINARY_SENSORS,
    BUTTONS,
    EVENTS,
    SENSORS,
    SWITCHES,
    UPDATES,
    _get_aimesh_attributes,
    _get_backhaul,
    _get_backhaul_attributes,
    _get_event_attributes,
    _get_link_rate,
    _get_link_rate_attributes,
    _get_rssi,
    _has_link_rate,
    _has_rssi,
    _is_online,
    _on_nodes,
)

ROUTER_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
RSSI = -58

BACKHAUL = ARAiMeshBackhaul(
    medium=ARAiMeshMedium.WIRELESS,
    mac_parent=ROUTER_MAC,
    band=ARWiFiBand.BAND_5G1,
    rssi=RSSI,
)
NODE = ARAiMeshNode(
    mac=NODE_MAC,
    ip=IpAddress.from_value("192.168.1.2"),
    online=True,
    backhaul=BACKHAUL,
)
# The router has no backhaul, as an offline node
ROUTER = ARAiMeshNode(mac=ROUTER_MAC)
WIRED = ARAiMeshNode(
    mac=NODE_MAC,
    online=True,
    backhaul=ARAiMeshBackhaul(
        medium=ARAiMeshMedium.WIRED,
        mac_parent=ROUTER_MAC,
        port=2,
        link_rate=ARPortSpeed.MBPS_2500,
    ),
)

DESCRIPTIONS: dict[str, Any] = {
    description.key: description for description in (*BINARY_SENSORS, *SENSORS)
}


def _get_backhaul_node(
    medium: ARAiMeshMedium, band: ARWiFiBand | None = None
) -> ARAiMeshNode:
    """Create an online node with the given backhaul."""

    return ARAiMeshNode(
        mac=NODE_MAC,
        online=True,
        backhaul=ARAiMeshBackhaul(medium=medium, band=band),
    )


@pytest.mark.parametrize("serves_mesh", [True, False])
@pytest.mark.parametrize(
    "description",
    [*BINARY_SENSORS, *BUTTONS, *EVENTS, *SENSORS, *SWITCHES, *UPDATES],
    ids=lambda description: description.key,
)
def test_supported(description: Any, serves_mesh: bool) -> None:
    """Test that the AiMesh entities follow the bridge."""

    bridge = Mock(serves_mesh=serves_mesh)

    assert description.supported_fn(bridge) is serves_mesh


def test_get_aimesh_attributes() -> None:
    """Test that every device of the AiMesh is counted, offline included."""

    topology = ARAiMeshTopology(nodes={ROUTER_MAC: ROUTER, NODE_MAC: NODE})

    assert _get_aimesh_attributes(topology) == {"total": 2}


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (NODE, "wireless_5g1"),
        (
            _get_backhaul_node(ARAiMeshMedium.WIRELESS, ARWiFiBand.BAND_5G2),
            "wireless_5g2",
        ),
        (WIRED, "wired"),
        (_get_backhaul_node(ARAiMeshMedium.MLO), "mlo"),
        (ROUTER, None),
        # Not a known option
        (_get_backhaul_node(ARAiMeshMedium.UNKNOWN), None),
        (_get_backhaul_node(ARAiMeshMedium.WIRELESS), None),
        (
            _get_backhaul_node(ARAiMeshMedium.WIRELESS, ARWiFiBand.UNKNOWN),
            None,
        ),
    ],
)
def test_get_backhaul(node: ARAiMeshNode, expected: str | None) -> None:
    """Test that a wireless backhaul is reported with its band."""

    assert _get_backhaul(node) == expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (NODE, {"parent": "aa:bb:cc:dd:ee:01"}),
        (WIRED, {"parent": "aa:bb:cc:dd:ee:01"}),
        (ROUTER, {"parent": None}),
        (
            ARAiMeshNode(
                mac=NODE_MAC,
                backhaul=ARAiMeshBackhaul(medium=ARAiMeshMedium.WIRED),
            ),
            {"parent": None},
        ),
    ],
)
def test_get_backhaul_attributes(
    node: ARAiMeshNode, expected: dict[str, Any]
) -> None:
    """Test that the parent of the backhaul is reported."""

    assert _get_backhaul_attributes(node) == expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [(NODE, "192.168.1.2"), (ROUTER, None)],
)
def test_get_ip(node: ARAiMeshNode, expected: str | None) -> None:
    """Test that the IP address is read as text."""

    assert DESCRIPTIONS["ip_address"].value_fn(node) == expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (WIRED, 2500),
        # Unknown on a wireless backhaul
        (NODE, None),
        (ROUTER, None),
        (
            ARAiMeshNode(
                mac=NODE_MAC,
                backhaul=ARAiMeshBackhaul(
                    medium=ARAiMeshMedium.WIRED, link_rate=ARPortSpeed.DOWN
                ),
            ),
            0,
        ),
    ],
)
def test_get_link_rate(node: ARAiMeshNode, expected: int | None) -> None:
    """Test that the backhaul link rate is read in Mbit/s."""

    assert _get_link_rate(node) == expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [(WIRED, {"port": 2}), (NODE, {"port": None}), (ROUTER, {"port": None})],
)
def test_get_link_rate_attributes(
    node: ARAiMeshNode, expected: dict[str, Any]
) -> None:
    """Test that the wired backhaul port is reported."""

    assert _get_link_rate_attributes(node) == expected


@pytest.mark.parametrize(("node", "expected"), [(NODE, RSSI), (ROUTER, None)])
def test_get_rssi(node: ARAiMeshNode, expected: int | None) -> None:
    """Test that the backhaul signal strength is read."""

    assert _get_rssi(node) == expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (WIRED, True),
        (NODE, False),
        # Offline
        (ROUTER, False),
        (ARAiMeshNode(mac=NODE_MAC, backhaul=WIRED.backhaul), False),
        # Online, without a backhaul
        (ARAiMeshNode(mac=NODE_MAC, online=True), False),
    ],
)
def test_has_link_rate(node: ARAiMeshNode, expected: bool) -> None:
    """Test that only an online backhaul with a known link rate has one."""

    assert _has_link_rate(node) is expected


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (NODE, True),
        (WIRED, False),
        # Offline
        (ROUTER, False),
        (ARAiMeshNode(mac=NODE_MAC, backhaul=BACKHAUL), False),
        # Online, without a backhaul
        (ARAiMeshNode(mac=NODE_MAC, online=True), False),
    ],
)
def test_has_rssi(node: ARAiMeshNode, expected: bool) -> None:
    """Test that only an online wireless backhaul has a signal."""

    assert _has_rssi(node) is expected


@pytest.mark.parametrize(("node", "expected"), [(NODE, True), (ROUTER, False)])
def test_is_online(node: ARAiMeshNode, expected: bool) -> None:
    """Test that the node is online as reported."""

    assert _is_online(node) is expected


def test_aimesh_sensor() -> None:
    """Test that the AiMesh sensor keeps its unique_id and counts the mesh."""

    description = DESCRIPTIONS["aimesh"]

    assert description.unique_id_name == "AiMesh"
    assert description.data_fn is get_whole
    assert description.attributes_fn is _get_aimesh_attributes
    topology = ARAiMeshTopology(
        nodes={node.mac: node for node in (ROUTER, NODE)}
    )
    assert description.value_fn(topology) == topology.online == 1
    # Only the router counts its mesh
    assert description.on_device is True
    assert description.node_source is None


def test_backhaul_link_rate_precision() -> None:
    """Test that the link rate is shown in whole Mbit/s."""

    assert DESCRIPTIONS["backhaul_link_rate"].suggested_display_precision == 0


def test_backhaul_options() -> None:
    """Test that every known medium and wireless band is an option."""

    assert DESCRIPTIONS["backhaul"].options == [
        "mlo",
        "moca",
        "plc",
        "wired",
        "wireless_2g1",
        "wireless_2g2",
        "wireless_5g1",
        "wireless_5g2",
        "wireless_6g1",
        "wireless_6g2",
    ]


@pytest.mark.parametrize(
    ("key", "value", "on_device", "available_fn"),
    [
        # The router is online whenever its topology is read
        ("connected", True, False, None),
        ("backhaul", "wireless_5g1", False, _is_online),
        ("backhaul_rssi", RSSI, False, _has_rssi),
        ("backhaul_link_rate", None, False, _has_link_rate),
        # Kept for an offline node, as set in the AiMesh
        ("ip_address", "192.168.1.2", True, None),
    ],
)
def test_node_entities(
    key: str, value: Any, on_device: bool, available_fn: Any
) -> None:
    """Test that each node entity reads its node from the topology."""

    description = DESCRIPTIONS[key]

    assert description.value_fn(NODE) == value
    assert description.on_device is on_device
    assert description.available_fn is available_fn
    assert description.source is ARAiMeshSourceUniversal
    assert description.node_source is not None
    assert description.node_source(NODE_MAC) is ARAiMeshSourceUniversal
    # The router reports the nodes other entries serve as well
    assert description.covers_mesh is True


CURRENT = ARFirmware.from_string("3.0.0.4.388.24000_0")
AVAILABLE = ARFirmware.from_string("3.0.0.4.388.25000_0")


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (
            ARAiMeshNode(
                mac=NODE_MAC,
                firmware=CURRENT,
                firmware_available=AVAILABLE,
                firmware_update=True,
            ),
            "3.0.0.4.388.25000_0",
        ),
        # Without an update the installed firmware is the latest
        (
            ARAiMeshNode(
                mac=NODE_MAC, firmware=CURRENT, firmware_available=AVAILABLE
            ),
            "3.0.0.4.388.24000_0",
        ),
        (ARAiMeshNode(mac=NODE_MAC), None),
    ],
)
def test_latest(node: ARAiMeshNode, expected: str | None) -> None:
    """Test that the latest firmware is the available one on an update."""

    (description,) = UPDATES

    assert description.latest_fn(node) == expected


@pytest.mark.parametrize("supported", [True, False])
def test_firmware_install(supported: bool) -> None:
    """Test that the router installs only the update of the node itself."""

    (description,) = UPDATES
    bridge = Mock()
    topology = Mock()

    assert description.install_action_fn is not None
    assert description.install_action_fn(
        NODE_MAC
    ) == ARFirmwareNodeInstallAction(node=NODE_MAC)

    with patch(
        "custom_components.asusrouter.modules.aimesh"
        ".firmware_install_all_supported",
        return_value=supported,
    ) as install_all:
        assert description.installable_fn is not None
        assert description.installable_fn(bridge) is supported
    install_all.assert_called_once_with(bridge.identity)

    assert description.installable_data_fn is not None
    assert (
        description.installable_data_fn(topology, NODE_MAC)
        is topology.is_only_update.return_value
    )
    topology.is_only_update.assert_called_once_with(NODE_MAC)


def test_firmware_release_notes() -> None:
    """Test that the release notes are requested for the node itself."""

    (description,) = UPDATES

    assert description.release_notes_action_fn is not None
    assert description.release_notes_action_fn(
        NODE_MAC
    ) == ARFirmwareNoteAction(node=NODE_MAC)


def test_firmware_update() -> None:
    """Test that a node gets the firmware update its own entry would."""

    (description,) = UPDATES

    assert description.unique_id_name == "Firmware update"
    assert description.value_fn(
        ARAiMeshNode(mac=NODE_MAC, firmware=CURRENT)
    ) == ("3.0.0.4.388.24000_0")
    # The router reads its own firmware, a node with its own entry too
    assert description.on_device is False
    assert description.covers_mesh is False
    assert description.node_source is not None
    assert description.node_source(NODE_MAC) is ARAiMeshSourceUniversal


@pytest.mark.parametrize(
    ("description", "key", "event_type"),
    [
        (EVENTS[0], "New AiMesh node", "new"),
        (EVENTS[1], "AiMesh node connected", "connected"),
        (EVENTS[2], "AiMesh node disconnected", "disconnected"),
    ],
)
def test_event(description: Any, key: str, event_type: str) -> None:
    """Test that every node event follows the topology, enabled."""

    assert description.unique_id_name == key
    assert description.source is ARAiMeshSourceUniversal
    assert description.event_types == [event_type]
    assert description.entity_registry_enabled_default is True
    assert description.data_fn is get_whole
    # Only on the device reading the topology, never per node
    assert description.on_device is True
    assert description.node_source is None


@pytest.mark.parametrize(
    ("description", "changes_fn"),
    [
        (EVENTS[0], get_new),
        (EVENTS[1], get_connected),
        (EVENTS[2], get_disconnected),
    ],
)
def test_event_changes(description: Any, changes_fn: Any) -> None:
    """Test that every node event compares the nodes of the topologies."""

    offline = ARAiMeshNode(mac=NODE_MAC, online=False)
    previous = ARAiMeshTopology(nodes={ROUTER_MAC: ROUTER, NODE_MAC: NODE})
    current = ARAiMeshTopology(nodes={ROUTER_MAC: ROUTER, NODE_MAC: offline})

    assert description.changes_fn(previous, current) == changes_fn(
        previous.nodes, current.nodes
    )
    assert description.changes_fn(current, previous) == changes_fn(
        current.nodes, previous.nodes
    )


def test_on_nodes() -> None:
    """Test that the nodes of both topologies are compared."""

    changes_fn = Mock(return_value=[NODE])
    previous = ARAiMeshTopology(nodes={ROUTER_MAC: ROUTER})
    current = ARAiMeshTopology(nodes={ROUTER_MAC: ROUTER, NODE_MAC: NODE})

    assert _on_nodes(changes_fn)(previous, current) == [NODE]
    changes_fn.assert_called_once_with(previous.nodes, current.nodes)


def test_get_event_attributes() -> None:
    """Test that a node event reports the node, its friendliest model."""

    node = ARAiMeshNode(
        mac=NODE_MAC,
        alias="Living room",
        model="RT-AX88U",
        model_display="RT-AX88U Pro",
        ip=IpAddress.from_value("192.0.2.2"),
    )

    assert _get_event_attributes(node) == {
        "mac": "aa:bb:cc:dd:ee:02",
        "ip_address": "192.0.2.2",
        "name": "Living room",
        "model": "RT-AX88U Pro",
    }


def test_get_event_attributes_unset() -> None:
    """Test that an alias never set by the user is no name."""

    node = ARAiMeshNode(mac=NODE_MAC, alias=NODE_MAC, model="RT-AX88U")

    assert _get_event_attributes(node) == {
        "mac": "aa:bb:cc:dd:ee:02",
        "ip_address": None,
        "name": None,
        "model": "RT-AX88U",
    }


BUTTON_DESCRIPTIONS: dict[str, Any] = {
    description.key: description for description in BUTTONS
}
FEATURES = frozenset(
    {ARAiMeshFeature.MANUAL_REBOOT, ARAiMeshFeature.MANUAL_RECONN}
)
CAPABLE = ARAiMeshNode(
    mac=NODE_MAC, role=ARAiMeshRole.NODE, online=True, features=FEATURES
)


@pytest.mark.parametrize(
    ("key", "command", "feature", "enabled"),
    [
        (
            "node_reboot",
            ARAiMeshCommand.REBOOT,
            ARAiMeshFeature.MANUAL_REBOOT,
            False,
        ),
        (
            "node_reconnect",
            ARAiMeshCommand.RECONNECT,
            ARAiMeshFeature.MANUAL_RECONN,
            True,
        ),
    ],
)
def test_node_button(
    key: str,
    command: ARAiMeshCommand,
    feature: ARAiMeshFeature,
    enabled: bool,
) -> None:
    """Test that a node button runs its command on its own node only."""

    description = BUTTON_DESCRIPTIONS[key]

    assert description.action_fn(CAPABLE) == ARAiMeshAction(
        command=command, nodes=(NODE_MAC,)
    )
    # Never on the router, which reboots with its own button
    assert description.on_device is False
    assert description.available_fn is _is_online
    assert description.entity_registry_enabled_default is enabled
    assert description.node_source(NODE_MAC) is ARAiMeshSourceUniversal
    assert description.exists_fn(CAPABLE) is True
    # Only a node reporting the feature gets the button
    other = FEATURES - {feature}
    assert (
        description.exists_fn(
            ARAiMeshNode(mac=NODE_MAC, role=ARAiMeshRole.NODE, features=other)
        )
        is False
    )
    assert (
        description.exists_fn(
            ARAiMeshNode(
                mac=ROUTER_MAC, role=ARAiMeshRole.ROUTER, features=FEATURES
            )
        )
        is False
    )


@pytest.mark.parametrize(
    ("key", "command", "feature", "enabled"),
    [
        (
            "reboot_nodes",
            ARAiMeshCommand.REBOOT,
            ARAiMeshFeature.MANUAL_REBOOT,
            False,
        ),
        (
            "reconnect_nodes",
            ARAiMeshCommand.RECONNECT,
            ARAiMeshFeature.MANUAL_RECONN,
            True,
        ),
    ],
)
def test_mesh_button(
    key: str,
    command: ARAiMeshCommand,
    feature: ARAiMeshFeature,
    enabled: bool,
) -> None:
    """Test that a router button runs its command on every able node."""

    description = BUTTON_DESCRIPTIONS[key]
    router = ARAiMeshNode(
        mac=ROUTER_MAC, role=ARAiMeshRole.ROUTER, features=FEATURES
    )
    other = ARAiMeshNode(
        mac=NODE_MAC, role=ARAiMeshRole.NODE, features=FEATURES - {feature}
    )

    assert description.action_fn(None) == ARAiMeshAction(command=command)
    assert description.on_device is True
    assert description.node_source is None
    # Existence is checked on the whole topology, not on the router node
    assert description.data_fn is get_whole
    assert description.entity_registry_enabled_default is enabled
    assert (
        description.exists_fn(
            ARAiMeshTopology(nodes={ROUTER_MAC: router, NODE_MAC: CAPABLE})
        )
        is True
    )
    # The router alone never makes the button
    assert (
        description.exists_fn(
            ARAiMeshTopology(nodes={ROUTER_MAC: router, NODE_MAC: other})
        )
        is False
    )


RADIO_FEATURE = frozenset({ARAiMeshFeature.WIFI_RADIO_0})


def _get_radio_node(state: bool | None = True, **changes: Any) -> ARAiMeshNode:
    """Create a node which can switch its 2.4 GHz radio."""

    band = ARWiFiBand.BAND_2G1
    fields: dict[str, Any] = {
        "role": ARAiMeshRole.NODE,
        "online": True,
        "features": RADIO_FEATURE,
        "radios": {band: ARAiMeshRadio(band=band, unit=0, state=state)},
    }
    return ARAiMeshNode(mac=NODE_MAC, **fields | changes)


@pytest.mark.parametrize("state", [True, False])
def test_radio_switch(state: bool) -> None:
    """Test that a switch controls the radio of its own node."""

    switch = next(item for item in SWITCHES if item.key == "node_wifi_2g1")
    node = _get_radio_node(state)

    assert switch.value_fn(node) is state
    assert switch.action_fn(state, node) == ARAiMeshRadioAction(
        node=NODE_MAC, band=ARWiFiBand.BAND_2G1, state=state
    )
    assert switch.on_device is False
    assert switch.node_source is not None
    assert switch.node_source(NODE_MAC) is ARAiMeshSourceUniversal
    # A node with its own entry switches its radios there
    assert switch.covers_mesh is False
    assert switch.unique_id_name == "Wireless 2.4 GHz"


@pytest.mark.parametrize(
    ("node", "exists", "available"),
    [
        (_get_radio_node(), True, True),
        # An offline node reports no radios, the switch waits for them
        (_get_radio_node(online=False, radios={}), True, False),
        (_get_radio_node(online=False), True, False),
        (_get_radio_node(None), True, False),
        (_get_radio_node(features=frozenset()), False, False),
        (_get_radio_node(role=ARAiMeshRole.ROUTER), False, False),
    ],
    ids=["online", "no_radios", "offline", "no_state", "old", "router"],
)
def test_radio_switch_available(
    node: ARAiMeshNode, exists: bool, available: bool
) -> None:
    """Test that a node able to switch its radio has the switch."""

    switch = next(item for item in SWITCHES if item.key == "node_wifi_2g1")

    assert switch.exists_fn is not None
    assert switch.available_fn is not None
    assert switch.exists_fn(node) is exists
    assert switch.available_fn(node) is available
