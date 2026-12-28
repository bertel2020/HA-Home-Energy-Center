"""One wallbox with its car: what belongs to it, and the unit for every wallbox after the first.

The coordinator is the first wallbox itself: its settings are the flat ``ev_*`` keys, its
schedule and sessions the Stores they always were. Every further wallbox is a ``Wallbox``: the
same car mixins on a state of its own, its own ``ev_*`` keys over the shared settings, its own
Stores. What the house has once (prices, history, balance, weather, the home and balcony
battery, the event log) it reaches through the coordinator, named one by one below: a write
must never land on the wrong one.
"""

from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import Iterator, Mapping
import copy
import time
from typing import Any

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..carstate import Consumption, Efficiency, Energy, Meter, PlugCounter, Reading
from ..charger import Charger, Watch
from ..const import CONF_EV_POWER, CONF_EV_SOC, CONF_EV_TARGET, DEFAULT_BLIND_KWH, DOMAIN, EV_KEYS, SCHEDULE_STORE_VERSION
from ..gain import PlugLog
from ..homecontrol import LoadCap
from ..model import Inputs
from ..sessions import SessionTracker
from .base import BaseMixin
from .car import CarMixin
from .charges import ChargesMixin
from .house import HouseMixin
from .load import LoadMixin
from .. import notes
from .carcheck import CarCheckMixin
from .report import ReportMixin
from .plan import PlanMixin
from .wallbox import WallboxMixin

# What every car's schedule starts with; the first wallbox's also holds the house's keys.
CAR_SCHED_DEFAULTS: dict[str, Any] = {
    "auto": False, "week": None, "days": {}, "free": False, "min_soc": None, "target": None, "strategy": "cheap", "hold": False, "price_cap": None,
    # How to charge: off (hold), smart by "prefer" (once: "single"), or now at a "speed";
    # "back" is the choice before "now", "plugged" whether the car was plugged in since.
    "prefer": "cheap", "speed": "fast", "single": False, "back": None, "plugged": False,
    "gentle": True, "restore": None, "last_set": None,
    "paused_until": None, "log": [], "release_pending": None,
    "mode": "pv",  # the Energy Center's own charge mode, when it drives the wallbox itself
    "foreign": None,  # {"what", "at"}: someone else switched the wallbox, the Energy Center keeps out
    "refreshed_at": None,  # last time the Energy Center asked the car for fresh data
    "restore_limit": None, "wrote_limit": None, "limit_at": None,  # the car's own limit while the Energy Center raised it
    # Solar charging: the share of the smallest current that has to come from the sun (%), and the
    # choice to start with when the car is plugged in ("last": keep it).
    "pv_share": 100, "on_plug": "last",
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
    # Dry run beside another control: the Energy Center works out and logs what it would do, but
    # switches nothing. dry_stats: since when, and how long it agreed with the wallbox.
    "dry_run": False, "dry_stats": None,
    "carcheck": {},  # Car check: how much worse the consumption ("drive") or the battery ("batt") was when called all right, in %
    "plug": None,  # PlugCounter: energy charged since the car was plugged in
}


def car_sched() -> dict[str, Any]:
    """A fresh car schedule: nothing shared with another car's."""
    return copy.deepcopy(CAR_SCHED_DEFAULTS)


