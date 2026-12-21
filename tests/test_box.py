"""A further wallbox: its own settings, schedule, Stores and control, the house's things shared."""

from __future__ import annotations

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant

from custom_components.home_energy_center.const import EV_KEYS
from custom_components.home_energy_center.coordinator.box import CAR_SCHED_DEFAULTS, HUB, BoxConf, Wallbox

from .test_init import W, _own_wallbox, fixed_time  # noqa: F401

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
    assert co.throttle_amps(3, 0) == 6 and box.throttle_amps(3, 0) == 0
    # A wallbox someone else drives is house load: it takes nothing of the others' share.
    co.sched["foreign"] = {"what": "current", "at": "x"}
    assert box._shared() == (0.0, 0.0, 0.0)
