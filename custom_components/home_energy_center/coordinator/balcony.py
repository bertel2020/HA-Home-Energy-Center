"""The balcony battery: forecast, control and handing back."""

from __future__ import annotations

from datetime import timedelta
import time
from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from ..const import (
    DEFAULT_BATTERY_RESERVE, CONF_NAMES, BANK_FORECAST_S, BANK_SHARE, CONF_BALCONY_CAPACITY, CONF_BALCONY_EFFICIENCY,
    CONF_BALCONY_FAULT, CONF_BALCONY_MAX_DISCHARGE, CONF_BALCONY_MAX_SOC, CONF_BALCONY_MODE, CONF_BALCONY_OUTPUT,
    CONF_BALCONY_PV, CONF_BALCONY_RESERVE, CONF_EV_POWER, CONF_PV_POWER, CONF_BALCONY_SOC, CONF_BALCONY_SUN, CONF_BALCONY_TEMP,
)
from ..bank import BankHour, control_option, decide as bank_decide, full_level, let_go_option, offer, plan_day, plan_rows, share_need
from .. import notes, noxcast
from ..history import async_entry_forecast
from ..roles import bank_forecasts, bank_power
from ..planner import hours_until_reserve
from ..model import to_watts
from .common import _LOGGER

BANK_LATE_S = 900  # a bank may report the control mode this late after it was told


