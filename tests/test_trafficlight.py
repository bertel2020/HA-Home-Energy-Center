"""The energy light: what an hour costs, which colour it gets and how long a colour stays."""

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.home_energy_center.trafficlight import Hold, Hour, as_dict, hours_ahead, judge

T0 = datetime(2026, 6, 1, 9, tzinfo=timezone.utc)
NOW = T0 + timedelta(minutes=20)
H = timedelta(hours=1)


def _rows(prices, spare=None):
    spare = spare or [0.0] * len(prices)
    return [{"t": (T0 + i * H).isoformat(), "price": p, "spare": s} for i, (p, s) in enumerate(zip(prices, spare, strict=True))]


def _ahead(prices, spare=None, **kw):
    return hours_ahead(_rows(prices, spare), lambda _t: 0.08, NOW, **kw)


def _colors(light):
    return [h.color for h in light.hours]


def test_sun_beats_the_price() -> None:
    light = judge(_ahead([0.30] * 24, [1000.0] * 4 + [0.0] * 20), NOW)
    assert light.color == "green" and light.hours[0].cost == pytest.approx(0.08)
    assert light.until == T0 + 4 * H and light.next is None


def test_the_evening_waits_for_the_sun() -> None:
    light = judge(_ahead([0.30] * 24, [0.0] * 16 + [2500.0] * 3 + [0.0] * 5), NOW)
    assert light.color == "red" and light.next == (T0 + 16 * H, T0 + 19 * H)
    assert light.best.t == T0 + 16 * H and light.worst.t == T0


def test_the_next_good_time_is_not_this_one() -> None:
    light = judge(_ahead([0.1, 0.1, 0.4, 0.4, 0.1, 0.4]), NOW)
    assert light.color == "green" and light.until == T0 + 2 * H and light.next == (T0 + 4 * H, T0 + 5 * H)


def test_one_price_all_day_is_yellow() -> None:
    light = judge(_ahead([0.32] * 24), NOW)
    assert light.flat and set(_colors(light)) == {"yellow"} and light.until is None and light.next is None
    assert judge(_ahead([0.30, 0.339] * 6), NOW).flat
    assert not judge(_ahead([0.30, 0.34] * 6), NOW).flat


def test_the_quarters_of_the_span() -> None:
    light = judge([Hour(T0 + i * H, c) for i, c in enumerate([0.0, 0.25, 0.26, 0.74, 0.75, 1.0])], NOW)
    assert _colors(light) == ["green", "green", "yellow", "yellow", "red", "red"]


def test_half_covered() -> None:
    assert _ahead([0.30] * 6, [500.0] * 6)[0].cost == pytest.approx(0.19)


def test_negative_prices() -> None:
    light = judge(_ahead([-0.05, 0.02, 0.10, 0.20, 0.25, 0.30]), NOW)
    assert light.color == "green" and light.best.cost == pytest.approx(-0.05) and light.hours[-1].color == "red"


def test_hours_without_a_price_are_left_out() -> None:
    hours = _ahead([0.1, 0.1, None, 0.1, 0.3, 0.3, 0.3])
    assert len(hours) == 6
    assert judge(hours, NOW).until == T0 + 2 * H  # a gap ends what is known
    assert judge(_ahead([None, *[0.1] * 8]), NOW) is None  # nothing about now


def test_hours_whose_price_is_not_known_are_left_out() -> None:
    rows = _rows([0.30] * 24)
    for row in rows[8:]:
        row["price_known"] = False
    assert len(hours_ahead(rows, lambda _t: 0.08, NOW)) == 8
    rows[0]["price_known"] = False  # the running hour: only what is measured counts
    assert hours_ahead(rows, lambda _t: 0.08, NOW)[0].t == T0 + H
    assert hours_ahead(rows, lambda _t: 0.08, NOW, price_now=0.2)[0].cost == 0.2


def test_too_few_hours_say_nothing() -> None:
    assert judge(_ahead([0.1, 0.2, 0.3, 0.4, 0.5]), NOW) is None


def test_only_the_next_24_hours_and_none_of_the_past() -> None:
    rows = [{"t": (T0 + i * H).isoformat(), "price": 0.3} for i in range(-12, 40)]
    hours = hours_ahead(rows, lambda _t: 0.08, NOW)
    assert hours[0].t == T0 and len(hours) == 24
    on_the_hour = hours_ahead(rows, lambda _t: 0.08, T0)
    assert on_the_hour[0].t == T0 and len(on_the_hour) == 24


def test_what_is_measured_counts_for_now() -> None:
    hours = _ahead([0.30] * 6, [1000.0] * 6, spare_w=0.0, price_now=0.25)
    assert hours[0].cost == pytest.approx(0.25) and hours[1].cost == pytest.approx(0.08)


def test_a_colour_stays_ten_minutes() -> None:
    hold = Hold()
    assert hold.show("green", NOW) == "green"
    assert hold.show("red", NOW + timedelta(minutes=4)) == "green"
    assert hold.show("red", NOW + timedelta(minutes=10)) == "red"
    assert hold.show(None, NOW + timedelta(minutes=11)) is None
    assert hold.show("green", NOW + timedelta(minutes=12)) == "green"


def test_the_held_colour_is_the_one_shown() -> None:
    light = judge(_ahead([0.4, 0.4, 0.1, 0.1, 0.1, 0.1]), NOW, lambda _c: "green")
    assert light.color == "green" and light.until == T0 + H
    data = as_dict(light)
    assert data["color"] == data["hours"][0]["color"] == "green" and data["next"] == [(T0 + 2 * H).isoformat(), (T0 + 6 * H).isoformat()]
