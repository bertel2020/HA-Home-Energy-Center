"""Plausibility check of the mapping against the live readings. Pure Python, unit-tested.

Each finding is {"id", "level", "p"}: a code, a level ("error" | "warn" | "info" | "ok") and the
numbers and names behind it. The panel turns code and numbers into a sentence in the user's
language, like the recommendations do.
"""

from __future__ import annotations

from typing import Any

from .model import Snapshot

# Two different sensors reading the same value (within this tolerance) are most likely one
# physical measurement mapped twice. Below MIN_DOUBLE_W coincidences are too likely to say anything.
MIN_DOUBLE_W = 100.0
DOUBLE_ABS_W, DOUBLE_REL = 15.0, 0.015
# A real double keeps agreeing; a steady load next to a rising PV curve only passes the same value once.
# With `double_since` given, a pair counts only after it agreed this long without a gap longer than DOUBLE_GAP_S.
DOUBLE_HOLD_S, DOUBLE_GAP_S = 600.0, 300.0
# Meters are sampled at different moments: when the load jumps (wallbox, oven, battery switching), the
# calculated house and the house meter differ for a few polls. A balance finding therefore counts only
# after it held this long without a gap longer than BALANCE_GAP_S (when `sustained` is given).
BALANCE_HOLD_S, BALANCE_GAP_S = 120.0, 60.0
# A balance below zero by more than this points at a wrong sign.
NEGATIVE_BALANCE_W = 100.0
# A storage that reports a full battery cannot charge: with a swapped sign the discharge reads as charging.
FULL_SOC = 99.0
FULL_CHARGE_W = 150.0
# Plausible upper bounds for a home: beyond them a unit (W vs kW) is probably off.
PV_MAX_W = 50_000.0
EV_OVER_MAX = 1.25
# Unmetered share of the house load that is worth a hint.
REST_SHARE = 0.4
REST_MIN_W = 300.0

LEVEL_ORDER = {"error": 0, "warn": 1, "info": 2, "ok": 3}


def _equal(a: float, b: float) -> bool:
    return abs(a - b) <= max(DOUBLE_ABS_W, DOUBLE_REL * max(a, b))


