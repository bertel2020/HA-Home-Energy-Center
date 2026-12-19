"""Plausibility findings."""

from custom_components.home_energy_center.check import plausibility
from custom_components.home_energy_center.model import Inputs, compute


def _run(inp: Inputs, readings=None, **kw):
    snap = compute(inp)
    args = dict(readings=readings or [], names={}, unavailable=[], stale=[], house_meter=inp.house_meter is not None)
    args.update(kw)
    return plausibility(snap, **args)


def _ids(found):
    return [f["id"] for f in found]


def test_consistent_setup_is_ok():
    found = _run(Inputs(grid=500, pv={"a": 1000}, house_meter=1505))
    assert _ids(found) == ["balance_ok"]
    assert found[0]["level"] == "ok" and found[0]["p"]["delta"] == -5


def test_mismatch_against_house_meter():
    found = _run(Inputs(grid=500, pv={"a": 1000}, house_meter=2500))
    assert _ids(found) == ["mismatch"]
    assert found[0]["p"] == {"delta": -1000, "house": 1500, "meter": 2500}


def test_same_reading_under_two_entities_is_flagged():
    inp = Inputs(grid=100, pv={"sensor.a": 3000, "sensor.b": 3010}, house_meter=None)
    readings = [("pv", "sensor.a", 3000.0), ("pv", "sensor.b", 3010.0)]
    found = _run(inp, readings, names={"sensor.a": "Kostal", "sensor.b": "Technik Kostal"})
    assert "double" in _ids(found)
    d = next(f for f in found if f["id"] == "double")
    assert d["p"]["a"] == "Kostal" and d["p"]["b"] == "Technik Kostal"


def test_double_needs_to_hold_before_it_is_flagged():
    inp = Inputs(grid=100, pv={"a": 160}, consumers={"b": 170}, house_meter=None)
    readings = [("pv", "a", 160.0), ("consumer", "b", 170.0)]
    since: dict = {}
    assert "double" not in _ids(_run(inp, readings, double_since=since, now=1000.0))
    assert "double" not in _ids(_run(inp, readings, double_since=since, now=1250.0))
    assert "double" not in _ids(_run(inp, readings, double_since=since, now=1500.0))
    assert "double" in _ids(_run(inp, readings, double_since=since, now=1750.0))
    # The PV curve moves on: the pair is forgotten and starts over.
    _run(Inputs(grid=100, pv={"a": 300}, consumers={"b": 170}), [("pv", "a", 300.0), ("consumer", "b", 170.0)], double_since=since, now=1800.0)
    assert since == {}
    assert "double" not in _ids(_run(inp, readings, double_since=since, now=1900.0))


def test_small_or_battery_readings_are_not_doubles():
    inp = Inputs(grid=100, pv={"a": 40, "b": 40}, battery=-500)
    readings = [("pv", "a", 40.0), ("pv", "b", 40.0), ("battery", "bat", -500.0), ("consumer", "c", 500.0)]
    assert "double" not in _ids(_run(inp, readings))


def test_car_mapped_as_consumer_too():
    inp = Inputs(grid=7000, ev=6900, consumers={"keba": 6900})
    readings = [("consumer", "keba", 6900.0), ("ev", "wallbox", 6900.0)]
    found = _run(inp, readings)
    assert "double" in _ids(found)
    assert next(f for f in found if f["id"] == "double")["p"]["roles"] == ["consumer", "ev"]


def test_wrong_sign_gives_negative_balance():
    # Export counted as import: house would be below zero.
    found = _run(Inputs(grid=-1500, pv={"a": 200}))
    assert "negative_house" in _ids(found)


def test_grid_off_is_an_error_first():
    found = _run(Inputs(grid=None, pv={"a": 100}), unavailable=["sensor.grid", "sensor.x"], names={"sensor.x": "X"})
    assert _ids(found)[0] == "grid_off" and found[0]["level"] == "error"
    assert found[0]["p"]["estimated"] is False
    assert "unavailable" in _ids(found)


