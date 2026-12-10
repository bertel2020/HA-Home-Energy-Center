"""Own wallbox control: start, stop and the charging current from the charge mode.

Plain Python without Home Assistant imports, so it can be tested on its own. The coordinator
feeds it every 30 seconds and carries out what it decides.

- "off": not charging.
- "now": charging with the highest current.
- "pv": only with what would otherwise go to the grid. It starts once the solar surplus
  carries the smallest current for a while and stops once it has been missing for a while,
  so a passing cloud neither starts nor stops the car.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

VOLTS = 230.0
START_DELAY_S = 60.0
STOP_DELAY_S = 180.0


def available_w(ev_w: float | None, grid_w: float | None, battery_w: float | None) -> float | None:
    """Power the car could take without grid import: what it takes now plus the export.

    grid: + import, - export. A home battery that discharges would only move its charge into
    the car, so that counts against the car.
    """
    if grid_w is None:
        return None
    return (ev_w or 0.0) - grid_w - max(0.0, battery_w or 0.0)


def max_amps(entity_max: float, phases: int, max_kw: float | None) -> int:
    """The highest current: the entity's maximum, limited by the configured charging power."""
    amps = math.floor(entity_max)
    if max_kw:
        # 11 kW is 16 A on three phases (11.04 kW): a little tolerance for the rounded figure.
        amps = min(amps, math.floor(max_kw * 1000 / (VOLTS * phases) * 1.01))
    return amps


@dataclass(slots=True)
class Decision:
    on: bool
    amps: int


@dataclass(slots=True)
class Charger:
    """What the solar control remembers between two runs."""

    enough_since: float | None = None
    short_since: float | None = None

    def reset(self) -> None:
        self.enough_since = self.short_since = None

    def decide(
        self, *, mode: str, now: float, avail_w: float | None, phases: int, min_a: int, max_a: int,
        is_on: bool, full: bool,
    ) -> Decision:
        """Whether to charge and with which current. now: monotonic seconds."""
        if mode == "off" or full:
            self.reset()
            return Decision(False, min_a)
        if mode == "now":
            self.reset()
            return Decision(True, max_a)
        amps = math.floor(avail_w / (VOLTS * phases)) if avail_w is not None else 0
        if amps >= min_a:
            self.short_since = None
            if not is_on:
                if self.enough_since is None:
                    self.enough_since = now
                if now - self.enough_since < START_DELAY_S:
                    return Decision(False, min_a)
            self.enough_since = None
            return Decision(True, min(max_a, amps))
        self.enough_since = None
        if not is_on:
            return Decision(False, min_a)
        if self.short_since is None:
            self.short_since = now
        if now - self.short_since >= STOP_DELAY_S:
            self.short_since = None
            return Decision(False, min_a)
        return Decision(True, min_a)  # keep going at the smallest current for a while
