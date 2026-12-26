"""Car charging plan and battery outlook."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.history import build_timeline
from custom_components.home_energy_center.planner import (
    SurplusHour, ev_plan, hours_until_reserve, range_km, simulate_battery,
)

TZ = ZoneInfo("Europe/Berlin")


def _plan(**kw):
    args = dict(soc=49, target=80, capacity_kwh=94.9, max_kw=11, min_pv_kw=1.4, price_eur_kwh=0.284,
                charging_w=0, connected=False, consumption=21.2, forecast=[])
    args.update(kw)
    return ev_plan(**args)


def test_plan_matches_mockup_numbers():
    p = _plan()
    assert p["state"] == "unplugged"
    assert p["need_kwh"] == 29.4
    assert p["minutes"] == 160  # about 2 h 40 min at 11 kW
    assert p["cost_eur"] == 8.35
    assert p["km_now"] == 219
    assert p["pv_hours"] == 0 and p["pv_covers"] is False


def test_plan_uses_real_charging_power_and_solar_forecast():
    tm = lambda h: {"day": "tomorrow", "hour": h}  # noqa: E731
    fc = [SurplusHour("t1", tm(12), 3000), SurplusHour("t2", tm(13), 900), SurplusHour("t3", tm(14), 20000)]
    p = _plan(charging_w=3700, connected=True, soc=70, forecast=fc)
    assert p["state"] == "charging" and p["rate_kw"] == 3.7
    assert p["pv_hours"] == 2 and p["pv_first"] == tm(12)
    assert p["pv_kwh"] == 14.0  # 3 kW + at most 11 kW
    assert p["pv_covers"] is True  # needs 9.5 kWh


def test_plan_without_soc_is_marked_unknown_and_done_when_full():
    assert _plan(soc=None)["known"] is False
    assert _plan(soc=85)["done"] is True and _plan(soc=85)["need_kwh"] == 0


def test_half_a_percent_below_the_goal_counts_as_reached():
    p = _plan(soc=79.5)
    assert p["done"] is True and p["need_kwh"] == 0 and p["minutes"] == 0
    assert _plan(soc=79.0)["done"] is False


def test_battery_simulation_respects_reserve_and_capacity():
    out = simulate_battery(50, 2.0, 10, [(1500, 500), (1000, 0), (0, 2000)])
    assert out[0] == (100.0, -1000.0)
    assert out[1] == (100.0, -0.0)
    assert out[2] == (10.0, 1800.0)  # stops at the reserve
    assert hours_until_reserve(40, 3.2, 10, 480) == 2.0
    assert hours_until_reserve(40, 3.2, 10, 0) is None
    assert range_km(80, 94.9, 21.2) == 358


def test_forecast_runs_the_battery():
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 2.0, "battery_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"g": {start + timedelta(hours=i): 500.0 for i in range(7 * 24 + 9)}}
    fc = {datetime(2026, 12, 8, h, tzinfo=TZ).astimezone(dt_util.UTC): w for h, w in ((10, 1500.0), (11, 1500.0), (12, 200.0))}
    out = build_timeline(conf, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=20)
    h = {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    assert h[10]["battery_soc"] == 70.0 and h[10]["snapshot"]["battery_charge"] == 1000.0
    assert h[10]["snapshot"]["grid_import"] == 0.0 and h[10]["surplus"] == 1000.0
    assert h[11]["battery_soc"] == 100.0  # full after 600 Wh more, the rest is exported
    assert h[11]["snapshot"]["grid_export"] == 400.0
    assert h[12]["snapshot"]["battery_discharge"] == 300.0
    outlook = out["battery_outlook"]
    assert outlook["sunset_hour"] == 13 and outlook["soc_peak_today"] == 100.0
    assert outlook["peak_hour"] == 12  # full at the end of the 11 o'clock hour
    assert outlook["reserve_at"]["day"] == "2026-12-08"


def test_forecast_shares_the_sun_between_car_and_battery():
    """The car's planned sun is not also the battery's: who comes first follows the solar control."""
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 2.0, "battery_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"g": {start + timedelta(hours=i): 500.0 for i in range(7 * 24 + 9)}}
    at = lambda h: datetime(2026, 12, 8, h, tzinfo=TZ).astimezone(dt_util.UTC)  # noqa: E731
    fc = {at(10): 1500.0, at(11): 1500.0}
    car = {at(10): 800.0, at(11): 800.0}

    def run(**kw):
        out = build_timeline(conf, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=20, car_sun=car, **kw)
        return {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}

    # The car first: it takes 800 W of the 1000 W, the battery the rest; other devices see what is left.
    h = run()
    assert h[10]["battery_soc"] == 30.0 and h[10]["snapshot"]["ev"] == 800.0
    assert h[10]["surplus"] == 1000.0 and h[10]["spare"] == 200.0
    assert h[10]["snapshot"]["grid_import"] == 0.0 and h[10]["snapshot"]["grid_export"] == 0.0
    # The battery first up to 50 %: at 20 % it takes everything, the car nothing; from 70 % the car again.
    h = run(bat_first=50)
    assert h[10]["battery_soc"] == 70.0 and h[10]["surplus"] == 0.0 and h[10]["snapshot"]["ev"] == 0.0
    assert h[11]["battery_soc"] == 80.0 and h[11]["surplus"] == 1000.0 and h[11]["snapshot"]["ev"] == 800.0
    # Always the battery first (no level where it may help): the car gets what the full battery leaves.
    h = run(bat_first=100)
    assert h[10]["surplus"] == 0.0 and h[11]["battery_soc"] == 100.0 and h[11]["surplus"] == 400.0
    assert h[11]["snapshot"]["ev"] == 400.0

    # The outlook says what the car takes that day and what the battery would reach without it.
    out = build_timeline(conf, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=20, car_sun=car)
    assert out["battery_outlook"]["car"] == {"day": "2026-12-08", "sun_kwh": 1.6, "peak": 40.0, "peak_hour": 12,
                                             "peak_without": 100.0, "peak_hour_without": 12}
    assert build_timeline(conf, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=20)["battery_outlook"]["car"] is None

    # Without a battery the car simply takes its part of the surplus.
    plain = {"grid_power": "g", "pv_power": ["pv"]}
    out = build_timeline(plain, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, car_sun=car)
    h = {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    assert h[10]["surplus"] == 1000.0 and h[10]["snapshot"]["ev"] == 800.0 and h[10]["snapshot"]["grid_export"] == 200.0


def test_forecast_says_when_the_switched_devices_run():
    """The devices share what would go to the grid, in their order; the ones before the car also get its sun."""
    plain = {"grid_power": "g", "pv_power": ["pv"]}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"g": {start + timedelta(hours=i): 500.0 for i in range(7 * 24 + 9)}}
    at = lambda h: datetime(2026, 12, 8, h, tzinfo=TZ).astimezone(dt_util.UTC)  # noqa: E731
    fc = {at(10): 3000.0, at(11): 1500.0, at(12): 600.0}
    devices = [{"id": "pump", "name": "Pumpe", "need_w": 450.0, "before_car": True},
               {"id": "heater", "name": "Heizstab", "need_w": 2000.0, "before_car": False}]
    out = build_timeline(plain, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08, car_sun={at(11): 800.0}, devices=devices)
    runs = {r["id"]: r for r in out["device_runs"]}
    # 10 h: 2500 W to the grid, enough for both. 11 h: the car takes 800 W of 1000 W; the pump comes
    # before it, the heater not. 12 h: 100 W, nothing runs.
    assert runs["pump"]["hours"] == [at(10).isoformat(), at(11).isoformat()] and runs["pump"]["kwh"] == 0.9
    assert runs["heater"]["hours"] == [at(10).isoformat()] and runs["heater"]["kwh"] == 2.0
    assert runs["heater"]["name"] == "Heizstab" and runs["heater"]["need_w"] == 2000.0
    # The hours themselves stay as they were: the learned load already holds the devices' usual runs.
    h = {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    assert h[10]["snapshot"]["grid_export"] == 2500.0
    # Without devices there is no such part.
    assert "device_runs" not in build_timeline(plain, means, fc, now, TZ, lambda t: 0.3, lambda t: 0.08)


# ---------------------------------------------------------------- charging schedule

from custom_components.home_energy_center.planner import Slot, charge_schedule, next_deadline, slots_from_hours  # noqa: E402

T0 = datetime(2026, 12, 9, 20, 0, tzinfo=ZoneInfo("UTC"))


def _slots(prices, surplus=None, first_frac=1.0):
    return [Slot(T0 + timedelta(hours=i), "2026-12-09", (20 + i) % 24, first_frac if i == 0 else 1.0,
                 (surplus or {}).get(i, 0.0), p) for i, p in enumerate(prices)]


def _sched(slots, need, **kw):
    args = dict(max_kw=11.0, min_pv_kw=1.4, feed_in=0.08)
    args.update(kw)
    return charge_schedule(slots=slots, need_kwh=need, **args)


def test_fixed_price_without_sun_charges_right_away():
    r = _sched(_slots([0.284] * 8), 22.0)
    assert [s["kwh"] for s in r["slots"][:3]] == [11.0, 11.0, 0.0]
    assert r["feasible"] and r["cost_eur"] == r["cost_asap_eur"] == 6.25 and r["saving_eur"] == 0
    assert r["first"] == T0.isoformat() and r["last_end"] == (T0 + timedelta(hours=2)).isoformat()


def test_cheap_night_hours_beat_the_evening():
    prices = [0.40, 0.40, 0.12, 0.10, 0.11, 0.40]
    r = _sched(_slots(prices), 20.0)
    on = [i for i, s in enumerate(r["slots"]) if s["kwh"] > 0]
    assert on == [3, 4]  # the two cheapest hours hold 22 kWh, the 20 needed
    assert r["slots"][3]["kwh"] == 11.0 and r["slots"][4]["kwh"] == 9.0
    assert r["cost_eur"] < r["cost_asap_eur"] and r["saving_eur"] > 0
    assert all(s["mode"] == "now" for s in r["slots"] if s["kwh"] > 0)
    assert r["slots"][0]["mode"] == "off"


def test_solar_surplus_costs_only_the_feed_in():
    r = _sched(_slots([0.284] * 6, {3: 5000, 4: 800}), 8.0)
    # Hour 3 offers 5 kWh of sun at 8 ct, hour 4's 0.8 kW is below the wallbox minimum.
    # The grid part at equal prices goes to the earliest hour; the sun's hour only needs the sun.
    assert r["slots"][3]["pv_kwh"] == 5.0 and r["slots"][3]["mode"] == "pv"
    assert r["slots"][0]["grid_kwh"] == 3.0 and r["slots"][0]["mode"] == "now"
    assert r["slots"][4]["pv_kwh"] == 0.0
    assert r["pv_kwh"] == 5.0 and r["grid_kwh"] == 3.0
    assert r["cost_eur"] == round(5 * 0.08 + 3 * 0.284, 2)
    pure = _sched(_slots([0.284] * 6, {3: 12000}), 5.0)
    assert pure["slots"][3]["mode"] == "pv" and pure["pv_share"] == 1.0


def test_partial_first_hour_and_infeasible_deadline():
    r = _sched(_slots([0.30, 0.30], first_frac=0.5), 40.0)
    assert [s["kwh"] for s in r["slots"]] == [5.5, 11.0]
    assert r["feasible"] is False and r["short_kwh"] == 23.5
    # Everything that fits is used, so the car gets as far as possible.
    assert r["need_kwh"] == 40.0 and r["grid_kwh"] == 16.5


def test_nothing_needed_or_no_slots():
    r = _sched(_slots([0.3, 0.3]), 0.0)
    assert r["feasible"] and r["first"] is None and r["cost_eur"] == 0
    r = _sched([], 10.0)
    assert r["feasible"] is False and r["slots"] == []


def test_slots_come_from_the_timeline_up_to_the_deadline():
    def entry(i, kind="forecast", **kw):
        t = T0 + timedelta(hours=i)
        return {"t": t.isoformat(), "day": "2026-12-09", "hour": t.hour, "kind": kind, **kw}
    hours = [entry(-1, "past"), entry(0, "now"), entry(1, surplus=2000, price=0.2), entry(2, surplus=None, price=None),
             entry(3, surplus=0), entry(4, surplus=0)]
    now = T0 + timedelta(minutes=15)
    slots = slots_from_hours(hours, now, 700.0, 0.3, T0 + timedelta(hours=4))
    assert [s.hour for s in slots] == [20, 21, 22, 23]  # the hour ending at 4:00 is the last one
    assert slots[0].frac == 0.75 and slots[0].surplus_w == 700.0
    assert (slots[1].surplus_w, slots[1].price) == (2000, 0.2)
    assert (slots[2].surplus_w, slots[2].price) == (0.0, 0.3)  # no forecast: no sun, current price
    # A date at :30 keeps the half hour before it, also when that is all that is left.
    slots = slots_from_hours(hours, now, 700.0, 0.3, T0 + timedelta(hours=3, minutes=30))
    assert [s.hour for s in slots] == [20, 21, 22, 23] and slots[-1].frac == 0.5
    late = T0 + timedelta(hours=3, minutes=10)
    slots = slots_from_hours(hours, late, 700.0, 0.3, T0 + timedelta(hours=3, minutes=40))
    assert len(slots) == 1 and round(slots[0].frac, 3) == 0.5


def test_next_deadline_is_the_next_clock_time():
    now = datetime(2026, 12, 9, 22, 0, tzinfo=TZ)
    assert next_deadline(now, "07:00", TZ) == datetime(2026, 12, 10, 7, 0, tzinfo=TZ)
    assert next_deadline(now, "23:30", TZ) == datetime(2026, 12, 9, 23, 30, tzinfo=TZ)
    assert next_deadline(now, "22:00", TZ) == datetime(2026, 12, 10, 22, 0, tzinfo=TZ)
    assert next_deadline(now, "soon", TZ) is None


def test_battery_output_limit_leaves_the_rest_to_the_grid():
    # A balcony battery gives 800 W at most: a 2 kW evening load is not covered.
    out = simulate_battery(80, 3.2, 10, [(0, 2000), (0, 500)], max_discharge_w=800)
    assert [round(w) for _, w in out] == [800, 500]
    assert round(out[0][0], 1) == 55.0 and round(out[1][0], 1) == 39.4  # 80 % of 3.2 kWh, minus 800 W then 500 W
    unlimited = simulate_battery(80, 3.2, 10, [(0, 2000)])
    assert round(unlimited[0][1]) == 2000


def test_battery_efficiency_costs_energy_both_ways():
    # 81 % round trip: eta = 0.9 each way. 1000 W of surplus store 900 Wh.
    (soc, flow), = simulate_battery(0, 1.0, 0, [(1000, 0)], efficiency=0.81)
    assert flow == -1000 and round(soc, 1) == 90.0
    # The full battery gives 0.9 of its content at the house.
    (soc, flow), = simulate_battery(100, 1.0, 0, [(0, 5000)], efficiency=0.81)
    assert round(flow) == 900 and soc == 0
    # Lossless is the default.
    assert simulate_battery(100, 1.0, 0, [(0, 5000)])[0][1] == 1000


# ---- strategies, minimum charge level, appointments ----

from custom_components.home_energy_center.planner import next_appointment, soc_for_km  # noqa: E402


def test_minimum_goes_in_right_away_even_when_later_is_cheaper():
    prices = [0.40, 0.40, 0.10, 0.10]
    r = _sched(_slots(prices), 15.0, min_kwh=5.0)
    assert r["slots"][0]["grid_kwh"] == 5.0  # the minimum, now
    assert r["slots"][2]["kwh"] == 10.0 and r["slots"][1]["kwh"] == 0.0
    assert r["min_kwh"] == 5.0 and r["feasible"]


def test_gentle_finishes_late_on_equal_prices():
    r = _sched(_slots([0.284] * 6), 11.0, gentle=True)
    assert [s["kwh"] for s in r["slots"]] == [0, 0, 0, 0, 0, 11.0]


def test_sun_first_then_the_grid_as_late_as_possible():
    r = _sched(_slots([0.10, 0.284, 0.284, 0.284], {1: 5000}), 8.0, strategy="sun")
    assert r["slots"][1]["pv_kwh"] == 5.0
    assert r["slots"][3]["grid_kwh"] == 3.0 and r["slots"][0]["kwh"] == 0  # not the cheap first hour
    cheap = _sched(_slots([0.10, 0.284, 0.284, 0.284], {1: 5000}), 8.0)
    assert cheap["slots"][1]["pv_kwh"] == 5.0 and cheap["slots"][0]["grid_kwh"] == 3.0


def test_sun_first_without_usable_sun_takes_the_cheapest_hours():
    # 830 W of spare sun never starts a wallbox that needs 1.4 kW: nothing to wait for.
    r = _sched(_slots([0.10, 0.284, 0.30, 0.31], {2: 830}), 8.0, strategy="sun")
    assert r["slots"][0]["grid_kwh"] == 8.0 and r["slots"][3]["kwh"] == 0
    assert r["strategy"] == "sun" and r["pv_kwh"] == 0
    # A fixed tariff's hourly means are no prices to chase: the grid still waits.
    r = _sched(_slots([0.10, 0.284, 0.30, 0.31], {2: 830}), 8.0, strategy="sun", dynamic=False)
    assert r["slots"][3]["grid_kwh"] == 8.0 and r["slots"][0]["kwh"] == 0
    # With sun the wallbox can use, the grid still waits as late as possible.
    r = _sched(_slots([0.10, 0.284, 0.30, 0.31], {2: 2000}), 8.0, strategy="sun")
    assert r["slots"][2]["pv_kwh"] == 2.0 and r["slots"][3]["grid_kwh"] == 6.0 and r["slots"][0]["kwh"] == 0


def test_now_charges_from_the_first_hour():
    r = _sched(_slots([0.40, 0.10, 0.10]), 11.0, strategy="now")
    assert r["slots"][0]["kwh"] == 11.0 and r["strategy"] == "now"


def test_km_become_a_charge_level():
    assert round(soc_for_km(200, 94.9, 21.2), 1) == 44.7
    assert soc_for_km(5000, 94.9, 21.2) == 100.0
    assert soc_for_km(200, None, 21.2) is None


def test_next_appointment_from_the_week_and_a_one_off():
    week = [{"t": "07:00", "goal": 80, "unit": "%"}] * 5 + [None, None]  # Monday to Friday
    wed_evening = datetime(2026, 12, 9, 20, 0, tzinfo=TZ)  # a Wednesday
    a = next_appointment(wed_evening, week, None, TZ)
    assert a["at"] == datetime(2026, 12, 10, 7, 0, tzinfo=TZ) and a["source"] == "week"
    fri = datetime(2026, 12, 11, 20, 0, tzinfo=TZ)
    assert next_appointment(fri, week, None, TZ)["at"] == datetime(2026, 12, 14, 7, 0, tzinfo=TZ)
    # A date of its own on Thursday replaces Thursday's weekly entry.
    days = {"2026-12-10": {"t": "05:30", "goal": 300, "unit": "km"}}
    a = next_appointment(wed_evening, week, days, TZ)
    assert a["source"] == "once" and a["goal"] == 300 and a["unit"] == "km"
    assert a["at"] == datetime(2026, 12, 10, 5, 30, tzinfo=TZ)
    # Once it has passed, Friday's weekly entry is next.
    after = datetime(2026, 12, 10, 6, 0, tzinfo=TZ)
    assert next_appointment(after, week, days, TZ)["at"] == datetime(2026, 12, 11, 7, 0, tzinfo=TZ)
    assert next_appointment(wed_evening, None, None, TZ) is None
    # No departure on Friday: Monday is next; several dates can differ at once.
    days = {"2026-12-11": {"off": True}, "2026-12-13": {"t": "10:00", "goal": None, "unit": "%"}}
    a = next_appointment(datetime(2026, 12, 10, 8, 0, tzinfo=TZ), week, days, TZ)
    assert a["at"] == datetime(2026, 12, 13, 10, 0, tzinfo=TZ) and a["source"] == "once"
    # Switched off, a departure keeps its time and goal but does not count, on a date or in the week.
    kept = {"t": "07:00", "goal": 80, "unit": "%", "off": True}
    assert next_appointment(wed_evening, week, {"2026-12-10": kept}, TZ)["at"] == datetime(2026, 12, 11, 7, 0, tzinfo=TZ)
    assert next_appointment(wed_evening, [kept] * 7, None, TZ) is None
    # A date beyond the week still counts when nothing comes before it.
    a = next_appointment(wed_evening, None, {"2026-12-30": {"t": "09:00"}}, TZ)
    assert a["at"] == datetime(2026, 12, 30, 9, 0, tzinfo=TZ)


def test_departures_from_a_calendar() -> None:
    from custom_components.home_energy_center.planner import calendar_departures

    tz = ZoneInfo("Europe/Berlin")
    events = [
        {"start": "2026-12-11T07:30:00+01:00", "summary": "Dienstreise 90 %"},
        {"start": "2026-12-12", "summary": "Urlaub"},  # whole day: no time to leave
        {"start": "2026-12-13T09:00:00+01:00", "summary": "Oma", "description": "hin und zurück 250 km"},
        {"start": "2026-12-14T08:00:00", "summary": "Arbeit"},
        {"start": "2026-12-15T08:00:00+01:00", "summary": "Kein Ziel 250 %"},
    ]
    out = calendar_departures(events, tz)
    assert [(d["at"].hour, d["goal"], d["unit"]) for d in out] == [(7, 90, "%"), (9, 250, "km"), (8, None, "%"), (8, None, "%")]
    assert out[2]["at"].tzinfo is tz
    # The earliest wins against the weekly plan; the week still counts when it is earlier.
    now = datetime(2026, 12, 10, 18, 0, tzinfo=tz)
    week = [{"t": "06:00", "goal": None, "unit": "%"}] * 7
    nxt = next_appointment(now, week, {}, tz, out)
    assert nxt["source"] == "week" and nxt["at"].hour == 6
    nxt = next_appointment(now, None, {}, tz, out)
    assert nxt["source"] == "calendar" and nxt["goal"] == 90 and nxt["title"] == "Dienstreise 90 %"


def test_goals_in_a_calendar_read_german_numbers() -> None:
    from custom_components.home_energy_center.planner import calendar_departures

    tz = ZoneInfo("Europe/Berlin")

    def goal(text):
        d = calendar_departures([{"start": "2026-12-11T07:00:00+01:00", "summary": text}], tz)[0]
        return d["goal"], d["unit"]

    assert goal("München 312,4 km") == (312, "km")
    assert goal("Urlaub 1.200 km") == (1200, "km")
    assert goal("Fahrt 85,0 %") == (85, "%")
    assert goal("Raum 101 %") == (None, "%")


def test_greenest_takes_the_sun_then_the_cleanest_hours():
    prices = [0.20, 0.30, 0.30, 0.30]
    co2 = [500.0, 120.0, None, 300.0]  # the third hour unknown: counts as the mean of the others
    r = _sched(_slots(prices, surplus={3: 5000.0}), 15.0, strategy="green", co2=co2, co2_grams=True)
    kwh = [(s["pv_kwh"], s["grid_kwh"]) for s in r["slots"]]
    assert kwh[3][0] == 5.0 and kwh[1] == (0.0, 10.0) and kwh[0] == (0.0, 0.0)
    assert r["co2_kg"] == 1.2  # 10 kWh at 120 g
    # Cheapest goes for the 20 ct hour instead; without a CO2 sensor there is no number.
    assert _sched(_slots(prices), 10.0, strategy="cheap")["slots"][0]["kwh"] == 10.0
    assert _sched(_slots(prices), 10.0)["co2_kg"] is None


def test_a_goal_in_kwh_from_the_calendar() -> None:
    from datetime import timezone

    from custom_components.home_energy_center.planner import calendar_departures
    out = calendar_departures([{"start": "2026-12-10T07:15:00+01:00", "summary": "Messe", "description": "laden 15 kWh"}], timezone.utc)
    assert out[0]["goal"] == 15 and out[0]["unit"] == "kWh"


from custom_components.home_energy_center.planner import cold_factor, to_celsius  # noqa: E402


def test_more_consumption_in_the_cold() -> None:
    assert cold_factor(None) == 0 and cold_factor(20) == 0 and cold_factor(15) == 0
    assert cold_factor(0) == 0.25 and cold_factor(-10) == 0.45 and cold_factor(-30) == 0.65
    assert round(cold_factor(7.5), 3) == 0.125 and round(cold_factor(-5), 2) == 0.35
    assert round(to_celsius(23, "°F")) == -5 and to_celsius(-5, "°C") == -5


def test_planned_sun_is_at_risk_only_when_it_cannot_be_made_up():
    from custom_components.home_energy_center.planner import cautious_slots, sun_at_risk

    # Sun of 5 kW in hours 2 to 4, cheap at noon; the departure right after the sun: tight.
    prices = [0.30] * 5
    sun = {2: 5000.0, 3: 5000.0, 4: 5000.0}
    tight = _slots(prices, sun)
    r = _sched(tight, 15.0, strategy="sun")
    assert r["pv_kwh"] == 15.0
    assert sun_at_risk(r, 11.0, tight, 0.7) == 4.5  # 30 % of the sun, nothing after it
    # The same sun with three hours left after it: a cloud can still be made up from the grid.
    roomy = _slots(prices + [0.30] * 3, sun)
    assert sun_at_risk(_sched(roomy, 15.0, strategy="sun"), 11.0, roomy, 0.7) == 0.0
    # Planned with the cautious sun, the grid takes the part that may not come.
    c = _sched(cautious_slots(tight, 0.7), 15.0, strategy="sun")
    assert c["feasible"] and round(c["pv_kwh"], 1) == 10.5 and round(c["grid_kwh"], 1) == 4.5
    # No sun planned: nothing at risk.
    assert sun_at_risk(_sched(_slots(prices), 15.0), 11.0, _slots(prices), 0.7) == 0.0


def test_forecast_runs_home_battery_and_balcony_storage():
    """With a forecast of its modules only they fill the balcony storage; the home battery gets the rest."""
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 2.0, "battery_reserve": 10,
            "balcony_pv": "m", "balcony_power": "o", "balcony_capacity": 1.0, "balcony_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    hour = datetime(2026, 12, 8, 10, tzinfo=TZ).astimezone(dt_util.UTC)
    out = build_timeline(conf, {}, {hour: 1000.0}, now, TZ, lambda t: 0.3, lambda t: 0.08, 20, 50, {hour: 200.0})
    h = next(x for x in out["hours"] if x["t"] == hour.isoformat())
    assert (h["bank_soc"], h["battery_soc"]) == (70.0, 60.0)
    assert (h["snapshot"]["bank_charge"], h["snapshot"]["battery_charge"], h["snapshot"]["grid_export"]) == (200, 1000, 0)
    assert out["bank_outlook"] and out["battery_outlook"]


def test_forecast_takes_the_modules_part_from_the_past():
    """Without a forecast of their own the modules make what they made next to the roof so far."""
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 5.0, "battery_reserve": 10,
            "balcony_pv": "m", "balcony_power": "o", "balcony_capacity": 1.0, "balcony_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    hour = datetime(2026, 12, 8, 10, tzinfo=TZ).astimezone(dt_util.UTC)
    past = hour - timedelta(hours=3)
    means = {"g": {past: 0.0}, "pv": {past: 720.0}, "m": {past: 80.0}, "b": {past: 0.0}, "o": {past: 80.0}}
    out = build_timeline(conf, means, {hour: 2000.0}, now, TZ, lambda t: 0.3, lambda t: 0.08, 20, 50)
    h = next(x for x in out["hours"] if x["t"] == hour.isoformat())
    assert h["bank_soc"] == 70.0 and h["snapshot"]["bank_charge"] == 200
    assert h["pv"] == [1800, 200] and h["snapshot"]["bank_dc"] == 200 and h["snapshot"]["pv_total"] == 2000


def test_forecast_with_nothing_but_a_balcony_plant():
    conf = {"grid_power": "g", "balcony_pv": "m", "balcony_power": "o", "balcony_capacity": 1.0, "balcony_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    hour = datetime(2026, 12, 8, 10, tzinfo=TZ).astimezone(dt_util.UTC)
    past = hour - timedelta(days=1)
    means = {"g": {past: 100.0}, "m": {past: 0.0}, "o": {past: 0.0}}
    out = build_timeline(conf, means, {hour: 400.0}, now, TZ, lambda t: 0.3, lambda t: 0.08, None, 50)
    h = next(x for x in out["hours"] if x["t"] == hour.isoformat())
    s = h["snapshot"]
    assert (s["house"], s["pv_total"], s["bank_charge"], s["grid_import"], s["grid_export"]) == (100, 400, 300, 0, 0)
    assert h["bank_soc"] == 80.0 and h["pv"] == [400]


def test_battery_charges_up_to_its_limit_only() -> None:
    out = simulate_battery(70, 1.0, 10, [(500, 0), (500, 0)], top=80)
    assert [round(soc) for soc, _ in out] == [80, 80]
    assert [round(flow) for _, flow in out] == [-100, 0]
    assert simulate_battery(90, 1.0, 10, [(500, 0)], top=80)[0] == (90, 0)  # already above: nothing goes in


def test_forecast_counts_the_cars_grid_charging():
    """Charging from the grid is the car's use too; the home battery gives to it as its lock lets it."""
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 2.0, "battery_reserve": 10}
    now = datetime(2026, 12, 8, 19, 30, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"g": {start + timedelta(hours=i): 500.0 for i in range(7 * 24 + 19)}}
    at = lambda h: datetime(2026, 12, 8, h, tzinfo=TZ).astimezone(dt_util.UTC)  # noqa: E731
    grid = {at(21): 3000.0}

    def run(soc, **kw):
        out = build_timeline(conf, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=soc, car_grid=grid, **kw)
        return {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}[21]

    # Without the lock the battery covers the car like any use, down to its reserve.
    h = run(80, car_help=0)
    # 1.6 kWh, 0.5 kWh at 20 o'clock: 1.1 kWh above the 0.2 kWh reserve, 500 W for the house, 400 W for the car.
    assert h["snapshot"]["ev"] == 3000.0 and h["snapshot"]["battery_discharge"] == 900.0
    assert h["snapshot"]["grid_import"] == 2600.0 and h["battery_soc"] == 10.0
    # Locked: the battery gives only to the house, the car's part comes from the grid.
    h = run(80, car_help=None)
    assert h["snapshot"]["battery_discharge"] == 500.0 and h["snapshot"]["grid_import"] == 3000.0
    # Locked below 60 %: from 95 % it is at 70 % by 21 o'clock and may help, from 80 % at 55 % not.
    assert run(95, car_help=60)["snapshot"]["battery_discharge"] > 500.0
    assert run(80, car_help=60)["snapshot"]["battery_discharge"] == 500.0


