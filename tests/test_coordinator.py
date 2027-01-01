"""Tests for the coordinator module."""

from __future__ import annotations

from datetime import timedelta
import re
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter import AsusRouterError
from asusrouter.error import AsusRouterConnectionError, AsusRouterTimeoutError
from asusrouter.modules.ai import (
    ARAIBoardRefreshAction,
    ARAIBoardSourceUniversal,
    ARAIBoardState,
)
from asusrouter.modules.aimesh import (
    ARAiMeshNode,
    ARAiMeshSourceUniversal,
    ARAiMeshTopology,
)
from asusrouter.modules.clients import (
    ARClientsCount,
    ARClientsCountSourceUniversal,
)
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.csi import ARCsiSourceUniversal, ARCsiState
from asusrouter.modules.speedtest import (
    ARSpeedTestError,
    ARSpeedTestResult,
    ARSpeedTestSourceUniversal,
)
from asusrouter.modules.system_status import (
    ARSystemStatusSource,
    ARSystemStatusSourceUniversal,
)
from asusrouter.modules.traffic import ARTrafficSource, ARTrafficType
from asusrouter.tools.identifiers import MacAddress
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    UpdateFailed,
    UpdateFailedUnreachable,
)
import pytest

from custom_components.asusrouter import ARRuntimeData
from custom_components.asusrouter.const import UPDATE_INTERVAL
from custom_components.asusrouter.coordinator import (
    ARAIBoardCoordinator,
    ARClientsCountCoordinator,
    ARCoordinator,
    ARCsiCoordinator,
    ARSpeedTestCoordinator,
    ARStateCoordinator,
    ARTopologyCoordinator,
    ARTrafficCoordinator,
    async_setup_coordinators,
    get_sources,
    is_present,
)
from tests.helpers import DEVICE_DATA, access_error

COUNT = 3
SOURCE = ARSystemStatusSourceUniversal
OTHER_SOURCE = ARSystemStatusSource(target="aa:bb:cc:dd:ee:02")
NODE_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:03")
OTHER_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:04")


def _get_entry(
    content: Any = None,
    side_effect: Any = None,
    mesh: frozenset[MacAddress] = frozenset(),
    nodes: list[MacAddress] | None = None,
) -> Mock:
    """Create a config entry with a bridge mocked."""

    bridge = Mock(installing=False)
    bridge.async_fetch = AsyncMock(
        return_value=content, side_effect=side_effect
    )

    entry = Mock()
    entry.runtime_data = ARRuntimeData(
        csi=Mock(async_sync=AsyncMock()),
        wired_total=Mock(async_save_changes=AsyncMock()),
        bridge=bridge,
        mesh=mesh,
        nodes=nodes or [],
    )

    return entry


def _get_coordinator(entry: Mock) -> ARStateCoordinator:
    """Create a coordinator of the test source."""

    return ARStateCoordinator(Mock(), entry, SOURCE)


def _get_topology(*macs: MacAddress) -> ARAiMeshTopology:
    """Create a topology of the given nodes."""

    return ARAiMeshTopology(nodes={mac: ARAiMeshNode(mac=mac) for mac in macs})


# ---------------------------
# UPDATE -->
# ---------------------------


def test_coordinator_init() -> None:
    """Test that the coordinator is named after and polls its source."""

    coordinator = _get_coordinator(_get_entry())

    assert coordinator.name == f"asusrouter {SOURCE}"
    assert coordinator.update_interval == UPDATE_INTERVAL
    assert coordinator.always_update is False


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ({"key": "value"}, {"key": "value"}),
        # No fresh data
        (None, {}),
    ],
)
async def test_update_data(content: Any, expected: dict[Any, Any]) -> None:
    """Test that the coordinator keeps the content of its source."""

    entry = _get_entry(content=content)
    coordinator = _get_coordinator(entry)

    assert await coordinator._async_update_data() == expected

    entry.runtime_data.bridge.async_fetch.assert_awaited_once_with(SOURCE)


