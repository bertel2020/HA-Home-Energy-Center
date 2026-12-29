"""Config flow, setup, sensors and websocket against a real (test) Home Assistant."""

import asyncio
import time
from dataclasses import replace
from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

from custom_components.home_energy_center.const import DOMAIN, PANEL_URL, SIGNAL_COUNTERS, STATIC_URL
from custom_components.home_energy_center.panel import DATA_CARD_URL


@pytest.fixture
def fixed_time(freezer):
    """A fixed clock (10:00 in the test time zone), set before any token or entry is made.

    Tests that plan "in six hours" or "ready by" would otherwise depend on the time of day.
    Request it ahead of hass_ws_client: moving the clock afterwards invalidates the access token.
    """
    freezer.move_to("2026-12-09 18:00:00+00:00")


W = {ATTR_UNIT_OF_MEASUREMENT: "W", "device_class": "power"}
KW = {ATTR_UNIT_OF_MEASUREMENT: "kW", "device_class": "power"}

MAPPING = {
    "grid_power": "sensor.grid", "grid_invert": False, "house_power": "sensor.house",
    "pv_power": ["sensor.roof", "sensor.bkw"], "battery_power": "sensor.batt", "battery_invert": True,
    "consumers": ["sensor.heat"], "price": 28.4, "feed_in": 14.54,
}
NO_BATTERY = {k: v for k, v in MAPPING.items() if not k.startswith("battery_")}


def _states(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "1.95", KW)
    hass.states.async_set("sensor.house", "2653", W)
    hass.states.async_set("sensor.roof", "714", W)
    hass.states.async_set("sensor.bkw", "69", W)
    hass.states.async_set("sensor.batt", "69", W)  # Anker style: charging positive
    hass.states.async_set("sensor.heat", "1327", W)
    hass.states.async_set("sensor.temp", "21", {ATTR_UNIT_OF_MEASUREMENT: "°C"})


async def test_config_flow_only_confirms(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {}
    await hass.async_block_till_done()
    # Not mapped yet: the panel shows the setup instead of values.
    assert result["result"].runtime_data.payload()["configured"] is False


async def test_settings_over_websocket(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/config"})
    assert (await admin.receive_json())["result"] == {"config": {}}

    # Field errors come back as a result, nothing is stored.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.temp"}})
    assert (await admin.receive_json())["result"] == {"ok": False, "errors": {"grid_power": "invalid_unit"}}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"house_power": "sensor.house"}})
    assert (await admin.receive_json())["result"]["errors"] == {"grid_power": "required"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "price": 999}})
    assert (await admin.receive_json())["result"]["errors"] == {"price": "invalid"}
    # One sensor in two roles would count twice: the later role is marked.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "consumers": ["sensor.roof"]}})
    assert (await admin.receive_json())["result"]["errors"] == {"consumers": "duplicate"}
    assert entry.options == {}

    # A fixed tariff kept in a helper is a valid price entity.
    hass.states.async_set("input_number.tariff", "0.28", {"unit_of_measurement": "EUR/kWh"})
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "price_entity": "input_number.tariff"}})
    assert (await admin.receive_json())["result"] == {"ok": True, "changed": True}
    await hass.async_block_till_done()
    assert entry.options["price_entity"] == "input_number.tariff"
    assert entry.runtime_data.price_eur_kwh() == 0.28

    # Cleared fields ("" or []) are dropped; defaults are filled in.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "consumers": [], "ev_soc": ""}})
    assert (await admin.receive_json())["result"] == {"ok": True, "changed": True}
    await hass.async_block_till_done()
    assert entry.options["grid_power"] == "sensor.grid" and "consumers" not in entry.options and "ev_soc" not in entry.options
    assert entry.options["battery_reserve"] == 10
    payload = entry.runtime_data.payload()
    assert payload["configured"] is True and payload["snapshot"]["house"] == 2664

    # Own symbols: only for listed sensors and known shapes; they reach the panel.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "icons": {"sensor.temp": "sun"}}})
    assert (await admin.receive_json())["result"]["errors"] == {"icons": "invalid"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "icons": {"sensor.roof": "<b>"}}})
    assert (await admin.receive_json())["result"]["errors"] == {"icons": "invalid"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "icons": {"sensor.bkw": "panel", "sensor.heat": "fan"}}})
    assert (await admin.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    payload = entry.runtime_data.payload()
    assert [p["sym"] for p in payload["sources"]["pv"]] == [None, "panel"] and payload["consumers"][0]["sym"] == "fan"

    # Own names: only for listed sensors, trimmed, not empty; they replace the friendly name.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "names": {"sensor.temp": "X"}}})
    assert (await admin.receive_json())["result"]["errors"] == {"names": "invalid"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "names": {"sensor.bkw": "   "}}})
    assert (await admin.receive_json())["result"]["errors"] == {"names": "invalid"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "names": {"sensor.bkw": " Balkon ", "sensor.heat": "WP", "sensor.batt": "Speicher"}}})
    assert (await admin.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    payload = entry.runtime_data.payload()
    assert payload["sources"]["pv"][1]["name"] == "Balkon" and payload["consumers"][0]["name"] == "WP"
    assert payload["sources"]["battery"]["name"] == "Speicher"
    # The wallbox may get a name too, but only while it is set.
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "names": {"sensor.wallbox": "Keba"}}})
    assert (await admin.receive_json())["result"]["errors"] == {"names": "invalid"}

    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/config"})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
    await user.send_json_auto_id({"type": "home_energy_center/config/set", "config": {}})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"


async def test_pv_extras_are_checked_saved_and_delivered(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.total", "125406", {"unit_of_measurement": "kWh", "state_class": "total_increasing"})
    hass.states.async_set("sensor.state", "Einspeisen (MPP)")
    hass.states.async_set("binary_sensor.problem", "on", {"friendly_name": "Wechselrichter Problem"})
    hass.states.async_set("sensor.string1", "262", {"unit_of_measurement": "W", "friendly_name": "String 1 Leistung"})
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)

    async def save(extras, **more):
        await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "pv_extras": extras, **more}})
        return (await admin.receive_json())["result"]

    assert (await save({"sensor.heat": {"status": "sensor.state"}}))["errors"] == {"pv_extras": "invalid"}
    assert (await save({"sensor.roof": {"energy": "sensor.string1"}}))["errors"] == {"pvx~energy~sensor.roof": "invalid_energy_unit"}
    # A number out of range names its system and field too.
    assert (await save({"sensor.roof": {"peak_kw": 5000}}))["errors"] == {"pvx~peak_kw~sensor.roof": "invalid"}
    # A string must not be a sensor that already counts in the balance.
    assert (await save({"sensor.roof": {"strings": ["sensor.bkw"]}}))["errors"] == {"pvx~strings~sensor.roof": "duplicate"}
    full = {"energy": "sensor.total", "status": "sensor.state", "fault": "binary_sensor.problem",
            "peak_kw": 7.5, "strings": ["sensor.string1"]}
    result = await save({"sensor.roof": full}, names={"sensor.string1": "Ost"})
    assert result["ok"], result
    await hass.async_block_till_done()

    payload = entry.runtime_data.payload()
    roof = next(p for p in payload["sources"]["pv"] if p["id"] == "sensor.roof")
    assert roof["status"] == "Einspeisen (MPP)" and roof["peak_kw"] == 7.5
    assert roof["fault"]["name"] == "Wechselrichter Problem"
    assert roof["strings"] == [{"id": "sensor.string1", "name": "Ost", "w": 262.0}]
    assert any(c["id"] == "pv_fault" for c in payload["checks"])


async def test_battery_fault_temperature_and_balcony_strings(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    watts = {"unit_of_measurement": "W"}
    hass.states.async_set("sensor.akku", "-300", watts)
    hass.states.async_set("sensor.module", "500", watts)
    hass.states.async_set("sensor.out", "200", watts)
    hass.states.async_set("sensor.pv1", "262", {**watts, "friendly_name": "PV1"})
    hass.states.async_set("sensor.code", "0", {"friendly_name": "Fehlercode"})
    hass.states.async_set("sensor.temp", "-3.5", {"unit_of_measurement": "°C"})
    mapping = {**MAPPING, "battery_power": "sensor.akku", "balcony_pv": "sensor.module", "balcony_power": "sensor.out"}
    entry = MockConfigEntry(domain=DOMAIN, data=mapping)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)

    async def save(**more):
        await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**mapping, **more}})
        return (await admin.receive_json())["result"]

    assert (await save(battery_temp="sensor.pv1"))["errors"] == {"battery_temp": "invalid_temperature_unit"}
    assert (await save(outdoor_temp="sensor.pv1"))["errors"] == {"outdoor_temp": "invalid_temperature_unit"}
    # The modules' sensor holds no other role, and a chosen charge level has to exist.
    for taken in ("sensor.grid", "sensor.akku", "sensor.heat"):
        assert (await save(balcony_pv=taken))["errors"] == {"balcony_pv" if taken != "sensor.heat" else "consumers": "duplicate"}
    assert (await save(battery_soc="sensor.gone", ev_soc="sensor.gone", ev_failsafe="script.gone"))["errors"] == {
        "battery_soc": "entity_not_found", "ev_soc": "entity_not_found", "ev_failsafe": "entity_not_found"}
    # The modules' own sensor is no string of itself.
    assert (await save(pv_extras={"sensor.module": {"strings": ["sensor.module"]}}))["errors"] == {
        "pvx~strings~sensor.module": "duplicate"}
    result = await save(battery_fault="sensor.code", battery_temp="sensor.temp",
                        pv_extras={"sensor.module": {"strings": ["sensor.pv1"]}})
    assert result["ok"], result
    await hass.async_block_till_done()

    payload = entry.runtime_data.payload()
    battery = payload["sources"]["battery"]
    assert battery["fault"] is None and battery["temp"] == {"value": -3.5, "unit": "°C"}
    own = next(p for p in payload["sources"]["pv"] if p.get("own"))
    assert own["strings"] == [{"id": "sensor.pv1", "name": "PV1", "w": 262.0}]
    assert not any(c["id"] == "battery_fault" for c in payload["checks"])

    hass.states.async_set("sensor.code", "17", {"friendly_name": "Fehlercode"})
    await hass.async_block_till_done()
    payload = entry.runtime_data.payload()
    assert payload["sources"]["battery"]["fault"]["state"] == "17"
    assert any(c["id"] == "battery_fault" for c in payload["checks"])


