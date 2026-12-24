"""Timeline from hourly statistics and solar forecast."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.history import async_live_factor, build_timeline, held_back

TZ = ZoneInfo("Europe/Berlin")
CONF = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof", "sensor.bkw"], "consumers": ["sensor.heat"],
        "ev_power": "sensor.ev"}


def _series(start, hours, fn):
    return {start + timedelta(hours=i): fn((start + timedelta(hours=i)).astimezone(TZ)) for i in range(hours)}


def test_timeline_past_now_forecast_and_totals():
    now = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
    start = datetime(2026, 11, 30, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    hours = 8 * 24 + 11
    means = {
        "sensor.grid": _series(start, hours, lambda t: 1000.0),
        "sensor.roof": _series(start, hours, lambda t: 450.0 if t.hour == 12 else 0.0),
        "sensor.bkw": _series(start, hours, lambda t: 50.0 if t.hour == 12 else 0.0),
        "sensor.heat": _series(start, hours, lambda t: 600.0),
    }
    tomorrow_noon = datetime(2026, 12, 9, 12, tzinfo=TZ).astimezone(dt_util.UTC)
    out = build_timeline(CONF, means, {tomorrow_noon: 2000.0}, now, TZ, lambda t: 0.30, lambda t: 0.08)

    h = out["hours"]
    assert len(h) == 72
    assert out["now_index"] == 35 and h[35]["kind"] == "now" and h[35]["hour"] == 11
    assert h[12]["kind"] == "past" and h[12]["snapshot"]["house"] == 1500.0
    assert h[12]["snapshot"]["mix"]["sun"] == 500 / 1500
    # Tomorrow 12:00: profile load 1500 W, forecast 2000 W -> 500 W export, split 90/10 like the arrays.
    noon = h[24 + 24 + 12]
    assert noon["kind"] == "forecast"
    assert noon["snapshot"]["grid_export"] == 500.0
    assert noon["pv"] == [1800.0, 200.0]
    assert noon["consumers"] == [600.0]
    # Forecast hour without solar forecast still carries the load profile.
    assert h[24 + 24 + 20]["snapshot"]["house"] == 1000.0

    today = out["totals"]["today"]
    assert today["hours"] == 11
    assert today["grid_import_kwh"] == 11.0
    assert today["cost_eur"] == 3.3
    # Same savings as the month balance: no sun today, so nothing saved; yesterday 0.5 kWh at 0.30.
    assert today["savings_eur"] == 0.0 and out["totals"]["yesterday"]["savings_eur"] == 0.15
    assert today["battery_in_kwh"] == 0.0 and today["battery_out_kwh"] == 0.0
    assert today["self_consumption"] is None and out["totals"]["yesterday"]["self_consumption"] == 1.0
    assert out["totals"]["yesterday"]["pv_kwh"] == 0.5
    # Up to 11 o'clock only: the sun of noon is not in it.
    assert out["yesterday_so_far"]["hours"] == 11 and out["yesterday_so_far"]["pv_kwh"] == 0.0
    assert out["forecast"]["tomorrow_pv_kwh"] == 2.0
    assert out["missing"] == ["sensor.ev"]


def test_timeline_without_statistics_has_empty_hours():
    now = datetime(2026, 12, 8, 0, 30, tzinfo=TZ)
    out = build_timeline(CONF, {}, {}, now, TZ, lambda t: None, lambda t: 0.08)
    assert out["now_index"] == 24
    assert "snapshot" not in out["hours"][0]
    assert out["totals"] == {"yesterday": None, "today": None}
    assert out["forecast"]["has_solar_forecast"] is False


def test_dst_day_has_23_hours():
    now = datetime(2026, 3, 30, 9, tzinfo=TZ)  # yesterday was the switch to summer time
    out = build_timeline(CONF, {}, {}, now, TZ, lambda t: None, lambda t: 0.08)
    assert len(out["hours"]) == 23 + 24 + 24
    assert [x["hour"] for x in out["hours"][:4]] == [0, 1, 3, 4]


def test_past_hours_count_the_batterys_own_modules():
    now = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
    start = datetime(2026, 12, 7, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {eid: _series(start, 35, lambda t, w=w: w) for eid, w in
             (("sensor.grid", -1000.0), ("sensor.roof", 2000.0), ("sensor.out", 0.0), ("sensor.bank", 800.0))}
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "balcony_power": "sensor.out", "balcony_pv": "sensor.bank"}
    hour = build_timeline(conf, means, {}, now, TZ, lambda t: 0.30, lambda t: 0.08)["hours"][0]
    assert hour["pv"] == [2000.0, 800.0]  # the modules after the plants, as the panel lists them
    assert (hour["snapshot"]["house"], hour["snapshot"]["battery_charge"]) == (1000.0, 800.0)


def test_the_sun_still_to_come_today():
    now = datetime(2026, 6, 8, 11, 30, tzinfo=TZ)
    noon = datetime(2026, 6, 8, 12, tzinfo=TZ).astimezone(dt_util.UTC)
    fc = {noon + timedelta(hours=h): 1000.0 for h in (-3, -1, 0, 1, 24)}
    out = build_timeline(CONF, {}, fc, now, TZ, lambda t: None, lambda t: 0.08)
    # Half of the running hour and the two after it; not the morning, not tomorrow.
    assert out["forecast"]["left_pv_kwh"] == 2.5 and out["forecast"]["today_pv_kwh"] == 4.0


async def test_the_live_factor_leaves_out_modules_behind_a_full_storage(hass):
    now = datetime(2026, 6, 8, 12, 0, tzinfo=dt_util.UTC)
    conf = {"pv_power": ["sensor.roof"], "balcony_pv": "sensor.mods", "balcony_power": "sensor.bank", "balcony_soc": "sensor.soc"}
    fc = {now + timedelta(hours=h): 5000.0 for h in range(-4, 5)}
    past = {now - timedelta(hours=h): 1.0 for h in range(1, 100)}
    means = {"sensor.roof": {t: 4000.0 for t in past}, "sensor.mods": {t: 1000.0 for t in past}}

    async def factor(soc, roof, mods, conf=conf):
        def rows(_hass, _start, _end, ids, period, units, types):
            assert period == "5minute" and units == {"power": "W"}
            at = [(now - timedelta(minutes=5 * i)).timestamp() for i in range(1, 25)]
            return {e: [{"start": t, "mean": v} for t in at] for e, v in
                    {"sensor.roof": roof, "sensor.mods": mods, "sensor.soc": soc}.items() if e in ids}

        async def job(fn, *args):
            return fn(*args)

        with patch("homeassistant.components.recorder.get_instance", return_value=SimpleNamespace(async_add_executor_job=job)), \
             patch("homeassistant.components.recorder.statistics.statistics_during_period", rows):
            return await async_live_factor(hass, SimpleNamespace(settings=lambda: conf), means, fc, now)

    assert await factor(50.0, 4000.0, 1000.0) == 1.0
    assert await factor(50.0, 4000.0, 0.0) < 0.9  # clouds over the balcony
    assert await factor(100.0, 4000.0, 0.0) == 1.0  # full: turned down, not clouded
    assert await factor(100.0, 2000.0, 0.0) < 0.7  # the roof still tells of clouds
    assert await factor(79.0, 4000.0, 0.0, {**conf, "balcony_max_soc": 80}) == 1.0  # full at its own limit
    alone = {k: v for k, v in conf.items() if k != "pv_power"}
    assert await factor(100.0, 0.0, 0.0, alone) is None


def test_a_roof_under_snow_leaves_the_forecast_to_the_balcony():
    now = datetime(2026, 1, 8, 8, 10, tzinfo=TZ)
    start = datetime(2025, 12, 31, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "balcony_pv": "sensor.mods", "balcony_power": "sensor.bank",
            "balcony_soc": "sensor.soc", "balcony_capacity": 3.2}
    means = {"sensor.grid": _series(start, 8 * 24, lambda t: 500.0), "sensor.bank": _series(start, 8 * 24, lambda t: 0.0),
             "sensor.roof": _series(start, 8 * 24, lambda t: 900.0 if t.hour == 12 else 0.0),
             "sensor.mods": _series(start, 8 * 24, lambda t: 100.0 if t.hour == 12 else 0.0)}
    noon = datetime(2026, 1, 8, 12, tzinfo=TZ).astimezone(dt_util.UTC)
    fc = {noon: 100.0, noon + timedelta(days=1): 1000.0}  # today without the roof's part
    snow = {"sensor.roof": {"share": 0.9, "days": [now.date()]}}
    out = build_timeline(conf, means, fc, now, TZ, lambda t: None, lambda t: 0.08, None, 50.0, None, snow)
    today, tomorrow = out["hours"][36], out["hours"][60]
    assert today["pv"] == [0.0, 100.0]
    assert [round(x) for x in tomorrow["pv"]] == [900, 100]


def test_zero_export_is_not_bad_weather():
    t = [datetime(2026, 6, 8, 12, 5 * i, tzinfo=dt_util.UTC) for i in range(4)]
    conf = {"grid_power": "sensor.grid", "battery_power": "sensor.batt"}
    # Turned down; the battery still charges; cloud, the battery helps out; exporting.
    steps = {"sensor.grid": dict(zip(t, [20.0, -10.0, 15.0, -900.0])), "sensor.batt": dict(zip(t, [-5.0, -2500.0, 1200.0, 0.0]))}
    assert held_back(conf, steps) == {t[0]}
    assert held_back(conf, {"sensor.grid": steps["sensor.grid"]}) == set()  # battery unknown: not claimed
    assert held_back({"grid_power": "sensor.grid"}, steps) == set(t[:3])  # no battery at all
    # A balcony storage that keeps the grid at zero by giving is no inverter turned down.
    bank = {"grid_power": "sensor.grid", "balcony_pv": "sensor.mods", "balcony_power": "sensor.bank"}
    assert held_back(bank, {**steps, "sensor.bank": dict.fromkeys(t, 400.0)}) == set()


async def test_the_live_factor_waits_while_the_inverter_holds_back(hass):
    now = datetime(2026, 6, 8, 12, 0, tzinfo=dt_util.UTC)
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "battery_power": "sensor.batt"}
    fc = {now + timedelta(hours=h): 5000.0 for h in range(-4, 5)}

    async def factor(grid, batt):
        def rows(_hass, _start, _end, ids, *_):
            at = [(now - timedelta(minutes=5 * i)).timestamp() for i in range(1, 25)]
            return {e: [{"start": t, "mean": v} for t in at] for e, v in
                    {"sensor.roof": 600.0, "sensor.grid": grid, "sensor.batt": batt}.items() if e in ids}

        async def job(fn, *args):
            return fn(*args)

        with patch("homeassistant.components.recorder.get_instance", return_value=SimpleNamespace(async_add_executor_job=job)), \
             patch("homeassistant.components.recorder.statistics.statistics_during_period", rows):
            return await async_live_factor(hass, SimpleNamespace(settings=lambda: conf), {}, fc, now)

    assert await factor(0.0, 0.0) is None  # battery full, nothing exported
    assert await factor(0.0, 800.0) < 0.5  # clouds: the battery covers the house


def test_a_storage_charged_first_takes_its_modules_by_day_and_gives_only_without_sun():
    now = datetime(2026, 12, 24, 8, 30, tzinfo=TZ)
    start = datetime(2026, 12, 16, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"sensor.grid": _series(start, 8 * 24 + 8, lambda t: 3000.0)}
    conf = {"grid_power": "sensor.grid", "balcony_pv": "sensor.mods", "balcony_power": "sensor.out",
            "balcony_capacity": 3.2, "balcony_reserve": 10}
    # The modules bring far less than the house takes, from 9 to 16 o'clock.
    fc = {datetime(2026, 12, 24, h, tzinfo=TZ).astimezone(dt_util.UTC): 100.0 for h in range(9, 16)}
    fc[datetime(2026, 12, 24, 16, tzinfo=TZ).astimezone(dt_util.UTC)] = 5.0  # a last glimmer: still no giving

    def levels(**kwargs):
        out = build_timeline(conf, means, fc, now, TZ, lambda t: None, lambda t: 0.08,
                             bank_soc_now=13.0, bank_fc=fc, **kwargs)
        return {h["hour"]: h["bank_soc"] for h in out["hours"] if h["kind"] == "forecast" and h["day"] == "2026-12-24"}, out

    soc, out = levels(bank_first=True)
    day = [soc[h] for h in range(9, 16)]
    assert day == sorted(day) and day[0] > 13.0  # it only fills by day
    assert soc[16] == max(soc.values()) and soc[17] < soc[16]  # highest at sunset, then into the house
    assert out["bank_outlook"]["soc_sunset"] == out["bank_outlook"]["soc_peak_today"]
    # Used by day, it helps the house at once, as before.
    assert levels()[0][9] < 13.0
    # Its part of the day's forecast stands apart, so the roof can show its own.
    assert out["forecast"]["today_own_pv_kwh"] == out["forecast"]["today_pv_kwh"]
    roof = {t: wh + 400.0 for t, wh in fc.items()}
    both = build_timeline(conf, means, roof, now, TZ, lambda t: None, lambda t: 0.08, bank_soc_now=13.0, bank_fc=fc)
    assert both["forecast"]["today_pv_kwh"] == 3.9 and both["forecast"]["today_own_pv_kwh"] == 0.7
