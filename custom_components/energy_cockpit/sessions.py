"""Charging sessions of the car: what went in, where it came from, what it cost. Pure Python, unit-tested.

The tracker is fed every reading of the car's power together with where the house's power came
from at that moment (sun, home battery, grid). The power since the last reading counts for the
time in between, so it works with readings at any pace. Car energy is split like the house's
supply; the grid part costs the price of that moment, sun and battery cost nothing extra.

A session starts with the first reading above the charging threshold and ends when the car is
unplugged or has not charged for an hour (a cloud pausing solar charging does not split it).

With the wallbox's energy meter, a session's kWh are the meter's difference; the shares and
the cost keep the split of the power readings, scaled to the meter.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

ON_W = 100.0
GAP = timedelta(hours=1)
# Readings further apart than this only count for this long: a gap is not charging.
MAX_STEP = timedelta(minutes=15)
MIN_KWH = 0.3
KEEP = 400


def _r(v: float, n: int = 3) -> float:
    return round(v, n)


class SessionTracker:
    """Collects charging sessions; ``sessions`` holds the finished ones, oldest first."""

    def __init__(self, sessions: list[dict[str, Any]] | None = None, current: dict[str, Any] | None = None) -> None:
        self.sessions: list[dict[str, Any]] = list(sessions or [])
        self.current: dict[str, Any] | None = current
        self._last: tuple[datetime, float, tuple[float, float, float], float | None] | None = None
        self._meter: float | None = None  # the meter at the last reading, before a session starts

    @staticmethod
    def _metered(cur: dict[str, Any]) -> float | None:
        """kWh by the meter, when it fits the power readings.

        A reset, a meter per session that starts again at 0, a meter that hangs or a wrong sensor
        does not fit: then the power readings count.
        """
        a, b = cur.get("meter_from"), cur.get("meter_to")
        if a is None or b is None:
            return None
        delta = b - a
        return delta if max(0.0, cur["kwh"] * 0.6 - 0.5) <= delta <= cur["kwh"] * 1.5 + 0.5 else None

    @classmethod
    def scaled(cls, cur: dict[str, Any]) -> dict[str, Any]:
        """A session with its energy from the meter, the split kept."""
        delta = cls._metered(cur)
        if delta is None or cur["kwh"] <= 0:
            return cur
        f = delta / cur["kwh"]
        out = {**cur, "kwh": delta, "metered": True}
        for k in ("pv_kwh", "bat_kwh", "grid_kwh", "cost_eur", "noprice_kwh"):
            if k in cur:
                out[k] = cur[k] * f
        return out

    def observe(self, now: datetime, w: float | None, shares: tuple[float, float, float] | None,
                price: float | None, soc: float | None, connected: bool | None,
                meter: float | None = None) -> dict[str, Any] | None:
        """Take one reading. ``shares`` is (sun, battery, grid) of the house supply, summing to 1.

        ``meter``: the wallbox's energy meter in kWh, if it has one. Returns the session that just ended, if any.
        """
        before, self._meter = self._meter, meter if meter is not None else self._meter
        last, self._last = self._last, (now, w or 0.0, shares or (0.0, 0.0, 1.0), price)
        cur = self.current
        if last is not None and cur is not None:
            t0, w0, sh0, p0 = last
            dt = min(max(now - t0, timedelta(0)), MAX_STEP)
            kwh = w0 * dt.total_seconds() / 3.6e6 if w0 > ON_W else 0.0
            if kwh > 0:
                cur["kwh"] += kwh
                cur["pv_kwh"] += kwh * sh0[0]
                cur["bat_kwh"] += kwh * sh0[1]
                cur["grid_kwh"] += kwh * sh0[2]
                cur["cost_eur"] += kwh * sh0[2] * (p0 or 0.0)
                if p0 is None:  # no price known: counted, but not as free power
                    cur["noprice_kwh"] = cur.get("noprice_kwh", 0.0) + kwh * sh0[2]
                cur["minutes"] += dt.total_seconds() / 60
        if w is not None and w > ON_W:
            if cur is None:
                cur = self.current = {"start": now.isoformat(), "kwh": 0.0, "pv_kwh": 0.0, "bat_kwh": 0.0, "grid_kwh": 0.0,
                                      "cost_eur": 0.0, "minutes": 0.0, "soc_from": soc, "soc_to": soc}
                start = before if before is not None else meter
                if start is not None:
                    cur["meter_from"] = start
            cur["last_on"] = now.isoformat()
        if cur is None:
            return None
        if meter is not None and cur.get("meter_from") is not None:
            cur["meter_to"] = meter
        if soc is not None:
            cur["soc_to"] = soc
            if cur.get("soc_from") is None:
                cur["soc_from"] = soc
        quiet = now - datetime.fromisoformat(cur.get("last_on") or cur["start"])
        if connected is False or quiet >= GAP:
            return self._finish()
        return None

    def _finish(self) -> dict[str, Any] | None:
        cur, self.current = self.current, None
        if cur is None or cur["kwh"] < MIN_KWH:
            return None
        cur = self.scaled(cur)
        done = {
            "start": cur["start"], "end": cur.get("last_on") or cur["start"],
            "kwh": _r(cur["kwh"], 2), "pv_kwh": _r(cur["pv_kwh"], 2), "bat_kwh": _r(cur["bat_kwh"], 2),
            "grid_kwh": _r(cur["grid_kwh"], 2), "cost_eur": _r(cur["cost_eur"], 2), "minutes": round(cur["minutes"]),
            "soc_from": None if cur.get("soc_from") is None else round(cur["soc_from"]),
            "soc_to": None if cur.get("soc_to") is None else round(cur["soc_to"]),
        }
        if cur.get("noprice_kwh", 0.0) >= 0.01:
            done["noprice_kwh"] = _r(cur["noprice_kwh"], 2)
        if cur.get("metered"):
            done["metered"] = True
        if cur.get("other"):  # another car: counts for energy and cost, not for the own car's km
            done["other"] = True
        if cur.get("eta_kwh"):  # the charging loss measured during it, in %
            done["loss"] = round((1 - cur["eta_w"] / cur["eta_kwh"]) * 100)
        self.sessions = (self.sessions + [done])[-KEEP:]
        return done

    def store(self) -> dict[str, Any]:
        return {"sessions": self.sessions, "current": self.current}


def summary(s: dict[str, Any]) -> dict[str, Any]:
    """A session for the panel: shares and price per kWh added."""
    kwh = s["kwh"] or 0.0
    return {**s, "pv_share": round((s["pv_kwh"] + s.get("bat_kwh", 0)) / kwh, 3) if kwh else 0.0,
            "ct_kwh": round(s["cost_eur"] / kwh * 100, 1) if kwh else None}


def months(sessions: list[dict[str, Any]], tz: Any, consumption: float | None,
           compare: dict[str, float] | None, n: int = 6, now: datetime | None = None) -> list[dict[str, Any]]:
    """Totals of the last ``n`` months, newest first, with cost per 100 km and the combustion car's."""
    now = (now or datetime.now(tz)).astimezone(tz)
    keys = []
    y, m = now.year, now.month
    for _ in range(n):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    tot = {k: {"month": k, "n": 0, "kwh": 0.0, "pv_kwh": 0.0, "grid_kwh": 0.0, "cost_eur": 0.0, "noprice_kwh": 0.0, "other_kwh": 0.0} for k in keys}
    for s in sessions:
        k = datetime.fromisoformat(s["start"]).astimezone(tz).strftime("%Y-%m")
        if k in tot:
            t = tot[k]
            t["n"] += 1
            if s.get("other"):
                t["other_kwh"] += s["kwh"]
            t["kwh"] += s["kwh"]
            t["pv_kwh"] += s["pv_kwh"] + s.get("bat_kwh", 0)
            t["grid_kwh"] += s["grid_kwh"]
            t["cost_eur"] += s["cost_eur"]
            t["noprice_kwh"] += s.get("noprice_kwh", 0.0)
    out = []
    for k in keys:
        t = tot[k]
        own = t["kwh"] - t["other_kwh"]  # km only for the own car
        km = own / consumption * 100 if consumption and own > 0.05 else None
        fuel = km / 100 * compare["l_100km"] * compare["eur_l"] if km and compare else None
        out.append({**{x: _r(v, 2) if isinstance(v, float) else v for x, v in t.items()},
                    "pv_share": round(t["pv_kwh"] / t["kwh"], 3) if t["kwh"] else None,
                    "km": None if km is None else round(km),
                    "eur_100km": round(t["cost_eur"] * own / t["kwh"] / km * 100, 2) if km else None,
                    "fuel_eur": None if fuel is None else round(fuel, 2)})
    return out


