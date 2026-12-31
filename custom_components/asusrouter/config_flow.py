"""Config flow module for AsusRouter."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import socket
from types import MappingProxyType
from typing import Any

from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterTimeoutError,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SSL,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
import probatio

from .bridge import ARBridge
from .clients import adds_clients, adds_offline_clients
from .const import (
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
    CONF_DEFAULT_PORT,
    CONF_DEFAULT_SSL,
    CONF_DEFAULT_USERNAME,
    CONF_MACS,
    CONF_OFFLINE_CLIENTS,
    CONF_PORTS,
    CONF_TRACKER_ATTRIBUTES,
    CONF_VPN_PROFILES,
    DOMAIN,
    ENTRY_VERSION,
    OPTIONS_STEP_INIT,
    RESULT_CANNOT_RESOLVE,
    RESULT_CONNECTION_ERROR,
    RESULT_ERROR,
    RESULT_NO_IDENTIFIER,
    RESULT_TIMEOUT,
    RESULT_UNKNOWN,
    STEP_CLIENTS,
    STEP_CREDENTIALS,
    STEP_FIND,
    STEP_REAUTH_CONFIRM,
    STEP_RECONFIGURE,
    SUBENTRY_CLIENT,
)
from .errors import get_error_result
from .helpers import (
    get_entry_unique_id,
    get_monitored,
    get_monitored_profiles,
    to_mac,
)
from .monitored import get_port_options, get_reported_clients
from .tracker_attributes import TRACKER_ATTRIBUTES, get_enabled_attributes
from .vpn import async_refresh_profiles, get_profile_options

_LOGGER = logging.getLogger(__name__)


# ---------------------------
# HELPERS -->
# ---------------------------


def _check_host(host: str) -> bool:
    """Check whether the hostname can be resolved."""

    try:
        socket.gethostbyname(host)
    except socket.gaierror:
        return False

    return True


async def _async_check_connection(
    hass: HomeAssistant,
    configs: Mapping[str, Any],
) -> tuple[str | None, str | None]:
    """Connect to the device.

    Returns the unique ID of the device, or the error which prevented
    connecting or identifying it.
    """

    host = configs[CONF_HOST]

    _LOGGER.debug("Checking the connection to `%s`", host)

    bridge = ARBridge(hass, configs)

    try:
        await bridge.async_connect()
        # Serial number of the device is the best unique_id.
        # Some devices report none, then the MAC is used
        identity = bridge.identity
        unique_id = get_entry_unique_id(identity.serial, identity.mac)
    except AsusRouterAccessError as ex:
        error = get_error_result(ex)
        _LOGGER.debug(
            "Access error `%s` while connecting to `%s`: %s",
            error,
            host,
            ex,
        )
        return None, error
    except AsusRouterTimeoutError as ex:
        _LOGGER.debug("Timeout while connecting to `%s`: %s", host, ex)
        return None, RESULT_TIMEOUT
    except AsusRouterConnectionError as ex:
        _LOGGER.debug("Cannot connect to `%s`: %s", host, ex)
        return None, RESULT_CONNECTION_ERROR
    except AsusRouterError as ex:
        # Recognised by the library, but without a mapping of its own
        _LOGGER.debug(
            "Device error `%s` while connecting to `%s`: %s",
            type(ex).__name__,
            host,
            ex,
        )
        return None, RESULT_ERROR
    except Exception:
        # Only a genuine fault reaches this point, so keep the traceback
        _LOGGER.exception("Unknown error while connecting to `%s`", host)
        return None, RESULT_UNKNOWN
    finally:
        # Cleanup, so no unclosed sessions will be reported
        await bridge.async_close()

    # An entry without a unique ID could be added twice
    if unique_id is None:
        _LOGGER.debug("Device `%s` reports no serial number or MAC", host)
    return unique_id, None if unique_id is not None else RESULT_NO_IDENTIFIER


# ---------------------------
# <-- HELPERS
# ---------------------------

# ---------------------------
# FORMS -->
# ---------------------------


def _create_form_find(
    user_input: Mapping[str, Any] | None = None,
) -> probatio.Schema:
    """Create a form for the `find` step."""

    user_input = user_input or {}

    return probatio.Schema(
        {
            probatio.Required(
                CONF_HOST, default=user_input.get(CONF_HOST, "")
            ): cv.string,
        }
    )


def _create_form_reauth(
    user_input: Mapping[str, Any] | None = None,
) -> probatio.Schema:
    """Create a form for the `reauth_confirm` step."""

    user_input = user_input or {}

    return probatio.Schema(
        {
            probatio.Required(
                CONF_USERNAME,
                default=user_input.get(CONF_USERNAME, CONF_DEFAULT_USERNAME),
            ): cv.string,
            probatio.Required(
                CONF_PASSWORD, default=user_input.get(CONF_PASSWORD, "")
            ): cv.string,
        }
    )


def _create_form_credentials(
    user_input: Mapping[str, Any] | None = None,
) -> probatio.Schema:
    """Create a form for the `credentials` step."""

    user_input = user_input or {}

    return _create_form_reauth(user_input).extend(
        {
            probatio.Optional(
                CONF_PORT,
                default=user_input.get(CONF_PORT, CONF_DEFAULT_PORT),
            ): cv.positive_int,
            probatio.Optional(
                CONF_SSL, default=user_input.get(CONF_SSL, CONF_DEFAULT_SSL)
            ): cv.boolean,
        }
    )


def _create_form_clients() -> probatio.Schema:
    """Create a form for the `clients` step."""

    return probatio.Schema(
        {
            probatio.Required(
                CONF_AUTOMATIC_CLIENTS, default=True
            ): BooleanSelector(),
        }
    )


def _create_form_reconfigure(
    user_input: Mapping[str, Any] | None = None,
) -> probatio.Schema:
    """Create a form for the `reconfigure` step."""

    return _create_form_find(user_input).extend(
        _create_form_credentials(user_input).schema
    )


def _create_form_client(
    options: list[SelectOptionDict],
    port_options: dict[str, str],
    profile_options: dict[str, str],
    values: Mapping[str, Any],
    another: bool | None,
) -> probatio.Schema:
    """Create a form for a monitored client."""

    schema: dict[Any, Any] = {
        probatio.Required(
            CONF_MACS, default=values[CONF_MACS]
        ): SelectSelector(
            SelectSelectorConfig(
                options=options, multiple=True, custom_value=True
            )
        ),
    }
    # Not every device reports its ports or has a VPN server
    for key, picks in (
        (CONF_PORTS, port_options),
        (CONF_VPN_PROFILES, profile_options),
    ):
        if not picks:
            continue
        schema[
            probatio.Optional(
                key, description={"suggested_value": values[key]}
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=value, label=label)
                    for value, label in picks.items()
                ],
                multiple=True,
            )
        )
    schema[
        probatio.Optional(
            CONF_NAME, description={"suggested_value": values[CONF_NAME]}
        )
    ] = cv.string
    if another is not None:
        schema[probatio.Required(CONF_ANOTHER, default=another)] = cv.boolean

    return probatio.Schema(schema)


def _create_form_options(config_entry: ConfigEntry) -> probatio.Schema:
    """Create a form for the options."""

    return probatio.Schema(
        {
            probatio.Required(
                CONF_AUTOMATIC_CLIENTS, default=adds_clients(config_entry)
            ): BooleanSelector(),
            probatio.Required(
                CONF_OFFLINE_CLIENTS,
                default=adds_offline_clients(config_entry),
            ): BooleanSelector(),
            # A default would bring a cleared list back
            probatio.Optional(
                CONF_TRACKER_ATTRIBUTES,
                description={
                    "suggested_value": get_enabled_attributes(
                        config_entry.options
                    )
                },
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(TRACKER_ATTRIBUTES),
                    multiple=True,
                    translation_key=CONF_TRACKER_ATTRIBUTES,
                )
            ),
        }
    )


# ---------------------------
# <-- FORMS
# ---------------------------


# ---------------------------
# CONFIG FLOW -->
# ---------------------------


class ARFlowHandler(ConfigFlow, domain=DOMAIN):
    """Handle config flow for AsusRouter."""

    VERSION = ENTRY_VERSION

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""

        return AROptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentry types, the monitored clients."""

        return {SUBENTRY_CLIENT: ARClientSubentryFlow}

    def __init__(self) -> None:
        """Initialise config flow."""

        self._configs: dict[str, Any] = {}

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Flow initiated by user."""

        return await self.async_step_find(user_input)

    async def async_step_find(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Find the device step."""

        errors = {}

        if user_input:
            resolved = await self.hass.async_add_executor_job(
                _check_host, user_input[CONF_HOST]
            )
            if resolved:
                self._configs.update(user_input)
                return await self.async_step_credentials()

            errors[BASE] = RESULT_CANNOT_RESOLVE

        return self.async_show_form(
            step_id=STEP_FIND,
            data_schema=_create_form_find(user_input),
            errors=errors,
        )

    async def async_step_credentials(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Credentials step."""

        errors = {}

        if user_input:
            configs = {**self._configs, **user_input}
            unique_id, error = await _async_check_connection(
                self.hass, configs
            )

            if error:
                errors[BASE] = error
            else:
                await self.async_set_unique_id(unique_id)
                # A loaded entry reloads through its update listener, one
                # still retrying reads the new host on its next try
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: configs[CONF_HOST]},
                    reload_on_update=False,
                )

                self._configs = configs
                return await self.async_step_clients()

        return self.async_show_form(
            step_id=STEP_CREDENTIALS,
            data_schema=_create_form_credentials(user_input),
            errors=errors,
        )

    async def async_step_clients(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Pick the clients to add, asked before the first ones are added."""

        if user_input is not None:
            return self.async_create_entry(
                title=self._configs[CONF_HOST],
                data=self._configs,
                options=user_input,
            )

        return self.async_show_form(
            step_id=STEP_CLIENTS, data_schema=_create_form_clients()
        )

    def _abort_if_other_device(self, entry: ConfigEntry) -> None:
        """Abort when the device is not the one of the entry."""

        # An older entry may have no unique ID yet, it gets one now
        if entry.unique_id:
            self._abort_if_unique_id_mismatch()

    def _async_update_and_abort(
        self, entry: ConfigEntry, **changes: Any
    ) -> ConfigFlowResult:
        """Update the entry, reloaded by its update listener when loaded."""

        if entry.update_listeners:
            return self.async_update_and_abort(entry, **changes)
        return self.async_update_reload_and_abort(entry, **changes)

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> ConfigFlowResult:
        """Handle the refused credentials."""

        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask for the credentials of an already configured device."""

        entry = self._get_reauth_entry()

        errors = {}

        if user_input:
            unique_id, error = await _async_check_connection(
                self.hass, {**entry.data, **user_input}
            )

            if error:
                errors[BASE] = error
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_other_device(entry)

                return self._async_update_and_abort(
                    entry, unique_id=unique_id, data_updates=user_input
                )

        return self.async_show_form(
            step_id=STEP_REAUTH_CONFIRM,
            data_schema=_create_form_reauth(user_input or entry.data),
            errors=errors,
            description_placeholders={CONF_HOST: entry.data[CONF_HOST]},
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Change the connection settings of a configured device."""

        entry = self._get_reconfigure_entry()

        errors = {}

        if user_input:
            unique_id, error = await _async_check_connection(
                self.hass, user_input
            )

            if error:
                errors[BASE] = error
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_other_device(entry)

                return self._async_update_and_abort(
                    entry, unique_id=unique_id, data=user_input
                )

        return self.async_show_form(
            step_id=STEP_RECONFIGURE,
            data_schema=_create_form_reconfigure(user_input or entry.data),
            errors=errors,
        )


class AROptionsFlow(OptionsFlow):
    """Handle the options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the clients to add and the attributes of their trackers."""

        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_AUTOMATIC_CLIENTS: user_input[CONF_AUTOMATIC_CLIENTS],
                    CONF_OFFLINE_CLIENTS: user_input[CONF_OFFLINE_CLIENTS],
                    CONF_TRACKER_ATTRIBUTES: get_enabled_attributes(
                        user_input
                    ),
                }
            )

        return self.async_show_form(
            step_id=OPTIONS_STEP_INIT,
            data_schema=_create_form_options(self.config_entry),
        )


