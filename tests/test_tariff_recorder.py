"""The tariff comparison against a real recorder with imported hourly statistics."""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.tariff_data import async_get_tariff

from .recorder import import_statistics


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def test_the_past_year_from_the_statistics(hass: HomeAssistant, hass_ws_client) -> None:
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=40)

    def series(statistic_id: str, unit: str, value: float) -> None:
        meta = {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                "statistic_id": statistic_id, "unit_of_measurement": unit}
        rows = [{"start": start + timedelta(hours=i), "mean": value, "min": value, "max": value} for i in range(40 * 24)]
        import_statistics(hass, meta, rows)

    series("sensor.grid", "W", 1000.0)
    series("sensor.spot", "EUR/kWh", 0.10)
    await async_wait_recording_done(hass)
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.spot", "0.10", {"unit_of_measurement": "EUR/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "price": 30.0, "dynamic_price_entity": "sensor.spot", "dynamic_surcharge": 20.0,
        "base_fee": 10.0, "dynamic_base_fee": 15.0,
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/tariff"})
    r = (await client.receive_json())["result"]
    assert r["state"] == "result" and r["mode"] == "fixed" and r["source"] == "sensor"
    assert r["hours"] == 960 and abs(r["import_kwh"] - 960) < 1e-6
    assert abs(r["dynamic_ct"] - 31.9) < 1e-6  # 10 ct plus 19 % VAT plus 20 ct
    assert abs(r["difference_eur"] - (960 * 0.019 + 960 / 730 * 5)) < 1e-6
    assert r["preliminary"] is True

    # The price was another one until ten days ago: those days count with it, and so does their base fee.
    start_day = dt_util.start_of_local_day(dt_util.now() - timedelta(days=10))
    hass.config_entries.async_update_entry(entry, options={
        **entry.data, "tariff_from": start_day.date().isoformat(), "tariffs": [{"price": 40.0, "base_fee": 20.0}]})
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "home_energy_center/tariff"})
    r = (await client.receive_json())["result"]
    late = int((end - dt_util.as_utc(start_day)).total_seconds() // 3600)
    early = 960 - late
    assert r["hours"] == 960 and r["price_flat"] is False
    assert abs(r["fixed_eur"] - (early * 0.4 + late * 0.3 + (early * 20 + late * 10) / 730)) < 1e-6


async def test_the_comparison_counts_what_the_meter_counted(hass: HomeAssistant) -> None:
    """Import and export in the same hour: their mean is 0 W, the meter still counted 1 kWh of each."""
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start, n = end - timedelta(days=40), 40 * 24

    def means(statistic_id: str, unit: str, value: float) -> None:
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                                 "statistic_id": statistic_id, "unit_of_measurement": unit},
                          [{"start": start + timedelta(hours=i), "mean": value, "min": value, "max": value} for i in range(n)])

    means("sensor.grid", "W", 0.0)
    means("sensor.spot", "EUR/kWh", 0.10)
    for eid in ("sensor.bought", "sensor.sold"):
        import_statistics(hass, {"has_mean": False, "has_sum": True, "name": None, "source": "recorder",
                                 "statistic_id": eid, "unit_of_measurement": "kWh"},
                          [{"start": start + timedelta(hours=i), "state": float(i), "sum": float(i)} for i in range(n)])
    await async_wait_recording_done(hass)
    hass.states.async_set("sensor.grid", "0", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.spot", "0.10", {"unit_of_measurement": "EUR/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "price": 30.0, "dynamic_price_entity": "sensor.spot",
        "grid_import_energy": "sensor.bought", "grid_export_energy": "sensor.sold"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    r = await async_get_tariff(hass, entry.runtime_data)
    assert r["state"] == "result" and r["import_kwh"] > 950


async def test_a_full_year_is_not_preliminary_and_a_missing_base_fee_is_named(hass: HomeAssistant) -> None:
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start, n = end - timedelta(days=370), 370 * 24
    for eid, unit, value in (("sensor.grid", "W", 500.0), ("sensor.spot", "EUR/kWh", 0.10)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                                 "statistic_id": eid, "unit_of_measurement": unit},
                          [{"start": start + timedelta(hours=i), "mean": value, "min": value, "max": value} for i in range(n)])
    await async_wait_recording_done(hass)
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.spot", "0.10", {"unit_of_measurement": "EUR/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "price": 30.0, "dynamic_price_entity": "sensor.spot", "dynamic_base_fee": 15.0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    r = await async_get_tariff(hass, entry.runtime_data)
    assert r["state"] == "result" and r["days"] >= 364
    assert r["preliminary"] is False
    assert r["base_missing"] == "own"  # only the dynamic base fee is entered
