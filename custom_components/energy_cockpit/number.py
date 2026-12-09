"""Number: the car's minimum level; below it the car always charges right away. 0 means none."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_EV_POWER, DOMAIN, NAME
from .coordinator import EnergyCockpitConfigEntry, EnergyCockpitCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergyCockpitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the minimum level once a car is mapped (a mapping change reloads)."""
    if entry.runtime_data.conf.get(CONF_EV_POWER):
        async_add_entities([MinimumLevelNumber(entry.runtime_data)])


class MinimumLevelNumber(CoordinatorEntity[EnergyCockpitCoordinator], NumberEntity):
    """The same as "Mindeststand" on the Planen page."""

    _attr_has_entity_name = True
    _attr_translation_key = "ev_min_soc"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: EnergyCockpitCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_ev_min_soc"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> float:
        return float(self.coordinator.sched.get("min_soc") or 0)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_schedule({"min_soc": value or None})
