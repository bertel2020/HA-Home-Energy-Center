"""Quarter-hour prices: reading them, and the car's plan on them."""

from datetime import UTC, datetime, timedelta
import random

from homeassistant.core import State

from custom_components.home_energy_center.planner import MIN_SLOT_KWH, charge_schedule, slots_from_hours
from custom_components.home_energy_center.prices import quarter_prices

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _sensor(prices: list[float], state: float, start: datetime = NOW) -> State:
    data = [{"start_time": (start + timedelta(minutes=15 * i)).isoformat(), "price_per_kwh": p} for i, p in enumerate(prices)]
    return State("sensor.price", str(state), {"data": data, "unit_of_measurement": "ct/kWh"})


def test_quarter_prices_only_for_whole_hours_that_differ_in_the_unit_of_the_state() -> None:
    # listed in EUR, the state in ct: scaled; the second hour is flat, the third has only two quarters
    got = quarter_prices(_sensor([0.10, 0.20, 0.30, 0.40, 0.25, 0.25, 0.25, 0.25, 0.1, 0.2], 10.0), NOW)
    assert list(got) == [NOW]
    assert [round(v, 2) for v in got[NOW]] == [10, 20, 30, 40]


def _hours(quarters: list[list[float]], surplus: float = 0.0) -> list[dict]:
    return [{"kind": "forecast", "t": (NOW + timedelta(hours=i)).isoformat(), "day": "2026-12-10", "hour": 12 + i,
             "surplus": surplus, "price": sum(q) / 4, "quarters": q} for i, q in enumerate(quarters)]


def _plan(hours: list[dict], need: float, strategy: str = "cheap", deadline_h: float | None = None) -> dict:
    deadline = NOW + timedelta(hours=deadline_h or len(hours))
    slots = slots_from_hours(hours, NOW, 0.0, 0.3, deadline)
    return charge_schedule(slots=slots, need_kwh=need, max_kw=11.0, min_pv_kw=1.4, feed_in=0.08, strategy=strategy)


def _runs(plan: dict) -> list[tuple[bool, int]]:
    out: list[tuple[bool, int]] = []
    for s in plan["slots"]:
        on = s["kwh"] > MIN_SLOT_KWH
        if out and out[-1][0] == on:
            out[-1] = (on, out[-1][1] + 1)
        else:
            out.append((on, 1))
    return out


def test_the_cheap_half_hour_is_taken_not_the_single_cheapest_quarter() -> None:
    plan = _plan(_hours([[0.30, 0.01, 0.30, 0.30], [0.10, 0.10, 0.30, 0.30]]), 5.5)
    assert plan["quarters"] is True and len(plan["slots"]) == 8
    assert [s["kwh"] > 0 for s in plan["slots"]] == [False, False, False, False, True, True, False, False]
    assert plan["last_end"] == (NOW + timedelta(hours=1, minutes=30)).isoformat()


def test_hourly_prices_stay_hourly_slots() -> None:
    hours = _hours([[0.3] * 4])
    del hours[0]["quarters"]
    plan = _plan(hours, 5.0)
    assert plan["quarters"] is False and len(plan["slots"]) == 1


def test_charges_and_pauses_last_half_an_hour_and_the_energy_adds_up() -> None:
    rng = random.Random(1)
    short_charges = short_pauses = 0
    for _ in range(400):
        n = rng.randint(2, 14)
        hours = _hours([[rng.uniform(0.05, 0.4) for _ in range(4)] for _ in range(n)])
        need = rng.uniform(3.0, 11.0 * n * 0.8)
        plan = _plan(hours, need)
        assert plan["feasible"] and abs(plan["grid_kwh"] - need) < 0.02
        runs = _runs(plan)
        short_charges += sum(1 for on, k in runs if on and k < 2)
        short_pauses += sum(1 for i, (on, k) in enumerate(runs) if not on and k < 2 and 0 < i < len(runs) - 1)
    assert short_charges == 0
    assert short_pauses <= 20, short_pauses
