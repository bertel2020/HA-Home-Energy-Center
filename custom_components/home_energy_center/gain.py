"""What the automation brought: a charge against charging right away. Pure Python, unit-tested.

While the car is plugged in, every hour keeps its price and the solar power left after the house.
"Right away" is the same energy from the moment of plugging in, as fast as the car takes it, at
those prices and with that sun. The home battery's part counts the same on both sides, so it is
never the automation's doing. A model: nobody measured the charge that did not happen.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

HOUR = timedelta(hours=1)
# Readings further apart than this only count for this long.
MAX_STEP = timedelta(minutes=15)
# Ways of charging in which the Energy Center picks the time itself.
SMART = ("cheap", "sun", "green")


class PlugLog:
    """The hours since the car was plugged in; ``data`` is what gets stored."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self.data: dict[str, Any] | None = data
        self._last: tuple[datetime, float | None, float] | None = None

    def reset(self) -> None:
        self.data = self._last = None

    def observe(self, now: datetime, price: float | None, surplus_w: float | None, car_w: float) -> None:
        """One reading while plugged in; price and surplus count until the next one."""
        now = now.astimezone(UTC)
        # After a long break (Home Assistant was off) nobody knows whether it stayed plugged in.
        if self._last is None and self.data and self.data["hours"]:
            if now - datetime.fromisoformat(self.data["hours"][-1][0]) > 3 * HOUR:
                self.data = None
        if self.data is None:
            # ``hours``: [hour, seconds priced, price x seconds, seconds seen, surplus Ws]
            self.data = {"from": now.isoformat(), "hours": [], "used": 0.0, "peak_w": 0.0}
        last, self._last = self._last, (now, price, max(0.0, surplus_w or 0.0))
        self.data["peak_w"] = max(self.data["peak_w"], car_w)
        if last is None:
            return
        t0, p0, sun0 = last
        secs = min(max(now - t0, timedelta(0)), MAX_STEP).total_seconds()
        if secs <= 0:
            return
        key = t0.replace(minute=0, second=0, microsecond=0).isoformat()
        hours = self.data["hours"]
        if not hours or hours[-1][0] != key:
            hours.append([key, 0.0, 0.0, 0.0, 0.0])
        row = hours[-1]
        if p0 is not None:
            row[1] += secs
            row[2] += p0 * secs
        row[3] += secs
        row[4] += sun0 * secs

    def right_away(self, kwh: float, max_w: float) -> tuple[float, float] | None:
        """(cost, grid kWh) of the next ``kwh`` of this plug-in had they been charged right away.

        None when an hour it would have needed was not seen or had no price.
        """
        if self.data is None or max_w <= 0:
            return None
        start = datetime.fromisoformat(self.data["from"])
        skip, left, cost, grid = self.data["used"], kwh, 0.0, 0.0
        expected = start.replace(minute=0, second=0, microsecond=0)
        for key, priced_s, price_s, seen_s, sun_ws in self.data["hours"]:
            a = datetime.fromisoformat(key)
            if a != expected:  # an hour was not seen
                return None
            expected = a + HOUR
            seconds = (a + HOUR - max(a, start)).total_seconds()
            can = max_w / 1000 * seconds / 3600
            if can <= skip:
                skip -= can
                continue
            take, skip = min(left, can - skip), 0.0
            if priced_s <= 0 or seen_s <= 0:
                return None
            # The sun of the hour, spread evenly: the car takes at most what it draws itself.
            sun = take * min(1.0, sun_ws / seen_s / max_w)
            cost += (take - sun) * price_s / priced_s
            grid += take - sun
            left -= take
            if left <= 1e-6:
                return cost, grid
        return None


def compare(log: PlugLog, done: dict[str, Any], max_w: float, goal: float | None, unplugged: bool) -> dict[str, Any]:
    """What to keep with a finished session: ``goal``/``reached`` and ``now_eur``.

    ``goal``: the charge level the plan aimed at. ``reached`` is left open while the car stays
    plugged in below it: it may well get there later. Moves the log on by the session's energy.
    """
    out: dict[str, Any] = {}
    soc = done.get("soc_to")
    if goal is not None and soc is not None:
        reached = soc >= goal - 1
        if reached or unplugged:
            out.update(goal=round(goal), reached=reached)
    if log.data is None:
        return out
    # The battery's part is taken off "right away" too: it counts the same on both sides.
    kwh = done["kwh"] - done.get("bat_kwh", 0.0)
    if done.get("mode") in SMART and not done.get("noprice_kwh") and kwh > 0:
        base = log.right_away(kwh, max(max_w, log.data["peak_w"]))
        if base is not None:
            out["now_eur"] = round(base[0], 2)
    log.data["used"] += done["kwh"]
    return out
