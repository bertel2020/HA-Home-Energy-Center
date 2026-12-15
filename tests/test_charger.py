"""Own wallbox control: when to charge and with which current."""

from custom_components.home_energy_center.charger import (
    PHASE_DOWN_S, PHASE_PAUSE_S, PHASE_UP_S, SETTLE_S, STALL_S, START_DELAY_S, STOP_DELAY_S, Charger, Decision, Watch,
    available_w, max_amps,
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


def test_minimum_plus_solar_always_charges() -> None:
    c = Charger()
    # No surplus at all, or no reading: the smallest current, right away.
    assert c.decide(mode="minpv", now=0, avail_w=0, is_on=False, **KW) == Decision(True, 6)
    assert c.decide(mode="minpv", now=0, avail_w=None, is_on=False, **KW) == Decision(True, 6)
    # More sun, more current, up to the highest.
    assert c.decide(mode="minpv", now=10, avail_w=6900, is_on=True, **KW) == Decision(True, 10)
    assert c.decide(mode="minpv", now=20, avail_w=20000, is_on=True, **KW) == Decision(True, 16)
    # A full car stops here too.
    assert c.decide(mode="minpv", now=30, avail_w=6900, is_on=True, phases=3, min_a=6, max_a=16, full=True) == Decision(False, 6)


def test_a_current_changed_by_someone_else() -> None:
    w = Watch()
    w.sent_amps(0, 10)
    # The wallbox has not shown the new value yet: slow, not someone else.
    assert w.foreign(30, amps=6, switch=None, power_w=0) is None
    assert w.foreign(200, amps=6, switch=None, power_w=0) is None
    # It shows 10 A, then later 13 A without the Energy Center sending anything.
    assert w.foreign(210, amps=10, switch=None, power_w=6900) is None
    assert w.foreign(220, amps=13, switch=None, power_w=9000) == "current"
    # Right after a new command the old value is no news.
    w.sent_amps(300, 8)
    assert w.foreign(310, amps=8, switch=None, power_w=5500) is None
    assert w.foreign(320, amps=10, switch=None, power_w=6900) is None  # within the settle time
    assert w.foreign(300 + SETTLE_S, amps=10, switch=None, power_w=6900) == "current"


def test_a_switch_turned_by_someone_else() -> None:
    w = Watch()
    w.sent_on(0, True)
    assert w.foreign(10, amps=None, switch=True, power_w=4000) is None
    assert w.foreign(SETTLE_S - 1, amps=None, switch=False, power_w=0) is None
    assert w.foreign(SETTLE_S, amps=None, switch=False, power_w=0) == "switch"


def test_charging_started_behind_buttons() -> None:
    w = Watch()
    w.sent_on(0, False)
    # The car still draws while the wallbox stops: that is the stop taking effect.
    assert w.foreign(20, amps=None, switch=None, power_w=4000) is None
    assert w.foreign(SETTLE_S, amps=None, switch=None, power_w=0) is None
    # Stopped, then charging again for a while: someone pressed start.
    assert w.foreign(SETTLE_S + 30, amps=None, switch=None, power_w=4000) is None
    assert w.foreign(2 * SETTLE_S + 30, amps=None, switch=None, power_w=4000) == "start"
    # A standby load is not charging.
    w.sent_on(1000, False)
    assert w.foreign(1000 + SETTLE_S, amps=None, switch=None, power_w=0) is None
    assert w.foreign(2000, amps=None, switch=None, power_w=300) is None


def test_allowed_to_charge_but_the_car_takes_nothing() -> None:
    w = Watch()
    w.sent_on(0, True)
    assert not w.stalled(10, on=True, power_w=0)
    assert not w.stalled(10 + STALL_S - 1, on=True, power_w=0)
    assert w.stalled(10 + STALL_S, on=True, power_w=0)
    # Once it draws, all is well again; stopped by the Energy Center is never stalled.
    assert not w.stalled(10 + STALL_S + 30, on=True, power_w=4000)
    assert not w.stalled(10 + 3 * STALL_S, on=False, power_w=0)
    # Without a command of the Energy Center nothing is known.
    assert not Watch().stalled(STALL_S * 3, on=True, power_w=0)


def test_one_phase_while_the_sun_is_weak() -> None:
    c = Charger()
    ph = dict(min_a=6)
    # 3 kW carry 6 A on one phase (1.4 kW), not on three (4.1 kW): down after a while.
    assert c.phases(mode="pv", now=0, avail_w=3000, current=3, **ph) == 3
    assert c.phases(mode="pv", now=PHASE_DOWN_S, avail_w=3000, current=3, **ph) == 1
    c.switched(PHASE_DOWN_S)
    # Enough for three phases: up again, but only after the pause and a while of sun.
    t = PHASE_DOWN_S + 10
    assert c.phases(mode="pv", now=t, avail_w=6000, current=1, **ph) == 1
    t = PHASE_DOWN_S + PHASE_PAUSE_S
    assert c.phases(mode="pv", now=t, avail_w=6000, current=1, **ph) == 1
    assert c.phases(mode="pv", now=t + PHASE_UP_S - 1, avail_w=6000, current=1, **ph) == 1
    assert c.phases(mode="pv", now=t + PHASE_UP_S, avail_w=6000, current=1, **ph) == 3
    # A cloud in between starts the wait afresh.
    c2 = Charger()
    assert c2.phases(mode="minpv", now=0, avail_w=6000, current=1, **ph) == 1
    assert c2.phases(mode="minpv", now=100, avail_w=2000, current=1, **ph) == 1
    assert c2.phases(mode="minpv", now=PHASE_UP_S + 1, avail_w=6000, current=1, **ph) == 1
    # "Now" always on three, "off" leaves it as it is.
    assert Charger().phases(mode="now", now=0, avail_w=0, current=1, **ph) == 3
    assert Charger().phases(mode="off", now=0, avail_w=0, current=1, **ph) == 1


def test_minimum_plus_solar_keeps_its_phase_timers() -> None:
    c = Charger()
    for now in range(0, int(PHASE_UP_S) + 30, 30):
        c.decide(mode="minpv", now=now, avail_w=6000, is_on=True, phases=1, min_a=6, max_a=16, full=False)
        got = c.phases(mode="minpv", now=now, avail_w=6000, current=1, min_a=6)
    assert got == 3


def test_a_sun_share_below_full_starts_earlier_with_the_smallest_current() -> None:
    """75 % sun: 6 A on three phases (4.14 kW) start from 3.1 kW surplus, the rest from the grid."""
    c = Charger(share=0.75, start_s=0, stop_s=0)
    assert c.decide(mode="pv", now=0, avail_w=3000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=0, avail_w=3200, is_on=False, **KW) == Decision(True, 6)
    assert c.decide(mode="pv", now=1, avail_w=5000, is_on=True, **KW) == Decision(True, 7)
    # Below the share it stops, here at once.
    assert c.decide(mode="pv", now=2, avail_w=3000, is_on=True, **KW) == Decision(False, 6)


def test_reaction_times_are_settings() -> None:
    c = Charger(start_s=300, stop_s=30)
    assert c.decide(mode="pv", now=0, avail_w=5000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=299, avail_w=5000, is_on=False, **KW) == Decision(False, 6)
    assert c.decide(mode="pv", now=300, avail_w=5000, is_on=False, **KW) == Decision(True, 7)
    assert c.decide(mode="pv", now=310, avail_w=1000, is_on=True, **KW) == Decision(True, 6)
    assert c.decide(mode="pv", now=340, avail_w=1000, is_on=True, **KW) == Decision(False, 6)


def test_a_helping_battery_gives_the_car_its_charge_and_its_discharge() -> None:
    # Charging with 1 kW: that kilowatt is the car's once the battery may help.
    assert available_w(ev_w=0, grid_w=0, battery_w=-1000) == 0
    assert available_w(ev_w=0, grid_w=0, battery_w=-1000, battery_helps=True) == 1000
    # Discharging into the car no longer counts against it.
    assert available_w(ev_w=4140, grid_w=0, battery_w=800, battery_helps=True) == 4140


def test_fallback_follows_the_mode_unless_chosen():
    from custom_components.home_energy_center.charger import failsafe_args, fallback

    assert fallback("auto", "now") == "keep"
    assert fallback("auto", "minpv") == "min"
    assert fallback("auto", "pv") == "stop" and fallback("auto", "off") == "stop"
    assert fallback(None, None) == "stop"
    assert fallback("keep", "pv") == "keep" and fallback("min", "now") == "min" and fallback("stop", "now") == "stop"
    assert failsafe_args("stop", 6, 120) == (120, 0)
    assert failsafe_args("min", 6, 120) == (120, 6)
    assert failsafe_args("keep", 6, 120) == (0, 0)


def test_back_to_sun_only_from_grid_charging_stops_at_once_without_sun():
    """Once -> always: the car ran on grid power, so too little sun means no wait before it stops."""
    c = Charger()
    assert c.decide(mode="minpv", now=0, avail_w=500, is_on=True, **KW).on is True
    assert c.decide(mode="pv", now=1, avail_w=500, is_on=True, **KW) == Decision(False, 6)


def test_back_to_sun_only_with_enough_sun_keeps_charging():
    c = Charger()
    c.decide(mode="now", now=0, avail_w=0, is_on=True, **KW)
    assert c.decide(mode="pv", now=1, avail_w=20000, is_on=True, **KW).on is True


def test_sun_charging_still_bridges_a_cloud_with_the_wait():
    c = Charger()
    c.decide(mode="pv", now=0, avail_w=20000, is_on=True, **KW)
    assert c.decide(mode="pv", now=1, avail_w=500, is_on=True, **KW).on is True
    assert c.decide(mode="pv", now=STOP_DELAY_S + 2, avail_w=500, is_on=True, **KW).on is False
