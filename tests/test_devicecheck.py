"""The device check: what a device costs in a year and whether it slowly uses more."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from custom_components.home_energy_center.devicecheck import DayUse, add_hours, evaluate, weather_driven
from custom_components.home_energy_center.history import _hours
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 27)
TZ = ZoneInfo("Europe/Berlin")
FRIDGE = {"id": "sensor.fridge", "name": "Kühlschrank"}


def days(daily, first=date(2024, 12, 1), eur=0.2, low=30.0):
    """A use per day from ``first`` to yesterday; ``daily`` gives the kWh of a date, None for a day without data."""
    out, d = {}, first
    while d < TODAY:
        if (kwh := daily(d)) is not None:
            out[d] = DayUse(kwh=kwh, hours=24, eur=kwh * eur if eur is not None else 0.0, priced=kwh if eur is not None else 0.0, grid=kwh * 0.7, sourced=kwh, low=low)
        d += timedelta(days=1)
    return out


def one(use, device=FRIDGE, ok=None, away=()):
    return evaluate({device["id"]: use}, [device], TODAY, ok or {}, away)[0]


def recent(more, base=1.0):
    return lambda d: base * more if d >= TODAY - timedelta(days=30) else base


def test_more_than_the_same_days_last_year():
    x = one(days(recent(1.3)))
    assert (x["vs"], x["pct"], x["high"], x["ok"]) == ("year", 30, True, False)
    assert x["n30"] == 39.0 and x["v30"] == 30.0
    assert x["more_eur"] == round(0.3 * 365 * 0.2, 2)
    assert x["since"] is None and x["kwh"] == round(335 + 39, 1)
    assert x["grid"] == 0.7 and x["standby_w"] == 30


def test_both_limits_count():
    assert one(days(recent(1.19)))["high"] is False  # below 20 %
    assert one(days(recent(1.5, 0.05)))["high"] is False  # half as much again, but cents


def test_without_a_year_the_ninety_days_before():
    x = one(days(recent(1.4), first=TODAY - timedelta(days=130)))
    assert (x["vs"], x["pct"], x["high"]) == ("before", 40, True)
    assert x["since"] == (TODAY - timedelta(days=130)).isoformat()


def test_too_short_says_so():
    x = one(days(recent(2), first=TODAY - timedelta(days=60)))
    assert (x["vs"], x["pct"], x["high"], x["v30"]) == (None, None, False, None)


def test_gaps_make_no_verdict():
    """A socket that was offline most of last year's days must not turn into an alarm."""
    x = one(days(lambda d: None if d < TODAY - timedelta(days=30) and d.day % 2 else recent(1.5)(d)))
    assert x["vs"] is None and not x["high"]


def test_a_gap_in_both_does_not_shift_the_comparison():
    x = one(days(lambda d: None if d == TODAY - timedelta(days=3) else 1.0))
    assert x["pct"] == 0 and x["n30"] == 30.0


def test_without_a_price_no_money_and_no_alarm():
    x = one(days(recent(2), eur=None))
    assert x["eur"] is None and x["more_eur"] is None and not x["high"] and x["pct"] == 100


def test_the_weather_decides_for_heating():
    hp = {"id": "sensor.wp", "name": "Wärmepumpe"}
    x = one(days(recent(2)), hp)
    assert x["weather"] and not x["high"]
    assert weather_driven({"id": "sensor.a", "name": "Bad", "sym": "heat"})
    assert weather_driven({"id": "sensor.a", "name": "Bad", "hp": True})
    assert not weather_driven({"id": "sensor.a", "name": "Wärmepumpentrockner"})
    assert not weather_driven({"id": "sensor.floor_lamp", "name": "Floor lamp"})


def test_heating_at_rest_has_no_cost_of_a_year():
    """What a heat pump draws at rest in December is no figure for the summer."""
    assert one(days(recent(1)))["standby_eur"] == round(30 * 8.76 * 0.2, 2)
    x = one(days(recent(1)), {"id": "sensor.wp", "name": "Wärmepumpe"})
    assert x["standby_w"] == 30 and x["standby_eur"] is None


