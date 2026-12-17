"""Balance logic, tested with the real readings from the mockup snapshot."""

import pytest

from custom_components.home_energy_center.model import Inputs, compute, cost_rate, to_watts


def test_units_and_sign():
    assert to_watts(1.95, "kW") == pytest.approx(1950)
    assert to_watts(69, "W", invert=True) == -69
    assert to_watts(5, "Wh") is None
    assert to_watts(None, "W") is None


def test_winter_snapshot_matches_mockup():
    # Grid 1950 W import, roof 714 W, balcony 69 W straight into its own battery.
    snap = compute(Inputs(grid=1950, pv={"roof": 714, "bkw": 69}, battery=-69,
                          consumers={"heat": 1327, "bath": 1109.6, "office": 117.5}, house_meter=2653))
    assert snap.house == pytest.approx(2664)
    assert snap.pv_to_battery == pytest.approx(69)
    assert snap.mix.sun == pytest.approx(714 / 2664)
    assert snap.self_sufficiency == pytest.approx(0.268, abs=1e-3)
    assert snap.rest == pytest.approx(2664 - 2554.1)
    assert snap.plausibility_delta == pytest.approx(11)
    assert snap.warnings == []


def test_export_and_battery_charge_from_pv():
    snap = compute(Inputs(grid=-1070, pv={"roof": 4600, "bkw": 780}, battery=-600, ev=2800))
    assert snap.grid_export == 1070
    assert snap.house == pytest.approx(5380 - 1070 - 600)
    assert snap.mix.grid == 0
    assert snap.self_sufficiency == pytest.approx(1)


def test_battery_charged_from_grid_counts_as_grid():
    snap = compute(Inputs(grid=1000, pv={}, battery=-400))
    assert snap.grid_to_battery == 400
    assert snap.house == 600
    assert snap.mix.grid == 1


def test_grid_offline_falls_back_to_house_meter():
    snap = compute(Inputs(grid=None, pv={"roof": 714}, battery=0, house_meter=2653))
    assert snap.estimated
    assert "grid_unavailable" in snap.warnings
    assert snap.grid_import == pytest.approx(2653 - 714)


def test_grid_offline_without_fallback_has_no_house():
    snap = compute(Inputs(grid=None, pv={"roof": 714}))
    assert snap.house is None and snap.mix is None


def test_balance_mismatch_is_flagged():
    snap = compute(Inputs(grid=1000, pv={}, house_meter=1500))
    assert "balance_mismatch" in snap.warnings


def test_small_house_meter_difference_is_not_flagged():
    snap = compute(Inputs(grid=1000, pv={}, house_meter=1052))
    assert "balance_mismatch" not in snap.warnings


def test_cost_rate():
    snap = compute(Inputs(grid=1950, pv={}))
    assert cost_rate(snap, 0.284, 0.1454) == pytest.approx(0.5538)
    snap = compute(Inputs(grid=-1000, pv={"roof": 3000}))
    assert cost_rate(snap, 0.284, 0.1454) == pytest.approx(-0.1454)


def test_battery_exporting_to_grid_is_not_counted_as_house():
    snap = compute(Inputs(grid=-2000, pv={"roof": 1000}, battery=3000))
    assert snap.house == pytest.approx(2000)
    assert snap.mix.battery == pytest.approx(1)
    assert snap.self_sufficiency == pytest.approx(1)


def test_charge_larger_than_supply_is_clamped():
    snap = compute(Inputs(grid=100, pv={"roof": 50}, battery=-400))
    assert snap.grid_to_battery <= snap.grid_import
    assert snap.house == 0
    assert snap.mix is None


