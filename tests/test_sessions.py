"""Charging sessions: energy, sources, cost, end of a session, monthly totals."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.energy_cockpit.sessions import SessionTracker, months, summary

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


def test_monthly_totals_with_cost_per_100_km_and_fuel():
    ses = [{"start": "2026-12-02T18:00:00+01:00", "kwh": 30.0, "pv_kwh": 6.0, "bat_kwh": 0.0, "grid_kwh": 24.0, "cost_eur": 6.0},
           {"start": "2026-12-05T12:00:00+01:00", "kwh": 20.0, "pv_kwh": 20.0, "bat_kwh": 0.0, "grid_kwh": 0.0, "cost_eur": 0.0},
           {"start": "2026-11-20T12:00:00+01:00", "kwh": 10.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 10.0, "cost_eur": 3.0}]
    m = months(ses, TZ, 20.0, {"l_100km": 7.0, "eur_l": 1.8}, n=3, now=T0)
    assert [x["month"] for x in m] == ["2026-12", "2026-11", "2026-10"]
    dec = m[0]
    assert dec["n"] == 2 and dec["kwh"] == 50.0 and dec["pv_share"] == 0.52 and dec["km"] == 250
    assert dec["eur_100km"] == 2.4 and dec["fuel_eur"] == 31.5
    assert m[2]["kwh"] == 0 and m[2]["km"] is None and m[2]["eur_100km"] is None
    assert months(ses, TZ, 20.0, None, n=1, now=T0)[0]["fuel_eur"] is None


def test_grid_power_without_a_price_is_counted_apart():
    tr = SessionTracker()
    tr.observe(T0, 11000, (0.0, 0.0, 1.0), 0.30, 40, True)
    feed(tr, 5, 60, 11000, (0.0, 0.0, 1.0), 0.30)
    feed(tr, 60, 120, 11000, (0.0, 0.0, 1.0), None)  # price sensor gone
    done = tr.observe(T0 + timedelta(hours=2), 0, (1, 0, 0), None, 60, False)
    assert done["noprice_kwh"] == 11.0 and done["cost_eur"] == round(11.0 * 0.30, 2)
    m = months(tr.sessions, TZ, 20.0, None, now=T0)[0]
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


def test_totals_over_30_days_365_days_and_the_year() -> None:
    from custom_components.energy_cockpit.sessions import periods

    def sess(days_ago, kwh, pv, grid, cost):
        start = (T0 - timedelta(days=days_ago)).isoformat()
        return {"start": start, "end": start, "kwh": kwh, "pv_kwh": pv, "bat_kwh": 0.0, "grid_kwh": grid, "cost_eur": cost, "minutes": 60}

    s = [sess(400, 10, 10, 0, 0), sess(100, 20, 0, 20, 6.0), sess(5, 10, 5, 5, 1.5)]
    out = {p["key"]: p for p in periods(s, TZ, 0.30, now=T0)}
    assert out["30d"]["n"] == 1 and out["30d"]["kwh"] == 10 and out["30d"]["pv_share"] == 0.5
    assert out["30d"]["ct_kwh"] == 15.0 and out["30d"]["saved_eur"] == 1.5  # 5 kWh solar at 30 ct
    assert out["365d"]["n"] == 2 and out["365d"]["cost_eur"] == 7.5
    assert out["year"]["n"] == 2  # the session 100 days ago lies in this year (since 1 January)
    # Without any grid kWh, today's price values the solar part.
    out = {p["key"]: p for p in periods([sess(400, 10, 10, 0, 0)], TZ, 0.30, now=T0 + timedelta(days=0))}
    assert out["365d"]["n"] == 0 and out["365d"]["pv_share"] is None


def test_a_meter_that_hangs_or_starts_again_at_zero_does_not_count() -> None:
    from custom_components.energy_cockpit.sessions import SessionTracker

    base = {"kwh": 22.0, "pv_kwh": 2.0, "bat_kwh": 0.0, "grid_kwh": 20.0, "cost_eur": 6.0}
    assert SessionTracker.scaled({**base, "meter_from": 100.0, "meter_to": 100.0}) ["kwh"] == 22.0  # hangs
    assert SessionTracker.scaled({**base, "meter_from": 12.0, "meter_to": 22.0})["kwh"] == 22.0  # per session
    out = SessionTracker.scaled({**base, "meter_from": 100.0, "meter_to": 121.0})
    assert out["kwh"] == 21.0 and out["metered"]


async def test_every_session_for_the_csv(hass, hass_ws_client) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.energy_cockpit.const import DOMAIN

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
    await client.send_json_auto_id({"type": "energy_cockpit/sessions"})
    out = (await client.receive_json())["result"]["sessions"]
    assert len(out) == 20 and out[0]["kwh"] == 20.0 and out[1]["ct_kwh"] == 15.0
