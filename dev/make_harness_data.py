"""Run with the project venv: .venv/bin/python dev/make_harness_data.py

Build sample payloads for dev/panel-harness.html from the real energy model."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from custom_components.energy_cockpit.model import Inputs, compute  # noqa: E402
from custom_components.energy_cockpit.planner import SurplusHour, ev_plan, hours_until_reserve  # noqa: E402

PV = {"sensor.pv_dach": "PV Dach", "sensor.balkon": "Balkonkraftwerk"}
CONS = {"sensor.wp": "Wärmepumpe", "sensor.fbh_bad": "FBH Bad", "sensor.ww": "Warmwasser",
        "sensor.fbh_dusche": "FBH Duschbad", "sensor.desk": "Schreibtisch", "sensor.server": "Serverschrank",
        "sensor.garten": "Garten-Relais", "sensor.wm": "Waschmaschine", "sensor.tr": "Trockner"}

def payload(grid, pv, bat, soc, ev, ev_soc, cons, house_meter=None, price=0.284, cost=True, consumers=True, battery=True,
            mode="pv", connected=False, surplus_fc=()):
    inp = Inputs(grid=grid, pv=dict(zip(PV, pv)), battery=bat if battery else None, battery_soc=soc,
                 ev=ev, ev_soc=ev_soc, consumers=dict(zip(CONS, cons)) if consumers else {}, house_meter=house_meter)
    s = compute(inp)
    rate = None
    if cost and s.grid_import is not None:
        rate = s.grid_import / 1000 * price - s.grid_export / 1000 * 0.08
    return {"loaded": True, "configured": True, "grid_id": "sensor.grid", "snapshot": s.as_dict(),
            "sources": {"pv": [{"id": k, "name": n, "w": inp.pv[k]} for k, n in PV.items()],
                        "battery": {"id": "sensor.solarbank", "name": "Solarbank", "soc": soc, "capacity_kwh": 3.2, "reserve": 7,
                                    "stored_kwh": round(soc / 100 * 3.2, 2),
                                    "hours_left": hours_until_reserve(soc, 3.2, 7, s.battery_discharge),
                                    "outlook": {"soc_sunset": 30.0, "sunset_hour": 16, "soc_peak_today": 30.0, "reserve_at": {"day": "2026-12-08", "hour": 19}, "reserve": 7}} if battery else None},
            "consumers": [{"id": k, "name": n, "w": inp.consumers[k]} for k, n in CONS.items()] if consumers else [],
            "ev": {"id": "sensor.wallbox", "name": "Audi A6 e-tron", "w": ev, "soc": ev_soc, "capacity_kwh": 94.9, "target": 80,
                   "target_control": {"min": 20, "max": 100, "step": 5}, "mode": mode,
                   "mode_options": ["off", "pv", "minpv", "now"], "connected": connected or ev > 0, "max_kw": 11, "min_pv_kw": 1.4,
                   "plan": ev_plan(soc=ev_soc, target=80, capacity_kwh=94.9, max_kw=11, min_pv_kw=1.4, price_eur_kwh=price,
                                   charging_w=ev, connected=connected or ev > 0, consumption=21.2,
                                   forecast=[SurplusHour(str(i), lbl, w) for i, (lbl, w) in enumerate(surplus_fc)])},
            "surplus_w": None if s.house is None else max(0.0, s.pv_total - (s.house - s.ev)),
            "price": price, "feed_in": 0.08, "cost_rate": rate, "stale": [] if grid is not None else ["sensor.grid"],
            "updated": "2026-12-08T11:17:00+01:00"}

C_NOW = [968, 957.9, 359, 151.7, 66, 51.5, 5.4, 0, 0]
data = {
    "Jetzt": payload(1950, [714, 69], -69, 14, 0, 49, C_NOW),
    "Sommermittag": payload(-1070, [4600, 780], -600, 62, 2800, 63, [350, 0, 0, 0, 80, 60, 0, 420, 0], mode="pv",
                            surplus_fc=[("heute 14 Uhr", 4200), ("heute 15 Uhr", 3100), ("morgen 12 Uhr", 3900)]),
    "Abend, Akku entlädt": payload(650, [0, 0], 800, 41, 0, 80, [968, 0, 0, 0, 66, 51, 0, 0, 365]),
    "Auto lädt": payload(13200, [0, 0], 0, 7, 11000, 52, [968, 359, 241, 600, 66, 51, 0, 0, 0], mode="now"),
    "Netzzähler offline": payload(None, [714, 69], -69, 14, 0, 49, C_NOW, house_meter=2653),
    "Akku speist ein": payload(-300, [0, 0], 900, 80, 0, 49, [300, 0, 0, 0, 66, 51, 0, 0, 0]),
    "Ohne Verbraucher": payload(1200, [300, 0], 0, 50, 0, 49, [], consumers=False, battery=False),
    "Neustart": {"loaded": False},
    "Nicht eingerichtet": {**payload(None, [0, 0], None, None, 0, None, [], consumers=False, battery=False), "configured": False, "ev": None},
}
out = Path(__file__).with_name("harness-data.json")
out.write_text(json.dumps(data, ensure_ascii=False, indent=1))
print("wrote", out)

# ---- timeline for the harness: mockup's real hourly means, profile days repeat yesterday ----
from datetime import datetime, timedelta, timezone  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402
from custom_components.energy_cockpit.history import build_timeline  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
UTC = ZoneInfo("UTC")
grid = [1599,1428,1309,1515,1279,1481,1337,1542,1460,1625,1129,1218,805,963,1167,1350,964,1219,1519,1303,1107,1873,2257,2189,1367,1234,1534,1364,1491,1213,1360,1208,1419,1290,888]
roof = [0]*8+[48,335,652,812,815,879,573,147,5]+[0]*15+[58,266,699]
bkw = [0]*9+[26,60,83,83,91,56,7]+[0]*16+[0,22,45]
batt = [0]*9+[-26,-59,-83,-82,-92,-54,-7,341,32]+[0]*15+[-22,-45]
soc = [7]*9+[8,12,18,21,24,26,27,22]+[7]*15+[7,8,11]
now = datetime(2026, 12, 8, 11, 17, tzinfo=TZ)
yday = datetime(2026, 12, 7, tzinfo=TZ)
conf = {"grid_power": "g", "pv_power": list(PV), "battery_power": "b", "battery_soc": "soc", "consumers": list(CONS), "ev_power": "ev"}
means = {k: {} for k in ["g", "b", "soc", "ev", *PV, *CONS]}
for day in range(-7, 2):
    for i in range(24 if day < 1 else 11):
        src = i if day < 1 else 24 + i
        t = (datetime(2026, 12, 8, tzinfo=TZ) + timedelta(days=day - 1)).replace(hour=i).astimezone(UTC)
        means["g"][t] = grid[src]; means["b"][t] = -batt[src]; means["soc"][t] = soc[src]; means["ev"][t] = 0.0
        means["sensor.pv_dach"][t] = roof[src]; means["sensor.balkon"][t] = bkw[src]
        house = grid[src] + roof[src] + bkw[src] + batt[src]
        heat = 968 if i % 3 else 1327
        for k, w in zip(CONS, [heat, 400 if 5 <= i <= 8 else 150, 359 if i in (6, 18) or (day == 1 and i >= 4) else 0, 120 if 6 <= i <= 9 else 0, 66 if 8 <= i <= 18 else 5, 51.5, 5.4, 0, 0]):
            means[k][t] = w
fc = {}
for d, prof in ((0, {11: 760, 12: 910, 13: 1250, 14: 880, 15: 260, 16: 20}), (1, {8: 60, 9: 300, 10: 700, 11: 1000, 12: 1150, 13: 1100, 14: 800, 15: 400, 16: 30})):
    for hr, wh in prof.items():
        fc[(datetime(2026, 12, 8, tzinfo=TZ) + timedelta(days=d)).replace(hour=hr).astimezone(UTC)] = float(wh)
conf.update(battery_capacity=3.2, battery_reserve=7)
tl = build_timeline(conf, means, fc, now, TZ, lambda t: 0.284, 0.08, battery_soc_now=14)
# EPEX Spot prices of 7 to 9 December 2026 (EUR/kWh, already with surcharges) as the comparison curve.
from custom_components.energy_cockpit.history import add_price_curve  # noqa: E402
SPOT = [0.25001,0.24233,0.23717,0.23662,0.23283,0.25024,0.37868,0.59781,0.70593,0.59268,0.48991,0.3815,0.34235,0.33356,0.34807,0.39059,0.3945,0.37186,0.39925,0.3428,0.2841,0.23776,0.2237,0.19809,
        0.19205,0.17582,0.1665,0.15838,0.16569,0.17431,0.20602,0.24683,0.29434,0.30909,0.31031,0.30312,0.29923,0.29944,0.311,0.32791,0.33909,0.34599,0.35376,0.33504,0.30477,0.25507,0.22443,0.20755,
        0.2067,0.19095,0.17571,0.16339,0.16114,0.16469,0.18638,0.22387,0.22353,0.22419,0.22056,0.21463,0.20558,0.1963,0.19284,0.1913,0.19891,0.21587,0.21274,0.20453,0.19606,0.1832,0.18051,0.1663]
spot = {yday.astimezone(UTC) + timedelta(hours=i): v for i, v in enumerate(SPOT)}
add_price_curve(tl, False, spot.get, 0.284)
tl["available"] = True
tl["missing"] = []
Path(__file__).with_name("harness-history.json").write_text(json.dumps(tl, ensure_ascii=False))
print("wrote history", len(tl["hours"]), "hours, now", tl["now_index"])

# ---- balance and tips ----
from custom_components.energy_cockpit.balance import build_balance  # noqa: E402
from custom_components.energy_cockpit.recommend import recommendations  # noqa: E402

conf["dynamic_price_entity"] = "epex"
means["epex"] = {t: (0.06 if t.astimezone(TZ).hour < 6 else 0.11) for t in means["g"]}
bal = build_balance(conf, means, now, TZ, lambda t: 0.284, 0.08, lambda t: means["epex"].get(t, 0) + 0.20 if t in means["epex"] else None)
bal["available"] = True
Path(__file__).with_name("harness-balance.json").write_text(json.dumps(bal, ensure_ascii=False))
for k, v in data.items():
    if v.get("loaded"):
        v["sources"]["battery"] and v["sources"]["battery"].update(outlook=tl["battery_outlook"])
        v["tips"] = recommendations(v, tl, bal)
# Data check: a few hand-made findings, in the shape check.py produces.
CHECKS = {
    "Jetzt": [{"id": "balance_ok", "level": "ok", "p": {"delta": 11, "house": 2664, "meter": 2653}},
              {"id": "rest_high", "level": "info", "p": {"w": 1100, "house": 2664, "share": 41}}],
    "Sommermittag": [{"id": "double", "level": "warn", "p": {"a": "Kostal Piko", "b": "Technik Kostal Piko", "w": 4600, "roles": ["pv", "pv"]}},
                     {"id": "mismatch", "level": "warn", "p": {"delta": -1200, "house": 2300, "meter": 3500}},
                     {"id": "no_stats", "level": "info", "p": {"names": ["Heizstab"]}}],
    "Netzzähler offline": [{"id": "grid_off", "level": "error", "p": {"estimated": True, "stale": True}}],
}
for k, v in data.items():
    if v.get("loaded"):
        v["checks"] = CHECKS.get(k, [])

# Charging plan for tomorrow 07:00 on EPEX prices; "Auto lädt" shows the running automation.
from custom_components.energy_cockpit.planner import charge_schedule, slots_from_hours  # noqa: E402
deadline = datetime(2026, 12, 9, 7, 0, tzinfo=TZ)
hours = [{**h, "price": h.get("spot", h.get("price"))} for h in tl["hours"]]
for k, v in data.items():
    ev = v.get("ev") if v.get("loaded") else None
    if not ev or not ev["plan"].get("known") or ev["plan"].get("done"):
        continue
    slots = slots_from_hours(hours, now, v.get("surplus_w"), 0.284, deadline)
    plan = charge_schedule(slots=slots, need_kwh=ev["plan"]["need_kwh"], max_kw=11.0, min_pv_kw=1.4, feed_in=0.08)
    week = [{"t": "07:00", "goal": 80, "unit": "%"}] * 5 + [None, None]
    once = {"at": deadline.isoformat(), "goal": 100, "unit": "%"} if k == "Auto lädt" else None
    ev["schedule"] = {"auto": k == "Auto lädt", "can_auto": True, "paused": False, "held": k == "Auto lädt",
                      "settings": {"week": week, "once": once, "min_soc": 30, "strategy": "cheap", "price_cap": 0.15, "gentle": True},
                      "next": {"at": deadline.isoformat(), "source": "once" if once else "week", "goal": 100 if once else 80, "unit": "%",
                               "soc": 100 if once else 80, "km": 447 if once else 358},
                      "state": "ok", "plan": plan, "deadline": deadline.isoformat(),
                      "now": {"mode": plan["slots"][0]["mode"] if plan["feasible"] else "now", "why": "plan" if plan["feasible"] else "short"}}
    # What the automation did, newest first (as the coordinator's log sends it).
    def ago(h):
        return (now - timedelta(hours=h)).astimezone(timezone.utc).isoformat(timespec="seconds")
    ev["schedule"]["log"] = [] if k != "Auto lädt" else [
        {"at": ago(0.2), "k": "mode", "to": "off", "frm": "now", "why": "plan", "soc": 49, "price": 31.2},
        {"at": ago(2), "k": "resume"},
        {"at": ago(5), "k": "pause", "what": "mode", "to": "now", "until": ago(2)},
        {"at": ago(6), "k": "target", "to": 100, "frm": 80},
        {"at": ago(6), "k": "mode", "to": "smart", "frm": "pv", "why": "plan", "soc": 41, "price": 18.4},
        {"at": ago(6), "k": "on"},
        {"at": ago(20), "k": "release", "why": "unplugged", "mode": "pv", "target": 80},
        {"at": ago(30), "k": "expired"},
    ]
    if k == "Jetzt":
        ev["schedule"].update(plan=None, state="none", deadline=None, next=None, now={"mode": "pv", "why": "sun"})
        ev["schedule"]["settings"].update(week=None)
# Charging sessions of the last months, as sessions.py records them.
import random  # noqa: E402
from custom_components.energy_cockpit.sessions import months as ev_months, summary as ev_summary  # noqa: E402
rnd = random.Random(7)
SESSIONS = []
d = now - timedelta(days=150)
while d < now - timedelta(days=1):
    sunny = d.month in (7, 8, 9) or rnd.random() < 0.25
    kwh = round(rnd.uniform(8, 38), 2)
    pv = round(kwh * (rnd.uniform(0.6, 1.0) if sunny else rnd.uniform(0.0, 0.25)), 2)
    bat = round(min(kwh - pv, kwh * rnd.uniform(0, 0.1)), 2)
    grid = round(kwh - pv - bat, 2)
    price = rnd.uniform(0.14, 0.32)
    start = d.replace(hour=11 if sunny else 1, minute=rnd.choice([0, 15, 30]))
    mins = round(kwh / (5 if sunny else 11) * 60)
    soc0 = rnd.randint(20, 55)
    SESSIONS.append({"start": start.isoformat(), "end": (start + timedelta(minutes=mins)).isoformat(), "kwh": kwh, "pv_kwh": pv,
                     "bat_kwh": bat, "grid_kwh": grid, "cost_eur": round(grid * price, 2), "minutes": mins,
                     "soc_from": soc0, "soc_to": min(100, soc0 + round(kwh / 94.9 * 100))})
    d += timedelta(days=rnd.choice([2, 3, 4, 5]))
for k, v in data.items():
    ev = v.get("ev") if v.get("loaded") else None
    if not ev:
        continue
    cmp = {"l_100km": 7.5, "eur_l": 1.72}
    ev["sessions"] = {"recent": [ev_summary(x) for x in reversed(SESSIONS[-12:])],
                      "current": {"start": now.isoformat(), "kwh": 6.4, "pv_kwh": 4.1, "bat_kwh": 0.3, "grid_kwh": 2.0, "cost_eur": 0.55, "minutes": 52} if k == "Auto lädt" else None,
                      "months": ev_months(SESSIONS, TZ, 21.2, cmp, now=now), "compare": cmp, "consumption": 21.2}
    if k == "Ohne Verbraucher":
        ev["sessions"].update(recent=[], months=ev_months([], TZ, 21.2, None, now=now), compare=None)
# Events of the last 24 hours, in the shape events.py produces (newest first).
from datetime import timedelta  # noqa: E402
EVENTS = [{"id": "bat_reserve", "at": (now - timedelta(minutes=25)).isoformat(), "p": {"soc": 7, "reserve": 7}},
          {"id": "ev_charged", "at": (now - timedelta(hours=3, minutes=10)).isoformat(), "p": {"name": "Audi A6 e-tron", "kwh": 31.6, "pv": 72, "eur": 2.48, "soc": 80}},
          {"id": "ev_plug", "at": (now - timedelta(hours=14)).isoformat(), "p": {"name": "Audi A6 e-tron", "kwh": 28.4, "by": (now - timedelta(hours=2)).isoformat()}},
          {"id": "price_negative", "at": (now - timedelta(hours=9)).isoformat(), "p": {"ct": -1.2}},
          {"id": "bat_full", "at": (now - timedelta(hours=20)).isoformat(), "p": {}}]
for k, v in data.items():
    if v.get("loaded"):
        v["events"] = [] if k == "Neustart" else EVENTS
Path(__file__).with_name("harness-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
print("wrote balance and tips:", [t["id"] for t in data["Jetzt"]["tips"]])
