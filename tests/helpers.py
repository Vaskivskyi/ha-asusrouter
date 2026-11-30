"""Helpers for unit test modules."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import Mock, patch

from asusrouter.error import AsusRouterAccessError
from asusrouter.modules.endpoint.error import ARAccessError
from asusrouter.tools.identifiers import MacAddress
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SSL,
    CONF_USERNAME,
)

MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
COMPONENT = Path("custom_components/asusrouter")
DEVICE_DATA = {"key": "value"}
ENTRY_ID = "entry"
HOST = "192.168.1.1"
SERIAL = "SERIAL123"
ENTRY_DATA: dict[str, Any] = {
    CONF_HOST: HOST,
    CONF_USERNAME: "user",
    CONF_PASSWORD: "password",
    CONF_PORT: 8443,
    CONF_SSL: True,
}


def access_error(
    error: ARAccessError | None = None, **attributes: Any
) -> AsusRouterAccessError:
    """Create an access error as the library raises it."""

    if error is None:
        # The library omits the code for a plain HTTP error status
        return AsusRouterAccessError("Access error")

    return AsusRouterAccessError("Access error", error, attributes)


async def assert_setup_entry(
    platform: ModuleType, descriptions: Any, entity_type: type
) -> None:
    """Assert that a platform adds the entities of its descriptions."""

    entry = Mock()
    add_entities = Mock()

    with patch.object(platform, "async_setup_entities") as setup_entities:
        await platform.async_setup_entry(Mock(), entry, add_entities)

    setup_entities.assert_called_once_with(
        entry, descriptions, entity_type, add_entities
    )
