"""Appliances with a start window: when a run that must not pause is best started.

A washing machine, dishwasher or dryer runs its programme to the end once started. Its programme
is learnt from the power sensor: the runs of the last weeks, as Wh per quarter hour from the
start. Planning tries every start between now and the deadline less the run's length and takes
the one where the grid covers the least, priced per quarter (or weighed by CO₂). Pure Python,
unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from statistics import median

QUARTER_S = 900
# A run is power above this; a pause shorter than ``GAP_S`` (soaking, a heater cycling) belongs to it.
ON_W = 15.0
GAP_S = 600.0
# Shorter than this is no programme: a pump, a display, someone opening the door.
MIN_RUN_S = 300.0
MIN_RUN_WH = 20.0
# The programme is learnt from this many runs at most, the latest.
LEARN_RUNS = 10
EPS = 1e-9


@dataclass(slots=True)
class Run:
    """One run seen in the power sensor's history."""

    start: float  # timestamp, s
    end: float
    wh: float
    quarters: list[float] = field(default_factory=list)  # Wh in each quarter hour from the start

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(slots=True)
class Program:
    """What a run takes: Wh in each quarter hour from the start."""

    profile: list[float]
    seconds: float
    runs: int = 0  # how many runs it was learnt from; 0: set by hand

    @property
    def wh(self) -> float:
        return sum(self.profile)


@dataclass(slots=True)
class Slot:
    """A quarter hour ahead: the solar power left for appliances, and what grid energy costs.

    ``weight`` is EUR/kWh, or g CO₂/kWh when the appliance runs for the greenest power; None: not
    known (counts as 0, so only the sun decides).
    """

    surplus_w: float
    weight: float | None


@dataclass(slots=True)
class Plan:
    """The best start, as an index into the slots, and how it compares with starting now."""

    index: int
    cost: float  # grid energy times weight, in the weight's unit times kWh
    sun_share: float  # 0..1 of the run's energy from the surplus
    now_cost: float
    now_sun_share: float
    late: bool = False  # the deadline can no longer be met: it starts now

    @property
    def saving(self) -> float:
        return self.now_cost - self.cost


def _energy(samples: list[tuple[float, float]], t0: float, t1: float) -> float:
    """Wh between ``t0`` and ``t1`` of a power reading that holds until the next sample."""
    wh = 0.0
    for k, (t, w) in enumerate(samples):
        nxt = samples[k + 1][0] if k + 1 < len(samples) else t1
        a, b = max(t, t0), min(nxt, t1)
        if b > a and w is not None and w > 0:
            wh += w * (b - a) / 3600
    return wh


def find_runs(samples: list[tuple[float, float | None]], until: float) -> list[Run]:
    """The finished runs in a power history, oldest first.

    ``samples``: (timestamp, W) whenever the reading changed, oldest first; None for a reading
    that was unavailable (counts as off). A run is finished once the power has stayed at or
    below ``ON_W`` for ``GAP_S``, by ``until`` at the latest; one still going is left out.
    """
    clean = [(t, w if w is not None else 0.0) for t, w in samples]
    runs: list[Run] = []
    start: float | None = None
    off_at: float | None = None
    for t, w in clean:
        if w > ON_W:
            if start is not None and off_at is not None and t - off_at >= GAP_S:
                runs.append(_run(clean, start, off_at))
                start = None
            if start is None:
                start = t
            off_at = None
        elif start is not None and off_at is None:
            off_at = t
    if start is not None and off_at is not None and until - off_at >= GAP_S:
        runs.append(_run(clean, start, off_at))
    return [r for r in runs if r.seconds >= MIN_RUN_S and r.wh >= MIN_RUN_WH]


def _run(samples: list[tuple[float, float]], start: float, end: float) -> Run:
    n = math.ceil((end - start) / QUARTER_S)
    quarters = [_energy(samples, start + k * QUARTER_S, min(end, start + (k + 1) * QUARTER_S)) for k in range(n)]
    return Run(start=start, end=end, wh=sum(quarters), quarters=quarters)


def learn(runs: list[Run]) -> Program | None:
    """The programme from the latest runs: their median length, and per quarter their mean Wh.

    The shape counts, not only the sum: a heater at the start wants the sun then.
    """
    recent = runs[-LEARN_RUNS:]
    if not recent:
        return None
    seconds = median(r.seconds for r in recent)
    n = max(1, math.ceil(seconds / QUARTER_S))
    profile = [sum(r.quarters[k] if k < len(r.quarters) else 0.0 for r in recent) / len(recent) for k in range(n)]
    # Runs longer than the median leave their tail out: put it back, spread like the rest.
    total = median(r.wh for r in recent)
    have = sum(profile)
    if have > 0:
        profile = [wh * total / have for wh in profile]
    return Program(profile=[round(wh, 1) for wh in profile], seconds=seconds, runs=len(recent))


def manual_program(minutes: float, kwh: float) -> Program | None:
    """A programme set by hand: its energy spread evenly over its length."""
    if minutes <= 0 or kwh <= 0:
        return None
    n = max(1, math.ceil(minutes * 60 / QUARTER_S))
    return Program(profile=[kwh * 1000 / n] * n, seconds=minutes * 60, runs=0)


def run_cost(profile: list[float], slots: list[Slot], index: int) -> tuple[float, float]:
    """What a run started at slot ``index`` costs from the grid, and the Wh the surplus covers."""
    cost = sun = 0.0
    for k, wh in enumerate(profile):
        slot = slots[index + k]
        covered = min(wh, max(0.0, slot.surplus_w) * QUARTER_S / 3600)
        sun += covered
        cost += (wh - covered) / 1000 * (slot.weight or 0.0)
    return cost, sun


def last_start(slots_start: float, deadline: float, program: Program) -> int:
    """The latest slot a run may start in and still be done by ``deadline``; negative: too late."""
    return math.floor((deadline - slots_start) / QUARTER_S + EPS) - len(program.profile)


def best_start(program: Program, slots: list[Slot], latest: int) -> Plan | None:
    """The start that takes the least from the grid, no later than slot ``latest``.

    On equal cost the one with more sun wins, then the earlier start: done sooner, and on a
    surer forecast. Beyond the slots
    there is nothing to plan with, so a later start is not tried. None: no slots for even one run.
    """
    profile = program.profile
    fits = len(slots) - len(profile)
    if fits < 0:
        return None
    total = sum(profile) or 1.0
    now_cost, now_sun = run_cost(profile, slots, 0)
    late = latest < 0
    best, best_cost, best_sun = 0, now_cost, now_sun
    for i in range(1, min(max(0, latest), fits) + 1):
        cost, sun = run_cost(profile, slots, i)
        # Equal cost (no prices, or all covered): more sun wins, then the earlier start.
        if cost < best_cost - EPS or (cost <= best_cost + EPS and sun > best_sun + EPS):
            best, best_cost, best_sun = i, cost, sun
    return Plan(index=best, cost=best_cost, sun_share=best_sun / total, now_cost=now_cost,
                now_sun_share=now_sun / total, late=late)


def take(program: Program, slots: list[Slot], index: int) -> list[Slot]:
    """The slots with the surplus a planned run uses taken out, for the next appliance."""
    out = [Slot(s.surplus_w, s.weight) for s in slots]
    for k, wh in enumerate(program.profile):
        slot = out[index + k]
        slot.surplus_w = max(0.0, slot.surplus_w - wh * 3600 / QUARTER_S)
    return out
