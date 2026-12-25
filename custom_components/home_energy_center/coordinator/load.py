"""The load limit of the house connection: how much more the car, the battery and devices may draw."""

from __future__ import annotations

import math
import time

from homeassistant.util import dt as dt_util

from ..const import (
    CONF_BATTERY_CHARGE_POWER, CONF_EV_POWER, CONF_GRID_CURRENT, CONF_GRID_FUSE, CONF_GRID_LIMIT, CONF_GRID_THROTTLE,
    CONF_GRID_THROTTLE_KW, DEFAULT_BATTERY_CHARGE_POWER, DEFAULT_GRID_THROTTLE_KW,
)
from ..homecontrol import VOLTS, load_room_w

# Grid charging and switched devices make way for the car. If the limit stays broken this long all
# the same (their switch did not take), the car is cut without counting on that.
YIELD_S = 60


class LoadMixin:
    """The load limit of the house connection."""

    @property
    def load_limited(self) -> bool:
        c = self.conf
        return bool(c.get(CONF_GRID_LIMIT) or (c.get(CONF_GRID_FUSE) and c.get(CONF_GRID_CURRENT)))

    def load_room(self, phases: int = 3) -> float | None:
        """W a load may still add; negative: too much; None: the meter cannot say."""
        c = self.conf
        limit = c.get(CONF_GRID_LIMIT)
        currents = []
        for entity_id in c.get(CONF_GRID_CURRENT) or []:
            value = self._number(entity_id)
            st = self._state(entity_id)
            if value is not None and st is not None and st.attributes.get("unit_of_measurement") == "mA":
                value /= 1000
            currents.append(value)
        return load_room_w(self.inputs.grid if self.inputs else None, currents,
                           float(limit) * 1000 if limit else None, c.get(CONF_GRID_FUSE), phases)

    def _yielding_w(self) -> float:
        """What gives way to the car: grid charging and devices the Energy Center has on."""
        records = self.sched.get("house_set") or {}
        total = sum(float(b.conf.get(CONF_BATTERY_CHARGE_POWER, DEFAULT_BATTERY_CHARGE_POWER)) for b in self.batteries
                    if (f"charge:{b.store_id}" if b.store_id else "charge") in records)
        return total + sum(self._device_draw(k[4:]) for k in records if k.startswith("dev:"))

    def _note_overload(self, now: float) -> None:
        room = self.load_room()
        if room is None or room >= 0:
            self._over_since = None
        elif self._over_since is None:
            self._over_since = now

    def load_amps(self, phases: int, min_a: int) -> float:
        """The largest current this wallbox's car may charge with now; endless without a limit.

        The room is the house's; the wallboxes before this one take theirs first."""
        hub = self.hub
        if not hub.load_limited:
            return math.inf
        now = time.monotonic()
        hub._note_overload(now)
        room = hub.load_room(phases)
        if room is None:
            fits = float(min_a)  # without the meter only the smallest current
        else:
            if hub._over_since is None or now - hub._over_since < YIELD_S:
                room += hub._yielding_w()
            room -= self._shared()[1]
            car = (self.inputs.ev if self.conf.get(CONF_EV_POWER) and self.inputs else None) or 0.0
            fits = room if math.isinf(room) else max(0, math.floor((car + room) / (VOLTS * phases) + 0.05))
        return self._load_cap.update(now, fits, min_a)

    # ------------------------------------------------------------------ §14a: the grid operator throttles

    @property
    def throttled(self) -> bool:
        """The grid operator's signal is on (§14a EnWG)."""
        eid = self.conf.get(CONF_GRID_THROTTLE)
        st = self._state(eid) if eid else None
        return st is not None and st.state == "on"

    def throttle_w(self) -> float:
        return float(self.conf.get(CONF_GRID_THROTTLE_KW) or DEFAULT_GRID_THROTTLE_KW) * 1000

    def throttle_amps(self, phases: int, avail_w: float | None) -> float:
        """The largest current while throttled: the allowed grid power plus the sun the car has now
        (its own draw less the grid import, as the solar control counts it). Endless when not throttled.
        The allowance is the house's: the wallboxes before this one take theirs first."""
        if not self.throttled:
            return math.inf
        left = max(0.0, self.throttle_w() - self._shared()[2])
        return max(0, math.floor((left + max(0.0, avail_w or 0.0)) / (VOLTS * phases) + 0.05))

    def _check_throttle(self) -> bool:
        """Note when the throttling begins and ends; True when it changed."""
        on, since = self.throttled, self.sched.get("throttle_since")
        if on == bool(since):
            return False
        if on:
            self.sched["throttle_since"] = dt_util.utcnow().isoformat(timespec="seconds")
            self._log("throttle_on", kw=round(self.throttle_w() / 1000, 1))
        else:
            self.sched["throttle_since"] = None
            self._log("throttle_off")
        self._store.async_delay_save(lambda: self.sched, 2)
        return True

    def throttle_view(self) -> dict | None:
        """For the panel: since when and to how much, while it lasts."""
        since = self.sched.get("throttle_since")
        return {"since": since, "kw": round(self.throttle_w() / 1000, 1)} if since and self.throttled else None

    def load_overloaded(self) -> bool:
        room = self.load_room() if self.load_limited else None
        return room is not None and room < 0
