"""Month and year balance plus a comparison with a dynamic tariff (EPEX spot).

Works on the same hourly means as the timeline. Per hour the model splits the house load
into sun, battery and grid; costs use that hour's price. The comparison prices the same
grid import with the spot price plus a surcharge (grid fees, taxes, supplier margin), only
for hours where both prices are known, and says how many hours that was.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BASE_FEE, CONF_BATTERY_CAPACITY, CONF_DYN_BASE_FEE, CONF_DYN_PRICE_ENTITY, CONF_DYN_SURCHARGE, CONF_DYN_VAT, CONF_GRID_POWER, CONF_HOUSE_POWER,
    CONF_PRICE_ENTITY, CONF_WALLBOXES, DEFAULT_DYN_SURCHARGE_CT, DEFAULT_DYN_VAT, PRICE_UNITS,
    CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY, CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_POWER,
)
from .gridfee import GridFee
from .history import METER_ROLES, Series, _hours, _inputs_at, _meter_roles, _pv_at, _power_ids, _sources_at, _totals, async_statistics, ev_boxes_at, price_function
from .longterm import SUMS, View, async_own_starts, has_sources, merge, month_start
from .model import GUARD_WARNINGS, compute
from .roles import all_pv, bank_power, homes, plants
from .source import Source, Supply
from .rates import RateAt, Tariffs
from .tariff import MONTH_H

SIGN_MIN_HOURS, SIGN_MIN_KWH, SIGN_MIN_CYCLES = 720, 50.0, 3

PriceAt = Callable[[datetime], float | None]


def _capacity(conf: dict[str, Any]) -> float:
    """The home batteries' capacity in kWh, 0 when it is not given."""
    try:
        return sum(max(0.0, float(x.get(CONF_BATTERY_CAPACITY) or 0)) for x in homes(conf))
    except (TypeError, ValueError):
        return 0.0


def _all_counted(conf: dict[str, Any]) -> bool:
    """Every storage there is has both its counters: their sign cannot be the wrong way round."""
    storages = [(x, CONF_BATTERY_CHARGE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY) for x in homes(conf) if x.get(CONF_BATTERY_POWER)]
    storages += [(x, CONF_BALCONY_CHARGE_ENERGY, CONF_BALCONY_DISCHARGE_ENERGY) for x in plants(conf) if bank_power(x)]
    return bool(storages) and all(x.get(a) and x.get(b) for x, a, b in storages)


