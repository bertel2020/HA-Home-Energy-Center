"""The year in review: every day of a year, its best and its dearest ones, and the year before beside it.

Only whole days count, up to yesterday in the running year. The days come from the balance's own hours.
What Zeitarchiv has before them comes in whole months: those count in the sums and for the best month,
but have no days to show. Nothing is projected.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .balance import _async_span, _async_whole, before_totals, year_earlier
from .devicecheck import Days
from .history import _midnight
from .longterm import View, merge, month_start

FULL_DAY_H = 22  # hours of data that make a day count among the best; 23 are all there is on one day in March
FREE = 0.95  # from this share of own power on a day counts as (almost) without the grid
MONTH_COVER = 0.9  # share of a month's hours that make it count among the best
DEVICE_PRICED = 0.95  # share of a device's energy whose price has to be known to name its costs
TOTALS = ("house_kwh", "pv_kwh", "grid_import_kwh", "grid_export_kwh", "battery_out_kwh", "ev_kwh", "import_cost_eur", "savings_eur", "self_sufficiency")


def _own(house: float, grid: float) -> float:
    """The share of own power."""
    return max(0.0, min(1.0, 1 - grid / house)) if house > 0 else 0.0


def day_rows(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The balance's days as the review shows them; one without a use says nothing."""
    return [{"d": b["k"], "own": round(_own(b["house"], b["grid"]), 3), "pv": round(b["pv"], 1), "house": round(b["house"], 1),
             "imp": round(b["imp"], 1), "eur": round(b["cost"], 2), "full": b["hours"] >= FULL_DAY_H}
            for b in sorted(series, key=lambda b: b["k"]) if b["house"] > 0]


def streak(days: list[str]) -> tuple[int, str | None]:
    """The longest row of days one after the other, and its first one; the earlier one when two are as long."""
    best, first, n, start, last = 0, None, 0, None, None
    for iso in days:
        day = date.fromisoformat(iso)
        n, start = (n + 1, start) if last is not None and day - last == timedelta(days=1) else (1, iso)
        last = day
        if n > best:
            best, first = n, start
    return best, first


