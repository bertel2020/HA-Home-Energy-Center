"""When nobody is at home: which period counts, and what runs in the empty house. Pure Python, unit-tested.

A period comes from what the user enters by hand, or from an entity: an event of a calendar (its end is
known), or a switch, an alarm panel or persons (then nobody knows when it ends). What is entered by hand goes first.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

MAX_DAYS = 92  # the longest period by hand, and how far a calendar is read
MIN_EVENT = timedelta(hours=12)  # a shorter event is no absence: "book the holiday, 10 am"
MIN_TOLD = timedelta(hours=12)  # shorter than this there is no summary
DAY_EMPTY = timedelta(hours=6)  # a day with this much of it is no normal day
KEEP = timedelta(days=400)
DEFAULT_AFTER_H = 24
AFTER_HOURS = (12, 24, 48)
# Something runs in the empty house: this much more than it needs, for this long. A thermostat's pause does not end it.
ODD_FACTOR, ODD_MORE_W = 2.0, 150.0
ODD_FOR, ODD_PAUSE = timedelta(hours=1), timedelta(minutes=10)
DEVICE_MIN_W, DEVICE_SHARE = 100.0, 0.4

CALENDAR, SWITCH, ALARM, PERSONS = "cal", "sw", "al", "per"
DOMAINS = {
    "calendar": CALENDAR, "input_boolean": SWITCH, "switch": SWITCH, "binary_sensor": SWITCH, "alarm_control_panel": ALARM,
    "person": PERSONS, "device_tracker": PERSONS, "zone": PERSONS, "group": PERSONS,
}


@dataclass(frozen=True)
class Period:
    """``end`` None: nobody knows. ``rest``: departures after this moment rest. ``key``: this occasion of the entity."""

    start: datetime
    end: datetime | None
    src: str = ""  # the entity, "" by hand
    title: str = ""
    key: str = ""
    rest: datetime | None = None

    def covers(self, t: datetime) -> bool:
        return self.start <= t and (self.end is None or t < self.end)


def kind_of(entity_id: str | None, state: str | None = None) -> str | None:
    """What kind of source an entity is; a group of switches says on and off."""
    if (entity_id or "").startswith("zone.") and entity_id != "zone.home":
        return None  # who is at another place says nothing about the home
    kind = DOMAINS.get((entity_id or "").split(".", 1)[0])
    return SWITCH if kind == PERSONS and state in ("on", "off") else kind


def says_away(entity_id: str, state: str | None) -> bool | None:
    """Whether the entity says that nobody is there; None: it cannot tell right now."""
    if state in (None, "unavailable", "unknown", ""):
        return None
    kind = kind_of(entity_id, state)
    if kind == SWITCH:
        return state == "on"
    if kind == ALARM:
        return state == "armed_vacation"
    if entity_id.startswith("zone."):  # the number of persons in it
        return state == "0"
    return state != "home"


def _moment(value: Any, tz: tzinfo) -> tuple[datetime, bool] | None:
    """A calendar's time, and whether it is a whole day."""
    if not isinstance(value, str):
        return None
    try:
        if "T" not in value and " " not in value:
            d = date.fromisoformat(value)
            return datetime(d.year, d.month, d.day, tzinfo=tz), True
        at = datetime.fromisoformat(value)
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=tz)), False


def from_events(events: Iterable[dict[str, Any]], word: str, src: str, tz: tzinfo) -> list[Period]:
    """The absences in a calendar: events with the word in their title (all of them without one), those that follow on each other as one."""
    word, found = (word or "").strip().casefold(), []
    for e in events:
        title = str(e.get("summary") or "")
        a, b = _moment(e.get("start"), tz), _moment(e.get("end"), tz)
        if not a or not b or (word and word not in title.casefold()):
            continue
        # On the first of whole days nobody knows when you leave: a departure that morning still counts.
        rest = a[0] + timedelta(hours=12) if a[1] else a[0]
        found.append(Period(a[0], b[0], src, title[:60], a[0].isoformat(), rest))
    out: list[Period] = []
    for p in sorted(found, key=lambda p: p.start):
        last = out[-1] if out else None
        if last and p.start <= last.end:  # type: ignore[operator]
            if p.end > last.end:  # type: ignore[operator]
                out[-1] = Period(last.start, p.end, src, last.title, last.key, last.rest)
        else:
            out.append(p)
    return [p for p in out if p.end - p.start >= MIN_EVENT]  # type: ignore[operator]


def days_of(spans: Iterable[tuple[datetime, datetime]], tz: tzinfo) -> set[date]:
    """The local days that were no normal ones: the house was empty for a good part of them."""
    out: dict[date, timedelta] = {}
    for start, end in spans:
        t, stop = start.astimezone(tz), end.astimezone(tz)
        while t < stop:
            d = t.date() + timedelta(days=1)
            until = min(stop, datetime(d.year, d.month, d.day, tzinfo=tz))
            out[t.date()] = out.get(t.date(), timedelta(0)) + (until - t)
            t = until
    return {d for d, long in out.items() if long >= DAY_EMPTY}


def odd_limit(base_w: float) -> float:
    """From here on the empty house needs clearly more than it should."""
    return max(base_w * ODD_FACTOR, base_w + ODD_MORE_W)


def culprit(net_w: float, base_w: float, consumers: dict[str, float], skip: Collection[str] = ()) -> str:
    """The device behind it: the one that takes most of what is too much; "" when none does."""
    best = max(((w, e) for e, w in consumers.items() if e not in skip), default=(0.0, ""))
    return best[1] if best[0] >= max(DEVICE_MIN_W, (net_w - base_w) * DEVICE_SHARE) else ""


class Watch:
    """Since when it is too much; short pauses do not count."""

    def __init__(self) -> None:
        self.since: datetime | None = None
        self._low: datetime | None = None

    def look(self, now: datetime, high: bool) -> datetime | None:
        """Since when, once it lasts long enough."""
        if high:
            self.since, self._low = self.since or now, None
        elif self.since is not None:
            self._low = self._low or now
            if now - self._low >= ODD_PAUSE:
                self.since = self._low = None
        return self.since if self.since is not None and now - self.since >= ODD_FOR else None
