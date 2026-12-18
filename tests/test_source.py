"""Zeitarchiv's counters for the balance: the pure parts (rows, months, requests, which source per month)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.history import _meter_hours, _meter_roles, _sources_at, meter_series
from custom_components.home_energy_center.source import (
    MAX_CELLS, Supply, fill_rows, months_of, parse_answer, parts_metered, plan_chunks, _decode, _encode,
)

TZ = ZoneInfo("Europe/Berlin")
UTC = dt_util.UTC
H = 3600
CONF = {"grid_power": "g", "grid_import_energy": "bought", "grid_export_energy": "sold"}


def _at(i: int, t0: datetime) -> datetime:
    return t0 + timedelta(hours=i)


def answer(values: dict[str, list], a: int, meta: dict[str, dict] | None = None) -> dict:
    """An answer of /api/energy for hours from a (epoch) on; meta per meter over the defaults."""
    n = len(next(iter(values.values())))
    ents = {}
    for m, v in values.items():
        ents[m] = {"status": "ok", "values": v, "covered_from": 0, "complete_until": a + n * H, "gaps_known_since": 0,
                   **((meta or {}).get(m) or {})}
    return {"spec_version": 1, "buckets": [a + i * H for i in range(n)], "entities": ents}


def supply_of(conf: dict, start: datetime, end: datetime, values: dict[str, list], meta: dict | None = None, lead: bool = True) -> Supply:
    """A Supply with Zeitarchiv's answer for the months [start, end) (values from the hour before start when `lead`)."""
    months = months_of(start, end, TZ)
    a = int(months[0][1].timestamp()) - (H if lead else 0)
    got = parse_answer(answer(values, a, meta), list(values), months)
    return Supply(conf, TZ, got, "ok")


def ha_rows(meter_values: dict[str, dict[datetime, float]]) -> dict:
    return {m: [{"start": t.timestamp(), "change": v, "state": None} for t, v in sorted(rows.items())] for m, rows in meter_values.items()}


def test_null_hours_before_nothing_counted_are_a_counter_standing_still() -> None:
    """T1: [0.5, null, null, 0.0, 1.2] -> 500, 0, 0, 0, 1200 W."""
    t0 = datetime(2025, 3, 3, tzinfo=UTC)
    e = int(t0.timestamp())
    rows = fill_rows({e + i * H: v for i, v in enumerate([0.5, None, None, 0.0, 1.2])})
    assert meter_series(rows, {}) == {_at(i, t0): w for i, w in enumerate([500.0, 0.0, 0.0, 0.0, 1200.0])}
    # The first null hours of a counter are before it began: nothing to fill.
    assert [r["change"] for r in fill_rows({e: None, e + H: 0.0, e + 2 * H: 1.0})] == [0.0, 1.0]


def test_a_catch_up_after_null_hours_is_judged_as_home_assistants() -> None:
    """T2: [0.5, null, null, 2.4]: with the grid's power in h1 and h2, h3 is not counted twice."""
    t0 = datetime(2025, 3, 3, tzinfo=UTC)
    e = int(t0.timestamp())
    rows = fill_rows({e + i * H: v for i, v in enumerate([0.5, None, None, 2.4])})
    power = {_at(1, t0): 800.0, _at(2, t0): 800.0, _at(3, t0): 800.0}
    got = meter_series(rows, power)
    assert got == {t0: 500.0}
    means = {"g": power, "bought": got, "sold": {t0: 0.0}}
    roles = _meter_roles(CONF)
    assert sum(bool(_sources_at(roles, means, _at(i, t0))) for i in range(4)) == 3
    # Without any power the catch-up counts.
    assert meter_series(rows, {})[_at(3, t0)] == 2400.0
    # A PV counter's catch-up only where both grid counters have one at the same hour.
    series, blocks = _meter_hours(rows, {}, lumps=False, grid_lumps=set())
    assert _at(3, t0) not in series and not blocks
    assert _meter_hours(rows, {}, lumps=False, grid_lumps={_at(3, t0)})[0][_at(3, t0)] == 2400.0


def test_falls_are_evened_out_as_home_assistants() -> None:
    """T4: [1.0, -0.2, 0.5] -> 1000, 0, 300."""
    t0 = datetime(2025, 3, 3, tzinfo=UTC)
    e = int(t0.timestamp())
    rows = fill_rows({e + i * H: v for i, v in enumerate([1.0, -0.2, 0.5])})
    assert meter_series(rows, {}) == {t0: 1000.0, _at(1, t0): 0.0, _at(2, t0): 300.0}