def init_car_state(unit: Any, hass: Any, suffix: str = "") -> None:
    """The memory of one wallbox and its car; ``suffix``: the Stores of a further wallbox."""
    unit._store = Store(hass, SCHEDULE_STORE_VERSION, f"{DOMAIN}.ev_schedule{suffix}")
    unit._sessions_store = Store(hass, 1, f"{DOMAIN}.ev_sessions{suffix}")
    unit.sessions = SessionTracker()
    unit.plug_log = PlugLog()
    unit.drives = []  # the drives of two years, for the car check
    unit._carcheck = None  # (what it was made of, the car check)
    unit._carcheck_failed = False
    unit._plug_seen = None  # connected at the last update (memory only)
    unit._sched_hour = None  # hour of that write
    unit._sched_wrote = None  # monotonic time of the last own write: a wallbox may report it late
    unit._last_why = None  # why of the last worked-out mode: "short" holds on until there is time to spare
    unit._sessions_saved = 0.0
    unit._sched_busy = False
    # Own wallbox control: the solar control's memory and what was sent last (memory only).
    unit._charger = Charger()
    unit._charger_on = None  # unknown after a start: sent again once
    unit._phase_sent = None  # phases asked for and when: a wallbox may show it late
    unit._phase_tries = 0  # switches that did not take
    unit._phase_try_at = None  # when the last one did not
    unit._phase_stuck = None  # given up on switching phases until then
    unit._amps_tries = (0, 0)  # current sent and how often without the wallbox taking it
    unit._amps_failed = 0  # calls in a row that could not set the current
    unit._amps_over = False  # the wallbox keeps a higher current than it was told
    unit._amps_over_since = None
    unit._amps_wanted = []  # wanted lately: a late report shows one of these
    unit._amps_paused = None  # a charge paused for its current: no new start right away
    unit._drive_lock = asyncio.Lock()  # held by a tick, so letting go waits for it
    unit._cmd_fail = None  # "current", "start" or "stop": the wallbox did not take it
    unit._phase_wait = None  # waiting since then for the charge to stop before a switch
    unit._phase_hold = None  # it did not stop: no phase switch until then
    unit._watch = Watch()  # what the wallbox does after a command: someone else, or a car that takes nothing
    unit._stalled = False
    unit._fault = None  # the fault reported last, so a new one becomes an event once
    unit._drive_busy = False
    unit._goal = None  # the appointment's goal while the plan is in charge
    # The car's charge level between two readings of its cloud (memory only).
    unit._energy = Energy()
    unit._plug = PlugCounter()
    unit._plug_saved = 0.0
    unit._soc_reading: Reading | None = None
    unit._plugged_at = None  # when the car was plugged in, seen by this Energy Center
    unit._plug_soc = None  # the own car's last reading at that moment
    unit._eff: Efficiency | None = None  # learned charging losses, from sched["eff"]
    unit._meter = Meter()  # the wallbox's own meter as a record over time, when it has one
    unit._cons: Consumption | None = None  # consumption learned from drives, from sched["cons"]
    unit._plug_other = False  # another car was marked while plugged in this time
    unit._back = False  # plugged in again: the level it came back with is still to be learned
    unit._was_connected = None
    unit._soc_seen = {}  # each source's value and since when
    unit._soc_missed = None  # the reading after which the car charged without reporting a new level
    unit._sched_state = None  # the plan's state as last worked out
    unit._calendar_fails = 0  # reads of the calendar that failed in a row
    unit._car_busy = False
    # Departures read from a calendar (memory only, read every 15 minutes).
    unit._calendar = []
    unit._calendar_read = None
    unit._notified = None  # the line sent last and when
    # After a start: the plan's goal is memory only, so until the scheduler has run once a
    # running charge is not stopped (memory only).
    unit._started = time.monotonic()
    unit._sched_ran = False
    unit._beat = None  # when the current went to the wallbox last
    unit._failsafe = None  # (timeout, current) the failsafe script got last
    unit._failsafe_try = None  # when it failed last: tried again after ten minutes
    unit._let_go = False  # the wallbox was left as the settings say: the Energy Center is done with it
    # Dry run (memory only): what the Energy Center would have the wallbox do, what it does, and when last.
    unit._dry = None
    unit._dry_real = None
    unit._dry_t = None
    unit._load_cap = LoadCap()
    unit._load_held = None  # what the load limit holds the car back to
    unit._car_idle = unit._car_passed = None  # the car took nothing with sun enough: the devices may have it
    unit._claim = (0.0, 0.0)  # W it decided to draw at its last turn, and of that from the grid (several wallboxes)


def load_car_sched(unit: Any, stored: dict[str, Any]) -> None:
    """Take over a stored schedule, with what older versions kept differently."""
    unit.sched.update({k: stored[k] for k in unit.sched if k in stored})
    # Version 1 had one time for every day.
    if stored.get("ready_by") and not stored.get("week"):
        unit.sched["week"] = [{"t": stored["ready_by"], "goal": None, "unit": "%"}] * 7
    # Up to version 3, one single one-off date; now one entry per date that differs from the week.
    if isinstance(stored.get("once"), dict) and not stored.get("days"):
        unit._set_once(stored["once"])
    if not isinstance(unit.sched.get("days"), dict):
        unit.sched["days"] = {}
    unit._migrate_choice(stored)
    unit._plug = PlugCounter(unit.sched.get("plug"))
    # Entries about an outside target entity, which no longer exists.
    unit.sched["log"] = [e for e in unit.sched.get("log") or [] if not (
        e.get("k") in ("target", "own_target") or (e.get("k") == "pause" and e.get("what") == "target")
        or (e.get("k") == "fail" and "target" in e))]


