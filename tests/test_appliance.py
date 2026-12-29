"""Appliances with a start window: runs, the learnt programme and the best start."""

import re

import pytest

from custom_components.home_energy_center.appliance import (
    Program, Run, Slot, best_start, find_runs, last_start, learn, manual_program, run_cost, take,
)

M = 60.0  # one minute in seconds


def _wash(t0: float) -> list[tuple[float, float]]:
    """A 90-minute wash: 30 min heating at 2000 W, a 5-minute soak, 55 min at 200 W."""
    return [(t0, 2000.0), (t0 + 30 * M, 2.0), (t0 + 35 * M, 200.0), (t0 + 90 * M, 1.0)]


def test_a_run_with_a_short_pause_is_one_run() -> None:
    runs = find_runs(_wash(0.0), until=200 * M)
    assert len(runs) == 1
    r = runs[0]
    assert r.start == 0.0 and r.end == 90 * M
    assert r.wh == pytest.approx(1000 + 2 * 5 / 60 + 200 * 55 / 60)  # the soak at 2 W counts too
    # Quarters from the start: two of heating, then the soak and the spin.
    assert r.quarters[0] == pytest.approx(500) and r.quarters[1] == pytest.approx(500)
    assert len(r.quarters) == 6


def test_a_run_still_going_or_just_ended_is_left_out() -> None:
    assert find_runs(_wash(0.0), until=95 * M) == []  # off for only 5 minutes
    assert find_runs(_wash(0.0)[:2], until=20 * M) == []
    assert len(find_runs(_wash(0.0), until=100 * M)) == 1


def test_two_runs_a_blip_and_an_outage() -> None:
    samples = [*_wash(0.0), (300 * M, 80.0), (301 * M, 0.0), *_wash(600 * M)]
    runs = find_runs(samples, until=900 * M)
    assert [r.start for r in runs] == [0.0, 600 * M]  # the minute at 80 W is no programme
    # An unavailable reading counts as off: the run ends there.
    cut = [(0.0, 2000.0), (20 * M, None), (60 * M, 5.0)]
    assert [r.end for r in find_runs(cut, until=90 * M)] == [20 * M]


def test_the_programme_is_the_median_run_with_its_shape() -> None:
    runs = [find_runs(_wash(0.0), until=200 * M)[0]] * 3
    short = Run(start=0.0, end=60 * M, wh=600.0, quarters=[150.0] * 4)
    prog = learn([*runs, short])
    assert prog is not None and prog.runs == 4
    assert prog.seconds == 90 * M and len(prog.profile) == 6
    assert prog.profile[0] > prog.profile[-1]  # heating first
    assert prog.wh == pytest.approx(runs[0].wh, rel=0.01)
    assert learn([]) is None


def test_only_the_latest_runs_teach() -> None:
    old = Run(0.0, 4 * 3600, 4000.0, [250.0] * 16)
    new = Run(0.0, 30 * M, 500.0, [250.0, 250.0])
    assert learn([old] * 5 + [new] * 10).seconds == 30 * M


def test_a_programme_set_by_hand() -> None:
    prog = manual_program(150, 1.0)
    assert prog is not None and len(prog.profile) == 10 and prog.wh == pytest.approx(1000) and prog.runs == 0
    assert manual_program(0, 1.0) is None and manual_program(60, 0) is None


def _day(sun: list[float], price: float = 0.30) -> list[Slot]:
    return [Slot(w, price) for w in sun]


def test_it_waits_for_the_sun() -> None:
    prog = Program(profile=[500.0, 500.0], seconds=30 * M)
    slots = _day([0, 0, 0, 2000, 2000, 2000, 0, 0])
    plan = best_start(prog, slots, latest=6)
    assert plan.index == 3 and plan.cost == 0 and plan.sun_share == 1
    assert plan.now_cost == pytest.approx(0.30) and plan.now_sun_share == 0
    assert plan.saving == pytest.approx(0.30) and not plan.late


def test_the_heater_goes_where_the_sun_is_strongest() -> None:
    prog = Program(profile=[500.0, 50.0], seconds=30 * M)
    # Sun only in slot 2: the heavy quarter must land there, not the light one.
    plan = best_start(prog, _day([0, 0, 2000, 0, 0]), latest=3)
    assert plan.index == 2


def test_the_cheapest_quarters_without_sun_and_earlier_on_a_tie() -> None:
    prog = Program(profile=[250.0], seconds=15 * M)
    slots = [Slot(0, 0.40), Slot(0, 0.20), Slot(0, 0.30), Slot(0, 0.20)]
    assert best_start(prog, slots, latest=3).index == 1
    assert best_start(prog, _day([0, 0, 0]), latest=2).index == 0  # nothing to win: now
    # Unknown weights count as nothing: only the sun decides.
    assert best_start(prog, [Slot(0, None), Slot(1500, None)], latest=1).index == 1


