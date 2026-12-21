"""Where a car's entity belongs: the first wallbox's on the Energy Center's device, as always; a
further one's on a device of its own, linked to it."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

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
