"""Config flow and validation of the role mapping, which the panel edits."""

from __future__ import annotations

import re

from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_registry as er, selector as sel

from . import gridfee, noxcast, rates
from .const import (
    CONF_BALCONIES, CONF_BATTERIES, CONF_WALLBOXES, BALCONY_KEYS, BATTERY_KEYS, EV_KEYS, MAX_BALCONIES, MAX_BATTERIES, MAX_WALLBOXES,
    CONF_BATTERY_SOC_LIMIT, CONF_BATTERY_SOC_LIMIT_ENTITY, CONF_BATTERY_RESERVE_ENTITY,
    CONF_GRID_CURRENT, CONF_GRID_FUSE, CONF_GRID_LIMIT, CONF_GRID_THROTTLE, CONF_GRID_THROTTLE_KW, CONF_REPORT_NOTIFY, CONF_WORKDAY,
    CONF_CHEAP_FROM, CONF_CHEAP_NOTIFY, CONF_CHEAP_TO, CONF_CHEAP_WHEN,
    CONF_AWAY_AFTER, CONF_AWAY_ENTITY, CONF_AWAY_WORD,
    CONF_PUSH_FROM, CONF_PUSH_NIGHT, CONF_PUSH_NOTIFY, CONF_PUSH_OFF, CONF_PUSH_ON, CONF_PUSH_TO, MAX_PUSH_TARGETS,
    CONF_HP_BLOCK, CONF_HP_BOOST, CONF_HP_CHEAP_H, CONF_HP_DEAR_H, CONF_HP_DEVICE, CONF_HP_FORCE_H, CONF_HP_FORCE_W, CONF_HP_POWER, CONF_HP_SUN, CONF_HP_THROTTLE,
    CONF_TARIFFS, CONF_TARIFF_FROM, MAX_TARIFFS,
    CONF_BASE_FEE, CONF_DYN_BASE_FEE, CONF_DYN_VAT, CONF_OFFER_BASE_FEE, CONF_OFFER_PRICE, CONF_SPOT_ONLINE,
    BALCONY_SETTINGS, BATTERY_SETTINGS, CONF_EV_MAX_CURRENT, CONF_EV_MIN_CURRENT, CONF_EV_START_DELAY, CONF_EV_STOP_DELAY,
    DEFAULT_EV_START_DELAY, DEFAULT_EV_STOP_DELAY, CONF_EV_ON_STOP, CONF_EV_FAILSAFE, DEFAULT_EV_ON_STOP, ON_STOP_CHOICES, BALANCE_SOURCES, CONF_BALANCE_SOURCE, CONF_ZA_ENTRY,
    CONF_DYN_PRICE_ENTITY, CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT,
    CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY, CONF_BATTERY_FAULT, CONF_BATTERY_TEMP, CONF_OUTDOOR_TEMP, METER_KEYS,
    CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY,
    CONF_BALCONY_CAPACITY, CONF_BALCONY_EFFICIENCY, CONF_BALCONY_FAULT, CONF_BALCONY_FORECAST, CONF_BALCONY_FORECAST_IN, CONF_BALCONY_INVERT, CONF_BALCONY_MAX_DISCHARGE,
    CONF_BALCONY_MAX_SOC, CONF_BALCONY_MODE, CONF_BALCONY_OUTPUT, CONF_BALCONY_POWER, CONF_BALCONY_PV, CONF_BALCONY_RESERVE, CONF_BALCONY_SOC, CONF_BALCONY_SUN, CONF_BALCONY_TEMP,
    CONF_BATTERY_CAPACITY, CONF_BATTERY_EFFICIENCY, CONF_BATTERY_MAX_DISCHARGE, CONF_BATTERY_RESERVE, CONF_EV_CAR_PLUGGED, CONF_EV_CONNECTED, CONF_EV_CONSUMPTION,
    CONF_EV_MAX_KW, CONF_EV_MIN_PV_KW, CONF_EV_MODE_ENTITY, CONF_EV_TARGET, CONF_EV_CAR_LIMIT,
    CONF_EV_FAULT, CONF_EV_HEALTH, CONF_EV_STATUS, CONF_EV_PHASE_SWITCH, CONF_EV_ENERGY, CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_CO2, CONF_EV_CAR_LIMIT_WRITE, CONF_EV_CONSUMPTION_ENTITY, CONF_EV_REFRESH, CONF_EV_SOC_MORE, CONF_EV_SOC_WARN, SOC_WARN_HOURS, CONF_EV_WEATHER, CONF_EV_COLD_SENSOR, CONF_EV_ODOMETER,
    CONF_EV_CURRENT, CONF_EV_DISABLE, CONF_EV_ENABLE, CONF_EV_ENABLED_STATE, CONF_EV_PHASES, DEFAULT_EV_PHASES, CONF_ICONS, CONF_NAMES, CONF_GROUPS, CONF_GROUP_OF, MAX_GROUPS,
    DEFAULT_BATTERY_RESERVE, DEFAULT_EV_CONSUMPTION, DEFAULT_EV_MAX_KW, DEFAULT_EV_MIN_PV_KW,
    DEFAULT_EV_TARGET,
    CONF_BATTERY_CHARGE_MAX_SOC, CONF_BATTERY_CHARGE_POWER, CONF_BATTERY_GRID_CHARGE, CONF_BATTERY_HOLD, CONF_BATTERY_LOCK, CONF_BATTERY_SPREAD,
    CONF_APPLIANCE_SETUP, CONF_APPLIANCES, APPLIANCE_PREFER, CONF_SWITCH_DEVICES, CONF_SWITCHED, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS, CONF_EV_CAPACITY, CONF_EV_CAPACITY_ENTITY,
    CONF_EV_POWER, CONF_EV_SOC, CONF_FORECAST_OF, CONF_FORECAST_SOURCES, CONF_FEED_IN, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER,
    CONF_FEED_IN_ENTITY, CONF_PRICE, CONF_PRICE_ENTITY, CONF_PV_EXTRAS, CONF_PV_POWER, CONF_CONSUMER_METERS, CONF_STALE_MINUTES, DEFAULT_FEED_IN_CT,
    DEFAULT_PRICE_CT, DEFAULT_STALE_MINUTES, DOMAIN, NAME, PRICE_UNITS,
)
from .away import AFTER_HOURS, kind_of
from .model import SETTING_UNITS, UNIT_FACTORS
from .push import TOPICS
from .roles import all_pv, bank_forecasts, bank_power, homes, plants, store_powers

POWER = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="power"))
EURO_MONTH = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=100, step=0.01, unit_of_measurement="€", mode=sel.NumberSelectorMode.BOX))
CURRENT_SENSORS = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="current", multiple=True))
# §14a: the grid operator's signal, e.g. the control box's relay through a Shelly.
THROTTLE_SIGNAL = sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor", "input_boolean", "switch"]))
GRID_KW = sel.NumberSelector(sel.NumberSelectorConfig(min=1, max=200, step=0.1, unit_of_measurement="kW", mode=sel.NumberSelectorMode.BOX))
POWER_MULTI = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="power", multiple=True))
SENSOR = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor"))
SUN_ENTITY = sel.EntitySelector(sel.EntitySelectorConfig(domain=["sun", "sensor"]))
# A fixed tariff is often kept in a helper (input_number) or a number entity: the panel offers them too.
PRICE_ENTITY = sel.EntitySelector(sel.EntitySelectorConfig(domain=["sensor", "input_number", "number"]))
SWITCH = sel.BooleanSelector()
CENT = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=200, step=0.01, unit_of_measurement="ct/kWh", mode=sel.NumberSelectorMode.BOX))
MINUTES = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=60, step=1, unit_of_measurement="min", mode=sel.NumberSelectorMode.BOX))
KWH = sel.NumberSelector(sel.NumberSelectorConfig(min=1, max=250, step=0.1, unit_of_measurement="kWh", mode=sel.NumberSelectorMode.BOX))

