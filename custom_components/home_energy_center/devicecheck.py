"""The device check: what every device costs in a year, and which one slowly uses more.

The last 30 whole days are set against the same days a year earlier, so summer and winter do not
mislead; without that year against the 90 days before. Days when nobody was at home are left out on
both sides: a holiday last year must not make this year's use look like more. The hours come from the long-term statistics,
month by month, and are added up to days at once: two years of hours of many devices do not have to
fit into the memory of a small machine together.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
import re
from statistics import median
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .baseload import NIGHT_END, BaseDay
from .const import CONF_CONSUMER_METERS, CONF_CONSUMERS, CONF_HOUSE_POWER, CONF_PRICE_ENTITY
from .history import Series, _either, _hours, _inputs_at, _midnight, _power_ids, async_statistics, price_function
from .model import compute

RECENT = 30  # days that are looked at
BEFORE = 90  # days before them, where there is no year earlier
COVERED = 0.8  # share of the days that must have data, else there is no comparison
AT_HOME = 12  # days with somebody at home that a comparison needs at least
FULL_DAY_H = 20  # hours of data that make a day count in a comparison
HIGH_PCT, HIGH_EUR = 20, 10.0  # more by this much, in percent and in euros a year: worth a look
SETTLED_PCT = 10  # back below this: what was marked as fine is forgotten
STANDBY_MIN_W = 1.0

# Heating and cooling follow the weather. "Wärmepumpentrockner" is a dryer.
WEATHER_SYMS = frozenset({"heatpump", "heat"})
WEATHER = re.compile(r"w(ä|ae)rmepumpe(?!n)|heat[-_ ]?pump(?!.*dry)|\bwp\b|heiz|\bfbh|fu(ß|ss)boden|heater|heating|radiator|infrarot|konvektor|klima|air[-_ ]?con", re.I)


@dataclass(slots=True)
class DayUse:
    """One device on one day."""

    kwh: float = 0.0
    hours: int = 0
    eur: float = 0.0
    priced: float = 0.0  # kWh whose price is known
    grid: float = 0.0  # kWh from the grid
    sourced: float = 0.0  # kWh whose origin was worked out
    low: float | None = None  # lowest hourly mean in W


Days = dict[str, dict[date, DayUse]]


def weather_driven(device: dict[str, Any]) -> bool:
    """Whether the weather decides over the device's use: then there is no verdict. A chosen symbol wins over the name."""
    if device.get("hp"):
        return True
    if device.get("sym"):
        return device["sym"] in WEATHER_SYMS
    return any(WEATHER.search(str(device[k])) for k in ("name", "id", "icon") if device.get(k))


def add_hours(days: Days, conf: dict[str, Any], means: dict[str, Series], hours: Iterable[datetime], tz: tzinfo,
              price_at: Callable[[datetime], float | None] | None, base: dict[date, BaseDay] | None = None, weather: Collection[str] = ()) -> None:
    """Add the hours to the devices' days. ``price_at`` None: only the energy, as for the year before.
    ``base``: also the house's days for the base load (baseload.py), without the ``weather`` devices."""
    meters = conf.get(CONF_CONSUMER_METERS) or {}
    for t in hours:
        found = [(e, max(0.0, w)) for e in conf.get(CONF_CONSUMERS, []) if (w := _either(means, meters.get(e), e, t, True)) is not None]
        if not found and (base is None or price_at is None):
            continue
        day = t.astimezone(tz).date()
        share = price = None
        if price_at is not None:
            snap = compute(_inputs_at(conf, means, t, counters=True))
            # Without a known origin everything counts as from the grid, like in the devices' window.
            share = snap.mix.grid if snap.house is not None and snap.mix else 1.0
            price = price_at(t)
            if base is not None and snap.house is not None:
                hour, still = t.astimezone(tz).hour, None
                if hour < NIGHT_END:  # its shape: from the powers first, a coarse counter has hours of nothing
                    shape = compute(_inputs_at(conf, means, t, counters=False))
                    if shape.house is not None:
                        still = max(0.0, shape.house - shape.ev - sum(max(0.0, _either(means, meters.get(e), e, t, False) or 0.0) for e in weather))
                base.setdefault(day, BaseDay()).add(hour, still, share, price)
        for e, w in found:
            use = days.setdefault(e, {}).setdefault(day, DayUse())
            kwh = w / 1000
            use.kwh += kwh
            use.hours += 1
            if share is not None:
                use.grid += kwh * share
                use.sourced += kwh
                if price is not None:
                    use.eur += kwh * share * price
                    use.priced += kwh
            # What it draws at rest: from the power, a coarse counter has hours of nothing.
            power = means.get(e, {}).get(t)
            low = w if power is None else max(0.0, power)
            use.low = low if use.low is None else min(use.low, low)


