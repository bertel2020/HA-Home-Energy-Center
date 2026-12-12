"""Event-driven coordinator: listens to the mapped entities and recalculates the snapshot."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import math
import re
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_FRIENDLY_NAME, ATTR_UNIT_OF_MEASUREMENT, EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE, STATE_UNKNOWN,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    BALCONY_SETTINGS, BATTERY_SETTINGS, CONF_BATTERY_CAPACITY, CONF_BATTERY_RESERVE, CONF_EV_CAR_PLUGGED, CONF_EV_CONNECTED, CONF_EV_CONSUMPTION,
    CONF_EV_MAX_CURRENT, CONF_EV_MIN_CURRENT, CONF_EV_START_DELAY, CONF_EV_STOP_DELAY, DEFAULT_EV_START_DELAY, DEFAULT_EV_STOP_DELAY,
    CONF_EV_MAX_KW, CONF_EV_MIN_PV_KW, CONF_EV_MODE_ENTITY, CONF_EV_TARGET, CONF_EV_CAR_LIMIT,
    CONF_EV_CURRENT, CONF_EV_DISABLE, CONF_EV_ENABLE, CONF_EV_ENABLED_STATE, CONF_EV_FAULT, CONF_EV_PHASES, CONF_EV_STATUS, DEFAULT_EV_PHASES, OWN_MODES,
    CONF_EV_CAR_LIMIT_WRITE, CONF_EV_CONSUMPTION_ENTITY, CONF_EV_REFRESH, CONF_EV_SOC_MORE,
    CONF_EV_PHASE_SWITCH, CONF_EV_ENERGY, CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_CO2, CONF_EV_WEATHER, CONF_EV_COLD_SENSOR, CONF_EV_ODOMETER,
    DEFAULT_BATTERY_RESERVE, DEFAULT_EV_CONSUMPTION, DEFAULT_EV_MAX_KW, DEFAULT_EV_MIN_PV_KW,
    DEFAULT_EV_TARGET, SCHEDULE_PV_MODES, SCHEDULE_STORE_VERSION,
    CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS, CONF_EV_POWER, CONF_ICONS, CONF_NAMES,
    CONF_EV_SOC, CONF_FEED_IN, CONF_FEED_IN_ENTITY, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_PRICE,
    CONF_EV_CAPACITY, CONF_EV_CAPACITY_ENTITY, CONF_PRICE_ENTITY, CONF_PV_EXTRAS, CONF_PV_POWER, CONF_STALE_MINUTES, DEFAULT_FEED_IN_CT,
    DEFAULT_PRICE_CT, SCHEDULE_LOG_SIZE, DEFAULT_STALE_MINUTES, DOMAIN, HISTORY_TTL_S, PRICE_UNITS, REFRESH_COOLDOWN_S,
    STALE_CHECK_INTERVAL_S, CONF_EV_ON_STOP, CONF_EV_FAILSAFE, DEFAULT_EV_ON_STOP, DEFAULT_BLIND_KWH, OTHER_HINT_KWH, OTHER_PLUG_DELAY, FAILSAFE_TIMEOUT_S, FAILSAFE_BEAT_S,
    START_GRACE_S, BANK_FORECAST_S, BANK_SHARE, CONF_BATTERY_FAULT, CONF_BATTERY_TEMP,
    CONF_BALCONY_CAPACITY, CONF_BALCONY_EFFICIENCY, CONF_BALCONY_FAULT, CONF_BALCONY_FORECAST, CONF_BALCONY_INVERT, CONF_BALCONY_MAX_DISCHARGE,
    CONF_BALCONY_MAX_SOC, CONF_BALCONY_MODE, CONF_BALCONY_OUTPUT, CONF_BALCONY_POWER, CONF_BALCONY_PV, CONF_BALCONY_RESERVE, CONF_BALCONY_SOC,
    CONF_BALCONY_TEMP,
)
from .balance import async_get_balance
from .bank import (
    BankHour, Smooth, Stepper, Watch as BankWatch, control_option, decide as bank_decide, full_level, let_go_option, plan_day, plan_rows,
)
from .calibrate import ForecastLog, cautious
from .carstate import Consumption, Efficiency, Energy, Meter, PlugCounter, Reading, consumption, estimate, newest, should_refresh
from . import repairs
from .prices import hourly_co2
from .charger import CHARGING_W, SETTLE_S, VOLTS, Charger, Decision, Watch, available_w, failsafe_args, fallback, max_amps
from .check import plausibility
from .events import EventLog
from .sessions import SessionTracker, rollup, summary
from .history import async_entry_forecast, async_get_history
from .recommend import recommendations
from .roles import all_pv, bank_power, bank_pv
from .planner import (
    GREEN, STRATEGIES, SurplusHour, calendar_departures, charge_schedule, ev_plan, plan_summary, hours_until_reserve, next_appointment, range_km, slots_from_hours,
    soc_for_km, cold_factor, to_celsius, cautious_slots, sun_at_risk,
)
from .model import Inputs, Snapshot, compute, cost_rate, on_off, plug_state, setting_value, to_watts

PREFERS = ("cheap", "sun", GREEN)  # what "smart" can put first

_LOGGER = logging.getLogger(__name__)
# Texts of a fault sensor that mean "no fault".
FAULT_OK = frozenset({"", "ok", "none", "no error", "no_error", "noerror", "normal", "kein fehler", "keine", "0"})


def _phase_count(text: str) -> int | None:
    """1 or 3 from a phase switch's state or option: "1", "3p", "1-phasig", "three"."""
    t = text.strip().lower()
    if t.startswith(("1", "one", "single", "ein")):
        return 1
    if t.startswith(("3", "three", "drei")):
        return 3
    return None

# Words a power sensor's name ends with that say what is measured, not what the device is.
POWER_SUFFIX = re.compile(r"[\s_-]+(?:aktuelle\s+)?(?:leistung|wirkleistung|power|active\s+power|current\s+power)$", re.IGNORECASE)

# Between two switches of its own the automation waits this long; a choice of the user, the minimum
# level and running short of time act at once.
MIN_SWITCH_S = 300
CALL_TIMEOUT_S = 30  # a service call that takes longer is given up
PHASE_TRIES = 3  # switches of the phases that do not take before giving up for an hour
PHASE_STOP_S = 180  # a charge that has not stopped after this long: no phase switch for an hour
AMPS_TRIES = 3  # a current the wallbox does not take is sent this often
AMPS_LATE_S = 180  # a wallbox may report a current this late: only then does a higher one stop a charge
BANK_LATE_S = 900  # a bank may report the control mode this late after it was told
BALANCE_LAG = timedelta(minutes=10)  # after the hour: the balance counts it from then on
# Once short of time it charges now until the plan would be done this many minutes before departure.
SPARE_MIN = 30

type EnergyCockpitConfigEntry = ConfigEntry[EnergyCockpitCoordinator]


