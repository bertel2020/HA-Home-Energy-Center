"""Derived sensors, usable in automations and the HA energy views."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_EV_CONSUMPTION, CONF_EV_POWER, DEFAULT_EV_CONSUMPTION, DOMAIN, NAME
from .coordinator import EnergyCockpitConfigEntry, EnergyCockpitCoordinator
from .sessions import months, summary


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
    entities: list[SensorEntity] = [CockpitSensor(entry.runtime_data, d) for d in SENSORS]
    if entry.runtime_data.conf.get(CONF_EV_POWER):
        entities.append(EvSolarShareSensor(entry.runtime_data))
    async_add_entities(entities)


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


class EvSolarShareSensor(CoordinatorEntity[EnergyCockpitCoordinator], SensorEntity):
    """Share of the car's charging that came from the sun this month, home battery included.

    The same number as in the "Auto geladen" card: finished charging sessions of the current
    month. Unknown until the month has one. The last session is in the attributes.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ev_solar_share"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: EnergyCockpitCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_ev_solar_share"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )
        self._key: Any = None
        self._month: dict[str, Any] = {}

    def _current(self) -> dict[str, Any]:
        """This month's totals; worked out again only when a session ends or the month turns."""
        c = self.coordinator
        done = c.sessions.sessions
        now = dt_util.now()
        key = (len(done), done[-1]["end"] if done else None, now.strftime("%Y-%m"))
        if key != self._key:
            cons = float(c.conf.get(CONF_EV_CONSUMPTION, DEFAULT_EV_CONSUMPTION))
            self._month = months(done, dt_util.get_default_time_zone(), cons, None, n=1, now=now)[0]
            self._key = key
        return self._month

    @property
    def native_value(self) -> float | None:
        share = self._current().get("pv_share")
        return None if share is None else round(share * 100, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self._current()
        done = self.coordinator.sessions.sessions
        last = summary(done[-1]) if done else None
        return {
            "month_kwh": m.get("kwh"),
            "month_sessions": m.get("n"),
            "month_cost": m.get("cost_eur"),
            "last_session_share": None if last is None else round(last["pv_share"] * 100, 1),
            "last_session_kwh": None if last is None else last["kwh"],
            "last_session_end": None if last is None else last["end"],
        }
