"""Derived sensors, usable in automations and the HA energy views."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import logging
import math
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BALCONY_CAPACITY, CONF_BALCONY_SOC, CONF_BATTERY_CAPACITY, CONF_BATTERY_POWER, CONF_BATTERY_SOC,
    CONF_DYN_PRICE_ENTITY, CONF_EV_MODE_ENTITY, CONF_EV_POWER, CONF_FORECAST_SOURCES, CONF_GRID_POWER, CONF_PRICE_ENTITY, DOMAIN, NAME, SIGNAL_COUNTERS,
)
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .entity import device, unique_id
from .counters import EUR
from .roles import all_pv, bank_power, homes, plants, store_powers
from .sessions import months, summary
from .trafficlight import COLORS


_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class EnergyCenterSensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[HomeEnergyCenterCoordinator], float | None]
    needs: Callable[[dict[str, Any]], bool] = lambda conf: True  # made only when the mapping has what it shows


def _snap(attr: str) -> Callable[[HomeEnergyCenterCoordinator], float | None]:
    return lambda c: getattr(c.data, attr) if c.data else None


def _battery_level(c: HomeEnergyCenterCoordinator) -> float | None:
    """Charge level of all home batteries and balcony storages together, weighted by their capacity."""
    if c.inputs is None:
        return None
    # A level entity without a power sensor does not make a home battery: the panel leaves it out too.
    stores = [(b.bat_reading()[1], b.settings().get(CONF_BATTERY_CAPACITY), b.conf.get(CONF_BATTERY_SOC)) for b in c.batteries if b.conf.get(CONF_BATTERY_POWER)]
    stores += [(p.inputs.bank_soc, p.settings().get(CONF_BALCONY_CAPACITY), p.conf.get(CONF_BALCONY_SOC)) for p in c.plants if bank_power(p.conf)]
    parts = [(soc, cap) for soc, cap, _ in stores if soc is not None]
    wanted = sum(1 for _, _, level in stores if level)
    if len(parts) < wanted:
        return None  # one of several storages is unknown for a moment: no jump to the others' level
    if len(parts) == 1:
        return round(parts[0][0], 1)
    if not parts or any(not cap for _, cap in parts):
        return None  # several storages but no way to tell how much each one counts
    return round(sum(soc * cap for soc, cap in parts) / sum(cap for _, cap in parts), 1)


def _self_consumption(c: HomeEnergyCenterCoordinator) -> float | None:
    """The share of the solar power used at home (storages included) and not fed in, as the balance counts it."""
    if not c.data or c.data.grid_export is None or c.data.pv_total <= 0:
        return None
    if c.inputs is None or any(v is None for v in c.inputs.pv.values()):
        return None  # one of several systems is unknown: its share would be missing
    return round(max(0.0, c.data.pv_total - c.data.grid_export) / c.data.pv_total * 100, 1)


def _has_battery(conf: dict[str, Any]) -> bool:
    return bool(store_powers(conf))


def _watts(*, key: str, attr: str, needs: Callable[[dict[str, Any]], bool],
           known: Callable[[HomeEnergyCenterCoordinator], bool] | None = None) -> EnergyCenterSensorDescription:
    value = _snap(attr)
    return EnergyCenterSensorDescription(
        key=key, translation_key=key, device_class=SensorDeviceClass.POWER, native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0, needs=needs,
        value_fn=value if known is None else (lambda c: value(c) if known(c) else None),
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
        key="self_consumption", translation_key="self_consumption",
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, value_fn=_self_consumption, needs=lambda conf: bool(all_pv(conf)),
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
    _watts(key="pv_power", attr="pv_total", needs=lambda conf: bool(all_pv(conf)),
           known=lambda c: c.inputs is not None and any(v is not None for v in c.inputs.pv.values())),
    _watts(key="grid_import_power", attr="grid_import", needs=lambda conf: bool(conf.get(CONF_GRID_POWER))),
    _watts(key="grid_export_power", attr="grid_export", needs=lambda conf: bool(conf.get(CONF_GRID_POWER))),
    _watts(key="battery_charge_power", attr="battery_charge", needs=_has_battery),
    _watts(key="battery_discharge_power", attr="battery_discharge", needs=_has_battery),
    EnergyCenterSensorDescription(
        key="battery_level", translation_key="battery_level", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, value_fn=_battery_level,
        needs=lambda conf: any(x.get(CONF_BATTERY_POWER) and x.get(CONF_BATTERY_SOC) for x in homes(conf))
        or any(bank_power(x) and x.get(CONF_BALCONY_SOC) for x in plants(conf)),
    ),
)


@dataclass(frozen=True, kw_only=True)
class PlanSensorDescription(SensorEntityDescription):
    """A value of the charging plan or the price curve: worked out once a minute, not on every reading.

    ``history``: from the hourly timeline, which is read (and cached) first.
    """

    value_fn: Callable[[HomeEnergyCenterCoordinator, dict[str, Any] | None], Any]
    attrs_fn: Callable[[HomeEnergyCenterCoordinator, dict[str, Any] | None], dict[str, Any]] | None = None
    needs: Callable[[dict[str, Any]], bool] = lambda conf: True
    history: bool = False


def _plan(c: HomeEnergyCenterCoordinator) -> dict[str, Any]:
    """The charging plan of this wallbox (a further one: its part of "evs")."""
    payload = c.payload() or {}
    box_id = getattr(c, "box_id", "")
    ev = next((e for e in payload.get("evs") or [] if e.get("box") == box_id), None) if box_id else payload.get("ev")
    return (ev or {}).get("schedule") or {}


def _when(text: Any) -> Any:
    return dt_util.parse_datetime(text) if isinstance(text, str) else None


def _plan_need(c: HomeEnergyCenterCoordinator, _h: dict[str, Any] | None) -> float | None:
    sc = _plan(c)
    return 0.0 if sc.get("state") == "done" else (sc.get("plan") or {}).get("need_kwh")


def _plan_attrs(c: HomeEnergyCenterCoordinator, _h: dict[str, Any] | None) -> dict[str, Any]:
    sc = _plan(c)
    plan, nxt = sc.get("plan") or {}, sc.get("next") or {}
    return {
        "automation": sc.get("auto"), "goal_percent": nxt.get("soc"), "strategy": plan.get("strategy"),
        "feasible": plan.get("feasible"), "short_kwh": plan.get("short_kwh"), "solar_share": plan.get("pv_share"),
        "saving_eur": plan.get("saving_eur"),
    }


def _cheap(h: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    cheap = ((h or {}).get("price_curve") or {}).get("cheap")
    hours = (h or {}).get("hours") or []
    return (cheap, hours) if cheap and 0 <= cheap["start"] < len(hours) else None


def _cheap_start(_c: HomeEnergyCenterCoordinator, h: dict[str, Any] | None) -> Any:
    found = _cheap(h)
    return _when(found[1][found[0]["start"]]["t"]) if found else None


def _cheap_avg(_c: HomeEnergyCenterCoordinator, h: dict[str, Any] | None) -> float | None:
    found = _cheap(h)
    return found[0]["avg"] if found else None


def _cheap_attrs(_c: HomeEnergyCenterCoordinator, h: dict[str, Any] | None) -> dict[str, Any]:
    found = _cheap(h)
    if not found:
        return {}
    (cheap, hours), curve = found, (h or {}).get("price_curve") or {}
    end = hours[cheap["end"]]["t"] if cheap["end"] < len(hours) else None
    return {"ends": end, "hours": cheap["end"] - cheap["start"], "lowest": curve.get("lo"), "highest": curve.get("hi"),
            "based_on": curve.get("key")}


def _forecast(key: str) -> Callable[[HomeEnergyCenterCoordinator, dict[str, Any] | None], float | None]:
    """A figure of the solar forecast as the panel plans with it (fitted to the own system)."""
    def read(_c: HomeEnergyCenterCoordinator, h: dict[str, Any] | None) -> float | None:
        fc = (h or {}).get("forecast") or {}
        return fc.get(key) if fc.get("has_solar_forecast") else None
    return read


def _forecast_attrs(_c: HomeEnergyCenterCoordinator, h: dict[str, Any] | None) -> dict[str, Any]:
    fc = (h or {}).get("forecast") or {}
    cal = fc.get("calibration") or {}
    return {"fitted_by": cal.get("factor"), "fitted_on_days": cal.get("days")}


def _light_attrs(c: HomeEnergyCenterCoordinator, _h: dict[str, Any] | None) -> dict[str, Any]:
    x = c.light
    if not x:
        return {}
    start, end = x["next"] or (None, None)
    return {"until": x["until"], "next_good_start": start, "next_good_end": end, "cost_now": round(x["hours"][0]["cost"], 3),
            "lowest": round(x["best"]["cost"], 3), "highest": round(x["worst"]["cost"], 3), "same_all_day": x["flat"]}


_TIME = {"device_class": SensorDeviceClass.TIMESTAMP}
_KWH = {"device_class": SensorDeviceClass.ENERGY, "native_unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR,
        "suggested_display_precision": 1}
_has_forecast = lambda conf: bool(conf.get(CONF_FORECAST_SOURCES))  # noqa: E731
_EUR_KWH = {"native_unit_of_measurement": "EUR/kWh", "state_class": SensorStateClass.MEASUREMENT,
            "suggested_display_precision": 3}
_has_car = lambda conf: bool(conf.get(CONF_EV_POWER))  # noqa: E731
# A price from a number helper holds one value; only a spot price or a tariff sensor lists the hours ahead.
_has_prices = lambda conf: bool(conf.get(CONF_DYN_PRICE_ENTITY) or (  # noqa: E731
    conf.get(CONF_PRICE_ENTITY) and str(conf[CONF_PRICE_ENTITY]).split(".", 1)[0] not in ("input_number", "number")))

PLAN_SENSORS: tuple[PlanSensorDescription, ...] = (
    PlanSensorDescription(  # "history" keeps the timeline fresh that the light is worked out from
        key="energy_light", translation_key="energy_light", device_class=SensorDeviceClass.ENUM, options=list(COLORS),
        needs=lambda conf: bool(conf.get(CONF_GRID_POWER)), history=True,
        value_fn=lambda c, _h: (c.light or {}).get("color"), attrs_fn=_light_attrs,
    ),
    PlanSensorDescription(
        key="ev_plan_state", translation_key="ev_plan_state", device_class=SensorDeviceClass.ENUM,
        options=["ok", "done", "no_forecast", "unknown", "none"], needs=_has_car,
        value_fn=lambda c, _h: _plan(c).get("state"), attrs_fn=_plan_attrs,
    ),
    PlanSensorDescription(
        key="ev_departure", translation_key="ev_departure", needs=_has_car, **_TIME,
        value_fn=lambda c, _h: _when((_plan(c).get("next") or {}).get("at")),
    ),
    PlanSensorDescription(
        key="ev_plan_start", translation_key="ev_plan_start", needs=_has_car, **_TIME,
        value_fn=lambda c, _h: _when((_plan(c).get("plan") or {}).get("first")),
    ),
    PlanSensorDescription(
        key="ev_plan_end", translation_key="ev_plan_end", needs=_has_car, **_TIME,
        value_fn=lambda c, _h: _when((_plan(c).get("plan") or {}).get("last_end")),
    ),
    PlanSensorDescription(
        key="ev_plan_need", translation_key="ev_plan_need", needs=_has_car, device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1, value_fn=_plan_need,
    ),
    PlanSensorDescription(
        key="ev_plan_cost", translation_key="ev_plan_cost", needs=_has_car, device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR", suggested_display_precision=2,
        value_fn=lambda c, _h: (_plan(c).get("plan") or {}).get("cost_eur"),
    ),
    PlanSensorDescription(
        key="pv_forecast_today", translation_key="pv_forecast_today", needs=_has_forecast, history=True, **_KWH,
        value_fn=_forecast("today_pv_kwh"), attrs_fn=_forecast_attrs,
    ),
    PlanSensorDescription(
        key="pv_forecast_left", translation_key="pv_forecast_left", needs=_has_forecast, history=True, **_KWH,
        value_fn=_forecast("left_pv_kwh"),
    ),
    PlanSensorDescription(
        key="pv_forecast_tomorrow", translation_key="pv_forecast_tomorrow", needs=_has_forecast, history=True, **_KWH,
        value_fn=_forecast("tomorrow_pv_kwh"), attrs_fn=_forecast_attrs,
    ),
    PlanSensorDescription(
        key="price_now", translation_key="price_now", value_fn=lambda c, _h: c.price_eur_kwh(), **_EUR_KWH,
    ),
    PlanSensorDescription(
        key="price_cheapest_start", translation_key="price_cheapest_start", needs=_has_prices, history=True, **_TIME,
        value_fn=_cheap_start, attrs_fn=_cheap_attrs,
    ),
    PlanSensorDescription(
        key="price_cheapest_avg", translation_key="price_cheapest_avg", needs=_has_prices, history=True, **_EUR_KWH,
        value_fn=_cheap_avg,
    ),
)


def counter_keys(conf: dict[str, Any]) -> list[str]:
    """The counters that mean something with this mapping."""
    if not conf.get(CONF_GRID_POWER):
        return []
    pv, car = bool(all_pv(conf)), bool(conf.get(CONF_EV_POWER))
    battery = bool(store_powers(conf))
    keys = ["grid_import", "grid_export", "house", "grid_cost"]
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
    co = entry.runtime_data
    for box in co.boxes:  # each wallbox's car
        if box.conf.get(CONF_EV_POWER):
            entities.append(EvSolarShareSensor(co, box))
        if _has_car_switch(box):
            entities.append(LastActionSensor(co, box))
    entities += [CounterSensor(entry.runtime_data, key) for key in counter_keys(entry.runtime_data.conf)]
    entities += [PlanSensor(co, d) for d in PLAN_SENSORS if d.needs(co.conf)]
    entities += [PlanSensor(co, d, box) for box in co.boxes[1:] for d in PLAN_SENSORS
                 if d.key.startswith("ev_") and d.needs(box.conf)]
    for eid in entry.runtime_data.appliance_ids:
        entities += [ApplianceStateSensor(entry.runtime_data, eid), ApplianceStartSensor(entry.runtime_data, eid)]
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


def _has_car_switch(c: HomeEnergyCenterCoordinator) -> bool:
    """The same condition as for the charging automation's switch."""
    return bool(c.own_control or (c.conf.get(CONF_EV_POWER) and c.conf.get(CONF_EV_MODE_ENTITY)))


