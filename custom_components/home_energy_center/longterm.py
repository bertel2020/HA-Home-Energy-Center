"""Years of the balance, with the months before Home Assistant's statistics taken from Zeitarchiv.

A month comes from one source only. From the month Home Assistant has in full its own statistics
count; what lies before is read from Zeitarchiv's energy dashboard, through the client of its
integration. Without Zeitarchiv the years are those of the statistics.
"""

from __future__ import annotations

import asyncio
import calendar
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
import logging
import re
import time
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import za_client
from .archive import ARCHIVE_DOMAIN
from .const import CONF_EV_ENERGY, CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_WALLBOXES, DOMAIN

_LOGGER = logging.getLogger(__name__)

SPEC_VERSION = 1  # of Zeitarchiv's answer
KEEP_S = 6 * 3600  # what was read; earlier months hardly ever change
RETRY_S = 20  # after a failure; doubles with every one in a row, up to RETRY_MAX_S
RETRY_MAX_S = 900
TIMEOUT_S = 70  # a year of months takes the app a while on a small machine
MAX_YEARS = 50
STORE_VERSION = 1
CLOSED_AFTER = (1, 8)  # a year counts as closed from 8 January on: its last hours have reached Zeitarchiv by then
OWN_KEEP_S = 3600  # where the own statistics begin can move when history is imported
CLOSED_KEEP_S = float("inf")  # a closed year is kept for good; "read Zeitarchiv anew" in the panel asks for it again
MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")

HELD = ("offline", "busy", "auth")  # no answer this time: what was read before still holds
SUMS = ("house_kwh", "grid_import_kwh", "grid_export_kwh", "pv_kwh", "battery_in_kwh", "battery_out_kwh")
GAP_SHARE = 0.9  # a month Home Assistant has less of than this (of its hours) is filled from Zeitarchiv
MONEY = ("import_cost_eur", "feed_in_eur", "net_cost_eur", "savings_eur")


def next_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def month_start(month: str) -> datetime:
    return datetime(int(month[:4]), int(month[5:]), 1, tzinfo=dt_util.get_default_time_zone())


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def archive_month(row: dict[str, Any], first_day: date | None, with_money: bool, ev: float | None = None,
                  ev_by: dict[str, float] | None = None) -> dict[str, Any] | None:
    """One month of Zeitarchiv's answer in the figures of the balance; None when it says nothing about the house.

    `ev` is what the wallboxes' own meters say of the month: part of the house, never more than it.
    `ev_by` the same per wallbox ("" the first), with several that all have their figure."""
    if not isinstance(row, dict):
        return None
    month, house = row.get("month"), _num(row.get("house"))
    if not isinstance(month, str) or not MONTH.fullmatch(month) or house is None or house <= 0:
        return None
    imp, exp, pv = (max(0.0, _num(row.get(k)) or 0.0) for k in ("import", "export", "pv"))
    bat_in, bat_out = (max(0.0, _num(row.get(k)) or 0.0) for k in ("battery_in", "battery_out"))
    cost, avoided, feed = (_num(row.get(k)) if with_money else None for k in ("import_cost", "avoided_cost", "feed_in"))
    if feed is None and exp < 0.05:
        feed = 0.0
    if avoided is None and pv < 0.05:
        avoided = 0.0
    # What the battery took from the grid is not the house's: the figures of a month cannot tell the hours
    # apart, so this follows the live balance on the sums: PV goes in first, what is left comes from the grid.
    pv_in = min(bat_in, max(0.0, pv - min(pv, exp)))
    grid_in = min(imp, bat_in - pv_in)
    own = max(0.0, house - (imp - grid_in))
    bat = min(bat_out, own)
    car = None if ev is None else min(max(0.0, ev), house)
    y, m = int(month[:4]), int(month[5:])
    days = calendar.monthrange(y, m)[1]
    if first_day and (first_day.year, first_day.month) == (y, m):
        days -= first_day.day - 1
    return {
        "k": month, "hours": days * 24, "own_kwh": own,
        "ev_kwh": car, **({"ev_by": {k: {"kwh": v} for k, v in ev_by.items()}} if ev_by and car is not None else {}), "house_kwh": house, "grid_import_kwh": imp, "grid_export_kwh": exp, "pv_kwh": pv,
        "battery_in_kwh": bat_in, "battery_out_kwh": bat_out,
        "import_cost_eur": cost, "feed_in_eur": feed,
        "net_cost_eur": None if cost is None or feed is None else cost - feed,
        "savings_eur": None if avoided is None or feed is None else avoided + feed,
        "bar": {"k": month, "sun": own - bat, "bat": bat, "grid": min(imp - grid_in, house), "exp": exp, "pv": pv, "house": house, "imp": imp,
                "bat_in": bat_in, "bat_out": bat_out, "ev": car or 0.0},
    }


