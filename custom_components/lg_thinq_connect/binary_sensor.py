"""Binary sensor platform for LG ThinQ Connect."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import ThinQDevice, get_nested


@dataclass(frozen=True)
class ThinQBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Binary sensor entity description with availability and value functions."""

    exists_fn: Callable[[ThinQDevice], bool] = lambda device: False
    value_fn: Callable[[ThinQDevice], Optional[bool]] = lambda device: None


BINARY_SENSOR_DESCRIPTIONS = (
    ThinQBinarySensorEntityDescription(
        key="water_full",
        translation_key="water_full",
        device_class=BinarySensorDeviceClass.PROBLEM,
        exists_fn=lambda device: "WATER_IS_FULL"
        in (get_nested(device.profile, "notification", "push") or []),
        value_fn=lambda device: _contains_code(device, "WATER_IS_FULL"),
    ),
    ThinQBinarySensorEntityDescription(
        key="power_save",
        translation_key="power_save",
        exists_fn=lambda device: (
            get_nested(device.profile, "property", "powerSave", "powerSaveEnabled")
            is not None
            or get_nested(device.state, "powerSave", "powerSaveEnabled") is not None
        ),
        value_fn=lambda device: _as_bool(
            get_nested(device.state, "powerSave", "powerSaveEnabled")
        ),
    ),
    ThinQBinarySensorEntityDescription(
        key="display_light",
        translation_key="display_light",
        device_class=BinarySensorDeviceClass.LIGHT,
        exists_fn=lambda device: (
            get_nested(device.profile, "property", "display", "light") is not None
            or get_nested(device.state, "display", "light") is not None
        ),
        value_fn=lambda device: get_nested(device.state, "display", "light") == "ON",
    ),
    ThinQBinarySensorEntityDescription(
        key="air_clean",
        translation_key="air_clean",
        exists_fn=lambda device: (
            get_nested(device.profile, "property", "operation", "airCleanOperationMode")
            is not None
            or get_nested(device.state, "operation", "airCleanOperationMode")
            is not None
        ),
        value_fn=lambda device: get_nested(
            device.state, "operation", "airCleanOperationMode"
        )
        in ("ON", "START", "POWER_ON"),
    ),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect binary sensors."""

    coordinator = entry.runtime_data.coordinator
    entities = []
    for device_id, device in coordinator.data.items():
        for description in BINARY_SENSOR_DESCRIPTIONS:
            if description.exists_fn(device):
                entities.append(LGThinQBinarySensor(coordinator, device_id, description))
    async_add_entities(entities)


class LGThinQBinarySensor(
    CoordinatorEntity[ThinQConnectCoordinator], BinarySensorEntity
):
    """LG ThinQ Connect binary diagnostic sensor."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: ThinQConnectCoordinator,
        device_id: str,
        description: ThinQBinarySensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}"

    @property
    def device(self) -> Optional[ThinQDevice]:
        """Return the backing ThinQ device."""

        return self.coordinator.data.get(self._device_id)

    @property
    def available(self) -> bool:
        """Return whether the entity is available."""

        return self.device is not None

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
    def is_on(self) -> Optional[bool]:
        """Return binary sensor value."""

        device = self.device
        if device is None:
            return None
        return self.entity_description.value_fn(device)


def _as_bool(value) -> Optional[bool]:
    """Normalize bool-ish values."""

    if isinstance(value, bool):
        return value
    if value in ("ON", "START", "POWER_ON", "TRUE"):
        return True
    if value in ("OFF", "STOP", "POWER_OFF", "FALSE"):
        return False
    return None


def _contains_code(device: ThinQDevice, code: str) -> bool:
    """Return whether a state payload contains a notification/error code."""

    for path in (
        ("notification", "push"),
        ("notification", "event"),
        ("error",),
    ):
        value = get_nested(device.state, *path)
        if isinstance(value, list) and code in value:
            return True
        if value == code:
            return True
    return False
