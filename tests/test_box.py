"""A further wallbox: its own settings, schedule, Stores and control, the house's things shared."""

from __future__ import annotations

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN

from custom_components.home_energy_center.const import EV_KEYS
from custom_components.home_energy_center.coordinator.box import CAR_SCHED_DEFAULTS, HUB, BoxConf, Wallbox

from .test_init import MAPPING, W, _own_wallbox, _states, fixed_time  # noqa: F401

AMPS = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}
OWN = {"name": "Garage", "ev_power": "sensor.wb2", "ev_connected": "binary_sensor.wb2_plugged", "ev_capacity": 77,
       "ev_current": "number.wb2_current", "ev_enable": "switch.wb2_charge", "ev_phases": 1}


def test_a_wallbox_sees_its_own_keys_over_the_shared_ones() -> None:
    shared = {"grid_power": "sensor.grid", "ev_power": "sensor.first", "ev_soc": "sensor.first_soc", "ev_weather": "weather.home"}
    conf = BoxConf(shared, {"ev_power": "sensor.second", "name": "Garage"})
    assert conf["ev_power"] == "sensor.second" and conf["grid_power"] == "sensor.grid"
    assert conf.get("ev_soc") is None  # never the first wallbox's car
    assert conf["ev_weather"] == "weather.home"  # the weather is the house's
    assert "name" not in conf and set(conf) == {"grid_power", "ev_weather", "ev_power"} and len(conf) == 3
    assert "ev_weather" not in EV_KEYS and "ev_co2" not in EV_KEYS and "ev_current" in EV_KEYS


async def test_the_first_wallbox_is_the_coordinator_as_before(fixed_time, hass: HomeAssistant) -> None:  # noqa: F811
    entry, _calls = await _own_wallbox(hass)
    co = entry.runtime_data
    assert co.boxes == [co] and co.box_id == ""
    assert co._store.key == "home_energy_center.ev_schedule" and co._sessions_store.key == "home_energy_center.ev_sessions"
    # The car's keys and the house's, in the one schedule as always.
    assert set(CAR_SCHED_DEFAULTS) < set(co.sched) and {"bat_help", "house_bat_on", "throttle_since", "tally"} <= set(co.sched)


async def test_a_further_wallbox_keeps_its_own_state_and_shares_the_house(fixed_time, hass: HomeAssistant) -> None:  # noqa: F811
    entry, calls = await _own_wallbox(hass)
    co = entry.runtime_data
    box = Wallbox(co, "wb2", OWN)
    await box.async_load()
    assert box._store.key == "home_energy_center.ev_schedule_wb2" and box._sessions_store.key == "home_energy_center.ev_sessions_wb2"
    assert box.sched is not co.sched and box.sched["log"] is not co.sched["log"] and "house_bat_on" not in box.sched
    assert box.sessions is not co.sessions and box._charger is not co._charger and box._plug is not co._plug
    # What the house has once comes from the coordinator.
    for name in HUB:
        assert hasattr(co, name), name
    assert box.events is co.events and box.price_eur_kwh() == co.price_eur_kwh() and box.hass is hass
    assert box.ev_capacity() == 77 and co.ev_capacity() == 50

    # Its own readings: its power and car, the house's grid.
    hass.states.async_set("sensor.wb2", "3600", W)
    hass.states.async_set("binary_sensor.wb2_plugged", "on")
    hass.states.async_set("number.wb2_current", "6", AMPS)
    hass.states.async_set("switch.wb2_charge", "off")
    await hass.async_block_till_done()
    box.observe(co.data)
    assert box.inputs.ev == 3600 and co.inputs.ev == 11000 and box.inputs.grid == co.inputs.grid

    # "Now" on the second wallbox switches its own wallbox, and nothing of the first.
    async def record(call):
        calls.append((call.service, call.data.get("entity_id"), call.data.get("value")))
        if call.service == "set_value":
            hass.states.async_set(call.data["entity_id"], str(call.data["value"]), AMPS)
        else:
            hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("number", "set_value")):
        hass.services.async_register(domain, service, record)
    mode = co.sched["mode"]
    await box.async_set_own_mode("now")
    await box.async_drive_charger()
    assert box.sched["mode"] == "now" and co.sched["mode"] == mode
    assert ("set_value", "number.wb2_current", 16) in calls and ("turn_on", "switch.wb2_charge", None) in calls
    assert not [c for c in calls if len(c) == 3 and c[1] in ("number.wb_current", "switch.wb_charge")]


