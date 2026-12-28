"""Why yesterday cost more, against a real recorder."""

from datetime import timedelta

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN

from .recorder import import_statistics
from .test_init import _states

CONF = {"grid_power": "sensor.grid", "consumers": ["sensor.heat"], "price": 30.0, "feed_in": 8.0}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def test_yesterday_against_the_usual_days(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=CONF)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    today = dt_util.start_of_local_day(c._device_day())
    yesterday = today.date() - timedelta(days=1)
    grid, heat, t = [], [], dt_util.as_utc(today - timedelta(days=20))
    while t < dt_util.as_utc(today):
        local = dt_util.as_local(t)
        h = 2000.0 if local.date() == yesterday and 6 <= local.hour < 12 else 100.0
        for rows, w in ((grid, 300.0 + h), (heat, h)):
            rows.append({"start": t, "mean": w, "min": w, "max": w})
        t += timedelta(hours=1)
    for eid, rows in (("sensor.grid", grid), ("sensor.heat", heat)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid, "unit_of_measurement": "W"}, rows)
    await async_wait_recording_done(hass)
    client = await hass_ws_client(hass)

    async def ask(day):
        await client.send_json_auto_id({"type": "home_energy_center/day_why", "day": day})
        return await client.receive_json()

    got = (await ask(yesterday.isoformat()))["result"]
    assert got["available"] and got["kind"] == "more" and got["diff"] == pytest.approx(6 * 1.9 * 0.3, abs=0.02)
    assert got["items"][0]["id"] == "sensor.heat" and got["why"] == [0] and len(got["hours"]) == 24
    assert got["n"] >= 3 and await c.async_day_why(yesterday) is c._why[1][yesterday]
    # Not over yet, too long ago, no day at all.
    assert (await ask(today.date().isoformat()))["result"] == {"available": False, "reason": "running"}
    assert (await ask((yesterday - timedelta(days=18)).isoformat()))["result"]["reason"] == "few"
    assert (await ask((yesterday - timedelta(days=200)).isoformat()))["result"]["reason"] == "data"
    assert (await ask("2026-02-31"))["error"]["code"] == "invalid_format"


async def test_without_a_recorder_there_is_no_answer(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={"pv_power": ["sensor.roof"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert (await c.async_day_why(c._device_day() - timedelta(days=1)))["reason"] == "setup"
