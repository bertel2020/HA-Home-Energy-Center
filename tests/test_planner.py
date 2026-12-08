"""Car charging plan and battery outlook."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.energy_cockpit.history import build_timeline
from custom_components.energy_cockpit.planner import (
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
    out = build_timeline(conf, means, fc, now, TZ, lambda t: 0.3, 0.08, battery_soc_now=20)
    h = {x["hour"]: x for x in out["hours"] if x["day"] == "2026-12-08" and x["kind"] == "forecast"}
    assert h[10]["battery_soc"] == 70.0 and h[10]["snapshot"]["battery_charge"] == 1000.0
    assert h[10]["snapshot"]["grid_import"] == 0.0 and h[10]["surplus"] == 1000.0
    assert h[11]["battery_soc"] == 100.0  # full after 600 Wh more, the rest is exported
    assert h[11]["snapshot"]["grid_export"] == 400.0
    assert h[12]["snapshot"]["battery_discharge"] == 300.0
    outlook = out["battery_outlook"]
    assert outlook["sunset_hour"] == 13 and outlook["soc_peak_today"] == 100.0
    assert outlook["reserve_at"]["day"] == "2026-12-08"
