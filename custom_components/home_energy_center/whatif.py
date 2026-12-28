"""What if there had been more modules or a bigger battery: the measured year, hour by hour, once more.

Every hour is taken apart into what was left over and what was missing without the home battery. Both
happen within one hour, so they stay apart instead of being netted. The plant of today and every choice
then run through the same simple battery. Only the difference between the two is used and put on top of
what was measured, so the errors of the simulation mostly cancel out.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from math import inf, sqrt
from typing import Any

from .const import (
    CONF_BATTERY_CAPACITY, CONF_BATTERY_EFFICIENCY, CONF_BATTERY_MAX_DISCHARGE, CONF_BATTERY_POWER, CONF_BATTERY_RESERVE,
    CONF_BATTERY_SOC_LIMIT, CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY, CONF_PV_EXTRAS, CONF_PV_POWER, DEFAULT_BATTERY_RESERVE,
)
from .history import Series, _hours, _inputs_at, _pv_at, held_back
from .longterm import GAP_SHARE
from .model import compute
from .roles import all_pv, direct_pv, homes

MODULES_KWP = (0.0, 1.0, 2.0, 4.0, 6.0, 8.0)
BATTERY_KWH = (0.0, 2.5, 5.0, 7.5, 10.0, 15.0)  # usable
EFFICIENCY = 90.0  # round trip in %, where none is set
NEW_POWER_W, NEW_C = 5000.0, 0.5  # a new battery gives at most this, and at most this share of its size per hour
MIN_DAYS = 30  # less than that says nothing about a year
OFF_SHARE, OFF_KWH = 0.05, 50.0  # the simulation of today's plant misses the meter by more: worth saying
HELD_SHARE, SUN_W = 0.1, 100.0  # of the hours with sun an inverter turned itself down: less than that is chance
NO_EXPORT = 0.005  # feeds in less than this share of its yield: nothing may be fed in


@dataclass(slots=True)
class Tank:
    """The home batteries of today together, as what can really be used of them."""

    kwh: float = 0.0
    eta: float = EFFICIENCY / 100  # round trip
    power_w: float | None = None  # None: as measured
    help_from: float | None = None  # share of the usable size from which it gives to the car's grid charging; None: never


@dataclass(slots=True)
class Hour:
    """One measured hour (Wh). up: left over, home and car: missing, all without the home battery."""

    month: int
    up: float
    home: float
    car: float
    sun: float  # what one more kWp would have made
    price: float
    feed: float


@dataclass(slots=True)
class Run:
    imp: float = 0.0
    exp: float = 0.0
    out: float = 0.0
    imp_eur: float = 0.0
    exp_eur: float = 0.0
    months: list[float] = field(default_factory=lambda: [0.0] * 12)


def with_modules(hours: list[Hour], kwp: float) -> list[Hour]:
    """The hours with more modules. In an hour with both, a share of it had sun to spare and the rest
    was short of it: the new yield is split the same way."""
    if not kwp:
        return hours
    out = []
    for h in hours:
        more, need = h.sun * kwp, h.home + h.car
        used = min(need, more * need / (h.up + need)) if need > 0 else 0.0
        home = min(h.home, used)  # the house first, then the car
        out.append(Hour(h.month, h.up + more - used, h.home - home, h.car - (used - home), h.sun, h.price, h.feed))
    return out


def run(hours: list[Hour], kwh: float, eta: float, charge_w: float, discharge_w: float, help_from: float | None) -> Run:
    """The hours through one battery of ``kwh`` usable size: first what is left over, then what is missing."""
    r, cap, one, energy = Run(), kwh * 1000, sqrt(min(1.0, max(0.05, eta))), 0.0
    level = inf if help_from is None else help_from * cap
    for h in hours:
        up, home, car = h.up, h.home, h.car
        if cap:
            into = min(up, charge_w, (cap - energy) / one)
            energy += into * one
            up -= into
            helps = energy >= level
            give = min(home + car if helps else home, discharge_w, energy * one)
            energy -= give / one
            r.out += give
            need = home + car - give
        else:
            need = home + car
        r.imp += need
        r.imp_eur += need * h.price
        r.months[h.month] += need
        r.exp += up
        r.exp_eur += up * h.feed
    return r


def tank_of(conf: dict[str, Any], settings: list[dict[str, Any]], measured: dict[str, float], help_from: float | None) -> Tank | None:
    """Today's batteries together; None when one of them has neither a set nor a measured capacity."""
    sizes, power = [], 0.0
    for own, now in zip(homes(conf), settings, strict=True):
        if not own.get(CONF_BATTERY_POWER):
            continue
        cap = float(now.get(CONF_BATTERY_CAPACITY) or measured.get("battery" if own is conf else own["id"]) or 0)
        if cap <= 0:
            return None
        low = float(now[CONF_BATTERY_RESERVE] if now.get(CONF_BATTERY_RESERVE) is not None else DEFAULT_BATTERY_RESERVE)
        top = float(now.get(CONF_BATTERY_SOC_LIMIT) or 100)
        sizes.append((cap, max(0.0, top - low) / 100, low / 100, float(now.get(CONF_BATTERY_EFFICIENCY) or EFFICIENCY) / 100))
        most = float(now.get(CONF_BATTERY_MAX_DISCHARGE) or 0)
        power = power + most if most and power is not None else None
    if not sizes:
        return Tank()
    whole, usable = sum(s[0] for s in sizes), sum(s[0] * s[1] for s in sizes)
    if usable <= 0:
        return None
    low = sum(s[0] * s[2] for s in sizes)
    return Tank(usable, sum(s[0] * s[3] for s in sizes) / whole, power,
                None if help_from is None else max(0.0, help_from / 100 * whole - low) / usable)


