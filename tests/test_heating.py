"""The load forecast moved by the outside temperature."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.heating import LoadLog, day_mean, scale
from custom_components.home_energy_center.history import async_temperature_shift, build_timeline

TZ = ZoneInfo("Europe/Berlin")
TODAY = date(2026, 12, 8)


def _log(temps, kwh):
    log = LoadLog()
    for i, t in enumerate(temps, 1):
        log.add(TODAY - timedelta(days=i), t, kwh(i, t))
    return log


def test_learns_the_cold_and_shifts_against_the_profile_days():
    temps = [i % 8 for i in range(20)]  # all below 12 degrees
    log = _log(temps, lambda i, t: 10 + 1.5 * (12 - t))
    assert log.per_degree(TODAY) == 1.5
    profile = [TODAY - timedelta(days=k) for k in range(1, 8)]
    usual = sum(12 - t for t in temps[:7]) / 7
    assert log.shifts(TODAY, profile, {TODAY: -2.0}) == {TODAY: round(1.5 * (14 - usual), 2)}


def test_nothing_without_a_clear_link_or_enough_days():
    assert _log([i % 8 for i in range(13)], lambda i, t: 30 - t).per_degree(TODAY) is None  # too few days
    assert _log([i % 8 for i in range(20)], lambda i, t: 10 + (i * 7) % 5).per_degree(TODAY) is None  # no link
    assert _log([14 + i % 8 for i in range(20)], lambda i, t: 30 - t).per_degree(TODAY) is None  # never cold
    assert _log([i % 8 for i in range(20)], lambda i, t: 10 + t).per_degree(TODAY) is None  # warmer costs more


def test_old_days_are_dropped():
    log = LoadLog({"2026-01-01": [0.0, 30.0], "2026-12-01": [0.0, 30.0]})
    assert log.prune(TODAY) is True
    assert list(log.rows) == ["2026-12-01"]


def test_day_mean_weighs_by_time_and_needs_cover():
    start = datetime(2026, 12, 7, tzinfo=TZ)
    end = start + timedelta(days=1)
    points = [(start - timedelta(hours=3), 0.0), (start + timedelta(hours=18), 8.0)]
    assert day_mean(points, start, end) == 2.0
    assert day_mean([(start + timedelta(hours=12), 4.0)], start, end) is None
    assert day_mean([(start, None)], start, end) is None


def test_factor_has_limits():
    assert scale(10_000, 5) == 1.5
    assert scale(10_000, -20) == 0.4
    assert scale(0, 5) == 1.0


def test_the_timeline_moves_the_load_of_that_day():
    now = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
    start = datetime(2026, 11, 30, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"sensor.grid": {start + timedelta(hours=i): 1000.0 for i in range(8 * 24 + 11)}}
    conf = {"grid_power": "sensor.grid"}
    args = (conf, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08)

    def house(out, day):
        return [h["snapshot"]["house"] for h in out["hours"] if h["kind"] == "forecast" and h["day"] == day and "snapshot" in h]

    plain, cold = build_timeline(*args), build_timeline(*args, load_shift={date(2026, 12, 9): 12.0})
    assert house(cold, "2026-12-08") == house(plain, "2026-12-08")
    assert house(cold, "2026-12-09")[0] == 1.5 * house(plain, "2026-12-09")[0]


async def test_logs_finished_days_and_shifts_tomorrow():
    now = datetime(2026, 12, 8, 11, 0, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    temps = {TODAY - timedelta(days=i): float(i % 8) for i in range(8, 30)}
    log = LoadLog({d.isoformat(): [t, 10 + (12 - t)] for d, t in temps.items()})
    means = {"sensor.grid": {start + timedelta(hours=i): 750.0 for i in range(7 * 24 + 11)}}
    saved = []
    coord = SimpleNamespace(
        load_log=log, conf={"ev_weather": "weather.home"}, settings=lambda: {"grid_power": "sensor.grid"},
        save_load_log=lambda: saved.append(True),
        async_forecast_temps=AsyncMock(return_value=[(now + timedelta(hours=i), -4.0) for i in range(48)]),
    )

    async def measured(hass, eid, begin, end):
        return [(begin, 4.0)]

    with patch("custom_components.home_energy_center.history.async_temperatures", measured):
        shift = await async_temperature_shift(None, coord, means, now, TZ)

    assert saved and log.rows["2026-12-07"] == [4.0, 18.0]
    assert shift[date(2026, 12, 9)] > 0
    assert 0 < shift[TODAY] < shift[date(2026, 12, 9)]


async def test_a_temperature_sensor_has_no_forecast():
    coord = SimpleNamespace(load_log=LoadLog(), conf={"ev_weather": "sensor.outside"})
    assert await async_temperature_shift(None, coord, {}, datetime(2026, 12, 8, tzinfo=TZ), TZ) == {}
