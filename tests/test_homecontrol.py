"""Home battery and switched devices: the decisions, and the switching against Home Assistant."""

from datetime import timedelta
import math
import random

from homeassistant.core import HomeAssistant, ServiceCall
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.homecontrol import (
    Car, Device, HomeHour, LoadCap, _cost, allocate, load_room_w, lock_wanted, plan_charge_and_hold,
    plan_grid_charge, plan_hold,
)

from .test_init import _own_wallbox


def test_the_battery_is_locked_only_while_the_car_takes_more_than_the_sun_has() -> None:
    assert not lock_wanted(0.0, 0.0, 50.0, None)
    assert lock_wanted(11000.0, 2000.0, 50.0, None)
    assert not lock_wanted(3000.0, 2900.0, 50.0, None)
    assert not lock_wanted(11000.0, 0.0, 80.0, 60)  # the user lets it help from 60 %


def _charge(prices: list[float], load: float = 1000.0, soc: float = 10.0, **kw) -> list[float]:
    args = {"soc": soc, "capacity_kwh": 10.0, "reserve": 10.0, "efficiency": 0.9, "charge_w": 3000.0, "max_soc": 100.0, "spread": 0.05}
    return plan_grid_charge([HomeHour(0.0, load, p) for p in prices], **{**args, **kw})


def test_it_charges_in_the_cheap_hour_for_the_dear_ones_after() -> None:
    add = _charge([0.10, 0.40, 0.40])
    assert add[0] > 1500 and add[1:] == [0.0, 0.0]


def test_no_charge_when_it_does_not_pay_or_the_sun_will_do() -> None:
    assert _charge([0.30, 0.32, 0.33]) == [0.0, 0.0, 0.0]  # less than the losses and the spread
    hours = [HomeHour(0.0, 500, 0.10), HomeHour(9000.0, 500, 0.20), HomeHour(0.0, 500, 0.40)]
    add = plan_grid_charge(hours, soc=20.0, capacity_kwh=5.0, reserve=10.0, efficiency=0.9, charge_w=3000.0, max_soc=100.0, spread=0.05)
    assert add == [0.0, 0.0, 0.0]


def test_it_respects_the_charge_limit() -> None:
    add = _charge([0.05, 0.50, 0.50, 0.50, 0.50], load=3000.0, max_soc=50.0)
    assert 0 < add[0] <= (5000 - 1000) / 0.9 ** 0.5 + 1


def test_devices_get_the_surplus_in_order_and_the_car_between_them() -> None:
    before = Device("a", 1000, 0, False, True)
    after = Device("b", 1000, 0, False, False)
    car = Car(by_sun=True, w=0, wants=True, min_w=1400, max_w=11000)
    assert allocate(2500, 0, [before, after], car) == {"a": True, "b": False}  # the rest goes to the car
    assert allocate(2200, 0, [before, after], car) == {"a": True, "b": True}  # too little for the car
    assert allocate(2500, 0, [after], car) == {"b": False}
    assert allocate(2500, 0, [after], Car()) == {"b": True}
    # a running device counts its own draw back in and keeps running
    assert allocate(0, 0, [Device("b", 1000, 1000, True, False)], Car()) == {"b": True}
    assert allocate(-400, 0, [Device("b", 1000, 1000, True, False)], Car()) == {"b": False}


W = {"unit_of_measurement": "W", "device_class": "power"}


