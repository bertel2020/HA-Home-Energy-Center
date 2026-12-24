"""Appliances with a start window: when a run that must not pause is best started.

A washing machine, dishwasher or dryer runs its programme to the end once started. Its programme
is learnt from the power sensor: the runs of the last weeks, as Wh per quarter hour from the
start. Planning tries every start between now and the deadline less the run's length and takes
the one where the grid covers the least, priced per quarter (or weighed by CO₂). Pure Python,
unit-tested.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from statistics import median
from typing import Any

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


def best_start(program: Program, slots: list[Slot], latest: int, earliest: int = 0) -> Plan | None:
    """The start that takes the least from the grid, from slot ``earliest`` to slot ``latest``.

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
    last = min(max(0, latest), fits)
    best = min(max(0, earliest), last)
    best_cost, best_sun = run_cost(profile, slots, best)
    for i in range(best + 1, last + 1):
        cost, sun = run_cost(profile, slots, i)
        # Equal cost (no prices, or all covered): more sun wins, then the earlier start.
        if cost < best_cost - EPS or (cost <= best_cost + EPS and sun > best_sun + EPS):
            best, best_cost, best_sun = i, cost, sun
    return Plan(index=best, cost=best_cost, sun_share=best_sun / total, now_cost=now_cost,
                now_sun_share=now_sun / total, late=late)


def take(program: Program, slots: list[Slot], index: int) -> list[Slot]:
    """The slots with the surplus a planned run uses taken out, for the next appliance.

    ``index`` may lie before the slots (a run that began earlier) or reach past them.
    """
    out = [Slot(s.surplus_w, s.weight) for s in slots]
    for k, wh in enumerate(program.profile):
        if not 0 <= index + k < len(out):
            continue
        slot = out[index + k]
        slot.surplus_w = max(0.0, slot.surplus_w - wh * 3600 / QUARTER_S)
    return out


# ---------------------------------------------------------------------------------------------- the run
#
# off      nothing to do
# ready    loaded, with a deadline; no plan yet (no forecast)
# planned  the start is set; in the last FIX_BEFORE before it, it no longer moves
# starting the start was sent; the power must come within START_WAIT
# due      no way to start it: the user was told to, and does
# failed   the start was sent and nothing came; it stays so until the user acts
# running  power is seen (also when someone started it by hand)
# done     the power stayed low for GAP_S; back to off after DONE_KEEP

START_WAIT = timedelta(minutes=3)
FIX_BEFORE = timedelta(minutes=15)
DONE_KEEP = timedelta(hours=12)
WAITING = ("ready", "planned", "due", "failed")


