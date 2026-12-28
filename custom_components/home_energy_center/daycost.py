"""Why a day cost more or less than usual. The sums are pure Python, unit-tested.

The day is set against every comparable day of the four weeks before it (workdays against workdays, days off
against days off), one by one, and the mean of the differences counts. Each part of a difference (a device, the
car, sun and battery, the price) is moved from the usual to this day's hours once as the first and once as the
last one; the middle of both is its share. What is left goes to "rest", so the parts always add up exactly.
Costs are the grid power at its hour's price less the feed-in payment, without the base fee.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CONF_CONSUMERS, CONF_HOUSE_POWER, CONF_PRICE_ENTITY
from .devicecheck import weather_driven
from .history import _hours, _inputs_at, _midnight, _power_ids, async_statistics, price_function
from .model import compute

BACK = 28  # days before it that are looked at
NEED_WORK, NEED_FREE = 5, 3  # comparable days it takes
HOURS = 23  # a day needs that many hours of data; the one in March has no more
NOTE_EUR, NOTE_SHARE = 0.5, 0.2  # less apart than this costs as much as usual
SECOND = 0.3  # share of the difference that makes a second reason worth its words
MAX_ITEMS, SMALL_EUR = 5, 0.05
MIN_DEGREES = 1.0


@dataclass(slots=True)
class DayHours:
    """One day by local hour, in kWh and money per kWh."""

    imp: list[float] = field(default_factory=lambda: [0.0] * 24)
    exp: list[float] = field(default_factory=lambda: [0.0] * 24)
    house: list[float] = field(default_factory=lambda: [0.0] * 24)  # with the car
    ev: list[float] = field(default_factory=lambda: [0.0] * 24)
    dev: dict[str, list[float]] = field(default_factory=dict)
    price: list[float | None] = field(default_factory=lambda: [None] * 24)
    feed: list[float] = field(default_factory=lambda: [0.0] * 24)
    seen: list[int] = field(default_factory=lambda: [0] * 24)

    def add(self, hour: int, *, imp: float, exp: float, house: float, ev: float, dev: dict[str, float], price: float | None, feed: float) -> None:
        """An hour's energy. The hour that comes twice in October is added up."""
        self.imp[hour] += imp
        self.exp[hour] += exp
        self.house[hour] += house
        self.ev[hour] += ev
        for e, v in dev.items():
            self.dev.setdefault(e, [0.0] * 24)[hour] += v
        self.price[hour], self.feed[hour] = price, feed
        self.seen[hour] += 1

    @property
    def whole(self) -> bool:
        return sum(1 for n in self.seen if n) >= HOURS and all(p is not None for p, n in zip(self.price, self.seen, strict=True) if n)

    def costs(self) -> list[float]:
        return [i * (p or 0.0) - e * f for i, e, p, f in zip(self.imp, self.exp, self.price, self.feed, strict=True)]

    @property
    def cost(self) -> float:
        return sum(self.costs())


# What a day's costs are made of: the loads by name, what sun and battery gave, and both prices.
Parts = dict[str, Any]


def _parts(day: DayHours, devices: Collection[str]) -> Parts:
    dev = {f"dev:{e}": day.dev.get(e, [0.0] * 24) for e in devices}
    rest = [h - c - sum(v[i] for v in dev.values()) for i, (h, c) in enumerate(zip(day.house, day.ev, strict=True))]
    return {**dev, "car": day.ev, "rest": rest,
            "sun": [h - i + e for h, i, e in zip(day.house, day.imp, day.exp, strict=True)],
            "price": ([p or 0.0 for p in day.price], day.feed, [bool(n) for n in day.seen])}


def _given(day: DayHours) -> float:
    """What sun and battery gave that day, used at home or fed in."""
    return sum(day.house) - sum(day.imp) + sum(day.exp)


def _money(x: Parts) -> float:
    price, feed, _ = x["price"]
    loads = [v for k, v in x.items() if k not in ("sun", "price")]
    out = 0.0
    for i in range(24):
        net = sum(v[i] for v in loads) - x["sun"][i]
        out += net * price[i] if net > 0 else net * feed[i]
    return out


