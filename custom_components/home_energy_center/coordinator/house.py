"""The home battery and the switched devices: switching them and handing them back."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
import time
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_BATTERY_SOC_LIMIT,
    CONF_BATTERY_CHARGE_MAX_SOC, CONF_BATTERY_CHARGE_POWER, CONF_BATTERY_GRID_CHARGE, CONF_BATTERY_LOCK, CONF_BATTERY_POWER,
    CONF_WORKDAY, CONF_BATTERY_HOLD, CONF_BATTERY_RESERVE, CONF_BATTERY_SPREAD, CONF_HP_BLOCK, CONF_HP_BOOST, CONF_HP_SUN, CONF_EV_CAR_LIMIT, CONF_EV_POWER, CONF_EV_START_DELAY, DEFAULT_EV_START_DELAY, CONF_SWITCH_DEVICES, CONF_SWITCHED, DEFAULT_BATTERY_CHARGE_POWER,
    DEFAULT_BATTERY_RESERVE, DEFAULT_BATTERY_SPREAD_CT, DEFAULT_DEVICE_MIN_OFF, DEFAULT_DEVICE_MIN_ON,
)
from ..charger import IDLE_W
from ..homecontrol import Car, Device, HomeHour, allocate, lock_wanted, plan_charge_and_hold, plan_grid_charge, plan_hold
from .common import CALL_TIMEOUT_S, _LOGGER

# A lock stays this long after the reason for it is gone, so a car that pauses does not flap it.
LOCK_HOLD_S = 180
# A device is switched only when it was wanted (or not) this long, and only one per DEVICE_STEP_S,
# so the meter shows one switch before the next.
DEVICE_ON_S = 120
DEVICE_OFF_S = 180
DEVICE_STEP_S = 60
# Grid charging stopped by the load limit waits this long before it starts again.
CHARGE_REST_S = 300
# Grid charging runs, and rests, at least this long: the load of the hour going on swings the plan.
CHARGE_HOLD_S = 600
# A car that could have the sun and takes none (asleep, full by its own limit) has this long after
# the start delay. Then the devices get the sun, and after CAR_AGAIN_S the car is asked again.
CAR_IDLE_S = 300
CAR_AGAIN_S = 3600
# A device above this takes three phases.
ONE_PHASE_W = 3700
# A state may follow a command this late before it counts as changed by someone else.
SETTLE_HOUSE_S = 60


def _key(what: str, bat: Any) -> str:
    """The key of a home battery's "lock" or "charge" in the records; a further one's carries its id."""
    return f"{what}:{bat.store_id}" if bat.store_id else what


class HouseMixin:
    """The home battery and the switched devices: switching them and handing them back."""

    # What the Energy Center switched itself lives in sched["house_set"] and survives a restart:
    # {key: {"entity", "prior", "at"}}. Only what is in there is ever switched back.
    # So do what someone else took over (house_skip: {key: entity}) and when a device went off
    # (house_switched: {entity: time}), so its minimum off time goes on after a restart.

    @property
    def house_battery_possible(self) -> bool:
        c = self.conf
        return bool(c.get(CONF_BATTERY_POWER) and (c.get(CONF_BATTERY_LOCK) or c.get(CONF_BATTERY_GRID_CHARGE)))

    @property
    def any_house_battery(self) -> bool:
        return any(b.house_battery_possible for b in self.batteries)

    @property
    def bat_on(self) -> bool:
        """The first home battery's automation is on; the further ones': stores.HomeBattery."""
        return bool(self.sched.get("house_bat_on"))

    @bat_on.setter
    def bat_on(self, on: bool) -> None:
        self.sched["house_bat_on"] = on

    def bat_reading(self) -> tuple[float | None, float | None]:
        """(power, charge level) of the first home battery."""
        return (self.inputs.battery, self.inputs.battery_soc) if self.inputs else (None, None)

    @property
    def house_devices_possible(self) -> bool:
        return bool(self.conf.get(CONF_SWITCHED))

    def _house_records(self) -> dict[str, dict[str, Any]]:
        return self.sched.setdefault("house_set", {})

    @property
    def _house_skip(self) -> dict[str, str]:
        """What someone else took over, with its entity: left alone until the automation is set again."""
        return self.sched.setdefault("house_skip", {})

    def _house_load(self) -> None:
        """Pick up after a restart or reload where the last run left off."""
        c = self.conf
        mapped = {**{_key("lock", b): b.conf.get(CONF_BATTERY_LOCK) for b in self.batteries},
                  **{_key("charge", b): b.conf.get(CONF_BATTERY_GRID_CHARGE) for b in self.batteries},
                  "hp:block": c.get(CONF_HP_BLOCK), "hp:boost": c.get(CONF_HP_BOOST),
                  **{f"dev:{e}": e for e in c.get(CONF_SWITCHED) or []}}
        # Something else is mapped now: nobody took that over.
        self.sched["house_skip"] = {k: e for k, e in (self.sched.get("house_skip") or {}).items() if mapped.get(k) == e}
        times = {e: at for e, at in (self.sched.get("house_switched") or {}).items() if f"dev:{e}" in mapped}
        self.sched["house_switched"] = times
        records = self._house_records()
        held = {k[4:]: r["at"] for k, r in records.items() if k.startswith("dev:")}
        now, mono = dt_util.utcnow(), time.monotonic()
        for eid, at in {**times, **held}.items():
            # A clock that is behind counts as "just now": rather wait too long than switch too early.
            self._house_switched[eid] = mono - max(0.0, (now - datetime.fromisoformat(at)).total_seconds())
        if self._ha_starting:
            self._house_left = set(records)

    async def _async_let_go_of(self, key: str) -> None:
        """Drop what is no longer as the Energy Center switched it; a person's doing is left alone from now on."""
        rec = self._house_records().pop(key)
        if key not in self._house_left:  # else Home Assistant was down: a power cut switches off as well
            self._house_skip[key] = rec["entity"]
        elif key.startswith("dev:"):
            self._house_went_off(rec["entity"])
        self._house_left.discard(key)
        await self._store.async_save(self.sched)

    def _house_went_off(self, entity_id: str) -> None:
        self._house_switched[entity_id] = time.monotonic()
        self.sched.setdefault("house_switched", {})[entity_id] = dt_util.utcnow().isoformat()

    def _house_seen(self, key: str) -> None:
        """Still as it was left before the start: from now on a change is someone's doing."""
        rec = self._house_records().get(key)
        if rec is not None:
            state = self.hass.states.get(rec["entity"])
            if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                return
            if (dt_util.utcnow() - datetime.fromisoformat(rec["at"])).total_seconds() < SETTLE_HOUSE_S:
                return  # too fresh to tell
        self._house_left.discard(key)

    async def _async_hold(self, key: str, entity_id: str) -> bool:
        """Switch a lock, grid charge or device on, unless someone else already has."""
        state = self._state(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return False
        domain = entity_id.split(".", 1)[0]
        records = self._house_records()
        if domain in ("number", "input_number"):  # a discharge limit: lock is 0 W
            value = self._number(entity_id)
            if value is None or value <= 0:
                return False
            call = (domain, "set_value", {"entity_id": entity_id, "value": max(0.0, float(state.attributes.get("min", 0)))})
            prior = state.state
        else:
            if state.state == "on":
                return False
            call = ("homeassistant", "turn_on", {"entity_id": entity_id})
            prior = state.state
        records[key] = {"entity": entity_id, "prior": prior, "at": dt_util.utcnow().isoformat()}
        await self._store.async_save(self.sched)  # before the command: a crash must not forget it
        if await self._async_call(*call):
            if key.startswith("dev:"):
                self._house_switched[entity_id] = time.monotonic()
            return True
        records.pop(key, None)
        await self._store.async_save(self.sched)
        return False

    async def _async_hand_back(self, key: str) -> bool:
        """Put back what was switched; while the entity is away the record stays for later."""
        records = self._house_records()
        rec = records.get(key)
        if rec is None:
            return True
        entity_id = rec["entity"]
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return False
        domain = entity_id.split(".", 1)[0]
        if domain in ("number", "input_number"):
            ok = await self._async_call(domain, "set_value", {"entity_id": entity_id, "value": float(rec["prior"])})
        else:
            ok = await self._async_call("homeassistant", "turn_off", {"entity_id": entity_id})
        if ok:
            records.pop(key, None)
            if key.startswith("dev:"):
                self._house_went_off(entity_id)
            await self._store.async_save(self.sched)
        return ok

    def _taken_over(self, key: str) -> bool:
        """Someone else switched back what the Energy Center holds: it lets go of it."""
        rec = self._house_records().get(key)
        if rec is None or (dt_util.utcnow() - datetime.fromisoformat(rec["at"])).total_seconds() < SETTLE_HOUSE_S:
            return False
        state = self.hass.states.get(rec["entity"])
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return False
        if rec["entity"].split(".", 1)[0] in ("number", "input_number"):
            value = self._number(rec["entity"])
            return value is not None and value > max(0.0, float(state.attributes.get("min", 0)))
        return state.state == "off"

    async def async_house_release(self, why: str) -> bool:
        """Hand everything back (switched off, Home Assistant stops, integration removed)."""
        async with self._house_lock:
            done = True
            for key in list(self._house_records()):
                done = await self._async_hand_back(key) and done
            if not done:
                _LOGGER.warning("Could not hand back everything (%s): %s", why, list(self._house_records()))
            return done

    async def async_set_house(self, change: dict[str, Any]) -> None:
        """Turn the battery or device automation on or off."""
        if "battery" in change:
            for bat in self.batteries:
                if bat.store_id == change.get("bat", ""):
                    bat.bat_on = bool(change["battery"])
        if "devices" in change:
            self.sched["house_dev_on"] = bool(change["devices"])
        if "heat_pump" in change:
            self.sched["house_hp_on"] = bool(change["heat_pump"])
        # A choice of the user: what someone else had switched may be switched again.
        self._house_skip.clear()
        await self._store.async_save(self.sched)
        await self.async_house_tick()
        self.async_update_listeners()

    async def async_house_tick(self) -> None:
        if self.closing or self._house_done or self._house_lock.locked() or self.inputs is None:
            return
        async with self._house_lock:
            views = lambda: [b._house_view for b in self.batteries]  # noqa: E731
            before = (dict(self._house_records()), views(), self._hp_view)
            now = time.monotonic()
            await self._async_house_batteries(now)
            await self._async_house_devices(now)
            await self._async_heat_pump(now)
            self.count_day(now)
            for key in list(self._house_left):
                self._house_seen(key)
            if before != (self._house_records(), views(), self._hp_view):
                self.async_update_listeners()

    # ------------------------------------------------------------------ battery

    def _bat_part(self, bat: Any) -> float:
        """This home battery's part of all of them, by capacity: they share the sun and the house's need."""
        if len(self.batteries) < 2:
            return 1.0
        caps = {b.store_id: float(b.settings().get("battery_capacity") or 0) for b in self.batteries if b.conf.get(CONF_BATTERY_POWER)}
        total = sum(caps.values())
        return caps.get(bat.store_id, 0.0) / total if total > 0 else 1.0

    def _grid_charge_now(self, hold: bool = False, bat: Any = None) -> tuple[bool, list[dict[str, Any]], str | None]:
        """Whether to charge from the grid in this hour, the hours it is planned in, and with ``hold``
        when the battery keeps its charge now: the start of the dearer hours it keeps it for."""
        bat = bat or self
        c, settings, part = bat.conf, bat.settings(), self._bat_part(bat)
        hist = self._history[2] if self._history else None
        soc = bat.bat_reading()[1]
        cap = settings.get("battery_capacity")
        if not hist or not hist.get("tariff_dynamic") or soc is None or not cap:
            return False, [], None
        now = dt_util.utcnow()
        share, _ = self.cautious_share()
        ahead: list[HomeHour] = []
        times: list[str] = []
        load = None
        for h in hist.get("hours") or []:
            if h.get("kind") not in ("now", "forecast") or h.get("price") is None:
                continue
            start = datetime.fromisoformat(h["t"])
            snap = h.get("snapshot")
            if h["kind"] == "now":  # measured: the house without the car, the sun as it is
                i = self.data
                if i is None or i.house is None:
                    continue
                pv, load = i.pv_total or 0.0, max(0.0, i.house - (self.inputs.ev or 0.0))
            elif snap and snap.get("house") is not None:
                pv, load = (snap.get("pv_total") or 0.0) * share, snap["house"]
            else:
                continue
            frac = max(0.0, min(1.0, 1 - (now - start).total_seconds() / 3600))
            ahead.append(HomeHour(pv * part, load * part, h["price"], frac))
            times.append(h["t"])
        common = {
            "soc": soc, "capacity_kwh": float(cap),
            "reserve": float(settings.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE)),
            "efficiency": float(settings.get("battery_efficiency") or 90) / 100,
            "max_soc": min(float(c.get(CONF_BATTERY_CHARGE_MAX_SOC, 100)), float(settings.get(CONF_BATTERY_SOC_LIMIT) or 100)),
            "spread": float(c.get(CONF_BATTERY_SPREAD, DEFAULT_BATTERY_SPREAD_CT)) / 100,
        }
        add = [0.0] * len(ahead)
        held: list[bool] = []
        power = float(c.get(CONF_BATTERY_CHARGE_POWER, DEFAULT_BATTERY_CHARGE_POWER))
        if c.get(CONF_BATTERY_GRID_CHARGE) and hold:
            add, held = plan_charge_and_hold(ahead, charge_w=power, **common)
        elif c.get(CONF_BATTERY_GRID_CHARGE):
            add = plan_grid_charge(ahead, charge_w=power, **common)
        elif hold:
            held = plan_hold(ahead, add, **common)
        plan = [{"t": t, "wh": round(wh), "price": round(h.price, 4)} for t, h, wh in zip(times, ahead, add) if wh > 0]
        hour = now.replace(minute=0, second=0, microsecond=0)
        held_for = None
        if held and datetime.fromisoformat(times[0]) <= hour and held[0]:
            held_for = times[held.index(False)] if False in held else None
        # For the forecast: the hours it keeps the charge in, and what it charges from the grid.
        bat._bat_ahead = ({datetime.fromisoformat(t) for t, h in zip(times, held) if h},
                           {datetime.fromisoformat(p["t"]): float(p["wh"]) for p in plan})
        return any(datetime.fromisoformat(p["t"]) <= hour for p in plan), plan, held_for

    def bat_plan(self) -> tuple[set[datetime], dict[datetime, float]]:
        """The home battery automation's plan as the forecast runs the battery: the hours it keeps
        the charge in (its discharge lock) and what it charges from the grid per hour (W)."""
        return self._bat_plan_of(self)

    def _bat_plan_of(self, bat: Any) -> tuple[set[datetime], dict[datetime, float]]:
        return bat._bat_ahead if bat.bat_on and bat.house_battery_possible else (set(), {})

    def stores_ahead(self) -> dict[str, dict[str, Any]]:
        """What the forecast has to know of the further storages, by their id (see history.build_timeline)."""
        out: dict[str, dict[str, Any]] = {}
        for bat in self.batteries[1:]:
            hold, charge = self._bat_plan_of(bat)
            out[bat.store_id] = {"soc": bat.bat_reading()[1], "hold": hold, "charge": charge}
        for plant in self.plants[1:]:
            cell = plant.cell()
            out[plant.store_id] = {"soc": cell.soc if cell else None, "fc": plant._bank_fc, "first": plant.bank_first()}
        return out

    async def async_workdays(self, days: list[date]) -> dict[date, bool]:
        """Workday or not, per day: from the Workday sensor in the settings (holidays included), kept
        per day; else Monday to Friday. A day the sensor cannot tell counts by its weekday."""
        eid = self.conf.get(CONF_WORKDAY)
        if self._workdays_of != eid:
            self._workdays_of, self._workdays = eid, {}
        st = self.hass.states.get(eid) if eid else None
        out: dict[date, bool] = {}
        for day in days:
            if st is not None and day not in self._workdays:
                try:
                    async with asyncio.timeout(CALL_TIMEOUT_S):
                        resp = await self.hass.services.async_call(
                            "workday", "check_date", {"check_date": day}, target={"entity_id": eid},
                            blocking=True, return_response=True)
                    self._workdays[day] = bool(((resp or {}).get(eid) or {})["workday"])
                except Exception as err:  # noqa: BLE001 - then the weekday decides
                    _LOGGER.debug("Could not ask %s about %s: %s", eid, day, err)
                    st = None
            out[day] = self._workdays.get(day, day.weekday() < 5)
        return out

    def _charge_held(self, now: float, want: bool, on: bool, bat: Any) -> bool:
        """Grid charging with a minimum run and rest, so a kettle does not switch it every 30 s.

        It ends at once when the battery is full enough or the hour it was started in is over.
        """
        hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        if on != bat._charge_was:
            bat._charge_was, bat._charge_since, bat._charge_hour = on, now, hour
        since = bat._charge_since
        if want == on or since is None or now - since >= CHARGE_HOLD_S:
            return want
        if on:
            soc = bat.bat_reading()[1]
            top = min(float(bat.conf.get(CONF_BATTERY_CHARGE_MAX_SOC, 100)), float(bat.settings().get(CONF_BATTERY_SOC_LIMIT) or 100))
            return hour == bat._charge_hour and soc is not None and soc < top
        return False

    async def _async_house_batteries(self, now: float) -> None:
        """Every home battery in turn; what one starts to charge with is gone from the load limit's room for the next."""
        known = {_key(what, b) for b in self.batteries for what in ("lock", "charge")}
        for key in [k for k in self._house_records() if k.split(":", 1)[0] in ("lock", "charge") and k not in known]:
            await self._async_hand_back(key)  # of a battery that is no longer in the settings
        started = 0.0
        for bat in self.batteries:
            started += await self._async_house_battery(now, bat, started)

    async def _async_house_battery(self, now: float, bat: Any, started: float) -> float:
        """One home battery; returns the W it starts to charge with from the grid."""
        c = bat.conf
        records = self._house_records()
        on = bat.bat_on and bat.house_battery_possible
        k_lock, k_charge = _key("lock", bat), _key("charge", bat)
        lock_id, charge_id = c.get(CONF_BATTERY_LOCK), c.get(CONF_BATTERY_GRID_CHARGE)
        for key, entity_id in ((k_lock, lock_id), (k_charge, charge_id)):
            if self._taken_over(key):
                await self._async_let_go_of(key)
            elif key in records and (not on or records[key]["entity"] != entity_id):
                await self._async_hand_back(key)
        if not on:
            bat._house_view = None
            return 0.0
        inp, snap = self.inputs, self.data
        charge, plan, held_for = False, [], None
        hold = bool(lock_id and c.get(CONF_BATTERY_HOLD))
        if charge_id or hold:
            try:
                await self.async_history()
                charge, plan, held_for = self._grid_charge_now(hold, bat)
            except Exception:  # noqa: BLE001 - no plan: hand back, and go on with the devices
                _LOGGER.warning("Could not plan grid charging", exc_info=True)
                charge, plan, held_for = False, [], None
            if charge_id:
                charge = self._charge_held(now, charge, k_charge in records, bat)
            else:
                charge, plan = False, []
        limited = False
        if self.load_limited:
            room = self.load_room()
            power = float(c.get(CONF_BATTERY_CHARGE_POWER, DEFAULT_BATTERY_CHARGE_POWER))
            if k_charge in records:
                if room is None or room < 0:
                    bat._charge_rest = now + CHARGE_REST_S
                    limited, charge = charge, False
                elif now < bat._charge_rest:
                    charge = False
            elif charge and (room is None or room - started < power or now < bat._charge_rest):
                limited, charge = True, False
        # §14a: while the grid operator throttles, the battery takes nothing from the grid.
        throttled = charge and self.throttled
        if throttled:
            charge = False
        lock = False
        if lock_id and inp.ev is not None and snap is not None and snap.house is not None:
            sun_left = (snap.pv_total or 0.0) - max(0.0, snap.house - inp.ev)
            lock = lock_wanted(inp.ev, sun_left, bat.bat_reading()[1], self.sched.get("bat_help"))
        # Kept for the dear hours: once held, for the rest of the hour, so it does not flap within it.
        hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        if held_for is not None:
            bat._held = (hour, held_for)
        elif hold and bat._held[0] == hour and k_lock in records:
            held_for = bat._held[1]
        held = held_for is not None and not lock
        lock = lock or held
        if lock and not held:
            bat._house_lock_until = now + LOCK_HOLD_S
        elif k_lock in records and inp.ev is not None and now < bat._house_lock_until:
            lock = True
        drew = 0.0
        for key, entity_id, want in ((k_charge, charge_id, charge), (k_lock, lock_id, lock and not charge)):
            if not entity_id or key in self._house_skip:
                continue
            if want and key not in records:
                if await self._async_hold(key, entity_id) and key == k_charge:
                    drew = float(c.get(CONF_BATTERY_CHARGE_POWER, DEFAULT_BATTERY_CHARGE_POWER))
            elif not want and key in records:
                await self._async_hand_back(key)
        bat._house_view = {
            "charging": k_charge in records, "locked": k_lock in records, "plan": plan,
            "foreign": sorted(what for what in ("charge", "lock") if _key(what, bat) in self._house_skip), "limited": limited, "throttled": throttled,
            "held": held_for if held and k_lock in self._house_records() else None,
            "no_prices": bool(charge_id or hold) and not (self._history and self._history[2].get("tariff_dynamic")),
        }
        return drew

    # ------------------------------------------------------------------ devices

    def _device_conf(self, entity_id: str) -> dict[str, Any]:
        return (self.conf.get(CONF_SWITCH_DEVICES) or {}).get(entity_id) or {}

    def _device_draw(self, entity_id: str) -> float:
        """What a device takes: its own sensor, else what it is set to need."""
        x = self._device_conf(entity_id)
        watts = self._watts(x.get("sensor"))
        return watts if watts is not None else float(x.get("power") or 0)

    def _car_takes_none(self, now: float, wants: bool) -> bool:
        """The car had sun enough for a while and took nothing: the devices may have it."""
        inp = self.inputs
        # No reading of the car's power: not known that it takes nothing.
        if not wants or inp.ev is None or inp.ev >= IDLE_W:
            self._car_idle = self._car_passed = None
            return False
        if self._car_passed is not None:
            if now - self._car_passed < CAR_AGAIN_S:
                return True
            self._car_idle = self._car_passed = None
        exported = -(inp.grid or 0.0) - sum(max(0.0, w or 0.0) for w, _ in inp.homes())
        sun_enough = max(self.surplus_w or 0.0, exported) >= self.ev_min_pv_kw() * 1000
        if self._car_idle is None:
            if sun_enough:
                self._car_idle = now
            return False
        if not sun_enough:
            # A cloud: the wallbox rightly does not start the car, so that is no sign it takes none.
            self._car_idle = None
            return False
        delay = 60 * float(self.conf.get(CONF_EV_START_DELAY, DEFAULT_EV_START_DELAY))
        if now - self._car_idle < delay + CAR_IDLE_S:
            return False
        self._car_passed = now
        return True

    def _car_for_devices(self) -> Car:
        inp = self.inputs
        if not self.conf.get(CONF_EV_POWER) or inp is None:
            return Car()
        by_sun = self.mode_now() in ("pv", "minpv", "smart") and self.ev_connected() is not False
        target = self.ev_target()
        done = inp.ev_soc is not None and target is not None and inp.ev_soc >= target - 0.5
        limit = self._number(self.conf.get(CONF_EV_CAR_LIMIT))  # the car stops there on its own
        done = done or (inp.ev_soc is not None and limit is not None and inp.ev_soc >= limit - 1)
        done = done or self._car_takes_none(time.monotonic(), by_sun and not done)
        return Car(by_sun=by_sun, w=inp.ev or 0.0, wants=by_sun and not done and self.ev_connected() is not False,
                   min_w=self.ev_min_pv_kw() * 1000, max_w=self.ev_max_kw() * 1000)

    def _cars_for_devices(self) -> list[Car]:
        """Every wallbox's car, in their order; a wallbox the Energy Center does not drive counts as
        house load like any other."""
        return [b._car_for_devices() for b in self.boxes]

    async def _async_house_devices(self, now: float) -> None:
        ids: list[str] = self.conf.get(CONF_SWITCHED) or []
        records = self._house_records()
        on = bool(self.sched.get("house_dev_on"))
        for key in [k for k in records if k.startswith("dev:")]:
            eid = key[4:]
            if self._taken_over(key):
                await self._async_let_go_of(key)
            elif not on or eid not in ids or not self._device_conf(eid).get("power"):
                await self._async_hand_back(key)
        if not ids:
            return
        devices = self._switched_devices()
        snap = self.data
        if not on:
            self._house_want.clear()
            return
        # Over the load limit: everything the Energy Center switched on goes off, minimum run or not.
        if self.load_limited and ((room := self.load_room()) is None or room < 0):
            for d in [d for d in devices if d.on]:
                if await self._async_hand_back(f"dev:{d.key}"):
                    self._house_stepped = now
            self._house_want.clear()
            return
        if snap is None or self.inputs.grid is None:  # no meter: nothing is surplus
            want = {d.key: False for d in devices}
        else:
            want = allocate(-self.inputs.grid, snap.battery_discharge or 0.0, devices, self._cars_for_devices())
        for eid, wanted in want.items():
            if self._house_want.get(eid, (None, 0.0))[0] != wanted:
                self._house_want[eid] = (wanted, now)
        if now - self._house_stepped < DEVICE_STEP_S:
            return
        # Off before on; on by priority, off from the lowest.
        for d in [d for d in reversed(devices) if d.on and not want[d.key]] + [d for d in devices if not d.on and want[d.key]]:
            x = self._device_conf(d.key)
            since = now - self._house_want[d.key][1]
            last = self._house_switched.get(d.key)
            if d.on:
                on_for = now - last if last is not None else float("inf")
                if since < DEVICE_OFF_S or on_for < 60 * float(x.get("min_on", DEFAULT_DEVICE_MIN_ON)):
                    continue
                done = await self._async_hand_back(f"dev:{d.key}")
            else:
                off_for = now - last if last is not None else float("inf")
                if since < DEVICE_ON_S or off_for < 60 * float(x.get("min_off", DEFAULT_DEVICE_MIN_OFF)):
                    continue
                if self.load_limited and (self.load_room(1 if d.need_w <= ONE_PHASE_W else 3) or 0) < d.need_w:
                    continue
                done = await self._async_hold(f"dev:{d.key}", d.key)
            if done:
                self._house_stepped = now
                return

    def _switched_devices(self) -> list[Device]:
        """The switched devices the automation may switch, as the allocation sees them."""
        records = self._house_records()
        return [
            Device(key=e, need_w=float(self._device_conf(e).get("power") or 0), on=f"dev:{e}" in records,
                   draw_w=self._device_draw(e) if f"dev:{e}" in records else 0.0,
                   before_car=bool(self._device_conf(e).get("before_car")))
            for e in self.conf.get(CONF_SWITCHED) or [] if self._device_conf(e).get("power") and f"dev:{e}" not in self._house_skip
            # one that someone else switched on is theirs: already part of the house
            and (f"dev:{e}" in records or (s := self.hass.states.get(e)) is not None and s.state == "off")
        ]

    def plan_devices(self) -> list[dict[str, Any]]:
        """The switched devices the forecast lets run, in their order; none while the automation is off.
        Last the heat pump when it may be raised on the sun ("heat_pump"), as the live control lets it."""
        out = [{"id": e, "name": self.label_of(e), "need_w": float(x["power"]), "before_car": bool(x.get("before_car"))}
               for e in self.conf.get(CONF_SWITCHED) or []
               if (x := self._device_conf(e)).get("power") and f"dev:{e}" not in self._house_skip] \
            if self.house_devices_possible and self.sched.get("house_dev_on") else []
        c = self.conf
        if self.sched.get("house_hp_on") and c.get(CONF_HP_BOOST) and c.get(CONF_HP_SUN) and "hp:boost" not in self._house_skip:
            out.append({"id": "heat_pump", "name": "heat_pump", "need_w": self._hp_power(), "before_car": False})
        return out

    def _house_payload(self) -> dict[str, Any] | None:
        if not (self.any_house_battery or self.house_devices_possible or self.heat_pump_possible):
            return None
        records = self._house_records()
        out: dict[str, Any] = {}
        view = lambda b: {"on": b.bat_on, "can_lock": bool(b.conf.get(CONF_BATTERY_LOCK)),  # noqa: E731
                          "can_charge": bool(b.conf.get(CONF_BATTERY_GRID_CHARGE)), **(b._house_view or {})}
        if self.house_battery_possible:
            out["battery"] = view(self)
        if more := {b.store_id: view(b) for b in self.batteries[1:] if b.house_battery_possible}:
            out["batteries"] = more  # the further ones by their id
        if self.house_devices_possible:
            items = []
            for e in self.conf.get(CONF_SWITCHED) or []:
                x, state = self._device_conf(e), self.hass.states.get(e)
                items.append({
                    "id": e, "name": self.label_of(e), "need_w": x.get("power"), "before_car": bool(x.get("before_car")),
                    "on": state is not None and state.state == "on", "ours": f"dev:{e}" in records,
                    "foreign": f"dev:{e}" in self._house_skip,
                })
            out["devices"] = {"on": bool(self.sched.get("house_dev_on")), "items": items}
        if self.heat_pump_possible:
            out["heat_pump"] = self.heat_pump_view()
        return out

    def _house_init(self) -> None:
        """Memory only: what is shown and what is waiting."""
        self._house_lock = asyncio.Lock()
        self._house_view: dict[str, Any] | None = None
        self._house_want: dict[str, tuple[bool, float]] = {}
        self._house_switched: dict[str, float] = {}  # device -> when it was switched last (monotonic)
        self._house_left: set[str] = set()  # still held from before Home Assistant started, not looked at yet
        self._house_stepped = 0.0
        self._house_lock_until = 0.0
        self._held: tuple[datetime | None, str | None] = (None, None)  # the hour held, and what for
        self._bat_ahead: tuple[set[datetime], dict[datetime, float]] = (set(), {})
        self._workdays: dict[date, bool] = {}  # what the Workday sensor said, per day
        self._workdays_of: str | None = None
        self._charge_rest = 0.0
        self._charge_was = False  # grid charging ran at the last look, since when and in which hour
        self._charge_since: float | None = None
        self._charge_hour: datetime | None = None
        self._car_idle: float | None = None  # since then the car has sun enough and takes nothing
        self._car_passed: float | None = None  # since then its sun goes to the devices
        self._house_done = False  # handed back for good: Home Assistant stops
        self._hp_init()
