<!-- This file is generated from `readme/` by `scripts/build_readme.py`. Do not edit it directly. -->

<!-- ha-marketplace:exclude-start -->

[![GitHub Release](https://img.shields.io/github/release/Vaskivskyi/ha-asusrouter.svg?style=for-the-badge&color=blue)](https://github.com/Vaskivskyi/ha-asusrouter/releases) [![License](https://img.shields.io/github/license/Vaskivskyi/ha-asusrouter.svg?style=for-the-badge&color=yellow)](LICENSE)<a href="https://github.com/Vaskivskyi/ha-asusrouter/actions/workflows/build.yaml"><img src="https://img.shields.io/github/actions/workflow/status/Vaskivskyi/ha-asusrouter/build.yaml?branch=main&style=for-the-badge" alt="Build Status" align="right" /></a><br/>
[![Marketplace](https://img.shields.io/badge/MARKETPLACE-AsusRouter-blue.svg?style=for-the-badge)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Vaskivskyi&repository=ha-asusrouter&category=integration) [![Community forum discussion](https://img.shields.io/badge/COMMUNITY-FORUM-success?style=for-the-badge&color=yellow)](https://community.home-assistant.io/t/custom-component-asusrouter-integration/416111)<br/>
[![Installations](https://img.shields.io/endpoint?url=https://ha-analytics.vaskivskyi.com/badges/asusrouter/total.json&style=for-the-badge&color=blue)](https://github.com/Vaskivskyi/ha-analytics)

<!-- ha-marketplace:exclude-end -->

<div align="center">

![AsusRouter](https://asusrouter.vaskivskyi.com/logo-small.svg)

</div>

[☕ Buy Me A Coffee](https://www.buymeacoffee.com/vaskivskyi) | [📖 Docs](https://asusrouter.vaskivskyi.com/integration/) | [📑 Changelog](https://asusrouter.vaskivskyi.com/changelog/integration/) | [💬 Discord](https://discord.gg/SepFHSj2nw) | ⭐️ Star: [Library](https://github.com/Vaskivskyi/asusrouter) & [Integration](https://github.com/Vaskivskyi/ha-asusrouter)

## AsusRouter

**AsusRouter** is the Home Assistant integration of the AsusRouter project to monitor and control your network devices: routers, AiMesh nodes and repeaters running ASUSWRT, stock firmware, [ASUSWRT-Merlin](https://www.asuswrt-merlin.net/) or [Gnuton](https://gnuton.asuswrt-merlin.net/). It is built on the [AsusRouter library](https://github.com/Vaskivskyi/asusrouter)

The integration talks directly to the device API, the same way the ASUS Router mobile app does. Everything stays local; no cloud account is needed

## Documentation

The full documentation is on the [AsusRouter website](https://asusrouter.vaskivskyi.com/integration/): [Installation](https://asusrouter.vaskivskyi.com/integration/installation/), [Configuration](https://asusrouter.vaskivskyi.com/integration/configuration/), [Features](https://asusrouter.vaskivskyi.com/integration/features/) and [FAQ](https://asusrouter.vaskivskyi.com/integration/faq/)

> [!IMPORTANT]
> Updating from a 0.x version? Read [Migrating from 0.x](https://asusrouter.vaskivskyi.com/integration/migration/) first: entities, events and services have changed

## Requirements

- A device running ASUSWRT: stock firmware, [ASUSWRT-Merlin](https://www.asuswrt-merlin.net/) or [Gnuton](https://gnuton.asuswrt-merlin.net/)
- Home Assistant `2026.12.0` or newer
- Username and password you use to log in to the device

Firmware `5.x.x` of some DSL models is **not supported**: it is not ASUSWRT. Tested devices and their firmware are listed on the [Devices](https://asusrouter.vaskivskyi.com/devices/) page

> [!NOTE]
> The integration can have issues when it runs at the same time as the Home Assistant core ASUSWRT integration: both use the `asusrouter` library, and they may need different versions of it. Check [Integration compatibility](https://asusrouter.vaskivskyi.com/compatibility/integration/) for the versions that work together

> [!WARNING]
> Version `388.10` of ASUSWRT-Merlin is not supported: its web server crashes. Use `388.10_2` or newer, or `388.9_2` or older

## Features

- System status: CPU, RAM, temperatures, uptime, load average
- Clients: device trackers, client counts, connection events, monitored clients with combined trackers
- AiMesh: every node as its own device, backhaul, node firmware, node events
- WAN and internet status, including dual WAN and WAN aggregation
- Traffic and speed of every link the device reports
- WiFi radios and networks, including guest and SDN networks
- VPN clients and servers, WireGuard and OpenVPN peers
- Ports, port forwarding, parental control, DDNS
- LED, Aura RGB, firmware updates, reboot and service restarts

What is created depends on the device and its firmware: entities exist only for what the device reports. [Full list of features](https://asusrouter.vaskivskyi.com/integration/features/)

## Setup

Go to **Settings** > **Devices & services** > **Add integration** and select **AsusRouter**

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=asusrouter)
<!-- ha-marketplace:exclude-end -->

The setup asks for:

- Hostname or IP address of the device
- Username and password you use to log in to the device
- Port, `0` for the default one (`8443` with SSL, `80` without)
- Whether to use an SSL connection (on by default)

Entities are created from what the device reports. **Configure** in the entry menu has a few [additional options](https://asusrouter.vaskivskyi.com/integration/configuration/#additional-options) for clients. Connection settings can be changed later with **Reconfigure** in the entry menu

<!-- ha-marketplace:exclude-start -->

## Installation

#### Marketplace

On Home Assistant 2026.11 and newer, go to **Settings** > **Marketplace**, search for `AsusRouter` and select **Install**

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Vaskivskyi&repository=ha-asusrouter&category=integration)

If you use HACS: `HACS -> Integrations -> Explore & Download Repositories -> AsusRouter`

#### Manual

Copy `custom_components/asusrouter/` of the [latest release](https://github.com/Vaskivskyi/ha-asusrouter/releases/latest) to `custom_components/asusrouter/` in your Home Assistant configuration folder and restart Home Assistant

## :loudspeaker: Do you want to add AsusRouter to the default HA Core integrations?

:+1: Vote for the feature request!

[Add AsusRouter integration to HA Core - Feature Requests - Home Assistant Community (home-assistant.io)](https://community.home-assistant.io/t/add-asusrouter-integration-to-ha-core/515756?u=vaskivskyi)

## Supported devices

AsusRouter supports virtually every ASUSWRT-powered device. The list below is based on reports from users: other devices with compatible firmware should work as well. Each model links to its page; the **find it** links point to Amazon[^amazon]

<details>
<summary><b>WiFi 8 | 802.11bn</b> — 5 devices</summary>

**💛 Expected to work:** [GT-BN96X](https://asusrouter.vaskivskyi.com/devices/GT-BN96X/) ([find it](https://link.amazon/B01JM8xoX)), [GT-BN98](https://asusrouter.vaskivskyi.com/devices/GT-BN98/) ([find it](https://link.amazon/B0cfBZqgf)), [GT-BN98 Pro](https://asusrouter.vaskivskyi.com/devices/GT-BN98Pro/) ([find it](https://link.amazon/B0fzQknta)), [ZenWiFi BN12](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBN12/) ([find it](https://link.amazon/B01e3QH3b)), [ZenWiFi BN12X](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBN12X/) ([find it](https://link.amazon/B05jTe1RK))

</details>

<details>
<summary><b>WiFi 7 | 802.11be</b> — 48 devices</summary>

**💚 Confirmed:** [GT-BE98](https://asusrouter.vaskivskyi.com/devices/GT-BE98/) ([find it](https://link.amazon/B0dirdIaI)), [GT-BE98 Pro](https://asusrouter.vaskivskyi.com/devices/GT-BE98Pro/) ([find it](https://link.amazon/B04wqFz4r)), [GT-BE19000](https://asusrouter.vaskivskyi.com/devices/GT-BE19000/) ([find it](https://link.amazon/B02YeybWG)), [GT-BE19000AI](https://asusrouter.vaskivskyi.com/devices/GT-BE19000AI/) ([find it](https://link.amazon/B0aWY1dRN)), [RP-BE58](https://asusrouter.vaskivskyi.com/devices/RP-BE58/) ([find it](https://link.amazon/B0c45qhVY)), [RT-BE58U](https://asusrouter.vaskivskyi.com/devices/RT-BE58U/) ([find it](https://link.amazon/B00ZPNxMA)), [RT-BE58U V2](https://asusrouter.vaskivskyi.com/devices/RT-BE58UV2/) ([find it](https://link.amazon/B018hfL8X)), [RT-BE82U](https://asusrouter.vaskivskyi.com/devices/RT-BE82U/) ([find it](https://link.amazon/B06gXC9Dh)), [RT-BE86U](https://asusrouter.vaskivskyi.com/devices/RT-BE86U/) ([find it](https://link.amazon/B0eDQufQa)), [RT-BE88U](https://asusrouter.vaskivskyi.com/devices/RT-BE88U/) ([find it](https://link.amazon/B0fJ4TCpv)), [RT-BE92U](https://asusrouter.vaskivskyi.com/devices/RT-BE92U/) ([find it](https://link.amazon/B0cBuJuWO)), [TUF-BE6500](https://asusrouter.vaskivskyi.com/devices/TUF-BE6500/) ([find it](https://link.amazon/B01lLPkV2)), [TUF-BE9400](https://asusrouter.vaskivskyi.com/devices/TUF-BE9400/) ([find it](https://link.amazon/B04q7rgtj)), [ZenWiFi BD4](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBD4/) ([find it](https://link.amazon/B0fII76aM)), [ZenWiFi BQ16](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBQ16/) ([find it](https://link.amazon/B06Si28mA)), [ZenWiFi BQ16 Pro](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBQ16Pro/) ([find it](https://link.amazon/B006yrPAg)), [ZenWiFi BT10](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT10/) ([find it](https://link.amazon/B04cUdwqZ))

**💛 Expected to work:** [4G-BE58](https://asusrouter.vaskivskyi.com/devices/4G-BE58/) ([find it](https://link.amazon/B0gQENd9N)), [GS7](https://asusrouter.vaskivskyi.com/devices/GS7/) ([find it](https://link.amazon/B0aujLU7u)), [GS7 Air](https://asusrouter.vaskivskyi.com/devices/GS7Air/) ([find it](https://link.amazon/B07ZNZOsW)), [GS7 Pro Max](https://asusrouter.vaskivskyi.com/devices/GS7ProMax/) ([find it](https://link.amazon/B050bzo9R)), [GS-BE7200](https://asusrouter.vaskivskyi.com/devices/GS-BE7200/) ([find it](https://link.amazon/B0aHzbtOG)), [GS-BE7200X](https://asusrouter.vaskivskyi.com/devices/GS-BE7200X/) ([find it](https://link.amazon/B0akFCqew)), [GS-BE12000](https://asusrouter.vaskivskyi.com/devices/GS-BE12000/) ([find it](https://link.amazon/B0b6QoSrE)), [GS-BE18000](https://asusrouter.vaskivskyi.com/devices/GS-BE18000/) ([find it](https://link.amazon/B0h3aNRYQ)), [GT-BE96](https://asusrouter.vaskivskyi.com/devices/GT-BE96/) ([find it](https://link.amazon/B04EBN4vg)), [GT-BE96_AI](https://asusrouter.vaskivskyi.com/devices/GT-BE96AI/) ([find it](https://link.amazon/B079YIblw)), [PRT-BE5000](https://asusrouter.vaskivskyi.com/devices/PRT-BE5000/) ([find it](https://link.amazon/B0ghClebb)), [RT-BE50](https://asusrouter.vaskivskyi.com/devices/RT-BE50/) ([find it](https://link.amazon/B02OgkwNu)), [RT-BE55](https://asusrouter.vaskivskyi.com/devices/RT-BE55/) ([find it](https://link.amazon/B062NMY90)), [RT-BE58 Go](https://asusrouter.vaskivskyi.com/devices/RT-BE58Go/) ([find it](https://link.amazon/B0eiSwbcD)), [RT-BE59](https://asusrouter.vaskivskyi.com/devices/RT-BE59/) ([find it](https://link.amazon/B0dvp6sDX)), [RT-BE90U](https://asusrouter.vaskivskyi.com/devices/RT-BE90U/) ([find it](https://link.amazon/B07Xxobvr)), [RT-BE96U](https://asusrouter.vaskivskyi.com/devices/RT-BE96U/) ([find it](https://link.amazon/B0amdPJwm)), [RT-BE3600](https://asusrouter.vaskivskyi.com/devices/RT-BE3600/) ([find it](https://link.amazon/B04Pu6ufi)), [RT-BE3600E](https://asusrouter.vaskivskyi.com/devices/RT-BE3600E/) ([find it](https://link.amazon/B01Dw3iUx)), [RT-BE3600HP](https://asusrouter.vaskivskyi.com/devices/RT-BE3600HP/) ([find it](https://link.amazon/B0cGdjVth)), [RT-BE3600S](https://asusrouter.vaskivskyi.com/devices/RT-BE3600S/) ([find it](https://link.amazon/B00OXPL5D)), [TUF-BE3600](https://asusrouter.vaskivskyi.com/devices/TUF-BE3600/) ([find it](https://link.amazon/B0cCbF45w)), [TUF-BE3600 V2](https://asusrouter.vaskivskyi.com/devices/TUF-BE3600V2/) ([find it](https://link.amazon/B0aMIrQxA)), [ZenWiFi BD4 Outdoor](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBD4Outdoor/) ([find it](https://link.amazon/B08IQSMxp)), [ZenWiFi BD5](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBD5/) ([find it](https://link.amazon/B04z55YZs)), [ZenWiFi BD5 Outdoor](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBD5Outdoor/) ([find it](https://link.amazon/B087I93XG)), [ZenWiFi BE5000 Pro](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBE5000Pro/) ([find it](https://link.amazon/B08VBvtEE)), [ZenWiFi BT6](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT6/) ([find it](https://link.amazon/B0ckERHY8)), [ZenWiFi BT7](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT7/) ([find it](https://link.amazon/B0aiZXIjS)), [ZenWiFi BT8](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT8/) ([find it](https://link.amazon/B06IMYxFo)), [ZenWiFi BT8P](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT8P/) ([find it](https://link.amazon/B09Zbfzud))

</details>

<details>
<summary><b>WiFi 6E | 802.11axe</b> — 6 devices</summary>

**💚 Confirmed:** [GT-AXE16000](https://asusrouter.vaskivskyi.com/devices/GT-AXE16000/) ([find it](https://link.amazon/B06mQFjW9)), [RT-AXE7800](https://asusrouter.vaskivskyi.com/devices/RT-AXE7800/) ([find it](https://link.amazon/B08VBWhg0)), [ZenWiFi ET8](https://asusrouter.vaskivskyi.com/devices/ZenWiFiET8/) ([find it](https://link.amazon/B0ioZ8rez)), [ZenWiFi ET9](https://asusrouter.vaskivskyi.com/devices/ZenWiFiET9/) ([find it](https://link.amazon/B06mCT3tA)), [ZenWiFi Pro ET12](https://asusrouter.vaskivskyi.com/devices/ZenWiFiProET12/) ([find it](https://link.amazon/B0cvPjXw3))

**💛 Expected to work:** [GT-AXE11000](https://asusrouter.vaskivskyi.com/devices/GT-AXE11000/) ([find it](https://link.amazon/B0aZGld2H))

</details>

<details>
<summary><b>WiFi 6 | 802.11ax</b> — 57 devices</summary>

**💚 Confirmed:** [DSL-AX82U](https://asusrouter.vaskivskyi.com/devices/DSL-AX82U/) ([find it](https://link.amazon/B0fG9a8bY)), [ExpertWiFi EBA63](https://asusrouter.vaskivskyi.com/devices/ExpertWiFiEBA63/) ([find it](https://link.amazon/B0dD1ovZq)), [GT6](https://asusrouter.vaskivskyi.com/devices/GT6/) ([find it](https://link.amazon/B05u0QhSj)), [GT-AX6000](https://asusrouter.vaskivskyi.com/devices/GT-AX6000/) ([find it](https://link.amazon/B02t67fdK)), [GT-AX11000](https://asusrouter.vaskivskyi.com/devices/GT-AX11000/) ([find it](https://link.amazon/B05BDEt7V)), [GT-AX11000 Pro](https://asusrouter.vaskivskyi.com/devices/GT-AX11000Pro/) ([find it](https://link.amazon/B02OtuJjC)), [RP-AX56](https://asusrouter.vaskivskyi.com/devices/RP-AX56/) ([find it](https://link.amazon/B0hOMp5e5)), [RP-AX58](https://asusrouter.vaskivskyi.com/devices/RP-AX58/) ([find it](https://link.amazon/B0663MJpn)), [RT-AX53U](https://asusrouter.vaskivskyi.com/devices/RT-AX53U/) ([find it](https://link.amazon/B07FHlQwp)), [RT-AX54HP](https://asusrouter.vaskivskyi.com/devices/RT-AX54HP/) ([find it](https://link.amazon/B0aW7yedC)), [RT-AX55](https://asusrouter.vaskivskyi.com/devices/RT-AX55/) ([find it](https://link.amazon/B0iKgUSlD)), [RT-AX56U](https://asusrouter.vaskivskyi.com/devices/RT-AX56U/) ([find it](https://link.amazon/B0aXJXCpn)), [RT-AX56U V2](https://asusrouter.vaskivskyi.com/devices/RT-AX56UV2/) ([find it](https://link.amazon/B05GPZ4ck)), [RT-AX58U](https://asusrouter.vaskivskyi.com/devices/RT-AX58U/) ([find it](https://link.amazon/B0cFiMwu5)), [RT-AX68U](https://asusrouter.vaskivskyi.com/devices/RT-AX68U/) ([find it](https://link.amazon/B09PUJpUY)), [RT-AX82U](https://asusrouter.vaskivskyi.com/devices/RT-AX82U/) ([find it](https://link.amazon/B0idzomjp)), [RT-AX86S](https://asusrouter.vaskivskyi.com/devices/RT-AX86S/) ([find it](https://link.amazon/B04fKCFt5)), [RT-AX86U](https://asusrouter.vaskivskyi.com/devices/RT-AX86U/) ([find it](https://link.amazon/B06NXtI16)), [RT-AX86U Pro](https://asusrouter.vaskivskyi.com/devices/RT-AX86UPro/) ([find it](https://link.amazon/B0ack6tGj)), [RT-AX88U](https://asusrouter.vaskivskyi.com/devices/RT-AX88U/) ([find it](https://link.amazon/B0e3TkFOA)), [RT-AX88U Pro](https://asusrouter.vaskivskyi.com/devices/RT-AX88UPro/) ([find it](https://link.amazon/B04x6DgVo)), [RT-AX89X](https://asusrouter.vaskivskyi.com/devices/RT-AX89X/) ([find it](https://link.amazon/B0bVD2YuW)), [RT-AX92U](https://asusrouter.vaskivskyi.com/devices/RT-AX92U/) ([find it](https://link.amazon/B0iiIyHCr)), [RT-AX3000](https://asusrouter.vaskivskyi.com/devices/RT-AX3000/) ([find it](https://link.amazon/B09iWfWlQ)), [TUF-AX3000 V2](https://asusrouter.vaskivskyi.com/devices/TUF-AX3000V2/) ([find it](https://link.amazon/B0axJm1bg)), [TUF-AX5400](https://asusrouter.vaskivskyi.com/devices/TUF-AX5400/) ([find it](https://link.amazon/B0aCO8nJb)), [TUF-AX6000](https://asusrouter.vaskivskyi.com/devices/TUF-AX6000/) ([find it](https://link.amazon/B026F66me)), [ZenWiFi Pro XT12](https://asusrouter.vaskivskyi.com/devices/ZenWiFiProXT12/) ([find it](https://link.amazon/B07ukVn9q)), [ZenWiFi XD4](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAXMini(XD4)/>) ([find it](https://link.amazon/B08gTYISg)), [ZenWiFi XD4 Plus](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD4Plus/) ([find it](https://link.amazon/B08V86Qv6)), [ZenWiFi XD4 Pro](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD4Pro/) ([find it](https://link.amazon/B01M3tRLu)), [ZenWiFi XD5](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD5/) ([find it](https://link.amazon/B0gRUMQ9S)), [ZenWiFi XD6](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD6/) ([find it](https://link.amazon/B09tOARTE)), [ZenWiFi XD6S](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD6S/) ([find it](https://link.amazon/B0gfTQHFK)), [ZenWiFi XP4](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAXHybrid(XP4)/>) ([find it](https://link.amazon/B0az4OzXA)), [ZenWiFi XT8](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAX(XT8)/>) ([find it](https://link.amazon/B0apPmuZf)), [ZenWiFi XT9](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXT9/) ([find it](https://link.amazon/B02D938iu))

**💛 Expected to work:** [4G-AX56](https://asusrouter.vaskivskyi.com/devices/4G-AX56/) ([find it](https://link.amazon/B0fEYqzSk)), [ExpertWiFi EBM68](https://asusrouter.vaskivskyi.com/devices/ExpertWiFiEBM68/) ([find it](https://link.amazon/B0duB6r29)), [ExpertWiFi EBR63](https://asusrouter.vaskivskyi.com/devices/ExpertWiFiEBR63/) ([find it](https://link.amazon/B0j4aFZGY)), [RT-AX50](https://asusrouter.vaskivskyi.com/devices/RT-AX50/) ([find it](https://link.amazon/B08JuH9Rg)), [RT-AX52](https://asusrouter.vaskivskyi.com/devices/RT-AX52/) ([find it](https://link.amazon/B05oi3jIF)), [RT-AX52 Pro](https://asusrouter.vaskivskyi.com/devices/RT-AX52Pro/) ([find it](https://link.amazon/B06fmaxsm)), [RT-AX57](https://asusrouter.vaskivskyi.com/devices/RT-AX57/) ([find it](https://link.amazon/B0jb2Uw2O)), [RT-AX57 Go](https://asusrouter.vaskivskyi.com/devices/RT-AX57Go/) ([find it](https://link.amazon/B09yi7FV8)), [RT-AX57M](https://asusrouter.vaskivskyi.com/devices/RT-AX57M/) ([find it](https://link.amazon/B07BJHXwU)), [RT-AX58U V2](https://asusrouter.vaskivskyi.com/devices/RT-AX58UV2/) ([find it](https://link.amazon/B0djZATZG)), [RT-AX59U](https://asusrouter.vaskivskyi.com/devices/RT-AX59U/) ([find it](https://link.amazon/B07tCvM7G)), [RT-AX82U V2](https://asusrouter.vaskivskyi.com/devices/RT-AX82UV2/) ([find it](https://link.amazon/B02XuIZOO)), [RT-AX3000E](https://asusrouter.vaskivskyi.com/devices/RT-AX3000E/) ([find it](https://link.amazon/B03bWwY6p)), [RT-AX3000P](https://asusrouter.vaskivskyi.com/devices/RT-AX3000P/) ([find it](https://link.amazon/B07HrsJia)), [RT-AX3000S](https://asusrouter.vaskivskyi.com/devices/RT-AX3000S/) ([find it](https://link.amazon/B0ceNxECK)), [RT-AX5400](https://asusrouter.vaskivskyi.com/devices/RT-AX5400/) ([find it](https://link.amazon/B03u5bylN)), [TUF-AX3000](https://asusrouter.vaskivskyi.com/devices/TUF-AX3000/) ([find it](https://link.amazon/B0bMgWj1L)), [TUF-AX4200](https://asusrouter.vaskivskyi.com/devices/TUF-AX4200/) ([find it](https://link.amazon/B0hyXc95Q)), [ZenWiFi XC5](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAXHybrid(XC5)/>) ([find it](https://link.amazon/B01u4WtKB)), [ZenWiFi XD4S](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD4S/) ([find it](https://link.amazon/B09d2T7lQ))

</details>

<details>
<summary><b>WiFi 5 | 802.11ac</b> — 25 devices</summary>

**💚 Confirmed:** [4G-AC55U](https://asusrouter.vaskivskyi.com/devices/4G-AC55U/) ([find it](https://link.amazon/B0eQOrnF2)), [BRT-AC828](https://asusrouter.vaskivskyi.com/devices/BRT-AC828/) ([find it](https://link.amazon/B00PFyq6q)), [DSL-AC68U](https://asusrouter.vaskivskyi.com/devices/DSL-AC68U/) ([find it](https://link.amazon/B0eX2Yyzl)), [Lyra Mini](https://asusrouter.vaskivskyi.com/devices/LyraMini/) ([find it](https://link.amazon/B00Fubpkg)), [RT-AC51U](https://asusrouter.vaskivskyi.com/devices/RT-AC51U/) ([find it](https://link.amazon/B040OJpkR)), [RT-AC52U B1](https://asusrouter.vaskivskyi.com/devices/RT-AC52UB1/) ([find it](https://link.amazon/B06pOlYz3)), [RT-AC57U V3](https://asusrouter.vaskivskyi.com/devices/RT-AC57UV3/) ([find it](https://link.amazon/B0ilPL1pt)), [RT-AC58U](https://asusrouter.vaskivskyi.com/devices/RT-AC58U/) ([find it](https://link.amazon/B0aJLKfQ6)), [RT-AC66U](https://asusrouter.vaskivskyi.com/devices/RT-AC66U/) ([find it](https://link.amazon/B0byVZpf6)), [RT-AC66U B1](https://asusrouter.vaskivskyi.com/devices/RT-AC66UB1/) ([find it](https://link.amazon/B0efwTWWy)), [RT-AC68U](https://asusrouter.vaskivskyi.com/devices/RT-AC68U/) ([find it](https://link.amazon/B0hY3Lmd5)), [RT-AC85P](https://asusrouter.vaskivskyi.com/devices/RT-AC85P/) ([find it](https://link.amazon/B0hikGcRi)), [RT-AC86U](https://asusrouter.vaskivskyi.com/devices/RT-AC86U/) ([find it](https://link.amazon/B0daKc7IZ)), [RT-AC87U](https://asusrouter.vaskivskyi.com/devices/RT-AC87U/) ([find it](https://link.amazon/B04RZuC2w)), [RT-AC88U](https://asusrouter.vaskivskyi.com/devices/RT-AC88U/) ([find it](https://link.amazon/B0eQumLgW)), [RT-AC1200](https://asusrouter.vaskivskyi.com/devices/RT-AC1200/) ([find it](https://link.amazon/B00PcdSR3)), [RT-AC1200G+](https://asusrouter.vaskivskyi.com/devices/RT-AC1200G+/) ([find it](https://link.amazon/B0c4Z8NoJ)), [RT-AC5300](https://asusrouter.vaskivskyi.com/devices/RT-AC5300/) ([find it](https://link.amazon/B06LrTeDn)), [RT-ACRH17](https://asusrouter.vaskivskyi.com/devices/RT-ACRH17/) ([find it](https://link.amazon/B0bmdvXYe)), [ZenWiFi CD6](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiACMini(CD6)/>) ([find it](https://link.amazon/B0hbP4lH2))

**💛 Expected to work:** [4G-AC86U](https://asusrouter.vaskivskyi.com/devices/4G-AC86U/) ([find it](https://link.amazon/B0cRiLww3)), [GT-AC2900](https://asusrouter.vaskivskyi.com/devices/GT-AC2900/) ([find it](https://link.amazon/B0iUU3eXI)), [RT-AC56U](https://asusrouter.vaskivskyi.com/devices/RT-AC56U/) ([find it](https://link.amazon/B0bT1FDyD)), [RT-AC3100](https://asusrouter.vaskivskyi.com/devices/RT-AC3100/) ([find it](https://link.amazon/B09osMgz4)), [RT-AC3200](https://asusrouter.vaskivskyi.com/devices/RT-AC3200/) ([find it](https://link.amazon/B01lbcOKb))

</details>

<details>
<summary><b>WiFi 4 | 802.11n</b> — 1 device</summary>

**💚 Confirmed:** [RT-N66U](https://asusrouter.vaskivskyi.com/devices/RT-N66U/) ([find it](https://link.amazon/B00p5Rs1x))

</details>

<details>
<summary><b>Wired</b> — 2 devices</summary>

**💚 Confirmed:** [ExpertWiFi EBG15](https://asusrouter.vaskivskyi.com/devices/ExpertWiFiEBG15/) ([find it](https://link.amazon/B017Rh9BW))

**💛 Expected to work:** [ExpertWiFi EBG19P](https://asusrouter.vaskivskyi.com/devices/ExpertWiFiEBG19P/) ([find it](https://link.amazon/B0j1pqtCc))

</details>

## New features

Planned features are on the [Roadmap](https://asusrouter.vaskivskyi.com/roadmap/). If you cannot find the feature you would like to have, suggest it in [Discussions](https://github.com/Vaskivskyi/ha-asusrouter/discussions/categories/ideas)

<!-- ha-marketplace:exclude-end -->

## Support the integration

### Issues and pull requests

If you have found an issue, open an [issue](https://github.com/Vaskivskyi/ha-asusrouter/issues/new/choose). Feature ideas and questions are welcome in [Discussions](https://github.com/Vaskivskyi/ha-asusrouter/discussions). For quick help or a chat, join the [Discord server](https://discord.gg/SepFHSj2nw). [Pull requests](https://github.com/Vaskivskyi/ha-asusrouter/pulls) are welcome as well

### Other support

This integration is a free-time project. If you like it, you can [buy me a coffee](https://www.buymeacoffee.com/vaskivskyi)

<!-- ha-marketplace:exclude-start -->
You can also support the integration by using the Amazon links in the device list. Any purchase, even one not related to the product, might bring a small commission to the project
<!-- ha-marketplace:exclude-end -->

<!-- ha-marketplace:exclude-start -->

## Thanks to

The first releases of the integration in April 2022 were influenced by the Home Assistant core integration [AsusWRT](https://www.home-assistant.io/integrations/asuswrt/) and [ollo69/ha_asuswrt_custom](https://github.com/ollo69/ha_asuswrt_custom). Thanks to their authors

[^amazon]: As an Amazon Associate I earn from qualifying purchases. Not like I ever got anything yet (:

<!-- ha-marketplace:exclude-end -->
