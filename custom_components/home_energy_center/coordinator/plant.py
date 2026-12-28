"""The plant check: what the storages hold and the roofs yield, kept for the day, and what the user said of it."""

from __future__ import annotations

import asyncio
from datetime import date
import time
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import CONF_BALCONIES, CONF_BALCONY_PV, CONF_BATTERIES, CONF_ICONS, CONF_PV_POWER, DOMAIN
from ..plantcheck import Readings, async_read, evaluate, possible, stores_of
from ..roles import bank_pv
from .charges import BALANCE_LAG
from .common import _LOGGER

# Two years are read once a day, after the device check and the prepayment check had their first try.
FIRST_AFTER_S = 540.0
AGAIN_AFTER_S = 3600.0
CAPACITY_KWH = (0.1, 250.0)  # as in the settings


class PlantCheckMixin:
    """Which storage holds less than a year ago, and which roof yields less."""

    def _plant_init(self) -> None:
        self._plant_read: tuple[date, Readings] | None = None  # (day it counts up to, what was read)
        self._plant_rows: list[dict[str, Any]] | None = None  # what the plant check made of it
        self._plant_lock = asyncio.Lock()
        self._plant_next = time.monotonic() + FIRST_AFTER_S

    @staticmethod
    def _plant_day() -> date:
        """The recorder has yesterday's last hour a few minutes after midnight."""
        return dt_util.as_local(dt_util.utcnow() - BALANCE_LAG).date()

    def _plant_names(self) -> dict[str, dict[str, Any]]:
        """Name and symbol of every storage and balcony plant, and a storage's figures in the settings."""
        syms, out = self.conf.get(CONF_ICONS) or {}, {}
        units = {**{b.store_id or "battery": b for b in self.batteries}, **{p.store_id or "balcony": p for p in self.plants}}
        for s in stores_of(self.conf):
            now = units[s.id].settings()  # an entity's value where one is set
            out[s.id] = {"name": units[s.id].balcony_name() if s.balcony else self.label_of(s.power), "sym": None,
                         "set": now.get(s.capacity_key), "eta_set": now.get(s.efficiency_key)}
        for p in self.plants:
            if own := p.conf.get(CONF_BALCONY_PV):
                out[own] = {"name": p.balcony_name(), "sym": syms.get(own) or "balcony", "store": bool(bank_pv(p.conf))}
        return out

    async def _async_rate_plant(self) -> None:
        """Work out the figures from what was read; forgets what was called all right once it is back to normal."""
        today, got = self._plant_read
        memo = self.sched["plant"]
        rows = await self.hass.async_add_executor_job(
            evaluate, got, dict(self.conf), today, {k: dict(v) for k, v in memo.items()}, dt_util.get_default_time_zone())
        names, syms = self._plant_names(), self.conf.get(CONF_ICONS) or {}
        price, feed = self.price_eur_kwh(), self.feed_in_eur_kwh() or 0.0
        changed = False
        for x in rows:
            x.update(names.get(x["id"]) or {"name": self.label_of(x["id"]), "sym": syms.get(x["id"])})
            lost, sent = x.pop("lost_kwh", None), x.pop("lost_sent", None)
            # What is missing would have been fed in or used, in the share it was in the good year.
            x["lost"] = {"kwh": lost, "eur": None if price is None or sent is None else round(lost * (sent * feed + (1 - sent) * price), 2)} if lost else None
            # Since when it is less is kept: the next reading has to reach back before that.
            mine = {**memo.get(x["id"], {})}
            mine.pop("since", None)
            if x["since"]:
                mine["since"] = x["since"]
            elif x["state"] in ("ok", "watch"):
                mine.pop("fine", None)
            elif x["state"] in ("few", "held") and memo.get(x["id"], {}).get("since"):
                mine["since"] = memo[x["id"]]["since"]  # no verdict right now is no all-clear
            if mine != memo.get(x["id"], {}):
                changed = True
                memo[x["id"]] = mine
                if not mine:
                    del memo[x["id"]]
        for x in rows:
            if x["other"]:
                x["other"]["name"] = next(y["name"] for y in rows if y["id"] == x["other"]["id"])
        if changed:
            self._store.async_delay_save(lambda: self.sched, 60)
        self._plant_rows = rows

    def _plant_result(self) -> dict[str, Any]:
        return {"available": True, "day": self._plant_read[0].isoformat(), "parts": self._plant_rows}

    async def async_plant(self) -> dict[str, Any]:
        """Every storage and PV system with its comparison; read once a day."""
        if "recorder" not in self.hass.config.components:
            return {"available": False, "reason": "recorder"}
        today = self._plant_day()
        async with self._plant_lock:  # several panels and the background at once: read once
            if self._plant_read is None or self._plant_read[0] != today:
                parts = {s.id for s in stores_of(self.conf)} | set(self.conf.get(CONF_PV_POWER) or [])
                since = [date.fromisoformat(m["since"]) for k, m in self.sched["plant"].items() if k in parts and m.get("since")]
                self._plant_read = (today, await async_read(self.hass, self.conf, today, since))
                await self._async_rate_plant()
                self.async_update_listeners()  # the notice depends on it
            return self._plant_result()

    async def async_plant_say(self, part: str, do: str, on: bool) -> dict[str, Any]:
        """What the user says of a part: "fine" (it is all right as it is) or "restart" (compare anew from today on), or takes that back."""
        await self.async_plant()
        async with self._plant_lock:
            row = next((x for x in self._plant_rows or [] if x["id"] == part), None)
            if row is not None and row["state"] != "show":
                memo = self.sched["plant"]
                mine = dict(memo.get(part, {}))
                if do == "restart":
                    # What was said before is kept, to undo it.
                    mine = {"from": self._plant_read[0].isoformat(), "was": {k: v for k, v in mine.items() if k != "was"}} if on else mine.get("was", {})
                elif not on:
                    mine.pop("fine", None)
                elif row["state"] == "high":
                    mine["fine"] = 1 + row["pct"] / 100
                memo[part] = mine
                await self._async_rate_plant()
                await self._store.async_save(self.sched)
                self.async_update_listeners()
            return self._plant_result()

    @callback
    def plant_capacity(self, part: str, kwh: float | None) -> None:
        """Enter a storage's capacity in the settings (None: none, to undo it); the entry reloads itself."""
        role = next((s for s in stores_of(self.conf) if s.id == part and s.fixed), None)
        if role is None:
            raise ValueError("no such storage with a capacity of its own")
        options = dict(self.config_entry.options or self.config_entry.data)

        def put(own: dict[str, Any]) -> dict[str, Any]:
            rest = {k: v for k, v in own.items() if k != role.capacity_key}
            return rest if kwh is None else {**rest, role.capacity_key: kwh}

        if part in ("battery", "balcony"):
            options = put(options)
        else:
            key = CONF_BALCONIES if role.balcony else CONF_BATTERIES
            options[key] = [put(x) if x["id"] == part else x for x in options[key]]
        self.hass.config_entries.async_update_entry(self.config_entry, data={}, options=options)

    def plant_low(self) -> list[dict[str, Any]]:
        """The parts worth a notice, as far as they are known already."""
        return [x for x in self._plant_rows or [] if x["state"] == "high"]

    @callback
    def _check_plant(self) -> None:
        """Every tick: once a day in the background, so the notice comes without the page being opened."""
        if (not self.hass.is_running or not possible(self.conf) or "recorder" not in self.hass.config.components
                or time.monotonic() < self._plant_next or (self._plant_read and self._plant_read[0] == self._plant_day())):
            return
        self._plant_next = time.monotonic() + AGAIN_AFTER_S
        self.config_entry.async_create_background_task(self.hass, self._async_check_plant(), f"{DOMAIN} plant check")

    async def _async_check_plant(self) -> None:
        try:
            await self.async_plant()
        except Exception:  # noqa: BLE001 - a broken check must not take anything else down
            _LOGGER.warning("The plant check could not be worked out", exc_info=True)
