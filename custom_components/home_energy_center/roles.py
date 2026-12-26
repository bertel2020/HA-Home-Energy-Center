"""Who plays which part in the mapping: PV systems, the balcony power plant, its storage.

Plain Python without Home Assistant imports.
"""

from __future__ import annotations

from typing import Any

from .const import CONF_BALCONIES, CONF_BALCONY_FORECAST, CONF_BALCONY_POWER, CONF_BALCONY_PV, CONF_BATTERIES, CONF_BATTERY_POWER, CONF_NAMES, CONF_PV_POWER


def plants(conf: dict[str, Any]) -> list[dict[str, Any]]:
    """The settings of every balcony plant: the first one's are the flat keys, then the further ones."""
    return [conf, *(conf.get(CONF_BALCONIES) or [])]


def bank_forecasts(plant: dict[str, Any]) -> list[str]:
    """The forecasts of one balcony plant's modules, an entity each; one alone was kept as text before."""
    value = plant.get(CONF_BALCONY_FORECAST) or []
    return [value] if isinstance(value, str) else list(value)


def homes(conf: dict[str, Any]) -> list[dict[str, Any]]:
    """The settings of every home battery, in the same way."""
    return [conf, *(conf.get(CONF_BATTERIES) or [])]


def store_powers(conf: dict[str, Any]) -> list[str]:
    """The power sensors of all storages: the home batteries, then the balcony plants'."""
    return [p for p in (*(h.get(CONF_BATTERY_POWER) for h in homes(conf)), *(bank_power(x) for x in plants(conf))) if p]


def bank_pv(conf: dict[str, Any]) -> str | None:
    """The balcony modules behind a storage of their own; None without a storage."""
    return conf.get(CONF_BALCONY_PV) if conf.get(CONF_BALCONY_POWER) else None


def bank_power(conf: dict[str, Any]) -> str | None:
    """What the balcony storage gives the house; None without modules, which make it a balcony plant."""
    return conf.get(CONF_BALCONY_POWER) if conf.get(CONF_BALCONY_PV) else None


def direct_pv(conf: dict[str, Any]) -> list[str]:
    """Every PV system that feeds the house directly: also a balcony plant without a storage."""
    return [*(conf.get(CONF_PV_POWER) or []), *(x[CONF_BALCONY_PV] for x in plants(conf) if x.get(CONF_BALCONY_PV) and not bank_pv(x))]


def all_pv(conf: dict[str, Any]) -> list[str]:
    """Every PV system, the balcony plants last."""
    return [*(conf.get(CONF_PV_POWER) or []), *(x[CONF_BALCONY_PV] for x in plants(conf) if x.get(CONF_BALCONY_PV))]


# What only a battery with its own modules had, in the mapping before the balcony plant was a type.
_OLD_BANK = ("battery_pv", "battery_forecast", "battery_output", "battery_mode", "battery_max_soc", "battery_max_soc_entity")


def migrate_mapping(old: dict[str, Any]) -> dict[str, Any]:
    """Up to entry version 1.1 a balcony storage was set up as the home battery with "own modules":
    it becomes the balcony plant, and the home battery is free again."""
    if not (old.get("battery_pv") and old.get("battery_power")):
        return {k: v for k, v in old.items() if k not in _OLD_BANK}
    new = {("balcony_" + k[8:] if k.startswith("battery_") else k): v for k, v in old.items()}
    names = dict(new.get(CONF_NAMES) or {})
    # The plant has one name, kept with its modules; the storage's was the one shown.
    if own := names.pop(old["battery_power"], None):
        names[old["battery_pv"]] = own
    if CONF_NAMES in new:
        new[CONF_NAMES] = names
    return new
