"""Climate platform for LG ThinQ Connect air conditioners."""

from __future__ import annotations

import asyncio
from typing import Optional

import voluptuous as vol

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.components.climate.const import PRESET_ECO, PRESET_NONE
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import current_platform
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import (
    HVAC_AUTO,
    HVAC_COOL,
    HVAC_DRY,
    HVAC_FAN_ONLY,
    HVAC_HEAT,
    HVAC_OFF,
    ThinQDevice,
    ThinQUnsupportedControl,
    build_job_mode_payload,
    build_power_payload,
    build_power_save_payload,
    build_fan_mode_payload,
    build_relative_timer_payload,
    build_sleep_timer_payload,
    build_swing_mode_payload,
    build_temperature_payload,
    current_fan_mode,
    current_humidity,
    current_hvac_mode,
    current_job_hvac_mode,
    current_power,
    current_preset_mode,
    current_swing_mode,
    current_temperature,
    supported_fan_modes,
    supported_hvac_modes,
    supported_preset_modes,
    supported_swing_modes,
    target_temperature,
    temperature_range,
)

HVAC_TO_HA = {
    HVAC_OFF: HVACMode.OFF,
    HVAC_COOL: HVACMode.COOL,
    HVAC_HEAT: HVACMode.HEAT,
    HVAC_AUTO: HVACMode.AUTO,
    HVAC_DRY: HVACMode.DRY,
    HVAC_FAN_ONLY: HVACMode.FAN_ONLY,
}

HA_TO_HVAC = {value: key for key, value in HVAC_TO_HA.items()}

SERVICE_SET_SLEEP_TIMER = "set_sleep_timer"
SERVICE_SET_START_TIMER = "set_start_timer"
SERVICE_SET_STOP_TIMER = "set_stop_timer"

BASE_SUPPORTED_FEATURES = ClimateEntityFeature.TARGET_TEMPERATURE
if hasattr(ClimateEntityFeature, "TURN_ON"):
    BASE_SUPPORTED_FEATURES |= ClimateEntityFeature.TURN_ON