def test_the_hours_after_complete_until_come_from_home_assistant() -> None:
    """T3: complete_until at h5 + 20 min: h0 to h4 from Zeitarchiv, from h5 on Home Assistant, each hour once."""
    start = datetime(2025, 3, 1, tzinfo=TZ)
    end = datetime(2025, 3, 1, 10, tzinfo=TZ)
    t0 = start.astimezone(UTC)
    n = 31 * 24 + 1
    a = int(t0.timestamp()) - H
    tail = int(t0.timestamp()) + 5 * H + 20 * 60
    vals = {"bought": [2.0] * n, "sold": [0.0] * n}
    s = supply_of(CONF, start, end, vals, {m: {"complete_until": tail} for m in vals})
    ha = ha_rows({m: {_at(i, t0): 1.0 for i in range(-1, 10)} for m in vals})
    power = {"g": {_at(i, t0): 1000.0 for i in range(10)}}
    # One month of 744 hours is about as many as Home Assistant has here only for the hours in range: count from both.
    out = s.combine(ha, power, start, end)
    assert s.report["months"] == {"2025-03": "za"} and s.report["tail_from"] == _at(5, t0).isoformat()
    for m in vals:
        times = [r["start"] for r in out[m]]
        assert len(times) == len(set(times))  # no hour twice
        by = {r["start"]: r["change"] for r in out[m]}
        assert [by[_at(i, t0).timestamp()] for i in range(10)] == [vals[m][0]] * 5 + [1.0] * 5
        assert a not in by or by[a] == vals[m][0]  # the hour before the range, from Zeitarchiv as its month is
    assert out["bought"][0]["start"] == t0.timestamp() - H


def test_a_meter_zeitarchiv_does_not_know_leaves_every_month_to_home_assistant() -> None:
    """T5."""
    start, end = datetime(2025, 3, 1, tzinfo=TZ), datetime(2025, 5, 1, tzinfo=TZ)
    n = int((end - start) / timedelta(hours=1)) + 1
    s = supply_of(CONF, start, end, {"bought": [1.0] * n, "sold": [0.0] * n}, {"sold": {"status": "unknown", "values": []}})
    ha = ha_rows({"bought": {start.astimezone(UTC): 3.0}})
    assert s.combine(ha, {}, start, end) == ha
    assert s.report["months"] == {"2025-03": "ha", "2025-04": "ha"} and s.report["unknown"] == ["sold"]


def test_a_month_zeitarchiv_covers_only_in_part_comes_from_home_assistant() -> None:
    """T6: covered from 15 March: March from Home Assistant, April from Zeitarchiv."""
    start, end = datetime(2025, 3, 1, tzinfo=TZ), datetime(2025, 5, 1, tzinfo=TZ)
    t0 = start.astimezone(UTC)
    n = int((end - start) / timedelta(hours=1)) + 1
    since = datetime(2025, 3, 15, tzinfo=TZ).timestamp()
    s = supply_of(CONF, start, end, {"bought": [1.0] * n, "sold": [0.0] * n}, {m: {"covered_from": since} for m in ("bought", "sold")})
    ha = ha_rows({m: {_at(i, t0): 0.5 for i in range(-1, n - 1)} for m in ("bought", "sold")})
    out = s.combine(ha, {}, start, end)
    assert s.report["months"] == {"2025-03": "ha", "2025-04": "za"}
    by = {r["start"]: r["change"] for r in out["bought"]}
    assert by[t0.timestamp()] == 0.5 and by[datetime(2025, 4, 2, tzinfo=TZ).timestamp()] == 1.0
    assert len(by) == len(out["bought"])


def test_a_month_with_too_few_hours_in_zeitarchiv_stays_with_home_assistant() -> None:
    start, end = datetime(2025, 4, 1, tzinfo=TZ), datetime(2025, 5, 1, tzinfo=TZ)
    n = 720 + 1
    vals = [1.0] + [1.0 if i % 5 else None for i in range(1, n)]  # a fifth of the hours null, each followed by a catch-up
    s = supply_of(CONF, start, end, {"bought": vals, "sold": [0.0] * n})
    s.combine({}, {}, start, end)
    assert s.report["months"] == {"2025-04": "ha"} and s.report["reasons"]["2025-04"] == "hours"


def test_months_before_home_assistant_only_when_every_part_is_counted() -> None:
    """W2: without any hour of Home Assistant a month needs a counter for each part of the house."""
    start, end = datetime(2025, 4, 1, tzinfo=TZ), datetime(2025, 5, 1, tzinfo=TZ)
    n = 721
    pv = {**CONF, "pv_power": ["roof"]}
    s = supply_of(pv, start, end, {"bought": [1.0] * n, "sold": [0.0] * n})
    s.combine({}, {}, start, end)
    assert s.report["months"] == {"2025-04": "ha"} and s.report["reasons"]["2025-04"] == "parts"
    full = {**pv, "pv_extras": {"roof": {"energy": "roof_kwh"}}}
    assert parts_metered(full) and not parts_metered(pv) and parts_metered(CONF)
    s = supply_of(full, start, end, {"bought": [1.0] * n, "sold": [0.0] * n, "roof_kwh": [0.3] * n})
    out = s.combine({}, {}, start, end)
    assert s.report["months"] == {"2025-04": "za"} and len(out["roof_kwh"]) == n


