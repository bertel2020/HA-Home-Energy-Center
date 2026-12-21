"""Event-driven coordinator: listens to the mapped entities and recalculates the snapshot.

Its methods are spread over the modules of this package, one mixin per topic.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_GRID_CURRENT, CONF_GRID_THROTTLE,
    BALCONY_SETTINGS, BATTERY_SETTINGS, CONF_EV_CAR_PLUGGED, CONF_EV_CONNECTED, CONF_EV_MODE_ENTITY, CONF_EV_TARGET, CONF_EV_CAR_LIMIT,
    CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_ENABLED_STATE, CONF_EV_FAULT, CONF_EV_STATUS, CONF_EV_CONSUMPTION_ENTITY, CONF_EV_SOC_MORE,
    CONF_EV_PHASE_SWITCH, SCHEDULE_STORE_VERSION, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS,
    CONF_EV_POWER, CONF_EV_SOC, CONF_FEED_IN_ENTITY, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_EV_CAPACITY_ENTITY,
    CONF_PRICE_ENTITY, CONF_PV_EXTRAS, CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES, DOMAIN, REFRESH_COOLDOWN_S, STALE_CHECK_INTERVAL_S,
    DEFAULT_BLIND_KWH, CONF_BATTERY_FAULT, CONF_BATTERY_TEMP, CONF_BALCONY_FAULT, CONF_BALCONY_INVERT, CONF_BALCONY_MODE,
    CONF_BALCONY_OUTPUT, CONF_BALCONY_POWER, CONF_BALCONY_SOC, CONF_BALCONY_TEMP,
    CONF_BATTERY_GRID_CHARGE, CONF_BATTERY_LOCK, CONF_SWITCHED, COUNTERS_SAVE_S, COUNTERS_SHOW_S, SIGNAL_COUNTERS,
)
from ..bank import Smooth, Stepper, Watch as BankWatch
from ..calibrate import ForecastLog
from ..carstate import Consumption, Efficiency, Energy, Meter, PlugCounter, Reading
from .. import notes
from ..charger import Charger, Watch
from ..counters import Counters
from ..events import EventLog
from ..gain import PlugLog
from ..heating import LoadLog
from ..longterm import LongTerm
from ..source import Source
from ..gridfee import GridFee
from ..rates import Tariffs
from ..sessions import SessionTracker
from ..roles import all_pv, bank_power, bank_pv
from ..homecontrol import LoadCap
from ..spot import SpotHistory
from ..model import Inputs, Snapshot, compute, cost_rate
from .appliances import ApplianceMixin
from .balcony import BalconyMixin
from .base import BaseMixin
from .car import CarMixin
from .charges import ChargesMixin
from .common import _LOGGER
from .heatpump import HeatPumpMixin
from .house import HouseMixin
from .load import LoadMixin
from .plan import PlanMixin
from .report import ReportMixin
from .weekly import WeeklyMixin
from .wallbox import PHASE_TRIES, WallboxMixin  # noqa: F401  (tests read PHASE_TRIES here)

type HomeEnergyCenterConfigEntry = ConfigEntry[HomeEnergyCenterCoordinator]


# Over the load limit the wallbox and the switches are looked at this often.
SHED_EVERY_S = 10


class HomeEnergyCenterCoordinator(
    BaseMixin,
    CarMixin,
    ChargesMixin,
    PlanMixin,
    WallboxMixin,
    BalconyMixin,
    HeatPumpMixin,
    HouseMixin,
    ApplianceMixin,
    LoadMixin,
    ReportMixin,
    WeeklyMixin,
    DataUpdateCoordinator[Snapshot],
):
    """Recalculate on state changes of mapped entities, never by polling."""

    config_entry: HomeEnergyCenterConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> None:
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
        # The target level lives in the Energy Center only; an outside target entity of older setups is dropped.
        self.conf.pop("ev_target_entity", None)
        self.tariffs = Tariffs(self.conf, dt_util.get_default_time_zone())
        self.grid_fee = GridFee(self.conf, dt_util.get_default_time_zone())
        self.stale: set[str] = set()
        self.inputs: Inputs | None = None
        self.cost: float | None = None
        self.closing = False
        self.updated: str | None = None
        self._history: tuple[Any, Any, dict[str, Any]] | None = None
        self._double_since: dict[tuple[str, str], list[float]] = {}
        self._sustained: dict[str, list[float]] = {}
        self._balance: tuple[Any, dict[str, Any]] | None = None  # (day and hour it counts up to, result)
        self._days: tuple[Any, dict[Any, dict[str, Any]]] = (None, {})  # earlier days, keyed like the balance
        self._periods: tuple[Any, dict[tuple[str, int], dict[str, Any]]] = (None, {})  # earlier months and years, the same key
        self._years: tuple[Any, dict[str, Any]] | None = None  # all years, the same key
        self._balance_lock = asyncio.Lock()
        self._longterm_lock = asyncio.Lock()  # years and earlier months: long, and the balance does not wait for them
        self.longterm = LongTerm(hass)
        self.source = Source(hass, self.async_update_listeners)  # the balance's counters from Zeitarchiv, where chosen
        self._tariff: tuple[Any, dict[str, Any]] | None = None  # the same for the tariff comparison
        self.spot_history = SpotHistory(hass)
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
            "throttle_since": None,  # §14a: since when the grid operator throttles
            "mode": "pv",  # the Energy Center's own charge mode, when it drives the wallbox itself
            "foreign": None,  # {"what", "at"}: someone else switched the wallbox, the Energy Center keeps out
            "refreshed_at": None,  # last time the Energy Center asked the car for fresh data
            "restore_limit": None, "wrote_limit": None, "limit_at": None,  # the car's own limit while the Energy Center raised it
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
            # Dry run beside another control (evcc): the Energy Center works out and logs what it would
            # do, but switches nothing. dry_stats: since when, and how long it agreed with the wallbox.
            "dry_run": False, "dry_stats": None,
            # Home battery and switched devices: their automations, and what the Energy Center switched
            # and has to switch back ({key: {"entity", "prior", "at"}}).
            "house_bat_on": False, "house_dev_on": False, "house_hp_on": False, "house_set": {},
            "hp_why": None,  # why the heat pump is blocked or raised: sun, cheap, dear, throttle
            # What someone else took over ({key: entity}) and when a device went off ({entity: time}).
            "house_skip": {}, "house_switched": {},
            "plug": None,  # PlugCounter: energy charged since the car was plugged in
            # Balcony battery: the Energy Center drives it (else a dry run), someone else set it
            # ({"what", "at"}: it keeps out), the mode it had before the Energy Center took over, and
            # the mode to leave it in ("keep", an option, None: the one before).
            "bank_on": False, "bank_foreign": None, "bank_prior": None, "bank_fallback": None, "bank_mode_sent": None,
            "bank_release": False,  # switched off and not yet handed back
            # Appliances with a start window: each one's run ({power sensor: Job.to_dict()}) and the
            # programme learnt from its runs ({power sensor: {"profile", "seconds", "runs", "at"}}).
            "appliances": {}, "appliance_programs": {},
            # Weekly report: this week's and last week's count of appliance runs and heat pump hours
            # ({"from", "ap": {"n", "kwh"}, "hp": {"boost", "block"}}), and the Monday of the last one sent.
            "tally": None, "tally_prev": None, "report_sent": None,
        }
        self._hp_counted: float | None = None  # monotonic time the heat pump was last counted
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
        self.plug_log = PlugLog()
        self._sessions_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.ev_sessions")
        # Forecast and measured solar yield per hour, to tune the forecast to the own system.
        self.forecast_log = ForecastLog()
        self._forecast_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.forecast_log")
        # Temperature and house energy per day, to move the load forecast on colder days.
        self.load_log = LoadLog()
        self._load_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.load_log")
        # kWh and cost counters, shown as entities.
        self.counters = Counters()
        self._counters_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.counters")
        self._counters_pending = False  # a write is due: asking again would push it out forever
        self._counters_shown: float | None = None
        self.stale_after_s = 60 * float(self.conf.get(CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES))
        # Own wallbox control: the solar control's memory and what was sent last (memory only).
        self._charger = Charger()
        self._charger_on: bool | None = None  # unknown after a start: sent again once
        self._phase_sent: tuple[int, float] | None = None  # phases asked for and when: a wallbox may show it late
        self._phase_tries = 0  # switches that did not take
        self._phase_try_at: float | None = None  # when the last one did not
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
        self._plugged_at: Any = None  # when the car was plugged in, seen by this Energy Center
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
        self._issues_since = notes.Since()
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
        self._report_failed = False  # events and notes could not be worked out: logged once
        self._let_go = False  # the wallbox was left as the settings say: the Energy Center is done with it
        # Dry run (memory only): what the Energy Center would have the wallbox do, what it does, and when last.
        self._dry: dict[str, Any] | None = None
        self._dry_real: dict[str, Any] | None = None
        self._dry_t: float | None = None
        # Balcony battery (memory only): its forecast and when it was read, what the Energy Center would
        # set (dry run: nothing is sent) and the state shown in the panel.
        self._bank_fc: dict[Any, float] | None = None
        self._bank_fc_read: float | None = None
        self._bank_step = Stepper()
        self._bank_day: Any = None
        self._bank: dict[str, Any] | None = None
        self._bank_busy = False
        self._bank_watch = BankWatch()
        self._bank_grid = Smooth()  # the grid at night, over two minutes: the bank answers late
        self._bank_mode_at: float | None = None  # when the Energy Center last chose the mode
        self._bank_fail: str | None = None  # "mode" or "output": the last call failed
        self._bank_let_go = False
        self._house_init()
        self._appliance_init()
        self._load_cap = LoadCap()
        self._over_since: float | None = None
        self._load_held: dict[str, Any] | None = None  # what the load limit holds the car back to
        self._shed_at = 0.0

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
               c.get(CONF_BALCONY_FAULT), c.get(CONF_BALCONY_TEMP), c.get(CONF_BATTERY_LOCK), c.get(CONF_BATTERY_GRID_CHARGE)]
        ids += c.get(CONF_SWITCHED) or []
        ids += c.get(CONF_GRID_CURRENT) or []
        ids.append(c.get(CONF_GRID_THROTTLE))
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
            self._house_load()
        # The target level lives in the Energy Center (its own number and the Auto page). A level from
        # the setup, where it used to be set, becomes the own one once.
        if self.sched.get("target") is None and self.conf.get(CONF_EV_TARGET) is not None:
            self.sched["target"] = float(self.conf[CONF_EV_TARGET])
            await self._store.async_save(self.sched)
        done = await self._sessions_store.async_load()
        if isinstance(done, dict):
            self.sessions = SessionTracker(done.get("sessions"), done.get("current"))
            self.plug_log = PlugLog(done.get("plug"))
        fc = await self._forecast_store.async_load()
        if isinstance(fc, dict) and isinstance(fc.get("rows"), dict):
            source = fc.get("source")
            self.forecast_log = ForecastLog(fc["rows"], source if isinstance(source, list) else None)
        load = await self._load_store.async_load()
        if isinstance(load, dict) and isinstance(load.get("rows"), dict):
            self.load_log = LoadLog(load["rows"])
        self.counters = Counters(await self._counters_store.async_load())

    async def async_forget_control(self) -> None:
        """The integration is deleted: set up again, it must not go on switching where this one stopped,
        and the counters begin at 0. The charging history and what was learned stay."""
        self.sched.update(
            auto=False, mode="pv", strategy=self.sched.get("prefer") or "cheap", hold=False, single=False, back=None,
            restore=None, last_set=None, paused_until=None, release_pending=None, foreign=None, dry_run=False,
            bank_on=False, bank_foreign=None, bank_prior=None, bank_mode_sent=None, bank_release=False,
            house_bat_on=False, house_dev_on=False, house_set={}, house_skip={}, house_switched={},
        )
        await self._store.async_save(self.sched)
        await self._counters_store.async_remove()

    @callback
    def _count(self, snap: Snapshot | None) -> None:
        """Keep the counters going; written every few minutes and when Home Assistant stops."""
        if self.closing:  # already written: the next coordinator counts on from there
            return
        if (self.counters.observe(dt_util.utcnow(), snap, self.price_eur_kwh() or 0.0, self.feed_in_eur_kwh())
                and not self._counters_pending):
            self._counters_pending = True
            self._counters_store.async_delay_save(self._counters_data, COUNTERS_SAVE_S)

    @callback
    def _counters_data(self) -> dict[str, float]:
        self._counters_pending = False
        return dict(self.counters.totals)

    async def async_save_counters(self) -> None:
        """Write the counters now; on unload, so a reload loses nothing."""
        await self._counters_store.async_save(self._counters_data())

    @callback
    def save_forecast_log(self) -> None:
        self._forecast_store.async_delay_save(lambda: self.forecast_log.data(), 60)

    @callback
    def save_load_log(self) -> None:
        self._load_store.async_delay_save(lambda: {"rows": self.load_log.rows}, 60)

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
        self._count(self.data)
        # Once a minute: following every reading would fill the recorder.
        if self._counters_shown is None or time.monotonic() - self._counters_shown >= COUNTERS_SHOW_S:
            self._counters_shown = time.monotonic()
            async_dispatcher_send(self.hass, f"{SIGNAL_COUNTERS}_{self.config_entry.entry_id}")
        self._report()
        if self.report_due():
            self.hass.async_create_task(self.async_report_tick(), eager_start=True)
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
        if self.house_battery_possible or self.house_devices_possible or self.heat_pump_possible or self.sched.get("house_set"):
            self.hass.async_create_task(self.async_house_tick(), eager_start=True)
        if self.appliance_ids:
            self.hass.async_create_task(self.async_appliance_tick(), eager_start=True)

    @callback
    def _report(self) -> None:
        """Events and notes. A fault in here must never keep the wallbox, batteries and devices from being driven."""
        try:
            self._observe_events()
            self._sync_issues()
        except Exception:  # noqa: BLE001
            if not self._report_failed:  # once, not every 30 s
                _LOGGER.exception("Could not work out events and notes; the control goes on")
            self._report_failed = True
        else:
            self._report_failed = False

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
        self._count(snapshot)
        self._check_plug()
        self._check_this_charge()
        self._check_amount()
        if self.sched.get("auto") and self.hass.is_running:
            self.hass.async_create_task(self._async_run_schedule(), eager_start=True)
        # §14a: the grid operator's signal comes or goes: the wallbox and the battery follow at once.
        if self.hass.is_running and self._check_throttle():
            if self.own_control:
                self.hass.async_create_task(self.async_drive_charger())
            if self.house_battery_possible or self.heat_pump_possible or self.sched.get("house_set"):
                self.hass.async_create_task(self.async_house_tick())
        # Over the load limit: act now, not at the next tick.
        if self.hass.is_running and self.load_overloaded() and time.monotonic() - self._shed_at >= SHED_EVERY_S:
            self._shed_at = time.monotonic()
            if self.sched.get("house_set"):
                self.hass.async_create_task(self.async_house_tick())
            if self.own_control:
                self.hass.async_create_task(self.async_drive_charger())
        return snapshot

    @callback
    def async_update_listeners(self) -> None:
        self._payload = None
        super().async_update_listeners()
