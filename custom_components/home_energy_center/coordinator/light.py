"""The energy light: worked out twice a minute for its sensor and the panel."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..trafficlight import Hold, Light, as_dict, hours_ahead, judge
from .common import _LOGGER

MEAN = timedelta(minutes=5)  # the surplus of now is the mean of this time
WAITING = timedelta(minutes=10)  # after a start prices and forecast may still come; after that there are none


class LightMixin:
    """Whether now is a good moment to switch something on."""

    def _light_init(self) -> None:
        self.light: dict[str, Any] | None = None  # None: cannot tell
        self.light_now: Light | None = None  # the same, for the message about cheap hours
        self._light_hold = Hold()
        self._light_spare: deque[tuple[datetime, float]] = deque()
        self._light_from = dt_util.utcnow()
        self._light_failed = False

    def _spare_mean(self, now: datetime) -> float | None:
        """Solar power nothing uses at the moment (a battery charging does not count as use), mean of 5 minutes."""
        s, seen = self.data, self._light_spare
        if s is None or s.house is None:
            seen.clear()
            return None
        seen.append((now, max(0.0, s.pv_total - s.bank_dc - s.house)))
        while now - seen[0][0] > MEAN:
            seen.popleft()
        return sum(w for _, w in seen) / len(seen)

    @callback
    def _check_light(self) -> None:
        """A fault in here must never keep the control from running."""
        now, light = dt_util.utcnow(), None
        try:
            spare = self._spare_mean(now)
            rows = (self._history[2] if self._history else {}).get("hours") or []
            light = judge(hours_ahead(rows, self.feed_in_function(), now, spare, self.price_measured()), now,
                          lambda color: self._light_hold.show(color, now) or color)
        except Exception:  # noqa: BLE001
            if not self._light_failed:  # once, not every 30 s
                _LOGGER.exception("Could not work out the energy light")
            self._light_failed = True
        else:
            self._light_failed = False
        if light is None:
            self._light_hold.show(None, now)
        self.light_now = light
        was, self.light = self.light, as_dict(light) if light else None
        if (was or {}).get("color") != (self.light or {}).get("color"):
            self.async_update_listeners()

    def light_payload(self) -> dict[str, Any] | None:
        """For the panel. "color" None: the values are still to come; nothing at all: there are none."""
        if self.light is None:
            return {"color": None} if dt_util.utcnow() - self._light_from < WAITING else None
        entity = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.config_entry.entry_id}_energy_light")
        return {**self.light, "entity": entity}