def merge(own: dict[str, Any] | None, months: list[dict[str, Any]], fill: frozenset[str] = frozenset()) -> dict[str, Any] | None:
    """The totals of the own statistics with the months from Zeitarchiv in front.

    An amount one part has no price for is left out: half a sum would pass for the whole one.
    `fill` are the months among them that fill a gap of the own statistics, not stand in front of them."""
    if not months:
        return own
    lead = [m for m in months if m["k"] not in fill]
    parts = [*months, {**own, "own_kwh": own["house_kwh"] * (own["self_sufficiency"] or 0)}] if own else months
    total = {k: round(sum(p[k] for p in parts), 1) for k in SUMS}
    money = {k: None if any(p[k] is None for p in parts) else round(sum(p[k] for p in parts), 2) for k in MONEY}
    # What the priced parts add up to, and how many months have no price: that may be shown as "at least",
    # but only while the own statistics, if they are part of it, know their price.
    partial = {
        k: {"eur": round(sum(p[k] for p in parts if p[k] is not None), 2), "months": sum(1 for m in months if m[k] is None)}
        for k in MONEY if money[k] is None and (own is None or own[k] is not None) and any(m[k] is not None for m in months)
    }
    house, pv = total["house_kwh"], total["pv_kwh"]
    known = [m["ev_kwh"] for m in months if m.get("ev_kwh") is not None]
    missing = sorted(m["k"] for m in months if m.get("ev_kwh") is None)
    if known:
        ev = {"ev_kwh": round(((own or {}).get("ev_kwh") or 0.0) + sum(known), 1), "ev_cost_eur": None, "ev_ct_kwh": None,
              "dynamic": own.get("dynamic") if own and not lead else None, "ev_without": missing or None}
    else:
        ev = {k: own.get(k) if own and not lead else None for k in ("ev_kwh", "ev_cost_eur", "ev_ct_kwh", "dynamic")}
        ev["ev_without"] = sorted(m["k"] for m in months) if own and not lead else None
    return {
        **total, **money, "partial": partial,
        "hours": sum(p["hours"] for p in parts),
        # Only the own statistics know each PV system apart; the months from Zeitarchiv have the sum.
        "pv_by": own.get("pv_by") if own else None,
        # Each car: only when every month and the own statistics know them apart (Zeitarchiv with a meter per wallbox).
        **({"ev_by": _cars_merged(parts)} if (own is None or "ev_by" in own) and all("ev_by" in m for m in months) else {}),
        "battery_sign_suspect": bool(own and own.get("battery_sign_suspect")),  # of the own hours, the only ones it can be told of
        "price_est_hours": own["price_est_hours"] if own else 0,
        "price_flat": own.get("price_flat") if own else None,
        # Hours of the own statistics that took a power where a counter is set up; the months from Zeitarchiv have none.
        **({"from_power_hours": own["from_power_hours"]} if own and "from_power_hours" in own else {}),
        **({"guard_hours": own["guard_hours"]} if own and own.get("guard_hours") else {}),
        **({"source": own["source"]} if own and "source" in own else {}),
        "self_sufficiency": round(min(1.0, sum(p["own_kwh"] for p in parts) / house), 3) if house > 0 else None,
        "self_consumption": round(max(0.0, pv - total["grid_export_kwh"]) / pv, 3) if pv > 0 else None,
        # The car is part of the house. Zeitarchiv tells it only for the meter given to it (`ev_energy`): the months it has no
        # figure for are named in `ev_without`, and the sum is "at least" then. Its cost is of the own hours only, so it
        # stays with them: where months bring their own car figure, or stand in front, there is no cost of the car.
        # Months that only fill a gap leave the own figures: the car's cost and the comparison of the tariffs are of the
        # hours the own statistics have.
        **ev,
        "series": sorted([{k: v if k == "k" else round(v, 2) for k, v in m["bar"].items()} for m in months] + ((own or {}).get("series") or []), key=lambda s: s["k"]),
        # from/to are the months in front of the own statistics; those that fill a gap are named apart.
        "archive": {"from": (lead or months)[0]["k"], "to": (lead or months)[-1]["k"], "all": own is None, "keys": [m["k"] for m in months],
                    "fill": [m["k"] for m in months if m["k"] in fill]},
    }