def test_the_deadline() -> None:
    prog = Program(profile=[250.0] * 4, seconds=60 * M)
    t0 = 1000 * M
    assert last_start(t0, t0 + 2 * 3600, prog) == 4  # start at 1:00 at the latest, done at 2:00
    assert last_start(t0, t0 + 59 * M, prog) < 0
    sun = _day([0, 0, 0, 0, 0, 0, 3000, 3000, 3000, 3000])
    assert best_start(prog, sun, latest=4).index == 4  # as much of the late sun as the deadline allows
    late = best_start(prog, sun, latest=-1)
    assert late.index == 0 and late.late
    # Not enough forecast for even one run.
    assert best_start(prog, sun[:3], latest=5) is None
    # The deadline beyond the forecast: only starts the slots can tell about.
    assert best_start(prog, sun, latest=50).index == 6


def test_a_planned_run_leaves_less_sun_for_the_next() -> None:
    prog = Program(profile=[500.0, 500.0], seconds=30 * M)
    slots = _day([0, 2000, 2000, 2000, 2000, 0])
    first = best_start(prog, slots, latest=4)
    assert first.index == 1
    rest = take(prog, slots, first.index)
    assert [s.surplus_w for s in rest] == [0, 0, 0, 2000, 2000, 0]
    assert slots[1].surplus_w == 2000  # the input is left alone
    assert best_start(prog, rest, latest=4).index == 3
    assert run_cost(prog.profile, rest, 1) == (pytest.approx(0.30), 0.0)


async def test_the_settings_of_appliances_are_checked(hass, hass_ws_client) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.home_energy_center.const import DOMAIN

    w = {"unit_of_measurement": "W"}
    hass.states.async_set("sensor.grid", "100", w)
    hass.states.async_set("sensor.washer", "0", w)
    hass.states.async_set("sensor.dish", "0", w)
    hass.states.async_set("button.washer_start", "unknown")
    hass.states.async_set("switch.dish_plug", "on")
    hass.states.async_set("binary_sensor.washer_remote", "off")
    hass.states.async_set("switch.rod", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    two = {"appliances": ["sensor.washer", "sensor.dish"]}
    ok = await save({**two, "appliance_setup": {
        "sensor.washer": {"start": "button.washer_start", "ready": "binary_sensor.washer_remote", "finish": 18, "prefer": "sun"},
        "sensor.dish": {"start": "switch.dish_plug", "off_after": True, "minutes": 150, "kwh": 1.1},
    }})
    assert ok["ok"] is True
    assert entry.options["appliance_setup"]["sensor.dish"]["off_after"] is True
    # Only a notification: no start entity at all.
    assert (await save({**two, "appliance_setup": {"sensor.dish": {"finish": 7}}}))["ok"] is True

    def errors(setup: dict, **more) -> dict:
        return save({**two, **more, "appliance_setup": setup})

    assert (await errors({"sensor.other": {"finish": 18}}))["errors"] == {"appliance_setup": "invalid"}
    assert (await errors({"sensor.washer": {"start": "sensor.grid"}}))["errors"] == {"ap~start~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"start": "button.gone"}}))["errors"] == {"ap~start~sensor.washer": "entity_not_found"}
    assert (await errors({"sensor.washer": {"ready": "switch.rod"}}))["errors"] == {"ap~ready~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"finish": 24}}))["errors"] == {"ap~finish~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"prefer": "fast"}}))["errors"] == {"ap~prefer~sensor.washer": "invalid"}
    # One socket starts one appliance, and not one the surplus control switches too.
    same = {"sensor.washer": {"start": "switch.dish_plug"}, "sensor.dish": {"start": "switch.dish_plug"}}
    assert set((await errors(same))["errors"]) == {"ap~start~sensor.washer", "ap~start~sensor.dish"}
    assert (await errors({"sensor.washer": {"start": "switch.rod"}}, switched=["switch.rod"]))["errors"] == {"ap~start~sensor.washer": "duplicate"}
    # Nor a contact of the heat pump, nor what starts a further wallbox.
    for contact in ("hp_block", "hp_boost"):
        assert "ap~start~sensor.washer" in (await errors({"sensor.washer": {"start": "switch.rod"}}, **{contact: "switch.rod"}))["errors"]
    box = {"id": "wb2", "ev_power": "sensor.grid", "ev_enable": "switch.rod"}
    assert (await errors({"sensor.washer": {"start": "switch.rod"}}, wallboxes=[box]))["errors"]["ap~start~sensor.washer"] == "duplicate"
    assert (await save({"appliances": ["sensor.washer", "sensor.washer"]}))["errors"] == {"appliances": "duplicate"}


