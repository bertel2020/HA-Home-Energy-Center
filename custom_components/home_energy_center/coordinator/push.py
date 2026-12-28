"""Sends the most important notices to the phone, also while no panel is open; the rules are in push.py."""

from __future__ import annotations

from datetime import date, datetime
import time
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..clocktime import async_twelve_hours, clock
from ..const import (
    CONF_CONSUMERS, CONF_EV_FAULT, CONF_EV_POWER, CONF_GRID_POWER, CONF_PUSH_FROM, CONF_PUSH_NIGHT, CONF_PUSH_NOTIFY, CONF_PUSH_OFF, CONF_PUSH_ON,
    CONF_PUSH_TO, DOMAIN,
)
from ..devicecheck import SETTLED_PCT
from ..notes import Since
from ..push import (
    DEFAULT_FROM, DEFAULT_TO, FAULT_FOR, METER_FOR, SHORT_FOR, TOPICS, UNPLUGGED_FOR, News, awake, car_news, forget, money, pick,
)
from ..recommend import recommendations
from .cheap import oclock
from .common import _LOGGER
from .weekly import number

BASE = "/home-energy-center"
BELL = f"{BASE}/glocke"
EVENING = 17  # from this hour on it is "this evening"
CHARGING_W = 100.0
# The timeline behind what is unusual and the car's plan: read once an hour, not while Home Assistant still starts.
READ_AFTER_S = 180.0
READ_AGAIN_S = 900.0

FALLBACK = {
    "push_today": "today at {time}",
    "push_tomorrow": "tomorrow at {time}",
    "push_car": "The car",
    "push_away_title": "{car} is not plugged in",
    "push_away_evening": "{kwh} kWh are missing for {when}. Plug it in this evening and there is enough time.",
    "push_away_now": "{kwh} kWh are missing for {when}. Plug it in soon and there is enough time.",
    "push_away_late": "{kwh} kWh are missing for {when}. Plug it in now; there is not enough time for all of it.",
    "push_short_title": "{car} will not be ready in time",
    "push_short": "About {kwh} kWh will be missing for {when}.",
    "push_wallbox": "The wallbox",
    "push_fault_title": "{wallbox} reports a fault",
    "push_fault": "Have a look at what the wallbox shows.",
    "push_fault_idle": "The car is not charging right now. Have a look at what the wallbox shows.",
    "push_meter_title": "The electricity meter sends no values",
    "push_meter": "Until it does again, consumption and costs are missing.",
    "push_run_title": "{name} has been running for {hours} hours",
    "push_run": "Usually it is about {usual} hours at a time.",
    "push_run_short": "Usually it is hardly more than an hour at a time.",
    "push_more_title": "{name} uses more",
    "push_more_year": "{pct} % more than a year ago, that is about {eur} a year.",
    "push_more_before": "{pct} % more than in the 90 days before, that is about {eur} a year.",
    "push_more_line": "{name} uses {pct} % more than before.",
    "push_less_store_title": "{name} holds less",
    "push_less_roof_title": "{name} yields less",
    "push_less": "{pct} % less than a year ago, for two weeks now.",
    "push_less_good": "{pct} % less than in the last good year, for two weeks now.",
    "push_less_store_line": "{name} holds {pct} % less than a year ago.",
    "push_less_store_good_line": "{name} holds {pct} % less than in the last good year.",
    "push_less_roof_line": "{name} yields {pct} % less than a year ago.",
    "push_less_roof_good_line": "{name} yields {pct} % less than in the last good year.",
    "push_car_drive_title": "{name} uses more",
    "push_car_drive": "{pct} % more per 100 km than a year ago, for weeks now. The cold is already taken out.",
    "push_car_drive_line": "{name} uses {pct} % more than a year ago.",
    "push_car_batt_title": "{name}: the battery probably holds less",
    "push_car_batt": "The same charge level takes {pct} % less electricity than a year ago.",
    "push_car_batt_line": "{name}: the battery probably holds {pct} % less than a year ago.",
    "push_pay_title": "Your monthly payment is not enough",
    "push_pay": "About {eur} to pay later by {end}. You can still adjust the payment.",
    "push_use_title": "Unusually high consumption",
    "push_use": "{kwh} kWh so far today, usually about {usual} kWh by this time.",
    "push_base_title": "Higher standby load than usual",
    "push_base": "About {w} W at night, usually about {usual} W.",
    "push_odd_title": "Something is running in the empty house",
    "push_odd": "{name} has been drawing {w} for {hours} hours.",
    "push_odd_one": "{name} has been drawing {w} for an hour.",
    "push_odd_any": "For {hours} hours it has needed {w} more than usual when nobody is at home.",
    "push_odd_any_one": "For an hour it has needed {w} more than usual when nobody is at home.",
    "push_many_title": "{n} notices from the night",
    "push_test_title": "Test: notices on the phone",
    "push_test": "This is how the notices of the Home Energy Center arrive.",
}
MONTHS = {
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
}


