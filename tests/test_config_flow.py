"""Tests for the config flow module."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import socket
from types import MappingProxyType
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.error import (
    AsusRouterConnectionError,
    AsusRouterSSLCertificateError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.clients import ARClient, ARClientsSourceUniversal
from asusrouter.modules.common.access import ARAccessError
from asusrouter.tools.identifiers import MacAddress
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SSL,
    CONF_USERNAME,
)
import pytest

from custom_components.asusrouter import config_flow
from custom_components.asusrouter.config_flow import (
    ARClientSubentryFlow,
    ARFlowHandler,
    AROptionsFlow,
    _async_check_connection,
    _check_host,
    _create_form_credentials,
    _create_form_find,
    _create_form_reauth,
    _create_form_reconfigure,
)
from custom_components.asusrouter.const import (
    BASE,
    CLIENT_RESULT_ADDED,
    CLIENT_RESULT_INVALID_MAC,
    CLIENT_RESULT_MAC_MONITORED,
    CLIENT_RESULT_NO_MACS,
    CLIENT_RESULT_VPN_MONITORED,
    CLIENT_STEP_ANOTHER,
    CLIENT_STEP_RECONFIGURE,
    CLIENT_STEP_USER,
    CONF_ANOTHER,
    CONF_AUTOMATIC_CLIENTS,
    CONF_MACS,
    CONF_OFFLINE_CLIENTS,
    CONF_PORTS,
    CONF_TRACKER_ATTRIBUTES,
    CONF_VPN_PROFILES,
    OPTIONS_STEP_INIT,
    RESULT_CANNOT_RESOLVE,
    RESULT_CONNECTION_ERROR,
    RESULT_ERROR,
    RESULT_NO_IDENTIFIER,
    RESULT_TIMEOUT,
    RESULT_UNKNOWN,
    RESULT_WRONG_CREDENTIALS,
    STEP_CLIENTS,
    STEP_CREDENTIALS,
    STEP_FIND,
    STEP_REAUTH_CONFIRM,
    STEP_RECONFIGURE,
    SUBENTRY_CLIENT,
)
from tests.helpers import ENTRY_DATA, HOST, SERIAL, access_error

HOST_DATA: dict[str, Any] = {CONF_HOST: HOST}
# A fake device MAC, as Home Assistant formats it
_MAC = "02:00:00:00:00:01"
CREDENTIALS_DATA: dict[str, Any] = {
    key: value for key, value in ENTRY_DATA.items() if key != CONF_HOST
}


def _mock_bridge(
    connect: Any = None,
    serial: str | None = SERIAL,
    mac: MacAddress | None = None,
) -> tuple[Mock, Mock]:
    """Create a patched bridge class and its instance."""

    bridge = Mock(
        async_connect=AsyncMock(side_effect=connect),
        async_close=AsyncMock(),
        identity=Mock(serial=serial, mac=mac),
    )

    return Mock(return_value=bridge), bridge


# ---------------------------
# HELPERS -->
# ---------------------------


@pytest.mark.parametrize(
    ("resolve", "expected"),
    [
        ({"return_value": HOST}, True),
        ({"side_effect": socket.gaierror}, False),
    ],
)
def test_check_host(resolve: dict[str, Any], expected: bool) -> None:
    """Test that only a resolvable host is accepted."""

    with patch.object(socket, "gethostbyname", **resolve):
        assert _check_host("router.local") is expected


# ---------------------------
# <-- HELPERS
# ---------------------------

# ---------------------------
# CONNECTION CHECK -->
# ---------------------------


async def test_check_connection_success() -> None:
    """Test that a successful check returns the device serial."""

    bridge_class, bridge = _mock_bridge()

    with patch.object(config_flow, "ARBridge", bridge_class):
        assert await _async_check_connection(Mock(), ENTRY_DATA) == (
            SERIAL,
            None,
        )

    bridge.async_close.assert_awaited_once()


@pytest.mark.parametrize(
    ("mac", "expected"),
    [
        (MacAddress.from_value(_MAC), (_MAC, None)),
        (None, (None, RESULT_NO_IDENTIFIER)),
    ],
    ids=["mac", "nothing"],
)
async def test_check_connection_without_serial(
    mac: MacAddress | None, expected: tuple[str | None, str | None]
) -> None:
    """Test that a device without a serial is identified by its MAC."""

    bridge_class, _ = _mock_bridge(serial=None, mac=mac)

    with patch.object(config_flow, "ARBridge", bridge_class):
        assert await _async_check_connection(Mock(), ENTRY_DATA) == expected


@pytest.mark.parametrize(
    ("exception", "expected"),
    [
        # The full access error mapping is covered in `test_errors`
        (access_error(ARAccessError.CREDENTIALS), RESULT_WRONG_CREDENTIALS),
        (AsusRouterTimeoutError(), RESULT_TIMEOUT),
        (AsusRouterConnectionError(), RESULT_CONNECTION_ERROR),
        # Known to the library, but without a mapping of its own
        (AsusRouterSSLCertificateError(), RESULT_ERROR),
        (ValueError("anything else"), RESULT_UNKNOWN),
    ],
)
async def test_check_connection_errors(
    exception: Exception, expected: str
) -> None:
    """Test that each connection failure maps to its own result."""

    bridge_class, bridge = _mock_bridge(connect=exception)

    with patch.object(config_flow, "ARBridge", bridge_class):
        assert await _async_check_connection(Mock(), ENTRY_DATA) == (
            None,
            expected,
        )

    # The session is closed even when the connection fails
    bridge.async_close.assert_awaited_once()


# ---------------------------
# <-- CONNECTION CHECK
# ---------------------------

# ---------------------------
# FORMS -->
# ---------------------------


@pytest.mark.parametrize(
    ("creator", "expected"),
    [
        (_create_form_find, [CONF_HOST]),
        (_create_form_reauth, [CONF_USERNAME, CONF_PASSWORD]),
        (
            _create_form_credentials,
            [CONF_USERNAME, CONF_PASSWORD, CONF_PORT, CONF_SSL],
        ),
        (
            _create_form_reconfigure,
            [CONF_HOST, CONF_USERNAME, CONF_PASSWORD, CONF_PORT, CONF_SSL],
        ),
    ],
)
def test_create_forms(creator: Any, expected: list[str]) -> None:
    """Test that each form offers the expected keys."""

    assert [str(key) for key in creator().schema] == expected


@pytest.mark.parametrize(
    ("creator", "user_input", "key"),
    [
        (_create_form_find, HOST_DATA, CONF_HOST),
        (_create_form_reauth, CREDENTIALS_DATA, CONF_USERNAME),
        (_create_form_credentials, CREDENTIALS_DATA, CONF_USERNAME),
        (_create_form_reconfigure, ENTRY_DATA, CONF_HOST),
    ],
)
def test_create_forms_prefilled(
    creator: Any, user_input: dict[str, Any], key: str
) -> None:
    """Test that a form is prefilled with the known values."""

    schema = creator(user_input).schema
    defaults = {str(item): item.default() for item in schema}

    assert defaults[key] == user_input[key]


# ---------------------------
# <-- FORMS
# ---------------------------

# ---------------------------
# CONFIG FLOW -->
# ---------------------------


def _patch_check(serial: str | None = SERIAL, error: str | None = None) -> Any:
    """Replace the connection check with the given result."""

    return patch.object(
        config_flow,
        "_async_check_connection",
        AsyncMock(return_value=(serial, error)),
    )


@dataclass
class FlowMocks:
    """The Home Assistant flow methods replaced for a test."""

    form: Mock
    entry: Mock
    unique_id: AsyncMock
    abort_configured: Mock
    abort_mismatch: Mock
    reload_and_abort: Mock
    update_and_abort: Mock


@contextmanager
def _patch_flow() -> Iterator[FlowMocks]:
    """Replace the Home Assistant machinery of the flow handler."""

    with (
        patch.object(ARFlowHandler, "async_show_form") as form,
        patch.object(ARFlowHandler, "async_create_entry") as entry,
        patch.object(
            ARFlowHandler, "async_set_unique_id", AsyncMock()
        ) as unique_id,
        patch.object(
            ARFlowHandler, "_abort_if_unique_id_configured"
        ) as abort_configured,
        patch.object(
            ARFlowHandler, "_abort_if_unique_id_mismatch"
        ) as abort_mismatch,
        patch.object(
            ARFlowHandler, "async_update_reload_and_abort"
        ) as reload_and_abort,
        patch.object(
            ARFlowHandler, "async_update_and_abort"
        ) as update_and_abort,
    ):
        yield FlowMocks(
            form,
            entry,
            unique_id,
            abort_configured,
            abort_mismatch,
            reload_and_abort,
            update_and_abort,
        )


@pytest.fixture(name="flow")
def mock_flow() -> Iterator[tuple[ARFlowHandler, FlowMocks]]:
    """Create a config flow with the HA machinery mocked out."""

    hass = Mock()
    hass.async_add_executor_job = AsyncMock(
        side_effect=lambda target, *args: target(*args)
    )

    flow = ARFlowHandler()
    flow.hass = hass

    with _patch_flow() as mocks:
        yield flow, mocks


async def test_flow_step_user(flow: tuple[ARFlowHandler, FlowMocks]) -> None:
    """Test that the user step opens the find step."""

    handler, mocks = flow

    await handler.async_step_user()

    assert mocks.form.call_args.kwargs["step_id"] == STEP_FIND


async def test_flow_step_find_cannot_resolve(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> None:
    """Test that an unresolvable host repeats the find step."""

    handler, mocks = flow

    with patch.object(socket, "gethostbyname", side_effect=socket.gaierror):
        await handler.async_step_find(HOST_DATA)

    assert mocks.form.call_args.kwargs["step_id"] == STEP_FIND
    assert mocks.form.call_args.kwargs["errors"] == {
        BASE: RESULT_CANNOT_RESOLVE
    }
    assert handler._configs == {}


async def test_flow_step_find_success(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> None:
    """Test that a resolvable host moves to the credentials step."""

    handler, mocks = flow

    with patch.object(socket, "gethostbyname", return_value=HOST):
        await handler.async_step_find(HOST_DATA)

    assert handler._configs == HOST_DATA
    assert mocks.form.call_args.kwargs["step_id"] == STEP_CREDENTIALS


async def test_flow_step_credentials_error(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> None:
    """Test that a failed connection repeats the credentials step."""

    handler, mocks = flow
    handler._configs = HOST_DATA.copy()

    with _patch_check(None, RESULT_WRONG_CREDENTIALS):
        await handler.async_step_credentials(CREDENTIALS_DATA)

    assert mocks.form.call_args.kwargs["errors"] == {
        BASE: RESULT_WRONG_CREDENTIALS
    }
    mocks.entry.assert_not_called()


async def test_flow_step_credentials_success(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> None:
    """Test that a successful connection moves to the clients step."""

    handler, mocks = flow
    handler._configs = HOST_DATA.copy()

    with _patch_check():
        await handler.async_step_credentials(CREDENTIALS_DATA)

    mocks.unique_id.assert_awaited_once_with(SERIAL)
    mocks.abort_configured.assert_called_once_with(
        updates={CONF_HOST: HOST}, reload_on_update=False
    )
    mocks.entry.assert_not_called()
    form = mocks.form.call_args.kwargs
    assert form["step_id"] == STEP_CLIENTS
    (automatic,) = form["data_schema"].schema
    assert automatic == CONF_AUTOMATIC_CLIENTS
    assert automatic.default() is True


@pytest.mark.parametrize("automatic", [True, False])
async def test_flow_step_clients(
    flow: tuple[ARFlowHandler, FlowMocks], automatic: bool
) -> None:
    """Test that the entry starts with the picked clients."""

    handler, mocks = flow
    handler._configs = ENTRY_DATA.copy()

    await handler.async_step_clients({CONF_AUTOMATIC_CLIENTS: automatic})

    mocks.entry.assert_called_once_with(
        title=HOST,
        data=ENTRY_DATA,
        options={CONF_AUTOMATIC_CLIENTS: automatic},
    )


# ---------------------------
# <-- CONFIG FLOW
# ---------------------------

# ---------------------------
# REAUTH -->
# ---------------------------


@pytest.fixture(name="reauth_flow")
def mock_reauth_flow(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> Iterator[tuple[ARFlowHandler, FlowMocks, Mock]]:
    """Create a config flow reauthenticating a known entry."""

    handler, mocks = flow
    entry = Mock(data=ENTRY_DATA.copy(), unique_id=SERIAL, update_listeners=[])

    with patch.object(
        ARFlowHandler, "_get_reauth_entry", Mock(return_value=entry)
    ):
        yield handler, mocks, entry


async def test_flow_step_reauth(
    reauth_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that a reauth opens the confirmation step."""

    handler, mocks, _ = reauth_flow

    await handler.async_step_reauth(ENTRY_DATA)

    assert mocks.form.call_args.kwargs["step_id"] == STEP_REAUTH_CONFIRM


