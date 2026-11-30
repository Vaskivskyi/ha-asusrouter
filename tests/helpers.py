"""Helpers for unit test modules."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.tools.identifiers import MacAddress

AsyncPatch = Callable[..., AsyncMock]
SyncPatch = Callable[..., Mock]

MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
COMPONENT = Path("custom_components/asusrouter")
DEVICE_DATA = {"key": "value"}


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