def _fill(a: Parts, b: Parts) -> Parts:
    """``a`` with ``b``'s prices in the hours it does not have (the one left out in March)."""
    (p, f, seen), (q, g, _) = a["price"], b["price"]
    return {**a, "price": ([x if n else y for x, y, n in zip(p, q, seen, strict=True)], [x if n else y for x, y, n in zip(f, g, seen, strict=True)], seen)}


def split(day: DayHours, others: list[DayHours], devices: Collection[str]) -> dict[str, float]:
    """What each part adds to the day's costs against the mean of the others; all of it adds up to the difference."""
    out: dict[str, float] = {}
    for other in others:
        a, b = _parts(other, devices), _parts(day, devices)
        a, b = _fill(a, b), _fill(b, a)
        low, high, got = _money(a), _money(b), 0.0
        for k in a:
            if k == "rest":
                continue
            v = (_money({**a, k: b[k]}) - low + high - _money({**b, k: a[k]})) / 2
            out[k] = out.get(k, 0.0) + v / len(others)
            got += v
        out["rest"] = out.get("rest", 0.0) + (day.cost - other.cost - got) / len(others)
    return out


def _paid(days: list[DayHours]) -> float | None:
    """The mean price of what came from the grid."""
    kwh = sum(sum(d.imp) for d in days)
    return sum(i * (p or 0.0) for d in days for i, p in zip(d.imp, d.price, strict=True)) / kwh if kwh > 0.05 else None


def verdict(cost: float, usual: float) -> str:
    diff = cost - usual
    if abs(diff) < NOTE_EUR or abs(diff) < NOTE_SHARE * abs(usual):
        return "same"
    return "more" if diff > 0 else "less"


def explain(day: DayHours, others: list[DayHours], devices: list[dict[str, Any]], colder: float | None = None) -> dict[str, Any]:
    """The day against its comparable ones: verdict, parts and the reasons to name. ``devices``: id, name, sym, icon;
    ``colder``: by how many degrees it was colder than on the others, None where nobody knows."""
    n, cost, usual = len(others), round(day.cost, 2), round(sum(d.cost for d in others) / len(others), 2)
    kind, diff = verdict(cost, usual), round(cost - usual, 2)
    eur = split(day, others, [d["id"] for d in devices])
    mean = lambda f: sum(f(d) for d in others) / n  # noqa: E731
    items: list[dict[str, Any]] = []
    for d in devices:
        use = lambda x, e=d["id"]: sum(x.dev.get(e, ()))  # noqa: E731
        items.append({"k": "dev", "id": d["id"], "name": d["name"], "sym": d.get("sym"), "icon": d.get("icon"), "weather": weather_driven(d),
                      "eur": eur[f"dev:{d['id']}"], "now": use(day), "usual": mean(use)})
    items.append({"k": "car", "eur": eur["car"], "now": sum(day.ev), "usual": mean(lambda x: sum(x.ev))})
    items.append({"k": "sun", "eur": eur["sun"], "now": _given(day), "usual": mean(_given)})
    paid, before = _paid([day]), _paid(others)
    items.append({"k": "price", "eur": eur["price"], "now": paid, "usual": before})
    for x in items:
        x["eur"] = round(x["eur"], 2)  # to the cent, so the list adds up as it is shown
    items.sort(key=lambda x: -abs(x["eur"]))
    shown = [x for x in items if abs(x["eur"]) >= SMALL_EUR and x["now"] is not None and x["usual"] is not None][:MAX_ITEMS - 1]
    metered = [f"dev:{d['id']}" for d in devices]
    rest_kwh = lambda x: sum(_parts(x, [e[4:] for e in metered])["rest"])  # noqa: E731
    rest = {"k": "rest", "eur": round(diff - sum(x["eur"] for x in shown), 2), "now": rest_kwh(day), "usual": mean(rest_kwh), "more": len(items) - len(shown) > 0 and any(
        abs(x["eur"]) >= 0.01 for x in items if x not in shown)}

    # The reasons: what pulls the same way, two at most, and only if they carry half of it.
    why: list[int] = []
    if kind != "same":
        pull = [(i, x["eur"] / diff) for i, x in enumerate(shown) if x["eur"] * diff > 0]
        why = [i for k, (i, part) in enumerate(pull[:2]) if k == 0 or part >= SECOND]
        if sum(part for i, part in pull if i in why) < 0.5:
            why = []
    lead = shown[why[0]] if why else None
    cold = None
    if lead and lead.get("weather") and colder is not None and abs(colder) >= MIN_DEGREES and (colder > 0) == (diff > 0):
        cold = round(colder, 1)
    out = lambda x: {**x, "now": round(x["now"], 3), "usual": round(x["usual"], 3)}  # noqa: E731
    c, u = day.costs(), [d.costs() for d in others]
    return {
        "kind": kind, "cost": cost, "usual": usual, "diff": diff, "n": n,
        "items": [out(x) for x in shown], "rest": out(rest), "why": why,
        "others": kind != "same" and not why and rest["eur"] / diff >= 0.5 and not rest["more"],
        "colder": cold, "hours": [{"c": round(c[i], 4), "u": round(sum(x[i] for x in u) / n, 4)} for i in range(24)],
    }


