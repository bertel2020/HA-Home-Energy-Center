"""Balcony battery plan and setpoint (bank.py)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.home_energy_center.bank import (
    BankHour, Stepper, decide, full_level, plan_day, plan_rows, room_wh,
)

T0 = datetime(2026, 6, 20, 5, tzinfo=timezone.utc)
# A sunny June day of an east-facing balcony system, Wh per hour from 5:00 to 20:00.
JUNE = [20, 150, 380, 600, 760, 880, 900, 860, 790, 750, 600, 450, 300, 150, 40]


def day(values: list[float], share: float = 1.0, start: datetime = T0) -> list[BankHour]:
    return [BankHour(start + timedelta(hours=i), wh, wh * share) for i, wh in enumerate(values)]


def test_room_counts_the_charging_loss() -> None:
    assert room_wh(50, 2.0) == pytest.approx(1000)
    assert room_wh(50, 2.0, 0.81) == pytest.approx(1000 / 0.9)
    assert room_wh(100, 2.0) == 0


def test_charging_at_once_fills_by_noon_and_loses_the_peak() -> None:
    p = plan_day(day(JUNE), soc=5, capacity_kwh=3.2, out_max_w=800)
    # 3040 Wh of room: 20+150+380+600+760+880 = 2790, so full 250/900 into the 11:00 hour.
    assert p.naive_full_at == T0 + timedelta(hours=6, seconds=3600 * 250 / 900)
    # After that: 100 W above 800 for the rest of 11:00, then 60 Wh at 12:00.
    assert p.naive_clip_wh == pytest.approx(100 * 650 / 900 + 60, abs=0.1)


def test_plan_keeps_room_for_the_peak_and_is_full_later() -> None:
    hours = day(JUNE)
    p = plan_day(hours, soc=5, capacity_kwh=3.2, out_max_w=800)
    assert p.clip_wh == 0
    assert p.held
    assert p.full_at is not None and p.full_at > p.naive_full_at
    # Full at the latest one hour before the last sunny hour ends (19:00).
    assert p.full_at <= T0 + timedelta(hours=14)
    # Early morning goes to the house, not into the battery.
    assert p.charge_wh[0] == 0
    assert sum(p.charge_wh) == pytest.approx(room_wh(5, 3.2), abs=1)
    rows = plan_rows(hours, p)
    assert rows[6]["wh"] == 900 and rows[6]["charge"] >= 100


def test_cautious_forecast_starts_charging_earlier() -> None:
    sure = plan_day(day(JUNE), soc=5, capacity_kwh=3.2, out_max_w=800)
    shy = plan_day(day(JUNE, share=0.6), soc=5, capacity_kwh=3.2, out_max_w=800)
    first = lambda p: next(i for i, c in enumerate(p.charge_wh) if c > 0)  # noqa: E731
    assert first(shy) <= first(sure)
    assert shy.full_at is not None and shy.full_at <= sure.full_at


def test_no_peak_no_holding_back() -> None:
    winter = [50, 200, 400, 450, 380, 200, 60]
    p = plan_day(day(winter), soc=10, capacity_kwh=3.2, out_max_w=800)
    assert not p.held
    assert p.clip_wh == 0 and p.naive_clip_wh == 0


def test_no_peak_charges_at_once() -> None:
    """A December noon while the house exports: no hour above 800 W, so nothing is put off until later."""
    noon = datetime(2026, 12, 22, 11, tzinfo=timezone.utc)
    now = noon + timedelta(minutes=16)
    hours = day([676, 572, 381, 79, 1], share=0.8, start=noon)
    hours[0].frac = 44 / 60
    p = plan_day(hours, soc=72, capacity_kwh=3.2, out_max_w=800, efficiency=0.80672, now=now)
    assert not p.held and p.naive_clip_wh == 0
    assert p.full_at == p.naive_full_at
    assert p.charge_w_now(hours) is None  # all the sun, also what comes above the forecast
    for day_use in (False, True):
        sp = decide(pv_w=754, output_w=0, grid_w=-1045, ev_w=0, car_counts=False, soc=72, reserve=10, out_max_w=800,
                    charge_w=p.charge_w_now(hours), day_use=day_use)
        assert (sp.w, sp.why) == (0, "charge")


def test_peak_that_fits_anyway_needs_no_holding_back() -> None:
    # An hour above 800 W, but the battery is far from full by then: charging at once loses nothing.
    p = plan_day(day([400, 900, 500, 400, 300, 200, 200]), soc=5, capacity_kwh=3.2, out_max_w=800)
    assert p.naive_clip_wh == 0
    assert not p.held and p.charge_w_now(day([400])) is None


def test_plan_without_holding_charges_at_once_despite_a_peak() -> None:
    hours = day(JUNE)
    p = plan_day(hours, soc=5, capacity_kwh=3.2, out_max_w=800, hold=False)
    assert not p.held and p.charge_w_now(hours) is None
    assert p.full_at == p.naive_full_at and p.clip_wh == p.naive_clip_wh > 0


def test_forecast_too_small_charges_everything_at_once() -> None:
    p = plan_day(day([100, 300, 300]), soc=5, capacity_kwh=3.2, out_max_w=800)
    assert p.short_wh > 0
    assert p.charge_wh == [100, 300, 300]
    assert p.full_at is None


def test_full_battery_needs_no_charging() -> None:
    p = plan_day(day(JUNE), soc=100, capacity_kwh=3.2, out_max_w=800)
    assert sum(p.charge_wh) == 0
    assert p.full_at == T0
    # Full already: the hours above 800 lose their peak either way.
    assert p.clip_wh == p.naive_clip_wh > 0


def test_part_of_the_hour_left() -> None:
    hours = day(JUNE)
    hours[0] = BankHour(hours[0].t, 600, 600, frac=0.5)
    p = plan_day(hours, soc=80, capacity_kwh=3.2, out_max_w=800, now=hours[0].t + timedelta(minutes=30))
    assert p.charge_w_now(hours) is not None


# ---------------------------------------------------------------- setpoint

def test_no_sun_covers_the_house_without_the_car() -> None:
    sp = decide(pv_w=0, output_w=200, grid_w=2400, ev_w=2000, car_counts=False, soc=60, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (600, "night")
    sp = decide(pv_w=0, output_w=200, grid_w=2400, ev_w=2000, car_counts=True, soc=60, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (800, "night")


def test_no_sun_at_the_reserve_gives_nothing() -> None:
    sp = decide(pv_w=0, output_w=0, grid_w=300, ev_w=0, car_counts=False, soc=7, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (0, "reserve")


def test_full_gives_all_solar_power() -> None:
    sp = decide(pv_w=650, output_w=0, grid_w=-3000, ev_w=0, car_counts=False, soc=100, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (650, "full")
    sp = decide(pv_w=900, output_w=0, grid_w=-3000, ev_w=0, car_counts=False, soc=100, reserve=7, out_max_w=800, charge_w=None)
    assert sp.w == 800


def test_hold_gives_what_the_plan_does_not_charge() -> None:
    sp = decide(pv_w=500, output_w=0, grid_w=-2000, ev_w=0, car_counts=False, soc=30, reserve=7, out_max_w=800, charge_w=100)
    assert (sp.w, sp.why) == (400, "hold")
    sp = decide(pv_w=500, output_w=0, grid_w=-2000, ev_w=0, car_counts=False, soc=30, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (0, "charge")


def test_day_use_off_never_holds_back() -> None:
    kw = dict(pv_w=500, output_w=0, ev_w=0, car_counts=False, soc=30, reserve=7, out_max_w=800, charge_w=100, day_use=False)
    for grid in (-2000, 300, None):
        sp = decide(grid_w=grid, **kw)
        assert (sp.w, sp.why) == (0, "charge")


def test_direct_use_before_charging() -> None:
    # The house takes 300 W from the grid: the bank gives that instead of charging.
    sp = decide(pv_w=500, output_w=0, grid_w=300, ev_w=0, car_counts=False, soc=30, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (300, "direct")
    # More than the sun gives: the battery helps, down to the reserve.
    sp = decide(pv_w=200, output_w=0, grid_w=500, ev_w=0, car_counts=False, soc=30, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (500, "direct")
    sp = decide(pv_w=200, output_w=0, grid_w=500, ev_w=0, car_counts=False, soc=7, reserve=7, out_max_w=800, charge_w=None)
    assert (sp.w, sp.why) == (200, "direct")


def test_day_use_off_charges_first_until_sunset_or_full() -> None:
    kw = dict(pv_w=500, output_w=0, grid_w=300, ev_w=0, car_counts=False, reserve=7, out_max_w=800, charge_w=None, day_use=False)
    sp = decide(soc=30, **kw)
    assert (sp.w, sp.why) == (0, "charge")
    sp = decide(soc=30, sun_down=True, **kw)
    assert (sp.w, sp.why) == (300, "direct")
    sp = decide(soc=100, **kw)
    assert (sp.w, sp.why) == (500, "full")
    sp = decide(soc=100, **{**kw, "grid_w": 900})
    assert (sp.w, sp.why) == (800, "direct")


def test_day_use_off_keeps_the_battery_without_sun_by_day() -> None:
    kw = dict(pv_w=0, output_w=0, grid_w=300, ev_w=0, car_counts=False, reserve=7, out_max_w=800, charge_w=None, day_use=False)
    sp = decide(soc=30, **kw)
    assert (sp.w, sp.why) == (0, "keep")
    sp = decide(soc=30, sun_down=True, **kw)
    assert (sp.w, sp.why) == (300, "night")
    sp = decide(soc=100, **kw)
    assert (sp.w, sp.why) == (300, "night")
    sp = decide(soc=30, **{**kw, "day_use": True})
    assert (sp.w, sp.why) == (300, "night")


def test_without_a_charge_level_nothing() -> None:
    assert decide(pv_w=100, output_w=0, grid_w=0, ev_w=0, car_counts=False, soc=None, reserve=7, out_max_w=800, charge_w=None) is None


# ---------------------------------------------------------------- stepper

def test_stepper_waits_for_a_real_change() -> None:
    st = Stepper()
    assert st.want(0, 333, 800) == 330
    assert st.want(100, 360, 800) is None  # 30 W: too little
    assert st.want(100, 400, 800) == 400
    assert st.want(120, 500, 800) is None  # only 20 s later
    assert st.want(170, 500, 800) == 500
    assert st.want(400, 0, 800) == 0  # the edge goes out even as a small step
    assert st.want(500, 30, 800) is None
    assert st.want(600, 900, 800) == 800
    assert st.sent == 5


def test_control_and_let_go_options() -> None:
    from custom_components.home_energy_center.bank import control_option, let_go_option

    assert control_option(["manual", "smartmeter"]) == "manual"
    assert control_option(["Smart", "Benutzerdefiniert"]) == "Benutzerdefiniert"
    assert control_option(["auto"]) is None and control_option(None) is None
    opts = ["manual", "smartmeter"]
    assert let_go_option(None, "smartmeter", "manual", opts) == "smartmeter"
    assert let_go_option(None, "manual", "manual", opts) is None  # it was in manual already: leave it
    assert let_go_option("keep", "smartmeter", "manual", opts) is None
    assert let_go_option("smartmeter", None, "manual", opts) == "smartmeter"
    assert let_go_option("gone", "smartmeter", "manual", opts) == "smartmeter"


def test_watch_tells_own_values_from_foreign_ones() -> None:
    from custom_components.home_energy_center.bank import Watch

    w = Watch()
    # Nothing sent yet, mode never seen in manual: nothing is foreign.
    assert w.foreign(0, value=300, mode="smartmeter", control="manual") is None
    w.note_sent(0, 300)
    w.note_sent(100, 500)
    assert w.foreign(110, value=300, mode="manual", control="manual") is None  # an older own value, late over the cloud
    assert w.foreign(120, value=510, mode="manual", control="manual") is None  # within the tolerance
    assert w.foreign(130, value=0, mode="manual", control="manual") == "output"
    assert w.foreign(140, value=500, mode="smartmeter", control="manual") == "mode"
    w.note_mode_write()  # the Energy Center itself chose the mode: until it is seen, no complaint
    assert w.foreign(150, value=500, mode="smartmeter", control="manual") is None
    # Values sent long ago no longer count, and without a recent one there is nothing to compare.
    assert w.foreign(5000, value=0, mode="manual", control="manual") is None


def test_smooth_and_stepper_undo() -> None:
    from custom_components.home_energy_center.bank import Smooth, Stepper

    s = Smooth(window_s=120)
    assert s.add(0, 100) == 100 and s.add(60, 300) == 200
    assert s.add(150, None) == 200  # nothing new: the mean stays
    assert s.add(170, 500) == 400  # the first one is older than two minutes
    s.clear()
    assert s.mean() is None

    st = Stepper()
    assert st.want(0, 300, 800) == 300 and st.sent == 1
    st.undo(None, 0)
    assert st.last is None and st.sent == 0
    assert st.want(1, 300, 800) == 300


def test_charge_limit_below_100() -> None:
    """A bank set to stop at 80 % is full at 79 %: it then gives all its sun, and the plan fills only up to 80 %."""
    assert full_level(None) == 99 and full_level(100) == 99 and full_level(80) == 79
    assert room_wh(50, 2.0, top=80) == pytest.approx(600)
    assert room_wh(85, 2.0, top=80) == 0
    sp = decide(pv_w=650, output_w=0, grid_w=-3000, ev_w=0, car_counts=False, soc=79.5, reserve=7, out_max_w=800,
                charge_w=None, full_soc=full_level(80))
    assert sp.why == "full" and sp.w == 650
    sp = decide(pv_w=650, output_w=0, grid_w=-3000, ev_w=0, car_counts=False, soc=79.5, reserve=7, out_max_w=800, charge_w=None)
    assert sp.why == "charge" and sp.w == 0  # without the limit the bank would wait for 99 % and curtail
    p = plan_day(day(JUNE), soc=50, capacity_kwh=3.2, out_max_w=800, top=80)
    assert sum(p.charge_wh) == pytest.approx(room_wh(50, 3.2, top=80), abs=1)
