"""The energy light: is now a good moment to switch something on?

Every hour of the coming day gets a cost for a device of 1 kW: what the solar surplus covers counts
as the feed-in payment that is lost, the rest as the price of that hour. The cheapest quarter of the
span is green, the dearest red. No Home Assistant in here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

DEVICE_W = 1000.0
AHEAD = timedelta(hours=24)
HOUR = timedelta(hours=1)
FLAT = 0.04  # EUR/kWh: with less between the cheapest and the dearest hour, waiting is not worth it
MIN_HOURS = 6  # fewer say nothing about the day
HOLD = timedelta(minutes=10)  # a colour stays at least this long: no flicker with every cloud

GREEN, YELLOW, RED = "green", "yellow", "red"
COLORS = (GREEN, YELLOW, RED)
EPS = 1e-9


@dataclass(frozen=True, slots=True)
class Hour:
    """One hour ahead: its start, what a kWh costs then, and its colour."""

    t: datetime
    cost: float
    color: str = YELLOW
    sun: float = 0.0  # the share of it the surplus covers


@dataclass(frozen=True, slots=True)
class Light:
    """The light now and what comes."""

    color: str
    flat: bool  # all hours cost about the same
    until: datetime | None  # the end of this colour; None: as far as is known
    next: tuple[datetime, datetime] | None  # the next good time after this one
    best: Hour
    worst: Hour
    hours: tuple[Hour, ...]


def hours_ahead(
    rows: list[dict[str, Any]], feed_in: Callable[[datetime], float], now: datetime,
    spare_w: float | None = None, price_now: float | None = None,
) -> list[Hour]:
    """The cost of each hour from the running one on, from the timeline's rows ("t", "price", "spare").

    ``spare_w`` and ``price_now``: measured and of this moment, instead of the running hour's row.
    Hours without a price are left out, also those with only today's price in its place ("price_known" False).
    """
    out: list[Hour] = []
    for row in rows:
        t = datetime.fromisoformat(row["t"])
        if not now - HOUR < t <= now + AHEAD - HOUR:
            continue
        price = None if row.get("price_known") is False else row.get("price")
        spare = row.get("spare", row.get("surplus"))
        if t <= now:
            price = price if price_now is None else price_now
            spare = spare if spare_w is None else spare_w
        if price is None:
            continue
        sun = min(1.0, max(0.0, spare or 0.0) / DEVICE_W)
        out.append(Hour(t, sun * feed_in(t) + (1 - sun) * price, sun=sun))
    return out


def judge(hours: list[Hour], now: datetime, held: Callable[[str], str] = lambda color: color) -> Light | None:
    """The colours of the hours, and the light of now. None without the running hour or with too few.

    ``held``: turns the colour of now into the one to show (see ``Hold``).
    """
    if len(hours) < MIN_HOURS or hours[0].t > now:
        return None
    best, worst = min(hours, key=lambda h: h.cost), max(hours, key=lambda h: h.cost)
    span = worst.cost - best.cost
    flat = span < FLAT - EPS

    def color(cost: float) -> str:
        if flat:
            return YELLOW
        return GREEN if cost <= best.cost + span / 4 + EPS else RED if cost >= worst.cost - span / 4 - EPS else YELLOW

    out = [replace(h, color=color(h.cost)) for h in hours]
    out[0] = replace(out[0], color=held(out[0].color))

    def run(i: int) -> int:
        """The index after the hours in a row with the colour of hour i."""
        j = i + 1
        while j < len(out) and out[j].color == out[i].color and out[j].t == out[j - 1].t + HOUR:
            j += 1
        return j

    end = run(0)
    first = next((i for i in range(end, len(out)) if out[i].color == GREEN), None)
    return Light(
        color=out[0].color, flat=flat,
        until=out[end - 1].t + HOUR if end < len(out) else None,
        next=None if first is None else (out[first].t, out[run(first) - 1].t + HOUR),
        best=best, worst=worst, hours=tuple(out),
    )


class Hold:
    """Keeps a colour for a while."""

    def __init__(self) -> None:
        self._color: str | None = None
        self._since: datetime | None = None

    def show(self, color: str | None, now: datetime) -> str | None:
        """The colour to show for a new reading. Unknown counts at once, and so does the first colour after it."""
        if color != self._color and (color is None or self._since is None or self._color is None or now - self._since >= HOLD):
            self._color, self._since = color, now
        return self._color


def as_dict(light: Light) -> dict[str, Any]:
    """For the panel."""
    def hour(h: Hour) -> dict[str, Any]:
        return {"t": h.t.isoformat(), "cost": round(h.cost, 4), "color": h.color}

    return {
        "color": light.color, "flat": light.flat, "until": light.until.isoformat() if light.until else None,
        "next": [x.isoformat() for x in light.next] if light.next else None,
        "best": hour(light.best), "worst": hour(light.worst), "hours": [hour(h) for h in light.hours],
    }
