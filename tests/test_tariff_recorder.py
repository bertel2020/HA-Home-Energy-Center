"""The tariff comparison against a real recorder with imported hourly statistics."""

from datetime import timedelta

from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN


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
        async_import_statistics(hass, meta, rows)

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
