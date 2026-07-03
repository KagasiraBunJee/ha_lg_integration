"""Switch platform for LG ThinQ Connect air conditioners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import (
    WIND_DIRECTION_LABELS,
    ThinQDevice,
    build_air_clean_payload,
    build_display_light_payload,
    build_power_save_payload,
    get_nested,
    profile_has_path,
    wind_direction_fields,
)


@dataclass(frozen=True)
class ThinQSwitchEntityDescription(SwitchEntityDescription):
    """Switch entity description with value and payload functions."""

    exists_fn: Callable[[ThinQDevice], bool] = lambda device: False
    value_fn: Callable[[ThinQDevice], Optional[bool]] = lambda device: None
    payload_fn: Callable[[bool], dict] = lambda enabled: {}


def _wind_direction_description(field: str, label: str) -> ThinQSwitchEntityDescription:
    """Return a switch description for an optional wind direction flag."""

    return ThinQSwitchEntityDescription(
        key=f"wind_direction_{label}",
        translation_key=f"wind_direction_{label}",
        icon="mdi:swap-horizontal" if field == "swirlWind" else None,
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda device, field=field: field in wind_direction_fields(
            device.profile,
            device.state,
            fallback=True,
        ),
        value_fn=lambda device, field=field: _as_bool(
            get_nested(device.state, "windDirection", field)
        ),
        payload_fn=lambda enabled, field=field: {"windDirection": {field: enabled}},
    )


SWITCH_DESCRIPTIONS = (
    ThinQSwitchEntityDescription(
        key="air_flow_wind_direction",
        translation_key="air_flow_wind_direction",
        icon="mdi:swap-vertical",
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda device: profile_has_path(
            device.profile, "property", "airFlow", "windDirection"
        )
        or profile_has_path(device.profile, "property", "airFlow", "windStrength")
        or get_nested(device.state, "airFlow", "windDirection") is not None,
        value_fn=lambda device: _as_bool(
            get_nested(device.state, "airFlow", "windDirection")
        ),
        payload_fn=lambda enabled: {"airFlow": {"windDirection": enabled}},
    ),
    ThinQSwitchEntityDescription(
        key="power_save",
        translation_key="power_save",
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda device: profile_has_path(
            device.profile, "property", "powerSave", "powerSaveEnabled"
        ),
        value_fn=lambda device: _as_bool(
            get_nested(device.state, "powerSave", "powerSaveEnabled")
        ),
        payload_fn=build_power_save_payload,
    ),
    ThinQSwitchEntityDescription(
        key="air_clean",
        translation_key="air_clean",
        icon="mdi:pine-tree",
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda device: profile_has_path(
            device.profile, "property", "operation", "airCleanOperationMode"
        ),
        value_fn=lambda device: get_nested(
            device.state, "operation", "airCleanOperationMode"
        )
        in ("ON", "START", "POWER_ON"),
        payload_fn=build_air_clean_payload,
    ),
    ThinQSwitchEntityDescription(
        key="display_light",
        translation_key="display_light",
        device_class=SwitchDeviceClass.SWITCH,
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda device: profile_has_path(
            device.profile, "property", "display", "light"
        ),
        value_fn=lambda device: get_nested(device.state, "display", "light") == "ON",
        payload_fn=build_display_light_payload,
    ),
    *(
        _wind_direction_description(field, label)
        for field, label in WIND_DIRECTION_LABELS.items()
    ),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect switches."""

    coordinator = entry.runtime_data.coordinator
    entities = []
    for device_id, device in coordinator.data.items():
        for description in SWITCH_DESCRIPTIONS:
            if description.exists_fn(device):
                entities.append(LGThinQSwitch(coordinator, device_id, description))
    async_add_entities(entities)


class LGThinQSwitch(CoordinatorEntity[ThinQConnectCoordinator], SwitchEntity):
    """LG ThinQ Connect AC switch."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ThinQConnectCoordinator,
        device_id: str,
        description: ThinQSwitchEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}_switch"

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
        """Return switch state."""

        device = self.device
        if device is None:
            return None
        return self.entity_description.value_fn(device)

    async def async_turn_on(self, **kwargs) -> None:
        """Turn on the switch."""

        await self._async_set_enabled(True)

    async def async_turn_off(self, **kwargs) -> None:
        """Turn off the switch."""

        await self._async_set_enabled(False)

    async def _async_set_enabled(self, enabled: bool) -> None:
        """Send the switch control payload."""

        await self.coordinator.async_control_device(
            self._device_id,
            self.entity_description.payload_fn(enabled),
        )


def _as_bool(value) -> Optional[bool]:
    """Normalize bool-ish values."""

    if isinstance(value, bool):
        return value
    if value in ("ON", "START", "POWER_ON", "TRUE"):
        return True
    if value in ("OFF", "STOP", "POWER_OFF", "FALSE"):
        return False
    return None
