# LG ThinQ Connect for Home Assistant

Custom Home Assistant integration for LG ThinQ Connect devices, starting with air conditioners.

This integration uses LG's official ThinQ Connect API and Personal Access Tokens from:

https://connect-pat.lgthinq.com

## Current scope

- Discovers `DEVICE_AIR_CONDITIONER` devices.
- Adds one climate entity per air conditioner.
- Controls power, HVAC mode, target temperature, fan mode, power save, and timers.
- Adds diagnostic sensors, binary sensors, switches, selects, and number entities when the AC profile/state exposes them.
- Uses MQTT event messages for realtime state updates when available, with REST polling as fallback.
- Exposes Energy API diagnostics when LG blocks or does not support energy data for a product.

## HACS Install

1. HACS > Integrations > three-dot menu > Custom repositories.
2. Add this repository URL as category `Integration`.
3. Install `LG ThinQ Connect`.
4. Restart Home Assistant.
5. Add the integration from Settings > Devices & services.

## Manual Install

Copy `custom_components/lg_thinq_connect` into your Home Assistant `custom_components` directory, restart Home Assistant, then add the integration from Settings > Devices & services.

## Devcontainer

This repo includes a devcontainer for Home Assistant Core `2025.12.5`.

After opening the repo in the container, start Home Assistant with:

```bash
python -m homeassistant -c .devcontainer/hass-config --debug
```

Then open http://localhost:8123.

## Setup fields

- PAT token: ThinQ Connect Personal Access Token.
- Region: LG ThinQ API region for your device account.
- Country: ISO-3166 alpha-2 country code, default `UA`.
- Poll interval: seconds between state refreshes.
- Realtime MQTT updates: subscribes to LG event/push messages when supported.

## Notes

This integration intentionally stays on the official ThinQ Connect API. Some features visible in the LG mobile app, such as richer AC vane controls or realtime energy for certain products, may not be exposed by LG's PAT API yet.
