"""Tests for the CSI module."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter import AsusRouterError
from asusrouter.modules.aimesh import (
    ARAiMeshBackhaul,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshRole,
    ARAiMeshSourceUniversal,
    ARAiMeshTopology,
)
from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
    ARClientsSourceUniversal,
)
from asusrouter.modules.csi import (
    ARCsiMotion,
    ARCsiSourceUniversal,
    ARCsiStartAction,
    ARCsiState,
    ARCsiStopAction,
)
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress, MacAddress
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.asusrouter import csi
from custom_components.asusrouter.csi import (
    CSI_OFF,
    CSI_PORT,
    ARCsiData,
    ARCsiMonitor,
    async_load_csi,
    async_remove_csi,
)
from tests.helpers import ENTRY_ID, HOST

# The real function, the fixture replaces it
GET_HOST = csi._async_get_host

OWN = IpAddress.from_value("192.168.1.10")
LAMP = MacAddress.from_value("AA:BB:CC:DD:EE:11")
PLUG = MacAddress.from_value("AA:BB:CC:DD:EE:12")
NODE = MacAddress.from_value("AA:BB:CC:DD:EE:20")
NODE_STA = MacAddress.from_value("AA:BB:CC:DD:EE:21")
NODE_STA_2 = MacAddress.from_value("AA:BB:CC:DD:EE:22")
ROUTER = MacAddress.from_value("AA:BB:CC:DD:EE:01")

HOLD = 5
PORT = 30000
THRESHOLD = 0.02

MOTION = ARCsiMotion(motion=True, level=0.05, threshold=0.004)
QUIET = ARCsiMotion(motion=False, level=0.001, threshold=0.004)
STATE = ARCsiState(enabled=False)


@pytest.fixture
async def hass(tmp_path: Path) -> AsyncIterator[HomeAssistant]:
    """Create a Home Assistant instance with its own storage and time."""

    instance = HomeAssistant(str(tmp_path))
    loop = instance.loop
    instance.loop = Mock(wraps=loop, time=Mock(return_value=1000.0))
    yield instance
    instance.loop = loop
    await instance.async_stop(force=True)


@pytest.fixture(autouse=True)
def issues() -> Iterator[Mock]:
    """Mock the issue registry."""

    with patch.object(csi, "ir") as mock:
        yield mock


@pytest.fixture(autouse=True)
def receiver() -> Iterator[Mock]:
    """Mock the receiver and the address of Home Assistant."""

    with (
        patch.object(
            csi,
            "async_create_receiver",
            AsyncMock(side_effect=lambda *_, **__: Mock()),
        ) as mock,
        patch.object(csi, "_async_get_host", AsyncMock(return_value=OWN)),
    ):
        yield mock


def _client(mac: MacAddress, name: str | None) -> ARClient:
    """Create a client which can be a target."""

    return ARClient(
        mac=mac,
        online=True,
        name=name,
        connection=ARClientConnection(
            node=ROUTER, links=[ARClientLink(band=ARWiFiBand.BAND_2G1)]
        ),
    )


def _topology(sta: MacAddress = NODE_STA) -> ARAiMeshTopology:
    """Create a mesh with a wireless node."""

    node = ARAiMeshNode(
        mac=NODE,
        online=True,
        backhaul=ARAiMeshBackhaul(
            medium=ARAiMeshMedium.WIRELESS,
            mac_parent=ROUTER,
            band=ARWiFiBand.BAND_5G1,
            mac_sta=sta,
        ),
    )
    router = ARAiMeshNode(mac=ROUTER, online=True, role=ARAiMeshRole.ROUTER)
    return ARAiMeshTopology(nodes={ROUTER: router, NODE: node})


def _get_entry() -> Mock:
    """Create a config entry with two clients and a node."""

    entry = Mock(entry_id=ENTRY_ID, data={CONF_HOST: HOST})
    runtime_data = entry.runtime_data
    runtime_data.bridge.api.async_run_action = AsyncMock(return_value=True)
    runtime_data.bridge.get_node_naming = Mock(return_value=("Model", "Node"))
    runtime_data.coordinators = {
        ARAiMeshSourceUniversal: Mock(data=_topology()),
        ARClientsSourceUniversal: Mock(
            data={LAMP: _client(LAMP, "Lamp"), PLUG: _client(PLUG, None)}
        ),
        ARCsiSourceUniversal: Mock(data=ARCsiData(supported=True)),
    }
    return entry


async def _async_get_monitor(
    hass: HomeAssistant, name: str | None = None
) -> tuple[ARCsiMonitor, Mock]:
    """Create a monitor which knows its targets, with one selected."""

    entry = _get_entry()
    monitor = await async_load_csi(hass, entry)
    await monitor.async_sync(STATE)
    if name is not None:
        await monitor.async_select(name)
    return monitor, entry


def _get_actions(entry: Mock) -> list[type]:
    """Get the types of the actions run so far."""

    run = entry.runtime_data.bridge.api.async_run_action
    return [type(call.args[0]) for call in run.await_args_list]


def _pass_time(hass: HomeAssistant, seconds: float) -> None:
    """Let some time pass."""

    hass.loop.time.return_value += seconds  # type: ignore[attr-defined]


class TestData:
    """Tests for the data of the entities."""

    async def test_off(self, hass: HomeAssistant) -> None:
        """Test that nothing runs before a target is selected."""

        monitor, entry = await _async_get_monitor(hass)

        assert monitor.get_data(STATE) == ARCsiData(
            supported=True, names=(CSI_OFF, str(PLUG), "Lamp", "Node")
        )
        assert _get_actions(entry) == []

    @pytest.mark.parametrize("state", [None, ARCsiState()])
    async def test_not_supported(
        self, hass: HomeAssistant, state: ARCsiState | None
    ) -> None:
        """Test a device without the monitor."""

        monitor = await async_load_csi(hass, _get_entry())

        await monitor.async_sync(state)

        assert monitor.get_data(state) == ARCsiData()

    async def test_same_names(self, hass: HomeAssistant) -> None:
        """Test that targets with one name can be told apart."""

        entry = _get_entry()
        coordinators = entry.runtime_data.coordinators
        coordinators[ARClientsSourceUniversal].data = {
            LAMP: _client(LAMP, "Lamp"),
            PLUG: _client(PLUG, "Lamp"),
        }
        monitor = await async_load_csi(hass, entry)
        await monitor.async_sync(STATE)

        assert monitor.get_data(STATE).names == (
            CSI_OFF,
            f"Lamp ({LAMP})",
            f"Lamp ({PLUG})",
            "Node",
        )

    @pytest.mark.parametrize("missing", ["clients", "topology", "data"])
    async def test_missing_sources(
        self, hass: HomeAssistant, missing: str
    ) -> None:
        """Test the targets before everything was read."""

        entry = _get_entry()
        coordinators = entry.runtime_data.coordinators
        if missing == "clients":
            del coordinators[ARClientsSourceUniversal]
        elif missing == "topology":
            del coordinators[ARAiMeshSourceUniversal]
        else:
            coordinators[ARAiMeshSourceUniversal].data = None
        monitor = await async_load_csi(hass, entry)
        await monitor.async_sync(STATE)

        expected = ("Node",) if missing == "clients" else ()
        assert monitor.get_data(STATE).names == (CSI_OFF, *expected)


class TestSelect:
    """Tests for the selected target."""

    async def test_start_and_stop(
        self, hass: HomeAssistant, receiver: Mock
    ) -> None:
        """Test that a target is monitored until it is switched off."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")

        run = entry.runtime_data.bridge.api.async_run_action
        action = run.await_args.args[0]
        assert isinstance(action, ARCsiStartAction)
        assert action.target.mac == LAMP
        assert action.host == OWN
        assert action.port == receiver.call_args.kwargs["port"]
        assert monitor.get_data(STATE).name == "Lamp"
        opened = monitor._receiver
        assert isinstance(opened, Mock)

        await monitor.async_select(CSI_OFF)

        opened.close.assert_called_once_with()
        assert _get_actions(entry) == [ARCsiStartAction, ARCsiStopAction]
        assert monitor.get_data(STATE).name == CSI_OFF

    async def test_saved(self, hass: HomeAssistant) -> None:
        """Test that the settings are kept until the entry is removed."""

        monitor, _ = await _async_get_monitor(hass, "Lamp")
        await monitor.async_configure(hold=HOLD)
        await monitor.async_configure(threshold=THRESHOLD)

        loaded, entry = await _async_get_monitor(hass)
        data = loaded.get_data(STATE)
        assert data.name == "Lamp"
        assert data.config.hold == HOLD
        assert data.config.threshold == THRESHOLD
        assert _get_actions(entry) == [ARCsiStartAction]

        await async_remove_csi(hass, ENTRY_ID)
        removed, _ = await _async_get_monitor(hass)
        assert removed.get_data(STATE).name == CSI_OFF

    async def test_name_at_start(self, hass: HomeAssistant) -> None:
        """Test that the target has its name before the clients are read."""

        await _async_get_monitor(hass, "Lamp")

        entry = _get_entry()
        entry.runtime_data.coordinators = {}
        monitor = await async_load_csi(hass, entry)
        await monitor.async_sync(STATE)

        data = monitor.get_data(STATE)
        assert data.name == "Lamp"
        assert data.names == (CSI_OFF, "Lamp")

    @pytest.mark.parametrize(
        "outcome", [{"return_value": False}, {"side_effect": AsusRouterError}]
    )
    async def test_start_failed(
        self, hass: HomeAssistant, outcome: dict[str, Any]
    ) -> None:
        """Test that a failed start is shown, but the target stays."""

        monitor, entry = await _async_get_monitor(hass)
        entry.runtime_data.bridge.api.async_run_action = AsyncMock(**outcome)

        with pytest.raises(HomeAssistantError):
            await monitor.async_select("Lamp")
        assert monitor.get_data(STATE).name == "Lamp"

        # A poll tries again without an error, and so does the stop
        _pass_time(hass, 30)
        await monitor.async_sync(STATE)
        await monitor.async_close()

    async def test_ports(self, hass: HomeAssistant, receiver: Mock) -> None:
        """Test that the next free port is used."""

        monitor, entry = await _async_get_monitor(hass)
        receiver.side_effect = [OSError, Mock()]
        await monitor.async_select("Lamp")
        run = entry.runtime_data.bridge.api.async_run_action
        assert run.await_args.args[0].port == CSI_PORT + 1

        receiver.side_effect = OSError
        with pytest.raises(HomeAssistantError):
            await monitor.async_select("Node")

    async def test_set_port(self, hass: HomeAssistant, receiver: Mock) -> None:
        """Test that the data is sent to the new port at once."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")

        await monitor.async_set_port(PORT)

        assert receiver.call_args.kwargs["port"] == PORT
        assert _get_actions(entry) == [
            ARCsiStartAction,
            ARCsiStopAction,
            ARCsiStartAction,
        ]
        run = entry.runtime_data.bridge.api.async_run_action
        assert run.await_args.args[0].port == PORT
        loaded, _ = await _async_get_monitor(hass)
        assert loaded.get_data(STATE).port == PORT

    async def test_configure(self, hass: HomeAssistant) -> None:
        """Test that the settings are changed while receiving."""

        monitor, _ = await _async_get_monitor(hass, "Lamp")
        opened = monitor._receiver
        assert isinstance(opened, Mock)

        await monitor.async_configure(threshold=THRESHOLD)

        config = opened.configure.call_args.args[0]
        assert config.threshold == THRESHOLD
        assert monitor.get_data(STATE).config is config


class TestMotion:
    """Tests for the results."""

    async def test_shown(self, hass: HomeAssistant) -> None:
        """Test that changes are shown at once, the level less often."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")
        coordinator = entry.runtime_data.coordinators[ARCsiSourceUniversal]
        coordinator.async_update_listeners.reset_mock()

        for wait, result, shown in (
            (0, QUIET, 1),
            (0, QUIET, 1),
            (0, MOTION, 2),
            (5, MOTION, 3),
        ):
            _pass_time(hass, wait)
            monitor._async_handle_motion(result)
            assert coordinator.async_update_listeners.call_count == shown
        assert coordinator.data.motion == MOTION

    async def test_old_results(self, hass: HomeAssistant) -> None:
        """Test that old results are not shown."""

        monitor, _ = await _async_get_monitor(hass, "Lamp")
        monitor._async_handle_motion(MOTION)
        assert monitor.get_data(STATE).motion == MOTION

        _pass_time(hass, 20)
        assert monitor.get_data(STATE).motion is None

    async def test_not_shown_before_setup(self, hass: HomeAssistant) -> None:
        """Test a change before the coordinator is there."""

        monitor, entry = await _async_get_monitor(hass)
        entry.runtime_data.coordinators = {}

        await monitor.async_configure(hold=HOLD)

        assert monitor.get_data(STATE).config.hold == HOLD