def test_flow_parts_add_up_for_the_map():
    """Every line on the map comes from these parts; they must balance exactly."""
    s = compute(Inputs(grid=-300.0, pv={"a": 1000.0}, battery=500.0))
    assert s.pv_to_grid == 300.0
    assert s.battery_to_grid == 0.0
    assert s.battery_to_house == 500.0
    assert s.pv_to_house + s.battery_to_house + s.grid_to_house == s.house
    night = compute(Inputs(grid=-300.0, pv={"a": 0.0}, battery=900.0))
    assert night.battery_to_grid == 300.0
    assert night.battery_to_house == 600.0 == night.house


def test_plug_state_reads_binary_sensors_iec_letters_and_words():
    from custom_components.home_energy_center.model import plug_state

    assert plug_state("on", "binary_sensor") is True and plug_state("off", "binary_sensor") is False
    assert [plug_state(s) for s in ("A", "B", "C", "d", "C2", "E", "F")] == [False, True, True, True, True, None, None]
    assert plug_state("Charging") is True and plug_state("SuspendedEV") is True and plug_state("Available") is False
    assert plug_state("not connected") is False and plug_state("verbunden") is True
    # "ready" says nothing about the plug, nor does an empty state.
    assert plug_state("ready") is None and plug_state("") is None and plug_state("an") is None


def test_on_off_reads_switch_like_states():
    from custom_components.home_energy_center.model import on_off

    assert [on_off(s) for s in ("on", "True", "1", "1.0", "enabled")] == [True] * 5
    assert [on_off(s) for s in ("off", "false", "0", "disabled", "gesperrt")] == [False] * 5
    assert on_off("maybe") is None and on_off("") is None


@pytest.mark.parametrize(("ac", "charge", "discharge", "dc"), [
    (0, 837, 0, 837),    # the modules only charge
    (300, 537, 0, 537),  # part goes on to the house
    (837, 0, 0, 0),      # all of it goes on
    (1000, 0, 163, 0),   # the cells add to it
])
def test_own_modules_of_the_battery(ac, charge, discharge, dc):
    # An Anker Solarbank: the battery reading is what it gives the house, its modules sit behind it.
    snap = compute(Inputs(grid=-1753, pv={"roof": 3221, "bank": 837}, bank_pv="bank", bank=ac))
    assert snap.house == pytest.approx(3221 - 1753 + ac)
    assert (snap.battery_charge, snap.battery_discharge, snap.bank_dc) == (charge, discharge, dc)
    assert snap.pv_total == 4058
    assert snap.pv_to_battery == charge and snap.grid_to_battery == 0


def test_one_grid_counter_gives_the_other_direction() -> None:
    """An hour with 1 kWh bought and 1 kWh sold averages to zero; either counter alone tells both."""
    for known in ({"grid_import": 1000.0}, {"grid_export": 1000.0}):
        snap = compute(Inputs(grid=0.0, pv={"a": 1000.0}, **known))
        assert (snap.grid_import, snap.grid_export, snap.house) == (1000.0, 1000.0, 1000.0)


def test_one_grid_counter_invents_nothing() -> None:
    """A coarse counter or the catch-up after a gap cannot have fed in more than there was."""
    lump = compute(Inputs(grid=300.0, pv={}, grid_import=1000.0))
    assert (lump.grid_import, lump.grid_export) == (1000.0, 0.0)
    lump = compute(Inputs(grid=300.0, pv={}, grid_export=1000.0))
    assert (lump.grid_import, lump.grid_export) == (300.0, 1000.0)
    none_yet = compute(Inputs(grid=300.0, pv={}, grid_import=0.0))
    assert none_yet.grid_export == 0.0


def test_home_battery_and_balcony_storage_together():
    # The home battery gives 500 W while the balcony storage charges 300 W from its own modules.
    snap = compute(Inputs(grid=100, pv={"roof": 1000, "bank": 300}, battery=500, bank=0, bank_pv="bank"))
    assert (snap.battery_charge, snap.battery_discharge) == (300, 500)
    assert (snap.bank_charge, snap.bank_discharge, snap.bank_dc) == (300, 0, 300)
    assert snap.house == 1600
    assert snap.pv_to_house + snap.battery_to_house + snap.grid_to_house == snap.house


