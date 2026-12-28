"""The prepayment check: does the monthly payment to the supplier cover the year up to the bill?

Everything is worked out per day, so the billing year may begin on any date. What is measured counts
as it was; a day still ahead is expected to need what the same day needed a year earlier, at today's
price. Without that year the use from the last bill gives a rough answer.
"""

from __future__ import annotations

import calendar
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
import math
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .balance import _async_means
from .history import _hours, _inputs_at, _midnight, price_function
from .longterm import View, has_sources, month_start, next_month
from .model import compute

FULL_DAY_H = 20  # hours of data that make a day count
LOST_DAYS = 36  # days of the year that may have neither a value nor one of the year before
SPREAD = 0.15  # the use still ahead may differ by this much
FITS = 0.05  # a difference up to this share of the year's costs is none
PRICE_DAYS = 30  # a price that changes by the hour: the mean of these days stands for the ones ahead

RateOn = Callable[[date], float]


@dataclass
class DayUse:
    """One day's import from the grid and what it cost, without the base fee."""

    kwh: float = 0.0
    eur: float = 0.0
    hours: float = 0.0


Days = dict[date, DayUse]


def plus_months(day: date, n: int) -> date:
    """The same day of a later month; the last one where the month is shorter."""
    i = day.year * 12 + day.month - 1 + n
    y, m = i // 12, i % 12 + 1
    return date(y, m, min(day.day, calendar.monthrange(y, m)[1]))


def year_begin(start: date, today: date) -> date:
    """The begin of the billing year that is running, from any of its begins."""
    n = today.year - start.year
    begin = plus_months(start, 12 * n)
    return begin if begin <= today else plus_months(start, 12 * (n - 1))


def ten(value: float) -> int:
    """To 10 EUR: more would pretend to know the future."""
    return math.floor(value / 10 + 0.5) * 10


def payments(cfg: dict[str, Any], begin: date) -> list[float]:
    """What is paid each time in the billing year from ``begin``: one payment in each of its first months."""
    rows = sorted((date.fromisoformat(p["from"]), float(p["eur"])) for p in cfg["pays"])
    out = []
    for i in range(cfg["n"]):
        at = plus_months(begin, i)
        # The oldest amount also stands for the time before it.
        out.append(next((eur for day, eur in reversed(rows) if day <= at), rows[0][1]))
    return out


def current(cfg: dict[str, Any], today: date) -> dict[str, Any]:
    """The entries as the running billing year has them, for the window: amounts by the month they begin in."""
    begin = year_begin(date.fromisoformat(cfg["start"]), today)
    pays: list[dict[str, Any]] = []
    for i, eur in enumerate(payments({**cfg, "n": 12}, begin)):
        if not pays or pays[-1]["eur"] != eur:
            pays.append({"month": i, "eur": eur})
    return {"start": begin.isoformat(), "n": cfg["n"], "pays": pays, "year_kwh": cfg.get("year_kwh"), "bonus": bonus_of(cfg, begin)}


def bonus_of(cfg: dict[str, Any], begin: date) -> dict[str, Any] | None:
    """The bonus, only in the billing year it was entered for."""
    b = cfg.get("bonus")
    return {k: b[k] for k in ("kind", "value", "base", "how")} if b and b["year"] == begin.isoformat() else None


def _groups(pays: list[float]) -> list[list[float]]:
    out: list[list[float]] = []
    for eur in pays:
        if out and out[-1][1] == eur:
            out[-1][0] += 1
        else:
            out.append([1, eur])
    return out


