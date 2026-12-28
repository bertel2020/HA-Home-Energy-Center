"""History websocket against a real recorder with imported hourly statistics."""

import asyncio
from datetime import timedelta
import threading

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import async_statistics, coarse_rows, meter_series

from .recorder import import_statistics
from .test_init import MAPPING, _states


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def test_history_from_statistics(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    start = dt_util.start_of_local_day() - timedelta(days=1)
    rows = [{"start": start + timedelta(hours=i), "mean": 1.5, "min": 1.5, "max": 1.5} for i in range(20)]
    import_statistics(hass, {
        "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
        "statistic_id": "sensor.grid", "unit_of_measurement": "kW",
    }, rows)
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/history"})
    msg = await client.receive_json()
    assert msg["success"], msg
    res = msg["result"]
    assert res["available"] is True
    first = res["hours"][0]
    assert first["kind"] == "past"
    # kW statistics arrive converted to W; the battery and PV have no statistics.
    assert first["snapshot"]["grid_import"] == 1500.0
    assert "sensor.roof" in res["missing"]
    await client.send_json_auto_id({"type": "home_energy_center/balance"})
    msg = await client.receive_json()
    assert msg["success"], msg
    bal = msg["result"]
    assert bal["available"] is True and bal["dynamic_configured"] is False
    # The imported yesterday hours land in this month or last month, depending on the date.
    hours = sum((bal[k] or {}).get("hours", 0) for k in ("month", "last_month"))
    assert hours >= 20
    assert "tips" in entry.runtime_data.payload()


def _after_the_first_hour(freezer) -> None:
    """In the first hour of the day today's only hour is still running and has no statistics yet.

    Called after the websocket login: a clock set before it would let the token expire.
    """
    now = dt_util.now()
    if now.hour < 2:
        freezer.move_to(now.replace(hour=12, minute=30))


async def test_yield_comes_from_the_inverters_counter(hass: HomeAssistant, hass_ws_client, freezer) -> None:
    _states(hass)
    hass.states.async_set("sensor.total", "130", {"unit_of_measurement": "kWh", "state_class": "total_increasing"})
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "pv_extras": {"sensor.roof": {"energy": "sensor.total"}}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    _after_the_first_hour(freezer)

    today = dt_util.start_of_local_day()
    # One hour yesterday, one today: the counter rose by 4 and then by 3 kWh.
    rows = [{"start": today - timedelta(hours=24), "state": 110.0, "sum": 4.0},
            {"start": today, "state": 113.0, "sum": 7.0}]
    import_statistics(hass, {
        "has_mean": False, "has_sum": True, "name": None, "source": "recorder",
        "statistic_id": "sensor.total", "unit_of_measurement": "kWh",
    }, rows)
    await async_wait_recording_done(hass)

    await client.send_json_auto_id({"type": "home_energy_center/history"})
    res = (await client.receive_json())["result"]
    got = res["pv_yield"]["sensor.roof"]
    assert got["today"] == 3.0
    # On the first of a month yesterday belongs to the month before.
    assert got["month"] == (3.0 if today.day == 1 else 7.0)


async def test_a_devices_counter_gives_its_use_and_grid_costs(hass: HomeAssistant, hass_ws_client, freezer) -> None:
    _states(hass)
    hass.states.async_set("sensor.heat_total", "50", {"unit_of_measurement": "kWh", "state_class": "total_increasing"})
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    _after_the_first_hour(freezer)

    async def send(meters):
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, "consumer_meters": meters}})
        return (await client.receive_json())["result"]

    # Only a rising kWh counter, and only for a listed device.
    assert (await send({"sensor.heat": "sensor.grid"}))["errors"] == {"cm~sensor.heat": "invalid_energy_meter"}
    assert (await send({"sensor.roof": "sensor.heat_total"}))["errors"] == {"consumer_meters": "invalid"}
    assert (await send({"sensor.heat": "sensor.heat_total"}))["ok"] is True
    await hass.async_block_till_done()

    today = dt_util.start_of_local_day()
    # One hour yesterday with 4 kWh, one today with 3 kWh. Without power statistics all of it counts as grid.
    rows = [{"start": today - timedelta(hours=24), "state": 10.0, "sum": 4.0},
            {"start": today, "state": 13.0, "sum": 7.0}]
    import_statistics(hass, {
        "has_mean": False, "has_sum": True, "name": None, "source": "recorder",
        "statistic_id": "sensor.heat_total", "unit_of_measurement": "kWh",
    }, rows)
    await async_wait_recording_done(hass)

    await client.send_json_auto_id({"type": "home_energy_center/history"})
    got = (await client.receive_json())["result"]["consumer_energy"]["sensor.heat"]
    month = 3.0 if today.day == 1 else 7.0
    assert got["today"] == 3.0 and got["month"] == month
    assert got["today_eur"] == round(3.0 * 0.284, 2) and got["month_eur"] == round(month * 0.284, 2)


