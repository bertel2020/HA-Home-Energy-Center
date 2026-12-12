"""History websocket against a real recorder with imported hourly statistics."""

from datetime import timedelta

import pytest

from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.energy_cockpit.const import DOMAIN

from .test_init import MAPPING, _states


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def test_history_from_statistics(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    start = dt_util.start_of_local_day() - timedelta(days=1)
    rows = [{"start": start + timedelta(hours=i), "mean": 1.5, "min": 1.5, "max": 1.5} for i in range(20)]
    async_import_statistics(hass, {
        "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
        "statistic_id": "sensor.grid", "unit_of_measurement": "kW",
    }, rows)
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "energy_cockpit/history"})
    msg = await client.receive_json()
    assert msg["success"], msg
    res = msg["result"]
    assert res["available"] is True
    first = res["hours"][0]
    assert first["kind"] == "past"
    # kW statistics arrive converted to W; the battery and PV have no statistics.
    assert first["snapshot"]["grid_import"] == 1500.0
    assert "sensor.roof" in res["missing"]
    await client.send_json_auto_id({"type": "energy_cockpit/balance"})
    msg = await client.receive_json()
    assert msg["success"], msg
    bal = msg["result"]
    assert bal["available"] is True and bal["dynamic_configured"] is False
    # The imported yesterday hours land in this month or last month, depending on the date.
    hours = sum((bal[k] or {}).get("hours", 0) for k in ("month", "last_month"))
    assert hours >= 20
    assert "tips" in entry.runtime_data.payload()


async def test_yield_comes_from_the_inverters_counter(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.total", "130", {"unit_of_measurement": "kWh", "state_class": "total_increasing"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "pv_extras": {"sensor.roof": {"energy": "sensor.total"}}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    today = dt_util.start_of_local_day()
    # One hour yesterday, one today: the counter rose by 4 and then by 3 kWh.
    rows = [{"start": today - timedelta(hours=24), "state": 110.0, "sum": 4.0},
            {"start": today, "state": 113.0, "sum": 7.0}]
    async_import_statistics(hass, {
        "has_mean": False, "has_sum": True, "name": None, "source": "recorder",
        "statistic_id": "sensor.total", "unit_of_measurement": "kWh",
    }, rows)
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "energy_cockpit/history"})
    res = (await client.receive_json())["result"]
    got = res["pv_yield"]["sensor.roof"]
    assert got["today"] == 3.0
    # On the first of a month yesterday belongs to the month before.
    assert got["month"] == (3.0 if today.day == 1 else 7.0)
