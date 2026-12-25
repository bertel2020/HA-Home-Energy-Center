"""Heat pump with SG-Ready: the hours, the state, and the two contacts against Home Assistant."""

from datetime import UTC, datetime, timedelta

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.coordinator import heatpump as hpmod
from custom_components.home_energy_center.heatpump import BLOCK, BOOST, FORCE, NORMAL, pick_hours, sg_want

W = {"unit_of_measurement": "W", "device_class": "power"}
T0 = datetime(2026, 12, 21, 0, tzinfo=UTC)


def _day(prices: list[float]) -> list[tuple[datetime, float]]:
    return [(T0 + timedelta(hours=i), p) for i, p in enumerate(prices)]


def test_the_cheapest_and_dearest_hours_of_the_day() -> None:
    day = _day([20, 10, 11, 30, 31, 32, 33, 12])
    assert pick_hours(day, 2) == {T0 + timedelta(hours=1), T0 + timedelta(hours=2)}
    # Dear ones at most two in a row: 6, 5, then 3 (4 would make three).
    assert pick_hours(day, 3, dear=True) == {T0 + timedelta(hours=h) for h in (6, 5, 3)}
    assert pick_hours(_day([25] * 8), 2) == set()  # one price all day: no hour is better
    assert pick_hours(day, 0) == set()


def test_the_state_blocking_first_no_raise_while_throttled() -> None:
    base = {"sun": True, "cheap": False, "dear": False, "throttled": False, "throttle_block": False, "overloaded": False}
    assert sg_want(**base) == (BOOST, "sun")
    assert sg_want(**{**base, "cheap": True}) == (BOOST, "cheap")
    assert sg_want(**{**base, "dear": True}) == (BLOCK, "dear")
    assert sg_want(**{**base, "throttled": True}) == (NORMAL, None)
    assert sg_want(**{**base, "throttled": True, "throttle_block": True}) == (BLOCK, "throttle")
    assert sg_want(**{**base, "overloaded": True}) == (NORMAL, None)
    assert sg_want(**{**base, "sun": False}) == (NORMAL, None)


async def _setup(hass: HomeAssistant, **extra):
    hass.states.async_set("sensor.grid", "-3000", W)
    for eid in ("switch.sg1", "switch.sg2", "binary_sensor.box"):
        hass.states.async_set(eid, "off")
    calls: list[tuple[str, str]] = []

    async def record(call):
        eid = call.data["entity_id"]
        eid = eid[0] if isinstance(eid, list) else eid
        calls.append((call.service, eid))
        hass.states.async_set(eid, "on" if call.service == "turn_on" else "off")

    hass.services.async_register("homeassistant", "turn_on", record)
    hass.services.async_register("homeassistant", "turn_off", record)
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "hp_block": "switch.sg1", "hp_boost": "switch.sg2",
                                                 "hp_power": 1500, "hp_sun": True, **extra})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    co = entry.runtime_data
    co.sched["house_hp_on"] = True
    return co, calls


async def test_the_surplus_raises_and_the_throttle_blocks_at_once(hass: HomeAssistant, monkeypatch) -> None:
    co, calls = await _setup(hass, hp_throttle=True, grid_throttle="binary_sensor.box")
    clock = [10000.0]
    monkeypatch.setattr(hpmod, "HP_WANT_S", {BOOST: 120, NORMAL: 180, BLOCK: 60})
    import custom_components.home_energy_center.coordinator.house as house
    monkeypatch.setattr(house.time, "monotonic", lambda: clock[0])
    await co.async_refresh()
    await co.async_house_tick()
    assert calls == []  # the wish has to stand first
    clock[0] += 130
    await co.async_house_tick()
    assert calls == [("turn_on", "switch.sg2")]
    assert co.payload()["house"]["heat_pump"]["state"] == BOOST and co.payload()["house"]["heat_pump"]["why"] == "sun"

    # The grid operator throttles: blocked at once, the raise goes off first.
    hass.states.async_set("binary_sensor.box", "on")
    await hass.async_block_till_done()
    clock[0] += 5
    await co.async_house_tick()
    assert calls[1:] == [("turn_off", "switch.sg2"), ("turn_on", "switch.sg1")]
    # It ends: back at once, and raised again only after the hold time.
    hass.states.async_set("binary_sensor.box", "off")
    await hass.async_block_till_done()
    clock[0] += 5
    await co.async_house_tick()
    assert calls[3:] == [("turn_off", "switch.sg1")]
    clock[0] += 300
    await co.async_house_tick()
    assert len(calls) == 4
    clock[0] += 400
    await co.async_house_tick()
    assert calls[4:] == [("turn_on", "switch.sg2")]

    # Off: both contacts handed back.
    await co.async_set_house({"heat_pump": False})
    assert calls[-1] == ("turn_off", "switch.sg2")
    assert co.payload()["house"]["heat_pump"]["on"] is False