def _period(conf: dict[str, Any], means: dict[str, Series], start: datetime, end: datetime,
            price_at: PriceAt, feed_at: RateAt, base_at: RateAt, dyn_at: PriceAt | None,
            bucket: Callable[[datetime], str] | None = None, skip: Callable[[datetime], bool] | None = None,
            more: bool = False) -> dict[str, Any] | None:
    """Totals of one period; with `bucket`, also per day or month the house load by source and the flows (kWh).

    `more`: each bucket also with its hours and what its grid power cost, and the car's own power in all."""
    buckets: dict[str, dict[str, float]] = {}
    acc = dict.fromkeys(("house", "imp", "exp", "pv", "own", "ev", "bat_in", "bat_out", "imp_cost", "revenue", "no_pv_cost",
                         "ev_cost", "ev_own", "fix_cov", "dyn_cov", "dyn_kwh"), 0.0)
    hours = dyn_hours = est_hours = from_power = guard = 0
    roles = _meter_roles(conf)
    # The sign check goes by the storages' power only: hours and storages with both counters are left out.
    sign = dict.fromkeys(("hours", "in", "out"), 0.0)
    pvs = all_pv(conf)
    by_pv = dict.fromkeys(pvs, 0.0)
    bucket_pv: dict[str, dict[str, float]] = {}
    # With several wallboxes each car apart: kWh, from the sun (and battery), what its grid part cost; "" is the first one.
    cars = {"": dict.fromkeys(("kwh", "own", "cost"), 0.0), **{b["id"]: dict.fromkeys(("kwh", "own", "cost"), 0.0)
            for b in conf.get(CONF_WALLBOXES) or []}} if conf.get(CONF_WALLBOXES) else None
    known = getattr(price_at, "known", lambda t: True)
    for t in _hours(start, end):
        if skip and skip(t):
            continue
        inp = _inputs_at(conf, means, t, counters=True)
        snap = compute(inp)
        if snap.house is None:
            continue
        hours += 1
        from_power += bool(roles and _sources_at(roles, means, t))
        guard += bool(GUARD_WARNINGS.intersection(snap.warnings))
        counted = {"battery": inp.battery_charge is not None and inp.battery_discharge is not None,
                   "balcony": inp.bank_charge is not None and inp.bank_discharge is not None,
                   **{c.id: c.charge is not None and c.discharge is not None for c in inp.more}}
        if not all(counted.values()):
            sign["hours"] += 1
            flows = [snap.flow_of(k) for k, pair in counted.items() if not pair]
            sign["in"] += sum(max(0.0, f.charge) for f in flows)
            sign["out"] += sum(max(0.0, f.discharge) for f in flows)
        price, real = price_at(t) or 0.0, known(t)
        est_hours += not real
        kwh = lambda w: w / 1000  # noqa: E731 - one hour at w watts
        acc["house"] += kwh(snap.house)
        acc["imp"] += kwh(snap.grid_import)
        acc["exp"] += kwh(snap.grid_export)
        acc["pv"] += kwh(snap.pv_total)
        for e in pvs:
            part = kwh(max(0.0, _pv_at(conf, means, e, t) or 0.0))
            by_pv[e] += part
            if bucket and len(pvs) > 1:
                bucket_pv.setdefault(bucket(t), dict.fromkeys(pvs, 0.0))[e] += part
        acc["own"] += kwh(snap.pv_to_house + snap.battery_to_house)
        acc["ev"] += kwh(snap.ev)
        acc["bat_in"] += kwh(snap.battery_in)
        acc["bat_out"] += kwh(snap.battery_out)
        if bucket:
            b = buckets.setdefault(bucket(t), dict.fromkeys(("sun", "bat", "grid", "exp", "pv", "house", "imp", "bat_in", "bat_out", "ev"), 0.0))
            b["sun"] += kwh(snap.pv_to_house)
            b["bat"] += kwh(snap.battery_to_house)
            b["grid"] += kwh(snap.grid_to_house)
            b["exp"] += kwh(snap.grid_export)
            b["pv"] += kwh(snap.pv_total)
            b["house"] += kwh(snap.house)
            b["imp"] += kwh(snap.grid_import)
            b["bat_in"] += kwh(snap.battery_in)
            b["bat_out"] += kwh(snap.battery_out)
            b["ev"] += kwh(snap.ev)
            if more:
                b["hours"] = b.get("hours", 0) + 1
                b["cost"] = b.get("cost", 0.0) + kwh(snap.grid_import) * price
        acc["imp_cost"] += kwh(snap.grid_import) * price
        acc["revenue"] += kwh(snap.grid_export) * feed_at(t)
        acc["no_pv_cost"] += kwh(snap.house) * price
        grid_share = snap.mix.grid if snap.mix else 1.0
        acc["ev_cost"] += kwh(snap.ev) * grid_share * price
        acc["ev_own"] += kwh(snap.ev) * (1 - grid_share)
        if cars is not None and snap.ev:
            boxes = ev_boxes_at(conf, means, t) or {}
            first = max(0.0, snap.ev - sum(boxes.values()))
            for box, c in cars.items():
                w = boxes.get(box, 0.0) if box else first
                c["kwh"] += kwh(w)
                c["own"] += kwh(w) * (1 - grid_share)
                c["cost"] += kwh(w) * grid_share * price
        dyn = dyn_at(t) if dyn_at else None
        if dyn is not None and real:  # a guessed price makes no comparison
            dyn_hours += 1
            acc["dyn_kwh"] += kwh(snap.grid_import)
            # With the monthly base fee, for the hour's share of the month.
            acc["fix_cov"] += kwh(snap.grid_import) * price + base_at(t) / MONTH_H
            acc["dyn_cov"] += kwh(snap.grid_import) * dyn
    if not hours:
        return None
    revenue = acc["revenue"]
    net = acc["imp_cost"] - revenue
    r = lambda v, n=1: round(v, n)  # noqa: E731
    out: dict[str, Any] = {
        "hours": hours,
        "price_est_hours": est_hours,
        "house_kwh": r(acc["house"]),
        "grid_import_kwh": r(acc["imp"]),
        "grid_export_kwh": r(acc["exp"]),
        "pv_kwh": r(acc["pv"]),
        # Each PV system's part, when there are several (the roof and the balcony plant, say).
        "pv_by": {e: r(v) for e, v in by_pv.items()} if len(pvs) > 1 else None,
        "ev_kwh": r(acc["ev"]),
        "battery_in_kwh": r(acc["bat_in"]),
        "battery_out_kwh": r(acc["bat_out"]),
        # Weeks of charging and not once discharging: the storage's sign switch is most likely the wrong way round
        # (or the sensor gives one direction only). Charged at least three times its capacity, when that is known,
        # so that a storage kept full from the grid over a month of standby does not count.
        # Storages with both counters do not count: a counter has no sign to get wrong.
        "battery_sign_suspect": (not _all_counted(conf) and sign["hours"] >= SIGN_MIN_HOURS and sign["out"] / 1000 < 0.5
                                 and sign["in"] / 1000 >= max(SIGN_MIN_KWH, SIGN_MIN_CYCLES * _capacity(conf))),
        "self_sufficiency": r(acc["own"] / acc["house"], 3) if acc["house"] > 0 else None,
        "self_consumption": r(max(0.0, acc["pv"] - acc["exp"]) / acc["pv"], 3) if acc["pv"] > 0 else None,
        "import_cost_eur": r(acc["imp_cost"], 2),
        "feed_in_eur": r(revenue, 2),
        "net_cost_eur": r(net, 2),
        # What the same consumption would have cost with every kWh from the grid.
        "savings_eur": r(acc["no_pv_cost"] - net, 2),
        "ev_cost_eur": r(acc["ev_cost"], 2),
        **({"ev_own_kwh": r(acc["ev_own"])} if more else {}),
        "ev_ct_kwh": r(acc["ev_cost"] / acc["ev"] * 100) if acc["ev"] > 0.5 else None,
        **({"ev_by": {k: {"kwh": r(c["kwh"]), "sun": r(c["own"] / c["kwh"], 3) if c["kwh"] > 0.05 else None, "cost_eur": r(c["cost"], 2)}
                      for k, c in cars.items()}} if cars else {}),
        "dynamic": None,
        # With several PV systems each day or month also says what every one of them made.
        "series": [{"k": k, **{n: r(v, 2) for n, v in b.items()}, **({"pv_by": {e: r(v, 2) for e, v in bucket_pv[k].items()}} if k in bucket_pv else {})}
                   for k, b in buckets.items()] if bucket else None,
        # Hours whose sums had to take a power where a counter is set up.
        **({"from_power_hours": from_power} if roles else {}),
        # Hours where a coarse counter was set aside for the power.
        **({"guard_hours": guard} if guard else {}),
    }
    if dyn_hours:
        acc["dyn_cov"] += float(conf.get(CONF_DYN_BASE_FEE) or 0) * dyn_hours / MONTH_H
        out["dynamic"] = {
            "hours": dyn_hours,
            "import_kwh": r(acc["dyn_kwh"]),
            "fixed_eur": r(acc["fix_cov"], 2),
            "dynamic_eur": r(acc["dyn_cov"], 2),
            "difference_eur": r(acc["dyn_cov"] - acc["fix_cov"], 2),  # negative: dynamic is cheaper
        }
    return out