BAT_KWH = sel.NumberSelector(sel.NumberSelectorConfig(min=0.1, max=250, step=0.1, unit_of_measurement="kWh", mode=sel.NumberSelectorMode.BOX))
EFFICIENCY = sel.NumberSelector(sel.NumberSelectorConfig(min=30, max=100, step=1, unit_of_measurement="%", mode=sel.NumberSelectorMode.BOX))
WATT = sel.NumberSelector(sel.NumberSelectorConfig(min=50, max=50000, step=10, unit_of_measurement="W", mode=sel.NumberSelectorMode.BOX))
MAX_SOC = sel.NumberSelector(sel.NumberSelectorConfig(min=50, max=100, step=1, unit_of_measurement="%", mode=sel.NumberSelectorMode.BOX))
PERCENT = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=100, step=1, unit_of_measurement="%", mode=sel.NumberSelectorMode.BOX))
KW = sel.NumberSelector(sel.NumberSelectorConfig(min=0.5, max=50, step=0.1, unit_of_measurement="kW", mode=sel.NumberSelectorMode.BOX))
CONSUMPTION = sel.NumberSelector(sel.NumberSelectorConfig(min=5, max=50, step=0.5, unit_of_measurement="kWh/100 km", mode=sel.NumberSelectorMode.BOX))
CAR_LIMIT = sel.EntitySelector(sel.EntitySelectorConfig(domain=["number", "input_number", "sensor"]))
MODE_ENTITY = sel.EntitySelector(sel.EntitySelectorConfig(domain=["select", "input_select"]))
CONNECTED = sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor", "sensor"]))
ENABLED_STATE = sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor", "sensor", "switch"]))
CURRENT = sel.EntitySelector(sel.EntitySelectorConfig(domain=["number", "input_number"]))
ENABLE = sel.EntitySelector(sel.EntitySelectorConfig(domain=["switch", "input_boolean", "button", "input_button"]))
DISABLE = sel.EntitySelector(sel.EntitySelectorConfig(domain=["button", "input_button"]))
FAULT = sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor", "sensor"]))
SENSOR_MULTI = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", multiple=True))
# One alone was kept as text before.
FORECASTS = vol.All(cv.ensure_list, SENSOR_MULTI)
PHASE_SWITCH = sel.EntitySelector(sel.EntitySelectorConfig(
    domain=["switch", "input_boolean", "select", "input_select", "number", "input_number"]))
ENERGY = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="energy"))
CALENDAR = sel.EntitySelector(sel.EntitySelectorConfig(domain="calendar"))
WEATHER = sel.EntitySelector(sel.EntitySelectorConfig(domain=["weather", "sensor"]))
WORKDAY = sel.EntitySelector(sel.EntitySelectorConfig(domain="binary_sensor", integration="workday"))
NOTIFY = sel.EntitySelector(sel.EntitySelectorConfig(domain="notify"))
REFRESH = sel.EntitySelector(sel.EntitySelectorConfig(domain=["button", "input_button", "script"]))
SCRIPT = sel.EntitySelector(sel.EntitySelectorConfig(domain="script"))
ON_STOP = vol.In(ON_STOP_CHOICES)
SOC_WARN = vol.All(vol.Coerce(int), vol.In(SOC_WARN_HOURS))
# A battery value from a sensor or a helper, as an alternative to the fixed number.
SETTING_ENTITY = sel.EntitySelector(sel.EntitySelectorConfig(domain=["sensor", "number", "input_number"]))
OUTPUT = sel.EntitySelector(sel.EntitySelectorConfig(domain=["number", "input_number"]))
AMPS = sel.NumberSelector(sel.NumberSelectorConfig(min=1, max=80, step=1, unit_of_measurement="A", mode=sel.NumberSelectorMode.BOX))
DELAY = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=0.5, unit_of_measurement="min", mode=sel.NumberSelectorMode.BOX))
PHASES = vol.All(vol.Coerce(int), vol.In((1, 3)))
BUTTONS = ("button", "input_button")

HP_HOURS = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=12, step=1, unit_of_measurement="h", mode=sel.NumberSelectorMode.BOX))
HP_FORCE_W = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=50000, step=100, unit_of_measurement="W", mode=sel.NumberSelectorMode.BOX))
HP_BLOCK_HOURS = sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=6, step=1, unit_of_measurement="h", mode=sel.NumberSelectorMode.BOX))
ONOFF = sel.EntitySelector(sel.EntitySelectorConfig(domain=["switch", "input_boolean"]))
ONOFF_MULTI = sel.EntitySelector(sel.EntitySelectorConfig(domain=["switch", "input_boolean"], multiple=True))
LOCK = sel.EntitySelector(sel.EntitySelectorConfig(domain=["switch", "input_boolean", "number", "input_number"]))
POWER_KEYS = (CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_BATTERY_POWER, CONF_BALCONY_PV, CONF_BALCONY_POWER, CONF_EV_POWER)
POWER_LIST_KEYS = (CONF_PV_POWER, CONF_CONSUMERS)


def _opt(key: str, values: dict[str, Any], default: Any = None) -> vol.Optional:
    """Optional field that shows the current value as suggestion."""
    value = values.get(key, default)
    return vol.Optional(key, description={"suggested_value": value} if value is not None else None)


def grid_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_GRID_POWER, default=v.get(CONF_GRID_POWER, vol.UNDEFINED)): POWER,
        vol.Required(CONF_GRID_INVERT, default=v.get(CONF_GRID_INVERT, False)): SWITCH,
        _opt(CONF_GRID_IMPORT_ENERGY, v): ENERGY,
        _opt(CONF_GRID_EXPORT_ENERGY, v): ENERGY,
        _opt(CONF_HOUSE_POWER, v): POWER,
        _opt(CONF_GRID_LIMIT, v): GRID_KW,
        _opt(CONF_GRID_CURRENT, v): CURRENT_SENSORS,
        _opt(CONF_GRID_FUSE, v): AMPS,
        _opt(CONF_GRID_THROTTLE, v): THROTTLE_SIGNAL,
        _opt(CONF_GRID_THROTTLE_KW, v): GRID_KW,
        _opt(CONF_REPORT_NOTIFY, v): str,
        _opt(CONF_CHEAP_NOTIFY, v): str,
        _opt(CONF_CHEAP_WHEN, v): vol.In(("best", "all")),
        _opt(CONF_CHEAP_FROM, v): vol.All(vol.Coerce(int), vol.Range(min=5, max=12)),
        _opt(CONF_CHEAP_TO, v): vol.All(vol.Coerce(int), vol.Range(min=18, max=23)),
        _opt(CONF_WORKDAY, v): WORKDAY,
        vol.Required(CONF_STALE_MINUTES, default=v.get(CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES)): MINUTES,
    })


