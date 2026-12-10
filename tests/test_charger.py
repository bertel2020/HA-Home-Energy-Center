"""Own wallbox control: when to charge and with which current."""

from custom_components.energy_cockpit.charger import (
    START_DELAY_S, STOP_DELAY_S, Charger, Decision, available_w, max_amps,
)

KW = dict(phases=3, min_a=6, max_a=16, full=False)


def test_available_power_counts_the_export_and_what_the_car_takes() -> None:
    assert available_w(ev_w=0, grid_w=-5000, battery_w=0) == 5000
    assert available_w(ev_w=4140, grid_w=-1000, battery_w=None) == 5140
    # Import, or a home battery emptying into the car, is not surplus.
    assert available_w(ev_w=4140, grid_w=500, battery_w=800) == 2840
    assert available_w(ev_w=0, grid_w=None, battery_w=0) is None


def test_highest_current_follows_the_charging_power() -> None:
    assert max_amps(16, 3, 11.0) == 16
    assert max_amps(16, 3, 7.4) == 10
    assert max_amps(32, 1, 3.7) == 16
    assert max_amps(16, 3, None) == 16


def test_off_and_now_need_no_surplus() -> None:
    c = Charger()
    assert c.decide(mode="off", now=0, avail_w=9000, is_on=True, **KW) == Decision(False, 6)
    assert c.decide(mode="now", now=0, avail_w=None, is_on=False, **KW) == Decision(True, 16)
    # A full car stops in every mode.
    assert c.decide(mode="now", now=0, avail_w=None, is_on=True, phases=3, min_a=6, max_a=16, full=True) == Decision(False, 6)


def test_solar_starts_after_a_while_and_follows_the_surplus() -> None:
    c = Charger()
    # 5 kW surplus on three phases: 7 A, but only once it lasted a minute.
    assert c.decide(mode="pv", now=0, avail_w=5000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=START_DELAY_S - 1, avail_w=5000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=START_DELAY_S, avail_w=5000, is_on=False, **KW) == Decision(True, 7)
    # More sun, more current, up to the maximum.
    assert c.decide(mode="pv", now=100, avail_w=9000, is_on=True, **KW) == Decision(True, 13)
    assert c.decide(mode="pv", now=130, avail_w=20000, is_on=True, **KW) == Decision(True, 16)


def test_solar_start_waits_again_after_a_dip() -> None:
    c = Charger()
    c.decide(mode="pv", now=0, avail_w=5000, is_on=False, **KW)
    c.decide(mode="pv", now=30, avail_w=1000, is_on=False, **KW)  # a cloud
    assert c.decide(mode="pv", now=START_DELAY_S, avail_w=5000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=30 + START_DELAY_S + 30, avail_w=5000, is_on=False, **KW) == Decision(True, 7)


def test_solar_keeps_the_smallest_current_for_a_while_before_it_stops() -> None:
    c = Charger()
    assert c.decide(mode="pv", now=0, avail_w=2000, is_on=True, **KW) == Decision(True, 6)
    assert c.decide(mode="pv", now=STOP_DELAY_S - 1, avail_w=2000, is_on=True, **KW) == Decision(True, 6)
    assert c.decide(mode="pv", now=STOP_DELAY_S, avail_w=2000, is_on=True, **KW) == Decision(False, 6)
    # Back before the delay: no stop.
    c = Charger()
    c.decide(mode="pv", now=0, avail_w=2000, is_on=True, **KW)
    assert c.decide(mode="pv", now=60, avail_w=6000, is_on=True, **KW) == Decision(True, 8)
    assert c.decide(mode="pv", now=STOP_DELAY_S + 10, avail_w=2000, is_on=True, **KW) == Decision(True, 6)
    # Without a grid reading there is no surplus.
    assert Charger().decide(mode="pv", now=0, avail_w=None, is_on=False, **KW) == Decision(False, 6)