# ---------------------------------------------------------------------------------------------- the run

from datetime import UTC, datetime, timedelta

from custom_components.home_energy_center.appliance import Job, finish_by, slots_from

T0 = datetime(2026, 6, 1, 9, 40, tzinfo=UTC)


def _at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_ready_planned_started_running_done() -> None:
    job = Job()
    job.make_ready(T0, _at(480))
    assert job.state == "ready"
    assert job.place(T0, _at(90), {"sun": 1.0})
    assert job.state == "planned" and job.start_at == _at(90)
    assert job.tick(_at(60), 0.0, can_start=True) == []
    assert job.tick(_at(90), 0.0, can_start=True) == ["start"] and job.state == "starting"
    assert job.tick(_at(91), 2000.0, can_start=True) == ["running"]
    job.tick(_at(121), 2000.0, True)  # half an hour at 2 kW
    job.tick(_at(151), 3.0, True)  # low from here
    assert job.wh == pytest.approx(2000.0, abs=1)
    assert job.tick(_at(155), 3.0, True) == [] and job.state == "running"  # a pause, not the end
    assert job.tick(_at(162), 3.0, True) == ["done"] and job.state == "done" and job.since == _at(151)
    job.tick(_at(151 + 12 * 60), 0.0, True)
    assert job.state == "off"  # forgotten after half a day


def test_the_start_moves_with_the_forecast_until_it_is_close() -> None:
    job = Job()
    job.make_ready(T0, _at(480))
    job.place(T0, _at(90), {"sun": 0.8})
    assert job.place(_at(10), _at(120), {"sun": 0.9}) and job.start_at == _at(120)
    assert not job.place(_at(110), _at(200), {"sun": 1.0})  # ten minutes before: it stays
    job.start_now(_at(111))
    assert job.start_at == _at(111) and job.fixed
    assert not job.place(_at(111), _at(300), {"sun": 1.0})


def test_no_power_after_the_start_and_no_way_to_start() -> None:
    job = Job()
    job.make_ready(T0, _at(480))
    job.place(T0, T0, {})
    job.tick(T0, 0.0, True)
    assert job.tick(_at(2), 0.0, True) == [] and job.state == "starting"
    assert job.tick(_at(3), 0.0, True) == ["failed"] and job.state == "failed"
    assert job.tick(_at(30), 0.0, True) == [] and job.state == "failed"  # no second try
    assert job.tick(_at(31), 500.0, True) == ["running"]  # started by hand after all
    other = Job()
    other.make_ready(T0, _at(480))
    other.place(T0, _at(30), {})
    assert other.tick(_at(30), 0.0, can_start=False) == ["due"] and other.state == "due"
    assert other.tick(_at(45), 800.0, can_start=False) == ["running"]


def test_started_by_hand_while_it_waits() -> None:
    job = Job()
    job.make_ready(T0, _at(480))
    job.place(T0, _at(120), {})
    assert job.tick(_at(5), 1800.0, True) == ["running"]


def test_a_job_survives_a_restart() -> None:
    job = Job()
    job.make_ready(T0, _at(480))
    job.place(T0, _at(90), {"sun": 0.5, "end": _at(250).isoformat()})
    back = Job.from_dict(job.to_dict())
    assert back == job
    assert Job.from_dict({"state": "nonsense", "finish": "no date"}) == Job()


def test_the_deadline_leaves_time_for_a_run() -> None:
    assert finish_by(T0, 18, 3 * 3600) == T0.replace(hour=18, minute=0)
    assert finish_by(T0, 11, 3 * 3600) == T0.replace(hour=11, minute=0) + timedelta(days=1)
    assert finish_by(T0, 7, 3600) == T0.replace(hour=7, minute=0) + timedelta(days=1)


def test_quarters_from_hours() -> None:
    h = T0.replace(minute=0)
    first, slots = slots_from([(h + timedelta(hours=1), 2000.0, 0.3), (h, 100.0, 0.2)], T0)
    assert first == T0.replace(minute=30)  # 9:40 is in the quarter from 9:30
    assert [s.surplus_w for s in slots] == [100.0, 100.0, 2000.0, 2000.0, 2000.0, 2000.0]
    # A gap ends the slots; hours that begin later than now give none.
    assert len(slots_from([(h, 1.0, 1.0), (h + timedelta(hours=2), 1.0, 1.0)], T0)[1]) == 2
    assert slots_from([(h + timedelta(hours=1), 1.0, 1.0)], T0)[1] == []


