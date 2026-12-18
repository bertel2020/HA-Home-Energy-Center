"""Unusual today: standby load, energy so far and consumers that keep running."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.history import build_timeline
from custom_components.home_energy_center.recommend import recommendations

TZ = ZoneInfo("Europe/Berlin")
CONF = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "consumers": ["sensor.heat", "sensor.tv"]}
NOW = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
TODAY = NOW.date()


def _series(fn):
    start = datetime(2026, 11, 30, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    return {start + timedelta(hours=i): fn((start + timedelta(hours=i)).astimezone(TZ)) for i in range(8 * 24 + 11)}


def test_anomalies_against_the_last_days():
    today = lambda t: t.date() == TODAY  # noqa: E731
    means = {
        # Earlier nights 1000 W, last night 1300 W.
        "sensor.grid": _series(lambda t: 1300.0 if today(t) and t.hour < 5 else 1000.0),
        "sensor.roof": _series(lambda t: 0.0),
        # Usually on from 8 to 10, today since 4 am without a break.
        "sensor.heat": _series(lambda t: 600.0 if (4 <= t.hour if today(t) else 8 <= t.hour < 10) else 0.0),
        "sensor.tv": _series(lambda t: 0.0),
    }
    an = build_timeline(CONF, means, {}, NOW, TZ, lambda t: 0.30, lambda t: 0.08)["anomalies"]
    assert an["base_load"] == {"w": 1300, "usual_w": 1000}
    assert an["usage"] == {"kwh": 12.5, "usual_kwh": 11.0, "hours": 11}
    assert an["runs"] == [{"i": 0, "id": "sensor.heat", "hours": 7, "usual_h": 2}]


def test_too_little_history_compares_nothing():
    start = datetime(2026, 12, 7, 0, tzinfo=TZ).astimezone(dt_util.UTC)
    means = {"sensor.grid": {start + timedelta(hours=i): 1000.0 for i in range(35)}, "sensor.heat": {start + timedelta(hours=i): 600.0 for i in range(35)}}
    an = build_timeline(CONF, means, {}, NOW, TZ, lambda t: 0.30, lambda t: 0.08)["anomalies"]
    assert an == {"base_load": None, "usage": None, "runs": []}


def _tips(anomalies, live_heat=600.0, base_load_w=1300):
    history = {"hours": [], "anomalies": anomalies, "totals": {"yesterday": {"base_load_w": base_load_w}}}
    payload = {"price": 0.30, "consumers": [{"id": "sensor.heat", "name": "Wärmepumpe", "w": live_heat}]}
    return recommendations(payload, history, None)


def test_unusual_tips():
    an = {"base_load": {"w": 1300, "usual_w": 1000}, "usage": {"kwh": 15.0, "usual_kwh": 11.0, "hours": 11},
          "runs": [{"i": 0, "id": "sensor.heat", "hours": 7, "usual_h": 2}]}
    tips = _tips(an)
    assert [t["id"] for t in tips] == ["long_run", "base_high", "usage_high"]  # base_load folds into base_high
    assert tips[0]["p"] == {"id": "sensor.heat", "name": "Wärmepumpe", "icon": None, "hours": 7, "usual": 2}
    assert tips[1]["p"]["year_eur"] == 788.4  # 300 W extra all year at 30 ct
    assert tips[2]["p"] == {"pct": 36, "kwh": 15.0, "usual": 11.0}


def test_usual_values_give_no_tips():
    an = {"base_load": {"w": 1050, "usual_w": 1000}, "usage": {"kwh": 11.5, "usual_kwh": 11.0, "hours": 11},
          "runs": [{"i": 0, "id": "sensor.heat", "hours": 3, "usual_h": 2}]}
    assert [t["id"] for t in _tips(an)] == ["base_load"]
    # Switched off in the meantime: no tip about it running.
    long = {"base_load": None, "usage": None, "runs": [{"i": 0, "id": "sensor.heat", "hours": 7, "usual_h": 2}]}
    assert _tips(long, live_heat=0.0, base_load_w=0) == []
