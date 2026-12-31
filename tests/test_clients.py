"""Tests for the clients module."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import Mock, call, patch

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsSourceUniversal,
)
from asusrouter.tools.identifiers import MacAddress
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
import pytest

from custom_components.asusrouter import clients
from custom_components.asusrouter.clients import (
    _get_client_mac,
    async_clean_up_clients,
    async_sync_clients,
    can_remove_client,
    get_client_device_info,
    get_client_link,
    is_client_added,
)
from custom_components.asusrouter.const import (
    CONF_AUTOMATIC_CLIENTS,
    CONF_MACS,
    CONF_OFFLINE_CLIENTS,
    DOMAIN,
    SUBENTRY_CLIENT,
    SUBENTRY_OTHER_CLIENTS,
)
from tests.helpers import ENTRY_ID

ROUTER_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
ROUTER = "aa:bb:cc:dd:ee:01"
REPORTED = "aa:bb:cc:dd:ee:10"
WANTED = "aa:bb:cc:dd:ee:11"
FORGOTTEN = "aa:bb:cc:dd:ee:12"
UNLISTED = "aa:bb:cc:dd:ee:13"
NODE = "aa:bb:cc:dd:ee:02"


def _get_entry(
    data: Any = None,
    success: bool = True,
    mac: Any = ROUTER_MAC,
    offline: bool = False,
    automatic: bool = True,
) -> Mock:
    """Create the entry of a router reporting its clients."""

    coordinator = Mock(
        data={MacAddress.from_value(REPORTED): Mock()}
        if data is None
        else data,
        last_update_success=success,
    )
    entry = Mock(
        entry_id=ENTRY_ID,
        options={
            CONF_AUTOMATIC_CLIENTS: automatic,
            CONF_OFFLINE_CLIENTS: offline,
        },
        subentries={},
    )
    coordinator.config_entry = entry
    entry.runtime_data.coordinators = {ARClientsSourceUniversal: coordinator}
    entry.runtime_data.bridge.identity.mac = mac

    return entry


def _get_registry_entry(unique_id: str, enabled: bool = False) -> Mock:
    """Create an entity registry entry."""

    return Mock(
        unique_id=unique_id,
        entity_id=f"entity.{unique_id}",
        disabled_by=None if enabled else "integration",
    )


@pytest.fixture(name="registries")
def fixture_registries() -> Iterator[tuple[Mock, Mock, Mock]]:
    """Mock the entity and device registries."""

    with (
        patch.object(clients, "er") as er,
        patch.object(clients, "dr") as dr,
    ):
        yield er, er.async_get.return_value, dr.async_get.return_value


def test_get_client_device_info() -> None:
    """Test that a client device has its MAC and is linked to its router."""

    client = ARClient(mac=MacAddress.from_value(REPORTED), name="Phone")

    info = get_client_device_info("router", client.mac, client)

    assert info.connections == {(CONNECTION_NETWORK_MAC, REPORTED)}
    assert info.name == "Phone"
    assert info.via_device_id == "router"


@pytest.mark.parametrize(
    "client", [None, ARClient(mac=MacAddress.from_value(REPORTED))]
)
def test_get_client_device_info_unnamed(client: Any) -> None:
    """Test that a client without a name is named by its MAC."""

    info = get_client_device_info(
        "router", MacAddress.from_value(REPORTED), client
    )

    assert info.name == REPORTED


@pytest.mark.parametrize(
    ("unique_id", "expected"),
    [
        (f"{ROUTER}_{REPORTED}", REPORTED),
        (f"{ROUTER}_{REPORTED}_internet_access", REPORTED),
        # An entity of the router itself
        (f"{ROUTER}_firmware_update", None),
        # An entity of another device
        (f"{REPORTED}_connected", None),
    ],
)
def test_get_client_mac(unique_id: str, expected: str | None) -> None:
    """Test that only an entity of a client has its client MAC."""

    assert _get_client_mac(unique_id, f"{ROUTER}_") == expected


@pytest.mark.parametrize(
    ("device", "expected"),
    [(None, None), (Mock(via_device_id="node"), "node")],
)
def test_get_client_link(
    registries: tuple[Mock, Mock, Mock], device: Any, expected: str | None
) -> None:
    """Test that only a known client has a link."""

    _, _, device_registry = registries
    device_registry.async_get_device_by_connection.return_value = device

    assert get_client_link(Mock(), _get_entry(), REPORTED) == expected
    device_registry.async_get_device_by_connection.assert_called_once_with(
        (CONNECTION_NETWORK_MAC, REPORTED), ENTRY_ID
    )


def _get_client(
    mac: str,
    node: str | None = None,
    online: bool = True,
    name: str | None = None,
) -> ARClient:
    """Create a client connected to a node."""

    return ARClient(
        mac=MacAddress.from_value(mac),
        name=name,
        online=online,
        connection=ARClientConnection(
            node=None if node is None else MacAddress.from_value(node)
        )
        if online
        else None,
    )


def _sync(
    registries: tuple[Mock, Mock, Mock],
    reported: list[ARClient],
    device: Mock,
    success: bool = True,
    entry: Mock | None = None,
) -> Mock:
    """Sync the device of a client, the update mock returned."""

    _, _, device_registry = registries
    devices = {
        (DOMAIN, ROUTER): Mock(id="router"),
        (DOMAIN, NODE): Mock(id="node"),
    }
    device_registry.async_get_device_by_identifier.side_effect = (
        lambda identifier, _: devices.get(identifier)
    )
    coordinator = Mock(
        data={client.mac: client for client in reported},
        last_update_success=success,
    )

    with patch.object(
        clients.dr, "async_entries_for_config_entry", return_value=[device]
    ):
        async_sync_clients(
            Mock(), entry or _get_entry(), coordinator, "router"
        )

    update: Mock = device_registry.async_update_device
    return update


def _get_device(
    link: str | None, *macs: str, identifiers: Any = frozenset()
) -> Mock:
    """Create a client device with its link and MACs."""

    device = Mock(
        id="client",
        identifiers=identifiers,
        connections={(CONNECTION_NETWORK_MAC, mac) for mac in macs},
        config_subentry_id=None,
        via_device_id=link,
    )
    # The name argument names the mock itself
    device.name = "Phone"
    return device


@pytest.mark.parametrize(
    ("link", "client", "expected"),
    [
        ("router", _get_client(REPORTED, NODE), "node"),
        ("node", _get_client(REPORTED, ROUTER), "router"),
        ("node", _get_client(REPORTED, NODE), None),
        # A node not known yet
        ("node", _get_client(REPORTED, FORGOTTEN), "router"),
        # Offline, not telling its node or gone, the last one is kept
        ("node", _get_client(REPORTED, online=False), None),
        ("node", _get_client(REPORTED), None),
        ("node", _get_client(WANTED, ROUTER), None),
        # The node was removed
        (None, _get_client(REPORTED, online=False), "router"),
    ],
)
def test_sync_clients(
    registries: tuple[Mock, Mock, Mock],
    link: str | None,
    client: ARClient,
    expected: str | None,
) -> None:
    """Test that a client is linked to its node, only when it changes."""

    update = _sync(registries, [client], _get_device(link, REPORTED))

    if expected is None:
        update.assert_not_called()
    else:
        update.assert_called_once_with("client", via_device_id=expected)


def test_sync_clients_group(registries: tuple[Mock, Mock, Mock]) -> None:
    """Test that a device of several MACs follows the one online."""

    update = _sync(
        registries,
        [_get_client(REPORTED, online=False), _get_client(WANTED, NODE)],
        _get_device("router", REPORTED, WANTED),
    )

    update.assert_called_once_with("client", via_device_id="node")


@pytest.mark.parametrize(
    ("client", "expected"),
    [
        (_get_client(REPORTED, NODE, name="Tablet"), "Tablet"),
        (_get_client(REPORTED, online=False, name="Tablet"), "Tablet"),
        (_get_client(REPORTED, NODE, name="Phone"), None),
        # Without a reported name the last one is kept
        (_get_client(REPORTED, NODE), None),
        (_get_client(WANTED, NODE, name="Tablet"), None),
    ],
    ids=["renamed", "offline", "same", "unnamed", "gone"],
)
def test_sync_clients_name(
    registries: tuple[Mock, Mock, Mock],
    client: ARClient,
    expected: str | None,
) -> None:
    """Test that a client follows its name, only when it changes."""

    update = _sync(registries, [client], _get_device("node", REPORTED))

    if expected is None:
        assert not any("name" in item.kwargs for item in update.mock_calls)
    else:
        update.assert_called_once_with("client", name=expected)


def test_sync_clients_name_monitored(
    registries: tuple[Mock, Mock, Mock],
) -> None:
    """Test that a monitored client keeps its own name."""

    entry = _get_entry()
    entry.subentries = {"monitored": Mock(subentry_type=SUBENTRY_CLIENT)}
    device = _get_device("node", REPORTED)
    device.config_subentry_id = "monitored"

    _sync(
        registries,
        [_get_client(REPORTED, NODE, name="Tablet")],
        device,
        entry=entry,
    ).assert_not_called()


@pytest.mark.parametrize(
    ("reported", "success", "identifiers"),
    [
        ([_get_client(REPORTED, NODE)], False, frozenset()),
        ([], True, frozenset()),
        # A device of ours is no client
        ([_get_client(REPORTED, NODE)], True, {(DOMAIN, REPORTED)}),
    ],
)
def test_sync_clients_skipped(
    registries: tuple[Mock, Mock, Mock],
    reported: list[ARClient],
    success: bool,
    identifiers: Any,
) -> None:
    """Test that nothing is linked without data or for our own devices."""

    device = _get_device("router", REPORTED, identifiers=identifiers)

    _sync(registries, reported, device, success).assert_not_called()


def test_clean_up_clients(
    registries: tuple[Mock, Mock, Mock],
) -> None:
    """Test that every forgotten client goes, but a monitored one."""

    er, entity_registry, device_registry = registries
    dr: Any = clients.dr
    er.async_entries_for_config_entry.return_value = [
        _get_registry_entry(f"{ROUTER}_{REPORTED}"),
        _get_registry_entry(f"{ROUTER}_{WANTED}"),
        _get_registry_entry(
            f"{ROUTER}_{WANTED}_internet_access", enabled=True
        ),
        _get_registry_entry(f"{ROUTER}_{FORGOTTEN}", enabled=True),
        _get_registry_entry(f"{ROUTER}_firmware_update"),
    ]
    devices = {
        "reported": _get_device("router", REPORTED),
        "monitored": _get_device("router", WANTED),
        "forgotten": _get_device("router", FORGOTTEN),
        # Its entities were removed before
        "empty": _get_device("router", UNLISTED),
        # Waits for the MACs of its subentry
        "waiting": _get_device("router", UNLISTED),
        "router": _get_device(None, identifiers={(DOMAIN, ROUTER)}),
        "without_mac": _get_device("router"),
    }
    for device_id, device in devices.items():
        device.id = device_id
    devices["waiting"].config_subentry_id = "monitored"
    dr.async_entries_for_config_entry.return_value = list(devices.values())

    entry = _get_entry(
        {
            MacAddress.from_value(REPORTED): Mock(reported=True),
            # Kept from an earlier read
            MacAddress.from_value(FORGOTTEN): Mock(reported=False),
        }
    )
    entry.subentries = {
        "monitored": Mock(
            subentry_type=SUBENTRY_CLIENT, data={CONF_MACS: [WANTED]}
        )
    }

    async_clean_up_clients(Mock(), entry)

    entity_registry.async_remove.assert_called_once_with(
        f"entity.{ROUTER}_{FORGOTTEN}"
    )
    assert device_registry.async_remove_device.call_args_list == [
        call("forgotten"),
        call("empty"),
    ]


@pytest.mark.parametrize(
    ("online", "offline", "enabled", "removed"),
    [
        (False, False, False, True),
        (True, False, False, False),
        # It would come back on the next read
        (False, True, False, False),
        # Away from home, but wanted by the user
        (False, False, True, False),
    ],
    ids=["offline", "online", "option", "enabled"],
)
def test_clean_up_clients_offline(
    registries: tuple[Mock, Mock, Mock],
    online: bool,
    offline: bool,
    enabled: bool,
    removed: bool,
) -> None:
    """Test that an offline client goes, unless the user wants it."""

    er, entity_registry, device_registry = registries
    dr: Any = clients.dr
    er.async_entries_for_config_entry.return_value = [
        _get_registry_entry(f"{ROUTER}_{REPORTED}", enabled=enabled)
    ]
    dr.async_entries_for_config_entry.return_value = [
        _get_device("router", REPORTED)
    ]
    data = {MacAddress.from_value(REPORTED): Mock(online=online)}

    async_clean_up_clients(Mock(), _get_entry(data, offline=offline))

    assert entity_registry.async_remove.called is removed
    assert device_registry.async_remove_device.called is removed


def test_clean_up_clients_without_device(
    registries: tuple[Mock, Mock, Mock],
) -> None:
    """Test that a forgotten client without a device loses its entities."""

    er, entity_registry, device_registry = registries
    er.async_entries_for_config_entry.return_value = [
        _get_registry_entry(f"{ROUTER}_{FORGOTTEN}")
    ]
    dr: Any = clients.dr
    dr.async_entries_for_config_entry.return_value = []

    async_clean_up_clients(Mock(), _get_entry())

    entity_registry.async_remove.assert_called_once()
    device_registry.async_remove_device.assert_not_called()


def test_clean_up_clients_without_mac(
    registries: tuple[Mock, Mock, Mock],
) -> None:
    """Test that a device without a MAC has no client entities."""

    er, entity_registry, _ = registries

    async_clean_up_clients(Mock(), _get_entry(mac=None))

    er.async_entries_for_config_entry.assert_not_called()
    entity_registry.async_remove.assert_not_called()


@pytest.mark.parametrize(
    ("data", "success"),
    [
        ({MacAddress.from_value(REPORTED): Mock()}, False),
        # An empty list is no proof that every client is gone
        ({}, True),
        ({MacAddress.from_value(REPORTED): Mock(reported=False)}, True),
    ],
)
def test_clean_up_clients_unread(
    registries: tuple[Mock, Mock, Mock], data: Any, success: bool
) -> None:
    """Test that nothing is removed before the clients are read."""

    _, entity_registry, _ = registries

    with pytest.raises(HomeAssistantError) as error:
        async_clean_up_clients(Mock(), _get_entry(data, success))

    assert error.value.translation_key == "clients_unread"
    entity_registry.async_remove.assert_not_called()


def test_clean_up_clients_no_source(
    registries: tuple[Mock, Mock, Mock],
) -> None:
    """Test that a device without clients cannot clean them up."""

    entry = _get_entry()
    entry.runtime_data.coordinators = {}

    with pytest.raises(HomeAssistantError):
        async_clean_up_clients(Mock(), entry)


@pytest.mark.parametrize(
    ("mac", "expected"),
    [(FORGOTTEN, True), (REPORTED, False)],
)
def test_can_remove_client(mac: str, expected: bool) -> None:
    """Test that only a client the device no longer reports can be removed."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, mac), ("other", "connection")},
        config_subentry_id=None,
    )

    assert can_remove_client(_get_entry(), device) is expected


