"""AsusRouter CSI module."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from ipaddress import AddressValueError, IPv4Address, IPv4Network
import logging
import socket
from typing import TYPE_CHECKING, Any

from asusrouter import AsusRouterError
from asusrouter.modules.aimesh import ARAiMeshSourceUniversal, ARAiMeshTopology
from asusrouter.modules.clients import ARClientsSourceUniversal
from asusrouter.modules.csi import (
    ARCsiMotion,
    ARCsiMotionConfig,
    ARCsiReceiver,
    ARCsiSourceUniversal,
    ARCsiStartAction,
    ARCsiState,
    ARCsiStopAction,
    ARCsiTarget,
    async_create_receiver,
    get_targets,
)
from asusrouter.tools.identifiers import IpAddress, MacAddress
from homeassistant.components import network
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from yarl import URL

from .const import DOMAIN

if TYPE_CHECKING:
    from . import ARConfigEntry

_LOGGER = logging.getLogger(__name__)

# The select option which stops the monitor
CSI_OFF = "off"

# Docker users have to publish it, a taken one is replaced by the next free
CSI_PORT = 27200
_PORTS_TRIED = 10

_STORAGE_VERSION = 1
_KEY_HOLD = "hold"
_KEY_NAME = "name"
_KEY_PORT = "port"
_KEY_TARGET = "target"
_KEY_THRESHOLD = "threshold"

# Seconds, results come once per second
_INTERVAL_SHOWN = 5
# Every start restarts a service of the device, so wait longer each time
_RETRY_MAX = 600
_RETRY_MIN = 25
_TIMEOUT_REPORTED = 60
_TIMEOUT_RESULT = 15


@dataclass(frozen=True)
class ARCsiData:
    """CSI monitor as the entities show it."""

    supported: bool = False
    # The selected target and every target to select
    name: str = CSI_OFF
    names: tuple[str, ...] = (CSI_OFF,)
    # None without fresh results
    motion: ARCsiMotion | None = None
    config: ARCsiMotionConfig = ARCsiMotionConfig()
    # The port set by the user, the next ones can be in use
    port: int = CSI_PORT


def _get_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Get the storage of the CSI settings of an entry."""

    return Store(hass, _STORAGE_VERSION, f"{DOMAIN}.csi.{entry_id}")


def _get_internal_ip(hass: HomeAssistant) -> IPv4Address | None:
    """Get the address of the internal URL, None when it is a name."""

    try:
        return IPv4Address(URL(hass.config.internal_url or "").host or "")
    except AddressValueError:
        return None


async def _async_get_host(hass: HomeAssistant, router: str) -> IpAddress:
    """Get the address the device can send to."""

    info = await hass.loop.getaddrinfo(router, None, family=socket.AF_INET)
    router_ip = str(info[0][4][0])
    in_lan = any(
        IPv4Address(router_ip)
        in IPv4Network(f"{ip['address']}/{ip['network_prefix']}", strict=False)
        for adapter in await network.async_get_adapters(hass)
        for ip in adapter["ipv4"]
    )
    # In a container with its own network only the user knows the address
    if not in_lan and (internal := _get_internal_ip(hass)) is not None:
        return IpAddress.from_value(str(internal))
    return IpAddress.from_value(
        await network.async_get_source_ip(hass, router_ip)
    )