async def test_the_second_wallbox_gets_what_the_first_leaves(fixed_time, hass: HomeAssistant) -> None:  # noqa: F811
    entry, _calls = await _own_wallbox(hass, grid_limit=20, grid_throttle="binary_sensor.throttle")
    co = entry.runtime_data
    box = Wallbox(co, "wb2", OWN)
    await box.async_load()
    hass.states.async_set("sensor.wb2", "0", W)
    hass.states.async_set("binary_sensor.wb2_plugged", "on")
    hass.states.async_set("number.wb2_current", "6", AMPS)
    hass.states.async_set("switch.wb2_charge", "off")
    await hass.async_block_till_done()
    box.observe(co.data)
    alone = (box._tune_charger()[0], box.load_amps(3, 6), co.load_amps(3, 6))
    assert box._shared() == (0.0, 0.0, 0.0)  # not yet one of the wallboxes: as alone

    co.boxes.append(box)
    # The first one draws 11 kW and decided on 16 A on three phases (11 kW), 4 kW of it from the grid.
    co._claim = (11040.0, 4000.0)
    sun, room, grid = box._shared()
    assert sun == 11000.0 - 11040.0 and room == 40.0 and grid == 4000.0
    assert box._tune_charger()[0] == alone[0] + sun
    assert box.load_amps(3, 6) <= alone[1] and co.load_amps(3, 6) == alone[2]  # the first one as before
    # The first one's sun: the second wallbox draws nothing, so nothing to add.
    assert co._shared() == (0.0, 0.0, 0.0)

    # §14a: 4.2 kW for the house, the first one took 4 kW of it from the grid.
    hass.states.async_set("binary_sensor.throttle", "on")
    await hass.async_block_till_done()
    co._claim = (11040.0, 4000.0)  # the change drives the wallboxes anew, which writes their claims
    assert co.throttle_amps(3, 0) == 6 and box.throttle_amps(3, 0) == 0
    # A wallbox someone else drives is house load: it takes nothing of the others' share.
    co.sched["foreign"] = {"what": "current", "at": "x"}
    assert box._shared() == (0.0, 0.0, 0.0)


