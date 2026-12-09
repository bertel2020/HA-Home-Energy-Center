"""Select: the charging strategy, the same choice as on the Planen page."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_EV_POWER, DOMAIN, NAME
from .coordinator import EnergyCockpitConfigEntry, EnergyCockpitCoordinator
from .planner import STRATEGIES


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergyCockpitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the strategy once a car is mapped (a mapping change reloads)."""
    if entry.runtime_data.conf.get(CONF_EV_POWER):
        async_add_entities([ChargingStrategySelect(entry.runtime_data)])


class ChargingStrategySelect(CoordinatorEntity[EnergyCockpitCoordinator], SelectEntity):
    """Cheapest, solar first or now: how the plan fills the car up to the next date."""

    _attr_has_entity_name = True
    _attr_translation_key = "ev_strategy"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(STRATEGIES)

    def __init__(self, coordinator: EnergyCockpitCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_ev_strategy"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def current_option(self) -> str:
        return self.coordinator.sched.get("strategy") or "cheap"

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_schedule({"strategy": option})
