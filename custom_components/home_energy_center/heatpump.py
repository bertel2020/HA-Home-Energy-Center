"""Heat pump with SG-Ready: which of the states it should be in, and in which hours.

State 1 blocks it (contact 1 on), state 2 is its normal run (both off), state 3 asks it to heat
more (contact 2 on). State 4 (both on) is left out: a heat pump that knows it starts at once.
"""

from __future__ import annotations

from datetime import datetime, timedelta

BLOCK, NORMAL, BOOST = 1, 2, 3
# A heat pump may be blocked this many hours in a row at most; after that it has to heat.
MAX_BLOCK_RUN = 2
HOUR = timedelta(hours=1)


def _run(chosen: set[datetime], t: datetime) -> int:
    """How long a run of chosen hours ``t`` would join."""
    n = 1
    for step in (HOUR, -HOUR):
        x = t + step
        while x in chosen:
            n, x = n + 1, x + step
    return n


def pick_hours(prices: list[tuple[datetime, float]], n: int, dear: bool = False) -> set[datetime]:
    """The ``n`` cheapest hours of a day, or the dearest; dear ones at most MAX_BLOCK_RUN in a row.

    Nothing when the price does not change over the day: then no hour is better than another.
    """
    if n <= 0 or len(prices) < 2 or max(p for _, p in prices) - min(p for _, p in prices) < 1e-6:
        return set()
    chosen: set[datetime] = set()
    for t, _ in sorted(prices, key=lambda x: (-x[1] if dear else x[1], x[0])):
        if len(chosen) >= n:
            break
        if dear and _run(chosen, t) > MAX_BLOCK_RUN:
            continue
        chosen.add(t)
    return chosen


def sg_want(*, sun: bool, cheap: bool, dear: bool, throttled: bool, throttle_block: bool, overloaded: bool) -> tuple[int, str | None]:
    """The state to be in, and why. Blocking goes first; no raise while the grid operator throttles
    or the house connection is at its limit, since a raise only adds load."""
    if throttled and throttle_block:
        return BLOCK, "throttle"
    if dear:
        return BLOCK, "dear"
    if throttled or overloaded:
        return NORMAL, None
    if cheap:
        return BOOST, "cheap"
    if sun:
        return BOOST, "sun"
    return NORMAL, None
