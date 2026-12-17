"""Role mapping proposed from the Energy dashboard."""

from custom_components.home_energy_center.suggest import suggest

POWER = {"sensor.grid_w", "sensor.pv_w", "sensor.kostal_w", "sensor.bat_w", "sensor.wp_w", "sensor.dw_w"}
DEVICE_POWER = {"sensor.kostal_kwh": "sensor.kostal_w", "sensor.bat_out_kwh": "sensor.bat_w", "sensor.wp_kwh": "sensor.wp_w",
                "sensor.dw_kwh": "sensor.dw_w", "sensor.dup_kwh": "sensor.pv_w"}


def _run(prefs):
    return suggest(prefs, is_power=POWER.__contains__, power_of=DEVICE_POWER.get,
                   soc_of=lambda e: "sensor.bat_soc" if e == "sensor.bat_w" else None,
                   is_price=lambda e: e == "sensor.epex", is_meter=lambda e: e.endswith("_kwh"))


def test_suggest_uses_power_sensors_and_device_siblings():
    prefs = {
        "energy_sources": [
            {"type": "grid", "stat_energy_from": "sensor.grid_kwh", "power_config": {"stat_rate": "sensor.grid_w", "stat_rate_inverted": True},
             "stat_rate": "sensor.grid_w", "entity_energy_price": "input_number.price_no_unit", "number_energy_price": 0.3,
             "number_energy_price_export": 0.1454},
            {"type": "solar", "stat_energy_from": "sensor.kostal_kwh"},  # no power stored: same device
            {"type": "solar", "stat_energy_from": "sensor.sb_kwh", "stat_rate": "sensor.pv_w"},
            {"type": "battery", "stat_energy_from": "sensor.bat_out_kwh", "stat_energy_to": "sensor.bat_in_kwh"},
            {"type": "water", "stat_energy_from": "sensor.water", "stat_rate": "sensor.water_rate"},
        ],
        "device_consumption": [
            {"stat_consumption": "sensor.wp_kwh"},
            {"stat_consumption": "sensor.dw_kwh", "included_in_stat": "sensor.wp_kwh"},  # inside the heat pump: skip
            {"stat_consumption": "sensor.dup_kwh"},  # already the PV power: skip
            {"stat_consumption": "sensor.unknown_kwh"},
        ],
    }
    assert _run(prefs) == {
        "grid_power": "sensor.grid_w", "grid_invert": True, "grid_import_energy": "sensor.grid_kwh", "price": 30.0, "feed_in": 14.54,
        "pv_power": ["sensor.kostal_w", "sensor.pv_w"],
        "battery_power": "sensor.bat_w", "battery_soc": "sensor.bat_soc",
        "battery_discharge_energy": "sensor.bat_out_kwh", "battery_charge_energy": "sensor.bat_in_kwh",
        "consumers": ["sensor.wp_w"], "consumer_meters": {"sensor.wp_w": "sensor.wp_kwh"},
    }


def test_suggest_price_sensor_and_empty_prefs():
    assert _run(None) == {}
    assert _run({"energy_sources": [{"type": "grid", "entity_energy_price": "sensor.epex"}]}) == {"price_entity": "sensor.epex"}


def test_suggest_grid_counters_only_with_a_single_register():
    one = {"energy_sources": [{"type": "grid", "stat_energy_from": "sensor.in_kwh", "stat_energy_to": "sensor.out_kwh"}]}
    assert _run(one) == {"grid_import_energy": "sensor.in_kwh", "grid_export_energy": "sensor.out_kwh"}
    two = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.ht_kwh"}, {"stat_energy_from": "sensor.nt_kwh"}]}]}
    assert _run(two) == {}


def test_suggest_battery_counters_only_for_one_battery_and_real_counters():
    one = {"energy_sources": [{"type": "battery", "stat_energy_from": "sensor.out_kwh", "stat_energy_to": "sensor.in_kwh"}]}
    assert _run(one) == {"battery_discharge_energy": "sensor.out_kwh", "battery_charge_energy": "sensor.in_kwh"}
    no_counter = {"energy_sources": [{"type": "battery", "stat_energy_from": "sensor.out_w", "stat_energy_to": "sensor.in_kwh"}]}
    # Only as a pair: one counter alone is not proposed.
    assert _run(no_counter) == {}
    only_in = {"energy_sources": [{"type": "battery", "stat_energy_to": "sensor.in_kwh"}]}
    assert _run(only_in) == {}
    two = {"energy_sources": [{"type": "battery", "stat_energy_from": "sensor.a_kwh", "stat_energy_to": "sensor.b_kwh"},
                              {"type": "battery", "stat_energy_from": "sensor.c_kwh", "stat_energy_to": "sensor.d_kwh"}]}
    assert _run(two) == {}
