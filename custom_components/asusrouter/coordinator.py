"""AsusRouter coordinator module."""

from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from collections.abc import Iterable
from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any

from asusrouter import AsusRouterError
from asusrouter.modules.aimesh import (
    ARAiMeshNode,
    ARAiMeshSource,
    ARAiMeshTopology,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.tools.identifiers import MacAddress
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import DOMAIN
from .errors import is_auth_error

if TYPE_CHECKING:
    from . import ARConfigEntry, ARRuntimeData
    from .entity import AREntityDescription

_LOGGER = logging.getLogger(__name__)


class ARCoordinator[DataT](DataUpdateCoordinator[DataT], ABC):
    """Coordinator of a single library data source."""

    config_entry: ARConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ARConfigEntry,
        source: ARDataSource,
        update_interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {source}",
            update_interval=update_interval,
            # Skip entity updates when the data did not change
            always_update=False,
        )

        self._source = source

    async def _async_update_data(self) -> DataT:
        """Fetch the source from the device."""

        api = self.config_entry.runtime_data.bridge.api

        try:
            data = await api.async_fetch_data(self._source)
        except AsusRouterError as ex:
            if is_auth_error(ex):
                # Reconnecting cannot help, requires new credentials
                raise ConfigEntryAuthFailed(
                    "Device refused the saved credentials"
                ) from ex
            raise UpdateFailed(f"Cannot fetch `{self._source}`") from ex

        # The library returns nothing when no fresh data is available
        return self._get_content((data or {}).get(self._source))

    @abstractmethod
    def _get_content(self, content: Any) -> DataT:
        """Get the coordinator data from the fetched source content."""

    @abstractmethod
    def get_device(self, mac: MacAddress) -> Any:
        """Get the data of the device with the given MAC, None when absent."""


class ARStateCoordinator(ARCoordinator[dict[Any, Any]]):
    """Coordinator of a source reporting its state, a dict or a model."""

    def _get_content(self, content: Any) -> dict[Any, Any]:
        """Get the state, empty when nothing was fetched."""

        state: dict[Any, Any] = content or {}
        return state

    def get_device(self, mac: MacAddress) -> Any:
        """Get the state of the device with the given MAC."""

        return self.data.get(mac)


class ARTopologyCoordinator(ARCoordinator[ARAiMeshTopology]):
    """Coordinator of the AiMesh topology."""

    def _get_content(self, content: Any) -> ARAiMeshTopology:
        """Get the topology, failing when nothing was fetched."""

        # The device lists itself, so an empty topology is a failed read
        # HA keeps the last topology, so the mesh never looks gone
        if not isinstance(content, ARAiMeshTopology) or not content.nodes:
            raise UpdateFailed(f"No topology in `{self._source}`")

        return content

    def get_device(self, mac: MacAddress) -> ARAiMeshNode | None:
        """Get the AiMesh node with the given MAC."""

        return self.data.nodes.get(mac)


# Sources whose content is not a state dict
_COORDINATORS: dict[type[ARDataSource], type[ARCoordinator[Any]]] = {
    ARAiMeshSource: ARTopologyCoordinator,
}


def is_present(
    runtime_data: ARRuntimeData,
    description: AREntityDescription,
    mac: MacAddress | None,
) -> bool:
    """Check whether the device with the given MAC has the entity."""

    present_fn = description.present_fn
    if present_fn is None:
        return True

    return mac is not None and present_fn(runtime_data, mac)


async def async_setup_coordinators(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    descriptions: Iterable[AREntityDescription],
) -> dict[ARDataSource, ARCoordinator[Any]]:
    """Set up a coordinator for every source of the descriptions."""

    descriptions = tuple(descriptions)
    runtime_data = config_entry.runtime_data

    mac = runtime_data.bridge.identity.mac
    # A source without entities on any device gets no coordinator
    requests = [
        *(
            (description.source, description)
            for description in descriptions
            if is_present(runtime_data, description, mac)
        ),
        *(
            (description.node_source(node), description)
            for description in descriptions
            if description.node_source is not None
            for node in runtime_data.get_node_macs(description)
            if is_present(runtime_data, description, node)
        ),
    ]

    # A shared source polls at the shortest interval requested
    intervals: dict[ARDataSource, timedelta] = {}
    # Sources read at setup, any but those only read on demand
    initial: set[ARDataSource] = set()
    for source, description in requests:
        interval = description.update_interval
        intervals[source] = min(intervals.get(source, interval), interval)
        if not description.on_demand:
            initial.add(source)

    coordinators = {
        source: _COORDINATORS.get(type(source), ARStateCoordinator)(
            hass, config_entry, source, interval
        )
        for source, interval in intervals.items()
    }

    # Let the library decide how many fetches run at once. The connection is
    # checked before, so a failed source leaves only its own entities
    # unavailable
    await asyncio.gather(
        *(coordinators[source].async_refresh() for source in initial)
    )

    # New credentials are required whatever else was read
    for coordinator in coordinators.values():
        if isinstance(coordinator.last_exception, ConfigEntryAuthFailed):
            raise coordinator.last_exception

    return coordinators
