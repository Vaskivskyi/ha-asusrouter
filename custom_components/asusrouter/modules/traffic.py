"""AsusRouter traffic module."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.traffic import (
    ARTrafficLink,
    ARTrafficSource,
    ARTrafficType,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfDataRate, UnitOfInformation

from ..entity import ARSensorDescription
from ..helpers import BAND_LABELS

if TYPE_CHECKING:
    from .. import ARRuntimeData

UPDATE_INTERVAL = timedelta(seconds=30)

# Metrics read from the device's own interfaces
_INTERFACE: frozenset[ARMetricType] = frozenset(
    {
        ARMetricType.RX,
        ARMetricType.RX_SPEED,
        ARMetricType.TX,
        ARMetricType.TX_SPEED,
    }
)
# Metrics the router reads for an AiMesh link
_AIMESH: frozenset[ARMetricType] = frozenset(
    {
        ARMetricType.PHY_RX_SPEED,
        ARMetricType.PHY_TX_SPEED,
        ARMetricType.RX_SPEED,
        ARMetricType.RX_SPEED_AVG,
        ARMetricType.TX_SPEED,
        ARMetricType.TX_SPEED_AVG,
    }
)

# Label of every link in the names, and the metrics it can have
_LINKS: dict[ARTrafficLink, tuple[str, frozenset[ARMetricType]]] = {
    ARTrafficType.BACKHAUL: ("Backhaul", _AIMESH),
    ARTrafficType.BRIDGE: ("Bridge", _INTERFACE),
    ARTrafficType.LACP: ("LACP", _INTERFACE),
    ARTrafficType.LACP1: ("LACP1", _INTERFACE),
    ARTrafficType.LACP2: ("LACP2", _INTERFACE),
    ARTrafficType.USB: ("USB", _INTERFACE),
    ARTrafficType.WAN: ("WAN", _INTERFACE),
    ARTrafficType.WIRED: ("Wired", _INTERFACE | _AIMESH),
    **{
        band: (label, _INTERFACE | _AIMESH)
        for band, label in BAND_LABELS.items()
    },
}

# The name the unique_id of every metric is built from
_NAMES: dict[ARMetricType, str] = {
    ARMetricType.PHY_RX_SPEED: "PHY Download Rate",
    ARMetricType.PHY_TX_SPEED: "PHY Upload Rate",
    ARMetricType.RX: "Download",
    ARMetricType.RX_SPEED: "Download Speed",
    ARMetricType.RX_SPEED_AVG: "Average Download Speed",
    ARMetricType.TX: "Upload",
    ARMetricType.TX_SPEED: "Upload Speed",
    ARMetricType.TX_SPEED_AVG: "Average Upload Speed",
}


def _get_aimesh_links(
    runtime_data: ARRuntimeData, mac: MacAddress
) -> set[ARTrafficLink]:
    """Get the AiMesh links the router reads for the device."""

    node = runtime_data.topology.get(mac)
    if node is None or not runtime_data.bridge.serves_mesh:
        return set()

    links: set[ARTrafficLink] = {*node.radios, ARTrafficType.WIRED}
    if node.backhaul is not None:
        links.add(ARTrafficType.BACKHAUL)
    return links


def _get_metrics(
    runtime_data: ARRuntimeData, mac: MacAddress, link: ARTrafficLink
) -> set[ARMetricType]:
    """Get the metrics the device has for a link."""

    metrics: set[ARMetricType] = set()
    # Only the connected device reads its own interfaces
    if mac == runtime_data.bridge.identity.mac and (
        link in runtime_data.interfaces
    ):
        metrics |= _INTERFACE
    if link in _get_aimesh_links(runtime_data, mac):
        metrics |= _AIMESH
    return metrics


def _get_value(metrics: Any, metric: ARMetricType) -> Any:
    """Get a metric of a link, None when not reported."""

    return metrics.get(metric) if isinstance(metrics, dict) else None


def _get_sensor(
    link: ARTrafficLink, label: str, metric: ARMetricType
) -> ARSensorDescription:
    """Get the description of a traffic sensor."""

    counter = metric in (ARMetricType.RX, ARMetricType.TX)
    return ARSensorDescription(
        key=f"traffic_{link.value}_{metric.value}",
        translation_key=f"traffic_{metric.value}",
        translation_placeholders={"link": label},
        source=ARTrafficSource(link),
        update_interval=UPDATE_INTERVAL,
        on_demand=True,
        node_source=(
            None
            if metric not in _AIMESH
            else lambda mac: ARTrafficSource(link, mac)
        ),
        present_fn=lambda runtime_data, mac: (
            metric in _get_metrics(runtime_data, mac, link)
        ),
        unique_id_name=f"{label} {_NAMES[metric]}",
        data_fn=lambda data: (
            data.get(link) if isinstance(data, dict) else None
        ),
        value_fn=lambda metrics: _get_value(metrics, metric),
        device_class=(
            SensorDeviceClass.DATA_SIZE
            if counter
            else SensorDeviceClass.DATA_RATE
        ),
        state_class=(
            SensorStateClass.TOTAL_INCREASING
            if counter
            else SensorStateClass.MEASUREMENT
        ),
        native_unit_of_measurement=(
            UnitOfInformation.BYTES
            if counter
            else UnitOfDataRate.BITS_PER_SECOND
        ),
        suggested_unit_of_measurement=(
            UnitOfInformation.GIGABYTES
            if counter
            else UnitOfDataRate.MEGABITS_PER_SECOND
        ),
        suggested_display_precision=2,
        entity_registry_enabled_default=link is ARTrafficType.WAN,
    )


SENSORS: tuple[ARSensorDescription, ...] = tuple(
    _get_sensor(link, label, metric)
    for link, (label, metrics) in _LINKS.items()
    for metric in sorted(metrics)
)
