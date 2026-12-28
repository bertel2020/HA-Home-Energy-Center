"""The car: charge level, losses, consumption, weather, calendar and its own charge limit."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import math
import time
from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_EV_CAR_PLUGGED, CONF_EV_CONNECTED, CONF_EV_CONSUMPTION, CONF_EV_TARGET, CONF_EV_CAR_LIMIT, CONF_EV_CAR_LIMIT_WRITE,
    CONF_EV_CONSUMPTION_ENTITY, CONF_EV_REFRESH, CONF_EV_SOC_MORE, CONF_EV_ENERGY, CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_WEATHER, CONF_OUTDOOR_TEMP,
    CONF_EV_COLD_SENSOR, CONF_EV_ODOMETER, DEFAULT_EV_CONSUMPTION, DEFAULT_EV_TARGET, CONF_EV_SOC, OTHER_HINT_KWH, OTHER_PLUG_DELAY,
)
from ..carstate import Consumption, Efficiency, Energy, Reading, consumption, estimate, newest, should_refresh
from ..planner import calendar_departures, cold_factor, to_celsius
from ..model import plug_state
from .common import CALL_TIMEOUT_S, _LOGGER


class CarMixin:
    """The car: charge level, losses, consumption, weather, calendar and its own charge limit."""

    def _box_tag(self) -> dict[str, str]:
        """What names a further wallbox in an event; the first one's stay as they were."""
        return {"box": self.box_id, "wb": self.name} if self.box_id else {}

    def ev_target(self) -> float | None:
        """Target charge level: the Energy Center's own (Auto page, its number), else the value of the setup."""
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
                cur["pct"] = cur.get("pct", 0.0) + sample["rise"]
                cur["pct_kwh"] = cur.get("pct_kwh", 0.0) + sample["kwh"]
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
        sample = self.consumption_learn.learn(left, came, self._odometer(), cap, cold, dt_util.utcnow())
        if sample is not None:
            self.sched["cons"] = self.consumption_learn.samples
            self.keep_drive(sample)
        self.sched["left"] = None
        self._store.async_delay_save(lambda: self.sched, 5)

    def cons_info(self) -> dict[str, Any]:
        """For the panel: what was learned from the drives, and where the consumption comes from now."""
        v, n = self.consumption_learn.value()
        src = "sensor" if self._consumption_read() is not None else "learned" if v is not None else "fixed"
        return {"learned": None if v is None else round(v, 1), "n": n, "from": src, "odometer": bool(self.conf.get(CONF_EV_ODOMETER)),
                "cold": self.ev_consumption() != self.ev_consumption_base()}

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
        """Outside temperature in °C at that time: the weather's hourly forecast near it, else what it is now.

        What it is now comes from the sensor at the house first, then from the weather."""
        if at is not None and self._temps and self._temp_now(self.conf.get(CONF_EV_WEATHER)) is not None:
            near = min(self._temps, key=lambda x: abs((x[0] - at).total_seconds()))
            if abs((near[0] - at).total_seconds()) <= 2 * 3600:
                return near[1]
        now = self._temp_now(self.conf.get(CONF_OUTDOOR_TEMP))
        return self._temp_now(self.conf.get(CONF_EV_WEATHER)) if now is None else now

    def _temp_now(self, eid: str | None) -> float | None:
        """What a weather entity or a temperature sensor says now, in °C."""
        st = self._state(eid) if eid else None
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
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

    async def async_forecast_temps(self) -> list[tuple[Any, float]]:
        """(time, °C) of the weather's hourly forecast; empty for a temperature sensor."""
        await self._async_read_weather()
        return list(self._temps)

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
        """The Energy Center may raise the car's own limit: allowed in the settings, and a number it can set."""
        c = self.conf
        st = self._state(c.get(CONF_EV_CAR_LIMIT))
        return bool(c.get(CONF_EV_CAR_LIMIT_WRITE)) and st is not None and st.domain in ("number", "input_number")

    def _limit_want(self) -> float | None:
        """The level the Energy Center charges to: full, the appointment's goal, or the target."""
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
        """Raise the car's limit to the level the Energy Center charges to, and put it back afterwards.

        A value set in the car or its app since then stays: the Energy Center lets go of it. The old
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
