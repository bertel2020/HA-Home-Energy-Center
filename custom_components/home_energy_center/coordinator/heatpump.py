"""Heat pump with SG-Ready: switching its two contacts, beside the battery and the devices."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..const import (
    CONF_HP_BLOCK, CONF_HP_BOOST, CONF_HP_CHEAP_H, CONF_HP_DEAR_H, CONF_HP_FORCE_H, CONF_HP_FORCE_W, CONF_HP_POWER, CONF_HP_SUN, CONF_HP_THROTTLE,
    DEFAULT_HP_POWER,
)
from ..heatpump import BLOCK, BOOST, FORCE, NORMAL, pick_hours, sg_want
from ..homecontrol import Device, allocate

# A heat pump does not like to be pushed about: a state stays at least this long, and a new
# wish has to stand this long first (raise, back to normal). The grid operator does not wait.
HP_HOLD_S = 600
HP_WANT_S = {BOOST: 120, FORCE: 120, NORMAL: 180, BLOCK: 60}


class HeatPumpMixin:
    """Contact 1 blocks, contact 2 raises; records "hp:block" and "hp:boost" like the other switches."""

    @property
    def heat_pump_possible(self) -> bool:
        return bool(self.conf.get(CONF_HP_BLOCK) or self.conf.get(CONF_HP_BOOST))

    def _hp_init(self) -> None:
        self._hp_view: dict[str, Any] | None = None
        self._hp_want: tuple[int, float] = (NORMAL, 0.0)
        self._hp_changed = 0.0

    @property
    def heat_pump_force(self) -> bool:
        """State 4 can be set: both contacts are there and one of its two reasons is asked for."""
        c = self.conf
        return bool(c.get(CONF_HP_BLOCK) and c.get(CONF_HP_BOOST) and (c.get(CONF_HP_FORCE_W) or c.get(CONF_HP_FORCE_H)))

    def _hp_state(self) -> int:
        records = self._house_records()
        block, boost = "hp:block" in records, "hp:boost" in records
        return FORCE if block and boost else BLOCK if block else BOOST if boost else NORMAL

    def _hp_power(self) -> float:
        return float(self.conf.get(CONF_HP_POWER) or DEFAULT_HP_POWER)

    def _hp_hours(self, day: str | None = None) -> tuple[set[datetime], set[datetime], set[datetime]]:
        """A day's cheapest hours to raise in, dearest to block in and the very cheapest for state 4,
        by the hourly prices; today without a day."""
        c = self.conf
        hist = self._history[2] if self._history else None
        if not hist or not hist.get("tariff_dynamic"):
            return set(), set(), set()
        today = day or dt_util.now().date().isoformat()
        prices = [(datetime.fromisoformat(h["t"]), h["price"]) for h in hist.get("hours") or []
                  if h.get("day") == today and h.get("price") is not None]
        cheap = pick_hours(prices, int(c.get(CONF_HP_CHEAP_H) or 0)) if c.get(CONF_HP_BOOST) else set()
        dear = pick_hours(prices, int(c.get(CONF_HP_DEAR_H) or 0), dear=True) if c.get(CONF_HP_BLOCK) else set()
        force = pick_hours(prices, int(c.get(CONF_HP_FORCE_H) or 0)) if self.heat_pump_force else set()
        return cheap | force, dear - cheap - force, force

    def _hp_sun(self, need_w: float | None = None, state: int = BOOST) -> bool:
        """The surplus has room for a raise after the car and the devices before it; with ``need_w``
        for that much (state 4: a large surplus)."""
        c = self.conf
        if not c.get(CONF_HP_BOOST) or not (c.get(CONF_HP_SUN) or need_w) or self.data is None or self.inputs.grid is None:
            return False
        need = need_w or self._hp_power()
        devices = self._switched_devices() if self.sched.get("house_dev_on") else []
        on = self._hp_state() == state and self.sched.get("hp_why") == "sun"
        hp = Device(key="\0hp", need_w=need, draw_w=need if on else 0.0, on=on, before_car=False)
        return allocate(-self.inputs.grid, self.data.battery_discharge or 0.0, [*devices, hp], self._cars_for_devices())["\0hp"]

    async def _hp_apply(self, want: int) -> bool:
        """Off before on, so both contacts are on together only for state 4; the raise before the
        block, so the way to state 4 goes over state 3 and never over a block."""
        c = self.conf
        targets = (("hp:boost", c.get(CONF_HP_BOOST), want in (BOOST, FORCE)), ("hp:block", c.get(CONF_HP_BLOCK), want in (BLOCK, FORCE)))
        ok = True
        for key, _eid, on in targets:
            if not on and key in self._house_records():
                ok = await self._async_hand_back(key) and ok
        for key, eid, on in targets:
            if on and key not in self._house_records():
                ok = await self._async_hold(key, eid) and ok
        return ok

    async def _async_heat_pump(self, now: float) -> None:
        c = self.conf
        records = self._house_records()
        for key in ("hp:block", "hp:boost"):
            if key in records and self._taken_over(key):
                await self._async_let_go_of(key)
        if not self.heat_pump_possible or not self.sched.get("house_hp_on"):
            for key in ("hp:block", "hp:boost"):
                if key in records:
                    await self._async_hand_back(key)
            self._hp_view = None
            return
        cheap, dear, force = self._hp_hours()
        hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        overloaded = self.load_limited and ((room := self.load_room()) is None or room < 0)
        much = self.heat_pump_force and bool(c.get(CONF_HP_FORCE_W)) and self._hp_sun(float(c[CONF_HP_FORCE_W]), FORCE)
        want, why = sg_want(sun=self._hp_sun(), cheap=hour in cheap, dear=hour in dear, throttled=self.throttled,
                            throttle_block=bool(c.get(CONF_HP_THROTTLE)), overloaded=overloaded, much_sun=much, cheapest=hour in force)
        # A contact someone else took over is theirs until the automation is set again.
        skip = self._house_skip
        if want == FORCE and ("hp:block" in skip or "hp:boost" in skip):
            want = BOOST if "hp:boost" not in skip else NORMAL
            why = why if want == BOOST else None
        if (want == BLOCK and "hp:block" in skip) or (want == BOOST and "hp:boost" in skip):
            want, why = NORMAL, None
        if want != self._hp_want[0]:
            self._hp_want = (want, now)
        cur = self._hp_state()
        urgent = why == "throttle" or (cur == BLOCK and self.sched.get("hp_why") == "throttle") or (cur in (BOOST, FORCE) and overloaded)
        if urgent and want in (BOOST, FORCE):  # only the block ends at once; a raise waits its turn
            want, why = NORMAL, None
        if want != cur and (urgent or (now - self._hp_want[1] >= HP_WANT_S[want] and now - self._hp_changed >= HP_HOLD_S)):
            if await self._hp_apply(want):
                self._hp_changed = now
                self.sched["hp_why"] = why
                await self._store.async_save(self.sched)
        elif want == cur and why != self.sched.get("hp_why") and cur != NORMAL:
            self.sched["hp_why"] = why  # still raised, now for another reason
        state = self._hp_state()
        self.tally_heat_pump(state, now)
        # Tomorrow's hours too, as they will be chosen then (with its whole day of prices, once they are known).
        cheap2, dear2, force2 = self._hp_hours((dt_util.now() + timedelta(days=1)).date().isoformat())
        self._hp_view = {
            "state": state, "why": self.sched.get("hp_why") if state != NORMAL else None,
            "cheap": sorted(t.isoformat() for t in (cheap | cheap2) - force - force2 if t >= hour),
            "dear": sorted(t.isoformat() for t in dear | dear2 if t >= hour),
            "force": sorted(t.isoformat() for t in force | force2 if t >= hour),
        }

    def heat_pump_view(self) -> dict[str, Any]:
        c = self.conf
        return {
            "on": bool(self.sched.get("house_hp_on")), "can_block": bool(c.get(CONF_HP_BLOCK)), "can_boost": bool(c.get(CONF_HP_BOOST)),
            "can_force": self.heat_pump_force,
            "power": self._hp_power(), "state": self._hp_state(),
            "foreign": sorted(k[3:] for k in self._house_skip.keys() & {"hp:block", "hp:boost"}), **(self._hp_view or {}),
        }
