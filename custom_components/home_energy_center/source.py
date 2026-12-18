"""Where the balance's counters come from: Zeitarchiv where it is chosen and has them in full, else Home Assistant.

Per hour the balance takes a counter's kWh from one source only. With the setting "zeitarchiv" the
counters of the house's core (both grid counters, every PV counter, each storage's pair) come from
Zeitarchiv's ``GET /api/energy`` for a whole month at a time (a month not over is then only topped up from
where its counters were complete), when every one of them is known to it,
covers the month and has about as many hours as Home Assistant; else the month comes from Home
Assistant's statistics. The car's counter is decided on its own, the devices' counters stay with
Home Assistant. The power is never asked of Zeitarchiv: it only stands in where a counter has no hour.

The answer's hours after ``complete_until`` are placeholders (0.0): they come from Home Assistant.
A ``null`` hour in Zeitarchiv is not the missing row of Home Assistant: a run of them that ends in
an hour with nothing counted (below 1 Wh) is a counter that stood still, and those hours count 0;
otherwise the hour after them is a catch-up, judged as Home Assistant's (see history._meter_hours).
"""

from __future__ import annotations

import asyncio
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, tzinfo
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import za_client
from .archive import ARCHIVE_DOMAIN
from .const import CONF_BALANCE_SOURCE, CONF_BATTERY_POWER, CONF_HOUSE_POWER, CONF_GRID_POWER, CONF_PV_EXTRAS, DOMAIN
from .history import GRID_ROLES, HOUR, Role, _meter_roles
from .roles import all_pv, bank_power

_LOGGER = logging.getLogger(__name__)

SPEC_VERSION = 1  # of /api/energy's answer
CORE_ROLES = frozenset({*GRID_ROLES, "battery_charge", "battery_discharge", "balcony_charge", "balcony_discharge", "pv"})
ZERO_KWH = 0.001  # a catch-up below this after null hours: the counter stood still
GAP_SHARE = 0.9  # of a month's hours the grid counters need in Zeitarchiv
HA_SLACK_H = 24  # and no more than this fewer than Home Assistant has
MAX_ENTITIES, MAX_BUCKETS, MAX_CELLS = 16, 9000, 20000  # the app's limits per request
MIN_REACH = datetime(2013, 1, 1).timestamp()  # Home Assistant's first release: a counter said to begin before is no true date (and a day request over decades would pass the app's limit)
BUDGET_S = 20.0  # what one balance waits for Zeitarchiv; the rest is read on in the background
_UNTIL: ContextVar[float | None] = ContextVar("zeitarchiv_wait_until", default=None)


@contextmanager
def within_budget(seconds: float) -> Iterator[None]:
    """One request of the panel (the years, a period and its year before) waits for Zeitarchiv this long in all,
    not once per month or year: what is not there by then is read on in the background."""
    token = _UNTIL.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _UNTIL.reset(token)
RECENT_S = 600  # a month that is not over is read again after this
# A month that is not over is then asked only from a little before where Zeitarchiv had all its counters (the
# lowest complete_until), not whole: the hours a late write can still change. Whole again after FULL_S, so that a
# change further back (an import, a correction) comes in too, and at once when Zeitarchiv counts by another rule.
TOP_UP_OVERLAP_H = 3
FULL_S = 6 * 3600
CLOSED_AFTER = timedelta(days=2)  # a month this long over is kept for good
CLOSED_KEEP_S = float("inf")  # a closed month is kept for good; "read Zeitarchiv anew" in the panel asks for it again
RETRY_S, RETRY_MAX_S = 20, 900  # after a failure; doubles with every one in a row
STORE_VERSION = 1
FAILED = ("offline", "busy", "auth", "outdated", "setup")

Rows = dict[str, list[dict[str, Any]]]


# ---------------------------------------------------------------- pure parts


def _hour(t: datetime) -> datetime:
    return t.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)


def _epoch(t: datetime) -> int:
    return int(t.timestamp())


