"""The car check: what is lost while charging, what the car uses, and whether its battery holds less. Pure Python, unit-tested.

Only what the car reported itself counts: a charge level worked out in between already has a loss
in it. A charge is measured by ``pct`` (the rise the car reported) and ``pct_kwh`` (what the wallbox
gave for it); one from before those were kept has its ``loss`` in % at the capacity of today.

The wallbox's kWh for 10 % tell the loss and the battery's size at once. Between slow and fast
charges the size is the same, so the difference is the loss; between this year and the last one the
loss is taken as the same, so the difference is the battery. A trend, no measurement.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta, tzinfo
from statistics import median
from typing import Any

BOUNDS = (3.0, 6.0, 9.0)  # kW: under 3, 3 to 6, 6 to 9, over 9
YEAR = 365
NEED = 3  # measured charges before a power has a loss
SLOW_EUR = 20.0  # a year: worth saying
SLOW_POINTS = 4.0  # % more lost than with the fastest charges

DRIVE_DAYS, DRIVE_SPARE = 42, 14  # the last six weeks against the same ones a year ago and two weeks around them
DRIVE_N, DRIVE_KM = 4, 150.0
DRIVE_PCT, DRIVE_HALF = 10, 8  # % more, and in each half of the six weeks

BATT_DAYS, BATT_SPARE = 90, 30
BATT_N = 5
BATT_PCT, BATT_HALF = 10, 8

WORSE = 5  # points worse than when it was called all right: said again
KEEP_DAYS = 800


def keep(drives: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    """The drives worth keeping: two years and a bit."""
    first = (today - timedelta(days=KEEP_DAYS)).isoformat()
    return [d for d in drives if str(d.get("at", ""))[:10] >= first]


def per10(s: dict[str, Any], cap: float | None) -> float | None:
    """kWh from the wallbox for 10 % of charge level; None for a charge that was not measured."""
    if s.get("pct") and s.get("pct_kwh"):
        return s["pct_kwh"] / s["pct"] * 10
    if s.get("loss") is not None and cap and s["loss"] < 100:
        return cap / 10 / (1 - s["loss"] / 100)
    return None


def power_class(s: dict[str, Any]) -> int | None:
    """Which of the four powers a charge had on average, while it charged."""
    if not s.get("minutes") or not s.get("kwh"):
        return None
    kw = s["kwh"] / s["minutes"] * 60
    return sum(kw >= b for b in BOUNDS)


def _day(iso: str, tz: tzinfo) -> date:
    return datetime.fromisoformat(iso).astimezone(tz).date()


def _losses(rows: list[tuple[date, dict[str, Any], int]], cap: float, price: float | None, feed: float, today: date) -> dict[str, Any]:
    """What is lost at each power in the last twelve months, and what the slower charges cost."""
    out, begin = [], today - timedelta(days=YEAR)
    rows = [r for r in rows if r[0] > begin]
    for i in range(len(BOUNDS) + 1):
        mine = [s for _, s, c in rows if c == i]
        got = [x for s in mine if (x := per10(s, cap)) is not None]
        kwh, grid = sum(s["kwh"] for s in mine), sum(s.get("grid_kwh", 0.0) for s in mine)
        priced = grid - sum(s.get("noprice_kwh", 0.0) for s in mine)
        paid = sum(s.get("cost_eur", 0.0) for s in mine) / priced if priced >= 0.5 else price
        # More than 100 % in the battery is a capacity entered too high, not a gain.
        loss = max(0.0, (1 - cap / 10 / median(got)) * 100) if len(got) >= NEED else None
        out.append({"loss": loss, "n": len(got), "kwh": kwh, "grid": grid, "price": paid})
    known = [x for x in out if x["loss"] is not None]
    best = known[-1]["loss"] if known else None  # the fastest charges are what the slower ones are compared with
    extra = grid = eur = 0.0
    slow_kwh = slow_sun = 0.0
    for x in known[:-1]:
        if x["loss"] <= best or not x["kwh"]:
            continue
        lost, share = x["kwh"] * (1 - (1 - x["loss"] / 100) / (1 - best / 100)), x["grid"] / x["kwh"]
        extra += lost
        grid += lost * share
        eur = None if eur is None or (x["price"] is None and share > 0.01) else eur + lost * (share * (x["price"] or 0.0) + (1 - share) * feed)
        if x["loss"] - best >= SLOW_POINTS:
            slow_kwh += x["kwh"]
            slow_sun += x["kwh"] - x["grid"]
    total = sum(x["kwh"] for x in known)
    first = min((d for d, _, _ in rows), default=None)
    return {
        "classes": [{"loss": None if x["loss"] is None else round(x["loss"]), "n": x["n"], "kwh": round(x["kwh"], 1),
                     "high": x["loss"] is not None and x["loss"] - best >= SLOW_POINTS} for x in out],
        "all": round(sum(x["loss"] * x["kwh"] for x in known) / total) if total else None,
        "extra_kwh": round(extra, 1), "extra_grid": round(grid, 1), "eur": None if eur is None else round(eur, 2),
        "slow": bool(slow_kwh) and eur is not None and eur >= SLOW_EUR,
        "sunny": bool(slow_kwh) and slow_sun >= 0.7 * slow_kwh,
        "n": len(rows), "measured": sum(x["n"] for x in out),
        # Shorter than about a year: the kWh and the cost are since then.
        "since": first.isoformat() if first and (today - first).days < YEAR - 35 else None,
    }


def _months(today: date) -> list[tuple[int, int]]:
    """The last twelve months, the one of ``today`` last."""
    n = today.year * 12 + today.month - 1
    return [((n - k) // 12, (n - k) % 12 + 1) for k in range(11, -1, -1)]


def _worse(pct: int | None, sign: int) -> int:
    return 0 if pct is None else pct * sign


def _verdict(now: float | None, ref: float | None, halves: tuple[float | None, float | None], sign: int, limit: int, half: int,
             fine: float | None, before: bool) -> tuple[str, int | None]:
    """How it compares: (state, %). ``sign``: 1 when more is worse, -1 when less is. ``before``: there are values from back then."""
    if now is None or ref is None:
        return ("few" if before else "new"), None
    pct = round((now / ref - 1) * 100)
    if _worse(pct, sign) < limit:
        return "ok", pct
    # One long trip or a cold week is no verdict: both halves have to say so.
    if any(h is None or _worse(round((h / ref - 1) * 100), sign) < half for h in halves):
        return "watch", pct
    return ("fine" if fine is not None and _worse(pct, sign) < fine + WORSE else "high"), pct


def _since(months: list[dict[str, Any]], sign: int, half: int) -> str | None:
    """The first of the months up to now in which it was worse without a break; takes their ``ratio`` out."""
    out, ratios = None, [(m["m"], m.pop("ratio")) for m in months]
    for name, r in reversed(ratios):
        if r is None and out is None:
            continue  # nothing yet in the month that has just begun
        if r is None or (r - 1) * 100 * sign < half:
            break
        out = name
    return out


def _drive(drives: Iterable[dict[str, Any]], cap: float, today: date, tz: tzinfo, fine: float | None) -> dict[str, Any]:
    """kWh per 100 km month by month as driven; compared at the same temperature."""
    rows = []
    for d in drives:
        if d.get("km") and d.get("drop") and d.get("per100") and d.get("base"):
            kwh = d["drop"] / 100 * cap  # at the capacity of today, so another one entered since makes no difference
            rows.append((_day(d["at"], tz), d["km"], kwh, kwh * d["base"] / d["per100"]))

    def rate(a: date, b: date, col: int = 3, n: int = 1, km: float = 0.0) -> float | None:
        got = [r for r in rows if a < r[0] <= b]
        dist = sum(r[1] for r in got)
        return sum(r[col] for r in got) / dist * 100 if len(got) >= n and dist >= max(km, 0.1) else None

    back, half = timedelta(days=YEAR), timedelta(days=DRIVE_DAYS // 2)
    begin, mid, spare = today - 2 * half, today - half, timedelta(days=DRIVE_SPARE)
    now = rate(begin, today, n=DRIVE_N, km=DRIVE_KM)
    ref = rate(begin - back - spare, today - back + spare, n=DRIVE_N, km=DRIVE_KM)
    before = any(r[0] <= today - back + spare for r in rows)
    state, pct = _verdict(now, ref, (rate(begin, mid, n=2), rate(mid, today, n=2)), 1, DRIVE_PCT, DRIVE_HALF, fine, before)

    def month(y: int, m: int, col: int) -> float | None:
        got = [r for r in rows if (r[0].year, r[0].month) == (y, m) and r[0] <= today]
        dist = sum(r[1] for r in got)
        return sum(r[col] for r in got) / dist * 100 if dist else None

    months = []
    for y, m in _months(today):
        a, b = month(y, m, 3), month(y - 1, m, 3)
        months.append({"m": f"{y}-{m:02d}", "v": _r1(month(y, m, 2)), "prev": _r1(month(y - 1, m, 2)), "ratio": a / b if a and b else None})

    def season(which: tuple[int, ...]) -> float | None:
        got = [r for r in rows if r[0].month in which and r[0] > today - back]
        dist = sum(r[1] for r in got)
        return _r1(sum(r[2] for r in got) / dist * 100) if len(got) >= NEED else None

    last = rate(today - timedelta(days=30), today, col=2)
    since = _since(months, 1, DRIVE_HALF)
    return {"state": state, "now": _r1(last), "pct": pct, "since": since if state in ("high", "fine", "watch") else None,
            "n": sum(r[0] > today - timedelta(days=30) for r in rows), "total": len(rows),
            "first": min((r[0] for r in rows), default=today).isoformat() if rows else None,
            "summer": season((6, 7, 8)), "winter": season((12, 1, 2)), "months": months}


def _r1(v: float | None, n: int = 1) -> float | None:
    return None if v is None else round(v, n)


def _battery(rows: list[tuple[date, dict[str, Any], int]], cap: float | None, health: float | None, told: bool, today: date, fine: float | None) -> dict[str, Any]:
    """The wallbox's kWh for 10 %, at one power only: the loss differs between them."""
    got = [(d, x, c) for d, s, c in rows if (x := per10(s, cap)) is not None]
    back, half, spare = timedelta(days=YEAR), timedelta(days=BATT_DAYS // 2), timedelta(days=BATT_SPARE)
    begin, mid = today - 2 * half, today - half

    def mid_of(cls: int, a: date, b: date, n: int) -> float | None:
        v = [x for d, x, c in got if c == cls and a < d <= b]
        return median(v) if len(v) >= n else None

    def pair(cls: int) -> tuple[float | None, float | None]:
        return mid_of(cls, begin, today, BATT_N), mid_of(cls, begin - back - spare, today - back + spare, BATT_N)

    order = range(len(BOUNDS), -1, -1)
    count = {c: sum(1 for d, _, k in got if k == c and d > today - back) for c in order}
    cls = next((c for c in order if None not in pair(c)), max(order, key=lambda c: count[c]))
    now, ref = pair(cls)
    before = any(d <= today - back + spare for d, _, c in got if c == cls)
    state, pct = _verdict(now, ref, (mid_of(cls, begin, mid, 2), mid_of(cls, mid, today, 2)), -1, BATT_PCT, BATT_HALF, fine, before)
    if told and state in ("high", "fine", "watch"):
        state = "ok"  # the car knows better than this trend

    def month(y: int, m: int) -> float | None:
        v = [x for d, x, c in got if c == cls and (d.year, d.month) == (y, m) and d <= today]
        return median(v) if v else None

    months = []
    for y, m in _months(today):
        a, b = month(y, m), month(y - 1, m)
        months.append({"m": f"{y}-{m:02d}", "v": _r1(a, 2), "prev": _r1(b, 2), "ratio": a / b if a and b else None})
    since = _since(months, -1, BATT_HALF)
    return {"state": state, "now": _r1(now, 2), "ref": _r1(ref, 2), "pct": pct, "cls": cls, "health": _r1(health),
            "since": since if state in ("high", "fine", "watch") else None, "n": len(got),
            "first": min(d for d, _, _ in got).isoformat() if got else None, "months": months}


def evaluate(sessions: list[dict[str, Any]], drives: list[dict[str, Any]], *, cap: float | None, health: float | None, told: bool,
             price: float | None, feed: float, fine: dict[str, float], today: date, tz: tzinfo) -> dict[str, Any]:
    """The whole check of one car, up to and with ``today``. ``told``: the car has a sensor for its battery's health,
    also while it says nothing (``health`` None), as after a start."""
    rows = [(_day(s["start"], tz), s, c) for s in sessions if not s.get("other") and (c := power_class(s)) is not None]
    return {
        "loss": _losses(rows, cap, price, feed, today) if cap else None,
        "drive": _drive(drives, cap, today, tz, fine.get("drive")) if cap else None,
        "batt": _battery(rows, cap, health, told, today, fine.get("batt")),
    }


def bad(result: dict[str, Any] | None) -> list[tuple[str, int]]:
    """What is worth a notice: (part, % worse)."""
    out: list[tuple[str, int]] = []
    for part, sign in (("drive", 1), ("batt", -1)):
        x = (result or {}).get(part)
        if x and x["state"] == "high":
            out.append((part, x["pct"] * sign))
    return out
