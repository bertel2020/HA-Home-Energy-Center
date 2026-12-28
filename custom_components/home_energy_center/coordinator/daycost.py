"""Why a day cost more or less than usual, kept as long as nothing about it changes."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from ..const import CONF_GRID_POWER
from ..daycost import async_day_why

MAX_KEPT = 31


class DayCostMixin:
    """The finished days against the usual ones."""

    def _daycost_init(self) -> None:
        self._why_lock = asyncio.Lock()
        self._why: tuple[Any, dict[date, dict[str, Any]]] = (None, {})  # (the day it was worked out on, by day)

    async def async_day_why(self, day: date) -> dict[str, Any]:
        """Only a day that is over; the recorder has its last hour a few minutes after midnight."""
        today = self._device_day()
        if day >= today or not self.conf.get(CONF_GRID_POWER) or "recorder" not in self.hass.config.components:
            return {"available": False, "reason": "running" if day >= today else "setup"}
        async with self._why_lock:
            if self._why[0] != today:
                self._why = (today, {})
            kept = self._why[1]
            if day not in kept:
                result = await async_day_why(self.hass, self, day)
                if len(kept) >= MAX_KEPT:
                    kept.pop(next(iter(kept)))
                kept[day] = result
            return kept[day]
