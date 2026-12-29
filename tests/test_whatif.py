"""What if: more modules or a bigger battery over the measured hours."""

from datetime import datetime, timedelta
from math import sqrt
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.whatif import BATTERY_KWH, MODULES_KWP, Hour, Tank, evaluate, run, tank_of, template, with_modules

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")
START, END = datetime(2025, 3, 1, tzinfo=TZ), datetime(2026, 3, 1, tzinfo=TZ)
ROOF = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "pv_extras": {"sensor.roof": {"peak_kw": 4}}}
ONE = sqrt(0.9)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def _means(start=START, end=END, battery=False, car=False, sun=4000.0):
    """1 kW all day and 4 kW of sun for four hours; the battery (10 kWh, 100 %) takes 8 kWh and gives 1 kW for eight hours."""
    out = {k: {} for k in ("sensor.grid", "sensor.roof", *(["sensor.bat"] if battery else []), *(["sensor.car"] if car else []))}
    t = start.astimezone(dt_util.UTC)
    while t < end:
        h = t.astimezone(TZ).hour
        roof = sun if 10 <= h < 14 else 0.0
        bat = (-2000.0 if 10 <= h < 14 else 1000.0 if 14 <= h < 22 else 0.0) if battery else 0.0
        ev = 3000.0 if car and h == 19 else 0.0
        out["sensor.roof"][t] = roof
        out["sensor.grid"][t] = 1000.0 + ev - roof - bat
        if battery:
            out["sensor.bat"][t] = bat
        if car:
            out["sensor.car"][t] = ev
        t += timedelta(hours=1)
    return out


def _ask(conf, means, tank=Tank(), price=0.3, feed=0.08, start=START, end=END):
    return evaluate(conf, means, start, end, TZ, tank, lambda t: price, lambda t: feed)


def _cell(got, kwp, kwh):
    return got["runs"][got["modules"].index(kwp)][got["sizes"].index(kwh)]


def test_a_first_battery() -> None:
    got = _ask(ROOF, _means())
    assert not got["held"]
    assert got["state"] == "ok" and got["full"] and got["since"] is None and not got["has_battery"]
    assert got["modules"] == list(MODULES_KWP) and got["sizes"] == list(BATTERY_KWH) and got["months"] == list(range(12))
    now = _cell(got, 0, 0)
    assert now["imp"] == got["measured"]["imp"] == 365 * 20 and now["exp"] == got["measured"]["exp"] == 365 * 12
    assert now["save"] == 0 and now["exp_eur"] == pytest.approx(365 * 12 * 0.08, abs=0.01)
    # 5 kWh are filled every day; the losses are split between charging and giving.
    five = _cell(got, 0, 5)
    given, taken = 365 * 5 * ONE, 365 * 5 / ONE
    assert five["bat"] == pytest.approx(given, abs=6) and five["imp"] == pytest.approx(365 * 20 - given, abs=6)
    assert five["exp"] == pytest.approx(365 * 12 - taken, abs=6) and five["save"] == pytest.approx(given * 0.3, abs=2)
    # 15 kWh are more than the 12 left over a day.
    assert _cell(got, 0, 15)["bat"] == pytest.approx(365 * 12 * 0.9, abs=12)
    assert sum(five["m"]) == pytest.approx(five["imp"], abs=1)
    assert five["own"] == pytest.approx(got["measured"]["own"] + given, abs=6)


def test_more_modules() -> None:
    got = _ask(ROOF, _means())
    assert got["yield"] == 365 * 4 and got["kwp"] == 4
    two = _cell(got, 2, 0)
    # The house is covered at noon already: all of it is fed in.
    assert two["imp"] == 365 * 20 and two["exp"] == 365 * (12 + 8) and two["save"] == 0
    # With little sun they save grid power first.
    dim = _ask({**ROOF, "pv_extras": {"sensor.roof": {"peak_kw": 0.5}}}, _means(sun=500.0))
    assert _cell(dim, 1, 0)["imp"] == 365 * 20 and _cell(dim, 0, 0)["imp"] == 365 * 22
    assert _cell(dim, 1, 0)["exp"] == 365 * 2


