"""Select: how to charge (as on the Auto page), what smart charging puts first, how fast "now" is,
and the own charge mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_EV_POWER, DOMAIN, NAME, OWN_MODES
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the strategy once a car is mapped, the charge mode once the Energy Center drives the wallbox.

    A mapping change reloads the entry.
    """
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []
    if coordinator.conf.get(CONF_EV_POWER):
        entities += [ChargingStrategySelect(coordinator), PreferSelect(coordinator)]
        if coordinator.slow_kw() is not None:
            entities.append(SpeedSelect(coordinator))
    if coordinator.own_control:
        entities.append(ChargeModeSelect(coordinator))
    async_add_entities(entities)


class _ScheduleSelect(CoordinatorEntity[HomeEnergyCenterCoordinator], SelectEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _key = ""

    def __init__(self, coordinator: HomeEnergyCenterCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{self._attr_translation_key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )


class ChargingStrategySelect(_ScheduleSelect):
    """Off, smart (this once only: single) or now: as the tiles on the Auto page."""

    _attr_translation_key = "ev_strategy"
    _attr_entity_category = None  # the main control of the automation: with it, not under "Configuration"
    _attr_options = ["off", "smart", "single", "now"]

    @property
    def current_option(self) -> str:
        return self.coordinator.choice()

    async def async_select_option(self, option: str) -> None:
        if not self.coordinator.can_automate():
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_controllable")
        await self.coordinator.async_set_schedule({"auto": True, "choice": option})


class PreferSelect(_ScheduleSelect):
    """What smart charging puts first: the price, the sun, or clean grid power."""

    _attr_translation_key = "ev_prefer"

    def __init__(self, coordinator: HomeEnergyCenterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_options = list(coordinator.prefers())

    @property
    def current_option(self) -> str:
        return self.coordinator.sched.get("prefer") or "cheap"

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_schedule({"prefer": option})


class SpeedSelect(_ScheduleSelect):
    """How fast "now" charges: the smallest current (more with sun) or full power."""

    _attr_translation_key = "ev_speed"

    @property
    def options(self) -> list[str]:
        """A fixed current is set in the panel, where its amps are; here it only shows."""
        return ["slow", "fast", *(["fixed"] if self.current_option == "fixed" else [])]

    @property
    def current_option(self) -> str:
        return self.coordinator.sched.get("speed") or "fast"

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_schedule({"speed": option})


class ChargeModeSelect(CoordinatorEntity[HomeEnergyCenterCoordinator], SelectEntity):
    """Off, solar only or now: what the Energy Center does with the wallbox.

    The charging automation switches it by the plan; set by hand, the automation pauses until
    the next appointment, as with any charge mode.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ev_mode"
    _attr_options = list(OWN_MODES)

    def __init__(self, coordinator: HomeEnergyCenterCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_ev_mode"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def current_option(self) -> str | None:
        return self.coordinator.mode_now()

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_own_mode(option)