def test_stale_entities_are_not_reported_twice():
    found = _run(Inputs(grid=None, house_meter=900), unavailable=["sensor.grid"], stale=["sensor.grid"], grid_id="sensor.grid")
    assert _ids(found) == ["grid_off"] and found[0]["p"]["estimated"] is True


def test_stale_house_meter_is_reported():
    found = _run(Inputs(grid=500), unavailable=["sensor.house"], stale=["sensor.house"], grid_id="sensor.grid",
                 names={"sensor.house": "Haus"})
    late = next(f for f in found if f["id"] == "stale")
    assert late["level"] == "warn" and late["p"]["names"] == ["Haus"]
    assert "unavailable" not in _ids(found)


def test_unit_and_limit_hints():
    found = _run(Inputs(grid=0, pv={"a": 80_000}, ev=30_000), ev_max_kw=11.0)
    assert {"pv_huge", "ev_over_max"} <= set(_ids(found))


def test_unmetered_rest_and_missing_statistics():
    one = [("consumer", "a", 200.0)]
    found = _run(Inputs(grid=2000, consumers={"a": 200}), one, missing_stats=["sensor.q"], names={"sensor.q": "Q"})
    rest = next(f for f in found if f["id"] == "rest_high")
    assert rest["p"]["share"] == 90 and rest["level"] == "info"
    assert next(f for f in found if f["id"] == "no_stats")["p"]["names"] == ["Q"]
    # Without any metered consumer the rest is simply everything: no hint.
    assert "rest_high" not in _ids(_run(Inputs(grid=2000)))
    # Without a live rest it falls back to yesterday.
    quiet = _run(Inputs(grid=100, consumers={"a": 0}), one, yesterday={"house_kwh": 10.0, "rest_kwh": 6.0})
    assert next(f for f in quiet if f["id"] == "rest_high")["p"]["day"] == "yesterday"


def test_no_house_meter_hint_only_when_grid_is_there():
    assert "no_house_meter" in _ids(_run(Inputs(grid=100)))
    assert "no_house_meter" not in _ids(_run(Inputs(grid=None)))


def test_full_storage_that_charges_points_at_a_swapped_sign():
    inp = Inputs(grid=2413, pv={"a": 2089, "b": 565}, bank=-565, bank_pv="b", bank_soc=100, house_meter=5044)
    snap = compute(inp)
    found = _run(inp, storages=[("Solarbank", 100.0, snap.bank_charge)])
    f = next(f for f in found if f["id"] == "storage_full_charging")
    assert f["p"] == {"name": "Solarbank", "w": 1130, "soc": 100}


def test_full_storage_at_rest_or_charging_below_full_is_fine():
    inp = Inputs(grid=500, pv={"a": 1000}, house_meter=None)
    assert "storage_full_charging" not in _ids(_run(inp, storages=[("Akku", 100.0, 0.0), ("Akku", 60.0, 2000.0), ("Akku", None, 2000.0)]))


def test_balance_findings_need_to_hold():
    inp = Inputs(grid=500, pv={"a": 1000}, house_meter=2500)
    since: dict = {}
    for t in range(0, 120, 16):
        assert "mismatch" not in _ids(_run(inp, sustained=since, now=float(t)))
    assert "mismatch" in _ids(_run(inp, sustained=since, now=128.0))
    ok = Inputs(grid=500, pv={"a": 1000}, house_meter=1505)
    found = _run(ok, sustained=since, now=140.0)
    assert _ids(found) == ["balance_ok"] and not since


def test_short_mismatch_spike_never_shows():
    bad, ok = Inputs(grid=500, pv={"a": 1000}, house_meter=2500), Inputs(grid=500, pv={"a": 1000}, house_meter=1505)
    since: dict = {}
    for i in range(20):
        found = _run(bad if i % 4 == 0 else ok, sustained=since, now=i * 16.0)
        assert "mismatch" not in _ids(found)