def test_an_hour_with_both() -> None:
    hour = Hour(0, up=300.0, home=100.0, car=0.0, sun=200.0, price=0.3, feed=0.08)
    got = with_modules([hour], 1.0)[0]
    # A quarter of the hour was short of sun: a quarter of the new yield goes there.
    assert got.home == 50 and got.up == 300 + 150
    # Nothing is lost or made, whatever the size.
    for kwp in MODULES_KWP:
        x = with_modules([Hour(0, 300.0, 100.0, 400.0, 200.0, 0.3, 0.08)], kwp)[0]
        assert x.up - x.home - x.car == pytest.approx(300 - 500 + 200 * kwp) and min(x.up, x.home, x.car) >= 0


def test_todays_battery_is_the_measure() -> None:
    conf = {**ROOF, "battery_power": "sensor.bat"}
    got = _ask(conf, _means(battery=True), Tank(kwh=8.0, eta=1.0))
    now = _cell(got, 0, 0)
    assert got["has_battery"] and got["battery"] == 8 and got["off"] is None
    assert now["imp"] == got["measured"]["imp"] == 365 * 12 and now["bat"] == 365 * 8
    # What the batteries gave, as the balance counts it; more battery gives more of both.
    assert now["bat_out"] == got["measured"]["bat_out"] == 365 * 8
    assert _cell(got, 0, 5)["bat_out"] - now["bat_out"] == pytest.approx(_cell(got, 0, 5)["bat"] - now["bat"], abs=0.2)
    # 4 kWh a day are still fed in: 2.5 kWh more take that much of it, 5 no more than the 4. It charges no faster than today.
    assert now["exp"] == 365 * 4
    got = _ask(conf, _means(battery=True), Tank(kwh=8.0, eta=1.0, power_w=3000.0))
    assert _cell(got, 0, 2.5)["imp"] == pytest.approx(365 * 9.5, abs=5) and _cell(got, 0, 5)["imp"] == pytest.approx(365 * 8, abs=5)
    # A battery entered far too small does not fit the meter.
    assert _ask(conf, _means(battery=True), Tank(kwh=2.0, eta=1.0))["off"] == pytest.approx(0.5, abs=0.01)
    # Too little to speak of: the same misfit, but only a handful of kWh in all.
    small = {k: {t: v / 100 for t, v in x.items()} for k, x in _means(battery=True).items()}
    assert _ask(conf, small, Tank(kwh=0.02, eta=1.0))["off"] is None


def test_without_a_capacity() -> None:
    conf = {**ROOF, "battery_power": "sensor.bat"}
    assert tank_of(conf, [conf], {}, None) is None
    got = _ask(conf, _means(battery=True), None)
    assert got["need_capacity"] and got["sizes"] == [0] and len(got["runs"][0]) == 1 and _cell(got, 0, 0)["imp"] == 365 * 12
    # The one the plant check measured stands in.
    assert tank_of(conf, [conf], {"battery": 10.0}, None).kwh == pytest.approx(9.0)


def test_the_batteries_together() -> None:
    more = {"id": "b2", "battery_power": "sensor.b2"}
    conf = {"battery_power": "sensor.bat", "batteries": [more]}
    first = {"battery_capacity": 10, "battery_reserve": 20, "battery_soc_limit": 90, "battery_efficiency": 80, "battery_max_discharge": 3000}
    tank = tank_of(conf, [first, {"battery_capacity": 10, "battery_reserve": 0, "battery_max_discharge": 2000}], {}, 55.0)
    assert (tank.kwh, tank.power_w) == (17.0, 5000.0) and tank.eta == pytest.approx(0.85)
    assert tank.help_from == pytest.approx((11 - 2) / 17)
    assert tank_of({}, [{}], {}, 0.0) == Tank()


def test_the_car_keeps_its_hands_off() -> None:
    hours = [Hour(0, 5000.0, 0.0, 0.0, 0.0, 0.3, 0.08), Hour(0, 0.0, 1000.0, 3000.0, 0.0, 0.3, 0.08)]
    args = (hours, 5.0, 1.0, 5000.0, 5000.0)
    assert run(*args, None).imp == 3000 and run(*args, 0.0).imp == 0
    assert run(*args, 1.0).imp == 0 and run(hours, 10.0, 1.0, 5000.0, 5000.0, 0.8).imp == 3000
    conf = {**ROOF, "ev_power": "sensor.car"}
    got = _ask(conf, _means(car=True))
    assert got["car"] and not got["car_help"] and _cell(got, 0, 15)["bat"] == pytest.approx(365 * 10.8, abs=12)


