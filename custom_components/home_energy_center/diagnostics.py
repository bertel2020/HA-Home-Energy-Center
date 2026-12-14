"""Diagnostics: mapping, last inputs and snapshot for bug reports."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import HomeEnergyCenterConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry
) -> dict[str, Any]:
    """No secrets are stored; entity ids and power values are safe to share."""
    coordinator = entry.runtime_data
    return {
        "mapping": coordinator.conf,
        "inputs": asdict(coordinator.inputs) if coordinator.inputs else None,
        "snapshot": coordinator.data.as_dict() if coordinator.data else None,
        "stale": sorted(coordinator.stale),
        # Charging automation: settings, what it holds and its recent decisions.
        "schedule": coordinator.sched,
    }
