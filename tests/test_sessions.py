"""Charging sessions: energy, sources, cost, end of a session, monthly totals."""

from datetime import UTC, datetime, timedelta

import pytest
from zoneinfo import ZoneInfo

from custom_components.home_energy_center.gain import PlugLog, compare
from custom_components.home_energy_center.sessions import SessionTracker, months, summary

TZ = ZoneInfo("Europe/Berlin")
T0 = datetime(2026, 12, 9, 10, 0, tzinfo=TZ)


def feed(tr, start_min, end_min, w, shares, price, soc=None, connected=True):
    """Readings every 5 minutes, as the coordinator's tick gives them."""
    for m in range(start_min, end_min, 5):
        tr.observe(T0 + timedelta(minutes=m), w, shares, price, soc, connected)


def test_a_session_adds_energy_by_source_and_ends_when_unplugged():
    tr = SessionTracker()
    tr.observe(T0, 11000, (0.5, 0.0, 0.5), 0.30, 40, True)
    feed(tr, 5, 60, 11000, (0.5, 0.0, 0.5), 0.30)
    feed(tr, 60, 120, 11000, (0.0, 0.2, 0.8), 0.20, 52)
    assert tr.observe(T0 + timedelta(hours=2), 0, (1, 0, 0), 0.20, 63, True) is None
    done = tr.observe(T0 + timedelta(hours=2, minutes=5), 0, (1, 0, 0), 0.20, 63, False)
    assert done["kwh"] == 22.0 and done["pv_kwh"] == 5.5 and done["bat_kwh"] == 2.2 and done["grid_kwh"] == 14.3
    assert done["cost_eur"] == round(5.5 * 0.30 + 8.8 * 0.20, 2)
    assert (done["soc_from"], done["soc_to"], done["minutes"]) == (40, 63, 120)
    assert tr.current is None and tr.sessions == [done]
    s = summary(done)
    assert s["pv_share"] == 0.35 and s["ct_kwh"] == round(done["cost_eur"] / 22 * 100, 1)


def test_a_pause_does_not_split_but_an_hour_of_quiet_ends_it():
    tr = SessionTracker()
    feed(tr, 0, 30, 4000, (1, 0, 0), 0.3, connected=None)
    feed(tr, 30, 50, 0, (1, 0, 0), 0.3, connected=None)
    feed(tr, 50, 80, 4000, (1, 0, 0), 0.3, connected=None)
    feed(tr, 80, 130, 0, (1, 0, 0), 0.3, connected=None)
    assert tr.current is not None
    done = tr.observe(T0 + timedelta(minutes=141), 0, (1, 0, 0), 0.3, None, None)
    assert done["kwh"] == 4.0 and done["cost_eur"] == 0 and len(tr.sessions) == 1


def test_gaps_between_readings_and_tiny_sessions():
    tr = SessionTracker()
    tr.observe(T0, 11000, None, 0.3, None, True)
    tr.observe(T0 + timedelta(hours=3), 11000, None, 0.3, None, True)  # only 15 minutes count
    assert round(tr.current["kwh"], 2) == 2.75
    tr2 = SessionTracker()
    tr2.observe(T0, 500, None, 0.3, None, True)
    tr2.observe(T0 + timedelta(minutes=10), 0, None, 0.3, None, True)
    assert tr2.observe(T0 + timedelta(minutes=11), 0, None, 0.3, None, False) is None and tr2.sessions == []