class LastActionSensor(CoordinatorEntity[HomeEnergyCenterCoordinator], SensorEntity):
    """When the charging automation last did something, and what and why in the attributes.

    The same entry as "last_action" on the switch, but with a state that changes with each action,
    so the logbook and history show it. Unknown until the automation has done something.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ev_last_action"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, box: Any = None) -> None:
        super().__init__(coordinator)
        self.box = box or coordinator
        self._attr_unique_id = unique_id(coordinator, self.box, "ev_last_action")
        self._attr_device_info = device(coordinator, self.box)

    def _last(self) -> dict[str, Any]:
        return (self.box.sched.get("log") or [None])[-1] or {}

    @property
    def native_value(self) -> Any:
        at = self._last().get("at")
        return dt_util.parse_datetime(at) if isinstance(at, str) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last = self._last()
        return {"action": last.get("k"), "reason": last.get("why"), "to": last.get("to"), "from": last.get("frm"),
                "dry_run": bool(last.get("dry")) or str(last.get("k", "")).startswith("dry")}


class PlanSensor(SensorEntity):
    """The charging plan, the price curve and the solar forecast for automations, dashboards and notifications.

    Follows the counters' signal once a minute: the plan is worked out for the panel anyway, but
    not on every reading. Unknown while there is no departure, plan or price curve.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: PlanSensorDescription

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, description: PlanSensorDescription, box: Any = None) -> None:
        self._coordinator = coordinator
        self._box = box or coordinator  # whose car: a further wallbox's plan sensors read its plan
        self.entity_description = description
        self._attr_unique_id = unique_id(coordinator, self._box, description.key)
        self._attr_device_info = device(coordinator, self._box)
        self._history: dict[str, Any] | None = None
        self._task: asyncio.Task[None] | None = None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, f"{SIGNAL_COUNTERS}_{self._coordinator.config_entry.entry_id}", self._show))
        self._show()

    async def async_will_remove_from_hass(self) -> None:
        if self._task is not None:
            self._task.cancel()

    @callback
    def _show(self) -> None:
        if self.entity_description.history:
            # Owned by the entry (stopped with it) and not twice at once: it is signalled every minute.
            if self._task is None or self._task.done():
                self._task = self._coordinator.config_entry.async_create_background_task(
                    self.hass, self._async_show(), f"{DOMAIN} {self.entity_description.key}")
        else:
            self.async_write_ha_state()

    async def _async_show(self) -> None:
        try:
            # An hour old is fresh enough for a forecast and a price curve: no work every five minutes in the background.
            self._history = await self._coordinator.async_history(ttl_s=3600)
        except Exception:  # noqa: BLE001 - a broken timeline must not take the entity down
            _LOGGER.debug("The price curve could not be read", exc_info=True)
        self.async_write_ha_state()

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._box, self._history)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self._box, self._history) if fn else None


