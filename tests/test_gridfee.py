"""Grid fees by the time of day (§14a EnWG, module 3)."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from custom_components.home_energy_center.gridfee import GridFee, problem
from custom_components.home_energy_center.history import add_quarters, price_function
from custom_components.home_energy_center.rates import Tariffs

TZ = ZoneInfo("Europe/Berlin")
FEE = {"st": 10.0, "ht": 15.0, "nt": 2.0, "vat": 19, "from": "2026-04-01", "quarters": [1, 2, 4],
       "windows": [{"level": "nt", "from": "22:00", "to": "06:00"}, {"level": "ht", "from": "17:00", "to": "20:15"}]}


def at(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=TZ)


def test_the_difference_to_the_standard_fee_by_the_time_of_day():
    fee = GridFee({"grid_fee": FEE}, TZ)
    assert fee.level(at(12, 1, 18)) == "ht" and fee.shift(at(12, 1, 18)) == pytest.approx(0.0595)
    assert fee.level(at(12, 1, 23)) == "nt" and fee.shift(at(12, 1, 3)) == pytest.approx(-0.0952)  # past midnight
    assert fee.level(at(12, 1, 6)) == "st" and fee.shift(at(12, 1, 12)) == 0.0
    assert fee.level(at(12, 1, 20, 15)) == "st" and fee.level(at(12, 1, 20, 0)) == "ht"
    # The hour of 20:00 is a quarter HT, three quarters standard.
    assert fee.hour_shift(at(12, 1, 20)) == pytest.approx(0.0595 / 4)
    assert fee.level(at(8, 1, 18)) is None  # the third quarter has none
    assert fee.level(at(3, 30, 18)) is None  # before its day
    assert fee.varies(at(12, 1, 0)) and not fee.varies(at(8, 1, 0))
    assert not GridFee({}, TZ).on and GridFee({}, TZ).shift(at(12, 1, 18)) == 0.0


@pytest.mark.parametrize(("windows", "error"), [
    ([{"level": "ht", "from": "17:00", "to": "20:00"}, {"level": "nt", "from": "19:00", "to": "22:00"}], "grid_fee_overlap"),
    ([{"level": "nt", "from": "22:00", "to": "06:00"}, {"level": "nt", "from": "05:00", "to": "07:00"}], "grid_fee_overlap"),
    ([{"level": "ht", "from": "17:00", "to": "17:00"}], "grid_fee_windows"),
    ([{"level": "ht", "from": "25:00", "to": "17:00"}], "grid_fee_windows"),
    ([{"level": "nt", "from": "00:00", "to": "24:00"}], None),
])
def test_windows_must_not_overlap(windows, error):
    assert problem({"grid_fee": {**FEE, "windows": windows}}) == error


def test_a_level_in_use_needs_its_fee():
    assert problem({"grid_fee": {**FEE, "ht": None}}) == "grid_fee_values"
    assert problem({"grid_fee": {"st": 10.0, "windows": [{"level": "nt", "from": "00:00", "to": "06:00"}], "nt": 3.0}}) is None


def test_the_hourly_price_and_its_quarters_hold_the_grid_fee():
    coordinator = SimpleNamespace(conf={"price": 30}, newest_price=lambda: 0.30, price_factor=lambda: None,
                                  tariffs=Tariffs({}, TZ), grid_fee=GridFee({"grid_fee": FEE}, TZ))
    price_at = price_function(coordinator, {})
    assert price_at(at(12, 1, 18)) == pytest.approx(0.3595)
    assert price_at(at(12, 1, 12)) == pytest.approx(0.30)
    assert not price_at.flat
    result = {"hours": [{"t": at(12, 1, 20).isoformat(), "kind": "forecast", "price": price_at(at(12, 1, 20))},
                        {"t": at(12, 1, 12).isoformat(), "kind": "forecast", "price": 0.30}]}
    add_quarters(result, {}, None, coordinator.grid_fee)
    assert result["hours"][0]["quarters"] == pytest.approx([0.3595, 0.30, 0.30, 0.30])
    assert "quarters" not in result["hours"][1]  # the same all hour


async def test_the_settings_take_module_3_and_the_price_of_now_holds_it(hass, hass_ws_client, freezer) -> None:
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.home_energy_center.const import DOMAIN

    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.states.async_set("sensor.grid", "1000", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)  # before the clock moves, or the login has expired
    freezer.move_to(at(12, 1, 18, 5))

    async def save(fee):
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {
            "grid_power": "sensor.grid", "price": 30, "grid_fee": fee}})
        result = (await client.receive_json())["result"]
        await hass.async_block_till_done()
        return result

    bad = {**FEE, "windows": [{"level": "ht", "from": "17:00", "to": "20:00"}, {"level": "nt", "from": "19:00", "to": "06:00"}]}
    assert (await save(bad))["errors"] == {"grid_fee": "grid_fee_overlap"}
    assert (await save({**FEE, "windows": [{"level": "xx", "from": "17:00", "to": "20:00"}]}))["errors"] == {"grid_fee": "invalid"}
    assert (await save(FEE))["ok"]
    assert entry.runtime_data.price_eur_kwh() == pytest.approx(0.3595)
    assert dt_util.now().hour == 18
