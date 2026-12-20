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

The integration has no options: every entity is created from what the device reports. Connection settings can be changed later with **Reconfigure** in the entry menu
