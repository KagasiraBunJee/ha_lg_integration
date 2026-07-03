"""Constants for LG ThinQ Connect."""

from __future__ import annotations

DOMAIN = "lg_thinq_connect"

CONF_CLIENT_ID = "client_id"
CONF_ENABLE_REALTIME = "enable_realtime"
CONF_POLL_INTERVAL = "poll_interval"
CONF_REGION = "region"

DEFAULT_COUNTRY = "UA"
DEFAULT_ENABLE_REALTIME = True
DEFAULT_POLL_INTERVAL = 60
DEFAULT_REGION = "eu"

DEVICE_TYPE_AIR_CONDITIONER = "DEVICE_AIR_CONDITIONER"

LG_API_KEY = "v6GFvkweNo7DK7yD3ylIZ9w52aKBU0eJ7wLXkSR3"

REGION_BASE_URLS = {
    "ap": "https://api-kic.lgthinq.com",
    "us": "https://api-aic.lgthinq.com",
    "eu": "https://api-eic.lgthinq.com",
}

REGION_LABELS = {
    "ap": "South Asia, East Asia and Pacific",
    "us": "America",
    "eu": "Europe, Middle East, Africa",
}
