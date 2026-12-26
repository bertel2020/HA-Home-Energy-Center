"""How good the load forecast is, day by day.

Each day keeps what the forecast said the evening before and what the house used (without the car).
For the days before this was recorded, the forecast is worked out as it would have been made then,
with the temperature measured that day; the view tells the two apart. From both come the rating,
the course of the error and what the outside temperature brings.

Pure Python, unit-tested; the coordinator stores the data.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date, timedelta
from typing import Any

from .heating import LoadLog, scale

PROFILE_DAYS = 7
# The load profile by the kind of day: the days of the same kind among the last TYPE_WINDOW.
TYPE_WINDOW = 28
TYPE_DAYS = 7
MIN_TYPE_DAYS = 3
KEEP = timedelta(days=400)
NEED = 14  # compared days one rating takes
GOOD, FAIR = 10, 20  # up to this many percent beside the forecast; above, it is poor
HIT_PCT = 10  # a day this close counts as a hit


def plain_days(today: date) -> list[date]:
    """The days of the plain load profile: the last PROFILE_DAYS before today."""
    return [today - timedelta(days=k) for k in range(1, PROFILE_DAYS + 1)]


def profile_days(today: date, workday: dict[date, bool], have: Collection[date]) -> dict[date, list[date]]:
    """Which earlier days make the load profile of today and of tomorrow.

    ``workday``: True for a workday, False for a weekend day or holiday. A day takes the most recent days
    of its kind that have data (``have``); with too few of them it takes the plain last days.
    """
    out: dict[date, list[date]] = {}
    for day in (today, today + timedelta(days=1)):
        kind = workday.get(day)
        same = [d for k in range(1, TYPE_WINDOW + 1)
                if (d := today - timedelta(days=k)) in have and kind is not None and workday.get(d) == kind]
        out[day] = same[:TYPE_DAYS] if len(same) >= MIN_TYPE_DAYS else plain_days(today)
    return out


def _off(rows: list[dict[str, Any]], key: str) -> float | None:
    """The mean error in percent of what was used; None without any use."""
    total = sum(r["kwh"] for r in rows)
    return round(sum(abs(r[key] - r["kwh"]) for r in rows) / total * 100, 1) if total > 0 else None


class LoadCourse:
    """Per iso date: ``kwh`` used, ``said`` and ``calc`` (recorded and worked out: [forecast, without temperature])."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        def part(key: str) -> dict[str, Any]:
            value = (data or {}).get(key)
            return dict(value) if isinstance(value, dict) else {}

        self.kwh: dict[str, float] = part("kwh")
        self.said: dict[str, list[float]] = part("said")
        self.calc: dict[str, list[float]] = part("calc")
        self.source: str | None = (data or {}).get("source")
        self.gone: set[date] = set()  # days without values; not stored, asked again after a restart

    def data(self) -> dict[str, Any]:
        return {"kwh": self.kwh, "said": self.said, "calc": self.calc, "source": self.source}

    def use(self, source: str | None) -> bool:
        """What tells the temperature. Another source: the days are worked out anew."""
        if source == self.source:
            return False
        self.source, self.calc = source, {}
        return True

    def measure(self, day: date, kwh: float) -> None:
        self.kwh[day.isoformat()] = round(kwh, 2)

    def expect(self, day: date, kwh: float, plain_kwh: float, now: date) -> bool:
        """Note the forecast for a day still ahead; the last one before it begins stands."""
        said = [round(kwh, 2), round(plain_kwh, 2)]
        if day <= now or self.said.get(day.isoformat()) == said:
            return False
        self.said[day.isoformat()] = said
        return True

    def prune(self, today: date) -> bool:
        """Drop the days that are too old. True: something changed."""
        first = (today - KEEP).isoformat()
        old = [(part, k) for part in (self.kwh, self.said, self.calc) for k in part if k < first]
        for part, k in old:
            del part[k]
        return bool(old)

    def open_days(self, today: date) -> list[date]:
        """The measured days without a forecast yet, oldest first."""
        return [date.fromisoformat(k) for k in sorted(self.kwh) if k < today.isoformat() and k not in self.said and k not in self.calc]

    def _work_out(self, today: date, workday: dict[date, bool], log: LoadLog | None) -> dict[str, list[float]]:
        """The forecast of the open days, each from the days before it. Kept once its temperature is settled."""
        have = {date.fromisoformat(k) for k in self.kwh}
        out: dict[str, list[float]] = {}
        for day in self.open_days(today):
            days = [d for d in profile_days(day, workday, have)[day] if d in have]
            if len(days) < MIN_TYPE_DAYS:
                continue
            key = day.isoformat()
            plain = sum(self.kwh[d.isoformat()] for d in days) / len(days)
            row = log.rows.get(key) if log else None
            shift = log.shifts(day, days, {day: row[0]}).get(day, 0.0) if log and row else 0.0
            out[key] = [round(plain * scale(plain * 1000, shift), 2), round(plain, 2)]
            if log is None or row or day in log.gone:
                self.calc[key] = out[key]
        return out

    def view(self, today: date, workday: dict[date, bool], log: LoadLog | None) -> dict[str, Any]:
        """The rating, the course of the error and the days behind it, for the panel."""
        log = log if self.source else None
        fresh = self._work_out(today, workday, log)
        days = []
        for key in sorted(self.kwh):
            guess = self.said.get(key) or self.calc.get(key) or fresh.get(key)
            if guess is None or key >= today.isoformat():
                continue
            temp = log.rows.get(key) if log else None
            days.append({"day": key, "kwh": self.kwh[key], "fc": guess[0], "plain": guess[1], "live": key in self.said,
                         **({"temp": round(temp[0], 1), "felt": round(log.felt(date.fromisoformat(key), temp[0]), 1)} if log and temp else {})})
        last, before = days[-NEED:], days[-2 * NEED:-NEED]
        pct = _off(last, "fc") if len(last) == NEED else None
        spans = [days[i - NEED + 1:i + 1] for i in range(NEED - 1, len(days))]
        out: dict[str, Any] = {
            "state": "learning", "n": len(last), "need": NEED, "days": days,
            "curve": [[s[-1]["day"], off, _off(s, "plain")] for s in spans if (off := _off(s, "fc")) is not None],
        }
        if pct is not None:
            shown = round(pct)
            out.update(
                state="good" if shown <= GOOD else "fair" if shown <= FAIR else "poor", pct=pct, plain_pct=_off(last, "plain"),
                before_pct=_off(before, "fc") if len(before) == NEED else None,
                off_kwh=round(sum(abs(r["fc"] - r["kwh"]) for r in last) / NEED, 1),
                bias_pct=round(sum(r["fc"] - r["kwh"] for r in last) / sum(r["kwh"] for r in last) * 100, 1),
                hits=sum(1 for r in last if abs(r["fc"] - r["kwh"]) <= r["kwh"] * HIT_PCT / 100))
        if (since := next((r["day"] for r in days if r["fc"] != r["plain"]), None)) is not None:
            out["cold_since"] = since
        if log and (line := log.line(today)) is not None:
            out["cold"] = {"per_degree": round(line[0], 2), "base_kwh": round(line[1], 2), "days": line[2]}
        return out