def test_one_battery_charging_the_other_is_not_house_load():
    snap = compute(Inputs(grid=0, pv={}, battery=-200, bank=500))
    assert snap.house == 300 == snap.battery_to_house


def test_stored_balcony_power_is_not_fed_in():
    snap = compute(Inputs(grid=-600, pv={"roof": 0, "bank": 500}, battery=900, bank=0, bank_pv="bank"))
    assert (snap.pv_to_grid, snap.battery_to_grid, snap.house) == (0, 600, 300)


# ---------------------------------------------------------------- storage counters (P1)

import random  # noqa: E402

from custom_components.home_energy_center.model import (  # noqa: E402
    MISMATCH_ABS_W, MISMATCH_REL, PLAUSIBLE_ABS_W, PLAUSIBLE_REL, Mix, Snapshot, _clean,
)

FLOWS = ("grid_import", "grid_export", "pv_total", "pv_to_house", "pv_to_battery", "grid_to_battery", "battery_charge",
         "battery_discharge", "house", "ev", "consumers_measured", "rest", "pv_to_grid", "battery_to_grid", "battery_to_house",
         "grid_to_house", "bank_charge", "bank_discharge", "bank_dc", "battery_in", "battery_out")


def _reference_compute(inputs: Inputs) -> Snapshot:
    """``compute`` as it was before the storage counters (commit e9bc88c), frozen to compare against."""
    warnings: list[str] = []
    pv_total = sum(_clean(v) for v in inputs.pv.values())
    if any(v is None for v in inputs.pv.values()):
        warnings.append("pv_unavailable")
    own = _clean(inputs.pv.get(inputs.bank_pv)) if inputs.bank_pv else 0.0
    ac = inputs.bank or 0.0
    home, bank = inputs.battery or 0.0, ac - own
    bank_dc = max(0.0, own - max(0.0, ac))
    bank_charge, bank_discharge = max(0.0, -bank), max(0.0, bank)
    battery = home + bank
    charge = max(0.0, -home) + bank_charge
    discharge = max(0.0, home) + bank_discharge
    ev = _clean(inputs.ev)
    consumers_measured = sum(_clean(v) for v in inputs.consumers.values())

    estimated = False
    grid = inputs.grid
    if grid is None and inputs.grid_import is not None and inputs.grid_export is not None:
        grid = inputs.grid_import - inputs.grid_export
    if grid is None:
        warnings.append("grid_unavailable")
        if inputs.house_meter is None:
            return Snapshot(
                grid_import=None, grid_export=None, pv_total=pv_total, pv_to_house=0.0,
                pv_to_battery=0.0, grid_to_battery=0.0, battery_charge=charge,
                battery_discharge=discharge, house=None, ev=ev,
                consumers_measured=consumers_measured, rest=None, mix=None,
                self_sufficiency=None, estimated=True, plausibility_delta=None,
                warnings=warnings, bank_charge=bank_charge, bank_discharge=bank_discharge, bank_dc=bank_dc,
            )
        grid = inputs.house_meter - pv_total - battery
        estimated = True

    grid_import = max(0.0, grid)
    grid_export = max(0.0, -grid)
    if not estimated:
        bought, sold = inputs.grid_import, inputs.grid_export
        if bought is not None and sold is not None:
            grid_import, grid_export = bought, sold
        elif bought is not None or sold is not None:
            spare = (pv_total + discharge) * 1.05 + PLAUSIBLE_ABS_W
            if bought is not None:
                grid_import = bought
                if 0.0 <= bought - grid <= spare:
                    grid_export = bought - grid
            else:
                grid_export = sold
                if sold <= spare:
                    grid_import = max(0.0, grid + sold)

    house = max(0.0, grid_import - grid_export + pv_total + battery)
    pv_to_grid = min(pv_total - bank_dc, grid_export)
    battery_to_grid = min(discharge, grid_export - pv_to_grid)
    discharge_to_house = discharge - battery_to_grid
    pv_available = pv_total - pv_to_grid
    pv_to_battery = min(charge, pv_available)
    grid_to_battery = min(grid_import, charge - pv_to_battery)
    discharge_to_house -= min(discharge_to_house, charge - pv_to_battery - grid_to_battery)
    pv_to_house = pv_available - pv_to_battery
    grid_to_house = grid_import - grid_to_battery

    mix: Mix | None = None
    self_sufficiency: float | None = None
    parts = pv_to_house + discharge_to_house + grid_to_house
    if house > 0 and parts > 0:
        mix = Mix(sun=pv_to_house / parts, battery=discharge_to_house / parts, grid=grid_to_house / parts)
        self_sufficiency = mix.sun + mix.battery

    rest = max(0.0, house - consumers_measured - ev)
    if consumers_measured + ev > house * (1 + PLAUSIBLE_REL) + PLAUSIBLE_ABS_W:
        warnings.append("consumers_exceed_house")

    delta: float | None = None
    if inputs.house_meter is not None and not estimated:
        delta = house - inputs.house_meter
        if abs(delta) > max(MISMATCH_ABS_W, MISMATCH_REL * max(house, 1.0)):
            warnings.append("balance_mismatch")

    return Snapshot(
        grid_import=grid_import, grid_export=grid_export, pv_total=pv_total,
        pv_to_house=pv_to_house, pv_to_battery=pv_to_battery,
        grid_to_battery=grid_to_battery, battery_charge=charge,
        battery_discharge=discharge, house=house, ev=ev,
        consumers_measured=consumers_measured, rest=rest, mix=mix,
        self_sufficiency=self_sufficiency, estimated=estimated,
        plausibility_delta=delta, warnings=warnings,
        bank_charge=bank_charge, bank_discharge=bank_discharge, bank_dc=bank_dc,
        pv_to_grid=pv_to_grid, battery_to_grid=battery_to_grid,
        battery_to_house=discharge_to_house, grid_to_house=grid_to_house,
    )


