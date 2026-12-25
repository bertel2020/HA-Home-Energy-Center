"""Own wallbox control: start, stop and the charging current from the charge mode.

Plain Python without Home Assistant imports, so it can be tested on its own. The coordinator
feeds it every 30 seconds and carries out what it decides.

- "off": not charging.
- "now": charging with the highest current.
- "pv": only with what would otherwise go to the grid. It starts once the solar surplus
  carries the smallest current for a while and stops once it has been missing for a while,
  so a passing cloud neither starts nor stops the car. With a sun share below 100 % it
  starts and keeps going once the surplus carries that share of the smallest current; the
  rest of it comes from the grid.
- "minpv": always at least the smallest current, more while the sun gives more.

With a phase switch, the solar modes charge on one phase while the sun does not carry the
smallest current on three (1.4 instead of 4.1 kW at 6 A), and on three once it does for a
while. "now" always charges on three. Between two switches there is a pause.

Watch looks at what the wallbox does after a command: someone else changed it (an app, an
automation, another charge controller), or it is allowed to charge and the car takes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

VOLTS = 230.0
START_DELAY_S = 60.0
STOP_DELAY_S = 180.0
PHASE_UP_S = 300.0  # enough sun for three phases this long: up to three
PHASE_DOWN_S = 120.0  # too little for three phases this long: down to one, before the solar stop
PHASE_PAUSE_S = 600.0  # at least this long between two switches


def available_w(ev_w: float | None, grid_w: float | None, battery_w: float | None, battery_helps: bool = False,
                bank_w: float | None = None, bank_helps: bool = False,
                more: list[tuple[float, bool]] | None = None) -> float | None:
    """Power the car could take without grid import: what it takes now plus the export.

    grid: + import, - export; battery: + discharge, - charge. A home battery that discharges would
    only move its charge into the car, so that counts against the car. When the battery may help
    (full enough), its discharge no longer counts against the car and what it charges with counts
    for the car: the car goes first. ``more``: (power, may help) of every further storage.
    """
    if grid_w is None:
        return None
    out = (ev_w or 0.0) - grid_w
    for w, helps in ((battery_w or 0.0, battery_helps), (bank_w or 0.0, bank_helps), *(more or [])):
        out += -min(0.0, w) if helps else -max(0.0, w)
    return out


def max_amps(entity_max: float, phases: int, max_kw: float | None) -> int:
    """The highest current: the entity's maximum, limited by the configured charging power."""
    amps = math.floor(entity_max)
    if max_kw:
        # 11 kW is 16 A on three phases (11.04 kW): a little tolerance for the rounded figure.
        amps = min(amps, math.floor(max_kw * 1000 / (VOLTS * phases) * 1.01))
    return amps


def fallback(choice: str | None, mode: str | None) -> str:
    """What the wallbox is left with once the Energy Center no longer drives it: "keep", "min" or "stop".

    "auto" follows the charge mode: "now" goes on as it is, "minpv" keeps the smallest current
    (what it would take anyway), everything else stops, so nothing charges from the grid unasked.
    """
    if choice in ("keep", "min", "stop"):
        return choice
    return {"now": "keep", "minpv": "min"}.get(mode or "", "stop")


def failsafe_args(what: str, min_a: int, timeout_s: int) -> tuple[int, int]:
    """(timeout in s, current in A) for the wallbox's own failsafe; (0, 0) switches it off."""
    if what == "stop":
        return timeout_s, 0
    if what == "min":
        return timeout_s, min_a
    return 0, 0


@dataclass(slots=True)
class Decision:
    on: bool
    amps: int


