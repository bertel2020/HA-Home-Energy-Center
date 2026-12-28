"""The base load: what the house draws day and night, what is known of it, and whether a search helped."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.home_energy_center.baseload import BaseDay, base_of, compare, eur_per_watt, new_round, nights, pace, view
from custom_components.home_energy_center.devicecheck import add_hours
from custom_components.home_energy_center.history import _hours
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 28)
SERVER = {"id": "sensor.server", "name": "Server", "standby_w": 45, "weather": False}


def day(w):
    return BaseDay(low=w, night=5, paid=24 * 0.2, hours=24)


def house(level, n=60, today=TODAY):
    """``level``: the watts of a night, by its date."""
    return {d: day(level(d)) for k in range(1, n + 1) if (d := today - timedelta(days=k))}


def found(w, off=True, name="Verstärker", **more):
    return {"id": name, "name": name, "w": w, "off": off, "at": "2026-12-28", **more}


def test_base_known_and_open():
    x = view(house(lambda d: 310.0), {"found": [found(38), found(24, False, "Router")]}, [SERVER], TODAY)
    assert (x["base_w"], x["known_w"], x["open_w"], x["off_w"]) == (310, 107, 203, 38)
    assert x["eur_w"] == pytest.approx(0.2 * 8.76) and x["base_eur"] == pytest.approx(310 * 0.2 * 8.76, abs=0.01)
    assert len(x["nights"]) == 28 and x["nights"][-1] == {"d": "2026-12-27", "w": 310}


def test_a_metered_device_counts_once():
    x = view(house(lambda d: 310.0), {"found": [found(44, name=" server ")]}, [SERVER], TODAY)
    assert x["known_w"] == 45 and x["found"][0]["meter"] and x["off_w"] == 0


def test_heating_is_no_base_load():
    assert view(house(lambda d: 310.0), {}, [{**SERVER, "weather": True}], TODAY)["known_w"] == 0


def test_more_known_than_measured_leaves_nothing_open():
    assert view(house(lambda d: 30.0), {}, [SERVER], TODAY)["open_w"] == 0


def test_one_loud_night_changes_nothing_and_empty_days_are_left_out():
    low = nights(house(lambda d: 900.0 if d == TODAY - timedelta(days=3) else 300.0))
    assert base_of(low, TODAY) == 300
    away = {TODAY - timedelta(days=k) for k in range(1, 8)}
    assert base_of(nights(house(lambda d: 90.0 if d in away else 300.0), away), TODAY - timedelta(days=1)) == 300


def test_too_few_nights_or_none_at_all():
    x = view(house(lambda d: 310.0, 6), {}, [], TODAY)
    assert x["base_w"] is None and x["open_w"] is None and (x["have"], x["need"]) == (6, 7)
    assert view({}, {}, [], TODAY)["eur_w"] is None and eur_per_watt({}) is None


def test_two_weeks_later():
    done = TODAY - timedelta(days=14)
    store = {"found": [found(38), found(24, False, "Router")], "day": done.isoformat(), "before": 310.0}
    days = house(lambda d: 252.0 if d > done else 310.0)
    x = view(days, store, [], TODAY)
    assert (x["result"]["kind"], x["result"]["before"], x["result"]["after"], x["result"]["w"]) == ("less", 310, 252, 58)
    assert x["found"][0]["gone"] and x["known_w"] == 24 and x["off_w"] == 0
    # A day too early there is only the day it will be known.
    early = view(house(lambda d: 310.0, today=TODAY - timedelta(days=1)), store, [], TODAY - timedelta(days=1))
    assert early["result"] is None and early["due"] == TODAY.isoformat()


def test_nothing_changed_is_said():
    store = {"found": [found(38)], "day": (TODAY - timedelta(days=20)).isoformat(), "before": 310.0}
    x = view(house(lambda d: 306.0), store, [], TODAY)
    assert x["result"]["kind"] == "same" and not x["found"][0]["gone"] and x["off_w"] == 38


def test_what_must_stay_on_brings_no_comparison():
    store = {"found": [found(24, False)], "day": (TODAY - timedelta(days=20)).isoformat(), "before": 310.0}
    assert compare(nights(house(lambda d: 200.0)), store, TODAY) is None


def test_searching_on_starts_a_new_comparison():
    done = TODAY - timedelta(days=20)
    store = {"found": [found(38)], "day": done.isoformat(), "before": 310.0, "told": True}
    low = nights(house(lambda d: 272.0 if d > done else 310.0))
    new_round(store, low, TODAY)
    assert store["found"][0]["gone"] is True and store["before"] == 272 and store["told"] is False
    # Within the same search the nights before its first day stay the measure.
    store["found"].append(found(14, name="Trafo"))
    store["day"] = TODAY.isoformat()
    new_round(store, {d: 100.0 for d in low}, TODAY)
    assert store["before"] == 272


def test_how_often_the_meter_reports():
    fast = [1000 + 2 * k for k in range(30)]
    assert pace(fast, 1060, 0) == {"s": 2, "ok": True}
    assert pace([300 * k for k in range(10)], 2701, 0) == {"s": None, "ok": False}
    assert pace([1000 + 60 * k for k in range(8)], 1430, 0)["ok"] is False
    assert pace([], 60, 0) == {"s": None, "ok": None}  # just started: no verdict yet


def test_from_the_hours():
    """The car and the heating are no base load; the sun makes a steady kWh cheaper."""
    tz = ZoneInfo("Europe/Berlin")
    conf = {"grid_power": "g", "pv_power": ["pv"], "ev_power": "ev", "consumers": ["hp"]}
    start = dt_util.start_of_local_day(date(2026, 12, 1)).replace(tzinfo=tz)
    hours = list(_hours(start, start + timedelta(days=1)))
    means = {"g": {}, "pv": {}, "ev": {}, "hp": {}}
    for t in hours:
        h = t.astimezone(tz).hour
        means["ev"][t], means["hp"][t] = (3000.0 if h < 5 else 0.0), 500.0
        means["pv"][t] = 1000.0 if h in (11, 12) else 0.0
        means["g"][t] = 200.0 + means["ev"][t] + means["hp"][t] - means["pv"][t]
    base = {}
    add_hours({}, conf, means, hours, tz, lambda t: 0.3, base, ["hp"])
    (x,) = base.values()
    assert x.low == pytest.approx(200) and x.hours == 24 and x.night == 5
    assert x.paid == pytest.approx(22 * 0.3)
