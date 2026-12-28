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

from ..const import CONF_BALCONIES, CONF_BATTERIES, CONF_WALLBOXES
from ..const import (
    CONF_AWAY_ENTITY, CONF_GRID_CURRENT, CONF_GRID_THROTTLE,
    BALCONY_SETTINGS, BATTERY_SETTINGS, CONF_EV_CAR_PLUGGED, CONF_EV_CONNECTED, CONF_EV_MODE_ENTITY, CONF_EV_TARGET, CONF_EV_CAR_LIMIT,
    CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_ENABLED_STATE, CONF_EV_FAULT, CONF_EV_STATUS, CONF_EV_CONSUMPTION_ENTITY, CONF_EV_SOC_MORE,
    CONF_EV_PHASE_SWITCH, SCHEDULE_STORE_VERSION, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS,
    CONF_EV_POWER, CONF_EV_SOC, CONF_FEED_IN_ENTITY, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_EV_CAPACITY_ENTITY,
    CONF_PRICE_ENTITY, CONF_PV_EXTRAS, CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES, DOMAIN, REFRESH_COOLDOWN_S, STALE_CHECK_INTERVAL_S,
    CONF_BATTERY_FAULT, CONF_BATTERY_TEMP, CONF_BALCONY_FAULT, CONF_BALCONY_INVERT, CONF_BALCONY_MODE,
    CONF_BALCONY_OUTPUT, CONF_BALCONY_POWER, CONF_BALCONY_SOC, CONF_BALCONY_TEMP,
    CONF_BATTERY_GRID_CHARGE, CONF_BATTERY_LOCK, CONF_SWITCHED, COUNTERS_SAVE_S, COUNTERS_SHOW_S, SIGNAL_COUNTERS,
)
from ..bank import Smooth
from ..calibrate import ForecastLog
from .. import notes
from ..counters import Counters
from ..events import EventLog
from ..heating import LoadLog
from ..loadcourse import LoadCourse
from ..longterm import LongTerm
from ..source import Source
from ..gridfee import GridFee
from ..rates import Tariffs
from ..roles import all_pv, bank_power, bank_pv, homes, plants
from ..spot import SpotHistory
from ..model import Cell, Inputs, Snapshot, compute, cost_rate
from .away import AwayMixin
from .appliances import ApplianceMixin
from .balcony import BalconyMixin
from .baseload import BaseLoadMixin
from .base import BaseMixin
from .box import BOX_TRACKED, Wallbox, async_load_car, car_sched, init_car_state, load_car_sched
from .car import CarMixin
from .carcheck import CarCheckMixin
from .cheap import CheapMixin
from .charges import ChargesMixin
from .common import _LOGGER
from .daycost import DayCostMixin
from .devices import FIRST_AFTER_S, DeviceCheckMixin
from .plant import PlantCheckMixin
from .review import ReviewMixin
from .whatif import WhatIfMixin
from .prepay import PrepayMixin
from .push import PushMixin
from .heatpump import HeatPumpMixin
from .house import HouseMixin
from .load import LoadMixin
from .light import LightMixin
from .plan import PlanMixin
from .voice import VoiceMixin
from .stores import BANK_SCHED_DEFAULTS, HomeBattery, Plant, init_bank_state
from .report import ReportMixin
from .weekly import WeeklyMixin
from .daily import DailyMixin
from .wallbox import PHASE_TRIES, WallboxMixin  # noqa: F401  (tests read PHASE_TRIES here)

type HomeEnergyCenterConfigEntry = ConfigEntry[HomeEnergyCenterCoordinator]


# Over the load limit the wallbox and the switches are looked at this often.
SHED_EVERY_S = 10


