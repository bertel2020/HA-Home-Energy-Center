"""The own wallbox control: current, phases, start and stop, dry run and handing back."""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, callback
from homeassistant.util import dt as dt_util

from ..const import CONF_WALLBOXES
from ..const import (
    CONF_EV_MAX_CURRENT, CONF_EV_MIN_CURRENT, CONF_EV_START_DELAY, CONF_EV_STOP_DELAY, DEFAULT_EV_START_DELAY, DEFAULT_EV_STOP_DELAY,
    CONF_EV_MAX_KW, CONF_EV_MIN_PV_KW, CONF_EV_CAR_LIMIT, CONF_EV_CURRENT, CONF_EV_DISABLE, CONF_EV_ENABLE, CONF_EV_ENABLED_STATE,
    CONF_EV_FAULT, CONF_EV_PHASES, CONF_EV_STATUS, DEFAULT_EV_PHASES, CONF_EV_PHASE_SWITCH, DEFAULT_EV_MAX_KW, DEFAULT_EV_MIN_PV_KW,
    CONF_EV_POWER, CONF_PV_EXTRAS, CONF_EV_ON_STOP, CONF_EV_FAILSAFE, DEFAULT_EV_ON_STOP, FAILSAFE_TIMEOUT_S, FAILSAFE_BEAT_S,
    START_GRACE_S, CONF_BALCONY_MODE, CONF_BALCONY_OUTPUT, CONF_GRID_LIMIT,
)
from ..share import Draw, grid_used, room_used, sun_extra
from ..charger import CHARGING_W, SETTLE_S, VOLTS, Decision, available_w, failsafe_args, fallback, max_amps
from ..homecontrol import LoadCap
from ..roles import bank_power
from ..model import on_off
from .common import MIN_SWITCH_S

# Texts of a fault sensor that mean "no fault".
FAULT_OK = frozenset({"", "ok", "none", "no error", "no_error", "noerror", "normal", "kein fehler", "keine", "0"})

def _phase_count(text: str) -> int | None:
    """1 or 3 from a phase switch's state or option: "1", "3p", "1-phasig", "three"."""
    t = text.strip().lower()
    if t.startswith(("1", "one", "single", "ein")):
        return 1
    if t.startswith(("3", "three", "drei")):
        return 3
    return None

PHASE_TRIES_AGE_S = 3600  # failures further apart than this belong to different episodes
PHASE_TRIES = 3  # switches of the phases that do not take before giving up for an hour

PHASE_STOP_S = 180  # a charge that has not stopped after this long: no phase switch for an hour

AMPS_TRIES = 3  # a current the wallbox does not take is sent this often

AMPS_LATE_S = 180  # a wallbox may report a current this late: only then does a higher one stop a charge


