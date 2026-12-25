"""Home Energy Center: live energy flow of the house as a sidebar panel."""

from __future__ import annotations

from homeassistant.const import Platform
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .const import CONF_FORECAST_SOURCES, DOMAIN, SIGNAL_UPDATE
from . import notes
from .entity import remove_gone_boxes
from .history import async_dashboard_sources
from .roles import migrate_mapping
from .spot import spot_store
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .panel import async_register_panel, async_register_static, async_remove_panel
from .websocket import async_register_websocket

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Domain-wide setup: websocket commands, actions and static files exist once."""
    async_register_websocket(hass)
    await async_register_static(hass)
    _async_register_actions(hass)
    return True


APPLIANCE = vol.Schema({vol.Required("appliance"): cv.entity_id}, extra=vol.ALLOW_EXTRA)


@callback
def _async_register_actions(hass: HomeAssistant) -> None:
    """Actions for the appliances with a start window and the weekly report, for automations, scripts and voice."""

    def coordinator_for(call: ServiceCall) -> HomeEnergyCenterCoordinator:
        eid = call.data["appliance"]
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if eid in entry.runtime_data.appliance_ids:
                return entry.runtime_data
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_an_appliance",
                                     translation_placeholders={"entity_id": eid})

    async def ready(call: ServiceCall) -> None:
        await coordinator_for(call).async_appliance_ready(call.data["appliance"], call.data.get("finish"), call.data.get("within"))

    async def start(call: ServiceCall) -> None:
        await coordinator_for(call).async_appliance_start(call.data["appliance"])

    async def cancel(call: ServiceCall) -> None:
        await coordinator_for(call).async_appliance_cancel(call.data["appliance"])

    hass.services.async_register(DOMAIN, "appliance_ready", ready, schema=vol.Schema({
        vol.Required("appliance"): cv.entity_id,
        vol.Exclusive("finish", "deadline"): cv.time,
        vol.Exclusive("within", "deadline"): vol.All(vol.Coerce(float), vol.Range(min=1, max=2880)),
    }))
    async def send_report(call: ServiceCall) -> None:
        sent = False
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            sent = await entry.runtime_data.async_send_report() or sent
        if not sent:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_report_target")

    hass.services.async_register(DOMAIN, "send_report", send_report)
    hass.services.async_register(DOMAIN, "appliance_start", start, schema=APPLIANCE)
    hass.services.async_register(DOMAIN, "appliance_cancel", cancel, schema=APPLIANCE)


async def async_migrate_entry(hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> bool:
    """1.1 to 1.2: a home battery with its own modules becomes the balcony power plant.
    1.2 to 1.3: the solar forecast is an own setting; the energy dashboard's choice is taken over once."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(
            entry, data=migrate_mapping(dict(entry.data)), options=migrate_mapping(dict(entry.options)), minor_version=2)
    if entry.minor_version < 3:
        own = {"options": dict(entry.options)} if entry.options else {"data": dict(entry.data)}
        conf = next(iter(own.values()))
        if conf and CONF_FORECAST_SOURCES not in conf and (sources := await async_dashboard_sources(hass)):
            conf[CONF_FORECAST_SOURCES] = sources
        hass.config_entries.async_update_entry(entry, **own, minor_version=3)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> bool:
    """Set up the coordinator, sensors and the sidebar panel."""
    # Panel first: its settings page is how the mapping gets fixed, even if setup fails below.
    await async_register_panel(hass)
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)  # the one of the last unload is done with
    coordinator = HomeEnergyCenterCoordinator(hass, entry)
    await coordinator.async_load_schedule()
    await coordinator.async_config_entry_first_refresh()
    coordinator.async_start()
    entry.runtime_data = coordinator
    # Subscribers listen to a signal, not to one coordinator, so they survive a reload.
    entry.async_on_unload(coordinator.async_add_listener(lambda: async_dispatcher_send(hass, SIGNAL_UPDATE)))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    remove_gone_boxes(hass, coordinator)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    async_dispatcher_send(hass, SIGNAL_UPDATE)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> bool:
    """Unload sensors. The panel stays during a reload (it shows "lädt neu"); it goes away only
    when the entry is disabled or removed."""
    coordinator = entry.runtime_data
    if entry.disabled_by:  # off for good: leave the wallbox as the settings say; a reload leaves it alone
        await coordinator.async_house_release("disabled")
        await coordinator.async_banks_let_go("disabled")
        await coordinator.async_let_go("disabled")
        for box in coordinator.boxes[1:]:
            await box.async_let_go("disabled")
        notes.remove_all(hass, entry.entry_id)
    coordinator.closing = True
    coordinator.source.stop()
    for plant in coordinator.plants[1:]:
        await plant._store.async_save(plant.sched)
    for box in coordinator.boxes:
        await box.async_save_schedule()
        await box.async_save_sessions()
    await coordinator.async_save_counters()
    # Home Assistant drops runtime_data after the unload: kept here in case the entry is removed next.
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        if entry.disabled_by:
            await async_remove_panel(hass)
        async_dispatcher_send(hass, SIGNAL_UPDATE)
    else:
        coordinator.closing = False  # still loaded: it goes on
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> None:
    """Integration deleted: take the sidebar entry and its notes in the repairs with it.

    The wallbox is left as the settings say; the entry was unloaded just before, which a reload
    does too, so only here is it clear that the Energy Center is gone."""
    coordinator = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if isinstance(coordinator, HomeEnergyCenterCoordinator):
        await coordinator.async_house_release("removed")
        await coordinator.async_banks_let_go("removed")
        await coordinator.async_let_go("removed", unloaded=True)
        await coordinator.async_forget_control()
    await spot_store(hass).async_remove()
    await async_remove_panel(hass)
    notes.remove_all(hass, entry.entry_id)


async def _async_reload(hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
