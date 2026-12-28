"""The prepayment check: what the user pays, kept with the settings of the automation, and its result for the day."""

from __future__ import annotations

from datetime import date, datetime
import time
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import CONF_BASE_FEE, CONF_PRICE_ENTITY, DOMAIN
from ..prepay import Days, async_read_days, current, evaluate, plus_months, usual_price, year_begin
from ..source import within_budget
from .charges import BALANCE_LAG
from .common import _LOGGER

# A year is read once a day. After the device check's first try, and after a failure not at once again.
FIRST_AFTER_S = 420.0
AGAIN_AFTER_S = 3600.0


class PrepayMixin:
    """Whether the monthly payment covers the year up to the bill."""

    def _prepay_init(self) -> None:
        self._prepay_days: tuple[Any, Days] | None = None  # (day it counts up to and Zeitarchiv's state, the days)
        self._prepay: dict[str, Any] | None = None  # the result for that day
        self._prepay_next = time.monotonic() + FIRST_AFTER_S

    @staticmethod
    def _prepay_day() -> date:
        """The recorder has yesterday's last hour a few minutes after midnight."""
        return dt_util.as_local(dt_util.utcnow() - BALANCE_LAG).date()

    def _rate_prepay(self) -> None:
        """Work out the result from the days read and what is entered."""
        cfg = self.sched.get("prepay")
        if not cfg or self._prepay_days is None:
            self._prepay = None
            return
        (today, _), days = self._prepay_days
        noon = lambda d: datetime(d.year, d.month, d.day, 12, tzinfo=dt_util.get_default_time_zone())  # noqa: E731
        # A price that changes within the day: its mean of late, not the one of this very moment.
        moving = bool(self.conf.get(CONF_PRICE_ENTITY)) or self.grid_fee.on
        usual = usual_price(days, today) if moving else None
        if usual is None:
            usual = self.price_eur_kwh() if moving else self.newest_price()

        def price_on(d: date) -> float:
            rate = None if self.grid_fee.on else self.tariffs.rate("price", noon(d))
            return usual if rate is None else rate

        base = self.tariffs.at("base_fee", float(self.conf.get(CONF_BASE_FEE) or 0))
        self._prepay = {**evaluate(cfg, days, today, price_on, lambda d: base(noon(d))), "price_mean": moving}

    async def async_prepay(self) -> dict[str, Any]:
        """What is entered and what comes of it; the days are read once a day, and only with something entered."""
        if "recorder" not in self.hass.config.components:
            return {"available": False, "reason": "recorder"}
        today = self._prepay_day()
        if self.sched.get("prepay"):
            balance = await self.async_balance()
            if not balance.get("available"):
                return {"available": False}
            view = await self.longterm.async_prepare(self.conf, balance.get("first_month"), self.source)
            async with self._longterm_lock:  # several panels and the background at once: read once
                key = (today, view.key)
                if self._prepay_days is None or self._prepay_days[0] != key:
                    with within_budget(self.source.budget):
                        self._prepay_days = (key, await async_read_days(self.hass, self, view, today))
                    self._rate_prepay()
                    self.async_update_listeners()  # the notice depends on it
        return self._prepay_answer(today)

    def _prepay_answer(self, today: date) -> dict[str, Any]:
        cfg = self.sched.get("prepay")
        return {"available": True, "day": today.isoformat(), "entered": current(cfg, today) if cfg else None, "result": self._prepay,
                "base_missing": not self.conf.get(CONF_BASE_FEE)}

    async def async_prepay_set(self, data: dict[str, Any] | None) -> dict[str, Any]:
        """Keep what the user entered; None takes it back and ends the check. Answers at once: without a result
        while the days are not read yet."""
        cfg, today = None, self._prepay_day()
        if data is not None:
            begin = year_begin(data["start"], today)
            bonus = data.get("bonus")
            cfg = {
                # The day as entered: from the 31st, a shorter month would lose it for good.
                "start": data["start"].isoformat(), "n": data["n"], "year_kwh": data.get("year_kwh"),
                "pays": [{"from": plus_months(begin, p["month"]).isoformat(), "eur": p["eur"]} for p in sorted(data["pays"], key=lambda p: p["month"])],
                "bonus": {**bonus, "year": begin.isoformat()} if bonus else None,
            }
        self.sched["prepay"] = cfg
        await self._store.async_save(self.sched)
        self._rate_prepay()
        self.async_update_listeners()
        return self._prepay_answer(today)

    def prepay_short(self) -> dict[str, Any] | None:
        """The result, while the payments will not cover the year."""
        return self._prepay if self._prepay and self._prepay.get("kind") == "more" else None

    @callback
    def _check_prepay(self) -> None:
        """Every tick: once a day in the background, so the notice comes without the page being opened."""
        if (not self.hass.is_running or not self.sched.get("prepay") or "recorder" not in self.hass.config.components
                or time.monotonic() < self._prepay_next or (self._prepay_days and self._prepay_days[0][0] == self._prepay_day())):
            return
        self._prepay_next = time.monotonic() + AGAIN_AFTER_S
        self.config_entry.async_create_background_task(self.hass, self._async_check_prepay(), f"{DOMAIN} prepayment check")

    async def _async_check_prepay(self) -> None:
        try:
            await self.async_prepay()
        except Exception:  # noqa: BLE001 - a broken check must not take anything else down
            _LOGGER.warning("The prepayment check could not be worked out", exc_info=True)