class WallboxMixin:
    """The own wallbox control: current, phases, start and stop, dry run and handing back."""


    def _charge_limit(self) -> float | None:
        """The level at which charging stops: the appointment's goal while the plan is in charge."""
        if self.sched.get("auto") and self._last_why == "cheap" and not self.sched.get("paused_until"):
            return 100.0  # under the price limit: up to the car's own limit
        if self.sched.get("auto") and self._goal is not None:
            return self._goal
        return self.ev_target()

    def _enabled_state(self) -> bool | None:
        """What the wallbox itself says about being allowed to charge; None: nothing set, or unreadable."""
        st = self._state(self.conf.get(CONF_EV_ENABLED_STATE))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return on_off(st.state)

    def _charger_is_on(self) -> bool | None:
        """The wallbox's own enable state if set; a switch says itself; behind buttons only what the Energy Center sent last is known."""
        if self.conf.get(CONF_EV_ENABLED_STATE):
            got = self._enabled_state()
            return got if got is not None else self._charger_on
        st = self._state(self.conf.get(CONF_EV_ENABLE))
        if st is not None and st.domain in ("switch", "input_boolean"):
            return None if st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else st.state == "on"
        return self._charger_on

    async def _async_switch_charger(self, on: bool) -> bool:
        eid = self.conf[CONF_EV_ENABLE]
        domain = eid.split(".", 1)[0]
        if domain in ("switch", "input_boolean"):
            return await self._async_call(domain, "turn_on" if on else "turn_off", {"entity_id": eid})
        if not on:  # a start button comes with a stop button
            eid = self.conf.get(CONF_EV_DISABLE)
            if not eid:
                return False
            domain = eid.split(".", 1)[0]
        return await self._async_call(domain, "press", {"entity_id": eid})

    @callback
    def amp_range(self) -> tuple[int, int] | None:
        """Smallest and largest charging current: what the current entity allows, narrowed by the settings."""
        r = self.amp_limits()
        return None if r is None else (r[0], max(r))

    def amp_limits(self) -> tuple[int, int] | None:
        """The same as the settings and the wallbox say it: the first above the second leaves no current."""
        st = self._state(self.conf.get(CONF_EV_CURRENT))
        if st is None:
            return None
        lo, hi = math.ceil(float(st.attributes.get("min", 6))), math.floor(float(st.attributes.get("max", 16)))
        if self.conf.get(CONF_EV_MIN_CURRENT):
            lo = max(lo, math.ceil(float(self.conf[CONF_EV_MIN_CURRENT])))
        if self.conf.get(CONF_EV_MAX_CURRENT):
            hi = min(hi, math.floor(float(self.conf[CONF_EV_MAX_CURRENT])))
        return lo, hi

    def no_current_fits(self) -> bool:
        r = self.amp_limits()
        return r is not None and r[0] > r[1]

    def _kw_limit(self) -> float | None:
        """The old charging power setting, while no largest current replaces it."""
        c = self.conf
        return None if c.get(CONF_EV_MAX_CURRENT) or not c.get(CONF_EV_MAX_KW) else float(c[CONF_EV_MAX_KW])

    def _wired_phases(self) -> int:
        """Phases the car can charge on at most: three with a phase switch, else the setting."""
        return 3 if self.conf.get(CONF_EV_PHASE_SWITCH) else int(self.conf.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))

    def ev_max_kw(self) -> float:
        """Highest charging power: from the current range with own control, else the setting."""
        r = self.amp_range() if self.own_control else None
        if r is None:
            return float(self.conf.get(CONF_EV_MAX_KW, DEFAULT_EV_MAX_KW))
        ph = self._wired_phases()
        kw = max_amps(r[1], ph, self._kw_limit()) * VOLTS * ph / 1000
        # The plan cannot count on more than the house connection allows in total.
        return round(min(kw, float(self.conf.get(CONF_GRID_LIMIT) or kw)), 2)

    def ev_min_pv_kw(self) -> float:
        """Surplus from which solar charging works: the sun's share of the smallest current, on one phase with a switch."""
        r = self.amp_range() if self.own_control else None
        if r is None:
            return float(self.conf.get(CONF_EV_MIN_PV_KW, DEFAULT_EV_MIN_PV_KW))
        ph = 1 if self.conf.get(CONF_EV_PHASE_SWITCH) else self._wired_phases()
        return round(r[0] * VOLTS * ph / 1000 * self.pv_share(), 2)

    def pv_share(self) -> float:
        return max(0.25, min(1.0, float(self.sched.get("pv_share") or 100) / 100))

    def battery_helps(self) -> bool:
        """The home battery may give the car its charge: set, and full enough."""
        th, soc = self.sched.get("bat_help"), self.inputs.battery_soc if self.inputs else None
        return th is not None and soc is not None and soc >= float(th)

    def bank_helps(self) -> bool:
        """The same for the balcony storage, by its own charge level."""
        th, soc = self.sched.get("bat_help"), self.inputs.bank_soc if self.inputs else None
        return th is not None and soc is not None and soc >= float(th)

    def phases_now(self) -> int:
        """The phases the wallbox charges on: what the phase switch says, else the setting."""
        c = self.conf
        fixed = int(c.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))
        st = self._state(c.get(CONF_EV_PHASE_SWITCH))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return fixed
        if st.domain in ("switch", "input_boolean"):
            return 3 if st.state == "on" else 1
        return _phase_count(st.state) or fixed

    async def _async_set_phases(self, phases: int) -> bool:
        eid = self.conf[CONF_EV_PHASE_SWITCH]
        st = self._state(eid)
        if st is None:
            return False
        if st.domain in ("switch", "input_boolean"):
            return await self._async_call(st.domain, "turn_on" if phases == 3 else "turn_off", {"entity_id": eid})
        if st.domain in ("select", "input_select"):
            option = next((o for o in st.attributes.get("options", []) if _phase_count(str(o)) == phases), None)
            if option is None:
                return False
            return await self._async_call(st.domain, "select_option", {"entity_id": eid, "option": option})
        return await self._async_call(st.domain, "set_value", {"entity_id": eid, "value": phases})

    async def _async_drive_phases(self, now: float, mode: str, avail: float | None, is_on: bool | None, min_a: int) -> bool:
        """Switch between one and three phases when the sun asks for it; True: not now, wait.

        A wallbox switches phases only while it does not charge: stop first, switch once the
        car takes nothing, then the next run starts on the new phases.
        """
        if any(t is not None and now < t for t in (self._phase_stuck, self._phase_hold)):
            return False  # the switch did not take: charge on the phases there are
        cur = self.phases_now()
        want = self._charger.phases(mode=mode, now=now, avail_w=avail, current=cur, min_a=min_a)
        # Against what was sent, not against what is wanted: in the pause after a switch the sun
        # modes want the phases there are, and that is no sign that the switch took.
        if self._phase_sent is not None:
            sent, at = self._phase_sent
            if cur == sent:
                self._phase_sent, self._phase_tries = None, 0
            elif now - at >= SETTLE_S:
                self._phase_sent = None  # sent and not shown: that try failed
                if self._phase_failed(now, sent, cur):
                    return False
            elif want == sent:
                return True  # sent: the wallbox has not shown it yet
        if want == cur:
            self._phase_wait = None
            return False
        power = self.inputs.ev if self.inputs is not None else None
        if power is None:
            self._phase_wait = None
            return False  # without a reading a standstill cannot be seen: charge on as it is
        if is_on is not False:
            stopped = await self._async_switch_charger(False)
            if stopped:
                self._charger_on = False
                self._watch.sent_on(now, False)
            if not stopped or self._charger_is_on() is not False:
                return self._phase_waits(now, want, cur)  # until the wallbox says it stopped
        if power > 100:
            return self._phase_waits(now, want, cur)  # still drawing: switch once it stopped
        self._phase_wait = None
        if await self._async_set_phases(want):
            self._phase_sent = (want, now)
            self._charger.switched(now)
            self._log("phases", to=want, frm=cur)
            await self._store.async_save(self.sched)
            self.async_update_listeners()
        elif self._phase_failed(now, want, cur):
            return False
        return True

    def _forget_amps(self) -> None:
        self._amps_over, self._amps_failed, self._amps_tries = False, 0, (0, 0)
        self._amps_over_since = self._amps_paused = None
        self._amps_wanted = []

    def _phase_waits(self, now: float, want: int, cur: int) -> bool:
        """The charge has not stopped yet. True: go on waiting; False: given up for an hour."""
        if self._phase_wait is None:
            self._phase_wait = now
        if now - self._phase_wait < PHASE_STOP_S:
            return True
        self._phase_wait, self._phase_hold = None, now + 3600
        self._log("phases_nostop", to=want, frm=cur)
        self.async_update_listeners()
        return False

    def _phase_failed(self, now: float, want: int, cur: int) -> bool:
        """One more switch that did not take; after PHASE_TRIES give up for an hour. True: given up."""
        if self._phase_try_at is not None and now - self._phase_try_at > PHASE_TRIES_AGE_S:
            self._phase_tries = 0  # single failures of other episodes do not add up
        self._phase_try_at = now
        self._phase_tries += 1
        if self._phase_tries < PHASE_TRIES:
            return False
        self._phase_tries, self._phase_stuck = 0, now + 3600
        self._log("phases_failed", to=want, frm=cur)
        self.async_update_listeners()
        return True

    def _clear_foreign(self) -> None:
        """The Energy Center drives the wallbox again: everything is sent anew on the next run."""
        if not self.sched.get("foreign"):
            return
        self._log("take_over")
        self.sched["foreign"] = None
        self._watch.reset()
        self._charger.reset()
        self._charger_on = None

    def fallback_now(self) -> str:
        """What the wallbox would be left with if the Energy Center stopped driving it now."""
        what = fallback(self.conf.get(CONF_EV_ON_STOP, DEFAULT_EV_ON_STOP), self.mode_now())
        return "stop" if what == "min" and self.no_current_fits() else what

    async def _on_ha_stop(self, _event: Event) -> None:
        self._house_done = True  # the tick goes on while Home Assistant stops: it must not take them again
        await self.async_save_sessions()
        await self.async_house_release("ha_stop")
        await self.async_bank_let_go("ha_stop")
        await self.async_let_go("ha_stop")

    async def async_release_replaced(self, new: dict[str, Any]) -> list[str]:
        """The settings are about to name other control entities: hand the devices mapped so far
        back first, and forget what was kept about them. Returns those that could not be reached:
        "wallbox", "wallbox~<id>" (a further one), "bank".

        Called before the entry is updated; the reload that follows starts with the new ones.
        """
        old, sc = self.conf, self.sched
        lost = await self._async_release_box(new)
        for box in self.boxes[1:]:  # further wallboxes: by their id, gone when the new list has it no more
            own = next((b for b in new.get(CONF_WALLBOXES) or [] if b.get("id") == box.box_id), None)
            lost += [f"wallbox~{box.box_id}" for x in await box.async_release_replaced(own) if x == "wallbox"]

        def changed(*keys: str) -> bool:
            return any(old.get(k) != new.get(k) for k in keys)

        def gone(entity_id: str | None) -> bool:
            st = self._state(entity_id)
            return st is None or st.state == STATE_UNAVAILABLE  # a call on such an entity does nothing

        if old.get(CONF_BALCONY_MODE) and (
            changed(CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE) or (bank_power(old) and not bank_power(new))
        ):
            if (sc.get("bank_on") and not sc.get("bank_foreign")) or sc.get("bank_release"):
                self._bank_let_go = True  # no tick may take it over again
                async with self._bank_lock:
                    # A mode still on its way may arrive after this: say so.
                    if gone(old.get(CONF_BALCONY_MODE)) or not await self._async_bank_release() or self.sched.get("bank_mode_sent"):
                        lost.append("bank")
            sc.update(bank_on=False, bank_foreign=None, bank_release=False, bank_prior=None, bank_fallback=None,
                      bank_mode_sent=None)
            self._bank_reset()
        await self._store.async_save(sc)
        return lost

    async def _async_release_box(self, new: Mapping[str, Any]) -> list[str]:
        """This wallbox's part of async_release_replaced: hand it back if its entities change."""
        old, sc, lost = self.conf, self.sched, []

        def changed(*keys: str) -> bool:
            return any(old.get(k) != new.get(k) for k in keys)

        def gone(entity_id: str | None) -> bool:
            st = self._state(entity_id)
            return st is None or st.state == STATE_UNAVAILABLE  # a call on such an entity does nothing

        if self.own_control and (changed(CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_DISABLE) or not new.get(CONF_EV_POWER)):
            if not self.dry and not sc.get("foreign"):
                what = self.fallback_now()
                # Behind two buttons the stop button does the stopping.
                buttons = str(old.get(CONF_EV_ENABLE)).split(".", 1)[0] in ("button", "input_button")
                needed = {"stop": CONF_EV_DISABLE if buttons else CONF_EV_ENABLE, "min": CONF_EV_CURRENT}.get(what)
                unreachable = needed is not None and gone(old.get(needed))
                if not await self.async_let_go("replaced") or unreachable:
                    lost.append("wallbox")
            sc["foreign"] = None
        elif self.own_control and changed(CONF_EV_FAILSAFE):
            await self._async_failsafe((0, 0), force=True)  # the script that is no longer named
        return lost

    async def async_let_go(self, why: str, unloaded: bool = False) -> bool:
        """The Energy Center stops driving the wallbox (Home Assistant stops, the entry is disabled or
        removed): leave it as the settings say. A reload after saving the settings does not come here,
        so a charge goes on without a pause.

        Someone else in charge (foreign): untouched. Every call is given up after CALL_TIMEOUT_S.
        unloaded: the entry is already unloaded (it is being removed), so "closing" is set already.
        False: the wallbox did not take what it was to be left with.
        """
        if not self.own_control or self.dry or self._let_go or (self.closing and not unloaded) or self.sched.get("foreign"):
            return True
        self._let_go = True  # once: a disabled entry that is removed later is not touched again
        self.closing = True  # no tick may switch it back on meanwhile
        async with self._drive_lock:  # one under way finishes first, and what follows has the last word
            return await self._async_leave_wallbox(why)

    async def _async_leave_wallbox(self, why: str) -> bool:
        c = self.conf
        what = self.fallback_now()
        done = True
        if what == "min":
            st = self._state(c[CONF_EV_CURRENT])
            lo = (self.amp_range() or (6, 16))[0]
            if st is not None and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN) and self._number(c[CONF_EV_CURRENT]) != lo:
                done = await self._async_call(st.domain, "set_value", {"entity_id": c[CONF_EV_CURRENT], "value": lo})
        elif what == "stop" and self._charger_is_on() is not False:
            done = await self._async_switch_charger(False)
            if done:
                self._charger_on = False
        if c.get(CONF_EV_FAILSAFE) and what == "keep":
            # Left as it is: the wallbox must not fall back on its own once the Energy Center is quiet.
            await self._async_failsafe((0, 0), force=True)
        self._log("let_go", why=why, to=what, failed=None if done else True)
        await self._store.async_save(self.sched)
        return done

    async def _async_failsafe(self, want: tuple[int, int], force: bool = False) -> None:
        """Hand the wallbox's own failsafe (timeout, current) to the script when it changed.

        A script that failed is tried again after ten minutes, so a broken one does not flood the log.
        """
        eid = self.conf.get(CONF_EV_FAILSAFE)
        if not eid or not eid.startswith("script.") or want == self._failsafe:
            return
        mono = time.monotonic()
        if not force and self._failsafe_try is not None and mono - self._failsafe_try < 600:
            return
        data = {"entity_id": eid, "variables": {"timeout": want[0], "current": want[1]}}
        if await self._async_call("script", "turn_on", data):
            self._failsafe, self._failsafe_try = want, None
        else:
            self._failsafe, self._failsafe_try = None, mono

    def _beat_due(self, now: float) -> bool:
        """The wallbox's failsafe is armed and has not heard from the Energy Center for a while."""
        return bool(self._failsafe and self._failsafe[0]) and (self._beat is None or now - self._beat >= FAILSAFE_BEAT_S)

    def _settling(self, now: float) -> bool:
        """Right after a start: the plan's goal is not known yet, so a running charge must not stop."""
        return bool(self.sched.get("auto")) and not self._sched_ran and now - self._started < START_GRACE_S

    async def _async_foreign(self, what: str) -> None:
        """Someone else switched the wallbox: note it and keep out until the user hands it back."""
        self.sched["foreign"] = {"what": what, "at": dt_util.utcnow().isoformat(timespec="seconds")}
        self._log("foreign", what=what)
        self.events.add(dt_util.utcnow(), "ev_foreign", name=self.car_name(), what=what, **self._box_tag())
        self._charger.reset()
        await self._store.async_save(self.sched)
        self.async_update_listeners()

    @callback
    def _set_stalled(self, stalled: bool) -> None:
        if stalled == self._stalled:
            return
        self._stalled = stalled
        if stalled:
            self.events.add(dt_util.utcnow(), "ev_stalled", name=self.car_name(), **self._box_tag())
        self.async_update_listeners()

    @callback
    def _set_cmd_fail(self, what: str | None) -> None:
        if what != self._cmd_fail:
            self._cmd_fail = what
            self.async_update_listeners()

    def wallbox_fault(self) -> dict[str, Any] | None:
        """The fault the wallbox reports: a binary sensor that is on, or an error code other than 0."""
        return self._fault_of(self.conf.get(CONF_EV_FAULT))

    def _fault_of(self, entity_id: str | None) -> dict[str, Any] | None:
        st = self._state(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        if st.domain == "binary_sensor":
            bad = st.state == "on"
        else:
            try:
                bad = float(st.state) != 0
            except ValueError:
                bad = st.state.strip().lower() not in FAULT_OK
        return {"id": st.entity_id, "name": self.name_of(st.entity_id), "state": st.state} if bad else None

    def _temperature(self, entity_id: str | None) -> dict[str, Any] | None:
        """A temperature with the unit its sensor reports it in."""
        value = self._number(entity_id)
        if value is None:
            return None
        return {"value": value, "unit": self._state(entity_id).attributes.get(ATTR_UNIT_OF_MEASUREMENT)}

    def _pv_extra(self, pv_id: str) -> dict[str, Any]:
        """Status, fault, rated power and strings of one PV system, as far as they are set."""
        extra = (self.conf.get(CONF_PV_EXTRAS) or {}).get(pv_id) or {}
        st = self._state(extra.get("status"))
        return {
            "status": None if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else st.state,
            "fault": self._fault_of(extra.get("fault")),
            "peak_kw": extra.get("peak_kw"),
            "strings": [{"id": e, "name": self.label_of(e), "w": self._watts(e)} for e in extra.get("strings") or []],
        }

    def wallbox_status(self) -> dict[str, Any] | None:
        st = self._state(self.conf.get(CONF_EV_STATUS))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return {"id": st.entity_id, "name": self.name_of(st.entity_id), "state": st.state}

    @callback
    def _note_fault(self) -> None:
        """A fault that appears is an event once; it may come back only after it was gone."""
        fault = self.wallbox_fault()
        key = None if fault is None else fault["state"]
        if key is not None and key != self._fault:
            self.events.add(dt_util.utcnow(), "ev_fault", name=fault["name"], state=fault["state"], **self._box_tag())
        self._fault = key

    async def async_drive_charger(self) -> None:
        """Start, stop and set the current of the wallbox from the own charge mode (every 30 s).

        Only while the car is plugged in (or nothing says it is not). A command goes out only
        when something changes: the current by at least 1 A, start or stop.
        """
        if not self.own_control or self.closing or self._drive_busy or self.inputs is None:
            return
        self._drive_busy = True
        try:
            await self._drive_lock.acquire()
        except BaseException:  # cancelled while waiting: not marked busy for good
            self._drive_busy = False
            raise
        try:
            if self.closing:
                return
            c, inp = self.conf, self.inputs
            now = time.monotonic()
            self._note_fault()
            if self.dry:
                await self._async_dry_drive(now)
                return
            if self.sched.get("foreign"):
                await self._async_failsafe((0, 0))  # someone else drives it: no fallback of the Energy Center's
            else:
                lo = (self.amp_range() or (6, 16))[0]
                await self._async_failsafe(failsafe_args(self.fallback_now(), lo, FAILSAFE_TIMEOUT_S))
            if self.ev_connected() is False:
                self._charger.reset()
                self._watch.reset()
                self._charger_on = None  # whatever the wallbox does now, tell it again next time
                self._set_stalled(False)
                self._set_cmd_fail(None)
                self._forget_amps()
                self._phase_wait = None
                self._load_cap, self._load_held = LoadCap(), None
                if self.sched.get("foreign"):  # unplugged: the next car starts with the Energy Center in charge
                    self.sched["foreign"] = None
                    await self._store.async_save(self.sched)
                    self.async_update_listeners()
                return
            cur_id = c[CONF_EV_CURRENT]
            st = self._state(cur_id)
            # A current that cannot be set must not keep the Energy Center from stopping.
            no_current = st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            is_on = self._charger_is_on()
            en = self._state(c[CONF_EV_ENABLE])
            # The wallbox's own enable state beats the helper that sets it.
            if c.get(CONF_EV_ENABLED_STATE):
                switch = self._enabled_state()
            else:
                switch = is_on if en is not None and en.domain in ("switch", "input_boolean") else None
            if not self.sched.get("foreign"):
                # The current only counts while the Energy Center lets the car charge: stopped, some wallboxes reset it.
                what = self._watch.foreign(now, amps=self._number(cur_id) if self._charger_on else None,
                                           switch=switch, power_w=inp.ev)
                if what:
                    await self._async_foreign(what)
            if self.sched.get("foreign"):
                self._set_stalled(False)
                self._set_cmd_fail(None)
                self._phase_wait = None
                return  # someone else drives the wallbox: the Energy Center does not fight over it
            if self._ha_starting:
                self._ha_starting = False
                self._log("restart", on=is_on, amps=self._number(cur_id) if is_on else None,
                          w=round(inp.ev) if inp.ev is not None else None)
            settling = self._settling(now)
            lo, hi = self.amp_range() or (6, 16)
            min_a = lo
            mode = self.mode_now() or "off"
            avail, full = self._tune_charger()
            # A full car needs no other phases: it stops anyway.
            # Switching phases stops the charge: not before the plan is known.
            conflict = self.no_current_fits()  # no start, and a running charge stops
            if c.get(CONF_EV_PHASE_SWITCH) and not conflict and not no_current and not full and not settling:
                if await self._async_drive_phases(now, mode, avail, is_on, min_a):
                    return
            else:
                self._phase_wait = None  # no switch wanted now: a later one waits afresh
            phases = self.phases_now()
            max_a = self._max_a(min_a, hi, phases)
            # The load limit of the house connection, and the grid operator's throttling (§14a).
            load_cap, grid_cap = self.load_amps(phases, min_a), self.throttle_amps(phases, avail)
            cap = min(load_cap, grid_cap)
            d = self._charger.decide(
                mode=mode, now=now, avail_w=avail,
                phases=phases, min_a=min_a, max_a=int(max(min_a, min(max_a, cap))), is_on=bool(is_on), full=full,
            )
            d = self._hold_to_limit(d, cap, min_a, max_a, grid_cap < load_cap)
            # What it takes, for the wallboxes after it: all of it, and what of that the sun does not give.
            claim = d.amps * VOLTS * phases if d.on else 0.0
            self._claim = (claim, max(0.0, claim - max(0.0, avail or 0.0)))
            over = failed = False  # the wallbox would charge with more than it may; setting it failed
            if d.on and not no_current and not conflict:
                amps = self._number(cur_id)
                self._amps_wanted = [(x, t) for x, t in self._amps_wanted if now - t < AMPS_LATE_S] + [(d.amps, now)]
                if amps is None or abs(amps - d.amps) >= 0.5:
                    over = amps is not None and amps > d.amps + max(float(st.attributes.get("step") or 1), 1.0) - 0.5
                    sent, n = self._amps_tries
                    if sent != d.amps:
                        n = 0
                    # A wallbox that keeps a lower current of its own (cable, switch, its app) is told
                    # AMPS_TRIES times, then left alone until the Energy Center wants another current. One
                    # that would charge with more is told every time.
                    # Its failsafe still has to hear from the Energy Center, or it falls back on its own.
                    beat = self._beat_due(now)
                    if n < AMPS_TRIES or over or beat:
                        if await self._async_call(st.domain, "set_value", {"entity_id": cur_id, "value": d.amps}):
                            self._amps_tries, self._amps_failed = (d.amps, n + 1), 0
                            if n < AMPS_TRIES or over:
                                self._watch.sent_amps(now, d.amps)
                            self._beat = now
                        else:
                            failed = True
                            self._amps_tries = (d.amps, n)
                            self._amps_failed += 1
                    # Too high for three minutes, and above all that was wanted in them: not a late report.
                    if over:
                        if self._amps_over_since is None:
                            self._amps_over_since = now
                        if now - self._amps_over_since >= AMPS_LATE_S and amps > max(x for x, _ in self._amps_wanted) + 0.5:
                            self._amps_over = True
                    elif not self._amps_over:
                        self._amps_over_since = None
                else:
                    self._amps_tries = (0, 0)
                    if self._watch.amps is None or abs(self._watch.amps - d.amps) >= 0.5:
                        self._watch.sent_amps(now, d.amps)  # already set: what the wallbox should keep
                    elif self._beat_due(now):
                        # The same current again: the wallbox's failsafe counts the time since the last command.
                        if await self._async_call(st.domain, "set_value", {"entity_id": cur_id, "value": d.amps}):
                            self._beat = now
                if not over:
                    self._amps_over, self._amps_failed, self._amps_over_since = False, 0, None
            # Never start with more current than wanted; a charge that stays above it is paused.
            held = over and (self._amps_over or self._amps_failed >= AMPS_TRIES or (failed and is_on is not True))
            if held and is_on is True:
                self._amps_paused = now
            # After such a pause no start right away: a late report must not make the contactor flap.
            resting = self._amps_paused is not None and now - self._amps_paused < MIN_SWITCH_S and is_on is not True
            held = held or (d.on and resting) or (conflict and d.on)
            on = d.on and not held
            fail = "range" if conflict and d.on else "current" if over and (failed or held) else None
            if d.on and no_current and not conflict:
                pass  # no start without a current to set; a running charge goes on
            elif not d.on and is_on is not False and settling and not (self._load_held or {}).get("stopped"):
                pass  # the plan's goal may be higher than the target: wait for it before stopping
            elif on and self.closing:
                pass  # being handed back while this tick was under way: no start any more
            elif is_on is None or on != is_on:
                if await self._async_switch_charger(on):
                    self._charger_on = on
                    self._watch.sent_on(now, on)
                    self.async_update_listeners()
                else:
                    fail = "start" if on else "stop"
            elif self._watch.on is None and is_on is not None:
                self._watch.sent_on(now, is_on)
            self._set_cmd_fail(fail)
            # The car's own limit stops it on purpose: that is not a car that does not charge.
            car_limit = self._number(c.get(CONF_EV_CAR_LIMIT))
            at_car_limit = inp.ev_soc is not None and car_limit is not None and inp.ev_soc >= car_limit - 1
            # Only with a car known to be plugged in: without one, an idle wallbox is just waiting.
            self._set_stalled(self.ev_connected() is True and not at_car_limit
                              and self._watch.stalled(now, on=on, power_w=inp.ev))
        finally:
            self._drive_lock.release()
            self._drive_busy = False

    def _tune_charger(self) -> tuple[float | None, bool]:
        """Hand the solar control its settings; (power the car could take, the car is full)."""
        c, inp, ch = self.conf, self.inputs, self._charger
        ch.share = self.pv_share()
        ch.start_s = 60 * float(c.get(CONF_EV_START_DELAY, DEFAULT_EV_START_DELAY))
        ch.stop_s = 60 * float(c.get(CONF_EV_STOP_DELAY, DEFAULT_EV_STOP_DELAY))
        limit = self._charge_limit()
        full = inp.ev_soc is not None and limit is not None and inp.ev_soc >= limit
        bank = inp.bank
        if bank is not None and bank > 0:
            # Solar power the storage passes on is as good for the car as any other: only its battery counts.
            bank = max(0.0, bank - max(0.0, inp.pv.get(inp.bank_pv) or 0.0))
        ev = inp.ev
        if ev is None and self._charger_is_on():
            # No reading while it charges: what it was told to take. Counted as nothing, the car's own
            # use would look like missing sun and stop the charge again and again.
            ev = (self._number(c.get(CONF_EV_CURRENT)) or 0.0) * VOLTS * self.phases_now()
        avail = available_w(ev, inp.grid, inp.battery, self.battery_helps(), bank, self.bank_helps())
        return (None if avail is None else avail + self._shared()[0]), full

    def _driven(self) -> bool:
        """The Energy Center drives this wallbox now: its draw belongs to the sun the wallboxes share."""
        return bool(self.own_control and not self.dry and not self.sched.get("foreign") and self.ev_connected() is not False)

    def _shared(self) -> tuple[float, float, float]:
        """What the other wallboxes change for this one: (sun to add, load room taken, §14a allowance
        taken). Alone, all 0."""
        boxes = self.hub.boxes
        if len(boxes) < 2:
            return 0.0, 0.0, 0.0
        draws = [Draw(ev_w=(b.inputs.ev if b.inputs is not None else None) or 0.0, claim_w=b._claim[0], grid_w=b._claim[1],
                      driven=b._driven()) for b in boxes]
        me = boxes.index(self)
        return sun_extra(draws, me), room_used(draws, me), grid_used(draws, me)

    def _hold_to_limit(self, d: Decision, cap: float, min_a: int, max_a: int, throttle: bool = False) -> Decision:
        """Stop a charge the load limit (or the grid operator, ``throttle``) leaves no room for, and note what it holds back."""
        held = None
        by = {"by": "throttle"} if throttle else {}
        if d.on and cap < min_a:
            d, held = Decision(False, min_a), {"stopped": True, **by}
        elif d.on and cap < max_a and d.amps >= int(cap):
            held = {"stopped": False, "amps": int(cap), **by}
        elif not d.on and cap < min_a and self._load_held and self._load_held["stopped"]:
            held = self._load_held  # still waiting for room
        if held and held["stopped"] and not (self._load_held or {}).get("stopped"):
            self._log("throttle_stop" if throttle else "load_stop")
        if held != self._load_held:
            self._load_held = held
            self.async_update_listeners()
        return d

    def _max_a(self, min_a: int, hi: int, phases: int) -> int:
        max_a = max(min_a, max_amps(hi, phases, self._kw_limit()))
        if (fixed := self.fixed_amps()) is not None:
            max_a = max(min_a, min(max_a, fixed))
        return max_a

    def _set_dry(self, on: bool) -> None:
        """Start or end the dry run. Ended, the Energy Center tells the wallbox everything anew."""
        self.sched["dry_run"] = on
        self._dry = self._dry_real = self._dry_t = None
        self._charger.reset()
        self._watch.reset()
        self._charger_on = None
        self._failsafe = None
        self._set_stalled(False)
        self._set_cmd_fail(None)
        self._forget_amps()
        if on:
            self.sched["foreign"] = None  # nothing to keep out of: it switches nothing anyway
            self.sched["dry_stats"] = {"since": dt_util.utcnow().isoformat(timespec="seconds"), "same_s": 0.0, "diff_s": 0.0}
        self._log("dry_on" if on else "dry_off")

    async def _async_dry_drive(self, now: float) -> None:
        """The dry run: decide as async_drive_charger does, on a wallbox of its own in memory.

        It starts from what the wallbox does, then follows its own decisions, so the start and
        stop delays and the phase pause work as they would. Only starts, stops and phase switches
        go into the log; the current changes too often for it. Nothing is sent.
        """
        c, inp, ch = self.conf, self.inputs, self._charger
        if self.ev_connected() is False:
            ch.reset()
            self._dry = self._dry_real = self._dry_t = None
            return
        real_on = self._charger_is_on()
        if real_on is None:
            real_on = (inp.ev or 0) >= CHARGING_W
        real = {"on": bool(real_on), "amps": self._number(c[CONF_EV_CURRENT]), "ph": self.phases_now()}
        sim = self._dry or {"on": real["on"], "amps": real["amps"], "ph": real["ph"]}
        lo, hi = self.amp_range() or (6, 16)
        mode = self.mode_now() or "off"
        avail, full = self._tune_charger()
        ph, logged = sim["ph"], False
        if c.get(CONF_EV_PHASE_SWITCH) and not full:
            want = ch.phases(mode=mode, now=now, avail_w=avail, current=ph, min_a=lo)
            if want != ph:
                ch.switched(now)
                self._log("dry_phases", to=want, frm=ph)
                ph, logged = want, True
        load_cap, grid_cap = self.load_amps(ph, lo), self.throttle_amps(ph, avail)
        max_a, cap = self._max_a(lo, hi, ph), min(load_cap, grid_cap)
        d = ch.decide(mode=mode, now=now, avail_w=avail, phases=ph, min_a=lo, max_a=int(max(lo, min(max_a, cap))),
                      is_on=sim["on"], full=full)
        d = self._hold_to_limit(d, cap, lo, max_a, grid_cap < load_cap)
        if self.no_current_fits():
            d = Decision(False, lo)
        if d.on != sim["on"]:
            self._log("dry_switch", on=d.on, amps=d.amps if d.on else None, real=real["on"])
            logged = True
        stats = self.sched.get("dry_stats") or {"since": dt_util.utcnow().isoformat(timespec="seconds"), "same_s": 0.0, "diff_s": 0.0}
        if self._dry_t is not None:
            dt = min(120.0, max(0.0, now - self._dry_t))  # a long gap (a restart) does not count
            stats["same_s" if d.on == real["on"] else "diff_s"] += dt
        self.sched["dry_stats"] = stats
        self._dry, self._dry_real, self._dry_t = {"on": d.on, "amps": d.amps if d.on else None, "ph": ph}, real, now
        if logged:
            await self._store.async_save(self.sched)
        self.async_update_listeners()

    def _dry_payload(self) -> dict[str, Any] | None:
        if not self.dry:
            return None
        st = self.sched.get("dry_stats") or {}
        return {"want": self._dry, "real": self._dry_real, "since": st.get("since"),
                "same_s": round(st.get("same_s") or 0), "diff_s": round(st.get("diff_s") or 0)}
