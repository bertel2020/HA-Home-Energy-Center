"""The solar forecast tuned to the own system."""

from datetime import datetime, timedelta, timezone

from custom_components.energy_cockpit.calibrate import CAUTIOUS, ForecastLog, cautious, tuned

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
