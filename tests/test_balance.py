"""Month/year balance, tariff comparison and recommendations."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.balance import build_balance
from custom_components.home_energy_center.rates import Tariffs
from custom_components.home_energy_center.recommend import best_window, recommendations

TZ = ZoneInfo("Europe/Berlin")
CONF = {"grid_power": "g", "pv_power": ["pv"], "ev_power": "ev"}


def _means(start, hours, grid, pv, ev=lambda t: 0.0):
    out = {"g": {}, "pv": {}, "ev": {}}
    for i in range(hours):
        t = start + timedelta(hours=i)
        loc = t.astimezone(TZ)
        out["g"][t], out["pv"][t], out["ev"][t] = grid(loc), pv(loc), ev(loc)
    return out


def test_balance_savings_ev_cost_and_dynamic_tariff():
    now = datetime(2026, 12, 3, 0, 10, tzinfo=TZ)  # two full days of December
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    hours = 32 * 24
    # 1 kW from the grid all the time; at noon 2 kW sun, so 1 kW export.
    means = _means(start, hours, lambda t: -1000.0 if t.hour == 12 else 1000.0, lambda t: 2000.0 if t.hour == 12 else 0.0,
                   ev=lambda t: 500.0 if t.hour == 3 else 0.0)
    cheap_night = lambda t: 0.10 if t.astimezone(TZ).hour < 6 else 0.40  # noqa: E731
    b = build_balance(CONF, means, now, TZ, lambda t: 0.30, lambda t: 0.08, cheap_night)

    m = b["month"]
    assert m["hours"] == 48
    assert m["grid_import_kwh"] == 46.0 and m["grid_export_kwh"] == 2.0 and m["pv_kwh"] == 4.0
    assert m["house_kwh"] == 48.0
    assert m["import_cost_eur"] == 13.8 and m["feed_in_eur"] == 0.16 and m["net_cost_eur"] == 13.64
    assert m["savings_eur"] == 0.76  # 48 kWh * 0.30 = 14.40 without PV
    assert m["self_consumption"] == 0.5
    assert m["battery_in_kwh"] == 0.0 and m["battery_out_kwh"] == 0.0
    assert m["ev_kwh"] == 1.0 and m["ev_ct_kwh"] == 30.0
    d = m["dynamic"]
    assert d["hours"] == 48 and d["fixed_eur"] == 13.8
    assert d["dynamic_eur"] == round(12 * 0.10 + 34 * 0.40, 2)  # 6 night hours per day are cheap
    assert b["last_month"]["hours"] == 30 * 24
    assert b["year_label"] == "2026" and b["year"]["hours"] == 32 * 24 - 0
    # Per day for the months, per month for the year: house load by source plus export.
    assert [x["k"] for x in m["series"]] == ["2026-12-01", "2026-12-02"]
    assert m["series"][0] == {"k": "2026-12-01", "sun": 1.0, "bat": 0.0, "grid": 23.0, "exp": 1.0,
                              "pv": 2.0, "house": 24.0, "imp": 23.0, "bat_in": 0.0, "bat_out": 0.0, "ev": 0.5}
    assert len(b["last_month"]["series"]) == 30
    assert [x["k"] for x in b["year"]["series"]] == ["2026-11", "2026-12"]


def test_best_window_needs_consecutive_hours_on_one_day():
    hours = [{"kind": "forecast", "day": "d1", "hour": h, "surplus": s} for h, s in ((10, 200), (11, 900), (12, 1200), (13, 1100), (14, 100))]
    hours += [{"kind": "forecast", "day": "d2", "hour": 0, "surplus": 5000}]
    w = best_window(hours)
    assert (w["from"], w["to"], w["peak"]) == (11, 14, 1200)
    assert best_window([{"kind": "forecast", "day": "d1", "hour": h, "surplus": 100} for h in range(5)]) is None


def test_recommendations_pick_the_relevant_rules():
    history = {
        "hours": [{"kind": "now", "day": "d1", "hour": 9}]
        + [{"kind": "forecast", "day": "d1", "hour": h, "surplus": s} for h, s in ((10, 800), (11, 1500), (12, 1600), (13, 300))],
        "totals": {"yesterday": {"base_load_w": 420, "house_kwh": 30.0, "rest_kwh": 15.0}},
    }
    payload = {
        "price": 0.30,
        "ev": {"min_pv_kw": 1.4, "plan": {"known": True, "done": False, "pv_covers": True, "pv_first": {"day": "today", "hour": 11},
                                          "need_kwh": 5.0, "cost_eur": 1.5, "soc": 70, "km_now": 300, "pv_hours": 2}},
        "sources": {"battery": {"soc": 20, "outlook": {"soc_peak_today": 35, "reserve_at": {"day": "d1", "hour": 19}}}},
    }
    balance = {"month": {"dynamic": {"difference_eur": -6.2, "import_kwh": 210.0, "hours": 200}}}
    tips = recommendations(payload, history, balance)
    ids = [t["id"] for t in tips]
    assert ids == ["ev_wait", "window", "bat_empty", "bat_low", "dynamic", "base_load", "unmetered"]
    assert tips[0]["p"]["when"] == {"day": "today", "hour": 11}
    assert tips[1]["p"] == {"day": "today", "start": 10, "end": 13, "peak_w": 1600}
    assert tips[4]["p"]["cheaper"] is True and tips[4]["p"]["eur"] == 6.2
    assert tips[5]["p"]["year_eur"] == 1103.76  # 420 W all year at 30 ct
    assert all("title" not in t and "text" not in t for t in tips)  # texts come from the panel


def test_recommendations_without_data_are_empty():
    assert recommendations({}, None, None) == []


def test_no_car_tips_while_the_automation_plans_the_car():
    plan = {"known": True, "done": False, "pv_covers": False, "pv_hours": 0, "state": "plugged", "soc": 42, "km_now": 188}
    hours = {"hours": [{"kind": "now", "day": "d1", "hour": 16}]}
    off = recommendations({"ev": {"plan": plan, "schedule": {"auto": False}}}, hours, None)
    assert [t["id"] for t in off] == ["ev_no_sun", "no_window"]
    on = recommendations({"ev": {"plan": plan, "schedule": {"auto": True}}}, hours, None)
    assert [t["id"] for t in on] == ["no_window"]


def test_base_load_says_whether_metered_devices_are_left_out():
    history = {"hours": [], "totals": {"yesterday": {"base_load_w": 420}}}
    tip = lambda payload: next(t for t in recommendations(payload, history, None) if t["id"] == "base_load")  # noqa: E731
    assert tip({"consumers": [{"id": "sensor.heat"}]})["p"]["metered"] is True
    assert tip({})["p"]["metered"] is False


def test_a_guessed_price_is_counted_and_left_out_of_the_comparison():
    now = datetime(2026, 12, 2, 0, 10, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 24, lambda t: 1000.0, lambda t: 0.0)
    price_at = lambda t: 0.30  # noqa: E731
    price_at.known = lambda t: t.astimezone(TZ).hour < 6
    m = build_balance(CONF, means, now, TZ, price_at, lambda t: 0.08, lambda t: 0.20)["month"]
    assert m["price_est_hours"] == 18 and m["import_cost_eur"] == 7.2
    assert m["dynamic"]["hours"] == 6 and m["dynamic"]["fixed_eur"] == 1.8


def test_a_price_without_history_holds_throughout():
    from types import SimpleNamespace

    from custom_components.home_energy_center.history import price_function

    coordinator = SimpleNamespace(conf={"price_entity": "input_number.p"}, newest_price=lambda: 0.3, price_factor=lambda: 1.0, tariffs=Tariffs({}, TZ))
    price = price_function(coordinator, {})
    t = datetime(2026, 12, 1, tzinfo=dt_util.UTC)
    assert price.flat and price.known(t) and price(t) == 0.3
    gaps = price_function(coordinator, {"input_number.p": {t: 0.25}})
    assert not gaps.flat and not gaps.known(t + timedelta(hours=1))


def test_several_pv_systems_are_told_apart_in_the_totals():
    now = datetime(2026, 12, 3, 0, 10, tzinfo=TZ)
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 32 * 24, lambda t: 1000.0, lambda t: 2000.0 if t.hour == 12 else 0.0)
    means["bk"] = {t: (300.0 if t.astimezone(TZ).hour == 12 else 0.0) for t in means["pv"]}
    conf = {**CONF, "pv_power": ["pv", "bk"]}
    m = build_balance(conf, means, now, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]
    assert m["pv_by"] == {"pv": 4.0, "bk": 0.6} and m["pv_kwh"] == 4.6
    # Every day says it too, for the chart split by system.
    assert [d["pv_by"] for d in m["series"]] == [{"pv": 2.0, "bk": 0.3}, {"pv": 2.0, "bk": 0.3}]
    # One system has nothing to tell apart.
    assert build_balance(CONF, means, now, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]["pv_by"] is None
    assert all("pv_by" not in d for d in build_balance(CONF, means, now, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]["series"])


def _charging_only(conf_extra: dict, watts: float = -100.0) -> dict:
    now = datetime(2026, 12, 31, 23, 10, tzinfo=TZ)
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 61 * 24, lambda t: 1000.0, lambda t: 0.0)
    means["bat"] = {t: watts for t in means["g"]}
    conf = {**CONF, "battery_power": "bat", **conf_extra}
    return build_balance(conf, means, now, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]


def test_a_storage_that_never_discharges_gets_the_sign_hint() -> None:
    m = _charging_only({})
    assert m["hours"] >= 720 and m["battery_out_kwh"] < 0.5 and m["battery_in_kwh"] >= 50
    assert m["battery_sign_suspect"] is True
    # Charged less than three times its capacity over the month (a storage kept full), or less than 50 kWh: no hint.
    assert _charging_only({"battery_capacity": 30.0})["battery_sign_suspect"] is False
    assert _charging_only({}, -40.0)["battery_sign_suspect"] is False
    assert _charging_only({"battery_capacity": 10.0})["battery_sign_suspect"] is True
    # Without a storage there is nothing to tell.
    assert build_balance(CONF, _means(datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC), 61 * 24, lambda t: 1000.0, lambda t: 0.0),
                         datetime(2026, 12, 31, 23, 10, tzinfo=TZ), TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]["battery_sign_suspect"] is False


# ---------------------------------------------------------------- storage and PV counters (P1)

from custom_components.home_energy_center.history import _inputs_at, _module_part, _pv_at  # noqa: E402

METERS = {"battery_charge_energy": "bat_in", "battery_discharge_energy": "bat_out"}


def _with_battery(counters: bool, conf_extra: dict | None = None) -> tuple[dict, dict]:
    """Two months: every hour the battery takes 300 W and gives 500 W (net 200 W out), per its counters."""
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 61 * 24, lambda t: 300.0, lambda t: 0.0)
    means["bat"] = {t: 200.0 for t in means["g"]}
    if counters:
        means["bat_in"] = {t: 300.0 for t in means["g"]}
        means["bat_out"] = {t: 500.0 for t in means["g"]}
    conf = {**CONF, "battery_power": "bat", **METERS, **(conf_extra or {})}
    return conf, means


def _month(conf: dict, means: dict) -> dict:
    return build_balance(conf, means, datetime(2026, 12, 31, 23, 10, tzinfo=TZ), TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]


def test_the_balance_sums_the_storage_counters_gross() -> None:
    m = _month(*_with_battery(True))
    hours = m["hours"]
    assert m["battery_in_kwh"] == round(0.3 * hours, 1) and m["battery_out_kwh"] == round(0.5 * hours, 1)
    assert m["house_kwh"] == round(0.5 * hours, 1)  # 300 from the grid and 200 net from the battery
    assert m["series"][0]["bat_in"] == 7.2 and m["series"][0]["bat_out"] == 12.0
    # Without counter values (none recorded yet) everything is taken from the power, as before.
    plain = _month(*_with_battery(False))
    assert plain["battery_in_kwh"] == 0.0 and plain["battery_out_kwh"] == round(0.2 * hours, 1)
    assert plain["house_kwh"] == m["house_kwh"]
    unset = _month({**CONF, "battery_power": "bat"}, _with_battery(False)[1])
    # The counters set up but without values: every hour is marked as taken from the power.
    assert plain.pop("from_power_hours") == hours and "from_power_hours" not in unset
    assert unset == plain


def test_storages_with_both_counters_get_no_sign_hint() -> None:
    # Charging only, per power and per counters: the counters have no sign to get wrong.
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 61 * 24, lambda t: 1000.0, lambda t: 0.0)
    means["bat"] = {t: -100.0 for t in means["g"]}
    means["bat_in"] = {t: 100.0 for t in means["g"]}
    means["bat_out"] = {t: 0.0 for t in means["g"]}
    conf = {**CONF, "battery_power": "bat", **METERS}
    assert _month(conf, means)["battery_sign_suspect"] is False
    # The same storage without its counters gets it.
    assert _month({**CONF, "battery_power": "bat"}, means)["battery_sign_suspect"] is True
    # Counters set up but no values recorded: the hours go by the power, the setup still has both.
    del means["bat_in"], means["bat_out"]
    assert _month(conf, means)["battery_sign_suspect"] is False


def test_storage_counters_have_no_sign_switch_and_need_their_power_sensor() -> None:
    t = datetime(2026, 12, 1, 10, tzinfo=dt_util.UTC)
    means = {"bat": {t: 200.0}, "bat_in": {t: 300.0}, "bat_out": {t: 500.0}, "bk": {t: -50.0}, "bk_pv": {t: 400.0},
             "bk_in": {t: 100.0}, "bk_out": {t: 20.0}}
    conf = {"grid_power": "g", "battery_power": "bat", "battery_invert": True, **METERS,
            "balcony_pv": "bk_pv", "balcony_power": "bk", "balcony_invert": True,
            "balcony_charge_energy": "bk_in", "balcony_discharge_energy": "bk_out"}
    inp = _inputs_at(conf, means, t, counters=True)
    assert inp.battery == -200.0 and inp.bank == 50.0
    assert (inp.battery_charge, inp.battery_discharge, inp.bank_charge, inp.bank_discharge) == (300.0, 500.0, 100.0, 20.0)
    # Without its power sensor a storage's counters are not read.
    bare = _inputs_at({k: v for k, v in conf.items() if k not in ("battery_power", "balcony_power")}, means, t, counters=True)
    assert (bare.battery_charge, bare.battery_discharge, bare.bank_charge, bare.bank_discharge) == (None,) * 4
    # One counter without a value for the hour: neither is used.
    half = _inputs_at(conf, {**means, "bat_out": {}}, t, counters=True)
    assert (half.battery_charge, half.battery_discharge) == (None, None)


def test_a_pv_yield_counter_takes_the_place_of_the_power() -> None:
    now = datetime(2026, 12, 3, 0, 10, tzinfo=TZ)
    start = datetime(2026, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = _means(start, 32 * 24, lambda t: 1000.0, lambda t: 2000.0 if t.hour == 12 else 0.0)
    means["bk"] = {t: (300.0 if t.astimezone(TZ).hour == 12 else 0.0) for t in means["pv"]}
    # The roof's counter says 2.5 kWh at noon where its power mean says 2 kW.
    means["pv_kwh"] = {t: (2500.0 if t.astimezone(TZ).hour == 12 else 0.0) for t in means["pv"]}
    conf = {**CONF, "pv_power": ["pv", "bk"], "pv_extras": {"pv": {"energy": "pv_kwh"}}}
    m = build_balance(conf, means, now, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.30)["month"]
    assert m["pv_by"] == {"pv": 5.0, "bk": 0.6} and m["pv_kwh"] == 5.6
    t = next(iter(means["pv"]))
    assert _pv_at(conf, means, "pv", t) == means["pv_kwh"][t]
    # An hour the counter does not have comes from the power.
    del means["pv_kwh"][t]
    assert _pv_at(conf, means, "pv", t) == means["pv"][t]
    # Without a counter series nothing changes.
    plain = {**CONF, "pv_power": ["pv", "bk"]}
    assert _pv_at(plain, means, "pv", t) == means["pv"][t]


def test_the_module_part_uses_the_yield_counters() -> None:
    t = datetime(2026, 12, 1, 10, tzinfo=dt_util.UTC)
    conf = {"pv_power": ["roof"], "balcony_pv": "bk_pv", "balcony_power": "bk", "pv_extras": {"roof": {"energy": "roof_kwh"}}}
    means = {"roof": {t: 900.0}, "bk_pv": {t: 100.0}, "roof_kwh": {t: 400.0}}
    assert _module_part(conf, means) == 0.2
    assert _module_part({k: v for k, v in conf.items() if k != "pv_extras"}, means) == 0.1


def test_hours_where_a_coarse_counter_was_set_aside_are_counted() -> None:
    conf, means = _with_battery(True)
    # One hour in which the charging counter jumps by a whole step: the balance would go negative.
    hour = sorted(means["bat_in"])[40 * 24]  # in December
    means["bat_in"][hour] = 1400.0
    m = _month(conf, means)
    assert m["guard_hours"] == 1
    # Counted in the day totals as well, and absent where no hour was set aside.
    assert "guard_hours" not in _month(*_with_battery(True))
    assert "guard_hours" not in _month(*_with_battery(False))