def sources_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        _opt(CONF_PV_POWER, v): POWER_MULTI,
        _opt(CONF_BATTERY_POWER, v): POWER,
        vol.Required(CONF_BATTERY_INVERT, default=v.get(CONF_BATTERY_INVERT, False)): SWITCH,
        _opt(CONF_BATTERY_CHARGE_ENERGY, v): ENERGY,
        _opt(CONF_BATTERY_DISCHARGE_ENERGY, v): ENERGY,
        _opt(CONF_BATTERY_SOC, v): SENSOR,
        _opt(CONF_BATTERY_CAPACITY, v): BAT_KWH,
        vol.Required(CONF_BATTERY_RESERVE, default=v.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE)): PERCENT,
        _opt(CONF_BATTERY_MAX_DISCHARGE, v): WATT,
        _opt(CONF_BATTERY_EFFICIENCY, v): EFFICIENCY,
        _opt(CONF_BATTERY_SOC_LIMIT, v): MAX_SOC,
        **{_opt(ent, v): SETTING_ENTITY for _, ent, _ in BATTERY_SETTINGS},
        _opt(CONF_BATTERY_FAULT, v): FAULT,
        _opt(CONF_BATTERY_TEMP, v): SENSOR,
        _opt(CONF_BATTERY_LOCK, v): LOCK,
        vol.Required(CONF_BATTERY_HOLD, default=v.get(CONF_BATTERY_HOLD, False)): SWITCH,
        _opt(CONF_BATTERY_GRID_CHARGE, v): ONOFF,
        _opt(CONF_BATTERY_CHARGE_POWER, v): WATT,
        _opt(CONF_BATTERY_CHARGE_MAX_SOC, v): MAX_SOC,
        _opt(CONF_BATTERY_SPREAD, v): CENT,
    })


def balcony_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        _opt(CONF_BALCONY_PV, v): POWER,
        _opt(CONF_BALCONY_POWER, v): POWER,
        _opt(CONF_BALCONY_CHARGE_ENERGY, v): ENERGY,
        _opt(CONF_BALCONY_DISCHARGE_ENERGY, v): ENERGY,
        vol.Required(CONF_BALCONY_INVERT, default=v.get(CONF_BALCONY_INVERT, False)): SWITCH,
        _opt(CONF_BALCONY_SOC, v): SENSOR,
        _opt(CONF_BALCONY_CAPACITY, v): BAT_KWH,
        vol.Required(CONF_BALCONY_RESERVE, default=v.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)): PERCENT,
        _opt(CONF_BALCONY_MAX_DISCHARGE, v): WATT,
        _opt(CONF_BALCONY_EFFICIENCY, v): EFFICIENCY,
        _opt(CONF_BALCONY_MAX_SOC, v): MAX_SOC,
        **{_opt(ent, v): SETTING_ENTITY for _, ent, _ in BALCONY_SETTINGS},
        _opt(CONF_BALCONY_FAULT, v): FAULT,
        _opt(CONF_BALCONY_TEMP, v): SENSOR,
        _opt(CONF_BALCONY_FORECAST, v): FORECASTS,
        _opt(CONF_BALCONY_OUTPUT, v): OUTPUT,
        _opt(CONF_BALCONY_MODE, v): MODE_ENTITY,
        _opt(CONF_BALCONY_SUN, v): SUN_ENTITY,
    })


def car_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        _opt(CONF_EV_POWER, v): POWER,
        _opt(CONF_EV_SOC, v): SENSOR,
        _opt(CONF_EV_SOC_MORE, v): SENSOR_MULTI,
        _opt(CONF_EV_SOC_WARN, v): SOC_WARN,
        _opt(CONF_EV_REFRESH, v): REFRESH,
        _opt(CONF_EV_CAPACITY, v): KWH,
        _opt(CONF_EV_CAPACITY_ENTITY, v): SETTING_ENTITY,
        vol.Required(CONF_EV_TARGET, default=v.get(CONF_EV_TARGET, DEFAULT_EV_TARGET)): PERCENT,
        _opt(CONF_EV_CAR_LIMIT, v): CAR_LIMIT,
        vol.Required(CONF_EV_CAR_LIMIT_WRITE, default=v.get(CONF_EV_CAR_LIMIT_WRITE, False)): SWITCH,
        _opt(CONF_EV_MODE_ENTITY, v): MODE_ENTITY,
        _opt(CONF_EV_CONNECTED, v): CONNECTED,
        _opt(CONF_EV_CAR_PLUGGED, v): CONNECTED,
        _opt(CONF_EV_CURRENT, v): CURRENT,
        _opt(CONF_EV_ENABLE, v): ENABLE,
        _opt(CONF_EV_DISABLE, v): DISABLE,
        _opt(CONF_EV_ENABLED_STATE, v): ENABLED_STATE,
        vol.Required(CONF_EV_PHASES, default=v.get(CONF_EV_PHASES, DEFAULT_EV_PHASES)): PHASES,
        _opt(CONF_EV_PHASE_SWITCH, v): PHASE_SWITCH,
        _opt(CONF_EV_MIN_CURRENT, v): AMPS,
        _opt(CONF_EV_MAX_CURRENT, v): AMPS,
        vol.Required(CONF_EV_START_DELAY, default=v.get(CONF_EV_START_DELAY, DEFAULT_EV_START_DELAY)): DELAY,
        vol.Required(CONF_EV_STOP_DELAY, default=v.get(CONF_EV_STOP_DELAY, DEFAULT_EV_STOP_DELAY)): DELAY,
        vol.Required(CONF_EV_ON_STOP, default=v.get(CONF_EV_ON_STOP, DEFAULT_EV_ON_STOP)): ON_STOP,
        _opt(CONF_EV_FAILSAFE, v): SCRIPT,
        _opt(CONF_EV_ENERGY, v): ENERGY,
        _opt(CONF_EV_FAULT, v): FAULT,
        _opt(CONF_EV_STATUS, v): SENSOR,
        vol.Required(CONF_EV_MAX_KW, default=v.get(CONF_EV_MAX_KW, DEFAULT_EV_MAX_KW)): KW,
        vol.Required(CONF_EV_MIN_PV_KW, default=v.get(CONF_EV_MIN_PV_KW, DEFAULT_EV_MIN_PV_KW)): KW,
        vol.Required(CONF_EV_CONSUMPTION, default=v.get(CONF_EV_CONSUMPTION, DEFAULT_EV_CONSUMPTION)): CONSUMPTION,
        _opt(CONF_EV_CONSUMPTION_ENTITY, v): SENSOR,
        _opt(CONF_EV_WEATHER, v): WEATHER,
        _opt(CONF_OUTDOOR_TEMP, v): SENSOR,
        _opt(CONF_EV_ODOMETER, v): SENSOR,
        _opt(CONF_EV_HEALTH, v): SENSOR,
        vol.Optional(CONF_EV_COLD_SENSOR, default=v.get(CONF_EV_COLD_SENSOR, False)): SWITCH,
        _opt(CONF_EV_CALENDAR, v): CALENDAR,
        _opt(CONF_EV_NOTIFY, v): NOTIFY,
        _opt(CONF_EV_CO2, v): SENSOR,
    })


