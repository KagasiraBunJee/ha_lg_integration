"""Number platform for LG ThinQ Connect air conditioners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import (
    HORIZONTAL_WIND_POSITION_FIELDS,
    VERTICAL_WIND_POSITION_FIELDS,
    ThinQDevice,
    get_nested,
    nested_payload,
    profile_has_path,
    wind_position_field,
    wind_position_range,
)


@dataclass(frozen=True)
class ThinQNumberEntityDescription(NumberEntityDescription):
    """Number description with ThinQ wind position helpers."""

    field_fn: Callable[[ThinQDevice], tuple[str, ...] | None] = lambda device: None
    exists_fn: Callable[[ThinQDevice], bool] = lambda device: False


def _vertical_position_field(device: ThinQDevice) -> tuple[str, ...] | None:
    """Return the vertical wind position field."""

    return wind_position_field(
        device.profile,
        device.state,
        VERTICAL_WIND_POSITION_FIELDS,
        fallback=("airFlow", "windStep")
        if profile_has_path(device.profile, "property", "airFlow", "windStrength")
        else None,
    )


def _horizontal_position_field(device: ThinQDevice) -> tuple[str, ...] | None:
    """Return the horizontal wind position field."""

    return wind_position_field(
        device.profile,
        device.state,
        HORIZONTAL_WIND_POSITION_FIELDS,
        fallback=("airFlow", "horizontalWindStep")
        if profile_has_path(device.profile, "property", "airFlow", "windStrength")
        else None,
    )


NUMBER_DESCRIPTIONS = (
    ThinQNumberEntityDescription(
        key="vertical_wind_position",
        translation_key="vertical_wind_position",
        icon="mdi:swap-vertical",
        entity_category=EntityCategory.CONFIG,
        mode=NumberMode.SLIDER,
        field_fn=_vertical_position_field,
        exists_fn=lambda device: _vertical_position_field(device) is not None,
    ),
    ThinQNumberEntityDescription(
        key="horizontal_wind_position",
        translation_key="horizontal_wind_position",
        icon="mdi:swap-horizontal",
        entity_category=EntityCategory.CONFIG,
        mode=NumberMode.SLIDER,
        field_fn=_horizontal_position_field,
        exists_fn=lambda device: _horizontal_position_field(device) is not None,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect number entities."""

    coordinator = entry.runtime_data.coordinator
    entities = []
    for device_id, device in coordinator.data.items():
        for description in NUMBER_DESCRIPTIONS:
            if description.exists_fn(device):
                entities.append(LGThinQNumber(coordinator, device_id, description))
    async_add_entities(entities)


class LGThinQNumber(CoordinatorEntity[ThinQConnectCoordinator], NumberEntity):
    """LG ThinQ Connect AC numeric control."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ThinQConnectCoordinator,
        device_id: str,
        description: ThinQNumberEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}_number"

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
    def native_min_value(self) -> float:
        """Return minimum value."""

        return self._range()[0]

    @property
    def native_max_value(self) -> float:
        """Return maximum value."""

        return self._range()[1]

    @property
    def native_step(self) -> float:
        """Return value step."""

        return self._range()[2]

    @property
    def native_value(self) -> Optional[float]:
        """Return current value."""

        device = self.device
        field = self._field()
        if device is None or field is None:
            return None

        value = get_nested(device.state, *field)
        if isinstance(value, (int, float)):
            return float(value)
        return None

    async def async_set_native_value(self, value: float) -> None:
        """Set numeric AC control value."""

        field = self._field()
        if field is None:
            raise HomeAssistantError("LG ThinQ Connect number is unavailable")

        if float(value).is_integer():
            value = int(value)
        await self.coordinator.async_control_device(
            self._device_id,
            nested_payload(field, value),
        )

    def _field(self) -> tuple[str, ...] | None:
        """Return this entity's ThinQ field path."""

        device = self.device
        if device is None:
            return None
        return self.entity_description.field_fn(device)

    def _range(self) -> tuple[float, float, float]:
        """Return this entity's ThinQ range."""

        device = self.device
        if device is None:
            return (1.0, 6.0, 1.0)
        return wind_position_range(device.profile, self._field())
