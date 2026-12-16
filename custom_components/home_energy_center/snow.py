"""Snow on the roof: when it lies there, the forecast knows the sun but not the cover.

No snow data needed, the roof tells it itself: next to nothing came from it although the sun was
forecast, and it stays cold. Snow depth from a weather service does worse, because the roof is
often free long before the meadow is. Checked against three winters of real yields.

The forecast is one for all systems, so each roof's part of it comes from the days it was free.
Balcony modules are left out: they stand steep and clear within a day.

Pure Python, unit-tested.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

COVERED = 0.25  # a roof that brings less than this part of its usual yield is under snow
THAW_C = 4.0  # on a day this warm it slides off
LOOK_BACK = 7  # days: a darker day tells nothing, then the one before counts
MIN_PEAK_H = 1 / 3  # expected yield a day needs to tell something, in hours at the roof's peak
MIN_FREE_DAYS = 3  # days without snow to know the roof's part from


def _roof_days(rows: dict[str, list[Any]], made: dict[str, dict[datetime, float]], roof: str, now: datetime, tz: tzinfo) -> dict[date, list[float]]:
    """Per day, from the finished hours: forecast, the roof's yield, the yield of all systems (Wh)."""
    out: dict[date, list[float]] = {}
    for k, row in rows.items():
        t = datetime.fromisoformat(k)
        vals = [s.get(t) for s in made.values()]
        if row[0] is None or t + timedelta(hours=1) > now or any(v is None for v in vals):
            continue
        d = out.setdefault(t.astimezone(tz).date(), [0.0, 0.0, 0.0])
        d[0] += row[0]
        d[1] += max(0.0, made[roof][t])
        d[2] += sum(max(0.0, v) for v in vals)
    return out


def snowed_in(
    rows: dict[str, list[Any]], made: dict[str, dict[datetime, float]], roofs: list[str],
    now: datetime, tz: tzinfo, warmest: dict[date, float],
) -> dict[str, dict[str, Any]]:
    """The roofs under snow: {roof: {"share": its part of the forecast, "days": the days it stays covered}}.

    ``rows``: the forecast log. ``made``: mean power per hour of every PV system. ``warmest``: the
    day's highest temperature, for today and tomorrow. Today's finished hours decide once they
    should have brought enough, before that the last day that did.
    """
    today = now.astimezone(tz).date()
    out: dict[str, dict[str, Any]] = {}
    for roof in roofs:
        if roof not in made:
            continue
        days = _roof_days(rows, made, roof, now, tz)
        peak = max((w for w in made[roof].values()), default=0.0)
        ratios = sorted(m / fc for d, (fc, m, _) in days.items() if d < today and fc > peak * MIN_PEAK_H)
        if not ratios or peak <= 0:
            continue
        good = ratios[int(0.8 * (len(ratios) - 1))]  # a good day: snow and fog lie below it
        free = [v for d, v in days.items() if d < today and v[0] > peak * MIN_PEAK_H and v[1] >= 0.5 * good * v[0]]
        if len(free) < MIN_FREE_DAYS:
            continue
        if sum(v[2] for v in free) <= 0:
            continue  # no system brought anything on any day: nothing to tell a roof's part from
        usual = sum(v[1] for v in free) / sum(v[0] for v in free)
        share = sum(v[1] for v in free) / sum(v[2] for v in free)
        for back in range(LOOK_BACK + 1):
            fc, m, _ = days.get(today - timedelta(days=back), (0.0, 0.0, 0.0))
            if fc * usual >= peak * MIN_PEAK_H:
                covered = m < COVERED * fc * usual
                break
        else:
            continue
        until = []
        for d in (today, today + timedelta(days=1)):
            if not covered or warmest.get(d, THAW_C) >= THAW_C:
                break
            until.append(d)
        if until:
            out[roof] = {"share": share, "days": until}
    return out


def without(forecast: dict[datetime, float], snow: dict[str, dict[str, Any]], tz: tzinfo) -> dict[datetime, float]:
    """The forecast without the part of the covered roofs, on the days they stay covered."""
    if not snow:
        return forecast
    return {t: wh * max(0.0, 1 - sum(s["share"] for s in snow.values() if t.astimezone(tz).date() in s["days"])) for t, wh in forecast.items()}
