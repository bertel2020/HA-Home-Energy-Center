"""Earlier tariffs: which price applies on which day, and where it ends up."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.balance import build_balance
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import price_function
from custom_components.home_energy_center.rates import Tariffs, problem

TZ = ZoneInfo("Europe/Berlin")
PAST = {"tariff_from": "2026-12-01", "tariffs": [
    {"from": "2026-07-01", "price": 35, "feed_in": 8, "base_fee": 10}, {"price": 40}]}
W = {"unit_of_measurement": "W", "device_class": "power"}


def _at(month: int, day: int, hour: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, tzinfo=TZ).astimezone(dt_util.UTC)


def test_each_day_has_its_tariff() -> None:
    t = Tariffs(PAST, TZ)
    assert t.rate("price", _at(1, 1, year=2020)) == 0.4  # the oldest goes back to the beginning
    assert t.rate("price", _at(6, 30, 23)) == 0.4
    assert t.rate("price", _at(7, 1, 0)) == 0.35  # at local midnight
    assert t.rate("price", _at(11, 30, 23)) == 0.35
    assert t.rate("price", _at(12, 1, 0)) is None  # the newest: as set
    assert t.rate("feed_in", _at(6, 1)) is None  # left open
    assert t.rate("base_fee", _at(8, 1)) == 10
    assert t.at("price", 0.3)(_at(12, 5)) == 0.3 and t.at("price", 0.3)(_at(8, 5)) == 0.35
    assert t.has("feed_in") and not Tariffs({}, TZ).has("price")
    assert Tariffs({}, TZ).rate("price", _at(1, 1)) is None


@pytest.mark.parametrize(("conf", "bad"), [
    ({}, False), (PAST, False), ({"tariff_from": "2026-12-01"}, False),
    ({"tariffs": [{"price": 3}]}, True),  # since when does the newest apply?
    ({"tariff_from": "2026-12-01", "tariffs": [{"price": 3}, {"price": 4}]}, True),
    ({"tariff_from": "2026-12-01", "tariffs": [{"from": "2026-12-01"}]}, True),
    ({"tariff_from": "2026-12-01", "tariffs": [{"from": "2027-01-01"}]}, True),
])
def test_dates_that_leave_it_open(conf, bad) -> None:
    assert problem(conf) is bad


def test_the_balance_prices_each_month_with_its_tariff() -> None:
    now = datetime(2026, 12, 3, 0, 10, tzinfo=TZ)
    start = _at(11, 1, 0)
    hours = [start + timedelta(hours=i) for i in range(32 * 24)]
    noon = lambda t: t.astimezone(TZ).hour == 12  # noqa: E731
    means = {"g": {t: -1000.0 if noon(t) else 1000.0 for t in hours}, "pv": {t: 2000.0 if noon(t) else 0.0 for t in hours}}
    t = Tariffs(PAST, TZ)
    b = build_balance({"grid_power": "g", "pv_power": ["pv"], "base_fee": 20, **PAST}, means, now, TZ,
                      t.at("price", 0.30), t.at("feed_in", 0.05), lambda t: 0.20)
    nov, dec = b["last_month"], b["month"]
    assert nov["import_cost_eur"] == 241.5 and nov["feed_in_eur"] == 2.4  # 690 kWh at 35 ct, 30 kWh at 8 ct
    assert dec["import_cost_eur"] == 13.8 and dec["feed_in_eur"] == 0.1  # 46 kWh at 30 ct, 2 kWh at 5 ct
    assert b["year"]["import_cost_eur"] == 255.3 and b["year"]["feed_in_eur"] == 2.5
    assert nov["dynamic"]["fixed_eur"] == pytest.approx(241.5 + 10 * 720 / 730, abs=0.006)
    assert dec["dynamic"]["fixed_eur"] == pytest.approx(13.8 + 20 * 48 / 730, abs=0.006)


async def test_settings_and_the_price_of_now(hass: HomeAssistant, hass_ws_client) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.states.async_set("sensor.grid", "1000", W)
    hass.states.async_set("input_number.p", "0.3", {"unit_of_measurement": "EUR/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(**more):
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {
            "grid_power": "sensor.grid", "price_entity": "input_number.p", "feed_in": 5, **more}})
        result = (await client.receive_json())["result"]
        await hass.async_block_till_done()
        return result

    day = lambda n: (dt_util.now() + timedelta(days=n)).date().isoformat()  # noqa: E731
    assert (await save(tariffs=[{"price": 35}]))["errors"] == {"tariffs": "tariff_dates"}
    assert (await save(tariffs=[{"price": 999}], tariff_from=day(0)))["errors"] == {"tariffs": "invalid"}
    assert (await save(tariffs=[{"price": 35}], tariff_from="1.12.2026"))["errors"] == {"tariff_from": "invalid"}

    # Changed ten days ago: today the newest counts, an entity without statistics no longer for the past.
    assert (await save(tariffs=[{"price": 35, "feed_in": 8}], tariff_from=day(-10)))["ok"]
    c = entry.runtime_data
    assert c.price_eur_kwh() == 0.3 and c.feed_in_eur_kwh() == 0.05
    price, now = price_function(c, {}), dt_util.utcnow()
    assert price(now) == 0.3 and price(now - timedelta(days=20)) == 0.35 and not price.flat
    # A price sensor's statistics count where no earlier price is entered.
    then = now - timedelta(days=20)
    assert price_function(c, {"input_number.p": {then: 0.2}})(then) == 0.35
    assert (await save(tariffs=[{"feed_in": 8}], tariff_from=day(-10)))["ok"]
    c = entry.runtime_data
    assert price_function(c, {"input_number.p": {then: 0.2}})(then) == 0.2 and price_function(c, {}).flat
    assert c.feed_in_function()(then) == 0.08

    # Entered ahead of time: until that day the earlier one applies.
    assert (await save(tariffs=[{"price": 35, "feed_in": 8}], tariff_from=day(10)))["ok"]
    c = entry.runtime_data
    assert c.price_eur_kwh() == 0.35 and c.feed_in_eur_kwh() == 0.08
    assert c.cost == pytest.approx(0.35)
    assert price_function(c, {})(now + timedelta(days=12)) == 0.3
