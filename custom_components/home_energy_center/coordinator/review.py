"""The year in review: worked out once a day for each year that is looked at."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..devicecheck import _month_back
from ..review import async_get_review, default_year, top_device
from ..source import within_budget
from .charges import BALANCE_LAG
from .common import _LOGGER

KEPT = 6  # years held at a time


class ReviewMixin:
    """The balance of a year, day by day, and what was special about it."""

    def _review_init(self) -> None:
        self._reviews: tuple[Any, dict[int, dict[str, Any]]] = (None, {})
        self._review_lock = asyncio.Lock()

    async def async_review(self, year: int | None = None) -> dict[str, Any]:
        """The review of a year; without one the year that is worth looking back at now."""
        # The recorder has yesterday's last hour a few minutes after midnight.
        today = dt_util.as_local(dt_util.utcnow() - BALANCE_LAG).date()
        last = today - timedelta(days=1)
        balance = await self.async_balance()
        if not balance.get("available"):
            return {"available": False}
        view = await self.longterm.async_prepare(self.conf, balance.get("first_month"), self.source)
        first = view.first
        lowest = min(first.year, last.year) if first else last.year
        year = max(lowest, min(last.year, year if year is not None else default_year(last, first)))
        key = (today, self.source.key(self.conf), view.key)
        async with self._review_lock:  # several panels at once: added up once
            if self._reviews[0] != key:
                self._reviews = (key, {})
            kept = self._reviews[1]
            if year not in kept:
                with within_budget(self.source.budget):
                    got = await async_get_review(self.hass, self, view, year, today)
                got["device"] = await self._async_review_device(year, today) if got["total"] else None
                if len(kept) >= KEPT:
                    kept.pop(next(iter(kept)))
                kept[year] = got
            got = kept[year]
        total = got["total"]
        return {"available": True, "years": [lowest, last.year], **got,
                "km": self._review_km(total) if total else None, "cycles": self._review_cycles(total) if total else None}

    async def _async_review_device(self, year: int, today: Any) -> dict[str, Any] | None:
        """The device that used the most, from the device check's days; the review goes on without it."""
        if not self._device_list():
            return None
        start = today.replace(year=year, month=1, day=1)
        end = min(today, start.replace(year=year + 1))
        read_from = _month_back(today - timedelta(days=1), 23)
        if start < read_from:
            return None  # not worth reading for
        try:
            await self.async_devices()
        except Exception:  # noqa: BLE001 - only one row of the page
            _LOGGER.warning("The devices of the year could not be read", exc_info=True)
            return None
        top = top_device(self._device_days[1], start, end, read_from) if self._device_days else None
        return top and {**next((d for d in self._device_list() if d["id"] == top["id"]), {"name": self.label_of(top["id"])}), **top}

    def _review_km(self, total: dict[str, Any]) -> int | None:
        """About how far the car came with it: only for a single car whose consumption is known, not assumed."""
        kwh, cons = total.get("ev_kwh"), self.ev_consumption_base()
        if not kwh or kwh < 10 or total.get("ev_without") or self.conf.get("wallboxes") or not cons or self.cons_info()["from"] == "fixed":
            return None
        return round(kwh * self.eta() / cons * 100)

    def _review_cycles(self, total: dict[str, Any]) -> int | None:
        """How often what the storages gave would have emptied them; None while one has no capacity."""
        sizes = [x["set"] for x in self._plant_names().values() if "set" in x]
        out = total.get("battery_out_kwh")
        return round(out / sum(sizes)) if out and sizes and all(sizes) else None
