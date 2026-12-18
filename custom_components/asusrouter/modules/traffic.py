"""AsusRouter traffic module."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.traffic import (
    ARTrafficLink,
    ARTrafficPath,
    ARTrafficSource,
    ARTrafficType,
    traffic_metrics,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfDataRate, UnitOfInformation

from ..entity import ARSensorDescription
from ..helpers import BAND_LABELS, get_item

if TYPE_CHECKING:
    from .. import ARRuntimeData

# Label of every link in the names
_LINKS: dict[ARTrafficLink, str] = {
    ARTrafficType.BACKHAUL: "Backhaul",
    ARTrafficType.BRIDGE: "Bridge",
    ARTrafficType.LACP: "LACP",
    ARTrafficType.LACP1: "LACP1",
    ARTrafficType.LACP2: "LACP2",
    ARTrafficType.WAN: "WAN",
    ARTrafficType.WAN_SECONDARY: "Secondary WAN",
    ARTrafficType.WIRED: "Wired",
} | BAND_LABELS


class _Kind(NamedTuple):
    """How the sensors of a kind of metric measure it."""

    device_class: SensorDeviceClass
    state_class: SensorStateClass
    unit: str
    suggested_unit: str


_COUNTER = _Kind(
    SensorDeviceClass.DATA_SIZE,
    SensorStateClass.TOTAL_INCREASING,
    UnitOfInformation.BYTES,
    UnitOfInformation.GIGABYTES,
)
_RATE = _Kind(
    SensorDeviceClass.DATA_RATE,
    SensorStateClass.MEASUREMENT,
    UnitOfDataRate.BITS_PER_SECOND,
    UnitOfDataRate.MEGABITS_PER_SECOND,
)

# The name the unique_id of every metric is built from
# Download and upload keep the names of the raw metrics they replace
_NAMES: dict[ARMetricType, str] = {
    ARMetricType.DOWNLOAD: "Download",
    ARMetricType.DOWNLOAD_SPEED: "Download Speed",
    ARMetricType.DOWNLOAD_SPEED_AVG: "Average Download Speed",
    ARMetricType.PHY_DOWNLOAD_SPEED: "PHY Download Rate",
    ARMetricType.PHY_RX_SPEED: "PHY Download Rate",
    ARMetricType.PHY_TX_SPEED: "PHY Upload Rate",
    ARMetricType.PHY_UPLOAD_SPEED: "PHY Upload Rate",
    ARMetricType.RX: "Download",
    ARMetricType.RX_SPEED: "Download Speed",
    ARMetricType.RX_SPEED_AVG: "Average Download Speed",
    ARMetricType.TX: "Upload",
    ARMetricType.TX_SPEED: "Upload Speed",
    ARMetricType.TX_SPEED_AVG: "Average Upload Speed",
    ARMetricType.UPLOAD: "Upload",
    ARMetricType.UPLOAD_SPEED: "Upload Speed",
    ARMetricType.UPLOAD_SPEED_AVG: "Average Upload Speed",
}
# Counters, every other metric is a rate
_COUNTERS = frozenset(
    {
        ARMetricType.DOWNLOAD,
        ARMetricType.RX,
        ARMetricType.TX,
        ARMetricType.UPLOAD,
    }
)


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
        metrics |= traffic_metrics(link, ARTrafficPath.INTERFACE, raw=False)
    if link in _get_aimesh_links(runtime_data, mac):
        metrics |= traffic_metrics(link, ARTrafficPath.AIMESH, raw=False)
    return metrics


def _get_sensor(
    link: ARTrafficLink, label: str, metric: ARMetricType
) -> ARSensorDescription:
    """Get the description of a traffic sensor."""

    kind = _COUNTER if metric in _COUNTERS else _RATE
    return ARSensorDescription(
        key=f"traffic_{link.value}_{metric.value}",
        translation_key=f"traffic_{metric.value}",
        translation_placeholders={"link": label},
        source=ARTrafficSource(link=link),
        on_demand=True,
        node_source=(
            None
            if metric
            not in traffic_metrics(link, ARTrafficPath.AIMESH, raw=False)
            else lambda mac: ARTrafficSource(link=link, target=mac)
        ),
        present_fn=lambda runtime_data, mac: (
            metric in _get_metrics(runtime_data, mac, link)
        ),
        unique_id_name=f"{label} {_NAMES[metric]}",
        data_fn=lambda data: get_item(data, link),
        value_fn=lambda metrics: get_item(metrics, metric),
        device_class=kind.device_class,
        state_class=kind.state_class,
        native_unit_of_measurement=kind.unit,
        suggested_unit_of_measurement=kind.suggested_unit,
        suggested_display_precision=2,
        entity_registry_enabled_default=link is ARTrafficType.WAN,
    )


SENSORS: tuple[ARSensorDescription, ...] = tuple(
    _get_sensor(link, label, metric)
    for link, label in _LINKS.items()
    for metric in sorted(traffic_metrics(link, raw=False))
)
