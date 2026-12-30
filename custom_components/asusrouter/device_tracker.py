"""AsusRouter device tracker module."""

from __future__ import annotations

from typing import Any

from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
)
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import ARConfigEntry
from .clients import get_client_link
from .coordinator import ARCoordinator
from .entity import AREntity, ARTrackerDescription, async_setup_entities
from .helpers import is_monitored_subentry, to_mac
from .modules import TRACKERS
from .tracker_attributes import TRACKER_ATTRIBUTES


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AsusRouter device trackers."""

    async_setup_entities(config_entry, TRACKERS, ARTracker, async_add_entities)


class ARTracker(AREntity, ScannerEntity):
    """AsusRouter tracker of a client."""

    # Named after the device of the client
    _attr_name = None

    entity_description: ARTrackerDescription

    _unrecorded_attributes = frozenset(TRACKER_ATTRIBUTES)

    def __init__(
        self,
        coordinator: ARCoordinator[Any],
        description: ARTrackerDescription,
        mac: MacAddress,
        key: Any = None,
    ) -> None:
        """Initialize the tracker, a monitored one found by its MAC."""

        super().__init__(coordinator, description, mac, key)

        # The monitored device holds the MAC, else Home Assistant builds a
        # device of its own for the tracker
        if (
            is_monitored_subentry(coordinator.config_entry, self.subentry_id)
            and description.subentry_type is None
        ):
            self._attr_device_info = DeviceInfo(
                connections={(CONNECTION_NETWORK_MAC, to_mac(key))}
            )
            # The whole client is named after the device, a MAC by itself
            self._attr_name = to_mac(key)
        elif isinstance(self._attr_device_info, DeviceInfo) and (
            link := get_client_link(
                coordinator.hass, coordinator.config_entry, to_mac(key)
            )
        ):
            # Set up again, a client stays on its node
            self._attr_device_info.via_device_id = link

    @property
    def unique_id(self) -> str | None:
        """Return the unique_id built for the entity."""

        return self._attr_unique_id

    @property
    def available(self) -> bool:
        """Return whether the clients are read, a missing one is away."""

        return self.coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the attributes, with those enabled in the options."""

        attributes = super().extra_state_attributes
        read_fn = self.entity_description.option_attributes_fn
        if read_fn is None:
            return attributes

        config_entry = self.coordinator.config_entry
        enabled = self._read(lambda data: read_fn(config_entry, data))
        return {**(attributes or {}), **(enabled or {})}

    @property
    def is_connected(self) -> bool:
        """Return whether the client is connected."""

        return bool(self._value)

    @property
    def ip_address(self) -> str | None:
        """Return the IP address of the client."""

        return self._read(self.entity_description.ip_fn)

    @property
    def mac_address(self) -> str | None:
        """Return the MAC address of the client, none of a whole one."""

        # A changing MAC would move the device Home Assistant links to it
        if self.entity_description.subentry_type is not None:
            return None
        return to_mac(self._key)

    @property
    def hostname(self) -> str | None:
        """Return the hostname of the client."""

        return self._read(self.entity_description.hostname_fn)