def _second(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.wb2", "0", W)
    hass.states.async_set("binary_sensor.wb2_plugged", "on")
    hass.states.async_set("number.wb2_current", "6", AMPS)
    hass.states.async_set("switch.wb2_charge", "off")


async def test_the_settings_check_a_further_wallbox_like_the_first(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:  # noqa: F811
    _states(hass)
    _second(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox"})
    hass.states.async_set("sensor.wallbox", "0", W)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(*boxes: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set",
                                        "config": {**MAPPING, "ev_power": "sensor.wallbox", "wallboxes": list(boxes)}})
        return (await client.receive_json())["result"]

    assert (await save({"id": "wb2", "ev_power": "sensor.nope"}))["errors"] == {"wb~wb2~ev_power": "entity_not_found"}
    assert (await save({"id": "wb2", "ev_power": "sensor.wallbox"}))["errors"] == {"wb~wb2~ev_power": "duplicate"}
    assert (await save({"id": "wb2", "ev_power": "sensor.roof"}))["errors"] == {"wb~wb2~ev_power": "duplicate"}
    assert (await save({"id": "wb2", "ev_power": "sensor.wb2", "ev_current": "number.wb2_current"}))["errors"] == {
        "wb~wb2~ev_enable": "needs_enable"}
    assert (await save({"id": "wb2", "ev_power": "sensor.wb2", "ev_target": 150}))["errors"] == {"wb~wb2~ev_target": "invalid"}
    assert (await save({"id": "wb2", "name": "Garage"}))["errors"] == {"wb~wb2~ev_power": "required"}
    assert (await save({"id": "wb2", "ev_power": "sensor.wb2"}, {"id": "wb2", "ev_power": "sensor.wb2"}))["errors"] \
        == {"wallboxes": "duplicate", "wb~wb2~ev_power": "duplicate"}
    ok = await save({"id": "wb2", "name": " Garage ", "ev_power": "sensor.wb2", "ev_connected": "binary_sensor.wb2_plugged",
                     "ev_current": "number.wb2_current", "ev_enable": "switch.wb2_charge", "ev_capacity": 77, "ev_soc": ""})
    assert ok["ok"] is True
    box = entry.options["wallboxes"][0]
    assert box["name"] == "Garage" and "ev_soc" not in box and box["ev_target"] == 80  # cleaned, defaults like the first


async def test_a_further_wallbox_from_the_settings(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:  # noqa: F811
    _states(hass)
    _second(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    own = {"id": "wb2", "name": "Garage", "ev_power": "sensor.wb2", "ev_connected": "binary_sensor.wb2_plugged",
           "ev_current": "number.wb2_current", "ev_enable": "switch.wb2_charge", "ev_capacity": 77, "ev_phases": 1}
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**MAPPING, "ev_power": "sensor.wallbox", "wallboxes": [own]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    co = entry.runtime_data
    assert [b.box_id for b in co.boxes] == ["", "wb2"]
    box = co.boxes[1]
    assert box.name == "Garage" and box.ev_capacity() == 77 and box.own_control and not co.own_control

    # Its entities on a device of its own; the first one's ids as always.
    ents = er.async_get(hass)
    eid = entry.entry_id
    assert ents.async_get_entity_id("number", DOMAIN, f"{eid}_ev_target")
    second = ents.async_get_entity_id("number", DOMAIN, f"{eid}_wb2_ev_target")
    assert second and ents.async_get_entity_id("select", DOMAIN, f"{eid}_wb2_ev_mode")
    assert ents.async_get_entity_id("switch", DOMAIN, f"{eid}_wb2_ev_automation")
    assert ents.async_get_entity_id("sensor", DOMAIN, f"{eid}_wb2_ev_plan_state")
    assert not ents.async_get_entity_id("select", DOMAIN, f"{eid}_ev_mode")  # the first one is not driven
    dev = dr.async_get(hass).async_get(ents.async_get(second).device_id)
    assert dev.name == "Home Energy Center Garage" and dev.via_device_id is not None

    # The panel: "ev" the first, "evs" both.
    await co.async_refresh()
    p = co.payload()
    assert p["ev"]["id"] == "sensor.wallbox" and [e["box"] for e in p["evs"]] == ["", "wb2"]
    assert p["evs"][1]["box_name"] == "Garage" and p["evs"][1]["capacity_kwh"] == 77 and p["evs"][1]["own_control"]
    # What the further one draws: in its own place, not in the rest; the control's snapshot keeps it there.
    hass.states.async_set("sensor.wb2", "2000", W)
    await co.async_refresh()
    co.async_update_listeners()
    snap = co.payload()["snapshot"]
    assert snap["ev_boxes"] == {"wb2": 2000.0} and co.data.rest is not None
    assert snap["rest"] == max(0.0, co.data.rest - 2000.0) and snap["house"] == co.data.house
    hass.states.async_set("sensor.wb2", "0", W)
    await co.async_refresh()

    # Commands name it; an unknown one is refused.
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "now", "box": "wb2"})
    assert (await client.receive_json())["success"]
    assert box.sched["mode"] == "now" and co.sched["mode"] != "now"
    await client.send_json_auto_id({"type": "home_energy_center/ev_schedule", "box": "wb2", "min_soc": 30, "bat_help": 60})
    assert (await client.receive_json())["success"]
    assert box.sched["min_soc"] == 30 and not co.sched.get("min_soc") and co.sched["bat_help"] == 60
    await client.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "now", "box": "wb9"})
    assert (await client.receive_json())["error"]["code"] == "unknown_box"
    await client.send_json_auto_id({"type": "home_energy_center/sessions", "box": "wb2"})
    assert (await client.receive_json())["result"] == {"sessions": []}

    # Removed from the settings: handed back first, its own store stays.
    calls = []

    async def record(call):
        calls.append((call.service, call.data.get("entity_id")))

    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("number", "set_value")):
        hass.services.async_register(domain, service, record)
    await box.async_set_own_mode("pv")  # left alone, solar charging stops
    box._charger_on = True
    hass.states.async_set("switch.wb2_charge", "on")
    await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "ev_power": "sensor.wallbox"}})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    assert ("turn_off", "switch.wb2_charge") in calls
    assert [b.box_id for b in entry.runtime_data.boxes] == [""]
    # Its device goes, and its entities with it; the first one's stay.
    assert dr.async_get(hass).async_get(dev.id) is None and not ents.async_get(second)
    assert ents.async_get_entity_id("number", DOMAIN, f"{eid}_ev_target")


