"""Car charging plan and home battery outlook. Pure Python, unit-tested.

Everything here is an estimate from the current state plus the hourly forecast of the
timeline (see history.py). Charging losses come in as one share
(learned from the car's readings, see carstate.Efficiency); battery power limits are ignored.
"""

from __future__ import annotations

import re

from dataclasses import dataclass, replace
import math
from datetime import datetime, timedelta
from typing import Any

CHARGING_THRESHOLD_W = 100.0


def range_km(soc: float | None, capacity_kwh: float | None, consumption: float | None) -> int | None:
    """Range for a charge level, from capacity and consumption per 100 km."""
    if soc is None or not capacity_kwh or not consumption:
        return None
    return round(soc / 100 * capacity_kwh / consumption * 100)


@dataclass(slots=True)
class SurplusHour:
    """One forecast hour: start (ISO), when it is ({"day": "today"|"tomorrow", "hour": h}) and expected PV surplus in W.

    The panel turns `when` into text in the user's language."""

    t: str
    when: dict[str, Any]
    surplus_w: float


def ev_plan(
    *,
    soc: float | None,
    target: float | None,
    capacity_kwh: float | None,
    max_kw: float,
    min_pv_kw: float,
    price_eur_kwh: float | None,
    charging_w: float | None,
    connected: bool | None,
    consumption: float | None,
    forecast: list[SurplusHour],
    efficiency: float = 1.0,
) -> dict[str, Any]:
    """How far to the target, how long at full power, and whether the sun could do it.

    ``efficiency``: share of the wallbox's energy that ends up in the battery; the need is what
    the wallbox has to give.
    """
    charging = (charging_w or 0.0) > CHARGING_THRESHOLD_W
    state = "charging" if charging else "plugged" if connected else "unplugged" if connected is False else "unknown"
    plan: dict[str, Any] = {
        "state": state,
        "soc": soc,
        "target": target,
        "km_now": range_km(soc, capacity_kwh, consumption),
        "km_target": range_km(target, capacity_kwh, consumption),
    }
    if soc is None or target is None or not capacity_kwh:
        plan["known"] = False
        return plan
    # Half a percent below counts as reached, as the schedule sees it (levels come in whole percent).
    need = max(0.0, (target - soc) / 100 * capacity_kwh / max(0.5, efficiency)) if soc < target - 0.5 else 0.0
    rate_kw = (charging_w or 0.0) / 1000 if charging else max_kw
    plan.update(
        known=True,
        need_kwh=round(need, 1),
        done=need <= 0.05,
        rate_kw=round(rate_kw, 2),
        minutes=round(need / rate_kw * 60) if need > 0 and rate_kw > 0 else 0,
        cost_eur=round(need * price_eur_kwh, 2) if price_eur_kwh is not None else None,
    )
    # Hours where the forecast surplus reaches the wallbox minimum; the car takes at most max_kw.
    slots = [h for h in forecast if h.surplus_w >= min_pv_kw * 1000]
    pv_kwh = sum(min(h.surplus_w, max_kw * 1000) for h in slots) / 1000
    plan.update(
        pv_hours=len(slots),
        pv_first=slots[0].when if slots else None,
        pv_kwh=round(pv_kwh, 1),
        pv_covers=need > 0 and pv_kwh >= need,
    )
    return plan


