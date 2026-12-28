"""The device check: the devices' use of a year, kept for the day, and what the user called all right."""

from __future__ import annotations

from datetime import date
import time
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..baseload import BaseDay
from ..const import CONF_CONSUMERS, CONF_GROUP_OF, CONF_HP_DEVICE, CONF_ICONS, DOMAIN
from ..devicecheck import SETTLED_PCT, async_read_days, evaluate, weather_driven
from .charges import BALANCE_LAG
from .common import _LOGGER

# Two years are read once a day. Not while Home Assistant still starts, and after a failure not at once again.
FIRST_AFTER_S = 300.0
AGAIN_AFTER_S = 3600.0


class DeviceCheckMixin:
    """What every device uses in a year, and which one slowly uses more."""

    def _device_list(self) -> list[dict[str, Any]]:
        """The devices with a power sensor of their own, as the panel names them."""
        syms, group_of = self.conf.get(CONF_ICONS) or {}, self.conf.get(CONF_GROUP_OF) or {}
        return [{"id": e, "name": self.label_of(e), "icon": self.icon_of(e), "sym": syms.get(e), "group": group_of.get(e),
                 "hp": e == self.conf.get(CONF_HP_DEVICE)} for e in self.conf.get(CONF_CONSUMERS, [])]

    @staticmethod
    def _device_day() -> date:
        """The day the check counts up to; the recorder has yesterday's last hour a few minutes after midnight."""
        return dt_util.as_local(dt_util.utcnow() - BALANCE_LAG).date()

    def _rate_devices(self) -> None:
        """Work out the figures from the days read; forgets what was marked as fine once it is back to normal."""
        today, days = self._device_days
        fine = self.sched["device_fine"]
        rows = evaluate(days, self._device_list(), today, fine, self.away_days())
        done = [x["id"] for x in rows if x["id"] in fine and x["pct"] is not None and x["pct"] < SETTLED_PCT]
        for eid in done:
            del fine[eid]
        if done:
            self._store.async_delay_save(lambda: self.sched, 60)
        self._device_rows = rows

    async def async_devices(self) -> dict[str, Any]:
        """Every device with its costs and its comparison; read once a day."""
        if "recorder" not in self.hass.config.components:
            return {"available": False, "reason": "recorder"}
        today = self._device_day()
        async with self._device_lock:  # several panels and the background at once: read once
            if self._device_days is None or self._device_days[0] != today:
                base: dict[date, BaseDay] = {}
                weather = [x["id"] for x in self._device_list() if weather_driven(x)]
                self._device_days = (today, await async_read_days(self.hass, self, today, base, weather))
                self._base_days = base
                self._rate_devices()
                self._tell_base()
                self.async_update_listeners()  # the notice depends on it
        return {"available": True, "day": today.isoformat(), "devices": self._device_rows}

    async def async_device_fine(self, eid: str, fine: bool) -> dict[str, Any]:
        """The user calls a device's use all right (or takes that back)."""
        result = await self.async_devices()
        row = next((x for x in result.get("devices") or [] if x["id"] == eid), None)
        if row is None:
            return result
        if not fine:
            self.sched["device_fine"].pop(eid, None)
        elif row["n30"] is not None:
            self.sched["device_fine"][eid] = row["n30"]
        await self._store.async_save(self.sched)
        self._rate_devices()
        self.async_update_listeners()
        return {**result, "devices": self._device_rows}

    def devices_high(self) -> list[dict[str, Any]]:
        """The devices worth a notice, as far as they are known already."""
        return [x for x in self._device_rows or [] if x["high"]]

    @callback
    def _check_devices(self) -> None:
        """Every tick: once a day in the background, so the notice comes without the page being opened."""
        if (not self.hass.is_running or not (self.conf.get(CONF_CONSUMERS) or self.sched["baseload"].get("found")) or "recorder" not in self.hass.config.components
                or time.monotonic() < self._device_next or (self._device_days and self._device_days[0] == self._device_day())):
            return
        self._device_next = time.monotonic() + AGAIN_AFTER_S
        self.config_entry.async_create_background_task(self.hass, self._async_check_devices(), f"{DOMAIN} device check")

    async def _async_check_devices(self) -> None:
        try:
            await self.async_devices()
        except Exception:  # noqa: BLE001 - a broken check must not take anything else down
            _LOGGER.warning("The device check could not be worked out", exc_info=True)
