"""The car between two readings of its cloud: charge level, consumption, when to ask for data."""

from datetime import datetime, timedelta, timezone

from custom_components.home_energy_center.carstate import (
    EFFICIENCY, Consumption, Energy, Meter, PlugCounter, Reading, consumption, estimate, newest, should_refresh,
)

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_the_newest_reading_wins() -> None:
    a, b = Reading(40, at(0), "sensor.a"), Reading(38, at(10), "sensor.b")
    assert newest([a, b]) is b
    assert newest([]) is None


def test_energy_since_a_moment() -> None:
    e = Energy()
    e.observe(at(0), 0)
    for m in range(10, 71, 15):  # one hour at 11 kW
        e.observe(at(m), 11000)
    assert round(e.since(at(10)), 2) == 11.0
    assert round(e.since(at(0)), 2) == 11.0
    assert e.since(at(70)) == 0
    # A long gap without readings adds nothing: the power then is unknown.
    e.observe(at(200), 0)
    assert round(e.total, 2) == 11.0
    assert e.since(at(-30)) == e.since(at(0))  # before the record: from its start


def test_the_level_carries_on_with_the_energy_charged() -> None:
    e = Energy()
    e.observe(at(0), 11000)
    e.observe(at(15), 11000)
    e.observe(at(30), 11000)  # 5.5 kWh within half an hour
    r = Reading(40, at(0), "sensor.soc")
    assert round(estimate(r, e, 55), 1) == round(40 + 5.5 * EFFICIENCY / 55 * 100, 1)
    # A fresh reading counts from its own time.
    assert estimate(Reading(52, at(30), "sensor.soc"), e, 55) == 52
    # Never above 100 %, and without a battery size just the reading.
    assert estimate(Reading(99, at(0), "s"), e, 55) == 100
    assert estimate(r, e, None) == 40
    assert estimate(None, e, 55) is None


def test_consumption_in_the_units_cars_report() -> None:
    assert consumption(19.7, "kWh/100km") == 19.7
    assert consumption(19.7, "kWh/100 km") == 19.7
    assert consumption(197, "Wh/km") == 19.7
    assert consumption(5, "km/kWh") == 20
    assert round(consumption(3.1, "mi/kWh"), 1) == 20.0
    # Implausible or unknown: the fixed number applies.
    assert consumption(0, "kWh/100km") is None
    assert consumption(0, "km/kWh") is None
    assert consumption(20, "l/100km") is None


def test_when_to_ask_the_car_for_fresh_data() -> None:
    # Right after plugging in, when the reading is from before.
    assert should_refresh(at(1), last=None, reading_at=at(-120), plugged_at=at(0), charging=False)
    # Not twice for the same plugging, and never within half an hour.
    assert not should_refresh(at(5), last=at(1), reading_at=at(-120), plugged_at=at(0), charging=False)
    assert not should_refresh(at(20), last=at(1), reading_at=at(-120), plugged_at=at(0), charging=True)
    # A fresh reading after plugging in: nothing to ask.
    assert not should_refresh(at(2), last=None, reading_at=at(1), plugged_at=at(0), charging=False)
    # While charging, a reading over an hour old.
    assert should_refresh(at(100), last=at(1), reading_at=at(30), plugged_at=at(0), charging=True)
    assert not should_refresh(at(100), last=at(1), reading_at=at(30), plugged_at=at(0), charging=False)
    assert not should_refresh(at(80), last=at(1), reading_at=at(30), plugged_at=at(0), charging=True)
    # No reading at all.
    assert should_refresh(at(0), last=None, reading_at=None, plugged_at=None, charging=False)


def test_plugged_in_again_counts_only_what_went_in_since() -> None:
    e = Energy()
    e.observe(at(0), 0)
    for m in range(10, 71, 15):  # 11 kWh in the morning, then the car is driven
        e.observe(at(m), 11000)
    e.observe(at(71), 0)
    e.observe(at(600), 0)  # plugged in again in the evening, nothing charged yet
    r = Reading(40.0, at(0), "sensor.soc")
    assert estimate(r, e, 50) > 55  # without knowing of the drive
    assert estimate(r, e, 50, plugged_at=at(600)) == 40.0


def test_without_any_reading_the_car_is_not_woken_every_half_hour() -> None:
    assert should_refresh(at(0), last=None, reading_at=None, plugged_at=None, charging=False)
    assert not should_refresh(at(120), last=at(0), reading_at=None, plugged_at=None, charging=False)
    assert should_refresh(at(120), last=at(0), reading_at=None, plugged_at=None, charging=True)
    assert should_refresh(at(121), last=at(0), reading_at=None, plugged_at=at(120), charging=False)


