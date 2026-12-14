"""Taking over an installation of Energy Cockpit, the integration's former name."""

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockModule, mock_integration

from custom_components.home_energy_center.const import DOMAIN

OLD = "energy_cockpit"
SESSIONS = {"sessions": [], "current": None, "marker": "from the old name"}


def _old_installation(hass: HomeAssistant, hass_storage: dict[str, Any]) -> MockConfigEntry:
    """What is left after the files were swapped: entry, stored data and registry entries."""
    old = MockConfigEntry(domain=OLD, data={}, options={"grid_power": "sensor.grid"}, version=1, minor_version=2)
    old.add_to_hass(hass)
    hass_storage[f"{OLD}.ev_sessions"] = {"version": 1, "key": f"{OLD}.ev_sessions", "data": SESSIONS}
    device = dr.async_get(hass).async_get_or_create(config_entry_id=old.entry_id, identifiers={(OLD, old.entry_id)})
    dr.async_get(hass).async_update_device(device.id, name_by_user="Zuhause")
    er.async_get(hass).async_get_or_create(
        "sensor", OLD, f"{old.entry_id}_house_power", config_entry=old, device_id=device.id,
        suggested_object_id="energy_cockpit_house_consumption")
    return old


async def _take_over(hass: HomeAssistant) -> MockConfigEntry:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "takeover"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return result["result"]


@pytest.mark.parametrize("files_still_there", [False, True])
async def test_takeover(hass: HomeAssistant, hass_storage: dict[str, Any], files_still_there: bool) -> None:
    unloaded: list[str] = []

    async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> bool:
        # The old code leaves the wallbox as set only when it sees it is switched off.
        unloaded.append(str(entry.disabled_by))
        return True

    if files_still_there:
        mock_integration(hass, MockModule(OLD, async_unload_entry=_unload))
    old = _old_installation(hass, hass_storage)
    if files_still_there:
        old.mock_state(hass, config_entries.ConfigEntryState.LOADED)  # it is running
        hass.config.components.add(OLD)
    # Without its files, Home Assistant shows the old entities as unavailable.
    hass.states.async_set("sensor.energy_cockpit_house_consumption", "unavailable", {"restored": True})

    entry = await _take_over(hass)

    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert dict(entry.data) == {}
    assert dict(entry.options) == {"grid_power": "sensor.grid"}
    assert old.disabled_by is config_entries.ConfigEntryDisabler.USER
    assert unloaded == (["user"] if files_still_there else [])
    assert hass_storage[f"{DOMAIN}.ev_sessions"]["data"]["marker"] == "from the old name"
    assert f"{OLD}.ev_sessions" in hass_storage  # copied, not moved
    item = er.async_get(hass).async_get("sensor.energy_cockpit_house_consumption")
    assert (item.platform, item.config_entry_id, item.unique_id, item.disabled_by) == (
        DOMAIN, entry.entry_id, f"{entry.entry_id}_house_power", None)
    device = dr.async_get(hass).async_get(item.device_id)
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    assert device.name_by_user == "Zuhause"
    assert hass.states.get(item.entity_id) is not None


async def test_start_fresh_leaves_the_old_one_alone(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    old = _old_installation(hass, hass_storage)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "fresh"})
    await hass.async_block_till_done()
    assert dict(result["result"].options) == {}
    assert old.disabled_by is None
    assert f"{DOMAIN}.ev_sessions" not in hass_storage or \
        "marker" not in hass_storage[f"{DOMAIN}.ev_sessions"]["data"]