def _cars_merged(parts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The cars' kWh of all parts; own power and cost only the own statistics have, so they go with their part alone."""
    out: dict[str, dict[str, Any]] = {}
    for p in parts:
        for k, c in (p.get("ev_by") or {}).items():
            out.setdefault(k, {"kwh": 0.0, "sun": None, "cost_eur": None})["kwh"] += c.get("kwh") or 0.0
    for c in out.values():
        c["kwh"] = round(c["kwh"], 1)
    return out


def compatible(got: Any) -> bool:
    """Whether an answer is of a version this can read: that of its own, or a later one that only adds to it."""
    version = got.get("spec_version") if isinstance(got, dict) else None
    return isinstance(version, int) and not isinstance(version, bool) and version >= SPEC_VERSION


def shaped(row: Any) -> bool:
    """A row with what a month needs at least."""
    return isinstance(row, dict) and isinstance(row.get("month"), str) and _num(row.get("house")) is not None


def closed(year: int, now: datetime) -> bool:
    """Whether a year is over for good; only then is what Zeitarchiv said about it worth keeping."""
    return now >= datetime(year + 1, *CLOSED_AFTER, tzinfo=now.tzinfo)


def year_kept(years: dict[str, Any], year: int) -> bool:
    """Whether the answer for a year is among those kept: the car's figures are kept with it."""
    return isinstance(years.get(str(year)), dict) and "got" in years[str(year)]


def same_zone(a: str, b: str, now: datetime) -> bool:
    """Whether two zones cut the months at the same instants (the last three years), whatever they are called."""
    if a == b:
        return True
    try:
        za, zb = ZoneInfo(a), ZoneInfo(b)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    starts = (datetime(y, m, 1) for y in range(now.year - 2, now.year + 1) for m in range(1, 13))
    return all(d.replace(tzinfo=za).utcoffset() == d.replace(tzinfo=zb).utcoffset() for d in starts)


class Archive:
    """The months Zeitarchiv has before a given one, kept for some hours."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.months: dict[str, dict[str, Any]] = {}
        self._seen_entry: str | None = None  # the entry the read in progress asked
        self._read_entry: str | None = None  # the entry the months held were read from
        self.waits: Sequence[float] = za_client.RETRY_WAITS_S  # after a 429, as for the counters
        self.sleep: Callable[[float], Any] = asyncio.sleep
        self.first_day: date | None = None
        self.state = "none"
        self.fails = 0  # in a row, for the pause before asking again
        self.error: str | None = None  # what went wrong at the last read: the kind of error only
        self.partial = False  # an older year failed: what was read counts, asked again soon
        self.version = 0
        self.zone: str | None = None  # Zeitarchiv's time zone when it differs from ours: then the month limits differ
        self._zone_seen: str | None = None
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.zeitarchiv_years")
        self._saved: dict[str, Any] | None = None  # {"entry": id, "years": {"2024": {"at": ts, "got": answer}}}
        self._skip_saved = False
        self._retry_asked = False  # retry() came in while a read was running
        self._until: str | None = None
        self._ev: str | None = None  # the wallbox meter the months were read with
        self._za: str | None = None  # the Zeitarchiv entry they were read from (None: the first one loaded)
        self.ev_error: str | None = None  # why the car's figures are missing: the kind of error only
        self._ev_retry = False  # the car's months could not be had for now, which is worth asking again for soon
        self.ev_months = 0
        self._at = 0.0
        self._lock = asyncio.Lock()
        self._unloaded = False  # the last read found Zeitarchiv not loaded (yet)

    def _fresh(self, until: str, ev: str | None, za: str | None) -> bool:
        if self._unloaded and self._entry_state(za) == "ok":
            return False  # it was only not loaded yet (a restart): now it is, ask at once, not after the pause
        wait = KEEP_S if self.state == "ok" and not self.partial else min(RETRY_S * 2 ** max(0, self.fails - 1), RETRY_MAX_S)
        return self._until == until and self._ev == ev and self._za == za and time.monotonic() - self._at < wait

    def info(self) -> dict[str, Any]:
        """For a bug report: how the last read went, and what is held. Nothing of the connection itself."""
        keys = sorted(self.months)
        kept = (self._saved or {}).get("years") or {}
        return {
            "state": self.state, "partial": self.partial, "failures_in_a_row": self.fails, "last_error": self.error,
            "asked_until": self._until, "car": {"asked": bool(self._ev), "months": self.ev_months, "last_error": self.ev_error},
            "first_day": self.first_day.isoformat() if self.first_day else None,
            "months": {"count": len(keys), "from": keys[0] if keys else None, "to": keys[-1] if keys else None},
            "other_time_zone": self.zone, "kept_years": sorted(kept),
            "read_seconds_ago": round(time.monotonic() - self._at) if self._until and self._at > 0 else None,
        }

    def retry(self, force: bool = False) -> None:
        """Ask again at the next load, unless all went well: the person pressed retry. `force`: also then, and not from what was kept."""
        if force or self.state != "ok" or self.partial:
            self._at = float("-inf")
            self._skip_saved = True  # what was kept may be the reason it went wrong
            self._retry_asked = True

    async def async_load(self, until: str, floor: str | None = None, ev: str | None = None, za: str | None = None) -> None:
        """Read the months before `until` ("2024-09"), that one included (Home Assistant may have it only in part).

        state: none (no Zeitarchiv), offline (not running or no answer), busy (it is working on another
        request), auth (it turned the token down), outdated (cannot be asked yet or answers in a way
        not known), setup (its energy dashboard is not set up), ok.
        `floor` is the first month the own statistics have: years after its year are gaps, and when one of them
        cannot be read the years up to it are still given (partial).
        `ev` is the wallbox's energy meter: its months are asked for too, where Zeitarchiv can tell them.
        `za` is the id of the Zeitarchiv entry to read from; None takes the first one that is loaded."""
        if self._entry_state(za) == "none":
            self.months, self.first_day, self.state, self.partial, self._until = {}, None, "none", False, None
            return
        async with self._lock:
            if self._fresh(until, ev, za):
                return
            if self._saved is None:
                self._saved = await self._store.async_load() or {}
            self._retry_asked = False
            if ev != self._ev or za != self._za:
                self.version += 1  # what was worked out with the other meter or the other entry is void
            self._seen_entry = None
            months, first_day, state = await self._async_read(until, floor, ev, za)
            # What an earlier read had holds only for the same meter and the same entry; "the first loaded" may be another one now.
            same = (self._until == until and ev == self._ev and za == self._za
                    and (self._seen_entry is None or self._read_entry is None or self._seen_entry == self._read_entry))
            # A retry that came in during the read still counts: the next load asks again, and not from what was kept.
            self._skip_saved = self._retry_asked
            zone = self._zone_seen if state in ("ok", "partial") and self._zone_seen else None
            if zone:
                await dt_util.async_get_time_zone(zone)  # reads the zone file off the event loop: ZoneInfo then has it cached
            zone = zone if zone and not same_zone(zone, dt_util.get_default_time_zone().key, dt_util.now()) else None
            if zone != self.zone:
                self.zone = zone
                self.version += 1
            partial = state == "partial" or (state == "ok" and self._ev_retry)
            if partial:
                state = "ok"
                if same:
                    months = {**self.months, **months}  # what an earlier read had of the older years stays
            self.fails = 0 if state == "ok" and not partial else self.fails + 1
            if state == "ok" and not partial:
                self.error = None
            if state in HELD and self.months and same:
                state = "ok"  # what was read before still holds
            else:
                if months != self.months:
                    self.version += 1
                self.months, self.first_day = months, first_day
            self.state, self.partial, self._until, self._at = state, partial and state == "ok", until, time.monotonic()
            self._ev, self._za = ev, za
            self._read_entry = self._seen_entry or (self._read_entry if same else None)
            if self._retry_asked:
                self._at = float("-inf")

    def _entry_state(self, za: str | None = None) -> str:
        entries = [e for e in self.hass.config_entries.async_entries(ARCHIVE_DOMAIN) if not e.disabled_by]
        if not entries:
            return "none"
        if za is not None:
            entries = [e for e in entries if e.entry_id == za]  # the one chosen may be gone: it is not running then
        return "ok" if any(e.state is ConfigEntryState.LOADED for e in entries) else "offline"

    async def _async_ev(self, found: za_client.Found, entity: str, year: int, years: dict[str, Any], now: datetime,
                        slot: str = "ev") -> dict[str, float] | None:
        """What the wallbox's meter says of the months of a year; None when Zeitarchiv cannot tell.

        Whatever goes wrong here costs the car only: the balance goes on with the months it has."""
        kept = (years.get(str(year)) or {}).get(slot)
        if kept and kept.get("entity") == entity and isinstance(kept.get("months"), dict) and not self._skip_saved and closed(year, now) \
                and time.time() - kept.get("at", 0) < CLOSED_KEEP_S:
            return kept["months"]
        try:
            # Through the client's lock, which the balance's counters share; a busy app is not asked again here.
            got = await za_client.async_energy(self.hass, found, [entity], "month", f"{year}-01", f"{year + 1}-01", waits=(), timeout=TIMEOUT_S)
        except Exception as err:  # noqa: BLE001 - its error classes are its own
            _LOGGER.debug("Zeitarchiv gave no car for %s: %s", year, err)
            status = getattr(err, "status", None)
            # Busy, not ready or too slow is for a moment: the next load asks again soon (as with a year that failed).
            self._ev_retry = self._ev_retry or status in (409, 429) or isinstance(err, TimeoutError)
            self.ev_error = "unsupported" if getattr(err, "route_missing", False) else f"{type(err).__name__} {status}" if status else type(err).__name__
            return None
        entities = got.get("entities") if isinstance(got, dict) else None
        one = entities.get(entity) if isinstance(entities, dict) else None
        if not compatible(got) or not isinstance(one, dict):
            self.ev_error = "outdated"
            return None
        if one.get("status") != "ok":
            self.ev_error = f"status {one.get('status')}"  # not archived, not a counter: nothing of it can be said
            return None
        labels, values = got.get("buckets"), one.get("values")
        months = {label: v for label, value in zip(labels, values) if isinstance(label, str) and MONTH.fullmatch(label)
                  and (v := _num(value)) is not None} if isinstance(labels, list) and isinstance(values, list) else {}
        if closed(year, now) and year_kept(years, year):
            years[str(year)][slot] = {"entity": entity, "at": time.time(), "months": months}
            self._store.async_delay_save(lambda: self._saved, 5)
        return months

    async def _async_read(self, until: str, floor: str | None = None, ev: str | tuple[tuple[str, str], ...] | None = None,
                          za: str | None = None) -> tuple[dict[str, dict[str, Any]], date | None, str]:
        loaded = self.hass.config_entries.async_loaded_entries(ARCHIVE_DOMAIN)
        self._unloaded = not loaded or (za is not None and not any(e.entry_id == za for e in loaded))
        if self._unloaded:
            return {}, None, "offline"
        found = za_client.find(self.hass, "get_energy_months", za)
        if found is None:
            return {}, None, "outdated"
        entry, ask = found.entry, za_client.with_caller(found.client.get_energy_months)
        self._seen_entry = entry.entry_id
        meters = (("", ev),) if isinstance(ev, str) else tuple(ev or ())  # (wallbox, its meter); a name alone is the first one
        ask_ev = found.energy if ev else None
        self.ev_error = None if not ev or ask_ev else "unsupported"
        self.ev_months = 0
        self._ev_retry = False
        ev_off = not ask_ev
        saved = self._saved if self._saved is not None else {}
        if saved.get("entry") != entry.entry_id or saved.get("spec") != SPEC_VERSION:
            saved = self._saved = {"entry": entry.entry_id, "spec": SPEC_VERSION, "years": {}}  # kept answers are another one's
        years: dict[str, Any] = saved.setdefault("years", {})
        now = dt_util.now()
        self._zone_seen = None
        months: dict[str, dict[str, Any]] = {}
        first_day: date | None = None
        newer_failed = False
        fresh_first: date | None = None  # what a fresh answer says: a kept year may be of a time the archive reached less far back
        year = int(until[:4])
        try:
            while True:
                kept = years.get(str(year))
                kept_first = dt_util.parse_date(str((kept or {}).get("got", {}).get("first_day"))) if kept else None
                # The archive now reaches further back than when the year was kept: that year may lack months.
                older = fresh_first is not None and kept_first is not None and fresh_first < kept_first
                if kept and not older and not self._skip_saved and closed(year, now) and time.time() - kept.get("at", 0) < CLOSED_KEEP_S:
                    got = kept["got"]
                else:
                    try:
                        got = await za_client.async_call(self.hass, found, ask, year, waits=self.waits, sleep=self.sleep, timeout=TIMEOUT_S)
                    except Exception as err:  # noqa: BLE001
                        # A year newer than the months before Home Assistant (a gap in it) must not cost these
                        # months, which may be kept: go on with the older ones and ask for the gap again soon.
                        status = getattr(err, "status", None)
                        if not floor or year <= int(floor[:4]) or status in (409, 429) or getattr(err, "route_missing", False) \
                                or "ZeitarchivAuthError" in {c.__name__ for c in type(err).__mro__}:
                            raise
                        _LOGGER.debug("Zeitarchiv gave no gap year %s: %s", year, err)
                        self.error = f"{type(err).__name__} {status}" if status else type(err).__name__
                        newer_failed = True
                        year -= 1
                        continue
                    if not compatible(got):
                        return {}, None, "outdated"
                    fresh_first = fresh_first or dt_util.parse_date(str(got.get("first_day")))
                    if closed(year, now) and got.get("months"):
                        years[str(year)] = {"at": time.time(), "got": got}
                        self._store.async_delay_save(lambda: self._saved, 5)
                zone = got.get("tz")
                self._zone_seen = self._zone_seen or (zone if isinstance(zone, str) else None)
                first_day = fresh_first or dt_util.parse_date(str(got.get("first_day")))
                money = got.get("currency") in (None, self.hass.config.currency)
                rows = got.get("months") or []
                if rows and not any(shaped(r) for r in rows):
                    return {}, None, "outdated"  # rows in a form this does not know
                cars: dict[str, dict[str, float]] = {}  # wallbox -> month -> kWh
                for box, meter in meters:
                    if ev_off or not rows:
                        break
                    got_car = await self._async_ev(found, meter, year, years, now, f"ev~{box}" if box else "ev")
                    ev_off = self.ev_error == "unsupported"  # the app does not know the route: no need to ask for older years
                    if got_car is not None:
                        cars[box] = got_car
                for row in rows:
                    k = row.get("month") if isinstance(row, dict) else None
                    known = {box: v for box, by in cars.items() if (v := by.get(k)) is not None}
                    try:
                        m = archive_month(row, first_day, money, sum(known.values()) if known else None,
                                          known if len(meters) > 1 and len(known) == len(meters) else None)
                    except (ValueError, TypeError, ArithmeticError):  # one odd row is not the whole answer
                        continue
                    if m and m["k"] <= until:
                        months[m["k"]] = m
                        self.ev_months += m["ev_kwh"] is not None
                if first_day is None or year <= max(first_day.year, int(until[:4]) - MAX_YEARS):
                    return dict(sorted(months.items())), first_day, "partial" if newer_failed else "ok"
                year -= 1
        except Exception as err:  # noqa: BLE001 - its error classes are its own; the balance has to go on without it
            _LOGGER.debug("Zeitarchiv gave no months: %s", err)
            status = getattr(err, "status", None)
            self.error = f"{type(err).__name__} {status}" if status else type(err).__name__
            if status == 409:
                return {}, None, "setup"
            if status == 429 and not months:
                return {}, None, "busy"
            if "ZeitarchivAuthError" in {c.__name__ for c in type(err).__mro__} and not months:
                return {}, None, "auth"
            if months and year < int(until[:4]) and not getattr(err, "route_missing", False):
                return dict(sorted(months.items())), first_day, "partial"  # the newer years were read
            return {}, None, "outdated" if getattr(err, "route_missing", False) else "offline"


def ev_meters(conf: dict[str, Any]) -> str | tuple[tuple[str, str], ...] | None:
    """The wallboxes' energy meters to ask Zeitarchiv for: the first one's alone as before,
    with further ones that have a meter (wallbox, meter) for each."""
    meters = ((("", conf[CONF_EV_ENERGY]),) if conf.get(CONF_EV_ENERGY) else ()) + tuple(
        (b["id"], b[CONF_EV_ENERGY]) for b in conf.get(CONF_WALLBOXES) or [] if b.get(CONF_EV_ENERGY))
    if not meters:
        return None
    return meters[0][1] if len(meters) == 1 and not meters[0][0] else meters


def _grid_meters(conf: dict[str, Any]) -> tuple[str, ...]:
    """Both grid counters, or none: one alone cannot tell the house."""
    pair = (conf.get(CONF_GRID_IMPORT_ENERGY), conf.get(CONF_GRID_EXPORT_ENERGY))
    return pair if all(pair) else ()  # type: ignore[return-value]


async def async_own_starts(hass: HomeAssistant, conf: dict[str, Any], start: datetime, end: datetime | None, period: str) -> set[float]:
    """The starts of the hours (or months) Home Assistant's statistics can tell the house for.

    One counts when the grid's or the house's power has a mean there, or when both grid counters have a change."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    ids, meters = {conf.get(CONF_GRID_POWER), conf.get(CONF_HOUSE_POWER)} - {None}, _grid_meters(conf)
    starts: set[float] = set()
    if ids:
        rows = await get_instance(hass).async_add_executor_job(statistics_during_period, hass, start, end, ids, period, None, {"mean"})
        starts = {r["start"] for items in rows.values() for r in items if r.get("mean") is not None}
    if meters:
        rows = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, start, end, set(meters), period, {"energy": "kWh"}, {"change"})
        counted = [{r["start"] for r in rows.get(m, []) if r.get("change") is not None} for m in meters]
        starts |= set.intersection(*counted)
    return starts