def simulate_battery(
    soc: float, capacity_kwh: float, reserve: float, hours: list[tuple[float, float]],
    max_discharge_w: float | None = None, efficiency: float = 1.0, max_charge_w: list[float] | None = None,
    top: float = 100.0, car_w: list[float] | None = None, first_until: float | None = None,
    car_out: list[float] | None = None, avail_out: list[float] | None = None,
    car_grid_w: list[float] | None = None, car_help_from: float | None = None, car_cover_out: list[float] | None = None,
    held: list[bool] | None = None, grid_w: list[float] | None = None, grid_out: list[float] | None = None,
    charge_only: list[bool] | None = None,
) -> list[tuple[float, float]]:
    """Hour by hour: surplus charges, deficit discharges down to the reserve.

    ``hours`` holds (pv_w, load_w). Returns (soc after the hour in %, battery power in W),
    power positive while discharging into the house, like the model's sign convention.
    The power is what flows at the house side; a deficit above ``max_discharge_w`` (e.g. a
    balcony battery's 800 W output limit) is left to the grid. ``efficiency`` is the round trip
    (0 to 1), split evenly between charging and discharging. ``max_charge_w``: the most it can
    charge with in each hour, such as a balcony storage that only its own modules fill. ``top``: its
    charge limit in %.

    ``car_w``: the sun the car's plan takes in each hour. The car comes first, unless ``first_until``
    (a charge level in %): below it the battery charges first and the car gets what it leaves.
    ``car_out`` receives what the car took per hour, ``avail_out`` the sun left for the car
    (before it takes any), as the car's plan should see it. ``car_grid_w``: what the car's plan
    takes from the grid in each hour; the battery gives to it (within its limit) only from
    ``car_help_from`` (%, None: never), ``car_cover_out`` receives what it gave.

    ``held``: the hours its discharge lock keeps what it has (for dearer hours later); it gives nothing
    then, to the house nor the car. ``grid_w``: what it charges from the grid in each hour (W, grid
    side); it does not discharge in such an hour either. ``grid_out`` receives what it took from the grid.
    ``charge_only``: the hours a storage with its own modules takes all they make (``max_charge_w``)
    and gives nothing from what it holds, whatever the house takes.
    """
    eta = math.sqrt(min(1.0, max(0.05, efficiency)))
    limit = max_discharge_w if max_discharge_w and max_discharge_w > 0 else math.inf
    cap = capacity_kwh * 1000
    energy = max(0.0, min(cap, soc / 100 * cap))
    floor = max(0.0, min(cap, reserve / 100 * cap))
    full = max(0.0, min(cap, top / 100 * cap))
    out: list[tuple[float, float]] = []
    for i, (pv, load) in enumerate(hours):
        surplus = pv - load
        want = car_w[i] if car_w else 0.0
        car, began = 0.0, energy
        from_grid = min(grid_w[i], max(0.0, full - energy) / eta) if grid_w and grid_w[i] > 0 else 0.0
        energy += from_grid * eta
        kept = from_grid > 0 or bool(held and held[i])
        if charge_only and charge_only[i]:
            charge = min(pv, max(0.0, full - energy) / eta, max_charge_w[i] if max_charge_w else math.inf)
            energy += charge * eta
            flow = -charge - from_grid
            avail = max(0.0, surplus - charge)
            car = min(want, avail)
            kept = True
        elif surplus > 0:
            most = min(max(0.0, full - energy) / eta, max_charge_w[i] if max_charge_w else math.inf)
            if first_until is not None and energy < first_until / 100 * cap:
                charge = min(surplus, most)
                avail = surplus - charge
                car = min(want, avail)
            else:
                avail = surplus
                car = min(want, surplus)
                charge = min(surplus - car, most)
            energy += charge * eta
            flow = -charge - from_grid
        else:
            discharge = 0.0 if kept else min(-surplus, limit, max(0.0, energy - floor) * eta)
            energy -= discharge / eta
            flow = discharge - from_grid
            avail = 0.0
        need = car_grid_w[i] if car_grid_w else 0.0
        cover = 0.0
        if need > 0 and surplus <= 0 and not kept and car_help_from is not None and began >= car_help_from / 100 * cap:
            cover = min(need, limit - flow, max(0.0, energy - floor) * eta)
            energy -= cover / eta
            flow += cover
        if car_cover_out is not None:
            car_cover_out.append(cover)
        if grid_out is not None:
            grid_out.append(from_grid)
        if car_out is not None:
            car_out.append(car)
        if avail_out is not None:
            avail_out.append(avail)
        out.append((energy / cap * 100, flow))
    return out


@dataclass(slots=True)
class Store:
    """One storage of several in the forecast; the fields as the arguments of ``simulate_battery``."""

    soc: float
    capacity_kwh: float
    reserve: float
    max_discharge_w: float | None = None
    efficiency: float = 1.0
    max_charge_w: list[float] | None = None
    top: float = 100.0
    held: list[bool] | None = None
    grid_w: list[float] | None = None
    charge_only: list[bool] | None = None


