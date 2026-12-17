"""kWh and cost counters: the arithmetic and the entities."""

from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, mock_restore_cache

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.counters import Counters
from custom_components.home_energy_center.model import Inputs, compute
from custom_components.home_energy_center.sensor import counter_keys

T0 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
W = {"unit_of_measurement": "W", "device_class": "power"}
CONF = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "battery_power": "sensor.batt",
        "ev_power": "sensor.wallbox", "price": 30, "feed_in": 10}


def _run(inputs: Inputs, minutes: int = 60, price: float = 0.3, feed_in: float = 0.1, c: Counters | None = None) -> Counters:
    c, snap = c or Counters(), compute(inputs)
    for m in range(0, minutes + 1, 5):
        c.observe(T0 + timedelta(minutes=m), snap, price, feed_in)
    return c


def test_one_hour_split_by_origin() -> None:
    # 2 kW sun, 1 kW battery and 1 kW grid into a house of 4 kW, 2 kW of it the car.
    t = _run(Inputs(grid=1000, pv={"a": 2000}, battery=1000, ev=2000)).totals
    assert t["house"] == pytest.approx(4) and t["pv"] == pytest.approx(2)
    assert t["grid_import"] == pytest.approx(1) and t["grid_export"] == 0
    assert (t["house_solar"], t["house_battery"], t["house_grid"]) == pytest.approx((2, 1, 1))
    assert (t["ev"], t["ev_solar"], t["ev_battery"], t["ev_grid"]) == pytest.approx((2, 1, 0.5, 0.5))
    assert (t["battery_in"], t["battery_out"]) == pytest.approx((0, 1))
    assert t["grid_cost"] == pytest.approx(0.3) and t["ev_cost"] == pytest.approx(0.15)
    assert t["savings"] == pytest.approx(0.9)  # 4 kWh would have been 1.20


def test_export_earns_and_grid_charging_costs_first() -> None:
    t = _run(Inputs(grid=-3000, pv={"a": 4000})).totals
    assert t["feed_in_revenue"] == pytest.approx(0.3) and t["grid_cost"] == 0
    assert t["grid_export"] == pytest.approx(3) and t["grid_import"] == 0
    assert t["savings"] == pytest.approx(0.6)  # 1 kWh not bought and 3 kWh sold
    t = _run(Inputs(grid=3000, battery=-2000)).totals
    assert t["battery_in"] == pytest.approx(2) and t["house"] == pytest.approx(1)
    assert t["savings"] == pytest.approx(-0.6)


def test_a_new_price_counts_from_then_on() -> None:
    c, snap = Counters(), compute(Inputs(grid=1000))
    c.observe(T0, snap, 0.3, 0.1)
    c.observe(T0 + timedelta(minutes=15), snap, 0.6, 0.1)
    assert c.totals["grid_cost"] == pytest.approx(0.075)
    c.observe(T0 + timedelta(minutes=30), snap, 0.6, 0.1)
    assert c.totals["grid_cost"] == pytest.approx(0.225)


def test_gaps_unknown_load_and_a_clock_set_back() -> None:
    c, snap = Counters(), compute(Inputs(grid=1000))
    c.observe(T0, snap, 0.3, 0.1)
    assert c.observe(T0 + timedelta(hours=5), None, 0.3, 0.1)
    assert c.totals["house"] == pytest.approx(0.25)  # at most a quarter of an hour
    c.observe(T0 + timedelta(hours=6), compute(Inputs(grid=None)), 0.3, 0.1)
    c.observe(T0 + timedelta(hours=6, minutes=5), snap, 0.3, 0.1)
    assert not c.observe(T0, snap, 0.3, 0.1)
    assert c.totals["house"] == pytest.approx(0.25)  # nothing of the house while its load was unknown


def test_the_solar_yield_counts_without_a_known_house_load() -> None:
    c = Counters()
    snap = compute(Inputs(grid=None, pv={"a": 2000}))
    assert snap.house is None
    c.observe(T0, snap, 0.3, 0.1)
    c.observe(T0 + timedelta(minutes=15), snap, 0.3, 0.1)
    c.observe(T0 + timedelta(minutes=30), snap, 0.3, 0.1)
    assert c.totals["pv"] == pytest.approx(1) and c.totals["house"] == 0
    snap = compute(Inputs(grid=-1000, pv={"a": 2000}))
    c.observe(T0 + timedelta(minutes=45), snap, 0.3, 0.1)
    assert snap.house == 1000  # the grid meter is back: the house load follows from it and the sun
    c.observe(T0 + timedelta(minutes=60), snap, 0.3, 0.1)
    assert c.totals["grid_export"] == pytest.approx(0.25)