def _year_earlier(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:
        return day.replace(year=day.year - 1, day=28)


def _month_back(day: date, n: int) -> date:
    m = day.year * 12 + day.month - 1 - n
    return date(m // 12, m % 12 + 1, 1)


def _thirty(use: dict[date, DayUse], end: date, n: int, away: Collection[date]) -> float | None:
    """kWh in 30 days, from the ``n`` days before ``end`` without those ``away``; None with too few of them."""
    home = [d for k in range(1, n + 1) if (d := end - timedelta(days=k)) not in away]
    vals = [u.kwh for d in home if (u := use.get(d)) and u.hours >= FULL_DAY_H]
    return sum(vals) / len(vals) * RECENT if len(home) >= AT_HOME and len(vals) >= COVERED * len(home) else None


def _months(use: dict[date, DayUse], today: date) -> list[dict[str, Any]]:
    """The last twelve months, each with the same one a year earlier."""
    sums: dict[str, float] = {}
    for day, u in use.items():
        sums[f"{day:%Y-%m}"] = sums.get(f"{day:%Y-%m}", 0.0) + u.kwh
    get = lambda d: round(sums[k], 1) if (k := f"{d:%Y-%m}") in sums else None  # noqa: E731
    last = today - timedelta(days=1)
    return [{"m": f"{m:%Y-%m}", "kwh": get(m), "prev": get(_month_back(m, 12))} for k in range(11, -1, -1) if (m := _month_back(last, k))]


def _one(device: dict[str, Any], use: dict[date, DayUse], today: date, fine: float | None, away: Collection[date]) -> dict[str, Any]:
    start = _year_earlier(today)
    year = [u for d, u in use.items() if start <= d < today]
    kwh, eur = sum(u.kwh for u in year), sum(u.eur for u in year)
    priced, sourced = sum(u.priced for u in year), sum(u.sourced for u in year)
    first = min(use, default=None)
    ct = eur / priced if priced > 0 else None  # euros per kWh, the sun's share already taken off

    n30, v30, vs, out = _thirty(use, today, RECENT, away), None, None, False
    if n30 is not None:
        for kind, end, n in (("year", start, RECENT), ("before", today - timedelta(days=RECENT), BEFORE)):
            if (v30 := _thirty(use, end, n, away)) is not None:
                vs = kind
                out = any(e - timedelta(days=m) <= d < e for e, m in ((today, RECENT), (end, n)) for d in away)
                break
    pct = round((n30 / v30 - 1) * 100) if vs and v30 and v30 > 0.05 else None
    more = (n30 - v30) / RECENT * 365 * ct if pct is not None and ct is not None else None
    weather = weather_driven(device)
    high = not weather and pct is not None and pct >= HIGH_PCT and more is not None and more >= HIGH_EUR
    ok = high and fine is not None and n30 < fine * (1 + HIGH_PCT / 100)

    lows = [u.low for k in range(1, RECENT + 1) if (u := use.get(today - timedelta(days=k))) and u.hours >= FULL_DAY_H and u.low is not None]
    standby = median(lows) if lows else 0.0
    r = lambda v, n=1: None if v is None else round(v, n)  # noqa: E731
    return {
        **{k: device.get(k) for k in ("id", "name", "sym", "icon")},
        "kwh": r(kwh) if year else None, "eur": r(eur, 2) if ct is not None else None,
        "since": first.isoformat() if first and first > start + timedelta(days=3) else None,
        "grid": r(sum(u.grid for u in year) / sourced, 2) if sourced > 0 else None,
        "n30": r(n30), "v30": r(v30), "vs": vs, "pct": pct, "more_eur": r(more, 2),
        "weather": weather, "high": high and not ok, "ok": ok, "away": out,
        "standby_w": round(standby) if standby >= STANDBY_MIN_W else None,
        # What a heating draws at rest in winter says nothing about the year.
        "standby_eur": r(standby * 8.76 * ct, 2) if not weather and standby >= STANDBY_MIN_W and ct is not None else None,
        "months": _months(use, today),
    }


def evaluate(days: Days, devices: list[dict[str, Any]], today: date, fine: dict[str, float],
             away: Collection[date] = ()) -> list[dict[str, Any]]:
    """Every device with its figures, the dearest first. ``fine``: 30 days' kWh the user called all right;
    ``away``: the days nobody was at home."""
    out = [_one(d, days.get(d["id"], {}), today, fine.get(d["id"]), away) for d in devices]
    return sorted(out, key=lambda x: (-(x["eur"] or 0), -(x["kwh"] or 0)))


async def async_read_days(hass: HomeAssistant, coordinator: Any, today: date, base: dict[date, BaseDay] | None = None, weather: Collection[str] = ()) -> Days:
    """The devices' days of the last twelve months and the twelve before, month by month. ``base``, ``weather``: see add_hours."""
    conf, tz = coordinator.conf, dt_util.get_default_time_zone()
    consumers = set(conf.get(CONF_CONSUMERS, []))
    last = today - timedelta(days=1)
    first_cost = _year_earlier(today).replace(day=1)  # from here on with price and origin
    days: Days = {}
    for k in range(23, -1, -1):
        month = _month_back(last, k)
        start, end = _midnight(month, tz), _midnight(min(_month_back(month, -1), today), tz)
        if month >= first_cost:
            means = await async_statistics(hass, conf, start, end, power=set(_power_ids(conf)) | {conf.get(CONF_HOUSE_POWER)} - {None},
                                           other={conf.get(CONF_PRICE_ENTITY)} - {None})
            price = price_function(coordinator, means)
        else:
            means = await async_statistics(hass, conf, start, end, power=consumers, other=set(), meters={"consumer"})
            price = None
        await hass.async_add_executor_job(add_hours, days, conf, means, _hours(start, end), tz, price, base, weather)
    return days