def split(total: float, weights: list[float], caps: list[float]) -> list[float]:
    """``total`` shared out in proportion to ``weights``, nobody above its cap; what a full one leaves
    goes to the others. Those without weight get something only once the rest is at its caps."""
    out = [0.0] * len(caps)
    left = max(0.0, total)
    for rank in (True, False):
        open_ = [i for i, c in enumerate(caps) if c > 0 and (weights[i] > 0) is rank]
        while left > 1e-9 and open_:
            parts = {i: weights[i] if rank else 1.0 for i in open_}
            whole = sum(parts.values())
            over = [i for i in open_ if left * parts[i] / whole >= caps[i]]
            if not over:
                for i in open_:
                    out[i] = left * parts[i] / whole
                return out
            for i in over:
                out[i] = caps[i]
            left -= sum(caps[i] for i in over)
            open_ = [i for i in open_ if i not in over]
    return out


def simulate_pool(
    stores: list[Store], hours: list[tuple[float, float]], *,
    car_w: list[float] | None = None, first_until: float | None = None,
    car_out: list[float] | None = None, avail_out: list[float] | None = None,
    car_grid_w: list[float] | None = None, car_help_from: float | None = None,
    grid_out: list[list[float]] | None = None,
) -> list[list[tuple[float, float]]]:
    """``simulate_battery`` for several storages side by side: the surplus goes to them by the room
    each has left, a deficit comes from them by what each holds above its reserve. Per storage the same
    list as there; ``grid_out`` receives one list per storage. With one storage both say the same."""
    etas = [math.sqrt(min(1.0, max(0.05, s.efficiency))) for s in stores]
    limits = [s.max_discharge_w if s.max_discharge_w and s.max_discharge_w > 0 else math.inf for s in stores]
    caps = [s.capacity_kwh * 1000 for s in stores]
    level = lambda i, pct: max(0.0, min(caps[i], pct / 100 * caps[i]))  # noqa: E731
    energy = [level(i, s.soc) for i, s in enumerate(stores)]
    floor = [level(i, s.reserve) for i, s in enumerate(stores)]
    full = [level(i, s.top) for i, s in enumerate(stores)]
    n = range(len(stores))
    out: list[list[tuple[float, float]]] = [[] for _ in n]
    if grid_out is not None:
        grid_out[:] = [[] for _ in n]
    for h, (pv, load) in enumerate(hours):
        began = list(energy)
        flow = [0.0] * len(stores)
        kept = [bool(s.held and s.held[h]) for s in stores]
        surplus, own_left = pv - load, pv
        for i, s in enumerate(stores):
            bought = min(s.grid_w[h], max(0.0, full[i] - energy[i]) / etas[i]) if s.grid_w and s.grid_w[h] > 0 else 0.0
            energy[i] += bought * etas[i]
            flow[i] -= bought
            kept[i] = kept[i] or bought > 0
            if grid_out is not None:
                grid_out[i].append(bought)
        most = [min(max(0.0, full[i] - energy[i]) / etas[i], s.max_charge_w[h] if s.max_charge_w else math.inf) for i, s in enumerate(stores)]
        only = [bool(s.charge_only and s.charge_only[h]) for s in stores]
        for i in n:
            if only[i]:
                charge = min(own_left, most[i])
                own_left -= charge
                surplus -= charge
                energy[i] += charge * etas[i]
                flow[i] -= charge
                kept[i], most[i] = True, 0.0
        want = car_w[h] if car_w else 0.0
        car = avail = 0.0
        if surplus > 0:
            room = [max(0.0, full[i] - energy[i]) for i in n]
            early = [first_until is not None and energy[i] < first_until / 100 * caps[i] for i in n]
            got = split(surplus, room, [m if e else 0.0 for m, e in zip(most, early)])
            avail = max(0.0, surplus - sum(got))
            car = min(want, avail)
            rest = split(avail - car, room, [0.0 if e else m for m, e in zip(most, early)])
            for i in n:
                energy[i] += (got[i] + rest[i]) * etas[i]
                flow[i] -= got[i] + rest[i]
        elif surplus < 0:
            stock = [0.0 if kept[i] else max(0.0, energy[i] - floor[i]) for i in n]
            for i, w in enumerate(split(-surplus, stock, [min(limits[i], stock[i] * etas[i]) for i in n])):
                energy[i] -= w / etas[i]
                flow[i] += w
        need = car_grid_w[h] if car_grid_w else 0.0
        if need > 0 and surplus <= 0 and car_help_from is not None:
            stock = [max(0.0, energy[i] - floor[i]) if not kept[i] and began[i] >= car_help_from / 100 * caps[i] else 0.0 for i in n]
            for i, w in enumerate(split(need, stock, [min(limits[i] - flow[i], stock[i] * etas[i]) for i in n])):
                energy[i] -= w / etas[i]
                flow[i] += w
        if car_out is not None:
            car_out.append(car)
        if avail_out is not None:
            avail_out.append(avail)
        for i in n:
            out[i].append((energy[i] / caps[i] * 100, flow[i]))
    return out


