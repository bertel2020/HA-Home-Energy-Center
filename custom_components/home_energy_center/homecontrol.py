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
