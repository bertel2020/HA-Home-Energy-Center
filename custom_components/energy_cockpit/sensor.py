"""Derived sensors, usable in automations and the HA energy views."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import EnergyCockpitConfigEntry, EnergyCockpitCoordinator


@dataclass(frozen=True, kw_only=True)
class CockpitSensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[EnergyCockpitCoordinator], float | None]


def _snap(attr: str) -> Callable[[EnergyCockpitCoordinator], float | None]:
    return lambda c: getattr(c.data, attr) if c.data else None


SENSORS: tuple[CockpitSensorDescription, ...] = (
    CockpitSensorDescription(
        key="house_power", translation_key="house_power",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=_snap("house"),
    ),
    CockpitSensorDescription(
        key="unmetered_power", translation_key="unmetered_power",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=_snap("rest"),
    ),
    CockpitSensorDescription(
        key="self_sufficiency", translation_key="self_sufficiency",
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: round(c.data.self_sufficiency * 100, 1)
        if c.data and c.data.self_sufficiency is not None else None,
    ),
    CockpitSensorDescription(
        key="pv_surplus", translation_key="pv_surplus",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=lambda c: c.surplus_w,
    ),
    CockpitSensorDescription(
        key="grid_cost_rate", translation_key="grid_cost_rate",
        native_unit_of_measurement="EUR/h", state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.cost,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergyCockpitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the derived sensors."""
    async_add_entities(CockpitSensor(entry.runtime_data, d) for d in SENSORS)


class CockpitSensor(CoordinatorEntity[EnergyCockpitCoordinator], SensorEntity):
    """A value derived from the snapshot."""

    _attr_has_entity_name = True
    entity_description: CockpitSensorDescription

    def __init__(self, coordinator: EnergyCockpitCoordinator, description: CockpitSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> float | None:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None
