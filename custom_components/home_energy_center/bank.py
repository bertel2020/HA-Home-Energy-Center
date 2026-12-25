"""Balcony battery (a "bank" such as the Anker Solarbank): when to charge, what to give the house.

Plain Python without Home Assistant imports, so it can be tested on its own.

A bank has its own solar modules behind it and gives the house at most ``out_max`` watts. What
its modules make beyond what it gives goes into its battery; once the battery is full, the rest
is lost (the bank turns the modules down). So on a sunny day a battery that is full by noon loses
the midday peak above ``out_max``. The plan keeps room for that peak: it charges what the forecast
puts above ``out_max`` first, then the rest as late as it can, and gives the house the solar
power it does not need for that. Unless that saves solar power, nothing is held back: it charges
with all the sun at once. The same goes while the battery is not to be used by day.

The output setpoint, by priority:

1. No sun: what the house needs from the grid, down to the reserve ("night", "reserve"); by day
   without ``day_use`` nothing ("keep").
2. Sun: at least the solar power the plan does not charge with ("charge", "hold", "full"). Room is
   kept ("hold") only with ``day_use``; without it all the sun charges until the battery is full.
3. Sun, and the house takes power from the grid: that too, as solar power used at once saves
   more than solar power that goes through the battery ("direct"). Only if the battery may be
   used by day (``day_use``), after sunset (``sun_down``) or once it is full; otherwise charging
   has priority by day and the battery is kept for the evening.

A charging car does not count towards what the house needs, unless the battery may help it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from typing import Any

from .planner import split

# Below this the modules give nothing worth planning with.
NO_SUN_W = 20.0
# An hour with less than this (Wh) counts as an hour without sun at the end of the day.
SUN_HOUR_WH = 50.0
# Keeping room for the peak has to save at least this much (Wh), else it charges at once.
MIN_SAVED_WH = 10.0
# At or above this charge level the battery counts as full (charging up to 100 %).
FULL_SOC = 99.0


def full_level(max_soc: float | None) -> float:
    """The charge level at which the battery counts as full, for a charge limit (%) set in the bank.

    A bank set to stop at 80 % never reaches 99 %; it is full one point below its limit, as the
    reported level may stay just under it.
    """
    if max_soc is None or max_soc >= 100.0:
        return FULL_SOC
    return max(1.0, min(FULL_SOC, float(max_soc) - 1.0))


@dataclass(slots=True)
class BankHour:
    """One forecast hour of the bank's own modules.

    ``wh``: expected yield of the whole hour; ``low``: the share the plan relies on when it
    leaves charging for later (a cautious forecast); ``frac``: share of the hour still ahead.
    """

    t: datetime
    wh: float
    low: float
    frac: float = 1.0


@dataclass(slots=True)
class Plan:
    """Charging per hour as planned, and what it saves against charging at once."""

    charge_wh: list[float] = field(default_factory=list)  # solar energy into the battery per hour
    full_at: datetime | None = None  # when the plan has the battery full
    naive_full_at: datetime | None = None  # when charging at once would have it full
    clip_wh: float = 0.0  # what is lost above out_max with the plan
    naive_clip_wh: float = 0.0  # what is lost charging at once
    short_wh: float = 0.0  # what the cautious forecast leaves the battery short of full
    held: bool = False  # the plan leaves charging for later: room is kept for the peak

    def charge_w_now(self, hours: list[BankHour]) -> float | None:
        """The charging power (W) the hour going on is held to, None to charge with all the sun.

        Only a plan that holds back sets a limit: the forecast of an hour is no reason to give
        away what the modules make beyond it.
        """
        if not hours or not self.charge_wh or not self.held:
            return None
        return self.charge_wh[0] / max(hours[0].frac, 1 / 60)


def room_wh(soc: float, capacity_kwh: float, efficiency: float = 1.0, top: float = 100.0) -> float:
    """Solar energy (Wh) it takes to fill the battery from ``soc`` up to ``top`` (%): charging
    loses half the round trip."""
    eta = math.sqrt(min(1.0, max(0.05, efficiency)))
    return max(0.0, (min(100.0, top) - soc) / 100.0 * capacity_kwh * 1000.0) / eta


def _fill(order: list[int], room: float, cap: list[float]) -> tuple[list[float], float]:
    """Hand ``room`` out over the hours in ``order``, each up to its ``cap``."""
    got = [0.0] * len(cap)
    for i in order:
        if room <= 1e-9:
            break
        take = min(room, cap[i])
        got[i] = take
        room -= take
    return got, room


def _full_at(hours: list[BankHour], charge: list[float], rate: list[float], room: float, start: datetime) -> datetime | None:
    """The moment the charging per hour adds up to ``room``.

    ``rate``: energy per hour it charges with while it does (the whole yield when it charges at
    once, the planned share when the plan spreads it over the hour).
    """
    if room <= 1e-9:
        return start
    done = 0.0
    for h, c, r in zip(hours, charge, rate):
        if c > 0 and done + c >= room - 1e-6:
            begin = max(h.t, start)
            span = (h.t + timedelta(hours=1) - begin).total_seconds()
            return begin + timedelta(seconds=span * min(1.0, (room - done) / max(r, c)))
        done += c
    return None


def plan_day(hours: list[BankHour], *, soc: float, capacity_kwh: float, out_max_w: float,
             efficiency: float = 1.0, buffer_h: float = 1.0, now: datetime | None = None,
             top: float = 100.0, hold: bool = True) -> Plan:
    """Charge the peak above ``out_max_w`` first, the rest as late as the cautious forecast allows.

    The voluntary part is planned backwards from ``buffer_h`` before the last sunny hour, on
    the cautious yield, so a forecast that was too high still leaves time to fill up. What the
    cautious forecast cannot fill at all is charged at once (``short_wh``). Where that saves
    nothing worth it, or without ``hold``, the plan is to charge at once.
    """
    plan = Plan()
    if not hours or capacity_kwh <= 0:
        return plan
    start = now or hours[0].t
    room = room_wh(soc, capacity_kwh, efficiency, top)
    ahead = [h.wh * h.frac for h in hours]
    low = [min(h.low, h.wh) * h.frac for h in hours]
    over = [max(0.0, a - out_max_w * h.frac) for a, h in zip(ahead, hours)]

    # Charging at once: everything until full, the rest of each hour above out_max is lost.
    naive, naive_short = _fill(list(range(len(hours))), room, ahead)
    plan.naive_full_at = _full_at(hours, naive, ahead, room, start)
    # It charges with all the sun until full, so the hour it gets full loses the peak after that.
    plan.naive_clip_wh = round(sum(o * (1 - n / a) if a > 0 else 0.0 for o, n, a in zip(over, naive, ahead)), 1)

    # The peak first, in the order it comes; what does not fit is lost either way.
    forced, left = _fill(list(range(len(hours))), room, over)
    # The rest as late as possible before the buffer, on the cautious yield.
    sunny = [i for i, a in enumerate(ahead) if a >= SUN_HOUR_WH * hours[i].frac]
    last = sunny[-1] if sunny else -1
    cutoff = hours[last].t + timedelta(hours=1) - timedelta(hours=buffer_h) if last >= 0 else start
    late = [i for i in range(len(hours)) if hours[i].t < cutoff]
    spare = [max(0.0, lo - f) for lo, f in zip(low, forced)]
    extra, short = _fill(list(reversed(late)), left, spare)
    charge = [f + e for f, e in zip(forced, extra)]
    if short > 1e-6:
        # The cautious forecast does not fill it: charge whatever comes, from now on.
        more, short = _fill(list(range(len(hours))), short, [a - c for a, c in zip(ahead, charge)])
        charge = [c + m for c, m in zip(charge, more)]
    plan.charge_wh = [round(c, 1) for c in charge]
    plan.full_at = _full_at(hours, charge, charge, room, start) if short <= 1e-6 else None
    plan.short_wh = round(short, 1)
    plan.clip_wh = round(sum(max(0.0, o - c) for o, c in zip(over, charge)), 1)
    if not hold or plan.naive_clip_wh - plan.clip_wh < MIN_SAVED_WH:
        plan.charge_wh = [round(n, 1) for n in naive]
        plan.full_at, plan.clip_wh, plan.short_wh = plan.naive_full_at, plan.naive_clip_wh, round(naive_short, 1)
        return plan
    plan.held = charge[0] < ahead[0] - 1.0
    return plan


@dataclass(slots=True)
class Setpoint:
    """What the bank should give the house now (W) and why."""

    w: float
    why: str


def decide(*, pv_w: float | None, output_w: float | None, grid_w: float | None, ev_w: float | None,
           car_counts: bool, soc: float | None, reserve: float, out_max_w: float,
           charge_w: float | None, full_soc: float = FULL_SOC, day_use: bool = True,
           sun_down: bool = False, need_w: float | None = None, capacity_kwh: float | None = None) -> Setpoint | None:
    """The output for now. ``charge_w``: the plan's charging power, None without a plan (charge all).
    ``full_soc``: the charge level at which the battery counts as full (see full_level).
    ``day_use``: the battery may help the house by day; off, it is charged first with all the sun
    (no room is kept for a peak) and only used once the sun is down (``sun_down``) or it is full.

    grid: + import, - export. ``output_w`` is what the bank gives now; together with the grid it
    says what the house would take from the grid without the bank. ``need_w``: this bank's share of
    that instead, where several share it (see share_need).
    """
    if soc is None or pv_w is None:
        return None
    need = None
    if grid_w is not None:
        need = (output_w or 0.0) + grid_w - (0.0 if car_counts else max(0.0, ev_w or 0.0))
    if need_w is not None:
        need = need_w
    above_reserve = soc > reserve + 0.5
    full = soc >= full_soc
    if pv_w < NO_SUN_W:
        if not above_reserve or need is None:
            return Setpoint(0.0, "reserve" if not above_reserve else "night")
        if not (day_use or sun_down or full):
            # No sun on the modules by day (snow, thick cloud): still kept for the evening.
            return Setpoint(0.0, "keep")
        return Setpoint(_clamp(need, out_max_w), "night")
    if not day_use:
        charge_w = None
    charge = 0.0 if full else (pv_w if charge_w is None else min(pv_w, max(0.0, charge_w)))
    give, why = pv_w - charge, "full" if full else "charge" if charge >= pv_w - 1.0 else "hold"
    if need is not None and need > give + 1.0 and (day_use or sun_down or full):
        # The house takes power from the grid: solar power used now first, then the battery.
        cover = need if above_reserve else min(need, pv_w)
        if cover > give + 1.0:
            give, why = cover, "direct"
    return Setpoint(_clamp(give, out_max_w), why)


@dataclass(slots=True)
class Offer:
    """What one of several banks can do for the house now."""

    base_w: float  # it gives this anyway: solar power its plan does not charge with
    cap_w: float  # the most it may give
    stock_wh: float  # what it holds above its reserve
    car: bool = False  # it may give to the car as well


def offer(*, base_w: float, pv_w: float, soc: float, reserve: float, capacity_kwh: float, out_max_w: float,
          full_soc: float, day_use: bool, sun_down: bool, car: bool) -> Offer:
    """The offer by the rules of decide: kept for the evening it gives only its base, at its reserve no
    more than its modules make."""
    above = soc > reserve + 0.5
    free = day_use or sun_down or soc >= full_soc
    cap = base_w if not free else out_max_w if above else min(out_max_w, pv_w) if pv_w >= NO_SUN_W else 0.0
    return Offer(base_w, max(base_w, cap), max(0.0, soc - reserve) / 100 * capacity_kwh * 1000 if above else 0.0, car)


def share_need(offers: list[Offer], house_w: float, car_w: float = 0.0) -> list[float]:
    """What each of several banks covers of the house's need, and of the car's where it may help.

    What they give anyway counts first. The rest goes by what each holds above its reserve, nobody
    above its cap; so they empty side by side instead of one after the other."""
    got = [o.base_w for o in offers]
    for need, who in ((house_w, [True] * len(offers)), (house_w + max(0.0, car_w), [o.car for o in offers])):
        more = split(need - sum(got), [o.stock_wh for o in offers], [max(0.0, o.cap_w - g) if w else 0.0 for o, g, w in zip(offers, got, who)])
        got = [g + m for g, m in zip(got, more)]
    return got


def _clamp(w: float, out_max_w: float) -> float:
    return max(0.0, min(out_max_w, w))


@dataclass(slots=True)
class Stepper:
    """When a new setpoint goes out: a cloud API must not be flooded.

    A value goes out once it differs by ``min_change`` W from the last one (or reaches 0 or the
    limit), at most every ``gap_s`` seconds. Rounded to the entity's ``step``.
    """

    step: float = 10.0
    min_change: float = 50.0
    gap_s: float = 60.0
    last: float | None = None
    at: float | None = None
    sent: int = 0  # values sent since the counter was reset

    def want(self, now: float, target: float, out_max_w: float, out_min_w: float = 0.0) -> float | None:
        """The value to send now, or None to keep the last one. The ends of the range always go out."""
        value = round(round(target / self.step) * self.step, 3) if self.step > 0 else target
        value = max(0.0, min(out_max_w, value))
        if self.last is not None:
            if value == self.last:
                return None
            edge = value in (0.0, out_max_w) or value <= out_min_w
            if abs(value - self.last) < self.min_change and not edge:
                return None
            if self.at is not None and now - self.at < self.gap_s:
                return None
        self.last, self.at = value, now
        self.sent += 1
        return value

    def undo(self, last: float | None, at: float | None) -> None:
        """The value did not go out: forget it, so it is tried again after the gap."""
        self.last, self.at = last, at
        self.sent = max(0, self.sent - 1)

    def reset(self) -> None:
        self.last = self.at = None


# Options of a mode select under which the bank follows an output setpoint.
CONTROL_WORDS = ("manual", "manuell", "custom", "benutzerdefiniert", "user_defined", "self")


def control_option(options: list[str] | None) -> str | None:
    """The mode option in which the output setpoint applies ("manual" on the Anker Solarbank)."""
    for word in CONTROL_WORDS:
        for opt in options or []:
            if word in str(opt).lower():
                return opt
    return None


def let_go_option(fallback: str | None, prior: str | None, control: str | None, options: list[str] | None) -> str | None:
    """The mode to leave the bank in when the Energy Center stops driving it; None: leave it as it is.

    ``fallback``: "keep", an option of the select, or None for the mode it had before the Energy Center
    took over (unless that was the control mode itself).
    """
    if fallback == "keep":
        return None
    if fallback and fallback in (options or []):
        return fallback
    if prior and prior != control and prior in (options or []):
        return prior
    return None


@dataclass(slots=True)
class Watch:
    """Someone else sets the bank: a value the Energy Center has not sent, or a mode it did not choose.

    The output entity of a cloud API may come back with a value sent a few minutes ago, so every
    value sent within ``keep_s`` counts as the Energy Center's own. The mode counts as changed from
    outside only once it was seen in the control mode since the Energy Center last wrote it.
    """

    keep_s: float = 900.0
    tol_w: float = 20.0
    sent: list[tuple[float, float]] = field(default_factory=list)  # (value, when)
    mode_ok: bool = False

    def note_sent(self, now: float, value: float) -> None:
        self.sent = [(v, t) for v, t in self.sent if now - t < self.keep_s] + [(value, now)]

    def note_mode_write(self) -> None:
        self.mode_ok = False

    def foreign(self, now: float, *, value: float | None, mode: str | None, control: str | None) -> str | None:
        """"mode" or "output" when someone else changed it, else None."""
        if mode is not None and control is not None:
            if mode == control:
                self.mode_ok = True
            elif self.mode_ok:
                return "mode"
        recent = [v for v, t in self.sent if now - t < self.keep_s]
        if value is not None and recent and all(abs(value - v) > self.tol_w for v in recent):
            return "output"
        return None

    def reset(self) -> None:
        self.sent, self.mode_ok = [], False


@dataclass(slots=True)
class Smooth:
    """Mean of a reading over the last ``window_s`` seconds; cleared when the output changes."""

    window_s: float = 120.0
    rows: list[tuple[float, float]] = field(default_factory=list)

    def add(self, now: float, value: float | None) -> float | None:
        if value is None:
            return self.mean()
        self.rows = [(t, v) for t, v in self.rows if now - t < self.window_s] + [(now, value)]
        return self.mean()

    def mean(self) -> float | None:
        return sum(v for _, v in self.rows) / len(self.rows) if self.rows else None

    def clear(self) -> None:
        self.rows = []


def plan_rows(hours: list[BankHour], plan: Plan) -> list[dict[str, Any]]:
    """Per hour for the panel: start, expected yield and planned charging (Wh, rounded)."""
    return [{"t": h.t.isoformat(), "wh": round(h.wh * h.frac), "charge": round(c)}
            for h, c in zip(hours, plan.charge_wh)]
