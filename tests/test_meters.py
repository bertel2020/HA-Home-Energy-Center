"""Counters (kWh) as hourly values: gaps, falls, the first row and who plays which part."""

from datetime import datetime, timedelta

import pytest

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.history import meter_series, normalize_changes

HOUR = timedelta(hours=1)
T0 = datetime(2026, 12, 1, 0, tzinfo=dt_util.UTC)


def _rows(changes, states=None):
    states = states or [None] * len(changes)
    return [{"start": (T0 + HOUR * i).timestamp(), "change": c, "state": s} for (i, c), s in zip(changes, states)]


def test_a_gap_counts_only_where_the_power_missed_all_of_it() -> None:
    rows = _rows([(0, 1.0), (1, 1.0), (4, 6.0)])
    # The power has hour 2, not hour 3: the catch-up at hour 4 holds hour 2 as well and would count it twice.
    assert T0 + HOUR * 4 not in meter_series(rows, {T0 + HOUR * 2: 500.0})
    # Gone as well: the catch-up is all there is.
    assert meter_series(rows, {})[T0 + HOUR * 4] == 6000.0


def test_a_small_fall_is_taken_off_the_next_hours() -> None:
    rows = _rows([(0, 1.0), (1, -0.05), (2, 1.05), (3, 1.0)], [100.0, 99.95, 101.0, 102.0])
    got = [w for _, w in sorted(meter_series(rows, {}).items())]
    assert got == pytest.approx([1000.0, 0.0, 1000.0, 1000.0])
    assert sum(got) == pytest.approx(3000.0)


def test_a_daily_counter_starting_over_counts_nothing_that_hour() -> None:
    rows = _rows([(0, 2.0), (1, -5.0), (2, 0.5)], [5.0, 0.0, 0.5])
    assert [w for _, w in sorted(meter_series(rows, {}).items())] == [2000.0, 0.0, 500.0]


def test_a_fall_is_owed_for_a_day_at_most() -> None:
    rows = [{"start": (T0 + HOUR * i).timestamp(), "change": c, "state": 100.0} for i, c in ((0, -1.0), (30, 2.0))]
    assert [c for _, c in normalize_changes(rows)] == [0.0, 2.0]
    within = [{"start": (T0 + HOUR * i).timestamp(), "change": c, "state": 100.0} for i, c in ((0, -1.0), (20, 2.0))]
    assert [c for _, c in normalize_changes(within)] == [0.0, 1.0]


def test_the_first_row_without_one_before_it_is_dropped() -> None:
    # The query starts an hour early; a counter that begins later has its whole sum in its first row.
    rows = _rows([(2, 5000.0), (3, 1.0)])
    assert meter_series(rows, {}, start=T0 + HOUR) == {T0 + HOUR * 3: 1000.0}
    # The hour in front only tells the gap; it is not given.
    lead = _rows([(0, 7.0), (1, 1.0)])
    assert meter_series(lead, {}, start=T0 + HOUR) == {T0 + HOUR: 1000.0}


def test_a_pv_or_storage_catch_up_needs_one_of_the_grid_too() -> None:
    rows = _rows([(0, 1.0), (1, 1.0), (4, 8.0)])
    # The grid comes from its power in those hours: the catch-up alone would make up house use.
    assert T0 + HOUR * 4 not in meter_series(rows, {}, lumps=False, grid_lumps=set())
    assert T0 + HOUR * 4 not in meter_series(rows, {}, lumps=False)
    # Both grid counters caught up in the same hour: the whole is there, and it counts.
    assert meter_series(rows, {}, lumps=False, grid_lumps={T0 + HOUR * 4})[T0 + HOUR * 4] == 8000.0
    # Hours without a gap are not touched.
    assert meter_series(rows, {}, lumps=False)[T0 + HOUR] == 1000.0


