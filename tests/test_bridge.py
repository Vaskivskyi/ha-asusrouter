"""Tests for the bridge module."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter import AsusRouter, AsusRouterError
from asusrouter.const import DEFAULT_IDENTITY_BRAND
from asusrouter.error import AsusRouterTimeoutError
from asusrouter.modules.aimesh import (
    ARAiMeshNode,
    ARAiMeshRole,
    ARAiMeshTopology,
)
from asusrouter.modules.common.device import AROperationMode
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.firmware import ARFirmwareSourceUniversal
from asusrouter.modules.firmware.version import ARFirmware
from asusrouter.modules.support import ARSupportType
from asusrouter.modules.traffic import (
    ARTrafficInterfaceSource,
    ARTrafficType,
    ARTrafficWiredTotal,
)
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import Serial
from asusrouter.tools.identifiers.mac import MacAddress
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SSL,
    CONF_USERNAME,
)
from homeassistant.helpers.device_registry import DeviceInfo
import pytest

from custom_components.asusrouter.bridge import API_CONFIG, ARBridge
from custom_components.asusrouter.const import (
    CONF_DEFAULT_PORT,
    DEFAULT_IDENTITY_NAME,
    DOMAIN,
)
from tests.helpers import HOST, SERIAL

# Any two different sources
SOURCE = ARTrafficInterfaceSource()
OTHER_SOURCE = ARFirmwareSourceUniversal

CONFIGS: dict[str, Any] = {
    CONF_HOST: HOST,
    CONF_USERNAME: "user",
    CONF_PASSWORD: "password",
    CONF_SSL: True,
}

MAC = MacAddress("AA:BB:CC:DD:EE:FF")
# The library normalises the MAC, and format_mac keeps that form
MAC_FORMATTED = str(MAC)
WEBPANEL = "https://192.168.1.1:8443"

FIRMWARE = ARFirmware((3, 0, 0, 4), 388, 1, 0)
FIRMWARE_STRING = "3.0.0.4.388.1_0"

NODE_MAC = MacAddress("AA:BB:CC:DD:EE:01")
OTHER_NODE_MAC = MacAddress("AA:BB:CC:DD:EE:02")
ROOT_MAC = MacAddress("AA:BB:CC:DD:EE:03")
VIA_DEVICE_ID = "router_device_id"


def _get_node(
    mac: MacAddress = NODE_MAC,
    role: ARAiMeshRole = ARAiMeshRole.NODE,
    alias: str | MacAddress | None = None,
    model: str | None = "Node",
) -> ARAiMeshNode:
    """Create an AiMesh node as the library reports it."""

    return ARAiMeshNode(mac=mac, alias=alias, model=model, role=role)


def _get_identity(
    mac: MacAddress | None = MAC,
    serial: str | None = SERIAL,
    model: str | None = "Model",
    firmware: ARFirmware | None = None,
    mode: AROperationMode | None = None,
) -> ARDeviceIdentity:
    """Create a device identity as the library reports it."""

    identity = ARDeviceIdentity()
    identity._brand = "Brand"
    identity._firmware = firmware if firmware else ARFirmware()
    identity._mac = mac
    identity._model = model
    identity._model_original = "MODEL_ORIGINAL"
    identity._serial = Serial.from_value_safe(serial)
    identity._support = {ARSupportType.AIMESH: True}
    if mode is not None:
        identity._operation_mode = mode

    return identity


def _get_bridge(
    identity: ARDeviceIdentity | None = None,
    configs: dict[str, Any] | None = None,
) -> ARBridge:
    """Create a bridge with the library API replaced by a mock."""

    with (
        patch(
            "custom_components.asusrouter.bridge.async_create_clientsession",
            Mock(),
        ),
        patch("custom_components.asusrouter.bridge.aiohttp.CookieJar"),
        patch.object(ARBridge, "_get_api", Mock(spec=AsusRouter)),
    ):
        bridge = ARBridge(Mock(), configs if configs else CONFIGS)

    bridge._api = Mock(
        async_connect=AsyncMock(),
        async_close=AsyncMock(),
        description=identity if identity else ARDeviceIdentity(),
        webpanel=WEBPANEL,
    )

    return bridge


# ---------------------------
# API -->
# ---------------------------


@pytest.mark.parametrize(
    ("configs", "expected_port"),
    [
        (CONFIGS, CONF_DEFAULT_PORT),
        ({**CONFIGS, CONF_PORT: 8443}, 8443),
    ],
)
def test_get_api(configs: dict[str, Any], expected_port: int) -> None:
    """Test that the library API is created with the HA configs."""

    session = Mock()

    with patch("custom_components.asusrouter.bridge.AsusRouter") as mock_api:
        ARBridge._get_api(configs, session)

    mock_api.assert_called_once_with(
        hostname=configs[CONF_HOST],
        username=configs[CONF_USERNAME],
        password=configs[CONF_PASSWORD],
        port=expected_port,
        use_ssl=configs[CONF_SSL],
        session=session,
        config=API_CONFIG,
    )


async def test_init_creates_unsafe_cookie_jar() -> None:
    """Test that the session is created with a router-compatible jar."""

    with (
        patch(
            "custom_components.asusrouter.bridge.async_create_clientsession"
        ) as mock_session,
        patch.object(ARBridge, "_get_api", Mock(spec=AsusRouter)),
    ):
        ARBridge(Mock(), CONFIGS)

    cookie_jar = mock_session.call_args.kwargs["cookie_jar"]

    assert mock_session.call_args.kwargs["verify_ssl"] is False
    assert cookie_jar._unsafe is True
    assert cookie_jar._quote_cookie is False


def test_api_property() -> None:
    """Test that the API is served as it is."""

    bridge = _get_bridge()

    assert bridge.api is bridge._api


def test_identity_property() -> None:
    """Test that the identity is the library device description."""

    identity = _get_identity()
    bridge = _get_bridge(identity)

    assert bridge.identity is identity


def _get_topology() -> ARAiMeshTopology:
    """Create a topology listing the device among its nodes."""

    nodes = [
        _get_node(MAC, ARAiMeshRole.ROUTER),
        _get_node(NODE_MAC),
        _get_node(ROOT_MAC),
    ]

    return ARAiMeshTopology(nodes={node.mac: node for node in nodes})


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (AROperationMode.ROUTER, [NODE_MAC, ROOT_MAC]),
        (AROperationMode.UNKNOWN, [NODE_MAC, ROOT_MAC]),
        # A node sees the whole mesh but cannot serve the others
        (AROperationMode.AIMESH_NODE, []),
    ],
)
def test_get_nodes(mode: AROperationMode, expected: list[MacAddress]) -> None:
    """Test that every node but the router is served through the device."""

    bridge = _get_bridge(_get_identity(mode=mode))

    nodes = bridge.get_nodes(_get_topology())
    assert [node.mac for node in nodes] == expected


@pytest.mark.parametrize(
    ("role", "mode", "expected"),
    [
        ("is_router", AROperationMode.ACCESS_POINT, False),
        ("is_router", AROperationMode.AIMESH_NODE, False),
        ("is_router", AROperationMode.ROUTER, True),
        ("is_router", AROperationMode.UNKNOWN, False),
        ("is_node", AROperationMode.AIMESH_NODE, True),
        ("is_node", AROperationMode.ACCESS_POINT, False),
        ("is_node", AROperationMode.ROUTER, False),
        ("serves_itself", AROperationMode.ACCESS_POINT, True),
        ("serves_itself", AROperationMode.AIMESH_NODE, False),
        ("serves_itself", AROperationMode.ROUTER, True),
    ],
)
def test_role(role: str, mode: AROperationMode, expected: bool) -> None:
    """Test that the role of the device follows its operation mode."""

    bridge = _get_bridge(_get_identity(mode=mode))

    assert getattr(bridge, role) is expected


@pytest.mark.parametrize(
    ("mode", "support", "expected"),
    [
        (AROperationMode.ROUTER, True, True),
        (AROperationMode.UNKNOWN, True, True),
        (AROperationMode.AIMESH_NODE, True, False),
        # No AiMesh to serve
        (AROperationMode.ROUTER, False, False),
        (AROperationMode.ROUTER, None, False),
    ],
)
def test_serves_mesh(
    mode: AROperationMode, support: bool | None, expected: bool
) -> None:
    """Test that only a router supporting AiMesh serves it."""

    identity = _get_identity(mode=mode)
    identity._support = (
        {} if support is None else {ARSupportType.AIMESH: support}
    )

    bridge = _get_bridge(identity)

    assert bridge.serves_mesh is expected


# ---------------------------
# <-- API
# ---------------------------

# ---------------------------
# DEVICE -->
# ---------------------------


def test_device_info_without_identity() -> None:
    """Test the device information available before connecting."""

    bridge = _get_bridge()

    assert bridge.get_device_info(None) == DeviceInfo(
        configuration_url=WEBPANEL,
        identifiers=set(),
        # The library already defaults the brand
        manufacturer=DEFAULT_IDENTITY_BRAND,
        model=None,
        model_id=None,
        name=DEFAULT_IDENTITY_NAME,
        serial_number=None,
        sw_version=None,
        # Never behind another device
        via_device_id=None,
    )


def test_device_info() -> None:
    """Test that the device information is built from the identity."""

    bridge = _get_bridge(_get_identity(firmware=FIRMWARE))

    assert bridge.get_device_info(None) == DeviceInfo(
        configuration_url=WEBPANEL,
        identifiers={(DOMAIN, MAC_FORMATTED), (DOMAIN, SERIAL)},
        manufacturer="Brand",
        model="MODEL_ORIGINAL",
        model_id="Model",
        name="MODEL_ORIGINAL",
        serial_number=SERIAL,
        sw_version=FIRMWARE_STRING,
        via_device_id=None,
    )


def test_device_info_mesh_node() -> None:
    """Test that the device takes its name from its AiMesh node."""

    mesh_node = _get_node(MAC, alias="Office")
    mesh_node.model_display = "Model Display"

    bridge = _get_bridge(_get_identity())
    device_info = bridge.get_device_info(mesh_node)

    assert device_info.model == "Model Display"
    assert device_info.model_id == "Model"
    assert device_info.name == "Model Display (Office)"


def test_device_info_without_model() -> None:
    """Test the fallback name when the device reports no model."""

    identity = _get_identity(model=None)
    identity._model_original = None

    bridge = _get_bridge(identity)

    assert bridge.get_device_info(None).name == DEFAULT_IDENTITY_NAME


def test_device_info_unknown_firmware() -> None:
    """Test that an unknown firmware is reported as no version."""

    bridge = _get_bridge(_get_identity())

    assert bridge.get_device_info(None).sw_version is None


@pytest.mark.parametrize(
    ("mac", "serial", "expected"),
    [
        (MAC, SERIAL, {(DOMAIN, MAC_FORMATTED), (DOMAIN, SERIAL)}),
        (None, SERIAL, {(DOMAIN, SERIAL)}),
        (MAC, None, {(DOMAIN, MAC_FORMATTED)}),
        (None, None, set()),
    ],
)
def test_identifiers(
    mac: MacAddress | None,
    serial: str | None,
    expected: set[tuple[str, str]],
) -> None:
    """Test that only the known identifiers are reported."""

    bridge = _get_bridge(_get_identity(mac=mac, serial=serial))

    assert bridge.identifiers == expected


@pytest.mark.parametrize(
    ("models", "expected"),
    [
        (("Display", "Original", "Model"), "Display"),
        ((None, "Original", "Model"), "Original"),
        # Some nodes report an empty product id
        ((None, None, ""), None),
        ((), None),
    ],
)
def test_get_model(
    models: tuple[str | None, ...], expected: str | None
) -> None:
    """Test that the first reported model is used."""

    assert ARBridge._get_model(*models) == expected


@pytest.mark.parametrize(
    ("alias", "model", "expected"),
    [
        ("Living room", "Node", "Node (Living room)"),
        # An alias never set by the user is the node MAC
        (NODE_MAC, "Node", "Node"),
        (None, "Node", "Node"),
        ("Node", "Node", "Node"),
        ("Living room", None, f"{DEFAULT_IDENTITY_NAME} (Living room)"),
    ],
)
def test_get_name(
    alias: str | MacAddress | None, model: str | None, expected: str
) -> None:
    """Test that the name keeps the model and adds a real alias."""

    assert ARBridge._get_name(model, alias) == expected


@pytest.mark.parametrize(
    ("firmware", "sw_version"),
    [
        (FIRMWARE, FIRMWARE_STRING),
        (ARFirmware(), None),
    ],
)
def test_get_node_device_info(
    firmware: ARFirmware, sw_version: str | None
) -> None:
    """Test that a node is a device linked to its router."""

    node = _get_node(alias="Living room")
    node.model_original = "NODE_ORIGINAL"
    node.model_display = "Node Display"
    node.firmware = firmware

    bridge = _get_bridge(_get_identity())

    assert bridge.get_node_device_info(node, VIA_DEVICE_ID) == DeviceInfo(
        identifiers={(DOMAIN, str(NODE_MAC))},
        manufacturer="Brand",
        model="Node Display",
        model_id="Node",
        name="Node Display (Living room)",
        sw_version=sw_version,
        via_device_id=VIA_DEVICE_ID,
    )


# ---------------------------
# <-- DEVICE
# ---------------------------

# ---------------------------
# CONNECTION -->
# ---------------------------


async def test_connect_no_answer() -> None:
    """Test that a device without an answer is not set up."""

    bridge = _get_bridge()
    api: Any = bridge._api
    api.async_connect.return_value = False

    with pytest.raises(AsusRouterTimeoutError):
        await bridge.async_connect()


@pytest.mark.parametrize("method", ["async_connect", "async_close"])
async def test_connection_methods(method: str) -> None:
    """Test that the connection methods are delegated to the library."""

    bridge = _get_bridge()

    await getattr(bridge, method)()

    getattr(bridge._api, method).assert_awaited_once()


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({SOURCE: {"key": "value"}}, {"key": "value"}),
        # No fresh data
        (None, None),
        ({OTHER_SOURCE: {"key": "value"}}, None),
        ({SOURCE: None}, None),
    ],
)
async def test_fetch(data: Any, expected: Any) -> None:
    """Test that only the content of the fetched source is returned."""

    bridge = _get_bridge()
    with patch.object(
        bridge._api, "async_fetch_data", AsyncMock(return_value=data)
    ) as fetch:
        assert await bridge.async_fetch(SOURCE) == expected

    fetch.assert_awaited_once_with(SOURCE)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            {ARTrafficType.WAN: {}, ARWiFiBand.BAND_2G1: {}},
            frozenset({ARTrafficType.WAN, ARWiFiBand.BAND_2G1}),
        ),
        # Nothing fresh to read
        (None, frozenset()),
    ],
)
async def test_get_interfaces(content: Any, expected: Any) -> None:
    """Test that the links of the device's own interfaces are read."""

    bridge = _get_bridge()
    total = ARTrafficWiredTotal()
    source = ARTrafficInterfaceSource(total)
    with patch.object(
        bridge._api,
        "async_fetch_data",
        AsyncMock(return_value={source: content}),
    ) as fetch:
        assert await bridge.async_get_interfaces(total) == expected

    fetch.assert_awaited_once_with(source)
    assert fetch.await_args is not None
    assert fetch.await_args.args[0].wired_total is total


async def test_get_interfaces_failed() -> None:
    """Test that a failed read reports no interfaces."""

    bridge = _get_bridge()
    with patch.object(
        bridge._api,
        "async_fetch_data",
        AsyncMock(side_effect=AsusRouterError()),
    ):
        assert (
            await bridge.async_get_interfaces(ARTrafficWiredTotal())
            == frozenset()
        )


# ---------------------------
# <-- CONNECTION
# ---------------------------