async def async_load_car(unit: Any, stored: Any) -> None:
    """The rest of loading one car: the target from the setup once, and the sessions."""
    # The target level lives in the Energy Center (its own number and the Auto page). A level from
    # the setup, where it used to be set, becomes the own one once.
    if unit.sched.get("target") is None and unit.conf.get(CONF_EV_TARGET) is not None:
        unit.sched["target"] = float(unit.conf[CONF_EV_TARGET])
        await unit._store.async_save(unit.sched)
    done = await unit._sessions_store.async_load()
    if isinstance(done, dict):
        unit.sessions = SessionTracker(done.get("sessions"), done.get("current"))
        unit.plug_log = PlugLog(done.get("plug"))
    # The drives learned before they were kept for longer.
    unit.drives = list((done.get("drives") if isinstance(done, dict) else None) or unit.sched.get("cons") or [])


class BoxConf(Mapping[str, Any]):
    """The settings as one further wallbox sees them: its own ``ev_*`` keys over the shared rest; or a
    further storage with the ``keys`` of its kind.

    A key of those it does not have is missing, never the first one's.
    """

    def __init__(self, shared: Mapping[str, Any], own: Mapping[str, Any], keys: frozenset[str] = EV_KEYS) -> None:
        self._shared, self._own, self._keys = shared, own, keys

    def __getitem__(self, key: str) -> Any:
        if key in self._keys:
            return self._own[key]
        return self._shared[key]

    def __iter__(self) -> Iterator[str]:
        yield from (k for k in self._shared if k not in self._keys)
        yield from (k for k in self._own if k in self._keys)

    def __len__(self) -> int:
        return sum(1 for _ in self)


# What a further wallbox takes from the coordinator: the house's once-only state and helpers.
# A further wallbox's entities whose changes trigger a recalculation.
BOX_TRACKED = (CONF_EV_POWER, CONF_EV_SOC, "ev_car_limit", "ev_mode_entity", "ev_connected", "ev_car_plugged", "ev_current",
               "ev_enable", "ev_enabled_state", "ev_fault", "ev_status", "ev_consumption_entity", "ev_phase_switch",
               "ev_capacity_entity")

HUB = (
    # Home Assistant and the coordinator's plumbing
    "hass", "config_entry", "events", "data", "closing", "_ha_starting", "stale", "stale_after_s",
    "async_update_listeners", "async_refresh", "async_request_refresh", "payload",
    # prices, history, balance and tariff comparison
    "tariffs", "grid_fee", "source", "longterm", "spot_history", "forecast_log", "_forecast_store", "load_log", "_load_store", "load_course", "_course_store",
    "_history", "_history_lock", "_balance", "_balance_lock", "_days", "_periods", "_years", "_longterm_lock", "_tariff",
    "price_eur_kwh", "newest_price", "price_factor", "_price_read", "async_history", "async_balance", "async_balance_period",
    "async_balance_day", "async_balance_years", "async_tariff", "feed_in_eur_kwh", "feed_in_function", "_newest_feed_in",
    # weather
    "_temps", "_temps_read", "_day_highs", "temp_at", "_async_read_weather", "async_forecast_temps", "async_day_highs", "async_workdays", "_workdays", "_workdays_of",
    # the home and the balcony battery, the house's other loads
    "car_help", "bat_first", "cautious_share", "house_battery_possible", "async_house_release", "_house_done", "plants", "batteries",
    "async_banks_let_go",
    "surplus_w", "surplus_of", "settings", "limit_of", "limits", "name_of", "label_of", "icon_of", "_state", "_is_stale",
    # the grid: load limit and §14a (each wallbox's share: load_amps and throttle_amps, its own)
    "throttled", "throttle_w", "load_room", "load_limited", "_over_since", "_note_overload", "_yielding_w",
    "_check_throttle", "throttle_view", "load_overloaded", "_device_draw",
)


