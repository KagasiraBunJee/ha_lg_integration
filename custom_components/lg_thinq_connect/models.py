"""Pure ThinQ AC parsing and payload helpers."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Optional, Tuple


HVAC_OFF = "off"
HVAC_COOL = "cool"
HVAC_HEAT = "heat"
HVAC_AUTO = "auto"
HVAC_DRY = "dry"
HVAC_FAN_ONLY = "fan_only"

LG_POWER_OFF = "POWER_OFF"
LG_POWER_ON = "POWER_ON"

LG_MODE_TO_HVAC = {
    "COOL": HVAC_COOL,
    "HEAT": HVAC_HEAT,
    "AUTO": HVAC_AUTO,
    "AIR_DRY": HVAC_DRY,
    "FAN": HVAC_FAN_ONLY,
    "AIR_CLEAN": HVAC_FAN_ONLY,
}

HVAC_TO_LG_MODE = {
    HVAC_COOL: "COOL",
    HVAC_HEAT: "HEAT",
    HVAC_AUTO: "AUTO",
    HVAC_DRY: "AIR_DRY",
    HVAC_FAN_ONLY: "FAN",
}

TEMPERATURE_KEY_BY_LG_MODE = {
    "COOL": "coolTargetTemperature",
    "AIR_DRY": "coolTargetTemperature",
    "HEAT": "heatTargetTemperature",
    "AUTO": "autoTargetTemperature",
}

LG_FAN_TO_HA = {
    "AUTO": "auto",
    "HIGH": "high",
    "LOW": "low",
    "MID": "medium",
    "NATURE": "diffuse",
}
HA_FAN_TO_LG = {value: key for key, value in LG_FAN_TO_HA.items()}

PRESET_NONE = "none"
PRESET_ECO = "eco"

SWING_OFF = "off"
WIND_DIRECTION_LABELS = {
    "airGuideWind": "air_guide",
    "swirlWind": "swirl",
    "highCeilingWind": "high_ceiling",
    "concentrationWind": "concentration",
    "autoFitWind": "auto_fit",
    "forestWind": "forest",
}
WIND_DIRECTION_FIELDS = {value: key for key, value in WIND_DIRECTION_LABELS.items()}
AIR_FLOW_WIND_DIRECTION_LABEL = "vertical"

VERTICAL_WIND_POSITION_FIELDS = (
    ("airFlow", "windStep"),
    ("airFlow", "verticalWindStep"),
    ("airFlow", "upDownWindStep"),
    ("airFlow", "windDirectionStep"),
    ("airFlow", "windDirectionUpDownStep"),
)
HORIZONTAL_WIND_POSITION_FIELDS = (
    ("airFlow", "horizontalWindStep"),
    ("airFlow", "leftRightWindStep"),
    ("airFlow", "windDirectionLeftRightStep"),
    ("windDirection", "horizontalStep"),
    ("windDirection", "swirlWindStep"),
)
DEFAULT_WIND_POSITION_RANGE = (1.0, 6.0, 1.0)


class ThinQUnsupportedControl(ValueError):
    """Raised when the requested control is unsupported in the current AC state."""


@dataclass(frozen=True)
class ThinQDevice:
    """ThinQ device with optional profile and state."""

    device_id: str
    device_type: str
    model_name: Optional[str] = None
    alias: Optional[str] = None
    reportable: bool = True
    group_id: Optional[str] = None
    profile: dict[str, Any] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)
    energy: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "ThinQDevice":
        """Build a ThinQ device from a /devices item."""

        info = raw.get("deviceInfo") or {}
        return cls(
            device_id=raw.get("deviceId", ""),
            device_type=info.get("deviceType", ""),
            model_name=info.get("modelName"),
            alias=info.get("alias"),
            reportable=info.get("reportable", True),
            group_id=info.get("groupId"),
        )

    def with_data(
        self,
        profile: dict[str, Any],
        state: dict[str, Any],
        energy: Optional[dict[str, Any]] = None,
    ) -> "ThinQDevice":
        """Return the device with profile and state."""

        return replace(
            self,
            profile=profile or {},
            state=state or {},
            energy=self.energy if energy is None else energy,
        )


def get_nested(data: dict[str, Any], *path: str) -> Any:
    """Return a nested value from a dictionary."""

    current: Any = data
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def profile_has_path(profile: dict[str, Any], *path: str) -> bool:
    """Return whether a profile exposes a property path."""

    return get_nested(profile, *path) is not None


def profile_enum_writes(profile: dict[str, Any], *path: str) -> list[str]:
    """Return writable enum values for a profile path."""

    values = get_nested(profile, *path, "value", "w")
    if not isinstance(values, list):
        return []
    return [value for value in values if isinstance(value, str)]


def nested_payload(path: tuple[str, ...], value: Any) -> dict[str, Any]:
    """Build a nested ThinQ payload for a property path."""

    payload: Any = value
    for key in reversed(path):
        payload = {key: payload}
    return payload


def current_power(state: dict[str, Any]) -> Optional[str]:
    """Return the AC power mode from state."""

    return get_nested(state, "operation", "airConOperationMode")


def current_lg_job_mode(state: dict[str, Any]) -> Optional[str]:
    """Return the AC job mode from state."""

    mode = get_nested(state, "airConJobMode", "currentJobMode")
    if mode is not None:
        return mode
    return get_nested(state, "airConJobMode", "currentJobMode:currentJobMode")


def current_hvac_mode(state: dict[str, Any]) -> str:
    """Return a Home Assistant style HVAC mode string."""

    if current_power(state) == LG_POWER_OFF:
        return HVAC_OFF

    return current_job_hvac_mode(state)


def current_job_hvac_mode(state: dict[str, Any]) -> str:
    """Return the Home Assistant HVAC mode for the current LG job mode."""

    lg_mode = current_lg_job_mode(state)
    return LG_MODE_TO_HVAC.get(lg_mode, HVAC_AUTO)


def supported_lg_job_modes(profile: dict[str, Any]) -> list[str]:
    """Return writable LG job modes from a profile."""

    modes = profile_enum_writes(
        profile,
        "property",
        "airConJobMode",
        "currentJobMode",
    )
    if modes:
        return modes
    return ["COOL", "HEAT", "AUTO", "AIR_DRY", "FAN"]


def supported_hvac_modes(profile: dict[str, Any]) -> list[str]:
    """Return supported Home Assistant style HVAC modes."""

    modes = [HVAC_OFF]
    for lg_mode in supported_lg_job_modes(profile):
        hvac_mode = LG_MODE_TO_HVAC.get(lg_mode)
        if hvac_mode and hvac_mode not in modes:
            modes.append(hvac_mode)
    return modes


def supported_fan_modes(profile: dict[str, Any]) -> list[str]:
    """Return writable Home Assistant fan modes from a profile."""

    modes = profile_enum_writes(
        profile,
        "property",
        "airFlow",
        "windStrength",
    )
    return [LG_FAN_TO_HA.get(mode, mode.lower()) for mode in modes]


def current_fan_mode(state: dict[str, Any]) -> Optional[str]:
    """Return current Home Assistant fan mode."""

    value = get_nested(state, "airFlow", "windStrength")
    if not isinstance(value, str):
        return None
    return LG_FAN_TO_HA.get(value, value.lower())


def current_humidity(state: dict[str, Any]) -> Optional[float]:
    """Return current humidity."""

    return _number(get_nested(state, "airQualitySensor", "humidity"))


def current_temperature(state: dict[str, Any]) -> Optional[float]:
    """Return current temperature."""

    return _number(get_nested(state, "temperature", "currentTemperature"))


def target_temperature(state: dict[str, Any]) -> Optional[float]:
    """Return target temperature."""

    value = _number(get_nested(state, "temperature", "targetTemperature"))
    if value is not None:
        return value

    lg_mode = current_lg_job_mode(state)
    key = TEMPERATURE_KEY_BY_LG_MODE.get(lg_mode or "")
    if key:
        return _number(get_nested(state, "temperature", key))
    return None


def temperature_unit(state: dict[str, Any]) -> str:
    """Return temperature unit."""

    unit = get_nested(state, "temperature", "unit")
    return unit if isinstance(unit, str) else "C"


def temperature_range(profile: dict[str, Any]) -> Tuple[float, float, float]:
    """Return min, max, and step for target temperature."""

    ranges: list[dict[str, Any]] = []
    default_range = get_nested(
        profile,
        "property",
        "temperature",
        "targetTemperature",
        "value",
        "w",
    )
    if isinstance(default_range, dict):
        ranges.append(default_range)

    for unit_profile in get_nested(profile, "property", "temperatureInUnits") or []:
        if not isinstance(unit_profile, dict) or unit_profile.get("unit") != "C":
            continue
        for key in (
            "targetTemperature",
            "coolTargetTemperature",
            "heatTargetTemperature",
            "autoTargetTemperature",
        ):
            value_range = get_nested(unit_profile, key, "value", "w")
            if isinstance(value_range, dict):
                ranges.append(value_range)

    mins = [_number(item.get("min")) for item in ranges]
    maxes = [_number(item.get("max")) for item in ranges]
    steps = [_number(item.get("step")) for item in ranges]
    mins = [item for item in mins if item is not None]
    maxes = [item for item in maxes if item is not None]
    steps = [item for item in steps if item is not None and item > 0]

    if not mins or not maxes:
        return (16.0, 30.0, 0.5)
    return (min(mins), max(maxes), min(steps) if steps else 1.0)


def build_hvac_mode_payload(hvac_mode: str) -> dict[str, Any]:
    """Build a ThinQ payload for a Home Assistant HVAC mode."""

    if hvac_mode == HVAC_OFF:
        return build_power_payload(False)

    return {
        **build_power_payload(True),
        **build_job_mode_payload(hvac_mode),
    }


def build_power_payload(power_on: bool) -> dict[str, Any]:
    """Build a ThinQ power control payload."""

    return {
        "operation": {
            "airConOperationMode": LG_POWER_ON if power_on else LG_POWER_OFF
        }
    }


def build_job_mode_payload(hvac_mode: str) -> dict[str, Any]:
    """Build a ThinQ job mode payload for a Home Assistant HVAC mode."""

    lg_mode = HVAC_TO_LG_MODE.get(hvac_mode)
    if lg_mode is None:
        raise ThinQUnsupportedControl(f"Unsupported HVAC mode: {hvac_mode}")

    return {"airConJobMode": {"currentJobMode": lg_mode}}


def build_temperature_payload(
    state: dict[str, Any],
    temperature: float,
) -> dict[str, Any]:
    """Build a mode-aware ThinQ temperature control payload."""

    if current_power(state) == LG_POWER_OFF:
        raise ThinQUnsupportedControl("Temperature control is not possible when off")

    lg_mode = current_lg_job_mode(state)
    key = TEMPERATURE_KEY_BY_LG_MODE.get(lg_mode or "")
    if key is None:
        raise ThinQUnsupportedControl(
            f"Temperature control is not possible in {lg_mode or 'unknown'} mode"
        )

    return {"temperature": {key: temperature, "unit": temperature_unit(state)}}


def build_fan_mode_payload(fan_mode: str) -> dict[str, Any]:
    """Build a ThinQ fan mode control payload."""

    return {"airFlow": {"windStrength": HA_FAN_TO_LG.get(fan_mode, fan_mode.upper())}}


def wind_position_field(
    profile: dict[str, Any],
    state: dict[str, Any],
    fields: tuple[tuple[str, ...], ...],
    fallback: tuple[str, ...] | None = None,
) -> tuple[str, ...] | None:
    """Return the best supported wind position field path."""

    for field in fields:
        if (
            profile_has_path(profile, "property", *field)
            or get_nested(state, *field) is not None
        ):
            return field
    return fallback


def wind_position_range(
    profile: dict[str, Any],
    field: tuple[str, ...] | None,
) -> Tuple[float, float, float]:
    """Return min, max, and step for a wind position field."""

    if field is None:
        return DEFAULT_WIND_POSITION_RANGE

    profile_path = ("property", *field)
    for mode in ("w", "r"):
        value_range = get_nested(profile, *profile_path, "value", mode)
        if not isinstance(value_range, dict):
            continue

        minimum = _number(value_range.get("min"))
        maximum = _number(value_range.get("max"))
        step = _number(value_range.get("step"))
        if minimum is not None and maximum is not None:
            return (
                minimum,
                maximum,
                step if step is not None and step > 0 else 1.0,
            )

    return DEFAULT_WIND_POSITION_RANGE


def power_save_supported(profile: dict[str, Any]) -> bool:
    """Return whether the profile exposes power save."""

    return profile_has_path(profile, "property", "powerSave", "powerSaveEnabled")


def supported_preset_modes(profile: dict[str, Any]) -> list[str]:
    """Return supported climate preset modes."""

    if not power_save_supported(profile):
        return []
    return [PRESET_NONE, PRESET_ECO]


def current_preset_mode(state: dict[str, Any]) -> Optional[str]:
    """Return current climate preset mode."""

    value = get_nested(state, "powerSave", "powerSaveEnabled")
    if isinstance(value, bool):
        return PRESET_ECO if value else PRESET_NONE
    return None


def build_power_save_payload(enabled: bool) -> dict[str, Any]:
    """Build a power save control payload."""

    return {"powerSave": {"powerSaveEnabled": enabled}}


def wind_direction_fields(
    profile: dict[str, Any],
    state: Optional[dict[str, Any]] = None,
    *,
    fallback: bool = False,
) -> list[str]:
    """Return supported top-level wind direction fields."""

    fields = [
        field
        for field in WIND_DIRECTION_LABELS
        if profile_has_path(profile, "property", "windDirection", field)
        or get_nested(state or {}, "windDirection", field) is not None
    ]
    if fields:
        return fields

    if fallback and profile_has_path(profile, "property", "airFlow", "windStrength"):
        return list(WIND_DIRECTION_LABELS)

    return []


def supported_swing_modes(
    profile: dict[str, Any],
    state: Optional[dict[str, Any]] = None,
    *,
    fallback: bool = False,
) -> list[str]:
    """Return supported climate swing modes from wind direction booleans."""

    modes = [WIND_DIRECTION_LABELS[field] for field in wind_direction_fields(
        profile,
        state,
        fallback=fallback,
    )]
    return [SWING_OFF] + modes if modes else []


def current_swing_mode(state: dict[str, Any]) -> Optional[str]:
    """Return the first active wind direction as a climate swing mode."""

    for field, label in WIND_DIRECTION_LABELS.items():
        if get_nested(state, "windDirection", field) is True:
            return label
    if isinstance(get_nested(state, "windDirection"), dict):
        return SWING_OFF
    return None


def build_swing_mode_payload(
    profile: dict[str, Any],
    swing_mode: str,
    state: Optional[dict[str, Any]] = None,
    *,
    fallback: bool = False,
) -> dict[str, Any]:
    """Build a wind direction payload for a climate swing mode."""

    supported_fields = wind_direction_fields(profile, state, fallback=fallback)
    if not supported_fields:
        raise ThinQUnsupportedControl("Swing control is not available")

    if swing_mode == SWING_OFF:
        return {"windDirection": {field: False for field in supported_fields}}

    field = WIND_DIRECTION_FIELDS.get(swing_mode)
    if field not in supported_fields:
        raise ThinQUnsupportedControl(f"Unsupported swing mode: {swing_mode}")

    return {
        "windDirection": {
            supported_field: supported_field == field
            for supported_field in supported_fields
        }
    }


def build_air_clean_payload(enabled: bool) -> dict[str, Any]:
    """Build an air clean control payload."""

    return {"operation": {"airCleanOperationMode": "START" if enabled else "STOP"}}


def build_display_light_payload(enabled: bool) -> dict[str, Any]:
    """Build a display light control payload."""

    return {"display": {"light": "ON" if enabled else "OFF"}}


def build_air_quality_monitoring_payload(mode: str) -> dict[str, Any]:
    """Build an air quality monitoring mode payload."""

    return {"airQualitySensor": {"monitoringEnabled": mode}}


def build_sleep_timer_payload(minutes: int) -> dict[str, Any]:
    """Build a sleep timer payload from minutes."""

    if minutes < 0:
        raise ThinQUnsupportedControl("Sleep timer must not be negative")

    if minutes == 0:
        return {"sleepTimer": {"relativeStopTimer": "UNSET"}}

    return {
        "sleepTimer": {
            "relativeHourToStop": minutes // 60,
            "relativeMinuteToStop": minutes % 60,
        }
    }


def build_relative_timer_payload(timer: str, minutes: int) -> dict[str, Any]:
    """Build a relative start or stop timer payload from minutes."""

    if timer not in ("Start", "Stop"):
        raise ThinQUnsupportedControl(f"Unsupported timer: {timer}")
    if minutes < 0:
        raise ThinQUnsupportedControl("Timer must not be negative")

    if minutes == 0:
        return {"timer": {f"relative{timer}Timer": "UNSET"}}

    return {
        "timer": {
            f"relativeHourTo{timer}": minutes // 60,
            f"relativeMinuteTo{timer}": minutes % 60,
        }
    }


def _number(value: Any) -> Optional[float]:
    """Return value as a float when possible."""

    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None
