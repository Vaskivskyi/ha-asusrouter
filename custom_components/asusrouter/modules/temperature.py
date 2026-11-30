"""AsusRouter temperature module."""

from __future__ import annotations

from asusrouter.modules.temperature import (
    ARTemperatureSourceUniversal,
    ARTemperatureType,
)
from asusrouter.modules.wifi import ARWiFiBand
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTemperature

from ..entity import ARSensorDescription
from ..helpers import BAND_LABELS, get_whole


def _get_temperature_sensor(
    temperature_type: ARTemperatureType, unique_id_name: str
) -> ARSensorDescription:
    """Get the description of a temperature sensor."""

    key = f"temperature_{temperature_type.value}"

    return ARSensorDescription(
        key=key,
        translation_key=key,
        source=ARTemperatureSourceUniversal,
        unique_id_name=unique_id_name,
        data_fn=get_whole,
        value_fn=lambda data: data.get(temperature_type),
        exists_fn=lambda data: temperature_type in data,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    )


# The band of every radio temperature
_RADIOS: dict[ARTemperatureType, ARWiFiBand] = {
    ARTemperatureType.RADIO_2G1: ARWiFiBand.BAND_2G1,
    ARTemperatureType.RADIO_2G2: ARWiFiBand.BAND_2G2,
    ARTemperatureType.RADIO_5G1: ARWiFiBand.BAND_5G1,
    ARTemperatureType.RADIO_5G2: ARWiFiBand.BAND_5G2,
    ARTemperatureType.RADIO_6G1: ARWiFiBand.BAND_6G1,
    ARTemperatureType.RADIO_6G2: ARWiFiBand.BAND_6G2,
}

SENSORS: tuple[ARSensorDescription, ...] = (
    _get_temperature_sensor(ARTemperatureType.CPU, "Temperature CPU"),
    *(
        _get_temperature_sensor(radio, f"Temperature {BAND_LABELS[band]}")
        for radio, band in _RADIOS.items()
    ),
)
