"""The plant check: does a storage still hold as much, and does a roof still yield as much, as a year ago?

A storage is measured from the energy it moves per percent of its charge level, in runs of hours that
only charge or only discharge it. Its capacity is the mean of both ways, as the planner splits the
losses evenly between them. A roof is measured by its three best days in thirty, so clouds do not
count. Both are set against the same days a year earlier, as cold and low sun lower them every winter.

Something is only reported after two weeks in a row: one dull month must not look like a fault. What is
reported stays compared with the last good year, or a fault would become the new normal after a year.
Balcony modules are shown without a verdict: a full storage throttles them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from math import sqrt
from statistics import median
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BALCONY_CAPACITY, CONF_BALCONY_CAPACITY_ENTITY, CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY, CONF_BALCONY_EFFICIENCY,
    CONF_BALCONY_INVERT, CONF_BALCONY_PV, CONF_BALCONY_SOC, CONF_BATTERY_CAPACITY, CONF_BATTERY_CAPACITY_ENTITY, CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_EFFICIENCY, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_GRID_INVERT,
    CONF_GRID_POWER, CONF_PV_POWER,
)
from .history import HOUR, Series, _hours, _midnight, _neg, _pair_at, _pv_at, async_statistics, held_back
from .roles import all_pv, bank_power, bank_pv, homes, plants, store_powers

WINDOW = 30  # days one value is made of
COVERED = 0.8  # share of them that must have data
BEST = 3  # of them count for a roof
DAY_H = 5  # hours with data that make a day of a roof: some inverters say nothing at night
YEAR = 365

LESS = 0.15  # less by this share than a year before: worth a look
BACK = 0.10  # closer than this again: it is over
HOLD = 14  # days in a row before it is reported

SPAN = 40.0  # points of charge level a run must cover
RUNS = 3  # runs each way that make a capacity
FLOW_W, STILL_W = 15.0, 5.0  # above this it charges or discharges, below that it does not
HELD_H, HELD_DAYS = 2, 6  # hours that make a throttled day, and such days in the window: no verdict on the roof
DARK_W = 100.0  # a roof that makes less is not throttled, it is dark
SENT_W = 30.0  # goes out into the grid

AVG_MONTHS = 10  # months with a capacity that make the mean of a year
TAKE = 0.03  # further from the entered capacity than this: worth taking over
SANE = (0.5, 1.3)  # of the entered capacity; outside of it a sensor is not what it seems
REACH_YEARS = 10  # the furthest a last good year is looked up


@dataclass(slots=True)
class DayYield:
    """One PV system on one day."""

    kwh: float = 0.0
    hours: int = 0
    held: int = 0  # hours in which it was throttled
    sent: float = 0.0  # kWh made while the house fed in
    known: float = 0.0  # kWh made while the grid was known


# (charge level, W into the cells, W out of them), each None where unknown.
StoreHour = tuple[float | None, float | None, float | None]


@dataclass(slots=True)
class Readings:
    """What the check keeps of the hours. A storage's flows from its counters and from its power."""

    roofs: dict[str, dict[date, DayYield]] = field(default_factory=dict)
    counted: dict[str, dict[datetime, StoreHour]] = field(default_factory=dict)
    measured: dict[str, dict[datetime, StoreHour]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class StoreRole:
    """One storage in the settings: the first home battery is "battery", the first balcony one "balcony"."""

    id: str
    balcony: bool
    conf: dict[str, Any]

    @property
    def power(self) -> str:
        return bank_power(self.conf) if self.balcony else self.conf[CONF_BATTERY_POWER]

    @property
    def soc(self) -> str:
        return self.conf[CONF_BALCONY_SOC if self.balcony else CONF_BATTERY_SOC]

    @property
    def capacity_key(self) -> str:
        return CONF_BALCONY_CAPACITY if self.balcony else CONF_BATTERY_CAPACITY

    @property
    def fixed(self) -> bool:
        """Its capacity is a number in the settings, not an entity's value."""
        return not self.conf.get(CONF_BALCONY_CAPACITY_ENTITY if self.balcony else CONF_BATTERY_CAPACITY_ENTITY)

    @property
    def efficiency_key(self) -> str:
        return CONF_BALCONY_EFFICIENCY if self.balcony else CONF_BATTERY_EFFICIENCY


def stores_of(conf: dict[str, Any]) -> list[StoreRole]:
    """The storages that can be measured: with a power and a charge level."""
    found = [StoreRole("battery" if h is conf else h["id"], False, h) for h in homes(conf) if h.get(CONF_BATTERY_POWER) and h.get(CONF_BATTERY_SOC)]
    return found + [StoreRole("balcony" if p is conf else p["id"], True, p) for p in plants(conf) if bank_power(p) and p.get(CONF_BALCONY_SOC)]


def possible(conf: dict[str, Any]) -> bool:
    return bool(all_pv(conf) or stores_of(conf))


# ------------------------------------------------------------------ from hours to what is kept


def add_hours(got: Readings, conf: dict[str, Any], means: dict[str, Series], hours: Iterable[datetime], tz: tzinfo) -> None:
    """Add the hours to the roofs' days and the storages' series."""
    roofs, stores = list(conf.get(CONF_PV_POWER) or []), stores_of(conf)
    held = held_back(conf, means)
    grid_of = means.get(conf.get(CONF_GRID_POWER) or "", {})
    for t in hours:
        day = t.astimezone(tz).date()
        grid = _neg(grid_of.get(t), conf.get(CONF_GRID_INVERT, False))
        for pv in all_pv(conf):
            if (w := _pv_at(conf, means, pv, t)) is None:
                continue
            use, kwh = got.roofs.setdefault(pv, {}).setdefault(day, DayYield()), max(0.0, w) / 1000
            use.kwh += kwh
            use.hours += 1
            if grid is not None:
                use.known += kwh
                use.sent += kwh if grid < -SENT_W else 0.0
            if t in held and pv in roofs and w > DARK_W:
                use.held += 1
        for s in stores:
            soc = means.get(s.soc, {}).get(t)
            keys = (CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY) if s.balcony else (CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY)
            into, out = _pair_at(s.conf, means, s.power, keys, t)
            if into is not None and out is not None:
                got.counted.setdefault(s.id, {})[t] = (soc, max(0.0, into), max(0.0, out))
            w = _neg(means.get(s.power, {}).get(t), s.conf.get(CONF_BALCONY_INVERT if s.balcony else CONF_BATTERY_INVERT, False))
            if s.balcony and w is not None:
                # What it gives the house less what its modules make: the cells' share.
                own = _pv_at(conf, means, bank_pv(s.conf) or "", t)
                w = None if own is None else w - own
            if w is not None:
                got.measured.setdefault(s.id, {})[t] = (soc, max(0.0, -w), max(0.0, w))


@dataclass(frozen=True, slots=True)
class Run:
    """Hours in a row that only charged or only discharged: the kWh that 100 % would be."""

    day: date
    charging: bool
    kwh: float


def find_runs(hours: dict[datetime, StoreHour], tz: tzinfo) -> list[Run]:
    """The runs over at least SPAN points of charge level.

    Hourly means belong to the middle of their hour: between two of them flows the mean of both."""
    times, out = sorted(hours), []

    def step(i: int, charging: bool) -> tuple[float, float] | None:
        """(points, kWh) from hour i to the next one; None where the run ends."""
        a, b = hours[times[i]], hours[times[i + 1]]
        if times[i + 1] - times[i] != HOUR or a[0] is None or b[0] is None:
            return None
        way, other = (1, 2) if charging else (2, 1)
        if min(a[way], b[way]) <= FLOW_W or max(a[other], b[other]) >= STILL_W:  # type: ignore[type-var, operator]
            return None
        points = (b[0] - a[0]) * (1 if charging else -1)
        return (points, (a[way] + b[way]) / 2000) if points >= 0 else None  # type: ignore[operator]

    for charging in (True, False):
        i = 0
        while i < len(times) - 1:
            steps, j = [], i
            while j < len(times) - 1 and (s := step(j, charging)) is not None:
                steps.append(s)
                j += 1
            # At either end the level may stand still while energy still flows (full, or balancing cells).
            while steps and steps[0][0] < 0.5:
                steps.pop(0)
            while steps and steps[-1][0] < 0.5:
                steps.pop()
            points = sum(s[0] for s in steps)
            if points >= SPAN:
                out.append(Run(times[j].astimezone(tz).date(), charging, sum(s[1] for s in steps) / points * 100))
            i = max(j, i + 1)
    return sorted(out, key=lambda r: r.day)


def capacity(runs: Iterable[Run], start: date, end: date, need: int = RUNS) -> float | None:
    """What fits in, from the runs of both ways from ``start`` to ``end``; None with too few of them."""
    into, out = [], []
    for r in runs:
        if start <= r.day <= end:
            (into if r.charging else out).append(r.kwh)
    return sqrt(median(into) * median(out)) if len(into) >= need and len(out) >= need else None


def best_days(days: dict[date, DayYield], start: date, end: date, need: int) -> float | None:
    """The mean of the three best days from ``start`` to ``end``; None with fewer than ``need`` days."""
    vals = [u.kwh for k in range((end - start).days + 1) if (u := days.get(start + timedelta(days=k))) and u.hours >= DAY_H]
    return sum(sorted(vals)[-BEST:]) / BEST if len(vals) >= max(need, BEST) else None


# ------------------------------------------------------------------ the comparison


def years_back(day: date, n: int = 1) -> date:
    try:
        return day.replace(year=day.year - n)
    except ValueError:
        return day.replace(year=day.year - n, day=28)


def _month_back(day: date, n: int) -> date:
    m = day.year * 12 + day.month - 1 - n
    return date(m // 12, m % 12 + 1, 1)


@dataclass(slots=True)
class Course:
    """How the comparison went up to the last day."""

    now: float | None = None
    ref: float | None = None
    back: int = 1  # years back to the last good year
    ratio: float | None = None
    since: date | None = None  # reported: the first day of it
    begun: date | None = None  # less since this day, but not long enough yet


def follow(value: Callable[[date], float | None], first: date, last: date, start: date | None = None,
           skip: Callable[[date], bool] = lambda d: False) -> Course:
    """Compare day by day from ``first`` to ``last``; ``start``: only what was measured from then on counts.

    ``value``: a part's value of the thirty days up to a day; ``skip``: a day it is not to be judged on.
    A day without a verdict changes nothing."""
    c, seen = Course(), {}

    def at(d: date) -> float | None:
        if d not in seen:
            seen[d] = value(d) if start is None or d - timedelta(days=WINDOW - 1) >= start else None
        return seen[d]

    def back(d: date) -> int:
        n = 1
        while c.since and n < REACH_YEARS and years_back(d, n) >= c.since:
            n += 1
        return n

    for k in range((last - first).days + 1):
        d = first + timedelta(days=k)
        now, ref = at(d), at(years_back(d, back(d)))
        if not now or not ref or skip(d):
            continue
        ratio = now / ref
        if c.since:
            if ratio > 1 - BACK:
                c.since = c.begun = None
        elif ratio > 1 - LESS:
            c.begun = None
        else:
            c.begun = c.begun or d
            if (d - c.begun).days + 1 >= HOLD:
                c.since = c.begun
    c.back = back(last)
    c.now, c.ref = value(last), at(years_back(last, c.back))
    c.ratio = c.now / c.ref if c.now and c.ref else None
    return c


def _state(c: Course, memo: dict[str, Any], last: date) -> dict[str, Any]:
    """In which of the page's states a judged part is, with what the page says about it."""
    pct = None if c.ratio is None else round((c.ratio - 1) * 100)
    out: dict[str, Any] = {"pct": pct, "since": None, "days": None}
    if c.now is None:
        return {**out, "state": "few"}
    if pct is None:
        return {**out, "state": "anew" if memo.get("from") else "new"}
    if c.since:
        fine = memo.get("fine")
        quiet = fine is not None and c.ratio is not None and c.ratio > fine * (1 - LESS)
        return {**out, "state": "fine" if quiet else "high", "since": c.since.isoformat()}
    if c.begun and c.ratio is not None and c.ratio <= 1 - LESS:
        return {**out, "state": "watch", "days": (last - c.begun).days + 1}
    return {**out, "state": "ok"}


def _months(of: Callable[[date, date], float | None], last: date, start: date | None, since: date | None) -> list[dict[str, Any]]:
    """Twelve months, each with the same one of the last good year."""
    out = []
    for k in range(11, -1, -1):
        m = _month_back(last, k)
        n = 1
        while since and n < REACH_YEARS and years_back(m, n) >= since.replace(day=1):
            n += 1
        before = years_back(m, n)
        end = lambda d: _month_back(d, -1) - timedelta(days=1)  # noqa: E731
        prev = of(before, end(before)) if start is None or before >= start else None
        r = lambda v: None if v is None else round(v, 2)  # noqa: E731
        out.append({"m": f"{m:%Y-%m}", "v": r(of(m, min(end(m), last))), "prev": r(prev), "y": before.year})
    return out


def _first_of(days: Iterable[date], last: date) -> str | None:
    """Since when there are values, where that is less than a year and a month."""
    first = min(days, default=None)
    return first.isoformat() if first and first > last - timedelta(days=YEAR + WINDOW) else None


def _store(role: StoreRole, got: Readings, today: date, memo: dict[str, Any], tz: tzinfo) -> dict[str, Any]:
    last = today - timedelta(days=1)
    counted, measured = got.counted.get(role.id, {}), got.measured.get(role.id, {})
    runs, by_power = find_runs(counted, tz), find_runs(measured, tz)
    # One source for all of it: both differ by the losses in between. Counters, unless they are too
    # coarse for single hours or have not been there for long.
    hours = counted
    if not runs or len(runs) * 2 < len(by_power):
        runs, hours = by_power, measured
    start = date.fromisoformat(memo["from"]) if memo.get("from") else None
    first = min((r.day for r in runs), default=last)
    c = follow(lambda d: capacity(runs, d - timedelta(days=WINDOW - 1), d), first + timedelta(days=YEAR), last, start)
    if c.now is None and runs and start is None and last - first < timedelta(days=WINDOW):
        c.now = capacity(runs, first, last, 2)
    year = max(years_back(today), start) if start else years_back(today)
    months = _months(lambda a, b: capacity(runs, a, b, 2), last, start, c.since)
    vals = [m["v"] for m in months if m["v"] is not None]
    avg = sum(vals) / len(vals) if len(vals) >= AVG_MONTHS and (start is None or start <= years_back(today)) else None
    set_ = role.conf.get(role.capacity_key)
    take = avg if avg and role.fixed and (not set_ or (abs(avg / set_ - 1) >= TAKE and SANE[0] <= avg / set_ <= SANE[1])) else None

    # Hours the counters missed come from the power, as in the balance. Not for the efficiency: that needs one source.
    whole = {**measured, **hours} if hours is counted else hours
    given = sum(h[2] or 0.0 for t, h in whole.items() if t.astimezone(tz).date() >= year) / 1000
    late = {t: h for t, h in hours.items() if t.astimezone(tz).date() >= year}
    into, out = (sum(h[i] or 0.0 for h in late.values()) / 1000 for i in (1, 2))
    levels = [late[t][0] for t in sorted(late) if late[t][0] is not None]
    size = c.now or avg or set_
    left = (levels[-1] - levels[0]) / 100 * float(size) if levels and size else 0.0
    eta = (out + left) / into if into > 0 and len(late) >= WINDOW * 24 * COVERED else None
    return {
        "id": role.id, "kind": "store", "balcony": role.balcony, **_state(c, memo, last),
        "now": _r(c.now), "ref": _r(c.ref), "back": c.back, "avg": _r(avg), "take": round(take, 1) if take else None,
        "eta": round(eta * 100) if eta and 0.3 <= eta <= 1.0 else None,
        "out": round(given) if late else None, "months": months, "first": _first_of((t.astimezone(tz).date() for t in hours), last),
    }


def _r(v: float | None) -> float | None:
    return None if v is None else round(v, 2)


def _roof(pv: str, days: dict[date, DayYield], today: date, memo: dict[str, Any], judged: bool) -> dict[str, Any]:
    last, need = today - timedelta(days=1), round(COVERED * WINDOW)
    days = {d: u for d, u in days.items() if u.hours >= DAY_H and d < today}
    start = date.fromisoformat(memo["from"]) if memo.get("from") else None
    first = min(days, default=last)

    def throttled(d: date) -> bool:
        return sum(1 for k in range(WINDOW) if (u := days.get(d - timedelta(days=k))) and u.held >= HELD_H) >= HELD_DAYS

    def value(d: date) -> float | None:
        return best_days(days, d - timedelta(days=WINDOW - 1), d, need)

    if judged:
        # A throttled month follows the house, not the sun: no verdict on it. As the one to compare with it does no harm.
        c = follow(value, first + timedelta(days=YEAR), last, start, throttled)
        state = _state(c, memo, last)
        if c.now is not None and throttled(last):
            state = {**state, "state": "held"}
    else:
        c, state = Course(now=value(last)), {"state": "show", "pct": None, "since": None, "days": None}
    if c.now is None and last - first < timedelta(days=WINDOW):
        c.now = best_days(days, first, last, BEST)
        state["state"] = state["state"] if state["state"] == "show" or c.now is None else "new"
    # What is missing in a year, from the last good one.
    lost = lost_sent = None
    if c.since and c.ratio is not None:
        # It shows only once the last good days have left the window: the good year ended a window earlier.
        end = c.since - timedelta(days=WINDOW)
        whole = [u for d, u in days.items() if years_back(end) <= d < end]
        if len(whole) >= COVERED * YEAR:
            lost = sum(u.kwh for u in whole) / len(whole) * YEAR * (1 - c.ratio)
            known = sum(u.known for u in whole)
            lost_sent = sum(u.sent for u in whole) / known if known > 0 else None
    return {
        "id": pv, "kind": "pv", **state, "now": _r(c.now), "ref": _r(c.ref) if judged else None, "back": c.back,
        "lost_kwh": round(lost) if lost else None, "lost_sent": lost_sent,
        "months": _months(lambda a, b: best_days(days, a, b, BEST if b == last else 10), last, start, c.since) if judged
        else [{**m, "prev": None} for m in _months(lambda a, b: best_days(days, a, b, BEST if b == last else 10), last, None, None)],
        "first": _first_of(days, last),
    }


def evaluate(got: Readings, conf: dict[str, Any], today: date, memo: dict[str, dict[str, Any]], tz: tzinfo) -> list[dict[str, Any]]:
    """Every storage and PV system with its figures. ``memo``: per part what the user said of it
    ("from": compare anew from that day on; "fine": the share it had when it was called all right)."""
    roofs = set(conf.get(CONF_PV_POWER) or [])
    rows = [_store(s, got, today, memo.get(s.id, {}), tz) for s in stores_of(conf)]
    rows += [_roof(pv, got.roofs.get(pv, {}), today, memo.get(pv, {}), pv in roofs) for pv in all_pv(conf)]
    # The weather is ruled out only by another roof that is as usual.
    calm = [x for x in rows if x["kind"] == "pv" and x["state"] == "ok" and x["pct"] is not None and x["pct"] > -BACK * 100]
    for x in rows:
        other = next((y for y in calm if y["id"] != x["id"]), None) if x["kind"] == "pv" else None
        x["other"] = {"id": other["id"], "pct": other["pct"]} if other else None
    return rows


def reach(today: date, since: Iterable[date]) -> date:
    """The first day to read: two years and a window, and for what is reported its last good year."""
    first = years_back(today - timedelta(days=1), 2) - timedelta(days=WINDOW)
    return max(min([first, *(s - timedelta(days=YEAR + 3 * WINDOW) for s in since)]), years_back(today, REACH_YEARS))


async def async_read(hass: HomeAssistant, conf: dict[str, Any], today: date, since: Iterable[date]) -> Readings:
    """The storages' hours and the roofs' days, month by month: years of hours need not fit into the memory at once."""
    tz, got = dt_util.get_default_time_zone(), Readings()
    at, stores = reach(today, since).replace(day=1), stores_of(conf)
    while at < today:
        to = min(_month_back(at, -1), today)
        start, end = _midnight(at, tz), _midnight(to, tz)
        means = await async_statistics(
            hass, conf, start, end, power={*all_pv(conf), *store_powers(conf), conf.get(CONF_GRID_POWER)} - {None}, other={s.soc for s in stores},
            meters={"pv", "battery_charge", "battery_discharge", "balcony_charge", "balcony_discharge"})
        await hass.async_add_executor_job(add_hours, got, conf, means, _hours(start, end), tz)
        at = to
    return got