def periods(sessions: list[dict[str, Any]], tz: Any, price_now: float | None,
            now: datetime | None = None) -> list[dict[str, Any]]:
    """Totals over the last 30 days, the last 365 days and this calendar year.

    ``saved_eur``: what the solar and battery part would have cost from the grid, at the average
    grid price of those sessions (or today's price when they took nothing from the grid).
    """
    now = (now or datetime.now(tz)).astimezone(tz)
    spans = (("30d", now - timedelta(days=30)), ("365d", now - timedelta(days=365)),
             ("year", now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)))
    out = []
    for key, since in spans:
        chosen = [s for s in sessions if datetime.fromisoformat(s["start"]) >= since]
        kwh = sum(s["kwh"] for s in chosen)
        sun = sum(s["pv_kwh"] + s.get("bat_kwh", 0) for s in chosen)
        grid = sum(s["grid_kwh"] for s in chosen)
        cost = sum(s["cost_eur"] for s in chosen)
        priced = grid - sum(s.get("noprice_kwh", 0.0) for s in chosen)
        grid_price = cost / priced if priced >= 0.5 else price_now
        out.append({"key": key, "n": len(chosen), "kwh": _r(kwh, 1), "pv_share": round(sun / kwh, 3) if kwh else None,
                    "cost_eur": _r(cost, 2), "ct_kwh": round(cost / kwh * 100, 1) if kwh else None,
                    "saved_eur": None if grid_price is None else _r(sun * grid_price, 2)})
    return out