def has_sources(conf: dict[str, Any]) -> bool:
    """Whether there is anything the house can be told from: a power of the grid or the house, or both grid counters."""
    return bool({conf.get(CONF_GRID_POWER), conf.get(CONF_HOUSE_POWER)} - {None} or _grid_meters(conf))


async def async_first_hour(hass: HomeAssistant, conf: dict[str, Any], month: str) -> datetime | None:
    """The first hour the house can be worked out for, in its first month."""
    starts = await async_own_starts(hass, conf, month_start(month), month_start(next_month(month)), "hour")
    return dt_util.as_local(dt_util.utc_from_timestamp(min(starts))) if starts else None


async def async_gap_months(hass: HomeAssistant, conf: dict[str, Any], first_month: str, first: date | None, this_month: str) -> list[str]:
    """The months from the first one up to the running one that Home Assistant has too few hours of.

    The hours count, as the balance does: a day with one hour of data is no day. Either source (grid or house
    power, or both grid counters) gives an hour."""
    if not has_sources(conf) or first_month >= this_month:
        return []
    starts = await async_own_starts(hass, conf, month_start(first_month), month_start(this_month), "hour")
    hours = Counter(dt_util.as_local(dt_util.utc_from_timestamp(t)).strftime("%Y-%m") for t in starts)
    gaps, month = [], first_month
    while month < this_month:
        y, m = int(month[:4]), int(month[5:])
        length = calendar.monthrange(y, m)[1]
        if first and (first.year, first.month) == (y, m):
            length -= first.day - 1
        if hours[month] < GAP_SHARE * length * 24:
            gaps.append(month)
        month = next_month(month)
    return gaps