def build_balance(conf: dict[str, Any], means: dict[str, Series], now: datetime, tz: tzinfo,
                  price_at: PriceAt, feed_at: RateAt, dyn_at: PriceAt | None) -> dict[str, Any]:
    """This month, last month and this year up to the last full hour."""
    local = now.astimezone(tz)
    month = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month = (month - timedelta(days=1)).replace(day=1)
    year = month.replace(month=1)
    end = now.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    args = (conf, means)
    rates = (price_at, feed_at, Tariffs(conf, tz).at("base_fee", float(conf.get(CONF_BASE_FEE) or 0)), dyn_at)
    by_day = lambda t: t.astimezone(tz).strftime("%Y-%m-%d")  # noqa: E731
    by_month = lambda t: t.astimezone(tz).strftime("%Y-%m")  # noqa: E731
    return {
        "month": _period(*args, month, end, *rates, by_day),
        "last_month": _period(*args, last_month, month, *rates, by_day),
        "year": _period(*args, year, end, *rates, by_month),
        "month_label": month.strftime("%Y-%m"),
        "last_month_label": last_month.strftime("%Y-%m"),
        "year_label": str(year.year),
        "dynamic_configured": bool(conf.get(CONF_DYN_PRICE_ENTITY)),
    }


def dynamic_price_function(hass: HomeAssistant, conf: dict[str, Any], means: dict[str, Series]) -> PriceAt | None:
    """Spot price per hour converted to EUR/kWh, plus the configured surcharge."""
    eid = conf.get(CONF_DYN_PRICE_ENTITY)
    if not eid:
        return None
    state = hass.states.get(eid)
    unit = str((state.attributes if state else {}).get("unit_of_measurement", "")).replace(" ", "").lower()
    factor = PRICE_UNITS.get(unit)
    if factor is None:
        return None
    surcharge = float(conf.get(CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT)) / 100
    factor *= 1 + float(conf.get(CONF_DYN_VAT, DEFAULT_DYN_VAT)) / 100
    series = means.get(eid, {})
    # Module 3's grid fee is the same whichever supplier: the dynamic tariff pays it too.
    fee = GridFee(conf, dt_util.get_default_time_zone())

    def dyn_at(t: datetime) -> float | None:
        value = series.get(t)
        return None if value is None else value * factor + surcharge + fee.hour_shift(t)

    return dyn_at


