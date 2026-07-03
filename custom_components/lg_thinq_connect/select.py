"""Select platform for LG ThinQ Connect air conditioners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import (
    ThinQDevice,
    build_air_quality_monitoring_payload,
    get_nested,
    profile_enum_writes,
)


@dataclass(frozen=True)
class ThinQSelectEntityDescription(SelectEntityDescription):
    """Select entity description with option and payload functions."""

    options_fn: Callable[[ThinQDevice], list[str]] = lambda device: []
    value_fn: Callable[[ThinQDevice], Optional[str]] = lambda device: None
    payload_fn: Callable[[str], dict] = lambda option: {}


SELECT_DESCRIPTIONS = (
    ThinQSelectEntityDescription(
        key="air_quality_monitoring",
        translation_key="air_quality_monitoring",
        entity_category=EntityCategory.CONFIG,
        options_fn=lambda device: profile_enum_writes(
            device.profile,
            "property",
            "airQualitySensor",
            "monitoringEnabled",
        ),
        value_fn=lambda device: get_nested(
            device.state, "airQualitySensor", "monitoringEnabled"
        ),
        payload_fn=build_air_quality_monitoring_payload,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect selects."""

    coordinator = entry.runtime_data.coordinator
    entities = []
    for device_id, device in coordinator.data.items():
        for description in SELECT_DESCRIPTIONS:
            if description.options_fn(device):
                entities.append(LGThinQSelect(coordinator, device_id, description))
    async_add_entities(entities)


class LGThinQSelect(CoordinatorEntity[ThinQConnectCoordinator], SelectEntity):
    """LG ThinQ Connect AC select."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ThinQConnectCoordinator,
        device_id: str,
        description: ThinQSelectEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}_select"
        device = coordinator.data.get(device_id)
        self._attr_options = description.options_fn(device) if device else []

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
    def current_option(self) -> Optional[str]:
        """Return selected option."""

        device = self.device
        if device is None:
            return None
        return self.entity_description.value_fn(device)

    async def async_select_option(self, option: str) -> None:
        """Select an option."""

        if option not in self.options:
            raise HomeAssistantError(f"Unsupported option: {option}")

        await self.coordinator.async_control_device(
            self._device_id,
            self.entity_description.payload_fn(option),
        )
