"""Further storages: a balcony plant or a home battery after the first one.

The coordinator is the first of each itself: its settings are the flat keys. Every further one is a
unit here, as ``box.Wallbox`` is for the wallboxes: the same mixins on a state of its own, its own
keys over the shared settings. What the house has once it reaches through the coordinator.
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
from collections.abc import Mapping
from typing import Any

from homeassistant.helpers.storage import Store

from ..bank import Smooth, Stepper, Watch
from ..const import BALCONY_KEYS, BATTERY_KEYS, CONF_BATTERY_GRID_CHARGE, CONF_BATTERY_LOCK, CONF_BATTERY_POWER, DOMAIN
from ..model import Cell, Inputs
from .balcony import BalconyMixin
from .base import BaseMixin
from .box import BoxConf
from .wallbox import WallboxMixin

# What the control of one balcony storage remembers; the first one's is part of the house's schedule.
BANK_SCHED_DEFAULTS: dict[str, Any] = {
    # The Energy Center drives it (else a dry run), someone else set it ({"what", "at"}: it keeps out),
    # the mode it had before the Energy Center took over, and the mode to leave it in ("keep", an
    # option, None: the one before).
    "bank_on": False, "bank_foreign": None, "bank_prior": None, "bank_fallback": None, "bank_mode_sent": None,
    "bank_release": False,  # switched off and not yet handed back
    "bank_day": False,  # the battery may be used by day
}


def init_bank_state(unit: Any) -> None:
    """The memory of one balcony plant (memory only): its forecast and when it was read, what the Energy
    Center would set (dry run: nothing is sent) and the state shown in the panel."""
    unit._bank_lock = asyncio.Lock()
    unit._bank_issue = {}  # its note in the repairs, shown now
    unit._bank_fc = None
    unit._bank_parts = {}  # the same by the forecast it comes from
    unit._bank_fc_read = None
    unit._bank_step = Stepper()
    unit._bank_day = None
    unit._bank = None
    unit._bank_busy = False
    unit._bank_watch = Watch()
    unit._bank_grid = Smooth()  # the grid at night, over two minutes: the bank answers late
    unit._bank_mode_at = None  # when the Energy Center last chose the mode
    unit._bank_fail = None  # "mode" or "output": the last call failed
    unit._bank_let_go = False


def init_battery_state(unit: Any) -> None:
    """The memory of one home battery's automation (memory only)."""
    unit._house_view = None
    unit._house_lock_until = 0.0
    unit._held = (None, None)  # the hour held, and what for
    unit._bat_ahead = (set(), {})
    unit._charge_rest = 0.0
    unit._charge_was = False  # grid charging ran at the last look, since when and in which hour
    unit._charge_since = None
    unit._charge_hour = None


class _Unit(BaseMixin):
    """What every further storage shares."""

    KEYS: frozenset[str] = frozenset()

    # Read from its own settings, as the first one does.
    _fault_of = WallboxMixin._fault_of
    _temperature = WallboxMixin._temperature

    def __init__(self, hub: Any, own: Mapping[str, Any]) -> None:
        self.hub = hub
        self.store_id: str = own["id"]
        self.conf = BoxConf(hub.conf, own, self.KEYS)

    @property
    def hass(self) -> Any:
        return self.hub.hass

    @property
    def closing(self) -> bool:
        return self.hub.closing

    @property
    def data(self) -> Any:
        return self.hub.data

    @property
    def _history(self) -> Any:
        return self.hub._history

    def cell(self) -> Cell | None:
        """Its readings, from the house's."""
        inp = self.hub.inputs
        return next((c for c in inp.more if c.id == self.store_id), None) if inp is not None else None


class Plant(_Unit, BalconyMixin):
    """A further balcony plant (the first one is the coordinator itself)."""

    KEYS = BALCONY_KEYS

    def __init__(self, hub: Any, own: Mapping[str, Any]) -> None:
        super().__init__(hub, own)
        self.sched = copy.deepcopy(BANK_SCHED_DEFAULTS)
        self._store: Store[dict[str, Any]] = Store(hub.hass, 1, f"{DOMAIN}.balcony_{self.store_id}")
        init_bank_state(self)

    @property
    def config_entry(self) -> Any:
        return self.hub.config_entry

    @property
    def events(self) -> Any:
        return self.hub.events

    @property
    def inputs(self) -> Inputs | None:
        """The house's readings with this storage in the first one's place."""
        inp, cell = self.hub.inputs, self.cell()
        if inp is None:
            return None
        return dataclasses.replace(inp, bank=cell.w if cell else None, bank_soc=cell.soc if cell else None, bank_pv=cell.pv if cell else None)

    @property
    def name(self) -> str:
        return self.balcony_name()

    def bank_helps(self) -> bool:
        """It may give the car its charge: set, and full enough."""
        th, cell = self.hub.sched.get("bat_help"), self.cell()
        return th is not None and cell is not None and cell.soc is not None and cell.soc >= float(th)

    def async_update_listeners(self) -> None:
        self.hub.async_update_listeners()

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self.sched.update({k: stored[k] for k in self.sched if k in stored})


class HomeBattery(_Unit):
    """A further home battery (the first one is the coordinator itself). The house's automation
    drives it (house.HouseMixin); here are its settings, readings and memory."""

    KEYS = BATTERY_KEYS

    def __init__(self, hub: Any, own: Mapping[str, Any]) -> None:
        super().__init__(hub, own)
        init_battery_state(self)

    @property
    def name(self) -> str:
        return self.label_of(self.conf[CONF_BATTERY_POWER]) if self.conf.get(CONF_BATTERY_POWER) else self.store_id

    @property
    def house_battery_possible(self) -> bool:
        c = self.conf
        return bool(c.get(CONF_BATTERY_POWER) and (c.get(CONF_BATTERY_LOCK) or c.get(CONF_BATTERY_GRID_CHARGE)))

    @property
    def bat_on(self) -> bool:
        return bool((self.hub.sched.get("bats_on") or {}).get(self.store_id))

    @bat_on.setter
    def bat_on(self, on: bool) -> None:
        self.hub.sched["bats_on"] = {**(self.hub.sched.get("bats_on") or {}), self.store_id: on}

    def bat_reading(self) -> tuple[float | None, float | None]:
        """(power, charge level)"""
        cell = self.cell()
        return (cell.w, cell.soc) if cell else (None, None)
