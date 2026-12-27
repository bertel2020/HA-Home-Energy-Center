"""The house answers questions: registers its sentences with Assist and gathers the values for the answers."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.script import ScriptRunResult
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.trigger import async_initialize_triggers, async_validate_trigger_config
from homeassistant.util import dt as dt_util

from ..const import CONF_CONSUMERS, CONF_EV_CO2, CONF_EV_POWER, CONF_GRID_POWER, DOMAIN, NAME
from ..prices import hourly_co2
from ..questions import KEYS, LANGS, Question, answer, clean_name, example, match, questions
from ..roles import all_pv
from .common import _LOGGER


def _local(iso: str | None) -> datetime | None:
    at = dt_util.parse_datetime(iso) if iso else None
    return dt_util.as_local(at) if at else None


class VoiceMixin:
    """Questions like "When should I start the dishwasher?", over Assist and in the panel."""

    def _voice_init(self) -> None:
        self._voice_off: Any = None  # takes the sentences back
        self._voice_seen: Any = None  # what they were made from; None: not registered
        self._voice_busy = False

    @callback
    def voice_start(self) -> None:
        """Assist takes sentences once Home Assistant runs; what can be asked is looked at again with every tick."""
        @callback
        def started(_hass: HomeAssistant) -> None:
            self._check_voice()

        self.config_entry.async_on_unload(async_at_started(self.hass, started))
        self.config_entry.async_on_unload(self.voice_stop)

    @callback
    def voice_stop(self) -> None:
        if self._voice_off:
            self._voice_off()
        self._voice_off = self._voice_seen = None

    @property
    def voice_ready(self) -> bool:
        """Whether Home Assistant has Assist set up."""
        return "conversation" in self.hass.config.components

    def _can_ask(self) -> list[str]:
        """The questions this house has the values for."""
        c, hist = self.conf, self._history[2] if self._history else {}
        there = {
            "start": bool(self.appliance_ids),
            "now": self.light_payload() is not None,
            "power": bool(c.get(CONF_GRID_POWER)),
            "top": bool(c.get(CONF_CONSUMERS)),
            "battery": bool(self._voice_stores()),
            "car": bool(c.get(CONF_EV_POWER)),
            "sun": bool(all_pv(c)) and bool((hist.get("forecast") or {}).get("has_solar_forecast")),
            "cost": bool(c.get(CONF_GRID_POWER)) and self.price_eur_kwh() is not None,
        }
        return [k for k in KEYS if there[k]]

    def _asked(self) -> list[Question]:
        return questions(self._can_ask(), [self.label_of(e) for e in self.appliance_ids])

    @callback
    def _check_voice(self) -> None:
        """Other sentences than registered (a device renamed, the forecast there, switched off): register anew."""
        if self.closing or self._voice_busy or not self.hass.is_running:
            return
        want = tuple(self._asked()) if self.sched["voice"] and self.voice_ready else None
        if want != self._voice_seen:
            self._voice_busy = True
            self.config_entry.async_create_task(self.hass, self._async_register(want), f"{DOMAIN} sentences", eager_start=True)

    async def _async_register(self, want: tuple[Question, ...] | None) -> None:
        try:
            self.voice_stop()  # first the old ones: else the house answers twice
            self._voice_seen = want  # also when it fails: not again every 30 s
            if not want:
                return
            config = await async_validate_trigger_config(
                self.hass, [{"platform": "conversation", "id": str(i), "command": list(x.sentences)} for i, x in enumerate(want)])

            async def asked(variables: dict[str, Any], context: Context | None = None) -> ScriptRunResult:
                x = want[int(variables["trigger"]["id"])]
                return ScriptRunResult(await self.async_answer(x.key, x.lang, x.arg), None, {})

            off = await async_initialize_triggers(self.hass, config, asked, DOMAIN, NAME, _LOGGER.log)
            if self.closing and off:
                off()
            else:
                self._voice_off = off
        except Exception:  # noqa: BLE001 - the answers are an extra, they must not take anything down
            _LOGGER.exception("Could not register the questions with Assist")
        finally:
            self._voice_busy = False

    async def async_set_voice(self, on: bool) -> None:
        self.sched["voice"] = on
        await self._store.async_save(self.sched)
        self._check_voice()

    async def async_answer(self, key: str, lang: str, arg: str | None = None) -> str:
        """The answer of now; a fault in the values is an answer too, silence is none."""
        try:
            facts = await self._async_facts(key, arg)
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Could not work out the answer to %s", key, exc_info=True)
            facts = {}
        return answer(key, facts, lang, dt_util.now(), arg)

    async def async_questions(self, lang: str) -> dict[str, Any]:
        """For the settings: every question with an example and its answer of now."""
        lang = lang if lang in LANGS else "en"
        await self._async_look_ahead()
        out = []
        for key in self._can_ask():
            eid = self.appliance_ids[0] if key == "start" else None
            name = self.label_of(eid) if eid else ""
            arg = clean_name(name).lower() if eid else "tomorrow" if key == "sun" else None
            out.append({"key": key, "q": example(key, lang, name), "a": await self.async_answer(key, lang, arg),
                        **({"name": name, "icon": self.icon_of(eid)} if eid else {})})
        return {"on": self.sched["voice"], "ready": self.voice_ready, "list": out}

    async def async_ask(self, text: str) -> dict[str, Any]:
        """A question written in the panel's search; without an answer it is none of the house's."""
        if not self.sched["voice"]:
            return {"key": None}
        await self._async_look_ahead()
        if (x := match(text, self._asked())) is None:
            return {"key": None}
        return {"key": x.key, "a": await self.async_answer(x.key, x.lang, x.arg)}

    # ------------------------------------------------------------------ the values

    async def _async_look_ahead(self) -> dict[str, Any]:
        try:
            return await self.async_history()
        except Exception:  # noqa: BLE001 - no recorder, or it failed: what needs no forecast is answered anyway
            _LOGGER.debug("No timeline for an answer", exc_info=True)
            return {}

    async def _async_facts(self, key: str, arg: str | None) -> dict[str, Any]:
        s = self.data
        if key == "start":
            return {"runs": [await self._async_run_facts(e) for e in self.appliance_ids if clean_name(self.label_of(e)).lower() == arg]}
        if key == "now":
            return self._light_facts()
        if key == "power":
            mix = s.as_dict().get("mix") if s else None
            return {"house": s.house if s else None, "mix": mix, "car": sum(self._car_watts(b) for b in self.boxes)}
        if key == "top":
            w = self.inputs.consumers if self.inputs else {}
            cars = [(b.car_name() or None, self._box_name(b), b.inputs.ev if b.inputs else None) for b in self.boxes if b.conf.get(CONF_EV_POWER)]
            return {"devices": [(self.label_of(e), w.get(e)) for e in self.conf.get(CONF_CONSUMERS, [])], "cars": cars}
        hist = await self._async_look_ahead()
        if key == "battery":
            return {"stores": [self._store_facts(x, hist) for x in self._voice_stores()]}
        if key == "car":
            return {"cars": [self._car_facts(b) for b in self.boxes if b.conf.get(CONF_EV_POWER)]}
        if key == "sun":
            f = hist.get("forecast") or {}
            return {"today": f.get("today_pv_kwh"), "tomorrow": f.get("tomorrow_pv_kwh"), "left": f.get("left_pv_kwh")} if f.get("has_solar_forecast") else {}
        day = (hist.get("totals") or {}).get("today") or {}
        own = bool(all_pv(self.conf) or self._voice_stores())
        return {"cost": day.get("cost_eur"), "own": day.get("self_sufficiency") if own else None, "kwh": day.get("grid_import_kwh")} if day.get("hours") else {}

    async def _async_run_facts(self, eid: str) -> dict[str, Any]:
        job, name = self.appliance_job(eid), self.label_of(eid)
        if job.state in ("running", "starting"):
            return {"name": name, "state": "running"}
        if job.state == "planned" and job.start_at:
            return {"name": name, "planned": dt_util.as_local(job.start_at)}
        x = await self.async_appliance_preview(eid)
        start, finish = _local(x["start"]), _local(x["finish"])
        out = {"name": name, "start": start, "finish": finish, "cost": x.get("cost"), "now_cost": x.get("now_cost"), "sun": x.get("sun")}
        if start is None or finish is None:
            return out
        now, runs = dt_util.now(), timedelta(minutes=x["program"]["minutes"])
        spans = [(now, now + runs), (start, start + runs)]
        # Without the finish time: is there a better start in the next 24 hours?
        far = await self.async_appliance_preview(eid, within=24 * 60)
        later = _local(far["start"])
        if later and later + runs > finish:
            spans.append((later, later + runs))
            out["later"] = {"start": later, "cost": far["cost"]}
        out["unit"] = self._run_unit(x["prefer"], spans)
        return out

    def _run_unit(self, prefer: str, spans: list[tuple[datetime, datetime]]) -> str | None:
        """What the planner's cost of these runs is counted in: "eur", "g" (CO₂) or "kwh" (from the grid).

        None when it is no amount to name: an index in %, or hours without a value.
        """
        if prefer == "sun":
            return "kwh"
        hist = (self._history[2] if self._history else None) or {}
        prices = {dt_util.as_utc(datetime.fromisoformat(h["t"])): h.get("price")
                  for h in hist.get("hours") or [] if h.get("kind") in ("now", "forecast")}
        hours = [h for h in prices if any(h < b and h + timedelta(hours=1) > a for a, b in spans)]
        if prefer == "green":
            co2, grams = hourly_co2(self._state(self.conf.get(CONF_EV_CO2)))
            known = [h in co2 for h in hours]
            if any(known):  # hours without one count with the price: nothing to add up
                return "g" if grams and all(known) else None
        return "eur" if hours and all(prices[h] is not None for h in hours) else None

    def _light_facts(self) -> dict[str, Any]:
        x = self.light
        if not x:
            return {}
        return {"color": x["color"], "flat": x["flat"], "cost": x["hours"][0]["cost"], "until": _local(x["until"]),
                "next": _local(x["next"][0]) if x["next"] else None,
                **{k: (_local(x[k]["t"]), x[k]["cost"]) for k in ("best", "worst")}}

    def _voice_stores(self) -> list[dict[str, Any]]:
        """Every storage with a charge level, as the panel sees it."""
        stores = [p for b in self.batteries if (p := self._battery_payload(b))] + [p for b in self.plants if (p := b._balcony_payload())]
        return [p for p in stores if p.get("soc_id")]

    def _store_facts(self, x: dict[str, Any], hist: dict[str, Any]) -> dict[str, Any]:
        outlook = x.get("outlook") or {}
        at, empty = outlook.get("reserve_at"), None
        if at:
            day = dt_util.parse_date(at["day"])
            empty = dt_util.start_of_local_day(day) + timedelta(hours=at["hour"] + 1) if day else None
        return {"name": x["name"], "soc": x["soc"], "reserve": x["reserve"], "charge": self._store_charge(x),
                "empty": empty if empty and empty > dt_util.now() else None, "known": bool(outlook) and not at}

    def _store_charge(self, x: dict[str, Any]) -> float:
        """What goes into this storage right now (W)."""
        for unit, own in [(b, "battery") for b in self.batteries] + [(p, "balcony") for p in self.plants]:
            p = self._battery_payload(unit) if own == "battery" else unit._balcony_payload()
            if p and p["id"] == x["id"]:
                return self.data.flow_of(unit.store_id or own).charge if self.data else 0.0
        return 0.0

    def _box_name(self, box: Any) -> str | None:
        """A further wallbox's name; the first one has none of its own."""
        return box.name if box is not self else None

    @staticmethod
    def _car_watts(box: Any) -> float:
        return (box.inputs.ev or 0.0) if box.inputs and box.conf.get(CONF_EV_POWER) else 0.0

    def _car_facts(self, box: Any) -> dict[str, Any]:
        x = box._ev_payload() or {}
        ev, sched = x.get("plan") or {}, x.get("schedule") or {}
        plan, charging = (sched.get("plan") or {}) if sched.get("auto") else {}, self._car_watts(box) > 100
        goal = (sched.get("next") or {}).get("soc") if plan.get("last_end") else None
        goal = goal if goal is not None else x.get("target")
        end = _local(plan.get("last_end"))
        if end is None and charging and ev.get("minutes"):  # without a plan: at the power it charges with
            end = dt_util.now() + timedelta(minutes=ev["minutes"])
        soc = x.get("soc")
        return {"name": x.get("name"), "box": self._box_name(box), "soc": soc, "goal": goal, "connected": x.get("connected"), "charging": charging,
                "done": bool(ev.get("done")) or (soc is not None and goal is not None and soc >= goal),
                "first": _local(plan.get("first")), "end": end, "short": plan.get("feasible") is False}