async def test_flow_step_reauth_confirm_form(
    reauth_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that the reauth step asks for the credentials only."""

    handler, mocks, _ = reauth_flow

    await handler.async_step_reauth_confirm()

    schema = mocks.form.call_args.kwargs["data_schema"].schema
    defaults = {str(item): item.default() for item in schema}

    assert list(defaults) == [CONF_USERNAME, CONF_PASSWORD]
    assert defaults[CONF_USERNAME] == CREDENTIALS_DATA[CONF_USERNAME]
    assert mocks.form.call_args.kwargs["description_placeholders"] == {
        CONF_HOST: HOST
    }


async def test_flow_step_reauth_confirm_error(
    reauth_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that refused credentials repeat the reauth step."""

    handler, mocks, _ = reauth_flow

    with _patch_check(None, RESULT_WRONG_CREDENTIALS):
        await handler.async_step_reauth_confirm(CREDENTIALS_DATA)

    assert mocks.form.call_args.kwargs["errors"] == {
        BASE: RESULT_WRONG_CREDENTIALS
    }
    mocks.reload_and_abort.assert_not_called()


@pytest.mark.parametrize(
    ("stored", "checked"), [(SERIAL, True), (None, False), ("", False)]
)
async def test_flow_step_reauth_confirm_success(
    reauth_flow: tuple[ARFlowHandler, FlowMocks, Mock],
    stored: str | None,
    *,
    checked: bool,
) -> None:
    """Test that new credentials update and reload the entry."""

    handler, mocks, entry = reauth_flow
    entry.unique_id = stored
    user_input = {CONF_USERNAME: "user", CONF_PASSWORD: "new"}

    with _patch_check() as check_connection:
        await handler.async_step_reauth_confirm(user_input)

    # The new credentials are checked against the stored connection settings
    check_connection.assert_awaited_once_with(
        handler.hass, {**ENTRY_DATA, **user_input}
    )
    mocks.unique_id.assert_awaited_once_with(SERIAL)
    # A different device must not overwrite this entry, an entry without
    # a unique ID gets one
    assert mocks.abort_mismatch.called is checked
    mocks.reload_and_abort.assert_called_once_with(
        entry, unique_id=SERIAL, data_updates=user_input
    )


async def test_flow_step_reauth_confirm_loaded(
    reauth_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that a loaded entry is reloaded by its update listener."""

    handler, mocks, entry = reauth_flow
    entry.update_listeners = [Mock()]
    user_input = {CONF_USERNAME: "user", CONF_PASSWORD: "new"}

    with _patch_check():
        await handler.async_step_reauth_confirm(user_input)

    mocks.update_and_abort.assert_called_once_with(
        entry, unique_id=SERIAL, data_updates=user_input
    )
    mocks.reload_and_abort.assert_not_called()


# ---------------------------
# <-- REAUTH
# ---------------------------

# ---------------------------
# RECONFIGURE -->
# ---------------------------


@pytest.fixture(name="reconfigure_flow")
def mock_reconfigure_flow(
    flow: tuple[ARFlowHandler, FlowMocks],
) -> Iterator[tuple[ARFlowHandler, FlowMocks, Mock]]:
    """Create a config flow reconfiguring a known entry."""

    handler, mocks = flow
    entry = Mock(data=ENTRY_DATA.copy(), unique_id=SERIAL, update_listeners=[])

    with patch.object(
        ARFlowHandler, "_get_reconfigure_entry", Mock(return_value=entry)
    ):
        yield handler, mocks, entry


async def test_flow_step_reconfigure_form(
    reconfigure_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that the reconfigure step is prefilled from the entry."""

    handler, mocks, _ = reconfigure_flow

    await handler.async_step_reconfigure()

    schema = mocks.form.call_args.kwargs["data_schema"].schema
    defaults = {str(item): item.default() for item in schema}

    assert mocks.form.call_args.kwargs["step_id"] == STEP_RECONFIGURE
    assert defaults[CONF_HOST] == HOST
    assert defaults[CONF_USERNAME] == CREDENTIALS_DATA[CONF_USERNAME]


async def test_flow_step_reconfigure_error(
    reconfigure_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that a failed connection repeats the reconfigure step."""

    handler, mocks, _ = reconfigure_flow

    with _patch_check(None, RESULT_TIMEOUT):
        await handler.async_step_reconfigure(ENTRY_DATA)

    assert mocks.form.call_args.kwargs["errors"] == {BASE: RESULT_TIMEOUT}
    mocks.reload_and_abort.assert_not_called()


@pytest.mark.parametrize(
    ("stored", "checked"), [(SERIAL, True), (None, False), ("", False)]
)
async def test_flow_step_reconfigure_success(
    reconfigure_flow: tuple[ARFlowHandler, FlowMocks, Mock],
    stored: str | None,
    *,
    checked: bool,
) -> None:
    """Test that reconfiguring updates and reloads the entry."""

    handler, mocks, entry = reconfigure_flow
    entry.unique_id = stored
    user_input = {**ENTRY_DATA, CONF_PASSWORD: "new"}

    with _patch_check():
        await handler.async_step_reconfigure(user_input)

    mocks.unique_id.assert_awaited_once_with(SERIAL)
    # A different device must not overwrite this entry, an entry without
    # a unique ID gets one
    assert mocks.abort_mismatch.called is checked
    mocks.reload_and_abort.assert_called_once_with(
        entry, unique_id=SERIAL, data=user_input
    )


async def test_flow_step_reconfigure_loaded(
    reconfigure_flow: tuple[ARFlowHandler, FlowMocks, Mock],
) -> None:
    """Test that a loaded entry is reloaded by its update listener."""

    handler, mocks, entry = reconfigure_flow
    entry.update_listeners = [Mock()]

    with _patch_check():
        await handler.async_step_reconfigure(ENTRY_DATA)

    mocks.update_and_abort.assert_called_once_with(
        entry, unique_id=SERIAL, data=ENTRY_DATA
    )
    mocks.reload_and_abort.assert_not_called()


# ---------------------------
# <-- RECONFIGURE
# ---------------------------


# ---------------------------
# MONITORED CLIENTS -->
# ---------------------------

PHONE = "aa:bb:cc:dd:ee:10"
PHONE_5G = "aa:bb:cc:dd:ee:11"
LAPTOP = "aa:bb:cc:dd:ee:12"


def _get_client_subentry(
    macs: list[str],
    subentry_id: str = "phone",
    title: str = "Phone",
    ports: list[str] | None = None,
    profiles: list[str] | None = None,
) -> ConfigSubentry:
    """Create the subentry of a monitored client."""

    return ConfigSubentry(
        data=MappingProxyType(
            {
                CONF_MACS: macs,
                **({} if ports is None else {CONF_PORTS: ports}),
                **({} if profiles is None else {CONF_VPN_PROFILES: profiles}),
            }
        ),
        subentry_id=subentry_id,
        subentry_type=SUBENTRY_CLIENT,
        title=title,
        unique_id=None,
    )


@dataclass
class ClientFlowMocks:
    """The mocked results of a monitored client flow."""

    form: Mock
    abort: Mock
    create: Mock
    update: Mock


@contextmanager
def _client_flow(
    *subentries: ConfigSubentry,
    state: ConfigEntryState = ConfigEntryState.LOADED,
    reconfigure: ConfigSubentry | None = None,
) -> Iterator[tuple[ARClientSubentryFlow, Mock, ClientFlowMocks]]:
    """Create a subentry flow of an entry with the given subentries."""

    entry = Mock(
        state=state,
        subentries={subentry.subentry_id: subentry for subentry in subentries},
    )
    entry.runtime_data.coordinators = {
        ARClientsSourceUniversal: Mock(
            data={
                MacAddress.from_value(PHONE): ARClient(
                    mac=MacAddress.from_value(PHONE), name="Phone"
                ),
                MacAddress.from_value(LAPTOP): ARClient(
                    mac=MacAddress.from_value(LAPTOP)
                ),
            }
        )
    }
    handler = ARClientSubentryFlow()
    handler.hass = Mock()

    def _add(entry: Mock, subentry: ConfigSubentry) -> None:
        """Add a subentry as Home Assistant does."""

        entry.subentries[subentry.subentry_id] = subentry

    handler.hass.config_entries.async_add_subentry.side_effect = _add

    with (
        patch.object(handler, "_get_entry", return_value=entry),
        patch.object(
            handler, "_get_reconfigure_subentry", return_value=reconfigure
        ),
        patch.object(handler, "async_show_form") as form,
        patch.object(handler, "async_abort") as abort,
        patch.object(handler, "async_create_entry") as create,
        patch.object(handler, "async_update_and_abort") as update,
    ):
        yield handler, entry, ClientFlowMocks(form, abort, create, update)


def _get_client_form(
    mocks: ClientFlowMocks,
) -> tuple[list[str], dict[str, Any]]:
    """Get the offered clients and the fields of the last form."""

    schema = mocks.form.call_args.kwargs["data_schema"].schema
    options = schema[CONF_MACS].config["options"]
    return [option["value"] for option in options], {
        str(key): key for key in schema
    }


def _options_flow(options: dict[str, Any]) -> AROptionsFlow:
    """Create an options flow of an entry with the given options."""

    entry = Mock(options=options)
    flow = ARFlowHandler.async_get_options_flow(entry)
    assert isinstance(flow, AROptionsFlow)
    flow.handler = "entry"
    flow.hass = Mock()
    flow.hass.config_entries.async_get_known_entry.return_value = entry
    return flow


@pytest.mark.parametrize(
    ("options", "automatic", "offline", "expected"),
    [
        ({}, True, False, []),
        (
            {
                CONF_AUTOMATIC_CLIENTS: False,
                CONF_OFFLINE_CLIENTS: True,
                CONF_TRACKER_ATTRIBUTES: ["rssi"],
            },
            False,
            True,
            ["rssi"],
        ),
    ],
    ids=["default", "saved"],
)
async def test_options_step_init_form(
    options: dict[str, Any],
    automatic: bool,
    offline: bool,
    expected: list[str],
) -> None:
    """Test that the form shows the saved options or the defaults."""

    result = await _options_flow(options).async_step_init()

    assert result["step_id"] == OPTIONS_STEP_INIT
    schema = result["data_schema"]
    assert schema is not None
    automatic_clients, offline_clients, field = schema.schema
    assert automatic_clients == CONF_AUTOMATIC_CLIENTS
    assert automatic_clients.default() is automatic
    assert offline_clients == CONF_OFFLINE_CLIENTS
    assert offline_clients.default() is offline
    assert field == CONF_TRACKER_ATTRIBUTES
    assert field.description == {"suggested_value": expected}


@pytest.mark.parametrize(
    ("user_input", "expected"),
    [({CONF_TRACKER_ATTRIBUTES: ["rssi"]}, ["rssi"]), ({}, [])],
    ids=["picked", "cleared"],
)
async def test_options_step_init_save(
    user_input: dict[str, Any], expected: list[str]
) -> None:
    """Test that the options are saved, also without any attribute."""

    flow = _options_flow({CONF_TRACKER_ATTRIBUTES: ["node"]})
    result = await flow.async_step_init(
        {
            CONF_AUTOMATIC_CLIENTS: False,
            CONF_OFFLINE_CLIENTS: True,
            **user_input,
        }
    )

    assert result["data"] == {
        CONF_AUTOMATIC_CLIENTS: False,
        CONF_OFFLINE_CLIENTS: True,
        CONF_TRACKER_ATTRIBUTES: expected,
    }


def test_supported_subentry_types() -> None:
    """Test that monitored clients are offered as subentries."""

    assert ARFlowHandler.async_get_supported_subentry_types(Mock()) == {
        SUBENTRY_CLIENT: ARClientSubentryFlow
    }


async def test_client_step_user_form() -> None:
    """Test that the reported clients are offered by name."""

    with _client_flow() as (handler, _, mocks):
        await handler.async_step_user()

    kwargs = mocks.form.call_args.kwargs
    assert kwargs["step_id"] == CLIENT_STEP_USER
    assert kwargs["errors"] == {}
    selector = kwargs["data_schema"].schema[CONF_MACS]
    assert selector.config["options"] == [
        {"value": LAPTOP, "label": f"{LAPTOP} ({LAPTOP})"},
        {"value": PHONE, "label": f"Phone ({PHONE})"},
    ]
    assert selector.config["multiple"] is True
    assert selector.config["custom_value"] is True
    _, fields = _get_client_form(mocks)
    assert fields[CONF_ANOTHER].default() is False


async def test_client_step_user_monitored() -> None:
    """Test that the clients already monitored are not offered."""

    laptop = _get_client_subentry([LAPTOP], "laptop", "Laptop")
    with _client_flow(laptop) as (handler, _, mocks):
        await handler.async_step_user()

    options, _ = _get_client_form(mocks)
    assert options == [PHONE]


async def test_client_step_user_not_loaded() -> None:
    """Test that a device not set up offers typed MACs only."""

    with _client_flow(state=ConfigEntryState.NOT_LOADED) as (
        handler,
        _,
        mocks,
    ):
        await handler.async_step_user()

    schema = mocks.form.call_args.kwargs["data_schema"]
    assert schema.schema[CONF_MACS].config["options"] == []


@pytest.mark.parametrize(
    ("user_input", "macs", "title"),
    [
        # Normalised, deduplicated and named after the reported client
        (
            {CONF_MACS: ["AA-BB-CC-DD-EE-11", PHONE, PHONE]},
            [PHONE, PHONE_5G],
            "Phone",
        ),
        ({CONF_MACS: [PHONE_5G]}, [PHONE_5G], PHONE_5G),
        ({CONF_MACS: [PHONE], CONF_NAME: "Tablet"}, [PHONE], "Tablet"),
    ],
)
async def test_client_step_user_create(
    user_input: dict[str, Any], macs: list[str], title: str
) -> None:
    """Test that a valid client is created."""

    with _client_flow() as (handler, _, mocks):
        await handler.async_step_user(user_input)

    mocks.create.assert_called_once_with(
        title=title,
        data={CONF_MACS: macs, CONF_PORTS: [], CONF_VPN_PROFILES: []},
    )


@pytest.mark.parametrize(
    ("macs", "error"),
    [
        (["not a MAC"], CLIENT_RESULT_INVALID_MAC),
        ([], CLIENT_RESULT_NO_MACS),
        ([LAPTOP], CLIENT_RESULT_MAC_MONITORED),
    ],
)
async def test_client_step_user_errors(macs: list[str], error: str) -> None:
    """Test that invalid or taken MACs are refused, the input kept."""

    laptop = _get_client_subentry([LAPTOP], "laptop", "Laptop")
    with _client_flow(laptop) as (handler, _, mocks):
        await handler.async_step_user({CONF_MACS: macs, CONF_NAME: "Name"})

    mocks.create.assert_not_called()
    kwargs = mocks.form.call_args.kwargs
    assert kwargs["errors"] == {CONF_MACS: error}
    schema = kwargs["data_schema"].schema
    defaults = {str(key): key for key in schema}
    assert defaults[CONF_MACS].default() == macs
    assert defaults[CONF_NAME].description == {"suggested_value": "Name"}


async def test_client_step_another() -> None:
    """Test that every client is saved at once, an empty form following."""

    with _client_flow() as (handler, entry, mocks):
        await handler.async_step_user(
            {CONF_MACS: [PHONE, PHONE_5G], CONF_ANOTHER: True}
        )

        assert [
            (item.title, item.subentry_type, dict(item.data))
            for item in entry.subentries.values()
        ] == [
            (
                "Phone",
                SUBENTRY_CLIENT,
                {
                    CONF_MACS: [PHONE, PHONE_5G],
                    CONF_PORTS: [],
                    CONF_VPN_PROFILES: [],
                },
            )
        ]
        kwargs = mocks.form.call_args.kwargs
        assert kwargs["step_id"] == CLIENT_STEP_ANOTHER
        assert kwargs["errors"] == {}
        assert kwargs["description_placeholders"] == {"count": "1"}
        options, fields = _get_client_form(mocks)
        assert options == [LAPTOP]
        assert fields[CONF_MACS].default() == []
        assert fields[CONF_NAME].description == {"suggested_value": ""}
        assert fields[CONF_ANOTHER].default() is True

        await handler.async_step_another(
            {CONF_MACS: [LAPTOP], CONF_NAME: "Laptop", CONF_ANOTHER: False}
        )

    assert len(entry.subentries) == 1
    mocks.create.assert_called_once_with(
        title="Laptop",
        data={CONF_MACS: [LAPTOP], CONF_PORTS: [], CONF_VPN_PROFILES: []},
    )


@pytest.mark.parametrize("another", [False, True])
async def test_client_step_another_empty(another: bool) -> None:
    """Test that nothing picked ends the flow, unless asking for another."""

    with _client_flow() as (handler, _, mocks):
        await handler.async_step_another(
            {CONF_MACS: [], CONF_ANOTHER: another}
        )

    mocks.create.assert_not_called()
    if another:
        mocks.abort.assert_not_called()
        kwargs = mocks.form.call_args.kwargs
        assert kwargs["errors"] == {CONF_MACS: CLIENT_RESULT_NO_MACS}
        _, fields = _get_client_form(mocks)
        assert fields[CONF_ANOTHER].default() is True
    else:
        mocks.abort.assert_called_once_with(reason=CLIENT_RESULT_ADDED)
        mocks.form.assert_not_called()


async def test_client_step_reconfigure_form() -> None:
    """Test that reconfiguring shows the current MACs and name."""

    subentry = _get_client_subentry([PHONE])
    laptop = _get_client_subentry([LAPTOP], "laptop", "Laptop")
    with _client_flow(subentry, laptop, reconfigure=subentry) as (
        handler,
        _,
        mocks,
    ):
        await handler.async_step_reconfigure()

    kwargs = mocks.form.call_args.kwargs
    assert kwargs["step_id"] == CLIENT_STEP_RECONFIGURE
    defaults = {str(key): key for key in kwargs["data_schema"].schema}
    assert defaults[CONF_MACS].default() == [PHONE]
    assert defaults[CONF_NAME].description == {"suggested_value": "Phone"}
    assert CONF_ANOTHER not in defaults
    options, _ = _get_client_form(mocks)
    assert options == [PHONE]


async def test_client_step_reconfigure_update() -> None:
    """Test that a client keeps its own MACs when reconfigured."""

    subentry = _get_client_subentry([PHONE])
    with _client_flow(subentry, reconfigure=subentry) as (
        handler,
        entry,
        mocks,
    ):
        await handler.async_step_reconfigure(
            {CONF_MACS: [PHONE, PHONE_5G], CONF_NAME: "Phone"}
        )

    mocks.update.assert_called_once_with(
        entry,
        subentry,
        title="Phone",
        data={
            CONF_MACS: [PHONE, PHONE_5G],
            CONF_PORTS: [],
            CONF_VPN_PROFILES: [],
        },
    )


PORT = "aa:bb:cc:dd:ee:01_L1"
OTHER_PORT = "aa:bb:cc:dd:ee:01_L2"


def _get_ports_field(mocks: ClientFlowMocks) -> tuple[Any, Any] | None:
    """Get the ports suggested and offered by the last form."""

    schema = mocks.form.call_args.kwargs["data_schema"].schema
    return next(
        (
            (
                key.description["suggested_value"],
                selector.config["options"],
            )
            for key, selector in schema.items()
            if key == CONF_PORTS
        ),
        None,
    )


async def test_client_step_ports_unknown() -> None:
    """Test that a device without known ports does not ask for them."""

    with _client_flow() as (handler, _, mocks):
        await handler.async_step_user()

    assert _get_ports_field(mocks) is None


async def test_client_step_ports_form() -> None:
    """Test that the ports are offered with the saved ones picked."""

    subentry = _get_client_subentry([PHONE], ports=[PORT])
    with (
        _client_flow(subentry, reconfigure=subentry) as (
            handler,
            entry,
            mocks,
        ),
        patch.object(
            config_flow,
            "get_port_options",
            return_value={
                PORT: "Router - LAN 1",
                OTHER_PORT: "Router - LAN 2",
            },
        ) as options,
    ):
        await handler.async_step_reconfigure()

        options.assert_called_once_with(entry, [PORT])
        offered = [
            {"value": PORT, "label": "Router - LAN 1"},
            {"value": OTHER_PORT, "label": "Router - LAN 2"},
        ]
        assert _get_ports_field(mocks) == ([PORT], offered)

        # A refused form keeps the ports just picked
        await handler.async_step_reconfigure(
            {CONF_MACS: [], CONF_PORTS: [OTHER_PORT]}
        )
        assert _get_ports_field(mocks) == ([OTHER_PORT], offered)


@pytest.mark.parametrize(
    ("user_input", "expected"),
    [({CONF_PORTS: [OTHER_PORT]}, [OTHER_PORT]), ({}, [])],
    ids=["changed", "cleared"],
)
async def test_client_step_ports_update(
    user_input: dict[str, Any], expected: list[str]
) -> None:
    """Test that the picked ports are saved."""

    subentry = _get_client_subentry([PHONE], ports=[PORT])
    with _client_flow(subentry, reconfigure=subentry) as (
        handler,
        _,
        mocks,
    ):
        await handler.async_step_reconfigure(
            {CONF_MACS: [PHONE], **user_input}
        )

    assert mocks.update.call_args.kwargs["data"] == {
        CONF_MACS: [PHONE],
        CONF_PORTS: expected,
        CONF_VPN_PROFILES: [],
    }


VPN = "wireguard_1"
OTHER_VPN = "wireguard_2"


async def test_client_step_vpn_form() -> None:
    """Test that the profiles are read and offered, the saved ones picked."""

    subentry = _get_client_subentry([PHONE], profiles=[VPN])
    labels = {VPN: "WireGuard Phone", OTHER_VPN: "WireGuard Laptop"}
    with (
        _client_flow(subentry, reconfigure=subentry) as (
            handler,
            entry,
            mocks,
        ),
        patch.object(
            config_flow, "async_refresh_profiles", AsyncMock()
        ) as refresh,
        patch.object(
            config_flow, "get_profile_options", return_value=labels
        ) as options,
    ):
        await handler.async_step_reconfigure()

        refresh.assert_awaited_once_with(entry)
        options.assert_called_once_with(entry, [VPN], "phone")
        schema = mocks.form.call_args.kwargs["data_schema"].schema
        fields = {str(key): key for key in schema}
        assert fields[CONF_VPN_PROFILES].description == {
            "suggested_value": [VPN]
        }
        assert schema[CONF_VPN_PROFILES].config["options"] == [
            {"value": value, "label": label} for value, label in labels.items()
        ]

        # Only opening the form reads the device
        await handler.async_step_reconfigure({CONF_MACS: []})
        refresh.assert_awaited_once_with(entry)


async def test_client_step_vpn_taken() -> None:
    """Test that a profile belongs to a single monitored client."""

    phone = _get_client_subentry([PHONE], profiles=[VPN])
    laptop = _get_client_subentry([LAPTOP], "laptop", "Laptop")
    with _client_flow(phone, laptop, reconfigure=laptop) as (
        handler,
        _,
        mocks,
    ):
        await handler.async_step_reconfigure(
            {CONF_MACS: [LAPTOP], CONF_VPN_PROFILES: [VPN]}
        )
        assert mocks.form.call_args.kwargs["errors"] == {
            CONF_VPN_PROFILES: CLIENT_RESULT_VPN_MONITORED
        }
        mocks.update.assert_not_called()

        await handler.async_step_reconfigure(
            {CONF_MACS: [LAPTOP], CONF_VPN_PROFILES: [OTHER_VPN]}
        )
    assert mocks.update.call_args.kwargs["data"][CONF_VPN_PROFILES] == [
        OTHER_VPN
    ]


# ---------------------------
# <-- MONITORED CLIENTS
# ---------------------------