def test_a_holiday_is_no_comparison():
    """Two weeks away last December, and the washer stood still: this year's use is not more."""
    gone = {date(2025, 12, 5) + timedelta(days=k) for k in range(14)}
    use = days(lambda d: 0.0 if d in gone else 1.0)
    assert one(use)["high"] is True
    x = one(use, away=gone)
    assert (x["vs"], x["pct"], x["high"], x["away"]) == ("year", 0, False, True)
    # Away now: the days at home are set against last year's.
    now = {TODAY - timedelta(days=k) for k in range(1, 15)}
    x = one(days(lambda d: 0.0 if d in now else 1.3 if d >= TODAY - timedelta(days=30) else 1.0), away=now)
    assert (x["pct"], x["high"], x["n30"]) == (30, True, 39.0)
    # Hardly a day at home last year: the ninety days before stand in; hardly one now: no verdict.
    long = {date(2025, 11, 27) + timedelta(days=k) for k in range(25)}
    assert one(use, away=long)["vs"] == "before"
    assert one(use, away={TODAY - timedelta(days=k) for k in range(1, 26)})["vs"] is None
    assert one(use, away={date(2026, 6, 1)})["away"] is False


def test_fine_until_it_rises_again():
    x = one(days(recent(1.3)), ok={"sensor.fridge": 39.0})
    assert x["high"] is False and x["ok"] is True
    x = one(days(recent(1.6)), ok={"sensor.fridge": 39.0})  # 48 kWh: over 20 % above what was fine
    assert x["high"] is True and x["ok"] is False


def test_months_beside_the_year_before():
    x = one(days(lambda d: 2.0 if d.year == 2026 else 1.0))
    assert len(x["months"]) == 12
    assert x["months"][0] == {"m": "2026-01", "kwh": 62.0, "prev": 31.0}
    assert x["months"][-1] == {"m": "2026-12", "kwh": 52.0, "prev": 31.0}
    x = one(days(lambda d: 1.0, first=date(2026, 9, 5)))
    assert x["months"][0] == {"m": "2026-01", "kwh": None, "prev": None}


def test_a_leap_day():
    use = {date(2027, 3, 1) + timedelta(days=k): DayUse(kwh=1, hours=24) for k in range(400)}
    assert evaluate({"a": use}, [{"id": "a", "name": "A"}], date(2028, 2, 29), {})[0]["n30"] == 30.0


def test_no_data_at_all():
    x = one({})
    assert x["kwh"] is None and x["eur"] is None and x["n30"] is None and not x["high"]


def test_hours_become_days():
    start = dt_util.start_of_local_day(date(2026, 12, 1)).replace(tzinfo=TZ)
    hours = _hours(start, start + timedelta(days=1))
    conf = {"grid_power": "sensor.grid", "consumers": ["sensor.a"], "consumer_meters": {"sensor.a": "sensor.a_kwh"}}
    means = {"sensor.grid": dict.fromkeys(hours, 1000.0), "sensor.a": dict.fromkeys(hours, 40.0),
             # A coarse counter: 1 kWh in one hour, nothing in the others.
             "sensor.a_kwh": {t: 1000.0 if i == 5 else 0.0 for i, t in enumerate(hours)}}
    got = {}
    add_hours(got, conf, means, hours, TZ, lambda t: 0.3)
    use = got["sensor.a"][date(2026, 12, 1)]
    assert use.kwh == 1.0 and use.hours == 24 and abs(use.eur - 0.3) < 1e-9 and use.low == 40.0
    # The year before: only the energy, no price and no origin asked.
    got = {}
    add_hours(got, conf, means, hours, TZ, None)
    assert got["sensor.a"][date(2026, 12, 1)].priced == 0
