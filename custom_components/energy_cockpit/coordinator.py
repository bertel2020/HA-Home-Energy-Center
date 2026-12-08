"""Event-driven coordinator: listens to the mapped entities and recalculates the snapshot."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_FRIENDLY_NAME, ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS, CONF_EV_POWER,
    CONF_EV_SOC, CONF_FEED_IN, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_PRICE,
    CONF_EV_CAPACITY, CONF_PRICE_ENTITY, CONF_PV_POWER, CONF_STALE_MINUTES, DEFAULT_FEED_IN_CT,
    DEFAULT_PRICE_CT, DEFAULT_STALE_MINUTES, DOMAIN, HISTORY_TTL_S, PRICE_UNITS, REFRESH_COOLDOWN_S,
    STALE_CHECK_INTERVAL_S,
)
from .history import async_get_history
from .model import Inputs, Snapshot, compute, cost_rate, to_watts

_LOGGER = logging.getLogger(__name__)

type EnergyCockpitConfigEntry = ConfigEntry[EnergyCockpitCoordinator]


class EnergyCockpitCoordinator(DataUpdateCoordinator[Snapshot]):
    """Recalculate on state changes of mapped entities, never by polling."""

    config_entry: EnergyCockpitConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EnergyCockpitConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=REFRESH_COOLDOWN_S, immediate=True
            ),
        )
        # The options flow stores the complete mapping, so it replaces data instead of merging.
        self.conf: dict[str, Any] = dict(entry.options or entry.data)
        self.stale: set[str] = set()
        self.inputs: Inputs | None = None
        self.cost: float | None = None
        self.closing = False
        self.updated: str | None = None
        self._history: tuple[Any, Any, dict[str, Any]] | None = None
        self.stale_after_s = 60 * float(self.conf.get(CONF_STALE_MINUTES, DEFAULT_STALE_MINUTES))

    # ------------------------------------------------------------------ setup
    @property
    def tracked_entities(self) -> list[str]:
        """All entities whose changes trigger a recalculation."""
        c = self.conf
        ids = [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER), c.get(CONF_BATTERY_POWER),
               c.get(CONF_BATTERY_SOC), c.get(CONF_EV_POWER), c.get(CONF_EV_SOC), c.get(CONF_PRICE_ENTITY)]
        ids += c.get(CONF_PV_POWER, []) + c.get(CONF_CONSUMERS, [])
        return [i for i in dict.fromkeys(ids) if i]

    @callback
    def async_start(self) -> None:
        """Subscribe to state changes and the staleness tick."""
        self.config_entry.async_on_unload(
            async_track_state_change_event(self.hass, self.tracked_entities, self._on_change)
        )
        self.config_entry.async_on_unload(
            async_track_time_interval(
                self.hass, self._on_tick, timedelta(seconds=STALE_CHECK_INTERVAL_S)
            )
        )

    @callback
    def _on_change(self, _event: Event[EventStateChangedData]) -> None:
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    @callback
    def _on_tick(self, _now: Any) -> None:
        if self.stale_after_s and self._stale_ids() != self.stale:
            self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    # ---------------------------------------------------------------- reading
    def _state(self, entity_id: str | None) -> State | None:
        return self.hass.states.get(entity_id) if entity_id else None

    def _is_stale(self, state: State) -> bool:
        return (dt_util.utcnow() - state.last_reported).total_seconds() > self.stale_after_s

    def _stale_ids(self) -> set[str]:
        out: set[str] = set()
        if not self.stale_after_s:
            return out
        for eid in (self.conf.get(CONF_GRID_POWER), self.conf.get(CONF_HOUSE_POWER)):
            st = self._state(eid)
            if st and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN) and self._is_stale(st):
                out.add(eid)
        return out

    def _number(self, entity_id: str | None) -> float | None:
        st = self._state(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(st.state)
        except ValueError:
            return None

    def _watts(self, entity_id: str | None, invert: bool = False) -> float | None:
        st = self._state(entity_id)
        value = self._number(entity_id)
        if st is None or value is None:
            return None
        return to_watts(value, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), invert)

    def name_of(self, entity_id: str) -> str:
        """Friendly name for display, falls back to the entity id."""
        st = self._state(entity_id)
        return str(st.attributes.get(ATTR_FRIENDLY_NAME, entity_id)) if st else entity_id

    # -------------------------------------------------------------- compute
    async def _async_update_data(self) -> Snapshot:
        c = self.conf
        self.stale = self._stale_ids()
        grid_id = c.get(CONF_GRID_POWER)
        grid = None if grid_id in self.stale else self._watts(grid_id, c.get(CONF_GRID_INVERT, False))
        inputs = Inputs(
            grid=grid,
            pv={eid: self._watts(eid) for eid in c.get(CONF_PV_POWER, [])},
            battery=self._watts(c.get(CONF_BATTERY_POWER), c.get(CONF_BATTERY_INVERT, False)),
            battery_soc=self._number(c.get(CONF_BATTERY_SOC)),
            ev=self._watts(c.get(CONF_EV_POWER)),
            ev_soc=self._number(c.get(CONF_EV_SOC)),
            consumers={eid: self._watts(eid) for eid in c.get(CONF_CONSUMERS, [])},
            house_meter=None if c.get(CONF_HOUSE_POWER) in self.stale else self._watts(c.get(CONF_HOUSE_POWER)),
        )
        self.inputs = inputs
        snapshot = compute(inputs)
        self.cost = cost_rate(snapshot, self.price_eur_kwh(), self.feed_in_eur_kwh())
        self.updated = dt_util.utcnow().isoformat()
        return snapshot

    # ------------------------------------------------------------- payload
    def price_eur_kwh(self) -> float | None:
        """Current import price; an entity in ct/kWh or EUR/kWh wins over the fixed price."""
        eid = self.conf.get(CONF_PRICE_ENTITY)
        if eid:
            value = self._number(eid)
            st = self._state(eid)
            if value is None or st is None:
                return None
            factor = self.price_factor()
            return value * factor if factor is not None else None
        return float(self.conf.get(CONF_PRICE, DEFAULT_PRICE_CT)) / 100

    def price_factor(self) -> float | None:
        """Factor from the price entity's unit to EUR/kWh, None if the unit is unknown."""
        st = self._state(self.conf.get(CONF_PRICE_ENTITY))
        if st is None:
            return None
        return PRICE_UNITS.get(str(st.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower())

    async def async_history(self) -> dict[str, Any]:
        """Timeline data, cached per hour and for a few minutes (several panels share it)."""
        now = dt_util.utcnow()
        hour = now.replace(minute=0, second=0, microsecond=0)
        cached = self._history
        if cached and cached[0] == hour and (now - cached[1]).total_seconds() < HISTORY_TTL_S:
            return cached[2]
        result = await async_get_history(self.hass, self)
        self._history = (hour, now, result)
        return result

    def feed_in_eur_kwh(self) -> float:
        return float(self.conf.get(CONF_FEED_IN, DEFAULT_FEED_IN_CT)) / 100

    def payload(self) -> dict[str, Any]:
        """Everything the panel needs, JSON-serialisable."""
        snap = self.data
        inp = self.inputs
        c = self.conf
        return {
            "loaded": True,
            "snapshot": snap.as_dict() if snap else None,
            "sources": {
                "pv": [{"id": e, "name": self.name_of(e), "w": inp.pv.get(e) if inp else None}
                       for e in c.get(CONF_PV_POWER, [])],
                "battery": None if not c.get(CONF_BATTERY_POWER) else {
                    "name": self.name_of(c[CONF_BATTERY_POWER]), "soc": inp.battery_soc if inp else None},
            },
            "consumers": [{"id": e, "name": self.name_of(e), "w": inp.consumers.get(e) if inp else None}
                          for e in c.get(CONF_CONSUMERS, [])],
            "ev": None if not c.get(CONF_EV_POWER) else {
                "name": self.name_of(c[CONF_EV_POWER]), "w": inp.ev if inp else None,
                "soc": inp.ev_soc if inp else None, "capacity_kwh": c.get(CONF_EV_CAPACITY)},
            "price": self.price_eur_kwh(),
            "feed_in": self.feed_in_eur_kwh(),
            "cost_rate": self.cost,
            "stale": sorted(self.stale),
            "updated": self.updated,
        }
