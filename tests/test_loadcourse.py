"""How good the load forecast is: what it said for each day against what the house used."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.heating import LoadLog
from custom_components.home_energy_center.history import async_load_course, build_timeline
from custom_components.home_energy_center.loadcourse import BAND_DAYS, NEED, LoadCourse

TZ = ZoneInfo("Europe/Berlin")
TODAY = date(2026, 12, 11)  # a Friday


def _ago(k: int) -> date:
    return TODAY - timedelta(days=k)


def _course(days: int, kwh=lambda k: 10.0) -> LoadCourse:
    course = LoadCourse()
    for k in range(1, days + 1):
        course.measure(_ago(k), kwh(k))
    return course


def _view(course, log=None):
    return course.view(TODAY, {_ago(k): _ago(k).weekday() < 5 for k in range(200)}, log)


def test_learning_until_enough_days_are_compared():
    assert _view(LoadCourse()) == {"state": "learning", "n": 0, "need": NEED, "days": [], "curve": []}
    view = _view(_course(10))  # the first three days have too little before them
    assert view["state"] == "learning" and view["n"] == 7


def test_rates_the_last_days_and_the_ones_before():
    course = _course(40)
    for k in range(1, 15):
        course.expect(_ago(k), 10.8 if k % 2 else 9.2, 12.0, now=_ago(k + 1))
    view = _view(course)
    assert view["state"] == "good" and view["pct"] == 8.0 and view["off_kwh"] == 0.8
    assert view["plain_pct"] == 20.0 and view["bias_pct"] == 0.0 and view["hits"] == 14
    assert view["before_pct"] == 0.0
    assert view["curve"][-1] == [_ago(1).isoformat(), 8.0, 20.0]


def test_the_words_follow_the_shown_percent():
    for off, word in ((1.04, "good"), (1.2, "fair"), (2.04, "fair"), (2.4, "poor")):
        course = _course(30)
        for k in range(1, 15):
            course.expect(_ago(k), 10 + off, 10 + off, now=_ago(k + 1))
        assert _view(course)["state"] == word, off


def test_what_was_said_before_the_day_stands():
    course = _course(30)
    course.expect(TODAY, 11.0, 11.0, now=_ago(1))
    course.expect(TODAY, 12.0, 11.5, now=_ago(1))  # later that evening: the last word counts
    assert not course.expect(TODAY, 19.0, 19.0, now=TODAY)  # the day has begun
    course.measure(TODAY, 10.0)
    row = course.view(TODAY + timedelta(days=1), {}, None)["days"][-1]
    assert row == {"day": TODAY.isoformat(), "kwh": 10.0, "fc": 12.0, "plain": 11.5, "live": True}


def test_days_before_the_record_are_worked_out_with_the_temperature():
    log, course = LoadLog(), LoadCourse()
    for k in range(1, 61):
        temp = float((k * 5) % 9)
        before = float(((k + 1) * 5) % 9) if k < 60 else temp
        kwh = 10 + 2 * (12 - 0.7 * temp - 0.3 * before)  # the day before counts for a part
        log.add(_ago(k), temp, kwh)
        course.measure(_ago(k), kwh)
    course.use("weather.home")
    view = _view(course, log)
    last = view["days"][-1]
    assert last["live"] is False and last["temp"] == 5.0 and last["felt"] == 3.8
    assert abs(last["fc"] - last["kwh"]) < 0.05 and abs(last["plain"] - last["kwh"]) > 0.05
    assert view["pct"] < 1 < view["plain_pct"]
    # Known from the 15th day on: only then were there enough to learn from.
    assert view["cold_since"] == _ago(46).isoformat()
    assert view["cold"] == {"per_degree": 2.0, "base_kwh": 10.0, "days": 60}


def test_a_worked_out_day_stays_when_its_temperature_is_forgotten():
    log, course = LoadLog(), LoadCourse()
    for k in range(1, 61):
        log.add(_ago(k), float((k * 5) % 9), 10 + 2 * (12 - (k * 5) % 9))
        course.measure(_ago(k), 10 + 2 * (12 - (k * 5) % 9))
    course.use("weather.home")
    first = [(r["day"], r["fc"]) for r in _view(course, log)["days"]]
    again = LoadCourse(course.data())
    log.rows.clear()
    assert [(r["day"], r["fc"]) for r in _view(again, log)["days"]] == first
    again.use("sensor.other")  # another thermometer: worked out anew
    assert [(r["day"], r["fc"]) for r in _view(again, log)["days"]] != first


def test_a_day_whose_temperature_is_still_missing_is_not_kept():
    log, course = LoadLog(), _course(30)
    course.use("weather.home")
    _view(course, log)
    assert course.data()["calc"] == {}
    log.gone.update(_ago(k) for k in range(1, 31))
    _view(course, log)
    assert len(course.data()["calc"]) == 27


def _kinds():
    return {_ago(k): _ago(k).weekday() < 5 for k in range(-1, 200)}


def _weekly(k):
    return 10.0 if _ago(k).weekday() < 5 else 20.0


def test_the_kind_of_day_is_picked_where_the_week_has_a_rhythm():
    pick = _course(60, _weekly).pick(TODAY, _kinds(), None)
    assert pick["by_kind"] is True and pick["n"] == NEED
    assert pick["kind_pct"] == 0.0 < pick["plain_pct"]


def test_the_last_days_are_picked_where_the_use_changes_fast():
    # Every day alike, but more from week to week: weekends from four weeks ago are out of date.
    pick = _course(60, lambda k: 40.0 - 0.6 * k).pick(TODAY, _kinds(), None)
    assert pick["by_kind"] is False and pick["plain_pct"] < pick["kind_pct"]


def test_the_kind_of_day_stays_without_enough_days_or_a_difference():
    assert _course(12).pick(TODAY, _kinds(), None) is None
    assert _course(60).pick(TODAY, _kinds(), None)["by_kind"] is True  # both the same


def test_the_pick_counts_the_temperature():
    log, course = LoadLog(), LoadCourse()
    for k in range(1, 100):
        temp = float((k * 5) % 9)
        before = float(((k + 1) * 5) % 9)
        kwh = 10 + 0.3 * _weekly(k) + 2 * (12 - 0.7 * temp - 0.3 * before)
        log.add(_ago(k), temp, kwh)
        course.measure(_ago(k), kwh)
    bare = course.pick(TODAY, _kinds(), log)
    course.use("weather.home")
    assert course.pick(TODAY, _kinds(), log)["kind_pct"] < bare["kind_pct"]


def test_days_worked_out_later_take_the_pick_of_the_evening_before():
    course = _course(80, lambda k: 60.0 - 0.6 * k)
    last = _view(course)["days"][-1]
    # Yesterday from the seven days before it, not from seven workdays.
    assert last["day"] == _ago(1).isoformat() and last["fc"] == round(sum(60.0 - 0.6 * k for k in range(2, 9)) / 7, 2)


def _said(days, off):
    """Days of 10 kWh each, forecast so that the use was ``off(k)`` times what was expected."""
    course = _course(days)
    for k in range(1, days + 1):
        course.expect(_ago(k), 10 / off(k), 10.0, now=_ago(k + 1))
    return course


def test_the_band_leaves_out_the_outer_tenths_of_the_last_days():
    # Used 0.90 to 1.10 times what was expected, in steps of 0.01: a tenth on each side stays outside.
    band = _view(_said(BAND_DAYS, lambda k: 0.89 + k / 100))["band"]
    assert abs(band[0] - 0.92) < 0.002 and abs(band[1] - 1.08) < 0.002


def test_the_band_takes_only_the_last_days():
    band = _view(_said(60, lambda k: 1.0 if k <= BAND_DAYS else 3.0))["band"]
    assert band == [1.0, 1.0]


def test_no_band_without_enough_days():
    assert "band" not in _view(_said(BAND_DAYS - 1, lambda k: 1.0))


def test_old_days_are_dropped():
    course = LoadCourse({"kwh": {"2025-01-01": 9.0}, "said": {"2025-01-01": [9.0, 9.0]}, "calc": {"2025-01-01": [9.0, 9.0]}})
    assert course.prune(TODAY) and course.data()["kwh"] == course.data()["said"] == course.data()["calc"] == {}


def test_broken_data_starts_empty():
    assert LoadCourse({"kwh": None, "said": [], "calc": 3}).data()["kwh"] == {}


def _means(first: datetime, now: datetime, watts=500.0):
    out, t = {}, first.astimezone(dt_util.UTC)
    while t < now.astimezone(dt_util.UTC).replace(minute=0):
        out[t] = watts
        t += timedelta(hours=1)
    return {"sensor.grid": out}


def test_the_timeline_says_what_it_expects_of_tomorrow():
    now = datetime(2026, 12, 11, 11, 17, tzinfo=TZ)
    means = _means(datetime(2026, 11, 5, tzinfo=TZ), now)
    out = build_timeline({"grid_power": "sensor.grid"}, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08,
                         load_shift={date(2026, 12, 12): 3.0})
    assert out["forecast"]["load_tomorrow"] == {"kwh": 15.0, "plain_kwh": 12.0}
    empty = build_timeline({"grid_power": "sensor.grid"}, {}, {}, now, TZ, lambda t: 0.3, lambda t: 0.08)
    assert empty["forecast"]["load_tomorrow"] is None


async def test_measures_the_days_of_the_last_months_once():
    now = datetime(2026, 12, 11, 11, 0, tzinfo=TZ)
    asked, saved = [], []

    async def stats(hass, conf, start, end, power=None, other=None, **kw):
        asked.append(start)
        return _means(datetime(2026, 10, 1, tzinfo=TZ), end)

    async def workdays(days):
        return {d: d.weekday() < 5 for d in days}

    async def job(fn, *args):
        return fn(*args)

    coord = SimpleNamespace(load_course=LoadCourse(), load_log=LoadLog(), conf={}, settings=lambda: {"grid_power": "sensor.grid"},
                            save_load_course=lambda: saved.append(True), async_workdays=workdays)
    hass = SimpleNamespace(async_add_executor_job=job)
    means = _means(datetime(2026, 11, 6, tzinfo=TZ), now)
    with patch("custom_components.home_energy_center.history.async_statistics", stats):
        view = await async_load_course(hass, coord, means, now, TZ, {"kwh": 13.0, "plain_kwh": 12.0})
        assert view["state"] == "good" and view["pct"] == 0.0
        assert view["days"][0]["day"] == "2026-10-04" and view["days"][-1]["day"] == "2026-12-10"
        assert coord.load_course.said == {"2026-12-12": [13.0, 12.0]}
        assert len(asked) == 1 and saved
        await async_load_course(hass, coord, means, now, TZ, {"kwh": 13.0, "plain_kwh": 12.0})
    assert len(asked) == 1  # days without values are not asked for again


async def test_a_failure_leaves_the_timeline_alone():
    async def workdays(days):
        raise RuntimeError

    coord = SimpleNamespace(load_course=LoadCourse(), load_log=LoadLog(), conf={}, settings=lambda: {}, async_workdays=workdays)
    assert await async_load_course(None, coord, {}, datetime(2026, 12, 11, 11, tzinfo=TZ), TZ, None) is None
    assert await async_load_course(None, SimpleNamespace(conf={}), {}, datetime(2026, 12, 11, 11, tzinfo=TZ), TZ, None) is None