def test_stored_totals_are_checked() -> None:
    c = Counters({"house": 12.5, "ev": "x", "savings": float("nan"), "other": 1})
    assert c.totals["house"] == 12.5 and c.totals["ev"] == 0 and c.totals["savings"] == 0 and "other" not in c.totals
    assert Counters([1]).totals["house"] == 0


def test_only_counters_that_fit_the_mapping() -> None:
    assert counter_keys({}) == []
    assert counter_keys({"grid_power": "sensor.grid"}) == ["grid_import", "grid_export", "house", "grid_cost"]
    assert "pv" in counter_keys(CONF) and "pv" not in counter_keys({**CONF, "pv_power": []})
    assert len(counter_keys(CONF)) == 17
    assert not any("battery" in k for k in counter_keys({**CONF, "battery_power": None}))


async def test_entities_count_and_survive_a_reload(hass: HomeAssistant, hass_storage, freezer) -> None:
    freezer.move_to(T0)
    for eid, w in (("grid", 1000), ("roof", 2000), ("batt", 1000), ("wallbox", 2000)):
        hass.states.async_set(f"sensor.{eid}", str(w), W)
    entry = MockConfigEntry(domain=DOMAIN, data=CONF)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    house, saved = "sensor.home_energy_center_house_energy", "sensor.home_energy_center_savings_from_own_power"
    st = hass.states.get(house)
    assert float(st.state) == 0
    assert (st.attributes["state_class"], st.attributes["device_class"], st.attributes["unit_of_measurement"]) == (
        "total_increasing", "energy", "kWh")
    st = hass.states.get(saved)
    assert (st.attributes["state_class"], st.attributes["device_class"], st.attributes["unit_of_measurement"]) == (
        "total", "monetary", "EUR")

    # Nothing changes for an hour: the tick alone keeps counting.
    for _ in range(60):
        freezer.tick(60)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert float(hass.states.get(house).state) == pytest.approx(4, abs=0.01)
    assert float(hass.states.get("sensor.home_energy_center_car_energy_from_grid").state) == pytest.approx(0.5, abs=0.01)
    assert float(hass.states.get(saved).state) == pytest.approx(0.9, abs=0.01)
    # Written on the way, not only at the end.
    assert hass_storage[f"{DOMAIN}.counters"]["data"]["house"] > 3.5

    old = entry.runtime_data
    total = old.counters.totals["house"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data is not old
    assert entry.runtime_data.counters.totals["house"] == pytest.approx(total)
    assert float(hass.states.get(house).state) == pytest.approx(total, abs=0.001)
    # The old coordinator is done: nothing it still hears counts or is written.
    old._count(old.data)
    freezer.tick(60)
    old._count(old.data)
    assert old.counters.totals["house"] == total and not old._counters_pending

    # The grid meter goes away: the total stays.
    hass.states.async_set("sensor.grid", "unavailable", W)
    await hass.async_block_till_done()
    assert float(hass.states.get(house).state) >= round(total, 3)


def test_a_grid_worked_out_from_the_house_meter_is_not_counted() -> None:
    c = Counters()
    snap = compute(Inputs(grid=None, house_meter=1000, pv={"a": 0}))
    assert snap.estimated
    for m in (0, 15, 30):
        c.observe(T0 + timedelta(minutes=m), snap, 0.3, 0.1)
    assert c.totals["grid_import"] == 0 and c.totals["grid_export"] == 0


def test_the_money_counters_do_not_run_ahead_of_the_estimated_grid() -> None:
    c = Counters()
    snap = compute(Inputs(grid=None, house_meter=1000, pv={"a": 0}))
    assert snap.estimated
    for m in (0, 15, 30):
        c.observe(T0 + timedelta(minutes=m), snap, 0.3, 0.1)
    assert c.totals["grid_cost"] == 0 and c.totals["feed_in_revenue"] == 0


async def test_a_total_below_the_last_shown_one_after_a_crash_is_lifted(hass: HomeAssistant, freezer) -> None:
    # The store is written with a delay: after a crash it may be behind the state the recorder has.
    freezer.move_to(T0)
    house = "sensor.home_energy_center_house_energy"
    mock_restore_cache(hass, [State(house, "12.5")])
    for eid, w in (("grid", 1000), ("roof", 2000), ("batt", 1000), ("wallbox", 2000)):
        hass.states.async_set(f"sensor.{eid}", str(w), W)
    entry = MockConfigEntry(domain=DOMAIN, data=CONF)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.counters.totals["house"] == 12.5