class ARCsiMonitor:
    """Monitor the signal of one target and detect the motion around it."""

    def __init__(
        self, hass: HomeAssistant, config_entry: ARConfigEntry
    ) -> None:
        """Initialize the monitor."""

        self._closed = False
        self._config = ARCsiMotionConfig()
        self._config_entry = config_entry
        self._hass = hass
        self._issue_id = f"csi_no_data_{config_entry.entry_id}"
        self._lock = asyncio.Lock()
        self._motion: ARCsiMotion | None = None
        # The names of the targets, the last one of a missing target is kept
        self._names: dict[MacAddress, str] = {}
        self._port = CSI_PORT
        self._port_used = CSI_PORT
        self._receiver: ARCsiReceiver | None = None
        self._result_time = 0.0
        self._retries = 0
        self._shown_time = 0.0
        self._silent_since = 0.0
        self._start_time = 0.0
        self._started: ARCsiTarget | None = None
        self._store = _get_store(hass, config_entry.entry_id)
        self._target: MacAddress | None = None

    async def async_load(self) -> None:
        """Load the settings."""

        data = await self._store.async_load() or {}
        self._target = MacAddress.from_value_safe(data.get(_KEY_TARGET))
        if self._target is not None:
            # Shown until the clients and the nodes are known
            self._names = {
                self._target: data.get(_KEY_NAME) or str(self._target)
            }
        self._config = replace(
            self._config,
            hold=data.get(_KEY_HOLD, self._config.hold),
            threshold=data.get(_KEY_THRESHOLD),
        )
        self._port = data.get(_KEY_PORT, CSI_PORT)

    async def _async_save(self) -> None:
        """Save the settings."""

        await self._store.async_save(
            {
                _KEY_HOLD: self._config.hold,
                _KEY_NAME: None
                if self._target is None
                else self._names.get(self._target),
                _KEY_PORT: self._port,
                _KEY_TARGET: None
                if self._target is None
                else str(self._target),
                _KEY_THRESHOLD: self._config.threshold,
            }
        )

    # ---------------------------
    # Data -->
    # ---------------------------

    def _get_targets(self) -> dict[MacAddress, ARCsiTarget]:
        """Get the targets to select and update their names."""

        coordinators = self._config_entry.runtime_data.coordinators
        clients = coordinators.get(ARClientsSourceUniversal)
        topology = coordinators.get(ARAiMeshSourceUniversal)
        if topology is None or not isinstance(topology.data, ARAiMeshTopology):
            return {}

        reported = (clients.data if clients is not None else None) or {}
        targets = get_targets(reported.values(), topology.data)
        bridge = self._config_entry.runtime_data.bridge
        names = {
            mac: bridge.get_node_naming(node)[1]
            if (node := topology.data.nodes.get(mac)) is not None
            else reported[mac].name or str(mac)
            for mac in targets
        }
        if self._target is not None and self._target not in names:
            names[self._target] = self._names.get(
                self._target, str(self._target)
            )
        shown = list(names.values())
        self._names = {
            mac: name
            if shown.count(name) == 1 and name != CSI_OFF
            else f"{name} ({mac})"
            for mac, name in names.items()
        }
        return targets

    def _get_target(self) -> ARCsiTarget | None:
        """Get the selected target, None while it cannot be monitored."""

        targets = self._get_targets()
        return None if self._target is None else targets.get(self._target)

    def get_data(self, state: ARCsiState | None) -> ARCsiData:
        """Get the data for the entities."""

        if state is None or not state.supported:
            return ARCsiData()
        if self._hass.loop.time() - self._result_time > _TIMEOUT_RESULT:
            self._motion = None

        return ARCsiData(
            supported=True,
            name=CSI_OFF
            if self._target is None
            else self._names.get(self._target, str(self._target)),
            names=(CSI_OFF, *sorted(self._names.values(), key=str.casefold)),
            motion=self._motion,
            config=self._config,
            port=self._port,
        )

    @callback
    def _async_show(self) -> None:
        """Show the current data without waiting for a poll."""

        coordinator = self._config_entry.runtime_data.coordinators.get(
            ARCsiSourceUniversal
        )
        if coordinator is not None and isinstance(coordinator.data, ARCsiData):
            coordinator.data = self.get_data(ARCsiState(enabled=True))
            coordinator.async_update_listeners()

    @callback
    def _async_handle_motion(self, motion: ARCsiMotion) -> None:
        """Take a result, show a change at once and the level less often."""

        now = self._hass.loop.time()
        changed = self._motion is None or self._motion.motion != motion.motion
        self._motion = motion
        self._result_time = now
        self._retries = 0
        self._silent_since = now
        if changed or now - self._shown_time >= _INTERVAL_SHOWN:
            ir.async_delete_issue(self._hass, DOMAIN, self._issue_id)
            self._shown_time = now
            self._async_show()

    # ---------------------------
    # <-- Data
    # ---------------------------

    # ---------------------------
    # Settings -->
    # ---------------------------

    async def async_configure(self, **changes: Any) -> None:
        """Change the settings of the detection."""

        self._config = replace(self._config, **changes)
        if self._receiver is not None:
            self._receiver.configure(self._config)
        await self._async_save()
        self._async_show()

    async def async_select(self, name: str) -> None:
        """Select a target by its name, or stop the monitor."""

        target = next(
            (mac for mac, known in self._names.items() if known == name), None
        )
        async with self._lock:
            if target != self._target:
                await self._async_stop()
                self._target = target
                await self._async_save()
            await self._async_start_selected()

    async def async_set_port(self, port: int) -> None:
        """Receive the data on another port."""

        async with self._lock:
            if port != self._port:
                await self._async_stop()
                self._port = port
                await self._async_save()
            await self._async_start_selected()

    async def _async_start_selected(self) -> None:
        """Start the monitor for the user, who has to know when it fails."""

        try:
            await self._async_start()
        except (AsusRouterError, OSError) as ex:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="csi_failed",
            ) from ex
        finally:
            self._async_show()

    # ---------------------------
    # <-- Settings
    # ---------------------------

    # ---------------------------
    # Monitor -->
    # ---------------------------

    async def async_sync(self, state: ARCsiState | None) -> None:
        """Keep the monitor running, a restart of the device stops it."""

        if state is None or not state.supported:
            return

        async with self._lock:
            now = self._hass.loop.time()
            target = self._get_target()
            if target is None:
                # Offline or on another node, no data is expected
                self._silent_since = now
                return
            if (
                self._started == target
                and state.enabled
                and state.mac == target.mac
                and now - self._result_time <= _TIMEOUT_RESULT
            ):
                return
            self._async_report_silence()
            if self._started == target:
                wait = min(_RETRY_MIN * 2**self._retries, _RETRY_MAX)
                if now - self._start_time < wait:
                    return
                self._retries += 1
            try:
                await self._async_start()
            except (AsusRouterError, OSError) as ex:
                _LOGGER.debug("Cannot start the CSI monitor: %s", ex)

    async def _async_open(self, target: ARCsiTarget) -> None:
        """Open the receiver on the set port or the next free one."""

        ports = range(self._port, self._port + _PORTS_TRIED)
        for port in ports:
            try:
                self._receiver = await async_create_receiver(
                    target.mac,
                    self._async_handle_motion,
                    port=port,
                    config=self._config,
                )
            except OSError:
                if port == ports[-1]:
                    raise
            else:
                self._port_used = port
                return

    async def _async_start(self) -> None:
        """Start the monitor for the selected target when it is there."""

        if self._closed or (target := self._get_target()) is None:
            return

        # A node uses another MAC for each of its radios
        if self._started is not None and self._started.mac != target.mac:
            await self._async_stop()
        if self._receiver is None:
            await self._async_open(target)
            self._silent_since = self._hass.loop.time()

        # Set before, a started monitor with a lost answer has to be stopped
        self._started = target
        self._start_time = self._hass.loop.time()
        result = (
            await self._config_entry.runtime_data.bridge.api.async_run_action(
                ARCsiStartAction(
                    target=target,
                    host=await _async_get_host(
                        self._hass, self._config_entry.data[CONF_HOST]
                    ),
                    port=self._port_used,
                )
            )
        )
        if not result:
            raise AsusRouterError("The CSI monitor did not start")

    async def _async_stop(self) -> None:
        """Stop the monitor and the receiver."""

        if self._receiver is not None:
            self._receiver.close()
            self._receiver = None
        self._motion = None
        ir.async_delete_issue(self._hass, DOMAIN, self._issue_id)
        if self._started is None:
            return

        self._started = None
        try:
            await self._config_entry.runtime_data.bridge.api.async_run_action(
                ARCsiStopAction()
            )
        except AsusRouterError as ex:
            _LOGGER.debug("Cannot stop the CSI monitor: %s", ex)

    async def async_close(self) -> None:
        """Stop the monitor, the target stays selected."""

        async with self._lock:
            # An open read must not start it again
            self._closed = True
            await self._async_stop()

    @callback
    def _async_report_silence(self) -> None:
        """Report a running monitor whose data does not arrive."""

        if (
            self._receiver is None
            or self._hass.loop.time() - self._silent_since < _TIMEOUT_REPORTED
        ):
            return

        ir.async_create_issue(
            self._hass,
            DOMAIN,
            self._issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="csi_no_data",
            translation_placeholders={"port": str(self._port_used)},
        )

    # ---------------------------
    # <-- Monitor
    # ---------------------------


async def async_load_csi(
    hass: HomeAssistant, config_entry: ARConfigEntry
) -> ARCsiMonitor:
    """Create the monitor of an entry with its saved settings."""

    monitor = ARCsiMonitor(hass, config_entry)
    await monitor.async_load()
    return monitor


async def async_remove_csi(hass: HomeAssistant, entry_id: str) -> None:
    """Remove the saved CSI settings."""

    await _get_store(hass, entry_id).async_remove()
