"""The plant check: what a storage holds, what a roof yields, and when less of it is worth a notice."""

from datetime import date, datetime, timedelta, timezone
from math import pi, sin
from zoneinfo import ZoneInfo

import pytest

from custom_components.home_energy_center.history import _hours
from custom_components.home_energy_center.plantcheck import (
    HOLD, DayYield, Readings, add_hours, capacity, evaluate, find_runs, reach, stores_of,
)

TODAY = date(2026, 12, 28)
TZ = ZoneInfo("Europe/Berlin")
SOUTH, WEST, BALCONY = "sensor.south", "sensor.west", "sensor.balcony"
HOME = {"battery_power": "sensor.bat", "battery_soc": "sensor.soc", "battery_capacity": 10.0, "battery_efficiency": 90}
ROOFS = {"pv_power": [SOUTH, WEST]}


def ago(n):
    return TODAY - timedelta(days=n)


def sun(d):
    """The kWh of a day: high in summer, with clouds that come and go."""
    clear = 14 + 14 * (1 + sin((d.timetuple().tm_yday - 80) / 365 * 2 * pi))
    return clear * (1.0 if d.toordinal() % 7 < 2 else 0.35)


def roof(share=lambda d: 1.0, first=ago(800), **more):
    """``share`` of what the sun gives, per day; None for a day without data."""
    return {d: DayYield(kwh=sun(d) * s, hours=24, **more) for k in range((TODAY - first).days) if (s := share(d := first + timedelta(days=k))) is not None}


def storage(size, first=ago(800), eta=0.9):
    """A storage that is charged from 20 to 90 % by day and discharged at night. ``size``: kWh on a day."""
    out, loss = {}, eta ** 0.5
    for k in range((TODAY - first).days):
        d = first + timedelta(days=k)
        t0, kwh = datetime(d.year, d.month, d.day, 6, tzinfo=timezone.utc), size(d)
        if kwh is None:
            continue
        for h in range(8):  # 10 points an hour, from the middle of one to the middle of the next
            out[t0 + timedelta(hours=h)] = (20.0 + 10 * h, kwh * 100 / loss, 0.0)
        for h in range(8):
            out[t0 + timedelta(hours=9 + h)] = (90.0 - 10 * h, 0.0, kwh * 100 * loss)
    return out


def check(conf, roofs=None, stores=None, memo=None, today=TODAY):
    rows = evaluate(Readings(roofs=roofs or {}, measured=stores or {}), conf, today, memo or {}, TZ)
    return {x["id"]: x for x in rows}


# ---------- a storage ----------


def test_the_capacity_lies_between_both_ways():
    """Charging takes more than the cells hold and discharging gives less: their mean is what the planner needs."""
    runs = find_runs(storage(lambda d: 8.0, ago(10)), TZ)
    assert len(runs) == 20
    assert capacity(runs, ago(10), TODAY) == pytest.approx(8.0)
    assert capacity([r for r in runs if r.charging], ago(10), TODAY) is None
    assert capacity(runs[:4], ago(10), TODAY) is None  # too few to tell


def test_hours_the_counters_missed_come_from_the_power():
    """What a storage gave is the same figure as in the balance."""
    power = storage(lambda d: 8.0)
    counted = {t: h for t, h in power.items() if t.day % 10}
    got = Readings(counted={"battery": counted}, measured={"battery": power})
    x = evaluate(got, HOME, TODAY, {}, TZ)[0]
    assert x["out"] == check(HOME, stores={"battery": power})["battery"]["out"] and x["eta"] == 90


def test_what_is_no_run():
    hour = lambda h: datetime(2026, 6, 1, h, tzinfo=timezone.utc)  # noqa: E731
    down = {hour(h): (90.0 - 10 * h, 0.0, 800.0) for h in range(8)}
    assert [r.kwh for r in find_runs(down, TZ)] == [pytest.approx(8.0)]
    assert find_runs({t: h for t, h in down.items() if t.hour != 4}, TZ) == []  # a gap: neither part is long enough
    assert find_runs({**down, hour(4): (50.0, 200.0, 800.0)}, TZ) == []  # charged in between
    assert find_runs({**down, hour(4): (None, 0.0, 800.0)}, TZ) == []
    # Full, but still taking some: that energy says nothing about the size.
    up = {hour(h): (20.0 + 10 * h, 800.0, 0.0) for h in range(8)} | {hour(8 + h): (90.0, 800.0, 0.0) for h in range(4)}
    assert [r.kwh for r in find_runs(up, TZ)] == [pytest.approx(8.0)]