def test_monthly_totals_with_cost_per_100_km():
    ses = [{"start": "2026-12-02T18:00:00+01:00", "kwh": 30.0, "pv_kwh": 6.0, "bat_kwh": 0.0, "grid_kwh": 24.0, "cost_eur": 6.0},
           {"start": "2026-12-05T12:00:00+01:00", "kwh": 20.0, "pv_kwh": 20.0, "bat_kwh": 0.0, "grid_kwh": 0.0, "cost_eur": 0.0},
           {"start": "2026-11-20T12:00:00+01:00", "kwh": 10.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 10.0, "cost_eur": 3.0}]
    m = months(ses, TZ, 20.0, n=3, now=T0)
    assert [x["month"] for x in m] == ["2026-12", "2026-11", "2026-10"]
    dec = m[0]
    assert dec["n"] == 2 and dec["kwh"] == 50.0 and dec["pv_share"] == 0.52 and dec["km"] == 250
    assert dec["eur_100km"] == 2.4 and "fuel_eur" not in dec
    assert m[2]["kwh"] == 0 and m[2]["km"] is None and m[2]["eur_100km"] is None


def test_grid_power_without_a_price_is_counted_apart():
    tr = SessionTracker()
    tr.observe(T0, 11000, (0.0, 0.0, 1.0), 0.30, 40, True)
    feed(tr, 5, 60, 11000, (0.0, 0.0, 1.0), 0.30)
    feed(tr, 60, 120, 11000, (0.0, 0.0, 1.0), None)  # price sensor gone
    done = tr.observe(T0 + timedelta(hours=2), 0, (1, 0, 0), None, 60, False)
    assert done["noprice_kwh"] == 11.0 and done["cost_eur"] == round(11.0 * 0.30, 2)
    m = months(tr.sessions, TZ, 20.0, now=T0)[0]
    assert m["noprice_kwh"] == 11.0
    # A session with prices throughout has no such key.
    tr2 = SessionTracker()
    feed(tr2, 0, 60, 11000, (0.0, 0.0, 1.0), 0.30)
    assert "noprice_kwh" not in tr2.observe(T0 + timedelta(hours=1), 0, (1, 0, 0), 0.3, None, False)


def test_the_wallbox_meter_counts_the_kwh() -> None:
    tr = SessionTracker()
    t = T0
    sun = (0.5, 0.0, 0.5)
    tr.observe(t, 0, sun, 0.3, 40, True, meter=1000.0)
    for i in range(1, 13):  # an hour at 11 kW by the power readings
        tr.observe(t + timedelta(minutes=5 * i), 11000, sun, 0.3, 50, True, meter=1000.0 + 10.0 * i / 12)
    done = tr.observe(t + timedelta(minutes=70), 0, sun, 0.3, 60, False, meter=1010.0)
    assert done["kwh"] == 10.0 and done["metered"] is True
    assert done["pv_kwh"] == 5.0 and done["grid_kwh"] == 5.0 and done["cost_eur"] == 1.5
    # A meter that jumps (reset, wrong sensor) is ignored.
    tr.observe(t + timedelta(hours=3), 0, sun, 0.3, 40, True, meter=5.0)
    for i in range(1, 13):
        tr.observe(t + timedelta(hours=3, minutes=5 * i), 11000, sun, 0.3, 50, True, meter=5.0 + 500.0)
    done = tr.observe(t + timedelta(hours=4, minutes=10), 0, sun, 0.3, 60, False, meter=505.0)
    assert "metered" not in done and done["kwh"] == 11.92  # from the power readings


def test_a_meter_that_hangs_or_starts_again_at_zero_does_not_count() -> None:
    from custom_components.home_energy_center.sessions import SessionTracker

    base = {"kwh": 22.0, "pv_kwh": 2.0, "bat_kwh": 0.0, "grid_kwh": 20.0, "cost_eur": 6.0}
    assert SessionTracker.scaled({**base, "meter_from": 100.0, "meter_to": 100.0}) ["kwh"] == 22.0  # hangs
    assert SessionTracker.scaled({**base, "meter_from": 12.0, "meter_to": 22.0})["kwh"] == 22.0  # per session
    out = SessionTracker.scaled({**base, "meter_from": 100.0, "meter_to": 121.0})
    assert out["kwh"] == 21.0 and out["metered"]