def test_the_car_plans_sun_per_hour_for_the_forecast():
    from custom_components.home_energy_center.coordinator.plan import car_sun_of

    utc = ZoneInfo("UTC")
    plan = {"slots": [
        {"t": "2026-12-09T10:00:00+00:00", "pv_kwh": 1.2, "grid_kwh": 0.0},
        {"t": "2026-12-09T11:00:00+00:00", "pv_kwh": 0.0, "grid_kwh": 2.0},
        # Quarters add up to the hour's mean power.
        {"t": "2026-12-09T12:00:00+00:00", "pv_kwh": 0.3, "grid_kwh": 0.0},
        {"t": "2026-12-09T12:15:00+00:00", "pv_kwh": 0.3, "grid_kwh": 0.0},
    ]}
    assert car_sun_of(plan, TZ) == {datetime(2026, 12, 9, 10, tzinfo=utc): 1200.0, datetime(2026, 12, 9, 12, tzinfo=utc): 600.0}
    assert car_sun_of(None, TZ) == {}


def test_a_held_battery_gives_nothing_and_a_grid_charge_fills_it():
    # Held: neither the house nor the car's grid charging get anything; the sun still charges it.
    out = simulate_battery(50, 2.0, 10, [(0, 1000), (1500, 500), (0, 1000)], held=[True, True, False],
                           car_grid_w=[2000, 0, 0], car_help_from=0)
    assert out[0] == (50.0, 0.0) and out[1] == (100.0, -1000.0) and out[2] == (50.0, 1000.0)
    # From the grid it charges up to its top and gives nothing in that hour.
    got: list[float] = []
    out = simulate_battery(50, 2.0, 10, [(0, 500), (0, 500)], grid_w=[1500, 0], grid_out=got)
    assert out[0] == (100.0, -1000.0) and got == [1000.0, 0.0] and out[1] == (75.0, 500.0)