def month_rows(series: list[dict[str, Any]], archive: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The months that are there (almost) in full, from the own days and from Zeitarchiv."""
    sums: dict[str, dict[str, float]] = {}
    for b in series:
        m = sums.setdefault(b["k"][:7], dict.fromkeys(("house", "grid", "cost", "hours"), 0.0))
        for k in m:
            m[k] += b[k]
    out = []
    for k, m in sums.items():
        first = date(int(k[:4]), int(k[5:]), 1)
        length = ((first + timedelta(days=32)).replace(day=1) - first).days * 24
        if m["hours"] >= MONTH_COVER * length and m["house"] > 0:
            out.append({"m": k, "own": _own(m["house"], m["grid"]), "eur": m["cost"], "house": m["house"]})
    out += [{"m": a["k"], "own": _own(a["house_kwh"], a["bar"]["grid"]), "eur": a["import_cost_eur"], "house": a["house_kwh"]}
            for a in archive if a["hours"] >= MONTH_COVER * 28 * 24]
    return sorted(out, key=lambda x: x["m"])


def highlights(days: list[dict[str, Any]], months: list[dict[str, Any]], pv: bool, priced: bool) -> dict[str, Any]:
    """The days and months worth naming. Without ``pv`` it is about the costs only, without a price about none."""
    full = [d for d in days if d["full"]]
    out: dict[str, Any] = {}
    if full and priced and max(d["eur"] for d in full) > 0:
        out["dear"] = max(full, key=lambda d: d["eur"])["d"]
    if pv:
        if full and max(d["pv"] for d in full) > 0:
            out["sun"] = max(full, key=lambda d: d["pv"])["d"]
        free = [d["d"] for d in full if d["own"] >= FREE]
        if free:
            n, first = streak(free)
            out["free"] = {"n": len(free), "row": n, "first": first}
        best = max(months, key=lambda m: m["own"], default=None) if len(months) > 1 else None
    else:
        if full and priced:
            out["cheap"] = min(full, key=lambda d: d["eur"])["d"]
        known = [m for m in months if m["eur"] is not None]
        best = min(known, key=lambda m: m["eur"]) if priced and len(known) > 1 else None
    if best:
        out["month"] = {"m": best["m"], "own": round(best["own"], 3), "eur": None if best["eur"] is None else round(best["eur"], 2), "house": round(best["house"], 1)}
    return out


def top_device(days: Days, start: date, end: date, read_from: date) -> dict[str, Any] | None:
    """The device that used the most from ``start`` up to ``end``; None when its days were not read that far back."""
    if start < read_from:
        return None
    best = None
    for eid, use in days.items():
        mine = [u for d, u in use.items() if start <= d < end]
        kwh = sum(u.kwh for u in mine)
        if kwh >= 1 and (best is None or kwh > best["kwh"]):
            known = sum(u.priced for u in mine) >= DEVICE_PRICED * kwh
            best = {"id": eid, "kwh": round(kwh, 1), "eur": round(sum(u.eur for u in mine), 2) if known else None}
    return best


def default_year(last: date, first: date | None) -> int:
    """The year shown at first: in January still the one that is over, when there is something of it."""
    return last.year - 1 if last.month == 1 and first is not None and first.year < last.year else last.year


async def async_get_review(hass: HomeAssistant, coordinator: Any, longterm: View, year: int, today: date) -> dict[str, Any]:
    """One year up to the day before ``today``, and the same span a year before it where both are recorded alike."""
    tz = dt_util.get_default_time_zone()
    start, stop = date(year, 1, 1), min(date(year + 1, 1, 1), today)
    begin, end = _midnight(start, tz), _midnight(stop, tz)
    running = stop < date(year + 1, 1, 1)
    out: dict[str, Any] = {"year": year, "until": (stop - timedelta(days=1)).isoformat(), "left": (date(year + 1, 1, 1) - stop).days if running else 0,
                           "since": None, "total": None, "before": None, "days": [], "best": {}, "archive": longterm.archive.state}
    # Zeitarchiv gives whole months: the running one only from the own statistics.
    archive = [m for m in longterm.months(begin, end) if not running or m["k"] < f"{stop:%Y-%m}"]
    held = {m["k"] for m in archive}
    cut = month_start(longterm.cut)
    own = await _async_span(hass, coordinator, max(begin, cut), end, "month", longterm.fill & held, more=True) if end > cut else None
    total = merge(own and {**own, "series": []}, archive, longterm.fill)
    if not total:
        return out
    series = (own or {}).get("series") or []
    out["total"] = {**{k: total.get(k) for k in TOTALS}, "pv_by": total.get("pv_by"), "price_est_hours": total.get("price_est_hours") or 0, "hours": total["hours"],
                    "ev_without": total.get("ev_without"),
                    # Of the own hours only: where Zeitarchiv's months are part of the year nobody knows.
                    "ev_own_kwh": own["ev_own_kwh"] if own and not archive else None}
    out["days"] = day_rows(series)
    first = min([d["d"] for d in out["days"][:1]] + [f"{m['k']}-01" for m in archive], default=None)
    if longterm.first and longterm.first.year == year and first and first[:7] == f"{longterm.first:%Y-%m}":
        first = max(first, longterm.first.isoformat())
    if first and first > f"{year}-01-07":
        out["since"] = first
    out["best"] = highlights(out["days"], month_rows(series, archive), total["pv_kwh"] >= 1, total["import_cost_eur"] is not None)
    # The year before, up to the same day. A month of Zeitarchiv cannot be cut short.
    to = year_earlier(end)
    whole = to == month_start(to.strftime("%Y-%m"))
    if whole or (to >= cut and to.strftime("%Y-%m") not in longterm.fill):
        earlier = await _async_whole(hass, coordinator, longterm, year_earlier(begin), to, "year")
        if before_totals(total, earlier, str(year - 1)):
            out["before"] = {k: earlier.get(k) for k in TOTALS}
    return out
