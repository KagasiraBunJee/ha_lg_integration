"""Tests for ThinQ AC model helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "lg_thinq_connect"
    / "models.py"
)
SPEC = importlib.util.spec_from_file_location("lg_thinq_connect_models", MODULE_PATH)
models = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = models
SPEC.loader.exec_module(models)


PROFILE = {
    "property": {
        "airConJobMode": {
            "currentJobMode": {
                "mode": ["r", "w"],
                "type": "enum",
                "value": {
                    "r": ["COOL", "HEAT", "AUTO", "AIR_DRY", "FAN"],
                    "w": ["COOL", "HEAT", "AUTO", "AIR_DRY", "FAN"],
                },
            }
        },
        "airFlow": {
            "windStrength": {
                "mode": ["r", "w"],
                "type": "enum",
                "value": {
                    "r": ["LOW", "MID", "HIGH", "AUTO"],
                    "w": ["LOW", "MID", "HIGH", "AUTO"],
                },
            }
        },
        "powerSave": {
            "powerSaveEnabled": {
                "mode": ["r", "w"],
                "type": "boolean",
                "value": {"r": [False, True], "w": [False, True]},
            }
        },
        "windDirection": {
            "swirlWind": {
                "mode": ["r", "w"],
                "type": "boolean",
                "value": {"r": [False, True], "w": [False, True]},
            },
            "forestWind": {
                "mode": ["r", "w"],
                "type": "boolean",
                "value": {"r": [False, True], "w": [False, True]},
            },
        },
        "temperature": {
            "targetTemperature": {
                "mode": ["r", "w"],
                "type": "range",
                "value": {
                    "r": {"min": 18, "max": 30, "step": 1},
                    "w": {"min": 18, "max": 30, "step": 1},
                },
            }
        },
        "temperatureInUnits": [
            {
                "unit": "C",
                "coolTargetTemperature": {
                    "type": "range",
                    "mode": ["w"],
                    "value": {"w": {"min": 16, "max": 30, "step": 0.5}},
                },
                "heatTargetTemperature": {
                    "type": "range",
                    "mode": ["w"],
                    "value": {"w": {"min": 16, "max": 30, "step": 0.5}},
                },
            }
        ],
    }
}


def state(power="POWER_ON", mode="COOL"):
    """Return a representative AC state."""

    return {
        "operation": {"airConOperationMode": power},
        "airConJobMode": {"currentJobMode": mode},
        "temperature": {
            "currentTemperature": 22.5,
            "targetTemperature": 24,
            "unit": "C",
        },
        "airFlow": {"windStrength": "HIGH"},
        "powerSave": {"powerSaveEnabled": False},
        "windDirection": {"swirlWind": True, "forestWind": False},
    }


def test_supported_modes_and_temperature_range():
    """Profile helpers expose HA-friendly modes and temperature constraints."""

    assert models.supported_hvac_modes(PROFILE) == [
        "off",
        "cool",
        "heat",
        "auto",
        "dry",
        "fan_only",
    ]
    assert models.supported_fan_modes(PROFILE) == ["low", "medium", "high", "auto"]
    assert models.temperature_range(PROFILE) == (16.0, 30.0, 0.5)


def test_state_to_hvac_mode():
    """State maps to Home Assistant style HVAC modes."""

    assert models.current_hvac_mode(state(mode="COOL")) == "cool"
    assert models.current_hvac_mode(state(mode="HEAT")) == "heat"
    assert models.current_hvac_mode(state(mode="AUTO")) == "auto"
    assert models.current_hvac_mode(state(mode="AIR_DRY")) == "dry"
    assert models.current_hvac_mode(state(mode="FAN")) == "fan_only"
    assert models.current_hvac_mode(state(power="POWER_OFF")) == "off"
    assert models.current_job_hvac_mode(state(power="POWER_OFF", mode="COOL")) == "cool"


def test_hvac_mode_control_payloads():
    """HVAC mode control payloads use LG power and job mode fields."""

    assert models.build_hvac_mode_payload("off") == {
        "operation": {"airConOperationMode": "POWER_OFF"}
    }
    assert models.build_hvac_mode_payload("cool") == {
        "operation": {"airConOperationMode": "POWER_ON"},
        "airConJobMode": {"currentJobMode": "COOL"},
    }
    assert models.build_power_payload(True) == {
        "operation": {"airConOperationMode": "POWER_ON"}
    }
    assert models.build_power_payload(False) == {
        "operation": {"airConOperationMode": "POWER_OFF"}
    }
    assert models.build_job_mode_payload("cool") == {
        "airConJobMode": {"currentJobMode": "COOL"}
    }


def test_temperature_payload_is_mode_aware():
    """Temperature control uses the mode-specific LG field."""

    assert models.build_temperature_payload(state(mode="COOL"), 23) == {
        "temperature": {"coolTargetTemperature": 23, "unit": "C"}
    }
    assert models.build_temperature_payload(state(mode="AIR_DRY"), 23) == {
        "temperature": {"coolTargetTemperature": 23, "unit": "C"}
    }
    assert models.build_temperature_payload(state(mode="HEAT"), 21) == {
        "temperature": {"heatTargetTemperature": 21, "unit": "C"}
    }
    assert models.build_temperature_payload(state(mode="AUTO"), 22) == {
        "temperature": {"autoTargetTemperature": 22, "unit": "C"}
    }


def test_temperature_payload_rejects_off_and_fan():
    """Temperature control is blocked when LG documents it as unavailable."""

    try:
        models.build_temperature_payload(state(power="POWER_OFF"), 23)
    except models.ThinQUnsupportedControl:
        pass
    else:
        raise AssertionError("POWER_OFF should reject temperature control")

    try:
        models.build_temperature_payload(state(mode="FAN"), 23)
    except models.ThinQUnsupportedControl:
        pass
    else:
        raise AssertionError("FAN should reject temperature control")


def test_fan_preset_and_swing_helpers():
    """Optional AC controls are exposed from profile-backed helpers."""

    assert models.current_fan_mode(state()) == "high"
    assert models.build_fan_mode_payload("medium") == {
        "airFlow": {"windStrength": "MID"}
    }
    assert models.nested_payload(("airFlow", "windStep"), 3) == {
        "airFlow": {"windStep": 3}
    }
    assert models.wind_position_field(
        PROFILE,
        {"airFlow": {"windStep": 5}},
        models.VERTICAL_WIND_POSITION_FIELDS,
    ) == ("airFlow", "windStep")
    assert models.wind_position_range(PROFILE, ("airFlow", "windStep")) == (
        1.0,
        6.0,
        1.0,
    )
    assert models.supported_preset_modes(PROFILE) == ["none", "eco"]
    assert models.current_preset_mode(state()) == "none"
    assert models.build_power_save_payload(True) == {
        "powerSave": {"powerSaveEnabled": True}
    }
    assert models.supported_swing_modes(PROFILE) == ["off", "swirl", "forest"]
    assert models.supported_swing_modes(
        {"property": {"airFlow": {"windStrength": {}}}},
        fallback=True,
    ) == [
        "off",
        "air_guide",
        "swirl",
        "high_ceiling",
        "concentration",
        "auto_fit",
        "forest",
    ]
    assert models.current_swing_mode(state()) == "swirl"
    assert models.build_swing_mode_payload(PROFILE, "forest") == {
        "windDirection": {"swirlWind": False, "forestWind": True}
    }
    assert models.build_swing_mode_payload(PROFILE, "off") == {
        "windDirection": {"swirlWind": False, "forestWind": False}
    }


def test_extra_control_payloads():
    """Official extra AC payloads use documented nested fields."""

    assert models.build_air_clean_payload(True) == {
        "operation": {"airCleanOperationMode": "START"}
    }
    assert models.build_display_light_payload(False) == {"display": {"light": "OFF"}}
    assert models.build_air_quality_monitoring_payload("ALWAYS") == {
        "airQualitySensor": {"monitoringEnabled": "ALWAYS"}
    }
    assert models.build_sleep_timer_payload(90) == {
        "sleepTimer": {"relativeHourToStop": 1, "relativeMinuteToStop": 30}
    }
    assert models.build_sleep_timer_payload(0) == {
        "sleepTimer": {"relativeStopTimer": "UNSET"}
    }
    assert models.build_relative_timer_payload("Start", 75) == {
        "timer": {"relativeHourToStart": 1, "relativeMinuteToStart": 15}
    }
    assert models.build_relative_timer_payload("Stop", 0) == {
        "timer": {"relativeStopTimer": "UNSET"}
    }


def test_device_from_api():
    """Device list items are parsed consistently."""

    device = models.ThinQDevice.from_api(
        {
            "deviceId": "abc",
            "deviceInfo": {
                "deviceType": "DEVICE_AIR_CONDITIONER",
                "modelName": "PAC_910604_WW",
                "alias": "Living room",
                "reportable": True,
                "groupId": "123",
            },
        }
    )
    assert device.device_id == "abc"
    assert device.device_type == "DEVICE_AIR_CONDITIONER"
    assert device.alias == "Living room"
