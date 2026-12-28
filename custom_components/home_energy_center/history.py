"""Hourly history and forecast for the panel timeline.

Past hours come from the recorder's long-term statistics (hourly means, one row per sensor
and hour instead of thousands of states). Future hours combine the solar forecast that the
settings name (Forecast.Solar, Solcast, Noxcast ...) with a load profile: the mean
of the last days of the same kind (workdays, or weekends and holidays) at the same hour, shifted
by the outside temperature where the house use follows it (see ``heating``).

The timeline runs from yesterday 0:00 to the end of tomorrow in local time. ``build_timeline``
is pure and unit-tested; ``async_get_history`` only collects its inputs from Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from datetime import date, datetime, timedelta, tzinfo
from functools import partial
import logging
from typing import Any, NamedTuple

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONF_BALCONIES, CONF_BATTERIES, CONF_WALLBOXES
from .const import (
    CONF_BATTERY_SOC_LIMIT,
    CONF_BALCONY_CAPACITY, CONF_BALCONY_EFFICIENCY, CONF_BALCONY_FORECAST_IN, CONF_BALCONY_INVERT, CONF_BALCONY_MAX_DISCHARGE, CONF_BALCONY_MAX_SOC, CONF_BALCONY_PV, CONF_BALCONY_RESERVE, CONF_BALCONY_SOC,
    CONF_BATTERY_CAPACITY, CONF_BATTERY_EFFICIENCY, CONF_BATTERY_MAX_DISCHARGE, CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE, CONF_BATTERY_INVERT, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMERS, CONF_CONSUMER_METERS, CONF_EV_POWER,
    CONF_EV_ENERGY, CONF_EV_SOC, CONF_EV_WEATHER, CONF_HP_DEVICE, CONF_OUTDOOR_TEMP, CONF_FORECAST_SOURCES, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_PRICE_ENTITY,
    CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY, CONF_PV_EXTRAS,
    CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY, CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_PV_POWER, CONF_DYN_PRICE_ENTITY, CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT, PRICE_UNITS, CONF_DYN_VAT, DEFAULT_DYN_VAT,
)
from . import noxcast
from .calibrate import CAUTIOUS_DAYS, KEEP, LIVE_WINDOW, follow, live_factor, tuned
from .heating import WINDOW as LEARN_WINDOW, LoadLog, day_mean, scale
from .homecontrol import Car, Device, allocate
from .loadcourse import MIN_TYPE_DAYS, PROFILE_DAYS, TYPE_WINDOW, LoadCourse, plain_days, profile_days
from .model import GUARD_WARNINGS, Cell, Inputs, Snapshot, compute
from .planner import Store, simulate_battery, simulate_pool, to_celsius
from .roles import all_pv, bank_forecasts, bank_power, bank_pv, direct_pv, homes, plants, store_powers
from .prices import cheapest_window, hourly_prices, quarter_prices
from .rates import RateAt
from .snow import THAW_C, snowed_in, without

_LOGGER = logging.getLogger(__name__)

HOUR = timedelta(hours=1)
HIT_DAYS = 7  # the last days the load forecast is checked against, as it would have been made for them
ON_W = 25.0  # a consumer above this hourly mean counts as running
BANK_FULL = 3.0  # this close (%) to its charge limit the storage turns its modules down
IDLE_W = 100.0  # below this a meter or a storage counts as standing still
MIN_DAYS = 3  # comparisons need at least this many earlier days

# hour start (UTC) -> mean value in that hour
Series = dict[datetime, float]


def _neg(v: float | None, invert: bool) -> float | None:
    return -v if v is not None and invert else v


def _either(means: dict[str, Series], meter: str | None, power: str | None, t: datetime, counters: bool) -> float | None:
    """One hour of a part with a counter and a power: the counter first for sums, the power first for the shape.

    Sums (energy, money) take what the meter counted; the shape (profiles, standby load, anomalies,
    the forecast's calibration) wants what happened within the hour, which a coarse counter blurs.
    Either way the other one stands in where the first has no value for the hour."""
    counted = means.get(meter, {}).get(t) if meter else None
    measured = means.get(power, {}).get(t) if power else None
    first, second = (counted, measured) if counters else (measured, counted)
    return first if first is not None else second


def ev_pairs(conf: dict[str, Any]) -> list[tuple[str | None, str | None]]:
    """(counter, power) of every wallbox, the first one first: the first one also with its counter
    alone, the further ones with their power sensor (which they need)."""
    first = [(conf.get(CONF_EV_ENERGY), conf.get(CONF_EV_POWER))] if conf.get(CONF_EV_ENERGY) or conf.get(CONF_EV_POWER) else []
    return first + [(b.get(CONF_EV_ENERGY), b[CONF_EV_POWER]) for b in conf.get(CONF_WALLBOXES) or [] if b.get(CONF_EV_POWER)]


def ev_boxes_at(conf: dict[str, Any], means: dict[str, Series], t: datetime) -> dict[str, float] | None:
    """What each further wallbox drew in the hour, by its id (the first one is the rest of ``ev``);
    None with a single wallbox or when none of them is known."""
    got = {b["id"]: w for b in conf.get(CONF_WALLBOXES) or [] if b.get(CONF_EV_POWER)
           and (w := _either(means, b.get(CONF_EV_ENERGY), b[CONF_EV_POWER], t, True)) is not None}
    return got or None


def ev_socs(conf: dict[str, Any]) -> set[str]:
    """The charge level sensors of the further wallboxes' cars."""
    return {b[CONF_EV_SOC] for b in conf.get(CONF_WALLBOXES) or [] if b.get(CONF_EV_SOC)}


def ev_socs_at(conf: dict[str, Any], means: dict[str, Series], t: datetime) -> dict[str, float] | None:
    """Each further wallbox's car charge level in the hour, by its id; None when none is known."""
    got = {b["id"]: v for b in conf.get(CONF_WALLBOXES) or [] if b.get(CONF_EV_SOC) and (v := means.get(b[CONF_EV_SOC], {}).get(t)) is not None}
    return got or None


def _cars_at(conf: dict[str, Any], means: dict[str, Series], t: datetime, counters: bool) -> float | None:
    """What all wallboxes drew in the hour; None when none of them is known."""
    known = [w for meter, power in ev_pairs(conf) if (w := _either(means, meter, power, t, counters)) is not None]
    return sum(known) if known else None


def _pv_meter(conf: dict[str, Any], pv_id: str) -> str | None:
    return ((conf.get(CONF_PV_EXTRAS) or {}).get(pv_id) or {}).get("energy")


def _pv_at(conf: dict[str, Any], means: dict[str, Series], pv_id: str, t: datetime, counters: bool = True) -> float | None:
    """A PV system's hour from its yield counter and the mean of its power (see _either)."""
    return _either(means, _pv_meter(conf, pv_id), pv_id, t, counters)


def _pv_series(conf: dict[str, Any], means: dict[str, Series], pv_id: str) -> Series:
    """A PV system's hours as _pv_at gives them."""
    meter = ((conf.get(CONF_PV_EXTRAS) or {}).get(pv_id) or {}).get("energy")
    return {**(means.get(pv_id) or {}), **(means.get(meter) or {} if meter else {})}


def _pair_at(conf: dict[str, Any], means: dict[str, Series], power: str | None, keys: tuple[str, str], t: datetime) -> tuple[float | None, float | None]:
    """A storage's two counters for one hour: both or neither, and only for a storage that has its power sensor.

    Counters have no sign of their own: the power's invert switch does not apply to them."""
    if not power:
        return None, None
    got = tuple(means.get(e, {}).get(t) if (e := conf.get(k)) else None for k in keys)
    return got if None not in got else (None, None)  # type: ignore[return-value]


def _cells_at(conf: dict[str, Any], means: dict[str, Series], t: datetime, counters: bool) -> list[Cell]:
    """The further home batteries and balcony storages for one hour, read as the first ones."""
    out = []
    for own, balcony in (*((h, False) for h in conf.get(CONF_BATTERIES) or []), *((x, True) for x in conf.get(CONF_BALCONIES) or [])):
        power = bank_power(own) if balcony else own.get(CONF_BATTERY_POWER)
        if not power:
            continue
        keys = (CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY) if balcony else (CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY)
        charge, discharge = _pair_at(own, means, power, keys, t)
        w = means.get(power, {}).get(t)
        if not counters and w is not None:
            charge = discharge = None
        out.append(Cell(
            id=own["id"], w=_neg(w, own.get(CONF_BALCONY_INVERT if balcony else CONF_BATTERY_INVERT, False)),
            soc=means.get(own.get(CONF_BALCONY_SOC if balcony else CONF_BATTERY_SOC) or "", {}).get(t),
            balcony=balcony, pv=bank_pv(own) if balcony else None, charge=charge, discharge=discharge,
        ))
    return out


def _store_socs(conf: dict[str, Any]) -> set[str]:
    """The charge level sensors of all storages."""
    return {e for e in (*(h.get(CONF_BATTERY_SOC) for h in homes(conf)), *(x.get(CONF_BALCONY_SOC) for x in plants(conf))) if e}


def _inputs_at(conf: dict[str, Any], means: dict[str, Series], t: datetime, *, counters: bool) -> Inputs:
    """Inputs for one hour from hourly means (powers already in W, counters as W for the hour).

    ``counters``: for sums the counters come first, for the shape the powers (see _either). The
    grid's and the storages' counters only stand in for the shape where their power has no value."""
    get = lambda eid: means.get(eid, {}).get(t) if eid else None  # noqa: E731
    grid = get(conf.get(CONF_GRID_POWER))
    bat_in, bat_out = _pair_at(conf, means, conf.get(CONF_BATTERY_POWER), (CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY), t)
    bank_in, bank_out = _pair_at(conf, means, bank_power(conf), (CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY), t)
    battery, bank = get(conf.get(CONF_BATTERY_POWER)), get(bank_power(conf))
    if not counters:
        if battery is not None:
            bat_in = bat_out = None
        if bank is not None:
            bank_in = bank_out = None
    counted = counters or grid is None
    meters = conf.get(CONF_CONSUMER_METERS) or {}
    pv = {e: _pv_at(conf, means, e, t, counters) for e in all_pv(conf)}
    # Where the sum took a yield counter, its power is kept as well, in case the counter does not add up.
    pv_power = {e: w for e in pv if counters and (w := get(e)) is not None and w != pv[e]} or None
    return Inputs(
        grid=_neg(grid, conf.get(CONF_GRID_INVERT, False)),
        pv=pv,
        pv_power=pv_power,
        bank=_neg(bank, conf.get(CONF_BALCONY_INVERT, False)),
        bank_soc=get(conf.get(CONF_BALCONY_SOC)),
        bank_pv=bank_pv(conf),
        battery=_neg(battery, conf.get(CONF_BATTERY_INVERT, False)),
        battery_soc=get(conf.get(CONF_BATTERY_SOC)),
        ev=_cars_at(conf, means, t, counters),
        ev_soc=get(conf.get(CONF_EV_SOC)),
        consumers={e: _either(means, meters.get(e), e, t, counters) for e in conf.get(CONF_CONSUMERS, [])},
        house_meter=get(conf.get(CONF_HOUSE_POWER)),
        grid_import=get(conf.get(CONF_GRID_IMPORT_ENERGY)) if counted else None,
        grid_export=get(conf.get(CONF_GRID_EXPORT_ENERGY)) if counted else None,
        battery_charge=bat_in,
        battery_discharge=bat_out,
        bank_charge=bank_in,
        bank_discharge=bank_out,
        more=_cells_at(conf, means, t, counters),
    )


def _hour_entry(t: datetime, tz: tzinfo, kind: str, inp: Inputs | None, snap: Snapshot | None, price: float | None = None) -> dict[str, Any]:
    local = t.astimezone(tz)
    entry: dict[str, Any] = {"t": t.isoformat(), "day": local.date().isoformat(), "hour": local.hour, "kind": kind, "price": price}
    if inp is not None and snap is not None:
        entry.update(
            snapshot=snap.as_dict(),
            pv=list(inp.pv.values()),
            consumers=list(inp.consumers.values()),
            ev=inp.ev,
            battery_soc=inp.battery_soc,
            bank_soc=inp.bank_soc,
            ev_soc=inp.ev_soc,
        )
        if inp.more:  # the further storages' levels, by their id
            entry["store_socs"] = {c.id: c.soc for c in inp.more}
    return entry


def _hours(start: datetime, end: datetime) -> list[datetime]:
    """UTC hour starts between two local midnights; 23 or 25 entries on DST days are fine."""
    out, t, end_utc = [], start.astimezone(dt_util.UTC), end.astimezone(dt_util.UTC)
    if t.minute or t.second:  # statistics count full UTC hours: where midnight is none, from the next one
        t = t.replace(minute=0, second=0, microsecond=0) + HOUR
    while t < end_utc:
        out.append(t)
        t += HOUR
    return out


def _totals(entries: list[tuple[datetime, Snapshot]], price_at: Callable[[datetime], float | None], feed_at: RateAt, tz: tzinfo,
            pv_by: dict[str, float] | None = None, shape: list[tuple[datetime, Snapshot]] | None = None,
            from_power: dict[datetime, list[str]] | None = None) -> dict[str, Any] | None:
    """Energy and money of a day from hourly means (1 h at P watts = P Wh).

    ``shape``: the same hours from the powers first, for the standby load; a coarse counter would put
    a night's whole use into every second hour. Without it ``entries`` give it as well. ``from_power``: the
    hours whose sums took a power where a counter is set up (see _sources_at); None without counters."""
    valid = [(t, s) for t, s in entries if s.house is not None]
    if not valid:
        return None
    kwh = lambda f: round(sum(f(s) for _, s in valid) / 1000, 3)  # noqa: E731
    cost = 0.0
    for t, s in valid:
        price = price_at(t)
        if price is not None:
            cost += s.grid_import / 1000 * price
    house = kwh(lambda s: s.house)
    own = kwh(lambda s: s.pv_to_house + s.battery_to_house)
    pv = kwh(lambda s: s.pv_total)
    export = kwh(lambda s: s.grid_export)
    # Same reckoning as the month balance: the whole use at the grid price, less what was paid.
    no_pv = ev_cost = 0.0
    revenue = sum(s.grid_export / 1000 * feed_at(t) for t, s in valid)
    for t, s in valid:
        price = price_at(t)
        if price is not None:
            no_pv += s.house / 1000 * price
            ev_cost += s.ev / 1000 * (s.mix.grid if s.mix else 1.0) * price
    return {
        "hours": len(valid),
        "house_kwh": house,
        "grid_import_kwh": kwh(lambda s: s.grid_import),
        "grid_export_kwh": kwh(lambda s: s.grid_export),
        "pv_kwh": pv,
        "pv_by": {e: round(w / 1000, 3) for e, w in pv_by.items()} if pv_by and len(pv_by) > 1 else None,
        "ev_kwh": kwh(lambda s: s.ev),
        "ev_cost_eur": round(ev_cost, 2),
        "battery_in_kwh": kwh(lambda s: s.battery_in),
        "battery_out_kwh": kwh(lambda s: s.battery_out),
        "rest_kwh": kwh(lambda s: s.rest or 0.0),
        # Lowest hourly mean between midnight and 5 am: the house's standby load, without the car and
        # without the consumers that have a meter of their own (their share is shown with them).
        "base_load_w": round(min((s.rest if s.rest is not None else max(0.0, s.house - s.ev)
                                  for t, s in (shape if shape is not None else valid)
                                  if s.house is not None and t.astimezone(tz).hour < 5), default=0.0)),
        "self_sufficiency": round(own / house, 3) if house > 0 else None,
        "self_consumption": round(max(0.0, pv - export) / pv, 3) if pv > 0 else None,
        "cost_eur": round(cost, 2),
        "feed_in_eur": round(revenue, 2),
        "savings_eur": round(no_pv - cost + revenue, 2),
        **({"from_power_hours": sum(1 for t, _ in valid if t in from_power)} if from_power is not None else {}),
        # Hours where a coarse counter was set aside for the power (see model.GUARD_WARNINGS).
        **({"guard_hours": n} if (n := sum(1 for _, s in valid if GUARD_WARNINGS.intersection(s.warnings))) else {}),
    }


def days_with_data(series: Series | None, tz: tzinfo) -> set[date]:
    """The local days with (almost) every hour in a power series."""
    count: dict[date, int] = {}
    for t, v in (series or {}).items():
        if v is not None:
            d = t.astimezone(tz).date()
            count[d] = count.get(d, 0) + 1
    return {d for d, n in count.items() if n >= 20}


def build_timeline(
    conf: dict[str, Any],
    means: dict[str, Series],
    forecast_wh: Series,
    now: datetime,
    tz: tzinfo,
    price_at: Callable[[datetime], float | None],
    feed_at: RateAt,
    battery_soc_now: float | None = None,
    bank_soc_now: float | None = None,
    bank_fc: Series | None = None,
    snow: dict[str, dict[str, Any]] | None = None,
    load_shift: dict[date, float] | None = None,
    car_sun: dict[datetime, float] | None = None,
    bat_first: float | None = None,
    car_grid: dict[datetime, float] | None = None,
    car_help: float | None = None,
    devices: list[dict[str, Any]] | None = None,
    appliances: dict[str, dict[datetime, float]] | None = None,
    add_runs: bool = True,
    bat_hold: set[datetime] | None = None,
    bat_charge: dict[datetime, float] | None = None,
    bank_first: bool = False,
    profiles: dict[date, list[date]] | None = None,
    workday: dict[date, bool] | None = None,
    more: dict[str, dict[str, Any]] | None = None,
    load_log: LoadLog | None = None,
    by_kind: dict[date, bool] | None = None,
    away: Collection[date] = (),
    empty: Callable[[datetime], bool] | None = None,
) -> dict[str, Any]:
    """Assemble yesterday, today and tomorrow hour by hour.

    With a battery capacity and its current charge level, the forecast also runs the
    battery: surplus charges it, deficits empty it down to the reserve. The balcony storage the
    same, ahead of the home battery and only from its own modules (``bank_fc``, Wh). Without a
    forecast of their own, their part comes from what they made so far. ``forecast_wh`` is the sun of
    all systems, the balcony modules included. ``snow``: roofs that bring nothing, see ``snowed_in``;
    their part is already out of ``forecast_wh``. ``load_shift``: kWh a forecast day uses more (or
    less) than the profile, because it is colder (or milder). ``car_sun``: the sun (W) the car's plan
    takes per hour (start of the hour). Below ``bat_first`` (%) the home battery charges before
    the car, as the solar control does it; above, the car comes first. What the balcony modules put straight
    into their storage is never the car's. Each forecast hour says the sun left for the car
    (``surplus``) and for other devices once the car took its part (``spare``); the car's sun is its use.
    ``car_grid``: what the car's plan takes from the grid per hour (W), also its use; the home battery
    gives to it only from ``car_help`` (%, None: never), as its lock lets it.
    ``devices``: the switched devices in their order (id, name, need_w, before_car); the result then
    says when each would run on what goes to the grid (``device_runs``), as the live control shares it.
    ``appliances``: the runs set for appliances with a start window (Wh per hour, see
    ``appliance.hourly_wh``). On a day with one, the appliance's usual load (its power sensor's profile in
    ``means``) leaves the house's profile and the run takes its place; with ``add_runs`` False only the
    usual load goes, as the planners want the sun before any run.
    ``bat_hold``: the hours the home battery automation keeps the battery's charge for dearer ones
    (its discharge lock); ``bat_charge``: what it charges from the grid per hour (W). The battery
    gives nothing in either. ``bank_first``: the balcony storage is not used by day: while there is sun
    it takes all its modules make (``bank_fc``) and gives only once the sun is gone. ``profiles``: the
    earlier days whose mean is the load of each forecast day (see ``profile_days``); without them, and
    for any other day, the plain last days. ``workday`` only
    names the kind of day in the result. ``more``: what is known of the further storages by their id
    ("soc", and "fc" and "first" as ``bank_fc`` and ``bank_first``, or "hold" and "charge" as ``bat_hold``
    and ``bat_charge``). ``away``: earlier days on which nobody was at home, no profile takes them; ``empty``: whether
    nobody will be in an hour to come, which then needs only what the empty house does. Storages of one kind run side by side (see ``planner.simulate_pool``).
    """
    today = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = (today - timedelta(days=1)).replace(tzinfo=tz)
    day_after = (today + timedelta(days=2)).replace(tzinfo=tz)
    current = now.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)

    pv_ids = direct_pv(conf)
    cons_ids = conf.get(CONF_CONSUMERS, [])

    # Snapshots for every finished hour of the profile window plus the timeline's past: ``past`` for
    # what is added up (counters first), ``shape`` for profiles, standby load and anomalies (powers first).
    profile_start = today - timedelta(days=PROFILE_DAYS)
    plain = plain_days(today.date(), away)
    used = {d for days in (profiles or {}).values() for d in days} | set(plain)
    if workday is not None:  # the check of the last days needs the days before them
        used |= {today.date() - timedelta(days=k) for k in range(1, TYPE_WINDOW + HIT_DAYS + 1)}
    used -= set(away)
    first = min(used)
    window_start = min(profile_start, datetime(first.year, first.month, first.day, tzinfo=tz))
    past: dict[datetime, tuple[Inputs, Snapshot]] = {}
    shape: dict[datetime, tuple[Inputs, Snapshot]] = {}
    for t in _hours(min(window_start, yesterday), today + timedelta(days=1)):
        if t >= current:
            break
        inp = _inputs_at(conf, means, t, counters=True)
        past[t] = (inp, compute(inp))
        form = _inputs_at(conf, means, t, counters=False)
        shape[t] = past[t] if form == inp else (form, compute(form))

    # Load profile per local day and hour: house without the car, each consumer; PV split per array
    # from the plain last days.
    daily: dict[date, dict[int, dict[str, Any]]] = {}
    pv_share = [0.0] * len(pv_ids)
    for t, (inp, snap) in shape.items():
        local = t.astimezone(tz)
        if local.date() not in used or t >= today.astimezone(dt_util.UTC) or snap.house is None:
            continue
        p = daily.setdefault(local.date(), {}).setdefault(local.hour, {"n": 0, "load": 0.0, "cons": [0.0] * len(cons_ids), "app": {}})
        p["n"] += 1
        p["load"] += max(0.0, snap.house - snap.ev)
        for e in appliances or {}:
            p["app"][e] = p["app"].get(e, 0.0) + max(0.0, (means.get(e) or {}).get(t) or 0.0)
        for i, e in enumerate(cons_ids):
            p["cons"][i] += inp.consumers.get(e) or 0.0
        if local.date() in plain:
            for i, e in enumerate(pv_ids):
                pv_share[i] += inp.pv.get(e) or 0.0

    def merged(days: Iterable[date]) -> dict[int, dict[str, Any]]:
        """The profile per hour over these days."""
        out: dict[int, dict[str, Any]] = {}
        for d in days:
            for h, q in daily.get(d, {}).items():
                p = out.setdefault(h, {"n": 0, "load": 0.0, "cons": [0.0] * len(cons_ids), "app": {}})
                p["n"] += q["n"]
                p["load"] += q["load"]
                for e, v in q["app"].items():
                    p["app"][e] = p["app"].get(e, 0.0) + v
                p["cons"] = [a + b for a, b in zip(p["cons"], q["cons"])]
        return out

    prof_plain = merged(plain)
    hp = conf.get(CONF_HP_DEVICE) if conf.get(CONF_HP_DEVICE) in cons_ids else None
    house_empty = _empty_house(prof_plain, [daily.get(d, {}) for d in plain], cons_ids.index(hp) if hp else None)
    hits = load_hits({d: {h: q["load"] / q["n"] for h, q in hours.items()} for d, hours in daily.items()},
                     workday, today.date(), load_log, by_kind) if workday is not None else None
    profs = {day: merged(days) for day, days in (profiles or {}).items()}

    def prof_of(day: date) -> dict[int, dict[str, Any]]:
        return profs.get(day, prof_plain)

    tot_pv = sum(pv_share)
    pv_share = [s / tot_pv for s in pv_share] if tot_pv > 0 else [1 / len(pv_ids)] * len(pv_ids) if pv_ids else []

    def shares(t: datetime) -> list[float]:
        """Each array's part of the direct sun that hour; a roof under snow has none."""
        free = [0.0 if e in (snow or {}) and t.astimezone(tz).date() in snow[e]["days"] else s for e, s in zip(pv_ids, pv_share)]
        return [s / sum(free) for s in free] if sum(free) > 0 else [0.0] * len(free) if snow else pv_share

    factors = {day: scale(sum(p["load"] / p["n"] for p in prof_of(day).values()), kwh) for day, kwh in (load_shift or {}).items()}

    # The local days on which each appliance has a run set.
    run_days = {e: {t.astimezone(tz).date() for t, wh in runs.items() if wh > 0} for e, runs in (appliances or {}).items()}
    extra: dict[datetime, float] = {}

    # Forecast hours first as plain numbers, so the battery can run through them in order.
    future: list[tuple[datetime, float, float, dict[str, float]] | tuple[datetime, None, None, None]] = []
    said: list[tuple[float, float]] = []  # tomorrow's load per hour: as forecast, and without the temperature
    for t in _hours(yesterday, day_after):
        if t <= current:
            continue
        day = t.astimezone(tz).date()
        p = prof_of(day).get(t.astimezone(tz).hour)
        fc = forecast_wh.get(t)
        if p is None and fc is None:
            future.append((t, None, None, None))
            continue
        planned = [e for e, days in run_days.items() if day in days]
        if empty is not None and p and house_empty and empty(t):
            # Nobody is at home: what always runs, and the heat pump as usual.
            heat = p["cons"][cons_ids.index(hp)] / p["n"] * factors.get(day, 1.0) if hp else 0.0
            other = max(0.0, p["load"] / p["n"] - (p["cons"][cons_ids.index(hp)] / p["n"] if hp else 0.0))
            part = min(1.0, house_empty["w"] / other) if other > 0 else 0.0
            load = other * part + heat
            cons = {e: heat if e == hp else p["cons"][i] / p["n"] * part for i, e in enumerate(cons_ids)}
            if add_runs and planned:
                extra[t] = sum((appliances or {})[e].get(t, 0.0) for e in planned)
                load += extra[t]
                for e in planned:
                    if e in cons:
                        cons[e] = (appliances or {})[e].get(t, 0.0)
            if day == today.date() + timedelta(days=1):
                said.append((load, load))
            future.append((t, load, fc or 0.0, cons))
            continue
        usual = sum(p["app"].get(e, 0.0) for e in planned) / p["n"] if p else 0.0
        load = max(0.0, p["load"] / p["n"] - usual) * factors.get(day, 1.0) if p else 0.0
        cons = {e: (p["cons"][i] / p["n"] if p else 0.0) for i, e in enumerate(cons_ids)}
        if add_runs and planned:
            extra[t] = sum((appliances or {})[e].get(t, 0.0) for e in planned)
            load += extra[t]
            for e in planned:
                if e in cons:
                    cons[e] = (appliances or {})[e].get(t, 0.0)
        if p and day == today.date() + timedelta(days=1):
            said.append((load, max(0.0, p["load"] / p["n"] - usual) + extra.get(t, 0.0)))
        future.append((t, load, fc or 0.0, cons))

    reserve = float(conf.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE))
    known = [(t, pv, load) for t, load, pv, _ in future if load is not None]
    left = [(pv, load) for _, pv, load in known]
    # Each storage's settings and what is known of it; the first ones have no id.
    now_of = {"battery": {"soc": battery_soc_now, "hold": bat_hold, "charge": bat_charge},
              "balcony": {"soc": bank_soc_now, "fc": bank_fc, "first": bank_first}, **(more or {})}
    all_bats = {x.get("id", "battery") if x is not conf else "battery": x for x in homes(conf)}
    all_banks = {x.get("id", "balcony") if x is not conf else "balcony": x for x in plants(conf)}
    bats = {k: x for k, x in all_bats.items()
            if x.get(CONF_BATTERY_POWER) and x.get(CONF_BATTERY_CAPACITY) and now_of.get(k, {}).get("soc") is not None}
    banks = {k: x for k, x in all_banks.items()
             if bank_power(x) and x.get(CONF_BALCONY_CAPACITY) and now_of.get(k, {}).get("soc") is not None}
    run_battery, run_bank = "battery" in bats, "balcony" in banks
    fcs: dict[str, Series] = {k: fc for k in all_banks if (fc := now_of.get(k, {}).get("fc"))}
    guessed = {k: part for k, x in banks.items() if k not in fcs and (part := _module_part(conf, means, bank_pv(x))) is not None}
    if guessed:
        # With roofs under snow more of what is left comes from the modules.
        free = {t: sum(s for e, s in zip(pv_ids, pv_share) if not (snow and e in snow and t.astimezone(tz).date() in snow[e]["days"])) for t, _, _ in known}
        for k, part in guessed.items():
            fcs[k] = {t: pv * part / (part + (1 - part) * (free[t] if pv_ids else 1)) if part > 0 else 0.0 for t, pv, _ in known}
    bank_fc = fcs.get("balcony")

    want = [max(0.0, (car_sun or {}).get(t, 0.0)) for t, _, _ in known]
    taken = [0.0] * len(known)
    avail = [0.0] * len(known)
    need = [max(0.0, (car_grid or {}).get(t, 0.0)) for t, _, _ in known]

    def held_in(key: str) -> list[bool] | None:
        hold = now_of[key].get("hold")
        return [t in hold for t, _, _ in known] if hold else None

    def charged_in(key: str) -> list[float] | None:
        charge = now_of[key].get("charge")
        return [max(0.0, charge.get(t, 0.0)) for t, _, _ in known] if charge else None

    def bat_store(key: str) -> Store:
        x = bats[key]
        return Store(now_of[key]["soc"], float(x[CONF_BATTERY_CAPACITY]), float(x.get(CONF_BATTERY_RESERVE, DEFAULT_BATTERY_RESERVE)),
                     x.get(CONF_BATTERY_MAX_DISCHARGE), float(x.get(CONF_BATTERY_EFFICIENCY, 100)) / 100,
                     top=float(x.get(CONF_BATTERY_SOC_LIMIT) or 100), held=held_in(key), grid_w=charged_in(key))

    def bank_store(key: str) -> Store:
        x, fc = banks[key], fcs.get(key)
        return Store(now_of[key]["soc"], float(x[CONF_BALCONY_CAPACITY]), float(x.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)),
                     x.get(CONF_BALCONY_MAX_DISCHARGE), float(x.get(CONF_BALCONY_EFFICIENCY, 100)) / 100,
                     [fc.get(t, 0.0) for t, _, _ in known] if fc else None, top=float(x.get(CONF_BALCONY_MAX_SOC) or 100),
                     charge_only=[pv > 0 for _, pv, _ in known] if fc and now_of[key].get("first") else None)

    def run(stores: dict[str, Store], with_car: bool = False) -> None:
        """The storages of one kind through the forecast; what they take or give is gone for the next ones."""
        co: list[float] | None = [] if with_car else None
        ao: list[float] | None = [] if with_car else None
        car = {"car_w": want, "first_until": bat_first, "car_out": co, "avail_out": ao, "car_grid_w": need, "car_help_from": car_help} if with_car else {}
        gos: list[list[float]] = []
        if len(stores) == 1:
            (s,), go = stores.values(), []
            sims, gos = [_alone(s, left, grid_out=go, **car)], [go]
        else:
            sims = simulate_pool(list(stores.values()), left, grid_out=gos, **car)
        for key, sim, go in zip(stores, sims, gos):
            # What it charges from the grid comes from the grid: it takes no sun from the next one.
            left[:] = [(pv + min(0.0, flow + g), load - max(0.0, flow)) for (pv, load), (_, flow), g in zip(left, sim, go)]
            sim_of[key] = {t: r for (t, _, _), r in zip(known, sim)}
        if co is not None and ao is not None:
            taken[:], avail[:] = co, ao
            left[:] = [(pv - c, load) for (pv, load), c in zip(left, co)]

    def car_alone() -> None:
        """Without a home battery the car takes its sun from what is left."""
        avail[:] = [max(0.0, pv - load) for pv, load in left]
        taken[:] = [min(w, a) for w, a in zip(want, avail)]
        left[:] = [(pv - c, load) for (pv, load), c in zip(left, taken)]

    sim_of: dict[str, dict[datetime, tuple[float, float]]] = {}  # each storage's (level, power) per hour
    fed = {k: bank_store(k) for k in banks if fcs.get(k)}  # filled by their own modules
    from_house = {k: bank_store(k) for k in banks if not fcs.get(k)}
    # The balcony modules fill their own storage first; then the car and the home battery share
    # the sun (the battery first below ``bat_first``); a storage charged from the house network comes last.
    if fed:
        run(fed)
    alone: dict[datetime, float] = {}
    if bats:
        before = list(left)
        stores = {k: bat_store(k) for k in bats}
        run(stores, with_car=True)
        if run_battery and (any(c > 0.5 for c in taken) or any(need)):
            # The same battery without the car: what its plan changes for it.
            sim = _alone(stores["battery"], before) if len(stores) == 1 else simulate_pool(list(stores.values()), before)[list(stores).index("battery")]
            alone = {t: r[0] for (t, _, _), r in zip(known, sim)}
    elif from_house:
        run(from_house, with_car=True)
    else:
        car_alone()
    if bats and from_house:
        run(from_house)
    battery, bank = sim_of.get("battery", {}), sim_of.get("balcony", {})
    car_at = {t: (c, a) for (t, _, _), c, a in zip(known, taken, avail)}
    need_at = {t: n for (t, _, _), n in zip(known, need)}

    known_ahead = getattr(price_at, "ahead", lambda t: True)
    future_by_t = {f[0]: f for f in future}
    # Hours whose sums had to take a power where a counter is set up (none without counters).
    roles = _meter_roles(conf)
    from_power = {t: got for t in past if (got := _sources_at(roles, means, t))} if roles else None
    hours: list[dict[str, Any]] = []
    ahead: list[tuple[dict[str, Any], float]] = []  # forecast hours with the car's sun
    for t in _hours(yesterday, day_after):
        if t < current:
            inp, snap = past.get(t, (None, None))
            hours.append(_hour_entry(t, tz, "past", inp, snap if snap and snap.house is not None else None, price_at(t)))
            if inp is not None and (boxes := ev_boxes_at(conf, means, t)):
                hours[-1]["ev_boxes"] = boxes
            if inp is not None and (socs := ev_socs_at(conf, means, t)):
                hours[-1]["ev_socs"] = socs
            if from_power and t in from_power:
                hours[-1]["from_power"] = from_power[t]
        elif t == current:
            hours.append(_hour_entry(t, tz, "now", None, None))
        else:
            _, load, pv_total, cons = future_by_t[t]
            if load is None:
                hours.append(_hour_entry(t, tz, "forecast", None, None))
                continue
            soc_after, flow = battery.get(t, (None, 0.0))
            bank_soc, bank_flow = bank.get(t, (None, 0.0))
            # The balcony modules' part of the sun reaches the house through their storage.
            own = bank_pv(conf)
            parts = shares(t)
            mods_of = _modules_at({bank_pv(x): fcs.get(k) or {} for k, x in all_banks.items() if bank_pv(x)}, t, pv_total, any(parts))
            mods = sum(mods_of.values())
            # The sun the car's plan takes is used in the house, like a car charging there.
            car, for_car = car_at.get(t, (0.0, 0.0))
            car += need_at.get(t, 0.0)
            inp = Inputs(
                grid=round(load + car - pv_total - flow - bank_flow - sum(sim_of[k].get(t, (None, 0.0))[1] for k in sim_of if k not in ("battery", "balcony")), 3),
                pv={**{e: (pv_total - mods) * parts[i] for i, e in enumerate(pv_ids)}, **mods_of},
                bank_pv=own,
                battery=flow if run_battery else None,
                battery_soc=soc_after,
                bank=bank_flow + mods_of.get(own, 0.0) if own or run_bank else None,
                bank_soc=bank_soc,
                ev=car,
                consumers=cons,
                more=[Cell(id=k, w=r[1] + (mods_of.get(bank_pv(x), 0.0) if balcony else 0.0), soc=r[0], balcony=balcony, pv=bank_pv(x) if balcony else None)
                      for xs, balcony in ((all_bats, False), (all_banks, True)) for k, x in xs.items()
                      if x is not conf and (x.get(CONF_BATTERY_POWER) or bank_power(x)) for r in [sim_of.get(k, {}).get(t, (None, 0.0))]],
            )
            entry = _hour_entry(t, tz, "forecast", inp, compute(inp), price_at(t))
            # What the car could take: solar left after the house and, below its level, the home battery.
            entry["surplus"] = round(for_car, 1)
            # What other devices could take: solar left after the house and the car.
            entry["spare"] = round(max(0.0, pv_total - load - car_at.get(t, (0.0, 0.0))[0]), 1)
            if not known_ahead(t):
                entry["price_known"] = False
            if t in extra:
                entry["appliances_w"] = round(extra[t], 1)
            hours.append(entry)
            ahead.append((entry, car_at.get(t, (0.0, 0.0))[0]))

    def day_entries(day: datetime, of: dict[datetime, tuple[Inputs, Snapshot]] = past) -> list[tuple[datetime, Snapshot]]:
        return [(t, of[t][1]) for t in _hours(day, (day + timedelta(days=1)).replace(tzinfo=tz)) if t in of]

    def pv_by(day: datetime) -> dict[str, float]:
        """Wh of each PV system over the hours of a day."""
        out: dict[str, float] = {}
        for t in _hours(day, (day + timedelta(days=1)).replace(tzinfo=tz)):
            if t in past:
                for e, w in past[t][0].pv.items():
                    out[e] = out.get(e, 0.0) + max(0.0, w or 0.0)
        return out

    def fc_kwh(day: datetime) -> float | None:
        vals = [forecast_wh[t] for t in _hours(day, (day + timedelta(days=1)).replace(tzinfo=tz)) if t in forecast_wh]
        return round(sum(vals) / 1000, 2) if vals else None

    def own_fc_kwh(day: datetime) -> float | None:
        """The balcony modules' part of ``fc_kwh``; None when it is not known for the whole day."""
        sun = [t for t in _hours(day, (day + timedelta(days=1)).replace(tzinfo=tz)) if forecast_wh.get(t, 0.0) > 0]
        of = [fcs.get(k) for k, x in all_banks.items() if x.get(CONF_BALCONY_PV)] if len(all_banks) > 1 else [bank_fc]
        if not of or not sun or any(not fc or t not in fc for t in sun for fc in of):
            return None
        return round(sum(min(forecast_wh[t], sum(fc[t] for fc in of)) for t in sun) / 1000, 2)

    def left_kwh() -> float | None:
        """The sun still to come today: the rest of the running hour and the hours after it."""
        ahead = [(t, forecast_wh[t]) for t in _hours(current.astimezone(tz), (today + timedelta(days=1)).replace(tzinfo=tz)) if t in forecast_wh]
        return round(sum(wh * min(1.0, (t + HOUR - now) / HOUR) for t, wh in ahead) / 1000, 2) if forecast_wh else None

    tomorrow = (today + timedelta(days=1)).replace(tzinfo=tz)
    outlook = _battery_outlook(hours, today, tz, reserve) if run_battery else None
    if outlook is not None:
        outlook["car"] = _car_note(hours, car_at, alone, tz)
    result = {
        "anomalies": _anomalies(shape, cons_ids, today, current, tz, away),
        "empty": house_empty,
        "battery_outlook": outlook,
        "bank_outlook": _battery_outlook(hours, today, tz, float(conf.get(CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)), "bank_soc") if run_bank else None,
        **({"outlooks": {k: _battery_outlook([{**h, "soc": (h.get("store_socs") or {}).get(k)} for h in hours], today, tz,
                                             float(x.get(CONF_BATTERY_RESERVE if k in bats else CONF_BALCONY_RESERVE, DEFAULT_BATTERY_RESERVE)), "soc")
                         for k, x in {**bats, **banks}.items() if x is not conf}} if len(all_bats) + len(all_banks) > 2 else {}),
        "hours": hours,
        "now_index": next((i for i, h in enumerate(hours) if h["kind"] == "now"), None),
        "totals": {
            "yesterday": _totals(day_entries(yesterday), price_at, feed_at, tz, pv_by(yesterday), day_entries(yesterday, shape), from_power),
            "today": _totals(day_entries(today), price_at, feed_at, tz, pv_by(today), day_entries(today, shape), from_power),
        },
        # Yesterday up to the hour today has reached: what today is compared with.
        "yesterday_so_far": _totals([(t, s) for t, s in day_entries(yesterday) if t.astimezone(tz).hour < now.astimezone(tz).hour], price_at, feed_at, tz),
        "forecast": {
            "today_pv_kwh": fc_kwh(today),
            **({"today_own_pv_kwh": own} if (own := own_fc_kwh(today)) is not None else {}),
            "tomorrow_pv_kwh": fc_kwh(tomorrow),
            "left_pv_kwh": left_kwh(),
            "has_solar_forecast": bool(forecast_wh),
            "profile_days": PROFILE_DAYS,
            # Per forecast day: the kind of day and how many earlier days of that kind its load is the mean of
            # (kind None: the plain last days).
            "profile": {name: _profile_info(profiles, workday, today.date() + timedelta(days=i), plain)
                        for i, name in enumerate(("today", "tomorrow"))},
            "load_hits": hits,
            # Tomorrow's load without the car; None while an hour of it is unknown.
            "load_tomorrow": {"kwh": round(sum(x for x, _ in said) / 1000, 2), "plain_kwh": round(sum(x for _, x in said) / 1000, 2)}
            if said and len(said) == len(_hours(today + timedelta(days=1), day_after)) else None,
        },
        # Powers without any hour; the counters are named apart (meters_missing), so none is told twice.
        "missing": sorted(e for e in _power_ids(conf) if not means.get(e)),
        # Counters set up that have no hour at all in the range: everything comes from their power.
        **({"meters_missing": sorted(r.meter for r in roles if not means.get(r.meter))} if roles else {}),
    }
    if devices:
        result["device_runs"] = device_runs(ahead, devices)
    return result


