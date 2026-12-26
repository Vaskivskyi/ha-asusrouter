"""AsusRouter firmware installation module."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from asusrouter import AsusRouterError
from asusrouter.modules.clock import ARClockSourceUniversal
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .errors import is_auth_error
from .helpers import to_version

if TYPE_CHECKING:
    from . import ARConfigEntry

_LOGGER = logging.getLogger(__name__)

# Download, flash and restart, the web panel waits 270 s for the last two
INSTALL_TIMEOUT = timedelta(minutes=20)
POLL_INTERVAL = timedelta(seconds=10)
# A request sent to a device going down is never answered
READ_TIMEOUT = timedelta(seconds=30)
# Reads after the restart before the old version counts as a failure
SETTLE_READS = 3


async def async_wait_installed(config_entry: ARConfigEntry) -> None:
    """Wait until the device restarted with another firmware."""

    bridge = config_entry.runtime_data.bridge
    version = to_version(bridge.identity.firmware)
    uptime = bridge.identity.uptime
    settled = 0
    _LOGGER.info(
        "Device `%s` installs a firmware, its entities are unavailable until "
        "it is back",
        config_entry.title,
    )

    loop = asyncio.get_running_loop()
    deadline = loop.time() + INSTALL_TIMEOUT.total_seconds()
    while loop.time() < deadline:
        await asyncio.sleep(POLL_INTERVAL.total_seconds())
        # Nothing to wait for once the entry is unloaded
        if config_entry.state is not ConfigEntryState.LOADED:
            return

        try:
            # The library reads the new firmware after a restart
            async with asyncio.timeout(READ_TIMEOUT.total_seconds()):
                await bridge.async_fetch(ARClockSourceUniversal)
        except (AsusRouterError, TimeoutError) as ex:
            # Repeated logins can lock the account, the next poll asks for
            # new credentials
            if is_auth_error(ex):
                return
            continue

        identity = bridge.identity
        if (current := to_version(identity.firmware)) not in (None, version):
            _LOGGER.info(
                "Device `%s` is back with firmware `%s`",
                config_entry.title,
                current,
            )
            return

        if identity.uptime is None:
            continue
        if settled or (uptime is not None and identity.uptime < uptime):
            settled += 1
        uptime = identity.uptime
        if settled >= SETTLE_READS:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="firmware_not_installed",
            )

    raise HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="firmware_timeout",
    )
