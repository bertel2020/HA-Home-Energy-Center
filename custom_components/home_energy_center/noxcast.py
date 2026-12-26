"""What Noxcast knows beyond the plain hourly forecast.

Home Assistant gets one sum per forecast integration entry. Noxcast keeps all PV systems in
one entry and tells more in its entities: the hours of each system, the P10-P90 range, how far off
it was lately and when something shades the modules. Everything here reads states only, and is empty
without Noxcast.
"""

from __future__ import annotations

from datetime import datetime
import math
from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

PLATFORM = "noxcast"
REST, TODAY, TOMORROW = "energy_expected_remaining_today", "energy_expected_today", "energy_tomorrow"
# The days of one system; a later one replaces an earlier one. Today's expectation follows the
# latest weather, "energy_today" stands still since the morning.
DAYS = ("energy_day_after", TOMORROW, "energy_today", TODAY)
FORECAST_KEYS = (REST, *DAYS)
MIN_ERROR_DAYS = 7  # an error from fewer days says little
# P10 is the poorest day of ten. The plan counts on the poorest of five, as it does with the
# learnt share: on a bell curve that day is 0.84 / 1.28 as far from the middle.
POOR_DAY = 0.66
SHARE_LO = 0.3


def _entry_of(hass: HomeAssistant, entity_id: str) -> er.RegistryEntry | None:
    entry = er.async_get(hass).async_get(entity_id)
    return entry if entry is not None and entry.platform == PLATFORM else None


def is_noxcast(hass: HomeAssistant, entity_id: str) -> bool:
    return _entry_of(hass, entity_id) is not None


def _owner(unique_id: str) -> str | None:
    """The system (or the whole entry) a forecast entity belongs to; None for any other entity."""
    return next((unique_id[: -len(key) - 1] for key in FORECAST_KEYS if unique_id.endswith(f"_{key}")), None)


def is_forecast(hass: HomeAssistant, entity_id: str) -> bool:
    entry = _entry_of(hass, entity_id)
    return entry is not None and _owner(entry.unique_id) is not None


def system_of(hass: HomeAssistant, entity_id: str) -> str | None:
    """What tells one system's forecast from another's; None for an entity that is no forecast of Noxcast."""
    entry = _entry_of(hass, entity_id)
    return _owner(entry.unique_id) if entry else None


def _live(hass: HomeAssistant, unique_id: str) -> State | None:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", PLATFORM, unique_id)
    state = hass.states.get(entity_id) if entity_id else None
    return None if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else state


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def system_forecast(hass: HomeAssistant, entity_id: str) -> dict[datetime, float] | None:
    """Wh per hour (UTC) of the system the entity belongs to; None while Noxcast has nothing to tell."""
    entry = _entry_of(hass, entity_id)
    owner = _owner(entry.unique_id) if entry else None
    if owner is None:
        return None
    out: dict[datetime, float] = {}
    for key in DAYS:
        state = _live(hass, f"{owner}_{key}")
        hourly = state.attributes.get("hourly") if state else None
        if not isinstance(hourly, dict):
            continue
        factor = {"Wh": 1.0, "kWh": 1000.0, "MWh": 1e6}.get(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT))
        if factor is None:
            continue
        day: dict[datetime, float] = {}
        for stamp, value in hourly.items():
            t, number = dt_util.parse_datetime(str(stamp)), _number(value)
            if t is not None and t.tzinfo is not None and number is not None:
                t = dt_util.as_utc(t).replace(minute=0, second=0, microsecond=0)
                day[t] = day.get(t, 0.0) + max(0.0, number) * factor
        out.update(day)
    return out or None


def systems(hass: HomeAssistant, entry_id: str) -> list[tuple[str, str]]:
    """(entity of the system's forecast, the system's name) for each PV system of a Noxcast entry.

    The entry's own sum is left out while there are systems: it counts all of them.
    """
    registry, devices = er.async_get(hass), dr.async_get(hass)
    found: list[tuple[str, str, str]] = []
    for entry in er.async_entries_for_config_entry(registry, entry_id):
        if entry.platform != PLATFORM or entry.disabled_by or not entry.unique_id.endswith(f"_{TOMORROW}"):
            continue
        device = devices.async_get(entry.device_id) if entry.device_id else None
        name = ((device.name_by_user or device.name or "") if device else "").removeprefix("Noxcast ").strip()
        found.append((entry.unique_id[: -len(TOMORROW) - 1], entry.entity_id, name))
    parts = [f for f in found if f[0] != entry_id]
    return sorted(((eid, name or eid) for _, eid, name in (parts or found)), key=lambda x: x[1].casefold())


