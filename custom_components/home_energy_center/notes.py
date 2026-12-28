"""Problems with the car, the wallbox and the balcony battery as notes in Home Assistant's repairs.

Only what lasts: a value away for a moment is no repair. Each note goes away by itself as soon
as the problem is gone. Nothing here can be fixed by a click; the note says what to look at.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUES = ("wallbox_unavailable", "wallbox_fault", "car_soc_stale", "phases_failed", "calendar_unreadable")
AWAY_FOR = timedelta(minutes=15)  # an entity of the wallbox away this long is a problem
SOC_MISSED_KWH = 2.0  # charged since the reading: the car should have reported a new level by now
SOC_AWAY_FOR = timedelta(hours=1)  # no source has a value this long
CALENDAR_FAILS = 3  # reads in a row (every 15 minutes)


class Since:
    """When each condition began, so only one that lasts becomes a note."""

    def __init__(self) -> None:
        self._since: dict[str, datetime] = {}

    def lasts(self, key: str, now: datetime, active: bool, for_: timedelta) -> bool:
        if not active:
            self._since.pop(key, None)
            return False
        start = self._since.setdefault(key, now)
        return now - start >= for_


def soc_overdue(at: datetime, plugged_at: datetime | None, now: datetime, old: timedelta, missed: bool) -> bool:
    """Whether the car should have reported a new level: the same level for days is right for one that just stands there.

    ``missed``: energy went in since the reading. Else only a reading that was already ``old`` when the car
    was plugged in, as the level usually changes last on the way home, shortly before that.
    """
    if now - at < old:
        return False
    return missed or (plugged_at is not None and plugged_at - at >= old and now - plugged_at >= old)


def wanted(*, now: datetime, since: Since, wallbox_away: list[str], fault: dict[str, Any] | None,
           connected: bool | None, soc_configured: bool, soc_at: datetime | None, soc_name: str | None,
           plugged_at: datetime | None, soc_missed: bool, soc_hours: int,
           phases_stuck: bool, calendar_fails: int, calendar: str | None) -> dict[str, dict[str, str]]:
    """The notes that should be there now, with their placeholders."""
    out: dict[str, dict[str, str]] = {}
    if since.lasts("wallbox", now, bool(wallbox_away), AWAY_FOR):
        out["wallbox_unavailable"] = {"entities": ", ".join(wallbox_away)}
    if fault is not None:
        out["wallbox_fault"] = {"name": fault["name"], "state": str(fault["state"])}
    plugged = connected is not False
    if soc_configured and plugged and soc_hours:
        if soc_at is None:
            if since.lasts("soc", now, True, SOC_AWAY_FOR):
                out["car_soc_stale"] = {"name": soc_name or "", "hours": str(round(SOC_AWAY_FOR.total_seconds() / 3600))}
        else:
            since.lasts("soc", now, False, SOC_AWAY_FOR)
            if soc_overdue(soc_at, plugged_at, now, timedelta(hours=soc_hours), soc_missed):
                out["car_soc_stale"] = {"name": soc_name or "", "hours": str(int((now - soc_at).total_seconds() // 3600))}
    else:
        since.lasts("soc", now, False, SOC_AWAY_FOR)
    if phases_stuck:
        out["phases_failed"] = {}
    if calendar and calendar_fails >= CALENDAR_FAILS:
        out["calendar_unreadable"] = {"entity": calendar}
    return out


def _issue_id(entry_id: str, key: str, box: str = "") -> str:
    """The first wallbox's notes keep their ids; a further one's carry its id."""
    return f"{entry_id}_{box}_{key}" if box else f"{entry_id}_{key}"


def sync(hass: HomeAssistant, entry_id: str, want: dict[str, dict[str, str]], shown: dict[str, dict[str, str]],
         box: str = "", wallbox: str | None = None) -> None:
    """Create what is wanted and new or changed, delete what is no longer wanted. ``shown`` is updated.
    A further wallbox's notes have their own ids and say which wallbox it is."""
    for key in ISSUES:
        issue_id = _issue_id(entry_id, key, box)
        if key in want:
            if shown.get(key) != want[key]:
                ir.async_create_issue(
                    hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False,
                    severity=ir.IssueSeverity.ERROR if key == "wallbox_fault" else ir.IssueSeverity.WARNING,
                    translation_key=f"{key}_box" if box else key,
                    translation_placeholders={**want[key], "wallbox": wallbox or box} if box else want[key],
                )
                shown[key] = want[key]
        else:  # also one from before a reload, which ``shown`` knows nothing about
            ir.async_delete_issue(hass, DOMAIN, issue_id)
            shown.pop(key, None)


BANK_FOREIGN = "bank_foreign"


def sync_bank(hass: HomeAssistant, entry_id: str, want: dict[str, str] | None, shown: dict[str, dict[str, str]], plant: str = "") -> None:
    """The note that the balcony battery was set by someone else and the control waits: there
    while it waits, gone once the user takes over again or switches the control off."""
    issue_id = _issue_id(entry_id, BANK_FOREIGN, plant)
    if want is not None:
        if shown.get(BANK_FOREIGN) != want:
            ir.async_create_issue(
                hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                translation_key=BANK_FOREIGN, translation_placeholders=want,
            )
            shown[BANK_FOREIGN] = want
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        shown.pop(BANK_FOREIGN, None)


def remove_all(hass: HomeAssistant, entry_id: str) -> None:
    for key in (*ISSUES, BANK_FOREIGN):
        ir.async_delete_issue(hass, DOMAIN, f"{entry_id}_{key}")
    remove_boxes(hass, entry_id, set())


def remove_boxes(hass: HomeAssistant, entry_id: str, keep: set[str]) -> None:
    """The notes of further wallboxes and balcony plants not in ``keep``: one removed from the settings takes its own along."""
    head = f"{entry_id}_"
    for domain, issue_id in list(ir.async_get(hass).issues):
        if domain != DOMAIN or not issue_id.startswith(head):
            continue
        box, _, key = issue_id[len(head):].partition("_")
        if ((key in ISSUES and box.startswith("wb")) or (key == BANK_FOREIGN and box.startswith("bk"))) and box not in keep:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
