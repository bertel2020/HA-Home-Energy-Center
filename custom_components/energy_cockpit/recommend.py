"""Recommendations: a handful of plain rules over the live state, the timeline and the balance.

Each rule returns at most one tip. Tips carry a colour role for the panel, a short title and
one sentence of reasoning with the numbers behind it. Pure Python, unit-tested.
"""

from __future__ import annotations

from typing import Any

# A window is only worth recommending when the sun covers a typical appliance noticeably.
MIN_WINDOW_SURPLUS_W = 500.0
WINDOW_HOURS = 3
BASE_LOAD_NOTICE_W = 250.0
UNMETERED_NOTICE = 0.4
DYNAMIC_NOTICE_EUR = 3.0


def _de(v: float, digits: int = 1) -> str:
    return f"{v:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _kw(w: float) -> str:
    return f"{_de(w / 1000, 1)} kW" if w >= 1000 else f"{round(w)} W"


def _eur(v: float) -> str:
    return f"{_de(v, 0)} €" if abs(v) >= 10 else f"{_de(v, 2)} €"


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
        total = sum(h["surplus"] for h in block)
        if best is None or total > best["total"]:
            best = {"day": block[0]["day"], "from": block[0]["hour"], "to": block[-1]["hour"] + 1,
                    "total": total, "peak": max(h["surplus"] for h in block)}
    if best is None or best["peak"] < MIN_WINDOW_SURPLUS_W:
        return None
    return best


def recommendations(payload: dict[str, Any], history: dict[str, Any] | None, balance: dict[str, Any] | None) -> list[dict[str, Any]]:
    """All tips that apply right now, most useful first."""
    tips: list[dict[str, Any]] = []
    hours = (history or {}).get("hours") or []
    now = next((h for h in hours if h.get("kind") == "now"), None)
    day_name = lambda d: "Heute" if now and d == now["day"] else "Morgen"  # noqa: E731

    # 1. When to run the big appliances.
    win = best_window(hours)
    if win:
        tips.append({
            "id": "window", "c": "pv", "prio": 2,
            "title": f"{day_name(win['day'])} zwischen {win['from']} und {win['to']} Uhr waschen, trocknen, spülen",
            "text": f"Dann bleibt laut Prognose am meisten Sonne übrig, bis zu {_kw(win['peak'])}. Große Geräte laufen so mit eigenem Strom.",
        })
    elif hours:
        tips.append({
            "id": "no_window", "c": "grid", "prio": 5,
            "title": "Heute und morgen kommt kaum Sonnenüberschuss",
            "text": "Große Geräte laufen also ohnehin mit Netzstrom. Die Uhrzeit spielt beim festen Preis keine Rolle.",
        })

    # 2. The car: wait for the sun or not.
    ev = payload.get("ev") or {}
    plan = ev.get("plan") or {}
    if plan.get("known") and not plan.get("done"):
        km = f" {plan['soc']:.0f} % reichen für etwa {plan['km_now']} km." if plan.get("km_now") is not None else ""
        if plan.get("pv_covers"):
            tips.append({
                "id": "ev_wait", "c": "ev", "prio": 1,
                "title": f"Mit dem Laden bis {plan['pv_first']} warten",
                "text": f"Dann reicht der Sonnenüberschuss für die fehlenden {_de(plan['need_kwh'])} kWh, das spart etwa {_eur(plan['cost_eur'] or 0)} Netzstrom.{km}",
            })
        elif plan.get("pv_hours", 0) == 0 and plan.get("state") != "charging":
            tips.append({
                "id": "ev_no_sun", "c": "ev", "prio": 3,
                "title": "Das Auto nicht auf Sonne warten lassen",
                "text": f"Für Sonnenladen braucht die Wallbox mindestens {_de(ev.get('min_pv_kw', 1.4))} kW Überschuss, der ist weder heute noch morgen zu erwarten.{km}",
            })

    # 3. Home battery.
    bat = (payload.get("sources") or {}).get("battery") or {}
    outlook = bat.get("outlook") or {}
    if outlook.get("reserve_at") and now:
        when = outlook["reserve_at"]
        if when["day"] == now["day"]:
            tips.append({
                "id": "bat_empty", "c": "bat", "prio": 4,
                "title": f"Der Akku ist gegen {when['hour'] + 1} Uhr leer",
                "text": "Danach kommt der Strom wieder aus dem Netz. Wer abends kochen oder waschen will, macht das besser vorher.",
            })
    peak = outlook.get("soc_peak_today")
    if peak is not None and bat.get("soc") is not None and peak < 50 and (now and now["hour"] < 14):
        tips.append({
            "id": "bat_low", "c": "bat", "prio": 6,
            "title": f"Der Akku wird heute nur etwa {peak:.0f} % voll",
            "text": "Die Sonne reicht nicht für mehr. Er entlastet vor allem den frühen Abend.",
        })

    # 4. Dynamic tariff, from the balance.
    month = (balance or {}).get("month") or {}
    dyn = month.get("dynamic")
    if dyn and abs(dyn["difference_eur"]) >= DYNAMIC_NOTICE_EUR:
        cheaper = dyn["difference_eur"] < 0
        tips.append({
            "id": "dynamic", "c": "ret" if cheaper else "grid", "prio": 7,
            "title": (f"Mit dynamischem Tarif hättest du diesen Monat etwa {_eur(-dyn['difference_eur'])} gespart" if cheaper
                      else f"Dein fester Preis war diesen Monat etwa {_eur(dyn['difference_eur'])} günstiger als ein dynamischer Tarif"),
            "text": f"Gerechnet mit deinem Netzbezug von {_de(dyn['import_kwh'])} kWh in {dyn['hours']} Stunden mit Börsenpreis, plus Aufschlag für Netzentgelte und Steuern.",
        })

    # 5. Standby load and unmetered share, from yesterday.
    y = ((history or {}).get("totals") or {}).get("yesterday") or {}
    base = y.get("base_load_w")
    price = payload.get("price")
    if base and base >= BASE_LOAD_NOTICE_W:
        cost = f", das sind im Jahr etwa {_eur(base / 1000 * 8760 * price)}" if price else ""
        tips.append({
            "id": "base_load", "c": "grid", "prio": 8,
            "title": f"Nachts läuft eine Grundlast von etwa {round(base)} W",
            "text": f"So viel braucht das Haus, auch wenn alle schlafen{cost}. Messsteckdosen zeigen, wo sie herkommt.",
        })
    if y.get("house_kwh") and y.get("rest_kwh") is not None and y["rest_kwh"] / y["house_kwh"] >= UNMETERED_NOTICE:
        share = round(y["rest_kwh"] / y["house_kwh"] * 100)
        tips.append({
            "id": "unmetered", "c": "ink", "prio": 9,
            "title": f"{share} % des Verbrauchs von gestern hat keinen eigenen Zähler",
            "text": "Mit Zählern an den großen Verbrauchern zeigt der Plan genauer, wohin der Strom geht.",
        })

    tips.sort(key=lambda t: t["prio"])
    return tips
