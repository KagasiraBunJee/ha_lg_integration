"""Tests for ThinQ realtime message helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types

PACKAGE_ROOT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "lg_thinq_connect"
)

custom_components = sys.modules.setdefault(
    "custom_components",
    types.ModuleType("custom_components"),
)
package = sys.modules.setdefault(
    "custom_components.lg_thinq_connect",
    types.ModuleType("custom_components.lg_thinq_connect"),
)
package.__path__ = [str(PACKAGE_ROOT)]

homeassistant = sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
config_entries = sys.modules.setdefault(
    "homeassistant.config_entries",
    types.ModuleType("homeassistant.config_entries"),
)
core = sys.modules.setdefault("homeassistant.core", types.ModuleType("homeassistant.core"))
helpers = sys.modules.setdefault(
    "homeassistant.helpers",
    types.ModuleType("homeassistant.helpers"),
)
storage = sys.modules.setdefault(
    "homeassistant.helpers.storage",
    types.ModuleType("homeassistant.helpers.storage"),
)
config_entries.ConfigEntry = object
core.HomeAssistant = object
storage.Store = object

api = sys.modules.setdefault(
    "custom_components.lg_thinq_connect.api",
    types.ModuleType("custom_components.lg_thinq_connect.api"),
)
api.ThinQApiError = Exception
api.ThinQConnectClient = object
api.ThinQError = Exception

coordinator = sys.modules.setdefault(
    "custom_components.lg_thinq_connect.coordinator",
    types.ModuleType("custom_components.lg_thinq_connect.coordinator"),
)
coordinator.ThinQConnectCoordinator = object


def load_realtime_module():
    """Load the realtime module from source."""

    spec = importlib.util.spec_from_file_location(
        "custom_components.lg_thinq_connect.realtime",
        PACKAGE_ROOT / "realtime.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_event_message_wrapper_is_detected():
    """LG DEVICE_STATUS event messages expose report state."""

    realtime = load_realtime_module()
    message = {
        "messageId": "W1FKFRBZRkiuFAfU9pb6kw",
        "event": {
            "pushType": "DEVICE_STATUS",
            "deviceId": "example",
            "report": {"operation": {"airConOperationMode": "POWER_ON"}},
        },
    }

    event = realtime._event_from_message(message)

    assert event["deviceId"] == "example"
    assert event["report"]["operation"]["airConOperationMode"] == "POWER_ON"
    assert realtime._push_from_message(message) == {}


def test_push_message_wrapper_is_detected():
    """LG push messages are separate from status events."""

    realtime = load_realtime_module()
    message = {
        "messageId": "5o5MOYXCR0qb05Sa-f0kpg",
        "push": {
            "pushType": "DEVICE_PUSH",
            "deviceId": "example",
            "pushCode": "FILTER_REPLACEMENT",
            "deviceType": "DEVICE_AIR_CONDITIONER",
        },
    }

    push = realtime._push_from_message(message)

    assert push["deviceId"] == "example"
    assert push["pushType"] == "DEVICE_PUSH"
    assert realtime._event_from_message(message) == {}