def test_a_session_keeps_its_hours_its_way_and_the_temperature() -> None:
    tr = SessionTracker()
    t = datetime(2026, 12, 10, 23, 30, tzinfo=TZ)  # over midnight
    for i in range(13):  # an hour at 11 kW, readings every 5 minutes
        mode = "cheap" if i < 10 else "now"
        tr.observe(t + timedelta(minutes=5 * i), 11000, (0.0, 0.2, 0.8), 0.25, 40, True, tags={"mode": mode, "temp": 2.0 if i < 6 else 4.0})
    done = tr.observe(t + timedelta(minutes=65), 0, (1, 0, 0), 0.25, 60, False)
    assert [r[0] for r in done["slots"]] == ["2026-12-10T22:00:00+00:00", "2026-12-10T23:00:00+00:00"]  # UTC
    assert sum(r[1] + r[2] + r[3] for r in done["slots"]) == pytest.approx(done["kwh"], abs=0.01)
    assert done["slots"][0][2] == pytest.approx(5.5 * 0.2, abs=0.01) and done["slots"][0][4] == pytest.approx(5.5 * 0.8 * 0.25, abs=0.01)
    assert done["mode"] == "cheap" and done["temp_c"] == 3.1  # 6 readings at 2 °C, 7 at 4 °C
    assert "slots" not in summary(done)
    assert summary({**done, "throttled": True})["throttled"] is True  # §14a: the CSV file says so too


def test_every_session_is_kept() -> None:
    tr = SessionTracker()
    for d in range(450):
        t = T0 + timedelta(days=d)
        tr.observe(t, 11000, (1, 0, 0), 0.3, None, True)
        tr.observe(t + timedelta(minutes=10), 11000, (1, 0, 0), 0.3, None, True)
        tr.observe(t + timedelta(minutes=11), 0, (1, 0, 0), 0.3, None, False)
    assert len(tr.sessions) == 450


def test_the_meter_scales_the_hours_too() -> None:
    cur = {"kwh": 10.0, "pv_kwh": 5.0, "bat_kwh": 0.0, "grid_kwh": 5.0, "cost_eur": 1.5, "meter_from": 0.0, "meter_to": 12.0,
           "slots": [["2026-12-09T09:00:00+00:00", 5.0, 0.0, 5.0, 1.5]]}
    assert SessionTracker.scaled(cur)["slots"][0][1:] == pytest.approx([6.0, 0.0, 6.0, 1.8])


