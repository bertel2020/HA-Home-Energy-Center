"""The device check against a real recorder: read, notice, marked as fine and back."""

from datetime import timedelta

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN

from .recorder import import_statistics
from .test_init import MAPPING, _states

DEVICE = "sensor.fridge"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def _setup(hass: HomeAssistant):
    _states(hass)
    hass.states.async_set(DEVICE, "60", {"unit_of_measurement": "W", "friendly_name": "Fridge"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "consumers": [DEVICE]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_a_device_that_uses_more(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    today = dt_util.start_of_local_day(entry.runtime_data._device_day())  # still yesterday right after midnight
    first, late = today - timedelta(days=130), today - timedelta(days=30)
    rows, t = [], dt_util.as_utc(first)
    while t < dt_util.as_utc(today):
        w = 80.0 if t >= dt_util.as_utc(late) else 50.0
        rows.append({"start": t, "mean": w, "min": w, "max": w})
        t += timedelta(hours=1)
    import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                             "statistic_id": DEVICE, "unit_of_measurement": "W"}, rows)
    await async_wait_recording_done(hass)
    client = await hass_ws_client(hass)

    async def ask(**msg):
        await client.send_json_auto_id({"type": "home_energy_center/devices", **msg})
        return (await client.receive_json())["result"]

    got = await ask()
    (x,) = got["devices"]
    assert (x["id"], x["vs"], x["pct"], x["high"], x["standby_w"]) == (DEVICE, "before", 60, True, 80)
    assert x["n30"] == pytest.approx(57.6, abs=0.1)
    assert x["eur"] == pytest.approx(x["kwh"] * 0.284, abs=0.05)  # without grid statistics all of it counts as bought

    coordinator = entry.runtime_data
    tips = lambda: [i["p"] for i in coordinator.payload()["tips"] if i["id"] == "device_more"]  # noqa: E731
    assert [p["pct"] for p in tips()] == [60]

    (x,) = (await ask(type="home_energy_center/device_fine", device=DEVICE, fine=True))["devices"]
    assert x["ok"] and not x["high"] and not tips()
    # It outlives a reload.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await ask())["devices"][0]["ok"] is True
    (x,) = (await ask(type="home_energy_center/device_fine", device=DEVICE, fine=False))["devices"]
    assert x["high"]
    # An unknown device changes nothing.
    assert (await ask(type="home_energy_center/device_fine", device="sensor.nope", fine=True))["devices"][0]["high"]


async def test_the_background_check_runs_once_a_day(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    c = entry.runtime_data
    c._check_devices()
    assert c._device_days is None  # not right after the start
    c._device_next = 0.0
    c._check_devices()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c._device_days is not None and c.devices_high() == []
    c._device_next = 0.0
    c._check_devices()
    assert c._device_next == 0.0  # nothing left to do today


async def test_only_admins_mark_it(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "home_energy_center/device_fine", "device": DEVICE, "fine": True})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