async def test_without_surplus_it_runs_normally(hass: HomeAssistant, monkeypatch) -> None:
    co, calls = await _setup(hass)
    hass.states.async_set("sensor.grid", "500", W)
    import custom_components.home_energy_center.coordinator.house as house
    clock = [10000.0]
    monkeypatch.setattr(house.time, "monotonic", lambda: clock[0])
    await co.async_refresh()
    for _ in range(5):
        clock[0] += 200
        await co.async_house_tick()
    assert calls == [] and co.payload()["house"]["heat_pump"]["state"] == NORMAL


async def test_the_contacts_are_checked(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", W)
    hass.states.async_set("switch.sg1", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    assert (await save({"hp_block": "switch.sg1", "hp_boost": "switch.sg1"}))["errors"] == {"hp_boost": "duplicate"}
    assert (await save({"hp_boost": "switch.nope"}))["errors"] == {"hp_boost": "entity_not_found"}
    assert (await save({"hp_block": "switch.sg1", "hp_dear_h": 2, "hp_throttle": True}))["ok"] is True
    # The device that measures it: one of the listed ones.
    hass.states.async_set("sensor.hp", "900", W)
    assert (await save({"hp_boost": "switch.sg1", "hp_device": "sensor.hp"}))["errors"] == {"hp_device": "invalid"}
    assert (await save({"hp_boost": "switch.sg1", "hp_device": "sensor.hp", "consumers": ["sensor.hp"]}))["ok"] is True


async def test_the_forecast_raises_it_on_the_sun_after_the_devices(hass: HomeAssistant) -> None:
    co, _calls = await _setup(hass)
    # Raised on the sun: the forecast has it last, after the switched devices, with its power.
    assert co.plan_devices() == [{"id": "heat_pump", "name": "heat_pump", "need_w": 1500.0, "before_car": False}]
    co.sched["house_hp_on"] = False
    assert co.plan_devices() == []
    co.sched["house_hp_on"] = True
    co._house_skip["hp:boost"] = "switch.sg2"  # someone else switched the raise: theirs
    assert co.plan_devices() == []


def test_state_four_after_the_block_before_the_raise() -> None:
    base = {"sun": True, "cheap": True, "dear": False, "throttled": False, "throttle_block": False, "overloaded": False}
    assert sg_want(**base, cheapest=True) == (FORCE, "cheap")
    assert sg_want(**base, much_sun=True) == (FORCE, "sun")
    assert sg_want(**{**base, "dear": True}, cheapest=True) == (BLOCK, "dear")
    assert sg_want(**{**base, "overloaded": True}, much_sun=True) == (NORMAL, None)  # at the limit nothing more
    assert sg_want(**{**base, "throttled": True}, cheapest=True) == (NORMAL, None)


async def test_a_large_surplus_turns_it_on_raise_first(hass: HomeAssistant, monkeypatch) -> None:
    co, calls = await _setup(hass, hp_force_w=2000)
    assert co.heat_pump_force
    clock = [10000.0]
    import custom_components.home_energy_center.coordinator.house as house
    monkeypatch.setattr(house.time, "monotonic", lambda: clock[0])
    await co.async_refresh()
    await co.async_house_tick()
    clock[0] += 130
    await co.async_house_tick()
    # 3 kW left over: both contacts, the raise first so the way there never blocks it.
    assert calls == [("turn_on", "switch.sg2"), ("turn_on", "switch.sg1")]
    view = co.payload()["house"]["heat_pump"]
    assert view["state"] == FORCE and view["why"] == "sun" and view["can_force"]
    # While on it draws its part itself: 1.6 kW still going out is enough to stay.
    hass.states.async_set("sensor.grid", "-1600", W)
    await co.async_refresh()
    clock[0] += 700
    await co.async_house_tick()
    assert len(calls) == 2
    # Drawing from the grid: back to normal, both contacts off.
    hass.states.async_set("sensor.grid", "300", W)
    await co.async_refresh()
    await co.async_house_tick()
    clock[0] += 200
    await co.async_house_tick()
    assert calls[2:] == [("turn_off", "switch.sg2"), ("turn_off", "switch.sg1")] and co.payload()["house"]["heat_pump"]["state"] == NORMAL
    # Without the setting it never goes there.
    co2, _ = await _setup(hass)
    assert not co2.heat_pump_force