def test_requests_stay_within_the_apps_limits() -> None:
    """T9: eight counters over 13 months: five requests, each within 20000 cells, on full hours."""
    months = months_of(datetime(2024, 12, 1, tzinfo=TZ), datetime(2025, 12, 31, tzinfo=TZ), TZ)
    assert len(months) == 13
    meters = [f"m{i}" for i in range(8)]
    chunks = plan_chunks(meters, months)
    assert len(chunks) == 5
    assert [k for c in chunks for k in c[3]] == [k for k, _, _ in months]
    for batch, a, b, _ in chunks:
        assert a % H == 0 and b % H == 0 and (b - a) // H * len(batch) <= MAX_CELLS
    assert chunks[0][1] == int(months[0][1].timestamp()) - H  # one hour in front
    # More than 16 counters are asked in two parts.
    assert len({tuple(c[0]) for c in plan_chunks([f"m{i}" for i in range(20)], months[:1])}) == 2


def test_months_follow_the_clock_change() -> None:
    """T10: March has 743 hours, October 745."""
    hours = {k: int((b - a) / timedelta(hours=1)) for k, a, b in months_of(datetime(2025, 1, 1, tzinfo=TZ), datetime(2026, 1, 1, tzinfo=TZ), TZ)}
    assert hours["2025-03"] == 743 and hours["2025-10"] == 745 and hours["2025-04"] == 720 and sum(hours.values()) == 8760


def test_a_month_kept_reads_back_the_same() -> None:
    a = int(datetime(2025, 4, 1, tzinfo=TZ).timestamp())
    got = {"values": {a: 1.2345, a + H: None, a + 2 * H: 0.0, a + 3 * H: -0.2}, "meta": {"status": "ok", "rule": "clip"}, "lead": 0.5}
    back = _decode(_encode(got, a, a + 4 * H), a)
    assert back["values"] == {a: 1.234, a + H: None, a + 2 * H: 0.0, a + 3 * H: -0.2} and back["lead"] == 0.5 and back["meta"]["rule"] == "clip"


def test_the_car_is_decided_on_its_own() -> None:
    start, end = datetime(2025, 4, 1, tzinfo=TZ), datetime(2025, 5, 1, tzinfo=TZ)
    conf = {**CONF, "ev_power": "wb", "ev_energy": "wb_kwh"}
    n = 721
    s = supply_of(conf, start, end, {"bought": [1.0] * n, "sold": [0.0] * n, "wb_kwh": [0.0] * n},
                  {"wb_kwh": {"covered_from": datetime(2025, 4, 20, tzinfo=TZ).timestamp()}})
    t0 = start.astimezone(UTC)
    s.combine(ha_rows({"wb_kwh": {_at(i, t0): 0.1 for i in range(720)}}), {}, start, end)
    assert s.report["months"] == {"2025-04": "za"} and s.report["ev"] == {"2025-04": "ha"}


def test_a_month_without_a_lead_keeps_home_assistants_hour_before_the_range() -> None:
    """A month read as part of a longer request has no hour before it: Home Assistant's stays, so the first hour counts."""
    both = months_of(datetime(2025, 10, 1, tzinfo=TZ), datetime(2025, 12, 1, tzinfo=TZ), TZ)
    a = int(both[0][1].timestamp()) - H
    n = int((both[-1][2] - both[0][1]).total_seconds() // H) + 1
    got = parse_answer(answer({"bought": [0.1] * n, "sold": [0.0] * n}, a), ["bought", "sold"], both)
    assert "lead" not in got["2025-11"]["bought"]
    start, end = datetime(2025, 11, 1, tzinfo=TZ), datetime(2025, 12, 1, tzinfo=TZ)
    lo = int(start.timestamp())
    ha = {m: [{"start": float(lo - H + i * H), "change": 0.1, "state": None} for i in range(800)] for m in ("bought", "sold")}
    out = Supply(CONF, TZ, {"2025-11": got["2025-11"]}, "ok").combine(ha, {}, start, end)
    assert any(int(r["start"]) == lo - H for r in out["bought"])
    series, _ = _meter_hours(out["bought"], {}, start)
    assert dt_util.utc_from_timestamp(lo) in series
