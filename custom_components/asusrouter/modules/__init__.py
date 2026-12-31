"""AsusRouter feature modules."""

from __future__ import annotations

from ..entity import (
    ARBinarySensorDescription,
    ARButtonDescription,
    AREntityDescription,
    AREventDescription,
    ARLightDescription,
    ARNumberDescription,
    ARSelectDescription,
    ARSensorDescription,
    ARSwitchDescription,
    ARTrackerDescription,
    ARUpdateDescription,
)
from . import (
    aimesh,
    aura,
    clients,
    clock,
    csi,
    ddns,
    dsl,
    firewall,
    firmware,
    led,
    monitored,
    network,
    parental_control,
    port_forwarding,
    ports,
    service,
    speedtest,
    sysinfo,
    system_status,
    temperature,
    traffic,
    vpn,
    wan,
    wifi,
)

BINARY_SENSORS: tuple[ARBinarySensorDescription, ...] = (
    *aimesh.BINARY_SENSORS,
    *csi.BINARY_SENSORS,
    *ddns.BINARY_SENSORS,
    *network.BINARY_SENSORS,
    *speedtest.BINARY_SENSORS,
    *vpn.BINARY_SENSORS,
    *wan.BINARY_SENSORS,
)
BUTTONS: tuple[ARButtonDescription, ...] = (
    *aimesh.BUTTONS,
    *clients.BUTTONS,
    *firmware.BUTTONS,
    *service.BUTTONS,
    *speedtest.BUTTONS,
    *wan.BUTTONS,
)
EVENTS: tuple[AREventDescription, ...] = (*aimesh.EVENTS, *clients.EVENTS)
LIGHTS: tuple[ARLightDescription, ...] = (*aura.LIGHTS, *led.LIGHTS)
NUMBERS: tuple[ARNumberDescription, ...] = (*csi.NUMBERS,)
SELECTS: tuple[ARSelectDescription, ...] = (
    *csi.SELECTS,
    *monitored.SELECTS,
)
SENSORS: tuple[ARSensorDescription, ...] = (
    *aimesh.SENSORS,
    *clients.SENSORS,
    *clock.SENSORS,
    *csi.SENSORS,
    *dsl.SENSORS,
    *monitored.SENSORS,
    *port_forwarding.SENSORS,
    *ports.SENSORS,
    *speedtest.SENSORS,
    *sysinfo.SENSORS,
    *system_status.SENSORS,
    *temperature.SENSORS,
    *traffic.SENSORS,
    *vpn.SENSORS,
    *wan.SENSORS,
)
SWITCHES: tuple[ARSwitchDescription, ...] = (
    *aimesh.SWITCHES,
    *aura.SWITCHES,
    *firewall.SWITCHES,
    *network.SWITCHES,
    *parental_control.SWITCHES,
    *port_forwarding.SWITCHES,
    *vpn.SWITCHES,
    *wan.SWITCHES,
    *wifi.SWITCHES,
)
TRACKERS: tuple[ARTrackerDescription, ...] = (
    *clients.TRACKERS,
    *monitored.TRACKERS,
)
UPDATES: tuple[ARUpdateDescription, ...] = (
    *aimesh.UPDATES,
    *firmware.UPDATES,
)

# Every entity description, defines the coordinators to set up
DESCRIPTIONS: tuple[AREntityDescription, ...] = (
    *BINARY_SENSORS,
    *BUTTONS,
    *EVENTS,
    *LIGHTS,
    *NUMBERS,
    *SELECTS,
    *SENSORS,
    *SWITCHES,
    *TRACKERS,
    *UPDATES,
)