class CounterSensor(RestoreEntity, SensorEntity):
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
        # The totals are written with a delay: after a crash they may be below what was shown last. A kWh
        # counter that goes down more than a tenth would count as a new meter and add everything again.
        last = await self.async_get_last_state()
        try:
            shown = float(last.state) if last is not None else None
        except ValueError:
            shown = None
        if shown is not None and math.isfinite(shown) and shown > self._coordinator.counters.totals[self._key]:
            self._coordinator.counters.totals[self._key] = shown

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

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, box: Any = None) -> None:
        super().__init__(coordinator)
        self.box = box or coordinator
        self._attr_unique_id = unique_id(coordinator, self.box, "ev_solar_share")
        self._attr_device_info = device(coordinator, self.box)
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
        done = self.box.sessions.sessions
        last = summary(done[-1]) if done else None
        return {
            "month_kwh": m.get("kwh"),
            "month_sessions": m.get("n"),
            "month_cost": m.get("cost_eur"),
            "last_session_share": None if last is None else round(last["pv_share"] * 100, 1),
            "last_session_kwh": None if last is None else last["kwh"],
            "last_session_end": None if last is None else last["end"],
        }


APPLIANCE_STATES = ["off", "ready", "planned", "starting", "due", "failed", "running", "done"]


class _ApplianceEntity(CoordinatorEntity[HomeEnergyCenterCoordinator]):
    """One appliance with a start window; named after it."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, eid: str, key: str) -> None:
        super().__init__(coordinator)
        self._eid = eid
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_appliance_{key}_{eid}"
        self._attr_translation_key = f"appliance_{key}"
        self._attr_translation_placeholders = {"appliance": coordinator.label_of(eid)}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE)


class ApplianceStateSensor(_ApplianceEntity, SensorEntity):
    """Where the run stands: off, ready, planned, starting, start it yourself, failed, running, done."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = APPLIANCE_STATES

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, eid: str) -> None:
        super().__init__(coordinator, eid, "state")

    @property
    def native_value(self) -> str:
        return self.coordinator.appliance_job(self._eid).state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        v = self.coordinator.appliance_view(self._eid)
        plan = v["plan"] or {}
        return {"power_sensor": self._eid, "start_by": v["start_how"], "finish": v["finish"], "start": v["start_at"],
                "end": plan.get("end"), "solar_share": plan.get("sun"), "late": plan.get("late"), "energy_kwh": v["kwh"],
                "programme_minutes": v["program"]["minutes"], "programme_kwh": v["program"]["kwh"], "learnt_from_runs": v["program"]["runs"]}


class ApplianceStartSensor(_ApplianceEntity, SensorEntity):
    """When the appliance is planned to start; unknown while nothing is planned."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, eid: str) -> None:
        super().__init__(coordinator, eid, "start")

    @property
    def native_value(self) -> Any:
        job = self.coordinator.appliance_job(self._eid)
        return job.start_at if job.state in ("planned", "starting", "due") else None
