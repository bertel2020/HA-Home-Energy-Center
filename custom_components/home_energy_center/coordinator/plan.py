"""The charging plan: what the user asked for and what the scheduler does about it."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import time
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_EV_MODE_ENTITY, CONF_EV_CAR_LIMIT, CONF_EV_CURRENT, CONF_EV_ENABLE, CONF_EV_PHASES, DEFAULT_EV_PHASES, OWN_MODES,
    CONF_EV_PHASE_SWITCH, CONF_EV_CO2, SCHEDULE_PV_MODES, CONF_EV_POWER, CONF_PRICE, DEFAULT_PRICE_CT, DEFAULT_BLIND_KWH,
    SCHEDULE_LOG_SIZE, CONF_BATTERY_LOCK, CONF_BATTERY_POWER,
)
from ..calibrate import cautious
from .. import noxcast
from ..prices import hourly_co2
from ..planner import (
    GREEN, STRATEGIES, SurplusHour, charge_schedule, plan_summary, next_appointment, range_km, slots_from_hours, soc_for_km,
    cautious_slots, sun_at_risk,
)
from .common import CALL_TIMEOUT_S, MIN_SWITCH_S, _LOGGER

PREFERS = ("cheap", "sun", GREEN)  # what "smart" can put first

# Once short of time it charges now until the plan would be done this many minutes before departure.
SPARE_MIN = 30
# With quarter-hour prices: at least half an hour between its own switches (less a tick's jitter).
QUARTER_SWITCH_S = 1740
# These act at once, without waiting for the hour or for the last switch: too low, short of time,
# the goal reached (else it goes on from the grid past it), and off.
AT_ONCE = ("min", "short", "done", "hold")


def _this_hour() -> datetime:
    """The hour going on, in UTC: in local time the hour repeated in autumn would count as one."""
    return dt_util.as_utc(dt_util.now().replace(minute=0, second=0, microsecond=0))



def car_sun_of(plan: dict[str, Any] | None, tz: Any, key: str = "pv_kwh") -> dict[Any, float]:
    """The plan's sun (or with ``key`` "grid_kwh" its grid) per local hour in W (an hour's kWh is
    its mean power); quarters add up."""
    out: dict[Any, float] = {}
    for x in (plan or {}).get("slots") or []:
        kwh = x.get(key) or 0.0
        at = dt_util.parse_datetime(x["t"]) if kwh > 0 else None
        if at is None:
            continue
        hour = at.astimezone(tz).replace(minute=0, second=0, microsecond=0)
        out[hour] = out.get(hour, 0.0) + kwh * 1000
    return out

class PlanMixin:
    """The charging plan: what the user asked for and what the scheduler does about it."""

    def _migrate_choice(self, stored: dict[str, Any]) -> None:
        """Up to version 0.1.0: four strategies side by side and "charge to full" of its own."""
        if "prefer" in stored:
            return
        strategy = stored.get("strategy")
        self.sched["prefer"] = strategy if strategy in PREFERS else "cheap"
        if strategy == "now":
            self.sched["back"] = "smart"
        # "Always full" is a standard goal of 100 % without the gentle limit; "once" ends.
        if stored.get("full") == "on":
            self.sched["target"], self.sched["gentle"] = 100.0, False
            self._log("full_moved")

    def choice(self) -> str:
        """How to charge: "off", "smart", "single" (smart this once, then off) or "now"."""
        if self.sched.get("hold"):
            return "off"
        if self.sched.get("strategy") == "now":
            return "now"
        return "single" if self.sched.get("single") else "smart"

    def prefers(self) -> tuple[str, ...]:
        """What "smart" puts first: the strategies without "now"."""
        return tuple(s for s in self.strategies() if s != "now")

    def _apply_choice(self, choice: str) -> None:
        sc = self.sched
        if choice == "now":
            if self.choice() != "now":
                sc["back"] = self.choice()
            sc["hold"], sc["strategy"], sc["single"] = False, "now", False
        else:
            prefer = sc.get("prefer")
            sc["hold"], sc["single"], sc["back"] = choice == "off", choice == "single", None
            sc["strategy"] = prefer if prefer in self.prefers() else "cheap"
        sc["plugged"] = self.ev_connected() is True

    def _surplus_forecast(self) -> list[SurplusHour]:
        if not self._history or not self._history[2].get("hours"):
            return []
        hours = self._history[2]["hours"]
        now = next((h for h in hours if h["kind"] == "now"), None)
        # Several wallboxes: the sun the ones before this one plan with is not this one's.
        taken: dict[Any, float] = {}
        for box in self.hub.boxes:
            if box is self:
                break
            for t, w in box.car_sun().items():
                taken[t] = taken.get(t, 0.0) + w
        tz = dt_util.get_default_time_zone()
        out = []
        for h in hours:
            if h["kind"] == "forecast" and "surplus" in h:
                day = "today" if now and h["day"] == now["day"] else "tomorrow"
                surplus = h["surplus"]
                if taken and (at := dt_util.parse_datetime(h["t"])) is not None:
                    surplus = max(0.0, surplus - taken.get(at.astimezone(tz).replace(minute=0, second=0, microsecond=0), 0.0))
                out.append(SurplusHour(h["t"], {"day": day, "hour": h["hour"]}, surplus))
        return out


    @property
    def own_control(self) -> bool:
        """The Energy Center drives the wallbox itself: a charging current and a way to start and stop."""
        c = self.conf
        return bool(c.get(CONF_EV_POWER) and c.get(CONF_EV_CURRENT) and c.get(CONF_EV_ENABLE))

    @property
    def dry(self) -> bool:
        """Dry run: the Energy Center drives nothing, it only works out and logs what it would do."""
        return bool(self.sched.get("dry_run")) and self.own_control

    def _mode_options(self) -> list[str]:
        if self.own_control:
            return list(OWN_MODES)
        st = self._state(self.conf.get(CONF_EV_MODE_ENTITY))
        return list(st.attributes.get("options", [])) if st is not None else []

    def mode_now(self) -> str | None:
        """The charge mode right now: the Energy Center's own, or the mapped entity's (None: unavailable)."""
        if self.own_control:
            return self.sched.get("mode") if self.sched.get("mode") in OWN_MODES else "pv"
        st = self._state(self.conf.get(CONF_EV_MODE_ENTITY))
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return st.state

    async def async_set_own_mode(self, mode: str) -> None:
        """Switch the Energy Center's own charge mode by hand (panel, select entity)."""
        if mode not in OWN_MODES:
            raise ValueError(mode)
        self.sched["mode"] = mode
        self._clear_foreign()
        await self._store.async_save(self.sched)
        self.async_update_listeners()
        await self.async_drive_charger()

    def _pv_mode(self) -> str | None:
        """The mode that charges with solar only: "pv" in older evcc versions, "smart" in newer ones."""
        opts = self._mode_options()
        return next((m for m in SCHEDULE_PV_MODES if m in opts), None)

    def can_automate(self) -> bool:
        """The scheduler can only switch a mode entity that offers off, now and a solar mode."""
        opts = self._mode_options()
        return "off" in opts and "now" in opts and self._pv_mode() is not None

    def _goal_soc(self, goal: Any, unit: str, left_kwh: float | None = None, at: Any = None) -> float | None:
        """An appointment's goal as a charge level; km via capacity and consumption, kWh on top of the level now."""
        if goal is None:
            return None
        if unit == "kWh":
            soc, cap = self.inputs.ev_soc if self.inputs else None, self.ev_capacity()
            if soc is None or not cap or left_kwh is None:
                return None
            return max(0.0, min(100.0, soc + left_kwh * self.eta() / float(cap) * 100))
        if unit == "km":
            c = self.conf
            return soc_for_km(float(goal), self.ev_capacity(), self.ev_consumption(at))
        return max(0.0, min(100.0, float(goal)))

    def _schedule(self, plan: dict[str, Any], max_kw: float, min_pv_kw: float) -> dict[str, Any]:
        """Plan up to the next appointment, and what the automation would do right now."""
        sc, c = self.sched, self.conf
        now = dt_util.now()
        tz = dt_util.get_default_time_zone()
        settings = {k: sc.get(k) for k in ("week", "days", "free", "min_soc", "strategy", "hold", "prefer", "speed", "back", "price_cap", "gentle", "pv_share", "bat_help", "on_plug", "amps", "by_amount", "amount_kwh", "blind_kwh", "other_car", "blind_unit", "blind_km", "loss_fixed", "dry_run")}
        settings["choice"] = self.choice()
        self._car_plan = None
        out: dict[str, Any] = {
            "auto": bool(sc.get("auto")), "can_auto": self.can_automate(),
            "paused": bool(sc.get("paused_until")), "paused_until": sc.get("paused_until"), "held": sc.get("restore") is not None,
            "settings": settings, "next": None, "state": "none", "plan": None, "alts": None, "deadline": None, "now": None,
            # Whether the own tariff lists the coming hours: only then "cheapest" is a choice of its own.
            "dynamic": bool(self._history and self._history[2].get("tariff_dynamic")),
            "slow_kw": self.slow_kw(),  # "now, slowly" can be had: the smallest current, more with sun
            "log": list(reversed(sc.get("log") or [])),
            "log_full": len(sc.get("log") or []) >= SCHEDULE_LOG_SIZE,  # older entries are gone
            "calendar": [{"at": d["at"].isoformat(), "goal": d["goal"], "unit": d["unit"], "title": d["title"]}
                         for d in self._calendar if d["at"] > now][:30],
        }
        # "free": no departure at all until one is chosen again; the weekly plan rests meanwhile.
        appt = None if sc.get("free") else next_appointment(now, sc.get("week"), sc.get("days"), tz, self._calendar, self.hub.away_rest())
        soc, cap = plan.get("soc"), self.ev_capacity()
        min_soc = sc.get("min_soc")
        below_min = soc is not None and min_soc is not None and soc < min_soc
        if appt:
            # An amount in kWh counts what went in since plugging in.
            by_kwh = appt["unit"] == "kWh" and appt["goal"] is not None
            total = float(appt["goal"]) if by_kwh else None
            # Without a charge level every goal becomes such an amount: km by the consumption,
            # a level in % the amount set for this case.
            blind = soc is None and not by_kwh
            if blind:
                cons = self.ev_consumption(appt["at"])
                km = float(appt["goal"]) if appt["unit"] == "km" and appt["goal"] is not None else (
                    float(sc.get("blind_km") or 100) if sc.get("blind_unit") == "km" else None)
                # km need energy in the battery: from the wallbox that much more.
                total = km * cons / 100 / self.eta() if km is not None and cons else float(sc.get("blind_kwh") or DEFAULT_BLIND_KWH)
            left = None if total is None else max(0.0, total - self.plug_kwh())
            goal = None if blind else self._goal_soc(appt["goal"], appt["unit"], left, appt["at"])
            # The consumption on the way: at the temperature of the departure.
            cons_at = self.ev_consumption(appt["at"])
            target = goal if goal is not None or by_kwh or blind else plan.get("target")
            # Gentle: everyday dates stop at 80 %, more only for a one-off date.
            if sc.get("gentle") and appt["source"] == "week" and target is not None and target > 80:
                target = 80.0
            # The car stops at its own limit: plan, costs and times only up to there,
            # unless the Energy Center raises that limit itself.
            limit = None if self.car_limit_writable() else self._number(c.get(CONF_EV_CAR_LIMIT))
            want = target
            capped = target is not None and limit is not None and 0 < limit < target
            if capped:
                target = limit
            out["next"] = {"at": appt["at"].isoformat(), "source": appt["source"], "title": appt.get("title"),
                           "goal": appt["goal"], "unit": appt["unit"],
                           "soc": None if target is None else round(target), "capped": capped, "want": None if want is None else round(want), "km": range_km(target, cap, cons_at),
                           "cold": self.cold_info(appt["at"])}
            if total is not None:
                out["next"]["left_kwh"] = round(left, 2)
                out["next"]["goal_kwh"] = round(total, 2)
                out["next"]["blind"] = blind
                if target is None:  # level unknown: the amount itself, in km
                    out["next"]["km"] = round(left * self.eta() / cons_at * 100) if cons_at else None
            out["deadline"] = appt["at"].isoformat()
            hist = self._history[2] if self._history else None
            # Without a known level an amount in kWh is planned as it is.
            # What the wallbox has to give: the level's energy plus the losses.
            need = (target - soc) / 100 * cap / self.eta() if soc is not None and target is not None and cap else left
            if need is None:
                out["state"] = "unknown"
            elif need < 0.05 or (target is not None and soc is not None and soc >= target - 0.5):
                out["state"] = "done"
            elif not hist or not hist.get("hours"):
                out["state"] = "no_forecast"
            else:
                min_kwh = max(0.0, (min_soc - soc) / 100 * cap / self.eta()) if below_min and cap else 0.0
                price = self.price_eur_kwh()
                if price is None:  # price sensor unavailable: never plan with free power
                    known = [h["price"] for h in hist["hours"] if h.get("price") is not None]
                    price = max(known) if known else float(c.get(CONF_PRICE, DEFAULT_PRICE_CT)) / 100
                slots = slots_from_hours(hist["hours"], now, self.surplus_w, price, appt["at"])
                strategies = self.strategies()
                chosen = sc.get("strategy") if sc.get("strategy") in strategies else "cheap"
                # Without a dynamic tariff "cheapest" would chase past hourly means: solar first instead.
                if not out["dynamic"] and chosen == "cheap":
                    chosen = "sun"
                co2, grams = self._co2_for(slots)
                # "Now", slowly: the smallest current all the time (more with sun is a bonus, not planned).
                slow_kw = self.slow_kw()

                def build(sl: list[Any]) -> dict[str, Any]:
                    ps = {s: charge_schedule(
                        slots=sl, need_kwh=need, max_kw=max_kw, min_pv_kw=min_pv_kw, feed_in=self.feed_in_eur_kwh(),
                        min_kwh=min_kwh, strategy=s, gentle=bool(sc.get("gentle")) and target is not None and target > 80, co2=co2, co2_grams=grams,
                        dynamic=bool(out["dynamic"]),
                    ) for s in strategies}
                    if slow_kw is not None:
                        ps["slow"] = charge_schedule(
                            slots=sl, need_kwh=need, max_kw=slow_kw, min_pv_kw=min(min_pv_kw, slow_kw), feed_in=self.feed_in_eur_kwh(),
                            min_kwh=min_kwh, strategy="now", co2=co2, co2_grams=grams)
                    return ps

                def pick(ps: dict[str, Any]) -> str:
                    # Slowly only while it makes it in time: else it charges at full power, as planned.
                    return "slow" if chosen == "now" and sc.get("speed") == "slow" and "slow" in ps and ps["slow"]["feasible"] else chosen

                plans = build(slots)
                # Tight: planned sun that may not come could not be made up afterwards. Then the plan
                # counts only on what a poor day brings, so it is ready even under clouds.
                share, days = self.cautious_share()
                key = pick(plans)
                risk = sun_at_risk(plans[key], slow_kw if key == "slow" else max_kw, slots, share)
                if risk >= 0.5:
                    plans = build(cautious_slots(slots, share))
                    out["cautious"] = {"share": share, "days": days, "risk_kwh": risk}
                chosen = pick(plans)
                out["plan"] = plans[chosen]
                self._car_plan = out["plan"]
                # Every strategy in short, so the page can show what each choice would mean.
                out["alts"] = {s: plan_summary(p) for s, p in plans.items()}
                out["state"] = "ok"
        out["now"] = self._want(out, below_min)
        self._last_why = out["now"]["why"]
        self._sched_state = out["state"]
        return out

    def cars_sun(self, key: str = "pv_kwh") -> dict[Any, float]:
        """car_sun of every wallbox together: what the cars' plans take per hour."""
        out: dict[Any, float] = {}
        for box in self.hub.boxes:
            for t, w in box.car_sun(key).items():
                out[t] = out.get(t, 0.0) + w
        return out

    def car_sun(self, key: str = "pv_kwh") -> dict[Any, float]:
        """The sun (W) the car's last plan takes per hour, for the storages' forecast; or its grid."""
        return car_sun_of(getattr(self, "_car_plan", None), dt_util.get_default_time_zone(), key)

    def car_help(self) -> float | None:
        """From which charge level the home battery gives to the car's grid charging: with its lock
        at work from where it may help (None: never), without it always (0). Of several, one without is enough."""
        locks = all(b.bat_on and b.house_battery_possible and b.conf.get(CONF_BATTERY_LOCK)
                    for b in self.batteries if not b.store_id or b.conf.get(CONF_BATTERY_POWER))
        if not locks:
            return 0.0
        v = self.sched.get("bat_help")
        return float(v) if v is not None else None

    def bat_first(self) -> float:
        """Below this charge level the home battery gets the sun before the car, as the solar control
        does it: up to where it may help the car; without that always (100)."""
        v = self.sched.get("bat_help")
        return float(v) if v is not None else 100.0

    def cautious_share(self) -> tuple[float, int]:
        """How much of the forecast a poor day still brings, and from how many days that is learned.

        Learned from the own roof; Noxcast's range is better, it knows how sure the weather ahead is.
        """
        share, days = cautious(self.forecast_log.rows, dt_util.utcnow(), dt_util.get_default_time_zone())
        ranged = noxcast.poor_day_share(self.hass, self.forecast_log.source)
        return (share if ranged is None else ranged), days

    def strategies(self) -> tuple[str, ...]:
        """The ways to charge on offer: "green" too when a sensor tells how clean grid power is."""
        return (*STRATEGIES, GREEN) if self.conf.get(CONF_EV_CO2) else STRATEGIES

    def _co2_for(self, slots: list[Any]) -> tuple[list[float | None] | None, bool]:
        """CO2 of grid power for each slot (lower is cleaner), and whether in g/kWh."""
        eid = self.conf.get(CONF_EV_CO2)
        if not eid:
            return None, False
        hours, grams = hourly_co2(self._state(eid))
        if not hours:
            return None, False
        return [hours.get(dt_util.as_utc(s.t).replace(minute=0, second=0, microsecond=0)) for s in slots], grams

    def slow_kw(self) -> float | None:
        """Power of "now, slowly": the smallest current, on one phase when the wallbox can switch.

        None when the wallbox has no such mode ("minpv": the smallest current, more with sun).
        """
        if "minpv" not in self._mode_options():
            return None
        c = self.conf
        amps = float((self.amp_range() or (6, 16))[0])
        phases = 1 if c.get(CONF_EV_PHASE_SWITCH) else int(c.get(CONF_EV_PHASES, DEFAULT_EV_PHASES))
        return round(max(6.0, amps) * 230 * phases / 1000, 1)

    def _want(self, sched: dict[str, Any], below_min: bool) -> dict[str, str]:
        """The mode for this hour and why: "off", "pv" (solar only), "minpv" or "now"."""
        out = self._want_mode(sched, below_min)
        # "Now, slowly": the smallest current and more with sun, unless time runs short.
        in_time = sched["state"] != "ok" or bool(((sched.get("alts") or {}).get("slow") or {}).get("feasible"))
        if (out["mode"] == "now" and out["why"] in ("plan", "strategy") and self.sched.get("strategy") == "now"
                and self.sched.get("speed") == "slow" and self.slow_kw() is not None and in_time):
            return {"mode": "minpv", "why": out["why"]}
        return out

    def _want_mode(self, sched: dict[str, Any], below_min: bool) -> dict[str, str]:
        sc = self.sched
        if sc.get("hold"):  # "Off" chosen: stays off until another way to charge is chosen
            return {"mode": "off", "why": "hold"}
        if below_min:
            return {"mode": "now", "why": "min"}
        # At or below the price limit the car always charges, with a departure too and past its goal.
        cap_eur, price = sc.get("price_cap"), self.price_eur_kwh()
        cheap = cap_eur is not None and price is not None and price <= cap_eur
        if sched["state"] == "ok" and sched["plan"]["slots"]:
            # Short of time: charge now. Back to the plan only with time to spare, or it flips at the edge.
            if not sched["plan"]["feasible"] or (self._last_why == "short" and not self._spare(sched)):
                return {"mode": "now", "why": "short"}
            mode = sched["plan"]["slots"][0]["mode"]
            if cheap and mode != "now":
                return {"mode": "now", "why": "cheap"}
            return {"mode": mode, "why": "plan"}
        if cheap:
            return {"mode": "now", "why": "cheap"}
        if sched["state"] == "done":
            return {"mode": "pv", "why": "done"}
        if sc.get("strategy") == "now":
            return {"mode": "now", "why": "strategy"}
        # "Smart once" without a departure to plan for: charge this once up to the goal, sun or not: the
        # smallest current, more as the surplus allows (full power only where the wallbox has no such mode).
        if sc.get("single"):
            return {"mode": "minpv" if "minpv" in self._mode_options() else "now", "why": "single"}
        return {"mode": "pv", "why": "sun"}

    @staticmethod
    def _spare(sched: dict[str, Any]) -> bool:
        """The plan is done SPARE_MIN minutes or more before the departure."""
        end = dt_util.parse_datetime(sched["plan"].get("last_end") or "")
        at = dt_util.parse_datetime((sched.get("next") or {}).get("at") or "")
        return end is not None and at is not None and at - end >= timedelta(minutes=SPARE_MIN)

    def _set_once(self, once: dict[str, Any]) -> None:
        """A one-off date and time, as before: it replaces the weekly entry of its day."""
        at = dt_util.parse_datetime(once.get("at") or "") if isinstance(once.get("at"), str) else None
        if at is None:
            return
        at = dt_util.as_local(at)
        days = dict(self.sched.get("days") or {})
        days[at.date().isoformat()] = {"t": at.strftime("%H:%M"), "goal": once.get("goal"), "unit": once.get("unit") or "%"}
        self.sched["days"] = days

    async def async_set_target_level(self, value: float) -> None:
        """Set the target level as the panel's bar does."""
        await self.async_set_schedule({"target": float(value)})

    async def async_set_schedule(self, change: dict[str, Any]) -> None:
        """Store what the user chose. Turning the automation off hands mode and target back."""
        was_auto = bool(self.sched.get("auto"))
        # A tile, or "take over again": the user wants the Energy Center to drive the wallbox again.
        if change.pop("take_over", False) or any(k in change for k in ("auto", "strategy", "hold", "choice", "prefer", "speed")):
            self._clear_foreign()
        if "auto" in change and bool(change["auto"]) != was_auto:
            self._log("on" if change["auto"] else "off")
            if change["auto"]:
                self.sched["release_pending"] = None  # in charge again, nothing to hand back
        if "once" in change:  # a date and time: the day of it differs from the week
            if change["once"] is None:
                self.sched["days"] = {}
            else:
                self._set_once(change["once"])
        if "day" in change:
            days = dict(self.sched.get("days") or {})
            if change["day"]["entry"] is None:
                days.pop(change["day"]["date"], None)
            else:
                days[change["day"]["date"]] = change["day"]["entry"]
            self.sched["days"] = days
        if "other_car" in change and bool(change["other_car"]) != bool(self.sched.get("other_car")):
            self._log("other_car", on=bool(change["other_car"]))
        if "dry_run" in change and bool(change["dry_run"]) != bool(self.sched.get("dry_run")):
            self._set_dry(bool(change.pop("dry_run")))
        for k in ("auto", "week", "free", "min_soc", "target", "price_cap", "gentle", "speed", "pv_share", "bat_help", "on_plug",
                  "amps", "by_amount", "amount_kwh", "blind_kwh", "other_car", "blind_unit", "blind_km", "loss_fixed"):
            if k in change:
                self.sched[k] = change[k]
        # How to charge. "strategy" and "hold" as before: a priority is "smart" with it, "now" is "now".
        choice = change.get("choice")
        if change.get("prefer") in self.prefers():
            self.sched["prefer"] = change["prefer"]
            choice = choice or (self.choice() if self.choice() in ("smart", "single") else "smart")
        if "strategy" in change:
            if change["strategy"] == "now":
                choice = choice or "now"
            else:
                self.sched["prefer"] = change["strategy"]
                choice = choice or (self.choice() if self.choice() in ("smart", "single") else "smart")
        if change.get("hold") is True:
            choice = "off"
        elif change.get("hold") is False and choice is None and self.choice() == "off":
            choice = "smart"
        if choice is not None:
            self._apply_choice(choice)
        # Choosing a departure ends "no departure".
        chosen = [*(change.get("week") or []), (change.get("day") or {}).get("entry")]
        if "free" not in change and (change.get("once") or any(e and e.get("t") and not e.get("off") for e in chosen)):
            self.sched["free"] = False
        if self.sched.get("strategy") not in self.strategies():
            self.sched["strategy"] = "cheap"
        if self.sched.get("prefer") not in self.prefers():
            self.sched["prefer"] = "cheap"
        self.sched["paused_until"] = None
        self._sched_hour = None  # a choice of the user acts right away, not after the hourly limit
        if was_auto and not self.sched["auto"]:
            await self._async_release_mode("off")
        await self._store.async_save(self.sched)
        await self.async_refresh()
        if self.sched["auto"]:
            await self._async_run_schedule()

    async def _async_set_mode(self, mode: str, why: str | None = None, user: bool = False) -> bool:
        entity_id = self.conf.get(CONF_EV_MODE_ENTITY)
        before = self.mode_now()
        try:
            if self.own_control:
                self.sched["mode"] = mode
            else:
                async with asyncio.timeout(CALL_TIMEOUT_S):  # one that hangs must not stop the scheduler for good
                    await self.hass.services.async_call(entity_id.split(".", 1)[0], "select_option", {"entity_id": entity_id, "option": mode}, blocking=True)
        except Exception as err:  # noqa: BLE001 - a failing wallbox integration must not break the Energy Center
            _LOGGER.warning("Could not switch %s to %s: %s", entity_id, mode, err)
            self._log("fail", to=mode, error=str(err)[:120])
            await self._store.async_save(self.sched)
            return False
        if why is not None:
            soc = self.inputs.ev_soc if self.inputs else None
            self._log("mode", to=mode, frm=before, why=why, user=user or None, soc=None if soc is None else round(soc),
                      price=None if self.price_eur_kwh() is None else round(self.price_eur_kwh() * 100, 1))
        self.sched["last_set"] = mode
        self._sched_hour = _this_hour()
        self._sched_wrote = time.monotonic()
        await self._store.async_save(self.sched)
        if self.own_control:
            await self.async_drive_charger()
        return True

    async def _async_release_mode(self, why: str) -> None:
        """Give the charge mode back to what it was before the scheduler took over.

        An entity that is unavailable right now, or a call that fails, keeps what is to be put
        back: the tick tries again until it worked (or the automation is in charge again).
        """
        restore, last = self.sched.get("restore"), self.sched.get("last_set")
        cur = self.mode_now()
        self._goal = None
        mode, pending = None, False
        if restore and last is not None and cur is None:
            pending = True
        # Only touch it if it is still the scheduler's own setting.
        elif restore and cur == last and restore in self._mode_options() and restore != cur:
            if await self._async_set_mode(restore):
                mode = restore
            else:
                pending = True
        if not pending:
            self.sched["restore"] = self.sched["last_set"] = None
        if pending:
            if not self.sched.get("release_pending"):
                self._log("wait", why=why)
            self.sched["release_pending"] = why
        else:
            self.sched["release_pending"] = None
        if mode is not None or not pending:
            self._log("release", why=why, mode=mode)
        await self._store.async_save(self.sched)

    async def _async_retry_release(self) -> None:
        """Hand back what could not be handed back before (the automation is off by now)."""
        why = self.sched.get("release_pending")
        if self._sched_busy or self.closing or not why or self.sched.get("auto"):
            return
        self._sched_busy = True
        try:
            await self._async_release_mode(why)
            self.async_update_listeners()
        finally:
            self._sched_busy = False

    async def _async_run_schedule(self) -> None:
        """Switch the charge mode to what the plan wants for the current hour.

        Rules that keep it harmless: only with the automation on and a mode entity that offers
        off, pv and now; never while the car is unplugged; one change per hour (with quarter-hour
        prices one per half hour); and a mode
        changed by hand (or by evcc) pauses it until the plan's deadline.
        """
        if self._sched_busy or self.closing or not self.sched.get("auto"):
            return
        self._sched_busy = True
        try:
            await self.async_history()  # the forecast also feeds the plan when no panel is open
            if self.data is None or self.closing or not self.sched.get("auto"):  # switched off meanwhile
                return
            cur = self.mode_now()
            if cur is None or not self.can_automate():
                return
            now = dt_util.now()
            paused = dt_util.parse_datetime(self.sched["paused_until"]) if self.sched.get("paused_until") else None
            if paused is not None:
                if now < paused:
                    return
                self.sched["paused_until"] = None
                self._log("resume")
                await self._store.async_save(self.sched)
            # A date that differed from the week is dropped the day after (in Home Assistant's time zone).
            today = dt_util.as_local(now).date().isoformat()
            days = self.sched.get("days") or {}
            gone = sorted(k for k in days if k < today)
            if gone:
                for k in gone:
                    if days[k].get("t") and not days[k].get("off"):
                        self._log("expired", at=f"{k}T{days[k]['t']}")
                self.sched["days"] = {k: v for k, v in days.items() if k >= today}
                await self._store.async_save(self.sched)
            ev = self._ev_payload()
            sched = ev["schedule"] if ev else None
            if sched is None or self.ev_connected() is False or sched["now"] is None:
                if self.sched.get("restore") is not None:
                    await self._async_release_mode("unplugged" if self.ev_connected() is False else "nothing")
                    self.async_update_listeners()
                return
            # Changed from outside since the scheduler's last write: the user is in charge now.
            # Right after its own write the wallbox may still report the old value.
            moved = self.sched.get("last_set") is not None and cur != self.sched["last_set"]
            if moved and self._sched_wrote is not None and time.monotonic() - self._sched_wrote < 120:
                return
            if moved:
                until = dt_util.parse_datetime(sched["deadline"]) if sched["deadline"] else now + timedelta(hours=12)
                self._goal = None
                self._log("pause", what="mode", to=cur, until=until.isoformat())
                self.sched["paused_until"] = until.isoformat()
                self.sched["last_set"] = self.sched["restore"] = None
                await self._store.async_save(self.sched)
                self.async_update_listeners()
                return
            # The appointment's goal is what the car charges to while the plan is in charge.
            goal = (sched.get("next") or {}).get("soc")
            self._goal = float(goal) if sched["state"] == "ok" and goal is not None else None
            # "Smart once" ends at its goal: from then on the car does not charge.
            soc, limit = self.inputs.ev_soc if self.inputs else None, goal if goal is not None else self.ev_target()
            left = (sched.get("next") or {}).get("left_kwh")
            # The car stops at its own limit although the Energy Center cannot move it: that is the goal then.
            car_limit = self._number(self.conf.get(CONF_EV_CAR_LIMIT))
            if limit is not None and car_limit is not None and not self.car_limit_writable():
                limit = min(limit, car_limit)
            reached = (soc is not None and limit is not None and soc >= limit - 0.5) or (soc is None and left is not None and left < 0.05)
            # Without a charge level and without a departure the amount set for this case is the goal.
            if soc is None and left is None and not sched.get("next") and self.choice() == "single":
                reached = self.plug_kwh() >= float(self.sched.get("blind_kwh") or DEFAULT_BLIND_KWH)
            if self.choice() == "single" and sched["now"]["why"] not in ("min", "cheap") and reached:
                self._end_this_charge("single", "goal")
                await self._store.async_save(self.sched)
                self.async_update_listeners()
                sched["now"] = {"mode": "off", "why": "hold"}
            want = sched["now"]["mode"]
            if want == "pv":
                want = self._pv_mode() or want
            hour = _this_hour()
            if want == cur:
                self.sched["last_set"] = want
                return
            quarters = bool((sched.get("plan") or {}).get("quarters"))
            if (self.sched.get("last_set") is not None and self._sched_hour == hour and not quarters
                    and sched["now"]["why"] not in AT_ONCE):
                return  # one change per hour: no flapping when the forecast shifts
            wait = QUARTER_SWITCH_S if quarters else MIN_SWITCH_S
            if (self._sched_hour is not None and self._sched_wrote is not None and sched["now"]["why"] not in AT_ONCE
                    and time.monotonic() - self._sched_wrote < wait):
                return  # not again within minutes of its own switch; a choice of the user acts right away
            if self.sched.get("restore") is None:
                self.sched["restore"] = cur if cur in self._mode_options() else self._pv_mode()
                await self._store.async_save(self.sched)
            # Right after a choice of the user (the hourly limit is lifted): the switch follows that choice.
            if await self._async_set_mode(want, sched["now"]["why"], user=self._sched_hour is None):
                self.async_update_listeners()
        finally:
            self._sched_busy = False
            if self.data is not None:
                self._sched_ran = True  # the plan's goal is known (or there is none): the start grace ends
