"""Sensor platform for LG ThinQ Connect."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator
from .models import ThinQDevice, get_nested


@dataclass(frozen=True)
class ThinQSensorEntityDescription(SensorEntityDescription):
    """Sensor entity description with a value function."""

    value_fn: Callable[[ThinQDevice], Optional[object]] = lambda device: None
    profile_path: tuple[str, ...] = ()
    state_path: tuple[str, ...] = ()
    exists_fn: Callable[[ThinQDevice], bool] | None = None


SENSOR_DESCRIPTIONS = (
    ThinQSensorEntityDescription(
        key="wind_step",
        translation_key="wind_step",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "airFlow", "windStep"),
        profile_path=("property", "airFlow", "windStep"),
        state_path=("airFlow", "windStep"),
    ),
    ThinQSensorEntityDescription(
        key="energy_today",
        translation_key="energy_today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda device: get_nested(device.energy, "daily"),
        state_path=("energy", "daily"),
    ),
    ThinQSensorEntityDescription(
        key="energy_month",
        translation_key="energy_month",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda device: get_nested(device.energy, "monthly"),
        state_path=("energy", "monthly"),
    ),
    ThinQSensorEntityDescription(
        key="energy_status",
        translation_key="energy_status",
        value_fn=lambda device: get_nested(device.energy, "status"),
        state_path=("energy", "status"),
    ),
    ThinQSensorEntityDescription(
        key="energy_error_code",
        translation_key="energy_error_code",
        value_fn=lambda device: get_nested(device.energy, "error_code"),
        state_path=("energy", "error_code"),
    ),
    ThinQSensorEntityDescription(
        key="energy_message",
        translation_key="energy_message",
        value_fn=lambda device: get_nested(device.energy, "message"),
        state_path=("energy", "message"),
    ),
    ThinQSensorEntityDescription(
        key="energy_last_update",
        translation_key="energy_last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda device: get_nested(device.energy, "last_update"),
        state_path=("energy", "last_update"),
    ),
    ThinQSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "airQualitySensor", "humidity"),
        profile_path=("property", "airQualitySensor", "humidity"),
        state_path=("airQualitySensor", "humidity"),
    ),
    ThinQSensorEntityDescription(
        key="pm1",
        translation_key="pm1",
        native_unit_of_measurement="ug/m3",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "airQualitySensor", "PM1"),
        profile_path=("property", "airQualitySensor", "PM1"),
        state_path=("airQualitySensor", "PM1"),
    ),
    ThinQSensorEntityDescription(
        key="pm25",
        translation_key="pm25",
        native_unit_of_measurement="ug/m3",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "airQualitySensor", "PM2"),
        profile_path=("property", "airQualitySensor", "PM2"),
        state_path=("airQualitySensor", "PM2"),
    ),
    ThinQSensorEntityDescription(
        key="pm10",
        translation_key="pm10",
        device_class=SensorDeviceClass.PM10,
        native_unit_of_measurement="ug/m3",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "airQualitySensor", "PM10"),
        profile_path=("property", "airQualitySensor", "PM10"),
        state_path=("airQualitySensor", "PM10"),
    ),
    ThinQSensorEntityDescription(
        key="total_pollution",
        translation_key="total_pollution",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(
            device.state, "airQualitySensor", "totalPollution"
        ),
        profile_path=("property", "airQualitySensor", "totalPollution"),
        state_path=("airQualitySensor", "totalPollution"),
    ),
    ThinQSensorEntityDescription(
        key="total_pollution_level",
        translation_key="total_pollution_level",
        value_fn=lambda device: get_nested(
            device.state, "airQualitySensor", "totalPollutionLevel"
        ),
        profile_path=("property", "airQualitySensor", "totalPollutionLevel"),
        state_path=("airQualitySensor", "totalPollutionLevel"),
    ),
    ThinQSensorEntityDescription(
        key="filter_remain_percent",
        translation_key="filter_remain_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(
            device.state, "filterInfo", "filterRemainPercent"
        ),
        profile_path=("property", "filterInfo", "filterRemainPercent"),
        state_path=("filterInfo", "filterRemainPercent"),
    ),
    ThinQSensorEntityDescription(
        key="filter_used_time",
        translation_key="filter_used_time",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "filterInfo", "usedTime"),
        profile_path=("property", "filterInfo", "usedTime"),
        state_path=("filterInfo", "usedTime"),
    ),
    ThinQSensorEntityDescription(
        key="filter_lifetime",
        translation_key="filter_lifetime",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(device.state, "filterInfo", "filterLifetime"),
        profile_path=("property", "filterInfo", "filterLifetime"),
        state_path=("filterInfo", "filterLifetime"),
    ),
    ThinQSensorEntityDescription(
        key="sleep_timer",
        translation_key="sleep_timer",
        value_fn=lambda device: get_nested(
            device.state, "sleepTimer", "relativeStopTimer"
        ),
        profile_path=("property", "sleepTimer", "relativeStopTimer"),
        state_path=("sleepTimer", "relativeStopTimer"),
    ),
    ThinQSensorEntityDescription(
        key="sleep_timer_hours",
        translation_key="sleep_timer_hours",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(
            device.state, "sleepTimer", "relativeHourToStop"
        ),
        profile_path=("property", "sleepTimer", "relativeHourToStop"),
        state_path=("sleepTimer", "relativeHourToStop"),
    ),
    ThinQSensorEntityDescription(
        key="sleep_timer_minutes",
        translation_key="sleep_timer_minutes",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: get_nested(
            device.state, "sleepTimer", "relativeMinuteToStop"
        ),
        profile_path=("property", "sleepTimer", "relativeMinuteToStop"),
        state_path=("sleepTimer", "relativeMinuteToStop"),
    ),
    ThinQSensorEntityDescription(
        key="start_timer",
        translation_key="start_timer",
        value_fn=lambda device: _timer_value(device, "Start"),
        profile_path=("property", "timer", "relativeStartTimer"),
        state_path=("timer", "relativeStartTimer"),
    ),
    ThinQSensorEntityDescription(
        key="stop_timer",
        translation_key="stop_timer",
        value_fn=lambda device: _timer_value(device, "Stop"),
        profile_path=("property", "timer", "relativeStopTimer"),
        state_path=("timer", "relativeStopTimer"),
    ),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up LG ThinQ Connect sensors."""

    coordinator = entry.runtime_data.coordinator
    entities = []
    for device_id, device in coordinator.data.items():
        for description in SENSOR_DESCRIPTIONS:
            if _entity_exists(device, description):
                entities.append(LGThinQSensor(coordinator, device_id, description))
    async_add_entities(entities)


class LGThinQSensor(CoordinatorEntity[ThinQConnectCoordinator], SensorEntity):
    """LG ThinQ Connect diagnostic sensor."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: ThinQConnectCoordinator,
        device_id: str,
        description: ThinQSensorEntityDescription,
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
    def native_value(self):
        """Return sensor value."""

        device = self.device
        if device is None:
            return None
        return self.entity_description.value_fn(device)


def _entity_exists(
    device: ThinQDevice,
    description: ThinQSensorEntityDescription,
) -> bool:
    """Return whether a sensor is exposed by profile or state."""

    if description.exists_fn is not None:
        return description.exists_fn(device)

    return (
        get_nested(device.profile, *description.profile_path) is not None
        or get_nested(device.state, *description.state_path) is not None
        or get_nested(device.energy, *description.state_path[1:]) is not None
    )


def _timer_value(device: ThinQDevice, suffix: str) -> Optional[object]:
    """Return the best available timer value."""

    timer = get_nested(device.state, "timer", f"relative{suffix}Timer")
    if timer is not None:
        return timer
    return get_nested(device.state, "timer", f"absolute{suffix}Timer")