def _forward(name: str) -> property:
    def get(self: Wallbox) -> Any:
        return getattr(self.hub, name)

    def put(self: Wallbox, value: Any) -> None:
        setattr(self.hub, name, value)

    return property(get, put, doc=f"The coordinator's {name}.")


class Wallbox(BaseMixin, CarMixin, CarCheckMixin, ChargesMixin, PlanMixin, WallboxMixin, LoadMixin):
    """A further wallbox and its car (the first one is the coordinator itself)."""

    # How the devices see this wallbox's car (the house's allocation asks every wallbox).
    _car_for_devices = HouseMixin._car_for_devices
    _car_takes_none = HouseMixin._car_takes_none
    # What the panel shows of it: the same as of the first one.
    _ev_payload = ReportMixin._ev_payload
    _sync_issues = ReportMixin._sync_issues
    _soc_report_missed = ReportMixin._soc_report_missed
    _delays = ReportMixin._delays

    def _ev_sources(self) -> dict[str, float] | None:
        """Where its power comes from: the house's shares, while it draws."""
        if not ((self._inputs.ev if self._inputs else None) or 0) > 100:
            return None
        return ReportMixin._ev_sources(self.hub) if self.hub.data is not None and (self.hub.data.ev or 0) > 100 else self._shares()

    def _shares(self) -> dict[str, float] | None:
        snap = self.hub.data
        if snap is None:
            return None
        parts = {"pv": snap.pv_to_house, "bat": snap.battery_to_house, "grid": snap.grid_to_house}
        total = sum(parts.values())
        return {k: round(v / total, 3) for k, v in parts.items()} if total > 0 else None

    def __init__(self, hub: Any, box_id: str, own: Mapping[str, Any]) -> None:
        self.hub = hub
        self.box_id = box_id
        self.name = str(own.get("name") or box_id)
        self.conf = BoxConf(hub.conf, own)
        self.sched = car_sched()
        init_car_state(self, hub.hass, f"_{box_id}")
        self._inputs: Inputs | None = None
        self._tick_hour: int | None = None
        self._issues_since = notes.Since()
        self._issues: dict[str, dict[str, str]] = {}  # its notes in the repairs shown now

    @property
    def inputs(self) -> Inputs | None:
        """The house's readings with this wallbox's power and its car's level."""
        return self._inputs

    def observe(self, snapshot: Any) -> None:
        """The car's part of an update, after the coordinator has read the house."""
        hub = self.hub
        if hub.inputs is None:
            self._inputs = None
            return
        ev_w = self._watts(self.conf.get(CONF_EV_POWER))
        now = dt_util.utcnow()
        self._energy.observe(now, ev_w)
        self._meter.observe(now, self._meter_kwh())
        self._inputs = dataclasses.replace(hub.inputs, ev=ev_w, ev_soc=self._ev_soc())
        self._track_session(snapshot)
        self._check_plug()
        self._check_this_charge()
        self._check_amount()
        if self.sched.get("auto") and hub.hass.is_running:
            hub.hass.async_create_task(self._async_run_schedule(), eager_start=True)

    def tick(self) -> None:
        """Every 30 seconds, as the coordinator does for the first wallbox; driven with all of them."""
        hass = self.hub.hass
        if self._inputs is not None:
            now = dt_util.utcnow()
            self._energy.observe(now, self._inputs.ev)
            self._meter.observe(now, self._meter_kwh())
            self._inputs.ev_soc = self._ev_soc()
        self._track_session()
        hour = dt_util.now().hour
        if self.sched.get("auto") and hour != self._tick_hour:
            self._tick_hour = hour
            hass.async_create_task(self._async_run_schedule(), eager_start=True)
        elif not self.sched.get("auto") and self.sched.get("release_pending"):
            hass.async_create_task(self._async_retry_release(), eager_start=True)
        if self.conf.get(CONF_EV_POWER):
            hass.async_create_task(self.async_care_for_car(), eager_start=True)

    async def async_release_replaced(self, new: Mapping[str, Any] | None) -> list[str]:
        """The settings are about to change: a wallbox that goes or gets other entities is handed
        back first. ``new``: its new settings, None when it is removed."""
        lost = await self._async_release_box(BoxConf(self.hub.conf, new or {}))
        await self._store.async_save(self.sched)
        return lost

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            load_car_sched(self, stored)
        await async_load_car(self, stored)


for _name in HUB:
    setattr(Wallbox, _name, _forward(_name))
