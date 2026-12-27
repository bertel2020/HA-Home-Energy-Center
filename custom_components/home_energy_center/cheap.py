"""The message "electricity is cheap now": when it is worth one, by the energy light's hours.

At most one a day and only at decent hours. A good time in the night is told the evening before.
No Home Assistant in here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from statistics import median

from .trafficlight import DEVICE_W, GREEN, HOUR, Hour, Light

GAP = 0.10  # EUR/kWh between the good time and the dearest hour: less is not worth a message
MIN_LONG = timedelta(hours=2)  # a washing machine should fit in
LATE = timedelta(minutes=15)  # two hours count when seen this late: looked at twice a minute, a colour held for ten
USUAL_DAYS = 14  # what is usual: the best time of each of these days
USUAL_MIN = 5  # fewer days with a price say nothing about it
BELOW = 0.10  # this much below the usual is special
BELOW_MIN = 0.01  # and at least so many EUR/kWh: where the sun is free every day, zero is no news
SUNNY = 0.85  # from this share on it is the own sun

BEST, ALL = "best", "all"


@dataclass(frozen=True, slots=True)
class Good:
    """A good time to tell of."""

    night: bool  # still to come, in the night
    start: datetime
    end: datetime
    cost: float  # EUR/kWh, the mean of its hours
    sun: float  # the share the own sun covers
    now: float  # what a kWh costs at the moment
    dear: Hour  # the dearest hour ahead


def good_time(light: Light | None, now: datetime, first: int, last: int, tz: tzinfo) -> Good | None:
    """The good time to tell of now, if there is one. Messages go out from ``first`` to ``last`` o'clock."""
    local = now.astimezone(tz)
    if light is None or light.flat or not first <= local.hour < last:
        return None
    span = None
    if light.color == GREEN and light.until and light.until - now >= MIN_LONG - LATE:
        span = (now, light.until)
    elif local.hour == last - 1 and light.next and light.next[1] - light.next[0] >= MIN_LONG:
        # The last hour for a message: does the next good time begin before there may be another one?
        start = light.next[0].astimezone(tz)
        if (start.hour >= last and start.date() == local.date()) or (start.hour < first and start.date() > local.date()):
            span = light.next
    if span is None:
        return None
    hours = [h for h in light.hours if h.t + HOUR > span[0] and h.t < span[1]]
    good = Good(span[0] > now, *span, sum(h.cost for h in hours) / len(hours), sum(h.sun for h in hours) / len(hours),
                light.hours[0].cost, light.worst)
    return good if good.dear.cost - good.cost >= GAP - 1e-9 else None


def hour_cost(price: float, spare_w: float, feed_in: float) -> float:
    """What a kWh costs a device of 1 kW, like the energy light counts it."""
    sun = min(1.0, max(0.0, spare_w) / DEVICE_W)
    return sun * feed_in + (1 - sun) * price


def day_low(costs: list[float]) -> float | None:
    """The cheapest two hours in a row of a day."""
    return min(((a + b) / 2 for a, b in zip(costs, costs[1:], strict=False)), default=None)


def usual(lows: Iterable[float | None]) -> float | None:
    """What the best time of a day usually costs. None with too few days."""
    known = [x for x in lows if x is not None]
    return median(known) if len(known) >= USUAL_MIN else None


def special(cost: float, usually: float | None) -> bool:
    """Whether it is clearly cheaper than usual. Not known: no."""
    return usually is not None and usually - cost >= max(BELOW * abs(usually), BELOW_MIN)
