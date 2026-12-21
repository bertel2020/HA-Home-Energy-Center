"""Where a car's entity belongs: the first wallbox's on the Energy Center's device, as always; a
further one's on a device of its own, linked to it."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from . import notes
from .const import DOMAIN, NAME


def unique_id(coordinator: Any, box: Any, key: str) -> str:
    """The first wallbox keeps its ids; a further one's carry its id."""
    entry_id = coordinator.config_entry.entry_id
    return f"{entry_id}_{key}" if box is coordinator else f"{entry_id}_{box.box_id}_{key}"


def device(coordinator: Any, box: Any) -> DeviceInfo:
    entry_id = coordinator.config_entry.entry_id
    if box is coordinator:
        return DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE)
    return DeviceInfo(identifiers={(DOMAIN, f"{entry_id}_{box.box_id}")}, name=f"{NAME} {box.name}",
                      entry_type=DeviceEntryType.SERVICE, via_device=(DOMAIN, entry_id))


def remove_gone_boxes(hass: HomeAssistant, coordinator: Any) -> None:
    """Drop the device of a wallbox that was removed from the settings, and its entities with it."""
    entry_id = coordinator.config_entry.entry_id
    keep = {f"{entry_id}_{box.box_id}" for box in coordinator.boxes if box is not coordinator}
    reg = dr.async_get(hass)
    for dev in dr.async_entries_for_config_entry(reg, entry_id):
        ids = {i for d, i in dev.identifiers if d == DOMAIN}
        if ids and all(i.startswith(f"{entry_id}_") for i in ids) and not ids & keep:
            reg.async_remove_device(dev.id)
    notes.remove_boxes(hass, entry_id, {box.box_id for box in coordinator.boxes if box is not coordinator})