def _random_inputs(rnd: random.Random) -> Inputs:
    w = lambda lo, hi, none=0.2: None if rnd.random() < none else round(rnd.uniform(lo, hi), rnd.choice((0, 1, 3)))  # noqa: E731
    pv = {f"pv{i}": w(0, 6000) for i in range(rnd.randint(0, 3))}
    bank_pv = None
    if rnd.random() < 0.4:
        bank_pv = "bank"
        pv["bank"] = w(-5, 900)
    meters = rnd.random()
    return Inputs(
        grid=w(-6000, 6000, 0.25), pv=pv, battery=w(-3000, 3000, 0.4), battery_soc=w(0, 100),
        ev=w(-10, 11000, 0.5), consumers={f"c{i}": w(-5, 2500) for i in range(rnd.randint(0, 3))},
        house_meter=w(0, 8000, 0.6),
        grid_import=w(0, 6000) if meters < 0.5 else None,
        grid_export=w(0, 6000) if 0.25 < meters < 0.75 else None,
        bank=w(-900, 900, 0.3) if bank_pv or rnd.random() < 0.2 else None, bank_pv=bank_pv,
    )


def _check(snap) -> None:
    """What holds in every hour: no negative flow, and the parts of the house add up to it."""
    for k in FLOWS:
        v = getattr(snap, k)
        assert v is None or v >= -1e-9, (k, v)
    if snap.mix is not None:
        assert snap.pv_to_house + snap.battery_to_house + snap.grid_to_house == pytest.approx(snap.house)