@pytest.mark.parametrize("offline", [True, False])
def test_can_remove_client_offline(offline: bool) -> None:
    """Test that an offline client can be removed, unless it comes back."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, REPORTED)},
        config_subentry_id=None,
    )
    data = {MacAddress.from_value(REPORTED): Mock(online=False)}

    entry = _get_entry(data, offline=offline)
    assert can_remove_client(entry, device) is not offline


def test_can_remove_client_not_automatic() -> None:
    """Test that an online client can be removed when none is added."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, REPORTED)},
        config_subentry_id=None,
    )
    data = {MacAddress.from_value(REPORTED): Mock(online=True)}

    entry = _get_entry(data, offline=True, automatic=False)
    assert can_remove_client(entry, device) is True


def test_can_remove_client_monitored() -> None:
    """Test that the device of a monitored client is never removed."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, FORGOTTEN)},
        config_subentry_id="subentry",
    )
    entry = _get_entry()
    entry.subentries = {"subentry": Mock(subentry_type=SUBENTRY_CLIENT)}

    with pytest.raises(HomeAssistantError) as raised:
        can_remove_client(entry, device)

    assert raised.value.translation_key == "monitored_client"


def test_can_remove_client_other() -> None:
    """Test that a client among the others is removed when forgotten."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, FORGOTTEN)},
        config_subentry_id="others",
    )
    entry = _get_entry()
    entry.subentries = {"others": Mock(subentry_type=SUBENTRY_OTHER_CLIENTS)}

    assert can_remove_client(entry, device) is True


