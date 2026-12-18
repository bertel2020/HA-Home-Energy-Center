"""Counters recorded by Zeitarchiv: what its filter takes in, and setting its label."""

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, label_registry as lr
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.archive import archive_state, set_recorded
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.counters import EUR, KWH

KEYS = KWH + EUR
CAR = "sensor.home_energy_center_car_energy_from_solar"


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    w = {"unit_of_measurement": "W", "device_class": "power"}
    for eid in ("grid", "roof", "wallbox"):
        hass.states.async_set(f"sensor.{eid}", "100", w)
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "ev_power": "sensor.wallbox"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def zeitarchiv(hass: HomeAssistant, state=ConfigEntryState.LOADED, disabled_by=None, title="Zeitarchiv", **options) -> MockConfigEntry:
    other = MockConfigEntry(domain="zeitarchiv", title=title, options=options, state=state, disabled_by=disabled_by)
    other.add_to_hass(hass)
    return other


async def test_without_zeitarchiv_there_is_nothing(hass: HomeAssistant, entry) -> None:
    assert archive_state(hass, entry, KEYS) == {"state": "none"}
    gone = zeitarchiv(hass, ConfigEntryState.NOT_LOADED, ConfigEntryDisabler.USER)
    assert archive_state(hass, entry, KEYS) == {"state": "none"}
    off = zeitarchiv(hass, ConfigEntryState.SETUP_RETRY, title="Ferienwohnung")
    assert archive_state(hass, entry, KEYS) == {"state": "offline", "entries": [
        {"id": gone.entry_id, "title": "Zeitarchiv", "loaded": False}, {"id": off.entry_id, "title": "Ferienwohnung", "loaded": False}]}


async def test_its_label_goes_on_and_off(hass: HomeAssistant, entry) -> None:
    labels, registry = lr.async_get(hass), er.async_get(hass)
    power, archive = labels.async_create("Strom"), labels.async_create("Zeitarchiv")
    zeitarchiv(hass, labels=["gone", power.label_id, archive.label_id])
    registry.async_update_entity(CAR, labels={"mine"})

    state = archive_state(hass, entry, KEYS)
    assert (state["state"], state["label"]) == ("ok", "Zeitarchiv")
    # No battery here, so no counters for it.
    assert set(state["counters"]) == {
        "pv", "grid_import", "grid_export", "house", "house_solar", "house_grid", "ev", "ev_solar", "ev_grid", "grid_cost", "feed_in_revenue", "savings", "ev_cost"}
    assert not any(x["on"] or x["fixed"] or x["excluded"] for x in state["counters"].values())

    set_recorded(hass, entry, KEYS, {"ev_solar": True, "battery_in": True, "house": False})
    assert registry.async_get(CAR).labels == {"mine", archive.label_id}
    state = archive_state(hass, entry, KEYS)["counters"]
    assert [k for k, x in state.items() if x["on"]] == ["ev_solar"] and not state["ev_solar"]["fixed"]

    set_recorded(hass, entry, KEYS, {"ev_solar": False})
    assert registry.async_get(CAR).labels == {"mine"}


async def test_other_reasons_in_its_filter(hass: HomeAssistant, entry) -> None:
    registry = er.async_get(hass)
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    other = zeitarchiv(hass, labels=[archive.label_id], entities=[CAR], exclude_entity_patterns=["*_savings_*"])
    set_recorded(hass, entry, KEYS, {"savings": True})
    state = archive_state(hass, entry, KEYS)["counters"]
    assert state["ev_solar"] == {"on": True, "fixed": True, "excluded": False}
    assert state["savings"] == {"on": False, "fixed": False, "excluded": True}

    device_id = registry.async_get(CAR).device_id
    area = ar.async_get(hass).async_create("Technik")
    dr.async_get(hass).async_update_device(device_id, area_id=area.id)
    for options in ({"areas": [area.id]}, {"devices": [device_id]}, {"entity_patterns": ["sensor.home_energy_center_*"]},
                    {"entity_patterns": ["home_energy_*"]}):
        hass.config_entries.async_update_entry(other, options=options)
        state = archive_state(hass, entry, KEYS)
        assert state["state"] == "no_label" and all(x["on"] and x["fixed"] for x in state["counters"].values()), options

    # Without a label in the filter there is nothing to set.
    hass.config_entries.async_update_entry(other, options={})
    set_recorded(hass, entry, KEYS, {"ev": True})
    assert not registry.async_get("sensor.home_energy_center_car_energy").labels


async def test_the_settings_page_asks_and_sets(hass: HomeAssistant, entry, hass_ws_client, hass_read_only_access_token) -> None:
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    zeitarchiv(hass, labels=[archive.label_id])
    client = await hass_ws_client(hass)

    async def ask(**msg) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    assert (await ask(type="home_energy_center/archive"))["result"]["state"] == "ok"
    got = await ask(type="home_energy_center/archive/set", counters={"ev_solar": True})
    assert got["result"]["counters"]["ev_solar"]["on"] is True
    assert (await ask(type="home_energy_center/archive/set", counters={"sensor.grid": True}))["success"] is False

    client = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await ask(type="home_energy_center/archive"))["error"]["code"] == "unauthorized"
    assert (await ask(type="home_energy_center/archive/set", counters={"ev_solar": False}))["error"]["code"] == "unauthorized"


async def test_every_set_up_entry_is_offered_for_the_balance(hass: HomeAssistant, entry) -> None:
    home = zeitarchiv(hass, title="Haus")
    off = zeitarchiv(hass, ConfigEntryState.SETUP_RETRY, title="Ferienwohnung")
    old = zeitarchiv(hass, ConfigEntryState.LOADED, ConfigEntryDisabler.USER, title="Alt")
    # A disabled one is listed too, as not running, so a chosen one is not called "gone".
    assert archive_state(hass, entry, KEYS)["entries"] == [
        {"id": home.entry_id, "title": "Haus", "loaded": True}, {"id": off.entry_id, "title": "Ferienwohnung", "loaded": False},
        {"id": old.entry_id, "title": "Alt", "loaded": False}]
