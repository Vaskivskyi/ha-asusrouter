## Requirements

- A device running ASUSWRT: stock firmware, [ASUSWRT-Merlin](https://www.asuswrt-merlin.net/) or [Gnuton](https://gnuton.asuswrt-merlin.net/)
- Home Assistant `2026.11.0` or newer
- Username and password you use to log in to the device

Firmware `5.x.x` of some DSL models is **not supported**: it is not ASUSWRT. Tested devices and their firmware are listed on the [Devices](https://asusrouter.vaskivskyi.com/devices/) page

> [!NOTE]
> The integration can have issues when it runs at the same time as the Home Assistant core ASUSWRT integration: both use the `asusrouter` library, and they may need different versions of it. Please check the release notes of the version you use: each release mentions its limitations
