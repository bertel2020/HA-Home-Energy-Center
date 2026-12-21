"""Grid fees by the time of day (§14a EnWG, module 3). Plain Python, no Home Assistant imports.

With module 3 the grid operator charges a high (HT), standard (ST) and low (NT) fee per kWh, each in
windows of the day it publishes, in the quarters of the year it names; outside them the standard
fee applies. The tariff's price already holds the standard fee, so what changes is the difference:
HT adds, NT takes off. The fees are entered net, as the operator's price sheet gives them, and the
VAT is added here. It applies to everything drawn at the meter (one meter for the house).

Settings (``grid_fee``): {from: "YYYY-MM-DD", st, ht, nt: ct/kWh net, vat: %, quarters: [1..4],
windows: [{level: "ht" | "nt", from: "HH:MM", to: "HH:MM"}]}. A window whose end is not after its
start runs past midnight; "24:00" or "00:00" as the end is midnight.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

CONF_GRID_FEE = "grid_fee"
LEVELS = ("ht", "nt")
DEFAULT_VAT = 19.0
DAY_MIN = 24 * 60


def _minutes(text: str) -> int:
    """Minutes since midnight from "HH:MM"; "24:00" is the end of the day."""
    h, m = text.split(":")
    value = int(h) * 60 + int(m)
    if not 0 <= value <= DAY_MIN or int(m) >= 60:
        raise ValueError(text)
    return value


def spans(window: dict[str, Any]) -> list[tuple[int, int]]:
    """The minutes of the day a window covers, as [start, end) pieces (two when it runs past midnight)."""
    a, z = _minutes(window["from"]) % DAY_MIN, _minutes(window["to"])
    if a == z:
        raise ValueError("a window without length")
    if z == 0:
        z = DAY_MIN
    return [(a, z)] if z > a else [(a, DAY_MIN), (0, z)]


def problem(conf: dict[str, Any]) -> str | None:
    """What makes the settings unusable: None when they are fine (or not set)."""
    x = conf.get(CONF_GRID_FEE)
    if not x:
        return None
    try:
        pieces = [(lv, p) for w in x.get("windows") or [] for lv, p in ((w["level"], s) for s in spans(w))]
    except (KeyError, ValueError, AttributeError):
        return "grid_fee_windows"
    if any(lv not in LEVELS for lv, _ in pieces):
        return "grid_fee_windows"
    if any(a == z for _, (a, z) in pieces):
        return "grid_fee_windows"
    ordered = sorted(p for _, p in pieces)
    if any(b[0] < a[1] for a, b in zip(ordered, ordered[1:])):
        return "grid_fee_overlap"
    need = {lv for lv, _ in pieces}
    if any(x.get(lv) is None for lv in ("st", *need)):
        return "grid_fee_values"
    return None


class GridFee:
    """The difference to the standard fee at a point in time, in EUR/kWh with VAT."""

    def __init__(self, conf: dict[str, Any], tz: tzinfo) -> None:
        x = conf.get(CONF_GRID_FEE) or {}
        self._tz = tz
        self.on = bool(x) and problem(conf) is None and x.get("st") is not None and bool(x.get("windows"))
        if not self.on:
            return
        vat = 1 + float(x.get("vat", DEFAULT_VAT)) / 100
        st = float(x["st"])
        self._delta = {lv: (float(x[lv]) - st) * vat / 100 for lv in LEVELS if x.get(lv) is not None}
        self._pieces = [(w["level"], s) for w in x["windows"] for s in spans(w)]
        self._quarters = set(x.get("quarters") or (1, 2, 3, 4))
        self._from = date.fromisoformat(x["from"]) if x.get("from") else None

    def level(self, t: datetime) -> str | None:
        """"ht", "st" or "nt" at that moment; None when module 3 does not apply (before its day, a quarter without it)."""
        if not self.on:
            return None
        local = t.astimezone(self._tz)
        if (self._from and local.date() < self._from) or (local.month - 1) // 3 + 1 not in self._quarters:
            return None
        m = local.hour * 60 + local.minute
        return next((lv for lv, (a, z) in self._pieces if a <= m < z), "st")

    def shift(self, t: datetime) -> float:
        """EUR/kWh to add to the tariff's price at that moment."""
        lv = self.level(t)
        return self._delta.get(lv, 0.0) if lv else 0.0

    def hour_shift(self, t: datetime) -> float:
        """The mean over the four quarters of the hour that begins at ``t``."""
        if not self.on:
            return 0.0
        return sum(self.shift(t + timedelta(minutes=15 * q)) for q in range(4)) / 4

    def varies(self, start: datetime, hours: int = 24) -> bool:
        """Whether the price changes by the time of day in the hours from ``start``."""
        if not self.on:
            return False
        seen = {round(self.hour_shift(start + timedelta(hours=k)), 6) for k in range(hours)}
        return len(seen) > 1
