"""What the house draws day and night, how much of that is known, and what a search brought. Pure Python, unit-tested.

The base load is the lowest hour of a night, without the car and without what the weather drives; the
median of two weeks of nights stands for it. What is known of it are the devices with a meter of their
own and what the user found by switching things off. Two weeks after a search the nights since then are
set against those before it, so it shows whether anything really changed.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median
from typing import Any

NIGHT_END = 5  # local hour: the night lies before it
NIGHT_HOURS = 3  # hours of a night that must be there
WINDOW = 14  # nights that make the base load, before and after a search
NEED = 7  # of them with data
MIN_W = 3  # the smallest device a search finds
LESS_W, LESS_SHARE = 5.0, 0.3  # a drop counts from this on: watts, and this share of what may stay off


@dataclass(slots=True)
class BaseDay:
    """One day of the house: its quietest hour of the night, and what a steady kWh cost."""

    low: float | None = None  # W
    night: int = 0
    paid: float = 0.0  # sum over the hours of grid share times price
    hours: int = 0  # of them

    def add(self, hour: int, w: float | None, share: float, price: float | None) -> None:
        if w is not None and hour < NIGHT_END:
            self.night += 1
            self.low = w if self.low is None else min(self.low, w)
        if price is not None:
            self.paid += share * price
            self.hours += 1


Nights = dict[date, float]


def nights(days: dict[date, BaseDay], away: Collection[date] = ()) -> Nights:
    """The quietest hour of every night that counts. In an empty house things are off that otherwise run."""
    return {d: x.low for d, x in days.items() if x.low is not None and x.night >= NIGHT_HOURS and d not in away}


def base_of(low: Nights, end: date) -> float | None:
    """The base load from the nights of the two weeks up to and including ``end``; None with too few of them."""
    vals = [low[d] for k in range(WINDOW) if (d := end - timedelta(days=k)) in low]
    return median(vals) if len(vals) >= NEED else None


def eur_per_watt(days: dict[date, BaseDay]) -> float | None:
    """What a watt that is always on costs in a year, at the prices and with the sun of the days read."""
    hours = sum(x.hours for x in days.values())
    return sum(x.paid for x in days.values()) / hours * 8.76 if hours else None


def _date(text: Any) -> date | None:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def compare(low: Nights, store: dict[str, Any], today: date) -> dict[str, Any] | None:
    """The nights since the last search against those before it; None while it is too early or nothing may stay off."""
    done, off = _date(store.get("day")), sum(x["w"] for x in store.get("found") or [] if x["off"] and not x.get("gone"))
    if done is None or off <= 0 or today < done + timedelta(days=WINDOW):
        return None
    before = store.get("before")
    if before is None:
        before = base_of(low, done)
    after = base_of({d: w for d, w in low.items() if d > done}, today - timedelta(days=1))
    if before is None or after is None:
        return None
    less = before - after
    return {"before": round(before), "after": round(after), "w": round(less), "from": done.isoformat(),
            "kind": "less" if less >= max(LESS_W, off * LESS_SHARE) else "same"}


def _key(name: str) -> str:
    return " ".join(str(name).casefold().split())


def view(days: dict[date, BaseDay], store: dict[str, Any], meters: list[dict[str, Any]], today: date,
         away: Collection[date] = ()) -> dict[str, Any]:
    """Everything the page shows. ``meters``: the devices of the device check, with "standby_w"."""
    low, ct = nights(days, away), eur_per_watt(days)
    last = today - timedelta(days=1)  # the day itself is not over, its hours are not read
    base, result = base_of(low, last), compare(low, store, today)
    eur = lambda w: round(w * ct, 2) if ct is not None else None  # noqa: E731
    own = [{"id": x["id"], "name": x["name"], "sym": x.get("sym"), "icon": x.get("icon"), "w": x["standby_w"], "eur": eur(x["standby_w"])}
           for x in meters if x.get("standby_w") and not x.get("weather")]
    names = {_key(x["name"]) for x in own}
    # What stayed off is no part of the base load any more once the nights show it; what has its own meter counts there.
    gone = result is not None and result["kind"] == "less"
    found = [{**x, "eur": eur(x["w"]), "gone": bool(x.get("gone") or (gone and x["off"])), "meter": _key(x["name"]) in names}
             for x in store.get("found") or []]
    known = sum(x["w"] for x in own) + sum(x["w"] for x in found if not x["gone"] and not x["meter"])
    off = sum(x["w"] for x in found if x["off"] and not x["gone"] and not x["meter"])
    first = last - timedelta(days=2 * WINDOW - 1)
    return {
        "base_w": None if base is None else round(base), "base_eur": None if base is None else eur(base), "eur_w": None if ct is None else round(ct, 4),
        "known_w": round(known), "open_w": None if base is None else max(0, round(base - known)),
        "off_w": round(off), "off_eur": eur(off), "meters": own, "found": found,
        "result": result and {**result, "eur": eur(result["w"])},
        "nights": [{"d": (d := first + timedelta(days=k)).isoformat(), "w": None if d not in low else round(low[d])} for k in range(2 * WINDOW)],
        "have": sum(1 for k in range(WINDOW) if last - timedelta(days=k) in low), "need": NEED,
        "due": (done + timedelta(days=WINDOW)).isoformat() if off and result is None and (done := _date(store.get("day"))) else None,
    }


def new_round(store: dict[str, Any], low: Nights, today: date) -> None:
    """Something that may stay off is about to be added: after a finished comparison this starts the next one."""
    result = compare(low, store, today)
    if result is not None:
        for x in store["found"]:
            # Without a change in the nights, what was meant to stay off still runs.
            x["gone"] = bool(x.get("gone") or (x["off"] and result["kind"] == "less"))
    if result is not None or not any(x["off"] and not x.get("gone") for x in store["found"]):
        store["before"], store["told"] = base_of(low, today), False


def pace(times: list[float], now: float, since: float) -> dict[str, Any]:
    """How often the meter reports, from the monotonic times of its last changes.

    ``since``: when listening began; before two minutes are over there is no verdict on a slow one."""
    recent = [x for x in times if now - x <= 600]
    gaps = sorted(b - a for a, b in zip(recent, recent[1:], strict=False))
    if len(gaps) >= 4:
        s = median(gaps)
        return {"s": round(max(1.0, s), 1), "ok": s <= 30}
    return {"s": None, "ok": False if now - since >= 180 else None}
