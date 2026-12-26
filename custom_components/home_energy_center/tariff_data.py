"""Collect the past year for the tariff comparison and run it."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BASE_FEE, CONF_DYN_BASE_FEE, CONF_DYN_PRICE_ENTITY, CONF_DYN_SURCHARGE, CONF_DYN_VAT, CONF_GRID_EXPORT_ENERGY, CONF_GRID_IMPORT_ENERGY,
    CONF_GRID_POWER, CONF_OFFER_BASE_FEE, CONF_OFFER_PRICE, CONF_PRICE_ENTITY, CONF_SPOT_ONLINE, DEFAULT_DYN_SURCHARGE_CT,
    DEFAULT_DYN_VAT, PRICE_UNITS,
)
from .history import GRID_ROLES, _hours, _inputs_at, async_statistics, price_function
from .model import compute
from .prices import hourly_prices
from .spot import spot_zone
from .tariff import DEFAULT_READY_H, MIN_DAYS, Hour, compare, compare_dynamic, full_days, shift_car


def _factor(hass: HomeAssistant, entity_id: str | None) -> float | None:
    state = hass.states.get(entity_id) if entity_id else None
    return PRICE_UNITS.get(str((state.attributes if state else {}).get("unit_of_measurement", "")).replace(" ", "").lower())


def own_tariff_is_dynamic(hass: HomeAssistant, conf: dict[str, Any]) -> bool:
    """The own price entity lists the coming hours at more than one price."""
    state = hass.states.get(conf[CONF_PRICE_ENTITY]) if conf.get(CONF_PRICE_ENTITY) else None
    return state is not None and len(set(hourly_prices(state, dt_util.now()).values())) > 1


WINDOW_DAYS = 365


def _start(now: datetime) -> datetime:
    """The past 365 days, from a local midnight."""
    return dt_util.start_of_local_day(now - timedelta(days=WINDOW_DAYS))


async def async_prefetch_spot(hass: HomeAssistant, coordinator: Any) -> None:
    """Fetch missing online prices, kept out of the balance lock: the request may take a while."""
    conf = coordinator.conf
    zone = spot_zone(hass)
    if zone is None or not conf.get(CONF_SPOT_ONLINE) or own_tariff_is_dynamic(hass, conf):
        return
    await coordinator.spot_history.async_prices(zone, dt_util.as_utc(_start(dt_util.now())))


async def async_get_tariff(hass: HomeAssistant, coordinator: Any) -> dict[str, Any]:
    """The comparison, or what is missing for it."""
    if "recorder" not in hass.config.components:
        return {"available": False}
    conf = coordinator.conf
    tz = dt_util.get_default_time_zone()
    now = dt_util.now()
    start = _start(now)
    mode = "dynamic" if own_tariff_is_dynamic(hass, conf) else "fixed"
    zone = spot_zone(hass)
    online = bool(conf.get(CONF_SPOT_ONLINE)) and zone is not None
    out: dict[str, Any] = {"available": True, "mode": mode, "online_possible": zone is not None}
    spot_id = conf.get(CONF_DYN_PRICE_ENTITY)
    if mode == "fixed" and not online and not spot_id:
        return {**out, "state": "setup", "need": "spot"}
    if mode == "dynamic" and not conf.get(CONF_OFFER_PRICE):
        return {**out, "state": "setup", "need": "offer"}

    other = {conf.get(CONF_PRICE_ENTITY), spot_id} - {None}
    end = now.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
    # With the export counter alone the import follows from the whole balance, so all powers are needed.
    sold_only = conf.get(CONF_GRID_EXPORT_ENERGY) and not conf.get(CONF_GRID_IMPORT_ENERGY)
    means = await async_statistics(hass, conf, start, now, power=None if sold_only else {conf[CONF_GRID_POWER]}, other=other,
                                   meters=GRID_ROLES)

    spot: dict[datetime, float] = {}
    source = "own"
    vat = float(conf.get(CONF_DYN_VAT, DEFAULT_DYN_VAT)) / 100
    if mode == "fixed":
        factor = _factor(hass, spot_id)
        if spot_id and factor is not None:
            spot = {t: v * factor for t, v in means.get(spot_id, {}).items()}
            source = "sensor"
        if online:
            fetched = await coordinator.spot_history.async_prices(zone, dt_util.as_utc(start))
            if fetched:
                # Online prices are always net. The setting is for the own sensor: its hours are
                # brought to the same rate, so one VAT fits all of them.
                vat_online = DEFAULT_DYN_VAT / 100
                spot = {t: v * (1 + vat) / (1 + vat_online) for t, v in spot.items()}
                spot.update(fetched)
                vat = vat_online
                source = "online"
            out["fetch_failed"] = coordinator.spot_history.failed

    price = price_function(coordinator, means)
    price_id, own_factor = conf.get(CONF_PRICE_ENTITY), _factor(hass, conf.get(CONF_PRICE_ENTITY))
    offer = float(conf.get(CONF_OFFER_PRICE) or 0) / 100
    hours: list[Hour] = []
    earlier = coordinator.tariffs
    # Module 3's grid fee is the same whichever supplier: the other tariff pays it too.
    fee = coordinator.grid_fee.hour_shift
    for t in _hours(start, end):
        bought = compute(_inputs_at(conf, means, t, counters=True)).grid_import  # as in the balance: by the meter's counters if mapped
        if bought is None:
            continue
        kwh = bought / 1000
        if mode == "fixed":
            if (s := spot.get(t)) is None or not price.known(t):
                continue
            hours.append(Hour(t, kwh, price(t), s + fee(t)))
        else:
            value = means.get(price_id, {}).get(t)
            # An hour under an earlier fixed price says nothing about the dynamic tariff.
            if value is None or own_factor is None or earlier.rate("price", t) is not None:
                continue
            hours.append(Hour(t, kwh, offer + fee(t), value * own_factor + fee(t)))

    days = full_days(hours, tz)
    kwh = sum(h.kwh for h in hours)
    if days < MIN_DAYS or kwh <= 0:
        return {**out, "state": "waiting", "days": days, "need_days": MIN_DAYS, "source": source, "no_import": days >= MIN_DAYS}

    seen = {h.t.astimezone(tz).month for h in hours}
    months = {h.t.astimezone(tz).strftime("%Y-%m") for h in hours}
    out.update(
        state="result", source=source, hours=len(hours), total_hours=len(list(_hours(start, end))),
        days=days, first=hours[0].t.astimezone(tz).strftime("%Y-%m"), last=hours[-1].t.astimezone(tz).strftime("%Y-%m"),
        first_day=hours[0].t.astimezone(tz).date().isoformat(), last_day=hours[-1].t.astimezone(tz).date().isoformat(), window_days=WINDOW_DAYS,
        preliminary=days < 360, winter_missing=not seen & {12, 1, 2}, month_count=len(months),
        price_flat=price.flat or (not price_id and not earlier.has("price")),
    )
    # The own base fee on average: it may have changed on the way.
    base_at = earlier.at("base_fee", float(conf.get(CONF_BASE_FEE) or 0))
    base_own = sum(base_at(h.t) for h in hours) / len(hours)
    sessions = [s for s in coordinator.sessions.sessions if not s.get("other")]
    if mode == "fixed":
        week = coordinator.sched.get("week") or []

        def ready_hour(day: date) -> int:
            entry = week[day.weekday()] if len(week) == 7 else None
            if entry and entry.get("off"):
                return DEFAULT_READY_H
            try:
                return int(str(entry["t"]).split(":")[0])
            except (KeyError, TypeError, ValueError):
                return DEFAULT_READY_H

        surcharge_ct = float(conf.get(CONF_DYN_SURCHARGE, DEFAULT_DYN_SURCHARGE_CT))
        max_kw = coordinator.ev_max_kw()
        moved = await hass.async_add_executor_job(shift_car, sessions, spot.get, max_kw, ready_hour, tz)
        result = await hass.async_add_executor_job(lambda: compare(
            hours, surcharge=surcharge_ct / 100, vat=vat, base_fix=base_own,
            base_dyn=float(conf.get(CONF_DYN_BASE_FEE) or 0), shift=moved, tz=tz))
        base_dyn = float(conf.get(CONF_DYN_BASE_FEE) or 0)
        out["base_missing"] = "own" if base_dyn > 0 and base_own <= 0 else "offer" if base_own > 0 and base_dyn <= 0 else None
        out.update(surcharge_ct=surcharge_ct, vat_pct=vat * 100, surcharge_guessed=surcharge_ct == DEFAULT_DYN_SURCHARGE_CT,
                   base_fix=base_own or conf.get(CONF_BASE_FEE), base_dyn=conf.get(CONF_DYN_BASE_FEE))
    else:
        car: dict[datetime, float] = {}
        for s in sessions:
            for row in s.get("slots") or []:
                t = datetime.fromisoformat(row[0]).astimezone(dt_util.UTC)
                car[t] = car.get(t, 0.0) + row[3]
        result = await hass.async_add_executor_job(lambda: compare_dynamic(
            hours, base_own=base_own, offer=offer,
            base_offer=float(conf.get(CONF_OFFER_BASE_FEE) or 0), car=car, tz=tz))
        base_offer = float(conf.get(CONF_OFFER_BASE_FEE) or 0)
        out["base_missing"] = "own" if base_offer > 0 and base_own <= 0 else "offer" if base_own > 0 and base_offer <= 0 else None
        out.update(offer_ct=offer * 100, base_offer=conf.get(CONF_OFFER_BASE_FEE), base_own=base_own or conf.get(CONF_BASE_FEE))
    out.update(result or {})
    return out
