"""The balcony modules' forecast in the sum the Energy Center plans with."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.config_flow import full_schema, validate
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import async_planned_forecast, bank_forecast_added

W = {"unit_of_measurement": "W"}


def _sources(hass: HomeAssistant) -> tuple[str, str, str]:
    """A roof's forecast entry, the balcony's own one, and the balcony's sensor."""
    roof = MockConfigEntry(domain="forecast_solar", title="Dach")
    bank = MockConfigEntry(domain="forecast_solar", title="Balkon")
    for entry in (roof, bank):
        entry.add_to_hass(hass)
    sensor = er.async_get(hass).async_get_or_create("sensor", "forecast_solar", "bank_tomorrow", config_entry=bank, suggested_object_id="bank_tomorrow")
    hass.states.async_set(sensor.entity_id, "0.6", {"unit_of_measurement": "kWh"})
    return roof.entry_id, bank.entry_id, sensor.entity_id


async def test_when_it_is_added(hass: HomeAssistant) -> None:
    roof, bank, eid = _sources(hass)
    conf = {"pv_power": ["sensor.roof"], "balcony_pv": "sensor.bank_pv", "balcony_forecast": eid}
    assert bank_forecast_added(hass, {**conf, "balcony_forecast_in": "own"}, [roof])
    assert not bank_forecast_added(hass, {**conf, "balcony_forecast_in": "total"}, [roof])
    assert not bank_forecast_added(hass, conf, [roof])  # not said yet: as it always was, never counted twice
    assert not bank_forecast_added(hass, {**conf, "balcony_forecast_in": "own"}, [bank, roof])  # the same entry counts already
    # Nothing chosen for the roof: the balcony alone is no forecast of the house; without a roof it is.
    assert not bank_forecast_added(hass, {**conf, "balcony_forecast_in": "own"}, [])
    assert bank_forecast_added(hass, {**conf, "pv_power": []}, [])
    assert not bank_forecast_added(hass, {"pv_power": ["sensor.roof"], "balcony_forecast": eid, "balcony_forecast_in": "own"}, [roof])


async def test_the_sum_and_what_the_learning_belongs_to(hass: HomeAssistant) -> None:
    roof, bank, eid = _sources(hass)
    for e in ("sensor.grid", "sensor.roof", "sensor.bank_pv"):
        hass.states.async_set(e, "100", W)
    # Without a storage of its own the balcony has a forecast too.
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "balcony_pv": "sensor.bank_pv", "forecast_sources": [roof],
            "balcony_forecast": eid, "balcony_forecast_in": "own", "forecast_of": {roof: ["sensor.roof"]}}
    assert validate(hass, full_schema()(conf)) == {}
    own = MockConfigEntry(domain=DOMAIN, data=conf)
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    await hass.async_block_till_done()
    noon = dt_util.start_of_local_day() + timedelta(days=1, hours=12)

    async def wh_hours(hass: HomeAssistant, entry_id: str) -> dict:
        return {"wh_hours": {noon.isoformat(): {roof: 3000, bank: 600}[entry_id]}}

    with patch("homeassistant.components.energy.websocket_api.async_get_energy_platforms", return_value={"forecast_solar": wh_hours}):
        total, mods, counted = await async_planned_forecast(hass, own.runtime_data)
        assert (list(total.values()), list(mods.values()), counted) == ([3600.0], [600.0], [roof, eid])
        own.runtime_data.conf["balcony_forecast_in"] = "total"
        total, mods, counted = await async_planned_forecast(hass, own.runtime_data)
        assert (list(total.values()), list(mods.values()), counted) == ([3000.0], [600.0], [roof])


async def test_several_forecasts_for_the_balcony(hass: HomeAssistant) -> None:
    """East and west have a forecast each: both make the modules' part, and each counts once in the sum."""
    roof, east, one = _sources(hass)
    west = MockConfigEntry(domain="forecast_solar", title="Balkon West")
    west.add_to_hass(hass)
    reg = er.async_get(hass)
    two = reg.async_get_or_create("sensor", "forecast_solar", "west_tomorrow", config_entry=west, suggested_object_id="west_tomorrow").entity_id
    again = reg.async_get_or_create("sensor", "forecast_solar", "west_today", config_entry=west, suggested_object_id="west_today").entity_id
    for e in ("sensor.grid", "sensor.roof", "sensor.bank_pv", "sensor.bank2_pv"):
        hass.states.async_set(e, "100", W)
    for e in (two, again):
        hass.states.async_set(e, "0.4", {"unit_of_measurement": "kWh"})
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "balcony_pv": "sensor.bank_pv", "forecast_sources": [roof],
            "balcony_forecast": [one, two], "balcony_forecast_in": "own"}
    assert validate(hass, full_schema()(conf)) == {}
    # One as text, as it was kept before, is taken over as a list.
    assert full_schema()({**conf, "balcony_forecast": one})["balcony_forecast"] == [one]
    # Two sensors of one entry are the same forecast; a further plant cannot take one that is in use.
    assert validate(hass, {**conf, "balcony_forecast": [two, again]}) == {"balcony_forecast": "duplicate"}
    assert validate(hass, {**conf, "balcony_forecast": [one, "sensor.gone"]}) == {"balcony_forecast": "entity_not_found"}
    x2 = {"id": "bk2", "balcony_pv": "sensor.bank2_pv", "balcony_forecast": [two]}
    assert validate(hass, {**conf, "balconies": [x2]}) == {"bk~bk2~balcony_forecast": "duplicate"}

    own = MockConfigEntry(domain=DOMAIN, data=conf)
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    await hass.async_block_till_done()
    noon = dt_util.start_of_local_day() + timedelta(days=1, hours=12)

    async def wh_hours(hass: HomeAssistant, entry_id: str) -> dict:
        return {"wh_hours": {noon.isoformat(): {roof: 3000, east: 600, west.entry_id: 400}[entry_id]}}

    with patch("homeassistant.components.energy.websocket_api.async_get_energy_platforms", return_value={"forecast_solar": wh_hours}):
        coord = own.runtime_data
        coord._bank_fc_read = None
        total, mods, counted = await async_planned_forecast(hass, coord)
        assert (list(total.values()), list(mods.values()), counted) == ([4000.0], [1000.0], [roof, *sorted([one, two])])
        # One of them is a source of the sum already: only the other one comes on top.
        coord.conf["forecast_sources"] = [roof, east]
        total, mods, counted = await async_planned_forecast(hass, coord)
        assert (list(total.values()), list(mods.values()), counted) == ([4000.0], [1000.0], [*sorted([roof, east]), two])
