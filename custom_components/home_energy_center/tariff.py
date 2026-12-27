"""Fixed against dynamic tariff over the past hours. Pure Python, unit-tested.

Per hour the grid import is priced both ways: with the fixed price, and with the spot price
(net) plus VAT plus the surcharge of a dynamic offer. The difference splits exactly into the
monthly base fees, the price level and the timing (buying when the exchange is dear or cheap).
What charging the car at cheaper hours would have added is counted on its own, never mixed in.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

HOUR = timedelta(hours=1)
MONTH_H = 730.0  # hours of an average month, for the base fees
MIN_DAYS = 30  # full days before there is a result
FULL_DAY_H = 23
NIGHT_FROM, NIGHT_TO = 17, 6  # a charge begun in this stretch may move to the night's cheap hours
DEFAULT_READY_H = 7


@dataclass(slots=True)
class Hour:
    t: datetime  # UTC start
    kwh: float  # drawn from the grid
    fix: float  # EUR/kWh the own or offered fixed price
    spot: float  # EUR/kWh on the exchange, net


def full_days(hours: list[Hour], tz: tzinfo) -> int:
    count: dict[date, int] = {}
    for h in hours:
        day = h.t.astimezone(tz).date()
        count[day] = count.get(day, 0) + 1
    return sum(n >= FULL_DAY_H for n in count.values())


def shift_car(
    sessions: Iterable[dict[str, Any]], price_at: Callable[[datetime], float | None], max_kw: float,
    ready_hour: Callable[[date], int], tz: tzinfo,
) -> dict[datetime, tuple[float, float]]:
    """What moving night charges into their cheapest hours would have saved.

    Per hour the charge was really drawn in: (kWh, EUR per kWh price unit saved). A session
    begun in the evening or at night may use every hour from its start to the next departure;
    charges begun by day are mostly solar and stay. Never more than ``max_kw`` in an hour.
    """
    out: dict[datetime, tuple[float, float]] = {}
    for s in sessions:
        drawn = [(datetime.fromisoformat(r[0]).astimezone(UTC), r[3]) for r in s.get("slots") or [] if r[3] > 0]
        if not drawn or max_kw <= 0:
            continue
        begin = datetime.fromisoformat(s["start"]).astimezone(tz)
        if NIGHT_TO <= begin.hour < NIGHT_FROM:
            continue
        if any(price_at(t) is None for t, _ in drawn):
            continue
        leave_day = begin.date() + timedelta(days=1 if begin.hour >= NIGHT_FROM else 0)
        leave = datetime(leave_day.year, leave_day.month, leave_day.day, ready_hour(leave_day), tzinfo=tz).astimezone(UTC)
        first = begin.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        end = max(leave, drawn[-1][0] + HOUR)
        window = [first + HOUR * i for i in range(int((end - first) / HOUR))]
        need = sum(kwh for _, kwh in drawn)
        cheap = 0.0
        for t in sorted((t for t in window if price_at(t) is not None), key=price_at):
            take = min(need, max_kw)
            cheap += take * price_at(t)
            need -= take
            if need <= 1e-9:
                break
        was = sum(kwh * price_at(t) for t, kwh in drawn)
        saved = was - cheap
        if need > 1e-9 or saved <= 0:
            continue
        total = sum(kwh for _, kwh in drawn)
        for t, kwh in drawn:  # booked on the hours it was drawn in, by its share
            old = out.get(t, (0.0, 0.0))
            out[t] = (old[0] + kwh, old[1] + saved * kwh / total)
    return out


def compare(
    hours: list[Hour], *, surcharge: float, vat: float, base_fix: float, base_dyn: float,
    shift: dict[datetime, tuple[float, float]], tz: tzinfo,
) -> dict[str, Any] | None:
    """A fixed tariff today: what a dynamic offer would have cost. None without any import.

    ``shift`` comes from shift_car with net spot prices.
    """
    kwh = sum(h.kwh for h in hours)
    if not hours or kwh <= 0:
        return None
    up = 1 + vat
    months = len(hours) / MONTH_H
    fix_work = sum(h.kwh * h.fix for h in hours)
    dyn_work = sum(h.kwh * (up * h.spot + surcharge) for h in hours)
    fixed, dynamic = fix_work + months * base_fix, dyn_work + months * base_dyn
    spot_w = sum(h.kwh * h.spot for h in hours) / kwh
    spot_mean = sum(h.spot for h in hours) / len(hours)
    fix_w = fix_work / kwh
    base = months * (base_dyn - base_fix)
    timing = kwh * up * (spot_w - spot_mean)
    shifted = {t: (k, up * eur) for t, (k, eur) in shift.items()}
    counted = {h.t for h in hours}
    car_kwh = sum(k for t, (k, _) in shifted.items() if t in counted)
    car_eur = sum(eur for t, (_, eur) in shifted.items() if t in counted)

    by_month: dict[str, list[float]] = {}  # delta, car, kWh, dynamic work EUR, fixed work EUR
    by_week: dict[date, float] = {}
    by_hour = [[0.0, 0.0, 0] for _ in range(24)]  # kWh, spot sum, count: by hour of the local day
    for h in hours:
        local = h.t.astimezone(tz)
        delta = h.kwh * (up * h.spot + surcharge - h.fix) + (base_dyn - base_fix) / MONTH_H
        row = by_month.setdefault(local.strftime("%Y-%m"), [0.0, 0.0, 0.0, 0.0, 0.0])
        row[0] += delta
        row[1] += shifted.get(h.t, (0.0, 0.0))[1]
        row[2] += h.kwh
        row[3] += h.kwh * (up * h.spot + surcharge)
        row[4] += h.kwh * h.fix
        slot = by_hour[local.hour]
        slot[0] += h.kwh
        slot[1] += h.spot
        slot[2] += 1
        week = local.date() - timedelta(days=local.weekday())
        by_week[week] = by_week.get(week, 0.0) + delta
    worst = max(by_week.items(), key=lambda x: x[1])
    threshold = fix_w - up * spot_w - base / kwh
    return {
        "import_kwh": kwh,
        "fixed_eur": fixed,
        "dynamic_eur": dynamic,
        "difference_eur": dynamic - fixed,
        "shifted_eur": dynamic - car_eur,
        "car_kwh": car_kwh,
        "fix_ct": fix_w * 100,
        "dynamic_ct": dyn_work / kwh * 100,
        "base_eur": base,
        "timing_eur": timing,
        "level_eur": dynamic - fixed - base - timing,
        "spot_ct": spot_w * 100,
        "spot_mean_ct": spot_mean * 100,
        "threshold_ct": threshold * 100,
        "threshold_shifted_ct": (threshold + car_eur / kwh) * 100,
        "months": [
            {"k": k, "delta_eur": d, "car_eur": c, "kwh": w, "dynamic_ct": dw / w * 100 if w > 0 else None, "fix_ct": fw / w * 100 if w > 0 else None}
            for k, (d, c, w, dw, fw) in sorted(by_month.items())
        ],
        # Grid import and mean exchange price (net, ct/kWh) by hour of the local day.
        "profile": [{"kwh": w, "spot_ct": sp / n * 100 if n else None} for w, sp, n in by_hour],
        "worst_week": {"from": worst[0].isoformat(), "delta_eur": worst[1]} if worst[1] > 0 else None,
    }


def compare_dynamic(
    hours: list[Hour], *, base_own: float, offer: float, base_offer: float, car: dict[datetime, float], tz: tzinfo,
) -> dict[str, Any] | None:
    """A dynamic tariff today (``spot`` holds the own all-in price): what a fixed offer would have cost.

    ``car``: grid kWh of the car per hour. What its timing gained is measured against the
    mean price of that day.
    """
    kwh = sum(h.kwh for h in hours)
    if not hours or kwh <= 0:
        return None
    months = len(hours) / MONTH_H
    paid = sum(h.kwh * h.spot for h in hours) + months * base_own
    fixed = kwh * offer + months * base_offer
    days: dict[date, list[float]] = {}
    for h in hours:
        days.setdefault(h.t.astimezone(tz).date(), []).append(h.spot)
    mean = {d: sum(v) / len(v) for d, v in days.items()}
    gain = sum(car.get(h.t, 0.0) * (mean[h.t.astimezone(tz).date()] - h.spot) for h in hours)
    by_month: dict[str, list[float]] = {}  # delta, kWh, dynamic work EUR, fixed work EUR
    for h in hours:
        key = h.t.astimezone(tz).strftime("%Y-%m")
        row = by_month.setdefault(key, [0.0, 0.0, 0.0, 0.0])
        row[0] += h.kwh * (offer - h.spot) + (base_offer - base_own) / MONTH_H
        row[1] += h.kwh
        row[2] += h.kwh * h.spot
        row[3] += h.kwh * offer
    return {
        "import_kwh": kwh,
        "paid_eur": paid,
        "unshifted_eur": paid + gain,
        "offer_eur": fixed,
        "difference_eur": fixed - paid,  # positive: dynamic was cheaper
        "shift_gain_eur": gain,
        "paid_ct": sum(h.kwh * h.spot for h in hours) / kwh * 100,
        "threshold_ct": (paid - months * base_offer) / kwh * 100,
        "months": [
            {"k": k, "delta_eur": d, "kwh": w, "dynamic_ct": dw / w * 100 if w > 0 else None, "fix_ct": fw / w * 100 if w > 0 else None}
            for k, (d, w, dw, fw) in sorted(by_month.items())
        ],
    }