def test_can_remove_client_unread() -> None:
    """Test that no client is removed before the clients are read."""

    device = Mock(
        connections={(CONNECTION_NETWORK_MAC, FORGOTTEN)},
        config_subentry_id=None,
    )

    assert can_remove_client(_get_entry(success=False), device) is False


@pytest.mark.parametrize(
    ("online", "offline", "monitored", "registered", "expected"),
    [
        (True, False, False, False, True),
        (False, True, False, False, True),
        (False, False, True, False, True),
        # Added before, so a restart keeps it
        (False, False, False, True, True),
        (False, False, False, False, False),
    ],
    ids=["online", "option", "monitored", "registered", "offline"],
)
def test_is_client_added(
    registries: tuple[Mock, Mock, Mock],
    online: bool,
    offline: bool,
    monitored: bool,
    registered: bool,
    expected: bool,
) -> None:
    """Test that an offline client is added only when asked for or known."""

    _, entity_registry, _ = registries
    known = {
        ("device_tracker", DOMAIN, f"{ROUTER}_{REPORTED}"): "device_tracker.a"
    }
    entity_registry.async_get_entity_id.side_effect = lambda *key: (
        known.get(key) if registered else None
    )
    mac = MacAddress.from_value(REPORTED)
    entry = _get_entry({mac: Mock(online=online)}, offline=offline)
    if monitored:
        entry.subentries = {
            "monitored": Mock(
                subentry_type=SUBENTRY_CLIENT, data={CONF_MACS: [REPORTED]}
            )
        }
    coordinator = entry.runtime_data.coordinators[ARClientsSourceUniversal]

    assert is_client_added(coordinator, ROUTER_MAC, mac) is expected