# ---------------------------------------------------------------------------------------------- in Home Assistant

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events, async_mock_service

from custom_components.home_energy_center.const import DOMAIN as HEC

WATT = {"unit_of_measurement": "W"}


async def _appliances(hass, freezer):
    freezer.move_to("2026-06-01 09:40:00+00:00")
    hass.states.async_set("sensor.grid", "100", WATT)
    hass.states.async_set("sensor.washer", "0", {**WATT, "friendly_name": "Washer"})
    hass.states.async_set("sensor.dryer", "0", {**WATT, "friendly_name": "Dryer"})
    hass.states.async_set("button.washer_start", "unknown")
    hass.states.async_set("switch.dryer_plug", "on")
    entry = MockConfigEntry(domain=HEC, data={}, options={
        "grid_power": "sensor.grid", "appliances": ["sensor.washer", "sensor.dryer"],
        "appliance_setup": {"sensor.washer": {"start": "button.washer_start"},
                            "sensor.dryer": {"start": "switch.dryer_plug", "off_after": True, "minutes": 60, "kwh": 2.0}},
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    # The forecast: no sun before 11:00 UTC, then 3 kW to spare.
    hours = [{"t": f"2026-06-01T{h:02d}:00:00+00:00", "kind": "now" if h == 9 else "forecast", "price": 0.3,
              "spare": 0.0 if h < 11 else 3000.0} for h in range(9, 21)]
    result = {"hours": hours}

    async def history(*_a, **_k):
        coordinator._history = (None, None, result)
        return result

    coordinator.async_history = history
    coordinator._history = (None, None, result)
    return entry, coordinator


async def test_an_appliance_waits_for_the_sun_starts_runs_and_ends(hass, freezer) -> None:
    entry, coordinator = await _appliances(hass, freezer)
    presses = async_mock_service(hass, "button", "press")
    events = async_capture_events(hass, f"{HEC}_appliance")
    reg = er.async_get(hass)
    state_id = reg.async_get_entity_id("sensor", HEC, f"{entry.entry_id}_appliance_state_sensor.washer")
    assert state_id and reg.async_get_entity_id("button", HEC, f"{entry.entry_id}_appliance_ready_sensor.washer")
    assert hass.states.get(state_id).state == "off"

    await hass.services.async_call(HEC, "appliance_ready", {"appliance": "sensor.washer", "finish": "18:00"}, blocking=True)
    job = coordinator.appliance_job("sensor.washer")
    assert job.state == "planned" and job.start_at.isoformat() == "2026-06-01T11:00:00+00:00"
    assert job.plan["sun"] == 1.0 and job.plan["now_sun"] == 0.25  # now: 2 of 8 quarters reach the sun
    await hass.async_block_till_done()
    assert hass.states.get(state_id).state == "planned"

    freezer.move_to("2026-06-01 11:00:10+00:00")
    await coordinator.async_appliance_tick()
    assert len(presses) == 1 and presses[0].data == {"entity_id": "button.washer_start"}
    assert coordinator.appliance_job("sensor.washer").state == "starting"
    hass.states.async_set("sensor.washer", "2000", WATT)
    await coordinator.async_appliance_tick()
    assert coordinator.appliance_job("sensor.washer").state == "running"
    freezer.move_to("2026-06-01 12:00:10+00:00")
    hass.states.async_set("sensor.washer", "2", WATT)
    await coordinator.async_appliance_tick()
    freezer.move_to("2026-06-01 12:11:00+00:00")
    await coordinator.async_appliance_tick()
    job = coordinator.appliance_job("sensor.washer")
    assert job.state == "done" and job.wh == pytest.approx(2000, abs=5)
    assert [e.data["type"] for e in events] == ["ready", "start", "running", "done"]
    assert events[-1].data["kwh"] == pytest.approx(2.0, abs=0.01)


async def test_a_socket_waits_off_fails_without_power_and_is_turned_off_after(hass, freezer) -> None:
    _entry, coordinator = await _appliances(hass, freezer)
    offs = async_mock_service(hass, "switch", "turn_off")
    ons = async_mock_service(hass, "switch", "turn_on")
    await coordinator.async_appliance_ready("sensor.dryer", within=60)  # too short for the sun: now
    assert [c.data["entity_id"] for c in offs] == ["switch.dryer_plug"]  # off while it waits
    job = coordinator.appliance_job("sensor.dryer")
    assert job.state == "planned" and job.start_at <= datetime.fromisoformat("2026-06-01T09:45:00+00:00")
    await coordinator.async_appliance_tick()
    assert len(ons) == 1 and coordinator.appliance_job("sensor.dryer").state == "starting"
    freezer.move_to("2026-06-01 09:44:00+00:00")
    await coordinator.async_appliance_tick()
    assert coordinator.appliance_job("sensor.dryer").state == "failed"
    # Started by hand after all; when it ends, the socket goes off.
    hass.states.async_set("sensor.dryer", "1500", WATT)
    await coordinator.async_appliance_tick()
    hass.states.async_set("sensor.dryer", "0", WATT)
    freezer.move_to("2026-06-01 10:30:00+00:00")
    await coordinator.async_appliance_tick()
    freezer.move_to("2026-06-01 10:41:00+00:00")
    await coordinator.async_appliance_tick()
    assert coordinator.appliance_job("sensor.dryer").state == "done"
    assert [c.data["entity_id"] for c in offs] == ["switch.dryer_plug"] * 2


async def test_two_appliances_share_the_sun_and_the_plan_survives_a_reload(hass, freezer) -> None:
    entry, coordinator = await _appliances(hass, freezer)
    async_mock_service(hass, "switch", "turn_off")
    await coordinator.async_appliance_ready("sensor.washer")  # 2 h at 500 W
    await coordinator.async_appliance_ready("sensor.dryer")  # 1 h at 2 kW: the rest of the 3 kW does not cover it
    washer, dryer = coordinator.appliance_job("sensor.washer"), coordinator.appliance_job("sensor.dryer")
    assert washer.start_at.hour == 11
    assert dryer.start_at.hour >= 11 and dryer.plan["sun"] == 1.0
    assert not (washer.start_at <= dryer.start_at < washer.start_at + timedelta(hours=2)) or dryer.plan["sun"] == 1.0
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.appliance_job("sensor.washer") == washer
    await entry.runtime_data.async_appliance_cancel("sensor.washer")
    assert entry.runtime_data.appliance_job("sensor.washer").state == "off"


async def test_an_unknown_appliance_is_refused(hass, freezer) -> None:
    await _appliances(hass, freezer)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(HEC, "appliance_start", {"appliance": "sensor.grid"}, blocking=True)


async def _dialog_client(hass, hass_ws_client):
    # Register the integration’s static routes before the WebSocket freezes the HTTP router.
    # Sign in before _appliances moves the clock back to June.
    assert await async_setup_component(hass, HEC, {})
    return await hass_ws_client(hass)


async def test_the_dialog_sees_the_plan_before_it_is_made(hass, freezer, hass_ws_client) -> None:
    client = await _dialog_client(hass, hass_ws_client)
    _entry, coordinator = await _appliances(hass, freezer)
    await client.send_json_auto_id({"type": f"{HEC}/appliance", "appliance": "sensor.washer", "action": "preview", "finish": "18:00"})
    msg = await client.receive_json()
    v = msg["result"]
    assert v["start"].startswith("2026-06-01T11:00") and v["sun"] == 1.0 and v["now_sun"] == 0.25
    assert sum(q["run"] for q in v["quarters"]) == 8 and v["quarters"][6]["run"] and v["quarters"][6]["sun"] == 1.0
    assert {q["price"] for q in v["quarters"]} == {0.3}  # the price line of the dialog: a fixed tariff here
    assert coordinator.appliance_job("sensor.washer").state == "off"  # nothing planned yet
    await client.send_json_auto_id({"type": f"{HEC}/appliance", "appliance": "sensor.washer", "action": "ready", "within": 600})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"]["state"] == "planned" and msg["result"]["start_at"].startswith("2026-06-01T11:00")
    assert coordinator.payload()["appliances"][0]["state"] == "planned"
    await client.send_json_auto_id({"type": f"{HEC}/appliance", "appliance": "sensor.grid", "action": "start"})
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_the_dialog_can_take_the_hours_the_tip_names(hass, freezer) -> None:
    from custom_components.home_energy_center.recommend import recommendations

    _entry, coordinator = await _appliances(hass, freezer)
    # Cheap in the evening, the sun tomorrow from 11:00 to 14:00; the washer runs on the price.
    result = {"hours": [
        {"t": f"2026-06-0{1 + n // 24}T{n % 24:02d}:00:00+00:00", "day": f"2026-06-0{1 + n // 24}", "hour": n % 24,
         "kind": "now" if n == 9 else "forecast", "price": 0.05 if n == 20 else 0.3,
         "surplus": 3000.0 if n - 24 in (11, 12, 13) else 200.0, "spare": 3000.0 if n - 24 in (11, 12, 13) else 200.0}
        for n in range(9, 48)]}

    async def history(*_a, **_k):
        return result

    coordinator.async_history, coordinator._history = history, (None, None, result)
    coordinator.conf["appliance_setup"]["sensor.washer"]["prefer"] = "cheap"
    tip = next(x for x in recommendations({}, result, None) if x["id"] == "window")["p"]
    assert (tip["day"], tip["start"], tip["end"]) == ("tomorrow", 11, 14)
    v = await coordinator.async_appliance_preview("sensor.washer", sun=True)
    assert v["start"].startswith("2026-06-02T11:00") and v["finish"].startswith("2026-06-02T14:00")
    assert v["sun"] == 1.0 and v["prefer"] == "sun"
    # Planned so, it stays in these hours when it is planned again, and over a restart.
    await coordinator.async_appliance_ready("sensor.washer", sun=True)
    await coordinator.async_appliance_tick()
    job = coordinator.appliance_job("sensor.washer")
    assert job.state == "planned" and job.start_at.isoformat().startswith("2026-06-02T11:00") and job.after is not None
    # A programme longer than the window begins with it.
    coordinator.sched["appliance_programs"] = {"sensor.dryer": {"profile": [200.0] * 16, "seconds": 14400, "runs": 3}}
    v = await coordinator.async_appliance_preview("sensor.dryer", sun=True)
    assert v["start"].startswith("2026-06-02T11:00") and v["finish"].startswith("2026-06-02T15:00") and not v["late"]
    # Without such hours it is the usual deadline.
    result["hours"] = [{**h, "surplus": 0.0, "spare": 0.0} for h in result["hours"]]
    assert (await coordinator.async_appliance_preview("sensor.washer", sun=True))["prefer"] == "cheap"


async def test_green_needs_a_co2_value_for_every_hour(hass, freezer) -> None:
    """An hour without one must not pass for clean: then the price decides, for all hours."""
    _entry, coordinator = await _appliances(hass, freezer)
    hours = [{"t": f"2026-06-01T{n:02d}:00:00+00:00", "day": "2026-06-01", "hour": n, "kind": "now" if n == 9 else "forecast",
              "price": 0.1 if n in (9, 10) else 0.3, "surplus": 0.0, "spare": 0.0} for n in range(9, 24)]
    result = {"hours": hours}

    async def history(*_a, **_k):
        return result

    coordinator.async_history, coordinator._history = history, (None, None, result)
    coordinator.conf["appliance_setup"]["sensor.washer"]["prefer"] = "green"
    coordinator.conf["ev_co2"] = "sensor.co2"

    async def planned(state, unit, **attrs):
        hass.states.async_set("sensor.co2", state, {"unit_of_measurement": unit, **attrs})
        return await coordinator.async_appliance_preview("sensor.washer", within=600)

    # Only the value of now: no reason to put it off. In money, and it says why.
    v = await planned("300", "gCO2eq/kWh")
    assert v["start"].startswith("2026-06-01T09") and v["prefer"] == "cheap" and v["no_co2"] and v["cost"] < 1
    # A forecast up to the deadline: the cleanest hours, in grams.
    listed = [{"datetime": h["t"], "carbon_intensity": 100 if h["hour"] in (14, 15) else 400} for h in hours]
    v = await planned("400", "gCO2eq/kWh", forecast=listed)
    assert v["start"].startswith("2026-06-01T14:00") and (v["prefer"], v["grams"], v["no_co2"]) == ("green", True, False)
    # One that ends before the deadline does not do.
    v = await planned("400", "gCO2eq/kWh", forecast=listed[:5])
    assert v["start"].startswith("2026-06-01T09") and v["prefer"] == "cheap" and v["no_co2"]
    # An index in percent plans just the same, but is no amount of grams.
    v = await planned("20", "%", forecast=[{"datetime": h["t"], "value": 90 if h["hour"] in (14, 15) else 20} for h in hours])
    assert v["start"].startswith("2026-06-01T14:00") and (v["prefer"], v["grams"]) == ("green", False)


def test_the_tip_for_big_appliances_is_left_out_while_all_are_planned() -> None:
    from custom_components.home_energy_center.recommend import recommendations

    hours = [{"kind": "now" if h == 9 else "forecast", "day": "2026-06-01", "hour": h, "surplus": 3000.0 if 11 <= h < 16 else 0.0,
              "spare": 3000.0 if 11 <= h < 16 else 0.0, "t": f"2026-06-01T{h:02d}:00:00+00:00"} for h in range(9, 22)]
    ids = lambda apps: [x["id"] for x in recommendations({"appliances": apps}, {"hours": hours}, None)]  # noqa: E731
    assert "window" in ids(None)
    assert "window" in ids([{"state": "planned"}, {"state": "off"}])
    assert "window" not in ids([{"state": "planned"}, {"state": "running"}])


async def test_messages_go_to_the_phone_app_and_to_a_notify_entity(hass, freezer) -> None:
    _entry, coordinator = await _appliances(hass, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    entity = async_mock_service(hass, "notify", "send_message")
    hass.states.async_set("notify.display", "unknown")
    coordinator.config_entry.options["appliance_setup"]["sensor.washer"]["notify"] = "notify.mobile_app_pixel"
    coordinator.config_entry.options["appliance_setup"]["sensor.dryer"]["notify"] = "notify.display"
    coordinator.conf["appliance_setup"]["sensor.washer"]["notify"] = "notify.mobile_app_pixel"
    coordinator.conf["appliance_setup"]["sensor.dryer"]["notify"] = "notify.display"
    # The washer cannot be started from here: at its time it says so.
    coordinator.conf["appliance_setup"]["sensor.washer"].pop("start")
    await coordinator.async_appliance_ready("sensor.washer", finish=None)
    freezer.move_to("2026-06-01 11:00:10+00:00")
    await coordinator.async_appliance_tick()
    await hass.async_block_till_done()
    assert coordinator.appliance_job("sensor.washer").state == "due"
    assert len(phone) == 1
    msg = phone[0].data
    assert msg["message"].startswith("Washer: start it now") and "100 % sun" in msg["message"]
    assert re.search(r"done at about \d{1,2}:\d\d [AP]M with", msg["message"])  # English without a profile: 12 hours
    assert msg["data"]["url"] == "/home-energy-center/geraete" and msg["data"]["tag"].endswith("sensor.washer")
    # Done: the same tag replaces the message on the phone.
    hass.states.async_set("sensor.washer", "1000", {**WATT, "friendly_name": "Washer"})
    await coordinator.async_appliance_tick()
    freezer.move_to("2026-06-01 12:00:10+00:00")
    hass.states.async_set("sensor.washer", "0", {**WATT, "friendly_name": "Washer"})
    await coordinator.async_appliance_tick()
    freezer.move_to("2026-06-01 12:11:00+00:00")
    await coordinator.async_appliance_tick()
    await hass.async_block_till_done()
    assert phone[-1].data["message"] == "Washer is done (1.0 kWh)."
    # A notify entity gets it through notify.send_message; a planned start or a run beginning sends nothing.
    assert not entity
    job = coordinator.appliance_job("sensor.dryer")
    await coordinator._async_tell("sensor.dryer", "failed", job)
    assert entity[0].data["entity_id"] == "notify.display" and "draws no power" in entity[0].data["message"]
    assert len(phone) == 2


async def test_a_notify_action_is_a_valid_target(hass, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", WATT)
    hass.states.async_set("sensor.washer", "0", WATT)
    async_mock_service(hass, "notify", "mobile_app_pixel")
    from custom_components.home_energy_center.config_flow import validate

    base = {"grid_power": "sensor.grid", "appliances": ["sensor.washer"]}
    ok = validate(hass, {**base, "appliance_setup": {"sensor.washer": {"notify": "notify.mobile_app_pixel"}}})
    assert "ap~notify~sensor.washer" not in ok
    bad = validate(hass, {**base, "appliance_setup": {"sensor.washer": {"notify": "notify.nobody"}}})
    assert bad["ap~notify~sensor.washer"] == "entity_not_found"
    assert validate(hass, {**base, "appliance_setup": {"sensor.washer": {"notify": "switch.x"}}})["ap~notify~sensor.washer"] == "invalid"


def test_a_run_is_spread_over_the_hours_it_overlaps():
    from custom_components.home_energy_center.appliance import hourly_wh

    start = datetime(2026, 12, 9, 11, 30, tzinfo=UTC)
    assert hourly_wh(start, Program(profile=[200.0] * 4, seconds=3600)) == {
        datetime(2026, 12, 9, 11, tzinfo=UTC): 400.0, datetime(2026, 12, 9, 12, tzinfo=UTC): 400.0}
    # A quarter that starts off the quarter hour is split between two hours.
    split = hourly_wh(datetime(2026, 12, 9, 11, 50, tzinfo=UTC), Program(profile=[300.0], seconds=900))
    assert split == {datetime(2026, 12, 9, 11, tzinfo=UTC): 200.0, datetime(2026, 12, 9, 12, tzinfo=UTC): 100.0}


def test_a_planned_run_takes_the_place_of_the_usual_load_on_its_day():
    from zoneinfo import ZoneInfo

    from custom_components.home_energy_center.history import build_timeline

    tz = ZoneInfo("Europe/Berlin")
    conf = {"grid_power": "g", "consumers": ["w"]}
    now = datetime(2026, 12, 8, 9, 30, tzinfo=tz)
    start = datetime(2026, 12, 1, tzinfo=tz).astimezone(UTC)
    hours = [start + timedelta(hours=i) for i in range(7 * 24 + 9)]
    # The house takes 500 W, of it the washer 100 W at two o'clock every afternoon.
    means = {"g": {t: 500.0 for t in hours}, "w": {t: 100.0 if t.astimezone(tz).hour == 14 else 0.0 for t in hours}}
    noon = datetime(2026, 12, 9, 12, tzinfo=tz).astimezone(UTC)
    runs = {"w": {noon: 1000.0}}

    def at(out, day, hour):
        return next(x for x in out["hours"] if x["day"] == day and x["hour"] == hour)

    out = build_timeline(conf, means, {}, now, tz, lambda t: 0.3, lambda t: 0.08, appliances=runs)
    assert at(out, "2026-12-09", 12)["snapshot"]["house"] == 1500.0  # the run
    assert at(out, "2026-12-09", 12)["appliances_w"] == 1000.0
    assert at(out, "2026-12-09", 12)["snapshot"]["consumers_measured"] == 1000.0
    assert at(out, "2026-12-09", 14)["snapshot"]["house"] == 400.0  # not at its usual hour
    assert at(out, "2026-12-08", 14)["snapshot"]["house"] == 500.0  # today without a run: as usual
    plain = build_timeline(conf, means, {}, now, tz, lambda t: 0.3, lambda t: 0.08, appliances=runs, add_runs=False)
    assert at(plain, "2026-12-09", 12)["snapshot"]["house"] == 500.0
    assert at(plain, "2026-12-09", 14)["snapshot"]["house"] == 400.0
    assert "appliances_w" not in at(plain, "2026-12-09", 12)


async def test_the_dialog_gets_the_price_of_each_quarter(hass, freezer) -> None:
    _entry, coordinator = await _appliances(hass, freezer)
    hours = [
        {"t": "2026-06-01T08:00:00+00:00", "kind": "past", "price": 0.9},
        {"t": "2026-06-01T09:00:00+00:00", "kind": "now", "price": 0.3, "quarters": [0.3, 0.2, None, 0.4]},
        {"t": "2026-06-01T10:00:00+00:00", "kind": "forecast", "price": 0.25},
        {"t": "2026-06-01T11:00:00+00:00", "kind": "forecast", "price": None},
    ]
    coordinator._history = (0, None, {"hours": hours})
    prices = {k.strftime("%H:%M"): v for k, v in coordinator._quarter_prices().items()}
    assert prices == {"09:00": 0.3, "09:15": 0.2, "09:45": 0.4, "10:00": 0.25, "10:15": 0.25, "10:30": 0.25, "10:45": 0.25}


async def test_the_dialog_names_a_better_start_past_the_deadline(hass, freezer, hass_ws_client) -> None:
    client = await _dialog_client(hass, hass_ws_client)
    _entry, coordinator = await _appliances(hass, freezer)
    coordinator.conf["appliance_setup"]["sensor.washer"]["prefer"] = "cheap"
    cheap = 0.1
    result: dict = {}

    async def history(*_a, **_k):
        result["hours"] = [{"t": f"2026-06-0{1 + n // 24}T{n % 24:02d}:00:00+00:00", "kind": "now" if n == 9 else "forecast",
                            "price": cheap if n in (26, 27) else 0.3, "surplus": 0.0, "spare": 0.0} for n in range(9, 48)]
        coordinator._history = (None, None, result)
        return result

    coordinator.async_history = history

    async def dialog(**by):
        await client.send_json_auto_id({"type": f"{HEC}/appliance", "appliance": "sensor.washer", "action": "preview", **by})
        return (await client.receive_json())["result"]

    v = await dialog(within=240)
    assert v["longer"]["start"].startswith("2026-06-02T02:00") and v["longer"]["cost"] < v["cost"] / 2
    # Taking it: the longer deadline plans just that start, and there is nothing more to name.
    w = await dialog(within=v["longer"]["within"])
    assert (w["start"], w["cost"]) == (v["longer"]["start"], v["longer"]["cost"]) and "longer" not in w
    # Hardly cheaper is not worth a sentence.
    cheap = 0.28
    assert "longer" not in await dialog(within=240)
