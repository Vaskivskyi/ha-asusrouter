"""AsusRouter entity module."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from asusrouter import AsusRouterError
from asusrouter.modules.action import ARAction
from asusrouter.modules.clock import ARClockSourceUniversal
from asusrouter.modules.firmware import (
    ARFirmwareCommand,
    ARFirmwareNoteLine,
    ARFirmwareState,
)
from asusrouter.modules.firmware.action import (
    ARFirmwareAction,
    ARFirmwareNoteAction,
)
from asusrouter.modules.service import ARServiceError
from asusrouter.modules.source import ARDataSource
from asusrouter.tools.identifiers import MacAddress
from homeassistant.components.binary_sensor import (
    BinarySensorEntityDescription,
)
from homeassistant.components.button import ButtonEntityDescription
from homeassistant.components.device_tracker import ScannerEntityDescription
from homeassistant.components.event import EventEntityDescription
from homeassistant.components.light import LightEntityDescription
from homeassistant.components.number import NumberEntityDescription
from homeassistant.components.select import SelectEntityDescription
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.components.switch import SwitchEntityDescription
from homeassistant.components.update import UpdateEntityDescription
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ARCoordinator, get_sources
from .helpers import (
    get_subentry_device,
    is_monitored_subentry,
    to_identifier,
    to_mac,
    to_unique_id,
)
from .install import async_wait_installed

if TYPE_CHECKING:
    from . import ARConfigEntry, ARRuntimeData
    from .bridge import ARBridge


@dataclass(frozen=True, kw_only=True)
class AREntityDescription(EntityDescription):
    """AsusRouter entity description."""

    source: ARDataSource
    # The name the unique_id is built from, kept for existing entities
    unique_id_name: str = ""
    # Reads the entity data, the device's own when None
    data_fn: Callable[[Any], Any] | None = None
    value_fn: Callable[[Any], Any]
    attributes_fn: Callable[[Any], dict[str, Any]] | None = None
    # Names the entity from its data, its translated name when None
    name_fn: Callable[[Any], str | None] | None = None
    # Whether the data has a live value, always when None
    available_fn: Callable[[Any], bool] | None = None
    # Whether the device reports the entity, always when None
    exists_fn: Callable[[Any], bool] | None = None
    # Whether the device of the entry has the entity, not only its nodes
    on_device: bool = True
    # Source of an AiMesh node by its MAC, None when only the router has it
    node_source: Callable[[MacAddress], ARDataSource] | None = None
    # The node source reports the nodes other entries serve as well
    covers_mesh: bool = False
    # None when every device supports the entity
    supported_fn: Callable[[ARBridge], bool] | None = None
    # Whether the device with the given MAC has the entity, known at setup
    # without reading the source, always when None
    present_fn: Callable[[ARRuntimeData, MacAddress], bool] | None = None
    # Another source the value depends on, None when only on its own
    also_source: ARDataSource | None = None
    # The source is read only while an enabled entity needs it, never at
    # setup
    on_demand: bool = False
    # Reads the keys of an entity each from the data, a single one when None
    keys_fn: Callable[[Any], Iterable[Any]] | None = None
    # Reads the data of a key
    item_fn: Callable[[Any, Any], Any] | None = None
    # Builds the name the unique_id of a key is built from
    unique_id_fn: Callable[[Any], str] | None = None
    # Builds the translation placeholders of a key
    placeholders_fn: Callable[[Any], dict[str, str]] | None = None
    # Whether a new key gets its entity, from the MAC of the device and the
    # key, always when None
    new_key_fn: (
        Callable[[ARCoordinator[Any], MacAddress, Any], bool] | None
    ) = None
    # Removes the entity of a key the device stops reporting, otherwise it
    # stays unavailable
    remove_missing: bool = False
    # Builds the device of a key linked to the device id, from the MAC of the
    # device, the key and its data, the device itself when None
    device_info_fn: (
        Callable[[MacAddress, str | None, Any, Any], DeviceInfo] | None
    ) = None
    # Gets the subentry a key belongs to, then the entity belongs to the
    # device of the subentry, the entry itself when None
    subentry_fn: Callable[[ARConfigEntry, Any], str | None] | None = None
    # An entity for each subentry of this type, keyed by the subentry id
    subentry_type: str | None = None
    # Reads the data of the current subentry of the key
    subentry_item_fn: (
        Callable[[ARConfigEntry, Any, ConfigSubentry], Any] | None
    ) = None


@dataclass(frozen=True, kw_only=True)
class ARToggleDescription(AREntityDescription):
    """AsusRouter description of an entity turned on and off."""

    # Builds the action turning the entity on or off from its data
    action_fn: Callable[[bool, Any], ARAction]


@dataclass(frozen=True, kw_only=True)
class ARBinarySensorDescription(
    AREntityDescription, BinarySensorEntityDescription
):
    """AsusRouter binary sensor description."""

    # Not used with a state of the bridge
    value_fn: Callable[[Any], Any] = lambda _: None
    # Reads the state from the bridge, from the data when None
    bridge_fn: Callable[[ARBridge], bool] | None = None


@dataclass(frozen=True, kw_only=True)
class ARButtonDescription(AREntityDescription, ButtonEntityDescription):
    """AsusRouter button description."""

    # A button has no state, its source only follows the device
    value_fn: Callable[[Any], Any] = lambda _: None
    # Builds the action the button runs on the device from its data
    action_fn: Callable[[Any], ARAction] | None = None
    # Runs in Home Assistant instead of an action on the device
    press_fn: Callable[[HomeAssistant, ARConfigEntry], None] | None = None
    # Installs a firmware instead of running an action
    install_command: ARFirmwareCommand | None = None
    # Runs a task showing its result by the coordinator, instead of an action
    run_fn: Callable[[ARCoordinator[Any]], Awaitable[None]] | None = None


@dataclass(frozen=True, kw_only=True)
class AREventDescription(AREntityDescription, EventEntityDescription):
    """AsusRouter event description, one event type each."""

    # An event has no state, it fires on changes between two reads
    value_fn: Callable[[Any], Any] = lambda _: None
    # Gets the items which changed from the previous data to the current one
    changes_fn: Callable[[Any, Any], Iterable[Any]]
    # Reads the attributes of the event of an item
    event_attributes_fn: Callable[[Any], dict[str, Any]]


@dataclass(frozen=True, kw_only=True)
class ARLightDescription(ARToggleDescription, LightEntityDescription):
    """AsusRouter light description."""

    # Reads the effects the light can show, a light without effects when None
    effects_fn: Callable[[Any], tuple[str, ...] | None] | None = None
    # Reads the effect, None when no effect is shown
    effect_fn: Callable[[Any], str | None] | None = None
    # Reads the RGB color, a light without colors when None
    rgb_fn: Callable[[Any], tuple[int, int, int] | None] | None = None
    # Reads the brightness on 0..255
    brightness_fn: Callable[[Any], int | None] | None = None
    # Builds the action turning the light on with the requested settings,
    # the plain action when None
    turn_on_fn: Callable[[dict[str, Any], Any], ARAction] | None = None


@dataclass(frozen=True, kw_only=True)
class ARNumberDescription(AREntityDescription, NumberEntityDescription):
    """AsusRouter number description."""

    # Sets the value
    set_fn: Callable[[ARCoordinator[Any], float], Awaitable[None]]


@dataclass(frozen=True, kw_only=True)
class ARSelectDescription(AREntityDescription, SelectEntityDescription):
    """AsusRouter select description, the value is the current option."""

    # Builds the action selecting an option from the data
    select_fn: Callable[[str, Any], ARAction] | None = None
    # Reads the options which are not known before
    options_fn: Callable[[Any], Iterable[str]] | None = None
    # Selects an option without a single action
    run_fn: Callable[[ARCoordinator[Any], str], Awaitable[None]] | None = None


@dataclass(frozen=True, kw_only=True)
class ARSensorDescription(AREntityDescription, SensorEntityDescription):
    """AsusRouter sensor description."""


@dataclass(frozen=True, kw_only=True)
class ARLastSeenDescription(ARSensorDescription):
    """AsusRouter description of when a client was last seen."""

    # The sensor follows the client itself
    value_fn: Callable[[Any], Any] = lambda _: None


@dataclass(frozen=True, kw_only=True)
class ARSwitchDescription(ARToggleDescription, SwitchEntityDescription):
    """AsusRouter switch description."""


@dataclass(frozen=True, kw_only=True)
class ARTrackerDescription(AREntityDescription, ScannerEntityDescription):
    """AsusRouter device tracker description."""

    # Reads the IP address of the tracked device
    ip_fn: Callable[[Any], str | None]
    # Reads the hostname of the tracked device
    hostname_fn: Callable[[Any], str | None]
    # Reads the attributes enabled in the options, none can be when None
    option_attributes_fn: (
        Callable[[ARConfigEntry, Any], dict[str, Any]] | None
    ) = None


@dataclass(frozen=True, kw_only=True)
class ARUpdateDescription(AREntityDescription, UpdateEntityDescription):
    """AsusRouter update description."""

    # The installed version is the value, the latest one is read here
    latest_fn: Callable[[Any], str | None]
    # Reads the release notes, none when None
    release_notes_fn: Callable[[Any], Iterable[ARFirmwareNoteLine]] | None = (
        None
    )
    # Requests the release notes once they are opened, not in the data
    release_notes_action_fn: (
        Callable[[MacAddress], ARFirmwareNoteAction] | None
    ) = None
    # Installs the update, only shown when None
    install_command: ARFirmwareCommand | None = None
    # Installs the update of a node through the router
    install_action_fn: Callable[[MacAddress], ARAction] | None = None
    # Progress of the installation in percent, not reported when None
    install_progress_fn: Callable[[Any], int | None] | None = None
    # Whether the installation on the AI board failed, None for a node which
    # does not report it
    install_failed_fn: Callable[[Any], bool] | None = None
    # Whether the device can install the update
    installable_fn: Callable[[ARBridge], bool] | None = None
    # Whether the current data lets the device install it, always when None
    installable_data_fn: Callable[[Any, MacAddress], bool] | None = None


def _get_data(
    coordinator: ARCoordinator[Any],
    description: AREntityDescription,
    mac: MacAddress,
) -> Any:
    """Get the data of an entity of the device with the given MAC."""

    if description.data_fn is not None:
        return description.data_fn(coordinator.data)

    return coordinator.get_device(mac)


def _get_targets[DescriptionT: AREntityDescription](
    runtime_data: ARRuntimeData,
    descriptions: Iterable[DescriptionT],
) -> list[tuple[ARCoordinator[Any], DescriptionT, MacAddress]]:
    """Get the coordinator and the MAC of every supported entity."""

    mac = runtime_data.bridge.identity.mac
    # Entities are tied to the device MAC, nothing to attach them to
    if mac is None:
        return []

    coordinators = runtime_data.coordinators
    targets: list[tuple[ARCoordinator[Any], DescriptionT, MacAddress]] = []

    for description in get_supported(descriptions, runtime_data.bridge):
        targets.extend(
            (coordinators[source], description, target_mac)
            for source, target_mac in get_sources(
                runtime_data, description, mac
            )
        )

    return targets


class AREntity(CoordinatorEntity[ARCoordinator[Any]]):
    """AsusRouter entity of a single device."""

    _attr_has_entity_name = True

    entity_description: AREntityDescription

    def __init__(
        self,
        coordinator: ARCoordinator[Any],
        description: AREntityDescription,
        mac: MacAddress,
        key: Any = None,
    ) -> None:
        """Initialize the entity for the device with the given MAC."""

        super().__init__(coordinator)

        self.entity_description = description
        self._mac = mac
        self._key = key
        # Set once the entity leaves Home Assistant
        self.removed = False
        config_entry = coordinator.config_entry
        subentry_fn = description.subentry_fn
        self.subentry_id: str | None = (
            key
            if description.subentry_type is not None
            else None
            if subentry_fn is None
            else subentry_fn(config_entry, key)
        )

        unique_id_fn = description.unique_id_fn
        unique_id_name = (
            description.unique_id_name
            if unique_id_fn is None
            else unique_id_fn(key)
        )
        identifier = to_identifier(mac)
        self._attr_unique_id = to_unique_id(f"{to_mac(mac)}_{unique_id_name}")
        self._attr_device_info = DeviceInfo(identifiers={identifier})
        if self.subentry_id is not None and is_monitored_subentry(
            config_entry, self.subentry_id
        ):
            # The subentry names its device, never the key
            self._attr_device_info = None
            self.device_entry = get_subentry_device(
                coordinator.hass, config_entry, self.subentry_id
            )
        elif (device_info_fn := description.device_info_fn) is not None:
            via_device_id = dr.async_get_device_id_by_identifier(
                coordinator.hass,
                identifier,
                config_entry_id=config_entry.entry_id,
            )
            self._attr_device_info = device_info_fn(
                mac, via_device_id, key, self._device_data
            )

        self._placeholders = dict(description.translation_placeholders or {})
        if (placeholders_fn := description.placeholders_fn) is not None:
            self._placeholders.update(placeholders_fn(key))
            self._attr_translation_placeholders = self._placeholders
        self._update_name()

    def _read[ValueT](
        self, read_fn: Callable[[Any], ValueT] | None
    ) -> ValueT | None:
        """Read a value from the data of this entity.

        None without a reader or without data.
        """

        if read_fn is None or (data := self._device_data) is None:
            return None

        return read_fn(data)

    @property
    def _value(self) -> Any:
        """Return the value of this entity, None without data."""

        return self._read(self.entity_description.value_fn)

    @property
    def _device_data(self) -> Any:
        """Return the data of this entity, of its key when it has one."""

        description = self.entity_description
        data = _get_data(self.coordinator, description, self._mac)
        if data is None:
            return None

        if (subentry_item_fn := description.subentry_item_fn) is not None:
            config_entry = self.coordinator.config_entry
            subentry = config_entry.subentries.get(self._key)
            return (
                None
                if subentry is None
                else subentry_item_fn(config_entry, data, subentry)
            )

        item_fn = description.item_fn
        return data if item_fn is None else item_fn(data, self._key)

    def _update_name(self) -> None:
        """Fill the name placeholder from its data, when it names itself."""

        description = self.entity_description
        name_fn = description.name_fn
        if name_fn is None or (data := self._device_data) is None:
            return

        # A missing name keeps the last one
        if (name := name_fn(data)) is not None:
            self._attr_translation_placeholders = {
                **self._placeholders,
                "name": name,
            }

    async def async_will_remove_from_hass(self) -> None:
        """Mark the entity removed, so its key can be added again."""

        await super().async_will_remove_from_hass()
        self.removed = True

    async def async_added_to_hass(self) -> None:
        """Read an on-demand source as soon as an entity needs it."""

        await super().async_added_to_hass()

        # Otherwise its first value waits for the next poll
        if self.entity_description.on_demand and self.coordinator.data is None:
            await self.coordinator.async_request_refresh()

        # Listening keeps the other source read, whatever else needs it
        if (also_source := self.entity_description.also_source) is None:
            return
        coordinators = self.coordinator.config_entry.runtime_data.coordinators
        if (also := coordinators.get(also_source)) is not None:
            self.async_on_remove(
                also.async_add_listener(self._handle_coordinator_update)
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Rename the entity from the new data before writing its state."""

        self._update_name()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return whether the device is in the data with a live value."""

        if not super().available:
            return False

        data = self._device_data
        if data is None:
            return False

        available_fn = self.entity_description.available_fn
        return available_fn is None or available_fn(data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the attributes from the device data."""

        return self._read(self.entity_description.attributes_fn)

    async def _async_run_action(
        self, action: ARAction, *, refresh: bool = True
    ) -> None:
        """Run an action on the device."""

        api = self.coordinator.config_entry.runtime_data.bridge.api
        placeholders = {"entity": self.entity_id}

        try:
            result = await api.async_run_action(action)
        except AsusRouterError as ex:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders=placeholders,
            ) from ex
        if getattr(result, "error", None) is ARServiceError.RADIO_IN_USE:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="radio_in_use",
                translation_placeholders=placeholders,
            )
        if not result:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_not_applied",
                translation_placeholders=placeholders,
            )

        # Otherwise the new state waits for the next poll
        if refresh:
            await self.coordinator.async_refresh()

    async def _async_install_firmware(
        self, command: ARFirmwareCommand
    ) -> None:
        """Install the offered firmware and wait until the device is back."""

        coordinator = self.coordinator
        config_entry = coordinator.config_entry
        bridge = config_entry.runtime_data.bridge

        if bridge.installing:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="firmware_installing",
            )

        # The group can have an update for the nodes only
        firmware = coordinator.data
        restarts = isinstance(firmware, ARFirmwareState) and firmware.web.state

        bridge.installing = True
        coordinator.async_update_listeners()
        try:
            # A restart is seen by the uptime falling below its last value
            with suppress(AsusRouterError):
                await bridge.async_fetch(ARClockSourceUniversal)
            await self._async_run_action(
                ARFirmwareAction(command=command), refresh=False
            )
            if restarts:
                await async_wait_installed(config_entry)
        finally:
            bridge.installing = False
            if config_entry.state is ConfigEntryState.LOADED:
                await coordinator.async_refresh()
                coordinator.async_update_listeners()