def hours_until_reserve(soc: float | None, capacity_kwh: float | None, reserve: float, discharge_w: float) -> float | None:
    """At the current discharge rate, how long until the reserve is reached."""
    if soc is None or not capacity_kwh or discharge_w <= CHARGING_THRESHOLD_W:
        return None
    usable_wh = max(0.0, (soc - reserve) / 100 * capacity_kwh * 1000)
    return round(usable_wh / discharge_w, 1)


# ---------------------------------------------------------------- charging schedule

# Less than this is rounding noise, not a charging hour.
MIN_SLOT_KWH = 0.05


@dataclass(slots=True)
class Slot:
    """One hour (or the rest of the current hour) the car could charge in."""

    t: datetime
    day: str
    hour: int
    frac: float  # share of the hour that is left, 1.0 for a full hour
    surplus_w: float  # spare solar power, before the car
    price: float  # EUR/kWh from the grid
    end: datetime | None = None  # end of the hour or quarter hour it stands for

    @property
    def noise(self) -> float:
        """What counts as nothing in this slot, in kWh. It shrinks with the time left: in the last
        seconds of an hour hardly any energy fits in, and that must not read as "off"."""
        length = (self.end - self.t).total_seconds() / 3600 if self.end is not None else 1.0
        return MIN_SLOT_KWH * min(1.0, self.frac / length)


# With quarter-hour prices a charge and a pause last at least this many quarters.
MIN_RUN_QUARTERS = 2


def slots_from_hours(
    hours: list[dict[str, Any]], now: datetime, live_surplus_w: float | None, fallback_price: float, deadline: datetime,
) -> list[Slot]:
    """Slots from the current hour up to the deadline, out of the timeline's hour entries.

    The current hour is cut to its remaining part and uses the live surplus. Forecast hours
    without a forecast (no "surplus" key) count as no sun; a missing price falls back to the
    current one. The hour of the deadline counts up to the deadline. An hour with quarter-hour
    prices gives four slots, and then every hour does, so all slots are equally long.
    """
    out: list[Slot] = []
    ahead = [h for h in hours if h.get("kind") in ("now", "forecast")]
    parts = 4 if any(h.get("quarters") for h in ahead if datetime.fromisoformat(h["t"]) < deadline) else 1
    length = timedelta(hours=1) / parts
    for h in ahead:
        hour_start = datetime.fromisoformat(h["t"])
        for i in range(parts):
            t = hour_start + i * length
            end = t + length
            if t >= deadline or end <= now:
                continue
            frac = min(1.0 / parts, max(0.0, (min(end, deadline) - max(t, now)).total_seconds() / 3600))
            if h["kind"] == "now":
                surplus = live_surplus_w or 0.0
            else:
                surplus = h.get("surplus") or 0.0
            price = h["quarters"][i] if h.get("quarters") else h.get("price")
            out.append(Slot(t, h["day"], h["hour"], frac, surplus, fallback_price if price is None else price, end))
    return out


def cautious_slots(slots: list[Slot], share: float) -> list[Slot]:
    """The slots with only ``share`` of the forecast sun; the hour going on keeps what it measures."""
    return [sl if i == 0 else replace(sl, surplus_w=sl.surplus_w * share) for i, sl in enumerate(slots)]


def sun_at_risk(plan: dict[str, Any], max_kw: float, slots: list[Slot], share: float) -> float:
    """kWh of planned sun that may not come and could not be made up afterwards: 0 when it could.

    The plan is worked out again every hour, so sun that stays away can still be replaced from
    the grid in the hours after it. Only what does not fit into those hours is at risk: then
    the departure is tight, and the plan should not count on all the sun.
    """
    rows = plan.get("slots") or []
    used = [i for i, r in enumerate(rows) if i > 0 and r.get("pv_kwh", 0) > MIN_SLOT_KWH]
    if not used:
        return 0.0
    risk = sum(r["pv_kwh"] for r in rows[1:]) * (1 - share)
    last = used[-1]
    room = sum(max(0.0, max_kw * sl.frac - r["kwh"]) for sl, r in zip(slots[last + 1:], rows[last + 1:]))
    return round(max(0.0, risk - room), 2)