async def test_grid_counters_beat_the_power_sensor(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    meter = {"unit_of_measurement": "kWh", "state_class": "total_increasing"}
    hass.states.async_set("sensor.bought", "1000", meter)
    hass.states.async_set("sensor.sold", "500", meter)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "grid_import_energy": "sensor.bought",
                                                 "grid_export_energy": "sensor.sold"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    start = dt_util.start_of_local_day() - timedelta(days=1)
    import_statistics(hass, {
        "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
        "statistic_id": "sensor.grid", "unit_of_measurement": "kW",
    }, [{"start": start + timedelta(hours=i), "mean": 1.5, "min": 1.5, "max": 1.5} for i in range(4)])
    # Import and export within the same hour, which the mean power cannot show.
    for eid, step in (("sensor.bought", 2.0), ("sensor.sold", 0.5)):
        import_statistics(hass, {
            "has_mean": False, "has_sum": True, "name": None, "source": "recorder",
            "statistic_id": eid, "unit_of_measurement": "kWh",
        }, [{"start": start + timedelta(hours=i), "state": 100 + i * step, "sum": i * step} for i in range(4)])
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/history"})
    res = (await client.receive_json())["result"]
    second = res["hours"][1]["snapshot"]
    assert second["grid_import"] == 2000.0 and second["grid_export"] == 500.0 and second["house"] == 1500.0
    assert "sensor.bought" not in res["missing"]


def test_a_counter_after_a_gap_is_not_counted_twice() -> None:
    hour = timedelta(hours=1)
    t0 = dt_util.as_utc(dt_util.start_of_local_day())
    rows = [{"start": (t0 + hour * i).timestamp(), "change": c} for i, c in ((0, 1.0), (1, 1.0), (4, 6.0))]
    # The power sensor kept reporting: hours 2 and 3 are counted already.
    assert meter_series(rows, {t0 + hour * 3: 500.0}) == {t0: 1000.0, t0 + hour: 1000.0}
    # It was gone too, as after a restart: the counter caught up, and that counts.
    assert meter_series(rows, {})[t0 + hour * 4] == 6000.0


async def test_balance_estimates_with_the_house_meter(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    start = dt_util.start_of_local_day() - timedelta(days=1)
    import_statistics(hass, {
        "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
        "statistic_id": "sensor.house", "unit_of_measurement": "W",
    }, [{"start": start + timedelta(hours=i), "mean": 500, "min": 500, "max": 500} for i in range(3)])
    await async_wait_recording_done(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/balance"})
    bal = (await client.receive_json())["result"]
    assert sum((bal[k] or {}).get("hours", 0) for k in ("month", "last_month")) == 3


async def test_balance_is_added_up_once_off_the_loop_and_anew_each_hour(hass: HomeAssistant, freezer, monkeypatch) -> None:
    from custom_components.home_energy_center import balance

    freezer.move_to("2026-12-09 18:20:00+00:00")
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    coordinator._balance = None
    threads, real = [], balance.build_balance

    def spy(*args):
        threads.append(threading.current_thread())
        return real(*args)

    monkeypatch.setattr(balance, "build_balance", spy)
    first, second = await asyncio.gather(coordinator.async_balance(), coordinator.async_balance())
    assert first is second and len(threads) == 1 and threads[0] is not threading.current_thread()
    freezer.move_to("2026-12-09 19:05:00+00:00")  # the hour is not ready yet
    assert await coordinator.async_balance() is first
    freezer.move_to("2026-12-09 19:11:00+00:00")
    assert await coordinator.async_balance() is not first and len(threads) == 2


def test_a_counter_with_one_row_a_day_gives_no_hours() -> None:
    day = timedelta(days=1)
    t0 = dt_util.as_utc(dt_util.start_of_local_day())
    rows = [{"start": (t0 + day * i).timestamp(), "change": 50.0} for i in range(5)]
    assert meter_series(rows, {}) == {}
    # The same days with real hours in between are untouched.
    hourly = [{"start": (t0 + timedelta(hours=i)).timestamp(), "change": 1.0} for i in range(5)]
    assert len(meter_series(hourly, {})) == 5


def test_coarse_rows_need_a_run() -> None:
    t0 = dt_util.as_utc(dt_util.start_of_local_day())
    assert coarse_rows([t0, t0 + timedelta(days=3)]) == set()
    assert len(coarse_rows([t0 + timedelta(days=i) for i in range(4)])) == 4


def test_coarse_rows_are_told_from_hours_at_the_edges_of_a_run() -> None:
    t0 = dt_util.as_utc(dt_util.start_of_local_day())
    day, hour = timedelta(days=1), timedelta(hours=1)
    days = [t0 + day * i for i in range(4)]
    # Exactly three days are a run, two are not.
    assert len(coarse_rows(days[:3])) == 3 and coarse_rows(days[:2]) == set()
    # Days that turn into hours: the first hour is an hour, not a day. The same the other way round.
    into_hours = days + [days[-1] + day + hour * i for i in range(5)]
    assert coarse_rows(into_hours) == set(days)
    from_hours = [t0 + hour * i for i in range(5)] + [t0 + hour * 4 + day * (i + 1) for i in range(4)]
    assert coarse_rows(from_hours) == set(from_hours[5:])
    # A day apart across the clock change (23 hours) still counts as a day.
    assert len(coarse_rows([t0, t0 + timedelta(hours=23), t0 + timedelta(hours=47)])) == 3
    # Hourly rows are no run.
    assert coarse_rows([t0 + hour * i for i in range(30)]) == set()


async def test_a_power_sensor_with_one_row_a_day_gives_no_hours(hass: HomeAssistant) -> None:
    """Not only the grid: the house and the roof too; a charge with one row a day is kept."""
    start = dt_util.as_utc(dt_util.start_of_local_day()) - timedelta(days=8)

    def put(eid: str, unit: str, rows: list, mean: bool = True) -> None:
        import_statistics(hass, {
            "has_mean": mean, "has_sum": False, "name": None, "source": "recorder",
            "statistic_id": eid, "unit_of_measurement": unit,
        }, rows)

    days = [{"start": start + timedelta(days=i), "mean": 2.0, "min": 2.0, "max": 2.0} for i in range(5)]
    hours = [{"start": start + timedelta(hours=i), "mean": 1.0, "min": 1.0, "max": 1.0} for i in range(30)]
    put("sensor.house", "kW", days)
    put("sensor.roof", "kW", hours)
    put("sensor.soc", "%", [{**r, "mean": 50.0} for r in days])
    await async_wait_recording_done(hass)

    conf = {**MAPPING, "battery_soc": "sensor.soc"}
    out = await async_statistics(hass, conf, start, start + timedelta(days=8), {"sensor.house", "sensor.roof"}, {"sensor.soc"})
    assert out["sensor.house"] == {}
    assert len(out["sensor.roof"]) == 30
    assert len(out["sensor.soc"]) == 5


def _counter(hass: HomeAssistant, eid: str, start, step: float, n: int, unit: str = "kWh") -> None:
    """A rising counter: one row an hour before ``start`` to count from, then ``n`` hours of ``step`` each."""
    import_statistics(hass, {
        "has_mean": False, "has_sum": True, "name": None, "source": "recorder",
        "statistic_id": eid, "unit_of_measurement": unit,
    }, [{"start": start + timedelta(hours=i - 1), "state": 100 + i * step, "sum": i * step} for i in range(n + 1)])


async def test_storage_counters_reach_the_hours_and_the_balance(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    meter = {"unit_of_measurement": "kWh", "state_class": "total_increasing"}
    hass.states.async_set("sensor.bat_in", "100", meter)
    hass.states.async_set("sensor.bat_out", "100", meter)
    entry = MockConfigEntry(domain=DOMAIN, data={**MAPPING, "battery_charge_energy": "sensor.bat_in",
                                                 "battery_discharge_energy": "sensor.bat_out"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    start = dt_util.start_of_local_day() - timedelta(days=1)
    for eid, kw in (("sensor.grid", 1.5), ("sensor.batt", 1.0)):  # the battery charges 1 kW (inverted sign)
        import_statistics(hass, {
            "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
            "statistic_id": eid, "unit_of_measurement": "kW",
        }, [{"start": start + timedelta(hours=i), "mean": kw, "min": kw, "max": kw} for i in range(4)])
    # Into the cells 1.2 kWh an hour, out of them 0.2: net the same 1 kW the power says.
    _counter(hass, "sensor.bat_in", start, 1.2, 4)
    _counter(hass, "sensor.bat_out", start, 0.2, 4)
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/history"})
    first = (await client.receive_json())["result"]["hours"][0]["snapshot"]
    assert first["battery_in"] == pytest.approx(1200.0) and first["battery_out"] == pytest.approx(200.0)
    assert first["house"] == pytest.approx(500.0)  # 1.5 kW from the grid, 1 kW into the battery
    await client.send_json_auto_id({"type": "home_energy_center/balance"})
    bal = (await client.receive_json())["result"]
    assert sum((bal[k] or {}).get("battery_in_kwh", 0) for k in ("month", "last_month")) == pytest.approx(4.8)
    assert sum((bal[k] or {}).get("battery_out_kwh", 0) for k in ("month", "last_month")) == pytest.approx(0.8)


@pytest.mark.parametrize(("unit", "step"), [("Wh", 1200.0), ("kWh", 1.2), ("MWh", 0.0012)])
async def test_counters_in_any_energy_unit_give_watts(hass: HomeAssistant, unit: str, step: float) -> None:
    start = dt_util.as_utc(dt_util.start_of_local_day()) - timedelta(days=1)
    _counter(hass, "sensor.bought", start, step, 3, unit)
    await async_wait_recording_done(hass)
    conf = {"grid_power": "sensor.grid", "grid_import_energy": "sensor.bought"}
    out = await async_statistics(hass, conf, start, start + timedelta(hours=3), power=set(), other=set())
    assert out["sensor.bought"] == {start + timedelta(hours=i): pytest.approx(1200.0) for i in range(3)}
    # Asked for none, none are read.
    assert "sensor.bought" not in await async_statistics(hass, conf, start, start + timedelta(hours=3), power=set(), other=set(), meters=set())


async def test_a_yield_counter_needs_statistics_a_wallbox_counter_is_only_reported(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    plain_kwh = {"unit_of_measurement": "kWh"}  # no state class: no statistics, no hours
    hass.states.async_set("sensor.roof_kwh", "10", plain_kwh)
    hass.states.async_set("sensor.wb_kwh", "10", plain_kwh)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def send(**more):
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {**MAPPING, **more}})
        return (await client.receive_json())["result"]

    assert (await send(pv_extras={"sensor.roof": {"energy": "sensor.roof_kwh"}}))["errors"] == {"pvx~energy~sensor.roof": "invalid_energy_meter"}
    # The wallbox's counter serves the charging sessions live: kept, and named among the counters without hours.
    assert (await send(ev_energy="sensor.wb_kwh"))["ok"] is True
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "home_energy_center/history"})
    res = (await client.receive_json())["result"]
    assert res["meters_missing"] == ["sensor.wb_kwh"]


async def test_a_poor_day_is_shown_only_once_learned(hass: HomeAssistant, hass_ws_client) -> None:
    """Before enough days are learned the cautious plan counts on a fixed guess: the panel draws no poor day from it."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    client = await hass_ws_client(hass)

    async def poor():
        coordinator._history = None
        await client.send_json_auto_id({"type": "home_energy_center/history"})
        msg = await client.receive_json()
        assert msg["success"], msg
        return msg["result"]["forecast"]["poor_share"]

    coordinator.cautious_share = lambda: (0.7, 3)
    assert await poor() is None
    coordinator.cautious_share = lambda: (0.55, 9)
    assert await poor() == 0.55


async def test_the_days_temperatures_come_from_the_long_term_statistics(hass: HomeAssistant) -> None:
    from custom_components.home_energy_center.history import async_day_temperatures

    today = dt_util.start_of_local_day()
    start = today - timedelta(days=60)
    first = dt_util.as_utc(start)
    n = int((dt_util.as_utc(today) - first).total_seconds() // 3600)
    import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                             "statistic_id": "sensor.outside", "unit_of_measurement": "°F"},
                      [{"start": first + timedelta(hours=i), "mean": 41.0, "min": 41.0, "max": 41.0} for i in range(n) if not 24 * 3 <= i < 24 * 3 + 10])
    await async_wait_recording_done(hass)
    days = await async_day_temperatures(hass, "sensor.outside", start, today)
    assert len(days) == 59 and set(days.values()) == {5.0}
    assert (start + timedelta(days=3)).date() not in days  # ten hours are missing
    assert await async_day_temperatures(hass, "sensor.without", start, today) == {}


async def test_what_an_empty_house_used(hass: HomeAssistant) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    start = dt_util.start_of_local_day() - timedelta(days=2)
    for eid, w in (("sensor.grid", 100), ("sensor.house", 150), ("sensor.roof", 50), ("sensor.bkw", 0), ("sensor.batt", 0)):
        import_statistics(hass, {
            "has_mean": True, "has_sum": False, "name": None, "source": "recorder",
            "statistic_id": eid, "unit_of_measurement": "W",
        }, [{"start": start + timedelta(hours=i), "mean": w, "min": w, "max": w} for i in range(30)])
    await async_wait_recording_done(hass)
    co = entry.runtime_data
    # Only the hours of the absence count, not those before and after it.
    last = {"from": (start + timedelta(hours=4)).isoformat(), "to": (start + timedelta(hours=24)).isoformat(), "odd": [], "usual_kwh": None, "sum": None}
    co.sched["away"]["last"] = last
    co._away_count(dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert last["sum"] == {"hours": 20, "kwh": 3.0, "pv": 1.0, "export": 0.0, "cost": pytest.approx(0.57, abs=0.01), "feed": pytest.approx(0.0)}
    counted = last["counted"]
    co._away_count(dt_util.utcnow())
    assert last["counted"] == counted and not co._away_busy
