"""Config flow, setup, sensors and websocket against a real (test) Home Assistant."""

from homeassistant import config_entries
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cockpit.const import DOMAIN, PANEL_URL

W = {ATTR_UNIT_OF_MEASUREMENT: "W", "device_class": "power"}
KW = {ATTR_UNIT_OF_MEASUREMENT: "kW", "device_class": "power"}

MAPPING = {
    "grid_power": "sensor.grid", "grid_invert": False, "house_power": "sensor.house",
    "pv_power": ["sensor.roof", "sensor.bkw"], "battery_power": "sensor.batt", "battery_invert": True,
    "consumers": ["sensor.heat"], "price": 28.4, "feed_in": 14.54,
}


def _states(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "1.95", KW)
    hass.states.async_set("sensor.house", "2653", W)
    hass.states.async_set("sensor.roof", "714", W)
    hass.states.async_set("sensor.bkw", "69", W)
    hass.states.async_set("sensor.batt", "69", W)  # Anker style: charging positive
    hass.states.async_set("sensor.heat", "1327", W)
    hass.states.async_set("sensor.temp", "21", {ATTR_UNIT_OF_MEASUREMENT: "°C"})


async def test_config_flow(hass: HomeAssistant) -> None:
    _states(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"grid_power": "sensor.temp", "grid_invert": False})
    assert result["errors"] == {"grid_power": "invalid_unit"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"grid_power": "sensor.grid", "grid_invert": False, "house_power": "sensor.house"})
    assert result["step_id"] == "sources"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"pv_power": ["sensor.roof"], "battery_invert": False})
    assert result["step_id"] == "loads"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"consumers": ["sensor.heat"]})
    assert result["step_id"] == "tariff"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"price": 28.4, "feed_in": 14.54})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["grid_power"] == "sensor.grid"


async def test_setup_sensors_panel_and_websocket(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    house = hass.states.get("sensor.energy_cockpit_house_consumption")
    assert house is not None and float(house.state) == 2664
    assert float(hass.states.get("sensor.energy_cockpit_self_sufficiency").state) == 26.8
    assert PANEL_URL in hass.data["frontend_panels"]

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "energy_cockpit/subscribe"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert event["snapshot"]["house"] == 2664
    assert event["cost_rate"] == 1950 / 1000 * 0.284

    # A change is pushed to the panel.
    hass.states.async_set("sensor.grid", "2.5", KW)
    await hass.async_block_till_done()
    event = (await client.receive_json())["event"]
    assert event["snapshot"]["grid_import"] == 2500

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL not in hass.data["frontend_panels"]


async def test_subscription_survives_reload_and_price_units(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("sensor.epex", "95", {ATTR_UNIT_OF_MEASUREMENT: "EUR/MWh"})
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "energy_cockpit/subscribe"})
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
    await client.send_json_auto_id({"type": "energy_cockpit/history"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"] == {"available": False, "reason": "recorder"}
