"""Constants for Home Energy Center."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "home_energy_center"
NAME: Final = "Home Energy Center"

# Role mapping keys (config entry data / options)
CONF_GRID_POWER: Final = "grid_power"
CONF_GRID_INVERT: Final = "grid_invert"
CONF_HOUSE_POWER: Final = "house_power"
# The grid meter's counters (kWh, rising): past hours then come from them instead of the power sensor.
CONF_GRID_IMPORT_ENERGY: Final = "grid_import_energy"
CONF_GRID_EXPORT_ENERGY: Final = "grid_export_energy"
# The same for the storages and the balcony modules: counters in kWh, rising. Where one is set, the balance
# counts the energy from it; only without one it works the energy out of the power sensor.
CONF_BATTERY_CHARGE_ENERGY: Final = "battery_charge_energy"
CONF_BATTERY_DISCHARGE_ENERGY: Final = "battery_discharge_energy"
CONF_BALCONY_CHARGE_ENERGY: Final = "balcony_charge_energy"
CONF_BALCONY_DISCHARGE_ENERGY: Final = "balcony_discharge_energy"
METER_KEYS: Final = (
    CONF_GRID_IMPORT_ENERGY, CONF_GRID_EXPORT_ENERGY, CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY,
)
CONF_PV_POWER: Final = "pv_power"
CONF_FORECAST_SOURCES: Final = "forecast_sources"  # config entries of forecast integrations, added up
CONF_FORECAST_OF: Final = "forecast_of"  # {config entry: [pv_power sensors it covers]}; not listed: all of them. Only for the settings
# Optional extras per PV system, keyed by its power sensor: {energy, status, fault, peak_kw, strings}.
CONF_PV_EXTRAS: Final = "pv_extras"
CONF_BATTERY_POWER: Final = "battery_power"
CONF_BATTERY_INVERT: Final = "battery_invert"
CONF_BATTERY_SOC: Final = "battery_soc"
# Load limit of the house connection: total power drawn from the grid, and/or current per phase.
CONF_GRID_LIMIT: Final = "grid_limit_kw"
CONF_GRID_CURRENT: Final = "grid_current"  # one current sensor (A) per phase
CONF_GRID_FUSE: Final = "grid_fuse_a"
# §14a EnWG: the grid operator's signal (on: throttled) and what the controllable devices may then
# draw from the grid; the own sun comes on top.
CONF_GRID_THROTTLE: Final = "grid_throttle"
CONF_GRID_THROTTLE_KW: Final = "grid_throttle_kw"
# Where the weekly report goes: a notify entity or a notify action (the phone app's).
CONF_REPORT_NOTIFY: Final = "report_notify"
# The message "electricity is cheap now": where it goes, how often ("best" or "all") and from and to which hour.
CONF_CHEAP_NOTIFY: Final = "cheap_notify"
CONF_CHEAP_WHEN: Final = "cheap_when"
CONF_CHEAP_FROM: Final = "cheap_from"
CONF_CHEAP_TO: Final = "cheap_to"
DEFAULT_CHEAP_FROM: Final = 8
DEFAULT_CHEAP_TO: Final = 21
# The most important notices on the phone (push.py): to whom, between which hours, whether the car and faults
# may come at night too. Which topics are switched on or off against their default (push.TOPICS).
# Nobody at home (away.py): the entity that says so (a calendar, a switch, an alarm panel, persons), the word a
# calendar's events must have, and after how many hours without anybody persons count.
CONF_AWAY_ENTITY: Final = "away_entity"
CONF_AWAY_WORD: Final = "away_word"
CONF_AWAY_AFTER: Final = "away_after"
CONF_PUSH_NOTIFY: Final = "push_notify"
CONF_PUSH_FROM: Final = "push_from"
CONF_PUSH_TO: Final = "push_to"
CONF_PUSH_NIGHT: Final = "push_night"
CONF_PUSH_ON: Final = "push_on"
CONF_PUSH_OFF: Final = "push_off"
MAX_PUSH_TARGETS: Final = 10
DEFAULT_GRID_THROTTLE_KW: Final = 4.2
# Heat pump with SG-Ready: contact 1 blocks (state 1), contact 2 raises (state 3), both off is
# normal (state 2). The power a raise takes from the surplus, and when to raise and block.
CONF_HP_BLOCK: Final = "hp_block"
CONF_HP_BOOST: Final = "hp_boost"
CONF_HP_POWER: Final = "hp_power"
CONF_HP_SUN: Final = "hp_sun"
CONF_HP_CHEAP_H: Final = "hp_cheap_h"
CONF_HP_DEAR_H: Final = "hp_dear_h"
CONF_HP_THROTTLE: Final = "hp_throttle"
CONF_HP_FORCE_W: Final = "hp_force_w"  # SG-Ready state 4 when this much sun is left after the car and the devices (0: never)
CONF_HP_DEVICE: Final = "hp_device"  # the consumer that measures the heat pump: one device in the settings
CONF_HP_FORCE_H: Final = "hp_force_h"  # SG-Ready state 4 in this many of the day's cheapest hours (0: never)
DEFAULT_HP_POWER: Final = 1000
CONF_EV_POWER: Final = "ev_power"
CONF_EV_SOC: Final = "ev_soc"
CONF_EV_CAPACITY: Final = "ev_capacity"
CONF_EV_CAPACITY_ENTITY: Final = "ev_capacity_entity"  # the car's battery size from an entity; the number above is the fallback
CONF_EV_TARGET: Final = "ev_target"  # fixed target charge level in %
CONF_EV_CAR_LIMIT: Final = "ev_car_limit"  # the car's own charge limit (read only, %)
CONF_EV_MODE_ENTITY: Final = "ev_mode_entity"  # e.g. evcc charge mode (select)
CONF_EV_CONNECTED: Final = "ev_connected"  # binary_sensor (on: plugged in) or the wallbox status (A to F, words)
CONF_EV_CAR_PLUGGED: Final = "ev_car_plugged"  # the car's own plug sensor: plugged in anywhere, not only here
# Own wallbox control: the charging current and a way to start and stop charging.
CONF_EV_CURRENT: Final = "ev_current"  # number (A), e.g. Keba charging current
CONF_EV_ENABLE: Final = "ev_enable"  # switch / input_boolean, or a button that starts charging
CONF_EV_DISABLE: Final = "ev_disable"  # button that stops charging, with a start button
# Behind a helper or buttons: what the wallbox itself says about being allowed to charge (on/off, true/false).
CONF_EV_ENABLED_STATE: Final = "ev_enabled_state"
CONF_EV_PHASES: Final = "ev_phases"  # 1 or 3; with a phase switch, what applies while it says nothing
CONF_EV_PHASE_SWITCH: Final = "ev_phase_switch"  # switch (on: 3), select (an option with 1 or 3) or number: phases to charge on
CONF_EV_ENERGY: Final = "ev_energy"  # the wallbox's energy meter (kWh, rising): exact kWh for charging sessions
CONF_EV_CALENDAR: Final = "ev_calendar"  # calendar whose timed events are departures; a goal in the text ("80 %", "250 km")
CONF_EV_WEATHER: Final = "ev_weather"  # weather entity (hourly forecast) or a temperature sensor: consumption in the cold, snow on the roof
# A temperature sensor outside, measured at the house: the load forecast learns the cold from its long-term
# statistics; without one, from what the weather entity showed.
CONF_OUTDOOR_TEMP: Final = "outdoor_temp"
CONF_WORKDAY: Final = "workday"  # a Workday binary sensor: holidays count as free days in the load forecast
CONF_EV_COLD_SENSOR: Final = "ev_cold_sensor"  # the cold surcharge also on the car's own consumption sensor
CONF_EV_HEALTH: Final = "ev_health"  # the health of the car's battery in %, as the car tells it
CONF_EV_ODOMETER: Final = "ev_odometer"  # the car's odometer: consumption learned from its own drives
CONF_EV_CO2: Final = "ev_co2"  # sensor: CO2 of grid power (g/kWh) or its green share (%), the coming hours in an attribute
CONF_EV_NOTIFY: Final = "ev_notify"  # notify entity (e.g. a wallbox display): the plan in one line on changes
CONF_EV_FAULT: Final = "ev_fault"  # binary_sensor (on: fault) or sensor (a number other than 0: error code)
CONF_EV_STATUS: Final = "ev_status"  # sensor with the wallbox's own status text, shown with notices
CONF_EV_MAX_KW: Final = "ev_max_kw"
CONF_EV_MIN_PV_KW: Final = "ev_min_pv_kw"
# With own wallbox control: the current range (A) narrowed below what the current entity allows,
# and how long solar charging waits before it starts or stops (minutes).
CONF_EV_MIN_CURRENT: Final = "ev_min_current"
CONF_EV_MAX_CURRENT: Final = "ev_max_current"
CONF_EV_START_DELAY: Final = "ev_start_delay"
CONF_EV_STOP_DELAY: Final = "ev_stop_delay"
# What the wallbox is left with when the Energy Center stops driving it (Home Assistant stops, the entry is
# disabled or removed): "auto" (by the charge mode), "keep", "min" (smallest current) or "stop".
CONF_EV_ON_STOP: Final = "ev_on_stop"
# Script that sets the wallbox's own failsafe, called with the variables timeout (s, 0: off) and current (A).
CONF_EV_FAILSAFE: Final = "ev_failsafe"
CONF_EV_CONSUMPTION: Final = "ev_consumption"  # kWh per 100 km
CONF_EV_CONSUMPTION_ENTITY: Final = "ev_consumption_entity"  # sensor with the car's consumption; the number above is the fallback
CONF_EV_SOC_MORE: Final = "ev_soc_more"  # more sensors for the charge level: the newest reading wins
CONF_EV_SOC_WARN: Final = "ev_soc_warn"  # hours until an overdue charge level becomes a repair note; 0: never
CONF_EV_REFRESH: Final = "ev_refresh"  # button (or script) that asks the car for fresh data
CONF_EV_CAR_LIMIT_WRITE: Final = "ev_car_limit_write"  # the Energy Center may raise the car's own limit and put it back
CONF_FEED_IN_ENTITY: Final = "feed_in_entity"  # feed-in tariff from an entity; the fixed feed_in is the fallback
CONF_BATTERY_CAPACITY: Final = "battery_capacity"
CONF_BATTERY_RESERVE: Final = "battery_reserve"
CONF_BATTERY_MAX_DISCHARGE: Final = "battery_max_discharge"  # W
CONF_BATTERY_EFFICIENCY: Final = "battery_efficiency"  # round trip in %
CONF_BATTERY_FAULT: Final = "battery_fault"  # binary_sensor (on: fault) or sensor (a number other than 0: error code)
CONF_BATTERY_TEMP: Final = "battery_temp"  # temperature of the cells, shown only
# Each battery value may also come from an entity; the fixed number above is then the fallback.
CONF_BATTERY_CAPACITY_ENTITY: Final = "battery_capacity_entity"
CONF_BATTERY_RESERVE_ENTITY: Final = "battery_reserve_entity"
CONF_BATTERY_MAX_DISCHARGE_ENTITY: Final = "battery_max_discharge_entity"
CONF_BATTERY_EFFICIENCY_ENTITY: Final = "battery_efficiency_entity"
# Charge limit of the home battery in %. Not "battery_max_soc": that name is from the old balcony mapping.
CONF_BATTERY_SOC_LIMIT: Final = "battery_soc_limit"
CONF_BATTERY_SOC_LIMIT_ENTITY: Final = "battery_soc_limit_entity"
# Balcony power plant, next to the PV systems and the home battery: its modules' solar power makes
# it one. With a storage of its own (a "bank", e.g. Anker Solarbank) it also has the power it gives
# the house: solar power passed on and battery together, not the battery's power. The rest is the
# storage: the forecast for its modules (an entity of the forecast integration), the number that
# sets what it gives the house (W) and its mode select.
CONF_BALCONY_PV: Final = "balcony_pv"
CONF_BALCONY_POWER: Final = "balcony_power"
CONF_BALCONY_INVERT: Final = "balcony_invert"
CONF_BALCONY_SOC: Final = "balcony_soc"
CONF_BALCONY_CAPACITY: Final = "balcony_capacity"
CONF_BALCONY_RESERVE: Final = "balcony_reserve"
CONF_BALCONY_MAX_DISCHARGE: Final = "balcony_max_discharge"  # W, e.g. 800
CONF_BALCONY_EFFICIENCY: Final = "balcony_efficiency"  # round trip in %
CONF_BALCONY_MAX_SOC: Final = "balcony_max_soc"  # charge limit in %: at it the storage counts as full
CONF_BALCONY_FAULT: Final = "balcony_fault"
CONF_BALCONY_TEMP: Final = "balcony_temp"
CONF_BALCONY_FORECAST: Final = "balcony_forecast"
# "own": comes on top of forecast_sources; "total": is part of them; not set: not said yet, taken as part of them.
CONF_BALCONY_FORECAST_IN: Final = "balcony_forecast_in"
CONF_BALCONY_OUTPUT: Final = "balcony_output"
CONF_BALCONY_MODE: Final = "balcony_mode"
CONF_BALCONY_SUN: Final = "balcony_sun"  # sun entity (or elevation sensor) that says when the sun is down; empty: sun.sun
CONF_BALCONY_CAPACITY_ENTITY: Final = "balcony_capacity_entity"
CONF_BALCONY_RESERVE_ENTITY: Final = "balcony_reserve_entity"
CONF_BALCONY_MAX_DISCHARGE_ENTITY: Final = "balcony_max_discharge_entity"
CONF_BALCONY_EFFICIENCY_ENTITY: Final = "balcony_efficiency_entity"
CONF_BALCONY_MAX_SOC_ENTITY: Final = "balcony_max_soc_entity"
# The plan relies on this share of the forecast when it leaves charging for later.
BANK_SHARE: Final = 0.8
# The forecast of the bank's modules is read again after this long.
BANK_FORECAST_S: Final = 900
# (fixed number, entity, unit kind of model.SETTING_UNITS)
BATTERY_SETTINGS: Final = (
    (CONF_BATTERY_CAPACITY, CONF_BATTERY_CAPACITY_ENTITY, "kwh"),
    (CONF_BATTERY_RESERVE, CONF_BATTERY_RESERVE_ENTITY, "pct"),
    (CONF_BATTERY_MAX_DISCHARGE, CONF_BATTERY_MAX_DISCHARGE_ENTITY, "w"),
    (CONF_BATTERY_EFFICIENCY, CONF_BATTERY_EFFICIENCY_ENTITY, "pct"),
    (CONF_BATTERY_SOC_LIMIT, CONF_BATTERY_SOC_LIMIT_ENTITY, "pct"),
)
BALCONY_SETTINGS: Final = (
    (CONF_BALCONY_CAPACITY, CONF_BALCONY_CAPACITY_ENTITY, "kwh"),
    (CONF_BALCONY_RESERVE, CONF_BALCONY_RESERVE_ENTITY, "pct"),
    (CONF_BALCONY_MAX_DISCHARGE, CONF_BALCONY_MAX_DISCHARGE_ENTITY, "w"),
    (CONF_BALCONY_EFFICIENCY, CONF_BALCONY_EFFICIENCY_ENTITY, "pct"),
    (CONF_BALCONY_MAX_SOC, CONF_BALCONY_MAX_SOC_ENTITY, "pct"),
)
# The limits the panel may set: (battery, which) -> the entity configured for it.
LIMIT_ENTITIES: Final = {
    ("home", "min"): CONF_BATTERY_RESERVE_ENTITY, ("home", "max"): CONF_BATTERY_SOC_LIMIT_ENTITY,
    ("balcony", "min"): CONF_BALCONY_RESERVE_ENTITY, ("balcony", "max"): CONF_BALCONY_MAX_SOC_ENTITY,
}
# The same limits as settings: a fixed number, or the entity's value.
LIMIT_SETTINGS: Final = {
    ("home", "min"): CONF_BATTERY_RESERVE, ("home", "max"): CONF_BATTERY_SOC_LIMIT,
    ("balcony", "min"): CONF_BALCONY_RESERVE, ("balcony", "max"): CONF_BALCONY_MAX_SOC,
}
CONF_CONSUMERS: Final = "consumers"
# Steering the home battery: a switch (on: discharge locked) or a discharge limit in W (locked: its
# smallest value), a switch that charges it from the grid, and what planning that needs.
CONF_BATTERY_LOCK: Final = "battery_lock"
CONF_BATTERY_GRID_CHARGE: Final = "battery_grid_charge"
CONF_BATTERY_CHARGE_POWER: Final = "battery_charge_power"  # W from the grid while the switch is on
CONF_BATTERY_CHARGE_MAX_SOC: Final = "battery_charge_max_soc"  # % up to which the grid charges it
CONF_BATTERY_SPREAD: Final = "battery_spread"  # ct that a kWh from the grid has to save
CONF_BATTERY_HOLD: Final = "battery_hold"  # lock it in cheap hours, so it has enough for the dear ones
DEFAULT_BATTERY_CHARGE_POWER: Final = 3000
DEFAULT_BATTERY_SPREAD_CT: Final = 5.0
# Devices switched on by solar surplus: the switches, and per switch
# {power (W), before_car, min_on, min_off (min), sensor (its power)}.
CONF_SWITCHED: Final = "switched"
CONF_SWITCH_DEVICES: Final = "switch_devices"
DEFAULT_DEVICE_MIN_ON: Final = 15
DEFAULT_DEVICE_MIN_OFF: Final = 10
# Appliances with a start window (washer, dishwasher, dryer): their power sensors, and per sensor
# {start (button, switch or script; none: only a notification), ready (binary sensor), finish (hour),
# minutes, kwh (the programme until one is learnt), prefer (sun, cheap, green), off_after}.
CONF_APPLIANCES: Final = "appliances"
CONF_APPLIANCE_SETUP: Final = "appliance_setup"
APPLIANCE_PREFER: Final = ("sun", "cheap", "green")
DEFAULT_APPLIANCE_FINISH: Final = 18
DEFAULT_APPLIANCE_MINUTES: Final = 120
DEFAULT_APPLIANCE_KWH: Final = 1.0
CONF_CONSUMER_METERS: Final = "consumer_meters"  # {power sensor: energy counter in kWh} of listed devices
CONF_ICONS: Final = "icons"  # {entity_id: symbol key} chosen in the panel for PV systems and devices
CONF_NAMES: Final = "names"  # {entity_id: display name} set in the panel for PV systems, devices, battery and wallbox
# Groups of devices with their own meter, in display order: [{id, name, icon}], and {power sensor: group id}.
CONF_GROUPS: Final = "groups"
CONF_GROUP_OF: Final = "group_of"
MAX_GROUPS: Final = 20
CONF_PRICE_ENTITY: Final = "price_entity"
CONF_PRICE: Final = "price"
CONF_FEED_IN: Final = "feed_in"
# The tariffs before the one above, and the day it began: see rates.py.
CONF_TARIFFS: Final = "tariffs"
CONF_TARIFF_FROM: Final = "tariff_from"
MAX_TARIFFS: Final = 20
CONF_STALE_MINUTES: Final = "stale_minutes"
CONF_DYN_PRICE_ENTITY: Final = "dynamic_price_entity"  # e.g. EPEX spot price
CONF_DYN_SURCHARGE: Final = "dynamic_surcharge"  # ct/kWh on top: grid fees, taxes, margin

DEFAULT_PRICE_CT: Final = 30.0
DEFAULT_FEED_IN_CT: Final = 8.0
DEFAULT_DYN_SURCHARGE_CT: Final = 20.0
# Tariff comparison: VAT on the spot price, monthly base fees, a fixed offer, fetching past prices.
CONF_DYN_VAT: Final = "dynamic_vat"
CONF_BASE_FEE: Final = "base_fee"
CONF_DYN_BASE_FEE: Final = "dynamic_base_fee"
CONF_OFFER_PRICE: Final = "offer_price"  # ct/kWh of a fixed offer, for those on a dynamic tariff
CONF_OFFER_BASE_FEE: Final = "offer_base_fee"
CONF_SPOT_ONLINE: Final = "spot_online"
DEFAULT_DYN_VAT: Final = 19.0
DEFAULT_EV_TARGET: Final = 80
DEFAULT_EV_MAX_KW: Final = 11.0
# 6 A on one phase is the smallest current most wallboxes can charge with.
DEFAULT_EV_MIN_PV_KW: Final = 1.4
DEFAULT_EV_CONSUMPTION: Final = 20.0
DEFAULT_EV_START_DELAY: Final = 1.0
DEFAULT_EV_STOP_DELAY: Final = 3.0
ON_STOP_CHOICES: Final = ("auto", "keep", "min", "stop")
DEFAULT_EV_ON_STOP: Final = "auto"
SOC_WARN_HOURS: Final = (0, 12, 24, 48)
DEFAULT_EV_SOC_WARN: Final = 12
# Where the balance takes its counters from: Home Assistant's statistics, or Zeitarchiv where it has them in full.
CONF_BALANCE_SOURCE: Final = "balance_source"
BALANCE_SOURCES: Final = ("ha", "zeitarchiv")
DEFAULT_BALANCE_SOURCE: Final = "ha"
CONF_ZA_ENTRY: Final = "za_entry"  # which Zeitarchiv entry the balance reads from; none: the first one that is loaded
# Without a charge level (a guest car, the car's cloud away): charge this much from plugging in.
DEFAULT_BLIND_KWH: Final = 20.0
# This much charged since plugging in without the own car's level rising: ask whether it is another car.
OTHER_HINT_KWH: Final = 3.0
# The car says it is not plugged in this long after the wallbox saw a plug: another car is on it.
OTHER_PLUG_DELAY: Final = 10  # minutes; a car's integration may take a while to report the plug
# The wallbox falls back on its own after this long without a command from the Energy Center; while it
# charges, the Energy Center sends its current again at least every FAILSAFE_BEAT_S.
FAILSAFE_TIMEOUT_S: Final = 120
FAILSAFE_BEAT_S: Final = 50
# After a start, a plan that has not been worked out yet must not stop a charge that is running.
START_GRACE_S: Final = 120
# What the car does when it is plugged in: keep the last choice, or start with one of the tiles.
ON_PLUG_CHOICES: Final = ("last", "smart", "now", "off")
DEFAULT_BATTERY_RESERVE: Final = 10

# Minutes without any report after which the grid meter counts as offline. 0 = off, because
# many integrations only write a state when the value changes.
DEFAULT_STALE_MINUTES: Final = 0
# Re-check staleness even when nothing changes.
STALE_CHECK_INTERVAL_S: Final = 30

# The kWh and cost counters: how often their entities get a new state and how often they are written.
COUNTERS_SHOW_S: Final = 55  # every second check
COUNTERS_SAVE_S: Final = 300
# Coalesce bursts of state changes into one recalculation.
REFRESH_COOLDOWN_S: Final = 1.0

# Charging scheduler: settings live in a store (not in the mapping), so changing them never reloads.
SCHEDULE_STORE_VERSION: Final = 1
# The scheduler switches between "off", "now" and a solar-only mode, named "pv" in older evcc
# versions and "smart" in newer ones.
SCHEDULE_PV_MODES: Final = ("pv", "smart")
# The Energy Center's own charge mode, when it drives the wallbox itself.
OWN_MODES: Final = ("off", "pv", "minpv", "now")
DEFAULT_EV_PHASES: Final = 3

PANEL_URL: Final = "home-energy-center"
PANEL_ELEMENT: Final = "home-energy-center-panel"
PANEL_ICON: Final = "mdi:transit-connection-variant"
STATIC_URL: Final = "/home_energy_center_static"

WS_SUBSCRIBE: Final = f"{DOMAIN}/subscribe"
WS_HISTORY: Final = f"{DOMAIN}/history"
WS_TODAY_FINE: Final = f"{DOMAIN}/today_fine"
HISTORY_TTL_S: Final = 300
WS_EV_CONTROL: Final = f"{DOMAIN}/ev_control"
WS_EV_SCHEDULE: Final = f"{DOMAIN}/ev_schedule"
WS_BANK: Final = f"{DOMAIN}/bank"
WS_TARIFF: Final = f"{DOMAIN}/tariff"
WS_DEVICES: Final = f"{DOMAIN}/devices"
WS_DEVICE_FINE: Final = f"{DOMAIN}/device_fine"
WS_BASELOAD: Final = f"{DOMAIN}/baseload"
WS_BASELOAD_SET: Final = f"{DOMAIN}/baseload/set"
WS_DAY_WHY: Final = f"{DOMAIN}/day_why"
WS_PLANT: Final = f"{DOMAIN}/plant"
WS_PLANT_SAY: Final = f"{DOMAIN}/plant/say"
WS_PLANT_CAPACITY: Final = f"{DOMAIN}/plant/capacity"
WS_CARCHECK: Final = f"{DOMAIN}/carcheck"
WS_CARCHECK_SAY: Final = f"{DOMAIN}/carcheck/say"
WS_REVIEW: Final = f"{DOMAIN}/review"
WS_WHATIF: Final = f"{DOMAIN}/whatif"
WS_PREPAY: Final = f"{DOMAIN}/prepay"
WS_PREPAY_SET: Final = f"{DOMAIN}/prepay_set"
WS_HOUSE: Final = f"{DOMAIN}/house"
WS_LIMIT: Final = f"{DOMAIN}/limit"
WS_BALANCE: Final = f"{DOMAIN}/balance"
WS_BALANCE_PERIOD: Final = f"{DOMAIN}/balance_period"
WS_BALANCE_DAY: Final = f"{DOMAIN}/balance_day"
WS_AUTO_DAY: Final = f"{DOMAIN}/auto_day"
WS_BALANCE_YEARS: Final = f"{DOMAIN}/balance_years"
WS_SESSIONS: Final = f"{DOMAIN}/sessions"
WS_SESSIONS_PERIOD: Final = f"{DOMAIN}/sessions_period"
WS_CONFIG: Final = f"{DOMAIN}/config"
WS_CONFIG_SET: Final = f"{DOMAIN}/config/set"
WS_ARCHIVE: Final = f"{DOMAIN}/archive"
WS_FORECAST: Final = f"{DOMAIN}/forecast"
WS_ARCHIVE_SET: Final = f"{DOMAIN}/archive/set"
WS_SUGGEST: Final = f"{DOMAIN}/config/suggest"
WS_DIAGNOSTICS: Final = f"{DOMAIN}/diagnostics"
WS_APPLIANCE: Final = f"{DOMAIN}/appliance"
WS_QUESTIONS: Final = f"{DOMAIN}/questions"
WS_QUESTIONS_SET: Final = f"{DOMAIN}/questions/set"
WS_CHEAP_TEST: Final = f"{DOMAIN}/cheap/test"
WS_AWAY: Final = f"{DOMAIN}/away"
WS_AWAY_LOOK: Final = f"{DOMAIN}/away/look"
WS_PUSH_TEST: Final = f"{DOMAIN}/push/test"
SIGNAL_UPDATE: Final = f"{DOMAIN}_update"
SIGNAL_COUNTERS: Final = f"{DOMAIN}_counters"  # plus the entry id: the counters have new states

# Price units -> factor to EUR/kWh
PRICE_UNITS: Final = {
    "eur/kwh": 1.0, "€/kwh": 1.0, "ct/kwh": 0.01, "cent/kwh": 0.01, "c/kwh": 0.01,
    "eur/mwh": 0.001, "€/mwh": 0.001,
}

# Decisions of the charging automation kept for the panel ("why did it switch?").
SCHEDULE_LOG_SIZE = 60

# The settings that belong to one wallbox and its car: a further wallbox has its own of each
# (the first one's are the flat keys). The weather and the grid's CO₂ are the house's, shared.
EV_KEYS: Final = frozenset(
    v for k, v in dict(globals()).items()
    if k.startswith("CONF_EV_") and isinstance(v, str) and v not in ("ev_weather", "ev_co2")
)

# Further wallboxes, each with its own car: [{"id": "wb2", "name", ev_* …}] in their order; the
# first wallbox stays the flat ev_* keys. Ids are never used again, so a removed one's history stays its own.
CONF_WALLBOXES: Final = "wallboxes"
MAX_WALLBOXES: Final = 3

# The settings of one balcony plant, and of one home battery: each further one has its own of each.
BALCONY_KEYS: Final = frozenset(v for k, v in dict(globals()).items() if k.startswith("CONF_BALCONY_") and isinstance(v, str))
BATTERY_KEYS: Final = frozenset(v for k, v in dict(globals()).items() if k.startswith("CONF_BATTERY_") and isinstance(v, str))
# Further balcony plants [{"id": "bk2", balcony_* …}] and home batteries [{"id": "bat2", battery_* …}]; the
# first one of each stays the flat keys. As with the wallboxes, an id is never used again.
CONF_BALCONIES: Final = "balconies"
CONF_BATTERIES: Final = "batteries"
MAX_BALCONIES: Final = 3
MAX_BATTERIES: Final = 3