class TestSync:
    """Tests for keeping the monitor running."""

    async def test_running(self, hass: HomeAssistant) -> None:
        """Test that a running monitor is left alone."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")
        monitor._async_handle_motion(QUIET)

        await monitor.async_sync(ARCsiState(enabled=True, mac=LAMP))
        assert _get_actions(entry) == [ARCsiStartAction]

        # Disabled, for example by a restart of the device
        _pass_time(hass, 30)
        await monitor.async_sync(replace(STATE, mac=LAMP))
        assert _get_actions(entry) == [ARCsiStartAction] * 2

    async def test_offline(self, hass: HomeAssistant, issues: Mock) -> None:
        """Test that a missing target stays selected without an issue."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")
        clients = entry.runtime_data.coordinators[ARClientsSourceUniversal]
        clients.data = {}
        _pass_time(hass, 100)

        await monitor.async_sync(STATE)

        assert _get_actions(entry) == [ARCsiStartAction]
        assert monitor.get_data(STATE).name == "Lamp"
        assert "Lamp" in monitor.get_data(STATE).names
        issues.async_create_issue.assert_not_called()

    async def test_node_changes_radio(
        self, hass: HomeAssistant, receiver: Mock
    ) -> None:
        """Test that the new MAC of a node is followed."""

        monitor, entry = await _async_get_monitor(hass, "Node")
        assert receiver.call_args.args[0] == NODE_STA
        topology = entry.runtime_data.coordinators[ARAiMeshSourceUniversal]
        topology.data = _topology(NODE_STA_2)

        await monitor.async_sync(ARCsiState(enabled=True, mac=NODE_STA))

        assert receiver.call_args.args[0] == NODE_STA_2
        assert _get_actions(entry) == [
            ARCsiStartAction,
            ARCsiStopAction,
            ARCsiStartAction,
        ]

    async def test_silence(self, hass: HomeAssistant, issues: Mock) -> None:
        """Test that missing data is reported, and the report removed."""

        monitor, _ = await _async_get_monitor(hass, "Lamp")
        await monitor.async_sync(STATE)
        issues.async_create_issue.assert_not_called()

        _pass_time(hass, 60)
        await monitor.async_sync(STATE)
        placeholders = issues.async_create_issue.call_args.kwargs[
            "translation_placeholders"
        ]
        assert placeholders == {"port": str(CSI_PORT)}

        issues.async_delete_issue.reset_mock()
        monitor._async_handle_motion(QUIET)
        issues.async_delete_issue.assert_called_once()

    async def test_close(self, hass: HomeAssistant) -> None:
        """Test that closing stops the monitor once and keeps the target."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")

        await monitor.async_close()
        await monitor.async_close()

        # A read which was open during the unload
        await monitor.async_sync(STATE)

        assert _get_actions(entry) == [ARCsiStartAction, ARCsiStopAction]
        assert monitor.get_data(STATE).name == "Lamp"

    async def test_retries(self, hass: HomeAssistant) -> None:
        """Test that a silent monitor is started less and less often."""

        monitor, entry = await _async_get_monitor(hass, "Lamp")

        async def poll(minutes: int) -> int:
            before = len(_get_actions(entry))
            for _ in range(minutes * 2):
                _pass_time(hass, 30)
                await monitor.async_sync(ARCsiState(enabled=True, mac=LAMP))
            return len(_get_actions(entry)) - before

        assert await poll(30) < 10  # noqa: PLR2004
        assert await poll(60) == 6  # noqa: PLR2004

        # Data starts the count again
        monitor._async_handle_motion(QUIET)
        assert await poll(1) == 1


@pytest.mark.parametrize(
    ("own", "prefix", "internal", "expected"),
    [
        ("192.168.1.10", 24, None, "192.168.1.10"),
        ("192.168.1.10", 24, "http://192.168.1.20:8123", "192.168.1.10"),
        # The same network, although the third number differs
        ("192.168.8.10", 20, "http://192.168.1.20:8123", "192.168.8.10"),
        ("172.19.0.2", 16, "http://192.168.1.20:8123", "192.168.1.20"),
        ("172.19.0.2", 16, "http://ha.local:8123", "172.19.0.2"),
        ("172.19.0.2", 16, None, "172.19.0.2"),
    ],
)
async def test_get_host(
    own: str, prefix: int, internal: str | None, expected: str
) -> None:
    """Test the address the device sends to."""

    hass = Mock()
    hass.config.internal_url = internal
    hass.loop.getaddrinfo = AsyncMock(
        return_value=[(None, None, None, "", (HOST, 0))]
    )
    adapter = {"ipv4": [{"address": own, "network_prefix": prefix}]}

    with patch.multiple(
        csi.network,
        async_get_adapters=AsyncMock(return_value=[adapter]),
        async_get_source_ip=AsyncMock(return_value=own),
    ):
        host = await GET_HOST(hass, "router.local")

    assert host == IpAddress.from_value(expected)
