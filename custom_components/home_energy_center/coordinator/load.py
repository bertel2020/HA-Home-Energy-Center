"""The load limit of the house connection: how much more the car, the battery and devices may draw."""

from __future__ import annotations

import math
import time

from ..const import (
    CONF_BATTERY_CHARGE_POWER, CONF_EV_POWER, CONF_GRID_CURRENT, CONF_GRID_FUSE, CONF_GRID_LIMIT, DEFAULT_BATTERY_CHARGE_POWER,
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
        total = float(self.conf.get(CONF_BATTERY_CHARGE_POWER, DEFAULT_BATTERY_CHARGE_POWER)) if "charge" in records else 0.0
        return total + sum(self._device_draw(k[4:]) for k in records if k.startswith("dev:"))

    def _note_overload(self, now: float) -> None:
        room = self.load_room()
        if room is None or room >= 0:
            self._over_since = None
        elif self._over_since is None:
            self._over_since = now

    def load_amps(self, phases: int, min_a: int) -> float:
        """The largest current the car may charge with now; endless without a limit."""
        if not self.load_limited:
            return math.inf
        now = time.monotonic()
        self._note_overload(now)
        room = self.load_room(phases)
        if room is None:
            fits = float(min_a)  # without the meter only the smallest current
        else:
            if self._over_since is None or now - self._over_since < YIELD_S:
                room += self._yielding_w()
            car = (self.inputs.ev if self.conf.get(CONF_EV_POWER) and self.inputs else None) or 0.0
            fits = room if math.isinf(room) else max(0, math.floor((car + room) / (VOLTS * phases) + 0.05))
        return self._load_cap.update(now, fits, min_a)

    def load_overloaded(self) -> bool:
        room = self.load_room() if self.load_limited else None
        return room is not None and room < 0
