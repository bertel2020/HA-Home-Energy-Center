"""Diagnostics: there when the setup fails, and without when and how far someone drives."""

from typing import Any

from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN

DATA = {"grid_power": "sensor.grid", "ev_calendar": "calendar.jane_doe"}


async def _entry(hass: HomeAssistant) -> MockConfigEntry:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data=dict(DATA))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert await async_setup_component(hass, "diagnostics", {})
    await hass.async_block_till_done()
    return entry


async def _download(hass_client, entry: MockConfigEntry) -> dict[str, Any]:
    client = await hass_client()
    response = await client.get(f"/api/diagnostics/config_entry/{entry.entry_id}")
    assert response.status == 200
    return (await response.json())["data"]


async def test_departures_and_drives_stay_out(hass: HomeAssistant, hass_client) -> None:
    entry = await _entry(hass)
    sched = entry.runtime_data.sched
    sched["week"] = [{"t": "07:31", "goal": 81, "unit": "%"}, *[None] * 6]
    sched["days"] = {"2026-12-24": {"t": "07:31", "goal": 81, "unit": "%"}}
    sched["left"] = {"soc": 80.0, "km": 45678.9, "at": "2026-12-14T06:31:00+00:00", "temp": 3.0}
    sched["paused_until"] = "2026-12-24T07:31:00+01:00"
    sched["cons"] = [{"at": "2026-12-14T06:31:00+00:00", "base": 18.5, "km": 123.4, "drop": 25.0, "per100": 20.1}]
    sched["log"] = [
        {"at": "2026-12-13T10:00:00+00:00", "k": "mode", "to": "pv"},
        {"at": "2026-12-13T11:00:00+00:00", "k": "pause", "until": "2026-12-24T07:31:00+01:00"},
        {"at": "2026-12-24T07:31", "k": "expired"}]
    before = {**sched}

    got = await _download(hass_client, entry)
    text = str(got)
    for private in ("07:31", "06:31", "2026-12-24", "45678", "123.4", "jane_doe"):
        assert private not in text
    assert got["state"] == "loaded" and got["mapping"]["grid_power"] == "sensor.grid"
    assert got["inputs"]["grid"] == 100
    assert got["longterm"]["archive"]["state"] == "none" and got["longterm"]["archive"]["months"]["count"] == 0
    plan = got["schedule"]
    assert plan["week"] == ["**REDACTED**", *[None] * 6] and len(plan["days"]) == 1
    assert plan["cons"] == [{"base": 18.5, "per100": 20.1}]
    assert plan["log"][0] == {"at": "2026-12-13T10:00:00+00:00", "k": "mode", "to": "pv"}
    assert sched == before and entry.runtime_data.conf["ev_calendar"] == "calendar.jane_doe"  # only the copy


async def test_an_entry_that_does_not_run_still_tells_its_mapping(hass: HomeAssistant, hass_client) -> None:
    entry = await _entry(hass)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    got = await _download(hass_client, entry)
    assert got == {"state": "not_loaded", "mapping": {"grid_power": "sensor.grid", "ev_calendar": "**REDACTED**"}}


async def test_the_tariff_section_names_source_and_coverage(hass: HomeAssistant, hass_client) -> None:
    entry = await _entry(hass)
    entry.runtime_data._tariff = (None, {"state": "result", "source": "online", "hours": 8700, "total_hours": 8760, "secret": "x"})
    got = await _download(hass_client, entry)
    assert got["tariff"]["last"] == {"state": "result", "source": "online", "hours": 8700, "total_hours": 8760}
    assert got["tariff"]["online_prices"]["hours_kept"] == 0


async def test_the_panel_gets_the_same_file(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _entry(hass)
    hass.config_entries.async_update_entry(entry, options={
        **DATA, "ev_notify": "notify.jane_phone", "report_notify": "notify.jane_phone", "ev_weather": "weather.smallville",
        "appliances": ["sensor.washer"], "appliance_setup": {"sensor.washer": {"notify": "notify.jane_phone"}}})
    await hass.async_block_till_done()
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "home_energy_center/diagnostics"})
    got = await ws.receive_json()
    assert got["success"], got
    got = got["result"]
    assert got["version"] and got["home_assistant"] and got["created"]
    assert got["data"]["state"] == "loaded" and got["data"]["mapping"]["grid_power"] == "sensor.grid"
    assert got["data"]["mapping"]["appliance_setup"] == {"sensor.washer": {"notify": "**REDACTED**"}}
    assert "schedule" in got["data"] and "jane" not in str(got) and "smallville" not in str(got)


async def test_the_file_is_for_admins_only(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    await _entry(hass)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "home_energy_center/diagnostics"})
    got = await ws.receive_json()
    assert not got["success"] and got["error"]["code"] == "unauthorized"
