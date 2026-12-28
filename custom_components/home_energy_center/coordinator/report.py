"""What goes out: the panel's payload, the data check, events and repairs."""

from __future__ import annotations

import time
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_BATTERY_SOC_LIMIT,
    CONF_BATTERY_CAPACITY, CONF_BATTERY_RESERVE, CONF_EV_MODE_ENTITY, CONF_EV_CAR_LIMIT, CONF_EV_CURRENT, CONF_EV_ENABLE,
    CONF_EV_CONSUMPTION_ENTITY, CONF_EV_PHASE_SWITCH, CONF_EV_CALENDAR, CONF_EV_SOC_WARN, DEFAULT_EV_SOC_WARN, DEFAULT_BATTERY_RESERVE, CONF_BATTERY_POWER, CONF_BATTERY_SOC,
    CONF_CONSUMERS, CONF_EV_POWER, CONF_ICONS, CONF_NAMES, CONF_GROUPS, CONF_GROUP_OF, CONF_EV_SOC, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_PV_POWER,
    CONF_BATTERY_FAULT, CONF_BATTERY_TEMP, CONF_BALCONY_FAULT, CONF_BALCONY_POWER, CONF_BALCONY_PV,
)
from .. import notes
from ..check import plausibility
from ..recommend import recommendations
from ..roles import all_pv, bank_power, bank_pv, store_powers
from ..planner import ev_plan, hours_until_reserve
from .balcony import BalconyMixin


