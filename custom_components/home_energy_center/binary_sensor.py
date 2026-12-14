"""Binary sensor: enough solar surplus to charge the car. Meant as automation trigger."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_EV_MIN_PV_KW, DEFAULT_EV_MIN_PV_KW, DOMAIN, NAME
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator

# Switch off only well below the threshold, so a passing cloud does not flap the sensor.
OFF_FACTOR = 0.7


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the surplus sensor."""
    async_add_entities([SurplusForCarSensor(entry.runtime_data)])


class SurplusForCarSensor(CoordinatorEntity[HomeEnergyCenterCoordinator], BinarySensorEntity):
    """On while the solar surplus reaches the wallbox minimum (with hysteresis)."""

    _attr_has_entity_name = True
    _attr_translation_key = "pv_surplus_for_ev"

    def __init__(self, coordinator: HomeEnergyCenterCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_pv_surplus_for_ev"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )
        self._on = False
        self._threshold_w = 1000 * float(coordinator.conf.get(CONF_EV_MIN_PV_KW, DEFAULT_EV_MIN_PV_KW))
        self._evaluate()

    def _evaluate(self) -> None:
        surplus = self.coordinator.surplus_w
        if surplus is None:
            return
        if surplus >= self._threshold_w:
            self._on = True
        elif surplus < self._threshold_w * OFF_FACTOR:
            self._on = False

    @callback
    def _handle_coordinator_update(self) -> None:
        self._evaluate()
        super()._handle_coordinator_update()

    @property
    def is_on(self) -> bool:
        return self._on

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.surplus_w is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        surplus = self.coordinator.surplus_w
        return {
            "surplus_w": round(surplus) if surplus is not None else None,
            "threshold_w": round(self._threshold_w),
        }