async def test_self_consumption_sensor(hass: HomeAssistant) -> None:
    """The share of the solar power used at home right now; unavailable without sun."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    quota = lambda: hass.states.get("sensor.home_energy_center_self_consumption_rate").state  # noqa: E731
    assert float(quota()) == 100

    solar = entry.runtime_data.data.pv_total
    hass.states.async_set("sensor.grid", str(-solar / 4000), KW)  # a quarter of it is fed in
    await entry.runtime_data.async_refresh()  # changes in quick succession are otherwise bundled
    await hass.async_block_till_done()
    assert float(quota()) == 75

    hass.states.async_set("sensor.grid", str(-solar / 500), KW)  # more than the sun gives: from the battery
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(quota()) == 0

    hass.states.async_set("sensor.grid", "1", KW)
    for entity in MAPPING["pv_power"]:
        hass.states.async_set(entity, "0", {"unit_of_measurement": "W", "device_class": "power"})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert quota() == "unavailable"


async def test_self_consumption_sensor_needs_solar(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_energy_center_self_consumption_rate") is None


async def test_setup_sensors_panel_and_websocket(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    house = hass.states.get("sensor.home_energy_center_house_consumption")
    assert house is not None and float(house.state) == 2664
    assert float(hass.states.get("sensor.home_energy_center_self_sufficiency").state) == 26.8
    assert PANEL_URL in hass.data["frontend_panels"]
    # The dashboard card is loaded on every dashboard, with the panel's cache-busting hash.
    card = hass.data[DATA_CARD_URL]
    assert card.startswith(f"{STATIC_URL}/home-energy-center-card.js?v=") and card in hass.data[DATA_EXTRA_MODULE_URL].urls
    # ...and is a dashboard resource too, for pages opened before the integration was set up.
    assert _card_resources(hass) == [card]

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "home_energy_center/subscribe"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert event["snapshot"]["house"] == 2664
    assert event["cost_rate"] == 1950 / 1000 * 0.284

    # A change is pushed to the panel.
    hass.states.async_set("sensor.grid", "2.5", KW)
    await hass.async_block_till_done()
    event = (await client.receive_json())["event"]
    assert event["snapshot"]["grid_import"] == 2500

    # A reload (unload + setup) keeps the panel, so an open page is not thrown out.
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL in hass.data["frontend_panels"]
    assert card in hass.data[DATA_EXTRA_MODULE_URL].urls
    assert _card_resources(hass) == [card]
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert PANEL_URL not in hass.data["frontend_panels"]
    assert card not in hass.data[DATA_EXTRA_MODULE_URL].urls
    assert _card_resources(hass) == []


def _card_resources(hass: HomeAssistant) -> list[str]:
    return [i["url"] for i in _resources(hass).async_items() if "home-energy-center-card" in i["url"]]


def _resources(hass: HomeAssistant):
    """The dashboard resources: a key in older HA, an attribute in newer."""
    data = hass.data["lovelace"]
    return data["resources"] if isinstance(data, dict) else data.resources


async def test_card_resource_follows_the_version(hass: HomeAssistant) -> None:
    """An old entry of the card is pointed at the current version, a second one goes; other resources stay."""
    _states(hass)
    assert await async_setup_component(hass, "lovelace", {})
    res = _resources(hass)
    await res.async_load()
    res.loaded = True
    old = f"{STATIC_URL}/home-energy-center-card.js"
    await res.async_create_item({"res_type": "js", "url": f"{old}?v=0ld"})
    await res.async_create_item({"res_type": "module", "url": old})
    await res.async_create_item({"res_type": "module", "url": "/local/other-card.js"})
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    items = res.async_items()
    ours = [i for i in items if "home-energy-center-card" in i["url"]]
    assert [(i["url"], i["type"]) for i in ours] == [(hass.data[DATA_CARD_URL], "module")]
    assert any(i["url"] == "/local/other-card.js" for i in items)


async def test_power_and_level_sensors_follow_the_mapping(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def value(name: str) -> str | None:
        st = hass.states.get(f"sensor.home_energy_center_{name}")
        return None if st is None else st.state

    assert float(value("solar_power")) == 783
    assert float(value("grid_import")) == 1950 and float(value("grid_export")) == 0
    # The battery sensor is inverted in the mapping: 69 W positive means discharging here.
    assert float(value("battery_charging")) + float(value("battery_discharging")) == 69
    assert value("battery_level") is None  # no level entity mapped: no sensor
    assert hass.states.get("sensor.home_energy_center_solar_energy_produced") is not None
    assert await hass.config_entries.async_remove(entry.entry_id)

    bare = MockConfigEntry(domain=DOMAIN, data=NO_BATTERY)
    bare.add_to_hass(hass)
    assert await hass.config_entries.async_setup(bare.entry_id)
    await hass.async_block_till_done()
    assert value("battery_charging") is None and value("battery_discharging") is None


async def test_battery_level_weighs_home_battery_and_balcony_storage(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.soc", "80", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("sensor.bank_w", "100", W)
    hass.states.async_set("sensor.bank_soc", "20", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("sensor.bank_pv", "50", W)
    conf = {**MAPPING, "battery_soc": "sensor.soc", "battery_capacity": 10.0,
            "balcony_power": "sensor.bank_w", "balcony_soc": "sensor.bank_soc", "balcony_pv": "sensor.bank_pv"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    level = "sensor.home_energy_center_battery_level"
    assert hass.states.get(level).state == "unavailable"  # the storage's capacity is not known

    hass.config_entries.async_update_entry(entry, options={**conf, "balcony_capacity": 2.0})
    await hass.async_block_till_done()
    assert float(hass.states.get(level).state) == pytest.approx((80 * 10 + 20 * 2) / 12, abs=0.1)


async def test_plan_sensors_follow_the_schedule(fixed_time, hass: HomeAssistant) -> None:
    entry, coordinator, _calls, ready_by = await _setup_car(hass)
    coordinator.sched["week"] = [{"t": ready_by, "goal": None, "unit": "%"}] * 7
    coordinator._payload = None
    async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
    await hass.async_block_till_done()

    def st(name: str):
        return hass.states.get(f"sensor.home_energy_center_{name}")

    assert st("car_charging_plan").state == "ok"
    assert st("car_last_action").state == "unknown"  # nothing done yet
    assert st("car_charging_plan").attributes["strategy"] in ("cheap", "sun", "now", "green")
    departure = st("car_next_departure").state
    assert dt_util.parse_datetime(departure) is not None and st("car_charging_starts").state != "unknown"
    assert dt_util.parse_datetime(st("car_charging_done").state) < dt_util.parse_datetime(departure)
    assert float(st("car_energy_still_to_charge").state) > 0 and float(st("car_planned_charging_cost").state) >= 0
    assert float(st("electricity_price").state) == pytest.approx(0.284)
    assert st("cheapest_hours_start") is None  # no price entity mapped: no curve to read

    # No departure at all: the state says so and the times are unknown, not stale.
    coordinator.sched["week"], coordinator.sched["free"] = None, True
    coordinator._payload = None
    async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
    await hass.async_block_till_done()
    assert st("car_charging_plan").state == "none" and st("car_next_departure").state == "unknown"


async def test_cheapest_hours_come_from_the_price_curve(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.tariff", "0.3", {ATTR_UNIT_OF_MEASUREMENT: "EUR/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "price_entity": "sensor.tariff"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = [{"t": (t0 + timedelta(hours=i)).isoformat(), "price": 0.1 if 2 <= i <= 4 else 0.4} for i in range(12)]
    coordinator._history = (t0, dt_util.utcnow(), {
        "hours": hours, "price_curve": {"key": "price", "lo": 0.1, "hi": 0.4, "cheap": {"start": 2, "end": 5, "avg": 0.1}}})
    async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
    await hass.async_block_till_done()
    start = hass.states.get("sensor.home_energy_center_cheapest_hours_start")
    assert dt_util.parse_datetime(start.state) == t0 + timedelta(hours=2)
    assert start.attributes["hours"] == 3 and dt_util.parse_datetime(start.attributes["ends"]) == t0 + timedelta(hours=5)
    assert float(hass.states.get("sensor.home_energy_center_price_in_the_cheapest_hours").state) == pytest.approx(0.1)
    assert hass.states.get("sensor.home_energy_center_car_charging_plan") is None  # no car mapped


async def test_the_energy_light_without_a_price_of_now(hass: HomeAssistant, freezer) -> None:
    """A price sensor that is gone for a while: its fallback must not make the dearest hour look cheap."""
    freezer.move_to("2026-06-01 17:20:00+00:00")
    _states(hass)
    ct = {ATTR_UNIT_OF_MEASUREMENT: "EUR/kWh"}
    hass.states.async_set("sensor.tariff", "0.62", ct)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "price_entity": "sensor.tariff"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    co = entry.runtime_data
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    rows = [{"t": (t0 + timedelta(hours=i)).isoformat(), "price": 0.62 - 0.02 * i, "spare": 0.0} for i in range(9)]
    co._history = (t0, dt_util.utcnow(), {"hours": rows})
    co.data = replace(co.data, pv_total=0.0, house=500.0, bank_dc=0.0)
    co._check_light()
    assert co.price_measured() == 0.62 and co.light["color"] == "red"
    freezer.tick(timedelta(minutes=11))
    hass.states.async_set("sensor.tariff", "unavailable", ct)
    co._check_light()
    assert co.price_measured() is None and co.price_eur_kwh() == 0.284
    assert co.light["color"] == "red" and co.light["hours"][0]["cost"] == 0.62


async def test_the_energy_light(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-06-01 09:20:00+00:00")
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    co, sensor = entry.runtime_data, "sensor.home_energy_center_energy_light"
    co._history = None
    co._check_light()
    assert co.light is None and co.payload()["light"] == {"color": None}  # just started: still to come
    freezer.tick(timedelta(minutes=11))
    co.async_update_listeners()
    assert "light" not in co.payload()

    # Now 0.30, from 12:00 UTC enough sun: better wait.
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = [{"t": (t0 + timedelta(hours=i)).isoformat(), "price": 0.3, "spare": 1500.0 if i in (3, 4) else 0.0} for i in range(20)]
    spare = 0.0

    async def show() -> None:
        co._history = (t0, dt_util.utcnow(), {"hours": hours})
        co.data = replace(co.data, pv_total=500.0 + spare, house=500.0, bank_dc=0.0)
        co.price_eur_kwh = lambda: 0.3
        co._check_light()
        async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
        await hass.async_block_till_done()

    await show()
    state = hass.states.get(sensor)
    assert state.state == "red" and state.attributes["cost_now"] == 0.3 and state.attributes["same_all_day"] is False
    assert dt_util.parse_datetime(state.attributes["next_good_start"]) == t0 + timedelta(hours=3)
    assert dt_util.parse_datetime(state.attributes["next_good_end"]) == t0 + timedelta(hours=5)
    light = co.payload()["light"]
    assert light["color"] == "red" and light["entity"] == sensor and len(light["hours"]) == 20

    # The sun comes out: seen after the mean and once red has held its ten minutes.
    spare = 2000.0
    freezer.tick(timedelta(minutes=4))
    await show()
    assert hass.states.get(sensor).state == "red"
    freezer.tick(timedelta(minutes=7))
    await show()
    assert hass.states.get(sensor).state == "green"

    # Prices gone: no guess.
    hours = [{**h, "price": None} for h in hours]
    await show()
    assert hass.states.get(sensor).state == "unknown"


async def test_solar_forecast_sensors_read_the_timeline(hass: HomeAssistant) -> None:
    _states(hass)
    source = MockConfigEntry(domain="forecast_solar", entry_id="fs")
    source.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "forecast_sources": ["fs"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    fc = {"today_pv_kwh": 21.5, "left_pv_kwh": 9.25, "tomorrow_pv_kwh": 17.0, "has_solar_forecast": True,
          "calibration": {"factor": 0.9, "days": 12, "n": 80}}
    entry.runtime_data._history = (t0, dt_util.utcnow(), {"hours": [], "forecast": fc})
    async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
    await hass.async_block_till_done()
    today = hass.states.get("sensor.home_energy_center_solar_forecast_today")
    assert float(today.state) == 21.5 and today.attributes["fitted_by"] == 0.9
    assert float(hass.states.get("sensor.home_energy_center_solar_forecast_rest_of_today").state) == 9.25
    assert float(hass.states.get("sensor.home_energy_center_solar_forecast_tomorrow").state) == 17.0

    # Without a forecast behind it the figures are unknown, not zero.
    entry.runtime_data._history = (t0, dt_util.utcnow(), {"hours": [], "forecast": {**fc, "has_solar_forecast": False}})
    async_dispatcher_send(hass, f"{SIGNAL_COUNTERS}_{entry.entry_id}")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_energy_center_solar_forecast_today").state == "unknown"


async def test_no_forecast_sensors_without_a_chosen_forecast(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_energy_center_solar_forecast_today") is None


async def test_helpers_without_a_curve_and_levels_without_a_battery_make_no_sensors(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("input_number.price", "0.3", {ATTR_UNIT_OF_MEASUREMENT: "EUR/kWh"})
    hass.states.async_set("sensor.soc", "80", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    conf = {**NO_BATTERY, "price_entity": "input_number.price", "battery_soc": "sensor.soc"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # A number helper holds one price, a level without a power sensor is no home battery.
    assert hass.states.get("sensor.home_energy_center_cheapest_hours_start") is None
    assert hass.states.get("sensor.home_energy_center_battery_level") is None
    assert hass.states.get("sensor.home_energy_center_electricity_price") is not None


async def test_only_the_charging_choice_stays_out_of_configuration(fixed_time, hass: HomeAssistant) -> None:
    await _setup_car(hass)
    registry = er.async_get(hass)
    category = lambda eid: registry.async_get(f"{eid}").entity_category  # noqa: E731
    assert category("select.home_energy_center_car_how_to_charge") is None
    for eid in ("select.home_energy_center_car_intelligent_charging_puts_first", "select.home_energy_center_car_charge_now",
                "number.home_energy_center_car_minimum_charge_level"):
        assert category(eid) is EntityCategory.CONFIG


async def test_subscription_survives_reload_and_price_units(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.epex", "95", {ATTR_UNIT_OF_MEASUREMENT: "EUR/MWh"})
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "home_energy_center/subscribe"})
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"]["loaded"] is True

    # Options change -> reload. Subscribers see the reload and then fresh data.
    hass.config_entries.async_update_entry(entry, options={**MAPPING, "price_entity": "sensor.epex"})
    await hass.async_block_till_done()
    events = []
    while True:
        try:
            events.append((await client.receive_json(timeout=0.2))["event"])
        except TimeoutError:
            break
    assert {"loaded": False} in events
    assert events[-1]["loaded"] is True
    assert events[-1]["price"] == 0.095  # EUR/MWh converted to EUR/kWh

    hass.states.async_set("sensor.grid", "3", KW)
    await hass.async_block_till_done()
    assert (await client.receive_json())["event"]["snapshot"]["grid_import"] == 3000


async def test_stale_check_is_opt_in(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "stale_minutes": 0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data._stale_ids() == set()


async def test_history_without_recorder(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/history"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"] == {"available": False, "reason": "recorder"}


async def test_ev_control_is_admin_only_and_validated(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _states(hass)
    hass.states.async_set("sensor.ev", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("select.evcc_mode", "pv", {"options": ["off", "pv", "minpv", "now"]})
    hass.states.async_set("binary_sensor.evcc_connected", "off")
    hass.states.async_set("sensor.car_limit", "70", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    data = {**MAPPING, "ev_power": "sensor.ev", "ev_soc": "sensor.ev_soc", "ev_capacity": 94.9,
            "ev_mode_entity": "select.evcc_mode",
            "ev_connected": "binary_sensor.evcc_connected", "ev_car_limit": "sensor.car_limit"}
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # After setup: the entry loads the real select and number domains, which register these.
    select_calls = async_mock_service(hass, "select", "select_option")

    ev = entry.runtime_data.payload()["ev"]
    assert ev["mode"] == "pv" and ev["target"] == 80 and ev["connected"] is False
    assert "target_control" not in ev  # the target lives in the Energy Center only
    # The car's own limit is shown apart from the Energy Center's target.
    assert ev["car_limit"] == 70
    # 29.4 kWh more in the battery, at the usual 90 % from the wallbox.
    assert ev["plan"]["need_kwh"] == 32.7 and ev["plan"]["state"] == "unplugged"
    assert hass.states.get("binary_sensor.home_energy_center_enough_sun_for_the_car").state == "off"

    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "now"})
    assert (await admin.receive_json())["success"]
    assert select_calls[-1].data == {"entity_id": "select.evcc_mode", "option": "now"}
    await admin.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "turbo"})
    assert (await admin.receive_json())["error"]["code"] == "invalid_mode"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_control", "target": 90})
    assert (await admin.receive_json())["error"]["code"] == "invalid_format"

    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "now"})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
    assert len(select_calls) == 1


async def test_the_car_is_named_after_its_device(hass: HomeAssistant) -> None:
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    _states(hass)
    hass.states.async_set("sensor.wallbox_power", "0", W)
    car = MockConfigEntry(domain="audiconnect")
    car.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=car.entry_id, identifiers={("audiconnect", "vin")}, name="Q4 e-tron")
    soc = er.async_get(hass).async_get_or_create("sensor", "audiconnect", "vin_soc", device_id=dev.id, suggested_object_id="q4_soc")
    hass.states.async_set(soc.entity_id, "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox_power", "ev_soc": soc.entity_id})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.payload()["ev"]["name"] == "Q4 e-tron"
    dr.async_get(hass).async_update_device(dev.id, name_by_user="Familienauto")
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.payload()["ev"]["name"] == "Familienauto"


async def test_a_car_without_device_or_own_name_stays_unnamed(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox_power", "0", {**W, "friendly_name": "Wallbox Leistung"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox_power"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ev = entry.runtime_data.payload()["ev"]
    assert ev["name"] == ""
    assert ev["charger_name"] == "Wallbox"


async def test_surplus_sensor_has_hysteresis(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "pv_power": ["sensor.roof"]})
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.grid", "-1500", W)
    hass.states.async_set("sensor.roof", "3000", W)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sid = "binary_sensor.home_energy_center_enough_sun_for_the_car"
    assert hass.states.get(sid).state == "on"
    assert float(hass.states.get("sensor.home_energy_center_solar_surplus").state) == 1500
    coordinator = entry.runtime_data
    for grid, expected in (("-1100", "on"), ("-900", "off"), ("-1200", "off"), ("-1400", "on")):
        hass.states.async_set("sensor.grid", grid, W)
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(sid).state == expected, grid


async def test_disabling_removes_the_panel(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert PANEL_URL in hass.data["frontend_panels"]
    await hass.config_entries.async_set_disabled_by(entry.entry_id, config_entries.ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert PANEL_URL not in hass.data["frontend_panels"]
    await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await hass.async_block_till_done()
    assert PANEL_URL in hass.data["frontend_panels"]


async def test_suggest_from_energy_dashboard(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    from homeassistant.components.energy.data import async_get_manager
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # A dishwasher plug with an energy meter and, on the same device, a power sensor.
    other = MockConfigEntry(domain="plug")
    other.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("plug", "dw")})
    reg = er.async_get(hass)
    for uid, unit in (("dw_energy", "kWh"), ("dw_power", "W"), ("dw_voltage", "V")):
        e = reg.async_get_or_create("sensor", "plug", uid, device_id=dev.id, config_entry=other)
        hass.states.async_set(e.entity_id, "1", {ATTR_UNIT_OF_MEASUREMENT: unit})
    energy_id = reg.async_get_entity_id("sensor", "plug", "dw_energy")
    power_id = reg.async_get_entity_id("sensor", "plug", "dw_power")

    manager = await async_get_manager(hass)
    await manager.async_update({
        "energy_sources": [{
            "type": "grid",
            "flow_from": [{"stat_energy_from": "sensor.grid_kwh", "stat_cost": None, "entity_energy_price": None, "number_energy_price": 0.284}],
            "flow_to": [{"stat_energy_to": "sensor.grid_out_kwh", "stat_compensation": None, "entity_energy_price": None, "number_energy_price": 0.0811}],
            "cost_adjustment_day": 0.0,
        }],
        "device_consumption": [{"stat_consumption": energy_id}],
    })

    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/config/suggest"})
    result = (await admin.receive_json())["result"]["config"]
    assert result == {"price": 28.4, "feed_in": 8.11, "consumers": [power_id]}

    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/config/suggest"})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"


async def test_payload_carries_the_data_check(hass: HomeAssistant, monkeypatch) -> None:
    monkeypatch.setattr("custom_components.home_energy_center.check.DOUBLE_HOLD_S", 0.0)
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ids = [c["id"] for c in entry.runtime_data.payload()["checks"]]
    assert ids == ["rest_high", "balance_ok"]  # the heat pump covers half of the house; 11 W off the house meter

    # The same sensor mapped twice, and one mapped sensor gone.
    hass.states.async_set("sensor.roof2", "714", W)
    hass.states.async_remove("sensor.bkw")
    hass.config_entries.async_update_entry(entry, options={**MAPPING, "pv_power": ["sensor.roof", "sensor.roof2", "sensor.bkw"]})
    await hass.async_block_till_done()
    found = {c["id"]: c for c in entry.runtime_data.payload()["checks"]}
    assert found["double"]["level"] == "warn" and found["unavailable"]["p"]["names"] == ["sensor.bkw"]


async def _setup_car(hass: HomeAssistant, mode: str = "pv", options: list[str] | None = None):
    """A mapped car with a select entity for the charge mode that really changes state when called."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "on")
    options = options or ["off", "pv", "minpv", "now"]
    hass.states.async_set("select.evcc_mode", mode, {"options": options})
    calls = []

    async def select_option(call):
        calls.append(call.data["option"])
        hass.states.async_set("select.evcc_mode", call.data["option"], {"options": options})

    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.ev_soc", "ev_capacity": 94.9, "ev_target": 80,
            "ev_mode_entity": "select.evcc_mode", "ev_connected": "binary_sensor.plugged"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # After setup: the entry loads the real select domain, which registers its own service.
    hass.services.async_register("select", "select_option", select_option)
    coordinator = entry.runtime_data
    # Timeline: expensive now, cheap hours 2 to 4 ahead.
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = []
    for i in range(0, 12):
        t = t0 + timedelta(hours=i)
        local = t.astimezone(dt_util.get_default_time_zone())
        hours.append({"t": t.isoformat(), "day": local.date().isoformat(), "hour": local.hour,
                      "kind": "now" if i == 0 else "forecast", "price": 0.10 if 2 <= i <= 4 else 0.40, "surplus": 0})
    coordinator._history = (t0, dt_util.utcnow(), {"available": True, "hours": hours, "tariff_dynamic": True})
    ready_by = (dt_util.now() + timedelta(hours=7)).strftime("%H:00")
    return entry, coordinator, calls, ready_by


async def test_without_a_dynamic_tariff_cheapest_plans_solar_first(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    """Hourly means of a fixed tariff are no prices to wait for: "cheapest" plans like solar first."""
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    coordinator._history[2]["tariff_dynamic"] = False
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": False})
    assert (await admin.receive_json())["success"]
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["dynamic"] is False and sched["settings"]["strategy"] == "cheap"
    assert [s["mode"] for s in sched["plan"]["slots"][:3]] != ["off", "off", "now"]
    assert sched["plan"]["cost_eur"] == sched["alts"]["sun"]["cost_eur"]


async def test_schedule_plans_and_switches_the_charge_mode(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)

    # Only the plan, nothing switched yet.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": False})
    assert (await admin.receive_json())["success"]
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["state"] == "ok" and sched["plan"]["feasible"] and sched["auto"] is False
    assert [s["mode"] for s in sched["plan"]["slots"][:5]] == ["off", "off", "now", "now", "now"]
    assert sched["plan"]["saving_eur"] > 0 and calls == []
    # Every strategy in short; the chosen one matches the plan, charging right away costs most.
    alts = sched["alts"]
    assert set(alts) == {"cheap", "sun", "now", "slow"} and "slots" not in alts["cheap"]
    assert alts["cheap"]["cost_eur"] == sched["plan"]["cost_eur"] <= alts["now"]["cost_eur"]

    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    # No departure: the weekly plan rests, nothing is planned; choosing a date ends it.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "free": True})
    assert (await admin.receive_json())["success"]
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["next"] is None and sched["plan"] is None and sched["settings"]["free"] is True
    at = (dt_util.now() + timedelta(hours=5)).replace(minute=0, second=0, microsecond=0).isoformat()
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "once": {"at": at}})
    assert (await admin.receive_json())["success"]
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["next"]["source"] == "once" and coordinator.sched["free"] is False
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "once": None})
    assert (await admin.receive_json())["success"]
    assert coordinator.sched["days"] == {}

    # Automation on: the current hour is expensive, so the car waits.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["off"] and hass.states.get("select.evcc_mode").state == "off"
    assert coordinator.sched["restore"] == "pv"

    # Same hour, same plan: no further calls.
    hass.states.async_set("sensor.ev_soc", "50", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await hass.async_block_till_done()
    assert calls == ["off"]

    # Turning it off gives the mode back.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("select.evcc_mode").state == "pv" and coordinator.sched["restore"] is None


async def test_schedule_steps_back_when_the_mode_is_changed_by_hand(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["off"]

    hass.states.async_set("select.evcc_mode", "now", {"options": ["off", "pv", "minpv", "now"]})  # the user wants it now
    await coordinator.async_refresh()  # state changes refresh after a 1 s cooldown; do it right away
    await hass.async_block_till_done()
    # Right after its own write the wallbox may still be catching up: no pause, no switch yet.
    assert calls == ["off"] and coordinator.payload()["ev"]["schedule"]["paused"] is False
    coordinator._sched_wrote = None  # two minutes later
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert calls == ["off"] and hass.states.get("select.evcc_mode").state == "now"
    assert coordinator.payload()["ev"]["schedule"]["paused"] is True
    # The pause is stored, so a restart does not take control back.
    assert coordinator.sched["paused_until"] and (await coordinator._store.async_load())["paused_until"]
    # The log says what happened, newest first.
    log = coordinator.payload()["ev"]["schedule"]["log"]
    assert [e["k"] for e in log] == ["pause", "mode", "on"]
    assert log[0]["what"] == "mode" and log[0]["to"] == "now" and log[0]["until"]
    assert log[1]["to"] == "off" and log[1]["frm"] == "pv" and log[1]["why"] == "plan" and log[1]["soc"] == 49

    # Asking again takes control back.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.payload()["ev"]["schedule"]["paused"] is False and calls == ["off", "off"]


async def test_off_holds_the_wallbox_until_a_way_to_charge_is_chosen(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "strategy": "now", "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("select.evcc_mode").state == "now"

    # "Off": right away, against the strategy and the minimum level, and it stays so.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "hold": True, "min_soc": 80})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    sched = coordinator.payload()["ev"]["schedule"]
    assert hass.states.get("select.evcc_mode").state == "off"
    assert sched["now"] == {"mode": "off", "why": "hold"} and sched["settings"]["hold"] is True
    assert sched["paused"] is False and coordinator.sched["auto"] is True

    # Choosing how to charge ends it, again right away.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "strategy": "now"})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.sched["hold"] is False and hass.states.get("select.evcc_mode").state == "now"


async def test_now_is_for_this_charge_and_returns_when_unplugged(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart", "prefer": "sun"})
    assert (await admin.receive_json())["success"]
    assert coordinator.choice() == "smart" and coordinator.sched["strategy"] == "sun"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "choice": "now"})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.choice() == "now" and coordinator.sched["back"] == "smart" and coordinator.sched["plugged"] is True
    assert coordinator.payload()["ev"]["schedule"]["settings"]["choice"] == "now"
    # Unplugged: back to what was chosen before, with the same priority.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.choice() == "smart" and coordinator.sched["strategy"] == "sun" and coordinator.sched["back"] is None
    assert "now_end" in [e["k"] for e in coordinator.sched["log"][-3:]]

    # From "off", "now" goes back to "off".
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "choice": "off"})
    assert (await admin.receive_json())["success"]
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "choice": "now"})
    assert (await admin.receive_json())["success"]
    hass.states.async_set("binary_sensor.plugged", "on")
    await coordinator.async_refresh()
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.choice() == "off"


