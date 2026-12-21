"""Numbers: the car's target level, and its minimum level (below it the car always charges right away; 0 means none)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_EV_POWER
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .entity import device, unique_id


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add target and minimum level once a car is mapped (a mapping change reloads)."""
    co = entry.runtime_data
    async_add_entities(e for box in co.boxes if box.conf.get(CONF_EV_POWER)
                       for e in (TargetLevelNumber(co, box), MinimumLevelNumber(co, box)))


class MinimumLevelNumber(CoordinatorEntity[HomeEnergyCenterCoordinator], NumberEntity):
    """The same as "Mindeststand" on the Auto page."""

    _attr_has_entity_name = True
    _attr_translation_key = "ev_min_soc"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, box: Any = None) -> None:
        super().__init__(coordinator)
        self.box = box or coordinator
        self._attr_unique_id = unique_id(coordinator, self.box, "ev_min_soc")
        self._attr_device_info = device(coordinator, self.box)

    @property
    def native_value(self) -> float:
        return float(self.box.sched.get("min_soc") or 0)

    async def async_set_native_value(self, value: float) -> None:
        await self.box.async_set_schedule({"min_soc": value or None})


class TargetLevelNumber(CoordinatorEntity[HomeEnergyCenterCoordinator], NumberEntity):
    """The level the car charges to, the same as the target on the Auto page: it lives in the Energy Center."""

    _attr_has_entity_name = True
    _attr_translation_key = "ev_target"
    _attr_native_min_value = 10  # as on the Auto page
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, box: Any = None) -> None:
        super().__init__(coordinator)
        self.box = box or coordinator
        self._attr_unique_id = unique_id(coordinator, self.box, "ev_target")
        self._attr_device_info = device(coordinator, self.box)

    @property
    def native_value(self) -> float | None:
        return self.box.ev_target()

    async def async_set_native_value(self, value: float) -> None:
        await self.box.async_set_target_level(value)