@dataclass(slots=True)
class Charger:
    """What the solar control remembers between two runs."""

    start_s: float = START_DELAY_S  # enough sun this long: start
    stop_s: float = STOP_DELAY_S  # too little this long: stop
    share: float = 1.0  # part of the smallest current that has to come from the sun
    enough_since: float | None = None
    short_since: float | None = None
    up_since: float | None = None
    down_since: float | None = None
    switched_at: float | None = None
    prev_mode: str | None = None  # the mode of the run before: coming from grid charging, the sun has no wait to bridge

    def reset(self) -> None:
        self.enough_since = self.short_since = None  # the phase timers run on: minpv decides afresh every time

    def phases(self, *, mode: str, now: float, avail_w: float | None, current: int, min_a: int) -> int:
        """How many phases to charge on: 1 or 3. current: the phases the wallbox uses now."""
        if mode == "now":
            return 3
        if mode not in ("pv", "minpv"):
            return current
        if self.switched_at is not None and now - self.switched_at < PHASE_PAUSE_S:
            return current
        three = avail_w is not None and avail_w >= min_a * VOLTS * 3 * self.share
        if current >= 3:
            self.up_since = None
            if three:
                self.down_since = None
                return 3
            if self.down_since is None:
                self.down_since = now
            return 1 if now - self.down_since >= PHASE_DOWN_S else 3
        self.down_since = None
        if not three:
            self.up_since = None
            return 1
        if self.up_since is None:
            self.up_since = now
        return 3 if now - self.up_since >= PHASE_UP_S else 1

    def switched(self, now: float) -> None:
        """The phases were switched: wait before the next switch, and start afresh."""
        self.switched_at = now
        self.up_since = self.down_since = self.enough_since = self.short_since = None

    def decide(
        self, *, mode: str, now: float, avail_w: float | None, phases: int, min_a: int, max_a: int,
        is_on: bool, full: bool,
    ) -> Decision:
        """Whether to charge and with which current. now: monotonic seconds."""
        # From "smallest current" or "now" back to sun only: nothing of the sun's charge is there to hold on to
        # through a cloud, so without enough sun it stops at once instead of running on for the wait.
        from_grid = self.prev_mode in ("minpv", "now") and mode == "pv"
        self.prev_mode = mode
        if mode == "off" or full:
            self.reset()
            return Decision(False, min_a)
        if mode == "now":
            self.reset()
            return Decision(True, max_a)
        amps = math.floor(avail_w / (VOLTS * phases)) if avail_w is not None else 0
        if mode == "minpv":
            self.reset()
            return Decision(True, max(min_a, min(max_a, amps)))
        if avail_w is not None and avail_w >= min_a * VOLTS * phases * self.share - 1e-6:
            self.short_since = None
            if not is_on:
                if self.enough_since is None:
                    self.enough_since = now
                if now - self.enough_since < self.start_s:
                    return Decision(False, min_a)
            self.enough_since = None
            return Decision(True, max(min_a, min(max_a, amps)))
        self.enough_since = None
        if not is_on:
            return Decision(False, min_a)
        if from_grid:
            self.short_since = None
            return Decision(False, min_a)
        if self.short_since is None:
            self.short_since = now
        if now - self.short_since >= self.stop_s:
            self.short_since = None
            return Decision(False, min_a)
        return Decision(True, min_a)  # keep going at the smallest current for a while


# Time the wallbox gets to show what it was told, before a difference counts.
SETTLE_S = 90.0
# The car draws power although the Energy Center stopped it: charging, not a standby load.
CHARGING_W = 1000.0
# Allowed to charge, but the car takes less than this for STALL_S: it does not charge.
IDLE_W = 100.0
STALL_S = 300.0


@dataclass(slots=True)
class Watch:
    """Compares what the Energy Center told the wallbox with what it does.

    A difference counts as someone else's only once the wallbox had shown the Energy Center's own
    value: a wallbox that ignores a command, or is slow to report it, is not someone else.
    """

    amps: float | None = None  # current sent last
    amps_at: float = 0.0
    amps_seen: bool = False  # the wallbox showed that current since
    on: bool | None = None  # start or stop sent last
    on_at: float = 0.0
    on_seen: bool = False  # the switch showed it, or (stopped) the car stopped drawing
    draw_since: float | None = None  # drawing power although stopped
    idle_since: float | None = None  # allowed to charge, but drawing nothing

    def reset(self) -> None:
        self.amps = self.on = self.draw_since = self.idle_since = None
        self.amps_seen = self.on_seen = False

    def sent_amps(self, now: float, amps: float) -> None:
        self.amps, self.amps_at, self.amps_seen = float(amps), now, False

    def sent_on(self, now: float, on: bool) -> None:
        self.on, self.on_at, self.on_seen = on, now, False
        self.draw_since = self.idle_since = None

    def foreign(self, now: float, *, amps: float | None, switch: bool | None, power_w: float | None) -> str | None:
        """What someone else changed: "current", "switch" (stopped or started it) or "start"; None: nothing.

        switch: the state of an enable switch, None behind buttons. power_w: what the car draws.
        """
        if self.amps is not None and amps is not None:
            if abs(amps - self.amps) < 0.5:
                self.amps_seen = True
            elif self.amps_seen and now - self.amps_at >= SETTLE_S:
                return "current"
        if self.on is not None and switch is not None:
            if switch == self.on:
                self.on_seen = True
            elif self.on_seen and now - self.on_at >= SETTLE_S:
                return "switch"
        # Behind buttons only the power tells: stopped, the car stopped drawing, then draws again.
        if self.on is False and switch is None and power_w is not None:
            if power_w < CHARGING_W:
                if now - self.on_at >= SETTLE_S:
                    self.on_seen = True
                self.draw_since = None
            elif self.on_seen:
                if self.draw_since is None:
                    self.draw_since = now
                if now - self.draw_since >= SETTLE_S:
                    return "start"
        return None

    def stalled(self, now: float, *, on: bool, power_w: float | None) -> bool:
        """Allowed to charge for STALL_S, and the car takes nothing."""
        if not on or self.on is not True or power_w is None or power_w >= IDLE_W:
            self.idle_since = None
            return False
        if self.idle_since is None:
            self.idle_since = now
        return now - self.idle_since >= STALL_S