@dataclass(slots=True)
class Job:
    """One appliance's run, as the coordinator keeps it (and stores it across restarts)."""

    state: str = "off"
    finish: datetime | None = None  # the deadline
    after: datetime | None = None  # set for the sunniest hours: not before this, and for the sun
    start_at: datetime | None = None  # the planned start
    since: datetime | None = None  # when the state began
    low_since: datetime | None = None  # running: since when the power is low
    last: datetime | None = None  # running: the last reading counted
    last_w: float | None = None  # and its power, which holds until the next one
    wh: float = 0.0  # running and done: energy so far
    plan: dict[str, Any] | None = None  # cost, sun share and so on of the planned start

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"state": self.state, "wh": round(self.wh, 1)}
        if self.last_w is not None:
            out["last_w"] = self.last_w
        for key in ("finish", "after", "start_at", "since", "low_since", "last"):
            if (value := getattr(self, key)) is not None:
                out[key] = value.isoformat()
        if self.plan:
            out["plan"] = self.plan
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Job:
        data = data or {}
        job = cls(state=data.get("state") if data.get("state") in (*WAITING, "off", "starting", "running", "done") else "off",
                  wh=float(data.get("wh") or 0.0), plan=data.get("plan"),
                  last_w=float(data["last_w"]) if isinstance(data.get("last_w"), (int, float)) else None)
        for key in ("finish", "after", "start_at", "since", "low_since", "last"):
            if isinstance(value := data.get(key), str):
                with contextlib.suppress(ValueError):
                    setattr(job, key, datetime.fromisoformat(value))
        return job

    def _to(self, state: str, now: datetime) -> None:
        self.state, self.since = state, now

    def make_ready(self, now: datetime, finish: datetime, after: datetime | None = None) -> None:
        """Loaded, to be done by ``finish``; ``after``: not before this, for the sun."""
        self._to("ready", now)
        self.after = after
        self.finish, self.start_at, self.plan, self.wh, self.low_since, self.last, self.last_w = finish, None, None, 0.0, None, None, None

    def cancel(self, now: datetime) -> None:
        self._to("off", now)
        self.finish = self.after = self.start_at = self.plan = self.low_since = self.last = self.last_w = None

    def fail(self, now: datetime) -> None:
        """The start could not even be sent."""
        if self.state == "starting":
            self._to("failed", now)

    def start_now(self, now: datetime) -> None:
        """The user wants it to start at once: planned for now, and fixed."""
        if self.state in (*WAITING, "off", "done"):
            if self.finish is None:
                self.finish = now
            self._to("planned", now)
            self.start_at = now
            self.plan = {**(self.plan or {}), "fixed": True}

    @property
    def fixed(self) -> bool:
        return bool(self.plan and self.plan.get("fixed"))

    def place(self, now: datetime, start_at: datetime, plan: dict[str, Any]) -> bool:
        """A new plan; None changes once the start is close (or set by the user). Whether it changed."""
        if self.state not in ("ready", "planned"):
            return False
        if self.state == "planned" and self.start_at is not None and (self.fixed or self.start_at - now <= FIX_BEFORE):
            return False
        if self.state == "planned" and self.start_at == start_at and self.plan == plan:
            return False
        if self.state != "planned":
            self._to("planned", now)
        self.start_at, self.plan = start_at, plan
        return True

    def tick(self, now: datetime, watts: float | None, can_start: bool) -> list[str]:
        """Move on by what the power says and the clock. Returns what happened, for the coordinator to act on:
        "start" (send the start), "due" (tell the user to start), "running", "failed", "done"."""
        on = watts is not None and watts > ON_W
        out: list[str] = []
        if self.state in (*WAITING, "starting") and on:
            self._to("running", now)
            self.wh, self.low_since, self.last, self.last_w = 0.0, None, now, watts
            return ["running"]
        if self.state == "planned" and self.start_at is not None and self.start_at <= now:
            self._to("starting" if can_start else "due", now)
            out.append("start" if can_start else "due")
        elif self.state == "starting" and self.since is not None and now - self.since >= START_WAIT:
            self._to("failed", now)
            out.append("failed")
        elif self.state == "running":
            if self.last is not None and self.last_w is not None:
                self.wh += max(0.0, self.last_w) * max(0.0, (now - self.last).total_seconds()) / 3600
            self.last, self.last_w = now, watts
            if on:
                self.low_since = None
            elif self.low_since is None:
                self.low_since = now
            elif (now - self.low_since).total_seconds() >= GAP_S:
                self._to("done", self.low_since)
                self.low_since = self.last = self.last_w = None
                out.append("done")
        elif self.state == "done" and self.since is not None and now - self.since >= DONE_KEEP:
            self.cancel(now)
        return out


def finish_by(now: datetime, hour: int, seconds: float) -> datetime:
    """The next ``hour`` o'clock that leaves time for a run of ``seconds``, in ``now``'s time zone."""
    at = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    while at - now < timedelta(seconds=seconds):
        at += timedelta(days=1)
    return at


def slots_from(hours: list[tuple[datetime, float | None, float | None]], now: datetime) -> tuple[datetime, list[Slot]]:
    """Quarter-hour slots from hourly values (start, surplus W, weight), from the quarter ``now`` is in.

    Returns the start of the first slot and the slots; an hour without a surplus counts as none.
    """
    first = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    slots: list[Slot] = []
    for start, surplus, weight in sorted(hours, key=lambda h: h[0]):
        for q in range(4):
            at = start + timedelta(minutes=15 * q)
            if at >= first:
                if slots and at != first + timedelta(minutes=15 * len(slots)):
                    return first, slots  # a gap in the hours: plan only up to it
                if not slots and at != first:
                    return first, []
                slots.append(Slot(surplus or 0.0, weight))
    return first, slots


def hourly_wh(start: datetime, program: Program) -> dict[datetime, float]:
    """The run's energy per hour (Wh, by the start of the hour, in ``start``'s time zone): each quarter
    of the programme goes to the hours it overlaps, in proportion."""
    out: dict[datetime, float] = {}
    for k, wh in enumerate(program.profile):
        a = start + timedelta(seconds=k * QUARTER_S)
        b = a + timedelta(seconds=QUARTER_S)
        while a < b:
            hour = a.replace(minute=0, second=0, microsecond=0)
            cut = min(b, hour + timedelta(hours=1))
            out[hour] = out.get(hour, 0.0) + wh * (cut - a).total_seconds() / QUARTER_S
            a = cut
    return out
