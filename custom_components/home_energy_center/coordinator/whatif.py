"""What if: the past year with more modules or a bigger battery, worked out once a day."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..balance import _async_means
from ..const import CONF_PRICE_ENTITY
from ..history import price_function
from ..roles import all_pv
from ..source import within_budget
from ..tariff_data import WINDOW_DAYS, own_tariff_is_dynamic
from ..whatif import evaluate, tank_of
from .charges import BALANCE_LAG


class WhatIfMixin:
    """What a bigger plant would have made of the measured hours."""

    def _whatif_init(self) -> None:
        self._whatif: tuple[Any, dict[str, Any]] | None = None
        self._whatif_lock = asyncio.Lock()

    async def async_whatif(self) -> dict[str, Any]:
        """All choices at once: the page only looks them up."""
        if "recorder" not in self.hass.config.components:
            return {"available": False, "reason": "recorder"}
        if not all_pv(self.conf):
            return {"available": False, "reason": "pv"}
        # The recorder has yesterday's last hour a few minutes after midnight.
        end = dt_util.start_of_local_day(dt_util.as_local(dt_util.utcnow() - BALANCE_LAG))
        start = dt_util.start_of_local_day(end.date() - timedelta(days=WINDOW_DAYS))
        # Without a capacity in the settings the one the plant check measured stands in.
        measured = {x["id"]: x.get("take") or x.get("now") for x in self._plant_rows or [] if x["kind"] == "store" and not x["balcony"]}
        tank = tank_of(self.conf, [b.settings() for b in self.batteries], measured, self.car_help())
        feed = self.feed_in_function()
        dynamic = own_tariff_is_dynamic(self.hass, self.conf)
        key = (end, self.source.key(self.conf), repr(tank), feed(dt_util.utcnow()), None if self.conf.get(CONF_PRICE_ENTITY) else self.newest_price(), dynamic)
        async with self._whatif_lock:  # several panels at once: worked out once
            if self._whatif is None or self._whatif[0] != key:
                with within_budget(self.source.budget):
                    means, _ = await _async_means(self.hass, self.conf, start, end, self.source)
                got = await self.hass.async_add_executor_job(
                    evaluate, self.conf, means, start, end, dt_util.get_default_time_zone(), tank, price_function(self, means), feed)
                self._whatif = (key, {"available": True, "until": (end.date() - timedelta(days=1)).isoformat(), "dynamic": dynamic, **got})
            return self._whatif[1]
