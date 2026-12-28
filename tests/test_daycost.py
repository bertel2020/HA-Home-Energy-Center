"""Why a day cost more or less: the parts always add up, and only what carries the difference is named."""

from datetime import date, timedelta

import pytest

from custom_components.home_energy_center.daycost import DayHours, comparable, explain, split, verdict

DRYER = {"id": "sensor.dryer", "name": "Trockner", "sym": "dryer", "icon": None}
HEAT = {"id": "sensor.heat", "name": "Wärmepumpe", "sym": "heatpump", "icon": None}


def day(base=0.3, dryer=0.0, heat=0.0, ev=0.0, sun=0.0, price=0.30, feed=0.08, skip=()):
    """A day with even base load, the dryer at 18, the car at 2, the heat pump all day, sun 10 to 15."""
    out = DayHours()
    for h in range(24):
        if h in skip:
            continue
        dev = {"sensor.dryer": dryer if h == 18 else 0.0, "sensor.heat": heat / 24}
        car, pv = ev if h == 2 else 0.0, sun / 6 if 10 <= h < 16 else 0.0
        house = base + car + sum(dev.values())
        p = price(h) if callable(price) else price
        out.add(h, imp=max(0, house - pv), exp=max(0, pv - house), house=house, ev=car, dev=dev, price=p, feed=feed)
    return out


def total(x):
    return sum(i["eur"] for i in x["items"]) + x["rest"]["eur"]


def test_parts_always_add_up():
    other = [day(sun=12), day(dryer=1, sun=3), day(ev=8), day(base=0.5, heat=9, price=lambda h: 0.1 + h / 100), day(sun=20, price=-0.02)]
    for x in (day(dryer=3, ev=12), day(sun=30), day(price=lambda h: -0.05 if h == 2 else 0.4, ev=11), day(base=0.1, heat=20, sun=5)):
        parts = split(x, other, ["sensor.dryer", "sensor.heat"])
        assert sum(parts.values()) == pytest.approx(x.cost - sum(o.cost for o in other) / 5)
        got = explain(x, other, [DRYER, HEAT])
        assert total(got) == pytest.approx(got["diff"]) and got["diff"] == pytest.approx(x.cost - sum(o.cost for o in other) / 5, abs=0.011)


def test_the_car_is_the_reason():
    got = explain(day(ev=10), [day(ev=0.5), day(), day(), day(), day()], [DRYER])
    assert (got["kind"], got["n"]) == ("more", 5)
    assert got["items"][0]["k"] == "car" and got["items"][0]["now"] == 10 and got["items"][0]["usual"] == 0.1
    assert got["items"][0]["eur"] == pytest.approx(9.9 * 0.3, abs=0.01) and got["why"] == [0]


def test_two_reasons_and_never_a_small_second_one():
    usual = [day() for _ in range(5)]
    two = explain(day(ev=6, dryer=4), usual, [DRYER])
    assert [two["items"][i]["k"] for i in two["why"]] == ["car", "dev"]
    one = explain(day(ev=9, dryer=1), usual, [DRYER])
    assert [one["items"][i]["k"] for i in one["why"]] == ["car"]


def test_as_much_as_usual_names_no_reason():
    got = explain(day(dryer=1), [day() for _ in range(5)], [DRYER])
    assert got["kind"] == "same" and got["why"] == [] and not got["others"]
    assert verdict(10, 9) == "same" and verdict(1.4, 1.0) == "same" and verdict(1.6, 1.0) == "more" and verdict(-1, 1) == "less"


def test_devices_without_a_meter():
    got = explain(day(base=0.6), [day() for _ in range(5)], [DRYER])
    assert got["kind"] == "more" and got["why"] == [] and got["others"]
    assert got["rest"]["now"] == pytest.approx(14.4) and got["rest"]["usual"] == pytest.approx(7.2)
    alone = explain(day(base=0.6), [day() for _ in range(5)], [])
    assert alone["others"]


def test_sun_and_price():
    dull = explain(day(sun=0), [day(sun=12) for _ in range(5)], [])
    assert dull["items"][0]["k"] == "sun" and dull["items"][0]["now"] == 0 and dull["why"] == [0]
    dear = explain(day(price=0.45), [day() for _ in range(5)], [])
    (x,) = dear["items"]
    assert x["k"] == "price" and x["now"] == pytest.approx(0.45) and x["usual"] == pytest.approx(0.3)
    assert explain(day(ev=9), [day() for _ in range(5)], [])["items"][-1]["k"] != "price"


def test_a_summer_day_that_earns_money():
    got = explain(day(sun=40), [day(sun=20) for _ in range(5)], [])
    assert got["cost"] < 0 and got["kind"] == "less" and got["items"][0]["k"] == "sun" and got["items"][0]["eur"] < 0


def test_colder_is_said_only_with_the_heating_in_front():
    usual = [day(heat=5) for _ in range(5)]
    assert explain(day(heat=20), usual, [HEAT], colder=6.04)["colder"] == 6.0
    assert explain(day(heat=20), usual, [HEAT], colder=-4)["colder"] is None
    assert explain(day(heat=20), usual, [HEAT], colder=0.5)["colder"] is None
    assert explain(day(heat=20), usual, [HEAT])["colder"] is None
    assert explain(day(heat=5, ev=12), usual, [HEAT], colder=6)["colder"] is None


def test_the_missing_hour_in_march_and_the_double_one_in_october():
    march = day(skip=(2,))
    assert march.whole and not day(skip=(2, 3)).whole
    got = explain(march, [day() for _ in range(5)], [])
    assert got["kind"] == "same" and all(x["k"] != "price" for x in got["items"])
    october = day()
    october.add(2, imp=0.3, exp=0, house=0.3, ev=0, dev={}, price=0.3, feed=0.08)
    assert october.whole and october.house[2] == pytest.approx(0.6)
    no_price = day()
    no_price.price[4] = None
    assert not no_price.whole


def test_comparable_days():
    d = date(2026, 12, 22)  # a Tuesday
    work = {d - timedelta(days=k): (d - timedelta(days=k)).weekday() < 5 for k in range(29)}
    away = {date(2026, 12, 21)}
    got = comparable(d, work, away)
    assert len(got) == 19 and all(x.weekday() < 5 for x in got) and date(2026, 12, 21) not in got and d not in got
