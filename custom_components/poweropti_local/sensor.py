"""Sensors for the poweropti (local) integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PoweroptiConfigEntry
from .const import DOMAIN
from .coordinator import PoweroptiCoordinator


@dataclass(frozen=True, kw_only=True)
class PoweroptiSensorDescription(SensorEntityDescription):
    value: Callable[[PoweroptiCoordinator], float | int | datetime | None]


def _val(key: str) -> Callable[[PoweroptiCoordinator], int | None]:
    return lambda c: c.data.values.get(key) if c.data else None


SENSORS: tuple[PoweroptiSensorDescription, ...] = (
    PoweroptiSensorDescription(
        key="power", translation_key="power", value=_val("power"),
        device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT),
    PoweroptiSensorDescription(
        key="import", translation_key="energy_import", value=_val("import"),
        device_class=SensorDeviceClass.ENERGY, state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, suggested_display_precision=3),
    PoweroptiSensorDescription(
        key="import_t1", translation_key="energy_import_t1", value=_val("import_t1"),
        device_class=SensorDeviceClass.ENERGY, state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, suggested_display_precision=3,
        entity_registry_enabled_default=False),
    PoweroptiSensorDescription(
        key="import_t2", translation_key="energy_import_t2", value=_val("import_t2"),
        device_class=SensorDeviceClass.ENERGY, state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, suggested_display_precision=3,
        entity_registry_enabled_default=False),
    PoweroptiSensorDescription(
        key="export", translation_key="energy_export", value=_val("export"),
        device_class=SensorDeviceClass.ENERGY, state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, suggested_display_precision=3),
    PoweroptiSensorDescription(
        key="last_reading", translation_key="last_reading",
        value=lambda c: datetime.fromtimestamp(c.data.timestamp, timezone.utc)
        if c.data and c.data.timestamp else None,
        device_class=SensorDeviceClass.TIMESTAMP, entity_category=EntityCategory.DIAGNOSTIC),
    PoweroptiSensorDescription(
        key="rssi", translation_key="rssi", value=lambda c: c.rssi,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
)


async def async_setup_entry(hass: HomeAssistant, entry: PoweroptiConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    async_add_entities(PoweroptiSensor(coordinator, entry, d) for d in SENSORS)


class PoweroptiSensor(CoordinatorEntity[PoweroptiCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: PoweroptiSensorDescription

    def __init__(self, coordinator: PoweroptiCoordinator, entry: PoweroptiConfigEntry,
                 description: PoweroptiSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        box_id = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{box_id}_{description.key}"
        meter = coordinator.data.meter_id if coordinator.data else None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, box_id)}, manufacturer="powerfox", model="poweropti",
            name="poweropti", serial_number=meter,
            configuration_url=f"http://{entry.data['host']}/")

    @property
    def native_value(self):
        return self.entity_description.value(self.coordinator)
