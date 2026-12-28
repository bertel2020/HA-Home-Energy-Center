"""The car check of each wallbox: worked out once a day and after a charge or a drive, and what the user said of it."""

from __future__ import annotations

from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..carcheck import bad, evaluate, keep
from ..const import CONF_EV_HEALTH, CONF_EV_ODOMETER, CONF_EV_POWER, CONF_EV_SOC
from .common import _LOGGER


class CarCheckMixin:
    """One wallbox and its car; the first one is the coordinator itself."""

    def car_health(self) -> float | None:
        """The battery's health as the car tells it, in %."""
        v = self._number(self.conf.get(CONF_EV_HEALTH))
        return v if v is not None and 0 < v <= 100 else None

    @callback
    def keep_drive(self, sample: dict[str, Any]) -> None:
        """A drive just learned: the schedule keeps the last twenty, the check needs two years."""
        self.drives = keep([*self.drives, sample], dt_util.now().date())
        self._sessions_store.async_delay_save(self._session_data, 1)

    def car_check(self) -> dict[str, Any]:
        """The check as it stands, worked out anew only when something it is made of changed."""
        today, cap, health = dt_util.now().date(), self.ev_capacity(), self.car_health()
        price = self.price_eur_kwh()
        key = (today, price is None, len(self.sessions.sessions), self.drives[-1]["at"] if self.drives else None, len(self.drives), cap, health,
               tuple(sorted(self.sched["carcheck"].items())))
        if self._carcheck is None or self._carcheck[0] != key:
            got = evaluate(self.sessions.sessions, self.drives, cap=cap, health=health, told=bool(self.conf.get(CONF_EV_HEALTH)), price=price,
                           feed=self.feed_in_eur_kwh() or 0.0, fine=self.sched["carcheck"], today=today, tz=dt_util.get_default_time_zone())
            # Back to normal: what was called all right starts anew.
            over = [k for k in self.sched["carcheck"] if got[k] and got[k]["state"] == "ok"]
            for k in over:
                del self.sched["carcheck"][k]
            if over:
                key = (*key[:-1], tuple(sorted(self.sched["carcheck"].items())))
                self._store.async_delay_save(lambda: self.sched, 60)
            self._carcheck = (key, got)
        return self._carcheck[1]

    def car_check_view(self) -> dict[str, Any]:
        """For the panel: the check and what it is missing."""
        c = self.conf
        if not c.get(CONF_EV_POWER):
            return {"available": False}
        amps = self.amp_range() if self.own_control else None
        return {"available": True, "name": self.car_name(), **self.car_check(), "soc": bool(c.get(CONF_EV_SOC)), "cap": self.ev_capacity(),
                "odometer": bool(c.get(CONF_EV_ODOMETER)), "health": bool(c.get(CONF_EV_HEALTH)), "min_amps": amps[0] if amps else None}

    async def async_car_say(self, part: str, on: bool) -> dict[str, Any]:
        """What the user says of the consumption ("drive") or the battery ("batt"): it is all right, or no longer."""
        got = self.car_check()[part]
        if not on:
            self.sched["carcheck"].pop(part, None)
        elif got and got["state"] == "high":
            self.sched["carcheck"][part] = abs(got["pct"])
        await self._store.async_save(self.sched)
        self.car_check()
        self.async_update_listeners()
        return self.car_check_view()

    def car_odd(self) -> list[dict[str, Any]]:
        """What is worth a notice."""
        if not self.conf.get(CONF_EV_POWER):
            return []
        try:
            found = bad(self.car_check())
        except Exception:  # noqa: BLE001 - a broken check must not take the payload down
            if not self._carcheck_failed:
                _LOGGER.warning("The car check could not be worked out", exc_info=True)
            self._carcheck_failed = True
            return []
        self._carcheck_failed = False
        return [{"box": self.box_id, "name": self.car_name(), "kind": kind, "pct": pct} for kind, pct in found]