def _used(p: dict[str, float], noise: float) -> bool:
    return p["pv"] + p["grid"] > noise


def _fill_runs(
    order: list[tuple[float, int, str, float]], per: list[dict[str, float]], need: float,
    value: dict[tuple[int, str], float], rank: dict[tuple[int, str], int], noise: list[float],
) -> tuple[list[dict[str, float]], float]:
    """Like the plain fill, but a new charge starts with two quarter hours at once.

    Each step takes the best of: more in or right beside a quarter that charges already, or
    two idle neighbours together at their mean value.
    """
    left = need
    while left > 1e-9:
        free = [b for b in order if b[3] - per[b[1]][b[2]] > 1e-9]
        if not free:
            break
        best_of: dict[int, tuple[float, int, str, float]] = {}
        for b in free:
            best_of.setdefault(b[1], b)
        on = [_used(p, n) for p, n in zip(per, noise)]
        moves: list[tuple[float, float, list[tuple[float, int, str, float]]]] = []
        for b in free:
            if any(on[max(0, b[1] - 1):b[1] + 2]):
                moves.append((value[b[1], b[2]], rank[b[1], b[2]], [b]))
        for i, a in best_of.items():
            c = best_of.get(i + 1)
            if c is not None and not any(on[max(0, i - 1):i + 3]):
                pair = [a, c]
                moves.append((sum(value[x[1], x[2]] for x in pair) / 2, sum(rank[x[1], x[2]] for x in pair) / 2, pair))
        if not moves:  # a single slot with nothing beside it
            moves = [(value[b[1], b[2]], rank[b[1], b[2]], [b]) for b in free]
        chosen = min(moves, key=lambda m: (m[0], m[1]))[2]
        room = [b[3] - per[b[1]][b[2]] for b in chosen]
        take = min(left, sum(room))
        if len(chosen) == 2:  # both get a part, also when little is left
            second = min(room[1], take / 2)
            first = min(room[0], take - second)
            parts = [first, take - first]
        else:
            parts = [take]
        for b, kwh in zip(chosen, parts):
            per[b[1]][b[2]] += kwh
        left -= take
    return per, max(0.0, left)


def _close_gaps(per: list[dict[str, float]], value: dict[tuple[int, str], float], caps: list[float], noise: list[float]) -> None:
    """A pause of one quarter hour between two charges: shift one of them into it.

    The quarter at the far end of the charge before or after moves into the gap, the worse of the
    two; only grid energy can move, as the sun comes when it comes.
    """
    for gap in range(1, len(per) - 1):
        on = [_used(p, n) for p, n in zip(per, noise)]
        if on[gap] or not (on[gap - 1] and on[gap + 1]):
            continue
        ends = []
        for step in (-1, 1):
            i = gap + step
            while 0 <= i + step < len(per) and on[i + step]:
                i += step
            if per[i]["pv"] <= noise[i] and per[i]["grid"] <= caps[gap] + 1e-9:
                ends.append((value.get((i, "grid"), 0.0), i))
        if ends:
            i = max(ends)[1]
            per[gap]["grid"] += per[i]["grid"]
            per[i]["grid"] = 0.0


STRATEGIES = ("cheap", "sun", "now")
GREEN = "green"  # only with a CO2 sensor


