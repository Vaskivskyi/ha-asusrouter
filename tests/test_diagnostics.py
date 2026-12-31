"""Tests for the diagnostics module."""

from __future__ import annotations

from unittest.mock import Mock

from asusrouter.modules.common.device import AROperationMode
from asusrouter.modules.led import ARLedField, ARLedSourceUniversal
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import Password, Ssid
from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME

from custom_components.asusrouter.const import (
    CONF_MACS,
    CONF_VPN_PROFILES,
    DATA_ADOPTED,
)
from custom_components.asusrouter.diagnostics import (
    async_get_config_entry_diagnostics,
)
from tests.helpers import MAC


async def test_diagnostics() -> None:
    """Test that the diagnostics report the device and its data redacted."""

    identity = Mock(
        brand="ASUSTek",
        firmware="3.0.0.4.388.24000_0",
        model="RT-AX88U",
        model_original="RT-AX88U",
        operation_mode=AROperationMode.ROUTER,
        support={"led": True},
        wifi={ARWiFiBand.BAND_2G1: 0},
    )
    coordinator = Mock(
        last_update_success=True,
        data={
            ARLedField.STATE: True,
            MAC: {"password": Password("secret"), "ssid_fh": Ssid("Example")},
            "name": "Example",
            "ssid": "Example",
            "ssid_parent": Ssid("Example"),
        },
    )
    entry = Mock()
    entry.as_dict.return_value = {
        "data": {
            CONF_HOST: "192.0.2.1",
            CONF_PASSWORD: "secret",
            CONF_USERNAME: "admin",
            DATA_ADOPTED: [str(MAC)],
        },
        "subentries": [
            {
                "data": {
                    CONF_MACS: (str(MAC),),
                    CONF_VPN_PROFILES: ("openvpn_worker",),
                },
                "title": "Example",
            }
        ],
        "version": 6,
        "title": "Example",
        "unique_id": "example",
    }
    entry.runtime_data.bridge.identity = identity
    entry.runtime_data.coordinators = {ARLedSourceUniversal: coordinator}
    entry.runtime_data.nodes = [MAC]

    assert await async_get_config_entry_diagnostics(Mock(), entry) == {
        "entry": {
            "data": {
                CONF_HOST: REDACTED,
                CONF_PASSWORD: REDACTED,
                CONF_USERNAME: REDACTED,
                # The same pseudonym as in the data of the device
                DATA_ADOPTED: [str(MAC.mask())],
            },
            "subentries": [
                {
                    "data": {
                        CONF_MACS: [str(MAC.mask())],
                        CONF_VPN_PROFILES: REDACTED,
                    },
                    "title": REDACTED,
                }
            ],
            "version": 6,
            "title": REDACTED,
            "unique_id": REDACTED,
        },
        "device": {
            "brand": "ASUSTek",
            "firmware": "3.0.0.4.388.24000_0",
            "model": "RT-AX88U",
            "model_original": "RT-AX88U",
            "operation_mode": "router",
            "support": {"led": True},
            "wifi": {"2g1": 0},
        },
        "nodes": 1,
        "sources": [
            {
                "source": "ARLedSource",
                "last_update_success": True,
                "data": {
                    str(MAC.mask()): {
                        "password": REDACTED,
                        "ssid_fh": REDACTED,
                    },
                    "name": REDACTED,
                    "ssid": REDACTED,
                    "ssid_parent": REDACTED,
                    "state": True,
                },
            }
        ],
    }