def plausibility(
    snapshot: Snapshot | None,
    *,
    readings: list[tuple[str, str, float | None]],
    names: dict[str, str],
    unavailable: list[str],
    stale: list[str],
    house_meter: bool,
    grid_id: str | None = None,
    ev_max_kw: float | None = None,
    yesterday: dict[str, Any] | None = None,
    missing_stats: list[str] | None = None,
    pv_faults: list[str] | None = None,
    battery_faults: list[str] | None = None,
    storages: list[tuple[str, float | None, float]] | None = None,
    double_since: dict[tuple[str, str], list[float]] | None = None,
    sustained: dict[str, list[float]] | None = None,
    now: float = 0.0,
) -> list[dict[str, Any]]:
    """All findings for the current state, most severe first.

    ``readings`` holds (role, entity id, watts) for PV, consumers, the car and the battery;
    ``unavailable`` the mapped entities without a usable state.
    """
    out: list[dict[str, Any]] = []
    name = lambda e: names.get(e, e)  # noqa: E731

    def add(fid: str, level: str, **p: Any) -> None:
        out.append({"id": fid, "level": level, "p": p})

    seen_keys: set[str] = set()

    def holds(key: str, active: bool) -> bool:
        """True once `active` has held for BALANCE_HOLD_S; always True without a `sustained` store."""
        if sustained is None:
            return active
        if not active:
            return False
        seen_keys.add(key)
        span = sustained.get(key)
        if span is None or now - span[1] > BALANCE_GAP_S:
            span = sustained[key] = [now, now]
        span[1] = now
        return now - span[0] >= BALANCE_HOLD_S

    def forget() -> None:
        if sustained is not None:
            for k in [k for k in sustained if k not in seen_keys]:
                del sustained[k]

    if snapshot is None:
        forget()
        return out

    grid_off = "grid_unavailable" in snapshot.warnings
    if grid_off:
        add("grid_off", "error", estimated=snapshot.house is not None, stale=bool(stale))
    # A stale grid meter is the grid_off finding already; any other stale meter says so here.
    late = [e for e in stale if e != grid_id]
    if late:
        add("stale", "warn", names=[name(e) for e in late])
    other = [e for e in unavailable if e not in stale]
    if other:
        add("unavailable", "warn", names=[name(e) for e in other])

    # Double counting: the same measurement mapped under two entities.
    seen: list[tuple[str, str, float]] = []
    pairs: set[tuple[str, str]] = set()
    for role, eid, w in readings:
        if w is None or w < MIN_DOUBLE_W or role == "battery":
            continue
        for r2, e2, w2 in seen:
            if e2 != eid and _equal(w, w2):
                key = (e2, eid)
                pairs.add(key)
                if double_since is not None:
                    span = double_since.get(key)
                    if span is None or now - span[1] > DOUBLE_GAP_S:
                        span = double_since[key] = [now, now]
                    span[1] = now
                    if now - span[0] < DOUBLE_HOLD_S:
                        continue
                add("double", "warn", a=name(e2), b=name(eid), w=round(w), roles=[r2, role])
        seen.append((role, eid, w))
    if double_since is not None:
        for key in [k for k in double_since if k not in pairs]:
            del double_since[key]

    if snapshot.house is not None and not snapshot.estimated and snapshot.grid_import is not None:
        raw = (snapshot.grid_import - (snapshot.grid_export or 0.0) + snapshot.pv_total
               + snapshot.battery_discharge - snapshot.battery_charge)
        if holds("negative_house", raw < -NEGATIVE_BALANCE_W):
            add("negative_house", "warn", w=round(raw))

    if holds("consumers_exceed", "consumers_exceed_house" in snapshot.warnings):
        add("consumers_exceed", "warn", consumers=round(snapshot.consumers_measured + snapshot.ev), house=round(snapshot.house or 0))

    # (name, state of charge in %, charging watts the balance assumes)
    for label, soc, charging in storages or []:
        if holds(f"full:{label}", soc is not None and soc >= FULL_SOC and charging > FULL_CHARGE_W):
            add("storage_full_charging", "warn", name=label, w=round(charging), soc=round(soc))

    if pv_faults:
        add("pv_fault", "warn", names=pv_faults)
    for fault in battery_faults or []:
        add("battery_fault", "warn", name=fault)

    if holds("pv_huge", snapshot.pv_total > PV_MAX_W):
        add("pv_huge", "warn", w=round(snapshot.pv_total))
    if holds("ev_over_max", bool(ev_max_kw and snapshot.ev > ev_max_kw * 1000 * EV_OVER_MAX)):
        add("ev_over_max", "warn", w=round(snapshot.ev), max_kw=ev_max_kw)

    if snapshot.plausibility_delta is not None:
        meter = round(snapshot.house - snapshot.plausibility_delta) if snapshot.house is not None else None
        off = "balance_mismatch" in snapshot.warnings
        if holds("mismatch", off):
            add("mismatch", "warn", delta=round(snapshot.plausibility_delta), house=round(snapshot.house or 0), meter=meter)
        elif not off:
            add("balance_ok", "ok", delta=round(snapshot.plausibility_delta), house=round(snapshot.house or 0), meter=meter)
    elif not house_meter and not grid_off:
        add("no_house_meter", "info")

    # Where the unmetered rest comes from: right now, or yesterday when nothing runs.
    y = yesterday or {}
    metered = any(role in ("consumer", "ev") for role, _, _ in readings)  # without any, the rest is simply everything
    if not metered:
        pass
    elif snapshot.house and snapshot.rest is not None and snapshot.house >= REST_MIN_W and snapshot.rest / snapshot.house >= REST_SHARE:
        add("rest_high", "info", w=round(snapshot.rest), house=round(snapshot.house), share=round(snapshot.rest / snapshot.house * 100))
    elif y.get("house_kwh") and y.get("rest_kwh") is not None and y["rest_kwh"] / y["house_kwh"] >= REST_SHARE:
        add("rest_high", "info", kwh=y["rest_kwh"], house=y["house_kwh"], share=round(y["rest_kwh"] / y["house_kwh"] * 100), day="yesterday")

    if missing_stats:
        add("no_stats", "info", names=[name(e) for e in missing_stats])

    forget()
    out.sort(key=lambda f: LEVEL_ORDER[f["level"]])
    return out
