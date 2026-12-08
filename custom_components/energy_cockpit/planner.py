"""Car charging plan and home battery outlook. Pure Python, unit-tested.

Everything here is an estimate from the current state plus the hourly forecast of the
timeline (see history.py). Charging losses and battery power limits are ignored on purpose:
the panel says so, and the numbers stay easy to follow.
"""

from __future__ import annotations

from dataclasses import dataclass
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
) -> dict[str, Any]:
    """How far to the target, how long at full power, and whether the sun could do it."""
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
    need = max(0.0, (target - soc) / 100 * capacity_kwh)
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
    soc: float, capacity_kwh: float, reserve: float, hours: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    """Hour by hour: surplus charges, deficit discharges down to the reserve.

    ``hours`` holds (pv_w, load_w). Returns (soc after the hour in %, battery power in W),
    power positive while discharging into the house, like the model's sign convention.
    """
    cap = capacity_kwh * 1000
    energy = max(0.0, min(cap, soc / 100 * cap))
    floor = max(0.0, min(cap, reserve / 100 * cap))
    out: list[tuple[float, float]] = []
    for pv, load in hours:
        surplus = pv - load
        if surplus > 0:
            charge = min(surplus, cap - energy)
            energy += charge
            flow = -charge
        else:
            discharge = min(-surplus, max(0.0, energy - floor))
            energy -= discharge
            flow = discharge
        out.append((energy / cap * 100, flow))
    return out


def hours_until_reserve(soc: float | None, capacity_kwh: float | None, reserve: float, discharge_w: float) -> float | None:
    """At the current discharge rate, how long until the reserve is reached."""
    if soc is None or not capacity_kwh or discharge_w <= CHARGING_THRESHOLD_W:
        return None
    usable_wh = max(0.0, (soc - reserve) / 100 * capacity_kwh * 1000)
    return round(usable_wh / discharge_w, 1)
