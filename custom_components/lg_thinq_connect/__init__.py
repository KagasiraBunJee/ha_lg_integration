"""LG ThinQ Connect integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_COUNTRY, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ThinQAuthError, ThinQConnectClient, ThinQError
from .const import (
    CONF_CLIENT_ID,
    CONF_ENABLE_REALTIME,
    CONF_POLL_INTERVAL,
    CONF_REGION,
    DEFAULT_ENABLE_REALTIME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    REGION_BASE_URLS,
)
from .coordinator import ThinQConnectCoordinator
from .realtime import ThinQRealtimeManager

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
]


@dataclass
class ThinQConnectRuntimeData:
    """Runtime data for a config entry."""

    client: ThinQConnectClient
    coordinator: ThinQConnectCoordinator
    realtime: ThinQRealtimeManager | None = None


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry
) -> bool:
    """Set up LG ThinQ Connect from a config entry."""

    region = entry.data[CONF_REGION]
    client = ThinQConnectClient(
        session=async_get_clientsession(hass),
        base_url=REGION_BASE_URLS[region],
        token=entry.data[CONF_TOKEN],
        country=entry.data[CONF_COUNTRY],
        client_id=entry.data[CONF_CLIENT_ID],
    )

    coordinator = ThinQConnectCoordinator(
        hass=hass,
        client=client,
        update_interval=timedelta(
            seconds=entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
        ),
    )

    entry.runtime_data = ThinQConnectRuntimeData(
        client=client,
        coordinator=coordinator,
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    try:
        await coordinator.async_config_entry_first_refresh()
    except ThinQAuthError as err:
        raise ConfigEntryAuthFailed("LG ThinQ Connect PAT is invalid") from err
    except ThinQError as err:
        raise ConfigEntryNotReady(str(err)) from err

    if entry.options.get(CONF_ENABLE_REALTIME, DEFAULT_ENABLE_REALTIME):
        realtime = ThinQRealtimeManager(
            hass=hass,
            entry=entry,
            client=client,
            coordinator=coordinator,
        )
        entry.runtime_data.realtime = realtime
        coordinator.realtime = realtime
        await realtime.async_start()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ConfigEntry
) -> bool:
    """Unload a config entry."""

    if entry.runtime_data.realtime is not None:
        await entry.runtime_data.realtime.async_stop()
    entry.runtime_data.coordinator.async_cancel_refresh_tasks()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Reload the integration when options change."""

    await hass.config_entries.async_reload(entry.entry_id)