class ReportMixin:
    """What goes out: the panel's payload, the data check, events and repairs."""

    @callback
    def _sync_issues(self) -> None:
        """Lasting problems with the car and the wallbox as notes in the repairs."""
        if self.closing:
            return
        if not self.conf.get(CONF_EV_POWER):
            notes.sync(self.hass, self.config_entry.entry_id, {}, self._issues, self.box_id)
            return
        c = self.conf
        ids = [c.get(CONF_EV_POWER)]
        if self.own_control:
            ids += [c.get(CONF_EV_ENABLE), c.get(CONF_EV_CURRENT)]
        away = [eid for eid in dict.fromkeys(ids) if eid and ((st := self._state(eid)) is None or st.state == STATE_UNAVAILABLE)]
        r = self._soc_reading
        # Another car says nothing about the own one's level.
        soc = bool(c.get(CONF_EV_SOC)) and not self.sched.get("other_car")
        want = notes.wanted(
            now=dt_util.utcnow(), since=self._issues_since, wallbox_away=away,
            fault=self.wallbox_fault() if self.own_control else None, connected=self.ev_connected(),
            soc_configured=soc, soc_at=r.at if r else None,
            soc_name=self.name_of(r.source if r else c.get(CONF_EV_SOC)) if c.get(CONF_EV_SOC) else None,
            plugged_at=self._plugged_at, soc_missed=self._soc_report_missed(), soc_hours=int(c.get(CONF_EV_SOC_WARN, DEFAULT_EV_SOC_WARN)),
            phases_stuck=self._phase_stuck is not None and time.monotonic() < self._phase_stuck,
            calendar_fails=self._calendar_fails, calendar=c.get(CONF_EV_CALENDAR),
        )
        notes.sync(self.hass, self.config_entry.entry_id, want, self._issues, self.box_id, self.name if self.box_id else None)

    def _soc_report_missed(self) -> bool:
        """Whether the car charged since its last reading, which should have brought a new one.

        Kept for that reading, as the energy record is shorter than the longest wait. A car at its
        limit is left out: what it takes then heats it, the level stays.
        """
        r = self._soc_reading
        if r is None:
            return False
        if self._soc_missed != r.at:
            full = min(100.0, self._number(self.conf.get(CONF_EV_CAR_LIMIT)) or 100.0)
            if r.value < full - 0.5 and self._eff_energy().since(r.at) >= notes.SOC_MISSED_KWH:
                self._soc_missed = r.at
        return self._soc_missed == r.at

    def _ev_payload(self) -> dict[str, Any] | None:
        c, inp = self.conf, self.inputs
        if not c.get(CONF_EV_POWER):
            return None
        max_kw, min_pv = self.ev_max_kw(), self.ev_min_pv_kw()
        rate = self.now_kw() or max_kw  # "now" at a fixed current charges slower
        connected = self.ev_connected()
        plan = ev_plan(
            soc=inp.ev_soc if inp else None, target=self.ev_target(), capacity_kwh=self.ev_capacity(),
            max_kw=rate, min_pv_kw=min_pv, price_eur_kwh=self.price_eur_kwh(),
            charging_w=inp.ev if inp else None, connected=connected,
            consumption=self.ev_consumption(),
            forecast=self._surplus_forecast(), efficiency=self.eta(),
        )
        return {
            "id": c[CONF_EV_POWER], "name": self.car_name(), "charger_name": self.label_of(c[CONF_EV_POWER]), "w": inp.ev if inp else None,
            "soc": inp.ev_soc if inp else None, "soc_info": self._soc_info(), "capacity_kwh": self.ev_capacity(),
            "consumption": self.ev_consumption(),
            "consumption_from": c.get(CONF_EV_CONSUMPTION_ENTITY) if self._consumption_read() is not None else None,
            "target": self.ev_target(),
            # The car's own limit, apart from the Energy Center's target: the car stops there on its own.
            "car_limit": self._number(c.get(CONF_EV_CAR_LIMIT)),
            "car_limit_raised": self.sched.get("restore_limit"), "car_limit_writable": self.car_limit_writable(),
            "mode": self.mode_now() if self.own_control or c.get(CONF_EV_MODE_ENTITY) else None,
            "mode_options": self._mode_options(), "own_control": self.own_control,
            "charger": {"on": self._charger_on, "amps": self._number(c.get(CONF_EV_CURRENT)),
                        "phases": self.phases_now(), "phase_switch": bool(c.get(CONF_EV_PHASE_SWITCH)),
                        "foreign": self.sched.get("foreign"), "stalled": self._stalled, "fail": self._cmd_fail, "limit": self._load_held,
                        "fault": self.wallbox_fault(), "status": self.wallbox_status(),
                        "delays": self._delays(), "range": list(self.amp_range() or (6, 16)), "limits": list(self.amp_limits() or (6, 16)), "wired": self._wired_phases(),
                        "dry": self._dry_payload()} if self.own_control else None,
            "connected": connected, "max_kw": max_kw, "min_pv_kw": min_pv, "plan": plan,
            "schedule": self._schedule(plan, rate, min_pv),
            # Charged since plugging in, and "now" for an amount while it runs.
            "src": self._ev_sources(), "plug_kwh": round(self.plug_kwh(), 2), "other_hint": self.other_hint(), "eff": self.eta_info(), "cons": self.cons_info(),
            "amount": {"kwh": float(self.sched.get("amount_kwh") or 0), "done": round(done, 2)}
            if (done := self.amount_done()) is not None else None,
            "sessions": self._sessions_payload(),
        }

    def _delays(self) -> dict[str, float | None]:
        """The solar control's waits: how long sun must last before it starts, how long it keeps on without; and what is left."""
        ch, now = self._charger, time.monotonic()
        return {"start": ch.start_s, "stop": ch.stop_s,
                "pre": None if ch.enough_since is None else max(0.0, round(ch.start_s - (now - ch.enough_since))),
                "post": None if ch.short_since is None else max(0.0, round(ch.stop_s - (now - ch.short_since)))}

    def _ev_sources(self) -> dict[str, float] | None:
        """Where the power the car draws comes from right now: shares of solar, battery and grid."""
        snap = self.data
        if snap is None or not (snap.ev or 0) > 100:
            return None
        parts = {"pv": snap.pv_to_house, "bat": snap.battery_to_house, "grid": snap.grid_to_house}
        total = sum(parts.values())
        if total <= 0:
            return None
        return {k: round(v / total, 3) for k, v in parts.items()}

    def _battery_payload(self, bat: Any = None) -> dict[str, Any] | None:
        """A home battery, the first one without ``bat``."""
        bat = bat or self
        c, s = bat.settings(), self.data
        if not c.get(CONF_BATTERY_POWER):
            return None
        reserve = float(c.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE))
        capacity = c.get(CONF_BATTERY_CAPACITY)
        w, soc = bat.bat_reading()
        return {
            "id": c[CONF_BATTERY_POWER], "soc_id": c.get(CONF_BATTERY_SOC),
            "name": self.label_of(c[CONF_BATTERY_POWER]), "soc": soc,
            "capacity_kwh": capacity, "reserve": reserve,
            "max_soc": c.get(CONF_BATTERY_SOC_LIMIT), "limits": bat.limits("home"),
            "stored_kwh": round(soc / 100 * capacity, 2) if soc is not None and capacity else None,
            "hours_left": hours_until_reserve(soc, capacity, reserve, s.flow_of(bat.store_id or "battery").discharge if s else 0.0),
            "outlook": BalconyMixin._outlook(bat, "battery_outlook"),
            "fault": self._fault_of(c.get(CONF_BATTERY_FAULT)),
            "temp": self._temperature(c.get(CONF_BATTERY_TEMP)),
            **({"store": bat.store_id, "w": w} if len(self.batteries) > 1 else {}),
        }

    def _stores_payload(self) -> dict[str, Any]:
        """Several home batteries or balcony storages: each one's view in their order, the first one too
        ("battery" and "balcony" stay the first)."""
        out: dict[str, Any] = {}
        if len(self.batteries) > 1:
            out["batteries"] = [p for b in self.batteries if (p := self._battery_payload(b))]
        if len(self.plants) > 1:
            out["balconies"] = [{"store": b.store_id, **p} for b in self.plants if (p := b._balcony_payload())]
        return out

    def _unavailable(self) -> list[str]:
        """Mapped power entities that are missing or have no usable state."""
        c = self.conf
        ids = [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER), *store_powers(c), c.get(CONF_EV_POWER)]
        ids += all_pv(c) + c.get(CONF_CONSUMERS, [])
        out = []
        for eid in dict.fromkeys(i for i in ids if i):
            st = self._state(eid)
            if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                out.append(eid)
        return out

    def checks(self) -> list[dict[str, Any]]:
        """Plausibility findings for the current readings (see check.py)."""
        inp, c = self.inputs, self.conf
        if inp is None or self.data is None:
            return []
        readings = [("pv", e, w) for e, w in inp.pv.items()] + [("consumer", e, w) for e, w in inp.consumers.items()]
        if c.get(CONF_EV_POWER):
            readings.append(("ev", c[CONF_EV_POWER], inp.ev))
        bats = [b for b in self.batteries if b.conf.get(CONF_BATTERY_POWER)]
        banks = [p for p in self.plants if bank_power(p.conf)]
        readings += [("battery", b.conf[CONF_BATTERY_POWER], b.bat_reading()[0]) for b in bats]
        readings += [("battery", p.conf[CONF_BALCONY_POWER], p.inputs.bank) for p in banks]
        plant_of = {p.conf.get(CONF_BALCONY_PV): p for p in self.plants}
        hist = self._history[2] if self._history else {}
        ids = [i for _, i, _ in readings] + [c.get(CONF_GRID_POWER), c.get(CONF_HOUSE_POWER)]
        return plausibility(
            self.data, readings=readings, names={e: self.name_of(e) for e in ids if e},
            unavailable=self._unavailable(), stale=sorted(self.stale), house_meter=bool(c.get(CONF_HOUSE_POWER)), grid_id=c.get(CONF_GRID_POWER),
            ev_max_kw=self.ev_max_kw() if c.get(CONF_EV_POWER) else None,
            yesterday=(hist.get("totals") or {}).get("yesterday"),
            missing_stats=hist.get("missing"),
            pv_faults=[plant_of[e].balcony_name() if e in plant_of else self.label_of(e) for e in all_pv(c) if self._pv_extra(e)["fault"]],
            double_since=self._double_since, sustained=self._sustained, now=time.monotonic(),
            storages=[
                *((self.label_of(b.conf[CONF_BATTERY_POWER]), b.bat_reading()[1], max(0.0, -(b.bat_reading()[0] or 0.0))) for b in bats),
                *((p.balcony_name(), p.inputs.bank_soc, self.data.flow_of(p.store_id or "balcony").charge) for p in banks),
            ],
            battery_faults=[
                *(self.label_of(b.conf[CONF_BATTERY_POWER]) for b in bats if self._fault_of(b.conf.get(CONF_BATTERY_FAULT))),
                *(p.balcony_name() for p in banks if self._fault_of(p.conf.get(CONF_BALCONY_FAULT))),
            ],
        )

    @callback
    def _observe_events(self) -> None:
        """Notices also come up while no panel is open."""
        if self.data is None or self.inputs is None:
            return
        ev, more = self._ev_payload(), [(b, p) for b in self.boxes[1:] if (p := b._ev_payload())]
        self._push_evs = [*([(self, ev)] if ev else []), *more]
        self.events.observe(dt_util.utcnow(), {
            "sources": {"battery": self._battery_payload(), "balcony": self._balcony_payload(), **self._stores_payload()}, "ev": ev, "price": self.price_eur_kwh(),
            "evs": [{**p, "box": b.box_id, "box_name": b.name} for b, p in more],
        })

    def _shown_snapshot(self, snap: Any) -> dict[str, Any] | None:
        """The snapshot as panel and card show it. The control's snapshot knows the first wallbox as the car;
        with several, what the others draw is taken out of the rest here and every car's power given as ev_boxes,
        as the past hours have it."""
        if snap is None:
            return None
        out = snap.as_dict()
        if len(self.boxes) > 1:
            boxes = {b.box_id: (b.inputs.ev if b.inputs else None) for b in self.boxes[1:]}
            others = sum(w or 0.0 for w in boxes.values())
            out["ev_boxes"] = boxes
            if out.get("rest") is not None:
                out["rest"] = max(0.0, out["rest"] - others)
        return out

    def payload(self) -> dict[str, Any]:
        """Everything the panel needs, JSON-serialisable; built once per update for all panels."""
        if self._payload is None:
            self._payload = self._build_payload()
        return self._payload

    def _build_payload(self) -> dict[str, Any]:
        snap = self.data
        inp = self.inputs
        c = self.conf
        syms = c.get(CONF_ICONS) or {}  # own symbols chosen in the panel
        group_of = c.get(CONF_GROUP_OF) or {}
        out: dict[str, Any] = {
            "loaded": True,
            "configured": bool(c.get(CONF_GRID_POWER)),
            "grid_id": c.get(CONF_GRID_POWER),
            "snapshot": self._shown_snapshot(snap),
            "sources": {
                "pv": [{"id": e, "name": self.label_of(e), "sym": syms.get(e), "w": inp.pv.get(e) if inp else None,
                        **self._pv_extra(e)}
                       for e in c.get(CONF_PV_POWER, [])]
                # The balcony plants come last, in the order of the readings. "own": behind its storage.
                + [{"id": own, "name": p.balcony_name(), "sym": syms.get(own) or "balcony",
                    "w": inp.pv.get(own) if inp else None, "own": bool(bank_pv(p.conf)), "balcony": True, "named": own in (c.get(CONF_NAMES) or {}),
                    **({"store": p.store_id} if len(self.plants) > 1 else {}), **self._pv_extra(own)}
                   for p in self.plants if (own := p.conf.get(CONF_BALCONY_PV))],
                "battery": self._battery_payload(),
                "balcony": self._balcony_payload(),
                **self._stores_payload(),
            },
            "consumers": [{"id": e, "name": self.label_of(e), "icon": self.icon_of(e), "sym": syms.get(e),
                           "w": inp.consumers.get(e) if inp else None, "group": group_of.get(e)}
                          for e in c.get(CONF_CONSUMERS, [])],
            "groups": c.get(CONF_GROUPS, []),
            "ev": self._ev_payload(),
            # Several wallboxes: each one's view in their order, the first one too ("ev" stays the first).
            "evs": [{"box": b.box_id, "box_name": b.name if b is not self else None, **(b._ev_payload() or {})}
                    for b in self.boxes] if len(self.boxes) > 1 else None,
            "house": self._house_payload(),
            "appliances": [self.appliance_view(e) for e in self.appliance_ids] or None,
            "throttle": self.throttle_view(),
            "surplus_w": self.surplus_w,
            "price": self.price_eur_kwh(),
            "feed_in": self.feed_in_eur_kwh(),
            "cost_rate": self.cost,
            "stale": sorted(self.stale),
            "checks": self.checks(),
            "updated": self.updated,
            "away": self.away_payload(),
            "balance_version": self.source.version,  # a new one: Zeitarchiv's counters came in late, the balance is worth reading again
        }
        if light := self.light_payload():
            out["light"] = light
        self.events.observe(dt_util.utcnow(), out)
        out["events"] = self.events.recent()
        out["tips"] = recommendations(
            out, self._history[2] if self._history else None, self._balance[1] if self._balance else None, self.devices_high(), self.prepay_short(), away=self.is_away,
            plant=self.plant_low(), cars=[x for b in self.boxes for x in b.car_odd()],
        )
        return out
