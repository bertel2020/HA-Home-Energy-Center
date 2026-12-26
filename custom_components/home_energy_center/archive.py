"""Which values the Zeitarchiv integration records, and choosing them by its label.

Offered are our own counters and the mapped entities whose history is worth keeping. Zeitarchiv
decides by its own filter (labels, entities, areas, devices, patterns). Read from its options and
the registries only; the one thing changed here is the label on what is offered.
"""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, label_registry as lr

from .const import (
    CONF_BALCONY_PV, CONF_BALCONY_SOC, CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_CONSUMER_METERS, CONF_CONSUMERS, CONF_EV_CO2,
    CONF_EV_ODOMETER, CONF_EV_POWER, CONF_EV_SOC, CONF_EV_WEATHER, CONF_GRID_POWER, CONF_NAMES, CONF_OUTDOOR_TEMP, CONF_PRICE_ENTITY,
    CONF_WALLBOXES, DOMAIN,
)
from .history import _meter_roles
from .roles import all_pv, bank_power, homes, plants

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
def _recorded(hass: HomeAssistant, entry: ConfigEntry, entity_id: str, entity: er.RegistryEntry | None, label_id: str | None) -> tuple[bool, bool]:
    """Whether one connection's filter takes the entity in, and whether it excludes it.

    entity: None without a registry entry; label_id: a label on the entity itself that is not to be counted."""
    def has(key: str, value: str | None) -> bool:
        return value is not None and value in _options([entry], key)

    labels = set(_options([entry], "labels"))
    device = dr.async_get(hass).async_get(entity.device_id) if entity and entity.device_id else None
    area_id = (entity.area_id if entity else None) or (device.area_id if device else None)
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    included = bool(
        has("entities", entity_id) or _matches(entity_id, _options([entry], "entity_patterns"))
        or (entity and labels & (entity.labels - {label_id})) or (device and labels & device.labels) or (area and labels & area.labels)
        or (entity and has("devices", entity.device_id)) or has("areas", area_id))
    excluded = has("exclude_entities", entity_id) or _matches(entity_id, _options([entry], "exclude_entity_patterns"))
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
def _sources(hass: HomeAssistant, entry: ConfigEntry) -> list[dict[str, Any]]:
    """The mapped entities worth recording: {group, id, role, name}, each once, in the first group it is in.

    Without those that are gone or switched off in Home Assistant."""
    conf = dict(entry.options or entry.data)
    names = conf.get(CONF_NAMES) or {}

    def name(part: str | None) -> str | None:
        state = hass.states.get(part) if part else None
        return names.get(part) or (state.name if state else part)

    boxes = [conf, *(conf.get(CONF_WALLBOXES) or [])]
    cars = {b[CONF_EV_POWER]: names.get(b[CONF_EV_POWER]) or b.get("name") or name(b[CONF_EV_POWER]) for b in boxes if b.get(CONF_EV_POWER)}
    banks = [(x, power) for x in plants(conf) if (power := bank_power(x))]
    # A balcony plant has one name, kept with its modules.
    stores = {power: names.get(x[CONF_BALCONY_PV]) or name(power) for x, power in banks}
    stores |= {h[CONF_BATTERY_POWER]: name(h[CONF_BATTERY_POWER]) for h in homes(conf) if h.get(CONF_BATTERY_POWER)}
    part = lambda e: cars.get(e) or stores.get(e) or name(e)  # noqa: E731

    found: list[tuple[str, str | None, str, str | None]] = []
    for r in _meter_roles(conf):
        if r.role != "consumer":
            found.append(("meters", r.meter, r.role, None if r.role.startswith("grid_") else part(r.power)))
    meters = conf.get(CONF_CONSUMER_METERS) or {}
    consumers = conf.get(CONF_CONSUMERS) or []
    found += [("devices", meters.get(c), "consumer", name(c)) for c in consumers]
    found.append(("price", conf.get(CONF_PRICE_ENTITY), "price", None))
    for b in boxes:
        car = part(b.get(CONF_EV_POWER))
        found += [("carstate", b.get(CONF_EV_ODOMETER), "odometer", car), ("carstate", b.get(CONF_EV_SOC), "ev_soc", car)]
    found += [("soc", h.get(CONF_BATTERY_SOC), "soc", part(h[CONF_BATTERY_POWER])) for h in homes(conf) if h.get(CONF_BATTERY_POWER)]
    found += [("soc", x.get(CONF_BALCONY_SOC), "soc", part(power)) for x, power in banks]
    # A weather entity is no value over time; its temperature would need a sensor of its own.
    outside = next((e for e in (conf.get(CONF_OUTDOOR_TEMP), conf.get(CONF_EV_WEATHER)) if str(e or "").startswith("sensor.")), None)
    found += [("outside", outside, "outdoor", None), ("outside", conf.get(CONF_EV_CO2), "co2", None)]
    registry = er.async_get(hass)
    found += [("forecast", registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}"), key, None)
              for key in ("pv_forecast_today", "pv_forecast_tomorrow")]
    found.append(("powers", conf.get(CONF_GRID_POWER), "grid", None))
    found += [("powers", p, "pv", part(p)) for p in all_pv(conf)]
    found += [("powers", p, "store", n) for p, n in stores.items()]
    found += [("powers", p, "ev", n) for p, n in cars.items()]
    found += [("powers", c, "consumer", name(c)) for c in consumers]

    out: dict[str, dict[str, Any]] = {}
    for group, eid, role, label in found:
        if not eid or eid in out:
            continue
        entity = registry.async_get(eid)
        if entity.disabled if entity else hass.states.get(eid) is None:
            continue
        out[eid] = {"group": group, "id": eid, "role": role, "name": label}
    return list(out.values())