async def test_now_slowly_charges_with_the_smallest_current(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "now", "speed": "slow",
                                   "week": [{"t": ready_by, "goal": 60}] * 7})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    sched = coordinator.payload()["ev"]["schedule"]
    # 6 A on three phases: 4.1 kW, enough for 49 % -> 60 % of 94.9 kWh within 7 hours.
    assert coordinator.slow_kw() == 4.1 and sched["alts"]["slow"]["feasible"]
    assert sched["now"] == {"mode": "minpv", "why": "plan"} and calls[-1] == "minpv"
    assert sched["alts"]["slow"]["last_end"] > sched["alts"]["now"]["last_end"]
    # Too little time slowly: full power.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by, "goal": 100}] * 7})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.payload()["ev"]["schedule"]["now"]["mode"] == "now"


async def test_smart_once_ends_at_the_goal(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "single",
                                   "week": [{"t": ready_by, "goal": 60}] * 7})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.choice() == "single" and coordinator.sched["strategy"] == "cheap"
    # The car has reached its goal: from now on the Energy Center holds it off.
    hass.states.async_set("sensor.ev_soc", "60", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.choice() == "off" and calls[-1] == "off"
    assert coordinator.sched["log"][-1] == {**coordinator.sched["log"][-1], "k": "single_end", "why": "goal"}


async def test_old_settings_move_to_the_new_choice(fixed_time, hass: HomeAssistant) -> None:
    from homeassistant.helpers.storage import Store

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    await Store(hass, 1, f"{DOMAIN}.ev_schedule").async_save({"auto": True, "strategy": "now", "full": "on", "gentle": True})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sc = entry.runtime_data.sched
    # "Always full" is a standard goal of 100 % without the gentle limit; "now" goes back to smart.
    assert sc["target"] == 100.0 and sc["gentle"] is False and sc["prefer"] == "cheap" and sc["back"] == "smart"
    assert entry.runtime_data.choice() == "now" and sc["log"][-1]["k"] == "full_moved"


async def test_own_target_without_a_target_entity(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "target": 90})
    assert (await admin.receive_json())["success"]
    ev = coordinator.payload()["ev"]
    assert ev["target"] == 90.0 and ev["plan"]["target"] == 90.0
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "target": 5})
    assert not (await admin.receive_json())["success"]
    # Cleared, the value of the setup counts again.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "target": None})
    assert (await admin.receive_json())["success"]
    assert coordinator.payload()["ev"]["target"] != 90.0


async def test_schedule_is_admin_only_and_needs_a_switchable_mode(fixed_time, hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    hass.states.async_set("select.evcc_mode", "pv", {"options": ["off", "pv"]})  # no "now": cannot be driven
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["error"]["code"] == "not_controllable"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": "25:99"}] * 7})
    assert (await admin.receive_json())["error"]["code"] == "invalid_format"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "strategy": "fastest"})
    assert (await admin.receive_json())["error"]["code"] == "invalid_format"
    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": False})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
    assert calls == []


async def test_schedule_leaves_an_unplugged_car_alone(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    hass.states.async_set("binary_sensor.plugged", "off")
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == [] and hass.states.get("select.evcc_mode").state == "pv"
    # The plan is still shown, so the user sees what happens once the car is plugged in.
    assert coordinator.payload()["ev"]["schedule"]["state"] == "ok"


async def test_schedule_drives_newer_evcc_with_smart_mode_and_minimum(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass, mode="smart", options=["off", "smart", "now"])
    admin = await hass_ws_client(hass)
    # No appointment: the car charges with solar only, which newer evcc calls "smart".
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "week": None})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["can_auto"] and sched["state"] == "none" and sched["now"] == {"mode": "pv", "why": "sun"}
    assert calls == []  # already "smart"
    # Below the minimum level it charges right away, whatever the plan says.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "min_soc": 60})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["now"] and coordinator.payload()["ev"]["schedule"]["now"]["why"] == "min"
    # Off again: the mode goes back to "smart".
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("select.evcc_mode").state == "smart"


async def test_one_off_goal_switches_the_mode_and_hands_it_back(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    at = (dt_util.now() + timedelta(hours=6)).replace(minute=0, second=0, microsecond=0).isoformat()
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "once": {"at": at, "goal": 100}, "strategy": "now", "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    sched = coordinator.payload()["ev"]["schedule"]
    assert sched["next"]["source"] == "once" and sched["next"]["soc"] == 100
    assert calls == ["now"] and coordinator.payload()["ev"]["target"] == 80  # the date's goal does not touch the own target
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("select.evcc_mode").state == "pv"
    log = coordinator.payload()["ev"]["schedule"]["log"]
    assert [e["k"] for e in log] == ["release", "off", "mode", "on"]
    assert log[0] == {**log[0], "why": "off", "mode": "pv"} and "target" not in log[0] and log[2]["why"] == "plan"
    assert len(coordinator.sched["log"]) <= 20


async def test_plan_stops_at_the_cars_own_limit(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    hass.states.async_set("sensor.car_limit", "90", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    coordinator.conf["ev_car_limit"] = "sensor.car_limit"
    coordinator.sched["week"] = [{"t": ready_by, "goal": 100, "unit": "%"}] * 7
    coordinator.sched["auto"], coordinator.sched["gentle"] = True, False
    sched = coordinator._ev_payload()["schedule"]
    # 100 % wished, the car takes 90 %: the plan charges 49 % -> 90 % of 94.9 kWh, not to 100 %.
    assert sched["next"]["soc"] == 90 and sched["next"]["want"] == 100 and sched["next"]["capped"] is True
    need = sum(s["kwh"] for s in sched["plan"]["slots"])
    assert abs(need - (90 - 49) / 100 * 94.9 / 0.9) < 0.2
    # Below the limit nothing changes.
    coordinator.sched["week"] = [{"t": ready_by, "goal": None, "unit": "%"}] * 7
    sched = coordinator._ev_payload()["schedule"]
    assert sched["next"]["soc"] == 80 and sched["next"]["capped"] is False


async def test_not_enough_time_switches_right_away(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["off"]  # expensive now, the plan waits
    # Within the same hour the departure moves up, too close for the plan: charging starts now,
    # without waiting for the next hour (only the way back to waiting is limited to once an hour).
    soon = (dt_util.now() + timedelta(hours=2)).strftime("%H:00")
    coordinator.sched["days"] = {dt_util.now().date().isoformat(): {"t": soon, "goal": 100, "unit": "%"}}
    await coordinator.async_refresh()
    await coordinator._async_run_schedule()
    assert calls == ["off", "now"]
    assert coordinator.sched["log"][-1]["why"] == "short"

async def test_automation_waits_minutes_between_its_own_switches(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["off"]
    assert coordinator.sched["log"][-1]["user"] is True  # the switch followed the user's choice
    # A new hour has begun, but its own switch was moments ago: a reason of its own waits.
    coordinator._sched_hour = coordinator._sched_hour.replace(year=2000)
    coordinator.sched.update(week=None, free=True, strategy="now")
    await coordinator.async_refresh()
    await coordinator._async_run_schedule()
    assert calls == ["off"]
    coordinator._sched_wrote -= 301
    await coordinator._async_run_schedule()
    assert calls == ["off", "now"]
    assert coordinator.sched["log"][-1]["why"] == "strategy"
    assert "user" not in coordinator.sched["log"][-1]

async def test_short_of_time_holds_until_there_is_time_to_spare(fixed_time, hass: HomeAssistant) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    at = dt_util.now() + timedelta(hours=6)

    def sched(feasible: bool, spare_min: int) -> dict:
        end = at - timedelta(minutes=spare_min)
        return {"state": "ok", "next": {"at": at.isoformat()},
                "plan": {"feasible": feasible, "last_end": end.isoformat(), "slots": [{"mode": "off"}]}}

    coordinator._last_why = "plan"
    assert coordinator._want(sched(False, 0), False)["why"] == "short"
    # Just feasible again: it keeps charging rather than flipping back at the edge.
    coordinator._last_why = "short"
    assert coordinator._want(sched(True, 10), False) == {"mode": "now", "why": "short"}
    assert coordinator._want(sched(True, 45), False) == {"mode": "off", "why": "plan"}
    # Without having been short, a tight plan is just the plan.
    coordinator._last_why = "plan"
    assert coordinator._want(sched(True, 10), False)["why"] == "plan"

async def test_plan_without_a_price_does_not_count_power_as_free(fixed_time, hass: HomeAssistant) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    coordinator.conf["price_entity"] = "sensor.tibber"
    hass.states.async_set("sensor.tibber", "unavailable")
    for h in coordinator._history[2]["hours"]:
        h["price"] = None
    coordinator.sched["week"] = [{"t": ready_by, "goal": None, "unit": "%"}] * 7
    plan = coordinator._ev_payload()["schedule"]["plan"]
    assert plan["cost_eur"] > 0

async def test_charging_session_is_recorded_and_reported(fixed_time, hass: HomeAssistant, freezer) -> None:
    from datetime import timedelta

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    hass.states.async_set("sensor.wallbox", "11000", W)
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["sessions"]["current"] is not None
    for _ in range(12):  # an hour of ticks
        freezer.tick(timedelta(minutes=5))
        coordinator._on_tick(None)
    hass.states.async_set("binary_sensor.plugged", "off")
    hass.states.async_set("sensor.wallbox", "0", W)
    await coordinator.async_refresh()
    out = coordinator.payload()
    ses = out["ev"]["sessions"]
    assert ses["current"] is None and len(ses["recent"]) == 1
    assert ses["recent"][0]["kwh"] == 11.0 and coordinator.session_period("day")["total"]["kwh"] == 11.0
    assert any(e["id"] == "ev_charged" and e["p"]["kwh"] == 11.0 for e in out["events"])


async def test_session_says_what_the_automation_brought(fixed_time, hass: HomeAssistant, freezer) -> None:
    from datetime import timedelta

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    coordinator.conf["price_entity"] = "sensor.tibber"
    coordinator.sched.update(auto=True, strategy="cheap")
    hass.states.async_set("sensor.tibber", "0.40", {"unit_of_measurement": "EUR/kWh"})
    hass.states.async_set("sensor.wallbox", "0", W)
    await coordinator.async_refresh()

    async def hour() -> None:
        for _ in range(12):
            freezer.tick(timedelta(minutes=5))
            coordinator._on_tick(None)
        await hass.async_block_till_done()

    await hour()  # plugged in, waiting for cheaper power
    hass.states.async_set("sensor.tibber", "0.20", {"unit_of_measurement": "EUR/kWh"})
    hass.states.async_set("sensor.wallbox", "11000", W)
    await coordinator.async_refresh()
    await hour()
    hass.states.async_set("binary_sensor.plugged", "off")
    hass.states.async_set("sensor.wallbox", "0", W)
    await coordinator.async_refresh()
    last = coordinator.payload()["ev"]["sessions"]["recent"][0]
    assert last["kwh"] == 11.0 and last["gain_eur"] > 1.5
    total = coordinator.session_period("day")["total"]
    assert total["gain_n"] == 1 and total["gain_eur"] == last["gain_eur"]
    assert coordinator.plug_log.data is None  # unplugged: the next one starts anew


async def test_one_off_without_offset_is_home_assistant_local_time(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from homeassistant.util import dt as dt_util

    await hass.config.async_set_time_zone("Europe/Berlin")
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "once": {"at": "2030-07-01T07:00:00"}})
    assert (await admin.receive_json())["success"]
    assert coordinator.sched["days"] == {"2030-07-01": {"t": "07:00", "goal": None, "unit": "%"}}


async def test_one_date_differs_from_the_week(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7})
    assert (await admin.receive_json())["success"]
    today = dt_util.now().date()
    tomorrow, after = (today + timedelta(days=1)).isoformat(), (today + timedelta(days=2)).isoformat()
    # Tomorrow without a departure, the day after at 10:00 with 90 %.
    for day, e in ((tomorrow, {"off": True}), (after, {"t": "10:00", "goal": 90})):
        await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "day": {"date": day, "entry": e}})
        assert (await admin.receive_json())["success"]
    days = coordinator.payload()["ev"]["schedule"]["settings"]["days"]
    assert days == {tomorrow: {"off": True}, after: {"t": "10:00", "goal": 90.0, "unit": "%"}}
    # Back to the week for tomorrow.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "day": {"date": tomorrow, "entry": None}})
    assert (await admin.receive_json())["success"]
    assert list(coordinator.sched["days"]) == [after]
    # Switched off, a departure keeps its time and goal: on one date and in the week. It does not end "no departure".
    kept = {"t": "06:30", "goal": 85.0, "unit": "%", "off": True}
    coordinator.sched["free"] = True
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [kept] * 7, "day": {"date": tomorrow, "entry": kept}})
    assert (await admin.receive_json())["success"]
    assert coordinator.sched["days"][tomorrow] == kept and coordinator.sched["week"] == [kept] * 7
    assert coordinator.sched["free"] is True
    # A wrong date is refused.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "day": {"date": "morgen", "entry": None}})
    assert not (await admin.receive_json())["success"]


async def test_automation_switch_follows_and_drives_the_schedule(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    coordinator.sched["week"] = [{"t": ready_by, "goal": None, "unit": "%"}] * 7
    eid = "switch.home_energy_center_car_charging_automation"
    assert hass.states.get(eid).state == "off"

    await hass.services.async_call("switch", "turn_on", {"entity_id": eid}, blocking=True)
    await hass.async_block_till_done()
    assert coordinator.sched["auto"] is True and calls == ["off"]
    st = hass.states.get(eid)
    assert st.state == "on" and st.attributes["last_action"] == "mode" and st.attributes["last_reason"] == "plan"
    last = hass.states.get("sensor.home_energy_center_car_last_action")
    assert dt_util.parse_datetime(last.state) is not None and last.attributes["action"] == "mode"
    assert last.attributes["reason"] == "plan" and last.attributes["to"] == "off"
    assert er.async_get(hass).async_get(last.entity_id).entity_category is EntityCategory.DIAGNOSTIC

    # The panel switches it off: the entity follows, and the mode is handed back.
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "off" and hass.states.get("select.evcc_mode").state == "pv"

    # A mode entity without "now" cannot be driven: unavailable, and turning on is refused.
    hass.states.async_set("select.evcc_mode", "pv", {"options": ["off", "pv"]})
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "unavailable"


async def test_no_automation_switch_without_a_charge_mode(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.states.async_entity_ids("switch")


async def test_hand_back_waits_for_an_unavailable_mode_entity(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by}] * 7, "auto": True})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls == ["off"]
    opts = {"options": ["off", "pv", "minpv", "now"]}
    hass.states.async_set("select.evcc_mode", "unavailable", opts)  # the wallbox is offline
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert coordinator.sched["release_pending"] == "off" and coordinator.sched["restore"] == "pv"
    assert coordinator.sched["log"][-1]["k"] == "wait"

    hass.states.async_set("select.evcc_mode", "off", opts)  # back, still the automation's setting
    coordinator._on_tick(None)
    await hass.async_block_till_done()
    assert calls == ["off", "pv"] and coordinator.sched["release_pending"] is None and coordinator.sched["restore"] is None
    assert coordinator.sched["log"][-1] == {**coordinator.sched["log"][-1], "k": "release", "mode": "pv"}


async def test_strategy_and_minimum_level_entities(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    sel, num = "select.home_energy_center_car_how_to_charge", "number.home_energy_center_car_minimum_charge_level"
    pre, spd = "select.home_energy_center_car_intelligent_charging_puts_first", "select.home_energy_center_car_charge_now"
    assert hass.states.get(sel).state == "smart" and hass.states.get(num).state == "0.0"
    assert hass.states.get(pre).state == "cheap" and hass.states.get(spd).state == "fast"

    # _setup_car mocks select.select_option for the wallbox, so drive these entities directly.
    selects = hass.data["entity_components"]["select"]
    await selects.get_entity(pre).async_select_option("sun")
    await selects.get_entity(spd).async_select_option("slow")
    await hass.services.async_call("number", "set_value", {"entity_id": num, "value": 35}, blocking=True)
    await hass.async_block_till_done()
    assert coordinator.sched["strategy"] == "sun" and coordinator.sched["speed"] == "slow" and coordinator.sched["min_soc"] == 35
    await selects.get_entity(sel).async_select_option("single")
    assert coordinator.choice() == "single" and coordinator.sched["auto"] is True
    assert coordinator.payload()["ev"]["schedule"]["settings"]["min_soc"] == 35

    # The panel changes them: the entities follow. 0 means no minimum.
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "strategy": "now", "min_soc": None})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get(sel).state == "now" and hass.states.get(num).state == "0.0"
    await hass.services.async_call("number", "set_value", {"entity_id": num, "value": 0}, blocking=True)
    assert coordinator.sched["min_soc"] is None


async def test_solar_share_sensor_of_charging(fixed_time, hass: HomeAssistant) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    eid = "sensor.home_energy_center_car_charged_from_solar"
    assert hass.states.get(eid).state == "unknown"  # no session this month yet
    start = dt_util.now().replace(day=1, hour=10, minute=0, second=0, microsecond=0)
    coordinator.sessions.sessions = [
        {"start": start.isoformat(), "end": (start + timedelta(hours=2)).isoformat(), "kwh": 20.0, "pv_kwh": 10.0,
         "bat_kwh": 2.0, "grid_kwh": 8.0, "cost_eur": 2.4, "minutes": 120, "soc_from": 40, "soc_to": 60},
        {"start": (start + timedelta(hours=5)).isoformat(), "end": (start + timedelta(hours=6)).isoformat(), "kwh": 10.0,
         "pv_kwh": 9.0, "bat_kwh": 0.0, "grid_kwh": 1.0, "cost_eur": 0.3, "minutes": 60, "soc_from": 60, "soc_to": 70},
    ]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    st = hass.states.get(eid)
    assert float(st.state) == 70.0  # (10 + 2 + 9) of 30 kWh
    assert st.attributes["month_kwh"] == 30.0 and st.attributes["month_sessions"] == 2
    assert st.attributes["last_session_share"] == 90.0 and st.attributes["last_session_kwh"] == 10.0