def charge_schedule(
    *, slots: list[Slot], need_kwh: float, max_kw: float, min_pv_kw: float, feed_in: float,
    min_kwh: float = 0.0, strategy: str = "cheap", gentle: bool = False,
    co2: list[float | None] | None = None, co2_grams: bool = False, dynamic: bool = True,
) -> dict[str, Any]:
    """The way to get ``need_kwh`` into the car within the slots, by strategy.

    Every slot offers two blocks of energy: what spare solar covers (it costs the feed-in it
    would have earned, and only when the surplus reaches the wallbox minimum) and the rest of
    the wallbox capacity from the grid at that hour's price.

    The first ``min_kwh`` (up to the minimum charge level) always go in right away. The rest:
    - "cheap": the cheapest blocks first, which is optimal here. On equal prices earlier wins,
      so the car is ready sooner and a changed forecast hurts less, unless ``gentle``: then
      later wins, so a high charge level is reached just before leaving, not hours ahead.
    - "sun": all the sun there is first, the grid only for what is still missing, as late as
      possible, so a better forecast can still replace it. When no hour has sun the wallbox can
      use, there is nothing to wait for: the grid goes into the cheapest hours, as with "cheap",
      with a ``dynamic`` tariff only (a fixed one's hourly means are no prices to chase).
    - "now": as early as possible, the sun first within an hour.
    - "green": the sun first, then the hours with the cleanest grid power (``co2`` per slot,
      lower is cleaner; an hour without a value counts as the mean of the others).
    With quarter-hour slots every charge and every pause lasts MIN_RUN_QUARTERS where it can.
    With ``co2_grams`` (g/kWh) the plan says how much CO2 its grid power brings.
    Returns per-slot energy plus the cost against charging right away.
    """
    blocks: list[tuple[float, int, str, float]] = []  # cost, slot index, kind, capacity kWh
    for i, sl in enumerate(slots):
        cap = max_kw * sl.frac
        pv = min(sl.surplus_w / 1000 * sl.frac, cap) if sl.surplus_w >= min_pv_kw * 1000 else 0.0
        if pv > sl.noise:
            blocks.append((feed_in, i, "pv", pv))
        if cap - pv > sl.noise:
            blocks.append((sl.price, i, "grid", cap - pv))

    def fill(order: list[tuple[float, int, str, float]], per: list[dict[str, float]] | None = None,
             need: float = need_kwh) -> tuple[list[dict[str, float]], float]:
        per = per or [{"pv": 0.0, "grid": 0.0} for _ in slots]
        left = need
        for _cost, i, kind, cap in order:
            if left <= 0:
                break
            take = min(cap - per[i][kind], left)
            if take <= 0:
                continue
            per[i][kind] += take
            left -= take
        return per, max(0.0, left)

    def cost_of(per: list[dict[str, float]]) -> float:
        return sum(p["pv"] * feed_in + p["grid"] * sl.price for p, sl in zip(per, slots))

    early = sorted(blocks, key=lambda b: (b[1], b[2] != "pv"))
    known = [v for v in co2 or [] if v is not None]
    dirt = [sum(known) / len(known) if v is None else v for v in co2] if known and co2 else None
    # "sun" without any usable sun has nothing to wait for and charges like "cheap".
    by_price = strategy == "cheap" or (strategy == "sun" and dynamic and not any(b[2] == "pv" for b in blocks))
    if strategy == "now":
        order = early
    elif strategy == "sun" and not by_price:
        order = sorted(blocks, key=lambda b: (b[2] != "pv", b[1] if b[2] == "pv" else -b[1]))
    elif strategy == GREEN and dirt:
        order = sorted(blocks, key=lambda b: (0.0 if b[2] == "pv" else dirt[b[1]] + 1.0, -b[1] if gentle else b[1]))
    else:
        order = sorted(blocks, key=lambda b: (b[0], -b[1] if gentle else b[1], b[2] != "pv"))
    first = min(max(0.0, min_kwh), need_kwh)
    per, short_min = fill(early, need=first)
    quarters = bool(slots) and slots[0].end is not None and slots[0].end - slots[0].t < timedelta(hours=1)
    if quarters and strategy != "now":
        rank = {(b[1], b[2]): n for n, b in enumerate(order)}
        if by_price:
            value = {(b[1], b[2]): b[0] for b in blocks}
        elif strategy == GREEN and dirt:
            value = {(b[1], b[2]): 0.0 if b[2] == "pv" else dirt[b[1]] + 1.0 for b in blocks}
        else:
            value = {k: float(n) for k, n in rank.items()}
        per, short = _fill_runs(order, per, need_kwh - first + short_min, value, rank, [sl.noise for sl in slots])
        _close_gaps(per, value, [max_kw * sl.frac for sl in slots], [sl.noise for sl in slots])
    else:
        per, short = fill(order, per, need_kwh - first + short_min)
    # Reference: charge as early as possible, solar first within an hour.
    asap, _ = fill(early)
    out_slots: list[dict[str, Any]] = []
    for p, sl in zip(per, slots):
        kwh = p["pv"] + p["grid"]
        mode = "now" if p["grid"] > sl.noise else "pv" if p["pv"] > sl.noise else "off"
        out_slots.append({
            "t": sl.t.isoformat(), "day": sl.day, "hour": sl.hour, "kwh": round(kwh, 2), "pv_kwh": round(p["pv"], 2),
            "grid_kwh": round(p["grid"], 2), "price": round(sl.price, 4), "surplus": round(sl.surplus_w), "mode": mode,
            "end": (sl.end or sl.t + timedelta(hours=1)).isoformat(),
        })
    used = [s for s in out_slots if s["mode"] != "off"]
    cost, cost_asap = cost_of(per), cost_of(asap)
    pv_kwh = sum(p["pv"] for p in per)
    grid_kwh = sum(p["grid"] for p in per)
    return {
        "slots": out_slots,
        "need_kwh": round(need_kwh, 2),
        "min_kwh": round(first, 2),
        "strategy": strategy,
        "feasible": short <= MIN_SLOT_KWH,
        "short_kwh": round(short, 2),
        "cost_eur": round(cost, 2),
        "cost_asap_eur": round(cost_asap, 2),
        "saving_eur": round(max(0.0, cost_asap - cost), 2),
        "pv_kwh": round(pv_kwh, 2),
        "grid_kwh": round(grid_kwh, 2),
        "pv_share": round(pv_kwh / (pv_kwh + grid_kwh), 3) if pv_kwh + grid_kwh > 0 else 0.0,
        "co2_kg": round(sum(p["grid"] * v for p, v in zip(per, dirt)) / 1000, 1) if dirt and co2_grams else None,
        "first": used[0]["t"] if used else None,
        "last_end": used[-1]["end"] if used else None,
        "quarters": quarters,
    }


