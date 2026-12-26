"""Importing statistics the same way on every supported Home Assistant."""

from typing import Any

from homeassistant.components.recorder import statistics
from homeassistant.core import HomeAssistant

UNIT_CLASS = {"W": "power", "kW": "power", "Wh": "energy", "kWh": "energy", "MWh": "energy", "°C": "temperature", "°F": "temperature"}


def import_statistics(hass: HomeAssistant, meta: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """Newer versions want the kind of mean and the unit's class as well."""
    try:
        from homeassistant.components.recorder.models import StatisticMeanType
    except ImportError:  # 2025.1 to 2025.3
        pass
    else:
        meta = {**meta, "mean_type": StatisticMeanType.ARITHMETIC if meta["has_mean"] else StatisticMeanType.NONE,
                "unit_class": UNIT_CLASS.get(meta["unit_of_measurement"])}
    statistics.async_import_statistics(hass, meta, rows)