async def test_own_wallbox_control_replaces_the_evcc_mode(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    """Keba style: the current as a number, start and stop as buttons; the Energy Center's own mode drives them."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "on")
    amps = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}
    hass.states.async_set("number.keba_current", "6", amps)
    hass.states.async_set("button.keba_enable", "unknown")
    hass.states.async_set("button.keba_disable", "unknown")
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.ev_soc", "ev_capacity": 94.9, "ev_target": 80,
            "ev_connected": "binary_sensor.plugged", "ev_current": "number.keba_current",
            "ev_enable": "button.keba_enable", "ev_disable": "button.keba_disable", "ev_phases": 3}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "ev_disable": None}) == {"ev_disable": "needs_disable"}
    assert validate(hass, {**conf, "ev_current": None}) == {"ev_current": "needs_current"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    pressed, currents = [], []

    async def press(call):
        pressed.append(call.data["entity_id"])

    async def set_value(call):
        currents.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), amps)

    hass.services.async_register("button", "press", press)
    hass.services.async_register("number", "set_value", set_value)
    coordinator = entry.runtime_data
    mode = "select.home_energy_center_car_charging_mode"
    assert hass.states.get(mode).state == "pv"
    assert hass.states.get("switch.home_energy_center_car_charging_automation").state == "off"  # can be switched on
    assert coordinator.can_automate()

    # Solar only, the grid imports: stop once, then nothing more to say.
    await coordinator.async_drive_charger()
    await coordinator.async_drive_charger()
    assert pressed == ["button.keba_disable"] and currents == []

    # Now: the highest current, then start.
    await hass.services.async_call("select", "select_option", {"entity_id": mode, "option": "now"}, blocking=True)
    assert currents == [16] and pressed[-1] == "button.keba_enable"
    assert coordinator.payload()["ev"]["mode"] == "now" and coordinator.payload()["ev"]["mode_options"] == ["off", "pv", "minpv", "now"]

    # Back to solar with 6 kW export: it keeps charging with what the sun gives, 8 A on three phases.
    hass.states.async_set("sensor.grid", "-6", KW)
    await coordinator.async_refresh()
    await hass.services.async_call("select", "select_option", {"entity_id": mode, "option": "pv"}, blocking=True)
    assert currents[-1] == 8 and pressed[-1] == "button.keba_enable"

    # The panel switches it off.
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "off"})
    assert (await admin.receive_json())["success"]
    assert pressed[-1] == "button.keba_disable" and hass.states.get(mode).state == "off"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_control", "mode": "turbo"})
    assert (await admin.receive_json())["error"]["code"] == "invalid_mode"

    # Unplugged: the wallbox is left alone.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    n = len(pressed)
    await coordinator.async_set_own_mode("now")
    assert len(pressed) == n

    # The automation switches the own mode by the plan and gives it back when turned off.
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    hass.states.async_set("binary_sensor.plugged", "on")
    await coordinator.async_set_own_mode("pv")
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = []
    for i in range(12):
        t = t0 + timedelta(hours=i)
        local = t.astimezone(dt_util.get_default_time_zone())
        hours.append({"t": t.isoformat(), "day": local.date().isoformat(), "hour": local.hour,
                      "kind": "now" if i == 0 else "forecast", "price": 0.10 if 2 <= i <= 4 else 0.40, "surplus": 0})
    coordinator._history = (t0, dt_util.utcnow(), {"available": True, "hours": hours, "tariff_dynamic": True})
    ready_by = (dt_util.now() + timedelta(hours=7)).strftime("%H:00")
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True,
                                   "week": [{"t": ready_by, "goal": None, "unit": "%"}] * 7})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get(mode).state == "off" and coordinator.sched["log"][-1]["k"] == "mode"
    assert pressed[-1] == "button.keba_disable"
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": False})
    assert (await admin.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get(mode).state == "pv" and coordinator.sched["log"][-1] == {**coordinator.sched["log"][-1], "k": "release", "mode": "pv"}


async def test_own_target_number(hass: HomeAssistant) -> None:
    """The level lives in the Energy Center's own number, and setting it sticks."""
    _states(hass)
    hass.states.async_set("sensor.ev", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.ev", "ev_soc": "sensor.ev_soc",
                                                 "ev_capacity": 60, "ev_target": 80})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    eid = "number.home_energy_center_car_charge_target"
    assert float(hass.states.get(eid).state) == 80
    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": 65}, blocking=True)
    await hass.async_block_till_done()
    assert float(hass.states.get(eid).state) == 65
    assert entry.runtime_data.payload()["ev"]["target"] == 65


async def test_an_outside_target_entity_of_older_setups_is_dropped(hass: HomeAssistant) -> None:
    """The target level lives in the Energy Center: a target entity left in an older setup is ignored."""
    _states(hass)
    hass.states.async_set("sensor.ev", "0", W)
    hass.states.async_set("number.evcc_limit", "90", {"min": 20, "max": 100, "step": 5})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.ev", "ev_target": 75,
                                                 "ev_target_entity": "number.evcc_limit"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert "ev_target_entity" not in entry.runtime_data.conf
    assert entry.runtime_data.ev_target() == 75


async def test_someone_else_drives_the_wallbox(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    """A current changed from outside: the Energy Center notes it, keeps out, and takes over again when told."""
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "on")
    amps = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}
    hass.states.async_set("number.keba_current", "6", amps)
    hass.states.async_set("button.keba_enable", "unknown")
    hass.states.async_set("button.keba_disable", "unknown")
    hass.states.async_set("sensor.keba_error", "0")
    hass.states.async_set("sensor.keba_status", "ready for charging")
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.ev_soc", "ev_capacity": 94.9, "ev_target": 80,
            "ev_connected": "binary_sensor.plugged", "ev_current": "number.keba_current",
            "ev_enable": "button.keba_enable", "ev_disable": "button.keba_disable", "ev_phases": 3,
            "ev_fault": "sensor.keba_error", "ev_status": "sensor.keba_status"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    currents: list[float] = []

    async def press(call):
        pass

    async def set_value(call):
        currents.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), amps)

    hass.services.async_register("button", "press", press)
    hass.services.async_register("number", "set_value", set_value)
    coordinator = entry.runtime_data
    await coordinator.async_set_own_mode("now")
    await coordinator.async_drive_charger()
    assert currents == [16]
    charger = coordinator.payload()["ev"]["charger"]
    assert charger["foreign"] is None and charger["fault"] is None
    assert charger["status"]["state"] == "ready for charging"

    # The wallbox's app sets 10 A, well after the Energy Center's own command.
    coordinator._watch.amps_at -= 1000
    hass.states.async_set("number.keba_current", "10", amps)
    await coordinator.async_drive_charger()
    charger = coordinator.payload()["ev"]["charger"]
    assert charger["foreign"]["what"] == "current"
    assert coordinator.sched["log"][-1]["k"] == "foreign"
    assert any(e["id"] == "ev_foreign" for e in coordinator.events.recent())
    # It keeps out: no fight over the current.
    await coordinator.async_drive_charger()
    assert currents == [16]

    # "Take over again" from the panel: the Energy Center sends its current again.
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "take_over": True})
    assert (await admin.receive_json())["success"]
    await coordinator.async_drive_charger()
    assert currents == [16, 16] and coordinator.payload()["ev"]["charger"]["foreign"] is None
    assert coordinator.sched["log"][-1]["k"] == "take_over"

    # A fault code shows on the car and once among the notices.
    hass.states.async_set("sensor.keba_error", "3")
    await coordinator.async_refresh()
    await coordinator.async_drive_charger()
    await coordinator.async_drive_charger()
    assert coordinator.payload()["ev"]["charger"]["fault"]["state"] == "3"
    assert [e["id"] for e in coordinator.events.recent()].count("ev_fault") == 1

    # Unplugged: the next car starts with the Energy Center in charge again.
    await coordinator._async_foreign("start")
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    await coordinator.async_drive_charger()
    assert coordinator.sched["foreign"] is None


async def test_the_car_between_two_readings(fixed_time, hass: HomeAssistant, freezer) -> None:
    """Newest of several sources, carried on with the energy charged; fresh data asked for; consumption from the car."""
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.soc_a", "40", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "off")
    hass.states.async_set("button.car_refresh", "unknown")
    hass.states.async_set("sensor.car_consumption", "197", {ATTR_UNIT_OF_MEASUREMENT: "Wh/km"})
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.soc_a", "ev_soc_more": ["sensor.soc_b"],
            "ev_capacity": 50, "ev_connected": "binary_sensor.plugged", "ev_refresh": "button.car_refresh",
            "ev_consumption": 25, "ev_consumption_entity": "sensor.car_consumption"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    pressed: list[str] = []

    async def press(call):
        pressed.append(call.data["entity_id"])

    hass.services.async_register("button", "press", press)
    coordinator = entry.runtime_data
    ev = coordinator.payload()["ev"]
    assert ev["consumption"] == 19.7 and ev["consumption_from"] == "sensor.car_consumption"
    assert ev["soc"] == 40 and ev["soc_info"]["estimated"] is False

    # A second integration reports later: its value counts.
    freezer.tick(60)
    hass.states.async_set("sensor.soc_b", "42", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["soc"] == 42

    # Plugged in: the car is asked once for fresh data, not again right after.
    await coordinator.async_care_for_car()
    freezer.tick(60)
    hass.states.async_set("binary_sensor.plugged", "on")
    await coordinator.async_care_for_car()
    await coordinator.async_care_for_car()
    assert pressed == ["button.car_refresh"]

    # Half an hour at 10 kW without a new reading: 5 kWh, 90 % of it in a 50 kWh battery.
    hass.states.async_set("sensor.wallbox", "10000", W)
    await coordinator.async_refresh()
    for _ in range(60):
        freezer.tick(30)
        coordinator._on_tick(None)
        await hass.async_block_till_done()
    await coordinator.async_refresh()
    ev = coordinator.payload()["ev"]
    assert ev["soc"] == 51.0 and ev["soc_info"]["estimated"] is True and ev["soc_info"]["measured"] == 42

    # An implausible consumption falls back to the fixed number.
    hass.states.async_set("sensor.car_consumption", "0", {ATTR_UNIT_OF_MEASUREMENT: "Wh/km"})
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["consumption"] == 25 and coordinator.payload()["ev"]["consumption_from"] is None


async def test_the_energy_center_raises_the_car_limit_and_puts_it_back(fixed_time, hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.ev_soc", "50", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "on")
    lim = {"min": 50, "max": 100, "step": 10, ATTR_UNIT_OF_MEASUREMENT: "%"}
    hass.states.async_set("number.car_limit", "80", lim)
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.ev_soc", "ev_capacity": 50, "ev_target": 85,
            "ev_connected": "binary_sensor.plugged", "ev_car_limit": "number.car_limit", "ev_car_limit_write": True}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sent: list[float] = []
    slow = {"car": False}

    async def set_value(call):
        sent.append(call.data["value"])
        if not slow["car"]:
            hass.states.async_set(call.data["entity_id"], str(call.data["value"]), lim)

    hass.services.async_register("number", "set_value", set_value)
    coordinator = entry.runtime_data
    assert coordinator.payload()["ev"]["car_limit_writable"] is True

    # A target of 85 % above the car's 80 %: raised to the next step, 90 %.
    await coordinator.async_care_for_car()
    assert sent == [90] and coordinator.sched["restore_limit"] == 80
    assert coordinator.sched["log"][-1]["k"] == "car_limit"
    await coordinator.async_care_for_car()
    assert sent == [90]

    # Unplugged: back to the car's own limit.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_care_for_car()
    assert sent == [90, 80] and coordinator.sched["restore_limit"] is None
    assert coordinator.sched["log"][-1]["k"] == "car_limit_back"

    # A car slow to show the new value is not a change by hand; nor sent again at once.
    hass.states.async_set("binary_sensor.plugged", "on")
    slow["car"] = True
    await coordinator.async_care_for_car()
    await coordinator.async_care_for_car()
    assert sent == [90, 80, 90] and coordinator.sched["restore_limit"] == 80

    # Set in the car's app: that value stays.
    hass.states.async_set("number.car_limit", "100", lim)
    await coordinator.async_care_for_car()
    assert coordinator.sched["restore_limit"] is None and coordinator.sched["log"][-1]["k"] == "car_limit_user"
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_care_for_car()
    assert sent == [90, 80, 90]


async def test_writing_the_car_limit_needs_a_number(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.car_limit", "80", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {
        **MAPPING, "ev_power": "sensor.wallbox", "ev_car_limit": "sensor.car_limit", "ev_car_limit_write": True,
        "ev_soc_more": ["sensor.gone"], "ev_refresh": "button.gone"}})
    assert (await admin.receive_json())["result"]["errors"] == {
        "ev_car_limit_write": "not_writable", "ev_soc_more": "entity_not_found", "ev_refresh": "entity_not_found"}


async def test_one_phase_with_little_sun(fixed_time, hass: HomeAssistant) -> None:
    """With a phase switch, weak sun stops the car, switches to one phase and charges on."""
    _states(hass)
    hass.states.async_set("sensor.grid", "-3000", W)  # 3 kW export
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("binary_sensor.plugged", "on")
    amps = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}
    hass.states.async_set("number.wb_current", "6", amps)
    hass.states.async_set("switch.wb_charge", "on")
    hass.states.async_set("select.wb_phases", "3p", {"options": ["1p", "3p"]})
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_connected": "binary_sensor.plugged", "ev_capacity": 50,
            "ev_current": "number.wb_current", "ev_enable": "switch.wb_charge", "ev_phases": 3,
            "ev_phase_switch": "select.wb_phases"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls: list[tuple[str, str]] = []

    async def record(call):
        calls.append((call.service, call.data.get("option", call.data.get("value", ""))))
        if call.service == "turn_off":
            hass.states.async_set("switch.wb_charge", "off")
        elif call.service == "turn_on":
            hass.states.async_set("switch.wb_charge", "on")
        elif call.service == "select_option":
            hass.states.async_set("select.wb_phases", call.data["option"], {"options": ["1p", "3p"]})
        elif call.service == "set_value":
            hass.states.async_set("number.wb_current", str(call.data["value"]), amps)

    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("select", "select_option"), ("number", "set_value")):
        hass.services.async_register(domain, service, record)
    coordinator = entry.runtime_data
    await coordinator.async_set_own_mode("pv")
    await coordinator.async_refresh()
    assert coordinator.phases_now() == 3
    await coordinator.async_drive_charger()
    assert ("select_option", "1p") not in calls  # not at once: a cloud may pass
    coordinator._charger.down_since -= 1000
    await coordinator.async_drive_charger()
    # Stopped first, then switched; the car drew nothing.
    assert ("turn_off", "") in calls and ("select_option", "1p") in calls
    assert calls.index(("turn_off", "")) < calls.index(("select_option", "1p"))
    assert coordinator.phases_now() == 1 and coordinator.sched["log"][-1]["k"] == "phases"
    assert coordinator.payload()["ev"]["charger"]["phases"] == 1
    # On one phase 3 kW carry 13 A: it starts again after the start delay.
    coordinator._charger.enough_since = None
    await coordinator.async_drive_charger()
    coordinator._charger.enough_since -= 1000
    await coordinator.async_drive_charger()
    assert calls[-1] == ("turn_on", "") and ("set_value", 13) in calls