def template(conf: dict[str, Any]) -> tuple[list[str], float]:
    """The systems new modules are taken to be like, and their power in kWp: the roofs, else the balcony
    modules without a storage. Modules behind a storage of their own are throttled by it."""
    extras = conf.get(CONF_PV_EXTRAS) or {}
    known = {e: float(p) for e in (conf.get(CONF_PV_POWER) or direct_pv(conf)) if (p := (extras.get(e) or {}).get("peak_kw"))}
    return list(known), sum(known.values())


def _first(conf: dict[str, Any], means: dict[str, Series], start: datetime) -> datetime:
    """From when on every part of the plant of today was there."""
    begins = []
    for own in homes(conf):
        if (power := own.get(CONF_BATTERY_POWER)) and means.get(power):
            begins.append(min(means[power]))
    for pv in all_pv(conf):
        meter = ((conf.get(CONF_PV_EXTRAS) or {}).get(pv) or {}).get("energy")
        if got := [min(means[e]) for e in (pv, meter) if e and means.get(e)]:
            begins.append(min(got))
    return max([start, *begins])


def _next_day(t: datetime, tz: tzinfo) -> datetime:
    """The local midnight at or after a moment."""
    local = t.astimezone(tz)
    day = datetime.combine(local.date(), datetime.min.time(), tz)
    return day if day == local else datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tz)


def _row(r: Run, base: Run, total: dict[str, float], months: list[float]) -> dict[str, Any]:
    """One choice: what was measured plus what the simulation says is different. save: EUR less for grid
    power, exp_eur: all of what is fed in at today's rates. bat: what reached the house from the batteries,
    bat_out: what they gave, as the balance counts it."""
    kwh = lambda v: round(max(0.0, v) / 1000, 1)  # noqa: E731
    return {
        "imp": kwh(total["imp"] + r.imp - base.imp), "exp": kwh(total["exp"] + r.exp - base.exp), "bat": kwh(total["bat"] + r.out - base.out),
        "bat_out": kwh(total["bat_out"] + r.out - base.out),
        "own": kwh(min(total["house"], total["own"] + base.imp - r.imp)),
        "save": round((base.imp_eur - r.imp_eur) / 1000, 2), "exp_eur": round(max(0.0, total["exp_eur"] + r.exp_eur - base.exp_eur) / 1000, 2),
        "m": [kwh(m + a - b) for m, a, b in zip(months, r.months, base.months, strict=True)],
    }


