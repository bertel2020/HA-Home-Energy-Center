"""Diagnostics: mapping, last inputs and snapshot for bug reports."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_AWAY_ENTITY, CONF_AWAY_WORD, CONF_CHEAP_NOTIFY, CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_WEATHER, CONF_OUTDOOR_TEMP, CONF_PUSH_NOTIFY, CONF_REPORT_NOTIFY
from .coordinator import HomeEnergyCenterConfigEntry

# The ids of a calendar and of a phone are often a person's name, that of the weather often the town.
# "notify" is the one of an appliance (CONF_APPLIANCE_SETUP).
REDACT_MAPPING = {CONF_AWAY_ENTITY, CONF_AWAY_WORD, CONF_CHEAP_NOTIFY, CONF_EV_CALENDAR, CONF_EV_NOTIFY, CONF_EV_WEATHER, CONF_OUTDOOR_TEMP, CONF_PUSH_NOTIFY, CONF_REPORT_NOTIFY, "notify"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry
) -> dict[str, Any]:
    """Also without a running coordinator: a setup that fails is when a report is needed most."""
    coordinator = getattr(entry, "runtime_data", None)
    conf = coordinator.conf if coordinator else dict(entry.options or entry.data)
    out: dict[str, Any] = {"state": entry.state.value, "mapping": async_redact_data(conf, REDACT_MAPPING)}
    if coordinator is None:
        return out
    return {
        **out,
        "inputs": asdict(coordinator.inputs) if coordinator.inputs else None,
        "snapshot": coordinator.data.as_dict() if coordinator.data else None,
        "stale": sorted(coordinator.stale),
        # Where the balance's years come from: its own statistics, and what Zeitarchiv gave before them.
        "longterm": coordinator.longterm.info(),
        "balance_source": coordinator.source.info(),
        # Tariff comparison: where the exchange prices came from and how many hours they cover.
        "tariff": tariff_info(coordinator),
        # Charging automation: settings, what it holds and its recent decisions.
        "schedule": redact_schedule(coordinator.sched),
    }


def tariff_info(coordinator: Any) -> dict[str, Any]:
    """The last comparison in short (not computed here) and the stored online prices."""
    last = (coordinator._tariff or (None, {}))[1] or {}
    keys = ("state", "mode", "source", "hours", "total_hours", "days", "preliminary", "fetch_failed", "base_missing")
    return {"last": {k: last[k] for k in keys if k in last}, "online_prices": coordinator.spot_history.info()}


def redact_schedule(sched: dict[str, Any]) -> dict[str, Any]:
    """Without when the car leaves and how far it drives; what is set at all stays visible."""
    out = dict(sched)
    out["week"] = [REDACTED if day else None for day in sched.get("week") or []] or None
    out["days"] = [REDACTED] * len(sched.get("days") or {})
    for key in ("paused_until", "left"):  # until the departure; the odometer when it left
        out[key] = REDACTED if sched.get(key) else None
    # A learned drive: its consumption is the point, not when it was and how far it went.
    out["cons"] = [{k: v for k, v in x.items() if k not in ("at", "km", "drop")} for x in sched.get("cons") or []]
    # What was told on the phone: a car's key holds its departure.
    out["push_sent"], out["push_wait"] = len(sched.get("push_sent") or {}), len(sched.get("push_wait") or [])
    # When nobody is at home concerns nobody else.
    away = sched.get("away") or {}
    out["away"] = {"manual": bool(away.get("manual")), "run": bool(away.get("run")), "past": len(away.get("past") or []), "empty": away.get("empty")}
    out["log"] = [
        {k: REDACTED if k == "until" or (k == "at" and e.get("k") == "expired") else v for k, v in e.items()}
        for e in sched.get("log") or []]
    return out