def _ses(start, end, pv, bat, grid, cost, **kw):
    s = {"start": start.isoformat(), "end": end.isoformat(), "kwh": pv + bat + grid, "pv_kwh": pv, "bat_kwh": bat,
         "grid_kwh": grid, "cost_eur": cost, "minutes": int((end - start).total_seconds() // 60)}
    return {**s, **kw}


def test_a_night_charge_counts_for_both_days_and_old_sessions_are_spread() -> None:
    from custom_components.home_energy_center.sessions import rollup

    now = datetime(2026, 12, 11, 14, 0, tzinfo=TZ)
    # Old style, no hours: 22:00 to 02:00, 20 kWh from the grid, spread evenly.
    night = _ses(datetime(2026, 12, 10, 22, 0, tzinfo=TZ), datetime(2026, 12, 11, 2, 0, tzinfo=TZ), 0, 0, 20, 5.0)
    today = rollup([night], TZ, "day", 0, now=now)
    yday = rollup([night], TZ, "day", -1, now=now)
    assert today["total"]["kwh"] == 10.0 and yday["total"]["kwh"] == 10.0
    assert today["total"]["n"] == 1 and today["total"]["cost_eur"] == 2.5
    assert today["total"]["minutes"] == 120 and yday["total"]["minutes"] == 120  # half the energy, half the time
    assert len(today["bars"]) == 24 and today["bars"][0]["grid"] == 5.0 and today["bars"][2]["grid"] == 0
    assert today["prev"]["kwh"] == 10.0 and today["sessions"][0]["kwh"] == 20
    assert rollup([night], TZ, "week", 0, now=now)["total"]["kwh"] == 20.0


def test_periods_week_from_monday_month_year_all_and_clock_change() -> None:
    from custom_components.home_energy_center.sessions import rollup, span

    now = datetime(2026, 12, 11, 14, 0, tzinfo=TZ)  # a Friday
    w = span("week", 0, now, TZ)
    assert w[0] == datetime(2026, 12, 7, tzinfo=TZ) and w[-1] == datetime(2026, 12, 14, tzinfo=TZ) and len(w) == 8
    assert span("week", -1, now, TZ)[0] == datetime(2026, 11, 30, tzinfo=TZ)
    assert len(span("month", 0, now, TZ)) == 32 and span("month", -12, now, TZ)[0] == datetime(2025, 12, 1, tzinfo=TZ)
    assert span("year", -1, now, TZ)[0] == datetime(2025, 1, 1, tzinfo=TZ) and len(span("year", 0, now, TZ)) == 13
    assert len(span("day", 0, datetime(2026, 10, 25, 12, tzinfo=TZ), TZ)) == 26  # 25 hours when the clock goes back
    assert len(span("day", 0, datetime(2026, 3, 29, 12, tzinfo=TZ), TZ)) == 24  # 23 hours in spring
    s = [_ses(datetime(2025, 6, 1, 11, tzinfo=TZ), datetime(2025, 6, 1, 13, tzinfo=TZ), 10, 0, 0, 0.0),
         _ses(datetime(2026, 12, 8, 11, tzinfo=TZ), datetime(2026, 12, 8, 12, tzinfo=TZ), 4, 1, 5, 1.5)]
    a = rollup(s, TZ, "all", 0, now=now, price_now=0.3)
    assert [b["start"][:4] for b in a["bars"]] == ["2025", "2026"] and a["prev"] is None
    assert a["total"]["kwh"] == 20.0 and a["total"]["pv_share"] == 0.75 and a["first"].startswith("2025-06-01")
    y = rollup(s, TZ, "year", 0, now=now, price_now=0.3)
    assert y["bars"][11]["pv"] == 4.0 and y["bars"][11]["bat"] == 1.0 and y["total"]["n"] == 1
    assert y["total"]["saved_eur"] == 1.5  # 5 kWh sun and battery at the 30 ct the grid part cost
    assert y["prev"]["kwh"] == 10.0


def test_the_car_filter_and_kilometres_at_the_temperature() -> None:
    from custom_components.home_energy_center.sessions import rollup

    now = datetime(2026, 12, 11, 14, 0, tzinfo=TZ)
    t = datetime(2026, 12, 9, 10, tzinfo=TZ)
    s = [_ses(t, t + timedelta(hours=1), 0, 0, 20, 6.0, temp_c=-5.0),
         _ses(t + timedelta(hours=3), t + timedelta(hours=4), 0, 0, 10, 3.0, other=True)]
    cons = lambda temp: 25.0 if temp is not None and temp < 0 else 20.0  # noqa: E731
    own = rollup(s, TZ, "week", 0, now=now, consumption=cons)
    assert own["total"]["kwh"] == 20.0 and own["total"]["km"] == 80 and own["total"]["eur_100km"] == 7.5
    assert own["has_other"] is True and len(own["sessions"]) == 1
    assert own["cars"] == {"own": {"n": 1, "kwh": 20.0}, "other": {"n": 1, "kwh": 10.0}}
    assert rollup(s[:1], TZ, "week", 0, now=now)["cars"] is None  # never another car: no menu
    other = rollup(s, TZ, "week", 0, car="other", now=now, consumption=cons)
    assert other["total"]["kwh"] == 10.0 and other["total"]["km"] is None
    both = rollup(s, TZ, "week", 0, car="all", now=now, consumption=cons)
    assert both["total"]["kwh"] == 30.0 and both["total"]["km"] == 80 and both["total"]["eur_100km"] == 7.5


def test_the_charge_going_on_is_counted_and_listed() -> None:
    from custom_components.home_energy_center.sessions import rollup

    now = datetime(2026, 12, 11, 14, 0, tzinfo=TZ)
    tr = SessionTracker()
    for i in range(13):
        tr.observe(datetime(2026, 12, 11, 12, 0, tzinfo=TZ) + timedelta(minutes=5 * i), 6000, (1, 0, 0), 0.3, 50, True)
    out = rollup([], TZ, "day", 0, now=now, current=SessionTracker.scaled(tr.current))
    assert out["total"]["kwh"] == 6.0 and out["sessions"][0]["cur"] is True and "slots" not in out["sessions"][0]


async def test_every_session_for_the_csv(hass, hass_ws_client) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.home_energy_center.const import DOMAIN

    from .test_init import MAPPING, W, _states

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    start = T0.isoformat()
    entry.runtime_data.sessions.sessions = [
        {"start": start, "end": start, "kwh": 10.0, "pv_kwh": 5.0, "bat_kwh": 0.0, "grid_kwh": 5.0, "cost_eur": 1.5, "minutes": 60},
        {"start": start, "end": start, "kwh": 20.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 20.0, "cost_eur": 6.0, "minutes": 120},
    ] * 10
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/sessions"})
    out = (await client.receive_json())["result"]["sessions"]
    assert len(out) == 20 and out[0]["kwh"] == 20.0 and out[1]["ct_kwh"] == 15.0


def test_right_away_against_the_automation() -> None:
    """Plugged in at 18:00 at 40 ct, charged at 02:00 at 20 ct: right away would have cost twice."""
    t0 = datetime(2026, 12, 1, 18, tzinfo=UTC)
    log = PlugLog()
    for q in range(10 * 4):  # every quarter hour until 04:00
        now = t0 + timedelta(minutes=15 * q)
        log.observe(now, 0.40 if now.hour >= 18 else 0.20, 0.0, 0.0)
    assert log.right_away(10, 10_000) == pytest.approx((4.0, 10.0))
    done = {"kwh": 10.0, "cost_eur": 2.0, "soc_to": 80, "mode": "cheap"}
    done.update(compare(log, done, 10_000, 80, True))
    assert done["now_eur"] == 4.0 and done["reached"] is True and done["goal"] == 80
    assert summary({**done, "pv_kwh": 0.0, "grid_kwh": 10.0})["gain_eur"] == 2.0
    # The next charge of the same plug-in starts where this one would have ended.
    assert log.data["used"] == 10.0 and log.right_away(10, 10_000) == pytest.approx((4.0, 10.0))


def test_right_away_takes_the_sun_of_its_hours() -> None:
    t0 = datetime(2026, 6, 1, 12, tzinfo=UTC)
    log = PlugLog()
    for q in range(9):
        log.observe(t0 + timedelta(minutes=15 * q), 0.30, 5_000.0, 0.0)
    cost, grid = log.right_away(10, 10_000)
    assert grid == pytest.approx(5.0) and cost == pytest.approx(1.5)
    assert log.right_away(50, 10_000) is None  # more than the hours seen


def test_no_comparison_without_the_hours_or_a_strategy() -> None:
    t0 = datetime(2026, 12, 1, 18, tzinfo=UTC)
    log = PlugLog()
    for q in range(9):
        log.observe(t0 + timedelta(minutes=15 * q), 0.30, 0.0, 0.0)
    assert "now_eur" not in compare(log, {"kwh": 5.0, "mode": "now"}, 10_000, None, True)
    # Still plugged in below the goal: left open, it may get there later.
    assert compare(log, {"kwh": 1.0, "mode": "hand", "soc_to": 50}, 10_000, 80, False) == {}
    del log.data["hours"][0]
    log.data["used"] = 0.0
    assert log.right_away(1, 10_000) is None
