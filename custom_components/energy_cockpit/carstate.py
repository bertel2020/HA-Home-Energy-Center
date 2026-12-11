"""What the cockpit knows about the car between two readings of its cloud.

A car reports its charge level late and seldom. The cockpit takes the newest of one or more
sources and adds what the wallbox charged since that reading. It also reads the consumption
from a sensor in common units, and tells when to ask the car for fresh data.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

EFFICIENCY = 0.9  # share of the wallbox's energy that ends up in the battery
KEEP = timedelta(hours=24)  # how far back the energy record goes
GAP_S = 900  # a power reading older than this says nothing about the time since
REFRESH_PAUSE = timedelta(minutes=30)  # spare the car's cloud and its 12 V battery
REFRESH_OLD = timedelta(hours=1)  # while charging, a reading older than this is asked for again
REFRESH_AFTER_PLUG = timedelta(minutes=10)  # after plugging in, ask once for a reading from now


@dataclass(slots=True, frozen=True)
class Reading:
    """A charge level as a source reported it: value in %, when it changed, which entity."""

    value: float
    at: datetime
    source: str


def newest(readings: list[Reading]) -> Reading | None:
    """The most recent reading of all sources."""
    return max(readings, key=lambda r: r.at, default=None)


class Energy:
    """Energy charged as a running total over time: how much went in since a moment."""

    def __init__(self) -> None:
        self.total = 0.0  # kWh since start
        self.points: deque[tuple[datetime, float]] = deque()
        self._last: tuple[datetime, float] | None = None

    def observe(self, now: datetime, power_w: float | None) -> None:
        """Add the energy since the last reading, held at that reading's power."""
        if self._last is not None:
            at, w = self._last
            dt = (now - at).total_seconds()
            if dt < 0:
                return
            if dt <= GAP_S and w > 0:
                self.total += w * dt / 3.6e6
        self._last = (now, max(0.0, power_w)) if power_w is not None else None
        self.points.append((now, self.total))
        while len(self.points) > 2 and self.points[1][0] < now - KEEP:
            self.points.popleft()

    def since(self, at: datetime) -> float:
        """kWh charged since ``at``; from the start of the record when it reaches no further back."""
        if not self.points:
            return 0.0
        base = self.points[0][1]
        for t, total in self.points:
            if t > at:
                break
            base = total
        return max(0.0, self.total - base)


def estimate(reading: Reading | None, energy: Energy, capacity_kwh: float | None,
             plugged_at: datetime | None = None) -> float | None:
    """The reading plus what was charged since, in % (at most 100).

    Plugged in again since the reading: the car may have been driven in between, so what was
    charged before that does not count on top; only what went in since plugging in.
    """
    if reading is None:
        return None
    if not capacity_kwh:
        return reading.value
    since = plugged_at if plugged_at is not None and plugged_at > reading.at else reading.at
    added = energy.since(since) * EFFICIENCY / float(capacity_kwh) * 100
    return min(100.0, reading.value + added)


def consumption(value: float, unit: str | None) -> float | None:
    """A consumption in kWh/100 km, from the units cars report; None when implausible."""
    u = str(unit or "").replace(" ", "").lower()
    if u in ("kwh/100km", ""):
        out = value
    elif u == "wh/km":
        out = value / 10
    elif u == "km/kwh":
        out = 100 / value if value > 0 else None
    elif u == "mi/kwh":
        out = 100 / (value * 1.609344) if value > 0 else None
    elif u == "kwh/100mi":
        out = value / 1.609344
    elif u == "wh/mi":
        out = value / 10 / 1.609344
    else:
        return None
    return out if out is not None and 5 <= out <= 60 else None


def should_refresh(now: datetime, *, last: datetime | None, reading_at: datetime | None,
                   plugged_at: datetime | None, charging: bool) -> bool:
    """Ask the car for fresh data: once after plugging in, and now and then while charging.

    Only ever while plugged in (the caller checks), and never twice within REFRESH_PAUSE.
    """
    if last is not None and now - last < REFRESH_PAUSE:
        return False
    if reading_at is None:
        # Nothing read yet: right after plugging in, and while charging; not every half hour for days.
        if last is None or (plugged_at is not None and last < plugged_at):
            return True
        return charging
    if plugged_at is not None and now - plugged_at <= REFRESH_AFTER_PLUG and reading_at < plugged_at:
        return last is None or last < plugged_at
    return charging and now - reading_at >= REFRESH_OLD


class PlugCounter:
    """Energy charged since the car was plugged in, for amounts in kWh ("10 kWh now", "15 kWh by 6:00").

    The wallbox's energy meter counts when it has one and its difference fits the power readings
    (a meter that restarts per session or hangs does not); else the power over time. Kept as a
    dict across restarts; only the time in between is lost.
    """

    def __init__(self, data: dict | None = None) -> None:
        data = data or {}
        self.kwh = float(data.get("kwh") or 0.0)
        self.meter0: float | None = data.get("meter0")
        self.meter: float | None = data.get("meter")
        self._last: tuple[datetime, float] | None = None

    def reset(self) -> None:
        self.kwh, self.meter0, self.meter, self._last = 0.0, None, None, None

    def observe(self, now: datetime, power_w: float | None, meter: float | None = None) -> None:
        if self._last is not None:
            at, w = self._last
            dt = (now - at).total_seconds()
            if 0 <= dt <= GAP_S and w > 0:
                self.kwh += w * dt / 3.6e6
        self._last = (now, max(0.0, power_w)) if power_w is not None else None
        if meter is not None:
            if self.meter0 is None or meter < self.meter0:
                self.meter0 = meter - min(self.kwh, meter)  # what went in before the meter was seen
            self.meter = meter

    def value(self) -> float:
        """kWh since plugging in."""
        if self.meter0 is not None and self.meter is not None:
            delta = self.meter - self.meter0
            if max(0.0, self.kwh * 0.6 - 0.5) <= delta <= self.kwh * 1.5 + 0.5:
                return delta
        return self.kwh

    def store(self) -> dict:
        return {"kwh": round(self.kwh, 4), "meter0": self.meter0, "meter": self.meter}
