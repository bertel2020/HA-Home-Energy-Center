"""The home battery and switched devices: what to do, without Home Assistant.

Home battery: it is locked while a car charges with more than the sun has spare, and it is
charged from the grid in cheap hours when that pays for dearer ones later. Devices: the sun's
surplus is handed out to them and the car in order of priority.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

# The car's power that may come from elsewhere than the sun before the battery is locked.
LOCK_SLACK_W = 300.0
CAR_CHARGING_W = 100.0
# An hour with less than this to add or to win is not worth switching for.
MIN_CHARGE_WH = 100.0
# Steps of the battery level when the plan may also keep the charge.
HOLD_LEVELS = 40
# A device that is on stays on while the surplus misses its need by no more than this.
KEEP_TOL_W = 100.0
VOLTS = 230.0
# Load limit: the charging current goes up again after this long, a charge stopped by it after this.
CAP_UP_S = 60.0
CAP_RESTART_S = 300.0


def lock_wanted(ev_w: float | None, sun_left_w: float | None, soc: float | None, help_from: float | None) -> bool:
    """Whether the home battery must not discharge now.

    ``sun_left_w``: solar power left after the house without the car. ``help_from``: the charge
    level from which the user lets the battery help the car (None: never).
    """
    if ev_w is None or ev_w <= CAR_CHARGING_W:
        return False
    if help_from is not None and soc is not None and soc >= help_from:
        return False
    return ev_w - max(0.0, sun_left_w or 0.0) > LOCK_SLACK_W


def load_room_w(
    grid_w: float | None, currents: list[float | None], limit_w: float | None, fuse_a: float | None, phases: int = 3,
) -> float | None:
    """Power a load on ``phases`` phases may still add under the load limit; negative: that much too much.

    ``limit_w`` caps the total drawn from the grid, ``fuse_a`` the current of every phase
    (one reading each in ``currents``). None: a reading the limit needs is missing. Without
    any limit the room is endless. While the house feeds in, the currents say nothing about
    a load that draws more: it only takes from what goes out.
    """
    room = math.inf
    if limit_w:
        if grid_w is None:
            return None
        room = limit_w - grid_w
    if fuse_a and currents:
        if any(a is None for a in currents):
            return None
        if grid_w is None or grid_w >= 0:
            room = min(room, (fuse_a - max(abs(a) for a in currents)) * VOLTS * phases)
    return room


@dataclass(slots=True)
class LoadCap:
    """The largest charging current the load limit leaves: down at once, up only after a while."""

    amps: float = math.inf
    up_since: float | None = None
    stopped_at: float | None = None  # when it last fell below what the wallbox needs

    def update(self, now: float, amps: float, min_a: int) -> float:
        """``amps``: what fits now. Returns the cap; below ``min_a`` the car must not charge."""
        if amps < self.amps:
            self.amps, self.up_since = amps, None
        elif amps >= self.amps + 1 or (math.isinf(amps) and not math.isinf(self.amps)):
            if self.up_since is None:
                self.up_since = now
            # After a stop longer, so the contactor does not flap.
            wait = CAP_RESTART_S if self.amps < min_a else CAP_UP_S
            if now - self.up_since >= wait:
                self.amps, self.up_since = amps, None
        else:
            self.up_since = None
        return self.amps


@dataclass(slots=True)
class HomeHour:
    """One hour ahead: what the sun makes, what the house takes, and the grid price."""

    pv_wh: float
    load_wh: float
    price: float  # EUR/kWh
    frac: float = 1.0  # share of the hour still ahead


def _cost(hours: list[HomeHour], add: list[float], energy: float, floor: float, top: float, eta: float,
          held: list[bool] | None = None) -> tuple[float, list[float]]:
    """What the grid costs over the hours with ``add`` Wh charged from it, and the energy after each hour.

    In an hour it charges from the grid the battery does not discharge, nor in a ``held`` one.
    """
    cost = 0.0
    levels: list[float] = []
    for i, (h, extra) in enumerate(zip(hours, add)):
        net = (h.load_wh - h.pv_wh) * h.frac
        if extra > 0:
            energy = min(top, energy + extra * eta)
            cost += (extra + max(0.0, net)) * h.price
            if net < 0:
                energy = min(top, energy - net * eta)
        elif net < 0:
            energy = max(energy, min(top, energy - net * eta))
        elif held and held[i]:
            cost += net * h.price
        else:
            used = min(net, max(0.0, energy - floor) * eta)
            energy -= used / eta
            cost += (net - used) * h.price
        levels.append(energy)
    return cost / 1000, levels


def plan_grid_charge(
    hours: list[HomeHour], *, soc: float, capacity_kwh: float, reserve: float, efficiency: float,
    charge_w: float, max_soc: float, spread: float,
) -> list[float]:
    """Wh to take from the grid in each hour so that the whole stretch costs less.

    Added in steps where it saves the most per kWh, as long as that is at least ``spread``
    EUR for every kWh taken (losses are already counted). Energy left at the end is worth
    nothing here, so a charge only pays for use that is in sight.
    """
    add = [0.0] * len(hours)
    if not hours or capacity_kwh <= 0 or charge_w <= 0:
        return add
    eta = math.sqrt(min(1.0, max(0.05, efficiency)))
    cap = capacity_kwh * 1000
    energy = max(0.0, min(cap, soc / 100 * cap))
    floor, top = cap * reserve / 100, cap * min(100.0, max_soc) / 100
    cost, _ = _cost(hours, add, energy, floor, top, eta)
    for _round in range(200):
        best: tuple[float, float, int, float] | None = None  # (saving per kWh, saving, hour, Wh)
        for i, h in enumerate(hours):
            room = min(charge_w * h.frac - add[i], (top - energy) / eta if i == 0 else cap / eta)
            for share in (1.0, 0.5, 0.25):
                step = room * share
                if step < MIN_CHARGE_WH:
                    continue
                add[i] += step
                new, _ = _cost(hours, add, energy, floor, top, eta)
                add[i] -= step
                per = (cost - new) / (step / 1000)
                # On equal savings the later hour: a better forecast can still replace it.
                if per >= spread - 1e-9 and (best is None or per > best[0] + 1e-9 or (per > best[0] - 1e-9 and i > best[2])):
                    best = (per, cost - new, i, step)
        if best is None:
            break
        add[best[2]] += best[3]
        cost -= best[1]
    return add


def plan_charge_and_hold(
    hours: list[HomeHour], *, soc: float, capacity_kwh: float, reserve: float, efficiency: float,
    charge_w: float, max_soc: float, spread: float,
) -> tuple[list[float], list[bool]]:
    """Grid charge and held hours planned together, for a battery that can do both.

    Charging alone has to happen right before the dear hours, because the battery would give the
    energy away in between. When it can also keep it, the cheapest hours will do, however early.
    Each kWh charged, and each kept in an hour, has to save at least ``spread`` EUR. Never worse
    than planning the charge first and the held hours after it.
    """
    common = {"soc": soc, "capacity_kwh": capacity_kwh, "reserve": reserve, "efficiency": efficiency,
              "max_soc": max_soc, "spread": spread}
    add = plan_grid_charge(hours, charge_w=charge_w, **common)
    held = plan_hold(hours, add, **common)
    if not hours or capacity_kwh <= 0 or charge_w <= 0:
        return add, held
    eta = math.sqrt(min(1.0, max(0.05, efficiency)))
    cap = capacity_kwh * 1000
    start = max(0.0, min(cap, soc / 100 * cap))
    floor, top = cap * reserve / 100, cap * min(100.0, max_soc) / 100

    def total(a: list[float], h: list[bool]) -> float:
        return _cost(hours, a, start, floor, top, eta, h)[0] + spread * sum(a) / 1000

    a2, h2 = _best_run(hours, start, floor, top, eta, charge_w, spread)
    # The levels are steps, so a small charge may only look worth it: without it, when just running
    # or keeping the charge in that hour is no dearer.
    for i, wh in enumerate(a2):
        if wh > 0:
            less = [*a2[:i], 0.0, *a2[i + 1:]]
            for on in (False, True):
                alt = [*h2[:i], on, *h2[i + 1:]]
                if total(less, alt) <= total(a2, h2) + 1e-9:
                    a2, h2 = less, alt
                    break
    # A held hour stays one only when every kWh it keeps saves the spread.
    for i, on in enumerate(h2):
        if not on:
            continue
        free = [*h2[:i], False, *h2[i + 1:]]
        cost, levels = _cost(hours, a2, start, floor, top, eta, free)
        kept = ((levels[i - 1] if i else start) - levels[i]) * eta
        if a2[i] > 0 or kept < MIN_CHARGE_WH or (cost - _cost(hours, a2, start, floor, top, eta, h2)[0]) / (kept / 1000) < spread - 1e-9:
            h2 = free
    return (a2, h2) if total(a2, h2) < total(add, held) - 1e-9 else (add, held)


def _best_run(
    hours: list[HomeHour], start: float, floor: float, top: float, eta: float, charge_w: float, spread: float,
) -> tuple[list[float], list[bool]]:
    """The cheapest way through the hours, from the last one back.

    For each battery level: what the rest costs at least when the battery runs, keeps its charge, or
    charges a part or all of the hour's room. A kWh charged counts ``spread`` EUR more.
    """
    low, high = min(floor, start), max(top, start)
    n = len(hours)
    if high - low < MIN_CHARGE_WH:
        return [0.0] * n, [False] * n
    step = (high - low) / HOLD_LEVELS

    def later(values: list[float], energy: float) -> float:
        x = min(max((energy - low) / step, 0.0), float(HOLD_LEVELS))
        k = min(int(x), HOLD_LEVELS - 1)
        return values[k] + (values[k + 1] - values[k]) * (x - k)

    def best(i: int, energy: float, values: list[float]) -> tuple[float, float, bool, float]:
        """From this level in hour ``i``: the least cost, the Wh charged, whether held, the level after."""
        h = hours[i]
        room = min(charge_w * h.frac, (top - energy) / eta)
        # On equal costs the later hour: a better forecast can still replace it.
        fee = spread + 1e-6 * (n - i)
        options = [(0.0, False), (0.0, True), *((room * k / 4, False) for k in (1, 2, 3, 4) if room * k / 4 >= MIN_CHARGE_WH)]
        out: tuple[float, float, bool, float] | None = None
        for wh, held in options:
            cost, levels = _cost([h], [wh], energy, floor, top, eta, [held])
            total = cost + fee * wh / 1000 + later(values, levels[0])
            if out is None or total < out[0] - 1e-9:
                out = (total, wh, held, levels[0])
        assert out is not None
        return out

    after = [[0.0] * (HOLD_LEVELS + 1)]
    for i in range(n - 1, 0, -1):
        after.append([best(i, low + k * step, after[-1])[0] for k in range(HOLD_LEVELS + 1)])
    after.reverse()
    add, held, energy = [0.0] * n, [False] * n, start
    for i in range(n):
        _, add[i], held[i], energy = best(i, energy, after[i])
    return add, held


def plan_hold(
    hours: list[HomeHour], add: list[float], *, soc: float, capacity_kwh: float, reserve: float, efficiency: float,
    max_soc: float, spread: float,
) -> list[bool]:
    """The hours in which the battery keeps what it has for dearer ones later.

    From the last hour back, an hour is held when every kWh the battery keeps in it saves at least
    ``spread`` EUR later on; going backwards, a run of cheap hours before a dear one is held as a
    whole. ``add``: the grid charge already planned.
    """
    held = [False] * len(hours)
    if not hours or capacity_kwh <= 0:
        return held
    eta = math.sqrt(min(1.0, max(0.05, efficiency)))
    cap = capacity_kwh * 1000
    energy = max(0.0, min(cap, soc / 100 * cap))
    floor, top = cap * reserve / 100, cap * min(100.0, max_soc) / 100
    cost, levels = _cost(hours, add, energy, floor, top, eta)
    for i in range(len(hours) - 2, -1, -1):
        if add[i] > 0 or hours[i].load_wh <= hours[i].pv_wh:
            continue
        before = energy if i == 0 else levels[i - 1]
        kept = before - levels[i]  # what the battery gives in this hour
        if kept * eta < MIN_CHARGE_WH:
            continue
        held[i] = True
        new, new_levels = _cost(hours, add, energy, floor, top, eta, held)
        if (cost - new) / (kept * eta / 1000) >= spread - 1e-9:
            cost, levels = new, new_levels
        else:
            held[i] = False
    return held


@dataclass(slots=True)
class Device:
    """A switched device as the allocation sees it."""

    key: str
    need_w: float
    draw_w: float  # what it takes now while the Energy Center has it on, else 0
    on: bool  # switched on by the Energy Center
    before_car: bool


@dataclass(slots=True)
class Car:
    """The car as the allocation sees it: it takes solar power when it charges by the sun."""

    by_sun: bool = False  # its mode follows the sun
    w: float = 0.0
    wants: bool = False  # plugged in and not at its goal
    min_w: float = 0.0
    max_w: float = 0.0


def allocate(export_w: float, discharge_w: float, devices: list[Device], car: Car | list[Car]) -> dict[str, bool]:
    """Which devices should run: the surplus in order of priority.

    The pool is what the house would export with neither the devices of the Energy Center nor a
    sun-following car taking any: export (negative: import), less what the battery gives, plus
    what those take now. Devices before the car come first, then the cars (several wallboxes: in
    their order), then the others.
    """
    cars = car if isinstance(car, list) else [car]
    pool = export_w - discharge_w + sum(d.draw_w for d in devices if d.on) + sum(c.w for c in cars if c.by_sun)
    want: dict[str, bool] = {}

    def take(d: Device) -> None:
        nonlocal pool
        want[d.key] = pool >= d.need_w - (KEEP_TOL_W if d.on else 0.0)
        if want[d.key]:
            pool -= d.need_w

    for d in devices:
        if d.before_car:
            take(d)
    for c in cars:
        if not c.by_sun:
            continue
        if c.wants:
            pool -= min(c.max_w, pool) if pool >= c.min_w - KEEP_TOL_W else 0.0
        else:
            pool -= c.w
    for d in devices:
        if not d.before_car:
            take(d)
    return want