async def test_a_device_is_switched_on_by_surplus_and_handed_back(hass: HomeAssistant, freezer) -> None:
    calls: list[tuple[str, str]] = []

    async def _switch(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    hass.services.async_register("homeassistant", "turn_on", _switch)
    hass.services.async_register("homeassistant", "turn_off", _switch)
    hass.states.async_set("sensor.grid", "-2000", W)
    hass.states.async_set("switch.rod", "off")
    hass.states.async_set("switch.lock", "off")
    hass.states.async_set("sensor.batt", "500", W)
    hass.states.async_set("sensor.car", "7000", W)
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "battery_power": "sensor.batt", "battery_lock": "switch.lock", "ev_power": "sensor.car",
        "switched": ["switch.rod"], "switch_devices": {"switch.rod": {"power": 1500}},
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    await coordinator.async_set_house({"battery": True, "devices": True})
    # The car takes more than the sun: the battery is locked at once; the device waits.
    assert calls == [("turn_on", "switch.lock")]

    clock = [1000.0]
    from custom_components.home_energy_center.coordinator import house
    original = house.time.monotonic
    house.time.monotonic = lambda: clock[0]
    try:
        coordinator._house_want.clear()
        await coordinator.async_house_tick()
        clock[0] += 121
        await coordinator.async_house_tick()
        assert ("turn_on", "switch.rod") in calls
        assert coordinator.payload()["house"] is not None
        # Someone switches it off: the Energy Center lets go and does not switch it again.
        freezer.tick(timedelta(seconds=61))
        hass.states.async_set("switch.rod", "off")
        calls.clear()
        clock[0] += 600
        await coordinator.async_house_tick()
        clock[0] += 600
        await coordinator.async_house_tick()
        assert ("turn_on", "switch.rod") not in calls
    finally:
        house.time.monotonic = original

    # Off: the lock is taken back; the device stays as the other hand left it.
    await coordinator.async_set_house({"battery": False, "devices": False})
    assert hass.states.get("switch.lock").state == "off"
    assert coordinator.sched["house_set"] == {}


async def test_the_settings_of_devices_are_checked(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", W)
    hass.states.async_set("switch.rod", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    assert (await save({"switched": ["switch.none"]}))["errors"] == {"switched": "entity_not_found"}
    assert (await save({"switched": ["switch.rod"], "switch_devices": {"switch.other": {"power": 100}}}))["errors"] == {"switch_devices": "invalid"}
    assert (await save({"switched": ["switch.rod"], "switch_devices": {"switch.rod": {"power": 2000, "before_car": True}}}))["ok"] is True


def test_the_room_left_under_the_load_limit() -> None:
    assert load_room_w(5000, [], None, None) == math.inf
    assert load_room_w(5000, [], 11000, None) == 6000
    assert load_room_w(12000, [], 11000, None) == -1000
    assert load_room_w(None, [], 11000, None) is None
    # The busiest phase counts; feeding in, the currents say nothing about drawing more.
    assert load_room_w(5000, [10.0, 30.0, 5.0], None, 35, 3) == 5 * 230 * 3
    assert load_room_w(5000, [10.0, 30.0, 5.0], 6000, 35, 1) == 1000
    assert load_room_w(-4000, [30.0, 30.0, 30.0], 11000, 35) == 15000
    assert load_room_w(5000, [10.0, None, 5.0], None, 35) is None


def test_the_cap_goes_down_at_once_and_up_after_a_while() -> None:
    cap = LoadCap()
    assert cap.update(0, 16, 6) == 16
    assert cap.update(1, 9, 6) == 9
    assert cap.update(2, 14, 6) == 9 and cap.update(40, 8, 6) == 8  # not held: down again
    assert cap.update(100, 12, 6) == 8 and cap.update(161, 12, 6) == 12
    assert cap.update(200, 3, 6) == 3  # no room for the car
    assert cap.update(210, 10, 6) == 3 and cap.update(400, 10, 6) == 3
    assert cap.update(511, 10, 6) == 10  # five minutes of room before it starts again


async def test_the_load_limit_holds_the_car_back(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-12-09 18:00:00+00:00")
    # 11 kW of car in 12 kW from the grid, 1 kW allowed too little for 16 A.
    entry, calls = await _own_wallbox(hass, grid_limit_kw=10.0)
    coordinator = entry.runtime_data
    hass.states.async_set("sensor.grid", "12.0", {"unit_of_measurement": "kW", "device_class": "power"})
    await coordinator.async_set_own_mode("now")
    await coordinator.async_refresh()
    await coordinator.async_drive_charger()
    await hass.async_block_till_done()
    assert hass.states.get("number.wb_current").state == "13"  # (11000 - 2000) W on three phases
    assert coordinator.payload()["ev"]["charger"]["limit"] == {"stopped": False, "amps": 13}

    # The house alone is over the limit: the charge stops and says why.
    hass.states.async_set("sensor.grid", "22.0", {"unit_of_measurement": "kW", "device_class": "power"})
    await coordinator.async_refresh()
    await coordinator.async_drive_charger()
    await hass.async_block_till_done()
    assert hass.states.get("switch.wb_charge").state == "off"
    assert coordinator.payload()["ev"]["charger"]["limit"] == {"stopped": True}
    assert any(e["k"] == "load_stop" for e in coordinator.sched["log"])


async def test_the_settings_of_the_load_limit_are_checked(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", W)
    hass.states.async_set("sensor.l1", "5", {"unit_of_measurement": "A", "device_class": "current"})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    assert (await save({"grid_current": ["sensor.grid"], "grid_fuse_a": 35}))["errors"] == {"grid_current": "invalid_current_unit"}
    assert (await save({"grid_current": ["sensor.l1"]}))["errors"] == {"grid_fuse_a": "needs_fuse"}
    assert (await save({"grid_fuse_a": 35}))["errors"] == {"grid_current": "needs_currents"}
    assert (await save({"grid_current": ["sensor.l1"], "grid_fuse_a": 35, "grid_limit_kw": 11}))["ok"] is True


async def test_over_the_load_limit_a_device_goes_off_at_once(hass: HomeAssistant) -> None:
    async def _switch(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    hass.services.async_register("homeassistant", "turn_on", _switch)
    hass.services.async_register("homeassistant", "turn_off", _switch)
    hass.states.async_set("sensor.grid", "-2000", W)
    hass.states.async_set("switch.rod", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "grid_limit_kw": 5.0, "switched": ["switch.rod"], "switch_devices": {"switch.rod": {"power": 1500}},
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert await coordinator._async_hold("dev:switch.rod", "switch.rod")
    coordinator.sched["house_dev_on"] = True
    hass.states.async_set("sensor.grid", "6000", W)
    await coordinator.async_refresh()
    await coordinator.async_house_tick()
    assert hass.states.get("switch.rod").state == "off" and coordinator.sched["house_set"] == {}


async def test_the_grid_operator_throttles_the_car_to_its_limit_plus_the_sun(hass: HomeAssistant, freezer) -> None:
    """§14a: while the signal is on the car takes at most 4.2 kW from the grid; the own sun comes on top."""
    freezer.move_to("2026-12-09 18:00:00+00:00")
    hass.states.async_set("binary_sensor.steuerbox", "off")
    entry, _calls = await _own_wallbox(hass, grid_throttle="binary_sensor.steuerbox")
    coordinator = entry.runtime_data
    kw = {"unit_of_measurement": "kW", "device_class": "power"}
    hass.states.async_set("sensor.grid", "12.0", kw)  # 11 kW of car, all from the grid
    await coordinator.async_set_own_mode("now")

    async def drive() -> None:
        await coordinator.async_refresh()
        await coordinator.async_drive_charger()
        await hass.async_block_till_done()

    await drive()
    assert hass.states.get("number.wb_current").state == "16" and coordinator.payload()["throttle"] is None

    hass.states.async_set("binary_sensor.steuerbox", "on")
    await drive()
    assert hass.states.get("number.wb_current").state == "6"  # 4200 W on three phases
    assert coordinator.payload()["throttle"]["kw"] == 4.2
    assert coordinator.payload()["ev"]["charger"]["limit"] == {"stopped": False, "amps": 6, "by": "throttle"}
    assert [e["k"] for e in coordinator.sched["log"]].count("throttle_on") == 1

    # 5 kW go to the grid besides the car: the car may take them on top of the 4.2 kW.
    hass.states.async_set("sensor.grid", "-5.0", kw)
    await drive()
    assert hass.states.get("number.wb_current").state == "16"

    hass.states.async_set("sensor.grid", "12.0", kw)
    hass.states.async_set("binary_sensor.steuerbox", "off")
    await drive()
    assert hass.states.get("number.wb_current").state == "16"
    assert coordinator.payload()["throttle"] is None
    assert any(e["k"] == "throttle_off" for e in coordinator.sched["log"])
    assert coordinator.sessions.current.get("throttled") is True


async def test_the_throttle_signal_is_checked(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", W)
    hass.states.async_set("input_boolean.box", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    assert (await save({"grid_throttle": "binary_sensor.nope"}))["errors"] == {"grid_throttle": "entity_not_found"}
    assert (await save({"grid_throttle": "input_boolean.box", "grid_throttle_kw": 4.2}))["ok"] is True


def _hold(prices: list[float], soc: float = 40.0, load: float = 1000.0, **kw) -> list[bool]:
    hours = [HomeHour(0.0, load, p) for p in prices]
    args = {"soc": soc, "capacity_kwh": 10.0, "reserve": 10.0, "efficiency": 0.9, "max_soc": 100.0, "spread": 0.05}
    return plan_hold(hours, [0.0] * len(hours), **{**args, **kw})


def test_the_battery_keeps_its_charge_for_the_dear_hours() -> None:
    # 3 kWh to give: spent in the two cheap hours it would leave the dear ones to the grid.
    assert _hold([0.20, 0.20, 0.45, 0.45, 0.45]) == [True, True, False, False, False]


def test_no_hold_when_the_battery_lasts_or_it_does_not_pay() -> None:
    assert _hold([0.20, 0.45, 0.45], soc=90.0) == [False, False, False]  # enough for all of them
    assert _hold([0.30, 0.33, 0.33]) == [False, False, False]  # 3 ct is less than the spread
    assert _hold([0.45, 0.20, 0.20]) == [False, False, False]  # dear first: it gives what it has now
    assert _hold([0.20, 0.45], soc=10.0) == [False, False]  # nothing above the reserve


def test_a_planned_grid_charge_is_not_held_and_the_sun_needs_no_hold() -> None:
    hours = [HomeHour(0.0, 1000.0, 0.10), HomeHour(0.0, 1000.0, 0.20), HomeHour(0.0, 1000.0, 0.45)]
    held = plan_hold(hours, [2000.0, 0.0, 0.0], soc=20.0, capacity_kwh=10.0, reserve=10.0, efficiency=0.9, max_soc=100.0, spread=0.05)
    assert held[0] is False
    sunny = [HomeHour(3000.0, 1000.0, 0.20), HomeHour(0.0, 1000.0, 0.45)]
    assert plan_hold(sunny, [0.0, 0.0], soc=20.0, capacity_kwh=10.0, reserve=10.0, efficiency=0.9, max_soc=100.0, spread=0.05) == [False, False]


def _day(prices: list[float], load: float = 1500.0) -> tuple[list[HomeHour], dict]:
    return [HomeHour(0.0, load, p) for p in prices], {
        "soc": 10.0, "capacity_kwh": 10.0, "reserve": 10.0, "efficiency": 0.9, "max_soc": 100.0, "spread": 0.05}


def _total(hours: list[HomeHour], add: list[float], held: list[bool], args: dict) -> float:
    return _cost(hours, add, 1000.0, 1000.0, args["max_soc"] * 100, args["efficiency"] ** 0.5, held)[0]


def test_with_holding_it_charges_in_the_cheapest_hours_not_right_before_the_dear_ones() -> None:
    hours, args = _day([0.10, 0.10, 0.25, 0.30, 0.50, 0.50, 0.50])
    add, held = plan_charge_and_hold(hours, charge_w=3000.0, **args)
    # A little more at 25 ct is cheaper than an hour held as a whole; nothing right before the dear hours.
    assert add[0] == add[1] == 3000.0 and add[2] < 1000 and add[3:] == [0.0] * 4
    plain = plan_grid_charge(hours, charge_w=3000.0, **args)
    assert _total(hours, add, held, args) < _total(hours, plain, plan_hold(hours, plain, **args), args) - 0.1


def test_it_keeps_what_it_charged_through_the_hours_in_between() -> None:
    hours, args = _day([0.10, 0.42, 0.42, 0.50, 0.50], load=2400.0)
    assert plan_charge_and_hold(hours, charge_w=3000.0, **args) == ([3000.0, 0.0, 0.0, 0.0, 0.0], [False, True, True, False, False])


def test_with_holding_it_still_needs_the_spread_and_respects_the_limits() -> None:
    hours, args = _day([0.30, 0.32, 0.33])
    assert plan_charge_and_hold(hours, charge_w=3000.0, **args) == ([0.0] * 3, [False] * 3)
    hours, args = _day([0.05, 0.05, 0.50, 0.50, 0.50, 0.50], load=3000.0)
    args["max_soc"] = 50.0
    add, _ = plan_charge_and_hold(hours, charge_w=3000.0, **args)
    assert max(add) <= 3000.0 and 0 < sum(add) <= (5000 - 1000) / 0.9 ** 0.5 + 1
    # Above its limit already: nothing to charge now.
    assert plan_charge_and_hold(hours, charge_w=3000.0, **{**args, "soc": 60.0})[0][0] == 0.0
    assert plan_charge_and_hold([], charge_w=3000.0, **args) == ([], [])


def test_the_joint_plan_is_never_dearer_than_the_two_steps() -> None:
    rnd = random.Random(1)
    for _ in range(25):
        hours = [HomeHour(max(0.0, rnd.gauss(500, 1500)), rnd.uniform(300, 3000), rnd.uniform(0.05, 0.5)) for _ in range(24)]
        _, args = _day([])
        add, held = plan_charge_and_hold(hours, charge_w=3000.0, **args)
        plain = plan_grid_charge(hours, charge_w=3000.0, **args)
        old = _total(hours, plain, plan_hold(hours, plain, **args), args) + 0.05 * sum(plain) / 1000
        assert _total(hours, add, held, args) + 0.05 * sum(add) / 1000 <= old + 1e-9
        assert all(0.0 <= x <= 3000.001 for x in add) and not any(x > 0 and h for x, h in zip(add, held))


def test_several_cars_take_the_sun_in_their_order() -> None:
    first = Car(by_sun=True, w=0.0, wants=True, min_w=1400, max_w=4000)
    second = Car(by_sun=True, w=2000.0, wants=True, min_w=1400, max_w=11000)
    after = Device("b", 1000, 1000, False, False)
    # 2 kW out plus the second car's 2 kW: the first takes 4 kW of it, nothing is left for the device.
    assert allocate(2000, 0, [after], [first, second]) == {"b": False}
    # 6 kW out: 4 kW the first, the second takes the rest, so still nothing for the device.
    assert allocate(6000, 0, [after], [first, second]) == {"b": False}
    # Both cars full: the device gets the sun.
    done = [Car(by_sun=True, w=0.0, wants=False), Car(by_sun=True, w=0.0, wants=False)]
    assert allocate(2000, 0, [after], done) == {"b": True}
    # One list of one car is the same as the car.
    assert allocate(2500, 0, [after], [first]) == allocate(2500, 0, [after], first)