if hasattr(ClimateEntityFeature, "TURN_OFF"):
    BASE_SUPPORTED_FEATURES |= ClimateEntityFeature.TURN_OFF


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect climate entities."""

    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        LGThinQAirConditioner(coordinator, device_id)
        for device_id in coordinator.data
    )

    platform = current_platform.get()
    platform.async_register_entity_service(
        SERVICE_SET_SLEEP_TIMER,
        {vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=0, max=720))},
        "async_set_sleep_timer",
    )
    platform.async_register_entity_service(
        SERVICE_SET_START_TIMER,
        {vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=0, max=1440))},
        "async_set_start_timer",
    )
    platform.async_register_entity_service(
        SERVICE_SET_STOP_TIMER,
        {vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=0, max=1440))},
        "async_set_stop_timer",
    )


class LGThinQAirConditioner(
    CoordinatorEntity[ThinQConnectCoordinator], ClimateEntity
):
    """LG ThinQ Connect air conditioner climate entity."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: ThinQConnectCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_climate"

    @property
    def device(self) -> Optional[ThinQDevice]:
        """Return the backing ThinQ device."""

        return self.coordinator.data.get(self._device_id)

    @property
    def available(self) -> bool:
        """Return whether the entity is available."""

        return self.device is not None and bool(self.device.state)

    @property
    def device_info(self):
        """Return device information."""

        device = self.device
        if device is None:
            return None

        return {
            "identifiers": {(DOMAIN, self._device_id)},
            "manufacturer": "LG",
            "model": device.model_name,
            "name": device.alias or "LG Air Conditioner",
        }

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return supported HVAC modes."""

        device = self.device
        if device is None:
            return [HVACMode.OFF]
        return [
            HVAC_TO_HA[mode]
            for mode in supported_hvac_modes(device.profile)
            if mode in HVAC_TO_HA
        ]

    @property
    def hvac_mode(self) -> HVACMode:
        """Return current HVAC mode."""

        device = self.device
        if device is None:
            return HVACMode.OFF
        return HVAC_TO_HA.get(current_hvac_mode(device.state), HVACMode.AUTO)

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return supported climate features for this AC."""

        device = self.device
        features = BASE_SUPPORTED_FEATURES
        if device is None:
            return features
        if supported_fan_modes(device.profile):
            features |= ClimateEntityFeature.FAN_MODE
        if supported_preset_modes(device.profile):
            features |= ClimateEntityFeature.PRESET_MODE
        if supported_swing_modes(device.profile, device.state, fallback=True):
            features |= ClimateEntityFeature.SWING_MODE
        return features

    @property
    def fan_modes(self) -> Optional[list[str]]:
        """Return supported fan modes."""

        device = self.device
        if device is None:
            return None
        modes = supported_fan_modes(device.profile)
        return modes or None

    @property
    def fan_mode(self) -> Optional[str]:
        """Return current fan mode."""

        device = self.device
        if device is None:
            return None
        return current_fan_mode(device.state)

    @property
    def preset_modes(self) -> Optional[list[str]]:
        """Return supported preset modes."""

        device = self.device
        if device is None:
            return None
        modes = supported_preset_modes(device.profile)
        return modes or None

    @property
    def preset_mode(self) -> Optional[str]:
        """Return current preset mode."""

        device = self.device
        if device is None:
            return None
        mode = current_preset_mode(device.state)
        if mode is None:
            return None
        if mode == "eco":
            return PRESET_ECO
        return PRESET_NONE

    @property
    def swing_modes(self) -> Optional[list[str]]:
        """Return supported swing modes."""

        device = self.device
        if device is None:
            return None
        modes = supported_swing_modes(device.profile, device.state, fallback=True)
        return modes or None

    @property
    def swing_mode(self) -> Optional[str]:
        """Return current swing mode."""

        device = self.device
        if device is None:
            return None
        return current_swing_mode(device.state)

    @property
    def current_temperature(self) -> Optional[float]:
        """Return current temperature."""

        device = self.device
        if device is None:
            return None
        return current_temperature(device.state)

    @property
    def current_humidity(self) -> Optional[float]:
        """Return current humidity."""

        device = self.device
        if device is None:
            return None
        return current_humidity(device.state)

    @property
    def target_temperature(self) -> Optional[float]:
        """Return target temperature."""

        device = self.device
        if device is None:
            return None
        return target_temperature(device.state)

    @property
    def min_temp(self) -> float:
        """Return minimum target temperature."""

        device = self.device
        if device is None:
            return 16.0
        return temperature_range(device.profile)[0]

    @property
    def max_temp(self) -> float:
        """Return maximum target temperature."""

        device = self.device
        if device is None:
            return 30.0
        return temperature_range(device.profile)[1]

    @property
    def target_temperature_step(self) -> float:
        """Return target temperature step."""

        device = self.device
        if device is None:
            return 0.5
        return temperature_range(device.profile)[2]

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set HVAC mode."""

        if hvac_mode not in self.hvac_modes:
            raise HomeAssistantError(f"Unsupported HVAC mode: {hvac_mode}")

        mode = HA_TO_HVAC.get(hvac_mode)
        if mode is None:
            raise HomeAssistantError(f"Unsupported HVAC mode: {hvac_mode}")

        try:
            if mode == HVAC_OFF:
                await self.coordinator.async_control_device(
                    self._device_id,
                    build_power_payload(False),
                )
                return

            device = self.device
            if device is None:
                raise HomeAssistantError("LG ThinQ Connect device is unavailable")

            if current_power(device.state) == "POWER_OFF":
                await self.coordinator.async_control_device(
                    self._device_id,
                    build_power_payload(True),
                )
                await self._async_wait_until_powered_on()
                device = self.device
                if (
                    device is not None
                    and current_job_hvac_mode(device.state) == mode
                ):
                    return

            payload = build_job_mode_payload(mode)
        except ThinQUnsupportedControl as err:
            raise HomeAssistantError(str(err)) from err

        await self.coordinator.async_control_device(self._device_id, payload)

    async def async_turn_on(self) -> None:
        """Turn on the AC."""

        await self.coordinator.async_control_device(
            self._device_id,
            build_power_payload(True),
        )

    async def async_turn_off(self) -> None:
        """Turn off the AC."""

        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs) -> None:
        """Set target temperature."""

        if ATTR_TEMPERATURE not in kwargs:
            return

        await self.coordinator.async_request_refresh()
        device = self.device
        if device is None:
            raise HomeAssistantError("LG ThinQ Connect device is unavailable")

        try:
            payload = build_temperature_payload(device.state, kwargs[ATTR_TEMPERATURE])
        except ThinQUnsupportedControl as err:
            raise HomeAssistantError(str(err)) from err

        await self.coordinator.async_control_device(self._device_id, payload)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set fan mode."""

        device = self.device
        if device is None:
            raise HomeAssistantError("LG ThinQ Connect device is unavailable")

        supported = supported_fan_modes(device.profile)
        if supported and fan_mode not in supported:
            raise HomeAssistantError(f"Unsupported fan mode: {fan_mode}")

        await self.coordinator.async_control_device(
            self._device_id,
            build_fan_mode_payload(fan_mode),
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode."""

        device = self.device
        if device is None:
            raise HomeAssistantError("LG ThinQ Connect device is unavailable")

        if preset_mode not in (self.preset_modes or []):
            raise HomeAssistantError(f"Unsupported preset mode: {preset_mode}")

        await self.coordinator.async_control_device(
            self._device_id,
            build_power_save_payload(preset_mode == PRESET_ECO),
        )

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        """Set swing mode."""

        device = self.device
        if device is None:
            raise HomeAssistantError("LG ThinQ Connect device is unavailable")

        try:
            payload = build_swing_mode_payload(
                device.profile,
                swing_mode,
                device.state,
                fallback=True,
            )
        except ThinQUnsupportedControl as err:
            raise HomeAssistantError(str(err)) from err

        await self.coordinator.async_control_device(self._device_id, payload)

    async def async_set_sleep_timer(self, minutes: int) -> None:
        """Set or clear the AC sleep timer."""

        try:
            payload = build_sleep_timer_payload(minutes)
        except ThinQUnsupportedControl as err:
            raise HomeAssistantError(str(err)) from err

        await self.coordinator.async_control_device(self._device_id, payload)

    async def async_set_start_timer(self, minutes: int) -> None:
        """Set or clear the AC relative start timer."""

        await self._async_set_relative_timer("Start", minutes)

    async def async_set_stop_timer(self, minutes: int) -> None:
        """Set or clear the AC relative stop timer."""

        await self._async_set_relative_timer("Stop", minutes)

    async def _async_set_relative_timer(self, timer: str, minutes: int) -> None:
        """Set or clear a relative timer."""

        try:
            payload = build_relative_timer_payload(timer, minutes)
        except ThinQUnsupportedControl as err:
            raise HomeAssistantError(str(err)) from err

        await self.coordinator.async_control_device(self._device_id, payload)

    async def _async_wait_until_powered_on(self) -> None:
        """Wait briefly for LG to accept mode changes after power on."""

        for _ in range(3):
            await asyncio.sleep(2)
            await self.coordinator.async_request_refresh()
            device = self.device
            if device is not None and current_power(device.state) != "POWER_OFF":
                return
