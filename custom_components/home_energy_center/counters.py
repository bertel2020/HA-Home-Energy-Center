"""Energy and cost counters that only ever add up: plain Python, no Home Assistant imports.

Each reading holds until the next one, like in the charging sessions. The house load is split by
the same mix the panel shows, so sun, battery and grid always add up to the house. Money is counted
at the price of the moment: a new tariff never changes what was counted before.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import math
from typing import Any

from .model import Snapshot

MAX_GAP = timedelta(minutes=15)  # readings further apart: only this much is counted

KWH = ("pv", "grid_import", "grid_export", "house", "house_solar", "house_battery", "house_grid", "battery_in", "battery_out",
       "ev", "ev_solar", "ev_battery", "ev_grid")
EUR = ("grid_cost", "feed_in_revenue", "savings", "ev_cost")


def rates(snap: Snapshot, price: float, feed_in: float) -> dict[str, float] | None:
    """Per hour: kWh of each flow and EUR of each amount; only the PV yield and the grid while the house load is unknown."""
    # Counted whether or not the house load is known: they come straight from the meters.
    # Not counted when the grid was only worked out from the house meter: no guess goes into the dashboard.
    grid_in, grid_out = (0.0, 0.0) if snap.estimated else (snap.grid_import or 0.0, snap.grid_export or 0.0)
    base = {"pv": snap.pv_total / 1000, "grid_import": grid_in / 1000, "grid_export": grid_out / 1000}
    if snap.house is None:
        return base
    house, ev = snap.house / 1000, snap.ev / 1000
    # Without a mix nothing is known to be free: the same as in the balance.
    sun, battery, grid = (snap.mix.sun, snap.mix.battery, snap.mix.grid) if snap.mix else (0.0, 0.0, 1.0)
    # The same grid values as the kWh counters: the euro counters never run ahead of them.
    cost = grid_in / 1000 * price
    revenue = grid_out / 1000 * feed_in
    return {
        **base, "house": house, "house_solar": house * sun, "house_battery": house * battery, "house_grid": house * grid,
        "battery_in": snap.battery_charge / 1000, "battery_out": snap.battery_discharge / 1000,
        "ev": ev, "ev_solar": ev * sun, "ev_battery": ev * battery, "ev_grid": ev * grid,
        "grid_cost": cost, "feed_in_revenue": revenue, "ev_cost": ev * grid * price,
        # Against buying every kWh; goes down while the grid fills the battery.
        "savings": house * price - cost + revenue,
    }


class Counters:
    """Totals since the Energy Center started counting."""

    def __init__(self, stored: Any = None) -> None:
        self.totals: dict[str, float] = dict.fromkeys((*KWH, *EUR), 0.0)
        if isinstance(stored, dict):
            for key in self.totals:
                value = stored.get(key)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    self.totals[key] = float(value)
        self._last: tuple[datetime, dict[str, float] | None] | None = None

    def observe(self, now: datetime, snap: Snapshot | None, price: float, feed_in: float) -> bool:
        """Count what the last reading amounts to up to now, then hold this one. True: something was added."""
        last, self._last = self._last, (now, rates(snap, price, feed_in) if snap is not None else None)
        if last is None or last[1] is None:
            return False
        hours = min(max(now - last[0], timedelta(0)), MAX_GAP).total_seconds() / 3600
        if hours <= 0:
            return False
        for key, rate in last[1].items():
            self.totals[key] += rate * hours
        return True