def evaluate(conf: dict[str, Any], means: dict[str, Series], start: datetime, end: datetime, tz: tzinfo, tank: Tank | None,
             price_at: Callable[[datetime], float | None], feed_at: Callable[[datetime], float]) -> dict[str, Any]:
    """Every choice of modules and battery for the hours from ``start`` to ``end`` (local midnights)."""
    begin = _first(conf, means, start)
    # A few hours without a value at the start are a gap, not a new plant.
    since = _next_day(begin, tz) if begin - start > timedelta(days=2) else None
    roofs, peak = template(conf)
    stores = [h for h in homes(conf) if h.get(CONF_BATTERY_POWER)]
    held = held_back(conf, means)
    known = getattr(price_at, "known", lambda t: True)
    hours: list[Hour] = []
    counted = [0] * 12
    whole = [0] * 12
    most_in = most_out = 0.0
    turned_down = sunny = guessed = 0
    T = dict.fromkeys(("imp", "exp", "sun", "bat", "bat_out", "house", "own", "grid_bat", "imp_eur", "exp_eur"), 0.0)
    months = [0.0] * 12
    for t in _hours(since or start, end):
        month = t.astimezone(tz).month - 1
        whole[month] += 1
        s = compute(_inputs_at(conf, means, t, counters=True))
        if s.house is None or s.grid_import is None or s.grid_export is None:
            continue
        counted[month] += 1
        flows = [s.flow_of("battery" if h is conf else h["id"]) for h in stores] if tank is not None else []
        into, out = sum(f.charge for f in flows), sum(f.discharge for f in flows)
        bought = min(into, s.grid_to_battery)
        sold = min(out, s.battery_to_grid)
        need = max(0.0, s.grid_import - bought + out - sold)
        car = min(need, s.ev)
        price = price_at(t)
        guessed += price is None or not known(t)
        if s.pv_total > SUN_W:
            sunny += 1
            turned_down += t in held
        sun = sum(max(0.0, _pv_at(conf, means, e, t) or 0.0) for e in roofs) / peak if peak else 0.0
        hours.append(Hour(month, max(0.0, s.grid_export - sold + into - bought), need - car, car, sun, price or 0.0, feed_at(t)))
        most_in, most_out = max(most_in, into), max(most_out, out)
        months[month] += s.grid_import
        for k, v in (("imp", s.grid_import), ("exp", s.grid_export), ("sun", s.pv_total), ("bat", s.battery_to_house), ("bat_out", s.battery_out),
                     ("house", s.house), ("own", s.pv_to_house + s.battery_to_house), ("grid_bat", bought),
                     ("imp_eur", s.grid_import * (price or 0.0)), ("exp_eur", s.grid_export * feed_at(t))):
            T[k] += v
    if len(hours) < MIN_DAYS * 24:
        return {"state": "few", "since": since.date().isoformat() if since else None}

    throttled = turned_down > HELD_SHARE * sunny
    if throttled and T["exp"] < NO_EXPORT * T["sun"]:
        # The yield follows the house: what more modules or a battery would have got was never measured.
        return {"state": "held"}
    has = bool(stores) and tank is not None
    base_tank = tank if has else Tank(help_from=None)
    # What a new battery gets on top keeps the power of today; one that stands alone has its own.
    charge = max(base_tank.power_w or 0.0, most_in) or NEW_POWER_W
    discharge = base_tank.power_w or most_out or NEW_POWER_W

    def one(rows: list[Hour], extra: float) -> Run:
        limits = (charge, discharge) if has else (min(NEW_POWER_W, extra * 1000 * NEW_C),) * 2
        return run(rows, base_tank.kwh + extra, base_tank.eta, *limits, base_tank.help_from)

    base = one(hours, 0.0)
    sizes_b = BATTERY_KWH if tank is not None else BATTERY_KWH[:1]
    runs = []
    for kwp in MODULES_KWP if peak else MODULES_KWP[:1]:
        rows = with_modules(hours, kwp)
        runs.append([_row(one(rows, kwh), base, T, months) for kwh in sizes_b])
    bought_wh = T["imp"] - T["grid_bat"]
    off = (base.imp - bought_wh) / bought_wh if bought_wh > 0 and abs(base.imp - bought_wh) > OFF_KWH * 1000 else 0.0
    return {
        "state": "ok", "since": since.date().isoformat() if since else None,
        "full": since is None and all(w and n >= GAP_SHARE * w for n, w in zip(counted, whole, strict=True)),
        "months": [i for i in range(12) if counted[i]],
        "measured": {**{k: round(T[k] / 1000, 1) for k in ("imp", "exp", "sun", "bat", "bat_out", "house", "own")}, "m": [round(v / 1000, 1) for v in months]},
        "yield": round(sum(h.sun for h in hours) / 1000, 1), "kwp": round(peak, 2) or None,
        "roofs": roofs, "missing_peak": [e for e in conf.get(CONF_PV_POWER) or direct_pv(conf) if e not in roofs],
        "battery": round(tank.kwh, 1) if has else None, "has_battery": bool(stores), "need_capacity": bool(stores) and tank is None,
        "modules": list(MODULES_KWP if peak else MODULES_KWP[:1]), "sizes": list(sizes_b), "runs": runs,
        "price": round(T["imp_eur"] / T["imp"], 4) if T["imp"] else None,
        "feed": round(T["exp_eur"] / T["exp"], 4) if T["exp"] else round(hours[-1].feed, 4), "feed_now": round(hours[-1].feed, 4),
        "price_known": guessed <= len(hours) * 0.1 and not getattr(price_at, "flat", False),
        "net_only": not (conf.get(CONF_GRID_IMPORT_ENERGY) and conf.get(CONF_GRID_EXPORT_ENERGY)),
        "off": round(off, 3) if abs(off) > OFF_SHARE else None,
        "held": throttled,
        "car": any(h.car > 0 for h in hours), "car_help": base_tank.help_from is not None,
    }