def comparable(day: date, workday: dict[date, bool], away: Collection[date]) -> list[date]:
    """The days of the same kind in the four weeks before, without those nobody was at home."""
    return [d for k in range(1, BACK + 1) if (d := day - timedelta(days=k)) not in away and workday.get(d) == workday.get(day)]


def collect(conf: dict[str, Any], means: dict[str, Any], start: datetime, end: datetime, tz: tzinfo, price_at: Any, feed_at: Any) -> dict[date, DayHours]:
    out: dict[date, DayHours] = {}
    for t in _hours(start, end):
        inp = _inputs_at(conf, means, t, counters=True)
        snap = compute(inp)
        if snap.house is None or snap.grid_import is None or snap.grid_export is None:
            continue
        local = t.astimezone(tz)
        out.setdefault(local.date(), DayHours()).add(
            local.hour, imp=snap.grid_import / 1000, exp=snap.grid_export / 1000, house=snap.house / 1000, ev=snap.ev / 1000,
            dev={e: max(0.0, w) / 1000 for e, w in inp.consumers.items() if w is not None},
            price=price_at(t), feed=feed_at(t))
    return out


async def async_day_why(hass: HomeAssistant, coordinator: Any, day: date) -> dict[str, Any]:
    """Why this finished day cost what it did; {"available": False, "reason"} where there is nothing to compare."""
    conf, tz = coordinator.conf, dt_util.get_default_time_zone()
    first = day - timedelta(days=BACK)
    away = coordinator.away_days()
    if day in away:
        return {"available": False, "reason": "away"}
    workday = await coordinator.async_workdays([first + timedelta(days=k) for k in range(BACK + 1)])
    start, end = _midnight(first, tz), _midnight(day + timedelta(days=1), tz)
    means = await async_statistics(hass, conf, start, end, power=set(_power_ids(conf)) | {conf.get(CONF_HOUSE_POWER)} - {None},
                                   other={conf.get(CONF_PRICE_ENTITY)} - {None})
    price, feed = price_function(coordinator, means), coordinator.feed_in_function()
    devices = [d for d in coordinator._device_list() if d["id"] in conf.get(CONF_CONSUMERS, [])]
    log = coordinator.load_log.rows

    def work() -> dict[str, Any]:
        days = collect(conf, means, start, end, tz, price, feed)
        if day not in days or not days[day].whole:
            return {"available": False, "reason": "data"}
        own = {"cost": round(days[day].cost, 2), "work": bool(workday.get(day))}
        same = [d for d in comparable(day, workday, away) if d in days and days[d].whole]
        if len(same) < (NEED_WORK if workday.get(day) else NEED_FREE):
            return {"available": False, "reason": "few", **own}
        temps = [log[d.isoformat()][0] for d in same if d.isoformat() in log]
        now = log.get(day.isoformat())
        colder = sum(temps) / len(temps) - now[0] if now and len(temps) * 2 >= len(same) else None
        return {"available": True, "day": day.isoformat(), **own, **explain(days[day], [days[d] for d in same], devices, colder)}

    return await hass.async_add_executor_job(work)
