"""The solar forecast tuned to the own system."""

from datetime import datetime, timedelta, timezone

from custom_components.home_energy_center.calibrate import CAUTIOUS, ForecastLog, cautious, follow, live_factor, tuned

UTC = timezone.utc


def test_the_forecast_learns_from_the_measured_yield() -> None:
    log = ForecastLog()
    start = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    for day in range(5):
        d = start + timedelta(days=day)
        # Before the day: 1000 Wh forecast at 11 and 12, 50 Wh at 8 (too little to count).
        log.record(d, {d + timedelta(hours=11): 1000, d + timedelta(hours=12): 1000, d + timedelta(hours=8): 50})
        # The roof gives 80 % at 11 (shade), 100 % at 12.
        measured = {d + timedelta(hours=11): 800, d + timedelta(hours=12): 1000, d + timedelta(hours=8): 10}
        log.settle(d + timedelta(hours=23), measured.get)
    now = start + timedelta(days=5)
    cal = log.factors(now, UTC)
    assert cal["hours"] == {11: 0.8, 12: 1.0}
    assert cal["overall"] is None  # 10 comparisons: not yet enough for the overall factor
    for day in range(5, 7):
        d = start + timedelta(days=day)
        log.record(d, {d + timedelta(hours=11): 1000})
        log.settle(d + timedelta(hours=23), {d + timedelta(hours=11): 800}.get)
    cal = log.factors(start + timedelta(days=7), UTC)
    assert cal["overall"] == round((800 * 7 + 1000 * 5) / 12000, 3) and cal["days"] == 7
    t = start + timedelta(days=7, hours=11)
    out = tuned({t: 1000, t + timedelta(hours=1): 1000, t + timedelta(hours=3): 1000}, cal, UTC)
    assert out == {t: 800, t + timedelta(hours=1): 1000, t + timedelta(hours=3): 1000 * cal["overall"]}


def test_only_the_forecast_from_before_the_hour_counts() -> None:
    log = ForecastLog()
    t = datetime(2026, 12, 1, 11, tzinfo=UTC)
    log.record(t - timedelta(hours=3), {t: 1000})
    log.record(t + timedelta(hours=2), {t: 400})  # a service that rewrites the past later
    assert log.rows[t.isoformat()][0] == 1000
    # A measurement that is far off is a broken sensor, not the roof.
    log.settle(t + timedelta(hours=2), {t: 5000}.get)
    assert log.factors(t + timedelta(hours=3), UTC)["hours"] == {}
    # Old hours drop out.
    log.settle(t + timedelta(days=40), lambda _t: None)
    assert log.rows == {}


def test_without_comparisons_the_forecast_stays() -> None:
    t = datetime(2026, 12, 1, 11, tzinfo=UTC)
    cal = ForecastLog().factors(t, UTC)
    assert tuned({t: 1000}, cal, UTC) == {t: 1000}


def test_the_cautious_share_from_poor_days() -> None:
    now = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
    rows = {}
    # 20 days of 10 kWh forecast: most bring it all, four only a third.
    for d in range(20):
        t = now - timedelta(days=d + 1)
        rows[t.isoformat()] = [10000.0, 3300.0 if d % 5 == 0 else 10000.0]
    share, n = cautious(rows, now, timezone.utc)
    mean = (16 * 1.0 + 4 * 0.33) / 20
    assert n == 20 and share == round(0.33 / mean, 2)
    # Too few days, or days with little forecast: the usual 70 %.
    assert cautious(dict(list(rows.items())[:5]), now, timezone.utc) == (CAUTIOUS, 5)
    assert cautious({k: [1000.0, 300.0] for k in rows}, now, timezone.utc) == (CAUTIOUS, 0)


def _steps(now, watts, n=24):
    return {now - timedelta(minutes=5 * (i + 1)): watts for i in range(n)}


def test_the_next_hours_follow_what_comes_right_now() -> None:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    forecast = {now + timedelta(hours=h): 4000.0 for h in range(-6, 30)}
    # Half the sun of the last two hours: (2000 + 600) / (4000 + 600).
    factor = live_factor(forecast, _steps(now, 2000.0), now, 4000.0)
    assert round(factor, 3) == round(2600 / 4600, 3)
    out = follow(forecast, factor, now)
    assert out[now - timedelta(hours=1)] == 4000.0  # what is over stays
    coming = [out[now + timedelta(hours=h)] for h in range(8)]
    assert 2000 < coming[0] < 3000 and coming == sorted(coming) and coming[7] > 3800
    assert out[now + timedelta(hours=24)] > 3999  # tomorrow is not touched
    # As forecast: nothing moves. More than forecast: up.
    assert live_factor(forecast, _steps(now, 4000.0), now, 4000.0) == 1.0
    assert live_factor(forecast, _steps(now, 5000.0), now, 4000.0) > 1


def test_the_live_factor_needs_enough_to_compare() -> None:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    forecast = {now + timedelta(hours=h): 4000.0 for h in range(-6, 6)}
    assert live_factor(forecast, _steps(now, 2000.0, 10), now, 4000.0) is None  # a gap
    assert live_factor({}, _steps(now, 0.0), now, 4000.0) is None  # night
    assert follow(forecast, None, now) == forecast
    # At dawn a few watts more or less say nothing about the day.
    dawn = {t: 50.0 for t in forecast}
    assert 0.9 < live_factor(dawn, _steps(now, 10.0), now, 4000.0) < 1


def test_a_clear_morning_on_the_forecast_stays_as_it_is() -> None:
    # The sun rises steadily; half past the hour must not look like a shortfall.
    start = datetime(2026, 6, 1, 6, 0, tzinfo=UTC)
    forecast = {start + timedelta(hours=h): 500.0 + 600 * h for h in range(6)}
    now = start + timedelta(hours=3, minutes=30)
    measured = {t: 500 + 600 * ((t + timedelta(minutes=2.5) - start).total_seconds() / 3600 - 0.5) for t in _steps(now, 0.0)}
    assert abs(live_factor(forecast, measured, now, 4000.0) - 1) < 0.001
