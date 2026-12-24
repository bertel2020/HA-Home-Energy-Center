"""What the automation did on a day: counting it and telling it."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.home_energy_center.appliance import Job
from custom_components.home_energy_center.coordinator.box import load_car_sched
from custom_components.home_energy_center.coordinator.daily import KEEP_DAYS
from custom_components.home_energy_center.heatpump import BLOCK, NORMAL

from .test_weekly import _setup

DAY = date(2026, 12, 17)


def _count(co, minutes: int, start: float = 1000.0) -> float:
    """The tick once a minute."""
    co.count_day(start)
    for i in range(1, minutes + 1):
        co.count_day(start + 60 * i)
    return start + 60 * minutes


async def test_the_day_is_counted(hass: HomeAssistant, freezer, monkeypatch) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-17 10:00:00+01:00")
    co = await _setup(hass)
    co._day_counted = None
    records: dict = {}
    state = [NORMAL]
    monkeypatch.setattr(co, "_house_records", lambda: records)
    monkeypatch.setattr(co, "_hp_state", lambda: state[0])

    at = _count(co, 10)
    assert co.day_report(DAY)["house"] == {}  # nothing held, nothing to tell
    records.update({"lock": {}, "dev:switch.rod": {}})
    co._house_view = {"held": "2026-12-17T17:00:00+00:00"}
    state[0], co.sched["hp_why"] = BLOCK, "dear"
    at = _count(co, 30, at)
    co._house_view = {"held": None}  # from now on only kept out of the car
    at = _count(co, 4, at)
    got = co.day_report(DAY)
    assert got["house"]["hold"]["minutes"] == 30 and "spare" not in got["house"]  # 4 minutes are not worth a word
    assert got["house"]["hp_block"]["minutes"] == 34 and got["house"]["hp_block"]["why"] == "dear"
    assert [d["minutes"] for d in got["devices"]] == [34]
    co.count_day(at + 3600)  # a long gap (a restart) is left out
    assert co.day_report(DAY)["house"]["hp_block"]["minutes"] == 34
    # The next day has its own count, and the oldest days go.
    freezer.move_to("2026-12-18 10:00:00+01:00")
    _count(co, 6, at + 7200)
    assert co.day_report(date(2026, 12, 18))["house"]["spare"]["minutes"] == 6
    assert co.day_report(DAY)["house"]["hp_block"]["minutes"] == 34
    co.sched["auto_days"] = {(DAY - timedelta(days=i)).isoformat(): {} for i in range(100)}
    co._day_counts()
    assert len(co.sched["auto_days"]) == KEEP_DAYS and "2026-12-18" in co.sched["auto_days"]


async def test_the_counts_leave_the_departures_alone(hass: HomeAssistant, freezer, monkeypatch) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-17 05:00:00+01:00")
    co = await _setup(hass)
    co._day_counted = None
    monkeypatch.setattr(co, "_house_records", lambda: {"charge": {}})
    leaves = {"2026-12-17": {"t": "07:30", "goal": 80, "unit": "%"}}
    co.sched["days"] = dict(leaves)
    _count(co, 10)
    assert co.sched["days"] == leaves
    assert co.day_report(DAY)["house"]["charge"]["minutes"] == 10


async def test_counts_kept_among_the_departures_move_out(hass: HomeAssistant) -> None:
    co = await _setup(hass)
    counts = {"charge": {"s": 600.0, "from": "2026-12-17T04:00:00+00:00", "to": "2026-12-17T04:10:00+00:00"}}
    load_car_sched(co, {"days": {
        "2026-12-16": {}, "2026-12-17": dict(counts),
        "2026-12-18": {"t": "07:30", "goal": 80, "unit": "%", **counts},  # a departure that was counted into
        "2026-12-19": {"off": True}}})  # does not leave that day
    co._split_days()
    assert co.sched["days"] == {"2026-12-18": {"t": "07:30", "goal": 80, "unit": "%"}, "2026-12-19": {"off": True}}
    assert co.sched["auto_days"] == {"2026-12-17": counts, "2026-12-18": counts}


async def test_only_planned_runs_and_automatic_charges(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-17 20:00:00+01:00")
    co = await _setup(hass)
    at = datetime(2026, 12, 17, 11, tzinfo=dt_util.UTC)
    run = Job(state="done", start_at=at, since=at + timedelta(hours=2), wh=1100.0, plan={"cost": 0.1})
    co.count_appliance("sensor.dishwasher", run)
    co.count_appliance("sensor.dishwasher", Job(state="done", start_at=at, wh=900.0, plan={"fixed": True}))
    co.count_appliance("sensor.dishwasher", Job(state="done", wh=900.0))

    def charge(start: str, **more):
        return {"start": start, "end": start, "kwh": 10.0, "pv_kwh": 0.0, "grid_kwh": 10.0, "cost_eur": 2.0, "mode": "cheap", **more}

    co.sessions.sessions = [
        charge("2026-12-16T23:30:00+00:00", now_eur=5.0),  # half past midnight here: this day's
        charge("2026-12-17T05:00:00+00:00", now_eur=1.5),
        charge("2026-12-17T08:00:00+00:00", mode="now"), charge("2026-12-17T09:00:00+00:00", other=True),
        charge("2026-12-17T23:30:00+00:00"),  # the next day's
    ]
    got = co.day_report(DAY)
    assert [r["kwh"] for r in got["runs"]] == [1.1]
    assert len(got["cars"]) == 1 and got["cars"][0]["kwh"] == 20.0 and len(got["cars"][0]["times"]) == 2
    assert got["cars"][0]["gain_eur"] == 2.5  # 3.00 saved, 0.50 dearer
    assert got["cars"][0]["own_kwh"] == 0.0
    # Charged in "sun", but where the power came from is told as it was: roof and home battery are one's own.
    co.sessions.sessions = [charge("2026-12-17T10:00:00+00:00", mode="sun", pv_kwh=3.0, bat_kwh=1.0, grid_kwh=6.0),
                            charge("2026-12-17T12:00:00+00:00", mode="sun")]
    assert [(c["mode"], c["kwh"], c["own_kwh"]) for c in co.day_report(DAY)["cars"]] == [("sun", 20.0, 4.0)]
    co.sessions.sessions = [charge("2026-12-17T23:30:00+00:00")]
    # A charge that could not be compared leaves no half sum.
    assert co.day_report(date(2026, 12, 18))["cars"][0]["gain_eur"] is None
    assert co.day_report(date(2026, 1, 1)) == {"available": True, "day": "2026-01-01", "cars": [], "house": {}, "devices": [], "runs": []}


async def test_the_panel_asks_for_a_day(hass: HomeAssistant, hass_ws_client) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/auto_day", "day": "2026-01-01"})
    assert (await client.receive_json())["result"] == {"available": True, "day": "2026-01-01", "cars": [], "house": {}, "devices": [], "runs": []}
    await client.send_json_auto_id({"type": "home_energy_center/auto_day", "day": "2026-13-45"})
    assert (await client.receive_json())["success"] is False
