"""AsusRouter firewall module."""

from __future__ import annotations

from operator import attrgetter

from asusrouter.modules.firewall import (
    ARFirewallAction,
    ARFirewallField,
    ARFirewallSourceUniversal,
)
from homeassistant.const import EntityCategory

from ..entity import ARSwitchDescription
from ..helpers import get_filled

SWITCHES: tuple[ARSwitchDescription, ...] = (
    ARSwitchDescription(
        key="firewall",
        translation_key="firewall",
        source=ARFirewallSourceUniversal,
        unique_id_name="Firewall",
        data_fn=get_filled,
        value_fn=lambda data: data.get(ARFirewallField.STATE),
        action_fn=lambda state, _: ARFirewallAction(state=state),
        supported_fn=attrgetter("is_router"),
        entity_category=EntityCategory.CONFIG,
    ),
)