def test_the_past_hours_count_every_wallbox_as_car() -> None:
    from datetime import datetime, timezone

    from custom_components.home_energy_center.history import _cars_at, _meter_roles, _power_ids, ev_boxes_at, ev_pairs, ev_socs, ev_socs_at

    conf = {"ev_power": "sensor.wallbox", "ev_energy": "sensor.wallbox_kwh",
            "wallboxes": [{"id": "wb2", "ev_power": "sensor.wb2"}, {"id": "wb3", "ev_power": "sensor.wb3", "ev_energy": "sensor.wb3_kwh"}]}
    t = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    means = {"sensor.wallbox": {t: 1000.0}, "sensor.wb2": {t: 2000.0}}
    assert ev_pairs(conf) == [("sensor.wallbox_kwh", "sensor.wallbox"), (None, "sensor.wb2"), ("sensor.wb3_kwh", "sensor.wb3")]
    assert _cars_at(conf, means, t, False) == 3000.0  # the third one has no value for the hour
    assert _cars_at(conf, {}, t, False) is None
    # Each further wallbox on its own, for the panel to show every car of a past hour; the first is the rest.
    assert ev_boxes_at(conf, means, t) == {"wb2": 2000.0}
    assert ev_boxes_at(conf, {"sensor.wb3_kwh": {t: 700.0}, "sensor.wb3": {t: 650.0}}, t) == {"wb3": 700.0}  # counter first, as in the sums
    assert ev_boxes_at(conf, {}, t) is None and ev_boxes_at({"ev_power": "sensor.wallbox"}, means, t) is None
    # And each further car's charge level.
    conf["wallboxes"][0]["ev_soc"] = "sensor.wb2_soc"
    assert ev_socs(conf) == {"sensor.wb2_soc"}
    assert ev_socs_at(conf, {"sensor.wb2_soc": {t: 61.0}}, t) == {"wb2": 61.0} and ev_socs_at(conf, means, t) is None
    assert {"sensor.wb2", "sensor.wb3"} <= set(_power_ids(conf))
    assert [(r.meter, r.power) for r in _meter_roles(conf) if r.role == "ev"] == [
        ("sensor.wallbox_kwh", "sensor.wallbox"), ("sensor.wb3_kwh", "sensor.wb3")]


