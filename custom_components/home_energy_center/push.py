"""The most important notices on the phone: when one goes out, and when it waits. Pure Python, unit-tested.

What is true right now comes in as a list of ``News``, each with a key that stands for one occasion (a
departure, a fault, a run). A key told once is not told again until its occasion is over. Outside the
hours the user chose nothing goes out: what is still true in the morning is told then, several together.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from typing import Any

# The topics in the panel's order, and whether each is on without a choice.
TOPICS = {"car": True, "fault": True, "run": True, "more": True, "less": True, "carcheck": True, "pay": True, "away": True, "use": False}
URGENT = {"car", "fault", "away"}  # may come at night too, if the user wants
DEFAULT_FROM, DEFAULT_TO = 8, 21

# Something is over once it was away this long: a contact that flickers is no new fault.
REARM = {"fault": timedelta(minutes=30), "run": timedelta(hours=2), "more": timedelta(0), "less": timedelta(0), "carcheck": timedelta(0)}
FAULT_FOR = timedelta(minutes=5)
METER_FOR = timedelta(minutes=15)

# The car: from this long before the departure, and before the messages stop for the night.
CAR_AHEAD = timedelta(hours=12)
BEFORE_NIGHT = timedelta(minutes=30)
CAR_SPARE = timedelta(minutes=30)  # time to plug it in after the message
# Unplugged so shortly before the departure, it left early.
CAR_GONE = timedelta(hours=3)
CAR_LATE = timedelta(minutes=30)  # too late to do anything about a plan that falls short
CAR_MIN_KWH = 1.0
UNPLUGGED_FOR = timedelta(minutes=15)
SHORT_FOR = timedelta(minutes=10)


@dataclass(frozen=True)
class News:
    """One thing worth a message. ``p``: what its text needs."""

    key: str
    text: str
    url: str
    p: dict[str, Any] = field(default_factory=dict)

    @property
    def topic(self) -> str:
        return self.key.split(":", 1)[0]


def awake(at: datetime, start: int, end: int, tz: tzinfo) -> bool:
    """Whether messages may come at ``at``: from the full hour ``start`` until ``end``."""
    return start <= at.astimezone(tz).hour < end


def remind_at(depart: datetime, need_h: float, start: int, end: int, tz: tzinfo) -> datetime:
    """When to say that the car is not plugged in, for it to be ready at ``depart`` after ``need_h`` hours of charging.

    As late as sensible, as most cars are plugged in without a reminder: shortly before the messages
    stop for the night. A car that needs longer is reminded of earlier; a departure in the
    afternoon the same morning, if the time is enough from then on.
    """
    latest = depart - timedelta(hours=need_h) - CAR_SPARE
    first = depart - CAR_AHEAD

    def evening(before: datetime) -> datetime:
        local = before.astimezone(tz)
        mark = local.replace(hour=end, minute=0, second=0, microsecond=0) - BEFORE_NIGHT
        if mark > local:
            day = local.date() - timedelta(days=1)
            mark = mark.replace(year=day.year, month=day.month, day=day.day)
        return mark

    mark = evening(latest)
    if mark >= first:
        return mark
    due = min(first, latest)
    if awake(due, start, end, tz):
        return due
    # It falls into the night: the morning after is early enough, or the evening before it has to be.
    local = due.astimezone(tz)
    morning = local.replace(hour=start, minute=0, second=0, microsecond=0)
    if morning < local:
        day = local.date() + timedelta(days=1)
        morning = morning.replace(year=day.year, month=day.month, day=day.day)
    return morning if morning <= latest else evening(due)


def car_news(ev: dict[str, Any], now: datetime, start: int, end: int, tz: tzinfo) -> tuple[str, dict[str, Any]] | None:
    """What there is to say about a car's next departure right now: (text, its values), or None.

    ``away``: not plugged in; ``away_late``: and the time is not enough any more; ``short``: plugged in,
    but the time is not enough.
    """
    sc = ev.get("schedule") or {}
    at, plan = (sc.get("next") or {}).get("at"), sc.get("plan") if sc.get("state") == "ok" else None
    if not at or not plan:
        return None
    depart = datetime.fromisoformat(at)
    left = depart - now
    short = 0.0 if plan.get("feasible", True) else plan.get("short_kwh") or 0.0
    if ev.get("connected") is False:
        need = plan.get("need_kwh") or 0.0
        if need < CAR_MIN_KWH or left < CAR_GONE:
            return None
        need_h = need / ev["max_kw"] if ev.get("max_kw") else 0.0
        if now < remind_at(depart, need_h, start, end, tz):
            return None
        return ("away_late" if short >= CAR_MIN_KWH else "away"), {"at": depart, "kwh": need}
    if short >= CAR_MIN_KWH and CAR_LATE <= left <= timedelta(days=1):
        return "short", {"at": depart, "kwh": short}
    return None


def forget(sent: dict[str, str], gone: dict[str, datetime], now: datetime, today: str,
           still: Callable[[str], bool]) -> bool:
    """Drop the keys whose occasion is over, so the next one is told again. True when something changed.

    A key with a date (car, pay, use, away) is over once that has passed; any other once ``still`` says no
    for long enough (``gone``: since when).
    """
    over = []
    for key in sent:
        topic, _, rest = key.partition(":")
        if topic == "car":
            done = datetime.fromisoformat(rest.partition(":")[2]) < now
        elif topic in ("pay", "use", "away"):
            done = rest.rpartition(":")[2] < today
        elif still(key):
            gone.pop(key, None)
            continue
        else:
            done = now - gone.setdefault(key, now) >= REARM.get(topic, timedelta(0))
        if done:
            over.append(key)
    for key in over:
        del sent[key]
        gone.pop(key, None)
    return bool(over)


def pick(news: Iterable[News], sent: dict[str, str], waiting: list[str], on: Callable[[str], bool], open_: bool,
         night: bool) -> tuple[list[News], list[News], list[str]]:
    """What goes out now: (each by itself, together as one, the keys waiting for the morning)."""
    new = [n for n in news if n.key not in sent and on(n.topic)]
    if not open_:
        now = [n for n in new if night and n.topic in URGENT]
        return now, [], [n.key for n in new if n not in now]
    held = [n for n in new if n.key in waiting]
    if len(held) < 2:
        return new, [], []
    return [n for n in new if n not in held], held, []


SYMBOLS = {"EUR": "€", "GBP": "£", "USD": "$"}


def money(amount: str, currency: str, lang: str) -> str:
    """An amount already written as a number, with its currency: "150 €", "€150", "150 CHF"."""
    symbol = SYMBOLS.get(currency)
    return f"{amount} {symbol or currency}" if lang.startswith("de") or not symbol else f"{symbol}{amount}"