def evaluate(cfg: dict[str, Any], days: Days, today: date, price_on: RateOn, base_on: RateOn) -> dict[str, Any]:
    """The billing year month by month and what is left at its end. ``days`` go up to yesterday.

    With too many days that have no value in either year nothing is guessed: ``state`` is "first" then, or
    "rough" with the use from the last bill, where that is entered."""
    begin = year_begin(date.fromisoformat(cfg["start"]), today)
    edges = [plus_months(begin, i) for i in range(13)]
    whole = {d: u for d, u in days.items() if u.hours >= FULL_DAY_H}
    all_days = [begin + timedelta(days=i) for i in range((edges[12] - begin).days)]

    def estimate(d: date) -> float | None:
        earlier = whole.get(plus_months(d, -12))
        return earlier.kwh if earlier else None

    lost = [d for d in all_days if not (d < today and d in whole) and estimate(d) is None]
    out: dict[str, Any] = {"begin": begin.isoformat(), "end": (edges[12] - timedelta(days=1)).isoformat(), "next": edges[12].isoformat(),
                           "since": min(whole).isoformat() if whole else None}
    rough = len(lost) > LOST_DAYS
    if rough and not cfg.get("year_kwh"):
        return {**out, "state": "first"}

    base = [sum(base_on(d) for d in _span(a, b)) / (b - a).days for a, b in zip(edges, edges[1:])]
    months: list[dict[str, Any]] = []
    gaps = 0
    if rough:
        price = sum(price_on(d) for d in all_days) / len(all_days)
        use = open_eur = float(cfg["year_kwh"]) * price
        so_far = None
    else:
        use = open_eur = so_far = 0.0
        # The few days without any value are as the others of their month, or else of the year.
        spare = _mean([u.kwh for u in whole.values()])
        for i, (a, b) in enumerate(zip(edges, edges[1:])):
            near = _mean([whole[d].kwh for d in _span(a, b) if d in whole], spare)
            past = ahead = 0.0
            for d in _span(a, b):
                if d < today and d in whole:
                    past += whole[d].eur
                    continue
                kwh = estimate(d)
                eur = (near if kwh is None else kwh) * price_on(d)
                open_eur += eur
                if d < today:
                    past, gaps = past + eur, gaps + 1
                else:
                    ahead += eur
            gone = min(max((today - a).days, 0), (b - a).days) / (b - a).days
            known = past + base[i] * gone
            use += past + ahead
            so_far += known
            months.append({"from": a.isoformat(), "eur": round(past + ahead + base[i], 2), "known": round(known, 2),
                           "state": "past" if b <= today else "next" if a > today else "now"})

    n, pays = cfg["n"], payments(cfg, begin)
    done = sum(a <= today for a in edges[:12])
    paid_n = min(done, n)
    left = n - paid_n
    cost, now = use + sum(base), pays[-1]
    total, paid = ten(cost), sum(pays)
    b = bonus_of(cfg, begin)
    bonus = None
    off = 0.0
    if b:
        value = b["value"] if b["kind"] == "eur" else ten((cost if b["base"] == "all" else use) * b["value"] / 100)
        off = value if b["how"] == "bill" else 0.0
        bonus = {**b, "eur": value}
    diff = ten(total - off - paid)
    return {
        **out, "state": "rough" if rough else "result", "months": months, "gaps": gaps,
        "kind": "fit" if abs(diff) <= total * FITS else "more" if diff > 0 else "less",
        "total": total, "paid": round(paid, 2), "groups": _groups(pays), "bonus": bonus, "off": off, "diff": diff,
        "range": ten(open_eur * SPREAD), "now": now, "fit": math.ceil(cost / n - 1e-6),
        # The rest of the year evened out: what the payments still to come would have to be.
        "left": left, "even": math.ceil((sum(pays[paid_n:]) + diff) / left - 1e-6) if left else None,
        "paid_n": paid_n, "n": n, "paid_now": round(sum(pays[:paid_n]), 2), "so_far": None if so_far is None else round(so_far, 2),
    }


def _span(a: date, b: date) -> Iterable[date]:
    return (a + timedelta(days=i) for i in range((b - a).days))


def _mean(values: list[float], other: float = 0.0) -> float:
    return sum(values) / len(values) if values else other


def usual_price(days: Days, today: date) -> float | None:
    """The mean price per kWh of the last days, weighted by use; of the whole year where they had next to none."""
    for since in (today - timedelta(days=PRICE_DAYS), date.min):
        rows = [u for d, u in days.items() if d >= since]
        kwh = sum(u.kwh for u in rows)
        if kwh >= 1:
            return sum(u.eur for u in rows) / kwh
    return None


def add_hours(days: Days, conf: dict[str, Any], means: dict[str, Any], hours: list[datetime], tz: tzinfo,
              price_at: Callable[[datetime], float | None], skip: frozenset[str]) -> None:
    """Add up hours to days, as the balance counts them."""
    for t in hours:
        local = t.astimezone(tz)
        if local.strftime("%Y-%m") in skip:
            continue
        snap = compute(_inputs_at(conf, means, t, counters=True))
        if snap.house is None:
            continue
        use, kwh = days.setdefault(local.date(), DayUse()), snap.grid_import / 1000
        use.kwh += kwh
        use.eur += kwh * (price_at(t) or 0.0)
        use.hours += 1


def add_month(days: Days, month: dict[str, Any], price: float) -> None:
    """A month of Zeitarchiv, spread evenly over the days it has values for (its last ones)."""
    y, m = int(month["k"][:4]), int(month["k"][5:])
    last, n = calendar.monthrange(y, m)[1], round(month["hours"] / 24)
    cost = month["import_cost_eur"] if month["import_cost_eur"] is not None else month["grid_import_kwh"] * price
    for day in range(last - n + 1, last + 1):
        days[date(y, m, day)] = DayUse(month["grid_import_kwh"] / n, cost / n, 24)


async def async_read_days(hass: HomeAssistant, coordinator: Any, longterm: View, today: date) -> Days:
    """The days of the last twelve months, month by month: a year of hours need not fit into the memory at once."""
    conf, tz = coordinator.conf, dt_util.get_default_time_zone()
    start, end = _midnight(plus_months(today, -12), tz), _midnight(today, tz)
    days: Days = {}
    plain = price_function(coordinator, {})
    for month in longterm.months(start, end):
        add_month(days, month, plain(month_start(month["k"]) + timedelta(days=14)) or 0.0)
    at = max(start, month_start(longterm.cut))
    while at < end and has_sources(conf):
        to = min(month_start(next_month(at.astimezone(tz).strftime("%Y-%m"))), end)
        if at.astimezone(tz).strftime("%Y-%m") not in longterm.fill:
            means, _ = await _async_means(hass, conf, at, to, coordinator.source)
            price = price_function(coordinator, means)
            await hass.async_add_executor_job(add_hours, days, conf, means, _hours(at, to), tz, price, longterm.fill)
        at = to
    return {d: u for d, u in days.items() if plus_months(today, -12) <= d < today}