def test_a_storage_that_ages_as_it_should():
    x = check(HOME, stores={"battery": storage(lambda d: 9.4 if d < ago(200) else 9.2)})["battery"]
    assert (x["state"], x["pct"], x["now"], x["ref"], x["back"]) == ("ok", -2, 9.2, 9.4, 1)
    assert x["eta"] == 90 and x["first"] is None
    assert x["take"] == 9.3 and 9.2 < x["avg"] < 9.4  # the mean of a year, not today's value
    assert x["out"] == pytest.approx(365 * 9.3 * 0.8 * 0.95, rel=0.02)
    assert [m["m"] for m in x["months"]][::11] == ["2026-01", "2026-12"] and x["months"][0]["y"] == 2025


def test_a_storage_that_loses_much():
    x = check(HOME, stores={"battery": storage(lambda d: 9.5 if d < ago(60) else 7.6)})["battery"]
    assert (x["state"], x["pct"]) == ("high", -20)
    assert ago(60) <= date.fromisoformat(x["since"]) <= ago(40)


def test_what_is_worth_taking_over():
    take = lambda conf, size=9.0, first=ago(800): check({**HOME, **conf}, stores={"battery": storage(lambda d: size, first)})["battery"]["take"]  # noqa: E731
    assert take({}) == 9.0
    assert take({"battery_capacity": None}) == 9.0
    assert take({"battery_capacity": 9.2}) is None  # close enough
    assert take({"battery_capacity_entity": "sensor.cap"}) is None  # it comes from an entity
    assert take({}, 4.0) is None and take({}, 14.0) is None  # that far off, a sensor is not what it seems
    assert take({}, first=ago(200)) is None  # winter and summer differ: only after a year


def test_counters_unless_they_are_too_coarse():
    fine, power = storage(lambda d: 9.0), storage(lambda d: 8.0)
    now = lambda counted: evaluate(Readings(counted={"battery": counted}, measured={"battery": power}), HOME, TODAY, {}, TZ)[0]["now"]  # noqa: E731
    assert now(fine) == 9.0
    assert now({t: h for t, h in fine.items() if t.date() >= ago(90)}) == 8.0  # not there for long: one source for both years
    assert now({t: (h[0], 1000.0 if h[1] and t.hour % 3 else 0.0, 0.0) for t, h in fine.items()}) == 8.0


def test_a_new_storage():
    x = check(HOME, stores={"battery": storage(lambda d: 9.0, ago(22))})["battery"]
    assert (x["state"], x["now"], x["pct"], x["take"], x["first"]) == ("new", 9.0, None, None, ago(22).isoformat())
    assert check(HOME)["battery"]["state"] == "few"


# ---------- a roof ----------


def test_roofs_as_ever():
    got = check(ROOFS, {SOUTH: roof(), WEST: roof()})
    assert {x["state"] for x in got.values()} == {"ok"} and got[SOUTH]["pct"] == 0


def test_a_string_that_fails():
    got = check(ROOFS, {SOUTH: roof(sent=1.0, known=4.0), WEST: roof(lambda d: 0.67 if d >= ago(70) else 1.0, sent=1.0, known=4.0)})
    x = got[WEST]
    assert (x["state"], x["pct"], x["other"]) == ("high", -33, {"id": SOUTH, "pct": 0})
    assert x["lost_kwh"] == pytest.approx(0.33 * sum(sun(ago(k)) for k in range(70, 435)), rel=0.05) and x["lost_sent"] == 0.25
    # Alone there is nothing that rules out the weather.
    assert check({"pv_power": [WEST]}, {WEST: roof(lambda d: 0.67 if d >= ago(70) else 1.0)})[WEST]["other"] is None


def test_a_dull_month_is_only_watched():
    """The pattern of two false alarms on real data: a month without a clear day, over before two weeks are full."""
    # The best three of thirty days: they fall off once the last clear ones are out of the window.
    x = check(ROOFS, {WEST: roof(lambda d: 0.6 if d >= ago(36) else 1.0), SOUTH: roof()})[WEST]
    assert x["state"] == "watch" and 1 <= x["days"] < HOLD and x["since"] is None
    x = check(ROOFS, {WEST: roof(lambda d: 0.6 if ago(40) <= d < ago(10) else 1.0), SOUTH: roof()})[WEST]
    assert x["state"] == "ok"


def test_a_fault_stays_one_after_a_year():
    """Less for longer than a year: compared with the last good year, not with itself."""
    x = check(ROOFS, {WEST: roof(lambda d: 0.67 if d >= ago(500) else 1.0, ago(1300))})[WEST]
    assert (x["state"], x["back"]) == ("high", 2) and x["pct"] in (-32, -33, -34)
    assert x["months"][-1]["y"] == 2024
    # For that the reading reaches back far enough.
    assert reach(TODAY, []) == date(2024, 11, 27)
    assert reach(TODAY, [ago(500)]) == ago(500 + 365 + 90)


def test_repaired():
    assert check(ROOFS, {WEST: roof(lambda d: 0.67 if ago(200) <= d < ago(40) else 1.0)})[WEST]["state"] == "ok"


