"""The solar forecast, tuned to the own system.

A forecast service knows the weather, not the roof: shade, soiling, a tilted panel or a
conservative inverter make the real yield differ in the same way day after day. The cockpit
keeps what was forecast for each hour before it began, puts the measured yield next to it
afterwards, and learns a factor per hour of the day from the last three weeks. That also
follows the seasons: the low winter sun shades other hours than the summer sun.

Pure Python, unit-tested; the coordinator stores the log.
"""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo
from typing import Any, Callable

WINDOW = timedelta(days=21)  # hours further back no longer count
KEEP = timedelta(days=28)
MIN_WH = 150.0  # hours with less forecast say little (dawn, dusk, overcast)
MIN_HOURS = 3  # an hour of the day needs this many comparisons for a factor of its own
MIN_TOTAL = 12  # the overall factor needs this many comparisons
LO, HI = 0.3, 2.0  # a factor outside this is a broken sensor or forecast, not the roof
# The cautious forecast: how much of it a poor day still brings, against an average day.
CAUTIOUS = 0.7  # until enough days are known
CAUTIOUS_DAYS = 7
CAUTIOUS_MIN_WH = 2000.0  # a day needs this much forecast to count
CAUTIOUS_LO = 0.3


def _key(t: datetime) -> str:
    return t.replace(minute=0, second=0, microsecond=0).isoformat()


class ForecastLog:
    """Forecast and measured yield per hour (Wh): {iso hour (UTC): [forecast, measured or None]}."""

    def __init__(self, rows: dict[str, list[Any]] | None = None) -> None:
        self.rows: dict[str, list[Any]] = dict(rows or {})

    def record(self, now: datetime, forecast: dict[datetime, float]) -> bool:
        """Keep the latest forecast of each hour that has not ended yet. True: something changed."""
        current = now.replace(minute=0, second=0, microsecond=0)
        changed = False
        for t, wh in forecast.items():
            if t < current or t > now + timedelta(days=2):
                continue
            k = _key(t)
            if self.rows.get(k, [None])[0] != round(float(wh), 1):
                self.rows[k] = [round(float(wh), 1), None]
                changed = True
        return changed

    def settle(self, now: datetime, measured: Callable[[datetime], float | None]) -> bool:
        """Put the measured yield next to every hour that has ended. True: something changed."""
        changed = False
        for k, row in list(self.rows.items()):
            t = datetime.fromisoformat(k)
            if t < now - KEEP:
                del self.rows[k]
                changed = True
            elif row[1] is None and t + timedelta(hours=1) <= now:
                value = measured(t)
                if value is not None:
                    row[1] = round(max(0.0, value), 1)
                    changed = True
        return changed

    def factors(self, now: datetime, tz: tzinfo) -> dict[str, Any]:
        """Factor per local hour, the overall one, and how many hours they rest on."""
        per: dict[int, list[float]] = {}
        fc_all = me_all = 0.0
        n = 0
        for k, (fc, me) in self.rows.items():
            t = datetime.fromisoformat(k)
            if me is None or fc is None or fc < MIN_WH or t < now - WINDOW:
                continue
            ratio = me / fc
            if not LO <= ratio <= HI:
                continue
            p = per.setdefault(t.astimezone(tz).hour, [0.0, 0.0, 0])
            p[0] += fc
            p[1] += me
            p[2] += 1
            fc_all += fc
            me_all += me
            n += 1
        overall = me_all / fc_all if n >= MIN_TOTAL and fc_all > 0 else None
        hours = {h: round(me / fc, 3) for h, (fc, me, c) in per.items() if c >= MIN_HOURS and fc > 0}
        return {"overall": None if overall is None else round(overall, 3), "hours": hours, "n": n,
                "days": len({k[:10] for k, (fc, me) in self.rows.items() if me is not None})}


def cautious(rows: dict[str, list[Any]], now: datetime, tz: tzinfo) -> tuple[float, int]:
    """How much of the (tuned) forecast a poor day still brings, and from how many days.

    Each day of the last three weeks is measured against its forecast. The fifth-worst of
    twenty days (the 20th percentile) against the average of all of them: a day that bad
    comes about once a week. Until a week is known: 70 %.
    """
    days: dict[str, list[float]] = {}
    for k, (fc, me) in rows.items():
        t = datetime.fromisoformat(k)
        if me is None or fc is None or t < now - WINDOW:
            continue
        d = days.setdefault(t.astimezone(tz).date().isoformat(), [0.0, 0.0])
        d[0] += fc
        d[1] += me
    ratios = sorted(me / fc for fc, me in days.values() if fc >= CAUTIOUS_MIN_WH)
    if len(ratios) < CAUTIOUS_DAYS:
        return CAUTIOUS, len(ratios)
    mean = sum(ratios) / len(ratios)
    low = ratios[int(0.2 * (len(ratios) - 1))]
    return round(max(CAUTIOUS_LO, min(1.0, low / mean)), 2), len(ratios)


def tuned(forecast: dict[datetime, float], cal: dict[str, Any], tz: tzinfo) -> dict[datetime, float]:
    """The forecast times the learnt factor of its hour (or the overall one)."""
    if cal.get("overall") is None:
        return forecast
    return {t: wh * cal["hours"].get(t.astimezone(tz).hour, cal["overall"]) for t, wh in forecast.items()}