class ARClientSubentryFlow(ConfigSubentryFlow):
    """Handle a monitored client: one or more MACs of one device."""

    _added: int = 0

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a monitored client."""

        if user_input is None:
            await async_refresh_profiles(self._get_entry())
        return self._async_step_client(CLIENT_STEP_USER, user_input, None)

    async def async_step_another(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add another monitored client."""

        # Every client is saved already, nothing picked ends the flow
        if (
            user_input is not None
            and not user_input.get(CONF_MACS)
            and not user_input.get(CONF_ANOTHER)
        ):
            return self.async_abort(reason=CLIENT_RESULT_ADDED)

        return self._async_step_client(CLIENT_STEP_ANOTHER, user_input, None)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change the settings of a monitored client."""

        if user_input is None:
            await async_refresh_profiles(self._get_entry())
        return self._async_step_client(
            CLIENT_STEP_RECONFIGURE,
            user_input,
            self._get_reconfigure_subentry(),
        )

    def _async_step_client(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        subentry: ConfigSubentry | None,
    ) -> SubentryFlowResult:
        """Show or save the form of a monitored client."""

        entry: ConfigEntry = self._get_entry()
        # The clients of a device not set up are not known
        clients = (
            get_reported_clients(entry)
            if entry.state is ConfigEntryState.LOADED
            else {}
        )
        errors: dict[str, str] = {}

        if user_input is not None:
            macs, error = _check_macs(
                entry, subentry, user_input.get(CONF_MACS, [])
            )
            if error is not None:
                errors[CONF_MACS] = error
            elif _has_taken_profile(
                entry, subentry, user_input.get(CONF_VPN_PROFILES, [])
            ):
                errors[CONF_VPN_PROFILES] = CLIENT_RESULT_VPN_MONITORED
            else:
                client = clients.get(macs[0])
                title = (
                    user_input.get(CONF_NAME)
                    or (client.name if client is not None else None)
                    or macs[0]
                )
                data = {
                    CONF_MACS: macs,
                    CONF_PORTS: user_input.get(CONF_PORTS, []),
                    CONF_VPN_PROFILES: user_input.get(CONF_VPN_PROFILES, []),
                }
                if subentry is not None:
                    return self.async_update_and_abort(
                        entry, subentry, title=title, data=data
                    )
                if not user_input.get(CONF_ANOTHER):
                    return self.async_create_entry(title=title, data=data)
                # Saved at once, closing the dialog does not lose it
                self.hass.config_entries.async_add_subentry(
                    entry,
                    ConfigSubentry(
                        data=MappingProxyType(data),
                        subentry_type=SUBENTRY_CLIENT,
                        title=title,
                        unique_id=None,
                    ),
                )
                self._added += 1
                return self._async_step_client(CLIENT_STEP_ANOTHER, None, None)

        own = None if subentry is None else subentry.subentry_id
        monitored = get_monitored(entry)
        options = sorted(
            (
                SelectOptionDict(
                    value=mac, label=f"{client.name or mac} ({mac})"
                )
                for mac, client in clients.items()
                # Those of the other monitored clients are taken
                if monitored.get(mac, own) == own
            ),
            key=lambda option: option["label"].lower(),
        )
        macs = [] if subentry is None else list(subentry.data[CONF_MACS])
        saved = {
            key: [] if subentry is None else list(subentry.data.get(key, []))
            for key in (CONF_PORTS, CONF_VPN_PROFILES)
        }
        picked = saved
        name = "" if subentry is None else subentry.title
        another = None if subentry is not None else self._added > 0
        if user_input is not None:
            macs = list(user_input.get(CONF_MACS, macs))
            picked = {key: user_input.get(key, []) for key in saved}
            name = user_input.get(CONF_NAME, name)
            if another is not None:
                another = user_input.get(CONF_ANOTHER, another)

        return self.async_show_form(
            step_id=step_id,
            data_schema=_create_form_client(
                options,
                get_port_options(entry, saved[CONF_PORTS]),
                get_profile_options(entry, saved[CONF_VPN_PROFILES], own),
                {CONF_MACS: macs, **picked, CONF_NAME: name},
                another,
            ),
            errors=errors,
            description_placeholders={"count": str(self._added)},
        )


def _has_taken_profile(
    entry: ConfigEntry, subentry: ConfigSubentry | None, values: list[str]
) -> bool:
    """Check whether a VPN profile belongs to another monitored client."""

    own = None if subentry is None else subentry.subentry_id
    monitored = get_monitored_profiles(entry)
    return any(monitored.get(value, own) != own for value in values)


def _check_macs(
    entry: ConfigEntry, subentry: ConfigSubentry | None, values: list[str]
) -> tuple[list[str], str | None]:
    """Check the MACs of a monitored client.

    Returns the MACs in Home Assistant format, or the error.
    """

    macs: set[str] = set()
    for value in values:
        mac = MacAddress.from_value_safe(value)
        if mac is None:
            return [], CLIENT_RESULT_INVALID_MAC
        macs.add(to_mac(mac))

    if not macs:
        return [], CLIENT_RESULT_NO_MACS

    own = None if subentry is None else subentry.subentry_id
    # A MAC belongs to a single monitored client
    if any(
        subentry_id != own
        for mac, subentry_id in get_monitored(entry).items()
        if mac in macs
    ):
        return [], CLIENT_RESULT_MAC_MONITORED

    return sorted(macs), None


# ---------------------------
# <-- CONFIG FLOW
# ---------------------------