def _only_noxcast(hass: HomeAssistant, sources: list[str] | None) -> str | None:
    """The Noxcast entry, when the forecast comes from it alone."""
    if not sources or len(sources) != 1:
        return None
    entry = hass.config_entries.async_get_entry(sources[0])
    return entry.entry_id if entry is not None and entry.domain == PLATFORM else None


def _band(hass: HomeAssistant, owner: str, key: str) -> tuple[float, float, float] | None:
    """(forecast, P10, P90) in kWh."""
    state = _live(hass, f"{owner}_{key}")
    if state is None:
        return None
    mid, low, high = _number(state.state), _number(state.attributes.get("p10")), _number(state.attributes.get("p90"))
    return None if mid is None or mid <= 0 or low is None or high is None else (mid, max(0.0, low), high)


def poor_day_share(hass: HomeAssistant, sources: list[str] | None) -> float | None:
    """How much of the forecast a poor day still brings, for the weather ahead; None without a range."""
    owner = _only_noxcast(hass, sources)
    bands = [b for key in (REST, TOMORROW) if owner and (b := _band(hass, owner, key))]
    total = sum(b[0] for b in bands)
    if total <= 0:
        return None
    p10 = min(1.0, sum(b[1] for b in bands) / total)
    return round(max(SHARE_LO, 1 - (1 - p10) * POOR_DAY), 2)


def status(hass: HomeAssistant, sources: list[str] | None) -> dict[str, Any] | None:
    """For the settings: what Noxcast tells already, and what still needs more days."""
    owner = _only_noxcast(hass, sources)
    if owner is None:
        return None
    error = _live(hass, f"{owner}_forecast_error")
    state = hass.states.get(er.async_get(hass).async_get_entity_id("sensor", PLATFORM, f"{owner}_forecast_error") or "")
    days = int(_number(state.attributes.get("days")) or 0) if state else 0
    percent = _number(error.state) if error and days >= MIN_ERROR_DAYS else None
    shade = any(e.unique_id.endswith("_shade_today") and not e.disabled_by
                for e in er.async_entries_for_config_entry(er.async_get(hass), owner))
    return {"range": _band(hass, owner, TOMORROW) is not None, "shade": shade,
            "error": None if percent is None else round(percent), "days": days, "need": MIN_ERROR_DAYS}


def _ranged(kwh: float | None, band: tuple[float, float, float] | None, certain: float = 0.0) -> list[float] | None:
    """The range around the own (tuned) forecast, so both tell the same story."""
    if kwh is None or band is None:
        return None
    mid, low, high = band
    return [round(certain + kwh * low / mid, 2), round(certain + kwh * high / mid, 2)]


def details(hass: HomeAssistant, sources: list[str] | None, forecast: dict[str, Any]) -> dict[str, Any] | None:
    """For the panel: the range of today and tomorrow (kWh), the error lately and today's shade."""
    owner = _only_noxcast(hass, sources)
    if owner is None:
        return None
    today, left = forecast.get("today_pv_kwh"), forecast.get("left_pv_kwh")
    out: dict[str, Any] = {
        "today": _ranged(left, _band(hass, owner, REST), max(0.0, today - left)) if today is not None and left is not None else None,
        "tomorrow": _ranged(forecast.get("tomorrow_pv_kwh"), _band(hass, owner, TOMORROW)),
        "error": None, "shade": [],
    }
    error = _live(hass, f"{owner}_forecast_error")
    if error is not None and (value := _number(error.state)) is not None:
        days = _number(error.attributes.get("days")) or 0
        if days >= MIN_ERROR_DAYS:
            out["error"] = {"percent": round(value), "days": int(days)}
    devices = dr.async_get(hass)
    for entry in er.async_entries_for_config_entry(er.async_get(hass), owner):
        if entry.platform != PLATFORM or not entry.unique_id.endswith("_shade_today"):
            continue
        state = hass.states.get(entry.entity_id)
        times = []
        for period in (state.attributes.get("periods") if state else None) or []:
            start, end = (dt_util.parse_datetime(str(period.get(k))) for k in ("start", "end"))
            if start and end:
                times.append([dt_util.as_local(x).strftime("%H:%M") for x in (start, end)])
        if times:
            device = devices.async_get(entry.device_id) if entry.device_id else None
            name = (device.name_by_user or device.name or "") if device else ""
            out["shade"].append({"name": name.removeprefix("Noxcast ").strip() or entry.entity_id, "times": times})
    return out