async def test_the_second_wallbox_plans_with_the_sun_the_first_leaves(fixed_time, hass: HomeAssistant) -> None:  # noqa: F811
    from homeassistant.util import dt as dt_util

    entry, _calls = await _own_wallbox(hass)
    co = entry.runtime_data
    box = Wallbox(co, "wb2", OWN)
    await box.async_load()
    co.boxes.append(box)
    tz = dt_util.get_default_time_zone()
    hour = dt_util.now().replace(minute=0, second=0, microsecond=0) + dt_util.dt.timedelta(hours=2)
    hours = [{"kind": "now", "day": hour.day, "hour": hour.hour - 2, "t": (hour - dt_util.dt.timedelta(hours=2)).isoformat()},
             {"kind": "forecast", "day": hour.day, "hour": hour.hour, "t": hour.isoformat(), "surplus": 5000.0},
             {"kind": "forecast", "day": hour.day, "hour": hour.hour + 1, "t": (hour + dt_util.dt.timedelta(hours=1)).isoformat(), "surplus": 1000.0}]
    co._history = (None, None, {"hours": hours})
    # The first one's plan takes 3 kWh of sun in the first hour and 2 kWh in the second.
    co._car_plan = {"slots": [{"t": hour.isoformat(), "pv_kwh": 3.0},
                              {"t": (hour + dt_util.dt.timedelta(hours=1)).isoformat(), "pv_kwh": 2.0}]}
    assert [h.surplus_w for h in co._surplus_forecast()] == [5000.0, 1000.0]  # the first one: all of it
    assert [h.surplus_w for h in box._surplus_forecast()] == [2000.0, 0.0]  # the second: what is left
    box._car_plan = {"slots": [{"t": hour.isoformat(), "pv_kwh": 1.5, "grid_kwh": 0.5}]}
    assert co.cars_sun() == {hour.astimezone(tz): 4500.0, (hour + dt_util.dt.timedelta(hours=1)).astimezone(tz): 2000.0}
    assert co.cars_sun("grid_kwh") == {hour.astimezone(tz): 500.0}


async def test_a_further_wallbox_has_its_own_notes_and_events(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:  # noqa: F811
    from homeassistant.helpers import issue_registry as ir

    _states(hass)
    _second(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.wb2_fault", "E 4")
    own = {"id": "wb2", **OWN, "ev_fault": "sensor.wb2_fault"}
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**MAPPING, "ev_power": "sensor.wallbox", "wallboxes": [own]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    co, eid, reg = entry.runtime_data, entry.entry_id, ir.async_get(hass)
    box = co.boxes[1]

    # Its fault is its own note, saying which wallbox; the first one has none.
    co._report()
    note = reg.async_get_issue(DOMAIN, f"{eid}_wb2_wallbox_fault")
    assert note is not None and note.translation_key == "wallbox_fault_box"
    assert note.translation_placeholders["wallbox"] == "Garage" and note.translation_placeholders["state"] == "E 4"
    assert reg.async_get_issue(DOMAIN, f"{eid}_wallbox_fault") is None

    # What it reports itself carries the wallbox, apart from the first one's.
    box._set_stalled(True)
    co._set_stalled(True)
    stalled = [e["p"] for e in co.events.recent() if e["id"] == "ev_stalled"]
    assert {p.get("box") for p in stalled} == {"wb2", None} and next(p for p in stalled if p.get("box"))["wb"] == "Garage"

    # Removed from the settings: its notes go with it.
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "ev_power": "sensor.wallbox"}})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    assert reg.async_get_issue(DOMAIN, f"{eid}_wb2_wallbox_fault") is None


def test_the_balance_counts_each_car() -> None:
    from datetime import datetime, timezone

    from custom_components.home_energy_center.balance import _period

    conf = {"grid_power": "sensor.grid", "ev_power": "sensor.wallbox",
            "wallboxes": [{"id": "wb2", "ev_power": "sensor.wb2"}]}
    start = datetime(2026, 12, 9, 0, tzinfo=timezone.utc)
    t = start.replace(hour=10)
    means = {"sensor.grid": {t: 3500.0}, "sensor.wallbox": {t: 1000.0}, "sensor.wb2": {t: 2000.0}}
    out = _period(conf, means, start, start.replace(day=10), lambda _t: 0.3, lambda _t: 0.08, lambda _t: 0.0, None)
    assert out["ev_kwh"] == 3.0
    # All from the grid: each car pays its own part.
    assert out["ev_by"] == {"": {"kwh": 1.0, "sun": 0.0, "cost_eur": 0.3}, "wb2": {"kwh": 2.0, "sun": 0.0, "cost_eur": 0.6}}
    assert "ev_by" not in _period({"grid_power": "sensor.grid", "ev_power": "sensor.wallbox"}, means, start, start.replace(day=10),
                   lambda _t: 0.3, lambda _t: 0.08, lambda _t: 0.0, None)
