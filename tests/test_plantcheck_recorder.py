"""The plant check against a real recorder: read, notice, marked as fine, compared anew and the capacity taken over."""

from datetime import date, timedelta

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.plantcheck import DayYield, Readings

from .recorder import import_statistics
from .test_init import MAPPING, _states
from .test_plantcheck import storage

SOUTH, WEST, POWER, SOC = "sensor.roof", "sensor.bkw", "sensor.batt", "sensor.soc"
CONF = {**MAPPING, "battery_soc": SOC, "battery_capacity": 10.0}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def _setup(hass: HomeAssistant, **more):
    _states(hass)
    hass.states.async_set(SOC, "60", {"unit_of_measurement": "%"})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**CONF, **more})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _readings(today: date) -> Readings:
    """West yields less for fifty days, the storage is as ever."""
    days = [today - timedelta(days=k) for k in range(1, 800)]
    west = {d: DayYield(kwh=7.0 if (today - d).days <= 50 else 10.0, hours=24, sent=5.0, known=10.0) for d in days}
    south = {d: DayYield(kwh=20.0, hours=24) for d in days}
    hours = storage(lambda d: 9.0, today - timedelta(days=800))
    return Readings(roofs={SOUTH: south, WEST: west}, measured={"battery": {t: h for t, h in hours.items() if t.date() < today}})


def _give(c) -> None:
    """What was read, without two years of rows in the recorder."""
    c._plant_read = (c._plant_day(), _readings(c._plant_day()))


async def test_read_from_the_recorder(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    today = dt_util.start_of_local_day(entry.runtime_data._plant_day())
    roof, power, soc = [], [], []
    t = dt_util.as_utc(today - timedelta(days=25))
    row = lambda v: {"start": t, "mean": v, "min": v, "max": v}  # noqa: E731
    while t < dt_util.as_utc(today):
        roof.append(row(500.0))
        # Charging positive, as the meter of this mapping has it (battery_invert).
        level = min(t.hour, 24 - t.hour)
        soc.append(row(20.0 + 5 * level))
        power.append(row(500.0 if t.hour < 12 else -500.0))
        t += timedelta(hours=1)
    for eid, unit, rows in ((SOUTH, "W", roof), (POWER, "W", power), (SOC, "%", soc)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid, "unit_of_measurement": unit}, rows)
    await async_wait_recording_done(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/plant"})
    got = (await client.receive_json())["result"]
    x = {p["id"]: p for p in got["parts"]}
    assert (x["battery"]["state"], x["battery"]["now"], x["battery"]["set"]) == ("new", pytest.approx(10.0, abs=0.01), 10.0)
    assert x[SOUTH]["state"] == "new" and x[SOUTH]["now"] == 12.0 and x[SOUTH]["first"]
    assert x[WEST]["state"] == "few"


async def test_a_roof_that_yields_less(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    c = entry.runtime_data
    _give(c)
    await c._async_rate_plant()
    client = await hass_ws_client(hass)

    async def say(do, on, part=WEST):
        await client.send_json_auto_id({"type": "home_energy_center/plant/say", "part": part, "do": do, "on": on})
        return next((p for p in (await client.receive_json())["result"]["parts"] if p["id"] == part), None)

    tips = lambda: [i["p"] for i in c.payload()["tips"] if i["id"] == "plant_less"]  # noqa: E731
    c.async_update_listeners()
    assert [(p["id"], p["kind"], p["pct"]) for p in tips()] == [(WEST, "pv", 30)]
    x = next(p for p in c._plant_rows if p["id"] == WEST)
    assert x["other"]["id"] == SOUTH and x["other"]["name"]
    # Half of it would have been fed in.
    assert x["lost"]["kwh"] == pytest.approx(0.3 * 3650, abs=1) and x["lost"]["eur"] == pytest.approx(x["lost"]["kwh"] * (0.284 + 0.1454) / 2, abs=0.1)
    assert c.sched["plant"][WEST]["since"] == x["since"]

    assert (await say("fine", True))["state"] == "fine" and not tips()
    # What was said is there again after a reload.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert c.sched["plant"][WEST]["fine"] == 0.7 and c.sched["plant"][WEST]["since"]
    _give(c)
    await c._async_rate_plant()
    assert not c.plant_low()
    assert (await say("fine", False))["state"] == "high"
    assert (await say("fine", True))["state"] == "fine"

    anew = await say("restart", True)
    assert (anew["state"], anew["ref"]) == ("anew", None) and "since" not in c.sched["plant"][WEST]
    assert (await say("restart", False))["state"] == "fine"  # undone: as it was before
    assert await say("fine", True, "sensor.nope") is None


async def test_the_capacity_is_taken_over(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass, batteries=[{"id": "bat2", "battery_power": "sensor.bat2", "battery_soc": "sensor.soc2"},
                                          {"id": "bat3", "battery_power": "sensor.bat3", "battery_soc": "sensor.soc3", "battery_capacity_entity": "sensor.cap3"}])
    c = entry.runtime_data
    _give(c)
    await c._async_rate_plant()
    assert next(p for p in c._plant_rows if p["id"] == "battery")["take"] == 9.0
    client = await hass_ws_client(hass)

    async def take(part, kwh):
        await client.send_json_auto_id({"type": "home_energy_center/plant/capacity", "part": part, "kwh": kwh})
        got = await client.receive_json()
        await hass.async_block_till_done()
        return got["success"]

    assert await take("battery", 9.0) and entry.options["battery_capacity"] == 9.0 and entry.runtime_data is not c
    assert await take("bat2", 5.0) and entry.options["batteries"][0]["battery_capacity"] == 5.0
    assert await take("bat2", None) and "battery_capacity" not in entry.options["batteries"][0]
    assert entry.options["battery_capacity"] == 9.0 and entry.options["pv_power"] == CONF["pv_power"]
    assert not await take("bat3", 5.0) and not await take("nope", 5.0) and not await take("battery", 0)


async def test_the_background_check_runs_once_a_day(hass: HomeAssistant) -> None:
    c = (await _setup(hass)).runtime_data
    c._check_plant()
    assert c._plant_read is None  # not right after the start
    c._plant_next = 0.0
    c._check_plant()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c._plant_read is not None and c.plant_low() == []
    c._plant_next = 0.0
    c._check_plant()
    assert c._plant_next == 0.0  # nothing left to do today


async def test_only_admins_say_something(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    for msg in ({"type": "home_energy_center/plant/say", "part": WEST, "do": "fine", "on": True},
                {"type": "home_energy_center/plant/capacity", "part": "battery", "kwh": 9.0}):
        await client.send_json_auto_id(msg)
        assert (await client.receive_json())["error"]["code"] == "unauthorized"