async def test_the_wallbox_meter_needs_an_energy_unit(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.wb_total", "1234", {ATTR_UNIT_OF_MEASUREMENT: "kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)
    base = {**MAPPING, "ev_power": "sensor.wallbox"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**base, "ev_energy": "sensor.temp"}})
    assert (await admin.receive_json())["result"]["errors"] == {"ev_energy": "invalid_energy_unit"}
    await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**base, "ev_energy": "sensor.wb_total"}})
    assert (await admin.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    assert entry.runtime_data._meter_kwh() == 1234


async def test_departures_from_a_calendar_and_a_line_for_the_display(fixed_time, hass: HomeAssistant) -> None:
    from homeassistant.core import SupportsResponse

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("calendar.car", "off")
    hass.states.async_set("notify.wallbox_display", "unknown")
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_capacity": 50, "ev_calendar": "calendar.car",
            "ev_notify": "notify.wallbox_display"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    asked: list[dict] = []
    sent: list[str] = []

    async def get_events(call):
        asked.append(dict(call.data))
        return {"calendar.car": {"events": [{"start": "2026-12-10T07:15:00+01:00", "end": "2026-12-10T08:00:00+01:00",
                                             "summary": "Messe 85 %"}]}}

    async def send_message(call):
        sent.append(call.data["message"])

    hass.services.async_register("calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("notify", "send_message", send_message)
    coordinator = entry.runtime_data
    await coordinator._async_read_calendar(force=True)
    await coordinator.async_refresh()
    nxt = coordinator.payload()["ev"]["schedule"]["next"]
    assert nxt["source"] == "calendar" and nxt["goal"] == 85 and nxt["title"] == "Messe 85 %"
    assert coordinator.payload()["ev"]["schedule"]["calendar"][0]["title"] == "Messe 85 %"
    # Read again only after a quarter of an hour.
    await coordinator._async_read_calendar()
    assert len(asked) == 1

    # The display gets a line when it changes, not every 30 seconds.
    coordinator.notice_line = lambda: "05:00 85 %"
    await coordinator._async_notify()
    await coordinator._async_notify()
    assert sent == ["05:00 85 %"]


async def test_under_the_price_limit_it_charges_with_a_departure_and_past_the_goal(fixed_time, hass: HomeAssistant) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    plan = {"state": "ok", "next": {"at": "2026-12-11T06:00:00+01:00"},
            "plan": {"feasible": True, "last_end": "2026-12-11T04:00:00+01:00", "slots": [{"mode": "off"}]}}
    coordinator._last_why = "plan"
    coordinator.sched["price_cap"] = None
    assert coordinator._want(plan, False) == {"mode": "off", "why": "plan"}
    price = coordinator.price_eur_kwh()
    coordinator.sched["price_cap"] = price + 0.01
    assert coordinator._want(plan, False) == {"mode": "now", "why": "cheap"}
    assert coordinator._want({"state": "done"}, False) == {"mode": "now", "why": "cheap"}
    # With its own control the wallbox charges on to the car's own limit, not to the goal.
    coordinator.sched["auto"], coordinator._goal, coordinator._last_why = True, 80.0, "cheap"
    assert coordinator._charge_limit() == 100.0
    coordinator._last_why = "plan"
    assert coordinator._charge_limit() == 80.0
    coordinator.sched["price_cap"] = price - 0.01
    assert coordinator._want({"state": "done"}, False) == {"mode": "pv", "why": "done"}
    # "Off" chosen wins over everything.
    coordinator.sched["price_cap"], coordinator.sched["hold"] = price + 0.01, True
    assert coordinator._want(plan, False) == {"mode": "off", "why": "hold"}


async def test_the_raised_car_limit_survives_a_slow_car_a_missing_entity_and_an_unknown_plan(fixed_time, hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.ev_soc", "50", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "on")
    lim = {"min": 50, "max": 100, "step": 10, ATTR_UNIT_OF_MEASUREMENT: "%"}
    hass.states.async_set("number.car_limit", "80", lim)
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.ev_soc", "ev_capacity": 50, "ev_target": 85,
            "ev_connected": "binary_sensor.plugged", "ev_car_limit": "number.car_limit", "ev_car_limit_write": True}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sent: list[float] = []

    async def set_value(call):  # a car that takes it, but shows it only later
        sent.append(call.data["value"])

    hass.services.async_register("number", "set_value", set_value)
    coordinator = entry.runtime_data
    await coordinator.async_care_for_car()
    assert sent == [90]
    hass.states.async_set("number.car_limit", "90", lim)
    # The goal goes up to 100 while the car still shows 90: not a change by hand.
    coordinator.sched["target"] = 100.0
    coordinator.sched["limit_at"] = None
    await coordinator.async_care_for_car()
    assert sent == [90, 100]
    await coordinator.async_care_for_car()
    assert coordinator.sched["restore_limit"] == 80 and coordinator.sched["log"][-1]["k"] == "car_limit"

    # The car's integration reloads: the entity is gone for a moment. Nothing is forgotten.
    hass.states.async_remove("number.car_limit")
    await coordinator.async_care_for_car()
    assert coordinator.sched["restore_limit"] == 80
    hass.states.async_set("number.car_limit", "100", lim)

    # The plan does not know for a moment (automation on, no charge level): the limit stays raised.
    coordinator.sched["auto"] = True
    coordinator._sched_state = "unknown"
    coordinator.sched["target"] = 70.0
    await coordinator.async_care_for_car()
    assert sent == [90, 100] and coordinator.sched["restore_limit"] == 80
    # Unplugged: back.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_care_for_car()
    assert sent == [90, 100, 80] and coordinator.sched["restore_limit"] is None


async def test_phases_that_do_not_switch_are_given_up_for_an_hour(fixed_time, hass: HomeAssistant) -> None:
    from custom_components.home_energy_center.coordinator import PHASE_TRIES

    _states(hass)
    hass.states.async_set("sensor.grid", "-3000", W)
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("binary_sensor.plugged", "on")
    hass.states.async_set("number.wb_current", "6", {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"})
    hass.states.async_set("switch.wb_charge", "off")
    hass.states.async_set("select.wb_phases", "3p", {"options": ["1p", "3p"]})
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_connected": "binary_sensor.plugged", "ev_capacity": 50,
            "ev_current": "number.wb_current", "ev_enable": "switch.wb_charge", "ev_phases": 3,
            "ev_phase_switch": "select.wb_phases"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    from homeassistant.exceptions import HomeAssistantError

    async def broken(call):
        raise HomeAssistantError("wallbox says no")

    hass.services.async_register("select", "select_option", broken)
    for service in ("turn_on", "turn_off"):
        hass.services.async_register("switch", service, lambda call: None)
    hass.services.async_register("number", "set_value", lambda call: None)
    coordinator = entry.runtime_data
    for _ in range(PHASE_TRIES):
        coordinator._charger.down_since = -1e9  # little sun for long enough: one phase
        await coordinator._async_drive_phases(1000.0, "pv", 1500.0, False, 6)
    assert coordinator.sched["log"][-1]["k"] == "phases_failed"
    assert await coordinator._async_drive_phases(1100.0, "now", 1500.0, False, 6) is False


async def test_a_display_that_failed_gets_the_line_again(fixed_time, hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox", "ev_notify": "notify.display"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    from homeassistant.exceptions import HomeAssistantError

    tries: list[str] = []

    async def send(call):
        tries.append(call.data["message"])
        if len(tries) == 1:
            raise HomeAssistantError("display offline")

    hass.services.async_register("notify", "send_message", send)
    coordinator = entry.runtime_data
    coordinator.notice_line = lambda: "05:00 80 %"
    await coordinator._async_notify()
    await coordinator._async_notify()
    await coordinator._async_notify()
    assert tries == ["05:00 80 %", "05:00 80 %"]


async def test_battery_values_from_entities(hass: HomeAssistant) -> None:
    """Capacity, reserve, output limit and efficiency may come from entities; the fixed numbers stay the fallback."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.batt_soc", "50", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("sensor.batt_cap", "3200", {ATTR_UNIT_OF_MEASUREMENT: "Wh"})
    hass.states.async_set("number.batt_min_soc", "7", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("sensor.batt_max_out", "0.8", {ATTR_UNIT_OF_MEASUREMENT: "kW"})
    conf = {**MAPPING, "battery_soc": "sensor.batt_soc", "battery_capacity": 5.0, "battery_reserve": 10,
            "battery_capacity_entity": "sensor.batt_cap", "battery_reserve_entity": "number.batt_min_soc",
            "battery_max_discharge_entity": "sensor.batt_max_out"}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "battery_reserve_entity": "sensor.batt_cap"}) == {"battery_reserve_entity": "invalid_percent_unit"}
    assert validate(hass, {**conf, "battery_capacity_entity": "sensor.house"}) == {"battery_capacity_entity": "invalid_energy_unit"}
    assert validate(hass, {**conf, "battery_efficiency_entity": "sensor.gone"}) == {"battery_efficiency_entity": "entity_not_found"}

    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    resolved = coord.settings()
    assert resolved["battery_capacity"] == 3.2 and resolved["battery_reserve"] == 7 and resolved["battery_max_discharge"] == 800
    assert "battery_efficiency" not in resolved
    bat = coord.payload()["sources"]["battery"]
    assert bat["capacity_kwh"] == 3.2 and bat["reserve"] == 7 and bat["stored_kwh"] == 1.6
    # Unavailable: the fixed number applies again.
    hass.states.async_set("sensor.batt_cap", "unavailable", {ATTR_UNIT_OF_MEASUREMENT: "Wh"})
    assert coord.settings()["battery_capacity"] == 5.0


async def test_car_battery_size_from_an_entity(hass: HomeAssistant) -> None:
    """The car's battery size may come from an entity; the fixed number stays the fallback."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.car_cap", "77000", {ATTR_UNIT_OF_MEASUREMENT: "Wh"})
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_capacity": 60, "ev_capacity_entity": "sensor.car_cap"}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "ev_capacity_entity": "sensor.house"}) == {"ev_capacity_entity": "invalid_energy_unit"}
    assert validate(hass, {**conf, "ev_capacity_entity": "sensor.gone"}) == {"ev_capacity_entity": "entity_not_found"}

    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord.ev_capacity() == 77
    hass.states.async_set("sensor.car_cap", "unavailable", {ATTR_UNIT_OF_MEASUREMENT: "Wh"})
    assert coord.ev_capacity() == 60


async def test_price_feed_in_and_target_fall_back_to_fixed_values(hass: HomeAssistant) -> None:
    """Price and feed-in tariff from entities; while one has no value, the fixed number applies."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.tibber", "0.31", {ATTR_UNIT_OF_MEASUREMENT: "EUR/kWh"})
    hass.states.async_set("input_number.feed", "6.5", {ATTR_UNIT_OF_MEASUREMENT: "ct/kWh"})
    hass.states.async_set("sensor.wallbox", "0", W)
    conf = {**MAPPING, "price_entity": "sensor.tibber", "feed_in_entity": "input_number.feed",
            "ev_power": "sensor.wallbox"}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "feed_in_entity": "sensor.house"}) == {"feed_in_entity": "invalid_price_unit"}

    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord.price_eur_kwh() == 0.31 and coord.feed_in_eur_kwh() == 0.065
    for eid in ("sensor.tibber", "input_number.feed"):
        hass.states.async_set(eid, "unavailable")
    assert coord.price_eur_kwh() == 0.284 and coord.feed_in_eur_kwh() == 0.1454


async def test_settings_cross_checks(hass: HomeAssistant) -> None:
    """Reserve below the upper limit, wallbox minimum below its maximum (without own current control)."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.batt_soc", "90", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    conf = {**MAPPING, "battery_soc": "sensor.batt_soc", "ev_power": "sensor.wallbox"}
    assert validate(hass, {**conf, "battery_reserve": 10, "battery_soc_limit": 90}) == {}
    assert validate(hass, {**conf, "battery_reserve": 60, "battery_soc_limit": 50}) == {"battery_soc_limit": "below_reserve"}
    assert validate(hass, {**conf, "ev_max_kw": 3, "ev_min_pv_kw": 5}) == {"ev_min_pv_kw": "above_max"}
    assert validate(hass, {**conf, "ev_max_kw": 11, "ev_min_pv_kw": 1.4}) == {}


async def test_current_range_solar_settings_and_plug_choice(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    """The current range narrows the wallbox, kW follow from it; sun share, battery help and the plug-in choice."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.batt_soc", "90", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("binary_sensor.plugged", "off")
    hass.states.async_set("number.wb_current", "6", {"min": 6, "max": 32, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"})
    hass.states.async_set("switch.wb_enable", "off")
    conf = {**MAPPING, "battery_soc": "sensor.batt_soc", "ev_power": "sensor.wallbox", "ev_connected": "binary_sensor.plugged",
            "ev_current": "number.wb_current", "ev_enable": "switch.wb_enable", "ev_phases": 3, "ev_max_current": 16}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "ev_min_current": 20}) == {"ev_max_current": "below_min"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord.amp_range() == (6, 16)
    assert coord.ev_max_kw() == 11.04 and coord.ev_min_pv_kw() == 4.14
    ev = coord.payload()["ev"]
    assert ev["max_kw"] == 11.04 and ev["min_pv_kw"] == 4.14

    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "home_energy_center/ev_schedule", "pv_share": 75, "bat_help": 80, "on_plug": "now"})
    assert (await ws.receive_json())["success"]
    settings = coord.payload()["ev"]["schedule"]["settings"]
    assert settings["pv_share"] == 75 and settings["bat_help"] == 80 and settings["on_plug"] == "now"
    assert coord.ev_min_pv_kw() == 3.1 and coord.battery_helps()
    hass.states.async_set("sensor.batt_soc", "70", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await coord.async_refresh()
    assert not coord.battery_helps()

    # Plugging in starts with the choice set for it, once the automation is in charge.
    await ws.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart"})
    assert (await ws.receive_json())["success"]
    assert coord.choice() == "smart"
    hass.states.async_set("binary_sensor.plugged", "on")
    await coord.async_refresh()
    assert coord.choice() == "now"
    assert any(e["k"] == "plug_choice" and e["to"] == "now" for e in coord.sched["log"])


async def test_plug_from_status_sensor_and_wallbox_enable_state(hass):
    """Plugged in from the wallbox status; behind a helper the wallbox's own enable state counts."""
    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.keba_status", "C")
    hass.states.async_set("number.keba_current", "6", {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"})
    hass.states.async_set("input_boolean.keba_freigabe", "on")
    hass.states.async_set("binary_sensor.keba_enable_user", "off")
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_capacity": 50, "ev_connected": "sensor.keba_status",
            "ev_current": "number.keba_current", "ev_enable": "input_boolean.keba_freigabe",
            "ev_enabled_state": "binary_sensor.keba_enable_user"}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "ev_enabled_state": "binary_sensor.missing"}) == {"ev_enabled_state": "entity_not_found"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert "binary_sensor.keba_enable_user" in coordinator.tracked_entities

    assert coordinator.ev_connected() is True
    for state, want in (("A", False), ("B", True), ("F", None), ("unavailable", None)):
        hass.states.async_set("sensor.keba_status", state)
        assert coordinator.ev_connected() is want, state

    # The helper says on, the wallbox says it is locked: the wallbox wins.
    assert coordinator._charger_is_on() is False
    hass.states.async_set("binary_sensor.keba_enable_user", "on")
    assert coordinator._charger_is_on() is True
    # Unreadable: back to what the Energy Center sent last.
    hass.states.async_set("binary_sensor.keba_enable_user", "unavailable")
    coordinator._charger_on = None
    assert coordinator._charger_is_on() is None


async def test_target_from_the_setup_becomes_the_own_target_once(hass: HomeAssistant) -> None:
    """The settings no longer hold the target level: one set there moves to the Energy Center's own."""
    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "ev_power": "sensor.wallbox", "ev_target": 90})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.sched["target"] == 90 and coordinator.ev_target() == 90
    # The setup's value no longer matters once the own target is set.
    coordinator.conf["ev_target"] = 80
    assert coordinator.ev_target() == 90


async def _own_wallbox(hass: HomeAssistant, **extra):
    """Own control with a switch, the car plugged in and charging; returns (entry, calls)."""
    _states(hass)
    hass.states.async_set("sensor.wallbox", "11000", W)
    hass.states.async_set("binary_sensor.plugged", "on")
    amps = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}
    hass.states.async_set("number.wb_current", "16", amps)
    hass.states.async_set("switch.wb_charge", "on")
    calls: list[tuple[str, object]] = []

    async def record(call):
        calls.append((call.service, call.data.get("value", call.data.get("variables"))))
        if call.service in ("turn_on", "turn_off") and call.domain == "switch":
            hass.states.async_set("switch.wb_charge", "on" if call.service == "turn_on" else "off")
        elif call.service == "set_value":
            hass.states.async_set("number.wb_current", str(call.data["value"]), amps)

    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_connected": "binary_sensor.plugged", "ev_capacity": 50,
            "ev_current": "number.wb_current", "ev_enable": "switch.wb_charge", "ev_phases": 3, **extra}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # After the setup, which loads the real switch and number platforms with their own services.
    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("number", "set_value"), ("script", "turn_on")):
        hass.services.async_register(domain, service, record)
    return entry, calls


async def test_a_reload_leaves_the_wallbox_and_disabling_stops_it(fixed_time, hass: HomeAssistant) -> None:
    entry, calls = await _own_wallbox(hass)
    await entry.runtime_data.async_set_own_mode("pv")
    calls.clear()
    # Saving the settings reloads the entry: the charge goes on without a pause.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert ("turn_off", None) not in calls
    coordinator = entry.runtime_data
    await hass.config_entries.async_set_disabled_by(entry.entry_id, config_entries.ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert ("turn_off", None) in calls and hass.states.get("switch.wb_charge").state == "off"
    log = coordinator.sched["log"][-1]
    assert log["k"] == "let_go" and log["why"] == "disabled" and log["to"] == "stop"


async def test_home_assistant_stops_by_the_charge_mode(fixed_time, hass: HomeAssistant) -> None:
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    entry, calls = await _own_wallbox(hass)
    coordinator = entry.runtime_data
    await coordinator.async_set_own_mode("now")
    calls.clear()
    # "Now" goes on as it is.
    await coordinator.async_let_go("ha_stop")
    assert calls == [] and coordinator.sched["log"][-1]["to"] == "keep"
    # Smallest current chosen: the stop event sets it.
    coordinator._let_go = coordinator.closing = False
    coordinator.conf["ev_on_stop"] = "min"
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert calls == [("set_value", 6)] and coordinator.sched["log"][-1]["why"] == "ha_stop"
    # Only once.
    await coordinator.async_let_go("removed", unloaded=True)
    assert calls == [("set_value", 6)]


async def test_removing_the_energy_center_stops_the_wallbox_but_not_a_foreign_one(fixed_time, hass: HomeAssistant) -> None:
    entry, calls = await _own_wallbox(hass)
    await entry.runtime_data.async_set_own_mode("pv")
    calls.clear()
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert ("turn_off", None) in calls
    entry2, calls2 = await _own_wallbox(hass)
    entry2.runtime_data.sched["foreign"] = {"what": "switch", "at": "2026-12-09T18:00:00+00:00"}
    calls2.clear()
    assert await hass.config_entries.async_remove(entry2.entry_id)
    await hass.async_block_till_done()
    assert ("turn_off", None) not in calls2


async def test_failsafe_of_the_wallbox_with_a_heartbeat(fixed_time, hass: HomeAssistant) -> None:
    entry, calls = await _own_wallbox(hass, ev_failsafe="script.wb_failsafe")
    coordinator = entry.runtime_data
    await coordinator.async_set_own_mode("minpv")
    assert ("turn_on", {"timeout": 120, "current": 6}) in calls
    # "Now" goes on as it is: no fallback.
    await coordinator.async_set_own_mode("now")
    assert calls[-1] == ("turn_on", {"timeout": 0, "current": 0}) or ("turn_on", {"timeout": 0, "current": 0}) in calls
    await coordinator.async_set_own_mode("minpv")
    calls.clear()
    await coordinator.async_drive_charger()
    assert not [c for c in calls if c[0] == "set_value"]  # just sent: no heartbeat yet
    coordinator._beat -= 100
    await coordinator.async_drive_charger()
    assert [c for c in calls if c[0] == "set_value"]  # the same current again
    # Someone else drives it: the Energy Center's failsafe goes off.
    coordinator.sched["foreign"] = {"what": "switch", "at": "2026-12-09T18:00:00+00:00"}
    calls.clear()
    await coordinator.async_drive_charger()
    assert calls == [("turn_on", {"timeout": 0, "current": 0})]


async def test_after_a_start_a_charge_is_not_stopped_before_the_plan_is_known(fixed_time, hass: HomeAssistant) -> None:
    entry, calls = await _own_wallbox(hass)
    hass.states.async_set("sensor.car_soc", "90", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    coordinator = entry.runtime_data
    coordinator.conf["ev_soc"] = "sensor.car_soc"
    coordinator.sched["mode"] = "now"
    coordinator.sched["auto"] = True
    coordinator._sched_ran = False
    coordinator._ha_starting = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    coordinator._sched_ran = False  # as right after a start, before the scheduler has run
    calls.clear()
    # Over the target of 80 %, but the plan's goal (memory only) may be higher: it waits.
    await coordinator.async_drive_charger()
    assert ("turn_off", None) not in calls
    assert coordinator.sched["log"][-1] == {**coordinator.sched["log"][-1], "k": "restart", "on": True, "amps": 16.0}
    coordinator._sched_ran = True
    await coordinator.async_drive_charger()
    assert ("turn_off", None) in calls


async def test_now_for_an_amount_ends_once_it_went_in(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart"})
    assert (await admin.receive_json())["success"]
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "choice": "now", "by_amount": True, "amount_kwh": 5})
    assert (await admin.receive_json())["success"]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    start = coordinator.sched["amount_from"]
    assert start is not None and coordinator.payload()["ev"]["amount"] == {"kwh": 5.0, "done": 0.0}
    assert coordinator.payload()["ev"]["schedule"]["settings"]["by_amount"] is True
    coordinator._plug.kwh = start + 3
    await coordinator.async_refresh()
    assert coordinator.choice() == "now" and coordinator.payload()["ev"]["amount"]["done"] == 3.0
    # The amount went in: "now" ends and the choice before comes back; the amount stays for next time.
    coordinator._plug.kwh = start + 5
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.choice() == "smart" and coordinator.payload()["ev"]["amount"] is None
    assert {"k": "now_end", "why": "amount"}.items() <= next(e for e in reversed(coordinator.sched["log"]) if e["k"] == "now_end").items()
    assert coordinator.sched["by_amount"] is True and coordinator.sched["amount_kwh"] == 5
    # Unplugged: the count since plugging in starts again.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    assert coordinator.plug_kwh() == 0


async def test_now_with_a_fixed_current(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, calls = await _own_wallbox(hass)
    coordinator = entry.runtime_data
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "now", "speed": "fixed", "amps": 10})
    assert (await admin.receive_json())["success"]
    await coordinator.async_drive_charger()
    await hass.async_block_till_done()
    assert ("set_value", 10) in calls and hass.states.get("number.wb_current").state == "10"
    assert coordinator.now_kw() == 6.9
    ev = coordinator.payload()["ev"]
    assert ev["charger"]["range"] == [6, 16] and ev["schedule"]["settings"]["amps"] == 10
    # Out of the wallbox's range: at most its highest current.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "amps": 32})
    assert (await admin.receive_json())["success"]
    assert coordinator.fixed_amps() == 16
    # Smart does not take the fixed current.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "choice": "smart"})
    assert (await admin.receive_json())["success"]
    assert coordinator.fixed_amps() is None


async def test_a_departure_with_a_goal_in_kwh(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart",
                                   "week": [{"t": ready_by, "goal": 15, "unit": "kWh"}] * 7})
    assert (await admin.receive_json())["success"]
    coordinator._plug.kwh = 5.0
    await coordinator.async_refresh()
    sc = coordinator.payload()["ev"]["schedule"]
    # 10 kWh still to go on top of 49 % of 94.9 kWh, 90 % of it in the battery.
    assert sc["next"]["unit"] == "kWh" and sc["next"]["left_kwh"] == 10.0 and sc["next"]["soc"] == 58
    assert sc["state"] == "ok" and round(sc["plan"]["need_kwh"], 1) == 10.0
    # Without a charge level: planned with the amount itself.
    hass.states.async_set("sensor.ev_soc", "unknown")
    await coordinator.async_refresh()
    sc = coordinator.payload()["ev"]["schedule"]
    assert sc["next"]["soc"] is None and sc["state"] == "ok" and round(sc["plan"]["need_kwh"], 1) == 10.0
    coordinator._plug.kwh = 15.0
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["schedule"]["state"] == "done"