def test_the_parts_of_the_counters() -> None:
    from custom_components.home_energy_center.history import _meter_roles

    conf = {
        "grid_power": "g", "grid_import_energy": "imp", "grid_export_energy": "exp",
        "battery_power": "bat", "battery_charge_energy": "bat_in",  # half a pair: not read
        "balcony_pv": "bk_pv", "balcony_charge_energy": "bk_in", "balcony_discharge_energy": "bk_out",  # no storage power
        "pv_power": ["roof"], "pv_extras": {"roof": {"energy": "roof_kwh"}, "bk_pv": {"energy": "bk_kwh"}},
        "ev_energy": "wallbox_kwh",  # without the car's power
        "consumers": ["heat", "dryer"], "consumer_meters": {"heat": "heat_kwh", "gone": "gone_kwh"},
    }
    got = [(r.meter, r.power, r.role, r.lumps) for r in _meter_roles(conf)]
    assert got == [
        ("imp", "g", "grid_import", True), ("exp", "g", "grid_export", True),
        ("roof_kwh", "roof", "pv", False), ("bk_kwh", "bk_pv", "pv", False),
        ("wallbox_kwh", None, "ev", True), ("heat_kwh", "heat", "consumer", True),
    ]
    # With the storage's power the balcony pair is read, after the home battery's.
    full = {**conf, "battery_discharge_energy": "bat_out", "balcony_power": "bk"}
    assert [r.role for r in _meter_roles(full)][2:6] == ["battery_charge", "battery_discharge", "balcony_charge", "balcony_discharge"]
    # A storage power without the balcony modules is no balcony storage: its counters are not read.
    no_modules = {k: v for k, v in full.items() if k != "balcony_pv"}
    assert "balcony_charge" not in [r.role for r in _meter_roles(no_modules)]
    # A counter in two places counts in the first one.
    twice = {**conf, "consumer_meters": {"heat": "imp"}}
    assert [r.role for r in _meter_roles(twice) if r.meter == "imp"] == ["grid_import"]
    assert _meter_roles({}) == []


# ---------------------------------------------------------------- sums from the counters, the shape from the power

from types import SimpleNamespace  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

from custom_components.home_energy_center.balance import _period  # noqa: E402
from custom_components.home_energy_center.calibrate import ForecastLog  # noqa: E402
from custom_components.home_energy_center.history import (  # noqa: E402
    _inputs_at, _pv_at, build_timeline, calibrate_forecast,
)
from custom_components.home_energy_center.model import compute  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
DAYS_START = datetime(2026, 11, 30, 0, tzinfo=TZ).astimezone(dt_util.UTC)


def _hours_until_now(fn) -> dict[datetime, float]:
    return {t: fn(t.astimezone(TZ)) for t in (DAYS_START + HOUR * i for i in range(8 * 24 + 10))}


def test_a_pv_counter_gives_the_sum_and_the_power_the_shape() -> None:
    noon = lambda w: (lambda t: w if t.hour == 12 else 0.0)  # noqa: E731
    means = {"g": _hours_until_now(lambda t: 500.0), "roof": _hours_until_now(noon(2000.0)),
             "bkw": _hours_until_now(noon(500.0)), "roof_kwh": _hours_until_now(noon(2100.0))}
    conf = {"grid_power": "g", "pv_power": ["roof", "bkw"], "pv_extras": {"roof": {"energy": "roof_kwh"}}}
    t = datetime(2026, 12, 7, 12, tzinfo=TZ).astimezone(dt_util.UTC)
    assert _pv_at(conf, means, "roof", t) == 2100.0 and _pv_at(conf, means, "roof", t, counters=False) == 2000.0
    out = build_timeline(conf, means, {datetime(2026, 12, 9, 11, tzinfo=dt_util.UTC): 1000.0}, NOW, TZ, lambda t: 0.3, lambda t: 0.08)
    assert out["totals"]["yesterday"]["pv_kwh"] == 2.6 and out["totals"]["yesterday"]["pv_by"] == {"roof": 2.1, "bkw": 0.5}
    # The forecast is split as the powers were: 2.0 to 0.5, not 2.1 to 0.5.
    fc = next(h for h in out["hours"] if h["t"] == "2026-12-09T11:00:00+00:00")
    assert fc["pv"] == [800.0, 200.0]

    # The forecast's calibration measures the power.
    seen: list[float | None] = []

    class Log(ForecastLog):
        def settle(self, now, measured):
            seen.append(measured(t))
            return False

    coordinator = SimpleNamespace(forecast_log=Log(), save_forecast_log=lambda: None)
    calibrate_forecast(coordinator, conf, means, {t: 1000.0}, NOW, TZ, ["x"])
    assert seen == [2500.0]


def test_a_wallbox_counter_without_the_cars_power() -> None:
    t = datetime(2026, 12, 7, 3, tzinfo=dt_util.UTC)
    conf = {"grid_power": "g", "ev_energy": "wb_kwh"}
    means = {"g": {t: 7500.0}, "wb_kwh": {t: 7000.0}}
    got = _period(conf, means, t, t + HOUR, lambda t: 0.3, lambda t: 0.08, lambda t: 0.0, None)
    assert got["ev_kwh"] == 7.0 and got["house_kwh"] == 7.5
    # The shape takes the counter too, there being no power.
    assert _inputs_at(conf, means, t, counters=False).ev == 7000.0


