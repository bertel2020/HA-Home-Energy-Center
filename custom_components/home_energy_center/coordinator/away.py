"""Nobody at home: finds out when, keeps the period, and watches the empty house; the rules are in away.py."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timedelta
import time
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..away import (
    CALENDAR, DAY_EMPTY, DEVICE_SHARE, DEFAULT_AFTER_H, KEEP, MAX_DAYS, MIN_TOLD, PERSONS, Period, Watch, culprit, days_of, from_events, kind_of, odd_limit, says_away,
)
from ..const import CONF_AWAY_AFTER, CONF_AWAY_ENTITY, CONF_AWAY_WORD, CONF_BATTERY_GRID_CHARGE, CONF_EV_POWER, CONF_HP_DEVICE, CONF_PUSH_NOTIFY, DOMAIN
from ..planner import resting_departures
from .charges import BALANCE_LAG
from .common import CALL_TIMEOUT_S, _LOGGER

CALENDAR_AGAIN_S = 900
EVENTS_BACK = timedelta(days=30)  # an absence of several events in a row is seen from its begin
NOBODY: dict[str, Any] = {"manual": None, "skip": None, "since": None, "run": None, "last": None, "past": []}


def _iso(at: datetime | None) -> str | None:
    return dt_util.as_utc(at).isoformat(timespec="seconds") if at else None


def _at(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso) if iso else None


class AwayMixin:
    """The absence: one period at a time, by hand or from an entity."""

    def _away_init(self) -> None:
        self._away_found: tuple[tuple[str, str], list[Period]] | None = None  # the calendar's absences, None: not read yet
        self._away_read: float | None = None
        self._away_watch = Watch()
        self._away_sum: tuple[Any, dict[str, Any] | None] | None = None  # what the running absence used so far
        self._away_busy = False
        self._away_ahead: Any = None  # the periods the forecast was made with
        self._away_failed = False

    @property
    def _aw(self) -> dict[str, Any]:
        aw = self.sched.get("away")
        if not isinstance(aw, dict):
            aw = self.sched["away"] = {}
        for k, v in NOBODY.items():
            aw.setdefault(k, list(v) if isinstance(v, list) else v)
        return aw

    # ------------------------------------------------------------------ which period

    def _away_manual(self) -> Period | None:
        m = self._aw["manual"]
        return Period(_at(m["from"]), _at(m["to"]), rest=_at(m["from"])) if m else None  # type: ignore[arg-type]

    def _away_key(self) -> tuple[str, str]:
        return self.conf.get(CONF_AWAY_ENTITY) or "", self.conf.get(CONF_AWAY_WORD) or ""

    def _away_source(self, now: datetime) -> tuple[Period | None, bool]:
        """What the entity says, and whether it can tell right now."""
        eid, aw = self.conf.get(CONF_AWAY_ENTITY), self._aw
        if not eid:
            return None, True
        skip = aw["skip"]["key"] if aw["skip"] and aw["skip"]["src"] == eid else None
        if kind_of(eid) == CALENDAR:
            if self._away_found is None or self._away_found[0] != self._away_key():
                return None, False
            return next((p for p in self._away_found[1] if p.end > now and p.key != skip), None), True  # type: ignore[operator]
        st = self._state(eid)
        said = says_away(eid, st.state if st else None)
        if said is None:
            return None, False
        since = aw["since"] if aw["since"] and aw["since"]["src"] == eid else None
        if not said:
            aw["since"] = None
            return None, True
        if since is None:
            since = aw["since"] = {"src": eid, "at": _iso(min(st.last_changed, now))}  # type: ignore[union-attr]
        start = _at(since["at"])
        wait = timedelta(hours=float(self.conf.get(CONF_AWAY_AFTER) or DEFAULT_AFTER_H)) if kind_of(eid, st.state) == PERSONS else timedelta(0)  # type: ignore[union-attr]
        if since["at"] == skip or now - start < wait:  # type: ignore[operator]
            return None, True
        return Period(start, None, eid, key=since["at"]), True  # type: ignore[arg-type]

    def away_period(self, now: datetime) -> Period | None:
        """The period that counts: the running one, else the next one. By hand goes first."""
        manual = self._away_manual()
        manual = manual if manual and manual.end > now else None  # type: ignore[operator]
        found, known = self._away_source(now)
        if manual and (manual.start <= now or not (found and found.start <= now)):
            return manual
        run = self._aw["run"]
        if not known and run and run["src"] and run["src"] == self.conf.get(CONF_AWAY_ENTITY):
            # The entity cannot tell for a moment (a restart): it goes on, until its end where that is known.
            end = _at(run["to"])
            return Period(_at(run["from"]), end, run["src"], run["title"], rest=_at(run["from"])) if end is None or end > now else None  # type: ignore[arg-type]
        return found

    @property
    def is_away(self) -> bool:
        return self._aw["run"] is not None

    def _away_periods(self, now: datetime) -> list[Period]:
        """The running and the coming ones, for the forecast."""
        manual, one = self._away_manual(), self.away_period(now)
        return [p for p in (one, manual if manual != one else None) if p and (p.end is None or p.end > now)]

    def away_days(self, ahead: bool = False) -> set[date]:
        """The days that were no normal ones, up to now; with ``ahead`` also those to come (as far as the forecast reaches)."""
        now, aw = dt_util.utcnow(), self._aw
        spans = [(_at(a), _at(b)) for a, b in aw["past"]]
        if aw["run"]:
            spans.append((_at(aw["run"]["from"]), now))
        if ahead:
            spans += [(p.start, p.end or now + timedelta(days=3)) for p in self._away_periods(now)]
        return days_of(spans, dt_util.get_default_time_zone())  # type: ignore[arg-type]

    def empty_at(self) -> Callable[[datetime], bool] | None:
        """Whether nobody is at home in an hour to come."""
        periods = self._away_periods(dt_util.utcnow())
        return (lambda t: any(p.covers(t) for p in periods)) if periods else None

    def away_rest(self) -> tuple[datetime, datetime] | None:
        """Between these times the cars' departures rest; None while nobody knows the end."""
        p = self.away_period(dt_util.utcnow())
        return (p.rest or p.start, p.end) if p and p.end else None

    # ------------------------------------------------------------------ every tick

    @callback
    def _check_away(self) -> None:
        """A fault in here is logged once and keeps nothing else from running."""
        if self.closing:
            return
        try:
            self._away_tick(dt_util.utcnow())
        except Exception:  # noqa: BLE001
            if not self._away_failed:
                _LOGGER.exception("Could not work out the absence")
            self._away_failed = True
        else:
            self._away_failed = False

    def _away_tick(self, now: datetime) -> None:
        aw = self._aw
        eid = self.conf.get(CONF_AWAY_ENTITY)
        if eid and kind_of(eid) == CALENDAR and self.hass.is_running and not self._away_busy and (
                self._away_read is None or time.monotonic() - self._away_read >= CALENDAR_AGAIN_S):
            self._away_busy = True
            self.hass.async_create_task(self._async_read_away(), eager_start=True)
        since = aw["since"]
        changed = False
        if aw["manual"] and _at(aw["manual"]["to"]) <= now:  # type: ignore[operator]
            aw["manual"], changed = None, True
            self._away_skip(now)  # a switch still on does not begin a new one
        p, run = self.away_period(now), aw["run"]
        if p and p.start <= now:
            at = {"from": _iso(p.start), "to": _iso(p.end), "src": p.src, "title": p.title}
            if run is None:
                aw["run"] = {**at, "odd": [], "fine": {}, "now": None}
                aw["last"], self._away_watch, self._away_sum, changed = None, Watch(), None, True
            else:
                at["from"] = min(at["from"], run["from"])  # type: ignore[type-var]
                if any(run[k] != v for k, v in at.items()):
                    run.update(at)
                    changed = True
        elif run:
            self._away_end(now)
            changed = True
        if aw["run"]:
            changed = self._away_look(now) or changed
        last = aw["last"]
        if last and not self._away_shown(last, now):
            aw["last"], changed = None, True
        cut = _iso(now - KEEP)
        if aw["past"] and aw["past"][0][1] < cut:  # type: ignore[operator]
            aw["past"], changed = [x for x in aw["past"] if x[1] >= cut], True  # type: ignore[operator]
        ahead = [(x.start, x.end) for x in self._away_periods(now)]
        if ahead != self._away_ahead:
            first, self._away_ahead = self._away_ahead is None, ahead
            if ahead or not first:
                self._away_replan()
        if changed or since != aw["since"]:
            self._store.async_delay_save(lambda: self.sched, 10)
        if changed:
            self.async_update_listeners()
        self._away_count(now)

    def _away_replan(self) -> None:
        """The forecast has to be made anew; until it is read, the old one stands."""
        if self._history:
            self._history = (None, *self._history[1:])
        self._payload = None

    def _away_skip(self, now: datetime, ahead: bool = False) -> None:
        """What the entity says of this occasion does not count."""
        found, _ = self._away_source(now)
        if found and (ahead or found.start <= now):
            self._aw["skip"] = {"src": found.src, "key": found.key}

    def _away_end(self, now: datetime) -> None:
        """Somebody is back: keep the period, and what there is to tell."""
        aw = self._aw
        run, aw["run"] = aw["run"], None
        start, end = _at(run["from"]), min(_at(run["to"]) or now, now)
        for x in run["odd"]:
            x["to"] = x["to"] or _iso(end)
        if end - start >= DAY_EMPTY:  # type: ignore[operator]
            aw["past"] = sorted([*aw["past"], [_iso(start), _iso(end)]], key=lambda x: x[1])
        if end - start >= MIN_TOLD:  # type: ignore[operator]
            empty = self._away_empty() or {}
            aw["last"] = {"from": _iso(start), "to": _iso(end), "odd": run["odd"], "usual_kwh": empty.get("usual_kwh"), "sum": (self._away_sum or (0, None))[1]}
        self._away_sum = None

    @staticmethod
    def _away_shown(last: dict[str, Any], now: datetime) -> bool:
        """The summary stays until the day after the return ends."""
        return (dt_util.as_local(now).date() - dt_util.as_local(_at(last["to"])).date()).days <= 1  # type: ignore[arg-type]

    async def _async_events(self, eid: str) -> list[dict[str, Any]]:
        start = dt_util.now() - EVENTS_BACK
        async with asyncio.timeout(CALL_TIMEOUT_S):
            resp = await self.hass.services.async_call(
                "calendar", "get_events",
                {"entity_id": eid, "start_date_time": start.isoformat(), "end_date_time": (dt_util.now() + timedelta(days=MAX_DAYS)).isoformat()},
                blocking=True, return_response=True)
        return ((resp or {}).get(eid) or {}).get("events") or []  # type: ignore[return-value, union-attr]

    async def _async_read_away(self) -> None:
        """The calendar's absences, every 15 minutes; one that fails keeps what was read before."""
        key, self._away_read = self._away_key(), time.monotonic()
        try:
            self._away_found = (key, from_events(await self._async_events(key[0]), key[1], key[0], dt_util.get_default_time_zone()))
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not read %s: %s", key[0], err)
        finally:
            self._away_busy = False
        self._check_away()

    # ------------------------------------------------------------------ the empty house

    def _away_empty(self) -> dict[str, float] | None:
        return (self._history[2] if self._history else {}).get("empty") or self._aw.get("empty")

    def _away_net(self) -> tuple[float, dict[str, float], set[str]] | None:
        """What the empty house needs right now: without the cars, the heat pump, what runs on spare sun and appliances
        started on purpose. With it the devices, and which of them do not count."""
        if self.data is None or self.data.house is None or self.inputs is None:
            return None
        consumers = {e: w for e, w in self.inputs.consumers.items() if w}
        out = {self.conf.get(CONF_HP_DEVICE)} | {e for e in self.appliance_ids if self.appliance_job(e).state in ("starting", "running")}
        net = self.data.house - sum((b.inputs.ev or 0.0) for b in self.boxes if b.inputs) - sum(consumers.get(e, 0.0) for e in out if e)
        for key in self._house_records():
            if key.startswith("dev:"):
                e = key[4:]
                net -= self._device_draw(e)
                out.add(self._device_conf(e).get("sensor"))
            elif key == "hp:boost" and not self.conf.get(CONF_HP_DEVICE):
                net -= self._hp_power()
        return max(0.0, net), consumers, {e for e in out if e}

    def _away_look(self, now: datetime) -> bool:
        """Whether something runs that should not. True when what is kept of it changed."""
        run, empty, seen = self._aw["run"], self._away_empty(), self._away_net()
        if empty and self._aw.get("empty") != empty:
            self._aw["empty"] = empty  # known at once after a restart
        if not empty or seen is None:
            return False
        net, consumers, skip = seen
        base, fine = empty["w"], run["fine"]
        # What the user called all right counts as part of the empty house, as long as it takes no more than then.
        fine_w = sum(min(consumers.get(e, 0.0), w * 1.25) if e else w * 1.25 for e, w in fine.items())
        if run["now"] and self._away_watch.since is None:  # after a restart
            self._away_watch.since = _at(run["now"]["from"])
        high = net - fine_w >= odd_limit(base)
        since = self._away_watch.look(now, high)
        was = run["now"]
        if since is None:
            if not was:
                return False
            run["odd"][-1]["to"] = _iso(now)
            run["now"] = None
            return True
        if was and was["id"] and high and consumers.get(was["id"], 0.0) < was["w"] * DEVICE_SHARE:
            # This one is off, something else runs: that has its own hour.
            run["odd"][-1]["to"], run["now"], self._away_watch = _iso(now), None, Watch()
            return True
        if was:
            w = round(consumers.get(was["id"], 0.0) if was["id"] else max(0.0, net - fine_w - base))
            if w and abs(w - was["w"]) >= max(50, was["w"] * 0.1):
                was["w"] = w
                return True
            return False
        eid = culprit(net - fine_w, base, consumers, {*skip, *(e for e in fine if e)})
        run["now"] = {"id": eid, "from": _iso(since), "w": round(consumers[eid] if eid else net - fine_w - base)}
        run["odd"] = [*run["odd"], {**run["now"], "name": self.label_of(eid) if eid else None, "to": None}][-50:]
        return True

    def away_odd(self) -> dict[str, Any] | None:
        """What runs in the empty house right now."""
        run = self._aw["run"]
        odd = run["now"] if run else None
        return {**odd, "name": self.label_of(odd["id"]) if odd["id"] else None} if odd else None

    # ------------------------------------------------------------------ what it used

    @callback
    def _away_count(self, now: datetime) -> None:
        """Once an hour what the absence used so far, from the recorder; after the return until its last hour is in."""
        aw = self._aw
        x = aw["run"] or aw["last"]
        if not x or "recorder" not in self.hass.config.components or not self.hass.is_running or self._away_busy:
            return
        start, end = _at(x["from"]), _at(x["to"]) if x is aw["last"] else None
        until = (now - BALANCE_LAG).replace(minute=0, second=0, microsecond=0)
        if end:
            until = min(until, (end + timedelta(minutes=59, seconds=59)).replace(minute=0, second=0, microsecond=0))
        key = (x["from"], _iso(until))
        if until - start < timedelta(hours=1) or (self._away_sum and self._away_sum[0] == key) or x.get("counted") == key[1]:  # type: ignore[operator]
            return
        self._away_sum, self._away_busy = (key, (self._away_sum or (0, x.get("sum")))[1]), True

        async def count() -> None:
            try:
                total = await self._async_away_total(start, until)  # type: ignore[arg-type]
                self._away_sum = (key, total)
                if aw["last"] is x:
                    x["sum"], x["counted"] = total, key[1]
                    self._store.async_delay_save(lambda: self.sched, 10)
                self.async_update_listeners()
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Could not add up what the empty house used", exc_info=True)
            finally:
                self._away_busy = False

        self.config_entry.async_create_background_task(self.hass, count(), f"{DOMAIN} absence")

    async def _async_away_total(self, start: datetime, end: datetime) -> dict[str, Any] | None:
        from ..balance import _async_means  # noqa: PLC0415 - heavy: only when it is asked for
        from ..history import _hours, _inputs_at, _totals, price_function  # noqa: PLC0415
        from ..model import compute  # noqa: PLC0415

        conf, tz = self.conf, dt_util.get_default_time_zone()
        means, _ = await _async_means(self.hass, conf, start, end)
        price, feed_in = price_function(self, means), self.feed_in_function()

        def work() -> dict[str, Any] | None:
            total = _totals([(t, compute(_inputs_at(conf, means, t, counters=True))) for t in _hours(start, end)], price, feed_in, tz)
            return total and {
                "hours": total["hours"], "kwh": round(total["house_kwh"] - total["ev_kwh"], 1), "pv": total["pv_kwh"],
                "export": total["grid_export_kwh"], "cost": total["cost_eur"], "feed": total["feed_in_eur"]}

        return await self.hass.async_add_executor_job(work)

    # ------------------------------------------------------------------ the panel

    async def async_set_away(self, start: datetime, end: datetime) -> None:
        """A period by hand; while nobody is at home already, only its end."""
        now, run = dt_util.utcnow(), self._aw["run"]
        found = None if run else self._away_source(now)[0]
        if found and found.end and found.start < end and start < found.end:
            self._away_skip(now, ahead=True)  # its times were corrected: the event itself no longer counts
        self._aw["manual"] = {"from": run["from"] if run else _iso(start), "to": _iso(end)}
        await self._async_away_kept()

    async def async_end_away(self) -> None:
        """Back again, or not away at all. The entity stays as it is, only this occasion no longer counts."""
        now, aw = dt_util.utcnow(), self._aw
        p = self.away_period(now)
        by_hand = p is not None and not p.src
        if by_hand:
            aw["manual"] = None
        if aw["run"] or not by_hand:
            self._away_skip(now, ahead=not by_hand)
        await self._async_away_kept()

    async def async_fine_away(self) -> None:
        """What runs is all right: quiet about it until the return."""
        run = self._aw["run"]
        if run and run["now"]:
            odd = run["now"]
            run["fine"][odd["id"]] = run["fine"].get(odd["id"], 0.0) + odd["w"] if not odd["id"] else odd["w"]
            run["odd"][-1]["fine"] = True
            run["odd"][-1]["to"] = _iso(dt_util.utcnow())
            run["now"], self._away_watch = None, Watch()
        await self._async_away_kept()

    async def _async_away_kept(self) -> None:
        self._away_tick(dt_util.utcnow())
        await self._store.async_save(self.sched)
        self._payload = None
        self.async_update_listeners()

    def away_departures(self, start: datetime, end: datetime) -> dict[str, Any] | None:
        """How many departures of the cars rest in a period, and the next one after it; None without a car."""
        cars = [b for b in self.boxes if b.conf.get(CONF_EV_POWER)]
        if not cars:
            return None
        now, tz = dt_util.now(), dt_util.get_default_time_zone()
        found = [resting_departures(now, b.sched.get("week"), b.sched.get("days"), tz, b._calendar, (start, end)) for b in cars if not b.sched.get("free")]
        return {"n": sum(n for n, _ in found), "next": _iso(min((t for _, t in found if t), default=None))}

    async def async_look_away(self, eid: str, word: str) -> dict[str, Any]:
        """What an entity would say right now, also one not saved yet."""
        st, now = self._state(eid), dt_util.utcnow()
        kind = kind_of(eid, st.state if st else None)
        if st is None or kind is None:
            return {"kind": kind, "ok": False}
        if kind == CALENDAR:
            try:
                found = from_events(await self._async_events(eid), word, eid, dt_util.get_default_time_zone())
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Could not read %s: %s", eid, err)
                return {"kind": kind, "ok": False}
            p = next((p for p in found if p.end > now), None)  # type: ignore[operator]
            return {"kind": kind, "ok": True, "title": p.title if p else None, "from": _iso(p.start) if p else None, "to": _iso(p.end) if p else None}
        said = says_away(eid, st.state)
        kept = self._aw["since"]
        since = _at(kept["at"]) if kept and kept["src"] == eid else st.last_changed
        return {"kind": kind, "ok": said is not None, "away": said, "since": _iso(since) if said else None}

    def away_payload(self) -> dict[str, Any]:
        now, aw = dt_util.utcnow(), self._aw
        p, run, empty, eid = self.away_period(now), aw["run"], self._away_empty() or {}, self.conf.get(CONF_AWAY_ENTITY)
        out: dict[str, Any] = {
            "entity": {"id": eid, "name": self.name_of(eid), "kind": kind_of(eid, st.state if (st := self._state(eid)) else None)} if eid else None,
            "active": run is not None, "period": None, "empty": empty or None, "last": None,
            "battery": any(b.bat_on and b.conf.get(CONF_BATTERY_GRID_CHARGE) for b in self.batteries),
            "tells": bool(self.conf.get(CONF_PUSH_NOTIFY)) and self.push_on("away"),
        }
        if p:
            start = _at(run["from"]) if run else p.start
            out["period"] = {"from": _iso(start), "to": _iso(p.end), "src": bool(p.src), "title": p.title,
                             "rest": self.away_departures(p.rest or p.start, p.end) if p.end else None}
        if run:
            net = self._away_net()
            out.update(odd=self.away_odd(), n_odd=len(run["odd"]), w=round(net[0]) if net else None, sum=(self._away_sum or (0, None))[1])
        elif aw["last"]:
            out["last"] = {k: v for k, v in aw["last"].items() if k != "counted"}
        return out