def period_span(unit: str, offset: int, now: datetime, tz: tzinfo) -> tuple[datetime, datetime]:
    """Local start and end of a month or year; offset 0 is the running one, -1 the one before."""
    local = now.astimezone(tz)
    at = local.year * 12 + local.month - 1 + offset if unit == "month" else (local.year + offset) * 12
    first = lambda i: datetime(i // 12, i % 12 + 1, 1, tzinfo=tz)  # noqa: E731
    return first(at), first(at + (1 if unit == "month" else 12))


def year_earlier(t: datetime) -> datetime:
    """The same local date and time a year earlier; 28 February for the 29th."""
    try:
        return t.replace(year=t.year - 1)
    except ValueError:
        return t.replace(year=t.year - 1, day=28)


# What a period is compared by with an earlier one.
BEFORE_KEYS = ("hours", "house_kwh", "pv_kwh", "grid_import_kwh", "net_cost_eur", "self_sufficiency")
# Only where there is something of it: a storage, feed-in, a car.
BEFORE_MORE = ("grid_export_kwh", "battery_out_kwh", "ev_kwh")
SAME_COVER = 0.95  # both have to have about the same hours recorded


def before_totals(period: dict[str, Any] | None, earlier: dict[str, Any] | None, label: str, length: float = 1.0) -> dict[str, Any] | None:
    """An earlier period, if it can be compared: a half recorded one says nothing.

    ``length``: how long the earlier span is against this one; February is no gap beside January."""
    if not period or not earlier:
        return None
    a, b = sorted((period["hours"] * length, earlier["hours"]))
    if a < b * SAME_COVER:
        return None
    more = {k: earlier.get(k) for k in BEFORE_MORE}
    if earlier.get("ev_without"):  # only "at least" that much
        more["ev_kwh"] = None
    return {"label": label, **{k: earlier[k] for k in BEFORE_KEYS}, **more}


async def _async_span(hass: HomeAssistant, coordinator: Any, start: datetime, end: datetime, unit: str, skip: frozenset[str] = frozenset(),
                      more: bool = False) -> dict[str, Any] | None:
    """Totals of one span with its days (month) or months (year), without the months in `skip` ("2025-12")."""
    conf, tz = coordinator.conf, dt_util.get_default_time_zone()
    means, supply = await _async_means(hass, conf, start, end, getattr(coordinator, "source", None))
    price = price_function(coordinator, means)
    key = "%Y-%m-%d" if unit == "month" else "%Y-%m"
    base = coordinator.tariffs.at("base_fee", float(conf.get(CONF_BASE_FEE) or 0))
    result = await hass.async_add_executor_job(
        _period, conf, means, start, end, price, coordinator.feed_in_function(), base,
        dynamic_price_function(hass, conf, means), lambda t: t.astimezone(tz).strftime(key),
        (lambda t: t.astimezone(tz).strftime("%Y-%m") in skip) if skip else None, more)
    return result and {**result, "price_flat": price.flat, **({"source": supply.report} if supply else {})}


async def async_first_month(hass: HomeAssistant, conf: dict[str, Any]) -> str | None:
    """The first month the house can be worked out for ("2023-09"); None without any statistics.

    From the grid's or the house's power, or from both grid counters where they began earlier."""
    if not has_sources(conf):
        return None
    starts = await async_own_starts(hass, conf, dt_util.utc_from_timestamp(0), None, "month")
    return dt_util.as_local(dt_util.utc_from_timestamp(min(starts))).strftime("%Y-%m") if starts else None


async def _async_whole(hass: HomeAssistant, coordinator: Any, longterm: View, start: datetime, end: datetime, unit: str) -> dict[str, Any] | None:
    """Totals of one span: the own statistics, and before they begin the months from Zeitarchiv."""
    own = None
    begin = month_start(longterm.cut)
    if end > begin:
        own = await _async_span(hass, coordinator, max(start, begin), end, unit, longterm.fill)
    whole = merge(own, longterm.months(start, end), longterm.fill)
    # Zeitarchiv gives whole months, so a single one has no days to show.
    return {**whole, "series": []} if whole and unit == "month" and whole.get("archive") else whole


async def _async_month_before(hass: HomeAssistant, coordinator: Any, longterm: View, start: datetime, end: datetime,
                              period: dict[str, Any] | None, whole: bool) -> dict[str, Any] | None:
    """The month before the one from ``start``; for the running one (not ``whole``) up to the same day and hour."""
    if not period:
        return None
    begin = (start - timedelta(days=1)).replace(day=1)
    to = start
    if not whole:
        end = end.replace(minute=0, second=0, microsecond=0)
        to = min(start, begin + (end - start))  # the 31st has no such day in a shorter month: all of it
        # Zeitarchiv's whole months cannot be taken up to a day.
        if to < start and (begin < month_start(longterm.cut) or begin.strftime("%Y-%m") in longterm.fill):
            return None
    if to <= begin:
        return None
    earlier = await _async_whole(hass, coordinator, longterm, begin, to, "month")
    return before_totals(period, earlier, begin.strftime("%Y-%m"), (to - begin) / (end - start))


async def async_get_period(hass: HomeAssistant, coordinator: Any, longterm: View, unit: str, offset: int, balance: dict[str, Any]) -> dict[str, Any]:
    """An earlier month or year, and the same one a year before it to compare with; a month also the one before (``prev``).

    For the running one (offset 0) its totals are given, unless Zeitarchiv has months to add, and the
    earlier ones count up to the same day."""
    tz, now = dt_util.get_default_time_zone(), dt_util.now()
    start, end = period_span(unit, offset, now, tz)
    if offset:
        period = await _async_whole(hass, coordinator, longterm, start, end, unit)
    elif longterm.months(start, end):
        period = await _async_whole(hass, coordinator, longterm, start, now.replace(minute=0, second=0, microsecond=0), unit)
    else:
        period = balance[unit]
    label = lambda t: t.strftime("%Y-%m" if unit == "month" else "%Y")  # noqa: E731
    before = None
    # The running one up to the same day: Zeitarchiv's whole months cannot answer that.
    to = year_earlier(end if offset else now.replace(minute=0, second=0, microsecond=0))
    # A gap filled from Zeitarchiv is a whole month: it cannot be taken up to the same day either.
    cut_short = not offset and to.strftime("%Y-%m") in longterm.fill and to != month_start(to.strftime("%Y-%m"))
    if period and not cut_short and (offset or year_earlier(start) >= month_start(longterm.cut)):
        before = before_totals(period, await _async_whole(hass, coordinator, longterm, year_earlier(start), to, unit), label(year_earlier(start)))
    prev = await _async_month_before(hass, coordinator, longterm, start, end if offset else now, period, bool(offset)) if unit == "month" else None
    first = longterm.first
    return {
        "available": True, "unit": unit, "label": label(start), "period": period if offset or (period and period.get("archive")) else None,
        "before": before, **({"prev": prev} if unit == "month" else {}), "first_month": first.strftime("%Y-%m") if first else balance.get("first_month"),
        "archive": longterm.archive.state,  # offline or busy: the panel asks again soon, Zeitarchiv may add months
    }


async def async_get_day(hass: HomeAssistant, coordinator: Any, day: date, balance: dict[str, Any]) -> dict[str, Any]:
    """One finished or running day from the recorder: its totals as the day card shows them, and its hours.

    Zeitarchiv gives whole months, so a single day only comes from Home Assistant's own statistics."""
    conf, tz, now = coordinator.conf, dt_util.get_default_time_zone(), dt_util.now()
    start = dt_util.start_of_local_day(datetime(day.year, day.month, day.day, tzinfo=tz))
    end = min(dt_util.start_of_local_day(start + timedelta(days=1, hours=3)), now.replace(minute=0, second=0, microsecond=0))
    first = balance.get("first_month")
    out: dict[str, Any] = {"available": True, "day": day.isoformat(), "first_day": f"{first}-01" if first else None, "total": None, "hours": []}
    if end <= start:
        return out
    means, _ = await _async_means(hass, conf, start, end, None)
    price = price_function(coordinator, means)

    def work() -> None:
        entries = []
        for t in _hours(start, end):
            snap = compute(_inputs_at(conf, means, t, counters=True))
            if snap.house is None:
                continue
            entries.append((t, snap))
            out["hours"].append({"hour": t.astimezone(tz).hour, "sun": round(snap.pv_to_house), "bat": round(snap.battery_to_house),
                                 "grid": round(snap.grid_to_house), "exp": round(snap.grid_export)})
        out["total"] = _totals(entries, price, coordinator.feed_in_function(), tz)

    await hass.async_add_executor_job(work)
    return out


YEAR_KEYS = (*SUMS, "self_sufficiency", "self_consumption", "savings_eur", "partial", "series")


async def async_get_years(hass: HomeAssistant, coordinator: Any, longterm: View, balance: dict[str, Any]) -> dict[str, Any]:
    """Every year from the first one with data, oldest first, and how Zeitarchiv answered."""
    tz, now = dt_util.get_default_time_zone(), dt_util.now()
    first, years = longterm.first, []
    for year in range(first.year if first else now.year, now.year + 1):
        start, end = period_span("year", year - now.year, now, tz)
        if year == now.year:
            end = now.replace(minute=0, second=0, microsecond=0)
        whole = balance["year"] if year == now.year and not longterm.months(start, end) else await _async_whole(hass, coordinator, longterm, start, end, "year")
        if whole:
            years.append({"year": year, **{k: whole.get(k) for k in YEAR_KEYS}, "archive": whole.get("archive"),
                          **({"source": whole["source"]} if "source" in whole else {})})
    return {"available": True, "first_day": first.isoformat() if first else None, "years": years, "archive": longterm.archive.state, "archive_partial": bool(getattr(longterm.archive, "partial", False)),
            "archive_tz": longterm.archive.zone}


async def _async_means(hass: HomeAssistant, conf: dict[str, Any], start: datetime, end: datetime,
                       source: Source | None = None) -> tuple[dict[str, Series], Supply | None]:
    """Hourly means of only the entities the balance needs, and what Zeitarchiv gave for its counters.

    With the setting "Home Assistant" (or no `source`) Zeitarchiv is not asked: everything is as it was."""
    other = {conf.get(CONF_PRICE_ENTITY), conf.get(CONF_DYN_PRICE_ENTITY)} - {None}
    power = set(_power_ids(conf)) - set(conf.get("consumers", [])) | {conf.get(CONF_HOUSE_POWER)} - {None}
    # The devices' own counters do not change the balance.
    supply = await source.async_supply(conf, start, end) if source is not None else None
    means = await async_statistics(hass, conf, start, end, power=power, other=other, meters=METER_ROLES - {"consumer"}, supply=supply)
    return means, supply


async def async_get_balance(hass: HomeAssistant, coordinator: Any) -> dict[str, Any]:
    """Collect a year of hourly means (only the entities the balance needs)."""
    if "recorder" not in hass.config.components:
        return {"available": False, "reason": "recorder"}
    conf = coordinator.conf
    tz = dt_util.get_default_time_zone()
    now = dt_util.now()
    month = dt_util.start_of_local_day(now).replace(day=1)
    start = min(month.replace(month=1), (month - timedelta(days=1)).replace(day=1))
    means, supply = await _async_means(hass, conf, start, now, getattr(coordinator, "source", None))
    # A year of hours takes a while to add up: not in the event loop. Prices and states are read here.
    price = price_function(coordinator, means)
    result = await hass.async_add_executor_job(
        build_balance, conf, means, now, tz, price,
        coordinator.feed_in_function(), dynamic_price_function(hass, conf, means))
    result["price_flat"] = price.flat
    if supply is not None:
        result["source"] = supply.report  # which months came from Zeitarchiv, and why the others did not
    result["first_month"] = await async_first_month(hass, conf)
    result["available"] = True
    result["generated"] = now.isoformat()
    return result