def test_without_counters_nothing_changes() -> None:
    """2000 random hours without storage counters: the same as before them, field by field."""
    rnd = random.Random(20261217)
    for _ in range(2000):
        inp = _random_inputs(rnd)
        new, old = compute(inp), _reference_compute(inp)
        assert (new.battery_in, new.battery_out) == (new.battery_charge, new.battery_discharge)
        skip = lambda d: {k: v for k, v in d.items() if k not in ("battery_in", "battery_out")}  # noqa: E731
        assert skip(new.as_dict()) == skip(old.as_dict()), inp
        if new.house is not None:
            for k in ("pv_to_house", "pv_to_battery", "grid_to_battery", "pv_to_grid", "battery_to_grid", "battery_to_house", "grid_to_house"):
                assert getattr(new, k) >= -1e-6, (k, inp)


def test_battery_counters_give_gross_sums_and_the_net_balance() -> None:
    # T1: 300 in and 500 out in the same hour: 200 net into the house.
    snap = compute(Inputs(grid=None, pv={"roof": 400}, battery=200, grid_import=100, grid_export=0,
                          battery_charge=300, battery_discharge=500))
    assert snap.house == 700
    assert (snap.battery_charge, snap.battery_discharge) == (0, 200)
    assert (snap.battery_in, snap.battery_out) == (300, 500)
    assert (snap.pv_to_house, snap.battery_to_house, snap.grid_to_house) == (400, 200, 100)
    assert snap.warnings == []
    _check(snap)


def test_counters_do_not_wash_grid_energy_through_the_battery() -> None:
    # T2: no sun, 300 in and 500 out: the grid does not charge it, the house gets its net 200.
    snap = compute(Inputs(grid=None, pv={}, grid_import=200, grid_export=0, battery_charge=300, battery_discharge=500))
    assert snap.house == 400
    assert (snap.grid_to_house, snap.grid_to_battery, snap.battery_to_house) == (200, 0, 200)
    assert (snap.battery_in, snap.battery_out) == (300, 500)
    _check(snap)


def test_one_counter_alone_changes_nothing() -> None:
    # T3
    plain = Inputs(grid=500, pv={"roof": 100}, battery=-300)
    one = Inputs(grid=500, pv={"roof": 100}, battery=-300, battery_charge=500)
    assert compute(one).as_dict() == compute(plain).as_dict()
    other = Inputs(grid=500, pv={"roof": 100}, battery=-300, battery_discharge=500, bank_charge=100)
    assert compute(other).as_dict() == compute(plain).as_dict()


def test_balcony_counters_on_the_cell_side_keep_the_ac_net() -> None:
    # T4: its modules make 600, it gives the house nothing; the counter saw 560 go into the cells.
    base = dict(grid=300, pv={"bank": 600}, bank=0, bank_pv="bank")
    plain, counted = compute(Inputs(**base)), compute(Inputs(**base, bank_charge=560, bank_discharge=0))
    assert counted.house == plain.house == 300
    assert counted.bank_dc == plain.bank_dc == 600
    assert (counted.battery_in, counted.battery_out) == (560, 0)
    assert (plain.battery_in, plain.battery_out) == (600, 0)
    _check(counted)


def test_balcony_counters_on_the_ac_side_do_not_change_the_balance() -> None:
    # T5
    base = dict(grid=100, pv={"bank": 600}, bank=400, bank_pv="bank")
    plain, counted = compute(Inputs(**base)), compute(Inputs(**base, bank_charge=0, bank_discharge=400))
    assert counted.house == plain.house
    assert counted.battery_charge == plain.battery_charge and counted.bank_dc == plain.bank_dc
    assert (counted.battery_in, counted.battery_out) == (0, 400)
    _check(counted)


