"""Which counters the Zeitarchiv integration records, and choosing them by its label.

Zeitarchiv decides by its own filter (labels, entities, areas, devices, patterns). Read from its
options and the registries only; the one thing changed here is the label on our own counters.
"""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, label_registry as lr

from .const import DOMAIN

ARCHIVE_DOMAIN = "zeitarchiv"
LABEL_NAME = "zeitarchiv"  # the label Zeitarchiv itself creates; preferred when its filter has several


def _options(entries: Iterable[ConfigEntry], key: str) -> list[str]:
    found = []
    for entry in entries:
        value = entry.options.get(key)
        found += [x for x in value if isinstance(x, str)] if isinstance(value, (list, tuple)) else []
    return found


def _matches(entity_id: str, patterns: list[str]) -> bool:
    """A pattern with a dot is about the whole entity id, one without about the part after the dot."""
    return any(fnmatchcase(entity_id if "." in p else entity_id.split(".", 1)[1], p) for p in patterns)


@callback
def _label(hass: HomeAssistant, entries: list[ConfigEntry]) -> lr.LabelEntry | None:
    """The label to set: one the filter goes by and that exists."""
    registry = lr.async_get(hass)
    labels = [x for x in map(registry.async_get_label, _options(entries, "labels")) if x]
    return next((x for x in labels if x.name.strip().casefold() == LABEL_NAME), labels[0] if labels else None)


@callback
def _recorded(hass: HomeAssistant, entry: ConfigEntry, entity: er.RegistryEntry, label_id: str | None) -> tuple[bool, bool]:
    """Whether one connection's filter takes the counter in, and whether it excludes it.

    label_id: a label on the entity itself that is not to be counted."""
    def has(key: str, value: str | None) -> bool:
        return value is not None and value in _options([entry], key)

    labels = set(_options([entry], "labels"))
    device = dr.async_get(hass).async_get(entity.device_id) if entity.device_id else None
    area_id = entity.area_id or (device.area_id if device else None)
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    included = bool(
        has("entities", entity.entity_id) or _matches(entity.entity_id, _options([entry], "entity_patterns"))
        or labels & (entity.labels - {label_id}) or (device and labels & device.labels) or (area and labels & area.labels)
        or has("devices", entity.device_id) or has("areas", area_id))
    excluded = has("exclude_entities", entity.entity_id) or _matches(entity.entity_id, _options([entry], "exclude_entity_patterns"))
    return included, excluded


@callback
def _counters(hass: HomeAssistant, entry: ConfigEntry, keys: Iterable[str]) -> dict[str, er.RegistryEntry]:
    """The counters as entities, without those switched off in Home Assistant."""
    registry = er.async_get(hass)
    found = {}
    for key in keys:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}_total")
        entity = registry.async_get(entity_id) if entity_id else None
        if entity and not entity.disabled:
            found[key] = entity
    return found


@callback
def archive_state(hass: HomeAssistant, entry: ConfigEntry, keys: Iterable[str]) -> dict[str, Any]:
    """What the settings page shows.

    state: none (no Zeitarchiv), offline (set up, not running), no_label (its filter has no label), ok.
    Per counter: on, excluded (its filter leaves it out whatever the label says), fixed (recorded for
    another reason than the label, so it cannot be switched off here)."""
    entries = [e for e in hass.config_entries.async_entries(ARCHIVE_DOMAIN) if not e.disabled_by]
    if not entries:
        return {"state": "none"}
    loaded = [e for e in entries if e.state is ConfigEntryState.LOADED]
    # Every set-up entry (a disabled one too, as not running), to choose the one the balance reads from.
    named = [{"id": e.entry_id, "title": e.title, "loaded": e in loaded} for e in hass.config_entries.async_entries(ARCHIVE_DOMAIN)]
    if not loaded:
        return {"state": "offline", "entries": named}
    label = _label(hass, loaded)
    counters = {}
    for key, entity in _counters(hass, entry, keys).items():
        own = label is not None and label.label_id in entity.labels
        ways = [(_recorded(hass, e, entity, label and label.label_id), own and label.label_id in _options([e], "labels")) for e in loaded]
        counters[key] = {
            "on": any((included or by_label) and not excluded for (included, excluded), by_label in ways),
            "fixed": any(included and not excluded for (included, excluded), _ in ways),
            "excluded": all(excluded for (_, excluded), _ in ways),
        }
    return {"state": "ok" if label else "no_label", "label": label.name if label else None, "counters": counters, "entries": named}


@callback
def set_recorded(hass: HomeAssistant, entry: ConfigEntry, keys: Iterable[str], wanted: dict[str, bool]) -> None:
    """Put the label on the counters wanted and take it off the others named; other labels stay."""
    if (label := _label(hass, hass.config_entries.async_loaded_entries(ARCHIVE_DOMAIN))) is None:
        return
    registry = er.async_get(hass)
    for key, entity in _counters(hass, entry, keys).items():
        if key not in wanted:
            continue
        labels = entity.labels | {label.label_id} if wanted[key] else entity.labels - {label.label_id}
        if labels != entity.labels:
            registry.async_update_entity(entity.entity_id, labels=labels)