async def test_without_a_charge_level_a_goal_becomes_an_amount(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart", "blind_kwh": 12,
                                   "week": [{"t": ready_by, "goal": 80, "unit": "%"}] * 7})
    assert (await admin.receive_json())["success"]
    hass.states.async_set("sensor.ev_soc", "unknown")
    coordinator._plug.kwh = 2.0
    await coordinator.async_refresh()
    sc = coordinator.payload()["ev"]["schedule"]
    # 80 % means nothing without a level: the amount set for this case, from plugging in.
    assert sc["next"]["blind"] is True and sc["next"]["goal_kwh"] == 12.0 and sc["next"]["left_kwh"] == 10.0
    assert sc["state"] == "ok" and round(sc["plan"]["need_kwh"], 1) == 10.0
    # A goal in km needs only the consumption.
    cons = coordinator.ev_consumption()
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "week": [{"t": ready_by, "goal": 100, "unit": "km"}] * 7})
    assert (await admin.receive_json())["success"]
    sc = coordinator.payload()["ev"]["schedule"]
    # From the wallbox: what the battery needs plus the losses.
    assert sc["next"]["goal_kwh"] == round(cons / 0.9, 2) and sc["state"] == "ok"
    coordinator._plug.kwh = cons / 0.9 + 0.1
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["schedule"]["state"] == "done"


async def test_another_car_ignores_the_own_level_until_unplugged(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart",
                                   "week": [{"t": ready_by, "goal": 80, "unit": "%"}] * 7})
    assert (await admin.receive_json())["success"]
    assert coordinator.payload()["ev"]["soc"] is not None
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "other_car": True})
    assert (await admin.receive_json())["success"]
    ev = coordinator.payload()["ev"]
    assert ev["soc"] is None and ev["soc_info"] is None
    assert ev["schedule"]["settings"]["other_car"] is True and ev["schedule"]["next"]["blind"] is True
    assert {"k": "other_car", "on": True}.items() <= coordinator.sched["log"][-1].items()
    # Unplugged: the next car is the own one again.
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.sched["other_car"] is False
    assert any(e["k"] == "other_car" and e["on"] is False for e in coordinator.sched["log"])
    assert coordinator.payload()["ev"]["soc"] is not None


async def test_a_cold_departure_needs_more_per_km(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from datetime import timedelta

    from homeassistant.core import SupportsResponse
    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    base = coordinator.ev_consumption()
    hass.states.async_set("weather.home", "cloudy", {"temperature": 10, "temperature_unit": "°C"})
    coordinator.conf["ev_weather"] = "weather.home"
    # The forecast: -10 °C at every hour of the next day.
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)

    async def forecasts(call):
        return {"weather.home": {"forecast": [{"datetime": (t0 + timedelta(hours=i)).isoformat(), "temperature": -10} for i in range(48)]}}

    hass.services.async_register("weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY)
    await coordinator._async_read_weather()
    # A sensor of the house's own says what it is now, the weather still what is ahead.
    hass.states.async_set("sensor.outside", "50", {ATTR_UNIT_OF_MEASUREMENT: "°F"})
    coordinator.conf["outdoor_temp"] = "sensor.outside"
    assert coordinator.temp_at() == 10.0 and coordinator.temp_at(t0 + timedelta(hours=12)) == -10.0
    hass.states.async_set("sensor.outside", "41", {ATTR_UNIT_OF_MEASUREMENT: "°F"})
    assert coordinator.temp_at() == 5.0
    hass.states.async_set("sensor.outside", "unavailable")
    assert coordinator.temp_at() == 10.0
    del coordinator.conf["outdoor_temp"]
    # Now it is 10 °C (from the forecast too, it is the nearest hour), at the departure -10 °C.
    assert coordinator.cold_info(t0 + timedelta(hours=12)) == {"temp": -10.0, "base": base, "cons": round(base * 1.45, 1), "pct": 45}
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart",
                                   "week": [{"t": ready_by, "goal": 200, "unit": "km"}] * 7})
    assert (await admin.receive_json())["success"]
    nx = coordinator.payload()["ev"]["schedule"]["next"]
    assert nx["cold"]["pct"] == 45
    # 200 km at 1.45 times the consumption, of 94.9 kWh.
    assert nx["soc"] == round(200 * base * 1.45 / 100 / 94.9 * 100)
    # A consumption from the car's sensor has the cold in it already.
    hass.states.async_set("sensor.car_cons", "18", {ATTR_UNIT_OF_MEASUREMENT: "kWh/100km"})
    coordinator.conf["ev_consumption_entity"] = "sensor.car_cons"
    assert coordinator.ev_consumption(t0 + timedelta(hours=12)) == 18
    coordinator.conf["ev_cold_sensor"] = True
    assert coordinator.ev_consumption(t0 + timedelta(hours=12)) == round(18 * 1.45, 1)


async def test_a_goal_without_level_in_km_and_a_hint_for_another_car(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "auto": True, "choice": "smart", "blind_unit": "km", "blind_km": 150,
                                   "week": [{"t": ready_by, "goal": 80, "unit": "%"}] * 7})
    assert (await admin.receive_json())["success"]
    hass.states.async_set("sensor.ev_soc", "unknown")
    await coordinator.async_refresh()
    nx = coordinator.payload()["ev"]["schedule"]["next"]
    assert nx["blind"] is True and nx["goal_kwh"] == round(150 * coordinator.ev_consumption() / 100 / 0.9, 2)
    # Plugged in at 49 %; 5 kWh later a fresh reading still says 49 %: maybe another car.
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await coordinator.async_refresh()
    coordinator._plug_soc = 49.0
    coordinator._plug.kwh = 5.0
    coordinator._plugged_at = dt_util.utcnow() - timedelta(minutes=10)
    assert coordinator.other_hint() is None  # no reading yet 20 minutes after plugging in
    coordinator._plugged_at = dt_util.utcnow() - timedelta(hours=1)
    coordinator._soc_reading = coordinator._soc_reading.__class__(49.0, dt_util.utcnow(), "sensor.ev_soc")
    assert coordinator.other_hint() == "soc"
    # The level rose as it should: no hint.
    coordinator._soc_reading = coordinator._soc_reading.__class__(53.0, dt_util.utcnow(), "sensor.ev_soc")
    assert coordinator.other_hint() is None

    # The car's own plug sensor: not plugged in, reported well after the wallbox saw the plug.
    coordinator.conf["ev_car_plugged"] = "binary_sensor.car_plug"
    hass.states.async_set("binary_sensor.car_plug", "off")
    coordinator._plugged_at = dt_util.utcnow() - timedelta(minutes=5)
    assert coordinator.other_hint() is None  # the car may not have reported the plug yet
    coordinator._plugged_at = dt_util.utcnow() - timedelta(minutes=30)
    assert coordinator.other_hint() == "plug"
    hass.states.async_set("binary_sensor.car_plug", "on")
    assert coordinator.other_hint() is None
    # The wallbox is the one that counts; without its value the car stands in only for "not plugged in".
    hass.states.async_set("binary_sensor.plugged", "unavailable")
    assert coordinator.ev_connected() is None
    hass.states.async_set("binary_sensor.car_plug", "off")
    assert coordinator.ev_connected() is False
    del coordinator.conf["ev_connected"]
    hass.states.async_set("binary_sensor.car_plug", "on")
    assert coordinator.ev_connected() is True


def test_a_session_of_another_car_has_no_km_of_the_own() -> None:
    from datetime import datetime, timedelta, timezone

    from custom_components.home_energy_center.sessions import SessionTracker, months

    tz = timezone.utc
    t = datetime(2026, 12, 1, 10, tzinfo=tz)
    tr = SessionTracker()
    tr.observe(t, 10000, (0, 0, 1), 0.3, None, True)
    tr.current["other"] = True
    tr.observe(t + timedelta(minutes=12), 0, (0, 0, 1), 0.3, None, True)
    done = tr.observe(t + timedelta(minutes=13), 0, (0, 0, 1), 0.3, None, False)
    assert done["other"] is True and done["kwh"] == 2.0
    m = months(tr.sessions, tz, 20.0, n=1, now=t)[0]
    assert m["kwh"] == 2.0 and m["other_kwh"] == 2.0 and m["km"] is None


async def test_charging_losses_set_by_hand_or_learned(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, coordinator, calls, ready_by = await _setup_car(hass)
    ev = coordinator.payload()["ev"]
    assert ev["eff"]["eta"] == 0.9 and ev["eff"]["n"] == 0 and ev["eff"]["fixed"] is None
    # Learned: three samples on three phases.
    coordinator.sched["eff"] = [{"eta": 0.94, "ph": 3}, {"eta": 0.95, "ph": 3}, {"eta": 0.96, "ph": 3}]
    coordinator._eff = None
    assert coordinator.eta() == 0.95
    await coordinator.async_refresh()
    assert coordinator.payload()["ev"]["eff"]["by"]["3"] == {"eta": 0.95, "n": 3, "own": True}
    # By hand: 15 % loss.
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "loss_fixed": 15})
    assert (await admin.receive_json())["success"]
    assert coordinator.eta() == 0.85 and coordinator.payload()["ev"]["plan"]["need_kwh"] == round((80 - 49) / 100 * 94.9 / 0.85, 1)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "loss_fixed": None})
    assert (await admin.receive_json())["success"]
    assert coordinator.eta() == 0.95


async def test_dry_run_switches_nothing_and_logs_what_it_would_do(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry, calls = await _own_wallbox(hass, ev_failsafe="script.wb_failsafe", ev_car_limit="number.car_limit", ev_car_limit_write=True)
    hass.states.async_set("number.car_limit", "50", {"min": 50, "max": 100, "step": 10})
    coordinator = entry.runtime_data
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "dry_run": True})
    assert (await admin.receive_json())["success"]
    assert coordinator.dry and coordinator.sched["log"][-1]["k"] == "dry_on"
    calls.clear()
    # "Off": the Energy Center would stop the charge, the wallbox (evcc) goes on charging.
    await coordinator.async_set_own_mode("off")
    await coordinator.async_drive_charger()
    await coordinator.async_care_for_car()
    assert calls == []
    assert hass.states.get("switch.wb_charge").state == "on"
    dry = [e for e in coordinator.sched["log"] if e["k"] == "dry_switch"]
    assert dry[-1]["on"] is False and dry[-1]["real"] is True
    coordinator._log("resume")  # the plan's own entries are marked as decided in the dry run
    assert coordinator.sched["log"][-1]["dry"] is True
    # Two runs a minute apart: a minute in which it disagreed with the wallbox.
    coordinator._dry_t -= 60
    await coordinator.async_drive_charger()
    await coordinator.async_refresh()
    d = coordinator.payload()["ev"]["charger"]["dry"]
    assert d["want"]["on"] is False and d["real"]["on"] is True and d["diff_s"] >= 60 and d["same_s"] == 0
    # Not even when Home Assistant stops.
    await coordinator.async_let_go("ha_stop")
    assert calls == [] and coordinator.sched["log"][-1]["k"] != "let_go"
    coordinator._let_go = coordinator.closing = False
    # Ended: the Energy Center drives the wallbox again and stops it.
    await admin.send_json_auto_id({"type": "home_energy_center/ev_schedule", "dry_run": False})
    assert (await admin.receive_json())["success"]
    await coordinator.async_drive_charger()
    assert ("turn_off", None) in calls and hass.states.get("switch.wb_charge").state == "off"
    assert any(e["k"] == "dry_off" for e in coordinator.sched["log"])


