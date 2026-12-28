"""Charging sessions of the car: what went in, where it came from, what it cost. Pure Python, unit-tested.

The tracker is fed every reading of the car's power together with where the house's power came
from at that moment (sun, home battery, grid). The power since the last reading counts for the
time in between, so it works with readings at any pace. Car energy is split like the house's
supply; the grid part costs the price of that moment, sun and battery cost nothing extra.

A session starts with the first reading above the charging threshold and ends when the car is
unplugged or has not charged for an hour (a cloud pausing solar charging does not split it).

With the wallbox's energy meter, a session's kWh are the meter's difference; the shares and
the cost keep the split of the power readings, scaled to the meter.

Each session keeps its hours (``slots``: kWh from sun, battery and grid and the cost, per hour),
so a night charge counts for both days. It also keeps whether another car charged, the way it
charged (``mode``) and the outside temperature. Every session is kept; none is dropped.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

ON_W = 100.0
GAP = timedelta(hours=1)
# Readings further apart than this only count for this long: a gap is not charging.
MAX_STEP = timedelta(minutes=15)
MIN_KWH = 0.3
HOUR = timedelta(hours=1)


def _r(v: float, n: int = 3) -> float:
    return round(v, n)


class SessionTracker:
    """Collects charging sessions; ``sessions`` holds the finished ones, oldest first."""

    def __init__(self, sessions: list[dict[str, Any]] | None = None, current: dict[str, Any] | None = None) -> None:
        self.sessions: list[dict[str, Any]] = list(sessions or [])
        self.current: dict[str, Any] | None = current
        self._last: tuple[datetime, float, tuple[float, float, float], float | None, dict[str, Any]] | None = None
        self._meter: float | None = None  # the meter at the last reading, before a session starts

    @staticmethod
    def _metered(cur: dict[str, Any]) -> float | None:
        """kWh by the meter, when it fits the power readings.

        A reset, a meter per session that starts again at 0, a meter that hangs or a wrong sensor
        does not fit: then the power readings count.
        """
        a, b = cur.get("meter_from"), cur.get("meter_to")
        if a is None or b is None:
            return None
        delta = b - a
        return delta if max(0.0, cur["kwh"] * 0.6 - 0.5) <= delta <= cur["kwh"] * 1.5 + 0.5 else None

    @classmethod
    def scaled(cls, cur: dict[str, Any]) -> dict[str, Any]:
        """A session with its energy from the meter, the split kept."""
        delta = cls._metered(cur)
        if delta is None or cur["kwh"] <= 0:
            return cur
        f = delta / cur["kwh"]
        out = {**cur, "kwh": delta, "metered": True}
        for k in ("pv_kwh", "bat_kwh", "grid_kwh", "cost_eur", "noprice_kwh"):
            if k in cur:
                out[k] = cur[k] * f
        if cur.get("slots"):
            out["slots"] = [[row[0], *(v * f for v in row[1:])] for row in cur["slots"]]
        return out

    def observe(self, now: datetime, w: float | None, shares: tuple[float, float, float] | None,
                price: float | None, soc: float | None, connected: bool | None,
                meter: float | None = None, tags: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """Take one reading. ``shares`` is (sun, battery, grid) of the house supply, summing to 1.

        ``meter``: the wallbox's energy meter in kWh, if it has one. ``tags``: ``mode`` (how it
        charges) and ``temp`` (outside, in °C); like the price, they count until the next reading.
        Returns the session that just ended, if any.
        """
        before, self._meter = self._meter, meter if meter is not None else self._meter
        last, self._last = self._last, (now, w or 0.0, shares or (0.0, 0.0, 1.0), price, tags or {})
        cur = self.current
        if last is not None and cur is not None:
            t0, w0, sh0, p0, tags0 = last
            dt = min(max(now - t0, timedelta(0)), MAX_STEP)
            kwh = w0 * dt.total_seconds() / 3.6e6 if w0 > ON_W else 0.0
            if kwh > 0:
                cur["kwh"] += kwh
                cur["pv_kwh"] += kwh * sh0[0]
                cur["bat_kwh"] += kwh * sh0[1]
                cur["grid_kwh"] += kwh * sh0[2]
                cur["cost_eur"] += kwh * sh0[2] * (p0 or 0.0)
                if p0 is None:  # no price known: counted, but not as free power
                    cur["noprice_kwh"] = cur.get("noprice_kwh", 0.0) + kwh * sh0[2]
                cur["minutes"] += dt.total_seconds() / 60
                self._add_slot(cur, t0, kwh, sh0, p0)
                self._add_tags(cur, kwh, tags0)
        if w is not None and w > ON_W:
            if cur is None:
                cur = self.current = {"start": now.isoformat(), "kwh": 0.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 0.0,
                                      "cost_eur": 0.0, "minutes": 0.0, "soc_from": soc, "soc_to": soc}
                start = before if before is not None else meter
                if start is not None:
                    cur["meter_from"] = start
            cur["last_on"] = now.isoformat()
        if cur is None:
            return None
        if meter is not None and cur.get("meter_from") is not None:
            cur["meter_to"] = meter
        if soc is not None:
            cur["soc_to"] = soc
            if cur.get("soc_from") is None:
                cur["soc_from"] = soc
        quiet = now - datetime.fromisoformat(cur.get("last_on") or cur["start"])
        if connected is False or quiet >= GAP:
            return self._finish()
        return None

    @staticmethod
    def _add_slot(cur: dict[str, Any], t0: datetime, kwh: float, sh: tuple[float, float, float], p: float | None) -> None:
        """The energy of one step goes to the hour (UTC) the step began in."""
        key = t0.astimezone(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
        slots = cur.setdefault("slots", [])
        if not slots or slots[-1][0] != key:
            slots.append([key, 0.0, 0.0, 0.0, 0.0])
        row = slots[-1]
        row[1] += kwh * sh[0]
        row[2] += kwh * sh[1]
        row[3] += kwh * sh[2]
        row[4] += kwh * sh[2] * (p or 0.0)

    @staticmethod
    def _add_tags(cur: dict[str, Any], kwh: float, tags: dict[str, Any]) -> None:
        if tags.get("mode"):
            modes = cur.setdefault("modes", {})
            modes[tags["mode"]] = modes.get(tags["mode"], 0.0) + kwh
        if tags.get("temp") is not None:
            cur["temp_sum"] = cur.get("temp_sum", 0.0) + float(tags["temp"]) * kwh
            cur["temp_kwh"] = cur.get("temp_kwh", 0.0) + kwh

    def _finish(self) -> dict[str, Any] | None:
        cur, self.current = self.current, None
        if cur is None or cur["kwh"] < MIN_KWH:
            return None
        cur = self.scaled(cur)
        done = {
            "start": cur["start"], "end": cur.get("last_on") or cur["start"],
            "kwh": _r(cur["kwh"], 2), "pv_kwh": _r(cur["pv_kwh"], 2), "bat_kwh": _r(cur["bat_kwh"], 2),
            "grid_kwh": _r(cur["grid_kwh"], 2), "cost_eur": _r(cur["cost_eur"], 2), "minutes": round(cur["minutes"]),
            "soc_from": None if cur.get("soc_from") is None else round(cur["soc_from"]),
            "soc_to": None if cur.get("soc_to") is None else round(cur["soc_to"]),
        }
        if cur.get("noprice_kwh", 0.0) >= 0.01:
            done["noprice_kwh"] = _r(cur["noprice_kwh"], 2)
        if cur.get("metered"):
            done["metered"] = True
        if cur.get("other"):  # another car: counts for energy and cost, not for the own car's km
            done["other"] = True
        if cur.get("eta_kwh"):  # the charging loss measured during it, in %
            done["loss"] = round((1 - cur["eta_w"] / cur["eta_kwh"]) * 100)
        if cur.get("pct_kwh"):  # the rise the car reported and the wallbox's kWh for it: true at any capacity set
            done["pct"], done["pct_kwh"] = _r(cur["pct"], 1), _r(cur["pct_kwh"], 2)
        if cur.get("modes"):  # the way most of it was charged
            done["mode"] = max(cur["modes"].items(), key=lambda x: x[1])[0]
        if cur.get("temp_kwh"):
            done["temp_c"] = round(cur["temp_sum"] / cur["temp_kwh"], 1)
        if cur.get("slots"):
            done["slots"] = [[row[0], *(_r(v) for v in row[1:])] for row in cur["slots"] if sum(row[1:4]) > 0]
        self.sessions.append(done)
        return done

    def store(self) -> dict[str, Any]:
        return {"sessions": self.sessions, "current": self.current}


def saved(s: dict[str, Any]) -> float | None:
    """What the automation saved against charging right away, when that could be worked out."""
    return None if s.get("now_eur") is None else round(s["now_eur"] - s["cost_eur"], 2)


def summary(s: dict[str, Any]) -> dict[str, Any]:
    """A session for the panel: shares and price per kWh added, the hours left out."""
    kwh = s["kwh"] or 0.0
    s = {k: v for k, v in s.items() if k not in ("slots", "modes", "temp_sum", "temp_kwh", "pct", "pct_kwh")}
    return {**s, "pv_share": round((s["pv_kwh"] + s.get("bat_kwh", 0)) / kwh, 3) if kwh else 0.0,
            "ct_kwh": round(s["cost_eur"] / kwh * 100, 1) if kwh else None,
            **({} if s.get("now_eur") is None else {"gain_eur": saved(s)})}


def months(sessions: list[dict[str, Any]], tz: Any, consumption: float | None,
           n: int = 6, now: datetime | None = None) -> list[dict[str, Any]]:
    """Totals of the last ``n`` months, newest first, with cost per 100 km."""
    now = (now or datetime.now(tz)).astimezone(tz)
    keys = []
    y, m = now.year, now.month
    for _ in range(n):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    tot = {k: {"month": k, "n": 0, "kwh": 0.0, "pv_kwh": 0.0, "grid_kwh": 0.0, "cost_eur": 0.0, "noprice_kwh": 0.0, "other_kwh": 0.0} for k in keys}
    for s in sessions:
        k = datetime.fromisoformat(s["start"]).astimezone(tz).strftime("%Y-%m")
        if k in tot:
            t = tot[k]
            t["n"] += 1
            if s.get("other"):
                t["other_kwh"] += s["kwh"]
            t["kwh"] += s["kwh"]
            t["pv_kwh"] += s["pv_kwh"] + s.get("bat_kwh", 0)
            t["grid_kwh"] += s["grid_kwh"]
            t["cost_eur"] += s["cost_eur"]
            t["noprice_kwh"] += s.get("noprice_kwh", 0.0)
    out = []
    for k in keys:
        t = tot[k]
        own = t["kwh"] - t["other_kwh"]  # km only for the own car
        km = own / consumption * 100 if consumption and own > 0.05 else None
        out.append({**{x: _r(v, 2) if isinstance(v, float) else v for x, v in t.items()},
                    "pv_share": round(t["pv_kwh"] / t["kwh"], 3) if t["kwh"] else None,
                    "km": None if km is None else round(km),
                    "eur_100km": round(t["cost_eur"] * own / t["kwh"] / km * 100, 2) if km else None})
    return out


UNITS = ("day", "week", "month", "year", "all")


def pieces(s: dict[str, Any]) -> list[tuple[datetime, float, float, float, float]]:
    """A session's energy by hour: (hour in UTC, sun, battery, grid, cost).

    A session from before the hours were kept is spread evenly from its start to its end.
    """
    if s.get("slots"):
        return [(datetime.fromisoformat(r[0]), r[1], r[2], r[3], r[4]) for r in s["slots"]]
    a = datetime.fromisoformat(s["start"]).astimezone(UTC)
    b = max(datetime.fromisoformat(s.get("end") or s["start"]).astimezone(UTC), a)
    vals = (s.get("pv_kwh", 0.0), s.get("bat_kwh", 0.0), s.get("grid_kwh", 0.0), s.get("cost_eur", 0.0))
    h = a.replace(minute=0, second=0, microsecond=0)
    if b - a < timedelta(minutes=1):
        return [(h, *vals)]
    out, span = [], (b - a).total_seconds()
    while h < b:
        part = (min(h + HOUR, b) - max(h, a)).total_seconds() / span
        out.append((h, *(v * part for v in vals)))
        h += HOUR
    return out


def _midnight(d: date, tz: tzinfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz)


def _month(y: int, m: int) -> tuple[int, int]:
    """Year and month, ``m`` counted on past 12 or below 1."""
    return y + (m - 1) // 12, (m - 1) % 12 + 1


def span(unit: str, offset: int, now: datetime, tz: tzinfo, first: datetime | None = None) -> list[datetime]:
    """The bounds of the bars of a period, local time, the end of the last bar included.

    day: its hours (23 or 25 when the clock changes), week: Monday to Sunday, month: its days,
    year: its months, all: the years since the first session.
    """
    now = now.astimezone(tz)
    today = now.date()
    if unit == "day":
        a = _midnight(today + timedelta(days=offset), tz)
        b = _midnight(today + timedelta(days=offset + 1), tz)
        out, t = [], a.astimezone(UTC)
        while t < b:
            out.append(t.astimezone(tz))
            t += HOUR
        return out + [b]
    if unit == "week":
        mon = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
        return [_midnight(mon + timedelta(days=i), tz) for i in range(8)]
    if unit == "month":
        y, m = _month(now.year, now.month + offset)
        d, out = date(y, m, 1), []
        while d.month == m:
            out.append(_midnight(d, tz))
            d += timedelta(days=1)
        return out + [_midnight(d, tz)]
    if unit == "year":
        y = now.year + offset
        return [datetime(*_month(y, m), 1, tzinfo=tz) for m in range(1, 14)]
    y0 = min((first or now).astimezone(tz).year, now.year)
    return [datetime(y, 1, 1, tzinfo=tz) for y in range(y0, now.year + 2)]


def _of_car(s: dict[str, Any], car: str) -> bool:
    return car == "all" or bool(s.get("other")) == (car == "other")


def _sum(sessions: list[dict[str, Any]], bounds: list[datetime], car: str,
         consumption: Callable[[float | None], float | None] | None, price_now: float | None,
         bars: bool) -> dict[str, Any]:
    """Totals of the sessions in the period, and per bar when ``bars``."""
    edges = [t.timestamp() for t in bounds]
    a, b = edges[0], edges[-1]
    n = len(bounds) - 1
    per = [[0.0, 0.0, 0.0, 0.0] for _ in range(n)]
    tot = {"n": 0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 0.0, "cost_eur": 0.0, "noprice_kwh": 0.0, "own_kwh": 0.0, "minutes": 0.0}
    km, chosen = 0.0, []
    for s in sessions:
        if not _of_car(s, car):
            continue
        got = [0.0, 0.0, 0.0, 0.0]
        for t, *vals in pieces(s):
            x = t.timestamp()
            if not a <= x < b:
                continue
            for i, v in enumerate(vals):
                got[i] += v
            if bars:
                row = per[bisect_right(edges, x) - 1]
                for i, v in enumerate(vals):
                    row[i] += v
        kwh = got[0] + got[1] + got[2]
        if kwh <= 0:
            continue
        chosen.append(s)
        tot["n"] += 1
        for i, k in enumerate(("pv_kwh", "bat_kwh", "grid_kwh", "cost_eur")):
            tot[k] += got[i]
        part = kwh / s["kwh"] if s.get("kwh") else 1.0  # of a session across two periods, its energy's share
        tot["noprice_kwh"] += s.get("noprice_kwh", 0.0) * part
        tot["minutes"] += s.get("minutes", 0) * part
        if not s.get("other"):  # km only for the own car, at the consumption of its temperature
            tot["own_kwh"] += kwh
            cons = consumption(s.get("temp_c")) if consumption else None
            if cons:
                km += kwh / cons * 100
    kwh = tot["pv_kwh"] + tot["bat_kwh"] + tot["grid_kwh"]
    sun = tot["pv_kwh"] + tot["bat_kwh"]
    priced = tot["grid_kwh"] - tot["noprice_kwh"]
    grid_price = tot["cost_eur"] / priced if priced >= 0.5 else price_now
    own_cost = tot["cost_eur"] * tot["own_kwh"] / kwh if kwh else 0.0
    # Only whole charges, in the period they began: a comparison cannot be split by the hour.
    compared = [s for s in chosen if s.get("now_eur") is not None and a <= datetime.fromisoformat(s["start"]).timestamp() < b]
    out = {**{k: _r(v, 2) if isinstance(v, float) else v for k, v in tot.items()}, "kwh": _r(kwh, 2),
           "gain_n": len(compared), "gain_eur": _r(sum(saved(s) for s in compared), 2) if compared else None,
           "pv_share": round(sun / kwh, 3) if kwh else None,
           "ct_kwh": round(tot["cost_eur"] / kwh * 100, 1) if kwh else None,
           "saved_eur": None if grid_price is None or not kwh else _r(sun * grid_price, 2),
           "km": round(km) if km >= 0.5 else None,
           "eur_100km": round(own_cost / km * 100, 2) if km >= 0.5 else None}
    if bars:
        out["bars"] = [{"start": bounds[i].isoformat(), "pv": _r(r[0], 2), "bat": _r(r[1], 2), "grid": _r(r[2], 2),
                        "cost": _r(r[3], 2)} for i, r in enumerate(per)]
        out["sessions"] = chosen
    return out


def rollup(sessions: list[dict[str, Any]], tz: tzinfo, unit: str, offset: int = 0, car: str = "own",
           now: datetime | None = None, current: dict[str, Any] | None = None,
           consumption: Callable[[float | None], float | None] | None = None,
           price_now: float | None = None) -> dict[str, Any]:
    """One period for the panel: its bars, totals, the period before and its sessions, newest first.

    ``offset``: 0 is the period now, -1 the one before. ``car``: "own", "other" or "all".
    ``current``: the session going on, counted and listed with ``cur``. ``consumption``: kWh per
    100 km at a temperature (None: unknown), for the kilometres.
    """
    if unit not in UNITS:
        raise ValueError(unit)
    now = (now or datetime.now(tz)).astimezone(tz)
    every = sessions + ([{**current, "cur": True}] if current and current.get("kwh", 0) > 0 else [])
    first = min((datetime.fromisoformat(s["start"]) for s in every), default=None)
    bounds = span(unit, 0 if unit == "all" else offset, now, tz, first)
    out = _sum(every, bounds, car, consumption, price_now, True)
    chosen = out.pop("sessions")
    prev = None
    if unit != "all":
        prev = _sum(every, span(unit, offset - 1, now, tz, first), car, consumption, price_now, False)
    has_other = any(s.get("other") for s in every)
    # Per car in this period, for the car menu: its sessions and kWh.
    cars = {c: {k: v[k] for k in ("n", "kwh")} for c in ("own", "other")
            for v in [_sum(every, bounds, c, None, price_now, False)]} if has_other else None
    return {
        "unit": unit, "offset": 0 if unit == "all" else offset, "car": car,
        "start": bounds[0].isoformat(), "end": bounds[-1].isoformat(),
        "first": None if first is None else first.astimezone(tz).isoformat(),
        "has_other": has_other, "cars": cars,
        "total": out, "bars": out.pop("bars"),
        "prev": None if prev is None else {k: prev[k] for k in ("n", "kwh", "pv_share", "cost_eur")},
        "sessions": [{**summary(s), "cur": True} if s.get("cur") else summary(s)
                     for s in sorted(chosen, key=lambda s: s["start"], reverse=True)],
    }
