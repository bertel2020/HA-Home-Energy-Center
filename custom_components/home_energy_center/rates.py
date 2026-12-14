"""Earlier tariffs: which prices applied on which day. Plain Python, no Home Assistant imports.

The settings hold the newest tariff and since when it applies (``tariff_from``); the ones before it are
a list of {from, price, feed_in, base_fee}. A tariff applies until the next one begins, so one entered
ahead of time takes over on its day. The oldest also counts for everything before it. What an earlier
tariff leaves open is as in the newest.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable
from datetime import date, datetime, tzinfo
from typing import Any

RateAt = Callable[[datetime], float]
PER_EUR = {"price": 100, "feed_in": 100, "base_fee": 1}  # prices are in ct, the base fee in EUR


class Tariffs:
    """The tariffs before the newest one."""

    def __init__(self, conf: dict[str, Any], tz: tzinfo) -> None:
        rows, newest = conf.get("tariffs") or [], conf.get("tariff_from")
        self._tz = tz
        self._rows = sorted(rows, key=lambda r: r.get("from") or "") if newest else []
        # Where the second tariff, the third and at last the newest begin.
        self._starts = [date.fromisoformat(d) for d in (*(r["from"] for r in self._rows[1:]), newest)] if self._rows else []

    def has(self, key: str) -> bool:
        return any(r.get(key) is not None for r in self._rows)

    def rate(self, key: str, t: datetime) -> float | None:
        """An earlier tariff's EUR/kWh (base_fee: EUR a month) at that time; None: as in the newest."""
        if not self._rows:
            return None
        i = bisect_right(self._starts, t.astimezone(self._tz).date())
        value = self._rows[i].get(key) if i < len(self._rows) else None
        return None if value is None else float(value) / PER_EUR[key]

    def at(self, key: str, newest: float) -> RateAt:
        """The rate per hour, with the newest tariff's value given."""
        def rate_at(t: datetime) -> float:
            value = self.rate(key, t)
            return newest if value is None else value
        return rate_at


def problem(conf: dict[str, Any]) -> bool:
    """Whether the dates leave open which tariff applies when."""
    rows = conf.get("tariffs") or []
    if not rows:
        return False
    newest, starts = conf.get("tariff_from"), [r.get("from") or "" for r in rows]
    return not newest or len(set(starts)) != len(starts) or max(starts) >= newest