def load_hits(load: dict[date, dict[int, float]], workday: dict[date, bool], today: date,
              log: LoadLog | None = None, by_kind: dict[date, bool] | None = None) -> dict[str, Any] | None:
    """How close the load forecast came on the last HIT_DAYS days, made as it would have been made
    the day before them, by the kind of day and as the plain mean of the last days.

    ``load``: the house without the car per day and local hour (W). Only full days count, without
    planned appliance runs. None without three such days.
    ``*_pct`` compares the days' sums, ``*_hour_pct`` every hour: a sum can fit although the
    load came at another time, and battery and car are planned by the hour. ``fc_*`` is the
    forecast itself: from the days picked then (``by_kind``: per day whether those of the same kind; see
    ``LoadCourse.picked``), moved by the temperature measured that day (``log``) with what was learnt by then.
    """
    full = {d for d, hours in load.items() if len(hours) >= 20}

    def guess(days: list[date]) -> dict[int, float]:
        out: dict[int, list[float]] = {}
        for d in days:
            for h, w in load.get(d, {}).items():
                out.setdefault(h, []).append(w)
        return {h: sum(v) / len(v) for h, v in out.items()}

    rows = []
    hour_off = {"typed": 0.0, "plain": 0.0, "fc": 0.0}  # kWh beside the forecast, hour by hour
    for k in range(HIT_DAYS, 0, -1):
        day = today - timedelta(days=k)
        if day not in full:
            continue
        before = {d for d in full if d < day}
        same, last = profile_days(day, workday, before)[day], [d for d in plain_days(day) if d in before]
        typed, plain = guess(same), guess(last)
        days, base = (same, typed) if (by_kind or {}).get(day, True) else (last, plain)
        row = log.rows.get(day.isoformat()) if log is not None else None
        shift = log.shifts(day, days, {day: row[0]}).get(day) if row else None
        factor = scale(sum(base.values()), shift or 0.0)
        fc = {h: w * factor for h, w in base.items()}
        hours = [h for h in load[day] if h in typed and h in plain]
        if len(hours) < 20:
            continue
        actual = sum(load[day][h] for h in hours) / 1000
        for key, guessed in (("typed", typed), ("plain", plain), ("fc", fc)):
            hour_off[key] += sum(abs(guessed[h] - load[day][h]) for h in hours) / 1000
        rows.append({"day": day.isoformat(), "kwh": round(actual, 2), "typed_kwh": round(sum(typed[h] for h in hours) / 1000, 2),
                     "plain_kwh": round(sum(plain[h] for h in hours) / 1000, 2),
                     "fc_kwh": round(sum(fc[h] for h in hours) / 1000, 2), "free": not workday.get(day, day.weekday() < 5)})
    total = sum(r["kwh"] for r in rows)
    if len(rows) < MIN_TYPE_DAYS or total <= 0:
        return None

    def off(key: str) -> float:
        return round(sum(abs(r[key] - r["kwh"]) for r in rows) / total * 100, 1)

    return {"days": rows, "typed_pct": off("typed_kwh"), "plain_pct": off("plain_kwh"), "fc_pct": off("fc_kwh"),
            **{f"{key}_hour_pct": round(kwh / total * 100, 1) for key, kwh in hour_off.items()}}