def months_of(start: datetime, end: datetime, tz: tzinfo) -> list[tuple[str, datetime, datetime]]:
    """The local months that [start, end) touches, whole, as (key, first hour, end) in UTC on full hours."""
    local = start.astimezone(tz)
    first = datetime(local.year, local.month, 1, tzinfo=tz)
    out = []
    while first < end:
        nxt = datetime(first.year + first.month // 12, first.month % 12 + 1, 1, tzinfo=tz)
        out.append((first.strftime("%Y-%m"), _hour(first), _hour(nxt)))
        first = nxt
    return out


def plan_chunks(meters: Sequence[str], months: Sequence[tuple[str, datetime, datetime]]) -> list[tuple[list[str], int, int, list[str]]]:
    """Requests for the months (consecutive ones together) within the app's limits: (meters, from, to, month keys).

    Each starts an hour before its first month, so that month's first hour has one before it."""
    out: list[tuple[list[str], int, int, list[str]]] = []
    ordered = sorted(months, key=lambda m: m[1])
    for i in range(0, len(meters), MAX_ENTITIES):
        batch = list(meters[i:i + MAX_ENTITIES])
        run: list[tuple[str, datetime, datetime]] = []

        def flush() -> None:
            out.append((batch, _epoch(run[0][1] - HOUR), _epoch(run[-1][2]), [k for k, _, _ in run]))

        for m in ordered:
            if run:
                hours = int((m[2] - run[0][1]) / HOUR) + 1
                if m[1] != run[-1][2] or hours > MAX_BUCKETS or hours * len(batch) > MAX_CELLS:
                    flush()
                    run = []
            run.append(m)
        if run:
            flush()
    return out


def plan_top_ups(meters: Sequence[str], months: Sequence[tuple[str, int, int]]) -> list[tuple[list[str], int, int, list[str]]]:
    """Requests for the months not over that are only topped up: (meters, from, to, [month key]), one month each."""
    return [(list(meters[i:i + MAX_ENTITIES]), a, b, [k]) for k, a, b in months for i in range(0, len(meters), MAX_ENTITIES)]


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _label(v: Any) -> int | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    if isinstance(v, str) and v.isdigit():
        return int(v)
    return None


META = ("status", "covered_from", "complete_until", "gaps_known_since", "rule", "rollup_current")


def parse_answer(answer: Any, meters: Sequence[str], months: Sequence[tuple[str, datetime, datetime]]) -> dict[str, dict[str, Any]]:
    """One answer of /api/energy as {month: {meter: {"values": {epoch: kWh | None}, "lead": ..., "meta": {...}}}}.

    "lead" is the hour before the first month (only there). Raises ValueError for an answer of a form not known."""
    if not isinstance(answer, dict) or not isinstance(v := answer.get("spec_version"), int) or isinstance(v, bool) or v < SPEC_VERSION:
        raise ValueError("outdated")
    labels, entities = answer.get("buckets"), answer.get("entities")
    if not isinstance(labels, list) or not isinstance(entities, dict):
        raise ValueError("outdated")
    epochs = [_label(x) for x in labels]
    ordered = sorted(months, key=lambda m: m[1])
    out: dict[str, dict[str, Any]] = {k: {} for k, _, _ in ordered}
    begins, ends = [_epoch(a) for _, a, _ in ordered], [_epoch(b) for _, _, b in ordered]
    for meter in meters:
        one = entities.get(meter)
        if not isinstance(one, dict):
            raise ValueError("outdated")
        meta = {k: one.get(k) for k in META}
        values = one.get("values") if meta["status"] == "ok" else []
        if not isinstance(values, list) or (meta["status"] == "ok" and len(values) != len(epochs)):
            raise ValueError("outdated")
        for k, _, _ in ordered:
            out[k][meter] = {"values": {}, "meta": meta}
        first = ordered[0]
        for t, value in zip(epochs, values):
            if t is None:
                continue
            kwh = _num(value)
            if value is not None and kwh is None:
                continue  # an odd value is no value
            if t < _epoch(first[1]):
                out[first[0]][meter]["lead"] = kwh
                continue
            i = bisect_right(begins, t) - 1  # the month it falls in
            if i >= 0 and t < ends[i]:
                out[ordered[i][0]][meter]["values"][t] = kwh
    return out


def fill_rows(values: dict[int, float | None], cut: int | None = None) -> list[dict[str, Any]]:
    """A counter's hours from Zeitarchiv as rows of Home Assistant's form ({"start", "change", "state"}).

    null hours give no row, unless the run of them ends in an hour with nothing counted: the counter stood
    still, and they count 0. Hours from `cut` on (after complete_until) are left out. Falls stay: they are
    evened out as Home Assistant's are (history.normalize_changes)."""
    rows: list[dict[str, Any]] = []
    pending: list[int] = []
    seen, last = False, None
    for t in sorted(values):
        if cut is not None and t >= cut:
            break
        if last is not None and t - last != 3600:
            pending, seen = [], False  # an hour not asked for between: nothing can be said across it
        last = t
        v = values[t]
        if v is None:
            if seen:
                pending.append(t)
            continue
        if pending and abs(v) < ZERO_KWH:
            rows += [{"start": float(p), "change": 0.0, "state": None} for p in pending]
        pending, seen = [], True
        rows.append({"start": float(t), "change": v, "state": None})
    return rows


def parts_metered(conf: dict[str, Any]) -> bool:
    """Whether every part of the house has its counters: then an hour can be told without any power."""
    roles = {r.role: r for r in _meter_roles(conf)}
    if not GRID_ROLES <= set(roles):
        return False
    pv_meters = (conf.get(CONF_PV_EXTRAS) or {})
    if any(not (pv_meters.get(pv) or {}).get("energy") for pv in all_pv(conf)):
        return False
    if conf.get(CONF_BATTERY_POWER) and not {"battery_charge", "battery_discharge"} <= set(roles):
        return False
    return not (bank_power(conf) and not {"balcony_charge", "balcony_discharge"} <= set(roles))


def _t(row: dict[str, Any]) -> int:
    start = row["start"]
    return int(start.timestamp()) if isinstance(start, datetime) else int(start)


class Supply:
    """What Zeitarchiv gave for one balance, and which month came from where once it is combined."""

    def __init__(self, conf: dict[str, Any], tz: tzinfo, months: dict[str, dict[str, Any]], state: str,
                 loading: Iterable[str] = (), chosen: str = "zeitarchiv") -> None:
        self.conf, self.tz, self.months, self.state = conf, tz, months, state
        self.loading = set(loading)
        self.chosen = chosen
        self.report: dict[str, Any] = {"chosen": chosen, "state": state, "months": {}, "reasons": {}, "ev": {},
                                       "tail_from": None, "unknown": [], "loading": bool(self.loading), "gaps_unknown_hours": 0}

    def _series(self, meter: str) -> dict[int, float | None]:
        """A meter's hours over every month given, with the hour before a month where nothing else has it."""
        out: dict[int, float | None] = {}
        leads: dict[int, float | None] = {}
        for k in sorted(self.months):
            got = self.months[k].get(meter)
            if not got:
                continue
            out.update(got["values"])
            if "lead" in got:
                first = min(got["values"], default=None)
                if first is not None:
                    leads[first - 3600] = got["lead"]
        for t, v in leads.items():
            out.setdefault(t, v)
        return out

    def _meta(self, meter: str) -> dict[str, Any]:
        """The newest that was said of a meter."""
        for k in sorted(self.months, reverse=True):
            if got := self.months[k].get(meter):
                return got["meta"]
        return {}

    def combine(self, rows: Rows, power: dict[str, dict[datetime, float]], start: datetime, end: datetime) -> Rows:
        """Home Assistant's counter rows with those of Zeitarchiv in the months it has in full: each hour from one."""
        conf, rep = self.conf, self.report
        roles = _meter_roles(conf)
        core = [r for r in roles if r.role in CORE_ROLES]
        ev = next((r for r in roles if r.role == "ev"), None)
        span = months_of(start, end, self.tz)
        lo, hi = _hour(start), end
        default = "ha_fallback" if self.state in (*FAILED, "loading") else "ha"
        grid = [r.meter for r in core if r.role in GRID_ROLES]
        if len(grid) < 2 or not self.months:
            for k, _, _ in span:
                rep["months"][k] = "ha_fallback" if k in self.loading else default
                rep["reasons"][k] = "loading" if k in self.loading else self.state if default == "ha_fallback" else "grid" if len(grid) < 2 else "none"
            return rows
        out = {m: list(v) for m, v in rows.items()}
        house = [e for e in (conf.get(CONF_GRID_POWER), conf.get(CONF_HOUSE_POWER)) if e]
        whole = parts_metered(conf)

        def decide(group: list[Role], tail: int | None, need_parts: bool) -> list[tuple[str, int, int, str, str]]:
            """Per month: (key, from, to, choice, reason)."""
            meters = [r.meter for r in group]
            metas = {m: self._meta(m) for m in meters}
            unknown = [m for m in meters if metas[m].get("status") not in (None, "ok")]
            series = {m: self._series(m) for m in meters}
            made = {m: fill_rows(series[m], tail) for m in meters}
            counted = [m for m in meters if m in grid] or meters
            res = []
            for k, a, b in span:
                # An end inside an hour takes that hour along, as Home Assistant's query does.
                a0, b0 = max(_epoch(a), _epoch(lo)), min(_epoch(b), _epoch(_hour(hi)) + (3600 if hi != _hour(hi) else 0))
                if k in self.loading:
                    res.append((k, a0, b0, "ha_fallback", "loading"))
                    continue
                if k not in self.months or any(m not in self.months[k] for m in meters):
                    res.append((k, a0, b0, default, self.state if default == "ha_fallback" else "missing"))
                    continue
                if unknown:
                    res.append((k, a0, b0, "ha", "status"))
                    continue
                z = min(b0, tail) if tail is not None else b0
                if z <= a0:
                    res.append((k, a0, b0, "ha", "tail"))
                    continue
                ha = {m: {_t(r) for r in rows.get(m, []) if a0 <= _t(r) < z and r.get("change") is not None} for m in counted}
                has_power = [t for e in house for t in power.get(e, {}) if a0 <= _epoch(t) < z]
                ha_first = min([*(t for s in ha.values() for t in s), *(_epoch(t) for t in has_power)], default=None)
                # Zeitarchiv has to cover the month, or at least every hour Home Assistant has of it (its first month).
                covered = [_num(metas[m].get("covered_from")) for m in meters]
                if any(c is None or (c > a0 and ha_first is not None and ha_first < c) for c in covered):
                    res.append((k, a0, b0, "ha", "covered"))
                    continue
                begin = max(a0, -(-int(max(covered)) // 3600) * 3600)  # type: ignore[type-var]
                if need_parts and ha_first is None and not whole:
                    res.append((k, a0, b0, "ha", "parts"))
                    continue
                hours = max(0, z - begin) // 3600
                got = min(sum(1 for r in made[m] if a0 <= _t(r) < z) for m in counted)
                if got < GAP_SHARE * hours or got < min(len(s) for s in ha.values()) - HA_SLACK_H:
                    res.append((k, a0, b0, "ha", "hours"))
                    continue
                res.append((k, a0, z, "za", "ok"))
            rep["unknown"] = sorted({*rep["unknown"], *unknown})
            return res, made  # type: ignore[return-value]

        def take(group: list[Role], decided: list[tuple[str, int, int, str, str]], made: dict[str, list[dict[str, Any]]]) -> None:
            spans = [(a, z) for _, a, z, choice, _ in decided if choice == "za"]
            if not spans:
                return
            # The hour before the range is only the one before the first hour: from Zeitarchiv when that month is,
            # and only where Zeitarchiv has it (a month read as part of a longer request has no lead of its own).
            first_lead = spans[0][0] == _epoch(lo)
            before = _epoch(lo) - 3600
            for r in group:
                lead = first_lead and any(_t(row) == before for row in made[r.meter])
                inside = lambda t: any(a <= t < z for a, z in spans) or (lead and t == before)  # noqa: E731
                kept = [row for row in out.get(r.meter, []) if not inside(_t(row))]
                out[r.meter] = sorted(kept + [row for row in made[r.meter] if inside(_t(row))], key=_t)

        tails = [_num(self._meta(m).get("complete_until")) for m in [r.meter for r in core]]
        tail = int(min(tails)) // 3600 * 3600 if tails and None not in tails else None
        decided, made = decide(core, tail, True)  # type: ignore[misc]
        take(core, decided, made)
        for k, _, _, choice, reason in decided:
            rep["months"][k], rep["reasons"][k] = choice, reason
        if tail is not None and any(c == "za" for _, _, _, c, _ in decided):
            rep["tail_from"] = dt_util.utc_from_timestamp(tail).isoformat()
        # Hours Zeitarchiv cannot tell a pause of: before it knew of them (gaps_known_since).
        known = [_num(self._meta(m).get("gaps_known_since")) for m in grid]
        since = max((k for k in known if k is not None), default=None) if None not in known else None
        rep["gaps_unknown_hours"] = sum(
            max(0, (z if since is None else min(z, int(since))) - a) // 3600 for _, a, z, c, _ in decided if c == "za")
        if ev is not None:
            e_tail = _num(self._meta(ev.meter).get("complete_until"))
            ev_decided, ev_made = decide([ev], int(e_tail) // 3600 * 3600 if e_tail is not None else None, False)  # type: ignore[misc]
            take([ev], ev_decided, ev_made)
            rep["ev"] = {k: c for k, _, _, c, _ in ev_decided}
        return out


# ---------------------------------------------------------------- Zeitarchiv side


def _encode(got: dict[str, Any], a: int, b: int) -> dict[str, Any]:
    """A meter's month for the store: whole Wh, only the hours that are not 0, and the null ones as ranges."""
    wh: dict[str, int] = {}
    nulls: list[list[int]] = []
    for t in range(a, b, 3600):
        if t not in got["values"]:
            continue
        v = got["values"][t]
        i = (t - a) // 3600
        if v is None:
            if nulls and nulls[-1][1] == i:
                nulls[-1][1] = i + 1
            else:
                nulls.append([i, i + 1])
        elif round(v * 1000):
            wh[str(i)] = round(v * 1000)
    out = {"meta": got["meta"], "n": (b - a) // 3600, "wh": wh, "null": nulls}
    if "lead" in got:
        out["lead"] = None if got["lead"] is None else round(got["lead"] * 1000)
    return out


def _decode(saved: dict[str, Any], a: int) -> dict[str, Any]:
    nulls = {i for x, y in saved.get("null", []) for i in range(x, y)}
    wh = saved.get("wh", {})
    values = {a + i * 3600: None if i in nulls else wh.get(str(i), 0) / 1000 for i in range(int(saved.get("n", 0)))}
    out = {"values": values, "meta": dict(saved.get("meta") or {})}
    if "lead" in saved:
        out["lead"] = None if saved["lead"] is None else saved["lead"] / 1000
    return out


class Source:
    """Zeitarchiv's counters for the balance: read a month at a time, kept, and asked again after a failure only later."""

    def __init__(self, hass: HomeAssistant, notify: Callable[[], None] | None = None) -> None:
        self.hass = hass
        self.notify = notify
        self.state = "ha"
        self.version = 0
        self.error: str | None = None
        self.fails = 0
        self.requests = 0  # how many times Zeitarchiv was asked, for the report
        self.budget = BUDGET_S
        self.waits: Sequence[float] = za_client.RETRY_WAITS_S
        self.sleep: Callable[[float], Any] = asyncio.sleep
        self._failed_at = float("-inf")
        self._months: dict[str, dict[str, Any]] = {}  # key -> {"at": ts, "closed": bool, "meters": {meter: ...}}
        self._fp: tuple[Any, ...] | None = None
        self._meters: list[str] = []
        self._rules: dict[str, Any] = {}  # the newest rule Zeitarchiv said per meter
        self._stores: dict[str, Store[dict[str, Any]]] = {}
        self._saved: dict[str, dict[str, Any]] = {}
        self._skip_saved = False
        self._task: asyncio.Task[None] | None = None
        self._late = False  # a balance gave up waiting: say when the rest is there
        self.last: dict[str, Any] | None = None  # the newest report, for diagnostics

    def stop(self) -> None:
        """The entry unloads: the reading in the background ends, else it holds Zeitarchiv's lock against the one that comes next."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None

    @staticmethod
    def chosen(conf: dict[str, Any]) -> bool:
        return conf.get(CONF_BALANCE_SOURCE) == "zeitarchiv"

    def key(self, conf: dict[str, Any]) -> tuple[Any, ...]:
        """For the caches of the balance: changes when Zeitarchiv's answer does. A fallback is held only briefly."""
        if not self.chosen(conf):
            return ("ha",)
        # A fallback lasts as long as the wait before the next try (it grows with each failure in a row), not a fixed 20 s.
        slot = (self._failed_at, self._held_back()) if self.state in FAILED else 0
        return ("zeitarchiv", self.state, self.version, slot, (f.entry.entry_id if (f := za_client.find(self.hass, entry_id=za_client.chosen(conf))) else None))

    def retry(self) -> None:
        """Ask again at the next balance, not from what was kept."""
        self._failed_at = float("-inf")
        self._skip_saved = True
        self._months = {k: m for k, m in self._months.items() if not m.get("closed")}

    def refresh(self) -> None:
        """Read everything anew, the closed months too: what Zeitarchiv counts may have changed behind them."""
        self.stop()
        self.retry()
        self._months = {}

    def info(self) -> dict[str, Any]:
        """For a bug report: how Zeitarchiv answered, without any entity."""
        keys = sorted(self._months)
        last = self.last or {}
        return {
            "state": self.state, "failures_in_a_row": self.fails, "last_error": self.error, "requests": self.requests,
            "months_held": {"count": len(keys), "from": keys[0] if keys else None, "to": keys[-1] if keys else None},
            "kept_years": sorted(self._saved), "loading": bool(self._task and not self._task.done()),
            "months": last.get("months"), "reasons": last.get("reasons"), "tail_from": last.get("tail_from"),
            "unknown_count": len(last.get("unknown") or []), "gaps_unknown_hours": last.get("gaps_unknown_hours"),
        }

    def _wanted(self, conf: dict[str, Any]) -> list[Role]:
        return [r for r in _meter_roles(conf) if r.role in CORE_ROLES or r.role == "ev"]

    def _fresh(self, key: str, a: datetime, b: datetime) -> bool:
        held = self._months.get(key)
        if held is None or any(m not in held["meters"] for m in self._meters):
            return False
        if held.get("closed"):
            return time.time() - held["at"] < CLOSED_KEEP_S
        return time.time() - held["at"] < RECENT_S

    def _top_up_from(self, key: str, a: datetime, meters: Sequence[str], now: float) -> int | None:
        """Where a month not over, read whole before, is asked from now; None: read it whole."""
        held = self._months.get(key)
        if held is None or held.get("closed") or now - held.get("full", float("-inf")) >= FULL_S:
            return None
        metas = [(held["meters"].get(m) or {}).get("meta") or {} for m in meters]
        ends = [_num(meta.get("complete_until")) if meta.get("status") == "ok" else None for meta in metas]
        if not ends or None in ends:
            return None
        since = int(min(ends)) // 3600 * 3600 - TOP_UP_OVERLAP_H * 3600  # type: ignore[type-var]
        return since if since > _epoch(a) else None

    def _closed(self, b: datetime) -> bool:
        return dt_util.utcnow() >= b + CLOSED_AFTER

    def _store(self, year: str) -> Store[dict[str, Any]]:
        if year not in self._stores:
            self._stores[year] = Store(self.hass, STORE_VERSION, f"{DOMAIN}.zeitarchiv_hours_{year}")
        return self._stores[year]

    async def _async_kept(self, months: list[tuple[str, datetime, datetime]]) -> None:
        """Months kept from an earlier read, where they still hold."""
        for k, a, b in months:
            if self._fresh(k, a, b) or not self._closed(b):
                continue
            year = k[:4]
            if year not in self._saved:  # also after "ask again": the file is not trusted then, but the other months in it stay
                got = await self._store(year).async_load() or {}
                self._saved[year] = got if got.get("fp") == list(self._fp or ()) else {"fp": list(self._fp or ()), "months": {}}
            if self._skip_saved:
                continue
            kept = (self._saved[year].get("months") or {}).get(k)
            if not kept or time.time() - kept.get("at", 0) >= CLOSED_KEEP_S:
                continue
            meters = {m: _decode(v, _epoch(a)) for m, v in (kept.get("meters") or {}).items()}
            # A meter Zeitarchiv now counts by another rule: what was kept is of the old one.
            if any(self._rules.get(m) not in (None, v["meta"].get("rule")) for m, v in meters.items()):
                continue
            self._months[k] = {"at": kept["at"], "closed": True, "meters": meters}

    def _keep(self, k: str, a: datetime, b: datetime) -> None:
        held = self._months[k]
        if not self._closed(b) or any(v["meta"].get("status") != "ok" or v["meta"].get("rollup_current") is False
                                      for v in held["meters"].values()):
            return
        held["closed"] = True
        year = k[:4]
        saved = self._saved.setdefault(year, {"fp": list(self._fp or ()), "months": {}})
        saved.setdefault("months", {})[k] = {"at": held["at"], "meters": {m: _encode(v, _epoch(a), _epoch(b)) for m, v in held["meters"].items()}}
        self._store(year).async_delay_save(lambda: saved, 5)

    async def _async_fetch(self, found: za_client.Found, meters: list[str], need: list[tuple[str, datetime, datetime]]) -> None:
        """Read the months in `need`; what was read before a failure counts."""
        bounds = {k: (a, b) for k, a, b in need}
        # The running month first: it tells the rules the kept months are checked against.
        running = [m for m in need if not self._closed(m[2])]
        hour_end, now = _epoch(_hour(dt_util.utcnow())) + 3600, time.time()
        tops = [(k, since, min(_epoch(b), hour_end)) for k, a, b in running
                if (since := self._top_up_from(k, a, meters, now)) is not None and since < min(_epoch(b), hour_end)]
        topped = {k for k, _, _ in tops}
        chunks = ([(*c, True) for c in plan_top_ups(meters, tops)]
                  + [(*c, False) for c in plan_chunks(meters, [m for m in running if m[0] not in topped])]
                  + [(*c, False) for c in plan_chunks(meters, [m for m in need if m not in running])])
        redo: set[str] = set()  # topped up, but Zeitarchiv counts by another rule now: read whole
        state, rules_changed = "ok", False
        try:
            for batch, a, b, keys, top in chunks:  # a redo adds to the list while it is gone through
                if top and keys[0] in redo:
                    continue
                self.requests += 1
                answer = await za_client.async_energy(self.hass, found, batch, "hour", a, b, gaps=False, waits=self.waits, sleep=self.sleep)
                got = parse_answer(answer, batch, [(k, *bounds[k]) for k in keys])
                now = time.time()
                for k, per in got.items():
                    held = self._months.setdefault(k, {"at": now, "closed": False, "meters": {}})
                    if top:
                        old = held["meters"]
                        if any(v["meta"].get("rule") != (old.get(m) or {}).get("meta", {}).get("rule") for m, v in per.items()):
                            redo.add(k)
                            chunks += [(*c, False) for c in plan_chunks(meters, [(k, *bounds[k])])]
                            continue
                        # New dicts, not changed in place: a Supply handed out before keeps what it was given.
                        held["meters"] = {**old, **{m: {**old[m], "values": {**old[m]["values"], **v["values"]}, "meta": v["meta"]}
                                                    for m, v in per.items()}}
                    else:
                        held["meters"].update(per)
                        held["full"] = now
                    held["at"] = now
                    for m, v in per.items():
                        rule = v["meta"].get("rule")
                        if rule is not None:
                            self._rules[m] = rule
                for k in keys:
                    if all(m in self._months[k]["meters"] for m in meters):
                        self._keep(k, *bounds[k])
        except ValueError:
            state, self.error = "outdated", "answer"
        except Exception as err:  # noqa: BLE001 - its error classes are its own; the balance goes on with Home Assistant
            _LOGGER.debug("Zeitarchiv gave no counters: %s", err)
            state, self.error = za_client.kind(err), za_client.error_text(err)
        # Months kept with another rule than Zeitarchiv counts by now are read anew next time.
        stale = [k for k, m in self._months.items() if m.get("closed") and any(
            self._rules.get(x) not in (None, v["meta"].get("rule")) for x, v in m["meters"].items())]
        if stale:
            rules_changed = True
            for k in stale:
                del self._months[k]
                (self._saved.get(k[:4]) or {}).get("months", {}).pop(k, None)
        if state == "ok":
            self.fails, self.error = 0, None
            self._skip_saved = False
        else:
            self.fails += 1
            self._failed_at = time.monotonic()
        changed = state != self.state or rules_changed
        self.state = state
        if self._late or changed:
            self._late = False
            self.version += 1
            if self.notify:
                self.notify()

    @staticmethod
    def whole(conf: dict[str, Any]) -> bool:
        return parts_metered(conf)

    async def _async_ask(self, conf: dict[str, Any], meters: list[str], resolution: str, start: Any, end: Any, tz: str | None = None) -> dict[str, Any] | None:
        """One small request beside the months (where the counters begin, which days they have); None if it fails."""
        found = za_client.find(self.hass, entry_id=za_client.chosen(conf))
        if found is None or not meters or self._held_back():
            return None
        try:
            self.requests += 1
            answer = await za_client.async_energy(self.hass, found, meters, resolution, start, end, tz, gaps=False, waits=self.waits, sleep=self.sleep)
        except Exception as err:  # noqa: BLE001 - its error classes are its own
            _LOGGER.debug("Zeitarchiv gave no %s counters: %s", resolution, err)
            return None
        ents = answer.get("entities") if isinstance(answer, dict) else None
        if not isinstance(ents, dict) or not isinstance(answer.get("buckets"), list) or not all(isinstance(ents.get(m), dict) for m in meters):
            return None
        return answer

    async def async_reach(self, conf: dict[str, Any]) -> datetime | None:
        """Where Zeitarchiv's counters of the house's core all begin (local); None when one is not known to it."""
        meters = [r.meter for r in self._wanted(conf) if r.role in CORE_ROLES]
        hour = _epoch(_hour(dt_util.utcnow()))
        answer = await self._async_ask(conf, meters, "hour", hour - 3600, hour)
        if answer is None:
            return None
        ents = answer["entities"]
        covered = [_num(ents[m].get("covered_from")) if ents[m].get("status") == "ok" else None for m in meters]
        if None in covered:
            return None
        if not MIN_REACH <= max(covered) <= dt_util.utcnow().timestamp():  # type: ignore[type-var]
            _LOGGER.debug("Zeitarchiv's counters are said to begin at %s: not believed", max(covered))
            return None
        return dt_util.as_local(dt_util.utc_from_timestamp(-(-max(covered) // 3600) * 3600))  # type: ignore[type-var]

    async def async_gap_months(self, conf: dict[str, Any], first_month: str, this_month: str) -> set[str] | None:
        """The months from the first one up to the running one that Zeitarchiv's grid counters have too few days of."""
        grid = [r.meter for r in self._wanted(conf) if r.role in GRID_ROLES]
        if first_month >= this_month:
            return set()
        tz = dt_util.get_default_time_zone()
        answer = await self._async_ask(conf, grid, "day", f"{first_month}-01", f"{this_month}-01", str(tz))
        if answer is None:
            return None
        days: dict[str, int] = {}
        labels = answer["buckets"]
        values = [answer["entities"][m].get("values") or [] for m in grid]
        for i, label in enumerate(labels):
            if isinstance(label, str) and all(i < len(v) and v[i] is not None for v in values):
                days[label[:7]] = days.get(label[:7], 0) + 1
        out, month = set(), first_month
        while month < this_month:
            y, m = int(month[:4]), int(month[5:])
            length = (datetime(y + m // 12, m % 12 + 1, 1) - datetime(y, m, 1)).days
            if days.get(month, 0) < GAP_SHARE * length:
                out.add(month)
            month = f"{y + m // 12}-{m % 12 + 1:02d}"
        return out

    def _held_back(self) -> bool:
        wait = min(RETRY_S * 2 ** max(0, self.fails - 1), RETRY_MAX_S)
        return self.state in FAILED and time.monotonic() - self._failed_at < wait

    async def async_supply(self, conf: dict[str, Any], start: datetime, end: datetime) -> Supply | None:
        """Zeitarchiv's months for [start, end), or None where the setting is Home Assistant."""
        if not self.chosen(conf):
            return None
        tz = dt_util.get_default_time_zone()
        wanted = self._wanted(conf)
        found = za_client.find(self.hass, entry_id=za_client.chosen(conf))
        if found is None:
            entries = [e for e in self.hass.config_entries.async_entries(ARCHIVE_DOMAIN) if not e.disabled_by]
            self.state = "offline" if entries else "none"
            if self.state in FAILED and not self._held_back():  # not asking costs nothing, but the fallback is worked out anew: wait longer each time
                self.fails += 1
                self._failed_at = time.monotonic()
            return self._made(Supply(conf, tz, {}, self.state))
        if sum(r.role in GRID_ROLES for r in wanted) < 2:
            return self._made(Supply(conf, tz, {}, "grid"))
        if self.state in FAILED and self.error is None:  # it was only missing: now it is there, ask at once
            self.fails, self._failed_at = 0, float("-inf")
        fp = (SPEC_VERSION, found.entry.entry_id, *sorted(f"{r.role}={r.meter}" for r in wanted))
        if fp != self._fp:
            self.stop()  # a reading under way asks the other entry: its answer must not land among these months
            self._fp, self._months, self._saved, self._rules = fp, {}, {}, {}
            self.version += 1
        meters = self._meters = list(dict.fromkeys(r.meter for r in wanted))
        months = months_of(start, end, tz)
        await self._async_kept(months)
        loading: set[str] = set()
        for _ in range(2):  # a read already running may have been of other months
            need = [m for m in months if not self._fresh(*m)]
            if not need or self._held_back():
                break
            if self._task is None or self._task.done():
                self._task = self.hass.async_create_background_task(self._async_fetch(found, meters, need), f"{DOMAIN} zeitarchiv counters")
            # A budget of 0 does not wait at all (asyncio.wait would still give the loop a turn first).
            wait = self.budget
            if (until := _UNTIL.get()) is not None:
                wait = max(0.0, min(wait, until - time.monotonic()))
            done = {self._task} if self._task.done() else set() if wait <= 0 else (await asyncio.wait({self._task}, timeout=wait))[0]
            if not done:
                loading = {k for k, _, _ in need}
                self._late = True
                break
        state = "loading" if loading else self.state
        held = {k: dict(self._months[k]["meters"]) for k, _, _ in months if k in self._months and k not in loading}
        return self._made(Supply(conf, tz, held, state, loading))

    def _made(self, supply: Supply) -> Supply:
        self.last = supply.report
        return supply
