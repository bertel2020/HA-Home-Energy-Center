"""Several balcony plants and several home batteries: reckoning, sharing, forecast, control, settings."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.bank import Offer, decide, offer, share_need
from custom_components.home_energy_center.config_flow import clean, full_schema, validate
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import _modules_at, bank_forecast_added, build_timeline
from custom_components.home_energy_center.model import Cell, Inputs, compute
from custom_components.home_energy_center.planner import Store, simulate_battery, simulate_pool, split
from custom_components.home_energy_center.roles import all_pv, direct_pv
from custom_components.home_energy_center.source import parts_metered

W = {ATTR_UNIT_OF_MEASUREMENT: "W"}
PCT = {ATTR_UNIT_OF_MEASUREMENT: "%"}
KWH = {ATTR_UNIT_OF_MEASUREMENT: "kWh", "state_class": "total_increasing"}
TZ = ZoneInfo("Europe/Berlin")


# ---------------------------------------------------------------- reckoning

def test_storages_add_up_and_each_keeps_its_own_flow() -> None:
    snap = compute(Inputs(
        grid=200, pv={"roof": 1000, "pv1": 300, "pv2": 500}, battery=-400, bank=100, bank_pv="pv1",
        more=[Cell("bat2", 150), Cell("bk2", 600, balcony=True, pv="pv2")],
    ))
    assert snap.house == 200 + 1000 - 400 + 150 + 100 + 600  # what each storage and roof gives the house
    assert (snap.flow_of("battery").charge, snap.flow_of("bat2").discharge) == (400, 150)
    assert (snap.flow_of("balcony").charge, snap.flow_of("balcony").dc) == (200, 200)
    assert (snap.flow_of("bk2").discharge, snap.flow_of("bk2").dc) == (100, 0)
    assert (snap.battery_charge, snap.battery_discharge, snap.bank_charge, snap.bank_discharge) == (600, 250, 200, 100)
    assert snap.as_dict()["flows"]["bk2"] == {"charge": 0.0, "discharge": 100, "dc": 0.0}


def test_one_storage_of_each_gives_what_it_always_gave() -> None:
    snap = compute(Inputs(grid=200, pv={"pv1": 300}, battery=-400, bank=100, bank_pv="pv1"))
    assert "flows" not in snap.as_dict()
    assert (snap.flow_of("battery").charge, snap.flow_of("balcony").charge) == (400, 200)


def test_counters_of_a_further_battery_count() -> None:
    snap = compute(Inputs(grid=500, battery=0, more=[Cell("bat2", 100, charge=300, discharge=500)]))
    assert snap.house == 700 and (snap.battery_in, snap.battery_out) == (300, 500)


def test_roles_name_every_plant() -> None:
    conf = {"pv_power": ["roof"], "balcony_pv": "pv1", "balcony_power": "b1", "balconies": [{"id": "bk2", "balcony_pv": "pv2"}]}
    assert all_pv(conf) == ["roof", "pv1", "pv2"] and direct_pv(conf) == ["roof", "pv2"]
    meters = {"grid_power": "g", "grid_import_energy": "gi", "grid_export_energy": "ge", "battery_power": "b", "battery_charge_energy": "c",
              "battery_discharge_energy": "d", "batteries": [{"id": "bat2", "battery_power": "b2"}]}
    assert not parts_metered(meters)  # the further one has no counters
    meters["batteries"][0].update(battery_charge_energy="c2", battery_discharge_energy="d2")
    assert parts_metered(meters)


# ---------------------------------------------------------------- sharing

def test_split_respects_caps_and_hands_on_the_rest() -> None:
    assert split(600, [2, 1], [800, 800]) == pytest.approx([400, 200])
    assert split(1500, [2, 1], [800, 800]) == pytest.approx([800, 700])
    assert split(5000, [2, 1], [800, 800]) == [800, 800]
    assert split(900, [1, 0], [800, 800]) == pytest.approx([800, 100])  # without weight only once the other is at its cap
    assert split(-5, [1, 1], [1, 1]) == [0, 0]


def test_the_need_goes_by_what_is_left_above_the_reserve() -> None:
    two = [Offer(0, 800, 2000), Offer(0, 800, 1000)]
    assert share_need(two, 300) == pytest.approx([200, 100])
    # What one gives anyway counts first.
    assert share_need([Offer(250, 800, 2000), Offer(0, 800, 1000)], 300) == pytest.approx([250 + 50 * 2 / 3, 50 / 3])
    assert share_need([Offer(250, 800, 0), Offer(0, 800, 1000)], 100) == [250, 0]
    # Only the one that may help gives to the car.
    assert share_need([Offer(0, 800, 1000, car=True), Offer(0, 800, 1000)], 200, 3000) == pytest.approx([800, 100])


def test_an_offer_follows_the_rules_of_a_single_bank() -> None:
    base = dict(base_w=0, soc=50, reserve=10, capacity_kwh=2, out_max_w=800, full_soc=99, car=False)
    assert offer(**base, pv_w=0, day_use=True, sun_down=False) == Offer(0, 800, 800)
    assert offer(**base, pv_w=300, day_use=False, sun_down=False).cap_w == 0  # kept for the evening
    empty = {**base, "soc": 10}
    assert offer(**empty, pv_w=300, day_use=True, sun_down=False) == Offer(0, 300, 0)
    # The share is taken as the need.
    sp = decide(pv_w=0, output_w=0, grid_w=900, ev_w=0, car_counts=False, soc=50, reserve=10, out_max_w=800, charge_w=None, need_w=250)
    assert (sp.w, sp.why) == (250, "night")


# ---------------------------------------------------------------- forecast

HOURS = [(0, 300), (0, 900), (500, 400), (2500, 400), (4000, 300), (3000, 500), (800, 900), (0, 1500), (0, 700), (0, 200)]


@pytest.mark.parametrize("extra", [
    {}, {"max_discharge_w": 600.0, "efficiency": 0.9, "top": 90.0}, {"max_charge_w": [300.0] * 10}, {"held": [False, True] * 5},
    {"grid_w": [1000.0, 0, 0, 0, 0, 0, 0, 500.0, 0, 0]}, {"max_charge_w": [0, 0, 400.0, 900.0, 900.0, 700.0, 200.0, 0, 0, 0], "charge_only": [h[0] > 0 for h in HOURS]},
])
@pytest.mark.parametrize("car", [{}, {"car_w": [0, 0, 0, 1500.0, 1500.0, 0, 0, 0, 0, 0], "first_until": 60.0, "car_grid_w": [0] * 7 + [2000.0, 0, 0], "car_help_from": 30.0}])
def test_a_pool_of_one_is_the_single_battery(extra: dict, car: dict) -> None:
    a, b, c, d, go, gos = [], [], [], [], [], []
    one = simulate_battery(45, 5.0, 10, HOURS, **extra, **car, car_out=a, avail_out=b, grid_out=go)
    pool = simulate_pool([Store(45, 5.0, 10, **extra)], HOURS, **car, car_out=c, avail_out=d, grid_out=gos)
    assert [x for row in pool[0] for x in row] == pytest.approx([x for row in one for x in row])
    assert (c, d, gos[0]) == (pytest.approx(a), pytest.approx(b), pytest.approx(go))


def test_two_equal_batteries_run_like_one_twice_the_size() -> None:
    both = simulate_pool([Store(45, 2.5, 10), Store(45, 2.5, 10)], HOURS)
    one = simulate_battery(45, 5.0, 10, HOURS)
    for (s1, f1), (s2, f2), (s, f) in zip(*both, one):
        assert s1 == pytest.approx(s2) and s1 == pytest.approx(s) and f1 + f2 == pytest.approx(f)


def test_modules_never_make_more_than_there_is() -> None:
    t = datetime(2026, 6, 1, 10, tzinfo=TZ)
    fcs = {"a": {t: 300.0}, "b": {t: 100.0}}
    assert _modules_at(fcs, t, 1000, True) == {"a": 300, "b": 100}
    assert _modules_at(fcs, t, 200, True) == {"a": 150, "b": 50}
    assert _modules_at(fcs, t, 800, False) == {"a": 600, "b": 200}  # nothing else makes sun


def _timeline(two: bool) -> dict:
    now = datetime(2026, 6, 10, 6, 10, tzinfo=TZ)
    start = datetime(2026, 6, 2, tzinfo=TZ).astimezone(dt_util.UTC)
    hours = [start + timedelta(hours=i) for i in range(24 * 8 + 6)]
    conf = {"grid_power": "g", "pv_power": ["roof"], "balcony_pv": "pv1", "balcony_power": "b1", "balcony_soc": "s1", "balcony_capacity": 2.0}
    means = {"g": {t: 400.0 for t in hours}, "roof": {t: 0.0 for t in hours}, "pv1": {t: 0.0 for t in hours}, "b1": {t: 0.0 for t in hours}, "s1": {t: 40.0 for t in hours}}
    sun = {t: 1.0 for t in (now.astimezone(dt_util.UTC).replace(minute=0) + timedelta(hours=k) for k in range(1, 42)) if 8 <= t.astimezone(TZ).hour < 18}
    fc1, fc2 = {t: 500.0 for t in sun}, {t: 200.0 for t in sun}
    more = None
    if two:
        conf["balconies"] = [{"id": "bk2", "balcony_pv": "pv2", "balcony_power": "b2", "balcony_soc": "s2", "balcony_capacity": 1.0}]
        means |= {"pv2": {t: 0.0 for t in hours}, "b2": {t: 0.0 for t in hours}, "s2": {t: 80.0 for t in hours}}
        more = {"bk2": {"soc": 80.0, "fc": fc2, "first": True}}
    total = {t: 1000.0 + 500 + (200 if two else 0) for t in sun}
    return build_timeline(conf, means, total, now, TZ, lambda t: 0.3, lambda t: 0.08, None, 40.0, fc1, bank_first=True, more=more)


def test_each_plant_has_its_own_day_ahead() -> None:
    one, two = _timeline(False), _timeline(True)
    assert "outlooks" not in one and all("store_socs" not in h for h in one["hours"])
    assert two["outlooks"]["bk2"]["soc_peak_today"] == 100.0 and two["bank_outlook"]["soc_peak_today"] == 100.0
    noon = next(h for h in two["hours"] if h["kind"] == "forecast" and h["hour"] == 9)
    # Each system's own part, their sum the whole forecast; the levels go their own way.
    assert noon["pv"] == [1000.0, 500.0, 200.0] and noon["snapshot"]["pv_total"] == 1700
    assert noon["store_socs"]["bk2"] > noon["bank_soc"] > 40
    assert two["forecast"]["today_own_pv_kwh"] == 7.0 and one["forecast"]["today_own_pv_kwh"] == 5.0
    # The balance of every forecast hour adds up to the house.
    for h in (h for h in two["hours"] if h["kind"] == "forecast" and h["snapshot"]):
        assert h["snapshot"]["house"] == pytest.approx(400, abs=0.1)
    past = next(h for h in two["hours"] if h["kind"] == "past")
    assert past["store_socs"] == {"bk2": 80.0}


async def test_forecasts_count_once_each(hass: HomeAssistant) -> None:
    ids = []
    for name in ("roof", "one", "two"):
        entry = MockConfigEntry(domain="forecast_solar", title=name)
        entry.add_to_hass(hass)
        ids.append((entry.entry_id, er.async_get(hass).async_get_or_create("sensor", "forecast_solar", name, config_entry=entry).entity_id))
    (roof, _), (_, one), (_, two) = ids
    x2 = {"id": "bk2", "balcony_pv": "pv2", "balcony_forecast": two, "balcony_forecast_in": "total"}
    conf = {"pv_power": ["roof"], "balcony_pv": "pv1", "balcony_forecast": one, "balcony_forecast_in": "own", "balconies": [x2]}
    assert bank_forecast_added(hass, conf, [roof], conf) and not bank_forecast_added(hass, conf, [roof], x2)
    # No other source and no roof: together they are the whole, but only when none is missing.
    bare = {**conf, "pv_power": []}
    assert bank_forecast_added(hass, bare, [], x2)
    del x2["balcony_forecast"]
    assert not bank_forecast_added(hass, bare, [], bare)


# ---------------------------------------------------------------- settings

def _bank_states(hass: HomeAssistant, n: str, soc: float, pv: float = 0, out: float = 0) -> dict:
    hass.states.async_set(f"sensor.pv{n}", str(pv), W)
    hass.states.async_set(f"sensor.out{n}", str(out), W)
    hass.states.async_set(f"sensor.soc{n}", str(soc), PCT)
    hass.states.async_set(f"number.set{n}", str(out), {**W, "min": 0, "max": 800, "step": 10})
    hass.states.async_set(f"select.mode{n}", "smart", {"options": ["smart", "manual"]})
    return {"balcony_pv": f"sensor.pv{n}", "balcony_power": f"sensor.out{n}", "balcony_soc": f"sensor.soc{n}", "balcony_capacity": 2.0,
            "balcony_reserve": 10, "balcony_output": f"number.set{n}", "balcony_mode": f"select.mode{n}"}


def _bat_states(hass: HomeAssistant, n: str, soc: float) -> dict:
    hass.states.async_set(f"sensor.bat{n}", "0", W)
    hass.states.async_set(f"sensor.batsoc{n}", str(soc), PCT)
    hass.states.async_set(f"switch.lock{n}", "off")
    return {"battery_power": f"sensor.bat{n}", "battery_soc": f"sensor.batsoc{n}", "battery_capacity": 5.0, "battery_reserve": 10,
            "battery_lock": f"switch.lock{n}"}


async def test_the_settings_of_further_storages_are_checked(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "0", W)
    conf = {"grid_power": "sensor.grid", **_bank_states(hass, "1", 50), **_bat_states(hass, "1", 50),
            "balconies": [{"id": "bk2", **_bank_states(hass, "2", 50)}], "batteries": [{"id": "bat2", **_bat_states(hass, "2", 50)}],
            "names": {"sensor.pv2": "Garage", "sensor.bat2": "Keller"}, "pv_extras": {"sensor.pv2": {"peak_kw": 0.9}}, "icons": {"sensor.pv2": "sun"}}
    data = full_schema()(clean(conf))
    assert validate(hass, data) == {}
    assert data["balconies"][0]["id"] == "bk2" and data["batteries"][0]["battery_lock"] == "switch.lock2"
    bad = {**data, "balconies": [{"id": "bk2", "balcony_pv": "sensor.pv1", "balcony_output": "number.set1"}, {"id": "bk3", "balcony_power": "sensor.out2"}],
           "batteries": [{"id": "bat2", "battery_soc": "sensor.nope", "battery_lock": "switch.lock1"}], "names": {}, "pv_extras": {}, "icons": {}}
    assert validate(hass, bad) == {
        "bk~bk2~balcony_pv": "duplicate", "bk~bk2~balcony_output": "duplicate", "bk~bk3~balcony_pv": "required",
        "bat~bat2~battery_power": "required", "bat~bat2~battery_soc": "entity_not_found", "bat~bat2~battery_lock": "duplicate"}


# ---------------------------------------------------------------- control

async def _setup(hass: HomeAssistant, **conf) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", **conf}, minor_version=3)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _two_banks(hass: HomeAssistant) -> tuple[MockConfigEntry, list]:
    hass.states.async_set("sensor.grid", "900", W)
    hass.states.async_set("sun.sun", "below_horizon")
    entry = await _setup(hass, **_bank_states(hass, "1", 70), balconies=[{"id": "bk2", **_bank_states(hass, "2", 40)}],
                         names={"sensor.pv1": "Terrasse", "sensor.pv2": "Garage"})
    calls = []

    async def select(call) -> None:
        hass.states.async_set(call.data["entity_id"], call.data["option"], {"options": ["smart", "manual"]})

    async def number(call) -> None:
        calls.append((call.data["entity_id"], call.data["value"]))
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {**W, "min": 0, "max": 800, "step": 10})

    hass.services.async_register("select", "select_option", select)
    hass.services.async_register("number", "set_value", number)
    return entry, calls


async def test_two_balcony_storages_share_the_need(hass: HomeAssistant) -> None:
    entry, calls = await _two_banks(hass)
    co = entry.runtime_data
    first, second = co.plants
    assert second.balcony_name() == "Garage" and second.inputs.bank_soc == 40 and second._store.key == "home_energy_center.balcony_bk2"
    await first.async_set_bank({"on": True})
    await second.async_set_bank({"on": True})
    calls.clear()
    for p in co.plants:
        p._bank_reset()
        p._bank_step.at = None
    co._banks_grid.clear()
    await co.async_bank_tick()
    # 900 W, 1200 and 600 Wh above the reserve: two thirds and one third.
    assert dict(calls) == {"number.set1": 600, "number.set2": 300}
    shown = co.payload()["sources"]
    assert [(b["store"], b["name"], b["bank"]["want_w"]) for b in shown["balconies"]] == [("", "Terrasse", 600), ("bk2", "Garage", 300)]
    assert [p.get("store") for p in shown["pv"]] == ["", "bk2"]
    # Nothing new to say: the house now takes nothing from the grid and both go on as they are.
    hass.states.async_set("sensor.grid", "0", W)
    hass.states.async_set("sensor.out1", "600", W)
    hass.states.async_set("sensor.out2", "300", W)
    await co.async_refresh()
    calls.clear()
    await co.async_bank_tick()
    assert calls == [] and [p._bank["want_w"] for p in co.plants] == [600, 300]


async def test_a_storage_left_to_itself_counts_as_given(hass: HomeAssistant) -> None:
    entry, calls = await _two_banks(hass)
    co = entry.runtime_data
    hass.states.async_set("sensor.out2", "300", W)
    hass.states.async_set("sensor.grid", "600", W)
    await co.async_refresh()
    await co.async_set_bank({"on": True})
    await co.async_bank_tick()
    assert calls[-1] == ("number.set1", 600) and all(e == "number.set1" for e, _ in calls)


async def test_a_further_plant_has_its_own_switch_note_and_store(hass: HomeAssistant) -> None:
    entry, calls = await _two_banks(hass)
    reg, devices = er.async_get(hass), dr.async_get(hass)
    ids = {e.unique_id: e for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    assert {f"{entry.entry_id}_bank_control", f"{entry.entry_id}_bk2_bank_control"} <= set(ids)
    assert devices.async_get(ids[f"{entry.entry_id}_bk2_bank_control"].device_id).name == "Home Energy Center Garage"
    await entry.runtime_data.plants[1].async_set_bank({"on": True, "day": True})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    first, second = entry.runtime_data.plants
    assert second.sched["bank_on"] and second.sched["bank_day"] and not first.sched["bank_on"]
    # The first one's choice outlasts a reload too.
    await first.async_set_bank({"day": True})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    first, second = entry.runtime_data.plants
    assert first.sched["bank_day"]
    # Removed from the settings: handed back first, its device goes.
    lost = await entry.runtime_data.async_release_replaced({k: v for k, v in entry.data.items() if k != "balconies"})
    assert lost == [] and hass.states.get("select.mode2").state == "smart" and not second.sched["bank_on"]
    hass.config_entries.async_update_entry(entry, data={k: v for k, v in entry.data.items() if k != "balconies"})
    await hass.async_block_till_done()
    assert not [d for d in dr.async_entries_for_config_entry(devices, entry.entry_id) if any("bk2" in i for _, i in d.identifiers)]


async def test_each_home_battery_is_locked_on_its_own(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "3000", W)
    hass.states.async_set("sensor.car", "7000", W)
    entry = await _setup(hass, ev_power="sensor.car", **_bat_states(hass, "1", 80), batteries=[{"id": "bat2", **_bat_states(hass, "2", 30)}])
    co = entry.runtime_data

    async def onoff(call) -> None:
        for e in ([call.data["entity_id"]] if isinstance(call.data["entity_id"], str) else call.data["entity_id"]):
            hass.states.async_set(e, call.service.removeprefix("turn_"))

    hass.services.async_register("homeassistant", "turn_on", onoff)
    hass.services.async_register("homeassistant", "turn_off", onoff)
    await co.async_set_house({"battery": True})
    assert (hass.states.get("switch.lock1").state, hass.states.get("switch.lock2").state) == ("on", "off")
    assert not co.payload()["house"]["batteries"]["bat2"]["on"]
    # From 50 % the first may help the car: it is freed, the second (30 %) locks once its automation is on.
    co.sched["bat_help"] = 50
    co._house_lock_until = 0
    await co.async_set_house({"battery": True, "bat": "bat2"})
    assert (hass.states.get("switch.lock1").state, hass.states.get("switch.lock2").state) == ("off", "on")
    assert set(co._house_records()) == {"lock:bat2"} and co.payload()["house"]["batteries"]["bat2"]["locked"]
    assert [b["store"] for b in co.payload()["sources"]["batteries"]] == ["", "bat2"]
    # Its settings are gone: the lock is handed back.
    co.batteries.pop()
    await co.async_house_tick()
    assert hass.states.get("switch.lock2").state == "off" and not co._house_records()


async def test_two_home_batteries_plan_their_part(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "500", W)
    entry = await _setup(hass, **_bat_states(hass, "1", 20), batteries=[{"id": "bat2", **_bat_states(hass, "2", 20), "battery_capacity": 15.0}])
    co = entry.runtime_data
    assert [co._bat_part(b) for b in co.batteries] == [0.25, 0.75]
    assert hass.states.get("sensor.home_energy_center_battery_level").state == "20.0"
    ahead = co.stores_ahead()
    assert ahead == {"bat2": {"soc": 20.0, "hold": set(), "charge": {}}}


async def test_the_websocket_names_the_storage(hass: HomeAssistant, hass_ws_client) -> None:
    entry, _ = await _two_banks(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "home_energy_center/bank", "store": "bk2", "day": True})
    assert (await ws.receive_json())["success"]
    assert entry.runtime_data.plants[1].sched["bank_day"] and not entry.runtime_data.sched["bank_day"]
    await ws.send_json_auto_id({"type": "home_energy_center/bank", "store": "bk9", "day": True})
    assert (await ws.receive_json())["error"]["code"] == "not_found"


def test_a_plant_left_empty_is_not_saved():
    out = clean({"balconies": [{"id": "bk2", "balcony_pv": "sensor.a"}, {"id": "bk3", "balcony_pv": ""}], "batteries": [{"id": "bat2"}]})
    assert out == {"balconies": [{"id": "bk2", "balcony_pv": "sensor.a"}]}