async def test_update_data_failed() -> None:
    """Test that a failed fetch is reported with its cause."""

    coordinator = _get_coordinator(
        _get_entry(side_effect=AsusRouterError("Device timed out"))
    )

    with pytest.raises(
        UpdateFailed, match=re.escape(f"`{SOURCE}`: Device timed out")
    ):
        await coordinator._async_update_data()


async def test_update_data_installing() -> None:
    """Test that a device installing a firmware is not read."""

    entry = _get_entry()
    entry.runtime_data.bridge.installing = True

    with pytest.raises(UpdateFailedUnreachable):
        await _get_coordinator(entry)._async_update_data()

    entry.runtime_data.bridge.async_fetch.assert_not_awaited()
    assert not entry.runtime_data.unreachable


async def test_update_data_installing_open_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a read cut by the installation is not logged."""

    entry = _get_entry()
    bridge = entry.runtime_data.bridge

    async def _cut(_: Any) -> None:
        """Start the installation while the read is open."""

        bridge.installing = True
        raise AsusRouterConnectionError("Cut")

    bridge.async_fetch.side_effect = _cut

    with pytest.raises(UpdateFailedUnreachable):
        await _get_coordinator(entry)._async_update_data()

    assert not caplog.records
    assert not entry.runtime_data.unreachable


async def test_update_data_unreachable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that an unreachable device is logged once for all its sources."""

    entry = _get_entry()
    fetch = entry.runtime_data.bridge.async_fetch
    coordinators = [
        ARStateCoordinator(Mock(), entry, source)
        for source in (SOURCE, OTHER_SOURCE)
    ]

    async def _outage() -> None:
        """Fail every coordinator."""

        fetch.side_effect = [
            AsusRouterConnectionError("Refused"),
            AsusRouterTimeoutError("Timeout"),
        ]
        for coordinator in coordinators:
            with pytest.raises(UpdateFailedUnreachable):
                await coordinator._async_update_data()

    await _outage()
    assert len(caplog.records) == 1
    assert "Refused" in caplog.text

    fetch.side_effect = None
    for coordinator in coordinators:
        await coordinator._async_update_data()
    assert not entry.runtime_data.unreachable

    # The next outage is a new one
    await _outage()
    assert len(caplog.records) == len(coordinators)


