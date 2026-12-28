"""How good the load forecast is, day by day.

Each day keeps what the forecast said the evening before and what the house used (without the car).
For the days before this was recorded, the forecast is worked out as it would have been made then,
with the temperature measured that day; the view tells the two apart. From both come the rating,
the course of the error and what the outside temperature brings. The same days decide what the
forecast is made from: earlier days of the same kind, or simply the last days, where those came closer.

Pure Python, unit-tested; the coordinator stores the data.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import date, timedelta
from typing import Any

from .heating import LoadLog, scale

PROFILE_DAYS = 7
# The load profile by the kind of day: the days of the same kind among the last TYPE_WINDOW.
TYPE_WINDOW = 28
TYPE_DAYS = 7
MIN_TYPE_DAYS = 3
KEEP = timedelta(days=400)
LOOK_BACK = 120  # so far back the normal days before a long absence are looked for
NEED = 14  # compared days one rating takes
GOOD, FAIR = 10, 20  # up to this many percent beside the forecast; above, it is poor
BAND_DAYS = 21  # days the band of the forecast is learnt from
BAND_OUT = 0.1  # share of them left out on each side: about 8 of 10 days lie within
HIT_PCT = 10  # a day this close counts as a hit


def plain_days(today: date, away: Collection[date] = ()) -> list[date]:
    """The days of the plain load profile: the last PROFILE_DAYS before today. Days on which nobody was at home
    (``away``) are no normal ones: the days before them take their place."""
    days = [d for k in range(1, LOOK_BACK + 1) if (d := today - timedelta(days=k)) not in away][:PROFILE_DAYS]
    return days if len(days) == PROFILE_DAYS else [today - timedelta(days=k) for k in range(1, PROFILE_DAYS + 1)]


def profile_days(today: date, workday: dict[date, bool], have: Collection[date],
                 by_kind: bool = True, away: Collection[date] = ()) -> dict[date, list[date]]:
    """Which earlier days make the load profile of today and of tomorrow.

    ``workday``: True for a workday, False for a weekend day or holiday. A day takes the most recent days
    of its kind that have data (``have``); with too few of them, or without ``by_kind`` (see ``LoadCourse.pick``), it takes the plain last days.
    Days in ``away`` count for neither.
    """
    out: dict[date, list[date]] = {}
    for day in (today, today + timedelta(days=1)):
        kind = workday.get(day)
        same = [d for k in range(1, TYPE_WINDOW + 1)
                if (d := today - timedelta(days=k)) in have and d not in away and kind is not None and workday.get(d) == kind]
        out[day] = same[:TYPE_DAYS] if by_kind and len(same) >= MIN_TYPE_DAYS else plain_days(today, away)
    return out


def _off(rows: list[dict[str, Any]], key: str) -> float | None:
    """The mean error in percent of what was used; None without any use."""
    total = sum(r["kwh"] for r in rows)
    return round(sum(abs(r[key] - r["kwh"]) for r in rows) / total * 100, 1) if total > 0 else None


def _band(rows: list[dict[str, Any]]) -> list[float] | None:
    """Between how many times the forecast the use lay on the last BAND_DAYS days, without the outer days; None with
    too few of them."""
    ratios = sorted(r["kwh"] / r["fc"] for r in rows[-BAND_DAYS:] if r["fc"] > 0)
    if len(ratios) < BAND_DAYS:
        return None

    def at(share: float) -> float:
        i, part = divmod(share * (len(ratios) - 1), 1)
        low, high = ratios[int(i)], ratios[min(int(i) + 1, len(ratios) - 1)]
        return round(low + (high - low) * part, 3)

    return [at(BAND_OUT), at(1 - BAND_OUT)]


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

    def forget(self, days: Collection[date]) -> bool:
        """Drop the days on which nobody was at home: they say nothing about the forecast. True: something changed."""
        old = [(part, k) for part in (self.kwh, self.said, self.calc) for d in days if (k := d.isoformat()) in part]
        for part, k in old:
            del part[k]
        return bool(old)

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

    def _guess(self, day: date, workday: dict[date, bool], have: set[date], log: LoadLog | None,
               by_kind: bool) -> list[float] | None:
        """[forecast, without temperature] for a past day from the days before it; None with too few of them."""
        days = [d for d in profile_days(day, workday, have, by_kind)[day] if d in have]
        if len(days) < MIN_TYPE_DAYS:
            return None
        plain = sum(self.kwh[d.isoformat()] for d in days) / len(days)
        row = log.rows.get(day.isoformat()) if log else None
        shift = log.shifts(day, days, {day: row[0]}).get(day, 0.0) if log and row else 0.0
        return [round(plain * scale(plain * 1000, shift), 2), round(plain, 2)]

    def pick(self, today: date, workday: dict[date, bool], log: LoadLog | None,
             memo: dict[tuple[date, bool], list[float] | None] | None = None) -> dict[str, Any] | None:
        """Whether the forecasts made on ``today`` take the days of the same kind or the plain last days:
        what came closer on the last NEED days before it. A weekly rhythm speaks for the kind of day, a use
        that changes fast for the last days. None without enough days to compare: then the kind of day.

        ``memo`` keeps the days worked out, for picks of several days.
        """
        log, memo = log if self.source else None, {} if memo is None else memo
        have = {date.fromisoformat(k) for k in self.kwh}
        rows: list[dict[str, Any]] = []
        for day in (today - timedelta(days=k) for k in range(1, TYPE_WINDOW + 1)):
            if day not in have:
                continue
            for by_kind in (True, False):
                if (day, by_kind) not in memo:
                    memo[day, by_kind] = self._guess(day, workday, have, log, by_kind)
            kind, plain = memo[day, True], memo[day, False]
            if kind and plain:
                rows.append({"kwh": self.kwh[day.isoformat()], "kind": kind[0], "plain": plain[0]})
            if len(rows) == NEED:
                break
        if len(rows) < NEED or (kind_pct := _off(rows, "kind")) is None or (plain_pct := _off(rows, "plain")) is None:
            return None
        return {"by_kind": kind_pct <= plain_pct, "kind_pct": kind_pct, "plain_pct": plain_pct, "n": NEED}

    def picked(self, days: Iterable[date], workday: dict[date, bool], log: LoadLog | None) -> dict[date, bool]:
        """Per day whether its forecast took the days of the same kind, as picked the evening before."""
        memo: dict[tuple[date, bool], list[float] | None] = {}
        return {day: pick["by_kind"] if (pick := self.pick(day - timedelta(days=1), workday, log, memo)) else True for day in days}

    def _work_out(self, today: date, workday: dict[date, bool], log: LoadLog | None) -> dict[str, list[float]]:
        """The forecast of the open days, each from the days before it. Kept once its temperature is settled."""
        have = {date.fromisoformat(k) for k in self.kwh}
        out: dict[str, list[float]] = {}
        for day, by_kind in self.picked(self.open_days(today), workday, log).items():
            if (guess := self._guess(day, workday, have, log, by_kind)) is None:
                continue
            key = day.isoformat()
            out[key] = guess
            if log is None or key in log.rows or day in log.gone:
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
        if (band := _band(days)) is not None:
            out["band"] = band
        if (since := next((r["day"] for r in days if r["fc"] != r["plain"]), None)) is not None:
            out["cold_since"] = since
        if log and (line := log.line(today)) is not None:
            out["cold"] = {"per_degree": round(line[0], 2), "base_kwh": round(line[1], 2), "days": line[2]}
        return out
