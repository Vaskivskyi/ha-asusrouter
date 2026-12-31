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
from asusrouter.modules.clients import ARClientsCount, ARClientsCountSource
from asusrouter.modules.csi import ARCsiSource, ARCsiState
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.speedtest import ARSpeedTestResult, ARSpeedTestSource
from asusrouter.modules.traffic import ARTrafficSource
from asusrouter.tools.identifiers import MacAddress
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .const import DOMAIN, UPDATE_INTERVAL
from .errors import is_auth_error, is_unreachable_error

if TYPE_CHECKING:
    from . import ARConfigEntry, ARRuntimeData
    from .entity import AREntityDescription

_LOGGER = logging.getLogger(__name__)

_SETUP_INTERVAL = timedelta(seconds=1)


class ARCoordinator[DataT](DataUpdateCoordinator[DataT], ABC):
    """Coordinator of a single library data source."""

    config_entry: ARConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ARConfigEntry,
        source: ARDataSource,
    ) -> None:
        """Initialize the coordinator."""

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {source}",
            update_interval=UPDATE_INTERVAL,
            # Skip entity updates when the data did not change
            always_update=False,
        )

        self._source = source

    async def _async_update_data(self) -> DataT:
        """Fetch the source from the device."""

        bridge = self.config_entry.runtime_data.bridge
        # A restarting device has nothing to read
        if bridge.installing:
            raise UpdateFailedUnreachable("The device installs a firmware")

        try:
            content = await bridge.async_fetch(self._source)
        except AsusRouterError as ex:
            if is_auth_error(ex):
                # Reconnecting cannot help, requires new credentials
                raise ConfigEntryAuthFailed(
                    "Device refused the saved credentials"
                ) from ex
            if is_unreachable_error(ex):
                # A read can be open when the installation starts
                if not bridge.installing:
                    self._log_unreachable(ex)
                raise UpdateFailedUnreachable(
                    f"Cannot fetch `{self._source}`: {ex}"
                ) from ex
            raise UpdateFailed(f"Cannot fetch `{self._source}`: {ex}") from ex

        self.config_entry.runtime_data.unreachable.discard(self._source)
        return self._get_content(content)

    def _log_unreachable(self, error: AsusRouterError) -> None:
        """Log an unreachable device once, not for each of its sources."""

        unreachable = self.config_entry.runtime_data.unreachable
        if not unreachable:
            _LOGGER.warning(
                "Device `%s` does not answer: %s",
                self.config_entry.title,
                error,
            )
        unreachable.add(self._source)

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


class ARClientsCountCoordinator(ARCoordinator[ARClientsCount]):
    """Coordinator of the connected clients counts."""

    def _get_content(self, content: Any) -> ARClientsCount:
        """Get the counts, empty when nothing was fetched."""

        if isinstance(content, ARClientsCount):
            return content
        return ARClientsCount()

    def get_device(self, mac: MacAddress) -> int | None:
        """Get the clients count of the device with the given MAC."""

        return self.data.nodes.get(mac)


class ARCsiCoordinator(ARStateCoordinator):
    """Coordinator of the CSI monitor, which it keeps running."""

    async def _async_update_data(self) -> Any:
        """Read the state of the monitor and get the data to show."""

        content: Any = await super()._async_update_data()
        state = content if isinstance(content, ARCsiState) else None
        runtime_data = self.config_entry.runtime_data
        # At setup the targets are not known yet, look again right after it
        self.update_interval = (
            UPDATE_INTERVAL if runtime_data.coordinators else _SETUP_INTERVAL
        )
        monitor = runtime_data.csi
        await monitor.async_sync(state)
        return monitor.get_data(state)


class ARSpeedTestCoordinator(ARStateCoordinator):
    """Coordinator of the last speed test result."""

    def _get_content(self, content: Any) -> Any:
        """Get the result, the last one while a run is open or failed."""

        if isinstance(content, ARSpeedTestResult) and content.result_id:
            return content

        return self.data or ARSpeedTestResult()


class ARTrafficCoordinator(ARStateCoordinator):
    """Coordinator of the traffic, which can change the wired total."""

    async def _async_update_data(self) -> dict[Any, Any]:
        """Fetch the traffic and save a changed wired total."""

        data = await super()._async_update_data()
        await self.config_entry.runtime_data.wired_total.async_save_changes()
        return data


# Sources with a coordinator of their own
_COORDINATORS: dict[type[ARDataSource], type[ARCoordinator[Any]]] = {
    ARAiMeshSource: ARTopologyCoordinator,
    ARClientsCountSource: ARClientsCountCoordinator,
    ARCsiSource: ARCsiCoordinator,
    ARSpeedTestSource: ARSpeedTestCoordinator,
    ARTrafficSource: ARTrafficCoordinator,
}


def is_present(
    runtime_data: ARRuntimeData,
    description: AREntityDescription,
    mac: MacAddress,
) -> bool:
    """Check whether the device with the given MAC has the entity."""

    present_fn = description.present_fn
    return present_fn is None or present_fn(runtime_data, mac)


def get_sources(
    runtime_data: ARRuntimeData,
    description: AREntityDescription,
    mac: MacAddress,
) -> list[tuple[ARDataSource, MacAddress]]:
    """Get the source and the MAC of every device with the entity."""

    sources = [(description.source, mac)] if description.on_device else []
    if (node_source := description.node_source) is not None:
        sources.extend(
            (node_source(node), node)
            for node in runtime_data.get_node_macs(description)
        )

    return [
        (source, target)
        for source, target in sources
        if is_present(runtime_data, description, target)
    ]


async def async_setup_coordinators(
    hass: HomeAssistant,
    config_entry: ARConfigEntry,
    descriptions: Iterable[AREntityDescription],
) -> dict[ARDataSource, ARCoordinator[Any]]:
    """Set up a coordinator for every source of the descriptions."""

    descriptions = tuple(descriptions)
    runtime_data = config_entry.runtime_data

    mac = runtime_data.bridge.identity.mac
    if mac is None:
        return {}

    # A source without entities on any device gets no coordinator
    requests = [
        (source, description)
        for description in descriptions
        for source, _ in get_sources(runtime_data, description, mac)
    ]

    # Sources read at setup, any but those only read on demand
    initial = {
        source for source, description in requests if not description.on_demand
    }

    coordinators = {
        source: _COORDINATORS.get(type(source), ARStateCoordinator)(
            hass, config_entry, source
        )
        for source in dict.fromkeys(source for source, _ in requests)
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
