"""The house load forecast, moved by the outside temperature.

The load forecast is the mean of the last days at the same hour. A home that heats with
electricity uses more on a colder day than on those. The Energy Center logs each finished day (mean
outside temperature, house energy without the car), learns how much a degree costs and shifts
the forecast days by that. A house cools down slowly, so the day before counts for a part.
Without a clear link nothing changes, so a home with gas heating
keeps the plain mean.

Pure Python, unit-tested; the coordinator stores the log.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

# Only cold below this counts. Above it the temperature says little and a correction does harm.
BASE_C = 12.0
WINDOW = timedelta(days=120)  # older days no longer count
KEEP = timedelta(days=150)
MIN_DAYS = 14  # days needed before anything is learnt
MIN_COLD_DAYS = 5  # of them below BASE_C
MIN_R2 = 0.5  # the temperature must explain half of the difference between the days
MIN_PROFILE_DAYS = 5  # days of the profile with a known temperature
DAY_BEFORE = 0.3  # share of the day before in the temperature the house feels: its walls keep the cold
LO, HI = 0.4, 2.5  # the forecast day never moves further from the plain mean than this


def cold(temp: float) -> float:
    """Degrees below the base."""
    return max(0.0, BASE_C - temp)


class LoadLog:
    """One row per finished day: {iso date: [mean temperature in °C, house kWh]}."""

    def __init__(self, rows: dict[str, list[float]] | None = None) -> None:
        self.rows: dict[str, list[float]] = dict(rows or {})
        self.gone: set[date] = set()  # days without a temperature; not stored, asked again after a restart

    def add(self, day: date, temp: float, kwh: float) -> None:
        self.rows[day.isoformat()] = [round(temp, 2), round(kwh, 2)]

    def prune(self, today: date) -> bool:
        """Drop the days that are too old. True: something changed."""
        old = [k for k in self.rows if k < (today - KEEP).isoformat()]
        for k in old:
            del self.rows[k]
        return bool(old)

    def felt(self, day: date, temp: float, ahead: dict[date, float] | None = None) -> float:
        """The temperature the house feels that day: its own and a part of the day before's, from ``ahead``
        (forecast days) or the log. With the day before unknown, its own alone."""
        before = day - timedelta(days=1)
        row = self.rows.get(before.isoformat())
        last = (ahead or {}).get(before, row[0] if row else temp)
        return (1 - DAY_BEFORE) * temp + DAY_BEFORE * last

    def _felt_rows(self, today: date) -> list[tuple[float, float]]:
        """(temperature felt, house kWh) of the days that count."""
        first, last = (today - WINDOW).isoformat(), today.isoformat()
        return [(self.felt(date.fromisoformat(k), t), kwh) for k, (t, kwh) in self.rows.items() if first <= k < last]

    def line(self, today: date) -> tuple[float, float, int] | None:
        """kWh a day costs more per degree colder, the kWh of a day without cold, and the days behind both;
        None without a clear link."""
        rows = [(cold(t), kwh) for t, kwh in self._felt_rows(today)]
        if len(rows) < MIN_DAYS or sum(1 for x, _ in rows if x > 0) < MIN_COLD_DAYS:
            return None
        mx = sum(x for x, _ in rows) / len(rows)
        my = sum(y for _, y in rows) / len(rows)
        sxx = sum((x - mx) ** 2 for x, _ in rows)
        syy = sum((y - my) ** 2 for _, y in rows)
        sxy = sum((x - mx) * (y - my) for x, y in rows)
        if sxx <= 0 or syy <= 0 or sxy <= 0 or sxy * sxy / (sxx * syy) < MIN_R2:
            return None
        return sxy / sxx, my - sxy / sxx * mx, len(rows)

    def per_degree(self, today: date) -> float | None:
        """kWh a day costs more per degree colder; None without a clear link."""
        line = self.line(today)
        return line[0] if line else None

    def state(self, today: date) -> dict[str, Any]:
        """How far the learning is: "learning" (too few days), "warm" (too few cold ones), "no_link" or "on"."""
        if (k := self.per_degree(today)) is not None:
            return {"state": "on", "per_degree": round(k, 2)}
        temps = [t for t, _ in self._felt_rows(today)]
        if len(temps) < MIN_DAYS:
            return {"state": "learning", "days": len(temps), "need": MIN_DAYS}
        return {"state": "warm" if sum(1 for t in temps if cold(t) > 0) < MIN_COLD_DAYS else "no_link"}

    def shifts(self, today: date, profile: list[date] | dict[date, list[date]], temps: dict[date, float]) -> dict[date, float]:
        """kWh to add to each forecast day against the mean of the ``profile`` days.

        ``profile``: the same days for every forecast day, or per day the days its load profile comes from.
        A day needs MIN_PROFILE_DAYS of them with a temperature (or all of them, if it has fewer).
        """
        k = self.per_degree(today)
        if k is None:
            return {}
        out: dict[date, float] = {}
        for day, t in temps.items():
            days = profile.get(day, []) if isinstance(profile, dict) else profile
            known = [cold(self.felt(d, self.rows[d.isoformat()][0])) for d in days if d.isoformat() in self.rows]
            if not known or len(known) < min(MIN_PROFILE_DAYS, len(days)):
                continue
            out[day] = round(k * (cold(self.felt(day, t, temps)) - sum(known) / len(known)), 2)
        return out


def scale(profile_wh: float, shift_kwh: float) -> float:
    """The factor for each hour of a forecast day."""
    if profile_wh <= 0:
        return 1.0
    return min(HI, max(LO, (profile_wh + shift_kwh * 1000) / profile_wh))


def day_mean(points: list[tuple[datetime, float | None]], start: datetime, end: datetime, least: float = 0.8) -> float | None:
    """Time-weighted mean of the values that held between ``start`` and ``end``.

    ``points``: (when it changed, value), oldest first; None while unknown. Returns None when
    less than ``least`` of the time is covered.
    """
    total = covered = 0.0
    for i, (at, value) in enumerate(points):
        until = points[i + 1][0] if i + 1 < len(points) else end
        seconds = (min(until, end) - max(at, start)).total_seconds()
        if value is None or seconds <= 0:
            continue
        total += value * seconds
        covered += seconds
    span = (end - start).total_seconds()
    return total / covered if span > 0 and covered >= least * span else None