def test_a_short_time() -> None:
    begin = datetime(2025, 9, 14, tzinfo=TZ)
    got = _ask(ROOF, _means(begin))
    assert got["since"] == "2025-09-14" and not got["full"] and got["months"] == [0, 1, 8, 9, 10, 11]
    assert _ask(ROOF, _means(END - timedelta(days=20)))["state"] == "few"
    # A roof that came later counts from then on.
    means = _means()
    means["sensor.roof"] = {t: v for t, v in means["sensor.roof"].items() if t >= begin + timedelta(hours=5)}
    assert _ask(ROOF, means)["since"] == "2025-09-15"
    # A month with gaps: no year.
    gaps = _means()
    gaps["sensor.grid"] = {t: v for t, v in gaps["sensor.grid"].items() if not (t.month == 7 and t.day < 8)}
    got = _ask(ROOF, gaps)
    assert got["since"] is None and not got["full"]


def test_what_new_modules_are_like() -> None:
    assert template(ROOF) == (["sensor.roof"], 4.0)
    two = {"pv_power": ["a", "b"], "pv_extras": {"a": {"peak_kw": 5}}}
    assert template(two) == (["a"], 5.0)
    # Modules behind a storage of their own are no example, those without one are.
    behind = {"balcony_pv": "m", "balcony_power": "p", "pv_extras": {"m": {"peak_kw": 0.8}}}
    assert template(behind) == ([], 0) and template({"balcony_pv": "m", "pv_extras": {"m": {"peak_kw": 0.8}}}) == (["m"], 0.8)
    got = _ask({**ROOF, "pv_extras": {}}, _means())
    assert got["modules"] == [0] and got["missing_peak"] == ["sensor.roof"] and got["kwp"] is None and len(got["runs"][0]) == 6


def test_where_nothing_may_be_fed_in() -> None:
    means = _means()
    for t, w in means["sensor.roof"].items():
        if w:  # the inverter follows the house
            means["sensor.roof"][t], means["sensor.grid"][t] = 1000.0, 0.0
    assert _ask(ROOF, means) == {"state": "held"}
    # One that is turned down only at times can still be reckoned with, and says so.
    for t in list(means["sensor.grid"])[: 24 * 200]:
        if means["sensor.roof"][t]:
            means["sensor.roof"][t], means["sensor.grid"][t] = 4000.0, -3000.0
    got = _ask(ROOF, means)
    assert got["state"] == "ok" and got["held"]


def test_a_few_balanced_hours_are_no_throttling() -> None:
    means, n = _means(), 0
    for t, w in means["sensor.roof"].items():
        if w and (n := n + 1) % 12 == 0:  # the sun happens to just cover the house
            means["sensor.roof"][t], means["sensor.grid"][t] = 1000.0, 0.0
    assert not _ask(ROOF, means)["held"]


async def _home(hass: HomeAssistant, freezer, **more) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-01 11:30:00+00:00")
    for eid in ("sensor.grid", "sensor.roof"):
        hass.states.async_set(eid, "0", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={**ROOF, "price": 30, "feed_in": 8, **more})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for eid, values in _means(datetime(2025, 2, 1, tzinfo=TZ), END + timedelta(hours=12)).items():
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid, "unit_of_measurement": "W"},
                          [{"start": t, "mean": v, "min": v, "max": v} for t, v in values.items()])
    await async_wait_recording_done(hass)
    return entry


async def test_from_the_recorder(hass: HomeAssistant, freezer) -> None:
    entry = await _home(hass, freezer)
    got = await entry.runtime_data.async_whatif()
    assert got["available"] and got["state"] == "ok" and got["full"] and got["until"] == "2026-02-28" and not got["dynamic"]
    assert got["measured"]["imp"] == 365 * 20 and (got["price"], got["feed"], got["feed_now"]) == (0.3, 0.08, 0.08) and got["price_known"]
    assert _cell(got, 0, 5)["save"] == pytest.approx(365 * 5 * ONE * 0.3, abs=2)
    assert await entry.runtime_data.async_whatif() is got  # kept for the day


async def test_not_without_sun(hass: HomeAssistant, hass_ws_client) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/whatif"})
    assert (await client.receive_json())["result"] == {"available": False, "reason": "pv"}
