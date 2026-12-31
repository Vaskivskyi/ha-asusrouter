"""AsusRouter constants module."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.const import (
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SSL,
    CONF_USERNAME,
)

# ---------------------------
# INTEGRATION DATA -->
# ---------------------------

ASUSROUTER = "asusrouter"
DOMAIN = ASUSROUTER

# ---------------------------
# <-- INTEGRATION DATA
# ---------------------------

# ---------------------------
# CONFIGURATION CONSTANTS & DEFAULTS -->
# ---------------------------

# The library picks the port matching the SSL setting when none is given
CONF_DEFAULT_PORT = 0
CONF_DEFAULT_SSL = True
CONF_DEFAULT_USERNAME = "admin"

# Connection settings live in the entry data, not in the options
ENTRY_VERSION = 6
# Settings of a 0.x entry kept by the migration, read from its options
ENTRY_KEPT_SETTINGS = (CONF_USERNAME, CONF_PASSWORD, CONF_PORT, CONF_SSL)

DEFAULT_IDENTITY_NAME = "AsusRouter"

UPDATE_INTERVAL = timedelta(seconds=30)

# ---------------------------
# <-- CONFIGURATION CONSTANTS & DEFAULTS
# ---------------------------

# ---------------------------
# CONSTANTS BY MODULE -->
# ---------------------------

# Configuration flow
BASE = "base"

RESULT_ACCESS_ERROR = "access_error"
RESULT_CANNOT_RESOLVE = "cannot_resolve"
RESULT_CONNECTION_ERROR = "connection_error"
RESULT_ERROR = "error"
RESULT_LOGIN_BLOCKED = "login_blocked"
RESULT_NO_IDENTIFIER = "no_identifier"
RESULT_TIMEOUT = "timeout"
RESULT_UNKNOWN = "unknown"
RESULT_WRONG_CREDENTIALS = "wrong_credentials"

STEP_CLIENTS = "clients"
STEP_CREDENTIALS = "credentials"
STEP_FIND = "find"
STEP_REAUTH_CONFIRM = "reauth_confirm"
STEP_RECONFIGURE = "reconfigure"

# Options flow
CONF_AUTOMATIC_CLIENTS = "automatic_clients"
CONF_OFFLINE_CLIENTS = "offline_clients"
CONF_TRACKER_ATTRIBUTES = "tracker_attributes"
OPTIONS_STEP_INIT = "init"

# Monitored clients, a subentry flow of their own
CLIENT_RESULT_ADDED = "clients_added"
CLIENT_RESULT_INVALID_MAC = "invalid_mac"
CLIENT_RESULT_MAC_MONITORED = "mac_monitored"
CLIENT_RESULT_NO_MACS = "no_macs"
CLIENT_RESULT_VPN_MONITORED = "vpn_monitored"

CLIENT_STEP_ANOTHER = "another"
CLIENT_STEP_RECONFIGURE = "reconfigure"
CLIENT_STEP_USER = "user"

CONF_ANOTHER = "another"
CONF_MACS = "macs"
CONF_PORTS = "ports"
CONF_VPN_PROFILES = "vpn_profiles"
# MACs of the parental control rules already seen, each adopted once
DATA_ADOPTED = "adopted"
SUBENTRY_CLIENT = "client"
# Clients not monitored, apart from the devices of the router
SUBENTRY_OTHER_CLIENTS = "other_clients"

# ---------------------------
# <-- CONSTANTS BY MODULE
# ---------------------------
