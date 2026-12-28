"""The search for the base load against a real recorder: read, kept, compared and told once."""

from datetime import timedelta

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN

from .recorder import import_statistics
from .test_init import MAPPING, _states


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def test_search_and_two_weeks_later(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={k: v for k, v in MAPPING.items() if k != "consumers"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    today = dt_util.start_of_local_day(c._device_day())
    rows, t = [], dt_util.as_utc(today - timedelta(days=40))
    while t < dt_util.as_utc(today):
        w = 250.0 if t >= dt_util.as_utc(today - timedelta(days=13)) else 310.0
        rows.append({"start": t, "mean": w, "min": w, "max": w})
        t += timedelta(hours=1)
    import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                             "statistic_id": MAPPING["grid_power"], "unit_of_measurement": "W"}, rows)
    await async_wait_recording_done(hass)
    client = await hass_ws_client(hass)

    async def ask(**msg):
        await client.send_json_auto_id({"type": "home_energy_center/baseload", **msg})
        return (await client.receive_json())["result"]

    got = await ask()
    assert got["available"] and got["base_w"] == 250 and got["found"] == [] and got["pace"]["ok"] is None
    got = await ask(type="home_energy_center/baseload/set", do="add", name="  Amp   lifier ", w=38.4, off=True)
    (x,) = got["found"]
    assert (x["name"], x["w"], x["off"]) == ("Amp lifier", 38, True) and got["off_w"] == 38 and got["due"]
    assert c.sched["baseload"]["before"] == 250
    got = await ask(type="home_energy_center/baseload/set", do="edit", item=x["id"], name="Old amplifier", off=False)
    assert got["found"][0]["name"] == "Old amplifier" and got["due"] is None
    assert (await ask(type="home_energy_center/baseload/set", do="remove", item="nope"))["found"]
    assert (await ask(type="home_energy_center/baseload/set", do="remove", item=x["id"]))["found"] == []

    # As if the search had been two weeks ago: told once, and never again.
    c.sched["baseload"] = {"found": [{"id": "a", "name": "TV", "w": 60, "off": True, "at": ""}],
                           "day": (today.date() - timedelta(days=14)).isoformat(), "before": 310.0, "told": False}
    c._tell_base()
    c._tell_base()
    assert [(e["id"], e["p"]["w"]) for e in c.events.items if e["id"].startswith("base_")] == [("base_less", 60)]
    assert (await ask())["result"]["kind"] == "less"


async def test_only_admins_keep_something(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "home_energy_center/baseload/set", "do": "add", "name": "x", "w": 5, "off": True})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
    assert not entry.runtime_data.sched["baseload"].get("found")
