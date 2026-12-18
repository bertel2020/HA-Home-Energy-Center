"""Past day-ahead prices from Energy-Charts (Fraunhofer ISE), only when the user allowed it.

Only the bidding zone and the dates are sent. Data: Bundesnetzagentur | SMARD.de, CC BY 4.0.
What was fetched once is kept, past prices do not change.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL = "https://api.energy-charts.info/price"
ZONES = {"DE": "DE-LU", "LU": "DE-LU", "AT": "AT"}
KEEP = timedelta(days=400)
TIMEOUT_S = 30
RETRY_S = 3600
RETRY_MAX_S = 86400


def spot_zone(hass: HomeAssistant) -> str | None:
    return ZONES.get(hass.config.country or "")


def spot_store(hass: HomeAssistant) -> Store:
    return Store(hass, 1, f"{DOMAIN}.spot")


def hourly(payload: dict[str, Any]) -> dict[int, float]:
    """The answer (EUR/MWh per quarter or hour) as EUR/kWh per hour, keyed by epoch seconds."""
    got: dict[int, list[float]] = {}
    for t, price in zip(payload.get("unix_seconds") or [], payload.get("price") or []):
        if price is not None:
            got.setdefault(int(t) // 3600 * 3600, []).append(float(price) / 1000)
    return {t: round(sum(v) / len(v), 6) for t, v in got.items()}


def _retry_after(value: str | None) -> float:
    """Seconds to wait after a 429: what the server asks for, within an hour and a day."""
    try:
        return min(RETRY_MAX_S, max(RETRY_S, float(value or 0)))
    except ValueError:
        return RETRY_S


class SpotHistory:
    """The fetched prices, kept in storage."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = spot_store(hass)
        self._data: dict[str, Any] | None = None
        self._tried: float | None = None
        self._wait = RETRY_S
        self._lock = asyncio.Lock()
        self.failed = False

    def info(self) -> dict[str, Any]:
        """For the diagnostics: what is kept and whether the last fetch failed."""
        data = self._data or {}
        return {"zone": data.get("zone"), "hours_kept": len(data.get("prices") or {}), "from": data.get("from"),
                "last_fetch_failed": self.failed, "next_try_after_s": self._wait}

    async def async_prices(self, zone: str, start: datetime) -> dict[datetime, float]:
        """Hourly prices from ``start`` to today, fetching what is missing (at most once an hour)."""
        async with self._lock:
            return await self._async_prices(zone, start)

    async def _async_prices(self, zone: str, start: datetime) -> dict[datetime, float]:
        if self._data is None:
            stored = await self._store.async_load()
            self._data = stored if isinstance(stored, dict) else {}
        if self._data.get("zone") != zone:
            self._data = {"zone": zone, "prices": {}, "from": None}
            self._tried = None
        prices: dict[str, float] = self._data["prices"]
        now = dt_util.utcnow()
        newest = max(map(int, prices), default=None)
        begin = None
        if newest is None or self._data["from"] is None or self._data["from"] > start.date().isoformat():
            begin = start
        elif newest < (now - timedelta(hours=12)).timestamp():
            begin = dt_util.utc_from_timestamp(newest)
        if begin is not None and (self._tried is None or time.monotonic() - self._tried >= self._wait):
            self._tried = time.monotonic()
            got = await self._async_fetch(zone, begin, now)
            self.failed = not got   # an empty answer is as good as none
            if got:
                prices.update({str(t): p for t, p in got.items()})
                oldest = (now - KEEP).timestamp()
                for key in [k for k in prices if int(k) < oldest]:
                    del prices[key]
                known = self._data["from"]
                self._data["from"] = min(known, start.date().isoformat()) if known else start.date().isoformat()
                await self._store.async_save(self._data)
        return {dt_util.utc_from_timestamp(int(t)): p for t, p in prices.items()}

    async def _async_fetch(self, zone: str, start: datetime, end: datetime) -> dict[int, float] | None:
        params = {"bzn": zone, "start": start.date().isoformat(), "end": end.date().isoformat()}
        try:
            async with asyncio.timeout(TIMEOUT_S):
                response = await async_get_clientsession(self.hass).get(URL, params=params)
                if response.status == 429:
                    self._wait = _retry_after(response.headers.get("Retry-After"))
                response.raise_for_status()
                payload = await response.json(content_type=None)
                self._wait = RETRY_S
                if isinstance(payload, dict) and payload.get("deprecated"):
                    _LOGGER.warning("The Energy-Charts price endpoint is marked deprecated")
                return hourly(payload) if isinstance(payload, dict) else None
        except Exception as err:  # noqa: BLE001 - without prices the card says so
            _LOGGER.warning("Could not fetch spot prices: %s", err)
            return None
