"""Constants for Energy Cockpit."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "energy_cockpit"
NAME: Final = "Energy Cockpit"

# Role mapping keys (config entry data / options)
CONF_GRID_POWER: Final = "grid_power"
CONF_GRID_INVERT: Final = "grid_invert"
CONF_HOUSE_POWER: Final = "house_power"
CONF_PV_POWER: Final = "pv_power"
CONF_BATTERY_POWER: Final = "battery_power"
CONF_BATTERY_INVERT: Final = "battery_invert"
CONF_BATTERY_SOC: Final = "battery_soc"
CONF_EV_POWER: Final = "ev_power"
CONF_EV_SOC: Final = "ev_soc"
CONF_EV_CAPACITY: Final = "ev_capacity"
CONF_CONSUMERS: Final = "consumers"
CONF_PRICE_ENTITY: Final = "price_entity"
CONF_PRICE: Final = "price"
CONF_FEED_IN: Final = "feed_in"
CONF_STALE_MINUTES: Final = "stale_minutes"

DEFAULT_PRICE_CT: Final = 30.0
DEFAULT_FEED_IN_CT: Final = 8.0

# Minutes without any report after which the grid meter counts as offline. 0 = off, because
# many integrations only write a state when the value changes.
DEFAULT_STALE_MINUTES: Final = 0
# Re-check staleness even when nothing changes.
STALE_CHECK_INTERVAL_S: Final = 30
# Coalesce bursts of state changes into one recalculation.
REFRESH_COOLDOWN_S: Final = 1.0

PANEL_URL: Final = "energy-cockpit"
PANEL_ELEMENT: Final = "energy-cockpit-panel"
PANEL_ICON: Final = "mdi:transit-connection-variant"
STATIC_URL: Final = "/energy_cockpit_static"

WS_SUBSCRIBE: Final = f"{DOMAIN}/subscribe"
WS_HISTORY: Final = f"{DOMAIN}/history"
HISTORY_TTL_S: Final = 300
SIGNAL_UPDATE: Final = f"{DOMAIN}_update"

# Price units -> factor to EUR/kWh
PRICE_UNITS: Final = {
    "eur/kwh": 1.0, "€/kwh": 1.0, "ct/kwh": 0.01, "cent/kwh": 0.01, "c/kwh": 0.01,
    "eur/mwh": 0.001, "€/mwh": 0.001,
}
