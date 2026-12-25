"""What the automation did on a day: the line in the day's balance.

The car's charges are kept with their mode and what they saved (see sessions.py). What was done with
the home battery, the heat pump, the switched devices and the appliances leaves no trace of its own:
it is counted here day by day, by the local day it was in.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..appliance import Job
from ..const import CONF_EV_POWER
from ..gain import SMART
from ..heatpump import BLOCK, BOOST, FORCE
from ..sessions import saved

# So many days are kept.
KEEP_DAYS = 62
# A gap between two counts longer than this (a restart) is not counted.
GAP_S = 120.0
# Shorter than this is a switch back and forth, nothing to tell.
MIN_S = 300.0
# What a date's departure consists of (planner.next_appointment).
DEPARTURE = ("t", "goal", "unit", "off")


class DailyMixin:
    """Counts the day and tells it."""

    def _split_days(self) -> None:
        """The counts were first kept in the car's ``days``: they move out, the departures stay."""
        leaves, counts = {}, dict(self.sched.get("auto_days") or {})
        for key, entry in (self.sched.get("days") or {}).items():
            own = {k: v for k, v in entry.items() if k in DEPARTURE}
            if own:
                leaves[key] = own
            if len(own) < len(entry):
                counts.setdefault(key, {k: v for k, v in entry.items() if k not in DEPARTURE})
        self.sched["days"], self.sched["auto_days"] = leaves, counts

    def _day_counts(self) -> dict[str, Any]:
        """Today's counts; the oldest days go."""
        days = self.sched.get("auto_days")
        if not isinstance(days, dict):
            days = self.sched["auto_days"] = {}
        key = dt_util.now().date().isoformat()
        if key not in days:
            days[key] = {}
            for old in sorted(days)[:-KEEP_DAYS]:
                del days[old]
        return days[key]

    @callback
    def count_day(self, now: float) -> None:
        """What the Energy Center holds at the monotonic time ``now``: the time since the last count goes to it."""
        last, self._day_counted = self._day_counted, now
        if last is None or not 0 < now - last <= GAP_S:
            return
        dt, records = now - last, self._house_records()
        doing: list[tuple[str, str | None, float]] = []  # what, why, W
        if any(k.split(":", 1)[0] == "charge" for k in records):
            doing.append(("charge", None, (self.data.grid_to_battery or 0.0) if self.data else 0.0))
        if any(k.split(":", 1)[0] == "lock" for k in records):
            doing.append(("hold" if any((b._house_view or {}).get("held") for b in self.batteries) else "spare", None, 0.0))
        state = self._hp_state()
        if state in (BOOST, BLOCK, FORCE):  # state 4 counts as raised
            doing.append(("hp_block" if state == BLOCK else "hp_boost", self.sched.get("hp_why"), 0.0))
        doing += [(key, None, 0.0) for key in records if key.startswith("dev:")]
        if not doing:
            return
        counts, at = self._day_counts(), dt_util.utcnow()
        for key, why, watts in doing:
            x = counts.setdefault(key, {"s": 0.0, "from": (at - timedelta(seconds=dt)).isoformat(timespec="seconds")})
            x["s"] = round(x["s"] + dt, 1)
            x["to"] = at.isoformat(timespec="seconds")
            if watts:
                x["wh"] = round(x.get("wh", 0.0) + watts * dt / 3600, 1)
            if why:
                x.setdefault("why", {})[why] = round(x.get("why", {}).get(why, 0.0) + dt, 1)
        self._store.async_delay_save(lambda: self.sched, 60)

    def count_appliance(self, eid: str, job: Job) -> None:
        """An appliance finished a run. One the user started at once was not the automation's."""
        if job.plan is None or job.fixed or job.start_at is None:
            return
        self._day_counts().setdefault("runs", []).append({
            "id": eid, "from": job.start_at.isoformat(timespec="seconds"),
            "to": (job.since or dt_util.utcnow()).isoformat(timespec="seconds"), "wh": round(job.wh), "sun": job.after is not None})
        self._store.async_delay_save(lambda: self.sched, 10)

    def day_report(self, day: date) -> dict[str, Any]:
        """What the automation did on a local day; empty lists where it did nothing."""
        cars = []
        for box in self.boxes:
            name = box.car_name() if box.conf.get(CONF_EV_POWER) else None  # the car may be gone, its charges stay
            by_mode: dict[str, dict[str, Any]] = {}
            for s in box.sessions.sessions:
                if s.get("mode") not in SMART or s.get("other") or dt_util.as_local(datetime.fromisoformat(s["start"])).date() != day:
                    continue
                x = by_mode.setdefault(s["mode"], {"name": name, "mode": s["mode"], "times": [], "kwh": 0.0, "own_kwh": 0.0, "gain_eur": 0.0})
                x["times"].append([s["start"], s.get("end") or s["start"]])
                x["kwh"] = round(x["kwh"] + s["kwh"], 2)
                # From the roof or the home battery: without sun, "sun" charges in the cheapest hours.
                x["own_kwh"] = round(x["own_kwh"] + s.get("pv_kwh", 0.0) + s.get("bat_kwh", 0.0), 2)
                gain = saved(s)
                # One charge without a comparison: no sum, which would pass for all of them.
                x["gain_eur"] = None if gain is None or x["gain_eur"] is None else round(x["gain_eur"] + gain, 2)
            cars += by_mode.values()
        days = self.sched.get("auto_days")
        counts = (days.get(day.isoformat()) if isinstance(days, dict) else None) or {}
        done = {}
        for key, x in counts.items():
            if key == "runs" or x["s"] < MIN_S:
                continue
            why = max(x["why"], key=x["why"].get) if x.get("why") else None
            done[key] = {"minutes": round(x["s"] / 60), "from": x["from"], "to": x["to"],
                         **({"kwh": round(x["wh"] / 1000, 2)} if x.get("wh") else {}), **({"why": why} if why else {})}
        devices = [{"name": self.label_of(k[4:]), **done.pop(k)} for k in list(done) if k.startswith("dev:")]
        runs = [{"name": self.label_of(r["id"]), "from": r["from"], "to": r["to"], "kwh": round(r["wh"] / 1000, 2), "sun": bool(r.get("sun"))}
                for r in counts.get("runs") or []]
        return {"available": True, "day": day.isoformat(), "cars": cars, "house": done, "devices": devices, "runs": runs}
