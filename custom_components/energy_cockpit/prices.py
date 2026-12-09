"""Hourly prices for today and tomorrow from a price sensor's attributes.

Dynamic-price integrations publish the coming hours as a list in an attribute, each with
a start time and a price, but every one names them differently:

- EPEX Spot:            data: [{start_time, end_time, price_per_kwh}]
- Nord Pool (HACS):     raw_today / raw_tomorrow: [{start, end, value}]
- Energi Data Service:  raw_today / raw_tomorrow / forecast: [{hour, price}]
- others:               prices / forecast: [{startsAt|start|from|time, total|price|value}]

Quarter-hour prices are averaged per hour. The result stays in the entity's unit; a few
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


def _hour(value: Any) -> datetime | None:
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
    return t.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)


def _number(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _items(attrs: dict[str, Any]) -> list[dict[str, Any]]:
    """Every list entry that looks like {time, price}, from all list attributes."""
    out: list[dict[str, Any]] = []
    for value in attrs.values():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            if any(k in value[0] for k in TIME_KEYS) and any(k in value[0] for k in VALUE_KEYS):
                out.extend(v for v in value if isinstance(v, dict))
    return out


def hourly_prices(state: Any, now: datetime | None = None) -> dict[datetime, float]:
    """Mean price per UTC hour in the entity's unit; empty if the sensor lists no prices."""
    if state is None:
        return {}
    sums: dict[datetime, list[float]] = {}
    for item in _items(dict(state.attributes)):
        t = _hour(next((item[k] for k in TIME_KEYS if k in item), None))
        v = next((n for k in VALUE_KEYS if k in item and (n := _number(item[k])) is not None), None)
        if t is None or v is None:
            continue
        sums.setdefault(t, []).append(v)
    hours = {t: sum(vs) / len(vs) for t, vs in sums.items()}
    if not hours:
        return {}
    current = (now or dt_util.utcnow()).astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    listed, live = hours.get(current), _number(state.state)
    if listed and live:
        ratio = live / listed
        scale = min(SCALES, key=lambda s: abs(math.log(abs(ratio) / s)) if ratio else math.inf)
        if abs(math.log(abs(ratio) / scale)) < 0.7 and scale != 1.0:
            hours = {t: v * scale for t, v in hours.items()}
    return hours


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