def test_the_forecast_runs_the_battery_as_its_automation_plans_it():
    conf = {"grid_power": "g", "pv_power": ["pv"], "battery_power": "b", "battery_capacity": 2.0, "battery_reserve": 10}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=TZ)
    start = datetime(2026, 12, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"g": {start + timedelta(hours=i): 500.0 for i in range(7 * 24 + 9)}}
    at = lambda h: datetime(2026, 12, 8, h, tzinfo=TZ).astimezone(dt_util.UTC)  # noqa: E731
    plain = build_timeline(conf, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=60)
    out = build_timeline(conf, means, {}, now, TZ, lambda t: 0.3, lambda t: 0.08, battery_soc_now=60,
                         bat_hold={at(10), at(11)}, bat_charge={at(12): 1000.0})
    h0 = {x["hour"]: x for x in plain["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    h = {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    assert h0[10]["snapshot"]["battery_discharge"] == 500.0 and h0[10]["battery_soc"] == 35.0
    # Kept in 10 and 11: the house takes it from the grid, the charge stays.
    assert h[10]["battery_soc"] == 60.0 and h[10]["snapshot"]["grid_import"] == 500.0
    assert h[11]["battery_soc"] == 60.0
    # Charged from the grid in 12: the grid brings the house and the battery.
    assert h[12]["battery_soc"] == 100.0 and h[12]["snapshot"]["grid_import"] == 1300.0
    assert h[13]["snapshot"]["battery_discharge"] == 500.0
