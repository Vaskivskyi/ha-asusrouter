"""AsusRouter sensor module."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)
from homeassistant.util import dt as dt_util

from . import ARConfigEntry
from .coordinator import ARCoordinator
from .entity import (
    AREntity,
    ARLastSeenDescription,
    ARSensorDescription,
    async_setup_entities,
)
from .modules import SENSORS
from .monitored import ARMonitoredClient


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter sensors."""

    async_setup_entities(config_entry, SENSORS, get_sensor, async_add_entities)


class ARSensor(AREntity, SensorEntity):
    """AsusRouter sensor."""

    entity_description: ARSensorDescription

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""

        return self._value


class ARLastSeenSensor(ARSensor, RestoreSensor):
    """When a monitored client was last at home or on the VPN.

    Has a value only while the client is on neither of them.
    """

    _last_seen: datetime | None = None
    # When the client left home
    _left: datetime | None = None
    _online = False
    _present = False

    @property
    def native_value(self) -> datetime | None:
        """Return when the client was last seen."""

        return self._last_seen

    async def async_added_to_hass(self) -> None:
        """Restore the time, the device does not keep it."""

        await super().async_added_to_hass()

        if (data := await self.async_get_last_sensor_data()) is not None:
            value = data.native_value
            self._last_seen = value if isinstance(value, datetime) else None
        self._follow()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Follow the client before writing the state."""

        self._follow()
        super()._handle_coordinator_update()

    def _follow(self) -> None:
        """Take the time when the client left."""

        client: ARMonitoredClient | None = self._device_data
        if client is None:
            return

        online = client.group.online
        if self._online and not online:
            self._left = dt_util.utcnow()
        self._online = online

        present = online or client.vpn is not None
        if present:
            self._last_seen = None
        elif self._present:
            self._last_seen = max(
                filter(None, (self._left, client.vpn_seen)), default=None
            )
        self._present = present


def get_sensor(
    coordinator: ARCoordinator[Any],
    description: ARSensorDescription,
    *args: Any,
) -> ARSensor:
    """Get the sensor of a description."""

    entity_type = (
        ARLastSeenSensor
        if isinstance(description, ARLastSeenDescription)
        else ARSensor
    )
    return entity_type(coordinator, description, *args)
