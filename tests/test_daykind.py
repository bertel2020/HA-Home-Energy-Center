"""The load forecast by the kind of day: workdays, and weekends with holidays, each from its own days."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.coordinator.house import HouseMixin
from custom_components.home_energy_center.heating import LoadLog
from custom_components.home_energy_center.history import build_timeline, days_with_data, load_hits, plain_days, profile_days

TZ = ZoneInfo("Europe/Berlin")
FRIDAY = date(2026, 12, 11)


def _kinds(first: date, last: date, holidays: set[date] = frozenset()) -> dict[date, bool]:
    out, d = {}, first
    while d <= last:
        out[d] = d.weekday() < 5 and d not in holidays
        d += timedelta(days=1)
    return out


def test_a_workday_takes_workdays_and_a_saturday_weekends():
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1))
    have = set(kinds)
    days = profile_days(FRIDAY, kinds, have)
    assert len(days[FRIDAY]) == 7 and all(d.weekday() < 5 for d in days[FRIDAY])
    assert days[FRIDAY][0] == FRIDAY - timedelta(days=1)  # the most recent first
    saturday = FRIDAY + timedelta(days=1)
    assert len(days[saturday]) == 7 and all(d.weekday() >= 5 for d in days[saturday])


def test_a_holiday_is_a_free_day():
    holiday = FRIDAY - timedelta(days=2)  # a Wednesday
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1), {holiday})
    days = profile_days(FRIDAY, kinds, set(kinds))
    assert holiday in days[FRIDAY + timedelta(days=1)]
    assert holiday not in days[FRIDAY]


def test_too_few_days_of_a_kind_keep_the_plain_mean():
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1))
    have = {FRIDAY - timedelta(days=k) for k in range(1, 9)}  # one weekend only: two free days
    days = profile_days(FRIDAY, kinds, have)
    assert days[FRIDAY + timedelta(days=1)] == plain_days(FRIDAY)
    assert len(days[FRIDAY]) == 6  # six workdays among the eight days


def test_the_plain_days_where_they_came_closer():
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1))
    days = profile_days(FRIDAY, kinds, set(kinds), by_kind=False)
    assert days == {FRIDAY: plain_days(FRIDAY), FRIDAY + timedelta(days=1): plain_days(FRIDAY)}


def test_days_with_data_need_most_hours():
    start = datetime(2026, 12, 9, tzinfo=TZ).astimezone(dt_util.UTC)
    series = {start + timedelta(hours=i): 1.0 for i in range(24 + 12)}
    assert days_with_data(series, TZ) == {date(2026, 12, 9)}


def _timeline(profiles=None, workday=None):
    """Five weeks: 500 W on workdays, 2000 W on weekends."""
    now = datetime(2026, 12, 11, 11, 17, tzinfo=TZ)
    start = datetime(2026, 11, 5, tzinfo=TZ)
    means = {"sensor.grid": {}}
    t = start.astimezone(dt_util.UTC)
    while t < now.astimezone(dt_util.UTC).replace(minute=0):
        means["sensor.grid"][t] = 500.0 if t.astimezone(TZ).weekday() < 5 else 2000.0
        t += timedelta(hours=1)
    conf = {"grid_power": "sensor.grid"}
    return build_timeline(conf, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08, profiles=profiles, workday=workday)


def _house(out, day):
    return {h["snapshot"]["house"] for h in out["hours"] if h["kind"] == "forecast" and h["day"] == day and "snapshot" in h}


def test_the_forecast_takes_the_load_of_the_same_kind_of_day():
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1))
    profiles = profile_days(FRIDAY, kinds, set(kinds) - {FRIDAY})
    out = _timeline(profiles, kinds)
    assert _house(out, "2026-12-11") == {500.0}
    assert _house(out, "2026-12-12") == {2000.0}
    assert out["forecast"]["profile"] == {"today": {"kind": "work", "days": 7}, "tomorrow": {"kind": "free", "days": 7}}

    plain = _timeline()  # the mean of the last seven days, as before
    (mixed,) = _house(plain, "2026-12-12")
    assert abs(mixed - (5 * 500 + 2 * 2000) / 7) < 1
    assert plain["forecast"]["profile"]["tomorrow"] == {"kind": None, "days": 7}


def test_the_cold_is_set_against_the_days_of_the_same_kind():
    log = LoadLog()
    for k in range(1, 40):
        d = FRIDAY - timedelta(days=k)
        t = 0.0 if d.weekday() >= 5 else 8.0  # cold weekends, mild workdays
        log.add(d, t + (k % 3), 10 + 1.5 * (12 - t - k % 3))
    kinds = _kinds(FRIDAY - timedelta(days=28), FRIDAY + timedelta(days=1))
    profiles = profile_days(FRIDAY, kinds, set(kinds))
    saturday = FRIDAY + timedelta(days=1)
    by_kind = log.shifts(FRIDAY, profiles, {saturday: 1.0})
    plain = log.shifts(FRIDAY, plain_days(FRIDAY), {saturday: 1.0})
    # Against cold weekends a 1 degree Saturday is hardly colder; against the mixed week it is.
    assert abs(by_kind[saturday]) < plain[saturday]


async def test_the_workday_sensor_names_the_holidays():
    calls = []

    async def call(domain, service, data, target=None, blocking=False, return_response=False):
        calls.append((domain, service, data["check_date"]))
        if data["check_date"] == FRIDAY:
            return {"binary_sensor.workday": {"workday": False}}
        return {"binary_sensor.workday": {"workday": data["check_date"].weekday() < 5}}

    hass = SimpleNamespace(states=SimpleNamespace(get=lambda eid: object()), services=SimpleNamespace(async_call=call))
    me = SimpleNamespace(conf={"workday": "binary_sensor.workday"}, hass=hass, _workdays={}, _workdays_of=None)
    days = [FRIDAY - timedelta(days=1), FRIDAY, FRIDAY + timedelta(days=1)]
    assert await HouseMixin.async_workdays(me, days) == {days[0]: True, FRIDAY: False, days[2]: False}
    await HouseMixin.async_workdays(me, days)
    assert len(calls) == 3  # each day asked once

    me.conf = {}  # no sensor: Monday to Friday
    assert await HouseMixin.async_workdays(me, days) == {days[0]: True, FRIDAY: True, days[2]: False}


async def test_a_sensor_that_fails_leaves_the_weekday():
    async def call(*args, **kwargs):
        raise RuntimeError("gone")

    hass = SimpleNamespace(states=SimpleNamespace(get=lambda eid: object()), services=SimpleNamespace(async_call=call))
    me = SimpleNamespace(conf={"workday": "binary_sensor.workday"}, hass=hass, _workdays={}, _workdays_of=None)
    assert await HouseMixin.async_workdays(me, [FRIDAY, FRIDAY + timedelta(days=1)]) == {FRIDAY: True, FRIDAY + timedelta(days=1): False}


def _load(days: int, work_w: float, free_w: float) -> dict[date, dict[int, float]]:
    out = {}
    for k in range(1, days + 1):
        d = FRIDAY - timedelta(days=k)
        out[d] = {h: work_w if d.weekday() < 5 else free_w for h in range(24)}
    return out


def test_the_check_of_the_last_days_shows_what_the_kinds_bring():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    hits = load_hits(_load(35, 500.0, 2000.0), kinds, FRIDAY)
    assert len(hits["days"]) == 7 and hits["typed_pct"] == 0.0
    assert hits["plain_pct"] > 30
    saturday = next(r for r in hits["days"] if r["day"] == "2026-12-05")
    assert saturday["free"] and saturday["kwh"] == 48.0 and saturday["typed_kwh"] == 48.0 and saturday["plain_kwh"] < 48.0


def test_the_check_sees_a_wrong_hour_the_day_sum_hides():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    load = _load(35, 500.0, 500.0)
    # Yesterday the same energy, but 500 W moved from hour 3 to hour 19.
    load[FRIDAY - timedelta(days=1)] |= {3: 0.0, 19: 1000.0}
    hits = load_hits(load, kinds, FRIDAY)
    assert hits["typed_pct"] == hits["plain_pct"] == 0.0
    # 1 kWh off in seven days of 12 kWh.
    assert hits["typed_hour_pct"] == hits["plain_hour_pct"] == 1.2


def test_every_day_alike_gives_the_same_for_both():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    hits = load_hits(_load(35, 800.0, 800.0), kinds, FRIDAY)
    assert hits["typed_pct"] == hits["plain_pct"] == 0.0


def test_no_check_without_enough_days():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    assert load_hits(_load(2, 500.0, 500.0), kinds, FRIDAY) is None


def test_the_timeline_carries_the_check():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    out = _timeline(profile_days(FRIDAY, kinds, set(kinds) - {FRIDAY}), kinds)
    hits = out["forecast"]["load_hits"]
    assert hits["typed_pct"] == 0.0 and hits["plain_pct"] > 0
    assert _timeline()["forecast"]["load_hits"] is None


def test_the_check_counts_the_temperature_as_it_was_known_then():
    """2 kWh a day more per degree: the kinds alone miss a cold snap, with the temperature it fits."""
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    log, load = LoadLog(), {}

    def temp_of(k):
        return -4.0 if k <= 2 else float(4 + k % 5)

    for k in range(1, 36):
        d = FRIDAY - timedelta(days=k)
        temp = temp_of(k)
        kwh = 10 + 2 * (12 - 0.7 * temp - 0.3 * temp_of(k + 1))  # the day before counts for a part
        log.add(d, temp, kwh)
        load[d] = {h: kwh * 1000 / 24 for h in range(24)}
    hits = load_hits(load, kinds, FRIDAY, log)
    assert hits["typed_pct"] > 10 and hits["fc_pct"] < 1 and hits["fc_hour_pct"] < 1
    assert hits["typed_pct"] == load_hits(load, kinds, FRIDAY)["typed_pct"]
    bare = load_hits(load, kinds, FRIDAY, LoadLog())  # nothing learnt yet
    assert bare["fc_pct"] == bare["typed_pct"]


def test_the_check_takes_the_days_picked_then():
    kinds = _kinds(FRIDAY - timedelta(days=40), FRIDAY + timedelta(days=1))
    load = _load(35, 500.0, 2000.0)
    hits = load_hits(load, kinds, FRIDAY, by_kind={FRIDAY - timedelta(days=k): False for k in range(1, 8)})
    assert hits["typed_pct"] == 0.0 and hits["fc_pct"] == hits["plain_pct"] > 30
    assert hits["fc_hour_pct"] == hits["plain_hour_pct"]
