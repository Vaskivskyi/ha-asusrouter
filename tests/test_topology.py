"""Tests for the topology module."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import Mock, call, patch

from asusrouter.modules.aimesh import (
    ARAiMeshBackhaul,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshRadio,
    ARAiMeshTopology,
)
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
import pytest

from custom_components.asusrouter import topology
from custom_components.asusrouter.const import DOMAIN
from custom_components.asusrouter.topology import (
    async_register_devices,
    async_remove_stale_devices,
    async_sync_firmware,
    async_sync_topology,
    can_remove_device,
)
from tests.helpers import ENTRY_ID

NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
OWNED_NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")
NODE_IDENTIFIER = (DOMAIN, str(NODE_MAC))

DEVICE_INFO = DeviceInfo(identifiers={(DOMAIN, "device")}, name="Model")
NODE_DEVICE_INFO = DeviceInfo(identifiers={NODE_IDENTIFIER}, name="Node")


@pytest.fixture
def registry() -> Iterator[Mock]:
    """Mock the device registry module."""

    with patch.object(topology, "dr") as dr:
        yield dr


def _get_node(mac: MacAddress = NODE_MAC) -> ARAiMeshNode:
    """Create an AiMesh node as the library reports it."""

    return ARAiMeshNode(mac=mac)


def _get_entry(mesh: Any = ()) -> Mock:
    """Create a config entry with the given AiMesh nodes."""

    entry = Mock(entry_id=ENTRY_ID)
    entry.runtime_data.mesh = frozenset(mesh)
    entry.runtime_data.nodes = list(mesh)
    entry.runtime_data.topology = ARAiMeshTopology()
    bridge = entry.runtime_data.bridge
    bridge.get_nodes = Mock(
        side_effect=lambda found: list(found.nodes.values())
    )
    bridge.get_node_device_info = Mock(return_value=NODE_DEVICE_INFO)
    bridge.get_node_naming = Mock(return_value=("Model", "Name"))

    return entry


def _get_coordinator(*macs: MacAddress) -> Mock:
    """Create a topology coordinator with the given nodes."""

    return Mock(
        data=ARAiMeshTopology(nodes={mac: _get_node(mac) for mac in macs}),
        last_update_success=True,
    )


# ---------------------------
# DEVICES -->
# ---------------------------


def test_register_devices(registry: Mock) -> None:
    """Test that the device and a device of each node are created."""

    hass = Mock()
    entry = _get_entry()
    nodes = [_get_node(), _get_node(OWNED_NODE_MAC)]
    owned = {OWNED_NODE_MAC: Mock(id="owned")}
    devices = registry.async_get.return_value

    with patch.object(
        topology, "get_device_info", Mock(return_value=DEVICE_INFO)
    ) as device_info:
        device = async_register_devices(hass, entry, nodes, owned)

    bridge = entry.runtime_data.bridge
    assert device is devices.async_get_or_create_from_info.return_value
    device_info.assert_called_once_with(hass, entry, bridge)
    devices.async_get_or_create_from_info.assert_any_call(
        config_entry_id=ENTRY_ID, device_info=DEVICE_INFO
    )
    # A node with its own entry still gets a device of this entry
    assert bridge.get_node_device_info.call_args_list == [
        call(node, device.id) for node in nodes
    ]
    devices.async_get_or_create_from_info.assert_called_with(
        config_entry_id=ENTRY_ID, device_info=NODE_DEVICE_INFO
    )
    # The entry of the node cannot name it, so its router does
    bridge.get_node_naming.assert_called_once_with(nodes[1])
    devices.async_update_device.assert_called_once_with(
        "owned", model="Model", name="Name"
    )


def test_remove_stale_devices(registry: Mock) -> None:
    """Test that only the nodes that left the AiMesh are removed."""

    registry.DeviceEntryType = DeviceEntryType
    device = Mock(id="device")
    registry.async_entries_for_config_entry.return_value = [
        device,
        Mock(
            id="node",
            via_device_id="device",
            identifiers={NODE_IDENTIFIER},
            entry_type=None,
        ),
        Mock(
            id="left",
            via_device_id="device",
            identifiers={(DOMAIN, "x")},
            entry_type=None,
        ),
        # Linked to a device of another integration
        Mock(id="other", via_device_id="other", identifiers={(DOMAIN, "y")}),
        # A client of the device, which has no identifier of ours
        Mock(id="client", via_device_id="device", identifiers=set()),
        # A service of the device, e.g. its VPN server
        Mock(
            id="service",
            via_device_id="device",
            identifiers={(DOMAIN, "z")},
            entry_type=DeviceEntryType.SERVICE,
        ),
    ]

    async_remove_stale_devices(Mock(), _get_entry(), device, [_get_node()])

    registry.async_entries_for_config_entry.assert_called_once_with(
        registry.async_get.return_value, ENTRY_ID
    )
    registry.async_get.return_value.async_remove_device.assert_called_once_with(
        "left"
    )


# ---------------------------
# <-- DEVICES
# ---------------------------

# ---------------------------
# SYNC -->
# ---------------------------


def test_sync_topology_nothing_new() -> None:
    """Test that a failed read changes nothing."""

    hass = Mock()
    # Listeners are called on failures too
    coordinator = Mock(data=None, last_update_success=False)

    with patch.object(topology, "async_register_devices") as register:
        async_sync_topology(
            hass, _get_entry(mesh=[OWNED_NODE_MAC]), coordinator
        )

    hass.config_entries.async_schedule_reload.assert_not_called()
    register.assert_not_called()


@pytest.mark.parametrize(
    "macs",
    [
        # A node joined
        [NODE_MAC, OWNED_NODE_MAC],
        # A node left
        [OWNED_NODE_MAC],
    ],
)
def test_sync_topology_mesh_changed(macs: list[MacAddress]) -> None:
    """Test that a changed mesh sets every node up again."""

    hass = Mock()

    with patch.object(topology, "async_register_devices") as register:
        async_sync_topology(
            hass, _get_entry(mesh=[NODE_MAC]), _get_coordinator(*macs)
        )

    hass.config_entries.async_schedule_reload.assert_called_once_with(ENTRY_ID)
    register.assert_not_called()


def _get_linked_node(
    *bands: ARWiFiBand, address: bool = True, backhaul: bool = False
) -> ARAiMeshNode:
    """Create an AiMesh node with the given radios."""

    return ARAiMeshNode(
        mac=NODE_MAC,
        radios={
            band: ARAiMeshRadio(
                band=band, mac_ap=NODE_MAC if address else None
            )
            for band in bands
        },
        backhaul=(
            ARAiMeshBackhaul(medium=ARAiMeshMedium.WIRED) if backhaul else None
        ),
    )


OFFLINE = _get_linked_node()
ONLINE = _get_linked_node(ARWiFiBand.BAND_2G1, backhaul=True)


@pytest.mark.parametrize(
    ("known", "node", "nodes", "expected"),
    [
        (OFFLINE, _get_linked_node(ARWiFiBand.BAND_2G1), [NODE_MAC], True),
        (OFFLINE, _get_linked_node(backhaul=True), [NODE_MAC], True),
        (ONLINE, ONLINE, [NODE_MAC], False),
        (ONLINE, OFFLINE, [NODE_MAC], False),
        # Without an address there is no traffic to read
        (
            OFFLINE,
            _get_linked_node(ARWiFiBand.BAND_2G1, address=False),
            [NODE_MAC],
            False,
        ),
        # Served by its own entry
        (OFFLINE, ONLINE, [], False),
        # The setup did not read it
        (None, ONLINE, [NODE_MAC], False),
    ],
    ids=[
        "radio",
        "backhaul",
        "same",
        "offline",
        "no_address",
        "owned",
        "unknown",
    ],
)
def test_sync_topology_new_links(
    known: ARAiMeshNode | None,
    node: ARAiMeshNode,
    nodes: list[MacAddress],
    expected: bool,
) -> None:
    """Test that a node with new links is set up again."""

    hass = Mock()
    entry = _get_entry(mesh=[NODE_MAC])
    entry.runtime_data.nodes = nodes
    entry.runtime_data.topology = ARAiMeshTopology(
        nodes={} if known is None else {NODE_MAC: known}
    )
    coordinator = Mock(
        data=ARAiMeshTopology(nodes={NODE_MAC: node}), last_update_success=True
    )

    with (
        patch.object(topology, "async_register_devices") as register,
        patch.object(topology, "get_owned_devices"),
    ):
        async_sync_topology(hass, entry, coordinator)

    reload = hass.config_entries.async_schedule_reload
    assert reload.called is expected
    assert register.called is not expected


def test_sync_topology_updates_devices() -> None:
    """Test that a known mesh only refreshes the node devices."""

    hass = Mock()
    entry = _get_entry(mesh=[NODE_MAC])
    coordinator = _get_coordinator(NODE_MAC)

    with (
        patch.object(topology, "async_register_devices") as register,
        patch.object(topology, "get_owned_devices") as owned,
    ):
        async_sync_topology(hass, entry, coordinator)

    hass.config_entries.async_schedule_reload.assert_not_called()
    owned.assert_called_once_with(hass, entry, frozenset({NODE_MAC}))
    register.assert_called_once_with(
        hass, entry, list(coordinator.data.nodes.values()), owned.return_value
    )


FIRMWARE = ARFirmware.from_string("3.0.0.6_102_37000")


@pytest.mark.parametrize(
    ("success", "firmware", "expected"),
    [
        (True, FIRMWARE, str(FIRMWARE)),
        # Failed read
        (False, FIRMWARE, None),
        # No firmware reported
        (True, None, None),
    ],
    ids=["updated", "failed", "unknown"],
)
def test_sync_firmware(
    registry: Mock,
    success: bool,
    firmware: ARFirmware | None,
    expected: str | None,
) -> None:
    """Test that the device follows its firmware version."""

    entry = _get_entry()
    entry.runtime_data.bridge.identity.firmware = firmware

    async_sync_firmware(
        Mock(), entry, Mock(last_update_success=success), "device"
    )

    update = registry.async_get.return_value.async_update_device
    if expected is None:
        update.assert_not_called()
    else:
        update.assert_called_once_with("device", sw_version=expected)


@pytest.mark.parametrize(
    ("via_device_id", "identifiers", "expected"),
    [
        ("router", {(DOMAIN, "left")}, True),
        # Still in the AiMesh
        ("router", {NODE_IDENTIFIER}, False),
        # The device itself
        (None, {(DOMAIN, "device")}, False),
    ],
)
def test_can_remove_device(
    via_device_id: str | None,
    identifiers: set[tuple[str, str]],
    expected: bool,
) -> None:
    """Test that only a node no longer in the AiMesh can be removed."""

    device = Mock(via_device_id=via_device_id, identifiers=identifiers)

    assert can_remove_device(_get_entry(mesh=[NODE_MAC]), device) is expected


# ---------------------------
# <-- SYNC
# ---------------------------
