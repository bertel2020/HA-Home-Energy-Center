"""Take over an installation of Energy Cockpit, the name this integration had before.

Copied: the settings (config entry), the stored data (charging sessions, plan, learned values) and
the entities themselves, so their ids, history, automations and dashboards stay as they are.
The old entry is switched off, not deleted: two of them would drive the same wallbox."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN, NAME, SCHEDULE_STORE_VERSION
from .roles import migrate_mapping

_LOGGER = logging.getLogger(__name__)

OLD_DOMAIN = "energy_cockpit"
CONF_TAKEOVER = "takeover"  # entry data until the takeover is done: the old entry's id
STORES = {"ev_schedule": SCHEDULE_STORE_VERSION, "ev_sessions": 1, "forecast_log": 1, "load_log": 1, "spot": 1}


def old_entry(hass: HomeAssistant) -> ConfigEntry | None:
    """The Energy Cockpit that is still set up, whether or not its files are there."""
    return next(iter(hass.config_entries.async_entries(OLD_DOMAIN)), None)


def entry_values(old: ConfigEntry) -> tuple[dict[str, Any], dict[str, Any]]:
    """Data and options of the new entry."""
    data, options = dict(old.data), dict(old.options)
    if old.minor_version < 2:
        data, options = migrate_mapping(data), migrate_mapping(options)
    return {**data, CONF_TAKEOVER: old.entry_id}, options


async def async_take_over(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Runs once, before the new entry reads anything. Safe to repeat if it stopped half way."""
    old_id = entry.data[CONF_TAKEOVER]
    old = hass.config_entries.async_get_entry(old_id)
    if old is not None and old.disabled_by is None:
        # First of all: its unload leaves the wallbox as set and writes its data one last time.
        await hass.config_entries.async_set_disabled_by(old_id, ConfigEntryDisabler.USER)
    for name, version in STORES.items():
        target: Store = Store(hass, version, f"{DOMAIN}.{name}")
        if await target.async_load() is None:
            stored = await Store(hass, version, f"{OLD_DOMAIN}.{name}").async_load()
            if stored is not None:
                await target.async_save(stored)
    _move_entities(hass, old_id, entry)
    hass.config_entries.async_update_entry(
        entry, data={k: v for k, v in entry.data.items() if k != CONF_TAKEOVER})
    _LOGGER.info("Took over Energy Cockpit; its entry is disabled and can be deleted")


def _move_entities(hass: HomeAssistant, old_id: str, entry: ConfigEntry) -> None:
    devices, entities = dr.async_get(hass), er.async_get(hass)
    # Name and area the user gave the old device go to the new one.
    if old_device := devices.async_get_device(identifiers={(OLD_DOMAIN, old_id)}):
        device = devices.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)},
            name=NAME, entry_type=dr.DeviceEntryType.SERVICE)
        devices.async_update_device(
            device.id, area_id=old_device.area_id, name_by_user=old_device.name_by_user, labels=old_device.labels)
    for item in er.async_entries_for_config_entry(entities, old_id):
        if item.platform != OLD_DOMAIN or not item.unique_id.startswith(old_id):
            continue
        hass.states.async_remove(item.entity_id)  # only entities without a state can be moved
        entities.async_update_entity_platform(
            item.entity_id, DOMAIN, new_config_entry_id=entry.entry_id,
            new_unique_id=entry.entry_id + item.unique_id[len(old_id):], new_device_id=None)
        if item.disabled_by is er.RegistryEntryDisabler.CONFIG_ENTRY:
            entities.async_update_entity(item.entity_id, disabled_by=None)