class ARToggleEntity(AREntity):
    """AsusRouter entity turned on and off."""

    entity_description: ARToggleDescription

    @property
    def is_on(self) -> bool | None:
        """Return the entity state."""

        value: bool | None = self._value
        return value

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the entity on."""

        await self._async_set_state(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the entity off."""

        await self._async_set_state(False)

    async def _async_set_state(self, state: bool) -> None:
        """Turn the entity on or off."""

        await self._async_run_action(
            self.entity_description.action_fn(state, self._device_data)
        )


def get_supported[DescriptionT: AREntityDescription](
    descriptions: Iterable[DescriptionT], bridge: ARBridge
) -> list[DescriptionT]:
    """Get the descriptions the device supports."""

    return [
        description
        for description in descriptions
        if description.supported_fn is None or description.supported_fn(bridge)
    ]


def _exists(
    coordinator: ARCoordinator[Any],
    description: AREntityDescription,
    mac: MacAddress,
    device_mac: MacAddress | None,
) -> bool | None:
    """Get whether the device with the given MAC has the entity.

    None while not known yet.
    """

    exists_fn = description.exists_fn
    if exists_fn is None:
        return True
    # Nothing was read yet
    if coordinator.data is None:
        return None

    data = _get_data(coordinator, description, mac)
    if data is None:
        # A node missing from the data is offline, while the device itself
        # does not report the entity
        return None if mac != device_mac else False

    return exists_fn(data)


