"""Recommendations: a handful of plain rules over the live state, the timeline and the balance.

Each rule returns at most one tip. Tips carry an id, a colour role for the panel and the numbers
behind them (`p`); the panel turns id and numbers into a title and a sentence in the user's
language. Pure Python, unit-tested.
"""

from __future__ import annotations

from typing import Any

# A window is only worth recommending when the sun covers a typical appliance noticeably.
MIN_WINDOW_SURPLUS_W = 500.0
WINDOW_HOURS = 3
BASE_LOAD_NOTICE_W = 250.0
UNMETERED_NOTICE = 0.4
DYNAMIC_NOTICE_EUR = 3.0
# Unusual today: standby load, energy so far, a consumer that keeps running.
BASE_HIGH_REL, BASE_HIGH_W = 1.3, 80.0
USAGE_HIGH_REL, USAGE_HIGH_KWH, USAGE_MIN_HOURS = 1.3, 1.5, 4
RUN_MIN_H, RUN_EXTRA_H = 3, 2


def best_window(hours: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Best block of consecutive forecast hours on one day by solar surplus."""
    fc = [h for h in hours if h.get("kind") == "forecast" and "surplus" in h]
    best = None
    for i in range(len(fc)):
        block = fc[i:i + WINDOW_HOURS]
        if len(block) < WINDOW_HOURS or len({h["day"] for h in block}) > 1:
            continue
        if any(block[k + 1]["hour"] != block[k]["hour"] + 1 for k in range(len(block) - 1)):
            continue
        # What the devices could take: after the car's plan where the forecast knows it.
        spare = [h.get("spare", h["surplus"]) for h in block]
        total = sum(spare)
        if best is None or total > best["total"]:
            best = {"day": block[0]["day"], "from": block[0]["hour"], "to": block[-1]["hour"] + 1,
                    "total": total, "peak": max(spare)}
    if best is None or best["peak"] < MIN_WINDOW_SURPLUS_W:
        return None
    return best


def recommendations(payload: dict[str, Any], history: dict[str, Any] | None, balance: dict[str, Any] | None,
                    devices: list[dict[str, Any]] | None = None, prepay: dict[str, Any] | None = None,
                    away: bool = False, plant: list[dict[str, Any]] | None = None,
                    cars: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """All tips that apply right now, most useful first."""
    tips: list[dict[str, Any]] = []
    hours = (history or {}).get("hours") or []
    now = next((h for h in hours if h.get("kind") == "now"), None)
    day_key = lambda d: "today" if now and d == now["day"] else "tomorrow"  # noqa: E731

    def tip(tid: str, c: str, prio: int, **p: Any) -> None:
        tips.append({"id": tid, "c": c, "prio": prio, "p": p})

    # 1. When to run the big appliances; not while every appliance with a start window is planned or running already.
    win = best_window(hours)
    apps = payload.get("appliances") or []
    if away:
        pass  # nobody there to switch anything on
    elif apps and all(x["state"] not in ("off", "done") for x in apps):
        pass
    elif win:
        tip("window", "pv", 2, day=day_key(win["day"]), start=win["from"], end=win["to"], peak_w=round(win["peak"]))

    # 2. The car: wait for the sun or not.
    ev = payload.get("ev") or {}
    plan = ev.get("plan") or {}
    # While the automation plans the car, the Auto page says how it charges: no tips of their own.
    if plan.get("known") and not plan.get("done") and not (ev.get("schedule") or {}).get("auto"):
        car = {"soc": plan.get("soc"), "km_now": plan.get("km_now")}
        if plan.get("pv_covers"):
            tip("ev_wait", "ev", 1, when=plan["pv_first"], need_kwh=plan["need_kwh"], cost_eur=plan.get("cost_eur") or 0, **car)
        elif plan.get("pv_hours", 0) == 0 and plan.get("state") != "charging":
            tip("ev_no_sun", "ev", 3, min_pv_kw=ev.get("min_pv_kw", 1.4), **car)

    # 3. Home battery; without one, the balcony storage.
    sources = payload.get("sources") or {}
    bat = sources.get("battery") or sources.get("balcony") or {}
    outlook = bat.get("outlook") or {}
    if outlook.get("reserve_at") and now:
        when = outlook["reserve_at"]
        if when["day"] == now["day"]:
            tip("bat_empty", "bat", 4, hour=when["hour"] + 1)
    peak = outlook.get("soc_peak_today")
    if peak is not None and bat.get("soc") is not None and peak < min(50, (bat.get("max_soc") or 100) - 1) and (now and now["hour"] < 14):
        tip("bat_low", "bat", 6, peak=round(peak))

    # 4. Dynamic tariff, from the balance; nothing to say to a house that has one.
    month = (balance or {}).get("month") or {}
    dyn = month.get("dynamic")
    if dyn and not (history or {}).get("tariff_dynamic") and abs(dyn["difference_eur"]) >= DYNAMIC_NOTICE_EUR:
        cheaper = dyn["difference_eur"] < 0
        tip("dynamic", "ret" if cheaper else "grid", 7, cheaper=cheaper, eur=round(abs(dyn["difference_eur"]), 2),
            import_kwh=dyn["import_kwh"], hours=dyn["hours"])

    # 5. Unusual today, against the last days.
    an = (history or {}).get("anomalies") or {}
    price = payload.get("price")
    cons = {c.get("id"): c for c in payload.get("consumers") or []}
    for run in an.get("runs") or []:
        c = cons.get(run["id"]) or {}
        w = c.get("w")
        if (w is None or w >= 25) and run["hours"] >= RUN_MIN_H and run["hours"] >= run["usual_h"] + RUN_EXTRA_H and run["usual_h"] < 20:
            tip("long_run", "warnc", 2, id=run["id"], name=c.get("name") or run["id"], icon=c.get("icon"), hours=run["hours"], usual=run["usual_h"])
    bh = an.get("base_load")
    base_high = bool(bh and bh["w"] >= bh["usual_w"] * BASE_HIGH_REL and bh["w"] - bh["usual_w"] >= BASE_HIGH_W)
    if base_high:
        extra = bh["w"] - bh["usual_w"]
        tip("base_high", "warnc", 5, w=bh["w"], usual=bh["usual_w"], year_eur=round(extra / 1000 * 8760 * price, 2) if price else None)
    us = an.get("usage")
    if us and us["hours"] >= USAGE_MIN_HOURS and us["usual_kwh"] > 0 and us["kwh"] >= us["usual_kwh"] * USAGE_HIGH_REL \
            and us["kwh"] - us["usual_kwh"] >= USAGE_HIGH_KWH:
        tip("usage_high", "grid", 6, pct=round((us["kwh"] / us["usual_kwh"] - 1) * 100), kwh=us["kwh"], usual=us["usual_kwh"])

    # A device that uses more than it did (devicecheck.py).
    for x in devices or []:
        tip("device_more", "warnc", 3, id=x["id"], name=x["name"], icon=x["icon"], sym=x["sym"], pct=x["pct"], year_eur=x["more_eur"], vs=x["vs"])

    # A storage that holds less, or a roof that yields less, than a year ago (plantcheck.py).
    for x in plant or []:
        tip("plant_less", "warnc", 3, id=x["id"], kind=x["kind"], name=x["name"], sym=x["sym"], pct=-x["pct"], back=x.get("back", 1))

    # A car that uses more, or whose battery holds less, than a year ago (carcheck.py).
    for x in cars or []:
        tip("car_odd", "warnc", 3, **x)

    # The monthly payment will not cover the year up to the bill (prepay.py).
    if prepay:
        tip("prepay", "warnc", 3, eur=prepay["diff"], end=prepay["end"])

    # 6. Standby load and unmetered share, from yesterday.
    y = ((history or {}).get("totals") or {}).get("yesterday") or {}
    base = y.get("base_load_w")
    if base and base >= BASE_LOAD_NOTICE_W and not base_high:
        tip("base_load", "grid", 8, w=round(base), metered=bool(payload.get("consumers")),
            year_eur=round(base / 1000 * 8760 * price, 2) if price else None)
    if y.get("house_kwh") and y.get("rest_kwh") is not None and y["rest_kwh"] / y["house_kwh"] >= UNMETERED_NOTICE:
        tip("unmetered", "ink", 9, share=round(y["rest_kwh"] / y["house_kwh"] * 100))

    tips.sort(key=lambda t: t["prio"])
    return tips