def test_all_right_until_it_gets_worse():
    worse = lambda share, fine: check(ROOFS, {WEST: roof(lambda d: share if d >= ago(70) else 1.0)}, memo={WEST: {"fine": fine}})[WEST]["state"]  # noqa: E731
    assert worse(0.8, 0.8) == "fine" and worse(0.72, 0.8) == "fine"
    assert worse(0.6, 0.8) == "high"


def test_compared_anew():
    memo = {WEST: {"from": TODAY.isoformat()}}
    x = check(ROOFS, {WEST: roof(lambda d: 0.67 if d >= ago(70) else 1.0)}, memo=memo)[WEST]
    assert (x["state"], x["pct"], x["ref"]) == ("anew", None, None) and x["now"]
    assert all(m["prev"] is None for m in x["months"]) and x["months"][0]["v"]
    # A year and a month later there is something to compare with again.
    memo[WEST]["from"] = ago(400).isoformat()
    assert check(ROOFS, {WEST: roof(lambda d: 0.67 if d >= ago(420) else 1.0)}, memo=memo)[WEST]["state"] == "ok"


def test_too_little_to_tell():
    assert check(ROOFS, {WEST: roof(first=ago(200))})[WEST]["state"] == "new"
    assert check(ROOFS, {WEST: roof(first=ago(200))})[WEST]["first"] == ago(200).isoformat()
    assert check(ROOFS, {WEST: roof(lambda d: None if d >= ago(30) and d.day % 2 else 0.5 if d >= ago(30) else 1.0)})[WEST]["state"] == "few"
    assert check(ROOFS)[WEST]["state"] == "few"


def test_a_throttled_roof_gets_no_verdict():
    """Zero export: the yield follows the house."""
    days = roof(lambda d: 0.6 if d >= ago(70) else 1.0)
    for d, u in days.items():
        u.held = 4 if d >= ago(70) and d.day % 3 == 0 else 0
    x = check(ROOFS, {WEST: days})[WEST]
    assert x["state"] == "held" and x["now"]


def test_balcony_modules_are_only_shown():
    x = check({"balcony_pv": BALCONY}, {BALCONY: roof(lambda d: 0.3 if d >= ago(70) else 1.0)})[BALCONY]
    assert (x["state"], x["pct"], x["other"]) == ("show", None, None) and x["now"]
    assert all(m["prev"] is None for m in x["months"])


# ---------- from the hours ----------


def test_what_the_hours_become():
    conf = {**HOME, "battery_invert": True, "pv_power": [SOUTH], "grid_power": "sensor.grid", "balcony_pv": BALCONY, "balcony_power": "sensor.bank",
            "balcony_soc": "sensor.banksoc", "pv_extras": {SOUTH: {"energy": "sensor.south_kwh"}},
            "batteries": [{"id": "bat2", "battery_power": "sensor.bat2"}, {"id": "bat3", "battery_power": "sensor.bat3", "battery_soc": "sensor.soc3"}]}
    assert [s.id for s in stores_of(conf)] == ["battery", "bat3", "balcony"]  # without a charge level nothing can be measured
    start = datetime(2026, 6, 1, tzinfo=TZ)
    a, b, c, *_ = hours = _hours(start, start + timedelta(days=1))
    means = {
        SOUTH: dict.fromkeys(hours, 80000.0), "sensor.south_kwh": dict.fromkeys(hours, 2000.0),  # a power sensor in the wrong unit
        BALCONY: {a: 500.0, b: 500.0}, "sensor.bank": {a: 100.0, b: 700.0, c: 50.0}, "sensor.banksoc": {a: 40.0},
        "sensor.grid": {a: -900.0, b: 0.0, c: 300.0}, "sensor.bat": {a: 800.0, b: 0.0, c: -600.0}, "sensor.soc": {a: 50.0, b: 58.0, c: 58.0},
    }
    got = Readings()
    add_hours(got, conf, means, hours, TZ)
    (day,) = got.roofs[SOUTH].values()
    assert (day.kwh, day.hours, day.sent, day.known, day.held) == (48.0, 24, 2.0, 6.0, 0)
    assert got.measured["battery"][a] == (50.0, 800.0, 0.0) and got.measured["battery"][c] == (58.0, 0.0, 600.0)
    # The balcony storage's cells: what it gives the house less what its modules make.
    assert got.measured["balcony"] == {a: (40.0, 400.0, 0.0), b: (None, 0.0, 200.0)}
    assert not got.counted
    # Nothing over the meter and into the storages, and still sun: throttled.
    means.update({"sensor.bank": {b: 0.0}, "sensor.bat3": {b: 0.0}, "sensor.bat2": {b: 0.0}})
    got = Readings()
    add_hours(got, conf, means, hours, TZ)
    assert got.roofs[SOUTH][date(2026, 6, 1)].held == 1