def test_balcony_counters_stand_in_for_a_missing_ac_exchange() -> None:
    # T6: ac = 0 - 200 + 600 = 400 into the house.
    snap = compute(Inputs(grid=None, pv={"roof": 1000, "bank": 600}, bank=None, bank_pv="bank", grid_import=50, grid_export=300,
                          bank_charge=200, bank_discharge=0))
    assert snap.house == 50 - 300 + 1000 + 400
    assert (snap.bank_charge, snap.bank_dc) == (200, 200)
    assert (snap.battery_in, snap.battery_out) == (200, 0)
    _check(snap)
    # Without its counters the storage is unknown: taken as standing still, as before.
    assert compute(Inputs(grid=None, pv={"roof": 1000, "bank": 600}, bank=None, bank_pv="bank", grid_import=50, grid_export=300)).house == 50 - 300 + 1000


def test_a_coarse_counter_falls_back_to_the_power() -> None:
    # T7: a 1.4 kWh step in one hour would make the house give 400 W; the power says 700 W charge.
    snap = compute(Inputs(grid=None, pv={"roof": 1000}, battery=-700, grid_import=0, grid_export=0,
                          battery_charge=1400, battery_discharge=0))
    assert "storage_meter_mismatch" in snap.warnings
    assert snap.house == 300
    assert (snap.battery_charge, snap.battery_in, snap.battery_out) == (700, 700, 0)
    _check(snap)
    # Where the power cannot explain it either, the counters stay.
    both = compute(Inputs(grid=None, pv={"roof": 1000}, battery=-1400, grid_import=0, grid_export=0, battery_charge=1400, battery_discharge=0))
    assert "storage_meter_mismatch" not in both.warnings and both.battery_in == 1400


def test_counters_without_a_grid_still_give_the_gross_sums() -> None:
    # T8
    snap = compute(Inputs(grid=None, pv={"roof": 100}, battery=50, battery_charge=300, battery_discharge=350))
    assert snap.house is None
    assert (snap.battery_in, snap.battery_out) == (300, 350)
    assert (snap.battery_charge, snap.battery_discharge) == (0, 50)


def test_counters_keep_the_other_checks() -> None:
    base = dict(grid=None, pv={"roof": 400}, battery=200, grid_import=100, grid_export=0, battery_charge=300, battery_discharge=500)
    # T9
    assert "consumers_exceed_house" in compute(Inputs(**base, consumers={"c": 900})).warnings
    # T10
    near = compute(Inputs(**base, house_meter=650))
    assert near.plausibility_delta == 50 and "balance_mismatch" not in near.warnings
    far = compute(Inputs(**base, house_meter=400))
    assert far.plausibility_delta == 300 and "balance_mismatch" in far.warnings


def test_one_grid_counter_reckons_with_the_net_discharge() -> None:
    # T11: 800 out and 300 in is 500 net; with 800 the import counter could make 600 W of export up.
    snap = compute(Inputs(grid=-100, pv={}, grid_import=500, battery_charge=300, battery_discharge=800))
    assert snap.grid_export == 100  # the sign of the mean stays, as without counters
    assert snap.battery_to_grid == 100 and snap.battery_out == 800
    _check(snap)


def test_random_hours_with_counters_hold_together() -> None:
    """Random readings need not agree with each other, so only what holds anyway: no negative flow, and
    the gross sums are the counters where they are used."""
    rnd = random.Random(1217)
    for _ in range(2000):
        inp = _random_inputs(rnd)
        if rnd.random() < 0.7:
            inp.battery_charge, inp.battery_discharge = rnd.uniform(0, 3000), rnd.uniform(0, 3000)
        if rnd.random() < 0.5:
            inp.bank_charge, inp.bank_discharge = rnd.uniform(0, 900), rnd.uniform(0, 900)
        snap = compute(inp)
        for k in FLOWS:
            v = getattr(snap, k)
            assert v is None or v >= -1e-6, (k, v, inp)
        if "storage_meter_mismatch" not in snap.warnings and inp.battery_charge is not None and inp.bank_charge is not None:
            assert snap.battery_in == pytest.approx(inp.battery_charge + inp.bank_charge)
            assert snap.battery_out == pytest.approx(inp.battery_discharge + inp.bank_discharge)
