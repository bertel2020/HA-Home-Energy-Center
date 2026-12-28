"""Golden values: the timeline and the balance from the same hours, frozen before the meters fed them.

(a) Without counters in the settings, every number must stay exactly what it was (a hash of the whole
answer). (b) With the grid's two counters the sums stay the same; what only gives the shape (load
profile, standby load, anomalies) is taken from the power since then, see the note at GOLD_B.
"""

from datetime import datetime, timedelta
import hashlib
import json
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.balance import build_balance
from custom_components.home_energy_center.history import build_timeline

TZ = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
START = datetime(2026, 11, 30, 0, tzinfo=TZ).astimezone(dt_util.UTC)
HOURS = 8 * 24 + 11

CONF_A = {"grid_power": "g", "pv_power": ["roof", "bkw"], "battery_power": "bat", "battery_soc": "soc",
          "ev_power": "ev", "consumers": ["heat"]}
CONF_B = {**CONF_A, "grid_import_energy": "bought", "grid_export_energy": "sold"}


def _grid(d: int, h: int) -> float:
    if h < 5:
        return 500.0 + 50 * (d % 3)  # the same all night: two night hours add up to the same either way
    return 400.0 + 50 * (d % 3) + (h * 37 % 200) - (1500.0 if 10 <= h <= 14 else 0.0)


def _means(counters: bool) -> dict[str, dict[datetime, float]]:
    out: dict[str, dict[datetime, float]] = {k: {} for k in ("g", "roof", "bkw", "bat", "soc", "ev", "heat", "bought", "sold")}
    for i in range(HOURS):
        t = START + timedelta(hours=i)
        loc = t.astimezone(TZ)
        d, h = loc.day, loc.hour
        g = _grid(d, h)
        if not (d == 2 and h == 7):  # one hour the grid's power is missing
            out["g"][t] = g
        roof = max(0.0, 1000.0 - 200 * abs(h - 12)) * (1 + 0.1 * (d % 2))
        out["roof"][t], out["bkw"][t] = roof, roof / 10
        out["bat"][t] = 300.0 if 18 <= h <= 22 else -400.0 if 11 <= h <= 13 else 0.0
        out["soc"][t] = 40.0 + h
        out["ev"][t] = 3000.0 if h in (6, 7) and d % 2 == 0 else 0.0
        out["heat"][t] = 200.0 if h % 4 == 0 else 30.0
        # A coarse import counter at night: everything in every second hour.
        out["bought"][t] = (2 * g if h % 2 == 0 else 0.0) if h < 4 else max(0.0, g)
        out["sold"][t] = max(0.0, -g)
    if not counters:
        del out["bought"], out["sold"]
    return out


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _timeline(conf: dict, means: dict) -> dict[str, Any]:
    out = build_timeline(conf, means, {datetime(2026, 12, 9, 11, tzinfo=dt_util.UTC): 1500.0}, NOW, TZ,
                         lambda t: 0.30, lambda t: 0.08)
    out.pop("generated", None)
    out.pop("yesterday_so_far", None)  # since the tiles compare with the day before
    for key in ("profile", "load_hits", "load_tomorrow"):  # since the day kinds: which days the load profile takes, how close it came
        out["forecast"].pop(key, None)
    out.pop("empty")  # newer than these digests: the empty house, checked in test_away.py
    return out


def _balance(conf: dict, means: dict) -> dict[str, Any]:
    return build_balance(conf, means, NOW, TZ, lambda t: 0.30, lambda t: 0.08, lambda t: 0.25)


NEW_KEYS = ("from_power", "from_power_hours", "meters_missing")  # since P2, only with counters in the settings


def _without(value: Any, keys: tuple[str, ...] = NEW_KEYS) -> Any:
    if isinstance(value, dict):
        return {k: _without(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [_without(v, keys) for v in value]
    return value


def _parts(out: dict[str, Any]) -> dict[str, str]:
    """The timeline cut into what the sums give and what the shape gives."""
    out = _without(out)
    totals = {k: {n: v for n, v in (d or {}).items() if n != "base_load_w"} for k, d in out["totals"].items()}
    return {
        "past": _digest([h for h in out["hours"] if h["kind"] != "forecast"]),
        "totals": _digest(totals),
        "forecast": _digest([h for h in out["hours"] if h["kind"] == "forecast"]),
        "anomalies": _digest(out["anomalies"]),
    }


GOLD_A = {"timeline": "c46054aa9ec819e0", "balance": "a2548a35010c5094"}  # the series also carry pv_by per day and month (several PV systems); forecast hours "spare": nothing else changed
# Frozen before P2, when the shape came from the counters as well: forecast "ca0b10febd5a862d",
# anomalies "c3092a8a929e0445", standby load 0 W both days. The coarse import counter puts a night's use
# into every second hour, so the lowest night hour was 0 W and the profile went 0 / double. Since P2 the
# shape comes from the power (the counters only where the power has no value): the same standby load and
# anomalies as without counters, and the profile of the night is even. Sums and balance are unchanged.
GOLD_B = {"past": "822befc8eb4ac740", "totals": "362d9aea19b820e6", "forecast": "f09d02c179d04deb", "anomalies": "240a02e0fa7a6910",
          "balance": "9d60136cf7a5cfb2"}


def test_without_counters_everything_stays_as_it_was() -> None:
    means = _means(False)
    assert {"timeline": _digest(_timeline(CONF_A, means)), "balance": _digest(_balance(CONF_A, means))} == GOLD_A


def test_with_grid_counters_the_sums_stay_and_the_shape_follows_the_power() -> None:
    means = _means(True)
    out = _timeline(CONF_B, means)
    balance = _balance(CONF_B, means)
    assert {**_parts(out), "balance": _digest(_without(balance))} == GOLD_B
    # Both counters have every hour.
    assert out["meters_missing"] == [] and out["totals"]["today"]["from_power_hours"] == 0
    assert balance["month"]["from_power_hours"] == 0
    # The shape is that of the power: as without counters ...
    plain = _timeline(CONF_A, _means(False))
    assert [out["totals"][d]["base_load_w"] for d in ("yesterday", "today")] == [350, 400]
    assert [plain["totals"][d]["base_load_w"] for d in ("yesterday", "today")] == [350, 400]
    assert out["anomalies"]["base_load"] == plain["anomalies"]["base_load"] == {"w": 600, "usual_w": 550}
    # ... except where the power has no value and the counters stand in: the day with the missing hour counts.
    assert out["anomalies"]["usage"]["usual_kwh"] == 5.77 and plain["anomalies"]["usage"]["usual_kwh"] == 5.81
    fc = lambda o: {h["t"]: h["snapshot"] for h in o["hours"] if h["kind"] == "forecast" and h["hour"] != 7}  # noqa: E731
    assert fc(out) == fc(plain)