PLAN_SUMMARY = ("feasible", "short_kwh", "cost_eur", "saving_eur", "pv_kwh", "grid_kwh", "pv_share", "first", "last_end", "co2_kg")


def plan_summary(plan: dict[str, Any]) -> dict[str, Any]:
    """What a plan amounts to, without its slots: to compare the strategies side by side."""
    return {k: plan[k] for k in PLAN_SUMMARY}


def next_deadline(now: datetime, ready_by: str, tz: Any) -> datetime | None:
    """The next time of day "HH:MM" after ``now`` (local time zone), or None if it isn't a time."""
    try:
        hh, mm = (int(x) for x in ready_by.split(":"))
        cand = now.astimezone(tz).replace(hour=hh, minute=mm, second=0, microsecond=0)
    except (ValueError, AttributeError):
        return None
    if cand <= now:
        cand = (cand.replace(tzinfo=None) + timedelta(days=1)).replace(tzinfo=tz)
    return cand


WEEKDAYS = 7


# Extra consumption in the cold: heating and a cold battery. (°C, share on top), linear in between.
COLD_CURVE = ((-20.0, 0.65), (-10.0, 0.45), (0.0, 0.25), (15.0, 0.0))


def cold_factor(temp_c: float | None) -> float:
    """Share on top of the consumption at this outside temperature: 0 from 15 °C, 0.25 at 0 °C, 0.45 at -10 °C."""
    if temp_c is None:
        return 0.0
    pts = COLD_CURVE
    if temp_c <= pts[0][0]:
        return pts[0][1]
    for (t0, f0), (t1, f1) in zip(pts, pts[1:]):
        if temp_c <= t1:
            return f0 + (f1 - f0) * (temp_c - t0) / (t1 - t0)
    return 0.0


def to_celsius(value: float, unit: Any) -> float:
    """A temperature in °C, from °F too."""
    return (value - 32) * 5 / 9 if str(unit or "").replace(" ", "") in ("°F", "F") else value


def soc_for_km(km: float, capacity_kwh: float | None, consumption: float | None) -> float | None:
    """Charge level that gives ``km`` of range, from capacity and consumption per 100 km."""
    if not capacity_kwh or not consumption:
        return None
    return min(100.0, km * consumption / 100 / capacity_kwh * 100)