async def test_charging_history_of_a_period(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.sessions.sessions.append({
        "start": "2026-12-08T22:00:00+00:00", "end": "2026-12-09T02:00:00+00:00",
        "kwh": 20.0, "pv_kwh": 0.0, "bat_kwh": 5.0, "grid_kwh": 15.0, "cost_eur": 4.5,
    })
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/sessions_period", "unit": "week"})
    res = (await client.receive_json())["result"]
    assert res["unit"] == "week" and res["car"] == "own" and len(res["bars"]) == 7
    assert res["total"]["kwh"] == 20 and res["total"]["pv_share"] == 0.25 and res["total"]["km"] > 0
    assert len(res["sessions"]) == 1
    await client.send_json_auto_id({"type": "home_energy_center/sessions_period", "unit": "month", "offset": 1})
    assert not (await client.receive_json())["success"]


async def test_consumption_learned_from_the_own_drives(fixed_time, hass: HomeAssistant) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.home_energy_center.carstate import Reading

    entry, coordinator, calls, ready_by = await _setup_car(hass)
    km = {ATTR_UNIT_OF_MEASUREMENT: "km"}
    coordinator.conf["ev_odometer"] = "sensor.odo"
    hass.states.async_set("sensor.odo", "10000", km)
    now = dt_util.utcnow()
    # Unplugged right after a reading: it leaves with 80 % at 10 000 km.
    coordinator._soc_reading = Reading(80, now, "sensor.car_soc")
    coordinator.inputs.ev_soc = 80
    coordinator._car_left()
    assert coordinator.sched["left"]["soc"] == 80 and coordinator.sched["left"]["km"] == 10000
    # Back after 150 km and plugged in; the car's first reading since: 52 %.
    hass.states.async_set("sensor.odo", "10150", km)
    coordinator._plugged_at, coordinator._back = now, True
    coordinator._learn_consumption()  # no reading since plugging in yet: waits
    assert coordinator._back and coordinator.sched["left"]
    coordinator._soc_reading = Reading(52, now + timedelta(minutes=1), "sensor.car_soc")
    coordinator._learn_consumption()
    s = coordinator.sched["cons"][-1]
    assert coordinator.drives == [s]  # kept for the car check too
    assert s["km"] == 150 and s["per100"] == round(28 / 100 * 94.9 / 150 * 100, 1)
    assert coordinator.sched["left"] is None and not coordinator._back
    # Three drives: the learned value replaces the fixed number.
    coordinator.sched["cons"] = [{"base": 16.0}, {"base": 17.0}, {"base": 30.0}]
    coordinator._cons = None
    if coordinator._consumption_read() is None:
        assert coordinator.ev_consumption_base() == 17.0
        assert coordinator.cons_info() == {"learned": 17.0, "n": 3, "from": "learned", "odometer": True, "cold": False}
    # Another car this time: nothing is remembered on unplugging.
    coordinator._plug_other = True
    coordinator._car_left()
    assert coordinator.sched["left"] is None


async def test_the_loss_of_a_charge_is_kept_with_it(fixed_time, hass: HomeAssistant) -> None:
    from custom_components.home_energy_center.sessions import SessionTracker

    t = SessionTracker()
    t.current = {"start": "2026-12-09T22:00:00+00:00", "kwh": 20.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 20.0,
                 "cost_eur": 5.0, "minutes": 120, "eta_kwh": 20.0, "eta_w": 0.88 * 12 + 0.92 * 8}
    assert t._finish()["loss"] == 10


async def test_balcony_battery_dry_run(fixed_time, hass: HomeAssistant) -> None:
    """With its own modules mapped, the Energy Center works out what the bank should give the house and sends nothing."""
    import time
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.home_energy_center.config_flow import validate

    _states(hass)
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("number.bank_load", "0", {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set("sensor.bank_fc", "1.2", {ATTR_UNIT_OF_MEASUREMENT: "kWh"})
    conf = {**NO_BATTERY, "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out", "balcony_invert": False,
            "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_reserve": 7,
            "balcony_pv": "sensor.bank_pv", "balcony_output": "number.bank_load"}
    assert validate(hass, conf) == {}
    assert validate(hass, {**conf, "pv_power": ["sensor.roof", "sensor.bank_pv"]}) == {"balcony_pv": "in_pv_list"}
    assert validate(hass, {**conf, "balcony_forecast": "sensor.bank_fc"}) == {"balcony_forecast": "no_forecast_entry"}
    assert validate(hass, {**conf, "balcony_output": "sensor.temp"}) == {"balcony_output": "invalid_unit"}

    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    calls = []
    hass.services.async_register("number", "set_value", lambda call: calls.append(call))
    assert coord.bank_out_max() == 800

    # The house exports (grid 1.95 kW import in _states: set to export) and no forecast: charge all the sun.
    hass.states.async_set("sensor.grid", "-1.5", KW)
    await hass.async_block_till_done()
    await coord.async_bank_tick()
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert bank["dry"] and bank["missing"] == [] and bank["plan"] is None
    assert (bank["want_w"], bank["why"]) == (0, "charge")

    # Its modules show as a source of their own, and what they put into it counts as charging.
    data = coord.payload()
    own = data["sources"]["pv"][-1]
    assert (own["id"], own["own"], own["sym"]) == ("sensor.bank_pv", True, "balcony")
    assert data["snapshot"]["battery_charge"] == data["snapshot"]["bank_dc"] == own["w"] > 0
    assert data["surplus_w"] == max(0, data["snapshot"]["pv_total"] - own["w"] - data["snapshot"]["house"])

    # A sunny forecast with a peak above 800 W: the morning goes to the house, room is kept.
    now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    coord._bank_fc = {now + timedelta(hours=i): wh for i, wh in enumerate([500, 900, 950, 900, 700, 600, 500, 300])}
    coord._bank_fc_read = time.monotonic()
    coord.conf["balcony_forecast"] = "sensor.bank_fc"  # read just now: not read again
    hass.states.async_set("sensor.bank_soc", "60", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    await hass.async_block_till_done()
    await coord.async_bank_tick()
    # The battery is not to be used by day: it charges first, peak or not.
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert (bank["want_w"], bank["why"]) == (0, "charge")
    assert not bank["plan"]["held"] and bank["plan"]["full_at"] == bank["plan"]["naive_full_at"]
    await coord.async_set_bank({"day": True})
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert bank["why"] == "hold" and bank["want_w"] > 0
    assert bank["plan"]["held"] and bank["plan"]["clip_kwh"] == 0 and bank["plan"]["naive_clip_kwh"] > 0
    # The house takes power from the grid: charging has priority by day, unless the battery may be used then.
    hass.states.async_set("sensor.grid", "0.7", KW)
    await coord.async_refresh()
    await coord.async_bank_tick()
    assert coord.payload()["sources"]["balcony"]["bank"]["why"] == "direct"
    await coord.async_set_bank({"day": False})
    await coord.async_refresh()
    await coord.async_bank_tick()
    assert coord.payload()["sources"]["balcony"]["bank"]["why"] == "charge"
    await coord.async_set_bank({"day": True})
    await coord.async_refresh()  # past the refresh cooldown
    await coord.async_bank_tick()
    assert coord.payload()["sources"]["balcony"]["bank"]["why"] == "direct"
    await hass.async_block_till_done()
    assert calls == []  # dry run: nothing goes to the bank


async def test_balcony_sun_entity(fixed_time, hass: HomeAssistant) -> None:
    """The sun is down by sun.sun, or by the chosen sun entity; an elevation sensor counts below 0 degrees."""
    _states(hass)
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    conf = {**NO_BATTERY, "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out", "balcony_invert": False,
            "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_pv": "sensor.bank_pv"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord._sun_down() is False  # no sun entity: up
    hass.states.async_set("sun.sun", "below_horizon")
    assert coord._sun_down() is True
    hass.states.async_set("sun.sun", "above_horizon")
    assert coord._sun_down() is False
    coord.conf["balcony_sun"] = "sensor.sun_elevation"
    hass.states.async_set("sensor.sun_elevation", "12.5", {ATTR_UNIT_OF_MEASUREMENT: "\u00b0"})
    assert coord._sun_down() is False
    hass.states.async_set("sensor.sun_elevation", "-3.2", {ATTR_UNIT_OF_MEASUREMENT: "\u00b0"})
    assert coord._sun_down() is True
    hass.states.async_set("sensor.sun_elevation", "unavailable")
    assert coord._sun_down() is False


async def test_balcony_battery_takes_the_mode_while_the_output_reads_unknown(fixed_time, hass: HomeAssistant) -> None:
    """Outside manual mode the Anker Solarbank reports its output setpoint as unknown: the control still
    sets the mode (after a restart it was left in smartmeter and must take it back), the output follows."""
    from pytest_homeassistant_custom_component.common import async_mock_service

    _states(hass)
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("number.bank_load", "unknown", {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    conf = {**NO_BATTERY, "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out", "balcony_invert": False,
            "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_reserve": 7,
            "balcony_pv": "sensor.bank_pv", "balcony_output": "number.bank_load", "balcony_mode": "select.bank_mode"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    numbers = async_mock_service(hass, "number", "set_value")
    selects = async_mock_service(hass, "select", "select_option")
    await coord.async_set_bank({"on": True})
    await hass.async_block_till_done()
    assert [c.data["option"] for c in selects] == ["manual"]
    assert numbers == [] and not coord.sched.get("bank_foreign")
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    hass.states.async_set("number.bank_load", "0", {**W, "min": 0, "max": 800, "step": 10})
    await hass.async_block_till_done()
    await coord.async_bank_tick()
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert not bank["dry"]
    # Handed back to smartmeter while a roof system is mapped: the bank's own meter may read the house, so a warning.
    assert bank["leave"] == "smartmeter" and bank["leave_meter"]
    await coord.async_set_bank({"fallback": "keep"})
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert bank["leave"] is None and not bank["leave_meter"]
    coord.conf["pv_power"] = []
    await coord.async_set_bank({"fallback": None})
    assert not coord.payload()["sources"]["balcony"]["bank"]["leave_meter"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_balcony_battery_control(fixed_time, hass: HomeAssistant) -> None:
    """Switched on, the Energy Center sets the mode and the output; a change from outside makes it keep out;
    switched off, it leaves the bank in the mode it had before."""
    import time

    from pytest_homeassistant_custom_component.common import async_mock_service

    _states(hass)
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("number.bank_load", "0", {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    conf = {**NO_BATTERY, "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out", "balcony_invert": False,
            "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_reserve": 7,
            "balcony_pv": "sensor.bank_pv", "balcony_output": "number.bank_load", "balcony_mode": "select.bank_mode"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    numbers = async_mock_service(hass, "number", "set_value")
    selects = async_mock_service(hass, "select", "select_option")
    assert coord.bank_can_control() and coord.bank_options() == ("manual", ["manual", "smartmeter"])
    assert hass.states.get("switch.home_energy_center_balcony_battery_automation").state == "off"

    # The house takes 700 W from the grid while the sun gives 500 W: switched on, mode to manual, output set.
    hass.states.async_set("sensor.grid", "0.7", KW)
    await coord.async_refresh()
    await coord.async_set_bank({"on": True, "day": True})
    await hass.async_block_till_done()
    assert coord.sched["bank_on"] and coord.sched["bank_prior"] == "smartmeter"
    assert [c.data["option"] for c in selects] == ["manual"]
    assert numbers == []  # the bank has not reported the mode yet
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    await hass.async_block_till_done()
    await coord.async_bank_tick()
    assert [c.data["value"] for c in numbers] == [700]
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert not bank["dry"] and bank["why"] == "direct" and bank["sent_w"] == 700 and bank["leave"] == "smartmeter"

    # The bank follows; the next tick within the gap sends nothing.
    hass.states.async_set("number.bank_load", "700", {**W, "min": 0, "max": 800, "step": 10})
    await hass.async_block_till_done()
    await coord.async_bank_tick()
    assert len(numbers) == 1 and len(selects) == 1

    # The house now exports: the output goes down once the gap is over (the sun charges again).
    hass.states.async_set("sensor.grid", "-1.0", KW)
    await coord.async_refresh()
    coord._bank_step.at = time.monotonic() - 61
    await coord.async_bank_tick()
    assert numbers[-1].data["value"] < 700

    # Someone switches the mode back to smartmeter: the Energy Center keeps out and says so.
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    await hass.async_block_till_done()
    sent = len(numbers)
    await coord.async_bank_tick()
    assert coord.sched["bank_foreign"]["what"] == "mode"
    bank = coord.payload()["sources"]["balcony"]["bank"]
    assert bank["dry"] and bank["foreign"]
    await coord.async_bank_tick()
    assert len(numbers) == sent and len(selects) == 1
    assert any(e["id"] == "bank_foreign" for e in coord.events.items)
    # ... and leaves a note in the repairs, naming the mode select.
    from homeassistant.helpers import issue_registry as ir

    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"{entry.entry_id}_bank_foreign")
    assert issue is not None and issue.translation_placeholders == {"entity": coord.name_of("select.bank_mode")}

    # Taken over again: manual once more, the note is gone; switched off: back to smartmeter.
    await coord.async_set_bank({"take_over": True})
    await hass.async_block_till_done()
    assert coord.sched["bank_foreign"] is None and selects[-1].data["option"] == "manual"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"{entry.entry_id}_bank_foreign") is None
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    await hass.async_block_till_done()
    await coord.async_set_bank({"on": False})
    await hass.async_block_till_done()
    assert not coord.sched["bank_on"] and selects[-1].data["option"] == "smartmeter"
    # "leave as is": switching off touches nothing.
    n = len(selects)
    await coord.async_set_bank({"on": True, "fallback": "keep"})
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    await hass.async_block_till_done()
    n = len(selects)
    await coord.async_set_bank({"on": False})
    assert len(selects) == n


def _wallbox(hass: HomeAssistant, *, on: str, amps: str, extra: dict | None = None) -> MockConfigEntry:
    _states(hass)
    hass.states.async_set("sensor.grid", "0", W)
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("binary_sensor.plugged", "on")
    hass.states.async_set("number.wb_current", amps, {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"})
    hass.states.async_set("switch.wb_charge", on)
    conf = {**MAPPING, "ev_power": "sensor.wallbox", "ev_connected": "binary_sensor.plugged", "ev_capacity": 50,
            "ev_current": "number.wb_current", "ev_enable": "switch.wb_charge", "ev_phases": 3, **(extra or {})}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    return entry


def _record(hass: HomeAssistant, calls: list, broken: tuple[str, ...] = ()) -> None:
    async def record(call):
        calls.append((call.service, call.data.get("option", call.data.get("value", ""))))
        if call.service in broken:
            raise HomeAssistantError("wallbox says no")

    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("select", "select_option"), ("number", "set_value")):
        hass.services.async_register(domain, service, record)


async def _driven(hass: HomeAssistant, entry: MockConfigEntry, mode: str, broken: tuple[str, ...] = ()):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls: list = []
    _record(hass, calls, broken)
    coordinator = entry.runtime_data
    await coordinator.async_set_own_mode(mode)
    await coordinator.async_refresh()
    calls.clear()
    return coordinator, calls


async def test_off_stops_the_wallbox_without_a_current_entity(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="on", amps="unavailable")
    coordinator, calls = await _driven(hass, entry, "off")
    await coordinator.async_drive_charger()
    assert ("turn_off", "") in calls and not any(c[0] == "set_value" for c in calls)


async def test_no_start_while_the_current_cannot_be_set(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="off", amps="16")
    coordinator, calls = await _driven(hass, entry, "minpv", broken=("set_value",))
    for _ in range(5):
        await coordinator.async_drive_charger()
    assert ("turn_on", "") not in calls
    assert calls.count(("set_value", 6)) >= 5  # told again, not given up: 16 A is more than it may
    assert coordinator.payload()["ev"]["charger"]["fail"] == "current"


async def test_a_charge_above_the_wanted_current_is_paused(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="on", amps="16")
    coordinator, calls = await _driven(hass, entry, "minpv", broken=("set_value",))
    coordinator._amps_failed = 0  # choosing the mode has tried once already
    await coordinator.async_drive_charger()
    await coordinator.async_drive_charger()
    assert ("turn_off", "") not in calls  # a failed call or two do not interrupt a charge
    await coordinator.async_drive_charger()
    assert ("turn_off", "") in calls


async def test_a_failed_stop_is_shown(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="on", amps="6")
    coordinator, calls = await _driven(hass, entry, "off", broken=("turn_off",))
    await coordinator.async_drive_charger()
    assert coordinator.payload()["ev"]["charger"]["fail"] == "stop"


@pytest.mark.parametrize(("power", "broken"), [("unavailable", ("turn_off",)), ("0", ("turn_off",)), ("unavailable", ())])
async def test_no_phase_switch_without_a_seen_standstill(fixed_time, hass: HomeAssistant, power: str, broken: tuple) -> None:
    hass.states.async_set("select.wb_phases", "3p", {"options": ["1p", "3p"]})
    entry = _wallbox(hass, on="on", amps="6", extra={"ev_phase_switch": "select.wb_phases"})
    coordinator, calls = await _driven(hass, entry, "pv", broken=broken)
    hass.states.async_set("sensor.wallbox", power, W)
    await coordinator.async_refresh()
    calls.clear()
    coordinator._charger.down_since = -1e9
    await coordinator._async_drive_phases(1000.0, "pv", 1500.0, True, 6)
    assert not any(c[0] == "select_option" for c in calls)
    if power == "0":  # the stop keeps failing: given up, and it charges on
        assert await coordinator._async_drive_phases(1200.0, "pv", 1500.0, True, 6) is False
        assert coordinator.sched["log"][-1]["k"] == "phases_nostop"


def _bank(hass: HomeAssistant) -> MockConfigEntry:
    _states(hass)
    hass.states.async_set("sensor.grid", "0.7", KW)
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("number.bank_load", "0", {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    entry = MockConfigEntry(domain=DOMAIN, data={
        **NO_BATTERY, "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out", "balcony_invert": False,
        "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_reserve": 7,
        "balcony_pv": "sensor.bank_pv", "balcony_output": "number.bank_load", "balcony_mode": "select.bank_mode"})
    entry.add_to_hass(hass)
    return entry


async def test_the_bank_gets_no_output_while_its_mode_fails(fixed_time, hass: HomeAssistant) -> None:
    coordinator, calls = await _driven_bank(hass, broken=("select_option",))
    await coordinator.async_set_bank({"on": True})
    await coordinator.async_bank_tick()
    assert not any(c[0] == "set_value" for c in calls)
    assert coordinator.payload()["sources"]["balcony"]["bank"]["fail"] == "mode"


async def _driven_bank(hass: HomeAssistant, broken: tuple[str, ...] = ()):
    entry = _bank(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls: list = []
    _record(hass, calls, broken)
    return entry.runtime_data, calls


async def test_a_failed_return_of_the_bank_is_tried_again(fixed_time, hass: HomeAssistant) -> None:
    coordinator, calls = await _driven_bank(hass, broken=("select_option",))
    coordinator.sched.update(bank_on=True, bank_prior="smartmeter")
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    await coordinator.async_set_bank({"on": False})
    bank = coordinator.payload()["sources"]["balcony"]["bank"]
    assert not bank["on"] and bank["release"] and bank["fail"] == "release"
    await coordinator.async_bank_tick()
    assert len(calls) == 1  # not every half minute
    coordinator._bank_mode_at -= 301
    await coordinator.async_bank_tick()
    assert calls == [("select_option", "smartmeter")] * 2
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    await coordinator.async_bank_tick()
    bank = coordinator.payload()["sources"]["balcony"]["bank"]
    assert not bank["release"] and bank["fail"] is None


async def test_a_largest_current_below_the_wallbox_does_not_charge(fixed_time, hass: HomeAssistant) -> None:
    from custom_components.home_energy_center.config_flow import validate

    entry = _wallbox(hass, on="on", amps="6", extra={"ev_max_current": 4})
    assert validate(hass, dict(entry.data))["ev_max_current"] == "below_wallbox_min"
    coordinator, calls = await _driven(hass, entry, "now")
    await coordinator.async_drive_charger()
    assert ("turn_off", "") in calls and ("turn_on", "") not in calls and not any(c[0] == "set_value" for c in calls)
    charger = coordinator.payload()["ev"]["charger"]
    assert charger["fail"] == "range" and charger["limits"] == [6, 4]


async def _save(hass: HomeAssistant, hass_ws_client, entry, **change) -> dict:
    client = await hass_ws_client(hass)
    conf = {**entry.data, **entry.options, **change}
    await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {k: v for k, v in conf.items() if v is not None}})
    res = await client.receive_json()
    await hass.async_block_till_done()
    return res["result"]


@pytest.mark.parametrize("broken", [(), ("turn_off",)])
async def test_a_replaced_wallbox_is_handed_back(fixed_time, hass: HomeAssistant, hass_ws_client, broken: tuple) -> None:
    hass.states.async_set("number.other_current", "6", {"min": 6, "max": 16, ATTR_UNIT_OF_MEASUREMENT: "A"})
    hass.states.async_set("switch.other_charge", "off")
    entry = _wallbox(hass, on="on", amps="16", extra={"ev_on_stop": "stop"})
    coordinator, calls = await _driven(hass, entry, "now", broken=broken)
    res = await _save(hass, hass_ws_client, entry, ev_current="number.other_current", ev_enable="switch.other_charge")
    assert res["ok"] and ("turn_off", "") in calls
    assert res.get("not_released") == (["wallbox"] if broken else None)


async def test_other_settings_leave_a_charge_alone(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry = _wallbox(hass, on="on", amps="16", extra={"ev_on_stop": "stop"})
    coordinator, calls = await _driven(hass, entry, "now")
    calls.clear()
    res = await _save(hass, hass_ws_client, entry, price=31.0)
    assert res["ok"] and "not_released" not in res and ("turn_off", "") not in calls


async def test_a_replaced_bank_is_handed_back_and_not_inherited(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("number.other_load", "0", {**W, "min": 0, "max": 800})
    coordinator, calls = await _driven_bank(hass)
    coordinator.sched.update(bank_on=True, bank_prior="smartmeter")
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    entry = coordinator.config_entry
    res = await _save(hass, hass_ws_client, entry, balcony_output="number.other_load")
    assert res["ok"] and ("select_option", "smartmeter") in calls
    new = entry.runtime_data
    assert new is not coordinator and not new.sched["bank_on"] and new.sched["bank_prior"] is None


async def test_a_late_current_report_does_not_stop_and_restart(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="on", amps="16")
    coordinator, calls = await _driven(hass, entry, "minpv")
    for _ in range(5):
        await coordinator.async_drive_charger()
    assert ("turn_off", "") not in calls  # sent, and the wallbox is slow to say so
    coordinator._amps_over_since -= 200  # still not after three minutes: pause
    await coordinator.async_drive_charger()
    assert ("turn_off", "") in calls
    hass.states.async_set("switch.wb_charge", "off")
    hass.states.async_set("number.wb_current", "6", {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"})
    calls.clear()
    await coordinator.async_drive_charger()
    assert ("turn_on", "") not in calls  # the contactor rests
    coordinator._amps_paused -= 301
    await coordinator.async_drive_charger()
    assert ("turn_on", "") in calls


async def test_unplugging_forgets_the_wait_for_a_phase_switch(fixed_time, hass: HomeAssistant) -> None:
    hass.states.async_set("select.wb_phases", "3p", {"options": ["1p", "3p"]})
    entry = _wallbox(hass, on="on", amps="6", extra={"ev_phase_switch": "select.wb_phases"})
    coordinator, _calls = await _driven(hass, entry, "pv")
    coordinator._phase_wait = 1.0
    hass.states.async_set("binary_sensor.plugged", "off")
    await coordinator.async_refresh()
    await coordinator.async_drive_charger()
    assert coordinator._phase_wait is None


async def test_letting_go_has_the_last_word_over_a_tick_under_way(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="off", amps="6", extra={"ev_on_stop": "stop"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls: list = []
    hanging, gate = asyncio.Event(), asyncio.Event()

    async def record(call):
        calls.append(call.service)
        if call.service == "set_value":
            hanging.set()
            await gate.wait()
        else:
            hass.states.async_set("switch.wb_charge", "on" if call.service == "turn_on" else "off")

    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"), ("number", "set_value")):
        hass.services.async_register(domain, service, record)
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    coordinator.sched["prefer"] = "now"
    tick = hass.async_create_task(coordinator.async_set_own_mode("now"))
    await hanging.wait()
    go = hass.async_create_task(coordinator.async_let_go("replaced"))
    await asyncio.sleep(0)
    gate.set()
    await tick
    assert await go
    assert "turn_on" not in calls and hass.states.get("switch.wb_charge").state == "off"


async def test_without_its_power_sensor_the_wallbox_is_handed_back(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    entry = _wallbox(hass, on="on", amps="6", extra={"ev_on_stop": "stop"})
    coordinator, calls = await _driven(hass, entry, "now")
    res = await _save(hass, hass_ws_client, entry, ev_power=None)
    assert res["ok"] and ("turn_off", "") in calls


async def test_an_unreachable_stop_button_is_told(fixed_time, hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("button.wb_start", "unknown")
    hass.states.async_set("button.wb_stop", "unavailable")
    hass.states.async_set("number.other_current", "6", {"min": 6, "max": 16, ATTR_UNIT_OF_MEASUREMENT: "A"})
    entry = _wallbox(hass, on="on", amps="6",
                     extra={"ev_enable": "button.wb_start", "ev_disable": "button.wb_stop", "ev_on_stop": "stop"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    res = await _save(hass, hass_ws_client, entry, ev_current="number.other_current")
    assert res["not_released"] == ["wallbox"]


async def test_the_bank_is_handed_back_though_its_mode_shows_up_late(fixed_time, hass: HomeAssistant) -> None:
    coordinator, calls = await _driven_bank(hass)
    await coordinator.async_refresh()
    await coordinator.async_set_bank({"on": True})
    assert calls == [("select_option", "manual")]
    await coordinator.async_set_bank({"on": False})  # it still reports the old mode
    assert coordinator.sched["bank_release"]
    hass.states.async_set("select.bank_mode", "manual", {"options": ["manual", "smartmeter"]})
    await coordinator.async_bank_tick()
    assert calls[-1] == ("select_option", "smartmeter")
    hass.states.async_set("select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    await coordinator.async_bank_tick()
    assert not coordinator.sched["bank_release"]


async def test_a_stuck_current_is_paused_after_three_minutes_though_the_wanted_one_moves(fixed_time, hass: HomeAssistant, monkeypatch) -> None:
    from custom_components.home_energy_center import coordinator as module

    entry = _wallbox(hass, on="on", amps="16")
    coordinator, calls = await _driven(hass, entry, "minpv")
    clock = [time.monotonic() + 1000]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    coordinator._forget_amps()
    coordinator._amps_wanted = [(16, clock[0] - 30)]  # wanted just before: the report could be late
    calls.clear()
    for i in range(7):
        coordinator._amps_tries = (0, 0)  # as with a wanted current that keeps changing
        await coordinator.async_drive_charger()
        assert (("turn_off", "") in calls) is (i == 6), i
        clock[0] += 30


async def test_a_wallbox_that_lags_behind_a_falling_current_is_left_alone(fixed_time, hass: HomeAssistant) -> None:
    entry = _wallbox(hass, on="on", amps="12")
    coordinator, calls = await _driven(hass, entry, "minpv")
    coordinator._amps_over_since = time.monotonic() - 400  # reported higher for long
    coordinator._amps_wanted = [(12, time.monotonic() - 30)]  # but it was wanted a moment ago
    calls.clear()
    await coordinator.async_drive_charger()
    assert ("turn_off", "") not in calls


async def test_a_mode_on_its_way_is_still_waited_for_after_a_restart(fixed_time, hass: HomeAssistant) -> None:
    coordinator, calls = await _driven_bank(hass)
    await coordinator.async_refresh()
    await coordinator.async_set_bank({"on": True})
    await coordinator.async_set_bank({"on": False})
    entry = coordinator.config_entry
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.sched["bank_release"] and coordinator.sched["bank_mode_sent"]


async def test_old_storage_with_own_modules_becomes_the_balcony_plant(hass: HomeAssistant) -> None:
    """Entry 1.1 to 1.2: the storage moves out of the home battery's place, with its name and extras."""
    _states(hass)
    hass.states.async_set("sensor.bank_out", "300", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    entry = MockConfigEntry(domain=DOMAIN, version=1, minor_version=1, data={}, options={
        **NO_BATTERY, "pv_power": ["sensor.roof"], "battery_power": "sensor.bank_out", "battery_invert": False, "battery_capacity": 3.2,
        "battery_reserve": 7, "battery_max_soc": 90, "battery_pv": "sensor.bank_pv", "names": {"sensor.bank_out": "Solarbank"},
        "pv_extras": {"sensor.bank_pv": {"peak_kw": 0.9}}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 3 and not any(k.startswith("battery_") for k in entry.options)
    assert entry.options["balcony_power"] == "sensor.bank_out" and entry.options["balcony_max_soc"] == 90
    assert entry.options["names"] == {"sensor.bank_pv": "Solarbank"}
    from custom_components.home_energy_center.config_flow import full_schema, validate
    assert validate(hass, full_schema()(dict(entry.options))) == {}
    src = entry.runtime_data.payload()["sources"]
    assert src["battery"] is None and (src["balcony"]["name"], src["balcony"]["w"]) == ("Solarbank", 300)
    assert src["pv"][-1]["own"] and src["pv"][-1]["peak_kw"] == 0.9


async def test_home_battery_and_balcony_plant_side_by_side(hass: HomeAssistant) -> None:
    _states(hass)  # the home battery charges with 69 W
    hass.states.async_set("sensor.bank_out", "300", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.batt_soc", "40", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("sensor.bank_soc", "80", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    conf = {**MAPPING, "pv_power": ["sensor.roof"], "battery_soc": "sensor.batt_soc",
            "balcony_pv": "sensor.bank_pv", "balcony_power": "sensor.bank_out", "balcony_soc": "sensor.bank_soc"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf, minor_version=2)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    data = coord.payload()
    assert (data["sources"]["battery"]["soc"], data["sources"]["balcony"]["soc"]) == (40, 80)
    assert (data["snapshot"]["battery_charge"], data["snapshot"]["bank_charge"]) == (269, 200)
    # Each goes by its own charge level when it may help the car.
    coord.sched["bat_help"] = 60
    assert coord.bank_helps() and not coord.battery_helps()


async def test_balcony_plant_without_a_storage_is_plain_solar(hass: HomeAssistant) -> None:
    _states(hass)
    conf = {**MAPPING, "pv_power": ["sensor.roof"], "balcony_pv": "sensor.bkw"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf, minor_version=2)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    data = entry.runtime_data.payload()
    own = data["sources"]["pv"][-1]
    assert (own["id"], own["own"], own["balcony"], own["sym"]) == ("sensor.bkw", False, True, "balcony")
    assert data["sources"]["balcony"] is None and data["snapshot"]["house"] == 2664


async def test_charge_limits_are_delivered_and_set_on_their_number_only(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    hass.states.async_set("number.soc_min", "7", {"unit_of_measurement": "%", "min": 5, "max": 20, "step": 1})
    hass.states.async_set("number.soc_max", "100", {"unit_of_measurement": "%", "min": 80, "max": 100, "step": 1})
    hass.states.async_set("sensor.soc_limit", "90", {"unit_of_measurement": "%"})
    from pytest_homeassistant_custom_component.common import async_mock_service

    entry = MockConfigEntry(domain=DOMAIN, data={
        **MAPPING, "battery_power": "sensor.battery", "battery_reserve_entity": "number.soc_min",
        "battery_soc_limit_entity": "sensor.soc_limit",
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    calls = async_mock_service(hass, "number", "set_value")  # after the number platform

    # A sensor is read but cannot be set.
    assert coordinator.limits("home")["max"] is None
    assert coordinator.limits("home")["min"] == {"entity": "number.soc_min", "value": 7.0, "min": 5.0, "max": 20.0, "step": 1.0}
    assert coordinator.settings()["battery_soc_limit"] == 90

    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "home_energy_center/limit", "battery": "home", "which": "min", "value": 50})
    assert (await admin.receive_json())["success"]
    assert [c.data for c in calls] == [{"entity_id": "number.soc_min", "value": 20.0}]  # within the number's range

    for which, battery in (("max", "home"), ("min", "balcony")):
        await admin.send_json_auto_id({"type": "home_energy_center/limit", "battery": battery, "which": which, "value": 90})
        assert (await admin.receive_json())["error"]["code"] == "not_settable"

    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/limit", "battery": "home", "which": "min", "value": 10})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
    assert len(calls) == 1

    # Never past the other limit.
    hass.states.async_set("sensor.soc_limit", "15", {"unit_of_measurement": "%"})
    await admin.send_json_auto_id({"type": "home_energy_center/limit", "battery": "home", "which": "min", "value": 18})
    assert (await admin.receive_json())["error"]["code"] == "conflict"
    assert len(calls) == 1


async def test_consumer_groups(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)

    async def save(**more):
        await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, **more}})
        return (await admin.receive_json())["result"]

    heat = {"id": "g1", "name": " Heizung ", "icon": "heat"}
    # Only listed devices, only existing groups, ids and names once each.
    assert (await save(groups=[heat], group_of={"sensor.roof": "g1"}))["errors"] == {"group_of": "invalid"}
    assert (await save(groups=[heat], group_of={"sensor.heat": "g2"}))["errors"] == {"group_of": "invalid"}
    assert (await save(groups=[heat, {"id": "g2", "name": "heizung"}]))["errors"] == {"groups": "duplicate"}
    assert (await save(groups=[heat, {"id": "g1", "name": "Haus"}]))["errors"] == {"groups": "duplicate"}
    assert (await save(groups=[{"id": "g1", "name": "  "}]))["errors"] == {"groups": "invalid"}
    assert (await save(groups=[{**heat, "color": "red"}]))["errors"] == {"groups": "invalid"}
    assert entry.options == {}

    heat["color"] = "#E2725B"
    assert (await save(groups=[heat], group_of={"sensor.heat": "g1"}))["ok"]
    await hass.async_block_till_done()
    payload = entry.runtime_data.payload()
    assert payload["groups"] == [{"id": "g1", "name": "Heizung", "icon": "heat", "color": "#E2725B"}]
    assert payload["consumers"][0]["group"] == "g1"

    # Without groups everything is as before.
    assert (await save())["ok"]
    await hass.async_block_till_done()
    payload = entry.runtime_data.payload()
    assert payload["groups"] == [] and payload["consumers"][0]["group"] is None


def _fake(conf: dict, **inputs):
    from types import SimpleNamespace
    inp = SimpleNamespace(**inputs)
    co = SimpleNamespace(conf=conf, settings=lambda: conf, inputs=inp, bat_reading=lambda: (0.0, inp.battery_soc))
    co.batteries, co.plants = [co], [co]
    return co


def test_battery_level_is_unknown_while_one_of_two_storages_is_missing() -> None:
    from custom_components.home_energy_center.sensor import _battery_level
    conf = {"battery_power": "sensor.b", "battery_soc": "sensor.s", "battery_capacity": 10.0,
            "balcony_power": "sensor.p", "balcony_pv": "sensor.pv", "balcony_soc": "sensor.bs", "balcony_capacity": 2.0}
    assert _battery_level(_fake(conf, battery_soc=80, bank_soc=20)) == pytest.approx(70.0)
    assert _battery_level(_fake(conf, battery_soc=80, bank_soc=None)) is None  # no jump to 80 %
    only_home = {k: v for k, v in conf.items() if not k.startswith("balcony")}
    assert _battery_level(_fake(only_home, battery_soc=80, bank_soc=None)) == 80.0


def test_the_last_action_counts_every_dry_run_kind() -> None:
    from custom_components.home_energy_center.sensor import LastActionSensor
    sensor = object.__new__(LastActionSensor)
    sensor._last = lambda: {"k": "dry_switch", "why": "x"}
    assert sensor.extra_state_attributes["dry_run"] is True
    sensor._last = lambda: {"k": "start", "why": "x"}
    assert sensor.extra_state_attributes["dry_run"] is False


def test_pv_power_is_unknown_when_no_pv_sensor_answers() -> None:
    from types import SimpleNamespace
    from custom_components.home_energy_center.sensor import SENSORS
    desc = next(d for d in SENSORS if d.key == "pv_power")
    c = SimpleNamespace(data=SimpleNamespace(pv_total=0.0), inputs=SimpleNamespace(pv={"a": None, "b": None}))
    assert desc.value_fn(c) is None
    c.inputs.pv = {"a": None, "b": 0.0}
    assert desc.value_fn(c) == 0.0


async def test_price_and_forecast_sensors_use_an_hour_old_timeline(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    now = dt_util.utcnow()
    cached = {"hours": [], "forecast": {}}
    coordinator._history = (now.replace(minute=0, second=0, microsecond=0), now - timedelta(minutes=10), cached)
    assert await coordinator.async_history(ttl_s=3600) is cached  # a panel's five minutes would have worked it out again


async def test_energy_meters_of_storage_and_modules(hass: HomeAssistant, hass_ws_client) -> None:
    """Counters for the battery and the balcony modules: kWh counters only, one counter for one role."""
    _states(hass)
    kwh = {ATTR_UNIT_OF_MEASUREMENT: "kWh", "device_class": "energy", "state_class": "total_increasing"}
    for eid in ("sensor.bat_in", "sensor.bat_out", "sensor.bkw_yield"):
        hass.states.async_set(eid, "10", kwh)
    hass.states.async_set("sensor.bat_power_w", "5", W)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)

    async def send(extra: dict) -> dict:
        await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, **extra}})
        return (await admin.receive_json())["result"]

    meters = {"battery_charge_energy": "sensor.bat_in", "battery_discharge_energy": "sensor.bat_out"}
    assert await send(meters) == {"ok": True, "changed": True}
    await hass.async_block_till_done()
    assert {k: entry.options[k] for k in meters} == meters
    # A power sensor is no counter.
    assert (await send({"battery_charge_energy": "sensor.bat_power_w", "battery_discharge_energy": "sensor.bat_out"}))["errors"] == {"battery_charge_energy": "invalid_energy_meter"}
    # The same counter in two roles would be counted twice.
    assert (await send({"battery_charge_energy": "sensor.bat_in", "battery_discharge_energy": "sensor.bat_in"}))["errors"] == {"battery_discharge_energy": "duplicate"}


async def test_storage_counters_come_in_pairs_and_counters_serve_one_role(hass: HomeAssistant, hass_ws_client) -> None:
    """Charge and discharge counters only together, for a storage with its power sensor; a counter in one role only."""
    _states(hass)
    kwh = {ATTR_UNIT_OF_MEASUREMENT: "kWh", "device_class": "energy", "state_class": "total_increasing"}
    for eid in ("sensor.bat_in", "sensor.bat_out", "sensor.bk_in", "sensor.bk_out", "sensor.roof_kwh", "sensor.heat_kwh", "sensor.wb_kwh"):
        hass.states.async_set(eid, "10", kwh)
    for eid in ("sensor.bk_pv", "sensor.bk_w"):
        hass.states.async_set(eid, "5", W)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    admin = await hass_ws_client(hass)

    async def errors(extra: dict, base: dict = MAPPING) -> dict:
        await admin.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**base, **extra}})
        return (await admin.receive_json())["result"].get("errors") or {}

    # One of the two alone: the other one is missing.
    assert await errors({"battery_charge_energy": "sensor.bat_in"}) == {"battery_discharge_energy": "needs_pair"}
    assert await errors({"battery_discharge_energy": "sensor.bat_out"}) == {"battery_charge_energy": "needs_pair"}
    bank = {"balcony_pv": "sensor.bk_pv", "balcony_power": "sensor.bk_w"}
    assert await errors({**bank, "balcony_discharge_energy": "sensor.bk_out"}) == {"balcony_charge_energy": "needs_pair"}
    assert await errors({**bank, "balcony_charge_energy": "sensor.bk_in", "balcony_discharge_energy": "sensor.bk_out"}) == {}
    # Without its power sensor the storage's counters are hidden and kept: no error, also not as a double.
    assert await errors({"battery_charge_energy": "sensor.bat_in"}, NO_BATTERY) == {}
    assert await errors({"battery_charge_energy": "sensor.roof_kwh", "pv_extras": {"sensor.roof": {"energy": "sensor.roof_kwh"}}}, NO_BATTERY) == {}
    assert await errors({"balcony_pv": "sensor.bk_pv", "balcony_charge_energy": "sensor.bk_in"}) == {}
    # One counter across all counter roles: the later role is marked.
    pair = {"battery_charge_energy": "sensor.bat_in", "battery_discharge_energy": "sensor.bat_out"}
    assert await errors({**pair, "pv_extras": {"sensor.roof": {"energy": "sensor.bat_in"}}}) == {"pvx~energy~sensor.roof": "duplicate"}
    assert await errors({**pair, "ev_energy": "sensor.bat_out"}) == {"ev_energy": "duplicate"}
    assert await errors({"pv_extras": {"sensor.roof": {"energy": "sensor.roof_kwh"}}, "consumer_meters": {"sensor.heat": "sensor.roof_kwh"}}) == {"cm~sensor.heat": "duplicate"}
    assert await errors({"grid_import_energy": "sensor.wb_kwh", "ev_energy": "sensor.wb_kwh"}) == {"ev_energy": "duplicate"}
    assert await errors({**pair, "pv_extras": {"sensor.roof": {"energy": "sensor.roof_kwh"}}, "consumer_meters": {"sensor.heat": "sensor.heat_kwh"},
                         "ev_energy": "sensor.wb_kwh"}) == {}


async def test_modes_as_input_select(fixed_time, hass: HomeAssistant) -> None:
    """A charge mode or bank mode given as input_select is switched with input_select, not select."""
    from pytest_homeassistant_custom_component.common import async_mock_service

    _states(hass)
    hass.states.async_set("sensor.ev", "0", W)
    hass.states.async_set("sensor.ev_soc", "49", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("input_select.ev_mode", "pv", {"options": ["off", "pv", "now"]})
    hass.states.async_set("sensor.bank_out", "0", W)
    hass.states.async_set("sensor.bank_pv", "500", W)
    hass.states.async_set("sensor.bank_soc", "30", {ATTR_UNIT_OF_MEASUREMENT: "%"})
    hass.states.async_set("number.bank_load", "0", {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set("input_select.bank_mode", "smartmeter", {"options": ["manual", "smartmeter"]})
    conf = {**NO_BATTERY, "pv_power": ["sensor.roof"], "ev_power": "sensor.ev", "ev_soc": "sensor.ev_soc",
            "ev_capacity": 94.9, "ev_mode_entity": "input_select.ev_mode",
            "balcony_power": "sensor.bank_out", "balcony_invert": False,
            "balcony_soc": "sensor.bank_soc", "balcony_capacity": 3.2, "balcony_reserve": 7,
            "balcony_pv": "sensor.bank_pv", "balcony_output": "number.bank_load", "balcony_mode": "input_select.bank_mode"}
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    async_mock_service(hass, "number", "set_value")
    inputs = async_mock_service(hass, "input_select", "select_option")
    selects = async_mock_service(hass, "select", "select_option")

    assert await coord._async_set_mode("now")
    assert [c.data for c in inputs] == [{"entity_id": "input_select.ev_mode", "option": "now"}]

    hass.states.async_set("sensor.grid", "0.7", KW)
    await coord.async_refresh()
    await coord.async_set_bank({"on": True, "day": True})
    await hass.async_block_till_done()
    assert inputs[-1].data == {"entity_id": "input_select.bank_mode", "option": "manual"}
    assert selects == []
