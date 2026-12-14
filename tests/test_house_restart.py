"""Switched devices and the battery over a restart: what was taken over, and the minimum times."""

from datetime import timedelta
from typing import Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState, HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN, SCHEDULE_STORE_VERSION
from custom_components.home_energy_center.coordinator import house

W = {"unit_of_measurement": "W", "device_class": "power"}
STORE = f"{DOMAIN}.ev_schedule"
ROD = "switch.rod"


@pytest.fixture
def clock(monkeypatch):
    """Monotonic time of the house automation, set by hand."""
    now = [1000.0]

    class _Time:
        monotonic = staticmethod(lambda: now[0])

    monkeypatch.setattr(house, "time", _Time)
    return now


def _ago(seconds: float) -> str:
    return (dt_util.utcnow() - timedelta(seconds=seconds)).isoformat()


async def _start(hass: HomeAssistant, storage: dict, rod: str = "off", starting: bool = False, conf: dict | None = None, **sched: Any):
    async def _switch(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    hass.services.async_register("homeassistant", "turn_on", _switch)
    hass.services.async_register("homeassistant", "turn_off", _switch)
    hass.states.async_set("sensor.grid", "-2000", W)
    hass.states.async_set(ROD, rod)
    storage[STORE] = {"version": SCHEDULE_STORE_VERSION, "key": STORE, "data": {"house_dev_on": True, **sched}}
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "switched": [ROD],
        "switch_devices": {ROD: {"power": 1500, "min_on": 10, "min_off": 10}}, **(conf or {})})
    entry.add_to_hass(hass)
    if starting:
        hass.set_state(CoreState.not_running)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    hass.set_state(CoreState.running)
    return entry


async def _run(coordinator, clock, seconds: int) -> None:
    for _ in range(seconds // 30):
        clock[0] += 30
        await coordinator.async_house_tick()


async def test_a_takeover_survives_a_reload_and_ends_with_the_automation_set_again(hass: HomeAssistant, hass_storage, clock, freezer) -> None:
    entry = await _start(hass, hass_storage)
    await _run(entry.runtime_data, clock, 240)
    assert hass.states.get(ROD).state == "on"
    freezer.tick(timedelta(seconds=61))
    hass.states.async_set(ROD, "off")
    await entry.runtime_data.async_house_tick()
    assert hass_storage[STORE]["data"]["house_skip"] == {f"dev:{ROD}": ROD}

    assert await hass.config_entries.async_reload(entry.entry_id)
    coordinator = entry.runtime_data
    await _run(coordinator, clock, 3600)
    assert hass.states.get(ROD).state == "off"
    assert coordinator.payload()["house"]["devices"]["items"][0]["foreign"] is True

    await coordinator.async_set_house({"devices": True})
    await _run(coordinator, clock, 240)
    assert hass.states.get(ROD).state == "on"


async def test_the_minimum_off_time_goes_on_after_a_restart(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(hass, hass_storage, starting=True, house_switched={ROD: _ago(300)})
    await _run(entry.runtime_data, clock, 270)  # wanted long enough, but off for less than ten minutes
    assert hass.states.get(ROD).state == "off"
    await _run(entry.runtime_data, clock, 60)
    assert hass.states.get(ROD).state == "on"


async def test_the_minimum_run_goes_on_after_a_crash(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(hass, hass_storage, rod="on", starting=True,
                         house_set={f"dev:{ROD}": {"entity": ROD, "prior": "off", "at": _ago(300)}})
    hass.states.async_set("sensor.grid", "3000", W)
    await entry.runtime_data.async_refresh()
    await _run(entry.runtime_data, clock, 270)
    assert hass.states.get(ROD).state == "on"
    await _run(entry.runtime_data, clock, 60)
    assert hass.states.get(ROD).state == "off"


async def test_home_assistant_stopping_notes_when_the_device_went_off(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(hass, hass_storage)
    await _run(entry.runtime_data, clock, 240)
    assert hass.states.get(ROD).state == "on"
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    data = hass_storage[STORE]["data"]
    assert hass.states.get(ROD).state == "off" and data["house_set"] == {} and data["house_skip"] == {}
    assert ROD in data["house_switched"]


async def test_a_power_cut_is_not_a_takeover(hass: HomeAssistant, hass_storage, clock, freezer) -> None:
    entry = await _start(hass, hass_storage, starting=True,
                         house_set={f"dev:{ROD}": {"entity": ROD, "prior": "off", "at": _ago(3600)}})
    coordinator = entry.runtime_data
    await coordinator.async_house_tick()
    assert coordinator.sched["house_skip"] == {} and coordinator.sched["house_set"] == {}
    await _run(coordinator, clock, 570)
    assert hass.states.get(ROD).state == "off"
    await _run(coordinator, clock, 60)
    assert hass.states.get(ROD).state == "on"
    # From here on it is a person again.
    freezer.tick(timedelta(seconds=61))
    hass.states.async_set(ROD, "off")
    await coordinator.async_house_tick()
    assert f"dev:{ROD}" in coordinator.sched["house_skip"]


async def test_after_a_crash_a_device_still_on_can_be_taken_over(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(hass, hass_storage, rod="on", starting=True,
                         house_set={f"dev:{ROD}": {"entity": ROD, "prior": "off", "at": _ago(3600)}})
    await entry.runtime_data.async_house_tick()
    hass.states.async_set(ROD, "off")
    await entry.runtime_data.async_house_tick()
    assert entry.runtime_data.sched["house_skip"] == {f"dev:{ROD}": ROD}


async def test_a_takeover_is_dropped_with_its_mapping(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(
        hass, hass_storage, conf={"battery_lock": "switch.new"},
        house_skip={"lock": "switch.old", "dev:switch.gone": "switch.gone", f"dev:{ROD}": ROD},
        house_switched={"switch.gone": _ago(10)})
    assert entry.runtime_data.sched["house_skip"] == {f"dev:{ROD}": ROD}
    assert entry.runtime_data.sched["house_switched"] == {}


async def test_a_clock_that_is_behind_waits_the_minimum_at_most(hass: HomeAssistant, hass_storage, clock) -> None:
    entry = await _start(hass, hass_storage, starting=True, house_switched={ROD: _ago(-86400)})
    await _run(entry.runtime_data, clock, 570)
    assert hass.states.get(ROD).state == "off"
    await _run(entry.runtime_data, clock, 60)
    assert hass.states.get(ROD).state == "on"