def test_energy_since_plugging_in_from_power_or_meter() -> None:
    c = PlugCounter()
    for m in (0, 10, 20, 30):
        c.observe(at(m), 11000)
    assert round(c.value(), 2) == 5.5
    # A meter seen later counts from there on, with what went in before it.
    c.observe(at(30), 11000, meter=1000.0)
    for m in (40, 50):
        c.observe(at(m), 11000)
    c.observe(at(60), 11000, meter=1005.6)
    assert round(c.value(), 2) == 11.1
    # A meter that jumps far from the power (another session, a reset) is not believed.
    c.observe(at(61), 0, meter=1500.0)
    assert round(c.value(), 2) == round(c.kwh, 2)
    # Kept across a restart, and started again when unplugged.
    again = PlugCounter(c.store())
    assert round(again.kwh, 2) == round(c.kwh, 2)
    again.reset()
    assert again.value() == 0


from custom_components.home_energy_center.carstate import Efficiency  # noqa: E402


def _charge(energy: Energy, t0: datetime, minutes: int, w: float) -> None:
    for i in range(minutes + 1):
        energy.observe(t0 + timedelta(minutes=i), w)


def test_charging_losses_are_learned_from_real_readings() -> None:
    t0 = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    energy, eff = Energy(), Efficiency()
    _charge(energy, t0, 120, 11000)  # 22 kWh from the wallbox
    plug = t0 - timedelta(minutes=5)
    # A reading from before plugging in does not count: the car may have been driven since.
    assert eff.observe(Reading(40, t0 - timedelta(minutes=10), "s"), energy, 100, plug, True, 3, True) is None
    assert eff.observe(Reading(40, t0, "s"), energy, 100, plug, True, 3, True) is None  # the anchor
    # 10 kWh later only 8 %: too little rise for a sample yet.
    assert eff.observe(Reading(48, t0 + timedelta(minutes=55), "s"), energy, 100, plug, True, 3, True) is None
    # 22 kWh for 20 %: 91 % arrive.
    s = eff.observe(Reading(60, t0 + timedelta(minutes=120), "s"), energy, 100, plug, True, 3, True)
    assert s is not None and s["ph"] == 3 and abs(s["eta"] - 0.909) < 0.01
    # One sample is not enough: still the usual 90 %.
    assert eff.value(3) == (0.9, 0)


def test_the_median_counts_per_number_of_phases() -> None:
    samples = [{"eta": e, "ph": 3} for e in (0.92, 0.9, 0.91)] + [{"eta": e, "ph": 1} for e in (0.8, 0.82)]
    eff = Efficiency(samples)
    assert eff.value(3) == (0.91, 3)
    # One phase has too few of its own: all of them count.
    assert eff.value(1) == (0.9, 5)
    # Unplugged, or an implausible sample (a wrong reading), teaches nothing.
    t0 = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    energy = Energy()
    _charge(energy, t0, 60, 11000)
    assert eff.observe(Reading(40, t0, "s"), energy, 100, t0, False, 3, True) is None
    eff.observe(Reading(40, t0, "s"), energy, 100, t0, True, 3, True)
    assert eff.observe(Reading(70, t0 + timedelta(minutes=60), "s"), energy, 100, t0, True, 3, True) is None  # 30 % from 11 kWh


def test_an_estimate_uses_the_learned_share() -> None:
    t0 = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    energy = Energy()
    _charge(energy, t0, 60, 10000)
    assert round(estimate(Reading(40, t0, "s"), energy, 100, None, 0.8), 1) == 48.0


def test_the_wallbox_meter_counts_on_after_it_starts_again() -> None:
    m = Meter()
    m.observe(at(0), 1200.0)
    m.observe(at(60), 1205.0)
    m.observe(at(90), 0.5)  # a meter that counts each charge on its own
    m.observe(at(120), 3.0)
    m.observe(at(130), None)
    assert round(m.total, 3) == 8.0
    assert round(m.since(at(60)), 3) == 3.0


def test_consumption_learned_from_drives_at_mild_weather() -> None:
    c = Consumption()
    left = {"soc": 80, "km": 10000}
    # 30 % of 60 kWh over 100 km: 18 kWh/100 km, in the cold 25 % more than at 15 °C.
    s = c.learn(left, 50, 10100, 60, 0.25, at(0))
    assert s["per100"] == 18.0 and s["base"] == 14.4
    assert c.value() == (None, 1)
    # Too short, too little, implausible: nothing.
    assert c.learn(left, 79, 10100, 60, 0, at(1)) is None
    assert c.learn(left, 70, 10010, 60, 0, at(1)) is None
    assert c.learn(left, 20, 10050, 60, 0, at(1)) is None  # 72 kWh/100 km
    assert c.learn(None, 50, 10100, 60, 0, at(1)) is None
    c.learn(left, 52, 10100, 60, 0, at(2))
    c.learn(left, 49, 10100, 60, 0, at(3))
    v, n = c.value()
    assert n == 3 and round(v, 1) == 16.8
