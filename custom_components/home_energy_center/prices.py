"""Hourly prices for today and tomorrow from a price sensor's attributes.

Dynamic-price integrations publish the coming hours as a list in an attribute, each with
a start time and a price, but every one names them differently:

- EPEX Spot:            data: [{start_time, end_time, price_per_kwh}]
- Nord Pool (HACS):     raw_today / raw_tomorrow: [{start, end, value}]
- Energi Data Service:  raw_today / raw_tomorrow / forecast: [{hour, price}]
- others:               prices / forecast: [{startsAt|start|from|time, total|price|value}]

Quarter-hour prices are averaged per hour for the timeline and the balance; the car's plan
reads them as they are (quarter_prices). The result stays in the entity's unit; a few
integrations list the prices in another unit than the state (EUR/MWh next to ct/kWh), so the
list is scaled to match the state at the current hour.
"""

from __future__ import annotations

from datetime import datetime
import math
from typing import Any

from homeassistant.util import dt as dt_util

TIME_KEYS = ("start_time", "start", "startsAt", "starts_at", "from", "time", "datetime", "hour", "start_at")
VALUE_KEYS = ("price_per_kwh", "total", "price", "value", "marketprice", "price_eur_per_mwh", "price_ct_per_kwh")
SCALES = (1.0, 100.0, 0.01, 1000.0, 0.001, 10.0, 0.1)


def _start(value: Any, minutes: int = 60) -> datetime | None:
    """The start of the hour (or of the quarter hour) ``value`` falls in, in UTC."""
    if isinstance(value, datetime):
        t = value
    elif isinstance(value, str):
        t = dt_util.parse_datetime(value)
    else:
        return None
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt_util.get_default_time_zone())
    t = t.astimezone(dt_util.UTC)
    return t.replace(minute=t.minute - t.minute % minutes, second=0, microsecond=0)


def _number(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _items(attrs: dict[str, Any], value_keys: tuple[str, ...] = VALUE_KEYS) -> list[dict[str, Any]]:
    """Every list entry that looks like {time, value}, from all list attributes."""
    out: list[dict[str, Any]] = []
    for value in attrs.values():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            if any(k in value[0] for k in TIME_KEYS) and any(k in value[0] for k in value_keys):
                out.extend(v for v in value if isinstance(v, dict))
    return out


def _hourly(state: Any, value_keys: tuple[str, ...], minutes: int = 60) -> dict[datetime, float]:
    sums: dict[datetime, list[float]] = {}
    for item in _items(dict(state.attributes), value_keys):
        t = _start(next((item[k] for k in TIME_KEYS if k in item), None), minutes)
        v = next((n for k in value_keys if k in item and (n := _number(item[k])) is not None), None)
        if t is None or v is None:
            continue
        sums.setdefault(t, []).append(v)
    return {t: sum(vs) / len(vs) for t, vs in sums.items()}


GREEN_KEYS = ("carbon_intensity", "co2_intensity", "co2", "intensity", "gsi", "green_share", "value")


def hourly_co2(state: Any, now: datetime | None = None) -> tuple[dict[datetime, float], bool]:
    """CO2 per UTC hour, lower is cleaner, and whether it is in g/kWh.

    A sensor in g/kWh (Electricity Maps, CO2 Signal and the like) as it is; a green share or
    index in % (Grünstromindex and the like) as 100 minus it, so lower is cleaner there too.
    The current hour comes from the state when the list does not have it.
    """
    if state is None:
        return {}, False
    unit = str(state.attributes.get("unit_of_measurement", "")).replace(" ", "").lower()
    share = unit == "%"
    hours = _hourly(state, GREEN_KEYS)
    current = (now or dt_util.utcnow()).astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    live = _number(state.state)
    if current not in hours and live is not None:
        hours[current] = live
    if share:
        hours = {t: 100.0 - v for t, v in hours.items()}
    return hours, "g" in unit and not share


def hourly_prices(state: Any, now: datetime | None = None) -> dict[datetime, float]:
    """Mean price per UTC hour in the entity's unit; empty if the sensor lists no prices."""
    if state is None:
        return {}
    hours = _hourly(state, VALUE_KEYS)
    if not hours:
        return {}
    at = (now or dt_util.utcnow()).astimezone(dt_util.UTC)
    current = at.replace(minute=0, second=0, microsecond=0)
    # The state is the price of the current quarter hour when the list has quarters: compare with
    # that one, not with the mean of the hour, or a mix of prices around 0 gives a wrong unit.
    quarters = _hourly(state, VALUE_KEYS, 15)
    listed = quarters.get(at.replace(minute=at.minute - at.minute % 15, second=0, microsecond=0), hours.get(current))
    return _scaled(hours, listed, _number(state.state))


def _scaled(prices: dict[datetime, float], listed: float | None, live: float | None) -> dict[datetime, float]:
    """The list in the unit of the state, judged by what both say about now.

    A price near 0 says nothing about the unit (0.001 against 0.004 looks like a factor of 4 or of
    10): then the list stays as it is, as when the two agree."""
    typical = sorted(abs(v) for v in prices.values())
    typical_v = typical[len(typical) // 2] if typical else 0.0
    if listed and live and abs(listed) >= 0.25 * typical_v:
        ratio = live / listed
        scale = min(SCALES, key=lambda s: abs(math.log(abs(ratio) / s)) if ratio else math.inf)
        if abs(math.log(abs(ratio) / scale)) < 0.7 and scale != 1.0:
            return {t: v * scale for t, v in prices.items()}
    return prices


def quarter_prices(state: Any, now: datetime | None = None) -> dict[datetime, list[float]]:
    """The four quarter-hour prices of each UTC hour that lists all four and where they differ."""
    if state is None:
        return {}
    quarters = _hourly(state, VALUE_KEYS, 15)
    current = (now or dt_util.utcnow()).astimezone(dt_util.UTC)
    current = current.replace(minute=current.minute - current.minute % 15, second=0, microsecond=0)
    quarters = _scaled(quarters, quarters.get(current), _number(state.state))
    out: dict[datetime, list[float]] = {}
    for t in quarters:
        if t.minute:
            continue
        four = [quarters.get(t.replace(minute=m)) for m in (0, 15, 30, 45)]
        if None not in four and max(four) - min(four) > 1e-9:  # type: ignore[type-var, operator]
            out[t] = four  # type: ignore[assignment]
    return out


def cheapest_window(values: list[float | None], first: int, length: int = 3) -> dict[str, Any] | None:
    """The cheapest run of `length` hours starting at or after `first` (all prices known)."""
    best: tuple[float, int] | None = None
    for i in range(max(0, first), len(values) - length + 1):
        run = values[i:i + length]
        if any(v is None for v in run):
            continue
        avg = sum(run) / length  # type: ignore[arg-type]
        if best is None or avg < best[0] - 1e-9:
            best = (avg, i)
    if best is None:
        return None
    return {"start": best[1], "end": best[1] + length, "avg": round(best[0], 4)}
