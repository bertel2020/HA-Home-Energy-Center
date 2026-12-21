"""The weekly report: on Monday morning a message on the week before.

What the house used and the sun made, what it cost and saved, what the car charged, how often the
appliances ran and how long the heat pump was raised or blocked. The appliances and the heat pump
keep no history of their own: they are counted here week by week.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..const import CONF_REPORT_NOTIFY, DOMAIN
from ..heatpump import BLOCK, BOOST, FORCE
from .common import _LOGGER

# Sent from this hour on Monday; a Home Assistant that was down then sends it until Tuesday ends.
REPORT_HOUR = 8
REPORT_LATE_DAYS = 1
# A gap between two counts longer than this (a restart) is not counted for the heat pump.
TALLY_GAP_S = 120.0

FALLBACK = {
    "report_title": "Home Energy Center: week {start} to {end}",
    "report_house": "House: {kwh} kWh, {own} % from sun and battery",
    "report_pv": "Sun: {kwh} kWh",
    "report_cost": "Electricity: {cost} €, {saved} € saved",
    "report_car": "Car: {kwh} kWh charged, {sun} % sun, {cost} €",
    "report_appliances": "Appliances: ran {n}×, {kwh} kWh",
    "report_heatpump": "Heat pump: raised {boost} h, blocked {block} h",
    "report_empty": "No data for this week.",
}


def week_start(t: datetime) -> datetime:
    """Local midnight of the Monday the local time ``t`` is in."""
    local = dt_util.as_local(t)
    return (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def number(v: float, digits: int, lang: str) -> str:
    """A number the way the language writes it: a decimal comma in German."""
    s = f"{v:,.{digits}f}"
    return s.replace(",", " ").replace(".", ",").replace(" ", ".") if lang.startswith("de") else s


class WeeklyMixin:
    """Counts the week and sends the report."""

    # ------------------------------------------------------------------ counting

    def _tally(self) -> dict[str, Any]:
        """This week's counts; at a new week the last one is kept for the report."""
        start = week_start(dt_util.now()).isoformat()
        tally = self.sched.get("tally")
        if not tally or tally.get("from") != start:
            if tally:
                self.sched["tally_prev"] = tally
            tally = {"from": start, "ap": {"n": 0, "kwh": 0.0}, "hp": {"boost": 0.0, "block": 0.0}}
            self.sched["tally"] = tally
        return tally

    def tally_appliance(self, wh: float) -> None:
        """An appliance finished a run of ``wh``."""
        ap = self._tally()["ap"]
        ap["n"] += 1
        ap["kwh"] = round(ap["kwh"] + wh / 1000, 3)
        self._store.async_delay_save(lambda: self.sched, 10)

    def tally_heat_pump(self, state: int, now: float) -> None:
        """The heat pump is in ``state`` at the monotonic time ``now``: the time since the last count goes to it."""
        last, self._hp_counted = self._hp_counted, now
        if last is None or state not in (BOOST, BLOCK, FORCE) or not 0 < now - last <= TALLY_GAP_S:
            return
        hp = self._tally()["hp"]
        key = "block" if state == BLOCK else "boost"  # state 4 counts as raised
        hp[key] = round(hp[key] + now - last, 1)
        self._store.async_delay_save(lambda: self.sched, 60)

    # ------------------------------------------------------------------ sending

    def report_due(self) -> bool:
        """Whether the report on last week is to go out now: Monday from 8 o'clock, or late until Tuesday."""
        if not self.conf.get(CONF_REPORT_NOTIFY):
            return False
        now = dt_util.now()
        monday = week_start(now)
        sent = self.sched.get("report_sent")
        if sent is None:  # just set up: the first report is next Monday's, not one on a half week
            self.sched["report_sent"] = monday.isoformat()
            return False
        return sent < monday.isoformat() and monday + timedelta(hours=REPORT_HOUR) <= now < monday + timedelta(days=REPORT_LATE_DAYS + 1)

    async def async_report_tick(self) -> None:
        if self.report_due():
            self.sched["report_sent"] = week_start(dt_util.now()).isoformat()
            await self._store.async_save(self.sched)
            await self.async_send_report()

    async def async_week_report(self, start: datetime | None = None) -> dict[str, Any]:
        """The figures of the week beginning ``start`` (local Monday; default: last week)."""
        from ..balance import _async_span  # noqa: PLC0415 - heavy: only when a report is made

        start = start or week_start(dt_util.now()) - timedelta(days=7)
        end = week_start(start + timedelta(days=7, hours=12))  # a week later, over a clock change
        out: dict[str, Any] = {"start": start.isoformat(), "end": end.isoformat()}
        try:
            period = await _async_span(self.hass, self, dt_util.as_utc(start), dt_util.as_utc(end), "month")
        except Exception:  # noqa: BLE001 - the rest of the report still goes out
            _LOGGER.warning("Could not add up the week for the report", exc_info=True)
            period = None
        if period and period.get("hours"):
            out["house"] = {k: period.get(k) for k in ("house_kwh", "pv_kwh", "self_sufficiency", "net_cost_eur", "savings_eur")}
        kwh = sun = cost = 0.0
        n = 0
        for s in (s for box in self.boxes for s in box.sessions.sessions):  # every wallbox's car
            if start <= dt_util.as_local(datetime.fromisoformat(s["start"])) < end and not s.get("other"):
                n += 1
                kwh += s["kwh"]
                sun += s["pv_kwh"] + s.get("bat_kwh", 0.0)
                cost += s["cost_eur"]
        if n:
            out["car"] = {"n": n, "kwh": round(kwh, 2), "sun": round(sun / kwh, 3) if kwh else 0.0, "cost_eur": round(cost, 2)}
        self._tally()
        tally = next((x for x in (self.sched.get("tally"), self.sched.get("tally_prev")) if x and x.get("from") == start.isoformat()), None)
        if tally and tally["ap"]["n"]:
            out["appliances"] = dict(tally["ap"])
        if tally and (tally["hp"]["boost"] or tally["hp"]["block"]):
            out["heatpump"] = {k: round(v / 3600, 1) for k, v in tally["hp"].items()}
        return out

    async def async_send_report(self, start: datetime | None = None) -> bool:
        """Send the report on the week beginning ``start`` (default: last week) to the notify target."""
        target = self.conf.get(CONF_REPORT_NOTIFY)
        if not target:
            return False
        from homeassistant.helpers.translation import async_get_translations  # noqa: PLC0415

        lang = self.hass.config.language or "en"
        texts = await async_get_translations(self.hass, lang, "exceptions", [DOMAIN])

        def text(key: str, **values: Any) -> str:
            raw = texts.get(f"component.{DOMAIN}.exceptions.{key}.message") or FALLBACK[key]
            try:
                return raw.format(**values)
            except (KeyError, IndexError, ValueError):
                return FALLBACK[key].format(**values)

        r = await self.async_week_report(start)
        num = lambda v, d=1: number(v or 0, d, lang)  # noqa: E731
        day = lambda iso: dt_util.as_local(datetime.fromisoformat(iso)).strftime("%d.%m." if lang.startswith("de") else "%m/%d")  # noqa: E731
        lines = []
        if h := r.get("house"):
            lines.append(text("report_house", kwh=num(h["house_kwh"]), own=num((h["self_sufficiency"] or 0) * 100, 0)))
            if h.get("pv_kwh"):
                lines.append(text("report_pv", kwh=num(h["pv_kwh"])))
            lines.append(text("report_cost", cost=num(h["net_cost_eur"], 2), saved=num(h["savings_eur"], 2)))
        if c := r.get("car"):
            lines.append(text("report_car", kwh=num(c["kwh"]), sun=num(c["sun"] * 100, 0), cost=num(c["cost_eur"], 2)))
        if a := r.get("appliances"):
            lines.append(text("report_appliances", n=a["n"], kwh=num(a["kwh"])))
        if p := r.get("heatpump"):
            lines.append(text("report_heatpump", boost=num(p["boost"]), block=num(p["block"])))
        message = "\n".join(lines) or text("report_empty")
        title = text("report_title", start=day(r["start"]), end=day((datetime.fromisoformat(r["end"]) - timedelta(days=1)).isoformat()))
        if self.hass.states.get(target) is not None:
            return await self._async_call("notify", "send_message", {"entity_id": target, "message": message, "title": title})
        data: dict[str, Any] = {"message": message, "title": title}
        if target.split(".", 1)[1].startswith("mobile_app_"):
            data["data"] = {"url": "/home-energy-center/bilanz", "clickAction": "/home-energy-center/bilanz", "tag": f"{DOMAIN}_week"}
        return await self._async_call("notify", target.split(".", 1)[1], data)
