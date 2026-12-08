"""Build sample payloads for dev/panel-harness.html from the real energy model."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "energy_cockpit"))
from model import Inputs, compute  # noqa: E402

PV = {"sensor.pv_dach": "PV Dach", "sensor.balkon": "Balkonkraftwerk"}
CONS = {"sensor.wp": "Wärmepumpe", "sensor.fbh_bad": "FBH Bad", "sensor.ww": "Warmwasser",
        "sensor.fbh_dusche": "FBH Duschbad", "sensor.desk": "Schreibtisch", "sensor.server": "Serverschrank",
        "sensor.garten": "Garten-Relais", "sensor.wm": "Waschmaschine", "sensor.tr": "Trockner"}

def payload(grid, pv, bat, soc, ev, ev_soc, cons, house_meter=None, price=0.284, cost=True, consumers=True, battery=True):
    inp = Inputs(grid=grid, pv=dict(zip(PV, pv)), battery=bat if battery else None, battery_soc=soc,
                 ev=ev, ev_soc=ev_soc, consumers=dict(zip(CONS, cons)) if consumers else {}, house_meter=house_meter)
    s = compute(inp)
    rate = None
    if cost and s.grid_import is not None:
        rate = s.grid_import / 1000 * price - s.grid_export / 1000 * 0.08
    return {"loaded": True, "snapshot": s.as_dict(),
            "sources": {"pv": [{"id": k, "name": n, "w": inp.pv[k]} for k, n in PV.items()],
                        "battery": {"name": "Solarbank", "soc": soc} if battery else None},
            "consumers": [{"id": k, "name": n, "w": inp.consumers[k]} for k, n in CONS.items()] if consumers else [],
            "ev": {"name": "Wallbox", "w": ev, "soc": ev_soc, "capacity_kwh": 77},
            "price": price, "feed_in": 0.08, "cost_rate": rate, "stale": [] if grid is not None else ["sensor.grid"],
            "updated": "2026-12-08T11:17:00+01:00"}

C_NOW = [968, 957.9, 359, 151.7, 66, 51.5, 5.4, 0, 0]
data = {
    "Jetzt": payload(1950, [714, 69], -69, 14, 0, 49, C_NOW),
    "Sommermittag": payload(-1070, [4600, 780], -600, 62, 2800, 63, [350, 0, 0, 0, 80, 60, 0, 420, 0]),
    "Abend, Akku entlädt": payload(650, [0, 0], 800, 41, 0, 80, [968, 0, 0, 0, 66, 51, 0, 0, 365]),
    "Auto lädt": payload(13200, [0, 0], 0, 7, 11000, 52, [968, 359, 241, 600, 66, 51, 0, 0, 0]),
    "Netzzähler offline": payload(None, [714, 69], -69, 14, 0, 49, C_NOW, house_meter=2653),
    "Akku speist ein": payload(-300, [0, 0], 900, 80, 0, 49, [300, 0, 0, 0, 66, 51, 0, 0, 0]),
    "Ohne Verbraucher": payload(1200, [300, 0], 0, 50, 0, 49, [], consumers=False, battery=False),
    "Neustart": {"loaded": False},
}
out = Path(__file__).with_name("harness-data.json")
out.write_text(json.dumps(data, ensure_ascii=False, indent=1))
print("wrote", out)