def loads_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        _opt(CONF_CONSUMERS, v): POWER_MULTI,
        _opt(CONF_SWITCHED, v): ONOFF_MULTI,
        _opt(CONF_APPLIANCES, v): POWER_MULTI,
        # Heat pump with SG-Ready: contact 1 blocks, contact 2 raises.
        _opt(CONF_HP_BLOCK, v): ONOFF,
        _opt(CONF_HP_BOOST, v): ONOFF,
        _opt(CONF_HP_POWER, v): WATT,
        _opt(CONF_HP_SUN, v): SWITCH,
        _opt(CONF_HP_CHEAP_H, v): HP_HOURS,
        _opt(CONF_HP_DEAR_H, v): HP_BLOCK_HOURS,
        _opt(CONF_HP_THROTTLE, v): SWITCH,
        # State 4 (both contacts): for a large surplus, for the very cheapest hours.
        _opt(CONF_HP_FORCE_W, v): HP_FORCE_W,
        _opt(CONF_HP_FORCE_H, v): HP_BLOCK_HOURS,
    })


def tariff_schema(v: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        _opt(CONF_PRICE_ENTITY, v): PRICE_ENTITY,
        vol.Required(CONF_PRICE, default=v.get(CONF_PRICE, DEFAULT_PRICE_CT)): CENT,
        vol.Required(CONF_FEED_IN, default=v.get(CONF_FEED_IN, DEFAULT_FEED_IN_CT)): CENT,
        _opt(CONF_FEED_IN_ENTITY, v): PRICE_ENTITY,
        _opt(CONF_DYN_PRICE_ENTITY, v): PRICE_ENTITY,
        vol.Required(CONF_DYN_SURCHARGE, default=v.get(CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT)): CENT,
        _opt(CONF_DYN_VAT, v): PERCENT,
        _opt(CONF_DYN_BASE_FEE, v): EURO_MONTH,
        _opt(CONF_BASE_FEE, v): EURO_MONTH,
        _opt(CONF_OFFER_PRICE, v): CENT,
        _opt(CONF_OFFER_BASE_FEE, v): EURO_MONTH,
        _opt(CONF_SPOT_ONLINE, v): SWITCH,
    })


