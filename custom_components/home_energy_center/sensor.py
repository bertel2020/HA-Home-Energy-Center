"""Derived sensors, usable in automations and the HA energy views."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BALCONY_CAPACITY, CONF_BALCONY_SOC, CONF_BATTERY_CAPACITY, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_EV_POWER,
    CONF_GRID_POWER, DOMAIN, NAME, SIGNAL_COUNTERS,
)
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .counters import EUR
from .roles import all_pv, bank_power
from .sessions import months, summary


@dataclass(frozen=True, kw_only=True)
class EnergyCenterSensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[HomeEnergyCenterCoordinator], float | None]
    needs: Callable[[dict[str, Any]], bool] = lambda conf: True  # made only when the mapping has what it shows


def _snap(attr: str) -> Callable[[HomeEnergyCenterCoordinator], float | None]:
    return lambda c: getattr(c.data, attr) if c.data else None


def _battery_level(c: HomeEnergyCenterCoordinator) -> float | None:
    """Charge level of the home battery and the balcony storage together, weighted by their capacity."""
    conf, inp = c.settings(), c.inputs
    if inp is None:
        return None
    parts = [(soc, conf.get(cap)) for soc, cap in ((inp.battery_soc, CONF_BATTERY_CAPACITY),
                                                    (inp.bank_soc, CONF_BALCONY_CAPACITY)) if soc is not None]
    if len(parts) == 1:
        return round(parts[0][0], 1)
    if not parts or any(not cap for _, cap in parts):
        return None  # two storages but no way to tell how much each one counts
    return round(sum(soc * cap for soc, cap in parts) / sum(cap for _, cap in parts), 1)


def _has_battery(conf: dict[str, Any]) -> bool:
    return bool(conf.get(CONF_BATTERY_POWER) or bank_power(conf))


def _watts(*, key: str, attr: str, needs: Callable[[dict[str, Any]], bool]) -> EnergyCenterSensorDescription:
    return EnergyCenterSensorDescription(
        key=key, translation_key=key, device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0, value_fn=_snap(attr), needs=needs,
    )


SENSORS: tuple[EnergyCenterSensorDescription, ...] = (
    EnergyCenterSensorDescription(
        key="house_power", translation_key="house_power",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=_snap("house"),
    ),
    EnergyCenterSensorDescription(
        key="unmetered_power", translation_key="unmetered_power",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=_snap("rest"),
    ),
    EnergyCenterSensorDescription(
        key="self_sufficiency", translation_key="self_sufficiency",
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: round(c.data.self_sufficiency * 100, 1)
        if c.data and c.data.self_sufficiency is not None else None,
    ),
    EnergyCenterSensorDescription(
        key="pv_surplus", translation_key="pv_surplus",
        device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0,
        value_fn=lambda c: c.surplus_w,
    ),
    EnergyCenterSensorDescription(
        key="grid_cost_rate", translation_key="grid_cost_rate",
        native_unit_of_measurement="EUR/h", state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.cost,
    ),
    _watts(key="pv_power", attr="pv_total", needs=lambda conf: bool(all_pv(conf))),
    _watts(key="grid_import_power", attr="grid_import", needs=lambda conf: bool(conf.get(CONF_GRID_POWER))),
    _watts(key="grid_export_power", attr="grid_export", needs=lambda conf: bool(conf.get(CONF_GRID_POWER))),
    _watts(key="battery_charge_power", attr="battery_charge", needs=_has_battery),
    _watts(key="battery_discharge_power", attr="battery_discharge", needs=_has_battery),
    EnergyCenterSensorDescription(
        key="battery_level", translation_key="battery_level", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, value_fn=_battery_level,
        needs=lambda conf: bool(conf.get(CONF_BATTERY_SOC) or (bank_power(conf) and conf.get(CONF_BALCONY_SOC))),
    ),
)


def counter_keys(conf: dict[str, Any]) -> list[str]:
    """The counters that mean something with this mapping."""
    if not conf.get(CONF_GRID_POWER):
        return []
    pv, car = bool(all_pv(conf)), bool(conf.get(CONF_EV_POWER))
    battery = bool(conf.get(CONF_BATTERY_POWER) or bank_power(conf))
    keys = ["house", "grid_cost"]
    if pv:
        keys.append("pv")
    if pv or battery:
        keys += ["house_grid", "feed_in_revenue", "savings"]
    if pv:
        keys.append("house_solar")
    if battery:
        keys += ["house_battery", "battery_in", "battery_out"]
    if car:
        keys += ["ev", "ev_cost"]
        if pv or battery:
            keys.append("ev_grid")
        if pv:
            keys.append("ev_solar")
        if battery:
            keys.append("ev_battery")
    return keys


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the derived sensors."""
    entities: list[SensorEntity] = [
        EnergyCenterSensor(entry.runtime_data, d) for d in SENSORS if d.needs(entry.runtime_data.conf)]
    if entry.runtime_data.conf.get(CONF_EV_POWER):
        entities.append(EvSolarShareSensor(entry.runtime_data))
    entities += [CounterSensor(entry.runtime_data, key) for key in counter_keys(entry.runtime_data.conf)]
    async_add_entities(entities)


class EnergyCenterSensor(CoordinatorEntity[HomeEnergyCenterCoordinator], SensorEntity):
    """A value derived from the snapshot."""

    _attr_has_entity_name = True
    entity_description: EnergyCenterSensorDescription

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, description: EnergyCenterSensorDescription) -> None:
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


class CounterSensor(SensorEntity):
    """kWh or EUR counted since the Energy Center is set up, for the energy dashboard and archives.

    Not a coordinator entity: it follows its own signal once a minute, and keeps its total while
    the sensors behind it are away.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, key: str) -> None:
        self._coordinator = coordinator
        self._key = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = f"{key}_total"
        self._attr_unique_id = f"{entry_id}_{key}_total"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )
        if key in EUR:  # amounts of money may go down, so Home Assistant only allows "total"
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_state_class = SensorStateClass.TOTAL
            self._attr_native_unit_of_measurement = "EUR"
            self._attr_suggested_display_precision = 2
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
            self._attr_suggested_display_precision = 1

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, f"{SIGNAL_COUNTERS}_{self._coordinator.config_entry.entry_id}", self._show))

    @callback
    def _show(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float:
        return round(self._coordinator.counters.totals[self._key], 3)


class EvSolarShareSensor(CoordinatorEntity[HomeEnergyCenterCoordinator], SensorEntity):
    """Share of the car's charging that came from the sun this month, home battery included.

    The same number as in the "Auto geladen" card: finished charging sessions of the current
    month. Unknown until the month has one. The last session is in the attributes.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ev_solar_share"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: HomeEnergyCenterCoordinator) -> None:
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
            cons = c.ev_consumption()
            self._month = months(done, dt_util.get_default_time_zone(), cons, n=1, now=now)[0]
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
