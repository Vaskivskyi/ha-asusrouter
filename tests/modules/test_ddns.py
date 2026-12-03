"""Tests for the DDNS module."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

from asusrouter.modules.ddns import (
    ARDdnsField,
    ARDdnsServer,
    ARDdnsSourceUniversal,
    ARDdnsStatus,
)
from asusrouter.tools.identifiers import Hostname, IpAddress
import pytest

from custom_components.asusrouter.helpers import get_filled
from custom_components.asusrouter.modules.ddns import BINARY_SENSORS

DESCRIPTION = BINARY_SENSORS[0]

DDNS: dict[ARDdnsField, Any] = {
    ARDdnsField.HOSTNAME: Hostname("example.asuscomm.com"),
    ARDdnsField.HOSTNAME_OLD: None,
    ARDdnsField.IP_ADDRESS: IpAddress.from_value_safe("192.0.2.10"),
    ARDdnsField.REPLACE_STATUS: False,
    ARDdnsField.ACTIVE: True,
    ARDdnsField.SERVER: ARDdnsServer.ASUS,
    ARDdnsField.STATE: True,
    ARDdnsField.STATUS: ARDdnsStatus.SUCCESS,
    ARDdnsField.UPDATED: True,
}


def test_description() -> None:
    """Test that the DDNS keeps its unique_id and default."""

    assert DESCRIPTION.translation_key == "ddns"
    assert DESCRIPTION.unique_id_name == "DDNS"
    assert DESCRIPTION.entity_registry_enabled_default is False
    assert DESCRIPTION.source is ARDdnsSourceUniversal


def test_data() -> None:
    """Test that nothing is read before the DDNS state is."""

    assert DESCRIPTION.data_fn is get_filled


@pytest.mark.parametrize("is_router", [True, False])
def test_supported(is_router: bool) -> None:
    """Test that only a router has the DDNS."""

    assert DESCRIPTION.supported_fn is not None
    assert DESCRIPTION.supported_fn(Mock(is_router=is_router)) is is_router


@pytest.mark.parametrize(
    ("active", "expected"),
    [(True, True), (False, False), (None, False)],
    ids=["active", "inactive", "missing"],
)
def test_value(active: bool | None, expected: bool) -> None:
    """Test that the DDNS is on when the library reports it active."""

    data = {**DDNS, ARDdnsField.ACTIVE: active}

    assert DESCRIPTION.value_fn(data) is expected


def test_attributes() -> None:
    """Test that the DDNS reports its registration."""

    assert DESCRIPTION.attributes_fn is not None
    assert DESCRIPTION.attributes_fn(DDNS) == {
        "enabled": True,
        "hostname": "example.asuscomm.com",
        "ip_address": "192.0.2.10",
        "old_name": None,
        "replace_status": False,
        "server": "WWW.ASUS.COM",
        "status": "200",
        "updated": True,
    }


@pytest.mark.parametrize("status", [ARDdnsStatus.NONE, ARDdnsStatus.UNKNOWN])
def test_attributes_unset(status: ARDdnsStatus) -> None:
    """Test that an unset server and status report nothing."""

    data = {**DDNS, ARDdnsField.SERVER: None, ARDdnsField.STATUS: status}

    assert DESCRIPTION.attributes_fn is not None
    attributes = DESCRIPTION.attributes_fn(data)
    assert attributes["server"] is None
    assert attributes["status"] is None


def test_attributes_unlisted_server() -> None:
    """Test that a provider the library does not list keeps its name."""

    data = {**DDNS, ARDdnsField.SERVER: "DDNS.EXAMPLE.TEST"}

    assert DESCRIPTION.attributes_fn is not None
    assert DESCRIPTION.attributes_fn(data)["server"] == "DDNS.EXAMPLE.TEST"