@callback
def async_setup_entities[DescriptionT: AREntityDescription, EntityT: AREntity](
    config_entry: ARConfigEntry,
    descriptions: Iterable[DescriptionT],
    entity_type: Callable[..., EntityT],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the entities of the device and its AiMesh nodes as they appear."""

    runtime_data = config_entry.runtime_data
    device_mac = runtime_data.bridge.identity.mac
    targets = _get_targets(runtime_data, descriptions)
    pending = [target for target in targets if not _is_keyed(target[1])]
    # The entities of every key read so far, by the target reading them
    keyed: list[
        tuple[
            tuple[ARCoordinator[Any], DescriptionT, MacAddress],
            dict[Any, EntityT],
        ]
    ] = [(target, {}) for target in targets if _is_keyed(target[1])]
    # New keys can appear on every update
    keyed_coordinators = {target[0] for target, _ in keyed}
    listeners: dict[ARCoordinator[Any], CALLBACK_TYPE] = {}

    @callback
    def _async_add_entities() -> None:
        """Add the entities known to exist by now."""

        nonlocal pending

        # A read ending during the unload finds every entity removed
        if config_entry.state is ConfigEntryState.UNLOAD_IN_PROGRESS:
            return

        entities = _async_update_keys(config_entry, keyed, entity_type)
        waiting: list[tuple[ARCoordinator[Any], DescriptionT, MacAddress]] = []
        for target in pending:
            exists = _exists(*target, device_mac)
            if exists is None:
                waiting.append(target)
            elif exists:
                entities.append(entity_type(*target))
        pending = waiting

        _async_add_by_subentry(async_add_entities, entities)

        # Stop listening to the coordinators nothing waits for
        waited = {target[0] for target in pending} | keyed_coordinators
        for coordinator in listeners.keys() - waited:
            listeners.pop(coordinator)()

    _async_add_entities()

    # A coordinator without entities polls only while something waits for it
    for coordinator in {target[0] for target in pending} | keyed_coordinators:
        listeners[coordinator] = coordinator.async_add_listener(
            _async_add_entities
        )

    @callback
    def _async_remove_listeners() -> None:
        """Stop listening to the coordinators."""

        for remove_listener in listeners.values():
            remove_listener()
        listeners.clear()

    config_entry.async_on_unload(_async_remove_listeners)


@callback
def _async_add_by_subentry(
    async_add_entities: AddConfigEntryEntitiesCallback,
    entities: Iterable[AREntity],
) -> None:
    """Add the entities of each subentry apart, else their devices move."""

    groups: dict[str | None, list[AREntity]] = {}
    for entity in entities:
        groups.setdefault(entity.subentry_id, []).append(entity)
    for subentry_id, group in groups.items():
        async_add_entities(group, config_subentry_id=subentry_id)


def _is_keyed(description: AREntityDescription) -> bool:
    """Check whether the description has an entity for each key."""

    return (
        description.keys_fn is not None
        or description.subentry_type is not None
    )


def _get_keys(
    coordinator: ARCoordinator[Any],
    description: AREntityDescription,
    mac: MacAddress,
) -> set[Any] | None:
    """Get the keys the device with the given MAC reports, None unread."""

    # A failed read keeps the entities, as an offline node does
    if (
        not _is_keyed(description)
        or coordinator.data is None
        or not coordinator.last_update_success
        or (data := _get_data(coordinator, description, mac)) is None
    ):
        return None

    if (keys_fn := description.keys_fn) is not None:
        return set(keys_fn(data))

    subentries = coordinator.config_entry.subentries
    return {
        subentry_id
        for subentry_id, subentry in subentries.items()
        if subentry.subentry_type == description.subentry_type
    }


def _is_gone(entity: AREntity) -> bool:
    """Check whether the entity was removed from Home Assistant."""

    if entity.removed:
        return True

    # A disabled entity never enters Home Assistant, so nothing marks it
    entry = entity.registry_entry
    return (
        entry is not None
        and entry.disabled
        and er.async_get(entity.coordinator.hass).async_get(entry.id) is None
    )


@callback
def _async_update_keys[DescriptionT: AREntityDescription, EntityT: AREntity](
    config_entry: ARConfigEntry,
    keyed: list[
        tuple[
            tuple[ARCoordinator[Any], DescriptionT, MacAddress],
            dict[Any, EntityT],
        ]
    ],
    entity_type: Callable[..., EntityT],
) -> list[EntityT]:
    """Get the entities of new keys, removing those of missing ones."""

    entities: list[EntityT] = []
    for target, known in keyed:
        keys = _get_keys(*target)
        if keys is None:
            continue

        # Removed with its subentry, the key comes back on its own
        for key in [key for key, entity in known.items() if _is_gone(entity)]:
            del known[key]
        coordinator, description, mac = target
        new_key_fn = description.new_key_fn
        for key in keys - known.keys():
            if new_key_fn is not None and not new_key_fn(
                coordinator, mac, key
            ):
                continue
            known[key] = entity_type(*target, key)
            entities.append(known[key])
        # An empty read is no proof that every key is gone
        if target[1].remove_missing and keys:
            for key in known.keys() - keys:
                _async_remove_entity(config_entry, known.pop(key))

    return entities


@callback
def _async_remove_entity(
    config_entry: ARConfigEntry, entity: AREntity
) -> None:
    """Remove an entity and its registry entry."""

    registry = er.async_get(entity.coordinator.hass)
    for entry in er.async_entries_for_config_entry(
        registry, config_entry.entry_id
    ):
        # Removing the entry removes the entity
        if entry.unique_id == entity.unique_id:
            registry.async_remove(entry.entity_id)