def _profile_info(profiles: dict[date, list[date]] | None, workday: dict[date, bool] | None, day: date,
                  plain: list[date]) -> dict[str, Any]:
    days = (profiles or {}).get(day, plain)
    kind = (workday or {}).get(day)
    if days == plain or kind is None:
        return {"kind": None, "days": len(plain)}
    return {"kind": "work" if kind else "free", "days": len(days)}


def device_runs(ahead: list[tuple[dict[str, Any], float]], devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """When each switched device would run in the forecast, hour by hour.

    Per hour the devices share what would go to the grid, as the live control does it: the ones
    before the car also get the car's sun (``ahead``: forecast hour, the car's sun in W). What they
    take stays out of the hours' sums, because the learned load already holds their usual runs.
    """
    runs = [{"id": d["id"], "name": d["name"], "need_w": d["need_w"], "hours": [], "kwh": 0.0} for d in devices]
    for entry, car_sun in ahead:
        snap = entry.get("snapshot")
        if not snap:
            continue
        group = [Device(key=d["id"], need_w=d["need_w"], draw_w=0.0, on=False, before_car=d["before_car"]) for d in devices]
        want = allocate(snap.get("grid_export") or 0.0, snap.get("battery_discharge") or 0.0, group,
                        Car(by_sun=car_sun > 0, w=car_sun))
        for run in runs:
            if want.get(run["id"]):
                run["hours"].append(entry["t"])
                run["kwh"] += run["need_w"] / 1000
    for run in runs:
        run["kwh"] = round(run["kwh"], 2)
    return runs


def _anomalies(
    past: dict[datetime, tuple[Inputs, Snapshot]], cons_ids: list[str], today: datetime, current: datetime, tz: tzinfo,
    away: Collection[date] = (),
) -> dict[str, Any]:
    """Today against the earlier days: standby load, energy so far and consumers that keep running.

    Only finished hours count. Each part is None without enough earlier days to compare with.
    """
    utc = dt_util.UTC
    t0 = today.astimezone(utc)
    days = [datetime(d.year, d.month, d.day, tzinfo=tz) for d in plain_days(today.date(), away)]

    def house(t: datetime) -> float | None:
        snap = past.get(t, (None, None))[1]
        return None if snap is None or snap.house is None else max(0.0, snap.house - snap.ev)

    def night_min(day: datetime) -> float | None:
        vals = [v for t in _hours(day, day.replace(hour=5)) if (v := house(t)) is not None]
        return min(vals) if len(vals) >= 3 else None

    # Standby load of the last complete night (today's once 5 am has passed) against the nights before.
    last = today if current >= today.replace(hour=5).astimezone(utc) else days[0]
    earlier = [v for d in days if d < last and (v := night_min(d)) is not None]
    tonight = night_min(last)
    base = {"w": round(tonight), "usual_w": round(sorted(earlier)[len(earlier) // 2])} if tonight is not None and len(earlier) >= MIN_DAYS else None

    # House energy (without the car) from midnight to now against the same hours on earlier days.
    elapsed = list(_hours(today, current.astimezone(tz)))
    usage = None
    if elapsed:
        now_kwh = [house(t) for t in elapsed]
        before = []
        for d in days:
            vals = [house(t) for t in _hours(d, d + (current - t0))]
            if vals and all(v is not None for v in vals):
                before.append(sum(vals) / 1000)  # type: ignore[arg-type]
        if all(v is not None for v in now_kwh) and len(before) >= MIN_DAYS:
            usage = {"kwh": round(sum(now_kwh) / 1000, 2), "usual_kwh": round(sum(before) / len(before), 2), "hours": len(elapsed)}  # type: ignore[arg-type]

    # Consumers running for hours without a break, longer than on any earlier day.
    def watts(t: datetime, e: str) -> float | None:
        inp = past.get(t, (None, None))[0]
        return None if inp is None else inp.consumers.get(e)

    runs = []
    for i, e in enumerate(cons_ids):
        n, t = 0, current - timedelta(hours=1)
        while n < 48 and (w := watts(t, e)) is not None and w >= ON_W:
            n += 1
            t -= timedelta(hours=1)
        longest = []
        for d in days:
            best = cur = 0
            seen = False
            for t in _hours(d, (d + timedelta(days=1)).replace(tzinfo=tz)):
                w = watts(t, e)
                seen = seen or w is not None
                cur = cur + 1 if w is not None and w >= ON_W else 0
                best = max(best, cur)
            if seen:
                longest.append(best)
        if n and len(longest) >= MIN_DAYS and n > max(longest) and max(longest) < 20:  # always-on devices aside
            runs.append({"i": i, "id": e, "hours": n, "usual_h": max(longest)})
    return {"base_load": base, "usage": usage, "runs": runs}


def _empty_house(prof: dict[int, dict[str, Any]], days: list[dict[int, dict[str, Any]]], hp: int | None) -> dict[str, float] | None:
    """What the house needs with nobody in it, without the car: its usual lowest hour of the night (W, without the
    heat pump), that over a day with the heat pump as usual (kWh), and a normal day (kWh). None without enough days."""
    lows = []
    for hours in days:
        night = [q["load"] / q["n"] - (q["cons"][hp] / q["n"] if hp is not None else 0.0) for h, q in hours.items() if h < 5]
        if len(night) >= 3:
            lows.append(max(0.0, min(night)))
    if len(lows) < MIN_DAYS or len(prof) < 20:
        return None
    w = sorted(lows)[len(lows) // 2]
    heat = sum(q["cons"][hp] / q["n"] for q in prof.values()) if hp is not None else 0.0
    return {"w": round(w, 1), "day_kwh": round((w * 24 + heat) / 1000, 2), "usual_kwh": round(sum(q["load"] / q["n"] for q in prof.values()) / 1000, 2)}


def _alone(s: Store, hours: list[tuple[float, float]], **more: Any) -> list[tuple[float, float]]:
    """One storage by itself through the hours."""
    return simulate_battery(s.soc, s.capacity_kwh, s.reserve, hours, max_discharge_w=s.max_discharge_w, efficiency=s.efficiency,
                            max_charge_w=s.max_charge_w, top=s.top, held=s.held, grid_w=s.grid_w, charge_only=s.charge_only, **more)


def _modules_at(fcs: dict[str, Series], t: datetime, pv_total: float, others: bool) -> dict[str, float]:
    """The part of an hour's sun (W) each balcony plant's modules behind a storage make: their own forecast,
    together never more than there is. Without any ``others`` making sun that hour it is all theirs."""
    want = [max(0.0, fc.get(t, 0.0)) for fc in fcs.values()]
    if len(want) == 1:
        return {next(iter(fcs)): pv_total if not others else min(pv_total, want[0])}
    if not others or sum(want) > pv_total:
        weights = want if any(want) else [1.0] * len(want)
        return {e: pv_total * w / sum(weights) for e, w in zip(fcs, weights)}
    return dict(zip(fcs, want))


def _module_part(conf: dict[str, Any], means: dict[str, Series], own_id: str | None = None) -> float | None:
    """Which part of all the sun the modules behind a balcony storage (else the first one) make; None without data."""
    own_id = own_id or bank_pv(conf)
    own = _pv_series(conf, means, own_id or "")
    others = [_pv_series(conf, means, e) for e in all_pv(conf) if e != own_id]
    if not others:
        return 1.0
    made = sum(max(0.0, w) for t, w in own.items() if any(t in o for o in others))
    rest = sum(max(0.0, o.get(t, 0.0)) for t in own for o in others)
    return made / (made + rest) if made > 0 and rest > 0 else None


def _battery_outlook(hours: list[dict[str, Any]], today: datetime, tz: tzinfo, reserve: float, key: str = "battery_soc") -> dict[str, Any]:
    """Charge level at the last sunny forecast hour today, and when the reserve is reached."""
    day = today.date().isoformat()
    fc = [h for h in hours if h["kind"] == "forecast" and h.get("snapshot")]
    today_fc = [h for h in fc if h["day"] == day]
    sunny = [h for h in today_fc if h["snapshot"]["pv_total"] > 0]
    peak = max((h[key] for h in today_fc if h[key] is not None), default=None)
    # When it gets there: the end of the first hour at the peak.
    peak_at = next((h["hour"] + 1 for h in today_fc if peak is not None and h[key] is not None and h[key] >= peak - 0.05), None)
    empty = next((h for h in fc if h[key] is not None and h[key] <= reserve + 0.5), None)
    return {
        "soc_sunset": round(sunny[-1][key], 1) if sunny else None,
        "sunset_hour": sunny[-1]["hour"] + 1 if sunny else None,
        "soc_peak_today": round(peak, 1) if peak is not None else None,
        "peak_hour": peak_at,
        "reserve_at": {"day": empty["day"], "hour": empty["hour"]} if empty else None,
        "reserve": reserve,
    }


def _car_note(hours: list[dict[str, Any]], car_at: dict[datetime, tuple[float, float]], alone: dict[datetime, float],
              tz: tzinfo) -> dict[str, Any] | None:
    """The first forecast day the car's plan takes sun on: how much, and the home battery's highest
    level that day with the car and without it (and when it gets there)."""
    fc = [h for h in hours if h["kind"] == "forecast" and h.get("battery_soc") is not None]
    for day in dict.fromkeys(h["day"] for h in fc):
        rows = [h for h in fc if h["day"] == day]
        at = [datetime.fromisoformat(h["t"]) for h in rows]
        sun = sum(car_at.get(t, (0.0, 0.0))[0] for t in at) / 1000
        if sun < 0.5:
            continue

        def top(levels: list[float | None]) -> tuple[float | None, int | None]:
            known = [(v, h["hour"]) for v, h in zip(levels, rows) if v is not None]
            if not known:
                return None, None
            peak = max(v for v, _ in known)
            return round(peak, 1), next(hr + 1 for v, hr in known if v >= peak - 0.05)

        peak, hour = top([h["battery_soc"] for h in rows])
        without, hour_without = top([alone.get(t) for t in at])
        return {"day": day, "sun_kwh": round(sun, 1), "peak": peak, "peak_hour": hour,
                "peak_without": without, "peak_hour_without": hour_without}
    return None


def _power_ids(conf: dict[str, Any]) -> list[str]:
    ids = [conf.get(CONF_GRID_POWER), *store_powers(conf)]
    ids += [power for _, power in ev_pairs(conf) if power] + all_pv(conf) + conf.get(CONF_CONSUMERS, [])
    return [i for i in dict.fromkeys(ids) if i]


class Role(NamedTuple):
    """A counter (kWh) in the settings: the power it stands next to, and its part."""

    meter: str
    power: str | None
    role: str
    lumps: bool  # a catch-up after a gap counts on its own (else only with one of both grid counters)
    unit: str = ""  # the id of a further storage; its two counters are a pair of their own


GRID_ROLES = frozenset({"grid_import", "grid_export"})
METER_ROLES = frozenset({*GRID_ROLES, "battery_charge", "battery_discharge", "balcony_charge", "balcony_discharge", "pv", "ev", "consumer"})


def _meter_roles(conf: dict[str, Any]) -> list[Role]:
    """Every counter the hours can be read from, the grid's first; a counter in two places counts in the first."""
    roles: list[Role] = []
    grid = conf.get(CONF_GRID_POWER)
    for key, role in ((CONF_GRID_IMPORT_ENERGY, "grid_import"), (CONF_GRID_EXPORT_ENERGY, "grid_export")):
        if meter := conf.get(key):
            roles.append(Role(meter, grid, role, True))
    # A storage's counters only as a pair and only next to its power sensor, as _pair_at reads them.
    for x, power, keys, name in (*((h, h.get(CONF_BATTERY_POWER), (CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY), "battery") for h in homes(conf)),
                                 *((p, bank_power(p), (CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY), "balcony") for p in plants(conf))):
        if power and all(x.get(k) for k in keys):
            unit = "" if x is conf else x["id"]
            roles += [Role(x[keys[0]], power, f"{name}_charge", False, unit), Role(x[keys[1]], power, f"{name}_discharge", False, unit)]
    extras = conf.get(CONF_PV_EXTRAS) or {}
    for pv in all_pv(conf):
        if meter := (extras.get(pv) or {}).get("energy"):
            roles.append(Role(meter, pv, "pv", False))
    for meter, power in ev_pairs(conf):
        if meter:
            roles.append(Role(meter, power, "ev", True))
    devices = conf.get(CONF_CONSUMER_METERS) or {}
    for device in conf.get(CONF_CONSUMERS, []):
        if meter := devices.get(device):
            roles.append(Role(meter, device, "consumer", True))
    seen: set[str] = set()
    return [r for r in roles if not (r.meter in seen or seen.add(r.meter))]


def _sources_at(roles: list[Role], means: dict[str, Series], t: datetime) -> list[str]:
    """The counters whose hour the sums took from the power: no value of theirs, but one of the power.

    A storage's counters count only as a pair: one without a value leaves both to the power."""
    has = lambda e: t in means.get(e, {})  # noqa: E731
    pairs: dict[tuple[str, str], list[str]] = {}
    for r in roles:
        if r.role.endswith(("_charge", "_discharge")):
            pairs.setdefault((r.role.rsplit("_", 1)[0], r.unit), []).append(r.meter)
    out = []
    for r in roles:
        pair = pairs.get((r.role.rsplit("_", 1)[0], r.unit)) if r.role.endswith(("_charge", "_discharge")) else None
        counted = all(has(m) for m in pair) if pair else has(r.meter)
        if not counted and r.power and has(r.power):
            out.append(r.meter)
    return out


COARSE_GAP = timedelta(hours=23)
COARSE_MIN_ROWS = 3


def coarse_rows(times: Iterable[datetime]) -> set[datetime]:
    """Rows of a statistic that holds one row a day instead of one an hour (a daily import).

    A run of at least three rows, each a day or more from the next one: such a row is the whole
    day, not one hour, so it must not be taken for the mean of its hour. A single gap, as after
    a restart, is not a run and stays what it is.
    """
    ordered = sorted(set(times))
    # A row of the daily kind is a day or more from both its neighbours: the first hour after a run of days,
    # or the last one before it, has an hour on one side and stays what it is.
    alone = [(i == 0 or t - ordered[i - 1] >= COARSE_GAP) and (i == len(ordered) - 1 or ordered[i + 1] - t >= COARSE_GAP) for i, t in enumerate(ordered)]
    out: set[datetime] = set()
    run: list[datetime] = []
    for t, solo in zip(ordered, alone):
        if solo:
            run.append(t)
            continue
        if len(run) >= COARSE_MIN_ROWS:
            out.update(run)
        run = []
    if len(run) >= COARSE_MIN_ROWS:
        out.update(run)
    return out


RESET_SHARE = 0.1  # a counter that falls below this share of its last value has started over
DEBT_SPAN = timedelta(hours=24)  # how long a small fall is taken off the hours after it


def _row_time(row: dict[str, Any]) -> datetime:
    start = row["start"]
    return dt_util.as_utc(start) if isinstance(start, datetime) else dt_util.utc_from_timestamp(start)


def normalize_changes(rows: Iterable[dict[str, Any]]) -> list[tuple[datetime, float]]:
    """A counter's kWh per hour (``change``) without the falls a counter cannot have.

    Home Assistant only takes a fall below 90 % for a new cycle of a total_increasing counter;
    smaller ones (a meter that corrects itself) stay in the sum as a negative hour. Such a fall
    is taken off the hours after it, for 24 hours at most, so the sum stays what the meter says.
    A counter of the ``total`` kind without last_reset falls to about zero each day: that is a
    new start (the state below a tenth of the one before), and that hour counts nothing.
    Rows need ``start`` and ``change``; ``state`` tells a new start from a correction.
    """
    out: list[tuple[datetime, float]] = []
    prev_state: float | None = None
    debt, since = 0.0, None
    for r in sorted(rows, key=_row_time):
        t, change, state = _row_time(r), r.get("change"), r.get("state")
        if change is not None:
            if since is not None and t - since > DEBT_SPAN:
                debt, since = 0.0, None
            if change < 0:
                if not (state is not None and prev_state is not None and state < RESET_SHARE * prev_state):
                    debt -= change
                    since = since or t
                change = 0.0
            elif debt > 0:
                take = min(debt, change)
                change, debt = change - take, debt - take
                if debt <= 0:
                    debt, since = 0.0, None
            out.append((t, change))
        if state is not None:
            prev_state = state
    return out


def _meter_hours(rows: list[dict[str, Any]], power: Series, start: datetime | None = None, *, lumps: bool = True,
                 grid_lumps: Collection[datetime] | None = None) -> tuple[Series, set[datetime]]:
    """meter_series, and the hours it kept that hold a whole gap."""
    times = sorted({_row_time(r) for r in rows})
    coarse = coarse_rows(times)
    before = dict(zip(times, [None, *times]))
    first = dt_util.as_utc(start) if start is not None else None
    out: Series = {}
    blocks: set[datetime] = set()
    for t, change in normalize_changes(r for r in rows if _row_time(r) not in coarse):
        p = before[t]
        if p is None:
            # Without a row before it, Home Assistant counts the first one from zero: the whole sum so far.
            if first is not None:
                continue
        elif t - p > HOUR:
            gap = [p + HOUR * k for k in range(1, int((t - p) / HOUR))]
            if any(h in power for h in gap) or (not lumps and t not in (grid_lumps or ())):
                continue
            blocks.add(t)
        if first is None or t >= first:
            out[t] = change * 1000
    return out, blocks


def meter_series(rows: list[dict[str, Any]], power: Series, *, start: datetime | None = None, lumps: bool = True,
                 grid_lumps: Collection[datetime] | None = None) -> Series:
    """A counter's kWh per hour as the mean power in W that hour.

    After a gap the first row holds everything counted since the row before it. That is kept only
    where the power sensor missed every hour of the gap too; where it has any of them, they would
    be counted twice and that hour comes from the power. Without ``lumps`` (PV and storages) such a
    row is kept only where both grid counters hold the same gap (``grid_lumps``): with the grid from
    its power, a PV or storage catch-up alone would put energy into the house that it never used.
    A counter with one row a day (see coarse_rows) gives no hours at all: its day would sit in
    one hour, and the other 23 are worked out from the house load, which counts the day twice.
    Falls are evened out (see normalize_changes). With ``start`` (the query began an hour earlier)
    only hours from ``start`` on are given, and a first row without one before it is dropped.
    """
    return _meter_hours(rows, power, start, lumps=lumps, grid_lumps=grid_lumps)[0]


# ---------------------------------------------------------------- Home Assistant side


async def async_statistics(
    hass: HomeAssistant, conf: dict[str, Any], start: datetime, end: datetime,
    power: set[str] | None = None, other: set[str] | None = None, meters: Collection[str] | None = None,
    supply: Any = None, period: str = "hour",
) -> dict[str, Series]:
    """Hourly means (``period``: "5minute" for the finer ones, powers only); powers converted to W by the recorder.

    Counters (see _meter_roles) as their kWh per hour in W, under their own id. ``meters``: the
    parts (METER_ROLES) to read, None for all, an empty set for none. Whether a catch-up after a
    gap counts goes by the power of the same part in this answer, as the hours are read later.
    ``supply`` (source.Supply): Zeitarchiv's counters, which take the place of Home Assistant's rows in the
    months it has in full; each hour comes from one of them. None leaves everything to Home Assistant.
    """
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    if power is None:
        power = set(_power_ids(conf)) | {conf.get(CONF_HOUSE_POWER)} - {None}
    if other is None:
        other = {*_store_socs(conf), conf.get(CONF_EV_SOC), conf.get(CONF_PRICE_ENTITY), *ev_socs(conf)} - {None}
    out: dict[str, Series] = {}
    for ids, units in ((power, {"power": "W"}), (other, None)):
        if not ids:
            continue
        rows = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, start, end, ids, period, units, {"mean"}
        )
        for eid, items in rows.items():
            out[eid] = {
                dt_util.utc_from_timestamp(r["start"]): r["mean"]
                for r in items
                if r.get("mean") is not None
            }
            # A power sensor with one row a day gives the mean of the day, not of its hour.
            # Not for the others (charge, price): a daily value of those is still what it says.
            if ids is power and period == "hour" and (coarse := coarse_rows(out[eid])):
                out[eid] = {t: w for t, w in out[eid].items() if t not in coarse}
    roles = [r for r in _meter_roles(conf) if meters is None or r.role in meters]
    if roles:
        # One hour more in front, to tell a gap from the start of the range. The state tells a counter
        # that starts over from one that corrects itself.
        rows = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, start - HOUR, end, {r.meter for r in roles}, "hour", {"energy": "kWh"}, {"change", "state"}
        )

        def hours() -> None:
            """Pure work on rows and series (a year of them is some hundred milliseconds): off the event loop."""
            nonlocal rows
            if supply is not None:
                rows = supply.combine(rows, out, start, end)
            blocks: dict[str, set[datetime]] = {}
            # The grid's first: the other catch-ups count only where both grid counters have one.
            for grid_first in (True, False):
                grid_lumps = set.intersection(*blocks.values()) if len(blocks) == 2 else set()
                for r in roles:
                    if (r.role in GRID_ROLES) is grid_first and r.meter in rows:
                        out[r.meter], blocks[r.role] = _meter_hours(rows[r.meter], out.get(r.power or "", {}), start,
                                                                    lumps=r.lumps, grid_lumps=grid_lumps)

        await hass.async_add_executor_job(hours)
    return out


def fine_slots(conf: dict[str, Any], means: dict[str, Series], tz: tzinfo) -> list[dict[str, Any]]:
    """Five-minute entries like the past hours of the timeline, from the powers alone.

    Counters are too coarse for such steps. So where the grid, a PV system, a storage or a car
    has no power values there is nothing to give, and the curves stay hourly. A device without
    them only leaves itself (and the rest, which would contain it) unknown.
    """
    if any(r.role != "consumer" and not means.get(r.power or "") for r in _meter_roles(conf)):
        return []
    meters = conf.get(CONF_CONSUMER_METERS) or {}
    unknown = any(meters.get(e) and not means.get(e) for e in conf.get(CONF_CONSUMERS, []))
    powers = set(_power_ids(conf)) | {conf.get(CONF_HOUSE_POWER)} - {None}
    out = []
    for t in sorted({t for e in powers for t in means.get(e, {})}):
        inp = _inputs_at(conf, means, t, counters=False)
        entry = _hour_entry(t, tz, "past", inp, compute(inp))
        entry["minute"] = t.astimezone(tz).minute
        if boxes := ev_boxes_at(conf, means, t):
            entry["ev_boxes"] = boxes
        if unknown:
            entry["snapshot"]["rest"] = None
        out.append(entry)
    return out


async def async_today_fine(hass: HomeAssistant, conf: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Today and at least the last 13 hours in five-minute steps, for the curves of the detail sheet (read only when one is open).

    The curves reach 12 hours back, in the morning into yesterday; the hour more is the one going on.
    """
    if "recorder" not in hass.config.components:
        return {"slots": []}
    start = min(dt_util.as_utc(dt_util.start_of_local_day(now)), dt_util.as_utc(now) - timedelta(hours=13))
    means = await async_statistics(hass, conf, start, now, meters=set(), period="5minute")
    return {"slots": fine_slots(conf, means, dt_util.get_default_time_zone())}


def forecast_sources(hass: HomeAssistant, conf: dict[str, Any]) -> list[str]:
    """The forecast entries chosen in the settings that still exist."""
    return sorted({eid for eid in conf.get(CONF_FORECAST_SOURCES) or [] if hass.config_entries.async_get_entry(eid) is not None})


async def async_dashboard_sources(hass: HomeAssistant) -> list[str]:
    """The forecast entries chosen in the energy dashboard: only a first proposal for the own choice."""
    try:
        from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

        prefs = (await async_get_manager(hass)).data or {}
    except Exception:  # noqa: BLE001 - energy not set up or changed: nothing to take over
        return []
    return sorted({
        eid
        for source in prefs.get("energy_sources") or []
        if source["type"] == "solar"
        for eid in source.get("config_entry_solar_forecast") or []
        if hass.config_entries.async_get_entry(eid) is not None
    })


async def async_forecast_status(hass: HomeAssistant, conf: dict[str, Any], coordinator: Any | None) -> dict[str, Any]:
    """For the settings: every solar forecast there is, with its own sum for tomorrow, and the chosen ones.

    tomorrow_kwh is what the Energy Center plans with: the chosen ones together, fitted to the own
    systems. ready is False while the Energy Center (re)loads and cannot tell yet.
    """
    from homeassistant.loader import IntegrationNotFound, async_get_integration  # noqa: PLC0415

    sources = forecast_sources(hass, conf)
    platforms = await _async_forecast_platforms(hass)
    day = dt_util.start_of_local_day() + timedelta(days=1, hours=12)
    start, end = dt_util.start_of_local_day(day), dt_util.start_of_local_day(day + timedelta(days=1))
    available = []
    for entry in hass.config_entries.async_entries(include_disabled=False):
        # A chosen one stays in the list while its integration is down.
        if entry.domain not in platforms and entry.entry_id not in sources:
            continue
        try:
            name = (await async_get_integration(hass, entry.domain)).name
        except IntegrationNotFound:
            name = entry.title
        series = await async_entry_forecast(hass, entry.entry_id) or {}
        hours = [wh for t, wh in series.items() if start <= t < end]
        available.append({
            "id": entry.entry_id, "domain": entry.domain, "name": name, "title": entry.title,
            "tomorrow_kwh": round(sum(hours) / 1000, 1) if hours else None, "today_left_kwh": _left_today_kwh(series),
            "noxcast": noxcast.status(hass, [entry.entry_id]),
        })
    available.sort(key=lambda x: (x["name"].casefold(), x["title"].casefold()))
    history = await coordinator.async_history() if coordinator else {}
    forecast = history.get("forecast") or {}
    return {"available": available, "sources": sources, "ready": coordinator is not None,
            "bank": await _async_bank_choices(hass, available, start, end),
            "tomorrow_kwh": forecast.get("tomorrow_pv_kwh") if forecast.get("has_solar_forecast") else None}


def _entry_entities(hass: HomeAssistant, entry_id: str) -> list[str]:
    """The energy sensors of a forecast entry, the one that stands for it first (tomorrow's yield where there is one)."""
    registry = er.async_get(hass)
    sensors = [e for e in er.async_entries_for_config_entry(registry, entry_id)
               if e.domain == "sensor" and not e.disabled_by and e.original_device_class == "energy"]
    sensors.sort(key=lambda e: (e.translation_key != "energy_production_tomorrow", e.entity_id))
    return [e.entity_id for e in sensors]


async def _async_bank_choices(hass: HomeAssistant, available: list[dict[str, Any]], start: datetime, end: datetime) -> list[dict[str, Any]]:
    """The forecasts the storage's own modules can take: one per Noxcast system, one per other entry.

    A choice is an entity, as the setting holds it. Noxcast keeps all systems in one entry, so each
    one is told apart; any other integration counts as its whole entry.
    """
    out: list[dict[str, Any]] = []
    for item in available:
        if item["domain"] == "noxcast":
            for entity_id, name in noxcast.systems(hass, item["id"]):
                hours = [wh for t, wh in (noxcast.system_forecast(hass, entity_id) or {}).items() if start <= t < end]
                out.append({
                    "entity_id": entity_id, "entry": item["id"], "name": item["name"], "title": name, "domain": item["domain"],
                    "tomorrow_kwh": round(sum(hours) / 1000, 1) if hours else None,
                    "today_left_kwh": _left_today_kwh(noxcast.system_forecast(hass, entity_id) or {}),
                })
        elif entities := _entry_entities(hass, item["id"]):
            # Any entity of the entry counts as the choice: the setting may hold another one than the first.
            out.append({"entity_id": entities[0], "entry": item["id"], "also": entities[1:], "name": item["name"], "title": item["title"], "domain": item["domain"],
                    "tomorrow_kwh": item["tomorrow_kwh"], "today_left_kwh": item["today_left_kwh"]})
    return out


def _left_today_kwh(series: Series) -> float | None:
    """What a forecast still expects today (kWh): the hours to come, the one going on cut to what is left of it."""
    now = dt_util.utcnow()
    end = dt_util.start_of_local_day() + timedelta(days=1)
    left = 0.0
    seen = False
    for t, wh in series.items():
        stop = t + timedelta(hours=1)
        if stop <= now or t >= end:
            continue
        seen = True
        left += wh * min(1.0, (stop - max(t, now)).total_seconds() / 3600)
    return round(left / 1000, 1) if seen else None


async def _async_forecast_platforms(hass: HomeAssistant) -> dict[str, Any]:
    """Integrations that offer a solar forecast, by domain. Home Assistant collects them itself;
    the energy dashboard need not be set up for it."""
    try:
        from homeassistant.components.energy.websocket_api import async_get_energy_platforms  # noqa: PLC0415
    except ImportError:
        return {}
    return await async_get_energy_platforms(hass)


async def _async_solar_forecast(hass: HomeAssistant, sources: list[str]) -> Series:
    """Sum of the chosen solar forecasts, in Wh per hour."""
    total: Series = {}
    for entry_id in sources:
        for t, wh in (await async_entry_forecast(hass, entry_id) or {}).items():
            total[t] = total.get(t, 0.0) + wh
    return total


def bank_forecast_added(hass: HomeAssistant, conf: dict[str, Any], sources: list[str], plant: dict[str, Any] | None = None) -> list[str]:
    """Which of a balcony plant's forecasts (``plant``: its settings, else the first one's) come on top of the chosen sources.

    An entry that is a source counts already. Beside other sources it takes a word from the user
    (many forecasts are set up for the whole house). Without any it is the forecast of a house that
    has no other modules; with a roof, or a further balcony plant that has no forecast, it would pass a
    part for the whole.
    """
    plant = plant if plant is not None else conf
    if not plant.get(CONF_BALCONY_PV):
        return []
    if sources:
        added = plant.get(CONF_BALCONY_FORECAST_IN) == "own"
    else:
        added = not conf.get(CONF_PV_POWER) and all(bank_forecasts(x) for x in plants(conf) if x.get(CONF_BALCONY_PV))
    if not added:
        return []
    registry = er.async_get(hass)
    # Sorted: the order they were ticked in is no other source.
    return sorted(eid for eid in bank_forecasts(plant)
                  if (entry := registry.async_get(eid)) and entry.config_entry_id and entry.config_entry_id not in sources)


async def async_planned_forecast(hass: HomeAssistant, coordinator: Any) -> tuple[Series, Series | None, list[str]]:
    """(the sun of all systems in Wh per hour, the balcony modules' part of it, what it was added up from)."""
    conf = coordinator.conf
    sources = forecast_sources(hass, conf)
    total = await _async_solar_forecast(hass, sources)
    chosen, first = list(sources), None
    for plant in coordinator.plants:
        bank = await plant.async_bank_forecast()
        if plant is coordinator:
            first = bank
        added = bank_forecast_added(hass, conf, chosen, plant.conf)
        for eid in added:
            for t, wh in plant._bank_parts.get(eid, {}).items():
                total[t] = total.get(t, 0.0) + wh
        sources = [*sources, *added]
    return total, first, sources


async def async_entry_forecast(hass: HomeAssistant, entry_id: str) -> Series | None:
    """One forecast integration entry's Wh per hour (UTC hour starts); None when it offers none."""
    entry = hass.config_entries.async_get_entry(entry_id)
    platforms = await _async_forecast_platforms(hass)
    if entry is None or entry.domain not in platforms:
        return None
    try:
        forecast = await platforms[entry.domain](hass, entry_id)
    except Exception:  # noqa: BLE001 - a broken forecast must not break the panel
        _LOGGER.debug("Solar forecast of %s failed", entry_id, exc_info=True)
        return None
    out: Series = {}
    for stamp, wh in ((forecast or {}).get("wh_hours") or {}).items():
        t = dt_util.parse_datetime(stamp)
        if t is not None:
            t = t.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
            out[t] = out.get(t, 0.0) + float(wh)
    return out


def price_function(
    coordinator: Any, means: dict[str, Series], forecast: Series | None = None,
) -> Callable[[datetime], float | None]:
    """Import price per hour: an earlier tariff's where one is entered for that day, else the price
    entity's hourly mean or listed future price, else the current or fixed price; plus the grid fee
    by the time of day (module 3), the mean of the hour's quarters."""
    earlier = coordinator.tariffs
    price_id = coordinator.conf.get(CONF_PRICE_ENTITY)
    fixed = coordinator.newest_price() if not price_id else None
    factor = coordinator.price_factor() if price_id else None
    current = coordinator.newest_price() if price_id else None  # read now: price_at also runs off the loop; without the grid fee

    # An entity without statistics at all (input_number, no state_class): its value holds throughout.
    flat = bool(price_id) and not means.get(price_id)

    def known(t: datetime) -> bool:
        """Whether price_at has that hour's price, not today's in its place."""
        return earlier.rate("price", t) is not None or not price_id or (flat and current is not None) or (factor is not None and (t in means.get(price_id, {}) or t in (forecast or {})))

    # A sensor that lists no prices: its value holds for the hours ahead, while it has one.
    holds = bool(price_id) and forecast is not None and not forecast and coordinator.price_measured() is not None

    def ahead(t: datetime) -> bool:
        """The same for an hour to come: with a list of prices only what is on it."""
        return earlier.rate("price", t) is not None or not price_id or holds or (factor is not None and (t in (forecast or {}) or t in means.get(price_id, {})))

    def tariff_at(t: datetime) -> float | None:
        if (rate := earlier.rate("price", t)) is not None:
            return rate
        if not price_id:
            return fixed
        value = means.get(price_id, {}).get(t)
        if value is None and forecast:
            value = forecast.get(t)
        if value is None or factor is None:
            return current
        return value * factor

    fee = getattr(coordinator, "grid_fee", None)
    with_fee = fee is not None and fee.on

    def price_at(t: datetime) -> float | None:
        """The tariff's price of the hour and, with module 3, the grid fee's difference in it."""
        value = tariff_at(t)
        return value + fee.hour_shift(t) if value is not None and with_fee else value

    # flat: today's price stands in for the whole past.
    price_at.known, price_at.ahead, price_at.flat = known, ahead, flat and not earlier.has("price") and not with_fee
    return price_at


def spot_function(hass: HomeAssistant, conf: dict[str, Any], means: dict[str, Series], now: datetime) -> Callable[[datetime], float | None] | None:
    """Spot price (e.g. EPEX) per hour in EUR/kWh plus the surcharge: listed prices first, then statistics."""
    eid = conf.get(CONF_DYN_PRICE_ENTITY)
    state = hass.states.get(eid) if eid else None
    if state is None:
        return None
    factor = PRICE_UNITS.get(str(state.attributes.get("unit_of_measurement", "")).replace(" ", "").lower())
    if factor is None:
        return None
    listed, series = hourly_prices(state, now), means.get(eid, {})
    surcharge = float(conf.get(CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT)) / 100
    factor *= 1 + float(conf.get(CONF_DYN_VAT, DEFAULT_DYN_VAT)) / 100

    def spot_at(t: datetime) -> float | None:
        value = listed.get(t)
        if value is None:
            value = series.get(t)
        return None if value is None else value * factor + surcharge

    return spot_at


def add_price_curve(
    result: dict[str, Any], tariff_dynamic: bool, spot_at: Callable[[datetime], float | None] | None, price_now: float | None,
) -> None:
    """Price per hour for the timeline: the own tariff if it changes by the hour, else the spot price.

    Adds "spot" to each hour and "price_curve" = {key, lo, hi, cheap} with the cheapest three
    hours from now on, or None when there is no curve worth drawing.
    """
    hours = result["hours"]
    for h in hours:
        if h["kind"] == "now" and h.get("price") is None:
            h["price"] = price_now
        if spot_at is not None and (t := dt_util.parse_datetime(h["t"])) is not None:
            value = spot_at(t.astimezone(dt_util.UTC))
            if value is not None:
                h["spot"] = round(value, 5)
    key = "price" if tariff_dynamic else "spot" if any("spot" in h for h in hours) else None
    values = [h.get(key) for h in hours] if key else []
    known = [v for v in values if v is not None]
    if len(known) < 6 or max(known) - min(known) < 0.005:
        result["price_curve"] = None
        return
    result["price_curve"] = {
        "key": key, "lo": round(min(known), 5), "hi": round(max(known), 5),
        "cheap": cheapest_window(values, result.get("now_index") or 0),
    }


def add_quarters(result: dict[str, Any], quarters: dict[datetime, list[float]], factor: float | None, fee: Any = None) -> None:
    """Quarter-hour prices (EUR/kWh) on the running and coming hours, for the car's plan; with the grid
    fee of each quarter (module 3). Without listed quarters, module 3 alone makes them where it changes
    within an hour."""
    on = fee is not None and fee.on
    for h in result["hours"]:
        if h["kind"] == "past" or (t := dt_util.parse_datetime(h["t"])) is None:
            continue
        t = t.astimezone(dt_util.UTC)
        shifts = [fee.shift(t + timedelta(minutes=15 * q)) for q in range(4)] if on else [0.0] * 4
        four = quarters.get(t) if factor is not None else None
        if four is not None:
            h["quarters"] = [round(v * factor + s, 5) for v, s in zip(four, shifts)]
        elif on and len(set(shifts)) > 1 and h.get("price") is not None:
            # The hour's price holds the mean of its quarters: back to each quarter's own.
            # The running hour has the price of now, with the grid fee of this quarter.
            held = fee.shift(dt_util.utcnow()) if h["kind"] == "now" else sum(shifts) / 4
            h["quarters"] = [round(h["price"] - held + s, 5) for s in shifts]


async def async_pv_yield(hass: HomeAssistant, conf: dict[str, Any], now: datetime) -> dict[str, dict[str, float]]:
    """Today's and this month's yield in kWh, from each PV system's own yield counter.

    "change" survives a counter that starts over every day. The running hour comes from the
    five-minute values, so the number lags a few minutes at most.
    """
    meters = {pv: x["energy"] for pv, x in (conf.get(CONF_PV_EXTRAS) or {}).items() if x.get("energy")}
    if not meters:
        return {}
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    today = dt_util.start_of_local_day(now)
    month = dt_util.start_of_local_day(today.replace(day=1))
    hour = now.replace(minute=0, second=0, microsecond=0)
    ids = set(meters.values())
    rows: dict[str, list[Any]] = {eid: [] for eid in ids}
    for start, end, period in ((month, hour, "hour"), (hour, now, "5minute")):
        if start >= end:
            continue
        got = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, start, end, ids, period, {"energy": "kWh"}, {"change", "state"}
        )
        for eid, items in got.items():
            rows[eid] += items
    out: dict[str, dict[str, float]] = {}
    for pv, eid in meters.items():
        changes = [(t.timestamp(), c) for t, c in normalize_changes(rows[eid])]
        if changes:
            out[pv] = {
                "today": round(sum(c for t, c in changes if t >= today.timestamp()), 2),
                "month": round(sum(c for _, c in changes), 2),
            }
    return out


async def async_consumer_energy(hass: HomeAssistant, coordinator: Any, now: datetime) -> dict[str, dict[str, float]]:
    """Today's and this month's kWh and grid costs of every device with its own counter.

    Costs count the share of each hour that came from the grid at that hour's price, like the
    car in the balance. The running hour takes the current share and price.
    """
    conf = coordinator.conf
    meters = {d: m for d, m in (conf.get(CONF_CONSUMER_METERS) or {}).items() if d in conf.get(CONF_CONSUMERS, [])}
    if not meters:
        return {}
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    today = dt_util.start_of_local_day(now)
    month = dt_util.start_of_local_day(today.replace(day=1))
    hour = now.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    ids = set(meters.values())
    rows: dict[str, list[Any]] = {eid: [] for eid in ids}
    for start, end, period in ((month, hour, "hour"), (hour, now, "5minute")):
        if start >= end:
            continue
        got = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, start, end, ids, period, {"energy": "kWh"}, {"change", "state"}
        )
        for eid, items in got.items():
            rows[eid] += items

    power = set(_power_ids(conf)) - set(conf.get(CONF_CONSUMERS, []))
    other = {conf.get(CONF_PRICE_ENTITY)} - {None}
    means = await async_statistics(hass, conf, month, hour, power=power | {conf.get(CONF_HOUSE_POWER)} - {None}, other=other,
                                   meters=METER_ROLES - {"ev", "consumer"})
    price_at = price_function(coordinator, means)
    live = coordinator.data
    now_share = live.mix.grid if live and live.mix else 1.0
    now_price = coordinator.price_eur_kwh() or 0.0
    hourly: dict[float, float] = {}  # hour start -> grid costs of one kWh used in it

    def cost_of(start: float) -> float:
        if start >= hour.timestamp():
            return now_share * now_price
        t = dt_util.utc_from_timestamp(start - start % 3600)
        if t.timestamp() not in hourly:
            snap = compute(_inputs_at(conf, means, t, counters=True))
            share = snap.mix.grid if snap.house is not None and snap.mix else 1.0
            hourly[t.timestamp()] = share * (price_at(t) or 0.0)
        return hourly[t.timestamp()]

    out: dict[str, dict[str, float]] = {}
    for device, eid in meters.items():
        changes = [(t.timestamp(), c) for t, c in normalize_changes(rows[eid])]
        if changes:
            day = [(t, c) for t, c in changes if t >= today.timestamp()]
            out[device] = {
                "today": round(sum(c for _, c in day), 2),
                "month": round(sum(c for _, c in changes), 2),
                "today_eur": round(sum(c * cost_of(t) for t, c in day), 2),
                "month_eur": round(sum(c * cost_of(t) for t, c in changes), 2),
            }
    return out


def _away_days(coordinator: Any, ahead: bool = False) -> set[date]:
    """The days on which nobody was at home (``ahead``: or will be)."""
    days = getattr(coordinator, "away_days", None)
    return days(ahead) if days else set()


async def async_get_history(hass: HomeAssistant, coordinator: Any) -> dict[str, Any]:
    """Collect statistics and forecast, then build the timeline."""
    conf = coordinator.conf
    tz = dt_util.get_default_time_zone()
    now = dt_util.now()
    if "recorder" not in hass.config.components:
        return {"available": False, "reason": "recorder"}
    today = dt_util.start_of_local_day(now)
    away, empty = _away_days(coordinator), coordinator.empty_at()
    oldest = min(plain_days(today.astimezone(tz).date(), away))  # further back after a long absence
    start = min(today - timedelta(days=max(PROFILE_DAYS, TYPE_WINDOW + HIT_DAYS)), _midnight(oldest, tz))
    other = {*_store_socs(conf), conf.get(CONF_EV_SOC), conf.get(CONF_PRICE_ENTITY), conf.get(CONF_DYN_PRICE_ENTITY), *ev_socs(conf)} - {None}
    runs = coordinator.appliance_runs()
    power = set(_power_ids(conf)) | {conf.get(CONF_HOUSE_POWER)} - {None}
    # The appliances' power sensors too: their usual load is taken out on a day with a run.
    means = await async_statistics(hass, conf, start, now, power=power | set(coordinator.appliance_ids), other=other)
    forecast, bank_fc, sources = await async_planned_forecast(hass, coordinator)
    cal = calibrate_forecast(coordinator, conf, means, forecast, now, tz, sources)
    if cal is not None:
        forecast = tuned(forecast, cal, tz)
    snow = await async_snow(hass, coordinator, now, tz)
    forecast = without(forecast, snow, tz)
    live = await async_live_factor(hass, coordinator, means, forecast, now, set(snow))
    forecast = follow(forecast, live, dt_util.as_utc(now))

    # A tariff sensor that lists the coming hours (Tibber, aWATTar, Nord Pool ...) prices the forecast too.
    price_id = conf.get(CONF_PRICE_ENTITY)
    listed = hourly_prices(hass.states.get(price_id), now) if price_id else {}
    current = now.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    price_at = price_function(coordinator, means, listed)
    soc_now, bank_soc_now = (coordinator.inputs.battery_soc, coordinator.inputs.bank_soc) if coordinator.inputs else (None, None)
    # Workdays and weekends make their own load profile, once there are enough of each and unless the
    # plain last days came closer lately. That check looks back twice as far as a profile.
    day0 = today.astimezone(tz).date()
    workday = await coordinator.async_workdays([day0 + timedelta(days=k) for k in range(-2 * TYPE_WINDOW - HIT_DAYS - 1, 2)])
    pick, by_kind = _pick_days(coordinator, day0, workday)
    profiles = profile_days(day0, workday, days_with_data(means.get(conf.get(CONF_GRID_POWER) or ""), tz),
                            pick is None or pick["by_kind"], away)
    shift = await async_temperature_shift(hass, coordinator, means, now, tz, profiles)
    args = (coordinator.settings(), means, forecast, now, tz, price_at, coordinator.feed_in_function(), soc_now, bank_soc_now,
            bank_fc, snow, shift, coordinator.cars_sun(), coordinator.bat_first(),
            coordinator.cars_sun("grid_kwh"), coordinator.car_help(), coordinator.plan_devices())
    bat_hold, bat_charge = coordinator.bat_plan()
    more = coordinator.stores_ahead()
    result = build_timeline(*args, appliances=runs, bat_hold=bat_hold, bat_charge=bat_charge,
                            bank_first=coordinator.bank_first(), profiles=profiles, workday=workday, more=more,
                            load_log=getattr(coordinator, "load_log", None), by_kind=by_kind, away=away, empty=empty)
    result["forecast"]["profile_pick"] = pick
    if runs:
        # The sun the car and the appliances plan with stays the sun before any appliance run:
        # the car comes first, and each appliance takes its share of it while it plans.
        plain = {h["t"]: h for h in build_timeline(*args, appliances=runs, add_runs=False, bat_hold=bat_hold, bat_charge=bat_charge,
                                                bank_first=coordinator.bank_first(), profiles=profiles, more=more, away=away, empty=empty)["hours"]}
        for h in result["hours"]:
            for key in ("surplus", "spare"):
                if key in h and key in plain.get(h["t"], {}):
                    h[key] = plain[h["t"]][key]
    # Dynamic: the own tariff lists the coming hours. Otherwise "cheapest" has nothing to choose from.
    # Module 3 makes even a fixed price change by the time of day.
    dynamic = sum(1 for t in listed if t > current) >= 3 or coordinator.grid_fee.varies(current)
    add_price_curve(result, dynamic, spot_function(hass, conf, means, now), coordinator.price_eur_kwh())
    result["tariff_dynamic"] = dynamic
    if dynamic:
        add_quarters(result, quarter_prices(hass.states.get(price_id), now) if price_id else {},
                     coordinator.price_factor() if price_id else None, coordinator.grid_fee)
    result["pv_yield"] = await async_pv_yield(hass, conf, now)
    result["consumer_energy"] = await async_consumer_energy(hass, coordinator, now)
    result["forecast"]["calibration"] = None if cal is None else {"factor": cal["overall"], "days": cal["days"], "n": cal["n"]}
    result["forecast"]["live"] = None if live is None else round(live, 2)
    # What a poor day brings of the forecast, as the cautious car plan counts on it. Not shown before it is
    # learned (or Noxcast gives a range): the plan's fixed guess until then must not look like a measurement.
    poor, poor_days = coordinator.cautious_share()
    learned = poor_days >= CAUTIOUS_DAYS or noxcast.poor_day_share(hass, coordinator.forecast_log.source) is not None
    result["forecast"]["poor_share"] = poor if learned else None
    result["forecast"]["temp"] = {name: shift.get(now.astimezone(tz).date() + timedelta(days=i)) for i, name in enumerate(("today", "tomorrow"))}
    result["forecast"]["temp_info"] = temperature_info(coordinator, now.astimezone(tz).date(), shift)
    result["forecast"]["load_course"] = await async_load_course(hass, coordinator, means, now, tz, result["forecast"]["load_tomorrow"])
    result["forecast"]["snow"] = [{"id": e, "days": [d.isoformat() for d in s["days"]]} for e, s in snow.items()]
    result["forecast"]["noxcast"] = noxcast.details(hass, sources, result["forecast"])
    result["available"] = True
    result["generated"] = now.isoformat()
    return result


async def async_temperatures(hass: HomeAssistant, entity_id: str, start: datetime, end: datetime) -> list[tuple[datetime, float | None]]:
    """The temperatures a weather entity or a sensor showed (°C), from the recorder's state history."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.history import get_significant_states  # noqa: PLC0415

    states = await get_instance(hass).async_add_executor_job(partial(
        get_significant_states, hass, dt_util.as_utc(start), dt_util.as_utc(end), [entity_id], significant_changes_only=False))
    points: list[tuple[datetime, float | None]] = []
    for st in states.get(entity_id, []):
        shown = ((st.attributes.get("temperature"), st.attributes.get("temperature_unit")) if entity_id.startswith("weather.")
                 else (st.state, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT)))
        try:
            value = to_celsius(float(shown[0]), shown[1])
        except (TypeError, ValueError):
            value = None
        points.append((st.last_updated, value))
    return points


async def async_day_temperatures(hass: HomeAssistant, entity_id: str, start: datetime, end: datetime) -> dict[date, float]:
    """The mean temperature (°C) of each local day, from a sensor's long-term statistics; days with gaps are left out."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, dt_util.as_utc(start), dt_util.as_utc(end), {entity_id}, "hour", {"temperature": "°C"}, {"mean"})
    days: dict[date, list[float]] = {}
    for r in rows.get(entity_id, []):
        if r.get("mean") is not None:
            days.setdefault(dt_util.utc_from_timestamp(r["start"]).astimezone(start.tzinfo).date(), []).append(r["mean"])
    return {d: sum(v) / len(v) for d, v in days.items() if len(v) >= 20}


def _temperature_source(conf: dict[str, Any]) -> str | None:
    """What measures the temperature the load forecast learns from: the sensor at the house, else the weather."""
    return conf.get(CONF_OUTDOOR_TEMP) or conf.get(CONF_EV_WEATHER)


def temperature_info(coordinator: Any, today: date, shift: dict[date, float]) -> dict[str, Any] | None:
    """Whether the outside temperature moves the load forecast, or what it lacks; None without any temperature set."""
    log, conf = getattr(coordinator, "load_log", None), coordinator.conf
    if log is None or not _temperature_source(conf):
        return None
    if not str(conf.get(CONF_EV_WEATHER) or "").startswith("weather."):
        return {"state": "no_forecast"}  # a sensor says nothing about tomorrow
    info = log.state(today)
    if info["state"] == "on" and today + timedelta(days=1) not in shift:
        return {"state": "short"}
    return info


def _midnight(day: date, tz: tzinfo) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=tz)


def _house_kwh(conf: dict[str, Any], means: dict[str, Series], day: date, tz: tzinfo) -> float | None:
    """What the house used that day without the car; None with gaps."""
    vals = []
    for t in _hours(_midnight(day, tz), _midnight(day + timedelta(days=1), tz)):
        snap = compute(_inputs_at(conf, means, t, counters=True))
        if snap.house is not None:
            vals.append(max(0.0, snap.house - snap.ev))
    return sum(vals) / 1000 if len(vals) >= 23 else None


def _pick_days(coordinator: Any, today: date, workday: dict[date, bool]) -> tuple[dict[str, Any] | None, dict[date, bool]]:
    """Which earlier days the load forecast takes now (see ``LoadCourse.pick``) and took on the last HIT_DAYS days."""
    course: LoadCourse | None = getattr(coordinator, "load_course", None)
    if course is None:
        return None, {}
    log = getattr(coordinator, "load_log", None)
    return (course.pick(today, workday, log),
            course.picked([today - timedelta(days=k) for k in range(1, HIT_DAYS + 1)], workday, log))


async def async_load_course(hass: HomeAssistant, coordinator: Any, means: dict[str, Series], now: datetime, tz: tzinfo,
                            tomorrow: dict[str, float] | None) -> dict[str, Any] | None:
    """Note what the load forecast says of ``tomorrow`` and what the finished days used, and rate it.

    The days of the last months are read once from the long-term statistics, so the course does not
    begin empty. None if that fails: the timeline does without.
    """
    course: LoadCourse | None = getattr(coordinator, "load_course", None)
    if course is None:
        return None
    today = now.astimezone(tz).date()
    try:
        conf, log = coordinator.settings(), getattr(coordinator, "load_log", None)
        known = {} if log is None else log.rows
        # Without an hourly weather forecast the temperature moves nothing, so it must not here either.
        weather = str(coordinator.conf.get(CONF_EV_WEATHER) or "").startswith("weather.")
        changed = course.use(_temperature_source(coordinator.conf) if weather else None)
        away = _away_days(coordinator)
        changed = course.prune(today) or changed
        changed = course.forget(away) or changed
        recent = today - timedelta(days=TYPE_WINDOW + HIT_DAYS)  # from here on in ``means``
        found: dict[date, float | None] = {}
        old: list[date] = []
        for day in (today - timedelta(days=k) for k in range(1, LEARN_WINDOW.days + 1)):
            if (key := day.isoformat()) in course.kwh or day in course.gone or day in away:
                continue
            if key in known:
                found[day] = known[key][1]
            elif day >= recent:
                found[day] = _house_kwh(conf, means, day, tz)
            else:
                old.append(day)
        if old:
            past = await async_statistics(hass, conf, _midnight(min(old), tz), _midnight(max(old) + timedelta(days=1), tz), other=set())
            # Months of hours to compute: off the event loop.
            found.update(await hass.async_add_executor_job(lambda: {d: _house_kwh(conf, past, d, tz) for d in old}))
            course.gone.update(d for d in old if found[d] is None)
        for day, kwh in found.items():
            if kwh is not None:
                course.measure(day, kwh)
                changed = True
        if tomorrow and today + timedelta(days=1) not in _away_days(coordinator, ahead=True):
            changed = course.expect(today + timedelta(days=1), tomorrow["kwh"], tomorrow["plain_kwh"], today) or changed
        todo, kept = course.open_days(today), len(course.calc)
        # Each open day is set against the days before it, and so are the days its pick compares.
        first = (todo[0] if todo else today) - timedelta(days=2 * TYPE_WINDOW + 1)
        workday = await coordinator.async_workdays([first + timedelta(days=k) for k in range((today - first).days)]) if todo else {}
        view = course.view(today, workday, log)
        if changed or len(course.calc) != kept:
            coordinator.save_load_course()
        return view
    except Exception:  # noqa: BLE001 - the timeline does without the rating
        _LOGGER.debug("Could not rate the load forecast", exc_info=True)
        return None


async def async_temperature_shift(hass: HomeAssistant, coordinator: Any, means: dict[str, Series], now: datetime,
                                  tz: tzinfo, profiles: dict[date, list[date]] | None = None) -> dict[date, float]:
    """Log the finished days, and how much more or less the house will use today and tomorrow.

    What was measured comes from the sensor at the house or else from the weather entity; only the weather
    has a forecast for the days ahead. A sensor's long-term statistics reach back further than the
    recorder's states, so with one the days of the last months are learnt from at once. Each day is set
    against the days its load profile comes from (``profiles``; without them the plain last days).
    """
    log, eid = getattr(coordinator, "load_log", None), _temperature_source(coordinator.conf)
    if log is None or not eid:
        return {}
    conf = coordinator.settings()
    now = now.astimezone(tz)
    today = now.date()
    sensor = not eid.startswith("weather.")

    def midnight(day: date) -> datetime:
        return _midnight(day, tz)

    def house_kwh(day: date, means: dict[str, Series]) -> float | None:
        return _house_kwh(conf, means, day, tz)

    def unknown(first: int, last: int) -> list[date]:
        return [d for d in (today - timedelta(days=k) for k in range(first, last + 1)) if d.isoformat() not in log.rows and d not in log.gone and d not in away]

    away = _away_days(coordinator)
    profile = plain_days(today, away)
    try:
        changed = log.prune(today)
        for d in away:  # nobody was at home: it says nothing about the heating
            changed = log.rows.pop(d.isoformat(), None) is not None or changed
        # Every day a load profile may take, so each can be set against its own days.
        new = {d: kwh for d in unknown(1, TYPE_WINDOW) if (kwh := house_kwh(d, means)) is not None}
        if sensor and (old := unknown(TYPE_WINDOW + 1, LEARN_WINDOW.days)):
            past = await async_statistics(hass, conf, midnight(min(old)), midnight(max(old) + timedelta(days=1)), other=set())
            # Months of hours to compute: off the event loop.
            kwhs = await hass.async_add_executor_job(lambda: {d: house_kwh(d, past) for d in old})
            new.update({d: kwh for d, kwh in kwhs.items() if kwh is not None})
            log.gone.update(d for d, kwh in kwhs.items() if kwh is None)
        if new:
            means_of = await async_day_temperatures(hass, eid, midnight(min(new)), midnight(today)) if sensor else {}
            # The weather entity, and a sensor without statistics: what the recorder still has of the states.
            points = await async_temperatures(hass, eid, midnight(min(new)), midnight(today)) if not means_of else []
            for d, kwh in new.items():
                temp = means_of.get(d) if means_of else day_mean(points, midnight(d), midnight(d + timedelta(days=1)))
                if temp is None:
                    log.gone.add(d)  # nothing is known of it any more
                else:
                    log.add(d, temp, kwh)
                    changed = True
        if changed:
            coordinator.save_load_log()
        if log.per_degree(today) is None:
            return {}
        ahead = await coordinator.async_forecast_temps()
        if not ahead:
            return {}
        temps: dict[date, float] = {}
        tomorrow = today + timedelta(days=1)
        next_day = [c for at, c in ahead if at.astimezone(tz).date() == tomorrow]
        if len(next_day) >= 20:
            temps[tomorrow] = sum(next_day) / len(next_day)
        # Today: what was measured so far and the forecast for the rest.
        rest = [c for at, c in ahead if at >= now and at.astimezone(tz).date() == today]
        gone_h = (now - midnight(today)).total_seconds() / 3600
        seen = day_mean(await async_temperatures(hass, eid, midnight(today), now), midnight(today), now) if gone_h >= 1 else None
        if seen is None:
            gone_h = 0.0
        if gone_h + len(rest) >= 20:
            temps[today] = ((seen or 0.0) * gone_h + sum(rest)) / (gone_h + len(rest))
        return log.shifts(today, profiles or profile, temps)
    except Exception:  # noqa: BLE001 - without temperatures the plain profile stands
        _LOGGER.debug("Could not shift the load forecast by the temperature", exc_info=True)
        return {}


async def async_snow(hass: HomeAssistant, coordinator: Any, now: datetime, tz: tzinfo) -> dict[str, dict[str, Any]]:
    """The roofs under snow. Only on cold days, and only with a weather entity that says so."""
    conf, log = coordinator.conf, getattr(coordinator, "forecast_log", None)
    roofs = list(conf.get(CONF_PV_POWER) or [])
    if log is None or not log.rows or not roofs:
        return {}
    warmest = await coordinator.async_day_highs(now)
    if warmest.get(now.astimezone(tz).date(), THAW_C) >= THAW_C:
        return {}
    made = await async_statistics(hass, {}, now - KEEP, now, power=set(all_pv(conf)), other=set())  # conf {}: no counters
    if any(e not in made for e in all_pv(conf)):
        return {}
    return snowed_in(log.rows, made, roofs, dt_util.as_utc(now), tz, warmest)


def held_back(conf: dict[str, Any], steps: dict[str, Series]) -> set[datetime]:
    """The moments an inverter with zero export turns itself down: the sun just covers the house.

    Nothing flows over the grid meter and no storage takes or gives anything. The yield then
    follows the house and says nothing about the weather. Works without knowing when the battery
    counts as full, which its own charge limit decides.
    """
    still = [e for e in (conf.get(CONF_GRID_POWER), *store_powers(conf)) if e]
    if not conf.get(CONF_GRID_POWER):
        return set()
    return {t for t in steps.get(still[0], {}) if all(abs(steps.get(e, {}).get(t, IDLE_W)) < IDLE_W for e in still)}


async def async_live_factor(hass: HomeAssistant, coordinator: Any, means: dict[str, Series], forecast: Series, now: datetime,
                            covered: set[str] | None = None) -> float | None:
    """How the last two hours did against the (tuned) forecast, from the five-minute values.

    ``covered``: roofs under snow; the forecast has no part of them any more.
    """
    conf = coordinator.settings()
    ids = [e for e in all_pv(conf) if e not in (covered or ())]
    if not forecast or not ids:
        return None
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

    banks = [x for x in plants(conf) if bank_pv(x)]
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, dt_util.as_utc(now) - LIVE_WINDOW, dt_util.as_utc(now),
        {*ids, *(e for e in (conf.get(CONF_GRID_POWER), *store_powers(conf), *(x.get(CONF_BALCONY_SOC) for x in banks)) if e)}, "5minute", {"power": "W"}, {"mean"},
    )
    steps = {eid: {dt_util.utc_from_timestamp(r["start"]): r["mean"] for r in items if r.get("mean") is not None}
             for eid, items in rows.items()}
    expected = forecast
    skip = held_back(conf, steps)
    full = [bank_pv(x) for x in banks if any(v >= float(x.get(CONF_BALCONY_MAX_SOC) or 100) - BANK_FULL for v in steps.get(x.get(CONF_BALCONY_SOC), {}).values())]
    if full:
        # A full storage turns its modules down: that is not the weather. The other systems tell.
        parts = [_module_part(conf, means, e) for e in full]
        ids = [e for e in ids if e not in full]
        if not ids or any(p is None for p in parts):
            return None
        expected = {t: wh * max(0.0, 1 - sum(parts)) for t, wh in forecast.items()}
    series = [steps.get(e, {}) for e in ids]
    measured = {t: sum(s[t] for s in series) for t in series[0] if t not in skip and all(t in s for s in series)}
    log = getattr(coordinator, "forecast_log", None)
    peak = max([*expected.values(), *(me for _, me in (log.rows.values() if log else []) if me is not None)])
    return live_factor(expected, measured, dt_util.as_utc(now), peak)


def calibrate_forecast(coordinator: Any, conf: dict[str, Any], means: dict[str, Series], forecast: Series,
                       now: datetime, tz: tzinfo, sources: list[str]) -> dict[str, Any] | None:
    """Log the raw forecast, put the measured yield next to past hours, and return the learnt factors."""
    log = getattr(coordinator, "forecast_log", None)
    pv_ids = all_pv(conf)
    if log is None or not forecast or not pv_ids:
        return None

    def measured(t: datetime) -> float | None:
        vals = [_pv_at(conf, means, e, t, counters=False) for e in pv_ids]  # the shape of the day, not its sum
        return None if any(v is None for v in vals) else sum(max(0.0, v) for v in vals)

    changed = log.use(sources)
    changed = log.record(now.astimezone(dt_util.UTC), forecast) or changed
    changed = log.settle(now.astimezone(dt_util.UTC), measured) or changed
    if changed:
        coordinator.save_forecast_log()
    return log.factors(now.astimezone(dt_util.UTC), tz)
