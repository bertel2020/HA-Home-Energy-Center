"""The search for the base load: what was found, how often the meter reports, and what it brought two weeks later."""

from __future__ import annotations

from collections import deque
from datetime import date
import time
from typing import Any
from uuid import uuid4

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..baseload import BaseDay, compare, new_round, nights, pace, view
from ..const import CONF_GRID_POWER

MAX_FOUND = 100


class BaseLoadMixin:
    """What the house draws day and night, and where it goes."""

    def _base_init(self) -> None:
        self._base_days: dict[date, BaseDay] = {}  # read with the device check
        self._meter_times: deque[float] = deque(maxlen=60)  # when the grid meter changed last (monotonic)
        self._meter_since = time.monotonic()

    @callback
    def _note_meter(self, entity_id: str) -> None:
        if entity_id == self.conf.get(CONF_GRID_POWER):
            self._meter_times.append(time.monotonic())

    async def async_baseload(self) -> dict[str, Any]:
        """The page: base load, what is known of it, and what the last search brought."""
        result = await self.async_devices()
        if not result.get("available"):
            return result
        return {"available": True, "day": result["day"], "pace": pace(list(self._meter_times), time.monotonic(), self._meter_since),
                **view(self._base_days, self.sched["baseload"], result["devices"] or [], date.fromisoformat(result["day"]), self.away_days())}

    async def async_baseload_set(self, do: str, fid: str | None = None, name: str | None = None, w: float | None = None,
                                 off: bool | None = None) -> dict[str, Any]:
        """Keep, change or remove what was found. Nothing is switched."""
        await self.async_devices()  # the nights before it, for the comparison
        store, today = self.sched["baseload"], dt_util.now().date()
        found = store.setdefault("found", [])
        x = next((f for f in found if f["id"] == fid), None)
        name = " ".join((name or "").split())[:60] or None
        starts = bool(off) and (do == "add" or (do == "edit" and x is not None and not x["off"]))
        if do == "add" and name and w is not None and len(found) < MAX_FOUND:
            if starts:
                new_round(store, nights(self._base_days, self.away_days()), today)
            found.append({"id": uuid4().hex[:8], "name": name, "w": round(w), "off": bool(off), "at": today.isoformat()})
        elif do == "edit" and x is not None:
            if starts:
                new_round(store, nights(self._base_days, self.away_days()), today)
                x["gone"] = False
            x["name"], x["off"] = name or x["name"], x["off"] if off is None else off
        elif do == "remove" and x is not None:
            found.remove(x)
        else:
            return await self.async_baseload()
        if starts:
            store["day"] = today.isoformat()
        await self._store.async_save(self.sched)
        return await self.async_baseload()

    def _tell_base(self) -> None:
        """Once the nights since a search are in: whether the base load went down, told once."""
        store = self.sched["baseload"]
        if store.get("told") or not store.get("found"):
            return
        if (x := compare(nights(self._base_days, self.away_days()), store, self._device_day())) is None:
            return
        store["told"] = True
        self.events.add(dt_util.utcnow(), "base_less" if x["kind"] == "less" else "base_same", w=x["w"], before=x["before"], after=x["after"])
        self._store.async_delay_save(lambda: self.sched, 60)
