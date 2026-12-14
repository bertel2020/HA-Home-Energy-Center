"""What the Energy Center knows about the car between two readings of its cloud.

A car reports its charge level late and seldom. The Energy Center takes the newest of one or more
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


class Meter(Energy):
    """The wallbox's own energy meter as the same running total.

    A meter that starts again at 0 (some count each charge on its own) goes on counting from
    there, so the total only ever rises.
    """

    def __init__(self) -> None:
        super().__init__()
        self._raw: float | None = None

    def observe(self, now: datetime, kwh: float | None) -> None:  # type: ignore[override]
        if kwh is None:
            return
        if self._raw is not None:
            self.total += kwh - self._raw if kwh >= self._raw else max(0.0, kwh)
        self._raw = kwh
        self.points.append((now, self.total))
        while len(self.points) > 2 and self.points[1][0] < now - KEEP:
            self.points.popleft()


class Consumption:
    """Learns the car's consumption from its own drives: the level it left with against the level
    it came back with, over the km the odometer counted in between.

    One drive is one sample, in kWh from the battery per 100 km. It is brought back to the mild
    weather of 15 °C with the cold curve, so the cold surcharge can go on top again for any
    departure. The median of the last samples counts, once there are enough.
    """

    MIN_KM = 20.0  # shorter drives say little with whole percent of charge level
    MIN_DROP = 5.0  # %
    LOW, HIGH = 8.0, 45.0  # kWh/100 km: outside is a wrong reading
    NEED = 3
    KEEP = 20

    def __init__(self, samples: list[dict] | None = None) -> None:
        self.samples: list[dict] = list(samples or [])

    def learn(self, left: dict | None, soc: float | None, km: float | None, capacity_kwh: float | None,
              cold: float, at: datetime) -> dict | None:
        """left: {"soc", "km"} when the car was unplugged; soc, km: on its return. cold: the cold factor on the way."""
        if not left or soc is None or km is None or not capacity_kwh:
            return None
        dist, drop = km - float(left["km"]), float(left["soc"]) - soc
        if dist < self.MIN_KM or drop < self.MIN_DROP:
            return None
        per100 = drop / 100 * float(capacity_kwh) / dist * 100
        base = per100 / (1 + cold)
        if not self.LOW <= per100 <= self.HIGH:
            return None
        sample = {"at": at.isoformat(), "base": round(base, 2), "km": round(dist, 1), "drop": round(drop, 1), "per100": round(per100, 1)}
        self.samples = self.samples[-(self.KEEP - 1):] + [sample]
        return sample

    def value(self) -> tuple[float | None, int]:
        """The learned consumption at 15 °C and from how many drives; None before enough."""
        xs = sorted(x["base"] for x in self.samples)
        n = len(xs)
        if n < self.NEED:
            return None, n
        return (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2), n


class Efficiency:
    """Learns how much of the wallbox's energy ends up as charge level, from the car's own readings.

    Between two real readings while the car stays plugged in (no drive in between), the rise in
    charge level against the energy the wallbox gave in that time is one sample: "% of the
    capacity per kWh", which also takes in a capacity set a bit off. Kept apart by the number of
    phases, as one phase at a small current loses more. The median of the last samples counts,
    once there are enough; before that the usual 90 %.
    """

    MIN_KWH = 5.0  # a sample needs this much energy
    MIN_RISE = 10.0  # and this rise in %, so rounding of the level does not count much
    LOW, HIGH = 0.7, 1.0  # samples outside are a wrong reading, not a loss
    NEED = 3  # samples before the learned value counts
    KEEP = 20  # samples per phase count

    def __init__(self, samples: list[dict] | None = None) -> None:
        self.samples: list[dict] = list(samples or [])
        self._anchor: Reading | None = None
        self._phases: set[int] = set()
        self._seen: datetime | None = None

    def observe(self, reading: Reading | None, energy: Energy, capacity_kwh: float | None,
                plugged_at: datetime | None, connected: bool | None, phases: int, charging: bool) -> dict | None:
        """Take the newest real reading; returns a new sample when one was learned."""
        if not connected or plugged_at is None:
            self._anchor, self._phases = None, set()
            return None
        if charging:
            self._phases.add(phases)  # phases seen while charging since the anchor
        if reading is None or reading.at == self._seen:
            return None
        self._seen = reading.at
        a = self._anchor
        # Only readings taken while plugged in, and inside the energy record.
        first = energy.points[0][0] if energy.points else None
        if reading.at < plugged_at or first is None or reading.at < first:
            return None
        if a is None or reading.value < a.value:
            self._anchor, self._phases = reading, set()
            return None
        kwh = energy.since(a.at) - energy.since(reading.at)
        rise = reading.value - a.value
        if kwh < self.MIN_KWH or rise < self.MIN_RISE or not capacity_kwh:
            return None  # too little yet: keep the anchor and wait for more
        eta = rise / 100 * float(capacity_kwh) / kwh
        mixed = len(self._phases) > 1
        self._anchor, self._phases = reading, set()
        if mixed or not self.LOW <= eta <= self.HIGH:
            return None
        sample = {"at": reading.at.isoformat(), "eta": round(eta, 3), "ph": phases, "kwh": round(kwh, 2), "rise": round(rise, 1)}
        same = [x for x in self.samples if x.get("ph") == phases][-(self.KEEP - 1):]
        self.samples = [x for x in self.samples if x.get("ph") != phases] + same + [sample]
        return sample

    def value(self, phases: int | None = None) -> tuple[float, int]:
        """The learned share for these phases (all phases when they have too few), and from how many samples."""
        def median(xs: list[float]) -> float:
            xs = sorted(xs)
            n = len(xs)
            return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
        own = [x["eta"] for x in self.samples if phases is None or x.get("ph") == phases]
        if len(own) >= self.NEED:
            return median(own), len(own)
        every = [x["eta"] for x in self.samples]
        if len(every) >= self.NEED:
            return median(every), len(every)
        return EFFICIENCY, 0


def estimate(reading: Reading | None, energy: Energy, capacity_kwh: float | None,
             plugged_at: datetime | None = None, efficiency: float = EFFICIENCY) -> float | None:
    """The reading plus what was charged since, in % (at most 100).

    Plugged in again since the reading: the car may have been driven in between, so what was
    charged before that does not count on top; only what went in since plugging in.
    """
    if reading is None:
        return None
    if not capacity_kwh:
        return reading.value
    since = plugged_at if plugged_at is not None and plugged_at > reading.at else reading.at
    added = energy.since(since) * efficiency / float(capacity_kwh) * 100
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
