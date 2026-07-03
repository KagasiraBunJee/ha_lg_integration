"""Data coordinator for LG ThinQ Connect."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ThinQApiError, ThinQAuthError, ThinQConnectClient, ThinQError
from .const import DEVICE_TYPE_AIR_CONDITIONER, DOMAIN
from .models import ThinQDevice

_LOGGER = logging.getLogger(__name__)

ENERGY_REFRESH_INTERVAL = timedelta(minutes=30)
ENERGY_NOT_ALLOWED_CODES = {"1221", "1309"}


class ThinQConnectCoordinator(DataUpdateCoordinator[dict[str, ThinQDevice]]):
    """Coordinator for ThinQ device state."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: ThinQConnectClient,
        update_interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
            always_update=False,
        )
        self.client = client
        self._profiles: dict[str, dict] = {}
        self._energy: dict[str, dict] = {}
        self._energy_unsupported: set[str] = set()
        self._energy_last_update: dict[str, datetime] = {}
        self._refresh_tasks: set[asyncio.Task] = set()
        self.realtime: Any | None = None

    async def _async_update_data(self) -> dict[str, ThinQDevice]:
        """Fetch ThinQ AC devices, profiles, and state."""

        try:
            devices = await self.client.get_devices()
            ac_devices: dict[str, ThinQDevice] = {}

            for raw_device in devices:
                device = ThinQDevice.from_api(raw_device)
                if device.device_type != DEVICE_TYPE_AIR_CONDITIONER:
                    continue

                if device.device_id not in self._profiles:
                    try:
                        self._profiles[device.device_id] = (
                            await self.client.get_device_profile(device.device_id)
                        )
                    except ThinQApiError as err:
                        if not err.retryable:
                            raise
                        _LOGGER.warning(
                            "ThinQ Connect profile for %s is temporarily "
                            "unavailable: %s",
                            device.device_id,
                            err,
                        )
                        self._profiles[device.device_id] = {}

                try:
                    state = await self.client.get_device_state(device.device_id)
                except ThinQApiError as err:
                    if not err.retryable:
                        raise
                    _LOGGER.warning(
                        "ThinQ Connect state for %s is temporarily unavailable: %s",
                        device.device_id,
                        err,
                    )
                    previous = self.data.get(device.device_id) if self.data else None
                    state = previous.state if previous is not None else {}

                energy = await self._async_energy_data(device.device_id)

                ac_devices[device.device_id] = device.with_data(
                    profile=self._profiles[device.device_id],
                    state=state,
                    energy=energy,
                )

            return ac_devices
        except ThinQAuthError as err:
            raise ConfigEntryAuthFailed("LG ThinQ Connect PAT is invalid") from err
        except ThinQError as err:
            raise UpdateFailed(str(err)) from err

    async def _async_energy_data(self, device_id: str) -> dict:
        """Return cached energy data, refreshing occasionally when supported."""

        if device_id in self._energy_unsupported:
            return self._energy.get(device_id, {"status": "not_available"})

        now = dt_util.utcnow()
        last_update = self._energy_last_update.get(device_id)
        if (
            last_update is not None
            and now - last_update < ENERGY_REFRESH_INTERVAL
        ):
            return self._energy.get(device_id, {})

        try:
            self._energy[device_id] = {
                **await self._async_fetch_energy_data(device_id),
                "status": "available",
                "last_update": now,
            }
            self._energy_last_update[device_id] = now
        except ThinQApiError as err:
            if err.status == 401 or err.code in ENERGY_NOT_ALLOWED_CODES:
                _LOGGER.info(
                    "ThinQ Connect Energy API is not available for %s: %s",
                    device_id,
                    err,
                )
                self._energy_unsupported.add(device_id)
                self._energy[device_id] = _energy_error_data(
                    "not_available",
                    err,
                    now,
                )
            elif err.retryable:
                _LOGGER.debug(
                    "ThinQ Connect Energy API is temporarily unavailable for %s: %s",
                    device_id,
                    err,
                )
                self._energy[device_id] = {
                    **self._energy.get(device_id, {}),
                    **_energy_error_data("temporary_unavailable", err, now),
                }
            else:
                _LOGGER.warning(
                    "ThinQ Connect Energy API failed for %s: %s",
                    device_id,
                    err,
                )
                self._energy[device_id] = {
                    **self._energy.get(device_id, {}),
                    **_energy_error_data("error", err, now),
                }

        return self._energy.get(device_id, {})

    async def _async_fetch_energy_data(self, device_id: str) -> dict:
        """Fetch today's and current month's energy usage for one device."""

        today = dt_util.now().strftime("%Y%m%d")
        month = dt_util.now().strftime("%Y%m")

        daily = await self.client.get_energy_usage(
            device_id,
            period="DAILY",
            start_date=today,
            end_date=today,
        )
        monthly = await self.client.get_energy_usage(
            device_id,
            period="MONTHLY",
            start_date=month,
            end_date=month,
        )

        return {
            "daily": _energy_usage_value(daily, today),
            "daily_date": today,
            "monthly": _energy_usage_value(monthly, month),
            "monthly_date": month,
        }

    async def async_control_device(self, device_id: str, payload: dict) -> None:
        """Send a control payload and optimistically update state."""

        controlled = False
        if self.realtime is not None:
            try:
                controlled = await self.realtime.async_control_device(
                    device_id,
                    payload,
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug(
                    "ThinQ Connect realtime control failed; using HTTP: %s",
                    err,
                )

        if not controlled:
            await self.client.control_device(device_id, payload)

        self._async_apply_optimistic_state(device_id, payload)
        self._schedule_delayed_refresh(15)
        self._schedule_delayed_refresh(45)

    def async_apply_event_report(self, device_id: str, report: dict) -> None:
        """Apply an LG realtime event report to coordinator data."""

        if not self.data or device_id not in self.data:
            return

        device = self.data[device_id]
        state = _optimistic_state(device.state, report)
        data = dict(self.data)
        data[device_id] = device.with_data(profile=device.profile, state=state)
        self.async_set_updated_data(data)

    def async_cancel_refresh_tasks(self) -> None:
        """Cancel pending delayed refresh tasks."""

        for task in self._refresh_tasks:
            task.cancel()
        self._refresh_tasks.clear()

    def _async_apply_optimistic_state(self, device_id: str, payload: dict) -> None:
        """Apply a successful control payload to coordinator data immediately."""

        if not self.data or device_id not in self.data:
            return

        device = self.data[device_id]
        state = _optimistic_state(device.state, payload)
        data = dict(self.data)
        data[device_id] = device.with_data(profile=device.profile, state=state)
        self.async_set_updated_data(data)

    def _schedule_delayed_refresh(self, delay: int) -> None:
        """Schedule a delayed refresh to reconcile optimistic state with LG."""

        task = self.hass.loop.create_task(self._async_delayed_refresh(delay))
        self._refresh_tasks.add(task)
        task.add_done_callback(self._refresh_tasks.discard)

    async def _async_delayed_refresh(self, delay: int) -> None:
        """Refresh after LG's state endpoint has had time to catch up."""

        await asyncio.sleep(delay)
        try:
            await self.async_request_refresh()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Delayed ThinQ Connect refresh failed: %s", err)


def _optimistic_state(state: dict, payload: dict) -> dict:
    """Return a state object with a control payload merged into it."""

    merged = deepcopy(state or {})
    _deep_merge(merged, payload)

    temperature = payload.get("temperature")
    if isinstance(temperature, dict):
        for key in (
            "targetTemperature",
            "coolTargetTemperature",
            "heatTargetTemperature",
            "autoTargetTemperature",
        ):
            if key in temperature:
                merged.setdefault("temperature", {})["targetTemperature"] = (
                    temperature[key]
                )
                break

    sleep_timer = payload.get("sleepTimer")
    if isinstance(sleep_timer, dict) and (
        "relativeHourToStop" in sleep_timer
        or "relativeMinuteToStop" in sleep_timer
    ):
        merged.setdefault("sleepTimer", {})["relativeStopTimer"] = "SET"

    timer = payload.get("timer")
    if isinstance(timer, dict):
        if "relativeHourToStart" in timer or "relativeMinuteToStart" in timer:
            merged.setdefault("timer", {})["relativeStartTimer"] = "SET"
        if "relativeHourToStop" in timer or "relativeMinuteToStop" in timer:
            merged.setdefault("timer", {})["relativeStopTimer"] = "SET"

    return merged


def _deep_merge(target: dict, payload: dict) -> None:
    """Merge nested dictionaries into target in place."""

    for key, value in payload.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = deepcopy(value)


def _energy_usage_value(response: dict, used_date: str):
    """Extract an energy usage value from an Energy API response."""

    if not isinstance(response, dict) or response.get("resultCode") != "0000":
        return None

    result = response.get("result") or {}
    data_list = result.get("dataList") or []
    if not isinstance(data_list, list):
        return None

    fallback = None
    for item in data_list:
        if not isinstance(item, dict):
            continue
        if fallback is None:
            fallback = item.get("useAmount")
        if item.get("usedDate") == used_date:
            return item.get("useAmount")
    return fallback


def _energy_error_data(
    status: str,
    err: ThinQApiError,
    now: datetime,
) -> dict:
    """Return diagnostic Energy API metadata for a failed request."""

    return {
        "status": status,
        "error_code": err.code or str(err.status),
        "message": str(err),
        "last_update": now,
    }
