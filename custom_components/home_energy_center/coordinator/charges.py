"""Charging sessions, the amount of this charge, prices, history and balance."""

from __future__ import annotations

from datetime import date, timedelta
import time
from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_EV_ENERGY, CONF_EV_COLD_SENSOR, CONF_EV_POWER, CONF_FEED_IN, CONF_FEED_IN_ENTITY, CONF_PRICE, CONF_PRICE_ENTITY,
    DEFAULT_FEED_IN_CT, DEFAULT_PRICE_CT, HISTORY_TTL_S, PRICE_UNITS,
)
from ..balance import async_get_balance, async_get_day, async_get_period, async_get_years
from ..tariff_data import async_get_tariff, async_prefetch_spot
from ..carstate import consumption
from ..charger import VOLTS
from ..gain import compare
from ..sessions import SessionTracker, rollup, summary
from ..history import async_get_history
from ..planner import cold_factor
from ..rates import RateAt
from ..source import within_budget
from ..model import Snapshot

MAX_DAYS_KEPT = 400  # earlier days kept per hour of the balance: a year and a bit
BALANCE_LAG = timedelta(minutes=10)  # after the hour: the balance counts it from then on


class ChargesMixin:
    """Charging sessions, the amount of this charge, prices, history and balance."""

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
        connected = self.ev_connected()
        if connected:  # without a plug signal nothing says when "right away" would have begun
            self.plug_log.observe(now, self.price_eur_kwh(), self.surplus_of(snap), self.inputs.ev or 0.0)
        goal = (self.sessions.current or {}).get("goal")
        done = self.sessions.observe(now, self.inputs.ev, shares, self.price_eur_kwh(), self.inputs.ev_soc, connected,
                                     self._meter_kwh(), self._session_tags())
        cur = self.sessions.current
        if cur is not None and (self.inputs.ev or 0.0) > 100 and self.throttled:
            cur["throttled"] = True  # §14a: the grid operator held this charge back for a while
        if cur is not None and (self.inputs.ev or 0.0) > 100 and self.sched.get("auto") and self._goal is not None:
            cur["goal"] = self._goal  # what it is charging towards, not what comes next
        if done is not None:
            done.update(compare(self.plug_log, done, self.ev_max_kw() * 1000, goal, connected is False))
            s = summary(done)
            self.events.add(now, "ev_charged", name=self.car_name(), kwh=s["kwh"],
                            pv=round(s["pv_share"] * 100), eur=s["cost_eur"], soc=s["soc_to"], **self._box_tag())
        if connected is False:
            self.plug_log.reset()
        mono = time.monotonic()
        self._count_plug(now, done is not None)
        if done is not None or had != (self.sessions.current is not None):
            self._sessions_store.async_delay_save(self._session_data, 1)
            self._sessions_saved = mono
        elif (self.sessions.current is not None or self.plug_log.data is not None) and mono - self._sessions_saved >= 600:
            # Delaying again on every reading would push the write out forever.
            self._sessions_store.async_delay_save(self._session_data, 1)
            self._sessions_saved = mono

    def _session_data(self) -> dict[str, Any]:
        return {**self.sessions.store(), "plug": self.plug_log.data, "drives": self.drives}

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
        """The current "now" charges with when a fixed one is chosen; None: the Energy Center picks it."""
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

    async def async_save_schedule(self) -> None:
        """Write the schedule now; on unload, so a delayed write cannot overwrite what the next one saves."""
        await self._store.async_save(self.sched)

    async def async_save_sessions(self) -> None:
        """Write the charging sessions and the forecast log now; on unload, so a reload loses nothing."""
        await self._sessions_store.async_save(self._session_data())
        await self._forecast_store.async_save(self.forecast_log.data())
        await self._load_store.async_save({"rows": self.load_log.rows})
        await self._course_store.async_save(self.load_course.data())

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

    def price_eur_kwh(self) -> float | None:
        """Current import price: the newest tariff's, or that of an earlier one until the newest begins,
        with the grid fee of this quarter hour (module 3)."""
        now = dt_util.utcnow()
        rate = self.tariffs.rate("price", now)
        return (self.newest_price() if rate is None else rate) + self.grid_fee.shift(now)

    def price_measured(self) -> float | None:
        """Like ``price_eur_kwh``, but None while the price entity has no value: the fixed price in its
        place must not be compared with real ones."""
        if self.conf.get(CONF_PRICE_ENTITY) and self._price_read(CONF_PRICE_ENTITY) is None and self.tariffs.rate("price", dt_util.utcnow()) is None:
            return None
        return self.price_eur_kwh()

    def newest_price(self) -> float:
        """The price as set; an entity in ct/kWh or EUR/kWh wins, the fixed price is the fallback."""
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

    async def async_history(self, ttl_s: float = HISTORY_TTL_S) -> dict[str, Any]:
        """Timeline data, cached per hour and for a few minutes (several panels share it); sensors accept an older one."""
        now = dt_util.utcnow()
        hour = now.replace(minute=0, second=0, microsecond=0)
        async with self._history_lock:  # panel and automation may ask at the same time
            cached = self._history
            if cached and cached[0] == hour and (now - cached[1]).total_seconds() < ttl_s:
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
        # Where the counters come from belongs to it: another answer of Zeitarchiv is another balance.
        key = (now.date(), (dt_util.utcnow() - BALANCE_LAG).replace(minute=0, second=0, microsecond=0), self.source.key(self.conf))
        async with self._balance_lock:  # several panels at once: added up once
            if self._balance and self._balance[0] == key:
                return self._balance[1]
            result = await async_get_balance(self.hass, self)
            self._balance = (key, result)
        self.async_update_listeners()  # the tariff tip depends on it
        return result

    async def async_balance_period(self, unit: str, offset: int) -> dict[str, Any]:
        """An earlier month or year and the same one a year before; kept like the balance."""
        balance = await self.async_balance()
        if not balance.get("available"):
            return {"available": False}
        bkey = self._balance[0]  # of this balance: no wait between
        view = await self.longterm.async_prepare(self.conf, balance.get("first_month"), self.source)  # may take a while: not under the lock
        async with self._longterm_lock:  # not the balance's: that stays free while years and months are added up
            key = (bkey, view.key)
            if self._periods[0] != key:
                self._periods = (key, {})
            kept = self._periods[1]
            if (unit, offset) not in kept:
                with within_budget(self.source.budget):
                    kept[unit, offset] = await async_get_period(self.hass, self, view, unit, offset, balance)
            return kept[unit, offset]

    async def async_balance_day(self, day: date) -> dict[str, Any]:
        """One earlier day; kept like the months and years."""
        balance = await self.async_balance()
        if not balance.get("available"):
            return {"available": False}
        first = balance.get("first_month")
        if day > dt_util.now().date() or (first and day.isoformat() < f"{first}-01"):
            # Nothing to read there: answered without a query and without a place in the cache.
            return {"available": True, "day": day.isoformat(), "first_day": f"{first}-01" if first else None, "total": None, "hours": []}
        async with self._longterm_lock:
            if self._days[0] != self._balance[0]:
                self._days = (self._balance[0], {})
            if day not in self._days[1]:
                if len(self._days[1]) >= MAX_DAYS_KEPT:
                    self._days[1].pop(next(iter(self._days[1])))
                self._days[1][day] = await async_get_day(self.hass, self, day, balance)
            return self._days[1][day]

    async def async_balance_years(self, retry: bool = False, refresh: bool = False) -> dict[str, Any]:
        """Every year there is data for; kept like the balance. retry: ask Zeitarchiv again now if it gave no full answer.
        refresh: read everything from it anew, the closed years too (a tariff may have changed there)."""
        if refresh:
            self.longterm.archive.retry(force=True)
            self.source.refresh()
            self._balance, self._periods, self._years = None, (None, {}), None
        elif retry:
            self.longterm.archive.retry()
            self.source.retry()
        balance = await self.async_balance()
        if not balance.get("available"):
            return {"available": False}
        bkey = self._balance[0]
        view = await self.longterm.async_prepare(self.conf, balance.get("first_month"), self.source)
        async with self._longterm_lock:
            key = (bkey, view.key)
            if not self._years or self._years[0] != key:
                with within_budget(self.source.budget):
                    self._years = (key, await async_get_years(self.hass, self, view, balance))
            return self._years[1]

    async def async_tariff(self) -> dict[str, Any]:
        """Fixed against dynamic over the past year, kept until there is a new hour or day."""
        now = dt_util.now()
        key = (now.date(), (dt_util.utcnow() - BALANCE_LAG).replace(minute=0, second=0, microsecond=0))
        if not (self._tariff and self._tariff[0] == key):
            await async_prefetch_spot(self.hass, self)
        async with self._balance_lock:
            if self._tariff and self._tariff[0] == key:
                return self._tariff[1]
            result = await async_get_tariff(self.hass, self)
            if result.get("state") != "waiting" and not result.get("fetch_failed"):
                self._tariff = (key, result)
        return result

    def feed_in_eur_kwh(self) -> float:
        """Current feed-in tariff."""
        return self.feed_in_function()(dt_util.utcnow())

    def feed_in_function(self) -> RateAt:
        """Feed-in tariff per hour: earlier tariffs, then the value of now."""
        return self.tariffs.at("feed_in", self._newest_feed_in())

    def _newest_feed_in(self) -> float:
        """From its entity when that has a value, else the fixed one."""
        value = self._price_read(CONF_FEED_IN_ENTITY)
        return value if value is not None else float(self.conf.get(CONF_FEED_IN, DEFAULT_FEED_IN_CT)) / 100