class BalconyMixin:
    """The balcony battery: forecast, control and handing back."""

    def balcony_name(self) -> str:
        """The balcony plant's name: an own one (kept with its modules), else its device's."""
        own, power = self.conf.get(CONF_BALCONY_PV), bank_power(self.conf)
        return self.label_of(own if (self.conf.get(CONF_NAMES) or {}).get(own) or not power else power)

    def _balcony_payload(self) -> dict[str, Any] | None:
        """The balcony plant's storage; None without one (its modules are in the list of PV systems)."""
        c, inp, s = self.settings(), self.inputs, self.data
        power = bank_power(c)
        if not power:
            return None
        reserve = float(c.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE))
        capacity = c.get(CONF_BALCONY_CAPACITY)
        soc = inp.bank_soc if inp else None
        return {
            "id": power, "soc_id": c.get(CONF_BALCONY_SOC), "pv_id": c[CONF_BALCONY_PV],
            "name": self.balcony_name(), "named": c[CONF_BALCONY_PV] in (c.get(CONF_NAMES) or {}), "soc": soc, "w": inp.bank if inp else None,
            "capacity_kwh": capacity, "reserve": reserve,
            "max_soc": c.get(CONF_BALCONY_MAX_SOC), "limits": self.limits("balcony"),
            "stored_kwh": round(soc / 100 * capacity, 2) if soc is not None and capacity else None,
            "hours_left": hours_until_reserve(soc, capacity, reserve, s.flow_of(self.store_id or "balcony").discharge if s else 0.0),
            "outlook": self._outlook("bank_outlook"),
            "bank": self._bank,
            "fault": self._fault_of(c.get(CONF_BALCONY_FAULT)),
            "temp": self._temperature(c.get(CONF_BALCONY_TEMP)),
        }

    def _outlook(self, first: str) -> dict[str, Any] | None:
        """This storage's day ahead from the timeline; ``first``: where the first one's is."""
        if not self._history:
            return None
        return (self._history[2].get("outlooks") or {}).get(self.store_id) if self.store_id else self._history[2].get(first)

    def bank_out_max(self) -> float | None:
        """What the bank may give the house at most (W): the output number's maximum, else the setting."""
        st = self._state(self.conf.get(CONF_BALCONY_OUTPUT))
        top = st.attributes.get("max") if st is not None else None
        if isinstance(top, (int, float)) and top > 0:
            return float(to_watts(float(top), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT)) or top)
        value = self.settings().get(CONF_BALCONY_MAX_DISCHARGE)
        return float(value) if value else None

    async def async_bank_forecast(self) -> dict[Any, float] | None:
        """The forecast of the balcony modules (Wh per hour), all chosen ones added up; read again once it
        is older than BANK_FORECAST_S."""
        chosen = bank_forecasts(self.conf)
        mono = time.monotonic()
        if not chosen or not self.conf.get(CONF_BALCONY_PV):
            self._bank_fc, self._bank_parts = None, {}
            return None
        if self._bank_fc_read is not None and mono - self._bank_fc_read < BANK_FORECAST_S:
            return self._bank_fc
        parts: dict[str, dict[Any, float]] = {}
        settled = True
        for eid in chosen:
            if noxcast.is_noxcast(self.hass, eid):
                # One Noxcast entry holds all systems, its sum would count the roof too: read this system's hours.
                own = noxcast.system_forecast(self.hass, eid)
                if own is None:  # not there yet, after a restart: keep what is known and look again next time
                    own, settled = self._bank_parts.get(eid), False
            else:
                entry = er.async_get(self.hass).async_get(eid)
                own = await async_entry_forecast(self.hass, entry.config_entry_id) if entry and entry.config_entry_id else None
            if own is not None:
                parts[eid] = own
        total: dict[Any, float] = {}
        for own in parts.values():
            for t, wh in own.items():
                total[t] = total.get(t, 0.0) + wh
        self._bank_fc, self._bank_parts = total if parts else None, parts
        if settled:
            self._bank_fc_read = mono
        return self._bank_fc

    def _bank_hours(self, now: Any) -> list[BankHour]:
        """The rest of today from the bank's forecast, the hour going on cut to what is left of it."""
        if not self._bank_fc:
            return []
        end = dt_util.start_of_local_day() + timedelta(days=1)
        out = []
        for t, wh in sorted(self._bank_fc.items()):
            stop = t + timedelta(hours=1)
            if stop <= now or t >= end:
                continue
            frac = min(1.0, (stop - max(t, now)).total_seconds() / 3600)
            out.append(BankHour(t, float(wh), float(wh) * BANK_SHARE, frac))
        return out

    def _sun_down(self) -> bool:
        """The sun is down: the sun entity says below_horizon, or an elevation sensor reads below 0°.
        Without a chosen entity it is sun.sun; unknown counts as up."""
        st = self._state(self.conf.get(CONF_BALCONY_SUN) or "sun.sun")
        if st is None:
            return False
        if st.state == "below_horizon":
            return True
        try:
            return float(st.state) < 0
        except (TypeError, ValueError):
            return False

    def bank_options(self) -> tuple[str | None, list[str]]:
        """The mode option in which the output setpoint applies, and all options of the mode select."""
        st = self._state(self.conf.get(CONF_BALCONY_MODE))
        opts = [str(o) for o in (st.attributes.get("options") or [])] if st is not None else []
        return control_option(opts), opts

    def bank_can_control(self) -> bool:
        """Mapped well enough to drive: own modules, an output number and a mode with a control option."""
        c = self.conf
        return bool(bank_power(c) and c.get(CONF_BALCONY_OUTPUT) and c.get(CONF_BALCONY_MODE)) and self.bank_options()[0] is not None

    def bank_first(self) -> bool:
        """The storage charges before it helps the house: it can be driven and is not used by day."""
        return self.bank_can_control() and not self.sched.get("bank_day")

    def _bank_live(self) -> bool:
        """The Energy Center drives the bank now: switched on, nobody else in charge, not let go."""
        return bool(self.sched.get("bank_on")) and not self.sched.get("bank_foreign") and not self._bank_let_go and self.bank_can_control()

    def _bank_output(self) -> tuple[float | None, float, float]:
        """The output number now (W), its smallest value (W) and the factor from its unit to W."""
        st = self._state(self.conf.get(CONF_BALCONY_OUTPUT))
        unit = st.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if st is not None else None
        factor = to_watts(1.0, unit) or 1.0
        lo = st.attributes.get("min") if st is not None else None
        value = self._number(self.conf.get(CONF_BALCONY_OUTPUT))
        return (value * factor if value is not None else None,
                float(lo) * factor if isinstance(lo, (int, float)) and lo > 0 else 0.0, factor)

    async def async_set_bank(self, change: dict[str, Any]) -> None:
        """Switch the control on or off, take over again after someone else set the bank, or
        choose the mode it is left in. Off: the bank is left in that mode at once."""
        sc = self.sched
        if "fallback" in change:
            sc["bank_fallback"] = change["fallback"]
        if "day" in change:
            sc["bank_day"] = bool(change["day"])
        if change.get("take_over") and sc.get("bank_foreign"):
            sc["bank_foreign"] = None
            self._bank_reset()
        if "on" in change and bool(change["on"]) != bool(sc.get("bank_on")):
            if change["on"]:
                mode = self._state(self.conf.get(CONF_BALCONY_MODE))
                ctl = self.bank_options()[0]
                if mode is not None and mode.state != ctl and mode.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                    sc["bank_prior"] = mode.state
                sc["bank_on"], sc["bank_foreign"], sc["bank_release"] = True, None, False
                self._bank_let_go = False
                sc["bank_mode_sent"] = None
                self._bank_reset()
            else:
                # Handed back by the tick below, and again until the bank reports it.
                sc["bank_on"], sc["bank_release"] = False, True
                self._bank_reset()
        await self._store.async_save(sc)
        self._sync_bank_issue()
        await self.async_bank_tick()

    def _bank_reset(self) -> None:
        """Everything is sent anew on the next tick."""
        self._bank_step.reset()
        self._bank_watch.reset()
        self._bank_grid.clear()
        self._bank_mode_at = None
        self._bank_fail = None

    async def _async_bank_release(self) -> bool:
        """Leave the bank in the mode the settings say (nothing when it is to stay as it is)."""
        c, sc = self.conf, self.sched
        ctl, opts = self.bank_options()
        opt = let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts)
        mode = self._state(c.get(CONF_BALCONY_MODE))
        if not opt or mode is None or mode.state == opt:
            return True
        ok = await self._async_call(c[CONF_BALCONY_MODE].split(".", 1)[0], "select_option", {"entity_id": c[CONF_BALCONY_MODE], "option": opt})
        _LOGGER.info("Balcony battery left in %s%s", opt, "" if ok else " (failed)")
        return ok

    async def async_bank_let_go(self, why: str) -> None:
        """The Energy Center stops for good (Home Assistant stops, the entry is disabled or removed):
        leave the bank as the settings say, once. Not while someone else is in charge of it."""
        sc = self.sched
        driving = sc.get("bank_on") and not sc.get("bank_foreign")
        if self._bank_let_go or not (driving or sc.get("bank_release")) or not self.bank_can_control():
            return
        self._bank_let_go = True
        async with self._bank_lock:
            await self._async_bank_release()
        _LOGGER.debug("Balcony battery let go: %s", why)

    async def _async_bank_return(self) -> None:
        """The control was switched off: hand the bank back until it reports another mode."""
        sc, c = self.sched, self.conf
        if not sc.get("bank_release"):
            return
        mode = self._state(c.get(CONF_BALCONY_MODE))
        ctl, opts = self.bank_options()
        if c.get(CONF_BALCONY_MODE) and (mode is None or mode.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)):
            self._bank_fail = "release"  # cannot be reached: tried again once it is back
            return
        opt = let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts)
        mono = time.monotonic()
        if mode is not None and mode.state == ctl:
            sc["bank_mode_sent"] = None
        # Told to take the control mode and not there yet: it still may, so the return waits for it.
        sent = sc.get("bank_mode_sent")
        coming = sent is not None and dt_util.utcnow().timestamp() - sent < BANK_LATE_S
        if mode is None or not opt or opt == ctl or (mode.state != ctl and not coming):
            sc["bank_release"], sc["bank_mode_sent"], self._bank_fail = False, None, None
            await self._store.async_save(sc)
            return
        if mode.state != ctl:
            return
        if self._bank_mode_at is None or mono - self._bank_mode_at >= 300:
            again = self._bank_mode_at is not None
            self._bank_mode_at = mono
            if not await self._async_bank_release() or again:
                self._bank_fail = "release"

    async def _async_bank_foreign(self, what: str) -> None:
        """Someone else set the bank: keep out until the user hands it back."""
        self.sched["bank_foreign"] = {"what": what, "at": dt_util.utcnow().isoformat(timespec="seconds")}
        self.events.add(dt_util.utcnow(), "bank_foreign", name=self.balcony_name(), what=what)
        self._bank_reset()
        await self._store.async_save(self.sched)

    async def async_banks_let_go(self, why: str) -> None:
        """Every balcony storage, see async_bank_let_go."""
        for plant in self.hub.plants:
            await plant.async_bank_let_go(why)

    async def async_release_bank(self, new: Any) -> bool:
        """The settings are about to name other control entities (``new``: this plant's, empty when it is
        removed): hand the bank back first. False when it could not be reached."""
        old, sc, ok = self.conf, self.sched, True
        if not old.get(CONF_BALCONY_MODE) or not (
                any(old.get(k) != new.get(k) for k in (CONF_BALCONY_OUTPUT, CONF_BALCONY_MODE)) or (bank_power(old) and not bank_power(new))):
            return True
        if (sc.get("bank_on") and not sc.get("bank_foreign")) or sc.get("bank_release"):
            self._bank_let_go = True  # no tick may take it over again
            async with self._bank_lock:
                st = self._state(old.get(CONF_BALCONY_MODE))
                # A call on an entity that is gone does nothing, and a mode still on its way may arrive after this: say so.
                if st is None or st.state == STATE_UNAVAILABLE or not await self._async_bank_release() or sc.get("bank_mode_sent"):
                    ok = False
        sc.update(bank_on=False, bank_foreign=None, bank_release=False, bank_prior=None, bank_fallback=None, bank_mode_sent=None)
        self._bank_reset()
        await self._store.async_save(sc)
        return ok

    async def async_bank_tick(self) -> None:
        """Every balcony storage (every 30 s): what the house needs is shared among those the Energy
        Center drives, worked out once, before any of them is told something new."""
        hub = self.hub
        shares: dict[str, float] = {}
        if len(hub.plants) > 1 and hub.inputs is not None and not hub.closing:
            for plant in hub.plants:
                await plant.async_bank_forecast()
            shares = hub.bank_shares()
        for plant in hub.plants:
            if bank_power(plant.conf):
                await plant._async_bank_step(shares.get(plant.store_id))

    def bank_shares(self) -> dict[str, float]:
        """W each driven balcony storage is to cover of the house's need; nothing with fewer than two.

        One that is not driven runs on its own: what it gives is in the grid's reading already."""
        live = [(p, f) for p in self.plants if p._bank_live() and (f := p._bank_facts()[1]) is not None]
        inp = self.inputs
        if len(live) < 2:
            self._banks_grid.clear()
            return {}
        # What the home batteries, or a storage left to itself, charge with is no need of the house.
        driven = {p.store_id for p, _ in live}
        charging = sum(min(0.0, w or 0.0) for w, _ in inp.homes())
        charging += sum(min(0.0, p.inputs.bank or 0.0) for p in self.plants if p.store_id not in driven)
        grid = self._banks_grid.add(time.monotonic(), None if inp.grid is None else inp.grid + charging)
        if grid is None:
            return {}
        offers = []
        for _, f in live:
            base = bank_decide(**{**f, "grid_w": None})
            offers.append(offer(base_w=base.w if base else 0.0, pv_w=f["pv_w"], soc=f["soc"], reserve=f["reserve"], capacity_kwh=f["capacity_kwh"],
                                out_max_w=f["out_max_w"], full_soc=f["full_soc"], day_use=f["day_use"], sun_down=f["sun_down"], car=f["car_counts"]))
        car = max(0.0, inp.ev or 0.0)
        house = sum(f["output_w"] or 0.0 for _, f in live) + grid - car
        return {p.store_id: w for (p, _), w in zip(live, share_need(offers, house, car))}

    async def _async_bank_step(self, share: float | None = None) -> None:
        """Work out what the balcony battery should give the house, and set it.

        Switched off: a dry run, nothing is sent; what would go out under the same limits
        (bank.Stepper) is counted. Switched on: the mode goes to the control option, the setpoint
        goes out under those limits. A value or mode the Energy Center did not set: it keeps out.
        ``share``: this one's part of the need, with several.
        """
        if self._bank_busy or self.closing or self.inputs is None:
            return
        self._bank_busy = True
        try:
            await self._bank_lock.acquire()
        except BaseException:  # cancelled while waiting: not marked busy for good
            self._bank_busy = False
            raise
        try:
            if self.closing:
                return
            await self.async_bank_forecast()
            await self._async_bank_return()
            state, sp, out_max = self._bank_state(share)
            if sp is not None and out_max:
                if self._bank_live():
                    await self._async_bank_drive(sp.w, out_max)
                else:
                    self._bank_step.want(time.monotonic(), sp.w, out_max)
            state.update(sent_w=self._bank_step.last, cmds_today=self._bank_step.sent, **self._bank_ctl())
            self._bank = state
            self._sync_bank_issue()
        finally:
            self._bank_lock.release()
            self._bank_busy = False
        self.async_update_listeners()

    @callback
    def _sync_bank_issue(self) -> None:
        """A note in the repairs while the control waits because someone else set the bank."""
        sc, want = self.sched, None
        foreign = sc.get("bank_foreign")
        if sc.get("bank_on") and foreign and not self.closing:
            key = CONF_BALCONY_MODE if foreign.get("what") == "mode" else CONF_BALCONY_OUTPUT
            eid = self.conf.get(key)
            want = {"entity": self.name_of(eid) if eid else ""}
        notes.sync_bank(self.hass, self.config_entry.entry_id, want, self._bank_issue, self.store_id)

    def _bank_ctl(self) -> dict[str, Any]:
        """The control's side of the panel state."""
        sc = self.sched
        ctl, opts = self.bank_options()
        leave = let_go_option(sc.get("bank_fallback"), sc.get("bank_prior"), ctl, opts)
        return {
            "dry": not self._bank_live(), "on": bool(sc.get("bank_on")), "foreign": sc.get("bank_foreign"),
            "can": self.bank_can_control(), "ctl_option": ctl, "options": opts, "fallback": sc.get("bank_fallback"),
            "day": bool(sc.get("bank_day")),
            "prior": sc.get("bank_prior"), "leave": leave, "leave_meter": bool(leave) and self._bank_meter_risk(),
            "fail": self._bank_fail, "release": bool(sc.get("bank_release")),
        }

    def _bank_meter_risk(self) -> bool:
        """Handed back, the bank goes by its own meter (smartmeter mode on the Anker Solarbank). Where the
        house also has a roof system or a wallbox, that meter often sits behind them and reads the house's
        use, not the grid: the bank then discharges by day while the roof exports, and into the car at night."""
        c = self.conf
        roof = [e for e in (c.get(CONF_PV_POWER) or []) if e and e != c.get(CONF_BALCONY_PV)]
        return bool(roof or c.get(CONF_EV_POWER))

    async def _async_bank_drive(self, target_w: float, out_max: float) -> None:
        c, mono = self.conf, time.monotonic()
        ctl = self.bank_options()[0]
        mode = self._state(c[CONF_BALCONY_MODE])
        value, lo, factor = self._bank_output()
        # The output may read unknown outside the control mode (the Anker Solarbank in smartmeter mode):
        # the mode is still set, only the output waits for a reading.
        if mode is None or mode.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        what = self._bank_watch.foreign(mono, value=value, mode=mode.state, control=ctl)
        if what:
            await self._async_bank_foreign(what)
            return
        if mode.state != ctl:
            # The output counts only in the control mode: nothing is written until the bank reports it.
            if self._bank_mode_at is None or mono - self._bank_mode_at >= 300:
                self._bank_mode_at = mono
                self._bank_watch.note_mode_write()
                ok = await self._async_call(c[CONF_BALCONY_MODE].split(".", 1)[0], "select_option", {"entity_id": c[CONF_BALCONY_MODE], "option": ctl})
                self._bank_fail = None if ok else "mode"
                if ok:  # wall clock and stored: a restart must not forget what is on its way
                    self.sched["bank_mode_sent"] = dt_util.utcnow().timestamp()
                    await self._store.async_save(self.sched)
            return
        if value is None:
            return
        if self.sched.get("bank_mode_sent"):
            self.sched["bank_mode_sent"] = None
            await self._store.async_save(self.sched)
        if self._bank_fail == "mode":
            self._bank_fail = None
        last = self._bank_step.last
        w = self._bank_step.want(mono, max(lo, target_w), out_max, lo)
        if w is None:
            return
        ok = await self._async_call(c[CONF_BALCONY_OUTPUT].split(".", 1)[0], "set_value",
                                    {"entity_id": c[CONF_BALCONY_OUTPUT], "value": round(w / factor, 3)})
        if ok:
            if not self._bank_watch.sent:
                # The entity may come back once with what stood there before: that is nobody else.
                self._bank_watch.note_sent(mono, value)
            self._bank_watch.note_sent(mono, w)
            for plant in self.hub.plants:  # the house sees the new output at once: start the mean anew
                plant._bank_grid.clear()
            self.hub._banks_grid.clear()
            self._bank_fail = None
        else:
            self._bank_step.undo(last, mono)  # tried again after the gap
            self._bank_fail = "output"

    def _bank_facts(self) -> tuple[dict[str, Any], dict[str, Any] | None, Any, list[BankHour]]:
        """(the panel's state so far, what decide needs without the smoothed grid, the day's plan, its hours);
        without the facts while something is missing."""
        c, inp, bc = self.conf, self.inputs, self.settings()
        now = dt_util.utcnow()
        today = dt_util.now().date()
        if today != self._bank_day:
            self._bank_day, self._bank_step.sent = today, 0
        pv = self._watts(c.get(CONF_BALCONY_PV))
        out_max = self.bank_out_max()
        cap = bc.get(CONF_BALCONY_CAPACITY)
        missing = [k for k, v in (("soc", inp.bank_soc), ("capacity", cap), ("out_max", out_max), ("pv", pv)) if v is None or v == ""]
        mode = self._state(c.get(CONF_BALCONY_MODE))
        state: dict[str, Any] = {
            "pv_w": pv, "real_w": inp.bank, "out_max_w": out_max, "missing": missing,
            "forecast": bool(self._bank_fc), "has_forecast": bool(bank_forecasts(c)),
            "mode": mode.state if mode is not None else None, "output_id": c.get(CONF_BALCONY_OUTPUT),
        }
        if missing:
            return state, None, None, []
        hours = self._bank_hours(now)
        eff = float(bc.get(CONF_BALCONY_EFFICIENCY) or 100) / 100
        top = float(bc.get(CONF_BALCONY_MAX_SOC) or 100)  # the bank's own charge limit
        full_soc = full_level(top)
        state["full_soc"] = full_soc
        day_use = bool(self.sched.get("bank_day"))
        plan = plan_day(hours, soc=float(inp.bank_soc), capacity_kwh=float(cap), out_max_w=float(out_max),
                        efficiency=eff, now=now, top=top, hold=day_use) if hours else None
        live = self._bank_live()
        # Driving it, the bank gives what was sent: its own reading comes minutes late over the cloud.
        output = self._bank_step.last if live and self._bank_step.last is not None else inp.bank
        # What the home batteries charge with is no need of the house: the storage must not empty into them.
        grid = None if inp.grid is None else inp.grid + sum(min(0.0, w or 0.0) for w, _ in inp.homes())
        if hours and inp.bank_soc >= full_soc and hours[0].t <= now:
            # Full, the bank turns its modules down: count what they could make (cautious forecast).
            pv = max(pv, hours[0].low)
        facts = {
            "pv_w": pv, "output_w": output, "grid_w": grid, "ev_w": inp.ev, "car_counts": self.bank_helps(),
            "soc": inp.bank_soc, "reserve": float(bc.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)),
            "out_max_w": float(out_max), "charge_w": plan.charge_w_now(hours) if plan else None, "full_soc": full_soc,
            "day_use": day_use, "sun_down": self._sun_down(), "capacity_kwh": float(cap),
        }
        return state, facts, plan, hours

    def _bank_state(self, share: float | None = None) -> tuple[dict[str, Any], Any, float | None]:
        state, facts, plan, hours = self._bank_facts()
        if facts is None:
            return state, None, None
        if self._bank_live():
            facts["grid_w"] = self._bank_grid.add(time.monotonic(), facts["grid_w"])
        sp = bank_decide(**facts, need_w=share)
        out_max = facts["out_max_w"]
        iso = lambda t: t.isoformat(timespec="minutes") if t else None  # noqa: E731
        state.update(
            want_w=round(sp.w) if sp else None, why=sp.why if sp else None,
            plan={
                "full_at": iso(plan.full_at), "naive_full_at": iso(plan.naive_full_at), "held": plan.held,
                "clip_kwh": round(plan.clip_wh / 1000, 2), "naive_clip_kwh": round(plan.naive_clip_wh / 1000, 2),
                "short_kwh": round(plan.short_wh / 1000, 2), "rows": plan_rows(hours, plan),
            } if plan else None,
        )
        return state, sp, out_max