@pytest.mark.parametrize("offline", [True, False])
@pytest.mark.parametrize(
    ("monitored", "registered", "expected"),
    [(False, False, False), (True, False, True), (False, True, True)],
    ids=["new", "monitored", "registered"],
)
def test_is_client_added_not_automatic(
    registries: tuple[Mock, Mock, Mock],
    monitored: bool,
    registered: bool,
    expected: bool,
    offline: bool,
) -> None:
    """Test that only a monitored or known client is added when off."""

    _, entity_registry, _ = registries
    entity_registry.async_get_entity_id.return_value = (
        "device_tracker.a" if registered else None
    )
    mac = MacAddress.from_value(REPORTED)
    entry = _get_entry(
        {mac: Mock(online=True)}, offline=offline, automatic=False
    )
    if monitored:
        entry.subentries = {
            "monitored": Mock(
                subentry_type=SUBENTRY_CLIENT, data={CONF_MACS: [REPORTED]}
            )
        }
    coordinator = entry.runtime_data.coordinators[ARClientsSourceUniversal]

    assert is_client_added(coordinator, ROUTER_MAC, mac) is expected


@pytest.mark.parametrize("enabled", [True, False])
def test_clean_up_clients_not_automatic(
    registries: tuple[Mock, Mock, Mock], enabled: bool
) -> None:
    """Test that online clients go when off, but one with a tracker on."""

    er, entity_registry, device_registry = registries
    dr: Any = clients.dr
    er.async_entries_for_config_entry.return_value = [
        _get_registry_entry(f"{ROUTER}_{REPORTED}", enabled=enabled)
    ]
    dr.async_entries_for_config_entry.return_value = [
        _get_device("router", REPORTED)
    ]
    data = {MacAddress.from_value(REPORTED): Mock(online=True)}

    async_clean_up_clients(Mock(), _get_entry(data, automatic=False))

    assert entity_registry.async_remove.called is not enabled
    assert device_registry.async_remove_device.called is not enabled
