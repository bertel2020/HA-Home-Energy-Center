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


MAPPING = {
    "grid_power": "sensor.grid", "grid_import_energy": "sensor.grid_in", "grid_export_energy": "sensor.grid_out",
    "pv_power": ["sensor.roof"], "pv_extras": {"sensor.roof": {"energy": "sensor.roof_kwh"}},
    "battery_power": "sensor.bat", "battery_soc": "sensor.bat_soc", "battery_charge_energy": "sensor.bat_in", "battery_discharge_energy": "sensor.bat_out",
    # A further battery without a power sensor: the balance does not use it, so it is not offered.
    "batteries": [{"id": "bat2", "battery_soc": "sensor.old_soc", "battery_charge_energy": "sensor.old_in", "battery_discharge_energy": "sensor.old_out"}],
    "ev_power": "sensor.wallbox", "ev_energy": "sensor.wallbox_kwh", "ev_soc": "sensor.car_soc", "ev_odometer": "sensor.car_km",
    "wallboxes": [{"id": "wb2", "name": "Garage", "ev_power": "sensor.garage", "ev_energy": "sensor.garage_kwh", "ev_soc": "sensor.garage_soc"}],
    "consumers": ["sensor.washer", "sensor.server"], "consumer_meters": {"sensor.washer": "sensor.washer_kwh", "sensor.server": "sensor.server_kwh"},
    "price_entity": "input_number.price", "ev_weather": "weather.home", "outdoor_temp": "sensor.outside", "ev_co2": "sensor.co2",
    "names": {"sensor.server": "Serverschrank", "sensor.roof": "Dach"},
}
SOURCES = {
    "meters": ["sensor.grid_in", "sensor.grid_out", "sensor.bat_in", "sensor.bat_out", "sensor.roof_kwh", "sensor.wallbox_kwh", "sensor.garage_kwh"],
    "devices": ["sensor.washer_kwh", "sensor.server_kwh"],
    "price": ["input_number.price"],
    "carstate": ["sensor.car_km", "sensor.car_soc", "sensor.garage_soc"],
    "soc": ["sensor.bat_soc"],
    "outside": ["sensor.outside", "sensor.co2"],
    "powers": ["sensor.grid", "sensor.roof", "sensor.bat", "sensor.wallbox", "sensor.garage", "sensor.washer", "sensor.server"],
}


@pytest.fixture
def mapped(hass: HomeAssistant) -> MockConfigEntry:
    """A full mapping, not set up: what is offered depends on the mapping and the registries only."""
    registry = er.async_get(hass)
    for eid in (*(e for ids in SOURCES.values() for e in ids), "sensor.old_soc", "sensor.old_in", "sensor.old_out"):
        domain, name = eid.split(".")
        registry.async_get_or_create(domain, "test", name, suggested_object_id=name)
        hass.states.async_set(eid, "1", {"friendly_name": name})
    hass.states.async_set("weather.home", "sunny")
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    return entry


def grouped(state: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for x in state["sources"]:
        out.setdefault(x["group"], []).append(x["id"])
    return out


async def test_mapped_entities_are_offered_in_groups(hass: HomeAssistant, mapped) -> None:
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    zeitarchiv(hass, labels=[archive.label_id])
    state = archive_state(hass, mapped, KEYS)
    assert grouped(state) == SOURCES
    named = {x["id"]: (x["role"], x["name"]) for x in state["sources"]}
    assert named["sensor.grid_in"] == ("grid_import", None)
    assert named["sensor.roof_kwh"] == ("pv", "Dach")
    assert named["sensor.garage_kwh"] == ("ev", "Garage")
    assert named["sensor.garage_soc"] == ("ev_soc", "Garage")
    assert named["sensor.server_kwh"] == ("consumer", "Serverschrank")
    assert named["sensor.washer_kwh"] == ("consumer", "washer")

    # The panel's own forecast, once it is an entity.
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"{mapped.entry_id}_pv_forecast_today", suggested_object_id="fc_today")
    assert grouped(archive_state(hass, mapped, KEYS))["forecast"] == ["sensor.fc_today"]


async def test_mapped_entities_get_and_lose_the_label(hass: HomeAssistant, mapped) -> None:
    registry = er.async_get(hass)
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    zeitarchiv(hass, labels=[archive.label_id], entities=["sensor.grid_in"], exclude_entities=["sensor.co2"])
    registry.async_update_entity("sensor.server_kwh", labels={"mine"})

    set_recorded(hass, mapped, KEYS, {}, {"sensor.server_kwh": True, "input_number.price": True, "sensor.old_in": True})
    assert registry.async_get("sensor.server_kwh").labels == {"mine", archive.label_id}
    assert registry.async_get("input_number.price").labels == {archive.label_id}
    # Not part of what is offered: left alone.
    assert not registry.async_get("sensor.old_in").labels
    got = {x["id"]: x for x in archive_state(hass, mapped, KEYS)["sources"]}
    assert {i for i, x in got.items() if x["on"]} == {"sensor.grid_in", "sensor.server_kwh", "input_number.price"}
    assert got["sensor.grid_in"]["fixed"] and got["sensor.co2"]["excluded"] and not got["sensor.server_kwh"]["fixed"]

    set_recorded(hass, mapped, KEYS, {}, {"sensor.server_kwh": False})
    assert registry.async_get("sensor.server_kwh").labels == {"mine"}
    assert registry.async_get("input_number.price").labels == {archive.label_id}


async def test_entities_without_a_registry_entry(hass: HomeAssistant, mapped) -> None:
    """A YAML sensor without a unique id cannot carry a label; one that is gone or switched off is not offered."""
    registry = er.async_get(hass)
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    other = zeitarchiv(hass, labels=[archive.label_id])
    registry.async_remove("sensor.grid_in")
    registry.async_remove("sensor.grid_out")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.grid_in", "1")
    hass.states.async_remove("sensor.grid_out")
    registry.async_update_entity("sensor.washer_kwh", disabled_by=er.RegistryEntryDisabler.USER)

    set_recorded(hass, mapped, KEYS, {}, {"sensor.grid_in": True})
    got = {x["id"]: x for x in archive_state(hass, mapped, KEYS)["sources"]}
    assert not {"sensor.grid_out", "sensor.washer_kwh"} & got.keys()
    assert got["sensor.grid_in"]["no_id"] and not got["sensor.grid_in"]["on"]
    assert not got["sensor.roof_kwh"]["no_id"]
    hass.config_entries.async_update_entry(other, options={"labels": [archive.label_id], "entity_patterns": ["grid_*"]})
    got = {x["id"]: x for x in archive_state(hass, mapped, KEYS)["sources"]}
    assert got["sensor.grid_in"]["on"] and got["sensor.grid_in"]["fixed"]


async def test_the_settings_page_sets_mapped_entities(hass: HomeAssistant, entry, hass_ws_client) -> None:
    archive = lr.async_get(hass).async_create("Zeitarchiv")
    zeitarchiv(hass, labels=[archive.label_id])
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", "test", "stranger", suggested_object_id="stranger")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/archive/set", "counters": {}, "sources": {"sensor.stranger": True}})
    got = await client.receive_json()
    assert got["success"] and grouped(got["result"]) == {"powers": ["sensor.grid", "sensor.roof", "sensor.wallbox"]}
    # Only what is mapped can be labelled from here.
    assert not registry.async_get("sensor.stranger").labels