def validate(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, str]:
    """Return field errors: unknown entities or power sensors without a usable unit."""
    errors: dict[str, str] = {}

    def check(key: str, entity_id: str) -> None:
        state = hass.states.get(entity_id)
        if state is None:
            errors[key] = "entity_not_found"
        elif state.attributes.get("restored"):
            return  # placeholder while the source integration is still starting
        elif state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in UNIT_FACTORS:
            errors[key] = "invalid_unit"

    for key in POWER_KEYS:
        if data.get(key):
            check(key, data[key])
    for key in POWER_LIST_KEYS:
        for entity_id in data.get(key) or []:
            check(key, entity_id)
    currents = data.get(CONF_GRID_CURRENT) or []
    for entity_id in currents:
        state = hass.states.get(entity_id)
        if state is None:
            errors[CONF_GRID_CURRENT] = "entity_not_found"
        elif not state.attributes.get("restored") and state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in ("A", "mA"):
            errors[CONF_GRID_CURRENT] = "invalid_current_unit"
    if len(set(currents)) != len(currents) or len(currents) > 3:
        errors[CONF_GRID_CURRENT] = "invalid"
    if currents and not data.get(CONF_GRID_FUSE):
        errors.setdefault(CONF_GRID_FUSE, "needs_fuse")
    if data.get(CONF_GRID_FUSE) and not currents:
        errors.setdefault(CONF_GRID_CURRENT, "needs_currents")
    for key in METER_KEYS:
        if not data.get(key):
            continue
        state = hass.states.get(data[key])
        if state is None:
            errors[key] = "entity_not_found"
        elif not state.attributes.get("restored") and (
                str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).lower() not in ("wh", "kwh", "mwh")
                or not str(state.attributes.get("state_class", "")).startswith("total")):
            errors[key] = "invalid_energy_meter"
    # A storage's counters work as a pair only, and only for a storage that has its power sensor:
    # without it they are hidden, kept and not used, so they are not checked either.
    unused: set[str] = set()
    for power, pair in ((data.get(CONF_BATTERY_POWER), (CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY)),
                        (bank_power(data), (CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY))):
        if not power:
            unused.update(pair)
        elif bool(data.get(pair[0])) != bool(data.get(pair[1])):
            errors.setdefault(pair[1] if data.get(pair[0]) else pair[0], "needs_pair")
    # One counter cannot serve two roles: it would be counted twice. Over every counter role: the
    # grid's and the storages', the PV systems' yield, the wallbox's and the devices'. The first keeps it.
    taken_meters: set[str] = set()
    meter_roles = [*((key, data.get(key)) for key in METER_KEYS if key not in unused),
                   *((f"pvx~energy~{pv_id}", (extra or {}).get("energy")) for pv_id, extra in (data.get(CONF_PV_EXTRAS) or {}).items()),
                   (CONF_EV_ENERGY, data.get(CONF_EV_ENERGY)),
                   *((f"cm~{device}", meter_id) for device, meter_id in (data.get(CONF_CONSUMER_METERS) or {}).items())]
    for key, meter_id in meter_roles:
        if not meter_id:
            continue
        if meter_id in taken_meters:
            errors[key] = "duplicate"
        taken_meters.add(meter_id)
    for key in (CONF_PRICE_ENTITY, CONF_FEED_IN_ENTITY, CONF_DYN_PRICE_ENTITY):
        if not data.get(key):
            continue
        state = hass.states.get(data[key])
        unit = str((state.attributes if state else {}).get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower()
        if state is None:
            errors[key] = "entity_not_found"
        elif unit not in PRICE_UNITS:
            errors[key] = "invalid_price_unit"
    for key in (CONF_EV_CAR_LIMIT, CONF_EV_MODE_ENTITY, CONF_EV_CONNECTED, CONF_EV_CAR_PLUGGED, CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_DISABLE, CONF_EV_ENABLED_STATE,
                CONF_EV_FAULT, CONF_EV_STATUS, CONF_EV_REFRESH, CONF_EV_CONSUMPTION_ENTITY, CONF_EV_PHASE_SWITCH, CONF_EV_ENERGY,
                CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_CO2, CONF_EV_WEATHER, CONF_EV_ODOMETER, CONF_EV_HEALTH,
                CONF_BATTERY_SOC, CONF_BATTERY_FAULT, CONF_BALCONY_SOC, CONF_BALCONY_FAULT, CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE, CONF_BALCONY_SUN,
                CONF_EV_SOC, CONF_EV_FAILSAFE, CONF_GRID_THROTTLE, CONF_WORKDAY):
        if data.get(key) and hass.states.get(data[key]) is None:
            errors[key] = "entity_not_found"
    for key in (CONF_BATTERY_TEMP, CONF_BALCONY_TEMP, CONF_OUTDOOR_TEMP):
        if not data.get(key):
            continue
        state = hass.states.get(data[key])
        if state is None:
            errors[key] = "entity_not_found"
        elif not state.attributes.get("restored") and state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in ("°C", "°F"):
            errors[key] = "invalid_temperature_unit"
    # The modules make the balcony plant; a storage alone is a home battery.
    if data.get(CONF_BALCONY_POWER) and not data.get(CONF_BALCONY_PV):
        errors[CONF_BALCONY_PV] = "required"
    elif data.get(CONF_BALCONY_PV) and data[CONF_BALCONY_PV] in (data.get(CONF_PV_POWER) or []):
        errors[CONF_BALCONY_PV] = "in_pv_list"
    told: set[str] = set()
    for eid in bank_forecasts(data):
        entry = er.async_get(hass).async_get(eid)
        if hass.states.get(eid) is None:
            errors[CONF_BALCONY_FORECAST] = "entity_not_found"
        elif entry is None or not entry.config_entry_id or (
                noxcast.is_noxcast(hass, entry.entity_id) and not noxcast.is_forecast(hass, entry.entity_id)):
            errors[CONF_BALCONY_FORECAST] = "no_forecast_entry"
        else:
            # Two sensors of one entry (with Noxcast: of one system) are the same forecast.
            same = noxcast.system_of(hass, eid) or entry.config_entry_id
            if same in told:
                errors.setdefault(CONF_BALCONY_FORECAST, "duplicate")
            told.add(same)
    if data.get(CONF_BALCONY_OUTPUT):
        st = hass.states.get(data[CONF_BALCONY_OUTPUT])
        if st is not None and not st.attributes.get("restored") and st.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in UNIT_FACTORS:
            errors[CONF_BALCONY_OUTPUT] = "invalid_unit"
    for _, key, kind in (*BATTERY_SETTINGS, *BALCONY_SETTINGS):
        if not data.get(key):
            continue
        state = hass.states.get(data[key])
        unit = str((state.attributes if state else {}).get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower()
        if state is None:
            errors[key] = "entity_not_found"
        elif not state.attributes.get("restored") and unit not in SETTING_UNITS[kind]:
            errors[key] = {"kwh": "invalid_energy_unit", "w": "invalid_unit", "pct": "invalid_percent_unit"}[kind]
    for _, key, kind in ((CONF_EV_CAPACITY, CONF_EV_CAPACITY_ENTITY, "kwh"),):
        if not data.get(key):
            continue
        state = hass.states.get(data[key])
        unit = str((state.attributes if state else {}).get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower()
        if state is None:
            errors[key] = "entity_not_found"
        elif not state.attributes.get("restored") and unit not in SETTING_UNITS[kind]:
            errors[key] = "invalid_energy_unit"
    meter = hass.states.get(data[CONF_EV_ENERGY]) if data.get(CONF_EV_ENERGY) else None
    if meter is not None and str(meter.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower() not in ("wh", "kwh", "mwh"):
        errors[CONF_EV_ENERGY] = "invalid_energy_unit"
    if any(hass.states.get(e) is None for e in data.get(CONF_EV_SOC_MORE) or []):
        errors[CONF_EV_SOC_MORE] = "entity_not_found"
    # Writing the car's limit needs a limit that can be set.
    if data.get(CONF_EV_CAR_LIMIT_WRITE) and str(data.get(CONF_EV_CAR_LIMIT, "")).split(".", 1)[0] not in ("number", "input_number"):
        errors.setdefault(CONF_EV_CAR_LIMIT_WRITE, "not_writable")
    # Own wallbox control needs the current and a way to start and stop: a switch, or two buttons.
    if data.get(CONF_EV_CURRENT) and not data.get(CONF_EV_ENABLE):
        errors.setdefault(CONF_EV_ENABLE, "needs_enable")
    if data.get(CONF_EV_ENABLE) and not data.get(CONF_EV_CURRENT):
        errors.setdefault(CONF_EV_CURRENT, "needs_current")
    if str(data.get(CONF_EV_ENABLE, "")).split(".", 1)[0] in BUTTONS and not data.get(CONF_EV_DISABLE):
        errors.setdefault(CONF_EV_DISABLE, "needs_disable")
    if data.get(CONF_EV_MIN_CURRENT) and data.get(CONF_EV_MAX_CURRENT) and data[CONF_EV_MIN_CURRENT] > data[CONF_EV_MAX_CURRENT]:
        errors[CONF_EV_MAX_CURRENT] = "below_min"
    if not data.get(CONF_EV_CURRENT) and data.get(CONF_EV_MIN_PV_KW) and data.get(CONF_EV_MAX_KW) and data[CONF_EV_MIN_PV_KW] > data[CONF_EV_MAX_KW]:
        errors[CONF_EV_MIN_PV_KW] = "above_max"
    reserve, limit = data.get(CONF_BATTERY_RESERVE), data.get(CONF_BATTERY_SOC_LIMIT)
    fixed = not data.get(CONF_BATTERY_RESERVE_ENTITY) and not data.get(CONF_BATTERY_SOC_LIMIT_ENTITY)
    if fixed and isinstance(reserve, (int, float)) and isinstance(limit, (int, float)) and reserve >= limit:
        errors[CONF_BATTERY_SOC_LIMIT] = "below_reserve"
    wallbox = hass.states.get(data[CONF_EV_CURRENT]) if data.get(CONF_EV_CURRENT) else None
    if wallbox is not None:
        least, most = wallbox.attributes.get("min"), wallbox.attributes.get("max")
        if data.get(CONF_EV_MAX_CURRENT) and least is not None and data[CONF_EV_MAX_CURRENT] < least:
            errors[CONF_EV_MAX_CURRENT] = "below_wallbox_min"
        if data.get(CONF_EV_MIN_CURRENT) and most is not None and data[CONF_EV_MIN_CURRENT] > most:
            errors[CONF_EV_MIN_CURRENT] = "above_wallbox_max"
    if data.get(CONF_HOUSE_POWER) and data.get(CONF_HOUSE_POWER) == data.get(CONF_GRID_POWER):
        errors[CONF_HOUSE_POWER] = "same_as_grid"
    # One sensor in two roles counts its power twice and breaks the balance. The first role keeps
    # it; every later one is marked. The house meter is a cross-check, not part of the balance.
    # Extras of the PV systems and of the balcony plant. Errors name system and field, so the panel can show them in place.
    roles = {e for k in (CONF_GRID_POWER, CONF_PV_POWER, CONF_BATTERY_POWER, CONF_BALCONY_PV, CONF_BALCONY_POWER, CONF_EV_POWER, CONF_CONSUMERS)
             for e in (data.get(k) if isinstance(data.get(k), list) else [data.get(k)]) if e} | set(all_pv(data)) | set(store_powers(data))
    strings: set[str] = set()
    for pv_id, extra in (data.get(CONF_PV_EXTRAS) or {}).items():
        if pv_id not in all_pv(data):
            errors[CONF_PV_EXTRAS] = "invalid"
            continue
        if meter_id := extra.get("energy"):
            meter = hass.states.get(meter_id)
            if meter is None:
                errors[f"pvx~energy~{pv_id}"] = "entity_not_found"
            elif not meter.attributes.get("restored") and str(meter.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).lower() not in ("wh", "kwh", "mwh"):
                errors[f"pvx~energy~{pv_id}"] = "invalid_energy_unit"
            elif not meter.attributes.get("restored") and not str(meter.attributes.get("state_class", "")).startswith("total"):
                # The hours and sums come from its statistics, which only a counter with a state class has.
                errors[f"pvx~energy~{pv_id}"] = "invalid_energy_meter"
        for field in ("status", "fault"):
            if extra.get(field) and hass.states.get(extra[field]) is None:
                errors[f"pvx~{field}~{pv_id}"] = "entity_not_found"
        for entity_id in extra.get("strings") or []:
            found: dict[str, str] = {}
            state = hass.states.get(entity_id)
            if state is None:
                found = {"code": "entity_not_found"}
            elif not state.attributes.get("restored") and state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in UNIT_FACTORS:
                found = {"code": "invalid_unit"}
            elif entity_id in roles or entity_id in strings:
                found = {"code": "duplicate"}
            strings.add(entity_id)
            if found:
                errors[f"pvx~strings~{pv_id}"] = found["code"]
    switched = data.get(CONF_SWITCHED) or []
    for key in (CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE, CONF_HP_BLOCK, CONF_HP_BOOST):
        if data.get(key) and hass.states.get(data[key]) is None:
            errors[key] = "entity_not_found"
    # Each switch has one role: two would fight over it.
    switch_roles: set[str] = set()
    for key in (CONF_EV_ENABLE, CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE, CONF_HP_BLOCK, CONF_HP_BOOST):
        if (eid := data.get(key)) and key in (CONF_HP_BLOCK, CONF_HP_BOOST) and (eid in switch_roles or eid in switched):
            errors.setdefault(key, "duplicate")
        if eid:
            switch_roles.add(eid)
    if data.get(CONF_BATTERY_GRID_CHARGE) and data.get(CONF_BATTERY_GRID_CHARGE) == data.get(CONF_BATTERY_LOCK):
        errors[CONF_BATTERY_GRID_CHARGE] = "duplicate"
    for entity_id in switched:
        if hass.states.get(entity_id) is None:
            errors[CONF_SWITCHED] = "entity_not_found"
        elif entity_id in (data.get(CONF_BATTERY_LOCK), data.get(CONF_BATTERY_GRID_CHARGE), data.get(CONF_EV_ENABLE),
                           data.get(CONF_HP_BLOCK), data.get(CONF_HP_BOOST)):
            errors[CONF_SWITCHED] = "duplicate"
    for entity_id, extra in (data.get(CONF_SWITCH_DEVICES) or {}).items():
        if entity_id not in switched:
            errors[CONF_SWITCH_DEVICES] = "invalid"
        elif sensor := extra.get("sensor"):
            state = hass.states.get(sensor)
            if state is None:
                errors[f"sw~sensor~{entity_id}"] = "entity_not_found"
            elif not state.attributes.get("restored") and state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in UNIT_FACTORS:
                errors[f"sw~sensor~{entity_id}"] = "invalid_unit"
    if data.get(CONF_HP_DEVICE) and data[CONF_HP_DEVICE] not in (data.get(CONF_CONSUMERS) or []):
        errors[CONF_HP_DEVICE] = "invalid"
    # A message's target: a notify entity, or a notify action such as the phone app's (no entity).
    for key in (CONF_REPORT_NOTIFY, CONF_CHEAP_NOTIFY):
        if not (target := data.get(key)):
            continue
        if not re.match(r"^notify\.", target):
            errors[key] = "invalid"
        elif hass.states.get(target) is None and not hass.services.has_service("notify", target.split(".", 1)[1]):
            errors[key] = "entity_not_found"
    if away := data.get(CONF_AWAY_ENTITY):
        if kind_of(away) is None:
            errors[CONF_AWAY_ENTITY] = "invalid"
        elif hass.states.get(away) is None:
            errors[CONF_AWAY_ENTITY] = "entity_not_found"
    targets = data.get(CONF_PUSH_NOTIFY) or []
    if len(set(targets)) != len(targets) or not all(re.match(r"^notify\.[a-z0-9_]+\Z", x) for x in targets):
        errors[CONF_PUSH_NOTIFY] = "invalid"
    elif any(hass.states.get(x) is None and not hass.services.has_service("notify", x.split(".", 1)[1]) for x in targets):
        errors[CONF_PUSH_NOTIFY] = "entity_not_found"
    appliances = data.get(CONF_APPLIANCES) or []
    if len(set(appliances)) != len(appliances):
        errors[CONF_APPLIANCES] = "duplicate"
    for entity_id, extra in (data.get(CONF_APPLIANCE_SETUP) or {}).items():
        if entity_id not in appliances:
            errors[CONF_APPLIANCE_SETUP] = "invalid"
            continue
        for field, pattern in (("start", r"^(button|input_button|switch|input_boolean|script)\."), ("ready", r"^binary_sensor\."), ("notify", r"^notify\.")):
            if not (other := extra.get(field)):
                continue
            if not re.match(pattern, other):
                errors[f"ap~{field}~{entity_id}"] = "invalid"
            elif hass.states.get(other) is None and not (field == "notify" and hass.services.has_service("notify", other.split(".", 1)[1])):
                errors[f"ap~{field}~{entity_id}"] = "entity_not_found"  # a notify action (the phone app's) is no entity
        start = extra.get("start")
        roles = (*(h.get(k) for h in homes(data) for k in (CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE)), data.get(CONF_EV_ENABLE), data.get(CONF_EV_DISABLE),
                 data.get(CONF_EV_REFRESH), data.get(CONF_EV_PHASE_SWITCH), data.get(CONF_EV_FAILSAFE),
                 data.get(CONF_HP_BLOCK), data.get(CONF_HP_BOOST),
                 *(box.get(k) for box in data.get(CONF_WALLBOXES) or [] for k in (CONF_EV_ENABLE, CONF_EV_DISABLE)))
        if start and (start in switched or start in roles
                      or any(start == x.get("start") for e, x in (data.get(CONF_APPLIANCE_SETUP) or {}).items() if e != entity_id)):
            errors[f"ap~start~{entity_id}"] = "duplicate"
    used: set[str] = set()
    for device, meter_id in (data.get(CONF_CONSUMER_METERS) or {}).items():
        if device not in (data.get(CONF_CONSUMERS) or []):
            errors[CONF_CONSUMER_METERS] = "invalid"
            continue
        meter = hass.states.get(meter_id)
        if meter is None:
            errors[f"cm~{device}"] = "entity_not_found"
        elif not meter.attributes.get("restored") and (
                str(meter.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).lower() not in ("wh", "kwh", "mwh")
                or not str(meter.attributes.get("state_class", "")).startswith("total")):
            errors[f"cm~{device}"] = "invalid_energy_meter"
        elif meter_id in used:
            errors[f"cm~{device}"] = "duplicate"
        used.add(meter_id)
    # Symbols only for sensors still in the list.
    listed = set(all_pv(data)) | set(data.get(CONF_CONSUMERS) or [])
    if any(e not in listed | set(data.get(CONF_SWITCHED) or []) | set(appliances) for e in data.get(CONF_ICONS) or {}):
        errors[CONF_ICONS] = "invalid"
    named = listed | strings | set(data.get(CONF_SWITCHED) or []) | set(appliances) | {data.get(CONF_EV_POWER), *(h.get(CONF_BATTERY_POWER) for h in homes(data))}
    if any(e not in named for e in data.get(CONF_NAMES) or {}):
        errors[CONF_NAMES] = "invalid"
    if rates.problem(data):
        errors[CONF_TARIFFS] = "tariff_dates"
    if fee_error := gridfee.problem(data):
        errors[gridfee.CONF_GRID_FEE] = fee_error
    # Every group has its own id and name; only listed devices can be in one, and only in one that exists.
    groups = data.get(CONF_GROUPS) or []
    ids = {g["id"] for g in groups}
    if len(ids) != len(groups) or len({g["name"].casefold() for g in groups}) != len(groups):
        errors[CONF_GROUPS] = "duplicate"
    consumers = set(data.get(CONF_CONSUMERS) or [])
    if any(e not in consumers or g not in ids for e, g in (data.get(CONF_GROUP_OF) or {}).items()):
        errors[CONF_GROUP_OF] = "invalid"
    seen: set[str] = set()
    for key in (CONF_GRID_POWER, CONF_PV_POWER, CONF_BATTERY_POWER, CONF_BALCONY_PV, CONF_BALCONY_POWER, CONF_EV_POWER, CONF_CONSUMERS):
        value = data.get(key)
        for entity_id in value if isinstance(value, list) else [value] if value else []:
            if entity_id in seen:
                errors.setdefault(key, "duplicate")
            seen.add(entity_id)
    errors.update(_validate_stores(hass, data, seen))
    if data.get(CONF_WALLBOXES):
        errors.update(_validate_boxes(hass, data, seen))
    return errors


# Fields of a storage that name something only it may use: twice it would be counted or driven twice,
# or one forecast would stand for two plants.
STORE_OWN = (
    CONF_BATTERY_POWER, CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE,
    CONF_BALCONY_PV, CONF_BALCONY_POWER, CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY, CONF_BALCONY_FORECAST,
    CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE,
)


def _held(store: dict[str, Any], key: str) -> list[str]:
    """What a storage holds in one of these fields."""
    return bank_forecasts(store) if key == CONF_BALCONY_FORECAST else [store[key]] if store.get(key) else []


def _validate_stores(hass: HomeAssistant, data: dict[str, Any], roles: set[str]) -> dict[str, str]:
    """The further home batteries and balcony plants: each checked like the first one; errors as
    ``bat~<id>~<field>`` and ``bk~<id>~<field>``. ``roles`` takes in their power sensors."""
    errors: dict[str, str] = {}
    taken = {eid for k in STORE_OWN for eid in _held(data, k)} | {data.get(k) for k in (*METER_KEYS, CONF_HP_BLOCK, CONF_HP_BOOST, CONF_EV_ENABLE, CONF_EV_ENERGY)} | roles
    taken |= set(data.get(CONF_SWITCHED) or []) | set((data.get(CONF_CONSUMER_METERS) or {}).values())
    taken |= {(e or {}).get("energy") for e in (data.get(CONF_PV_EXTRAS) or {}).values()}
    for conf_key, prefix, keys, needs in ((CONF_BATTERIES, "bat", BATTERY_KEYS, CONF_BATTERY_POWER), (CONF_BALCONIES, "bk", BALCONY_KEYS, CONF_BALCONY_PV)):
        stores = data.get(conf_key) or []
        if len({x["id"] for x in stores}) != len(stores):
            errors[conf_key] = "duplicate"
        for x in stores:
            own = {k: v for k, v in x.items() if k in keys}
            for key, code in validate(hass, own).items():
                if key in keys:
                    errors[f"{prefix}~{x['id']}~{key}"] = code
            if not own.get(needs):
                errors[f"{prefix}~{x['id']}~{needs}"] = "required"
            for key in STORE_OWN:
                for eid in _held(own, key):
                    if eid in taken:
                        errors.setdefault(f"{prefix}~{x['id']}~{key}", "duplicate")
                    taken.add(eid)
            roles |= {own[k] for k in (CONF_BATTERY_POWER, CONF_BALCONY_PV, CONF_BALCONY_POWER) if own.get(k)}
    return errors


# A further wallbox's fields that name an entity only it may use: the same one twice would be
# counted or driven twice.
BOX_OWN = (CONF_EV_POWER, CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_DISABLE, CONF_EV_ENERGY, CONF_EV_CONNECTED)


def _validate_boxes(hass: HomeAssistant, data: dict[str, Any], roles: set[str]) -> dict[str, str]:
    """The further wallboxes: each checked like the first one; errors as ``wb~<id>~<field>``."""
    errors: dict[str, str] = {}
    boxes = data[CONF_WALLBOXES]
    if len({b["id"] for b in boxes}) != len(boxes):
        errors[CONF_WALLBOXES] = "duplicate"
    # The first wallbox's entities, the house's power sensors and the switches with another role.
    taken: dict[str, set[str]] = {k: {data[k]} if data.get(k) else set() for k in BOX_OWN}
    taken[CONF_EV_POWER] |= roles
    others = {data.get(k) for k in (CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE, CONF_HP_BLOCK, CONF_HP_BOOST)}
    others |= set(data.get(CONF_SWITCHED) or []) | {h.get(k) for h in homes(data) for k in (CONF_BATTERY_LOCK, CONF_BATTERY_GRID_CHARGE)}
    meters = {x.get(k) for x in (data, *homes(data)[1:], *plants(data)[1:]) for k in METER_KEYS} | {(e or {}).get("energy") for e in (data.get(CONF_PV_EXTRAS) or {}).values()}
    for box in boxes:
        own = {k: v for k, v in box.items() if k in EV_KEYS}
        for key, code in validate(hass, own).items():
            if key in EV_KEYS:
                errors[f"wb~{box['id']}~{key}"] = code
        if not own.get(CONF_EV_POWER):
            errors[f"wb~{box['id']}~{CONF_EV_POWER}"] = "required"
        for key in BOX_OWN:
            if (eid := own.get(key)) and (eid in taken[key] or (key == CONF_EV_ENABLE and eid in others)
                                          or (key == CONF_EV_ENERGY and eid in meters)):
                errors.setdefault(f"wb~{box['id']}~{key}", "duplicate")
            if eid:
                taken[key].add(eid)
    return errors


SCHEMAS = (grid_schema, sources_schema, balcony_schema, car_schema, loads_schema, tariff_schema)


def _day(value: Any) -> str:
    """A date as YYYY-MM-DD, kept as text."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except (TypeError, ValueError) as err:
        raise vol.Invalid("not a date") from err


def full_schema() -> vol.Schema:
    """Every setting in one schema: the panel sends the complete mapping at once."""
    fields: dict[Any, Any] = {}
    for schema_fn in SCHEMAS:
        fields.update(schema_fn({}).schema)
    # Own symbols for PV systems and devices: set in the panel only, so not part of a flow step.
    fields[vol.Optional(CONF_ICONS)] = vol.Schema({str: vol.All(str, vol.Match(r"^[a-z]{2,16}$"))})
    # Own display names for the same sensors, trimmed; an empty name means the entity's own.
    fields[vol.Optional(CONF_NAMES)] = vol.Schema({str: vol.All(str, str.strip, vol.Length(min=1, max=40))})
    fields[vol.Optional(CONF_FORECAST_SOURCES)] = vol.All([str], vol.Length(max=20))
    fields[vol.Optional(CONF_FORECAST_OF)] = vol.Schema({str: [str]})
    fields[vol.Optional(CONF_BALCONY_FORECAST_IN)] = vol.In(("own", "total"))
    fields[vol.Optional(CONF_HP_DEVICE)] = str
    fields[vol.Optional(CONF_CONSUMER_METERS)] = vol.Schema({str: str})
    fields[vol.Optional(CONF_GROUPS)] = vol.All([vol.Schema({
        vol.Required("id"): vol.All(str, vol.Match(r"^g[a-z0-9]{1,16}$")),
        vol.Required("name"): vol.All(str, str.strip, vol.Length(min=1, max=40)),
        vol.Optional("icon"): vol.All(str, vol.Match(r"^[a-z]{2,16}$")),
        vol.Optional("color"): vol.All(str, vol.Match(r"^#[0-9a-fA-F]{6}\Z")),
    })], vol.Length(max=MAX_GROUPS))
    cent = vol.All(vol.Coerce(float), vol.Range(min=0, max=200))
    fields[vol.Optional(CONF_TARIFF_FROM)] = _day
    fields[vol.Optional(CONF_TARIFFS)] = vol.All([vol.Schema({
        vol.Optional("from"): _day,
        vol.Optional("price"): cent,
        vol.Optional("feed_in"): cent,
        vol.Optional("base_fee"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    })], vol.Length(max=MAX_TARIFFS))
    # Grid fees by the time of day (§14a module 3), see gridfee.py.
    clock = vol.All(str, vol.Match(r"^([01]\d|2[0-4]):[0-5]\d$"))
    fee = vol.All(vol.Coerce(float), vol.Range(min=0, max=100))
    fields[vol.Optional(gridfee.CONF_GRID_FEE)] = vol.Schema({
        vol.Optional("from"): _day,
        vol.Optional("st"): fee, vol.Optional("ht"): fee, vol.Optional("nt"): fee,
        vol.Optional("vat"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("quarters"): vol.All([vol.In([1, 2, 3, 4])], vol.Length(min=1, max=4)),
        vol.Optional("windows"): vol.All([vol.Schema({
            vol.Required("level"): vol.In(gridfee.LEVELS), vol.Required("from"): clock, vol.Required("to"): clock,
        })], vol.Length(max=8)),
    })
    fields[vol.Optional(CONF_GROUP_OF)] = vol.Schema({str: str})
    # Nobody at home, see away.py.
    fields[vol.Optional(CONF_AWAY_ENTITY)] = str
    fields[vol.Optional(CONF_AWAY_WORD)] = vol.All(str, vol.Length(max=60))
    fields[vol.Optional(CONF_AWAY_AFTER)] = vol.All(vol.Coerce(int), vol.In(AFTER_HOURS))
    # The most important notices on the phone, see push.py.
    fields[vol.Optional(CONF_PUSH_NOTIFY)] = vol.All([str], vol.Length(max=MAX_PUSH_TARGETS))
    fields[vol.Optional(CONF_PUSH_FROM)] = vol.All(vol.Coerce(int), vol.Range(min=5, max=12))
    fields[vol.Optional(CONF_PUSH_TO)] = vol.All(vol.Coerce(int), vol.Range(min=18, max=23))
    fields[vol.Optional(CONF_PUSH_NIGHT)] = bool
    for key in (CONF_PUSH_ON, CONF_PUSH_OFF):
        fields[vol.Optional(key)] = [vol.In(TOPICS)]
    # Saved also without Zeitarchiv: then the balance stays with Home Assistant and says why.
    fields[vol.Optional(CONF_BALANCE_SOURCE)] = vol.In(BALANCE_SOURCES)
    fields[vol.Optional(CONF_ZA_ENTRY)] = vol.All(str, vol.Length(min=1, max=64))
    fields[vol.Optional(CONF_SWITCH_DEVICES)] = vol.Schema({str: vol.Schema({
        vol.Optional("power"): vol.All(vol.Coerce(float), vol.Range(min=10, max=100000)),
        vol.Optional("before_car"): bool,
        vol.Optional("min_on"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1440)),
        vol.Optional("min_off"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1440)),
        vol.Optional("sensor"): str,
    })})
    fields[vol.Optional(CONF_APPLIANCE_SETUP)] = vol.Schema({str: vol.Schema({
        vol.Optional("start"): str,
        vol.Optional("ready"): str,
        vol.Optional("finish"): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
        vol.Optional("minutes"): vol.All(vol.Coerce(float), vol.Range(min=5, max=1440)),
        vol.Optional("kwh"): vol.All(vol.Coerce(float), vol.Range(min=0.05, max=20)),
        vol.Optional("prefer"): vol.In(APPLIANCE_PREFER),
        vol.Optional("off_after"): bool,
        vol.Optional("notify"): str,
    })})
    # Further wallboxes: a car's fields each, without the weather and the CO₂ (the house's).
    box = {k: v for k, v in car_schema({}).schema.items() if str(k) in EV_KEYS}
    fields[vol.Optional(CONF_WALLBOXES)] = vol.All([vol.Schema({
        vol.Required("id"): vol.All(str, vol.Match(r"^wb[0-9]{1,3}$")),
        vol.Optional("name"): vol.All(str, str.strip, vol.Length(min=1, max=40)),
        **box,
    })], vol.Length(max=MAX_WALLBOXES))
    # Further home batteries and balcony plants: the fields of the first one each.
    forecast_in = {vol.Optional(CONF_BALCONY_FORECAST_IN): vol.In(("own", "total"))}
    for conf_key, prefix, own, keys, most in (
        (CONF_BATTERIES, "bat", sources_schema({}).schema, BATTERY_KEYS, MAX_BATTERIES),
        (CONF_BALCONIES, "bk", {**balcony_schema({}).schema, **forecast_in}, BALCONY_KEYS, MAX_BALCONIES),
    ):
        fields[vol.Optional(conf_key)] = vol.All([vol.Schema({
            vol.Required("id"): vol.All(str, vol.Match(rf"^{prefix}[0-9]{{1,3}}\Z")),
            **{k: v for k, v in own.items() if str(k) in keys},
        })], vol.Length(max=most))
    fields[vol.Optional(CONF_PV_EXTRAS)] = vol.Schema({str: vol.Schema({
        vol.Optional("energy"): str,
        vol.Optional("status"): str,
        vol.Optional("fault"): str,
        vol.Optional("peak_kw"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=1000)),
        vol.Optional("strings"): vol.All([str], vol.Length(max=8)),
    })})
    return vol.Schema(fields)


def clean(data: dict[str, Any]) -> dict[str, Any]:
    """Drop empty values, so a cleared field counts as not set; also in each further wallbox and storage."""
    out = {k: v for k, v in data.items() if v not in (None, "", [], {})}
    for key in (CONF_WALLBOXES, CONF_BATTERIES, CONF_BALCONIES):
        if isinstance(out.get(key), list):
            out[key] = [clean(b) if isinstance(b, dict) else b for b in out[key]]
    for key in (CONF_BATTERIES, CONF_BALCONIES):  # one that was added but left empty is none
        if isinstance(out.get(key), list):
            out[key] = [b for b in out[key] if not isinstance(b, dict) or set(b) - {"id"}]
            if not out[key]:
                del out[key]
    return out


class HomeEnergyCenterConfigFlow(ConfigFlow, domain=DOMAIN):
    """One confirmation step. The mapping itself is set up in the panel."""

    VERSION = 1
    MINOR_VERSION = 3

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
