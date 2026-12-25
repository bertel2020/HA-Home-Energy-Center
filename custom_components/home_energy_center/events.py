"""Events for the panel's notices: moments worth knowing about afterwards. Pure Python, unit-tested.

The log watches each payload and notes when something turns over: the battery reaches its reserve
or is full, the car is not plugged in although the next date needs charging, the charging plan can
no longer reach its target, the price goes below zero. The coordinator adds the end of a charging
session itself (see sessions.py). Each event is {"id", "at" (ISO time), "p" (numbers for the sentence)}; the panel
turns code and numbers into text, like the recommendations and data checks.

Watching is idempotent: the same payload twice notes nothing new, so it may run on every push.
An event needs its condition to have been clear before (it is "armed"), so a full battery at
start-up is not news. The log keeps the last 24 hours in memory; a restart empties it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

KEEP = timedelta(hours=24)
MAX_EVENTS = 40
# The same event again within this time is flapping, not news.
QUIET = timedelta(minutes=30)
# Battery: reserve reached within this margin, re-armed this far above it; full and its re-arm level.
RESERVE_MARGIN, RESERVE_REARM = 0.5, 2.0
FULL_SOC, FULL_REARM = 99.0, 95.0
# Car: remind to plug in when the next date is this close and needs at least this much energy.
PLUG_AHEAD = timedelta(hours=12)
PLUG_MIN_KWH = 1.0


class EventLog:
    """Turns the stream of payloads into a short list of events."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self._armed: dict[str, bool] = {}

    def add(self, now: datetime, eid: str, **p: Any) -> None:
        """An event noticed elsewhere, such as a finished charging session."""
        self._fire(now, eid, **p)

    def _fire(self, now: datetime, eid: str, **p: Any) -> None:
        # Several wallboxes: each car's events stand apart ("box" names a further one's).
        last = next((e for e in reversed(self.items) if e["id"] == eid and e["p"].get("box") == p.get("box")), None)
        if last and now - datetime.fromisoformat(last["at"]) < QUIET:
            return
        self.items.append({"id": eid, "at": now.isoformat(), "p": p})

    def _edge(self, now: datetime, eid: str, arm: bool, fire: bool, **p: Any) -> None:
        """Arm while `arm` holds, then fire once when `fire` does."""
        key = f"{eid}~{p['box']}" if p.get("box") else eid
        if arm:
            self._armed[key] = True
        elif fire and self._armed.get(key):
            self._armed[key] = False
            self._fire(now, eid, **p)

    def observe(self, now: datetime, payload: dict[str, Any]) -> None:
        # The balcony storage's events carry its name: the home battery is "the battery". With several of
        # a kind each one's stand apart ("box" names a further one's), and all of them carry their name.
        sources = payload.get("sources") or {}
        stores = [("bat", {"name": b["name"]} if len(sources["batteries"]) > 1 else {}, b) for b in sources["batteries"]] \
            if sources.get("batteries") else [("bat", {}, sources.get("battery") or {})]
        stores += [("bal", {"name": b.get("name")}, b) for b in sources.get("balconies") or [sources.get("balcony") or {}]]
        for prefix, own, bat in stores:
            if bat.get("store"):
                own["box"] = bat["store"]
            elif prefix == "bat" and own:
                own["box"] = "battery"  # apart from the balcony storage
            if prefix == "bat" and own.get("name"):
                prefix = "bal"  # worded with the name
            soc, reserve = bat.get("soc"), bat.get("reserve")
            if soc is not None and reserve is not None:
                self._edge(now, f"{prefix}_reserve", soc > reserve + RESERVE_REARM,
                           soc <= reserve + RESERVE_MARGIN,
                           soc=round(soc), reserve=round(reserve), **own)
            if soc is not None:
                # With a charge limit, the battery is full at that limit.
                top = bat.get("max_soc")
                full = min(FULL_SOC, top - 1) if top else FULL_SOC
                self._edge(now, f"{prefix}_full", soc < full - (FULL_SOC - FULL_REARM), soc >= full, **own)

        self._car(now, payload.get("ev") or {})
        # Further wallboxes: the same for each car, named by its wallbox.
        for ev in payload.get("evs") or []:
            if ev.get("box"):
                self._car(now, ev, box=ev["box"], wb=ev.get("box_name"))

        price = payload.get("price")
        if price is not None:
            self._edge(now, "price_negative", price >= 0, price < 0, ct=round(price * 100, 1))

        cut = now - KEEP
        self.items = [e for e in self.items if datetime.fromisoformat(e["at"]) >= cut][-MAX_EVENTS:]

    def _car(self, now: datetime, ev: dict[str, Any], **own: Any) -> None:
        """A car's plan that cannot make it, and a car not plugged in although the next date needs energy."""
        sc = ev.get("schedule") or {}
        plan = sc.get("plan") if sc.get("state") == "ok" else None
        if sc.get("next") is None or plan is not None:
            short = bool(plan and not plan.get("feasible", True))
            self._edge(now, "sched_short", not short, short,
                       kwh=(plan or {}).get("short_kwh"), by=sc.get("deadline"), **own)
        # Unplugged in the evening although tomorrow's date needs energy.
        nxt = sc.get("next") or {}
        need = (plan or {}).get("need_kwh") or 0.0
        soon = bool(nxt.get("at")) and datetime.fromisoformat(nxt["at"]) - now <= PLUG_AHEAD
        if ev.get("connected") is not None:
            self._edge(now, "ev_plug", ev["connected"] or not soon, not ev["connected"] and soon and need >= PLUG_MIN_KWH,
                       name=ev.get("name"), kwh=round(need, 1), by=nxt.get("at"), **own)

    def recent(self) -> list[dict[str, Any]]:
        """Newest first."""
        return list(reversed(self.items))
