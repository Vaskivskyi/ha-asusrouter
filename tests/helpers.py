"""Helpers for unit test modules."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from asusrouter.tools.identifiers import MacAddress

AsyncPatch = Callable[..., AsyncMock]
SyncPatch = Callable[..., Mock]

MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
COMPONENT = Path("custom_components/asusrouter")
DEVICE_DATA = {"key": "value"}
