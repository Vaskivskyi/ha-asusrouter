"""Tests for the traffic module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

from asusrouter.modules.aimesh import (
    ARAiMeshNode,
    ARAiMeshRadio,
    ARAiMeshTopology,
)
from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.traffic import ARTrafficSource, ARTrafficType
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfDataRate, UnitOfInformation
import pytest

from custom_components.asusrouter import ARRuntimeData
from custom_components.asusrouter.entity import ARSensorDescription
from custom_components.asusrouter.modules.traffic import SENSORS

DESCRIPTIONS: dict[str, ARSensorDescription] = {
    description.key: description for description in SENSORS
}

MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:02")


def _get_description(link: Any, metric: ARMetricType) -> ARSensorDescription:
    """Get the description of a metric of a link."""

    return DESCRIPTIONS[f"traffic_{link.value}_{metric.value}"]


def _get_runtime_data(
    *,
    interfaces: frozenset[Any] = frozenset(),
    serves_mesh: bool = True,
    backhaul: bool = True,
) -> ARRuntimeData:
    """Create the runtime data of a router with a tri-band node."""

    bridge = Mock(serves_mesh=serves_mesh)
    bridge.identity.mac = MAC
    radios = {
        band: ARAiMeshRadio(band=band)
        for band in (ARWiFiBand.BAND_2G1, ARWiFiBand.BAND_5G1)
    }

    return ARRuntimeData(
        bridge=bridge,
        topology=ARAiMeshTopology(
            nodes={
                MAC: ARAiMeshNode(mac=MAC, radios=radios),
                NODE_MAC: ARAiMeshNode(
                    mac=NODE_MAC,
                    radios=radios,
                    backhaul=Mock() if backhaul else None,
                ),
            }
        ),
        interfaces=interfaces,
    )


def test_sensors() -> None:
    """Test that every link has the metrics of its paths, each once."""

    assert len(DESCRIPTIONS) == len(SENSORS)
    # Interface only: 6 links x 4, backhaul 6, wired and 6 bands x 8
    assert len(SENSORS) == 6 * 4 + 6 + 7 * 8


@pytest.mark.parametrize(
    ("link", "metric", "unique_id_name"),
    [
        # Kept from the earlier releases
        (ARTrafficType.WAN, ARMetricType.RX, "WAN Download"),
        (ARTrafficType.WAN, ARMetricType.TX_SPEED, "WAN Upload Speed"),
        (ARTrafficType.LACP1, ARMetricType.RX_SPEED, "LACP1 Download Speed"),
        (ARTrafficType.WIRED, ARMetricType.TX, "Wired Upload"),
        (ARWiFiBand.BAND_2G1, ARMetricType.RX, "2.4 GHz Download"),
        # New
        (ARTrafficType.LACP, ARMetricType.TX, "LACP Upload"),
        (
            ARTrafficType.BACKHAUL,
            ARMetricType.RX_SPEED_AVG,
            "Backhaul Average Download Speed",
        ),
        (
            ARWiFiBand.BAND_6G1,
            ARMetricType.PHY_TX_SPEED,
            "6 GHz PHY Upload Rate",
        ),
    ],
)
def test_unique_id_name(
    link: Any, metric: ARMetricType, unique_id_name: str
) -> None:
    """Test that the unique_ids of earlier releases are kept."""

    assert _get_description(link, metric).unique_id_name == unique_id_name


@pytest.mark.parametrize(
    ("link", "metric", "counter"),
    [
        (ARTrafficType.WAN, ARMetricType.RX, True),
        (ARTrafficType.WAN, ARMetricType.RX_SPEED, False),
        (ARTrafficType.BACKHAUL, ARMetricType.PHY_RX_SPEED, False),
    ],
)
def test_description(link: Any, metric: ARMetricType, counter: bool) -> None:
    """Test that a sensor reads its link on demand in its units."""

    description = _get_description(link, metric)

    assert description.translation_key == f"traffic_{metric.value}"
    assert description.translation_placeholders == {
        "link": description.unique_id_name.split(" ")[0]
    }
    assert description.source == ARTrafficSource(link)
    assert description.on_demand is True
    assert description.device_class is (
        SensorDeviceClass.DATA_SIZE if counter else SensorDeviceClass.DATA_RATE
    )
    assert description.state_class is (
        SensorStateClass.TOTAL_INCREASING
        if counter
        else SensorStateClass.MEASUREMENT
    )
    assert description.native_unit_of_measurement == (
        UnitOfInformation.BYTES if counter else UnitOfDataRate.BITS_PER_SECOND
    )


@pytest.mark.parametrize(
    ("link", "enabled"),
    [
        (ARTrafficType.WAN, True),
        (ARTrafficType.USB, False),
        (ARWiFiBand.BAND_5G1, False),
    ],
)
def test_enabled(link: Any, enabled: bool) -> None:
    """Test that only the WAN sensors are enabled by default."""

    assert (
        _get_description(link, ARMetricType.RX).entity_registry_enabled_default
        is enabled
    )


@pytest.mark.parametrize(
    ("metric", "node_source"),
    [
        (ARMetricType.RX, False),
        (ARMetricType.RX_SPEED, True),
        (ARMetricType.PHY_RX_SPEED, True),
    ],
)
def test_node_source(metric: ARMetricType, node_source: bool) -> None:
    """Test that nodes get the metrics the router reads for them only."""

    description = _get_description(ARWiFiBand.BAND_5G1, metric)

    if not node_source:
        assert description.node_source is None
        return
    assert description.node_source is not None
    assert description.node_source(NODE_MAC) == ARTrafficSource(
        ARWiFiBand.BAND_5G1, NODE_MAC
    )


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({ARTrafficType.WAN: {ARMetricType.RX: 100}}, 100),
        # The link reports other metrics only
        ({ARTrafficType.WAN: {ARMetricType.TX: 100}}, None),
    ],
)
def test_value(data: dict[Any, Any], expected: Any) -> None:
    """Test that a sensor reads its metric of its link."""

    description = _get_description(ARTrafficType.WAN, ARMetricType.RX)

    assert description.data_fn is not None
    assert description.value_fn(description.data_fn(data)) == expected


@pytest.mark.parametrize(
    "data",
    [
        # Not read yet
        None,
        # The link is not reported
        {ARTrafficType.USB: {ARMetricType.RX: 100}},
    ],
)
def test_value_missing(data: Any) -> None:
    """Test that a sensor without its link has no data."""

    description = _get_description(ARTrafficType.WAN, ARMetricType.RX)

    assert description.data_fn is not None
    link = description.data_fn(data)
    assert link is None
    assert description.value_fn(link) is None


@pytest.mark.parametrize(
    ("link", "metric", "mac", "kwargs", "expected"),
    [
        # Interfaces of the connected device only
        (ARTrafficType.WAN, ARMetricType.RX, MAC, {}, True),
        (
            ARTrafficType.USB,
            ARMetricType.RX,
            MAC,
            {},
            False,
        ),
        (ARTrafficType.WAN, ARMetricType.RX, NODE_MAC, {}, False),
        # AiMesh links of the router itself
        (ARWiFiBand.BAND_2G1, ARMetricType.PHY_RX_SPEED, MAC, {}, True),
        (ARWiFiBand.BAND_2G1, ARMetricType.RX, MAC, {}, True),
        (ARWiFiBand.BAND_6G1, ARMetricType.RX_SPEED, MAC, {}, False),
        (ARTrafficType.BACKHAUL, ARMetricType.RX_SPEED, MAC, {}, False),
        # AiMesh links of a node, without counters
        (ARWiFiBand.BAND_5G1, ARMetricType.RX_SPEED, NODE_MAC, {}, True),
        (ARWiFiBand.BAND_5G1, ARMetricType.RX, NODE_MAC, {}, False),
        (ARTrafficType.WIRED, ARMetricType.TX_SPEED_AVG, NODE_MAC, {}, True),
        (ARTrafficType.BACKHAUL, ARMetricType.RX_SPEED, NODE_MAC, {}, True),
        (
            ARTrafficType.BACKHAUL,
            ARMetricType.RX_SPEED,
            NODE_MAC,
            {"backhaul": False},
            False,
        ),
        # Not serving the mesh, interfaces only
        (
            ARWiFiBand.BAND_2G1,
            ARMetricType.PHY_RX_SPEED,
            MAC,
            {"serves_mesh": False},
            False,
        ),
        (
            ARWiFiBand.BAND_2G1,
            ARMetricType.RX_SPEED,
            MAC,
            {"serves_mesh": False},
            True,
        ),
        # Not in the topology
        (
            ARWiFiBand.BAND_2G1,
            ARMetricType.RX_SPEED,
            MacAddress.from_value("AA:BB:CC:DD:EE:03"),
            {},
            False,
        ),
    ],
)
def test_present(
    link: Any,
    metric: ARMetricType,
    mac: MacAddress,
    kwargs: dict[str, Any],
    expected: bool,
) -> None:
    """Test that a device has the metrics of the paths reading its link."""

    runtime_data = _get_runtime_data(
        interfaces=frozenset({ARTrafficType.WAN, ARWiFiBand.BAND_2G1}),
        **kwargs,
    )
    description = _get_description(link, metric)

    assert description.present_fn is not None
    assert description.present_fn(runtime_data, mac) is expected