class EnergyCockpitCoordinator(DataUpdateCoordinator[Snapshot]):
    """Recalculate on state changes of mapped entities, never by polling."""

    config_entry: EnergyCockpitConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=REFRESH_COOLDOWN_S, immediate=True
            ),
        )
        # The options flow stores the complete mapping, so it replaces data instead of merging.
        self.conf: dict[str, Any] = dict(entry.options or entry.data)
        # The target level lives in the cockpit only; an outside target entity of older setups is dropped.
        self.conf.pop("ev_target_entity", None)
        self.stale: set[str] = set()
        self.inputs: Inputs | None = None
        self.cost: float | None = None
        self.closing = False
        self.updated: str | None = None
        self._history: tuple[Any, Any, dict[str, Any]] | None = None
        self._balance: tuple[Any, dict[str, Any]] | None = None  # (day and hour it counts up to, result)
        self._balance_lock = asyncio.Lock()
        # Charging scheduler: what the user asked for (stored) and what it did (memory only).
        self._store: Store[dict[str, Any]] = Store(hass, SCHEDULE_STORE_VERSION, f"{DOMAIN}.ev_schedule")
        # last_set: the mode this scheduler wrote last; restore: what to put back when it lets go.
        # Settings: weekly plan, one-off date, no departure (free), minimum level, strategy, price limit, gentle; plus
        # restore/last_set (charge mode) while it is in charge.
        self.sched: dict[str, Any] = {
            "auto": False, "week": None, "days": {}, "free": False, "min_soc": None, "target": None, "strategy": "cheap", "hold": False, "price_cap": None,
            # How to charge: off (hold), smart by "prefer" (once: "single"), or now at a "speed";
            # "back" is the choice before "now", "plugged" whether the car was plugged in since.
            "prefer": "cheap", "speed": "fast", "single": False, "back": None, "plugged": False,
            "gentle": True, "restore": None, "last_set": None,
            "paused_until": None, "log": [], "release_pending": None,
            "mode": "pv",  # the cockpit's own charge mode, when it drives the wallbox itself
            "foreign": None,  # {"what", "at"}: someone else switched the wallbox, the cockpit keeps out
            "refreshed_at": None,  # last time the cockpit asked the car for fresh data
            "restore_limit": None, "wrote_limit": None, "limit_at": None,  # the car's own limit while the cockpit raised it
            # Solar charging: the share of the smallest current that has to come from the sun (%),
            # from which charge level the home battery may help the car (None: never), and the
            # choice to start with when the car is plugged in ("last": keep it).
            "pv_share": 100, "bat_help": None, "on_plug": "last",
            # "Now" at a fixed current (A, with speed "fixed"), and for an amount instead of up to the
            # goal: by_amount, amount_kwh, and the plug counter's value when the amount started.
            "amps": None, "by_amount": False, "amount_kwh": 10.0, "amount_from": None,
            # Without a charge level a goal in % becomes this amount from plugging in. "other_car":
            # another car charges this time, the own car's level does not count; ends on unplugging.
            "blind_kwh": DEFAULT_BLIND_KWH, "other_car": False,
            "blind_unit": "kWh", "blind_km": 100,  # the goal without a level in km instead
            # Charging losses: samples learned from the car's readings, or a loss in % set by hand.
            "eff": [], "loss_fixed": None,
            # Consumption learned from the own car's drives (at 15 °C), and where it left the last
            # time it was unplugged: {"soc", "km", "at", "temp"}.
            "cons": [], "left": None,
            # Dry run beside another control (evcc): the cockpit works out and logs what it would
            # do, but switches nothing. dry_stats: since when, and how long it agreed with the wallbox.
            "dry_run": False, "dry_stats": None,
            "plug": None,  # PlugCounter: energy charged since the car was plugged in
            # Balcony battery: the cockpit drives it (else a dry run), someone else set it
            # ({"what", "at"}: it keeps out), the mode it had before the cockpit took over, and
            # the mode to leave it in ("keep", an option, None: the one before).
            "bank_on": False, "bank_foreign": None, "bank_prior": None, "bank_fallback": None, "bank_mode_sent": None,
            "bank_release": False,  # switched off and not yet handed back
        }
        self._plug_seen: bool | None = None  # connected at the last update (memory only)
        self._sched_hour: Any = None  # hour of that write
        self._sched_wrote: float | None = None  # monotonic time of the last own write: a wallbox may report it late
        self._last_why: str | None = None  # why of the last worked-out mode: "short" holds on until there is time to spare
        self._history_lock = asyncio.Lock()
        self._payload: dict[str, Any] | None = None  # built once per update, shared by all panels
        self._sessions_saved = 0.0
        self._sched_busy = False
        self._tick_hour: int | None = None
        self.events = EventLog()
        self.sessions = SessionTracker()
        self._sessions_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.ev_sessions")
        # Forecast and measured solar yield per hour, to tune the forecast to the own system.
        self.forecast_log = ForecastLog()
        self._forecast_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.forecast_log")
        self.stale_after_s = 60 * float(self.conf.get(CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES))
        # Own wallbox control: the solar control's memory and what was sent last (memory only).
        self._charger = Charger()
        self._charger_on: bool | None = None  # unknown after a start: sent again once
        self._phase_sent: tuple[int, float] | None = None  # phases asked for and when: a wallbox may show it late
        self._phase_tries = 0  # switches that did not take
        self._phase_stuck: float | None = None  # given up on switching phases until then
        self._amps_tries: tuple[int, int] = (0, 0)  # current sent and how often without the wallbox taking it
        self._amps_failed = 0  # calls in a row that could not set the current
        self._amps_over = False  # the wallbox keeps a higher current than it was told
        self._amps_over_since: float | None = None
        self._amps_wanted: list[tuple[int, float]] = []  # wanted lately: a late report shows one of these
        self._amps_paused: float | None = None  # a charge paused for its current: no new start right away
        self._drive_lock = asyncio.Lock()  # held by a tick, so letting go waits for it
        self._bank_lock = asyncio.Lock()
        self._cmd_fail: str | None = None  # "current", "start" or "stop": the wallbox did not take it
        self._phase_wait: float | None = None  # waiting since then for the charge to stop before a switch
        self._phase_hold: float | None = None  # it did not stop: no phase switch until then
        self._watch = Watch()  # what the wallbox does after a command: someone else, or a car that takes nothing
        self._stalled = False
        self._fault: str | None = None  # the fault reported last, so a new one becomes an event once
        self._drive_busy = False
        self._goal: float | None = None  # the appointment's goal while the plan is in charge
        # The car's charge level between two readings of its cloud (memory only).
        self._energy = Energy()
        self._plug = PlugCounter()
        self._plug_saved = 0.0
        self._soc_reading: Reading | None = None
        self._plugged_at: Any = None  # when the car was plugged in, seen by this cockpit
        self._plug_soc: float | None = None  # the own car's last reading at that moment
        self._eff: Efficiency | None = None  # learned charging losses, from sched["eff"]
        self._meter = Meter()  # the wallbox's own meter as a record over time, when it has one
        self._cons: Consumption | None = None  # consumption learned from drives, from sched["cons"]
        self._plug_other = False  # another car was marked while plugged in this time
        self._back = False  # plugged in again: the level it came back with is still to be learned
        self._was_connected: bool | None = None
        self._soc_seen: dict[str, tuple[float, Any]] = {}  # each source's value and since when
        self._sched_state: str | None = None  # the plan's state as last worked out
        self._calendar_fails = 0  # reads of the calendar that failed in a row
        self._issues_since = repairs.Since()
        self._issues: dict[str, dict[str, str]] = {}  # the notes in the repairs shown now
        self._bank_issue: dict[str, dict[str, str]] = {}  # the balcony battery's note, shown now
        self._car_busy = False
        # Departures read from a calendar (memory only, read every 15 minutes).
        self._calendar: list[dict[str, Any]] = []
        self._temps: list[tuple[Any, float]] = []  # hourly temperatures of the weather forecast, in °C
        self._temps_read: float | None = None
        self._day_highs: dict[Any, float] = {}  # local day -> highest temperature forecast for it, in °C
        self._calendar_read: float | None = None
        self._notified: tuple[str, float] | None = None  # the line sent last and when
        # After a start: the plan's goal is memory only, so until the scheduler has run once a
        # running charge is not stopped (memory only).
        self._started = time.monotonic()
        self._sched_ran = False
        self._ha_starting = not hass.is_running  # Home Assistant itself starts, not just a reload
        self._beat: float | None = None  # when the current went to the wallbox last
        self._failsafe: tuple[int, int] | None = None  # (timeout, current) the failsafe script got last
        self._failsafe_try: float | None = None  # when it failed last: tried again after ten minutes
        self._let_go = False  # the wallbox was left as the settings say: the cockpit is done with it
        # Dry run (memory only): what the cockpit would have the wallbox do, what it does, and when last.
        self._dry: dict[str, Any] | None = None
        self._dry_real: dict[str, Any] | None = None
        self._dry_t: float | None = None
        # Balcony battery (memory only): its forecast and when it was read, what the cockpit would
        # set (dry run: nothing is sent) and the state shown in the panel.
        self._bank_fc: dict[Any, float] | None = None
        self._bank_fc_read: float | None = None
        self._bank_step = Stepper()
        self._bank_day: Any = None
        self._bank: dict[str, Any] | None = None
        self._bank_busy = False
        self._bank_watch = BankWatch()
        self._bank_grid = Smooth()  # the grid at night, over two minutes: the bank answers late
        self._bank_mode_at: float | None = None  # when the cockpit last chose the mode
        self._bank_fail: str | None = None  # "mode" or "output": the last call failed
        self._bank_let_go = False

    # ------------------------------------------------------------------ setup
    @property
    def tracked_entities(self) -> list[str]:
        """All entities whose changes trigger a recalculation."""
        c = self.conf
        ids = [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER), c.get(CONF_BATTERY_POWER),
               c.get(CONF_BATTERY_SOC), c.get(CONF_EV_POWER), c.get(CONF_EV_SOC), c.get(CONF_PRICE_ENTITY),
               c.get(CONF_EV_CAR_LIMIT), c.get(CONF_EV_MODE_ENTITY), c.get(CONF_EV_CONNECTED), c.get(CONF_EV_CAR_PLUGGED),
               c.get(CONF_EV_CURRENT), c.get(CONF_EV_ENABLE), c.get(CONF_EV_ENABLED_STATE), c.get(CONF_EV_FAULT), c.get(CONF_EV_STATUS),
               c.get(CONF_EV_CONSUMPTION_ENTITY), c.get(CONF_EV_PHASE_SWITCH), c.get(CONF_EV_CAPACITY_ENTITY),
               c.get(CONF_BATTERY_FAULT), c.get(CONF_BATTERY_TEMP),
               c.get(CONF_BALCONY_POWER), c.get(CONF_BALCONY_SOC), c.get(CONF_BALCONY_OUTPUT), c.get(CONF_BALCONY_MODE),
               c.get(CONF_BALCONY_FAULT), c.get(CONF_BALCONY_TEMP)]
        ids += c.get(CONF_EV_SOC_MORE) or []
        ids += [c.get(ent) for _, ent, _ in (*BATTERY_SETTINGS, *BALCONY_SETTINGS)] + [c.get(CONF_FEED_IN_ENTITY)]
        ids += all_pv(c) + c.get(CONF_CONSUMERS, [])
        for extra in (c.get(CONF_PV_EXTRAS) or {}).values():
            ids += [extra.get("status"), extra.get("fault"), *(extra.get("strings") or [])]
        return [i for i in dict.fromkeys(ids) if i]

    async def async_load_schedule(self) -> None:
        """Read the scheduler's settings; before the first refresh, so the first payload has them."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self.sched.update({k: stored[k] for k in self.sched if k in stored})
            # Version 1 had one time for every day.
            if stored.get("ready_by") and not stored.get("week"):
                self.sched["week"] = [{"t": stored["ready_by"], "goal": None, "unit": "%"}] * 7
            # Up to version 3, one single one-off date; now one entry per date that differs from the week.
            if isinstance(stored.get("once"), dict) and not stored.get("days"):
                self._set_once(stored["once"])
            if not isinstance(self.sched.get("days"), dict):
                self.sched["days"] = {}
            self._migrate_choice(stored)
            self._plug = PlugCounter(self.sched.get("plug"))
            # Entries about an outside target entity, which no longer exists.
            self.sched["log"] = [e for e in self.sched.get("log") or [] if not (
                e.get("k") in ("target", "own_target") or (e.get("k") == "pause" and e.get("what") == "target")
                or (e.get("k") == "fail" and "target" in e))]
        # The target level lives in the cockpit (its own number and the Auto page). A level from
        # the setup, where it used to be set, becomes the own one once.
        if self.sched.get("target") is None and self.conf.get(CONF_EV_TARGET) is not None:
            self.sched["target"] = float(self.conf[CONF_EV_TARGET])
            await self._store.async_save(self.sched)
        done = await self._sessions_store.async_load()
        if isinstance(done, dict):
            self.sessions = SessionTracker(done.get("sessions"), done.get("current"))
        fc = await self._forecast_store.async_load()
        if isinstance(fc, dict) and isinstance(fc.get("rows"), dict):
            self.forecast_log = ForecastLog(fc["rows"])

    @callback
    def save_forecast_log(self) -> None:
        self._forecast_store.async_delay_save(lambda: {"rows": self.forecast_log.rows}, 60)

    @callback
    def async_start(self) -> None:
        """Subscribe to state changes and the staleness tick."""
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_ha_stop)
        )
        self.config_entry.async_on_unload(
            async_track_state_change_event(self.hass, self.tracked_entities, self._on_change)
        )
        self.config_entry.async_on_unload(
            async_track_time_interval(
                self.hass, self._on_tick, timedelta(seconds=STALE_CHECK_INTERVAL_S)
            )
        )

    @callback
    def _on_change(self, _event: Event[EventStateChangedData]) -> None:
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    @callback
    def _on_tick(self, _now: Any) -> None:
        if self.inputs is not None:
            self._energy.observe(dt_util.utcnow(), self.inputs.ev)
            self._meter.observe(dt_util.utcnow(), self._meter_kwh())
            self.inputs.ev_soc = self._ev_soc()
        self._track_session()
        self._observe_events()
        self._sync_issues()
        if self.stale_after_s and self._stale_ids() != self.stale:
            self.hass.async_create_task(self.async_request_refresh(), eager_start=True)
        # A new hour is a new slot of the charging plan.
        hour = dt_util.now().hour
        if self.sched.get("auto") and hour != self._tick_hour:
            self._tick_hour = hour
            self.hass.async_create_task(self._async_run_schedule(), eager_start=True)
        elif not self.sched.get("auto") and self.sched.get("release_pending"):
            self.hass.async_create_task(self._async_retry_release(), eager_start=True)
        if self.own_control:
            self.hass.async_create_task(self.async_drive_charger(), eager_start=True)
        if self.conf.get(CONF_EV_POWER):
            self.hass.async_create_task(self.async_care_for_car(), eager_start=True)
        if bank_power(self.conf):
            self.hass.async_create_task(self.async_bank_tick(), eager_start=True)

    # ---------------------------------------------------------------- reading
    def _state(self, entity_id: str | None) -> State | None:
        return self.hass.states.get(entity_id) if entity_id else None

    def _is_stale(self, state: State) -> bool:
        return (dt_util.utcnow() - state.last_reported).total_seconds() > self.stale_after_s

    def _stale_ids(self) -> set[str]:
        out: set[str] = set()
        if not self.stale_after_s:
            return out
        for eid in (self.conf.get(CONF_GRID_POWER), self.conf.get(CONF_HOUSE_POWER)):
            st = self._state(eid)
            if st and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN) and self._is_stale(st):
                out.add(eid)
        return out

    def _number(self, entity_id: str | None) -> float | None:
        st = self._state(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(st.state)
        except ValueError:
            return None

    def ev_capacity(self) -> float | None:
        """The car's battery size in kWh: from its entity where one is set and usable, else the number."""
        ent = self.conf.get(CONF_EV_CAPACITY_ENTITY)
        st = self._state(ent)
        value = setting_value(self._number(ent), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), "kwh") if st else None
        return round(value, 3) if value else self.conf.get(CONF_EV_CAPACITY)

    def settings(self) -> dict[str, Any]:
        """The settings with each value of the home battery and the balcony storage read from its entity where one is set and usable."""
        conf = dict(self.conf)
        for key, ent, kind in (*BATTERY_SETTINGS, *BALCONY_SETTINGS):
            st = self._state(conf.get(ent))
            value = setting_value(self._number(conf.get(ent)), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), kind) if st else None
            if value is not None:
                conf[key] = round(value, 3)
        return conf

    def _watts(self, entity_id: str | None, invert: bool = False) -> float | None:
        st = self._state(entity_id)
        value = self._number(entity_id)
        if st is None or value is None:
            return None
        return to_watts(value, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), invert)

    def name_of(self, entity_id: str) -> str:
        """Own name set in the panel, else the friendly name, else the entity id."""
        own = (self.conf.get(CONF_NAMES) or {}).get(entity_id)
        if own:
            return str(own)
        st = self._state(entity_id)
        return str(st.attributes.get(ATTR_FRIENDLY_NAME, entity_id)) if st else entity_id

    def car_name(self) -> str:
        """The car's name: an own name for it, else its device's (where its charge level comes from).

        Empty without either: the wallbox's name is not the car's, the panel then says "Auto".
        """
        power, soc = self.conf[CONF_EV_POWER], self.conf.get(CONF_EV_SOC)
        own = (self.conf.get(CONF_NAMES) or {}).get(power)
        if own:
            return str(own)
        if soc:
            ent = er.async_get(self.hass).async_get(soc)
            dev = dr.async_get(self.hass).async_get(ent.device_id) if ent and ent.device_id else None
            if dev and (dev.name_by_user or dev.name):
                return str(dev.name_by_user or dev.name)
        return ""

    def label_of(self, entity_id: str) -> str:
        """The device's name for a power sensor: "Solarbank Leistung" reads as "Solarbank"."""
        name = self.name_of(entity_id)
        if (self.conf.get(CONF_NAMES) or {}).get(entity_id):
            return name
        return POWER_SUFFIX.sub("", name).strip() or name

    def icon_of(self, entity_id: str) -> str | None:
        """The icon set on the entity (e.g. "mdi:heat-pump"), a hint for the panel's symbol."""
        st = self._state(entity_id)
        icon = st.attributes.get("icon") if st else None
        return str(icon) if icon else None

    # -------------------------------------------------------------- compute
    async def _async_update_data(self) -> Snapshot:
        c = self.conf
        self.stale = self._stale_ids()
        grid_id = c.get(CONF_GRID_POWER)
        grid = None if grid_id in self.stale else self._watts(grid_id, c.get(CONF_GRID_INVERT, False))
        ev_w = self._watts(c.get(CONF_EV_POWER))
        self._energy.observe(dt_util.utcnow(), ev_w)
        self._meter.observe(dt_util.utcnow(), self._meter_kwh())
        inputs = Inputs(
            grid=grid,
            pv={eid: self._watts(eid) for eid in all_pv(c)},
            bank=self._watts(bank_power(c), c.get(CONF_BALCONY_INVERT, False)),
            bank_soc=self._number(c.get(CONF_BALCONY_SOC)) if bank_power(c) else None,
            bank_pv=bank_pv(c),
            battery=self._watts(c.get(CONF_BATTERY_POWER), c.get(CONF_BATTERY_INVERT, False)),
            battery_soc=self._number(c.get(CONF_BATTERY_SOC)),
            ev=ev_w,
            ev_soc=self._ev_soc(),
            consumers={eid: self._watts(eid) for eid in c.get(CONF_CONSUMERS, [])},
            house_meter=None if c.get(CONF_HOUSE_POWER) in self.stale else self._watts(c.get(CONF_HOUSE_POWER)),
        )
        self.inputs = inputs
        snapshot = compute(inputs)
        self.cost = cost_rate(snapshot, self.price_eur_kwh(), self.feed_in_eur_kwh())
        self.updated = dt_util.utcnow().isoformat()
        self._track_session(snapshot)
        self._check_plug()
        self._check_this_charge()
        self._check_amount()
        if self.sched.get("auto") and self.hass.is_running:
            self.hass.async_create_task(self._async_run_schedule(), eager_start=True)
        return snapshot

    def _migrate_choice(self, stored: dict[str, Any]) -> None:
        """Up to version 0.1.0: four strategies side by side and "charge to full" of its own."""
        if "prefer" in stored:
            return
        strategy = stored.get("strategy")
        self.sched["prefer"] = strategy if strategy in PREFERS else "cheap"
        if strategy == "now":
            self.sched["back"] = "smart"
        # "Always full" is a standard goal of 100 % without the gentle limit; "once" ends.
        if stored.get("full") == "on":
            self.sched["target"], self.sched["gentle"] = 100.0, False
            self._log("full_moved")

    def choice(self) -> str:
        """How to charge: "off", "smart", "single" (smart this once, then off) or "now"."""
        if self.sched.get("hold"):
            return "off"
        if self.sched.get("strategy") == "now":
            return "now"
        return "single" if self.sched.get("single") else "smart"

    def prefers(self) -> tuple[str, ...]:
        """What "smart" puts first: the strategies without "now"."""
        return tuple(s for s in self.strategies() if s != "now")

    def _apply_choice(self, choice: str) -> None:
        sc = self.sched
        if choice == "now":
            if self.choice() != "now":
                sc["back"] = self.choice()
            sc["hold"], sc["strategy"], sc["single"] = False, "now", False
        else:
            prefer = sc.get("prefer")
            sc["hold"], sc["single"], sc["back"] = choice == "off", choice == "single", None
            sc["strategy"] = prefer if prefer in self.prefers() else "cheap"
        sc["plugged"] = self.ev_connected() is True

    @callback
    def _check_plug(self) -> None:
        """Plugged in: start with the choice set for it, unless that is "keep the last one"."""
        connected, seen = self.ev_connected(), self._plug_seen
        if connected is not None:
            self._plug_seen = connected
        want = self.sched.get("on_plug") or "last"
        if not (connected and seen is False) or want == "last" or not self.sched.get("auto"):
            return
        if want != self.choice():
            self._apply_choice(want)
            self._log("plug_choice", to=want)
            self._sched_hour = None
            self.hass.async_create_task(self._store.async_save(self.sched))

    @callback
    def _check_this_charge(self) -> None:
        """"Now" and "smart once" are for one charge: they end when the car is unplugged."""
        choice = self.choice()
        if not self.sched.get("auto") or choice not in ("now", "single"):
            return
        connected = self.ev_connected()
        if connected and not self.sched.get("plugged"):
            self.sched["plugged"] = True
        elif connected is False and self.sched.get("plugged"):
            self._end_this_charge(choice, "unplugged")
        else:
            return
        self.hass.async_create_task(self._store.async_save(self.sched))

    @callback
    def _end_this_charge(self, choice: str, why: str) -> None:
        self._apply_choice((self.sched.get("back") or "smart") if choice == "now" else "off")
        self._log(f"{choice}_end", why=why)
        self._sched_hour = None

    # ------------------------------------------------------------ sessions
    @callback
    def _track_session(self, snap: Snapshot | None = None) -> None:
        """Feed the charging session tracker; the tick keeps it going while the power stays the same."""
        if not self.conf.get(CONF_EV_POWER) or self.inputs is None:
            return
        snap = snap or self.data
        shares = None
        if snap is not None:
            parts = (snap.pv_to_house, snap.battery_to_house, snap.grid_to_house)
            total = sum(parts)
            if total > 0:
                shares = tuple(p / total for p in parts)
        now = dt_util.utcnow()
        had = self.sessions.current is not None
        if self.sched.get("other_car") and self.sessions.current is not None:
            self.sessions.current["other"] = True
        done = self.sessions.observe(now, self.inputs.ev, shares, self.price_eur_kwh(), self.inputs.ev_soc, self.ev_connected(),
                                     self._meter_kwh(), self._session_tags())
        if done is not None:
            s = summary(done)
            self.events.add(now, "ev_charged", name=self.name_of(self.conf[CONF_EV_POWER]), kwh=s["kwh"],
                            pv=round(s["pv_share"] * 100), eur=s["cost_eur"], soc=s["soc_to"])
        mono = time.monotonic()
        self._count_plug(now, done is not None)
        if done is not None or had != (self.sessions.current is not None):
            self._sessions_store.async_delay_save(self.sessions.store, 1)
            self._sessions_saved = mono
        elif self.sessions.current is not None and mono - self._sessions_saved >= 600:
            # Delaying again on every reading would push the write out forever.
            self._sessions_store.async_delay_save(self.sessions.store, 1)
            self._sessions_saved = mono

    def _session_tags(self) -> dict[str, Any]:
        """How the car charges now and the outside temperature, kept with the session for the history.

        mode: "hand" without the automation, "now", or what "smart" puts first (cheap, sun, green).
        """
        if (self.inputs.ev or 0.0) <= 100:
            return {}
        sc = self.sched
        if not sc.get("auto") or self.choice() == "off":
            mode = "hand"
        elif self.choice() == "now":
            mode = "now"
        else:
            mode = sc.get("strategy") or "cheap"
        return {"mode": mode, "temp": self.temp_at()}

    @callback
    def _count_plug(self, now: Any, session_ended: bool) -> None:
        """Energy since plugging in. Unplugged (or, without a plug sensor, a charge that ended) starts it again."""
        connected = self.ev_connected()
        before = self._plug.value()
        if connected is False or (connected is None and session_ended):
            if before or self._plug.meter0 is not None:
                self._plug.reset()
                self.sched["amount_from"] = None
            if self.sched.get("other_car"):  # "another car" was for this one charge
                self.sched["other_car"] = False
                self._log("other_car", on=False)
                self._store.async_delay_save(lambda: self.sched, 1)
        else:
            self._plug.observe(now, self.inputs.ev if self.inputs else None, self._meter_kwh())
        self.sched["plug"] = self._plug.store()
        mono = time.monotonic()
        if abs(self._plug.value() - before) > 1e-9 and mono - self._plug_saved >= 300:
            self._plug_saved = mono
            self._store.async_delay_save(lambda: self.sched, 1)

    def plug_kwh(self) -> float:
        """kWh charged since the car was plugged in."""
        return self._plug.value()

    def _amount_on(self) -> bool:
        """"Now" for an amount: chosen, and the automation in charge."""
        return bool(self.sched.get("auto")) and self.choice() == "now" and bool(self.sched.get("by_amount"))

    def amount_done(self) -> float | None:
        """kWh of the amount charged so far; None without an amount."""
        start = self.sched.get("amount_from")
        return None if not self._amount_on() or start is None else max(0.0, self.plug_kwh() - float(start))

    @callback
    def _check_amount(self) -> None:
        """"Now" for an amount ends once the amount went in, like it ends at the goal."""
        sc = self.sched
        if not self._amount_on():
            sc["amount_from"] = None
            return
        if self.ev_connected() is False:
            return
        if sc.get("amount_from") is None:
            sc["amount_from"] = self.plug_kwh()
            return
        if self.plug_kwh() - float(sc["amount_from"]) >= float(sc.get("amount_kwh") or 0) - 0.05:
            sc["amount_from"] = None
            self._end_this_charge("now", "amount")
            self.hass.async_create_task(self._store.async_save(sc))

    def fixed_amps(self) -> int | None:
        """The current "now" charges with when a fixed one is chosen; None: the cockpit picks it."""
        sc = self.sched
        if not self.own_control or not sc.get("auto") or sc.get("speed") != "fixed" or self.choice() != "now":
            return None
        lo, hi = self.amp_range() or (6, 16)
        return int(max(lo, min(hi, sc.get("amps") or hi)))

    def now_kw(self) -> float | None:
        """Power of "now" at the fixed current (on all phases wired), for plan and times."""
        a = self.fixed_amps()
        return None if a is None else round(a * VOLTS * self._wired_phases() / 1000, 2)

    def _meter_kwh(self) -> float | None:
        """The wallbox's energy meter in kWh."""
        eid = self.conf.get(CONF_EV_ENERGY)
        value, st = self._number(eid), self._state(eid)
        if value is None or st is None:
            return None
        unit = str(st.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "kWh")).replace(" ", "").lower()
        return {"wh": value / 1000, "kwh": value, "mwh": value * 1000}.get(unit)

    async def async_save_sessions(self) -> None:
        """Write the charging sessions and the forecast log now; on unload, so a reload loses nothing."""
        await self._sessions_store.async_save(self.sessions.store())
        await self._forecast_store.async_save({"rows": self.forecast_log.rows})

    def all_sessions(self) -> list[dict[str, Any]]:
        """Every finished session, newest first, with its shares and price per kWh."""
        return [summary(s) for s in reversed(self.sessions.sessions)]

    def session_period(self, unit: str, offset: int = 0, car: str = "own") -> dict[str, Any]:
        """One period of the charging history for the panel: bars, totals, the period before, sessions."""
        base = self.ev_consumption_base()
        flat = self._consumption_read() is not None and not self.conf.get(CONF_EV_COLD_SENSOR)
        eta = self.eta()

        def consumption(temp: float | None) -> float | None:  # kWh from the wallbox per 100 km
            return (base if flat else base * (1 + cold_factor(temp))) / eta if base and eta else None

        cur = None if self.sessions.current is None else SessionTracker.scaled(self.sessions.current)
        return rollup(self.sessions.sessions, dt_util.get_default_time_zone(), unit, offset, car,
                      current=cur, consumption=consumption, price_now=self.price_eur_kwh())

    def _sessions_payload(self) -> dict[str, Any]:
        c = self.conf
        cons = self.ev_consumption_base()
        cur = None if self.sessions.current is None else SessionTracker.scaled(self.sessions.current)
        return {
            "recent": [summary(s) for s in reversed(self.sessions.sessions[-12:])],
            "current": None if cur is None else {k: (round(v, 2) if isinstance(v, float) else v) for k, v in cur.items()
                                                 if k not in ("slots", "modes", "temp_sum", "temp_kwh")},
            "consumption": cons,
        }

    # ------------------------------------------------------------- payload
    def price_eur_kwh(self) -> float | None:
        """Current import price; an entity in ct/kWh or EUR/kWh wins, the fixed price is the fallback."""
        value = self._price_read(CONF_PRICE_ENTITY)
        return value if value is not None else float(self.conf.get(CONF_PRICE, DEFAULT_PRICE_CT)) / 100

    def price_factor(self, key: str = CONF_PRICE_ENTITY) -> float | None:
        """Factor from a price entity's unit to EUR/kWh, None if the unit is unknown."""
        st = self._state(self.conf.get(key))
        if st is None:
            return None
        return PRICE_UNITS.get(str(st.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower())

    def _price_read(self, key: str) -> float | None:
        """A price entity's value in EUR/kWh; None while it is not set, unavailable or in an unknown unit."""
        value, factor = self._number(self.conf.get(key)), self.price_factor(key)
        return None if value is None or factor is None else value * factor

    async def async_history(self) -> dict[str, Any]:
        """Timeline data, cached per hour and for a few minutes (several panels share it)."""
        now = dt_util.utcnow()
        hour = now.replace(minute=0, second=0, microsecond=0)
        async with self._history_lock:  # panel and automation may ask at the same time
            cached = self._history
            if cached and cached[0] == hour and (now - cached[1]).total_seconds() < HISTORY_TTL_S:
                return cached[2]
            result = await async_get_history(self.hass, self)
            self._history = (hour, now, result)
        # The car plan and battery outlook use the forecast: push them to open panels.
        self.async_update_listeners()
        return result

    async def async_balance(self) -> dict[str, Any]:
        """Month and year balance; a year of hourly values, so kept until there is a new hour or day."""
        now = dt_util.now()
        # The recorder has an hour ready a few minutes after it ends; the day turns at midnight.
        key = (now.date(), (dt_util.utcnow() - BALANCE_LAG).replace(minute=0, second=0, microsecond=0))
        async with self._balance_lock:  # several panels at once: added up once
            if self._balance and self._balance[0] == key:
                return self._balance[1]
            result = await async_get_balance(self.hass, self)
            self._balance = (key, result)
        self.async_update_listeners()  # the tariff tip depends on it
        return result

    def feed_in_eur_kwh(self) -> float:
        """Feed-in tariff: from its entity when that has a value, else the fixed one."""
        value = self._price_read(CONF_FEED_IN_ENTITY)
        return value if value is not None else float(self.conf.get(CONF_FEED_IN, DEFAULT_FEED_IN_CT)) / 100

    # ------------------------------------------------------------ car / battery

    @property
    def surplus_w(self) -> float | None:
        """Solar power left after the house (without the car): what a car could take now."""
        s = self.data
        if s is None or s.house is None:
            return None
        # What goes from the balcony modules straight into their storage is not there to take.
        return max(0.0, s.pv_total - s.bank_dc - (s.house - s.ev))

    def ev_target(self) -> float | None:
        """Target charge level: the cockpit's own (Auto page, its number), else the value of the setup."""
        own = (getattr(self, "sched", None) or {}).get("target")
        if own is not None:
            return float(own)
        return float(self.conf.get(CONF_EV_TARGET, DEFAULT_EV_TARGET))

    def ev_connected(self) -> bool | None:
        """Whether a car is plugged in at the wallbox; None: nothing says.

        The wallbox says it. Without it the car's own plug sensor helps: not plugged in means not at
        the wallbox either; plugged in only counts when no wallbox signal is set up at all, as the
        car may be plugged in somewhere else.
        """
        st = self._state(self.conf.get(CONF_EV_CONNECTED))
        here = None if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else plug_state(st.state, st.domain)
        if here is not None:
            return here
        car = self.car_plugged()
        if car is False or (car and not self.conf.get(CONF_EV_CONNECTED)):
            return car
        return None

    def car_plugged(self) -> bool | None:
        """The car's own plug sensor: plugged in anywhere. None without one or without a value."""
        st = self._state(self.conf.get(CONF_EV_CAR_PLUGGED))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return plug_state(st.state, st.domain)

    # ------------------------------------------------------------ the car itself

    def _soc_readings(self) -> list[Reading]:
        """Every source's charge level with the time it last changed."""
        c = self.conf
        out = []
        for eid in dict.fromkeys([c.get(CONF_EV_SOC), *(c.get(CONF_EV_SOC_MORE) or [])]):
            value, st = self._number(eid), self._state(eid)
            if value is not None and st is not None and 0 <= value <= 100:
                # The same value back after "unavailable" is the old reading, not a new one.
                seen = self._soc_seen.get(eid)
                at = seen[1] if seen is not None and abs(seen[0] - value) < 0.05 else st.last_changed
                self._soc_seen[eid] = (value, at)
                out.append(Reading(value, at, eid))
        return out

    def _ev_soc(self) -> float | None:
        """The newest reading plus what the wallbox charged since then; none while another car charges."""
        if self.sched.get("other_car"):
            self._soc_reading = None
            return None
        self._soc_reading = newest(self._soc_readings())
        self._learn_efficiency()
        value = estimate(self._soc_reading, self._energy, self.ev_capacity(), self._plugged_at, self.eta())
        return None if value is None else round(value, 1)

    @property
    def efficiency(self) -> Efficiency:
        if self._eff is None:
            self._eff = Efficiency(self.sched.get("eff"))
        return self._eff

    def _learn_efficiency(self) -> None:
        """A rise of the own car's level between two readings, against the wallbox's energy: one sample."""
        w = self.inputs.ev if self.inputs else None
        sample = self.efficiency.observe(self._soc_reading, self._eff_energy(), self.ev_capacity(), self._plugged_at,
                                         self.ev_connected(), self.phases_now(), (w or 0.0) > 100)
        if sample is not None:
            self.sched["eff"] = self.efficiency.samples
            cur = self.sessions.current
            if cur is not None:  # the loss measured during this charge, for the history
                cur["eta_kwh"] = cur.get("eta_kwh", 0.0) + sample["kwh"]
                cur["eta_w"] = cur.get("eta_w", 0.0) + sample["eta"] * sample["kwh"]
            self._store.async_delay_save(lambda: self.sched, 5)

    def _eff_energy(self) -> Energy:
        """What the wallbox gave: its own meter when it has one that counts, else the power over time."""
        return self._meter if self.conf.get(CONF_EV_ENERGY) and self._meter.points else self._energy

    def eta(self) -> float:
        """Share of the wallbox's energy that ends up as charge level: set by hand, learned, or 90 %."""
        loss = self.sched.get("loss_fixed")
        if loss is not None:
            return 1 - float(loss) / 100
        return self.efficiency.value(self.phases_now())[0]

    def eta_info(self) -> dict[str, Any]:
        """For the panel: the share now, by hand or learned, and what was learned for each number of phases."""
        eff = self.efficiency
        by = {}
        for ph in (1, 3):
            n = sum(1 for x in eff.samples if x.get("ph") == ph)
            if n:
                v, used = eff.value(ph)
                by[str(ph)] = {"eta": round(v, 3), "n": n, "own": used == n}
        return {"eta": round(self.eta(), 3), "fixed": self.sched.get("loss_fixed"), "n": len(eff.samples), "by": by,
                "phases": self.phases_now()}

    def other_hint(self) -> str | None:
        """Why another car may be on the wallbox, None when nothing points to one.

        "plug": the wallbox has a plug, but the own car says it is not plugged in, still after
        OTHER_PLUG_DELAY minutes and in a value reported since. "soc": the own car's level does not
        rise although the wallbox charged a fair amount; only with a reading taken well after
        plugging in, so a car that is slow to report is not taken for another one.
        """
        at = self._plugged_at
        if self.sched.get("other_car") or at is None or self.ev_connected() is not True:
            return None
        st = self._state(self.conf.get(CONF_EV_CAR_PLUGGED))
        if st is not None and self.car_plugged() is False:
            seen = max(st.last_updated, getattr(st, "last_reported", st.last_updated))
            if seen >= at + timedelta(minutes=OTHER_PLUG_DELAY):
                return "plug"
        r, cap = self._soc_reading, self.ev_capacity()
        if r is None or not cap or self._plug_soc is None:
            return None
        kwh = self.plug_kwh()
        if kwh < OTHER_HINT_KWH or r.at < at + timedelta(minutes=20):
            return None
        return "soc" if r.value - self._plug_soc < 0.3 * kwh * self.eta() / float(cap) * 100 else None

    def _soc_info(self) -> dict[str, Any] | None:
        r = self._soc_reading
        if r is None:
            return None
        soc = self.inputs.ev_soc if self.inputs else None
        return {"measured": r.value, "at": r.at.isoformat(), "source": r.source, "name": self.name_of(r.source),
                "estimated": soc is not None and soc - r.value >= 0.5}

    def _consumption_read(self) -> float | None:
        eid = self.conf.get(CONF_EV_CONSUMPTION_ENTITY)
        value, st = self._number(eid), self._state(eid)
        if value is None or st is None:
            return None
        read = consumption(value, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT))
        return None if read is None else round(read, 1)

    def ev_consumption_base(self) -> float:
        """kWh/100 km: from the car's sensor when it has a plausible value, else learned from drives, else the fixed number."""
        read = self._consumption_read()
        if read is not None:
            return read
        learned = self.consumption_learn.value()[0]
        return round(learned, 1) if learned is not None else float(self.conf.get(CONF_EV_CONSUMPTION, DEFAULT_EV_CONSUMPTION))

    @property
    def consumption_learn(self) -> Consumption:
        if self._cons is None:
            self._cons = Consumption(self.sched.get("cons"))
        return self._cons

    def _odometer(self) -> float | None:
        """The car's odometer in km."""
        eid = self.conf.get(CONF_EV_ODOMETER)
        value, st = self._number(eid), self._state(eid)
        if value is None or st is None:
            return None
        unit = str(st.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "km")).strip().lower()
        return value * 1.609344 if unit in ("mi", "miles") else value

    def _car_left(self) -> None:
        """Unplugged: remember the level and odometer the own car leaves with.

        Only with a real reading after which little went in, so the level is close to measured.
        """
        r, km = self._soc_reading, self._odometer()
        soc = self.inputs.ev_soc if self.inputs else None
        ok = (not self._plug_other and r is not None and soc is not None and km is not None
              and self._eff_energy().since(r.at) <= 2.0)
        self.sched["left"] = {"soc": round(soc, 1), "km": round(km, 1), "at": dt_util.utcnow().isoformat(timespec="seconds"),
                              "temp": self.temp_at()} if ok else None
        self._store.async_delay_save(lambda: self.sched, 5)

    def _learn_consumption(self) -> None:
        """Back and plugged in: the first reading since then gives the level it came back with.

        What went in between plugging in and that reading is taken off again. Waits up to three
        hours for a reading; another car marked meanwhile learns nothing.
        """
        left, at, r = self.sched.get("left"), self._plugged_at, self._soc_reading
        if not self._back or at is None:
            return
        if not left or self.sched.get("other_car") or dt_util.utcnow() - at > timedelta(hours=3):
            self._back = False
            return
        if r is None or r.at <= at:
            return
        self._back = False
        cap, e = self.ev_capacity(), self._eff_energy()
        came = r.value - (e.since(at) - e.since(r.at)) * self.eta() / float(cap) * 100 if cap else None
        temps = [t for t in (left.get("temp"), self.temp_at()) if t is not None]
        cold = cold_factor(sum(temps) / len(temps)) if temps else 0.0
        if self.consumption_learn.learn(left, came, self._odometer(), cap, cold, dt_util.utcnow()) is not None:
            self.sched["cons"] = self.consumption_learn.samples
        self.sched["left"] = None
        self._store.async_delay_save(lambda: self.sched, 5)

    def cons_info(self) -> dict[str, Any]:
        """For the panel: what was learned from the drives, and where the consumption comes from now."""
        v, n = self.consumption_learn.value()
        src = "sensor" if self._consumption_read() is not None else "learned" if v is not None else "fixed"
        return {"learned": None if v is None else round(v, 1), "n": n, "from": src, "odometer": bool(self.conf.get(CONF_EV_ODOMETER))}

    def ev_consumption(self, at: Any = None) -> float:
        """kWh/100 km at that time (now without one): more in the cold.

        A value from the car's own sensor mostly has the cold in it already: the surcharge on it
        only when chosen in the settings.
        """
        base = self.ev_consumption_base()
        if self._consumption_read() is not None and not self.conf.get(CONF_EV_COLD_SENSOR):
            return base
        return round(base * (1 + cold_factor(self.temp_at(at))), 1)

    def cold_info(self, at: Any = None) -> dict[str, Any] | None:
        """The temperature at that time and what it does to the consumption; None without a temperature."""
        temp = self.temp_at(at)
        if temp is None:
            return None
        base, cons = self.ev_consumption_base(), self.ev_consumption(at)
        return {"temp": round(temp, 1), "base": base, "cons": cons, "pct": round((cons / base - 1) * 100) if base else 0}

    def temp_at(self, at: Any = None) -> float | None:
        """Outside temperature in °C at that time: the weather's hourly forecast near it, else what it is now."""
        eid = self.conf.get(CONF_EV_WEATHER)
        st = self._state(eid)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        if at is not None and self._temps:
            near = min(self._temps, key=lambda x: abs((x[0] - at).total_seconds()))
            if abs((near[0] - at).total_seconds()) <= 2 * 3600:
                return near[1]
        if st.domain == "weather":
            value, unit = st.attributes.get("temperature"), st.attributes.get("temperature_unit")
        else:
            value, unit = st.state, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        try:
            return to_celsius(float(value), unit)
        except (TypeError, ValueError):
            return None

    async def _async_read_weather(self) -> None:
        """The weather's hourly temperatures, read every 30 minutes; nothing for a temperature sensor."""
        eid = self.conf.get(CONF_EV_WEATHER)
        st = self._state(eid)
        if not eid or st is None or st.domain != "weather":
            self._temps = []
            return
        mono = time.monotonic()
        if self._temps_read is not None and mono - self._temps_read < 1800:
            return
        self._temps_read = mono
        try:
            async with asyncio.timeout(CALL_TIMEOUT_S):
                resp = await self.hass.services.async_call(
                    "weather", "get_forecasts", {"entity_id": eid, "type": "hourly"}, blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001 - weather that fails must not stop charging
            _LOGGER.debug("Could not read the forecast of %s: %s", eid, err)
            return
        unit = st.attributes.get("temperature_unit")
        temps = []
        for f in ((resp or {}).get(eid) or {}).get("forecast") or []:
            at = dt_util.parse_datetime(str(f.get("datetime") or ""))
            try:
                temps.append((at, to_celsius(float(f["temperature"]), unit)))
            except (KeyError, TypeError, ValueError):
                continue
        self._temps = [x for x in temps if x[0] is not None]

    async def async_day_highs(self, now: Any) -> dict[Any, float]:
        """The highest temperature of today and tomorrow; a day the forecast does not cover is left out."""
        await self._async_read_weather()
        today = dt_util.as_local(now).date()
        temps = [(dt_util.as_local(at), c) for at, c in self._temps]
        for d in (today, today + timedelta(days=1)):
            day = [(at, c) for at, c in temps if at.date() == d]
            # In the afternoon the forecast only has the evening left: today keeps what was seen before.
            if day and (d == today or max(at for at, _ in day).hour >= 15):
                high = max(c for _, c in day)
                self._day_highs[d] = max(high, self._day_highs.get(d, high)) if d == today else high
        self._day_highs = {d: c for d, c in self._day_highs.items() if d >= today}
        return dict(self._day_highs) if temps else {}

    def car_limit_writable(self) -> bool:
        """The cockpit may raise the car's own limit: allowed in the settings, and a number it can set."""
        c = self.conf
        st = self._state(c.get(CONF_EV_CAR_LIMIT))
        return bool(c.get(CONF_EV_CAR_LIMIT_WRITE)) and st is not None and st.domain in ("number", "input_number")

    def _limit_want(self) -> float | None:
        """The level the cockpit charges to: full, the appointment's goal, or the target."""
        if self.sched.get("auto") and self._goal is not None:
            return self._goal
        return self.ev_target()

    async def async_care_for_car(self) -> None:
        """Every 30 s: ask the car for fresh data now and then, and raise or restore its own limit."""
        if self._car_busy or self.closing:
            return
        self._car_busy = True
        try:
            now = dt_util.utcnow()
            connected = self.ev_connected()
            if connected and self._was_connected is False:
                self._plugged_at = now
                r = self._soc_reading
                self._plug_soc = None if r is None else r.value
                self._back = bool(self.conf.get(CONF_EV_ODOMETER))
                self._plug_other = False
            if connected and self.sched.get("other_car"):
                self._plug_other = True
            if connected is False and self._was_connected and self.conf.get(CONF_EV_ODOMETER):
                self._car_left()
            if connected:
                self._learn_consumption()
            if connected is not None:
                self._was_connected = connected
            # Another car at the wallbox: the own car is not asked, its limit not raised.
            mine = connected and not self.sched.get("other_car")
            if mine:
                await self._async_refresh_car(now, connected)
            if not self.dry:  # the dry run leaves the car's own limit alone too
                await self._async_car_limit(now, mine)
            await self._async_read_calendar()
            await self._async_read_weather()
            await self._async_notify()
        finally:
            self._car_busy = False

    async def _async_read_calendar(self, force: bool = False) -> None:
        """Departures from the calendar for the next eight days, read every 15 minutes."""
        eid = self.conf.get(CONF_EV_CALENDAR)
        mono = time.monotonic()
        if not eid:
            self._calendar = []
            return
        if not force and self._calendar_read is not None and mono - self._calendar_read < 900:
            return
        self._calendar_read = mono
        start = dt_util.now()
        try:
            async with asyncio.timeout(CALL_TIMEOUT_S):
                resp = await self.hass.services.async_call(
                    "calendar", "get_events",
                    {"entity_id": eid, "start_date_time": start.isoformat(), "end_date_time": (start + timedelta(days=8)).isoformat()},
                    blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001 - a calendar that fails must not stop charging
            _LOGGER.warning("Could not read %s: %s", eid, err)
            self._calendar_fails += 1
            return
        self._calendar_fails = 0
        events = ((resp or {}).get(eid) or {}).get("events") or []
        found = calendar_departures(events, dt_util.get_default_time_zone())
        if found != self._calendar:
            self._calendar = found
            self.async_update_listeners()
            if self.sched.get("auto"):
                self.hass.async_create_task(self._async_run_schedule(), eager_start=True)

    def notice_line(self) -> str | None:
        """The plan in one short line for a small display, the same in every language: "05:00 80 %"."""
        ev = self.payload().get("ev")
        sc = (ev or {}).get("schedule") or {}
        if not ev or ev.get("connected") is not True or not sc.get("auto"):
            return None
        if sc.get("state") == "done":
            return None if ev.get("soc") is None else f"{round(ev['soc'])} % ok"
        end, soc = (sc.get("plan") or {}).get("last_end"), (sc.get("next") or {}).get("soc")
        when = dt_util.parse_datetime(end) if end else None
        if when is None or soc is None:
            return None
        return f"{dt_util.as_local(when).strftime('%H:%M')} {soc} %"

    async def _async_notify(self) -> None:
        """Send the plan's line to the notify entity when it changes, at most every ten minutes."""
        eid = self.conf.get(CONF_EV_NOTIFY)
        if not eid:
            return
        line = self.notice_line()
        mono = time.monotonic()
        if line is None or (self._notified is not None and (self._notified[0] == line or mono - self._notified[1] < 600)):
            return
        if await self._async_call("notify", "send_message", {"entity_id": eid, "message": line}):
            self._notified = (line, mono)

    async def _async_refresh_car(self, now: Any, connected: bool | None) -> None:
        eid = self.conf.get(CONF_EV_REFRESH)
        st = self._state(eid)
        if not connected or st is None or st.state == STATE_UNAVAILABLE:
            return
        last = dt_util.parse_datetime(self.sched["refreshed_at"]) if self.sched.get("refreshed_at") else None
        r = self._soc_reading
        charging = bool(self.inputs and (self.inputs.ev or 0) >= 1000)
        if not should_refresh(now, last=last, reading_at=r.at if r else None, plugged_at=self._plugged_at, charging=charging):
            return
        domain = st.domain
        service = "turn_on" if domain == "script" else "press"
        self.sched["refreshed_at"] = now.isoformat()
        await self._store.async_save(self.sched)
        await self._async_call(domain, service, {"entity_id": eid})

    async def _async_car_limit(self, now: Any, connected: bool | None) -> None:
        """Raise the car's limit to the level the cockpit charges to, and put it back afterwards.

        A value set in the car or its app since then stays: the cockpit lets go of it. The old
        value still showing is a car that has not taken the new one yet, not a change.
        """
        held, wrote = self.sched.get("restore_limit"), self.sched.get("wrote_limit")
        eid = self.conf.get(CONF_EV_CAR_LIMIT)
        st = self._state(eid)
        if not self.conf.get(CONF_EV_CAR_LIMIT_WRITE):
            if held is not None:  # switched off in the settings: forget it, the car keeps what it has
                self.sched["restore_limit"] = self.sched["wrote_limit"] = self.sched["limit_at"] = None
                await self._store.async_save(self.sched)
            return
        cur = self._number(eid)
        if st is None or cur is None or st.domain not in ("number", "input_number"):
            return  # the car's cloud or its integration is away: try again later
        step = float(st.attributes.get("step", 1)) or 1.0
        lo, hi = float(st.attributes.get("min", 0)), float(st.attributes.get("max", 100))
        last = dt_util.parse_datetime(self.sched["limit_at"]) if self.sched.get("limit_at") else None
        prev = self.sched.get("prev_limit")  # written before the last one: a slow car may still show it
        if (wrote is not None and abs(cur - wrote) >= step / 2 and (held is None or abs(cur - held) >= step / 2)
                and (prev is None or abs(cur - prev) >= step / 2)):
            self._log("car_limit_user", to=cur)
            self.sched["restore_limit"] = self.sched["wrote_limit"] = self.sched["limit_at"] = None
            await self._store.async_save(self.sched)
            self.async_update_listeners()
            return
        base = held if held is not None else cur
        want = self._limit_want() if connected else None
        value = None if want is None else max(lo, min(hi, math.ceil(want / step - 1e-9) * step))
        if value is not None and value > base + step / 2:
            if abs(cur - value) < step / 2:
                return
            # Sent already and the car is slow to show it: not again for a while.
            if wrote is not None and abs(wrote - value) < step / 2 and last is not None and now - last < timedelta(minutes=15):
                return
            if await self._async_call(st.domain, "set_value", {"entity_id": eid, "value": value}):
                if held is None:
                    self.sched["restore_limit"] = cur
                self.sched["prev_limit"] = wrote
                self.sched["wrote_limit"], self.sched["limit_at"] = value, now.isoformat()
                self._log("car_limit", to=value, frm=base)
                await self._store.async_save(self.sched)
                self.async_update_listeners()
        elif held is not None and connected is not None and (
                connected is False or not self.sched.get("auto") or self._sched_state in ("ok", "done", "none")):
            # No longer needed: unplugged, or a goal within the car's own limit. While the plan does
            # not know (no charge level for a moment, after a start) the raised limit stays.
            if abs(cur - held) >= step / 2 and not await self._async_call(st.domain, "set_value", {"entity_id": eid, "value": held}):
                return
            self._log("car_limit_back", to=held)
            self.sched["restore_limit"] = self.sched["wrote_limit"] = self.sched["limit_at"] = self.sched["prev_limit"] = None
            await self._store.async_save(self.sched)
            self.async_update_listeners()

    def _surplus_forecast(self) -> list[SurplusHour]:
        if not self._history or not self._history[2].get("hours"):
            return []
        hours = self._history[2]["hours"]
        now = next((h for h in hours if h["kind"] == "now"), None)
        out = []
        for h in hours:
            if h["kind"] == "forecast" and "surplus" in h:
                day = "today" if now and h["day"] == now["day"] else "tomorrow"
                out.append(SurplusHour(h["t"], {"day": day, "hour": h["hour"]}, h["surplus"]))
        return out

    # ------------------------------------------------------------ charging scheduler

    @property
    def own_control(self) -> bool:
        """The cockpit drives the wallbox itself: a charging current and a way to start and stop."""
        c = self.conf
        return bool(c.get(CONF_EV_POWER) and c.get(CONF_EV_CURRENT) and c.get(CONF_EV_ENABLE))

    @property
    def dry(self) -> bool:
        """Dry run: the cockpit drives nothing, it only works out and logs what it would do."""
        return bool(self.sched.get("dry_run")) and self.own_control

    def _mode_options(self) -> list[str]:
        if self.own_control:
            return list(OWN_MODES)
        st = self._state(self.conf.get(CONF_EV_MODE_ENTITY))
        return list(st.attributes.get("options", [])) if st is not None else []

    def mode_now(self) -> str | None:
        """The charge mode right now: the cockpit's own, or the mapped entity's (None: unavailable)."""
        if self.own_control:
            return self.sched.get("mode") if self.sched.get("mode") in OWN_MODES else "pv"
        st = self._state(self.conf.get(CONF_EV_MODE_ENTITY))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return st.state

    async def async_set_own_mode(self, mode: str) -> None:
        """Switch the cockpit's own charge mode by hand (panel, select entity)."""
        if mode not in OWN_MODES:
            raise ValueError(mode)
        self.sched["mode"] = mode
        self._clear_foreign()
        await self._store.async_save(self.sched)
        self.async_update_listeners()
        await self.async_drive_charger()

    def _pv_mode(self) -> str | None:
        """The mode that charges with solar only: "pv" in older evcc versions, "smart" in newer ones."""
        opts = self._mode_options()
        return next((m for m in SCHEDULE_PV_MODES if m in opts), None)

    def can_automate(self) -> bool:
        """The scheduler can only switch a mode entity that offers off, now and a solar mode."""
        opts = self._mode_options()
        return "off" in opts and "now" in opts and self._pv_mode() is not None

    def _goal_soc(self, goal: Any, unit: str, left_kwh: float | None = None, at: Any = None) -> float | None:
        """An appointment's goal as a charge level; km via capacity and consumption, kWh on top of the level now."""
        if goal is None:
            return None
        if unit == "kWh":
            soc, cap = self.inputs.ev_soc if self.inputs else None, self.ev_capacity()
            if soc is None or not cap or left_kwh is None:
                return None
            return max(0.0, min(100.0, soc + left_kwh * self.eta() / float(cap) * 100))
        if unit == "km":
            c = self.conf
            return soc_for_km(float(goal), self.ev_capacity(), self.ev_consumption(at))
        return max(0.0, min(100.0, float(goal)))

    def _schedule(self, plan: dict[str, Any], max_kw: float, min_pv_kw: float) -> dict[str, Any]:
        """Plan up to the next appointment, and what the automation would do right now."""
        sc, c = self.sched, self.conf
        now = dt_util.now()
        tz = dt_util.get_default_time_zone()
        settings = {k: sc.get(k) for k in ("week", "days", "free", "min_soc", "strategy", "hold", "prefer", "speed", "back", "price_cap", "gentle", "pv_share", "bat_help", "on_plug", "amps", "by_amount", "amount_kwh", "blind_kwh", "other_car", "blind_unit", "blind_km", "loss_fixed", "dry_run")}
        settings["choice"] = self.choice()
        out: dict[str, Any] = {
            "auto": bool(sc.get("auto")), "can_auto": self.can_automate(),
            "paused": bool(sc.get("paused_until")), "paused_until": sc.get("paused_until"), "held": sc.get("restore") is not None,
            "settings": settings, "next": None, "state": "none", "plan": None, "alts": None, "deadline": None, "now": None,
            # Whether the own tariff lists the coming hours: only then "cheapest" is a choice of its own.
            "dynamic": bool(self._history and self._history[2].get("tariff_dynamic")),
            "slow_kw": self.slow_kw(),  # "now, slowly" can be had: the smallest current, more with sun
            "log": list(reversed(sc.get("log") or [])),
            "calendar": [{"at": d["at"].isoformat(), "goal": d["goal"], "unit": d["unit"], "title": d["title"]}
                         for d in self._calendar if d["at"] > now][:30],
        }
        # "free": no departure at all until one is chosen again; the weekly plan rests meanwhile.
        appt = None if sc.get("free") else next_appointment(now, sc.get("week"), sc.get("days"), tz, self._calendar)
        soc, cap = plan.get("soc"), self.ev_capacity()
        min_soc = sc.get("min_soc")
        below_min = soc is not None and min_soc is not None and soc < min_soc
        if appt:
            # An amount in kWh counts what went in since plugging in.
            by_kwh = appt["unit"] == "kWh" and appt["goal"] is not None
            total = float(appt["goal"]) if by_kwh else None
            # Without a charge level every goal becomes such an amount: km by the consumption,
            # a level in % the amount set for this case.
            blind = soc is None and not by_kwh
            if blind:
                cons = self.ev_consumption(appt["at"])
                km = float(appt["goal"]) if appt["unit"] == "km" and appt["goal"] is not None else (
                    float(sc.get("blind_km") or 100) if sc.get("blind_unit") == "km" else None)
                # km need energy in the battery: from the wallbox that much more.
                total = km * cons / 100 / self.eta() if km is not None and cons else float(sc.get("blind_kwh") or DEFAULT_BLIND_KWH)
            left = None if total is None else max(0.0, total - self.plug_kwh())
            goal = None if blind else self._goal_soc(appt["goal"], appt["unit"], left, appt["at"])
            # The consumption on the way: at the temperature of the departure.
            cons_at = self.ev_consumption(appt["at"])
            target = goal if goal is not None or by_kwh or blind else plan.get("target")
            # Gentle: everyday dates stop at 80 %, more only for a one-off date.
            if sc.get("gentle") and appt["source"] == "week" and target is not None and target > 80:
                target = 80.0
            # The car stops at its own limit: plan, costs and times only up to there,
            # unless the cockpit raises that limit itself.
            limit = None if self.car_limit_writable() else self._number(c.get(CONF_EV_CAR_LIMIT))
            want = target
            capped = target is not None and limit is not None and 0 < limit < target
            if capped:
                target = limit
            out["next"] = {"at": appt["at"].isoformat(), "source": appt["source"], "title": appt.get("title"),
                           "goal": appt["goal"], "unit": appt["unit"],
                           "soc": None if target is None else round(target), "capped": capped, "want": None if want is None else round(want), "km": range_km(target, cap, cons_at),
                           "cold": self.cold_info(appt["at"])}
            if total is not None:
                out["next"]["left_kwh"] = round(left, 2)
                out["next"]["goal_kwh"] = round(total, 2)
                out["next"]["blind"] = blind
                if target is None:  # level unknown: the amount itself, in km
                    out["next"]["km"] = round(left * self.eta() / cons_at * 100) if cons_at else None
            out["deadline"] = appt["at"].isoformat()
            hist = self._history[2] if self._history else None
            # Without a known level an amount in kWh is planned as it is.
            # What the wallbox has to give: the level's energy plus the losses.
            need = (target - soc) / 100 * cap / self.eta() if soc is not None and target is not None and cap else left
            if need is None:
                out["state"] = "unknown"
            elif need < 0.05 or (target is not None and soc is not None and soc >= target - 0.5):
                out["state"] = "done"
            elif not hist or not hist.get("hours"):
                out["state"] = "no_forecast"
            else:
                min_kwh = max(0.0, (min_soc - soc) / 100 * cap / self.eta()) if below_min else 0.0
                price = self.price_eur_kwh()
                if price is None:  # price sensor unavailable: never plan with free power
                    known = [h["price"] for h in hist["hours"] if h.get("price") is not None]
                    price = max(known) if known else float(c.get(CONF_PRICE, DEFAULT_PRICE_CT)) / 100
                slots = slots_from_hours(hist["hours"], now, self.surplus_w, price, appt["at"])
                strategies = self.strategies()
                chosen = sc.get("strategy") if sc.get("strategy") in strategies else "cheap"
                # Without a dynamic tariff "cheapest" would chase past hourly means: solar first instead.
                if not out["dynamic"] and chosen == "cheap":
                    chosen = "sun"
                co2, grams = self._co2_for(slots)
                # "Now", slowly: the smallest current all the time (more with sun is a bonus, not planned).
                slow_kw = self.slow_kw()

                def build(sl: list[Any]) -> dict[str, Any]:
                    ps = {s: charge_schedule(
                        slots=sl, need_kwh=need, max_kw=max_kw, min_pv_kw=min_pv_kw, feed_in=self.feed_in_eur_kwh(),
                        min_kwh=min_kwh, strategy=s, gentle=bool(sc.get("gentle")) and target is not None and target > 80, co2=co2, co2_grams=grams,
                    ) for s in strategies}
                    if slow_kw is not None:
                        ps["slow"] = charge_schedule(
                            slots=sl, need_kwh=need, max_kw=slow_kw, min_pv_kw=min(min_pv_kw, slow_kw), feed_in=self.feed_in_eur_kwh(),
                            min_kwh=min_kwh, strategy="now", co2=co2, co2_grams=grams)
                    return ps

                def pick(ps: dict[str, Any]) -> str:
                    # Slowly only while it makes it in time: else it charges at full power, as planned.
                    return "slow" if chosen == "now" and sc.get("speed") == "slow" and "slow" in ps and ps["slow"]["feasible"] else chosen

                plans = build(slots)
                # Tight: planned sun that may not come could not be made up afterwards. Then the plan
                # counts only on what a poor day brings, so it is ready even under clouds.
                share, days = self.cautious_share()
                key = pick(plans)
                risk = sun_at_risk(plans[key], slow_kw if key == "slow" else max_kw, slots, share)
                if risk >= 0.5:
                    plans = build(cautious_slots(slots, share))
                    out["cautious"] = {"share": share, "days": days, "risk_kwh": risk}
                chosen = pick(plans)
                out["plan"] = plans[chosen]
                # Every strategy in short, so the page can show what each choice would mean.
                out["alts"] = {s: plan_summary(p) for s, p in plans.items()}
                out["state"] = "ok"
        out["now"] = self._want(out, below_min)
        self._last_why = out["now"]["why"]
        self._sched_state = out["state"]
        return out

    def cautious_share(self) -> tuple[float, int]:
        """How much of the forecast a poor day still brings (learned from the own roof), and from how many days."""
        return cautious(self.forecast_log.rows, dt_util.utcnow(), dt_util.get_default_time_zone())

    def strategies(self) -> tuple[str, ...]:
        """The ways to charge on offer: "green" too when a sensor tells how clean grid power is."""
        return (*STRATEGIES, GREEN) if self.conf.get(CONF_EV_CO2) else STRATEGIES

    def _co2_for(self, slots: list[Any]) -> tuple[list[float | None] | None, bool]:
        """CO2 of grid power for each slot (lower is cleaner), and whether in g/kWh."""
        eid = self.conf.get(CONF_EV_CO2)
        if not eid:
            return None, False
        hours, grams = hourly_co2(self._state(eid))
        if not hours:
            return None, False
        return [hours.get(dt_util.as_utc(s.t).replace(minute=0, second=0, microsecond=0)) for s in slots], grams

    def slow_kw(self) -> float | None:
        """Power of "now, slowly": the smallest current, on one phase when the wallbox can switch.

        None when the wallbox has no such mode ("minpv": the smallest current, more with sun).
        """
        if "minpv" not in self._mode_options():
            return None
        c = self.conf
        amps = float((self.amp_range() or (6, 16))[0])
        phases = 1 if c.get(CONF_EV_PHASE_SWITCH) else int(c.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))
        return round(max(6.0, amps) * 230 * phases / 1000, 1)

    def _want(self, sched: dict[str, Any], below_min: bool) -> dict[str, str]:
        """The mode for this hour and why: "off", "pv" (solar only), "minpv" or "now"."""
        out = self._want_mode(sched, below_min)
        # "Now, slowly": the smallest current and more with sun, unless time runs short.
        in_time = sched["state"] != "ok" or bool(((sched.get("alts") or {}).get("slow") or {}).get("feasible"))
        if (out["mode"] == "now" and out["why"] in ("plan", "strategy") and self.sched.get("strategy") == "now"
                and self.sched.get("speed") == "slow" and self.slow_kw() is not None and in_time):
            return {"mode": "minpv", "why": out["why"]}
        return out

    def _want_mode(self, sched: dict[str, Any], below_min: bool) -> dict[str, str]:
        sc = self.sched
        if sc.get("hold"):  # "Off" chosen: stays off until another way to charge is chosen
            return {"mode": "off", "why": "hold"}
        if below_min:
            return {"mode": "now", "why": "min"}
        # At or below the price limit the car always charges, with a departure too and past its goal.
        cap_eur, price = sc.get("price_cap"), self.price_eur_kwh()
        cheap = cap_eur is not None and price is not None and price <= cap_eur
        if sched["state"] == "ok" and sched["plan"]["slots"]:
            # Short of time: charge now. Back to the plan only with time to spare, or it flips at the edge.
            if not sched["plan"]["feasible"] or (self._last_why == "short" and not self._spare(sched)):
                return {"mode": "now", "why": "short"}
            mode = sched["plan"]["slots"][0]["mode"]
            if cheap and mode != "now":
                return {"mode": "now", "why": "cheap"}
            return {"mode": mode, "why": "plan"}
        if cheap:
            return {"mode": "now", "why": "cheap"}
        if sched["state"] == "done":
            return {"mode": "pv", "why": "done"}
        if sc.get("strategy") == "now":
            return {"mode": "now", "why": "strategy"}
        return {"mode": "pv", "why": "sun"}

    @staticmethod
    def _spare(sched: dict[str, Any]) -> bool:
        """The plan is done SPARE_MIN minutes or more before the departure."""
        end = dt_util.parse_datetime(sched["plan"].get("last_end") or "")
        at = dt_util.parse_datetime((sched.get("next") or {}).get("at") or "")
        return end is not None and at is not None and at - end >= timedelta(minutes=SPARE_MIN)

    def _set_once(self, once: dict[str, Any]) -> None:
        """A one-off date and time, as before: it replaces the weekly entry of its day."""
        at = dt_util.parse_datetime(once.get("at") or "") if isinstance(once.get("at"), str) else None
        if at is None:
            return
        at = dt_util.as_local(at)
        days = dict(self.sched.get("days") or {})
        days[at.date().isoformat()] = {"t": at.strftime("%H:%M"), "goal": once.get("goal"), "unit": once.get("unit") or "%"}
        self.sched["days"] = days

    async def async_set_target_level(self, value: float) -> None:
        """Set the target level as the panel's bar does."""
        await self.async_set_schedule({"target": float(value)})

    async def async_set_schedule(self, change: dict[str, Any]) -> None:
        """Store what the user chose. Turning the automation off hands mode and target back."""
        was_auto = bool(self.sched.get("auto"))
        # A tile, or "take over again": the user wants the cockpit to drive the wallbox again.
        if change.pop("take_over", False) or any(k in change for k in ("auto", "strategy", "hold", "choice", "prefer", "speed")):
            self._clear_foreign()
        if "auto" in change and bool(change["auto"]) != was_auto:
            self._log("on" if change["auto"] else "off")
            if change["auto"]:
                self.sched["release_pending"] = None  # in charge again, nothing to hand back
        if "once" in change:  # a date and time: the day of it differs from the week
            if change["once"] is None:
                self.sched["days"] = {}
            else:
                self._set_once(change["once"])
        if "day" in change:
            days = dict(self.sched.get("days") or {})
            if change["day"]["entry"] is None:
                days.pop(change["day"]["date"], None)
            else:
                days[change["day"]["date"]] = change["day"]["entry"]
            self.sched["days"] = days
        if "other_car" in change and bool(change["other_car"]) != bool(self.sched.get("other_car")):
            self._log("other_car", on=bool(change["other_car"]))
        if "dry_run" in change and bool(change["dry_run"]) != bool(self.sched.get("dry_run")):
            self._set_dry(bool(change.pop("dry_run")))
        for k in ("auto", "week", "free", "min_soc", "target", "price_cap", "gentle", "speed", "pv_share", "bat_help", "on_plug",
                  "amps", "by_amount", "amount_kwh", "blind_kwh", "other_car", "blind_unit", "blind_km", "loss_fixed"):
            if k in change:
                self.sched[k] = change[k]
        # How to charge. "strategy" and "hold" as before: a priority is "smart" with it, "now" is "now".
        choice = change.get("choice")
        if change.get("prefer") in self.prefers():
            self.sched["prefer"] = change["prefer"]
            choice = choice or (self.choice() if self.choice() in ("smart", "single") else "smart")
        if "strategy" in change:
            if change["strategy"] == "now":
                choice = choice or "now"
            else:
                self.sched["prefer"] = change["strategy"]
                choice = choice or (self.choice() if self.choice() in ("smart", "single") else "smart")
        if change.get("hold") is True:
            choice = "off"
        elif change.get("hold") is False and choice is None and self.choice() == "off":
            choice = "smart"
        if choice is not None:
            self._apply_choice(choice)
        # Choosing a departure ends "no departure".
        if "free" not in change and (change.get("once") or change.get("week") or ((change.get("day") or {}).get("entry") or {}).get("t")):
            self.sched["free"] = False
        if self.sched.get("strategy") not in self.strategies():
            self.sched["strategy"] = "cheap"
        if self.sched.get("prefer") not in self.prefers():
            self.sched["prefer"] = "cheap"
        self.sched["paused_until"] = None
        self._sched_hour = None  # a choice of the user acts right away, not after the hourly limit
        if was_auto and not self.sched["auto"]:
            await self._async_release_mode("off")
        await self._store.async_save(self.sched)
        await self.async_refresh()
        if self.sched["auto"]:
            await self._async_run_schedule()

    @callback
    def _log(self, kind: str, **data: Any) -> None:
        """Remember a decision of the automation, so the panel can say why it did what it did."""
        log = list(self.sched.get("log") or [])
        if self.dry and not kind.startswith("dry"):
            data["dry"] = True  # decided in the dry run: nothing was switched
        log.append({"at": dt_util.utcnow().isoformat(timespec="seconds"), "k": kind,
                    **{k: v for k, v in data.items() if v is not None}})
        self.sched["log"] = log[-SCHEDULE_LOG_SIZE:]

    async def _async_set_mode(self, mode: str, why: str | None = None, user: bool = False) -> bool:
        entity_id = self.conf.get(CONF_EV_MODE_ENTITY)
        before = self.mode_now()
        try:
            if self.own_control:
                self.sched["mode"] = mode
            else:
                await self.hass.services.async_call("select", "select_option", {"entity_id": entity_id, "option": mode}, blocking=True)
        except Exception as err:  # noqa: BLE001 - a failing wallbox integration must not break the cockpit
            _LOGGER.warning("Could not switch %s to %s: %s", entity_id, mode, err)
            self._log("fail", to=mode, error=str(err)[:120])
            await self._store.async_save(self.sched)
            return False
        if why is not None:
            soc = self.inputs.ev_soc if self.inputs else None
            self._log("mode", to=mode, frm=before, why=why, user=user or None, soc=None if soc is None else round(soc),
                      price=None if self.price_eur_kwh() is None else round(self.price_eur_kwh() * 100, 1))
        self.sched["last_set"] = mode
        self._sched_hour = dt_util.now().replace(minute=0, second=0, microsecond=0)
        self._sched_wrote = time.monotonic()
        await self._store.async_save(self.sched)
        if self.own_control:
            await self.async_drive_charger()
        return True

    async def _async_release_mode(self, why: str) -> None:
        """Give the charge mode back to what it was before the scheduler took over.

        An entity that is unavailable right now, or a call that fails, keeps what is to be put
        back: the tick tries again until it worked (or the automation is in charge again).
        """
        restore, last = self.sched.get("restore"), self.sched.get("last_set")
        cur = self.mode_now()
        self._goal = None
        mode, pending = None, False
        if restore and last is not None and cur is None:
            pending = True
        # Only touch it if it is still the scheduler's own setting.
        elif restore and cur == last and restore in self._mode_options() and restore != cur:
            if await self._async_set_mode(restore):
                mode = restore
            else:
                pending = True
        if not pending:
            self.sched["restore"] = self.sched["last_set"] = None
        if pending:
            if not self.sched.get("release_pending"):
                self._log("wait", why=why)
            self.sched["release_pending"] = why
        else:
            self.sched["release_pending"] = None
        if mode is not None or not pending:
            self._log("release", why=why, mode=mode)
        await self._store.async_save(self.sched)

    async def _async_retry_release(self) -> None:
        """Hand back what could not be handed back before (the automation is off by now)."""
        why = self.sched.get("release_pending")
        if self._sched_busy or self.closing or not why or self.sched.get("auto"):
            return
        self._sched_busy = True
        try:
            await self._async_release_mode(why)
            self.async_update_listeners()
        finally:
            self._sched_busy = False

    async def _async_run_schedule(self) -> None:
        """Switch the charge mode to what the plan wants for the current hour.

        Rules that keep it harmless: only with the automation on and a mode entity that offers
        off, pv and now; never while the car is unplugged; one change per hour; and a mode
        changed by hand (or by evcc) pauses it until the plan's deadline.
        """
        if self._sched_busy or self.closing or not self.sched.get("auto"):
            return
        self._sched_busy = True
        try:
            await self.async_history()  # the forecast also feeds the plan when no panel is open
            if self.data is None:
                return
            cur = self.mode_now()
            if cur is None or not self.can_automate():
                return
            now = dt_util.now()
            paused = dt_util.parse_datetime(self.sched["paused_until"]) if self.sched.get("paused_until") else None
            if paused is not None:
                if now < paused:
                    return
                self.sched["paused_until"] = None
                self._log("resume")
                await self._store.async_save(self.sched)
            # A date that differed from the week is dropped the day after (in Home Assistant's time zone).
            today = dt_util.as_local(now).date().isoformat()
            days = self.sched.get("days") or {}
            gone = sorted(k for k in days if k < today)
            if gone:
                for k in gone:
                    if days[k].get("t"):
                        self._log("expired", at=f"{k}T{days[k]['t']}")
                self.sched["days"] = {k: v for k, v in days.items() if k >= today}
                await self._store.async_save(self.sched)
            ev = self._ev_payload()
            sched = ev["schedule"] if ev else None
            if sched is None or self.ev_connected() is False or sched["now"] is None:
                if self.sched.get("restore") is not None:
                    await self._async_release_mode("unplugged" if self.ev_connected() is False else "nothing")
                    self.async_update_listeners()
                return
            # Changed from outside since the scheduler's last write: the user is in charge now.
            # Right after its own write the wallbox may still report the old value.
            moved = self.sched.get("last_set") is not None and cur != self.sched["last_set"]
            if moved and self._sched_wrote is not None and time.monotonic() - self._sched_wrote < 120:
                return
            if moved:
                until = dt_util.parse_datetime(sched["deadline"]) if sched["deadline"] else now + timedelta(hours=12)
                self._goal = None
                self._log("pause", what="mode", to=cur, until=until.isoformat())
                self.sched["paused_until"] = until.isoformat()
                self.sched["last_set"] = self.sched["restore"] = None
                await self._store.async_save(self.sched)
                self.async_update_listeners()
                return
            # The appointment's goal is what the car charges to while the plan is in charge.
            goal = (sched.get("next") or {}).get("soc")
            self._goal = float(goal) if sched["state"] == "ok" and goal is not None else None
            # "Smart once" ends at its goal: from then on the car does not charge.
            soc, limit = self.inputs.ev_soc if self.inputs else None, goal if goal is not None else self.ev_target()
            left = (sched.get("next") or {}).get("left_kwh")
            reached = (soc is not None and limit is not None and soc >= limit - 0.5) or (soc is None and left is not None and left < 0.05)
            if self.choice() == "single" and sched["now"]["why"] not in ("min", "cheap") and reached:
                self._end_this_charge("single", "goal")
                await self._store.async_save(self.sched)
                self.async_update_listeners()
                sched["now"] = {"mode": "off", "why": "hold"}
            want = sched["now"]["mode"]
            if want == "pv":
                want = self._pv_mode() or want
            hour = now.replace(minute=0, second=0, microsecond=0)
            if want == cur:
                self.sched["last_set"] = want
                return
            if self.sched.get("last_set") is not None and self._sched_hour == hour and sched["now"]["why"] not in ("min", "short"):
                return  # one change per hour: no flapping when the forecast shifts
            if (self._sched_hour is not None and self._sched_wrote is not None and sched["now"]["why"] not in ("min", "short")
                    and time.monotonic() - self._sched_wrote < MIN_SWITCH_S):
                return  # not again within minutes of its own switch; a choice of the user acts right away
            if self.sched.get("restore") is None:
                self.sched["restore"] = cur if cur in self._mode_options() else self._pv_mode()
                await self._store.async_save(self.sched)
            # Right after a choice of the user (the hourly limit is lifted): the switch follows that choice.
            if await self._async_set_mode(want, sched["now"]["why"], user=self._sched_hour is None):
                self.async_update_listeners()
        finally:
            self._sched_busy = False
            if self.data is not None:
                self._sched_ran = True  # the plan's goal is known (or there is none): the start grace ends

    # ------------------------------------------------------------ own wallbox control

    def _charge_limit(self) -> float | None:
        """The level at which charging stops: the appointment's goal while the plan is in charge."""
        if self.sched.get("auto") and self._last_why == "cheap" and not self.sched.get("paused_until"):
            return 100.0  # under the price limit: up to the car's own limit
        if self.sched.get("auto") and self._goal is not None:
            return self._goal
        return self.ev_target()

    def _enabled_state(self) -> bool | None:
        """What the wallbox itself says about being allowed to charge; None: nothing set, or unreadable."""
        st = self._state(self.conf.get(CONF_EV_ENABLED_STATE))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return on_off(st.state)

    def _charger_is_on(self) -> bool | None:
        """The wallbox's own enable state if set; a switch says itself; behind buttons only what the cockpit sent last is known."""
        if self.conf.get(CONF_EV_ENABLED_STATE):
            got = self._enabled_state()
            return got if got is not None else self._charger_on
        st = self._state(self.conf.get(CONF_EV_ENABLE))
        if st is not None and st.domain in ("switch", "input_boolean"):
            return None if st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else st.state == "on"
        return self._charger_on

    async def _async_call(self, domain: str, service: str, data: dict[str, Any]) -> bool:
        try:
            async with asyncio.timeout(CALL_TIMEOUT_S):  # a cloud that hangs must not hold the cockpit
                await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - a failing wallbox integration must not break the cockpit
            _LOGGER.warning("Could not call %s.%s for %s: %s", domain, service, data.get("entity_id"), err)
            return False
        return True

    async def _async_switch_charger(self, on: bool) -> bool:
        eid = self.conf[CONF_EV_ENABLE]
        domain = eid.split(".", 1)[0]
        if domain in ("switch", "input_boolean"):
            return await self._async_call(domain, "turn_on" if on else "turn_off", {"entity_id": eid})
        if not on:  # a start button comes with a stop button
            eid = self.conf.get(CONF_EV_DISABLE)
            if not eid:
                return False
            domain = eid.split(".", 1)[0]
        return await self._async_call(domain, "press", {"entity_id": eid})

    @callback
    def amp_range(self) -> tuple[int, int] | None:
        """Smallest and largest charging current: what the current entity allows, narrowed by the settings."""
        r = self.amp_limits()
        return None if r is None else (r[0], max(r))

    def amp_limits(self) -> tuple[int, int] | None:
        """The same as the settings and the wallbox say it: the first above the second leaves no current."""
        st = self._state(self.conf.get(CONF_EV_CURRENT))
        if st is None:
            return None
        lo, hi = math.ceil(float(st.attributes.get("min", 6))), math.floor(float(st.attributes.get("max", 16)))
        if self.conf.get(CONF_EV_MIN_CURRENT):
            lo = max(lo, math.ceil(float(self.conf[CONF_EV_MIN_CURRENT])))
        if self.conf.get(CONF_EV_MAX_CURRENT):
            hi = min(hi, math.floor(float(self.conf[CONF_EV_MAX_CURRENT])))
        return lo, hi

    def no_current_fits(self) -> bool:
        r = self.amp_limits()
        return r is not None and r[0] > r[1]

    def _kw_limit(self) -> float | None:
        """The old charging power setting, while no largest current replaces it."""
        c = self.conf
        return None if c.get(CONF_EV_MAX_CURRENT) or not c.get(CONF_EV_MAX_KW) else float(c[CONF_EV_MAX_KW])

    def _wired_phases(self) -> int:
        """Phases the car can charge on at most: three with a phase switch, else the setting."""
        return 3 if self.conf.get(CONF_EV_PHASE_SWITCH) else int(self.conf.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))

    def ev_max_kw(self) -> float:
        """Highest charging power: from the current range with own control, else the setting."""
        r = self.amp_range() if self.own_control else None
        if r is None:
            return float(self.conf.get(CONF_EV_MAX_KW, DEFAULT_EV_MAX_KW))
        ph = self._wired_phases()
        return round(max_amps(r[1], ph, self._kw_limit()) * VOLTS * ph / 1000, 2)

    def ev_min_pv_kw(self) -> float:
        """Surplus from which solar charging works: the sun's share of the smallest current, on one phase with a switch."""
        r = self.amp_range() if self.own_control else None
        if r is None:
            return float(self.conf.get(CONF_EV_MIN_PV_KW, DEFAULT_EV_MIN_PV_KW))
        ph = 1 if self.conf.get(CONF_EV_PHASE_SWITCH) else self._wired_phases()
        return round(r[0] * VOLTS * ph / 1000 * self.pv_share(), 2)

    def pv_share(self) -> float:
        return max(0.25, min(1.0, float(self.sched.get("pv_share") or 100) / 100))

    def battery_helps(self) -> bool:
        """The home battery may give the car its charge: set, and full enough."""
        th, soc = self.sched.get("bat_help"), self.inputs.battery_soc if self.inputs else None
        return th is not None and soc is not None and soc >= float(th)

    def bank_helps(self) -> bool:
        """The same for the balcony storage, by its own charge level."""
        th, soc = self.sched.get("bat_help"), self.inputs.bank_soc if self.inputs else None
        return th is not None and soc is not None and soc >= float(th)

    def phases_now(self) -> int:
        """The phases the wallbox charges on: what the phase switch says, else the setting."""
        c = self.conf
        fixed = int(c.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))
        st = self._state(c.get(CONF_EV_PHASE_SWITCH))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return fixed
        if st.domain in ("switch", "input_boolean"):
            return 3 if st.state == "on" else 1
        return _phase_count(st.state) or fixed

    async def _async_set_phases(self, phases: int) -> bool:
        eid = self.conf[CONF_EV_PHASE_SWITCH]
        st = self._state(eid)
        if st is None:
            return False
        if st.domain in ("switch", "input_boolean"):
            return await self._async_call(st.domain, "turn_on" if phases == 3 else "turn_off", {"entity_id": eid})
        if st.domain in ("select", "input_select"):
            option = next((o for o in st.attributes.get("options", []) if _phase_count(str(o)) == phases), None)
            if option is None:
                return False
            return await self._async_call(st.domain, "select_option", {"entity_id": eid, "option": option})
        return await self._async_call(st.domain, "set_value", {"entity_id": eid, "value": phases})

    async def _async_drive_phases(self, now: float, mode: str, avail: float | None, is_on: bool | None, min_a: int) -> bool:
        """Switch between one and three phases when the sun asks for it; True: not now, wait.

        A wallbox switches phases only while it does not charge: stop first, switch once the
        car takes nothing, then the next run starts on the new phases.
        """
        if any(t is not None and now < t for t in (self._phase_stuck, self._phase_hold)):
            return False  # the switch did not take: charge on the phases there are
        cur = self.phases_now()
        want = self._charger.phases(mode=mode, now=now, avail_w=avail, current=cur, min_a=min_a)
        if want == cur:
            self._phase_sent, self._phase_tries, self._phase_wait = None, 0, None
            return False
        if self._phase_sent is not None and self._phase_sent[0] == want:
            if now - self._phase_sent[1] < SETTLE_S:
                return True  # sent: the wallbox has not shown it yet
            self._phase_sent = None  # sent and not shown: that try failed
            if self._phase_failed(now, want, cur):
                return False
        power = self.inputs.ev if self.inputs is not None else None
        if power is None:
            self._phase_wait = None
            return False  # without a reading a standstill cannot be seen: charge on as it is
        if is_on is not False:
            stopped = await self._async_switch_charger(False)
            if stopped:
                self._charger_on = False
                self._watch.sent_on(now, False)
            if not stopped or self._charger_is_on() is not False:
                return self._phase_waits(now, want, cur)  # until the wallbox says it stopped
        if power > 100:
            return self._phase_waits(now, want, cur)  # still drawing: switch once it stopped
        self._phase_wait = None
        if await self._async_set_phases(want):
            self._phase_sent = (want, now)
            self._charger.switched(now)
            self._log("phases", to=want, frm=cur)
            await self._store.async_save(self.sched)
            self.async_update_listeners()
        elif self._phase_failed(now, want, cur):
            return False
        return True

    def _forget_amps(self) -> None:
        self._amps_over, self._amps_failed, self._amps_tries = False, 0, (0, 0)
        self._amps_over_since = self._amps_paused = None
        self._amps_wanted = []

    def _phase_waits(self, now: float, want: int, cur: int) -> bool:
        """The charge has not stopped yet. True: go on waiting; False: given up for an hour."""
        if self._phase_wait is None:
            self._phase_wait = now
        if now - self._phase_wait < PHASE_STOP_S:
            return True
        self._phase_wait, self._phase_hold = None, now + 3600
        self._log("phases_nostop", to=want, frm=cur)
        self.async_update_listeners()
        return False

    def _phase_failed(self, now: float, want: int, cur: int) -> bool:
        """One more switch that did not take; after PHASE_TRIES give up for an hour. True: given up."""
        self._phase_tries += 1
        if self._phase_tries < PHASE_TRIES:
            return False
        self._phase_tries, self._phase_stuck = 0, now + 3600
        self._log("phases_failed", to=want, frm=cur)
        self.async_update_listeners()
        return True

    def _clear_foreign(self) -> None:
        """The cockpit drives the wallbox again: everything is sent anew on the next run."""
        if not self.sched.get("foreign"):
            return
        self._log("take_over")
        self.sched["foreign"] = None
        self._watch.reset()
        self._charger.reset()
        self._charger_on = None

    def fallback_now(self) -> str:
        """What the wallbox would be left with if the cockpit stopped driving it now."""
        what = fallback(self.conf.get(CONF_EV_ON_STOP, DEFAULT_EV_ON_STOP), self.mode_now())
        return "stop" if what == "min" and self.no_current_fits() else what

    async def _on_ha_stop(self, _event: Event) -> None:
        await self.async_bank_let_go("ha_stop")
        await self.async_let_go("ha_stop")

    async def async_release_replaced(self, new: dict[str, Any]) -> list[str]:
        """The settings are about to name other control entities: hand the devices mapped so far
        back first, and forget what was kept about them. Returns those that could not be reached:
        "wallbox", "bank".

        Called before the entry is updated; the reload that follows starts with the new ones.
        """
        old, sc, lost = self.conf, self.sched, []

        def changed(*keys: str) -> bool:
            return any(old.get(k) != new.get(k) for k in keys)

        def gone(entity_id: str | None) -> bool:
            st = self._state(entity_id)
            return st is None or st.state == STATE_UNAVAILABLE  # a call on such an entity does nothing

        if self.own_control and (changed(CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_DISABLE) or not new.get(CONF_EV_POWER)):
            if not self.dry and not sc.get("foreign"):
                what = self.fallback_now()
                # Behind two buttons the stop button does the stopping.
                buttons = str(old.get(CONF_EV_ENABLE)).split(".", 1)[0] in ("button", "input_button")
                needed = {"stop": CONF_EV_DISABLE if buttons else CONF_EV_ENABLE, "min": CONF_EV_CURRENT}.get(what)
                unreachable = needed is not None and gone(old.get(needed))
                if not await self.async_let_go("replaced") or unreachable:
                    lost.append("wallbox")
            sc["foreign"] = None
        elif self.own_control and changed(CONF_EV_FAILSAFE):
            await self._async_failsafe((0, 0), force=True)  # the script that is no longer named
        if old.get(CONF_BALCONY_MODE) and (
            changed(CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE) or (bank_power(old) and not bank_power(new))
        ):
            if (sc.get("bank_on") and not sc.get("bank_foreign")) or sc.get("bank_release"):
                self._bank_let_go = True  # no tick may take it over again
                async with self._bank_lock:
                    # A mode still on its way may arrive after this: say so.
                    if gone(old.get(CONF_BALCONY_MODE)) or not await self._async_bank_release() or self.sched.get("bank_mode_sent"):
                        lost.append("bank")
            sc.update(bank_on=False, bank_foreign=None, bank_release=False, bank_prior=None, bank_fallback=None,
                      bank_mode_sent=None)
            self._bank_reset()
        await self._store.async_save(sc)
        return lost

    async def async_let_go(self, why: str, unloaded: bool = False) -> bool:
        """The cockpit stops driving the wallbox (Home Assistant stops, the entry is disabled or
        removed): leave it as the settings say. A reload after saving the settings does not come here,
        so a charge goes on without a pause.

        Someone else in charge (foreign): untouched. Every call is given up after CALL_TIMEOUT_S.
        unloaded: the entry is already unloaded (it is being removed), so "closing" is set already.
        False: the wallbox did not take what it was to be left with.
        """
        if not self.own_control or self.dry or self._let_go or (self.closing and not unloaded) or self.sched.get("foreign"):
            return True
        self._let_go = True  # once: a disabled entry that is removed later is not touched again
        self.closing = True  # no tick may switch it back on meanwhile
        async with self._drive_lock:  # one under way finishes first, and what follows has the last word
            return await self._async_leave_wallbox(why)

    async def _async_leave_wallbox(self, why: str) -> bool:
        c = self.conf
        what = self.fallback_now()
        done = True
        if what == "min":
            st = self._state(c[CONF_EV_CURRENT])
            lo = (self.amp_range() or (6, 16))[0]
            if st is not None and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN) and self._number(c[CONF_EV_CURRENT]) != lo:
                done = await self._async_call(st.domain, "set_value", {"entity_id": c[CONF_EV_CURRENT], "value": lo})
        elif what == "stop" and self._charger_is_on() is not False:
            done = await self._async_switch_charger(False)
            if done:
                self._charger_on = False
        if c.get(CONF_EV_FAILSAFE) and what == "keep":
            # Left as it is: the wallbox must not fall back on its own once the cockpit is quiet.
            await self._async_failsafe((0, 0), force=True)
        self._log("let_go", why=why, to=what, failed=None if done else True)
        await self._store.async_save(self.sched)
        return done

    async def _async_failsafe(self, want: tuple[int, int], force: bool = False) -> None:
        """Hand the wallbox's own failsafe (timeout, current) to the script when it changed.

        A script that failed is tried again after ten minutes, so a broken one does not flood the log.
        """
        eid = self.conf.get(CONF_EV_FAILSAFE)
        if not eid or not eid.startswith("script.") or want == self._failsafe:
            return
        mono = time.monotonic()
        if not force and self._failsafe_try is not None and mono - self._failsafe_try < 600:
            return
        data = {"entity_id": eid, "variables": {"timeout": want[0], "current": want[1]}}
        if await self._async_call("script", "turn_on", data):
            self._failsafe, self._failsafe_try = want, None
        else:
            self._failsafe, self._failsafe_try = None, mono

    def _settling(self, now: float) -> bool:
        """Right after a start: the plan's goal is not known yet, so a running charge must not stop."""
        return bool(self.sched.get("auto")) and not self._sched_ran and now - self._started < START_GRACE_S

    async def _async_foreign(self, what: str) -> None:
        """Someone else switched the wallbox: note it and keep out until the user hands it back."""
        self.sched["foreign"] = {"what": what, "at": dt_util.utcnow().isoformat(timespec="seconds")}
        self._log("foreign", what=what)
        self.events.add(dt_util.utcnow(), "ev_foreign", name=self.name_of(self.conf[CONF_EV_POWER]), what=what)
        self._charger.reset()
        await self._store.async_save(self.sched)
        self.async_update_listeners()

    @callback
    def _sync_issues(self) -> None:
        """Lasting problems with the car and the wallbox as notes in the repairs."""
        if self.closing or not self.conf.get(CONF_EV_POWER):
            return
        c = self.conf
        ids = [c.get(CONF_EV_POWER)]
        if self.own_control:
            ids += [c.get(CONF_EV_ENABLE), c.get(CONF_EV_CURRENT)]
        away = [eid for eid in dict.fromkeys(ids) if eid and ((st := self._state(eid)) is None or st.state == STATE_UNAVAILABLE)]
        r = self._soc_reading
        want = repairs.wanted(
            now=dt_util.utcnow(), since=self._issues_since, wallbox_away=away,
            fault=self.wallbox_fault() if self.own_control else None, connected=self.ev_connected(),
            soc_configured=bool(c.get(CONF_EV_SOC)), soc_at=r.at if r else None,
            soc_name=self.name_of(r.source if r else c.get(CONF_EV_SOC)) if c.get(CONF_EV_SOC) else None,
            phases_stuck=self._phase_stuck is not None and time.monotonic() < self._phase_stuck,
            calendar_fails=self._calendar_fails, calendar=c.get(CONF_EV_CALENDAR),
        )
        repairs.sync(self.hass, self.config_entry.entry_id, want, self._issues)

    @callback
    def _set_stalled(self, stalled: bool) -> None:
        if stalled == self._stalled:
            return
        self._stalled = stalled
        if stalled:
            self.events.add(dt_util.utcnow(), "ev_stalled", name=self.name_of(self.conf[CONF_EV_POWER]))
        self.async_update_listeners()

    @callback
    def _set_cmd_fail(self, what: str | None) -> None:
        if what != self._cmd_fail:
            self._cmd_fail = what
            self.async_update_listeners()

    def wallbox_fault(self) -> dict[str, Any] | None:
        """The fault the wallbox reports: a binary sensor that is on, or an error code other than 0."""
        return self._fault_of(self.conf.get(CONF_EV_FAULT))

    def _fault_of(self, entity_id: str | None) -> dict[str, Any] | None:
        st = self._state(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        if st.domain == "binary_sensor":
            bad = st.state == "on"
        else:
            try:
                bad = float(st.state) != 0
            except ValueError:
                bad = st.state.strip().lower() not in FAULT_OK
        return {"id": st.entity_id, "name": self.name_of(st.entity_id), "state": st.state} if bad else None

    def _temperature(self, entity_id: str | None) -> dict[str, Any] | None:
        """A temperature with the unit its sensor reports it in."""
        value = self._number(entity_id)
        if value is None:
            return None
        return {"value": value, "unit": self._state(entity_id).attributes.get(ATTR_UNIT_OF_MEASUREMENT)}

    def _pv_extra(self, pv_id: str) -> dict[str, Any]:
        """Status, fault, rated power and strings of one PV system, as far as they are set."""
        extra = (self.conf.get(CONF_PV_EXTRAS) or {}).get(pv_id) or {}
        st = self._state(extra.get("status"))
        return {
            "status": None if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else st.state,
            "fault": self._fault_of(extra.get("fault")),
            "peak_kw": extra.get("peak_kw"),
            "strings": [{"id": e, "name": self.label_of(e), "w": self._watts(e)} for e in extra.get("strings") or []],
        }

    def wallbox_status(self) -> dict[str, Any] | None:
        st = self._state(self.conf.get(CONF_EV_STATUS))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return {"id": st.entity_id, "name": self.name_of(st.entity_id), "state": st.state}

    @callback
    def _note_fault(self) -> None:
        """A fault that appears is an event once; it may come back only after it was gone."""
        fault = self.wallbox_fault()
        key = None if fault is None else fault["state"]
        if key is not None and key != self._fault:
            self.events.add(dt_util.utcnow(), "ev_fault", name=fault["name"], state=fault["state"])
        self._fault = key

    async def async_drive_charger(self) -> None:
        """Start, stop and set the current of the wallbox from the own charge mode (every 30 s).

        Only while the car is plugged in (or nothing says it is not). A command goes out only
        when something changes: the current by at least 1 A, start or stop.
        """
        if not self.own_control or self.closing or self._drive_busy or self.inputs is None:
            return
        self._drive_busy = True
        try:
            await self._drive_lock.acquire()
        except BaseException:  # cancelled while waiting: not marked busy for good
            self._drive_busy = False
            raise
        try:
            if self.closing:
                return
            c, inp = self.conf, self.inputs
            now = time.monotonic()
            self._note_fault()
            if self.dry:
                await self._async_dry_drive(now)
                return
            if self.sched.get("foreign"):
                await self._async_failsafe((0, 0))  # someone else drives it: no fallback of the cockpit's
            else:
                lo = (self.amp_range() or (6, 16))[0]
                await self._async_failsafe(failsafe_args(self.fallback_now(), lo, FAILSAFE_TIMEOUT_S))
            if self.ev_connected() is False:
                self._charger.reset()
                self._watch.reset()
                self._charger_on = None  # whatever the wallbox does now, tell it again next time
                self._set_stalled(False)
                self._set_cmd_fail(None)
                self._forget_amps()
                self._phase_wait = None
                if self.sched.get("foreign"):  # unplugged: the next car starts with the cockpit in charge
                    self.sched["foreign"] = None
                    await self._store.async_save(self.sched)
                    self.async_update_listeners()
                return
            cur_id = c[CONF_EV_CURRENT]
            st = self._state(cur_id)
            # A current that cannot be set must not keep the cockpit from stopping.
            no_current = st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            is_on = self._charger_is_on()
            en = self._state(c[CONF_EV_ENABLE])
            # The wallbox's own enable state beats the helper that sets it.
            if c.get(CONF_EV_ENABLED_STATE):
                switch = self._enabled_state()
            else:
                switch = is_on if en is not None and en.domain in ("switch", "input_boolean") else None
            if not self.sched.get("foreign"):
                # The current only counts while the cockpit lets the car charge: stopped, some wallboxes reset it.
                what = self._watch.foreign(now, amps=self._number(cur_id) if self._charger_on else None,
                                           switch=switch, power_w=inp.ev)
                if what:
                    await self._async_foreign(what)
            if self.sched.get("foreign"):
                self._set_stalled(False)
                self._set_cmd_fail(None)
                self._phase_wait = None
                return  # someone else drives the wallbox: the cockpit does not fight over it
            if self._ha_starting:
                self._ha_starting = False
                self._log("restart", on=is_on, amps=self._number(cur_id) if is_on else None,
                          w=round(inp.ev) if inp.ev is not None else None)
            settling = self._settling(now)
            lo, hi = self.amp_range() or (6, 16)
            min_a = lo
            mode = self.mode_now() or "off"
            avail, full = self._tune_charger()
            # A full car needs no other phases: it stops anyway.
            # Switching phases stops the charge: not before the plan is known.
            conflict = self.no_current_fits()  # no start, and a running charge stops
            if c.get(CONF_EV_PHASE_SWITCH) and not conflict and not no_current and not full and not settling:
                if await self._async_drive_phases(now, mode, avail, is_on, min_a):
                    return
            else:
                self._phase_wait = None  # no switch wanted now: a later one waits afresh
            phases = self.phases_now()
            max_a = self._max_a(min_a, hi, phases)
            d = self._charger.decide(
                mode=mode, now=now, avail_w=avail,
                phases=phases, min_a=min_a, max_a=max_a, is_on=bool(is_on), full=full,
            )
            over = failed = False  # the wallbox would charge with more than it may; setting it failed
            if d.on and not no_current and not conflict:
                amps = self._number(cur_id)
                self._amps_wanted = [(x, t) for x, t in self._amps_wanted if now - t < AMPS_LATE_S] + [(d.amps, now)]
                if amps is None or abs(amps - d.amps) >= 0.5:
                    over = amps is not None and amps > d.amps + max(float(st.attributes.get("step") or 1), 1.0) - 0.5
                    sent, n = self._amps_tries
                    if sent != d.amps:
                        n = 0
                    # A wallbox that keeps a lower current of its own (cable, switch, its app) is told
                    # AMPS_TRIES times, then left alone until the cockpit wants another current. One
                    # that would charge with more is told every time.
                    if n < AMPS_TRIES or over:
                        if await self._async_call(st.domain, "set_value", {"entity_id": cur_id, "value": d.amps}):
                            self._amps_tries, self._amps_failed = (d.amps, n + 1), 0
                            self._watch.sent_amps(now, d.amps)
                            self._beat = now
                        else:
                            failed = True
                            self._amps_tries = (d.amps, n)
                            self._amps_failed += 1
                    # Too high for three minutes, and above all that was wanted in them: not a late report.
                    if over:
                        if self._amps_over_since is None:
                            self._amps_over_since = now
                        if now - self._amps_over_since >= AMPS_LATE_S and amps > max(x for x, _ in self._amps_wanted) + 0.5:
                            self._amps_over = True
                    elif not self._amps_over:
                        self._amps_over_since = None
                else:
                    self._amps_tries = (0, 0)
                    if self._watch.amps is None or abs(self._watch.amps - d.amps) >= 0.5:
                        self._watch.sent_amps(now, d.amps)  # already set: what the wallbox should keep
                    elif self._failsafe and self._failsafe[0] and (self._beat is None or now - self._beat >= FAILSAFE_BEAT_S):
                        # The same current again: the wallbox's failsafe counts the time since the last command.
                        if await self._async_call(st.domain, "set_value", {"entity_id": cur_id, "value": d.amps}):
                            self._beat = now
                if not over:
                    self._amps_over, self._amps_failed, self._amps_over_since = False, 0, None
            # Never start with more current than wanted; a charge that stays above it is paused.
            held = over and (self._amps_over or self._amps_failed >= AMPS_TRIES or (failed and is_on is not True))
            if held and is_on is True:
                self._amps_paused = now
            # After such a pause no start right away: a late report must not make the contactor flap.
            resting = self._amps_paused is not None and now - self._amps_paused < MIN_SWITCH_S and is_on is not True
            held = held or (d.on and resting) or (conflict and d.on)
            on = d.on and not held
            fail = "range" if conflict and d.on else "current" if over and (failed or held) else None
            if d.on and no_current and not conflict:
                pass  # no start without a current to set; a running charge goes on
            elif not d.on and is_on is not False and settling:
                pass  # the plan's goal may be higher than the target: wait for it before stopping
            elif on and self.closing:
                pass  # being handed back while this tick was under way: no start any more
            elif is_on is None or on != is_on:
                if await self._async_switch_charger(on):
                    self._charger_on = on
                    self._watch.sent_on(now, on)
                    self.async_update_listeners()
                else:
                    fail = "start" if on else "stop"
            elif self._watch.on is None and is_on is not None:
                self._watch.sent_on(now, is_on)
            self._set_cmd_fail(fail)
            # The car's own limit stops it on purpose: that is not a car that does not charge.
            car_limit = self._number(c.get(CONF_EV_CAR_LIMIT))
            at_car_limit = inp.ev_soc is not None and car_limit is not None and inp.ev_soc >= car_limit - 1
            # Only with a car known to be plugged in: without one, an idle wallbox is just waiting.
            self._set_stalled(self.ev_connected() is True and not at_car_limit
                              and self._watch.stalled(now, on=on, power_w=inp.ev))
        finally:
            self._drive_lock.release()
            self._drive_busy = False

    def _tune_charger(self) -> tuple[float | None, bool]:
        """Hand the solar control its settings; (power the car could take, the car is full)."""
        c, inp, ch = self.conf, self.inputs, self._charger
        ch.share = self.pv_share()
        ch.start_s = 60 * float(c.get(CONF_EV_START_DELAY, DEFAULT_EV_START_DELAY))
        ch.stop_s = 60 * float(c.get(CONF_EV_STOP_DELAY, DEFAULT_EV_STOP_DELAY))
        limit = self._charge_limit()
        full = inp.ev_soc is not None and limit is not None and inp.ev_soc >= limit
        bank = inp.bank
        if bank is not None and bank > 0:
            # Solar power the storage passes on is as good for the car as any other: only its battery counts.
            bank = max(0.0, bank - max(0.0, inp.pv.get(inp.bank_pv) or 0.0))
        return available_w(inp.ev, inp.grid, inp.battery, self.battery_helps(), bank, self.bank_helps()), full

    def _max_a(self, min_a: int, hi: int, phases: int) -> int:
        max_a = max(min_a, max_amps(hi, phases, self._kw_limit()))
        if (fixed := self.fixed_amps()) is not None:
            max_a = max(min_a, min(max_a, fixed))
        return max_a

    def _set_dry(self, on: bool) -> None:
        """Start or end the dry run. Ended, the cockpit tells the wallbox everything anew."""
        self.sched["dry_run"] = on
        self._dry = self._dry_real = self._dry_t = None
        self._charger.reset()
        self._watch.reset()
        self._charger_on = None
        self._failsafe = None
        self._set_stalled(False)
        self._set_cmd_fail(None)
        self._forget_amps()
        if on:
            self.sched["foreign"] = None  # nothing to keep out of: it switches nothing anyway
            self.sched["dry_stats"] = {"since": dt_util.utcnow().isoformat(timespec="seconds"), "same_s": 0.0, "diff_s": 0.0}
        self._log("dry_on" if on else "dry_off")

    async def _async_dry_drive(self, now: float) -> None:
        """The dry run: decide as async_drive_charger does, on a wallbox of its own in memory.

        It starts from what the wallbox does, then follows its own decisions, so the start and
        stop delays and the phase pause work as they would. Only starts, stops and phase switches
        go into the log; the current changes too often for it. Nothing is sent.
        """
        c, inp, ch = self.conf, self.inputs, self._charger
        if self.ev_connected() is False:
            ch.reset()
            self._dry = self._dry_real = self._dry_t = None
            return
        real_on = self._charger_is_on()
        if real_on is None:
            real_on = (inp.ev or 0) >= CHARGING_W
        real = {"on": bool(real_on), "amps": self._number(c[CONF_EV_CURRENT]), "ph": self.phases_now()}
        sim = self._dry or {"on": real["on"], "amps": real["amps"], "ph": real["ph"]}
        lo, hi = self.amp_range() or (6, 16)
        mode = self.mode_now() or "off"
        avail, full = self._tune_charger()
        ph, logged = sim["ph"], False
        if c.get(CONF_EV_PHASE_SWITCH) and not full:
            want = ch.phases(mode=mode, now=now, avail_w=avail, current=ph, min_a=lo)
            if want != ph:
                ch.switched(now)
                self._log("dry_phases", to=want, frm=ph)
                ph, logged = want, True
        d = ch.decide(mode=mode, now=now, avail_w=avail, phases=ph, min_a=lo, max_a=self._max_a(lo, hi, ph),
                      is_on=sim["on"], full=full)
        if self.no_current_fits():
            d = Decision(False, lo)
        if d.on != sim["on"]:
            self._log("dry_switch", on=d.on, amps=d.amps if d.on else None, real=real["on"])
            logged = True
        stats = self.sched.get("dry_stats") or {"since": dt_util.utcnow().isoformat(timespec="seconds"), "same_s": 0.0, "diff_s": 0.0}
        if self._dry_t is not None:
            dt = min(120.0, max(0.0, now - self._dry_t))  # a long gap (a restart) does not count
            stats["same_s" if d.on == real["on"] else "diff_s"] += dt
        self.sched["dry_stats"] = stats
        self._dry, self._dry_real, self._dry_t = {"on": d.on, "amps": d.amps if d.on else None, "ph": ph}, real, now
        if logged:
            await self._store.async_save(self.sched)
        self.async_update_listeners()

    def _dry_payload(self) -> dict[str, Any] | None:
        if not self.dry:
            return None
        st = self.sched.get("dry_stats") or {}
        return {"want": self._dry, "real": self._dry_real, "since": st.get("since"),
                "same_s": round(st.get("same_s") or 0), "diff_s": round(st.get("diff_s") or 0)}

    def _ev_payload(self) -> dict[str, Any] | None:
        c, inp = self.conf, self.inputs
        if not c.get(CONF_EV_POWER):
            return None
        max_kw, min_pv = self.ev_max_kw(), self.ev_min_pv_kw()
        rate = self.now_kw() or max_kw  # "now" at a fixed current charges slower
        connected = self.ev_connected()
        plan = ev_plan(
            soc=inp.ev_soc if inp else None, target=self.ev_target(), capacity_kwh=self.ev_capacity(),
            max_kw=rate, min_pv_kw=min_pv, price_eur_kwh=self.price_eur_kwh(),
            charging_w=inp.ev if inp else None, connected=connected,
            consumption=self.ev_consumption(),
            forecast=self._surplus_forecast(), efficiency=self.eta(),
        )
        return {
            "id": c[CONF_EV_POWER], "name": self.car_name(), "charger_name": self.label_of(c[CONF_EV_POWER]), "w": inp.ev if inp else None,
            "soc": inp.ev_soc if inp else None, "soc_info": self._soc_info(), "capacity_kwh": self.ev_capacity(),
            "consumption": self.ev_consumption(),
            "consumption_from": c.get(CONF_EV_CONSUMPTION_ENTITY) if self._consumption_read() is not None else None,
            "target": self.ev_target(),
            # The car's own limit, apart from the cockpit's target: the car stops there on its own.
            "car_limit": self._number(c.get(CONF_EV_CAR_LIMIT)),
            "car_limit_raised": self.sched.get("restore_limit"), "car_limit_writable": self.car_limit_writable(),
            "mode": self.mode_now() if self.own_control or c.get(CONF_EV_MODE_ENTITY) else None,
            "mode_options": self._mode_options(), "own_control": self.own_control,
            "charger": {"on": self._charger_on, "amps": self._number(c.get(CONF_EV_CURRENT)),
                        "phases": self.phases_now(), "phase_switch": bool(c.get(CONF_EV_PHASE_SWITCH)),
                        "foreign": self.sched.get("foreign"), "stalled": self._stalled, "fail": self._cmd_fail,
                        "fault": self.wallbox_fault(), "status": self.wallbox_status(),
                        "range": list(self.amp_range() or (6, 16)), "limits": list(self.amp_limits() or (6, 16)), "wired": self._wired_phases(),
                        "dry": self._dry_payload()} if self.own_control else None,
            "connected": connected, "max_kw": max_kw, "min_pv_kw": min_pv, "plan": plan,
            "schedule": self._schedule(plan, rate, min_pv),
            # Charged since plugging in, and "now" for an amount while it runs.
            "plug_kwh": round(self.plug_kwh(), 2), "other_hint": self.other_hint(), "eff": self.eta_info(), "cons": self.cons_info(),
            "amount": {"kwh": float(self.sched.get("amount_kwh") or 0), "done": round(done, 2)}
            if (done := self.amount_done()) is not None else None,
            "sessions": self._sessions_payload(),
        }

    def _battery_payload(self) -> dict[str, Any] | None:
        c, inp, s = self.settings(), self.inputs, self.data
        if not c.get(CONF_BATTERY_POWER):
            return None
        reserve = float(c.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE))
        capacity = c.get(CONF_BATTERY_CAPACITY)
        soc = inp.battery_soc if inp else None
        return {
            "id": c[CONF_BATTERY_POWER], "soc_id": c.get(CONF_BATTERY_SOC),
            "name": self.label_of(c[CONF_BATTERY_POWER]), "soc": soc,
            "capacity_kwh": capacity, "reserve": reserve,
            "stored_kwh": round(soc / 100 * capacity, 2) if soc is not None and capacity else None,
            "hours_left": hours_until_reserve(soc, capacity, reserve, s.battery_discharge - s.bank_discharge if s else 0.0),
            "outlook": self._history[2].get("battery_outlook") if self._history else None,
            "fault": self._fault_of(c.get(CONF_BATTERY_FAULT)),
            "temp": self._temperature(c.get(CONF_BATTERY_TEMP)),
        }

    def balcony_name(self) -> str:
        """The balcony plant's name: an own one (kept with its modules), else its device's."""
        own, power = self.conf.get(CONF_BALCONY_PV), bank_power(self.conf)
        return self.label_of(own if (self.conf.get(CONF_NAMES) or {}).get(own) or not power else power)

    def _balcony_payload(self) -> dict[str, Any] | None:
        """The balcony plant's storage; None without one (its modules are in the list of PV systems)."""
        c, inp, s = self.settings(), self.inputs, self.data
        power = bank_power(c)
        if not power:
            return None
        reserve = float(c.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE))
        capacity = c.get(CONF_BALCONY_CAPACITY)
        soc = inp.bank_soc if inp else None
        return {
            "id": power, "soc_id": c.get(CONF_BALCONY_SOC), "pv_id": c[CONF_BALCONY_PV],
            "name": self.balcony_name(), "named": c[CONF_BALCONY_PV] in (c.get(CONF_NAMES) or {}), "soc": soc, "w": inp.bank if inp else None,
            "capacity_kwh": capacity, "reserve": reserve,
            "stored_kwh": round(soc / 100 * capacity, 2) if soc is not None and capacity else None,
            "hours_left": hours_until_reserve(soc, capacity, reserve, s.bank_discharge if s else 0.0),
            "outlook": self._history[2].get("bank_outlook") if self._history else None,
            "bank": self._bank,
            "fault": self._fault_of(c.get(CONF_BALCONY_FAULT)),
            "temp": self._temperature(c.get(CONF_BALCONY_TEMP)),
        }

    # ---------------------------------------------------------------- balcony battery
    def bank_out_max(self) -> float | None:
        """What the bank may give the house at most (W): the output number's maximum, else the setting."""
        st = self._state(self.conf.get(CONF_BALCONY_OUTPUT))
        top = st.attributes.get("max") if st is not None else None
        if isinstance(top, (int, float)) and top > 0:
            return float(to_watts(float(top), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT)) or top)
        value = self.settings().get(CONF_BALCONY_MAX_DISCHARGE)
        return float(value) if value else None

    async def async_bank_forecast(self) -> dict[Any, float] | None:
        """The forecast of the storage's own modules (Wh per hour), read again once it is older than BANK_FORECAST_S."""
        eid = self.conf.get(CONF_BALCONY_FORECAST)
        mono = time.monotonic()
        if not eid or not bank_power(self.conf):
            self._bank_fc = None
            return None
        if self._bank_fc_read is not None and mono - self._bank_fc_read < BANK_FORECAST_S:
            return self._bank_fc
        self._bank_fc_read = mono
        entry = er.async_get(self.hass).async_get(eid)
        self._bank_fc = await async_entry_forecast(self.hass, entry.config_entry_id) if entry and entry.config_entry_id else None
        return self._bank_fc

    def _bank_hours(self, now: Any) -> list[BankHour]:
        """The rest of today from the bank's forecast, the hour going on cut to what is left of it."""
        if not self._bank_fc:
            return []
        end = dt_util.start_of_local_day() + timedelta(days=1)
        out = []
        for t, wh in sorted(self._bank_fc.items()):
            stop = t + timedelta(hours=1)
            if stop <= now or t >= end:
                continue
            frac = min(1.0, (stop - max(t, now)).total_seconds() / 3600)
            out.append(BankHour(t, float(wh), float(wh) * BANK_SHARE, frac))
        return out

    def bank_options(self) -> tuple[str | None, list[str]]:
        """The mode option in which the output setpoint applies, and all options of the mode select."""
        st = self._state(self.conf.get(CONF_BALCONY_MODE))
        opts = [str(o) for o in (st.attributes.get("options") or [])] if st is not None else []
        return control_option(opts), opts

    def bank_can_control(self) -> bool:
        """Mapped well enough to drive: own modules, an output number and a mode with a control option."""
        c = self.conf
        return bool(bank_power(c) and c.get(CONF_BALCONY_OUTPUT) and c.get(CONF_BALCONY_MODE)) and self.bank_options()[0] is not None

    def _bank_live(self) -> bool:
        """The cockpit drives the bank now: switched on, nobody else in charge, not let go."""
        return bool(self.sched.get("bank_on")) and not self.sched.get("bank_foreign") and not self._bank_let_go and self.bank_can_control()

    def _bank_output(self) -> tuple[float | None, float, float]:
        """The output number now (W), its smallest value (W) and the factor from its unit to W."""
        st = self._state(self.conf.get(CONF_BALCONY_OUTPUT))
        unit = st.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if st is not None else None
        factor = to_watts(1.0, unit) or 1.0
        lo = st.attributes.get("min") if st is not None else None
        value = self._number(self.conf.get(CONF_BALCONY_OUTPUT))
        return (value * factor if value is not None else None,
                float(lo) * factor if isinstance(lo, (int, float)) and lo > 0 else 0.0, factor)

    async def async_set_bank(self, change: dict[str, Any]) -> None:
        """Switch the control on or off, take over again after someone else set the bank, or
        choose the mode it is left in. Off: the bank is left in that mode at once."""
        sc = self.sched
        if "fallback" in change:
            sc["bank_fallback"] = change["fallback"]
        if change.get("take_over") and sc.get("bank_foreign"):
            sc["bank_foreign"] = None
            self._bank_reset()
        if "on" in change and bool(change["on"]) != bool(sc.get("bank_on")):
            if change["on"]:
                mode = self._state(self.conf.get(CONF_BALCONY_MODE))
                ctl = self.bank_options()[0]
                if mode is not None and mode.state != ctl and mode.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                    sc["bank_prior"] = mode.state
                sc["bank_on"], sc["bank_foreign"], sc["bank_release"] = True, None, False
                self._bank_let_go = False
                sc["bank_mode_sent"] = None
                self._bank_reset()
            else:
                # Handed back by the tick below, and again until the bank reports it.
                sc["bank_on"], sc["bank_release"] = False, True
                self._bank_reset()
        await self._store.async_save(sc)
        self._sync_bank_issue()
        await self.async_bank_tick()

    def _bank_reset(self) -> None:
        """Everything is sent anew on the next tick."""
        self._bank_step.reset()
        self._bank_watch.reset()
        self._bank_grid.clear()
        self._bank_mode_at = None
        self._bank_fail = None

    async def _async_bank_release(self) -> bool:
        """Leave the bank in the mode the settings say (nothing when it is to stay as it is)."""
        c, sc = self.conf, self.sched
        ctl, opts = self.bank_options()
        opt = let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts)
        mode = self._state(c.get(CONF_BALCONY_MODE))
        if not opt or mode is None or mode.state == opt:
            return True
        ok = await self._async_call("select", "select_option", {"entity_id": c[CONF_BALCONY_MODE], "option": opt})
        _LOGGER.info("Balcony battery left in %s%s", opt, "" if ok else " (failed)")
        return ok

    async def async_bank_let_go(self, why: str) -> None:
        """The cockpit stops for good (Home Assistant stops, the entry is disabled or removed):
        leave the bank as the settings say, once. Not while someone else is in charge of it."""
        sc = self.sched
        driving = sc.get("bank_on") and not sc.get("bank_foreign")
        if self._bank_let_go or not (driving or sc.get("bank_release")) or not self.bank_can_control():
            return
        self._bank_let_go = True
        async with self._bank_lock:
            await self._async_bank_release()
        _LOGGER.debug("Balcony battery let go: %s", why)

    async def _async_bank_return(self) -> None:
        """The control was switched off: hand the bank back until it reports another mode."""
        sc, c = self.sched, self.conf
        if not sc.get("bank_release"):
            return
        mode = self._state(c.get(CONF_BALCONY_MODE))
        ctl, opts = self.bank_options()
        if c.get(CONF_BALCONY_MODE) and (mode is None or mode.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)):
            self._bank_fail = "release"  # cannot be reached: tried again once it is back
            return
        opt = let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts)
        mono = time.monotonic()
        if mode is not None and mode.state == ctl:
            sc["bank_mode_sent"] = None
        # Told to take the control mode and not there yet: it still may, so the return waits for it.
        sent = sc.get("bank_mode_sent")
        coming = sent is not None and dt_util.utcnow().timestamp() - sent < BANK_LATE_S
        if mode is None or not opt or opt == ctl or (mode.state != ctl and not coming):
            sc["bank_release"], sc["bank_mode_sent"], self._bank_fail = False, None, None
            await self._store.async_save(sc)
            return
        if mode.state != ctl:
            return
        if self._bank_mode_at is None or mono - self._bank_mode_at >= 300:
            again = self._bank_mode_at is not None
            self._bank_mode_at = mono
            if not await self._async_bank_release() or again:
                self._bank_fail = "release"

    async def _async_bank_foreign(self, what: str) -> None:
        """Someone else set the bank: keep out until the user hands it back."""
        self.sched["bank_foreign"] = {"what": what, "at": dt_util.utcnow().isoformat(timespec="seconds")}
        self.events.add(dt_util.utcnow(), "bank_foreign", name=self.balcony_name(), what=what)
        self._bank_reset()
        await self._store.async_save(self.sched)

    async def async_bank_tick(self) -> None:
        """Work out what the balcony battery should give the house, and set it (every 30 s).

        Switched off: a dry run, nothing is sent; what would go out under the same limits
        (bank.Stepper) is counted. Switched on: the mode goes to the control option, the setpoint
        goes out under those limits. A value or mode the cockpit did not set: it keeps out.
        """
        if self._bank_busy or self.closing or self.inputs is None:
            return
        self._bank_busy = True
        try:
            await self._bank_lock.acquire()
        except BaseException:  # cancelled while waiting: not marked busy for good
            self._bank_busy = False
            raise
        try:
            if self.closing:
                return
            await self.async_bank_forecast()
            await self._async_bank_return()
            state, sp, out_max = self._bank_state()
            if sp is not None and out_max:
                if self._bank_live():
                    await self._async_bank_drive(sp.w, out_max)
                else:
                    self._bank_step.want(time.monotonic(), sp.w, out_max)
            state.update(sent_w=self._bank_step.last, cmds_today=self._bank_step.sent, **self._bank_ctl())
            self._bank = state
            self._sync_bank_issue()
        finally:
            self._bank_lock.release()
            self._bank_busy = False
        self.async_update_listeners()

    @callback
    def _sync_bank_issue(self) -> None:
        """A note in the repairs while the control waits because someone else set the bank."""
        sc, want = self.sched, None
        foreign = sc.get("bank_foreign")
        if sc.get("bank_on") and foreign and not self.closing:
            key = CONF_BALCONY_MODE if foreign.get("what") == "mode" else CONF_BALCONY_OUTPUT
            eid = self.conf.get(key)
            want = {"entity": self.name_of(eid) if eid else ""}
        repairs.sync_bank(self.hass, self.config_entry.entry_id, want, self._bank_issue)

    def _bank_ctl(self) -> dict[str, Any]:
        """The control's side of the panel state."""
        sc = self.sched
        ctl, opts = self.bank_options()
        return {
            "dry": not self._bank_live(), "on": bool(sc.get("bank_on")), "foreign": sc.get("bank_foreign"),
            "can": self.bank_can_control(), "ctl_option": ctl, "options": opts, "fallback": sc.get("bank_fallback"),
            "prior": sc.get("bank_prior"), "leave": let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts),
            "fail": self._bank_fail, "release": bool(sc.get("bank_release")),
        }

    async def _async_bank_drive(self, target_w: float, out_max: float) -> None:
        c, mono = self.conf, time.monotonic()
        ctl = self.bank_options()[0]
        mode = self._state(c[CONF_BALCONY_MODE])
        value, lo, factor = self._bank_output()
        if mode is None or mode.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) or value is None:
            return
        what = self._bank_watch.foreign(mono, value=value, mode=mode.state, control=ctl)
        if what:
            await self._async_bank_foreign(what)
            return
        if mode.state != ctl:
            # The output counts only in the control mode: nothing is written until the bank reports it.
            if self._bank_mode_at is None or mono - self._bank_mode_at >= 300:
                self._bank_mode_at = mono
                self._bank_watch.note_mode_write()
                ok = await self._async_call("select", "select_option", {"entity_id": c[CONF_BALCONY_MODE], "option": ctl})
                self._bank_fail = None if ok else "mode"
                if ok:  # wall clock and stored: a restart must not forget what is on its way
                    self.sched["bank_mode_sent"] = dt_util.utcnow().timestamp()
                    await self._store.async_save(self.sched)
            return
        if self.sched.get("bank_mode_sent"):
            self.sched["bank_mode_sent"] = None
            await self._store.async_save(self.sched)
        if self._bank_fail == "mode":
            self._bank_fail = None
        last = self._bank_step.last
        w = self._bank_step.want(mono, max(lo, target_w), out_max)
        if w is None:
            return
        ok = await self._async_call(c[CONF_BALCONY_OUTPUT].split(".", 1)[0], "set_value",
                                    {"entity_id": c[CONF_BALCONY_OUTPUT], "value": round(w / factor, 3)})
        if ok:
            self._bank_watch.note_sent(mono, w)
            self._bank_grid.clear()  # the house sees the new output at once: start the mean anew
            self._bank_fail = None
        else:
            self._bank_step.undo(last, mono)  # tried again after the gap
            self._bank_fail = "output"

    def _bank_state(self) -> tuple[dict[str, Any], Any, float | None]:
        c, inp, bc = self.conf, self.inputs, self.settings()
        now = dt_util.utcnow()
        today = dt_util.now().date()
        if today != self._bank_day:
            self._bank_day, self._bank_step.sent = today, 0
        pv = self._watts(c.get(CONF_BALCONY_PV))
        out_max = self.bank_out_max()
        cap = bc.get(CONF_BALCONY_CAPACITY)
        missing = [k for k, v in (("soc", inp.bank_soc), ("capacity", cap), ("out_max", out_max), ("pv", pv)) if v is None or v == ""]
        mode = self._state(c.get(CONF_BALCONY_MODE))
        state: dict[str, Any] = {
            "pv_w": pv, "real_w": inp.bank, "out_max_w": out_max, "missing": missing,
            "forecast": bool(self._bank_fc), "has_forecast": bool(c.get(CONF_BALCONY_FORECAST)),
            "mode": mode.state if mode is not None else None, "output_id": c.get(CONF_BALCONY_OUTPUT),
        }
        if missing:
            return state, None, None
        hours = self._bank_hours(now)
        eff = float(bc.get(CONF_BALCONY_EFFICIENCY) or 100) / 100
        top = float(bc.get(CONF_BALCONY_MAX_SOC) or 100)  # the bank's own charge limit
        full_soc = full_level(top)
        state["full_soc"] = full_soc
        plan = plan_day(hours, soc=float(inp.bank_soc), capacity_kwh=float(cap), out_max_w=float(out_max),
                        efficiency=eff, now=now, top=top) if hours else None
        live = self._bank_live()
        # Driving it, the bank gives what was sent: its own reading comes minutes late over the cloud.
        output = self._bank_step.last if live and self._bank_step.last is not None else inp.bank
        # What the home battery charges with is no need of the house: the storage must not empty into it.
        grid = None if inp.grid is None else inp.grid + min(0.0, inp.battery or 0.0)
        grid = self._bank_grid.add(time.monotonic(), grid) if live else grid
        if hours and inp.bank_soc >= full_soc and hours[0].t <= now:
            # Full, the bank turns its modules down: count what they could make (cautious forecast).
            pv = max(pv, hours[0].low)
        sp = bank_decide(
            pv_w=pv, output_w=output, grid_w=grid, ev_w=inp.ev, car_counts=self.bank_helps(),
            soc=inp.bank_soc, reserve=float(bc.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)),
            out_max_w=float(out_max), charge_w=plan.charge_w_now(hours) if plan else None, full_soc=full_soc,
        )
        iso = lambda t: t.isoformat(timespec="minutes") if t else None  # noqa: E731
        state.update(
            want_w=round(sp.w) if sp else None, why=sp.why if sp else None,
            plan={
                "full_at": iso(plan.full_at), "naive_full_at": iso(plan.naive_full_at), "held": plan.held,
                "clip_kwh": round(plan.clip_wh / 1000, 2), "naive_clip_kwh": round(plan.naive_clip_wh / 1000, 2),
                "short_kwh": round(plan.short_wh / 1000, 2), "rows": plan_rows(hours, plan),
            } if plan else None,
        )
        return state, sp, float(out_max)

    def _unavailable(self) -> list[str]:
        """Mapped power entities that are missing or have no usable state."""
        c = self.conf
        ids = [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER), c.get(CONF_BATTERY_POWER), bank_power(c), c.get(CONF_EV_POWER)]
        ids += all_pv(c) + c.get(CONF_CONSUMERS, [])
        out = []
        for eid in dict.fromkeys(i for i in ids if i):
            st = self._state(eid)
            if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                out.append(eid)
        return out

    def checks(self) -> list[dict[str, Any]]:
        """Plausibility findings for the current readings (see check.py)."""
        inp, c = self.inputs, self.conf
        if inp is None or self.data is None:
            return []
        readings = [("pv", e, w) for e, w in inp.pv.items()] + [("consumer", e, w) for e, w in inp.consumers.items()]
        if c.get(CONF_EV_POWER):
            readings.append(("ev", c[CONF_EV_POWER], inp.ev))
        if c.get(CONF_BATTERY_POWER):
            readings.append(("battery", c[CONF_BATTERY_POWER], inp.battery))
        if bank_power(c):
            readings.append(("battery", c[CONF_BALCONY_POWER], inp.bank))
        hist = self._history[2] if self._history else {}
        ids = [i for _, i, _ in readings] + [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER)]
        return plausibility(
            self.data, readings=readings, names={e: self.name_of(e) for e in ids if e},
            unavailable=self._unavailable(), stale=sorted(self.stale), house_meter=bool(c.get(CONF_HOUSE_POWER)), grid_id=c.get(CONF_GRID_POWER),
            ev_max_kw=self.ev_max_kw() if c.get(CONF_EV_POWER) else None,
            yesterday=(hist.get("totals") or {}).get("yesterday"),
            missing_stats=hist.get("missing"),
            pv_faults=[self.balcony_name() if e == c.get(CONF_BALCONY_PV) else self.label_of(e) for e in all_pv(c) if self._pv_extra(e)["fault"]],
            battery_faults=[
                *([self.label_of(c[CONF_BATTERY_POWER])] if c.get(CONF_BATTERY_POWER) and self._fault_of(c.get(CONF_BATTERY_FAULT)) else []),
                *([self.balcony_name()] if bank_power(c) and self._fault_of(c.get(CONF_BALCONY_FAULT)) else []),
            ],
        )

    @callback
    def async_update_listeners(self) -> None:
        self._payload = None
        super().async_update_listeners()

    @callback
    def _observe_events(self) -> None:
        """Notices also come up while no panel is open."""
        if self.data is None or self.inputs is None:
            return
        self.events.observe(dt_util.utcnow(), {
            "sources": {"battery": self._battery_payload(), "balcony": self._balcony_payload()}, "ev": self._ev_payload(), "price": self.price_eur_kwh(),
        })

    def payload(self) -> dict[str, Any]:
        """Everything the panel needs, JSON-serialisable; built once per update for all panels."""
        if self._payload is None:
            self._payload = self._build_payload()
        return self._payload

    def _build_payload(self) -> dict[str, Any]:
        snap = self.data
        inp = self.inputs
        c = self.conf
        syms = c.get(CONF_ICONS) or {}  # own symbols chosen in the panel
        out: dict[str, Any] = {
            "loaded": True,
            "configured": bool(c.get(CONF_GRID_POWER)),
            "grid_id": c.get(CONF_GRID_POWER),
            "snapshot": snap.as_dict() if snap else None,
            "sources": {
                "pv": [{"id": e, "name": self.label_of(e), "sym": syms.get(e), "w": inp.pv.get(e) if inp else None,
                        **self._pv_extra(e)}
                       for e in c.get(CONF_PV_POWER, [])]
                # The balcony plant comes last, in the order of the readings. "own": behind its storage.
                + ([{"id": own, "name": self.balcony_name(), "sym": syms.get(own) or "balcony",
                     "w": inp.pv.get(own) if inp else None, "own": bool(bank_pv(c)), "balcony": True, "named": own in (c.get(CONF_NAMES) or {}), **self._pv_extra(own)}]
                   if (own := c.get(CONF_BALCONY_PV)) else []),
                "battery": self._battery_payload(),
                "balcony": self._balcony_payload(),
            },
            "consumers": [{"id": e, "name": self.label_of(e), "icon": self.icon_of(e), "sym": syms.get(e),
                           "w": inp.consumers.get(e) if inp else None}
                          for e in c.get(CONF_CONSUMERS, [])],
            "ev": self._ev_payload(),
            "surplus_w": self.surplus_w,
            "price": self.price_eur_kwh(),
            "feed_in": self.feed_in_eur_kwh(),
            "cost_rate": self.cost,
            "stale": sorted(self.stale),
            "checks": self.checks(),
            "updated": self.updated,
        }
        self.events.observe(dt_util.utcnow(), out)
        out["events"] = self.events.recent()
        out["tips"] = recommendations(
            out, self._history[2] if self._history else None, self._balance[1] if self._balance else None
        )
        return out