async def test_update_data_wrong_credentials() -> None:
    """Test that refused credentials ask the user instead of retrying."""

    coordinator = _get_coordinator(
        _get_entry(side_effect=access_error(ARAccessError.CREDENTIALS))
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


def _get_topology_coordinator() -> ARTopologyCoordinator:
    """Create a coordinator of the AiMesh topology."""

    return ARTopologyCoordinator(Mock(), _get_entry(), ARAiMeshSourceUniversal)


def test_topology_content() -> None:
    """Test that a fetched topology becomes the data."""

    topology = _get_topology(NODE_MAC)

    assert _get_topology_coordinator()._get_content(topology) is topology


@pytest.mark.parametrize("content", [_get_topology(), None, {}])
def test_topology_content_failed(content: Any) -> None:
    """Test that a read with no topology fails the update."""

    with pytest.raises(UpdateFailed):
        _get_topology_coordinator()._get_content(content)


def test_state_get_device() -> None:
    """Test that the state of a device is read by its MAC."""

    coordinator = _get_coordinator(_get_entry())
    coordinator.data = {NODE_MAC: DEVICE_DATA}

    assert coordinator.get_device(NODE_MAC) is DEVICE_DATA
    assert coordinator.get_device(OTHER_MAC) is None


def test_topology_get_device() -> None:
    """Test that the AiMesh node of a device is read by its MAC."""

    coordinator = _get_topology_coordinator()
    coordinator.data = _get_topology(NODE_MAC)

    assert coordinator.get_device(NODE_MAC) is coordinator.data.nodes[NODE_MAC]
    assert coordinator.get_device(OTHER_MAC) is None


def _get_count_coordinator() -> ARClientsCountCoordinator:
    """Get a clients count coordinator."""

    return ARClientsCountCoordinator(
        Mock(), _get_entry(), ARClientsCountSourceUniversal
    )


def test_count_content() -> None:
    """Test that the fetched counts are the coordinator data."""

    counts = ARClientsCount(nodes={NODE_MAC: COUNT})

    assert _get_count_coordinator()._get_content(counts) is counts


@pytest.mark.parametrize("content", [None, {}])
def test_count_content_empty(content: Any) -> None:
    """Test that a read with no counts reports no node."""

    assert _get_count_coordinator()._get_content(content) == ARClientsCount()


def test_count_get_device() -> None:
    """Test that the count of a device is read by its MAC."""

    coordinator = _get_count_coordinator()
    coordinator.data = ARClientsCount(nodes={NODE_MAC: COUNT})

    assert coordinator.get_device(NODE_MAC) == COUNT
    assert coordinator.get_device(OTHER_MAC) is None


@pytest.mark.parametrize(
    "content",
    [
        None,
        # A run is open
        ARSpeedTestResult(),
        ARSpeedTestResult(error=ARSpeedTestError.QUOTA_EXCEEDED),
    ],
)
@pytest.mark.parametrize("last", [None, ARSpeedTestResult(result_id="old")])
def test_speedtest_content_kept(
    content: Any, last: ARSpeedTestResult | None
) -> None:
    """Test that a read without a result keeps the last one."""

    coordinator = ARSpeedTestCoordinator(
        Mock(), _get_entry(), ARSpeedTestSourceUniversal
    )
    if last is not None:
        coordinator.data = last  # type: ignore[assignment]

    assert coordinator._get_content(content) == (last or ARSpeedTestResult())


def test_speedtest_content() -> None:
    """Test that a new result replaces the last one."""

    result = ARSpeedTestResult(result_id="new")
    coordinator = ARSpeedTestCoordinator(
        Mock(), _get_entry(), ARSpeedTestSourceUniversal
    )

    assert coordinator._get_content(result) is result


async def test_traffic_saves_wired_total() -> None:
    """Test that every read of the traffic saves a changed wired total."""

    content: dict[Any, Any] = {ARTrafficType.WIRED: {}}
    entry = _get_entry(content)
    coordinator = ARTrafficCoordinator(Mock(), entry, ARTrafficSource())
    coordinator.config_entry = entry

    assert await coordinator._async_update_data() == content
    save_changes = entry.runtime_data.wired_total.async_save_changes
    save_changes.assert_awaited_once_with()


# ---------------------------
# <-- UPDATE
# ---------------------------

# ---------------------------
# SETUP COORDINATORS -->
# ---------------------------


def _get_description(**kwargs: Any) -> Mock:
    """Create a description of the test source on the device only."""

    return Mock(
        **{
            "source": SOURCE,
            "on_demand": False,
            "on_device": True,
            "node_source": None,
            "covers_mesh": False,
            "present_fn": None,
            **kwargs,
        }
    )


async def _async_setup(
    entry: Mock, descriptions: list[Mock]
) -> tuple[dict[Any, ARCoordinator[Any]], AsyncMock]:
    """Set up the coordinators with every refresh mocked."""

    with patch.object(ARCoordinator, "async_refresh", AsyncMock()) as refresh:
        coordinators = await async_setup_coordinators(
            Mock(), entry, descriptions
        )

    return coordinators, refresh


async def test_setup_coordinators() -> None:
    """Test that every source gets one coordinator."""

    coordinators, refresh = await _async_setup(
        _get_entry(),
        [
            _get_description(),
            _get_description(),
            _get_description(source=OTHER_SOURCE),
        ],
    )

    assert list(coordinators) == [SOURCE, OTHER_SOURCE]
    assert refresh.await_count == len(coordinators)


async def test_setup_coordinators_nodes() -> None:
    """Test that the nodes served through the entry get coordinators."""

    coordinators, refresh = await _async_setup(
        _get_entry(mesh=frozenset({NODE_MAC, OTHER_MAC}), nodes=[NODE_MAC]),
        [
            _get_description(node_source=ARSystemStatusSource),
            # Available on the router only
            _get_description(source=OTHER_SOURCE),
        ],
    )

    # The node another entry serves gets no coordinator here
    assert list(coordinators) == [
        SOURCE,
        ARSystemStatusSource(target=NODE_MAC),
        OTHER_SOURCE,
    ]
    assert refresh.await_count == len(coordinators)


async def test_setup_coordinators_present() -> None:
    """Test that a source without entities on any device is not set up."""

    entry = _get_entry(mesh=frozenset({NODE_MAC, OTHER_MAC}), nodes=[NODE_MAC])
    present_fn = Mock(side_effect=lambda _, mac: mac == NODE_MAC)

    coordinators, _ = await _async_setup(
        entry,
        [
            _get_description(
                node_source=ARSystemStatusSource, present_fn=present_fn
            )
        ],
    )

    assert list(coordinators) == [ARSystemStatusSource(target=NODE_MAC)]
    present_fn.assert_any_call(
        entry.runtime_data, entry.runtime_data.bridge.identity.mac
    )


@pytest.mark.parametrize(
    ("present", "expected"), [(None, True), (True, True), (False, False)]
)
def test_is_present(present: bool | None, expected: bool) -> None:
    """Test that an entity is present unless its check says otherwise."""

    description = Mock(
        present_fn=None if present is None else Mock(return_value=present)
    )

    assert is_present(Mock(), description, NODE_MAC) is expected


@pytest.mark.parametrize(
    ("on_device", "node_source", "present_fn", "expected"),
    [
        (True, None, None, [(SOURCE, NODE_MAC)]),
        (False, None, None, []),
        (
            True,
            ARSystemStatusSource,
            None,
            [
                (SOURCE, NODE_MAC),
                (ARSystemStatusSource(target=OTHER_MAC), OTHER_MAC),
            ],
        ),
        (
            False,
            ARSystemStatusSource,
            None,
            [(ARSystemStatusSource(target=OTHER_MAC), OTHER_MAC)],
        ),
        # Only the devices with the entity are read
        (
            True,
            ARSystemStatusSource,
            lambda _, mac: mac == OTHER_MAC,
            [(ARSystemStatusSource(target=OTHER_MAC), OTHER_MAC)],
        ),
    ],
)
def test_get_sources(
    on_device: bool, node_source: Any, present_fn: Any, expected: list[Any]
) -> None:
    """Test that the device and its nodes are read from their sources."""

    entry = _get_entry(nodes=[OTHER_MAC])
    description = _get_description(
        on_device=on_device, node_source=node_source, present_fn=present_fn
    )

    assert get_sources(entry.runtime_data, description, NODE_MAC) == expected


async def test_setup_coordinators_without_mac() -> None:
    """Test that a device without a MAC gets no coordinators."""

    entry = _get_entry()
    entry.runtime_data.bridge.identity.mac = None

    coordinators, refresh = await _async_setup(entry, [_get_description()])

    assert coordinators == {}
    refresh.assert_not_awaited()


async def test_setup_coordinators_on_demand() -> None:
    """Test that a source read only on demand is not read at setup."""

    descriptions = [
        _get_description(on_demand=True),
        # Shared with a description read at setup
        _get_description(source=OTHER_SOURCE, on_demand=True),
        _get_description(source=OTHER_SOURCE),
    ]
    refreshed: list[ARCoordinator[Any]] = []

    async def _refresh(coordinator: ARCoordinator[Any]) -> None:
        """Record the refreshed coordinator."""

        refreshed.append(coordinator)
        coordinator.last_exception = None

    with patch.object(ARCoordinator, "async_refresh", _refresh):
        coordinators = await async_setup_coordinators(
            Mock(), _get_entry(), descriptions
        )

    assert list(coordinators) == [SOURCE, OTHER_SOURCE]
    assert refreshed == [coordinators[OTHER_SOURCE]]


async def test_setup_coordinators_mesh() -> None:
    """Test that a source of the whole mesh serves every node."""

    coordinators, _ = await _async_setup(
        _get_entry(mesh=frozenset({NODE_MAC}), nodes=[]),
        [_get_description(node_source=ARSystemStatusSource, covers_mesh=True)],
    )

    assert ARSystemStatusSource(target=NODE_MAC) in coordinators


async def test_setup_coordinators_topology() -> None:
    """Test that the AiMesh topology gets its own coordinator type."""

    coordinators, _ = await _async_setup(
        _get_entry(),
        [
            _get_description(),
            _get_description(source=ARAiMeshSourceUniversal),
        ],
    )

    assert isinstance(coordinators[SOURCE], ARStateCoordinator)
    assert isinstance(
        coordinators[ARAiMeshSourceUniversal], ARTopologyCoordinator
    )


async def test_setup_coordinators_count() -> None:
    """Test that the clients counts get their own coordinator type."""

    coordinators, _ = await _async_setup(
        _get_entry(),
        [_get_description(source=ARClientsCountSourceUniversal)],
    )

    assert isinstance(
        coordinators[ARClientsCountSourceUniversal], ARClientsCountCoordinator
    )


@pytest.mark.parametrize(
    ("exception", "raised"),
    [
        # Only the entities of the failed source are left unavailable
        (UpdateFailed(), False),
        (ConfigEntryAuthFailed(), True),
    ],
)
async def test_setup_coordinators_failed(
    exception: Exception, raised: bool
) -> None:
    """Test that only refused credentials fail the setup."""

    descriptions = [_get_description(), _get_description(source=OTHER_SOURCE)]
    refreshed: list[ARCoordinator[Any]] = []

    async def _refresh(coordinator: ARCoordinator[Any]) -> None:
        """Fail the refresh of the other source only."""

        refreshed.append(coordinator)
        coordinator.last_exception = (
            exception if coordinator.name.endswith(str(OTHER_SOURCE)) else None
        )

    with patch.object(ARCoordinator, "async_refresh", _refresh):
        if raised:
            with pytest.raises(type(exception)):
                await async_setup_coordinators(
                    Mock(), _get_entry(), descriptions
                )
        else:
            await async_setup_coordinators(Mock(), _get_entry(), descriptions)

    # Every refresh runs to the end, none is left behind
    assert len(refreshed) == len(descriptions)


# ---------------------------
# <-- SETUP COORDINATORS
# ---------------------------


@pytest.mark.parametrize("content", [ARCsiState(enabled=True), None])
async def test_csi_sync(content: ARCsiState | None) -> None:
    """Test that the monitor is kept running and gives the data."""

    entry = _get_entry(content)
    csi = entry.runtime_data.csi
    coordinator = ARCsiCoordinator(Mock(), entry, ARCsiSourceUniversal)

    assert await coordinator._async_update_data() is csi.get_data.return_value
    csi.async_sync.assert_awaited_once_with(content)
    csi.get_data.assert_called_once_with(content)


async def test_csi_reads_again_after_setup() -> None:
    """Test that the targets are looked up right after the setup."""

    entry = _get_entry(ARCsiState(enabled=False))
    coordinator = ARCsiCoordinator(Mock(), entry, ARCsiSourceUniversal)

    await coordinator._async_update_data()
    assert coordinator.update_interval is not None
    assert coordinator.update_interval < UPDATE_INTERVAL

    entry.runtime_data.coordinators = {ARCsiSourceUniversal: coordinator}
    await coordinator._async_update_data()
    assert coordinator.update_interval == UPDATE_INTERVAL


def _get_ai_board(
    content: Any,
) -> tuple[ARAIBoardCoordinator, AsyncMock, Mock]:
    """Create the coordinator of the AI board, its actions and the clock."""

    entry = _get_entry(content)
    run_action = AsyncMock()
    entry.runtime_data.bridge.api.async_run_action = run_action
    clock = Mock(return_value=0)
    hass = Mock()
    hass.loop.time = clock
    coordinator = ARAIBoardCoordinator(hass, entry, ARAIBoardSourceUniversal)
    return coordinator, run_action, clock


@pytest.mark.parametrize("last", [True, False, None])
async def test_ai_board_no_answer(last: bool | None) -> None:
    """Test that only a third missing answer means offline."""

    content = ARAIBoardState(online=None, firmware="1.0")
    kept = ARAIBoardState(online=last, firmware="1.0")
    coordinator, run_action, clock = _get_ai_board(content)
    data: Any = kept
    coordinator.data = data

    # Time, online, number of the requests sent, whether read again soon
    for now, online, asked, soon in (
        # Never asked before
        (0, last, 1, True),
        # Too early for the answer
        (2, last, 1, True),
        # Can be a request of the web panel
        (10, last, 1, True),
        (20, last, 2, True),
        (30, False, 3, False),
        (60, False, 4, False),
    ):
        clock.return_value = now
        result: Any = await coordinator._async_update_data()

        assert result == ARAIBoardState(online=online, firmware="1.0")
        assert run_action.await_count == asked
        assert (coordinator.update_interval != UPDATE_INTERVAL) is soon
    run_action.assert_awaited_with(ARAIBoardRefreshAction())


async def test_ai_board_first_read() -> None:
    """Test that the state stays unknown before the first answer."""

    content = ARAIBoardState(online=None)
    coordinator, run_action, _ = _get_ai_board(content)

    assert await coordinator._async_update_data() == content
    run_action.assert_awaited_once()


async def test_ai_board_answer() -> None:
    """Test that an answer ends the count of the missing ones."""

    coordinator, run_action, clock = _get_ai_board(ARAIBoardState(online=True))
    fetch: Any = coordinator.config_entry.runtime_data.bridge.async_fetch
    data: Any = ARAIBoardState(online=True)
    coordinator.data = data
    results = []

    for now, online in enumerate((True, None, None, True, None, None)):
        clock.return_value = now * 10
        fetch.return_value = ARAIBoardState(online=online)
        result: Any = await coordinator._async_update_data()
        results.append(result.online)

    assert all(results)
    # Not at the first missing answer of each row
    assert run_action.await_count == 4  # noqa: PLR2004


@pytest.mark.parametrize("last", [ARAIBoardState(online=True), None])
async def test_ai_board_installing(last: ARAIBoardState | None) -> None:
    """Test that the board is not asked while it installs something."""

    content = ARAIBoardState(installing=True)
    coordinator, run_action, clock = _get_ai_board(content)
    data: Any = last
    coordinator.data = data

    for now in (0, 3599):
        clock.return_value = now
        result: Any = await coordinator._async_update_data()
        assert result.online is (last.online if last else None)
    assert coordinator.update_interval == timedelta(seconds=5)
    run_action.assert_not_awaited()

    # A stuck installation does not stop the refresh forever
    clock.return_value = 3600
    await coordinator._async_update_data()
    assert coordinator.update_interval == UPDATE_INTERVAL
    run_action.assert_awaited_once_with(ARAIBoardRefreshAction())


async def test_ai_board_installed() -> None:
    """Test that the web panel can read the result of an installation."""

    coordinator, run_action, _ = _get_ai_board(ARAIBoardState(installing=True))
    fetch: Any = coordinator.config_entry.runtime_data.bridge.async_fetch
    await coordinator._async_update_data()

    fetch.return_value = ARAIBoardState(online=True)
    await coordinator._async_update_data()
    assert coordinator.update_interval != UPDATE_INTERVAL
    run_action.assert_not_awaited()

    await coordinator._async_update_data()
    run_action.assert_awaited_once_with(ARAIBoardRefreshAction())


async def test_ai_board_refresh_failed() -> None:
    """Test that a failed refresh keeps the data."""

    content = ARAIBoardState(online=True)
    coordinator, run_action, _ = _get_ai_board(content)
    run_action.side_effect = AsusRouterError("Refused")

    assert await coordinator._async_update_data() == content


async def test_ai_board_no_data() -> None:
    """Test that nothing is asked without a state."""

    coordinator, run_action, _ = _get_ai_board(None)

    assert await coordinator._async_update_data() == {}
    run_action.assert_not_awaited()