@callback
def archive_state(hass: HomeAssistant, entry: ConfigEntry, keys: Iterable[str]) -> dict[str, Any]:
    """What the settings page shows.

    state: none (no Zeitarchiv), offline (set up, not running), no_label (its filter has no label), ok.
    Per counter and mapped entity: on, excluded (its filter leaves it out whatever the label says), fixed
    (recorded for another reason than the label, so it cannot be switched off here); an entity also
    no_id (without a unique id it cannot carry a label)."""
    entries = [e for e in hass.config_entries.async_entries(ARCHIVE_DOMAIN) if not e.disabled_by]
    if not entries:
        return {"state": "none"}
    loaded = [e for e in entries if e.state is ConfigEntryState.LOADED]
    # Every set-up entry (a disabled one too, as not running), to choose the one the balance reads from.
    named = [{"id": e.entry_id, "title": e.title, "loaded": e in loaded} for e in hass.config_entries.async_entries(ARCHIVE_DOMAIN)]
    if not loaded:
        return {"state": "offline", "entries": named}
    label = _label(hass, loaded)

    def how(entity_id: str, entity: er.RegistryEntry | None) -> dict[str, bool]:
        own = label is not None and entity is not None and label.label_id in entity.labels
        ways = [(_recorded(hass, e, entity_id, entity, label and label.label_id), own and label.label_id in _options([e], "labels")) for e in loaded]
        return {
            "on": any((included or by_label) and not excluded for (included, excluded), by_label in ways),
            "fixed": any(included and not excluded for (included, excluded), _ in ways),
            "excluded": all(excluded for (_, excluded), _ in ways),
        }

    registry = er.async_get(hass)
    counters = {key: how(entity.entity_id, entity) for key, entity in _counters(hass, entry, keys).items()}
    sources = [{**x, "no_id": (entity := registry.async_get(x["id"])) is None, **how(x["id"], entity)} for x in _sources(hass, entry)]
    return {"state": "ok" if label else "no_label", "label": label.name if label else None, "counters": counters, "sources": sources, "entries": named}


@callback
def set_recorded(
    hass: HomeAssistant, entry: ConfigEntry, keys: Iterable[str], wanted: dict[str, bool], sources: dict[str, bool] | None = None,
) -> None:
    """Put the label on the counters and mapped entities wanted and take it off the others named; other labels stay.

    An entity that is not offered is left alone, whatever is asked for."""
    if (label := _label(hass, hass.config_entries.async_loaded_entries(ARCHIVE_DOMAIN))) is None:
        return
    registry = er.async_get(hass)
    chosen = [(entity, wanted[key]) for key, entity in _counters(hass, entry, keys).items() if key in wanted]
    if sources:
        chosen += [(entity, sources[x["id"]]) for x in _sources(hass, entry) if x["id"] in sources and (entity := registry.async_get(x["id"]))]
    for entity, on in chosen:
        labels = entity.labels | {label.label_id} if on else entity.labels - {label.label_id}
        if labels != entity.labels:
            registry.async_update_entity(entity.entity_id, labels=labels)