class HomeEnergyCenterCoordinator(
    BaseMixin,
    CarMixin,
    CarCheckMixin,
    ChargesMixin,
    PlanMixin,
    WallboxMixin,
    BalconyMixin,
    HeatPumpMixin,
    HouseMixin,
    ApplianceMixin,
    LoadMixin,
    LightMixin,
    CheapMixin,
    VoiceMixin,
    ReportMixin,
    WeeklyMixin,
    DailyMixin,
    DeviceCheckMixin,
    PlantCheckMixin,
    BaseLoadMixin,
    DayCostMixin,
    ReviewMixin,
    WhatIfMixin,
    PrepayMixin,
    PushMixin,
    AwayMixin,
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
        self._light_init()
        self._cheap_init()
        self._push_init()
        self._away_init()
        self._voice_init()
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
        self._device_days: tuple[Any, dict[str, Any]] | None = None  # (day it counts up to, the devices' days)
        self._device_rows: list[dict[str, Any]] | None = None  # what the device check made of them
        self._device_lock = asyncio.Lock()
        self._device_next = time.monotonic() + FIRST_AFTER_S
        self._base_init()
        self._daycost_init()
        self._prepay_init()
        self._plant_init()
        self._review_init()
        self._whatif_init()
        # Charging scheduler: what the user asked for (stored) and what it did (memory only); the car's
        # keys (box.CAR_SCHED_DEFAULTS), and the house's, which only the first wallbox's schedule holds.
        self.sched: dict[str, Any] = {
            **car_sched(),
            "throttle_since": None,  # §14a: since when the grid operator throttles
            # From which charge level the home battery may help the car (None: never).
            "bat_help": None,
            # Home battery and switched devices: their automations, and what the Energy Center switched
            # and has to switch back ({key: {"entity", "prior", "at"}}).
            "house_bat_on": False, "house_dev_on": False, "house_hp_on": False, "house_set": {},
            "hp_why": None,  # why the heat pump is blocked or raised: sun, cheap, dear, throttle
            # What someone else took over ({key: entity}) and when a device went off ({entity: time}).
            "house_skip": {}, "house_switched": {},
            "bats_on": {},  # the further home batteries' automations ({id: on})
            "voice": True,  # answers questions over Assist and in the search
            **BANK_SCHED_DEFAULTS,  # the first balcony storage's control
            # Appliances with a start window: each one's run ({power sensor: Job.to_dict()}) and the
            # programme learnt from its runs ({power sensor: {"profile", "seconds", "runs", "at"}}).
            "appliances": {}, "appliance_programs": {},
            # Weekly report: this week's and last week's count of appliance runs and heat pump hours
            # ({"from", "ap": {"n", "kwh"}, "hp": {"boost", "block"}}), and the Monday of the last one sent.
            "tally": None, "tally_prev": None, "report_sent": None,
            "cheap_sent": None,  # the day of the last message about cheap electricity
            # Notices on the phone: what was told already ({key: when}), and what waits for the morning (push.py).
            "push_sent": {}, "push_wait": [],
            # What the automation did per local day ({"2026-12-24": {"charge": {...}, "runs": [...]}}, see daily.py);
            # not "days", which holds the car's departures by date.
            "auto_days": {},
            # Device check: what the user called all right ({power sensor: kWh in 30 days then}).
            "device_fine": {},
            # What the search for the base load found, the day of the last thing that may stay off, the base load
            # before it, and whether its effect was told ({"found": [...], "day", "before", "told"}, see baseload.py).
            "baseload": {},
            # Plant check, per storage and roof: since when it is less, and what the user said of it (plant.py).
            "plant": {},
            # What is paid to the supplier each month, and when its year begins (prepay.py); None: not entered, no check.
            "prepay": None,
            # Nobody at home: the period by hand, the running and the last one, and the earlier ones (away.py).
            "away": {},
        }
        # The first wallbox's memory: the coordinator is that wallbox (further ones: box.Wallbox).
        init_car_state(self, hass)
        self.hub = self
        self.boxes: list[Any] = [self]  # in their order: the first one gets the sun first
        self.box_id = ""
        # Balcony plants and home batteries: the first one of each is the coordinator too (further ones: stores.py).
        self.store_id = ""
        self.plants: list[Any] = [self, *(Plant(self, own) for own in self.conf.get(CONF_BALCONIES) or [])]
        self.batteries: list[Any] = [self, *(HomeBattery(self, own) for own in self.conf.get(CONF_BATTERIES) or [])]
        self._banks_grid = Smooth()  # the grid while several balcony storages are driven together
        self._hp_counted: float | None = None  # monotonic time the heat pump was last counted
        self._day_counted: float | None = None  # and what the automation holds, for the day
        self._history_lock = asyncio.Lock()
        self._payload: dict[str, Any] | None = None  # built once per update, shared by all panels
        self._tick_hour: int | None = None
        self.events = EventLog()
        # Forecast and measured solar yield per hour, to tune the forecast to the own system.
        self.forecast_log = ForecastLog()
        self._forecast_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.forecast_log")
        # Temperature and house energy per day, to move the load forecast on colder days.
        self.load_log = LoadLog()
        self._load_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.load_log")
        # What the load forecast said and what the house used per day, to rate the forecast.
        self.load_course = LoadCourse()
        self._course_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.load_course")
        # kWh and cost counters, shown as entities.
        self.counters = Counters()
        self._counters_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.counters")
        self._counters_pending = False  # a write is due: asking again would push it out forever
        self._counters_shown: float | None = None
        self.stale_after_s = 60 * float(self.conf.get(CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES))
        self._issues_since = notes.Since()
        self._issues: dict[str, dict[str, str]] = {}  # the notes in the repairs shown now
        self._temps: list[tuple[Any, float]] = []  # hourly temperatures of the weather forecast, in °C
        self._temps_read: float | None = None
        self._day_highs: dict[Any, float] = {}  # local day -> highest temperature forecast for it, in °C
        self._ha_starting = not hass.is_running  # Home Assistant itself starts, not just a reload
        self._report_failed = False  # events and notes could not be worked out: logged once
        init_bank_state(self)
        self._house_init()
        self._appliance_init()
        self._over_since: float | None = None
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
        ids += [c.get(CONF_GRID_THROTTLE), c.get(CONF_AWAY_ENTITY)]
        ids += c.get(CONF_EV_SOC_MORE) or []
        ids += [c.get(ent) for _, ent, _ in (*BATTERY_SETTINGS, *BALCONY_SETTINGS)] + [c.get(CONF_FEED_IN_ENTITY)]
        ids += all_pv(c) + c.get(CONF_CONSUMERS, [])
        for extra in (c.get(CONF_PV_EXTRAS) or {}).values():
            ids += [extra.get("status"), extra.get("fault"), *(extra.get("strings") or [])]
        for x in c.get(CONF_BATTERIES) or []:
            ids += [x.get(k) for k in (CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_BATTERY_FAULT, CONF_BATTERY_TEMP, CONF_BATTERY_LOCK,
                                       CONF_BATTERY_GRID_CHARGE, *(ent for _, ent, _ in BATTERY_SETTINGS))]
        for x in c.get(CONF_BALCONIES) or []:
            ids += [x.get(k) for k in (CONF_BALCONY_POWER, CONF_BALCONY_SOC, CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE, CONF_BALCONY_FAULT,
                                       CONF_BALCONY_TEMP, *(ent for _, ent, _ in BALCONY_SETTINGS))]
        for box in c.get(CONF_WALLBOXES) or []:
            ids += [box.get(k) for k in BOX_TRACKED] + list(box.get(CONF_EV_SOC_MORE) or [])
        return [i for i in dict.fromkeys(ids) if i]

    async def async_load_schedule(self) -> None:
        """Read the scheduler's settings; before the first refresh, so the first payload has them."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            load_car_sched(self, stored)
            self._split_days()
            self._house_load()
        await async_load_car(self, stored)
        for own in self.conf.get(CONF_WALLBOXES) or []:
            box = Wallbox(self, own["id"], own)
            await box.async_load()
            self.boxes.append(box)
        for plant in self.plants[1:]:
            await plant.async_load()
        fc = await self._forecast_store.async_load()
        if isinstance(fc, dict) and isinstance(fc.get("rows"), dict):
            source = fc.get("source")
            self.forecast_log = ForecastLog(fc["rows"], source if isinstance(source, list) else None)
        load = await self._load_store.async_load()
        if isinstance(load, dict) and isinstance(load.get("rows"), dict):
            self.load_log = LoadLog(load["rows"])
        course = await self._course_store.async_load()
        if isinstance(course, dict):
            self.load_course = LoadCourse(course)
        self.counters = Counters(await self._counters_store.async_load())

    async def async_forget_control(self) -> None:
        """The integration is deleted: set up again, it must not go on switching where this one stopped,
        and the counters begin at 0. The charging history and what was learned stay."""
        self.sched.update(
            auto=False, mode="pv", strategy=self.sched.get("prefer") or "cheap", hold=False, single=False, back=None,
            restore=None, last_set=None, paused_until=None, release_pending=None, foreign=None, dry_run=False,
            bank_on=False, bank_foreign=None, bank_prior=None, bank_mode_sent=None, bank_release=False,
            house_bat_on=False, bats_on={}, house_dev_on=False, house_set={}, house_skip={}, house_switched={},
        )
        await self._store.async_save(self.sched)
        for box in self.boxes[1:]:
            box.sched.update(auto=False, mode="pv", strategy=box.sched.get("prefer") or "cheap", hold=False, single=False,
                             back=None, restore=None, last_set=None, paused_until=None, release_pending=None, foreign=None,
                             dry_run=False)
            await box._store.async_save(box.sched)
        for plant in self.plants[1:]:
            plant.sched.update(bank_on=False, bank_foreign=None, bank_prior=None, bank_mode_sent=None, bank_release=False)
            await plant._store.async_save(plant.sched)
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
    def save_load_course(self) -> None:
        self._course_store.async_delay_save(self.load_course.data, 60)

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
        self.voice_start()

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        self._note_meter(event.data["entity_id"])
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    @callback
    def _on_tick(self, _now: Any) -> None:
        if self.inputs is not None:
            self._energy.observe(dt_util.utcnow(), self.inputs.ev)
            self._meter.observe(dt_util.utcnow(), self._meter_kwh())
            self.inputs.ev_soc = self._ev_soc()
        self._track_session()
        self._count(self.data)
        self._check_light()
        self._check_voice()
        # Once a minute: following every reading would fill the recorder.
        if self._counters_shown is None or time.monotonic() - self._counters_shown >= COUNTERS_SHOW_S:
            self._counters_shown = time.monotonic()
            async_dispatcher_send(self.hass, f"{SIGNAL_COUNTERS}_{self.config_entry.entry_id}")
        self._check_away()
        self._report()
        self._check_devices()
        self._check_prepay()
        self._check_plant()
        self._check_push()
        if self.report_due():
            self.hass.async_create_task(self.async_report_tick(), eager_start=True)
        if self.cheap_due():
            self.hass.async_create_task(self.async_cheap_tick(), eager_start=True)
        if self.stale_after_s and self._stale_ids() != self.stale:
            self.hass.async_create_task(self.async_request_refresh(), eager_start=True)
        # A new hour is a new slot of the charging plan.
        hour = dt_util.now().hour
        if self.sched.get("auto") and hour != self._tick_hour:
            self._tick_hour = hour
            self.hass.async_create_task(self._async_run_schedule(), eager_start=True)
        elif not self.sched.get("auto") and self.sched.get("release_pending"):
            self.hass.async_create_task(self._async_retry_release(), eager_start=True)
        if self.any_own_control:
            self.hass.async_create_task(self.async_drive_all(), eager_start=True)
        if self.conf.get(CONF_EV_POWER):
            self.hass.async_create_task(self.async_care_for_car(), eager_start=True)
        if any(bank_power(x) for x in plants(self.conf)):
            self.hass.async_create_task(self.async_bank_tick(), eager_start=True)
        if self.any_house_battery or self.house_devices_possible or self.heat_pump_possible or self.sched.get("house_set"):
            self.hass.async_create_task(self.async_house_tick(), eager_start=True)
        if self.appliance_ids:
            self.hass.async_create_task(self.async_appliance_tick(), eager_start=True)
        for box in self.boxes[1:]:
            box.tick()

    @callback
    def _report(self) -> None:
        """Events and notes. A fault in here must never keep the wallbox, batteries and devices from being driven."""
        try:
            self._observe_events()
            for box in self.boxes:
                box._sync_issues()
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
            more=[
                *(Cell(id=x["id"], w=self._watts(x[CONF_BATTERY_POWER], x.get(CONF_BATTERY_INVERT, False)), soc=self._number(x.get(CONF_BATTERY_SOC)))
                  for x in homes(c)[1:] if x.get(CONF_BATTERY_POWER)),
                *(Cell(id=x["id"], w=self._watts(bank_power(x), x.get(CONF_BALCONY_INVERT, False)), soc=self._number(x.get(CONF_BALCONY_SOC)),
                       balcony=True, pv=bank_pv(x)) for x in plants(c)[1:] if bank_power(x)),
            ],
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
        for box in self.boxes[1:]:  # further wallboxes: their power, car and charges
            box.observe(snapshot)
        if self.sched.get("auto") and self.hass.is_running:
            self.hass.async_create_task(self._async_run_schedule(), eager_start=True)
        # §14a: the grid operator's signal comes or goes: the wallbox and the battery follow at once.
        if self.hass.is_running and self._check_throttle():
            if self.any_own_control:
                self.hass.async_create_task(self.async_drive_all())
            if self.any_house_battery or self.heat_pump_possible or self.sched.get("house_set"):
                self.hass.async_create_task(self.async_house_tick())
        # Over the load limit: act now, not at the next tick.
        if self.hass.is_running and self.load_overloaded() and time.monotonic() - self._shed_at >= SHED_EVERY_S:
            self._shed_at = time.monotonic()
            if self.sched.get("house_set"):
                self.hass.async_create_task(self.async_house_tick())
            if self.any_own_control:
                self.hass.async_create_task(self.async_drive_all())
        return snapshot

    @property
    def any_own_control(self) -> bool:
        return any(b.own_control for b in self.boxes)

    async def async_drive_all(self) -> None:
        """Every wallbox the Energy Center drives, in their order: each takes its share of the sun,
        the load limit's room and the §14a allowance after the ones before it."""
        for box in list(self.boxes):
            if box.own_control:
                await box.async_drive_charger()

    @callback
    def async_update_listeners(self) -> None:
        self._payload = None
        super().async_update_listeners()
