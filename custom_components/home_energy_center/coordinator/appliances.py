"""Appliances with a start window: planning their start, starting them and seeing them end.

The run itself (ready, planned, starting, running, done) is ``appliance.Job``; here it meets Home
Assistant: the forecast, the power sensor, the start entity and the recorder the programme is
learnt from. What it does survives a restart in ``sched["appliances"]``.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from functools import partial
import time
from typing import Any

from homeassistant.util import dt as dt_util

from ..appliance import FIX_BEFORE, Job, Program, best_start, find_runs, finish_by, hourly_wh, last_start, learn, manual_program, slots_from, take
from ..clocktime import async_twelve_hours, clock
from ..const import (
    CONF_APPLIANCE_SETUP, CONF_APPLIANCES, CONF_EV_CO2, DEFAULT_APPLIANCE_FINISH, DEFAULT_APPLIANCE_KWH,
    DEFAULT_APPLIANCE_MINUTES, DOMAIN, HISTORY_TTL_S,
)
from ..prices import hourly_co2
from ..questions import worth_waiting
from ..recommend import best_window
from .common import _LOGGER

# The programme is learnt from this much history, and again after each run and once a day.
LEARN_DAYS = 30
LEARN_EVERY_S = 86400
# How far the tip for whoever can wait past the deadline looks.
LONGER_MIN = 24 * 60
EVENT = f"{DOMAIN}_appliance"
# What a message is sent for, and its English text should the translations be missing.
TOLD = ("due", "failed", "done")
FALLBACK = {
    "appliance_title": "Home Energy Center",
    "appliance_due": "{appliance}: start it now, done at about {end}.",
    "appliance_due_sun": "{appliance}: start it now, done at about {end} with {sun} sun.",
    "appliance_failed": "{appliance} should have started but draws no power. Is it on with the programme chosen?",
    "appliance_done": "{appliance} is done ({kwh} kWh).",
}


class ApplianceMixin:
    """Appliances with a start window."""

    def _appliance_init(self) -> None:
        self._ap_learnt: dict[str, float] = {}  # monotonic time of the last learning, per appliance
        self._ap_learning: set[str] = set()
        self._ap_lock = asyncio.Lock()

    # ------------------------------------------------------------------ settings and state

    @property
    def appliance_ids(self) -> list[str]:
        return list(self.conf.get(CONF_APPLIANCES) or [])

    def appliance_conf(self, eid: str) -> dict[str, Any]:
        x = (self.conf.get(CONF_APPLIANCE_SETUP) or {}).get(eid) or {}
        return {"finish": DEFAULT_APPLIANCE_FINISH, "prefer": "sun", "minutes": DEFAULT_APPLIANCE_MINUTES,
                "kwh": DEFAULT_APPLIANCE_KWH, "off_after": False, **x}

    def appliance_job(self, eid: str) -> Job:
        return Job.from_dict((self.sched.get("appliances") or {}).get(eid))

    def _put_job(self, eid: str, job: Job) -> None:
        self.sched.setdefault("appliances", {})[eid] = job.to_dict()

    def appliance_program(self, eid: str) -> Program:
        """The learnt programme, else the one set by hand."""
        x = (self.sched.get("appliance_programs") or {}).get(eid)
        if x and x.get("profile"):
            return Program(profile=list(x["profile"]), seconds=float(x["seconds"]), runs=int(x.get("runs") or 0))
        c = self.appliance_conf(eid)
        return manual_program(float(c["minutes"]), float(c["kwh"])) or Program(profile=[250.0] * 8, seconds=7200)

    def appliance_deadline(self, eid: str, finish: Any = None, within: float | None = None) -> datetime:
        """A deadline from what the user said: a time of day ("18:00", the next one that leaves time
        for a run), a point in time, minutes from now, or else the appliance's default hour."""
        now, seconds = dt_util.now(), self.appliance_program(eid).seconds
        if within is not None:
            return now + timedelta(minutes=float(within))
        if isinstance(finish, datetime):
            return dt_util.as_local(finish) if finish.tzinfo else finish.replace(tzinfo=now.tzinfo)
        if finish is not None and hasattr(finish, "hour"):  # a time of day
            at = now.replace(hour=finish.hour, minute=finish.minute, second=0, microsecond=0)
            while at - now < timedelta(seconds=seconds):
                at += timedelta(days=1)
            return at
        return finish_by(now, int(self.appliance_conf(eid)["finish"]), seconds)

    def _sun_window(self, eid: str) -> tuple[datetime, datetime] | None:
        """The hours the tip for big appliances names, as (not before, done by) for this one.

        A programme longer than the window begins with it and ends later.
        """
        hours = ((self._history[2] if self._history else None) or {}).get("hours") or []
        if (win := best_window(hours)) is None:
            return None
        start = next(dt_util.as_utc(datetime.fromisoformat(h["t"])) for h in hours if h.get("day") == win["day"] and h.get("hour") == win["from"])
        run = timedelta(minutes=15 * len(self.appliance_program(eid).profile))
        return start, start + max(run, timedelta(hours=win["to"] - win["from"]))

    # ------------------------------------------------------------------ what the user does

    async def async_appliance_ready(self, eid: str, finish: Any = None, within: float | None = None, sun: bool = False) -> None:
        """Loaded: plan it to be done by the deadline; ``sun``: in the hours the tip names instead."""
        self._check_appliance(eid)
        async with self._ap_lock:
            job = self.appliance_job(eid)
            if job.state in ("starting", "running"):
                return  # already on its way
            window = self._sun_window(eid) if sun else None
            after, deadline = window or (None, dt_util.as_utc(self.appliance_deadline(eid, finish, within)))
            job.make_ready(dt_util.utcnow(), deadline, after)
            self._put_job(eid, job)
            # A socket must be off while it waits, or the appliance starts the moment it is set going.
            start = self.appliance_conf(eid).get("start")
            if start and start.split(".", 1)[0] in ("switch", "input_boolean") and (st := self._state(start)) and st.state == "on":
                await self._async_call(start.split(".", 1)[0], "turn_off", {"entity_id": start})
            await self._async_plan_appliances(dt_util.utcnow())
        await self._async_appliances_changed(eid, "ready", job)

    async def async_appliance_start(self, eid: str) -> None:
        """Start it now, whatever the plan says."""
        self._check_appliance(eid)
        async with self._ap_lock:
            job = self.appliance_job(eid)
            job.start_now(dt_util.utcnow())
            self._put_job(eid, job)
        await self.async_appliance_tick()

    async def async_appliance_cancel(self, eid: str) -> None:
        """Not today, or emptied: back to off."""
        self._check_appliance(eid)
        async with self._ap_lock:
            job = self.appliance_job(eid)
            job.cancel(dt_util.utcnow())
            self._put_job(eid, job)
            await self._async_plan_appliances(dt_util.utcnow())
        await self._async_appliances_changed(eid, "cancelled", job)

    def _check_appliance(self, eid: str) -> None:
        if eid not in self.appliance_ids:
            raise ValueError(f"{eid} is not an appliance with a start window")

    # ------------------------------------------------------------------ every tick

    async def async_appliance_tick(self) -> None:
        """Move each run on, plan the waiting ones and learn the programmes that are due."""
        if self.closing or self._ap_lock.locked():
            return
        # Planning needs the forecast: fetched (once an hour, cached) while something waits for a start.
        if any(self.appliance_job(e).state in ("ready", "planned") for e in self.appliance_ids):
            try:
                await self.async_history()
            except Exception:  # noqa: BLE001 - without a forecast it plans without one
                _LOGGER.debug("No timeline for the appliances", exc_info=True)
        now = dt_util.utcnow()
        happened: list[tuple[str, str, Job]] = []
        async with self._ap_lock:
            for eid in self.appliance_ids:
                job = self.appliance_job(eid)
                start = self.appliance_conf(eid).get("start")
                for what in job.tick(now, self._watts(eid), bool(start)):
                    happened.append((eid, what, job))
                    if what == "start" and not await self._async_start_appliance(start):
                        job.fail(now)  # the call failed: no need to wait for the power
                        happened.append((eid, "failed", job))
                    if what == "done":
                        await self._async_after_run(eid)
                self._put_job(eid, job)
            await self._async_plan_appliances(now)
        for eid, what, job in happened:
            await self._async_appliances_changed(eid, what, job)
        for eid in self.appliance_ids:
            if eid not in self._ap_learning and time.monotonic() - self._ap_learnt.get(eid, -LEARN_EVERY_S) >= LEARN_EVERY_S:
                self.hass.async_create_task(self.async_learn_appliance(eid), eager_start=False)

    async def _async_start_appliance(self, start: str) -> bool:
        domain = start.split(".", 1)[0]
        service = {"button": "press", "input_button": "press"}.get(domain, "turn_on")
        return await self._async_call(domain, service, {"entity_id": start})

    async def _async_after_run(self, eid: str) -> None:
        """A run ended: a socket goes off if wished, and the programme is learnt again."""
        c = self.appliance_conf(eid)
        start = c.get("start")
        if c.get("off_after") and start and start.split(".", 1)[0] in ("switch", "input_boolean"):
            await self._async_call(start.split(".", 1)[0], "turn_off", {"entity_id": start})
        self._ap_learnt.pop(eid, None)

    async def _async_appliances_changed(self, eid: str, what: str, job: Job) -> None:
        """Store, tell the panel and sensors, fire an event an automation can use, and send the message."""
        await self._store.async_save(self.sched)
        self._runs_changed()
        if what in TOLD:
            self.hass.async_create_task(self._async_tell(eid, what, job), eager_start=True)
        if what == "done":
            self.tally_appliance(job.wh)
            self.count_appliance(eid, job)
        self.hass.bus.async_fire(EVENT, {"entity_id": eid, "type": what, "state": job.state,
                                         **({"start": job.start_at.isoformat()} if job.start_at else {}),
                                         **({"kwh": round(job.wh / 1000, 2)} if what == "done" else {})})
        self.async_update_listeners()

    async def _async_tell(self, eid: str, what: str, job: Job) -> None:
        """A message to whoever loads the appliance: start it now, it did not start, it is done.

        To a notify entity, or to a notify action such as the phone app's (tapping it opens the
        planning tab there, and the next message about the same run replaces it).
        """
        target = self.appliance_conf(eid).get("notify")
        if not target:
            return
        from homeassistant.helpers.translation import async_get_translations  # noqa: PLC0415

        texts = await async_get_translations(self.hass, self.hass.config.language, "exceptions", [DOMAIN])
        text = lambda k: texts.get(f"component.{DOMAIN}.exceptions.{k}.message") or FALLBACK[k]  # noqa: E731
        plan = job.plan or {}
        end = dt_util.parse_datetime(plan["end"]) if plan.get("end") else None
        values = {"appliance": self.label_of(eid), "end": clock(end, await async_twelve_hours(self.hass, target)) if end else "–",
                  "sun": f"{round((plan.get('sun') or 0) * 100)} %", "kwh": f"{job.wh / 1000:.1f}"}
        try:
            message = text(f"appliance_{what}" + ("_sun" if what == "due" and plan.get("sun") else "")).format(**values)
        except (KeyError, IndexError, ValueError):
            message = FALLBACK[f"appliance_{what}"].format(**values)
        title = text("appliance_title")
        if self.hass.states.get(target) is not None:
            await self._async_call("notify", "send_message", {"entity_id": target, "message": message, "title": title})
            return
        service = target.split(".", 1)[1]
        data: dict[str, Any] = {"message": message, "title": title}
        if service.startswith("mobile_app_"):
            data["data"] = {"url": "/home-energy-center/geraete", "clickAction": "/home-energy-center/geraete", "tag": f"{DOMAIN}_{eid}"}
        await self._async_call("notify", service, data)

    # ------------------------------------------------------------------ planning

    def _appliance_hours(self, prefer: str, now: datetime, until: datetime) -> tuple[list[tuple[datetime, float | None, float | None]], str, bool]:
        """The hours ahead from the timeline: (start, solar power left after the car's plan, weight).

        The weight is what a kWh from the grid counts: 1 for the sun (as little grid as can be),
        the price for cheap, the grid's CO₂ for green. Also what it was in the end ("cheap" for
        "green" when an hour up to ``until`` has no CO₂ value: grams and money do not compare),
        and whether the CO₂ is in grams.
        """
        hist = self._history[2] if self._history else None
        if not hist:
            return [], prefer, False
        co2, grams = hourly_co2(self._state(self.conf.get(CONF_EV_CO2))) if prefer == "green" else ({}, False)
        if prefer == "green":
            ahead = [dt_util.as_utc(datetime.fromisoformat(h["t"])) for h in hist.get("hours") or [] if h.get("kind") in ("now", "forecast")]
            if any(t not in co2 for t in ahead if t < until and t + timedelta(hours=1) > now):
                prefer, grams = "cheap", False
        live = self.surplus_w
        out = []
        for h in hist.get("hours") or []:
            if h.get("kind") not in ("now", "forecast"):
                continue
            start = dt_util.as_utc(datetime.fromisoformat(h["t"]))
            surplus = live if h["kind"] == "now" else h.get("spare", h.get("surplus"))
            weight = 1.0 if prefer == "sun" else co2.get(start) if prefer == "green" else h.get("price")
            out.append((start, surplus, weight))
        return out, prefer, grams

    def _quarter_prices(self) -> dict[datetime, float]:
        """The grid price of each coming quarter hour (EUR/kWh, by its start in UTC): the quarter's own
        where the timeline has it, else the hour's."""
        hist = self._history[2] if self._history else None
        out: dict[datetime, float] = {}
        for h in (hist or {}).get("hours") or []:
            if h.get("kind") not in ("now", "forecast") or h.get("price") is None:
                continue
            start = dt_util.as_utc(datetime.fromisoformat(h["t"]))
            four = h.get("quarters") or [h["price"]] * 4
            for q, price in enumerate(four):
                if price is not None:
                    out[start + timedelta(minutes=15 * q)] = round(price, 4)
        return out

    def _runs_changed(self) -> None:
        """The house forecast counts the runs set: the next panel asks for a new one (sensors keep theirs)."""
        if self._history and isinstance(self._history[1], datetime):
            hour, at, result = self._history
            self._history = (hour, at - timedelta(seconds=HISTORY_TTL_S), result)

    def appliance_runs(self) -> dict[str, dict[datetime, float]]:
        """The runs set for the hours ahead, per appliance: Wh per hour (UTC). For the forecast of the
        house: on a day with a run, that run takes the place of the appliance's usual load."""
        out: dict[str, dict[datetime, float]] = {}
        now = dt_util.utcnow()
        for eid in self.appliance_ids:
            job = self.appliance_job(eid)
            start = job.since if job.state in ("starting", "running") else job.start_at if job.state in ("planned", "due") else None
            if start is not None:
                out[eid] = hourly_wh(dt_util.as_utc(start if job.state != "due" else max(start, now)), self.appliance_program(eid))
        return out

    def _placed(self, now: datetime, skip: str | None = None) -> list[tuple[datetime, Program]]:
        """Runs already set (going, or about to start): they take their sun first."""
        out: list[tuple[datetime, Program]] = []
        for eid in self.appliance_ids:
            job = self.appliance_job(eid)
            if eid == skip:
                continue
            if job.state in ("starting", "running") and job.since:
                out.append((job.since, self.appliance_program(eid)))
            elif job.state == "planned" and job.start_at and (job.fixed or job.start_at - now <= FIX_BEFORE):
                out.append((job.start_at, self.appliance_program(eid)))
        return out

    def _best_for(self, eid: str, finish: datetime, now: datetime, placed: list[tuple[datetime, Program]],
                  after: datetime | None = None) -> dict[str, Any] | None:
        """The best start for one appliance to be done by ``finish``, with what it costs and what now would.

        ``prefer`` in the plan is what its cost counts: the price ("cheap") for "green" without CO₂ values.

        None when there is no forecast to plan with; ``late`` when not even now leaves time enough.
        ``after``: not before this, and for the sun, whatever the appliance prefers.
        """
        prefer = "sun" if after else self.appliance_conf(eid)["prefer"]
        program = self.appliance_program(eid)
        hours, basis, grams = self._appliance_hours(prefer, now, max(finish, now + timedelta(seconds=program.seconds)))
        first, slots = slots_from(hours, now)
        if not slots:
            return None
        for at, other in placed:
            slots = take(other, slots, round((at - first).total_seconds() / 900))
        latest = last_start(first.timestamp(), finish.timestamp(), program)
        plan = best_start(program, slots, latest, round((after - first).total_seconds() / 900) if after else 0)
        if plan is None:
            return None
        start_at = max(now, first + timedelta(minutes=15 * plan.index))
        return {
            "start_at": start_at, "index": plan.index, "first": first, "slots": slots, "program": program,
            "plan": {"end": (start_at + timedelta(seconds=program.seconds)).isoformat(),
                     "cost": round(plan.cost, 3), "sun": round(plan.sun_share, 2),
                     "now_cost": round(plan.now_cost, 3), "now_sun": round(plan.now_sun_share, 2),
                     "late": plan.late, "prefer": basis, "grams": grams, "no_co2": basis != prefer},
        }

    async def _async_plan_appliances(self, now: datetime) -> None:
        """Plan every waiting appliance, the one due first first; each leaves less sun for the next."""
        waiting = [(eid, self.appliance_job(eid)) for eid in self.appliance_ids]
        waiting = sorted([(e, j) for e, j in waiting if j.state in ("ready", "planned") and j.finish],
                         key=lambda x: x[1].finish)
        placed = self._placed(now)
        changed = False
        for eid, job in waiting:
            if job.state == "planned" and job.start_at and (job.fixed or job.start_at - now <= FIX_BEFORE):
                continue
            best = self._best_for(eid, job.finish, now, placed, job.after)
            if best is None:
                if job.state == "ready" and job.finish - now <= timedelta(seconds=self.appliance_program(eid).seconds):
                    changed |= job.place(now, now, {"late": True})  # no forecast and no time left: now
                    self._put_job(eid, job)
                continue
            changed |= job.place(now, best["start_at"], best["plan"])
            self._put_job(eid, job)
            placed.append((best["start_at"], best["program"]))
        if changed:
            await self._store.async_save(self.sched)
            self._runs_changed()
            self.async_update_listeners()

    async def async_appliance_preview(self, eid: str, finish: Any = None, within: float | None = None, sun: bool = False) -> dict[str, Any]:
        """What "ready" would plan, without planning it: for the dialog before the user decides."""
        self._check_appliance(eid)
        try:
            await self.async_history()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("No timeline for the preview", exc_info=True)
        now = dt_util.utcnow()
        window = self._sun_window(eid) if sun else None
        after, deadline = window or (None, dt_util.as_utc(self.appliance_deadline(eid, finish, within)))
        best = self._best_for(eid, deadline, now, self._placed(now, skip=eid), after)
        program = self.appliance_program(eid)
        out: dict[str, Any] = {"finish": deadline.isoformat(), "program": {
            "minutes": round(program.seconds / 60), "kwh": round(program.wh / 1000, 2), "runs": program.runs}}
        if best is None:
            return {**out, "start": None}
        # The quarters up to the deadline: how much of each the sun covers, and which the run takes.
        first, slots, index, n = best["first"], best["slots"], best["index"], len(program.profile)
        end = min(len(slots), max(index + n, round((deadline - first).total_seconds() / 900)))
        prices = self._quarter_prices()
        quarters = [{"sun": round(min(1.0, max(0.0, (s.surplus_w or 0) / 2000)), 2), "run": index <= k < index + n,
                     "price": prices.get(first + timedelta(minutes=15 * k))}
                    for k, s in enumerate(slots[:end])]
        return {**out, "start": best["start_at"].isoformat(), **best["plan"], "quarters": quarters}

    async def _async_later_start(self, eid: str, plan: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        """The best start of the next 24 hours where it ends after the deadline of this plan, and what both are counted in.

        No start when it is counted otherwise than the plan: grams and money do not compare.
        """
        runs = timedelta(minutes=plan["program"]["minutes"])
        now, start, finish = dt_util.utcnow(), dt_util.parse_datetime(plan["start"]), dt_util.parse_datetime(plan["finish"])
        spans = [(now, now + runs), (start, start + runs)]
        far = await self.async_appliance_preview(eid, within=LONGER_MIN)
        at = dt_util.parse_datetime(far["start"]) if far["start"] else None
        if at is None or at + runs <= finish or far["prefer"] != plan["prefer"]:
            return None, self._run_unit(plan, spans)
        return far, self._run_unit(plan, [*spans, (at, at + runs)])

    async def async_appliance_dialog(self, eid: str, finish: Any = None, within: float | None = None, sun: bool = False) -> dict[str, Any]:
        """The preview, and under "longer" a clearly better start for whoever can wait past the deadline."""
        out = await self.async_appliance_preview(eid, finish, within, sun)
        if out["start"] is None or sun:  # the sunny hours were chosen for the sun, not for the cost
            return out
        later, unit = await self._async_later_start(eid, out)
        if later and worth_waiting(out["cost"], later["cost"], unit):
            out["longer"] = {"start": later["start"], "cost": later["cost"], "within": LONGER_MIN}
        return out

    def _run_unit(self, plan: dict[str, Any], spans: list[tuple[datetime, datetime]]) -> str | None:
        """What the cost of these runs is counted in: "eur", "g" (CO₂) or "kwh" (from the grid).

        None when it is no amount to name: a green index in %, or hours without a price.
        """
        if plan["prefer"] == "sun":
            return "kwh"
        if plan["prefer"] == "green":
            return "g" if plan.get("grams") else None
        hist = (self._history[2] if self._history else None) or {}
        prices = {dt_util.as_utc(datetime.fromisoformat(h["t"])): h.get("price")
                  for h in hist.get("hours") or [] if h.get("kind") in ("now", "forecast")}
        hours = [h for h in prices if any(h < b and h + timedelta(hours=1) > a for a, b in spans)]
        return "eur" if hours and all(prices[h] is not None for h in hours) else None

    # ------------------------------------------------------------------ learning

    async def async_learn_appliance(self, eid: str) -> Program | None:
        """Learn the programme from the power sensor's runs of the last weeks."""
        if eid in self._ap_learning:
            return None
        self._ap_learning.add(eid)
        self._ap_learnt[eid] = time.monotonic()
        try:
            samples = await self._async_power_history(eid, LEARN_DAYS)
            program = learn(find_runs(samples, dt_util.utcnow().timestamp()))
        except Exception:  # noqa: BLE001 - no recorder, or it failed: the programme by hand stays
            _LOGGER.debug("Could not learn the programme of %s", eid, exc_info=True)
            return None
        finally:
            self._ap_learning.discard(eid)
        if program is not None:
            self.sched.setdefault("appliance_programs", {})[eid] = {
                "profile": program.profile, "seconds": program.seconds, "runs": program.runs, "at": dt_util.utcnow().isoformat()}
            self._store.async_delay_save(lambda: self.sched, 10)
            self.async_update_listeners()
        return program

    async def _async_power_history(self, eid: str, days: int) -> list[tuple[float, float | None]]:
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.history import state_changes_during_period  # noqa: PLC0415

        end = dt_util.utcnow()
        states = await get_instance(self.hass).async_add_executor_job(partial(
            state_changes_during_period, self.hass, end - timedelta(days=days), end, eid, no_attributes=True))
        out: list[tuple[float, float | None]] = []
        for st in states.get(eid, []):
            try:
                value: float | None = float(st.state)
            except (TypeError, ValueError):
                value = None
            out.append((st.last_changed.timestamp(), value))
        return out

    # ------------------------------------------------------------------ for the panel and the sensors

    def appliance_view(self, eid: str) -> dict[str, Any]:
        job, program, c = self.appliance_job(eid), self.appliance_program(eid), self.appliance_conf(eid)
        return {
            "id": eid, "name": self.label_of(eid), "icon": self.icon_of(eid), "state": job.state, "start_how": _how(c.get("start")),
            "finish": job.finish.isoformat() if job.finish else None,
            "start_at": job.start_at.isoformat() if job.start_at else None,
            "since": job.since.isoformat() if job.since else None,
            "kwh": round(job.wh / 1000, 2) if job.state in ("running", "done") else None,
            "default_finish": int(c["finish"]),
            "plan": job.plan, "program": {"minutes": round(program.seconds / 60), "kwh": round(program.wh / 1000, 2), "runs": program.runs},
        }


def _how(start: str | None) -> str:
    if not start:
        return "notify"
    return {"button": "button", "input_button": "button", "script": "script"}.get(start.split(".", 1)[0], "switch")
