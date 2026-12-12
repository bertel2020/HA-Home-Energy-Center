"""Timeline from hourly statistics and solar forecast."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.energy_cockpit.history import build_timeline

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
    out = build_timeline(CONF, means, {tomorrow_noon: 2000.0}, now, TZ, lambda t: 0.30, 0.08)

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
    assert out["forecast"]["tomorrow_pv_kwh"] == 2.0
    assert out["missing"] == ["sensor.ev"]


def test_timeline_without_statistics_has_empty_hours():
    now = datetime(2026, 12, 8, 0, 30, tzinfo=TZ)
    out = build_timeline(CONF, {}, {}, now, TZ, lambda t: None, 0.08)
    assert out["now_index"] == 24
    assert "snapshot" not in out["hours"][0]
    assert out["totals"] == {"yesterday": None, "today": None}
    assert out["forecast"]["has_solar_forecast"] is False


def test_dst_day_has_23_hours():
    now = datetime(2026, 3, 30, 9, tzinfo=TZ)  # yesterday was the switch to summer time
    out = build_timeline(CONF, {}, {}, now, TZ, lambda t: None, 0.08)
    assert len(out["hours"]) == 23 + 24 + 24
    assert [x["hour"] for x in out["hours"][:4]] == [0, 1, 3, 4]


def test_past_hours_count_the_batterys_own_modules():
    now = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
    start = datetime(2026, 12, 7, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {eid: _series(start, 35, lambda t, w=w: w) for eid, w in
             (("sensor.grid", -1000.0), ("sensor.roof", 2000.0), ("sensor.out", 0.0), ("sensor.bank", 800.0))}
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "battery_power": "sensor.out", "battery_pv": "sensor.bank"}
    hour = build_timeline(conf, means, {}, now, TZ, lambda t: 0.30, 0.08)["hours"][0]
    assert hour["pv"] == [2000.0, 800.0]  # the modules after the plants, as the panel lists them
    assert (hour["snapshot"]["house"], hour["snapshot"]["battery_charge"]) == (1000.0, 800.0)