def test_a_devices_counter_gives_the_sum_and_its_power_the_runs() -> None:
    conf = {"grid_power": "g", "consumers": ["heat"]}
    means = {"g": _hours_until_now(lambda t: 1000.0), "heat": _hours_until_now(lambda t: 400.0)}
    t = datetime(2026, 12, 7, 9, tzinfo=TZ).astimezone(dt_util.UTC)
    timeline = lambda c, m: build_timeline(c, m, {}, NOW, TZ, lambda t: 0.3, lambda t: 0.08)  # noqa: E731
    plain = timeline(conf, means)["totals"]["yesterday"]["rest_kwh"]
    metered = {**conf, "consumer_meters": {"heat": "heat_kwh"}}
    with_meter = {**means, "heat_kwh": {t: 500.0}}
    assert timeline(metered, with_meter)["totals"]["yesterday"]["rest_kwh"] == round(plain - 0.1, 3)
    assert _inputs_at(metered, with_meter, t, counters=True).consumers == {"heat": 500.0}
    assert _inputs_at(metered, with_meter, t, counters=False).consumers == {"heat": 400.0}


def test_the_shape_takes_the_grid_counters_where_the_power_is_missing() -> None:
    t = datetime(2026, 12, 7, 3, tzinfo=dt_util.UTC)
    conf = {"grid_power": "g", "grid_import_energy": "imp", "grid_export_energy": "exp", "battery_power": "bat",
            "battery_charge_energy": "bat_in", "battery_discharge_energy": "bat_out"}
    means = {"imp": {t: 800.0}, "exp": {t: 100.0}, "bat": {t: 0.0}, "bat_in": {t: 50.0}, "bat_out": {t: 50.0}}
    form = _inputs_at(conf, means, t, counters=False)
    assert (form.grid_import, form.grid_export) == (800.0, 100.0) and compute(form).house == 700.0
    # The storage's power has the hour: the shape takes it, its counters stay out.
    assert (form.battery_charge, form.battery_discharge) == (None, None)
    # With the grid's power the shape goes by it alone.
    both = {**means, "g": {t: 650.0}}
    form = _inputs_at(conf, both, t, counters=False)
    assert (form.grid_import, form.grid_export, compute(form).house) == (None, None, 650.0)
    assert compute(_inputs_at(conf, both, t, counters=True)).house == 700.0


def test_a_yield_counter_that_does_not_add_up_falls_back_to_the_power() -> None:
    t = datetime(2026, 12, 7, 12, tzinfo=dt_util.UTC)
    conf = {"grid_power": "g", "pv_power": ["roof"], "pv_extras": {"roof": {"energy": "roof_kwh"}}}
    # 700 W fed in while the counter, late, still says nothing: the house would give 700 W.
    means = {"g": {t: -700.0}, "roof": {t: 800.0}, "roof_kwh": {t: 0.0}}
    snap = compute(_inputs_at(conf, means, t, counters=True))
    assert snap.house == 100.0 and snap.pv_total == 800.0 and "pv_meter_mismatch" in snap.warnings
    # Where the counter adds up it stays, and the power does not count.
    means["roof_kwh"][t] = 900.0
    snap = compute(_inputs_at(conf, means, t, counters=True))
    assert snap.house == 200.0 and snap.warnings == []


def test_hours_taken_from_the_power_are_marked() -> None:
    conf = {"grid_power": "g", "grid_import_energy": "imp", "grid_export_energy": "exp",
            "battery_power": "bat", "battery_charge_energy": "bat_in", "battery_discharge_energy": "bat_out"}
    means = {"g": _hours_until_now(lambda t: 500.0), "bat": _hours_until_now(lambda t: 0.0),
             "imp": _hours_until_now(lambda t: 500.0), "exp": _hours_until_now(lambda t: 0.0),
             "bat_in": _hours_until_now(lambda t: 0.0)}  # the discharge counter has never had an hour
    gap = datetime(2026, 12, 8, 3, tzinfo=TZ).astimezone(dt_util.UTC)
    del means["imp"][gap]
    out = build_timeline(conf, means, {}, NOW, TZ, lambda t: 0.3, lambda t: 0.08)
    assert out["meters_missing"] == ["bat_out"]
    marked = {h["hour"]: h["from_power"] for h in out["hours"] if h.get("from_power") and h["day"] == "2026-12-08"}
    assert marked[3] == ["imp", "bat_in", "bat_out"] and marked[2] == ["bat_in", "bat_out"]
    assert out["totals"]["today"]["from_power_hours"] == 10 and out["totals"]["today"]["house_kwh"] == 5.0
    # Without counters in the settings nothing of it is there.
    plain = build_timeline({"grid_power": "g"}, means, {}, NOW, TZ, lambda t: 0.3, lambda t: 0.08)
    assert "meters_missing" not in plain and "from_power_hours" not in plain["totals"]["today"]
    assert not any("from_power" in h for h in plain["hours"])
