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
