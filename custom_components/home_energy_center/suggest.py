"""Suggest a role mapping from the Energy dashboard.

The dashboard mostly knows energy meters (kWh); the Energy Center needs power sensors (W). Newer Home
Assistant versions store a power sensor next to grid, solar, battery and devices (`stat_rate`);
where it is missing, the power sensor of the same device stands in. The panel only fills empty
fields with the result, and the user still checks and saves it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .const import (
    CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS, CONF_CONSUMER_METERS, CONF_FEED_IN,
    CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_PRICE, CONF_PRICE_ENTITY, CONF_PV_POWER,
)

Lookup = Callable[[str], "str | None"]


def _rate(src: dict[str, Any]) -> tuple[str | None, bool]:
    """Power sensor stored with a source, and whether its sign is inverted."""
    power = src.get("power_config") or {}
    return src.get("stat_rate") or power.get("stat_rate"), bool(power.get("stat_rate_inverted"))


def suggest(
    prefs: dict[str, Any] | None,
    *,
    is_power: Callable[[str], bool],
    power_of: Lookup,
    soc_of: Lookup,
    is_price: Callable[[str], bool],
    is_meter: Callable[[str], bool] = lambda _: False,
) -> dict[str, Any]:
    """Role mapping from Energy dashboard preferences; only what could be found."""
    out: dict[str, Any] = {}
    used: set[str] = set()

    def power(rate: str | None, *energy: str | None) -> str | None:
        found = rate if rate and is_power(rate) else None
        for eid in energy:
            if found:
                break
            found = power_of(eid) if eid else None
        if found and found not in used:
            used.add(found)
            return found
        return None

    sources = (prefs or {}).get("energy_sources") or []
    grids = [s for s in sources if s.get("type") == "grid"]
    if grids:
        g = grids[0]
        # Before 2025 the grid kept its meters in flow_from / flow_to lists.
        frm = (g.get("flow_from") or [{}])[0]
        to = (g.get("flow_to") or [{}])[0]
        rate, inverted = _rate(g)
        grid = power(rate, g.get("stat_energy_from") or frm.get("stat_energy_from"))
        if grid:
            out[CONF_GRID_POWER] = grid
            if inverted:
                out[CONF_GRID_INVERT] = True
        # Only a single register per direction: one of several tariffs would miss the rest.
        for key, field, old in ((CONF_GRID_IMPORT_ENERGY, "stat_energy_from", "flow_from"),
                                (CONF_GRID_EXPORT_ENERGY, "stat_energy_to", "flow_to")):
            found = [e for s in grids for e in [s.get(field), *(f.get(field) for f in s.get(old) or [])] if e]
            if len(found) == 1 and is_meter(found[0]):
                out[key] = found[0]
        price_entity = g.get("entity_energy_price") or frm.get("entity_energy_price")
        price = g.get("number_energy_price") if g.get("number_energy_price") is not None else frm.get("number_energy_price")
        feed_in = g.get("number_energy_price_export")
        if feed_in is None:
            feed_in = to.get("number_energy_price")
        if price_entity and is_price(price_entity):
            out[CONF_PRICE_ENTITY] = price_entity
        elif price is not None:
            out[CONF_PRICE] = round(float(price) * 100, 2)  # EUR/kWh -> ct/kWh
        if feed_in is not None:
            out[CONF_FEED_IN] = round(float(feed_in) * 100, 2)

    pv = [p for s in sources if s.get("type") == "solar" and (p := power(_rate(s)[0], s.get("stat_energy_from")))]
    if pv:
        out[CONF_PV_POWER] = pv

    bats = [s for s in sources if s.get("type") == "battery"]
    if bats:
        b = bats[0]
        rate, inverted = _rate(b)
        bat = power(rate, b.get("stat_energy_from"), b.get("stat_energy_to"))
        if bat:
            out[CONF_BATTERY_POWER] = bat
            if inverted:
                out[CONF_BATTERY_INVERT] = True
            soc = soc_of(bat) or soc_of(b.get("stat_energy_from") or "")
            if soc:
                out[CONF_BATTERY_SOC] = soc
        # The dashboard's "from" is what leaves the battery, "to" what goes in. Only one battery: several would not add up.
        # The two work as a pair only: one alone is not proposed.
        if len(bats) == 1:
            pair = {key: eid for key, field in ((CONF_BATTERY_DISCHARGE_ENERGY, "stat_energy_from"), (CONF_BATTERY_CHARGE_ENERGY, "stat_energy_to"))
                    if (eid := b.get(field)) and is_meter(eid)}
            if len(pair) == 2:
                out.update(pair)

    # Devices measured inside another device (included_in_stat) would be counted twice.
    devices = [d for d in (prefs or {}).get("device_consumption") or [] if not d.get("included_in_stat")]
    consumers: list[str] = []
    counters: dict[str, str] = {}
    for d in devices:
        if found := power(d.get("stat_rate"), d.get("stat_consumption")):
            consumers.append(found)
            if (meter := d.get("stat_consumption")) and is_meter(meter):
                counters[found] = meter
    if consumers:
        out[CONF_CONSUMERS] = consumers
    if counters:
        out[CONF_CONSUMER_METERS] = counters
    return out
