"""Energy Cockpit: live energy flow of the house as a sidebar panel."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, SIGNAL_UPDATE
from . import repairs
from .coordinator import EnergyCockpitConfigEntry, EnergyCockpitCoordinator
from .panel import async_register_panel, async_register_static, async_remove_panel
from .websocket import async_register_websocket

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Domain-wide setup: websocket commands and static files exist once."""
    async_register_websocket(hass)
    await async_register_static(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> bool:
    """Set up the coordinator, sensors and the sidebar panel."""
    # Panel first: its settings page is how the mapping gets fixed, even if setup fails below.
    await async_register_panel(hass)
    coordinator = EnergyCockpitCoordinator(hass, entry)
    await coordinator.async_load_schedule()
    await coordinator.async_config_entry_first_refresh()
    coordinator.async_start()
    entry.runtime_data = coordinator
    # Subscribers listen to a signal, not to one coordinator, so they survive a reload.
    entry.async_on_unload(coordinator.async_add_listener(lambda: async_dispatcher_send(hass, SIGNAL_UPDATE)))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    async_dispatcher_send(hass, SIGNAL_UPDATE)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> bool:
    """Unload sensors. The panel stays during a reload (it shows "lädt neu"); it goes away only
    when the entry is disabled or removed."""
    entry.runtime_data.closing = True
    await entry.runtime_data.async_save_sessions()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        if entry.disabled_by:
            async_remove_panel(hass)
        async_dispatcher_send(hass, SIGNAL_UPDATE)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> None:
    """Integration deleted: take the sidebar entry and its notes in the repairs with it."""
    async_remove_panel(hass)
    repairs.remove_all(hass, entry.entry_id)


async def _async_reload(hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
