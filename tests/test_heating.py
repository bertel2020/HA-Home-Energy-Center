"""The load forecast moved by the outside temperature."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.heating import LoadLog, day_mean, scale
from custom_components.home_energy_center.history import async_temperature_shift, build_timeline, temperature_info

TZ = ZoneInfo("Europe/Berlin")
TODAY = date(2026, 12, 8)


def _felt(temps, i):
    """What the house feels ``i`` days ago (1: yesterday): 30 % of it is the day before."""
    return 0.7 * temps[i - 1] + 0.3 * temps[i] if i < len(temps) else temps[i - 1]


def _log(temps, kwh):
    """The last days, yesterday first; ``kwh`` gets the temperature the house feels."""
    log = LoadLog()
    for i, t in enumerate(temps, 1):
        log.add(TODAY - timedelta(days=i), t, kwh(i, _felt(temps, i)))
    return log


def test_learns_the_cold_and_shifts_against_the_profile_days():
    temps = [i % 8 for i in range(20)]  # all below 12 degrees
    log = _log(temps, lambda i, t: 10 + 1.5 * (12 - t))
    assert round(log.per_degree(TODAY), 3) == 1.5
    profile = [TODAY - timedelta(days=k) for k in range(1, 8)]
    usual = sum(12 - _felt(temps, i) for i in range(1, 8)) / 7
    now = 0.7 * -2.0 + 0.3 * temps[0]
    assert abs(log.shifts(TODAY, profile, {TODAY: -2.0})[TODAY] - 1.5 * (12 - now - usual)) < 0.02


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


def _hass(states=None):
    async def job(fn, *args):
        return fn(*args)

    return SimpleNamespace(async_add_executor_job=job)


async def test_a_sensor_learns_from_the_statistics_of_the_last_months():
    """The measured temperature comes from the sensor, what is ahead from the weather service."""
    now = datetime(2026, 12, 8, 11, 0, tzinfo=TZ)
    first = datetime(2026, 9, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    now_utc = now.astimezone(dt_util.UTC)
    recent = datetime(2026, 11, 3, tzinfo=TZ).astimezone(dt_util.UTC)

    def temp(day):
        return float(day.toordinal() % 9)

    def watts(t):  # 2 kWh a day more per degree colder
        day = t.astimezone(TZ).date()
        return (10 + 2 * (12 - 0.7 * temp(day) - 0.3 * temp(day - timedelta(days=1)))) * 1000 / 24

    hours, t = [], first
    while t < now_utc:
        hours.append(t)
        t += timedelta(hours=1)
    asked = []

    async def stats(hass, conf, start, end, power=None, other=None, **kw):
        asked.append(start)
        return {"sensor.grid": {t: watts(t) for t in hours if start <= t < end}}

    async def measured(hass, eid, begin, end):
        assert eid == "sensor.outside"
        return {t.astimezone(TZ).date(): temp(t.astimezone(TZ).date()) for t in hours if begin <= t < end}

    async def shown(hass, eid, begin, end):
        assert eid == "sensor.outside"
        return [(begin, 4.0)]

    coord = SimpleNamespace(
        load_log=LoadLog(), conf={"ev_weather": "weather.home", "outdoor_temp": "sensor.outside"},
        settings=lambda: {"grid_power": "sensor.grid"}, save_load_log=lambda: None,
        async_forecast_temps=AsyncMock(return_value=[(now + timedelta(hours=i), -4.0) for i in range(48)]),
    )
    means = {"sensor.grid": {t: watts(t) for t in hours if t >= recent}}
    module = "custom_components.home_energy_center.history."
    with patch(module + "async_statistics", stats), patch(module + "async_day_temperatures", measured), patch(module + "async_temperatures", shown):
        shift = await async_temperature_shift(_hass(), coord, means, now, TZ)
        assert len(coord.load_log.rows) == 98  # every day since September
        assert abs(coord.load_log.per_degree(TODAY) - 2.0) < 0.01  # of the first day the one before is unknown
        assert shift[date(2026, 12, 9)] > 0
        assert len(asked) == 1
        await async_temperature_shift(_hass(), coord, means, now, TZ)
    assert len(asked) == 1  # the days before the first row are not asked for again


def _info(conf, log=None, shift=None):
    return temperature_info(SimpleNamespace(load_log=log or LoadLog(), conf=conf), TODAY, shift or {})


def test_says_what_the_temperature_correction_lacks():
    tomorrow = TODAY + timedelta(days=1)
    both = {"ev_weather": "weather.home", "outdoor_temp": "sensor.outside"}
    clear = _log([i % 8 for i in range(20)], lambda i, t: 10 + 1.5 * (12 - t))
    assert _info({}) is None
    assert _info({"ev_weather": "sensor.outside"}, clear)["state"] == "no_forecast"
    assert _info({"outdoor_temp": "sensor.outside"}, clear)["state"] == "no_forecast"
    assert _info(both, _log([1.0] * 5, lambda i, t: 20)) == {"state": "learning", "days": 5, "need": 14}
    assert _info(both, _log([15.0] * 20, lambda i, t: 20))["state"] == "warm"
    assert _info(both, _log([i % 8 for i in range(20)], lambda i, t: 10 + (i * 7) % 5))["state"] == "no_link"
    assert _info(both, clear, {TODAY: 1.0})["state"] == "short"  # the forecast ends before tomorrow does
    assert _info(both, clear, {tomorrow: 1.0}) == {"state": "on", "per_degree": 1.5}


def test_the_day_before_counts_too():
    """The house keeps the cold: a mild day after a cold one still needs more."""
    log = LoadLog()
    temps = {TODAY - timedelta(days=k): float((k * 5) % 9) for k in range(1, 41)}
    for d, t in temps.items():
        felt = 0.7 * t + 0.3 * temps.get(d - timedelta(days=1), t)
        log.add(d, t, 10 + 2 * (12 - felt))
    assert round(log.per_degree(TODAY), 3) == 2.0
    profile = [TODAY - timedelta(days=k) for k in range(1, 8)]
    tomorrow = TODAY + timedelta(days=1)
    after_cold = log.shifts(TODAY, profile, {TODAY: -5.0, tomorrow: 5.0})[tomorrow]
    after_mild = log.shifts(TODAY, profile, {TODAY: 5.0, tomorrow: 5.0})[tomorrow]
    assert round(after_cold - after_mild, 2) == 6.0  # 2 kWh x 30 % of 10 degrees


def test_an_unknown_day_before_leaves_the_day_alone():
    log = LoadLog({"2026-12-01": [4.0, 20.0], "2026-12-02": [0.0, 20.0]})
    assert log.felt(date(2026, 12, 1), 4.0) == 4.0
    assert round(log.felt(date(2026, 12, 2), 0.0), 2) == 1.2
    assert round(log.felt(date(2026, 12, 3), 10.0, {date(2026, 12, 2): 5.0}), 2) == 8.5  # what is ahead goes first