def next_appointment(now: datetime, week: list[Any] | None, days: dict[str, Any] | None, tz: Any,
                     calendar: list[dict[str, Any]] | None = None,
                     rest: tuple[datetime, datetime] | None = None) -> dict[str, Any] | None:
    """The next time the car has to be ready, from the weekly plan and the dates that differ from it.

    ``week`` holds one entry per weekday (Monday first), each None or {"t": "HH:MM", "goal", "unit"}.
    ``days`` maps a date ("YYYY-MM-DD", local) to an entry like the week's; such a date replaces the weekly
    entry of its day. An entry with "off" is no departure: a time and goal in it are only kept for later.
    ``calendar`` holds departures read from a calendar: {"at": datetime, "goal", "unit", "title"}; the
    earliest of all wins. ``rest``: nobody is at home between these times, the departures in between are left out.
    Returns {"at": datetime, "goal", "unit", "source"} with source "week", "once" or "calendar", or None.
    """
    local = now.astimezone(tz)
    days = days or {}
    resting = lambda at: rest is not None and rest[0] < at < rest[1]  # noqa: E731
    horizon = max(local.date(), rest[1].astimezone(tz).date() if rest else local.date()) + timedelta(days=WEEKDAYS)
    last = max([horizon] + [d for d in (_date(k) for k in days) if d])
    cands: list[dict[str, Any]] = []
    day = local.date()
    while day <= last:
        own = days.get(day.isoformat())
        if own is not None:
            entry, source = own, "once"
        else:
            entry = week[day.weekday()] if week and len(week) == WEEKDAYS and day <= horizon else None
            source = "week"
        day_ = day
        day += timedelta(days=1)
        if not entry or entry.get("off") or not entry.get("t"):
            continue
        try:
            hh, mm = (int(x) for x in entry["t"].split(":"))
        except (ValueError, AttributeError):
            continue
        at = datetime(day_.year, day_.month, day_.day, hh, mm, tzinfo=tz)
        if at > now and not resting(at):
            cands.append({"at": at, "goal": entry.get("goal"), "unit": entry.get("unit") or "%", "source": source})
            break  # days are in order: the first one ahead is the next
    for ev in calendar or []:
        if ev["at"] > now and not resting(ev["at"]):
            cands.append({"at": ev["at"], "goal": ev.get("goal"), "unit": ev.get("unit") or "%", "source": "calendar",
                          "title": ev.get("title")})
    return min(cands, key=lambda c: c["at"]) if cands else None


def resting_departures(now: datetime, week: list[Any] | None, days: dict[str, Any] | None, tz: Any,
                       calendar: list[dict[str, Any]] | None, rest: tuple[datetime, datetime]) -> tuple[int, datetime | None]:
    """How many departures rest between two times, and when the first one after them is."""
    n, t = 0, max(now, rest[0])
    while (a := next_appointment(t, week, days, tz, calendar)) and a["at"] < rest[1] and n < 400:
        n, t = n + 1, a["at"]
    after = next_appointment(rest[1] - timedelta(seconds=1), week, days, tz, calendar)
    return n, after["at"] if after else None


# A number with its separators ("80,5 %", "1.200 km", "312,4 km"), never the tail of a longer one.
GOAL_PCT = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)*)\s*%")
GOAL_KM = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)*)\s*km\b", re.IGNORECASE)
GOAL_KWH = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)*)\s*kwh\b", re.IGNORECASE)


def _number(text: str) -> float | None:
    """A written number: a comma is the decimal sign, a dot before three digits groups thousands."""
    if "," in text:
        text = text.replace(".", "").replace(",", ".", 1)
        if "," in text:
            return None
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return None


def calendar_departures(events: list[dict[str, Any]], tz: Any) -> list[dict[str, Any]]:
    """Departures from calendar events: every event with a time of day; a goal in its text ("80 %", "250 km", "15 kWh")."""
    out = []
    for e in events:
        start = e.get("start")
        if not isinstance(start, str) or "T" not in start:
            continue  # a whole-day event says nothing about the time to leave
        try:
            at = datetime.fromisoformat(start)
        except ValueError:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=tz)
        text = f"{e.get('summary') or ''} {e.get('description') or ''}"
        goal, unit = None, "%"
        pct = (m := GOAL_PCT.search(text)) and _number(m.group(1))
        km = (m := GOAL_KM.search(text)) and _number(m.group(1))
        kwh = (m := GOAL_KWH.search(text)) and _number(m.group(1))
        if pct and 0 < pct <= 100:
            goal = round(pct)
        elif km and 0 < km <= 5000:
            goal, unit = round(km), "km"
        elif kwh and 0 < kwh <= 200:
            goal, unit = round(kwh, 1), "kWh"
        out.append({"at": at, "goal": goal, "unit": unit, "title": (e.get("summary") or "")[:60]})
    return sorted(out, key=lambda d: d["at"])


def _date(key: str) -> Any:
    try:
        return datetime.strptime(key, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