class View:
    """What one balance is worked out with: the state when it was prepared, which later reads do not touch.

    The balance awaits the recorder many times over; with the live state a read meanwhile could move the
    month where the sources part, and the result would be of two states at once."""

    def __init__(self, cut: str, own_first: date | None, months: dict[str, dict[str, Any]], first_day: date | None,
                 state: str, version: int, zone: str | None, fill: frozenset[str] = frozenset(), partial: bool = False) -> None:
        self.cut = cut  # the first month that counts from the own statistics
        self.fill = fill  # months from it on that Home Assistant has too little of and Zeitarchiv gives
        self.own_first = own_first
        self.held = months
        self.archive = SimpleNamespace(state=state, zone=zone, first_day=first_day, partial=partial)
        self.version = version

    @property
    def key(self) -> tuple[str, str, int, tuple[str, ...]]:
        """Changes when Zeitarchiv answers differently: what was worked out with the old answer is then void."""
        return (self.cut, self.archive.state, self.version, tuple(sorted(self.fill)))

    def months(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """Zeitarchiv's months from start up to end that the own statistics do not have."""
        last = end.strftime("%Y-%m")
        # An end inside a month takes that month along; one right at its start does not.
        a, z = start.strftime("%Y-%m"), last if end == month_start(last) else next_month(last)
        return [m for k, m in self.held.items() if a <= k < z and (k < self.cut or k in self.fill)]

    @property
    def first(self) -> date | None:
        """The first day with data, from either source."""
        days = [d for d in (self.own_first, self.archive.first_day if self.held else None) if d]
        return min(days) if days else None


class LongTerm:
    """Where the own statistics begin and what Zeitarchiv has before."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.archive = Archive(hass)
        self.view: View | None = None  # the last one prepared, for the report
        self._own: tuple[Any, float, datetime | None, list[str], str | None] | None = None  # (key, when read, first hour, gaps, first month)

    async def async_prepare(self, conf: dict[str, Any], first_month: str | None, source: Any = None) -> View:
        """Ask Zeitarchiv and settle from which month on the own statistics count.

        With the balance's counters from Zeitarchiv (`source`, see source.Source) and a counter for every part
        of the house there, the hours begin where Zeitarchiv's counters do, when that is earlier than Home
        Assistant: the dashboard's months then only stand in front of them, and only months both lack are gaps."""
        this_month = dt_util.now().strftime("%Y-%m")
        ids = (conf.get(CONF_GRID_POWER), conf.get(CONF_HOUSE_POWER), *_grid_meters(conf))
        counted = bool(source is not None and source.chosen(conf) and source.whole(conf))
        key = (first_month, ids, this_month, counted)
        if not self._own or self._own[0] != key or time.monotonic() - self._own[1] > OWN_KEEP_S:
            reach = await source.async_reach(conf) if counted else None
            start = first_month
            if reach is not None and (start is None or reach.strftime("%Y-%m") < start):
                start = reach.strftime("%Y-%m")
            hour = await async_first_hour(self.hass, conf, start) if start and start == first_month else reach
            gaps = await async_gap_months(self.hass, conf, start, hour.date() if hour else None, this_month) if start else []
            if start != first_month and gaps:
                # Before Home Assistant every month is its gap: only those Zeitarchiv's counters lack too.
                lacking = await source.async_gap_months(conf, start, this_month)
                gaps = [k for k in gaps if lacking is None or k in lacking]
            self._own = (key, time.monotonic(), hour, gaps, start)
        first, gaps, first_month = self._own[2], self._own[3], self._own[4]
        until = first_month or this_month
        await self.archive.async_load(max([until, *gaps]), first_month, ev_meters(conf), za_client.chosen(conf))
        # From here without a wait: what is read from the archive belongs together.
        archive, cut = self.archive, until
        if first and first - month_start(until) >= timedelta(days=1):
            # Begun in the middle of the month: Zeitarchiv has that month if it began earlier.
            day = archive.first_day
            if until in archive.months and day and day < first.date():
                cut = next_month(until)
        elif not first_month and until in archive.months:
            cut = next_month(until)
        fill = frozenset(k for k in gaps if k >= cut and k in archive.months)
        self.view = View(cut, first.date() if first else None, archive.months, archive.first_day, archive.state, archive.version, archive.zone, fill, archive.partial)
        return self.view

    def info(self) -> dict[str, Any]:
        view = self.view
        return {"cut": view.cut if view else None, "filled_months": sorted(view.fill) if view else [], "own_first_day": view.own_first.isoformat() if view and view.own_first else None,
                "archive": self.archive.info()}