def day_name(day: date, lang: str) -> str:
    """"31. März" or "31 March"."""
    de = lang.startswith("de")
    return f"{day.day}{'.' if de else ''} {MONTHS['de' if de else 'en'][day.month - 1]}"


class PushMixin:
    """The most important notices as messages, each once."""

    def _push_init(self) -> None:
        self._push_evs: list[tuple[Any, dict[str, Any]]] = []  # the cars as last looked at: (wallbox, its view)
        self._push_since = Since()
        self._push_gone: dict[str, datetime] = {}
        self._push_busy = False
        self._push_failed = False
        self._push_read = time.monotonic() + READ_AFTER_S

    # ------------------------------------------------------------------ what there is to tell

    def push_on(self, topic: str) -> bool:
        return topic not in self.conf.get(CONF_PUSH_OFF, ()) and (TOPICS[topic] or topic in self.conf.get(CONF_PUSH_ON, ()))

    def _push_hours(self) -> tuple[int, int]:
        return int(self.conf.get(CONF_PUSH_FROM, DEFAULT_FROM)), int(self.conf.get(CONF_PUSH_TO, DEFAULT_TO))

    def _push_news(self, now: datetime) -> list[News]:
        """What is worth a message right now, whether told already or not."""
        since, out = self._push_since, []
        many = len(self.boxes) > 1
        for box, ev in self._push_evs:
            bid = box.box_id or "ev"
            found = car_news(ev, now, *self._push_hours(), dt_util.get_default_time_zone())
            # A plan that just changed, or a car moved for a moment, is no news yet.
            unplugged = since.lasts(f"away:{bid}", now, ev.get("connected") is False, UNPLUGGED_FOR)
            short = since.lasts(f"short:{bid}", now, bool(found) and found[0] == "short", SHORT_FOR)
            if found and (short if found[0] == "short" else unplugged):
                text, p = found
                out.append(News(f"car:{bid}:{p['at'].isoformat()}", text, f"{BASE}/auto", {**p, "car": ev.get("name") if many else None}))
        for box in self.boxes:
            fault, bid = box.wallbox_fault(), box.box_id or "ev"
            if since.lasts(f"fault:{bid}", now, fault is not None, FAULT_FOR):
                out.append(News(f"fault:{bid}", "fault", f"{BASE}/auto", {
                    "wallbox": box.name if box.box_id else None, "idle": box.inputs is None or (box.inputs.ev or 0.0) < CHARGING_W}))
        if since.lasts("fault:grid", now, self._push_no_meter(), METER_FOR):
            out.append(News("fault:grid", "meter", BASE))
        if odd := self.away_odd():
            out.append(News(f"away:{odd['id'] or 'house'}:{dt_util.now().date().isoformat()}", "odd", f"{BASE}/abwesend", {
                "name": odd["name"], "w": odd["w"], "hours": max(1, int((now - datetime.fromisoformat(odd["from"])).total_seconds() // 3600))}))
        out += self._push_tips()
        return out

    def _push_no_meter(self) -> bool:
        return bool(self.conf.get(CONF_GRID_POWER)) and self.data is not None and "grid_unavailable" in self.data.warnings

    def _push_tips(self) -> list[News]:
        """What the panel calls unusual, from the timeline and the daily checks."""
        inp, out, odd = self.inputs, [], self.away_odd() or {}
        consumers = [{"id": e, "name": self.label_of(e), "w": inp.consumers.get(e) if inp else None} for e in self.conf.get(CONF_CONSUMERS, [])]
        history = {"anomalies": self._history[2].get("anomalies")} if self._history else None
        used = None
        for tip in recommendations({"consumers": consumers}, history, None, self.devices_high(), self.prepay_short(), plant=self.plant_low(),
                                   cars=[x for b in self.boxes for x in b.car_odd()]):
            p = tip["p"]
            if tip["id"] == "long_run" and p["id"] == odd.get("id"):
                continue  # told as what runs in the empty house
            if tip["id"] == "long_run":
                out.append(News(f"run:{p['id']}", "run", f"{BASE}/geraet/{p['id']}", p))
            elif tip["id"] == "device_more":
                out.append(News(f"more:{p['id']}", "more", f"{BASE}/geraetecheck", p))
            elif tip["id"] == "plant_less":
                out.append(News(f"less:{p['id']}", "less", f"{BASE}/anlagencheck", p))
            elif tip["id"] == "car_odd":
                out.append(News(f"carcheck:{p['box'] or 'ev'}:{p['kind']}", "car_odd", f"{BASE}/auto-check", p))
            elif tip["id"] == "prepay":
                out.append(News(f"pay:{p['end']}", "pay", f"{BASE}/abschlag", p))
            elif tip["id"] in ("usage_high", "base_high") and (used is None or tip["id"] == "usage_high"):
                used = News(f"use:{dt_util.now().date().isoformat()}", "use" if tip["id"] == "usage_high" else "base", f"{BASE}/bilanz", p)
        return [*out, used] if used else out

    def _push_still(self, key: str) -> bool:
        """Whether what a key stands for may still be there. Not knowing counts as yes: after a restart nothing is told anew."""
        topic, _, rest = key.partition(":")
        if topic == "fault":
            if rest == "grid":
                return self.data is None or self._push_no_meter()
            box = next((b for b in self.boxes if (b.box_id or "ev") == rest), None)
            if box is None or not box.conf.get(CONF_EV_FAULT):
                return False
            st = self._state(box.conf[CONF_EV_FAULT])
            return st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) or box.wallbox_fault() is not None
        if topic == "carcheck":
            bid, _, kind = rest.partition(":")
            box = next((b for b in self.boxes if (b.box_id or "ev") == bid), None)
            if box is None or not box.conf.get(CONF_EV_POWER):
                return False
            part = box.car_check()[kind]
            return part is None or part["state"] != "ok"
        if topic == "less":
            return self._plant_rows is None or any(x["id"] == rest and (x["since"] or x["state"] in ("few", "held")) for x in self._plant_rows)
        if rest not in self.conf.get(CONF_CONSUMERS, []):
            return False
        if topic == "run":
            runs = ((self._history[2] if self._history else {}).get("anomalies") or {}).get("runs")
            return runs is None or any(r["id"] == rest for r in runs)
        row = next((x for x in self._device_rows or [] if x["id"] == rest), None)
        return row is None or row["pct"] is None or row["pct"] >= SETTLED_PCT

    # ------------------------------------------------------------------ when it goes out

    @callback
    def _check_push(self) -> None:
        """Every tick. A fault in here is logged once and keeps nothing else from running."""
        if not self.conf.get(CONF_PUSH_NOTIFY) or self.closing or self._push_busy or not self.hass.is_running or self.inputs is None:
            return
        self._push_history()
        try:
            due = self._push_due()
        except Exception:  # noqa: BLE001
            if not self._push_failed:
                _LOGGER.exception("Could not work out the messages for the phone")
            self._push_failed = True
            return
        self._push_failed = False
        if due:
            self._push_busy = True
            self.hass.async_create_task(self._async_push(*due), eager_start=True)

    @callback
    def _push_history(self) -> None:
        """Keep the timeline fresh without an open panel."""
        if time.monotonic() < self._push_read or "recorder" not in self.hass.config.components:
            return
        self._push_read = time.monotonic() + READ_AGAIN_S

        async def read() -> None:
            try:
                await self.async_history(ttl_s=3600)
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Could not read the timeline for the messages", exc_info=True)

        self.config_entry.async_create_background_task(self.hass, read(), f"{DOMAIN} push timeline")

    def _push_due(self) -> tuple[list[News], list[News]] | None:
        now, sched = dt_util.utcnow(), self.sched
        news = self._push_news(now)
        changed = forget(sched["push_sent"], self._push_gone, now, dt_util.now().date().isoformat(), self._push_still)
        single, together, wait = pick(news, sched["push_sent"], sched["push_wait"], self.push_on,
                                      awake(now, *self._push_hours(), dt_util.get_default_time_zone()), bool(self.conf.get(CONF_PUSH_NIGHT)))
        if wait != sched["push_wait"]:
            sched["push_wait"], changed = wait, True
        if changed:
            self._store.async_delay_save(lambda: self.sched, 10)
        return (single, together) if single or together else None

    async def _async_push(self, single: list[News], together: list[News]) -> None:
        try:
            # Kept first: neither a restart nor a target that fails sends it again.
            at = dt_util.utcnow().isoformat(timespec="seconds")
            self.sched["push_sent"].update({n.key: at for n in (*single, *together)})
            await self._store.async_save(self.sched)
            for target in self.conf.get(CONF_PUSH_NOTIFY) or []:
                say = await self._async_push_words(target)
                if together:
                    lines = "\n".join(say(n)[2] for n in together)
                    await self._async_push_to(target, say.text("push_many_title", n=len(together)), lines, BELL, "night")
                for n in single:
                    title, message, _ = say(n)
                    await self._async_push_to(target, title, message, n.url, n.key)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Could not send a message to the phone")
        finally:
            self._push_busy = False

    async def async_test_push(self, targets: list[str]) -> bool:
        """A test to every target, also ones not saved yet; True when all of them took it."""
        ok = True
        for target in targets:
            text = (await self._async_push_words(target)).text
            ok = await self._async_push_to(target, text("push_test_title"), text("push_test"), BASE, "test") and ok
        return ok

    async def _async_push_to(self, target: str, title: str, message: str, url: str, tag: str) -> bool:
        if self.hass.states.get(target) is not None:
            return await self._async_call("notify", "send_message", {"entity_id": target, "message": message, "title": title})
        data: dict[str, Any] = {"message": message, "title": title}
        service = target.split(".", 1)[1]
        if service.startswith("mobile_app_"):
            data["data"] = {"url": url, "clickAction": url, "tag": f"{DOMAIN}_{tag}"}
        return await self._async_call("notify", service, data)

    async def _async_push_words(self, target: str) -> _Words:
        from homeassistant.helpers.translation import async_get_translations  # noqa: PLC0415

        lang = self.hass.config.language or "en"
        texts = await async_get_translations(self.hass, lang, "exceptions", [DOMAIN])
        return _Words(texts, lang, self.hass.config.currency, await async_twelve_hours(self.hass, target))


class _Words:
    """A message's title, its sentence, and its one line among several."""

    def __init__(self, texts: dict[str, str], lang: str, currency: str, h12: bool) -> None:
        self._texts, self._lang, self._currency, self._h12 = texts, lang, currency, h12

    def text(self, key: str, **values: Any) -> str:
        raw = self._texts.get(f"component.{DOMAIN}.exceptions.{key}.message") or FALLBACK[key]
        try:
            return raw.format(**values)
        except (KeyError, IndexError, ValueError):
            return FALLBACK[key].format(**values)

    def _num(self, v: float, digits: int = 0) -> str:
        return number(v, digits, self._lang)

    def _kwh(self, v: float) -> str:
        return self._num(v, 0 if v >= 9.95 else 1)

    def _eur(self, v: float, step: int = 1) -> str:
        return money(self._num(round(v / step) * step), self._currency, self._lang)

    def _when(self, at: datetime) -> str:
        local = dt_util.as_local(at)
        time_ = oclock(local, self._lang, self._h12) if not local.minute else clock(local, self._h12) + (" Uhr" if self._lang.startswith("de") and not self._h12 else "")
        return self.text("push_today" if local.date() == dt_util.now().date() else "push_tomorrow", time=time_)

    def __call__(self, n: News) -> tuple[str, str, str]:
        text, p = self.text, n.p
        if n.text in ("away", "away_late", "short"):
            car = p["car"] or text("push_car")
            values = {"kwh": self._kwh(p["kwh"]), "when": self._when(p["at"])}
            title = text("push_short_title" if n.text == "short" else "push_away_title", car=car)
            if n.text == "away":
                evening = dt_util.now().hour >= EVENING and dt_util.as_local(p["at"]).date() > dt_util.now().date()
                message = text("push_away_evening" if evening else "push_away_now", **values)
            else:
                message = text(f"push_{n.text}", **values)
        elif n.text == "fault":
            title = text("push_fault_title", wallbox=p["wallbox"] or text("push_wallbox"))
            message = text("push_fault_idle" if p["idle"] else "push_fault")
        elif n.text == "meter":
            title, message = text("push_meter_title"), text("push_meter")
        elif n.text == "odd":
            title, one = text("push_odd_title"), "_one" if p["hours"] < 2 else ""
            w = f"{self._num(p['w'] / 1000, 1)} kW" if p["w"] >= 1000 else f"{self._num(p['w'])} W"
            message = text(f"push_odd{'' if p['name'] else '_any'}{one}", name=p["name"], w=w, hours=p["hours"])
        elif n.text == "run":
            title = text("push_run_title", name=p["name"], hours=p["hours"])
            message = text("push_run", usual=p["usual"]) if p["usual"] >= 2 else text("push_run_short")
        elif n.text == "more":
            title = text("push_more_title", name=p["name"])
            message = text("push_more_year" if p["vs"] == "year" else "push_more_before", pct=self._num(p["pct"]), eur=self._eur(p["year_eur"]))
            return title, message, text("push_more_line", name=p["name"], pct=self._num(p["pct"]))
        elif n.text == "less":
            what, pct = "store" if p["kind"] == "store" else "roof", self._num(p["pct"])
            good = "_good" if p["back"] > 1 else ""  # compared with an older year, as the panel says it
            return text(f"push_less_{what}_title", name=p["name"]), text(f"push_less{good}", pct=pct), text(f"push_less_{what}{good}_line", name=p["name"], pct=pct)
        elif n.text == "car_odd":
            values = {"name": p["name"], "pct": self._num(p["pct"])}
            return tuple(text(f"push_car_{p['kind']}{x}", **values) for x in ("_title", "", "_line"))
        elif n.text == "pay":
            title = text("push_pay_title")
            message = text("push_pay", eur=self._eur(p["eur"], 10), end=day_name(date.fromisoformat(p["end"]), self._lang))
        elif n.text == "use":
            title, message = text("push_use_title"), text("push_use", kwh=self._kwh(p["kwh"]), usual=self._kwh(p["usual"]))
        else:
            title, message = text("push_base_title"), text("push_base", w=self._num(p["w"]), usual=self._num(p["usual"]))
        return title, message, f"{title}."
