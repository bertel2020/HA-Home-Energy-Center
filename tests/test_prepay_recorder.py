"""The prepayment check against a real recorder: read, saved, notice and back."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.longterm import View
from custom_components.home_energy_center.prepay import async_read_days

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")
DATA = {"start": "2025-06-01", "n": 12, "pays": [{"month": 0, "eur": 150}]}


@pytest.fixture(autouse=True)
def day(freezer):
    """Before everything else: a token made on another day would not be valid."""
    freezer.move_to("2026-03-10 11:30:00+00:00")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(day, recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


async def _setup(hass: HomeAssistant, since=datetime(2025, 1, 1, tzinfo=TZ), **conf):
    """500 W from the grid all the time: 12 kWh a day, at 30 ct 3.60 EUR."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.states.async_set("sensor.grid", "500", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "price": 30, "base_fee": 10, **conf})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rows, t, end = [], since.astimezone(dt_util.UTC), dt_util.utcnow().replace(minute=0)
    while t < end:
        rows.append({"start": t, "mean": 500.0, "min": 500.0, "max": 500.0})
        t += timedelta(hours=1)
    import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                             "statistic_id": "sensor.grid", "unit_of_measurement": "W"}, rows)
    await async_wait_recording_done(hass)
    entry.runtime_data._balance = None  # worked out before there was anything
    return entry


async def _asker(hass, hass_ws_client):
    client = await hass_ws_client(hass)

    async def ask(cmd="prepay", **msg):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{cmd}", **msg})
        got = await client.receive_json()
        # Saving answers at once; the result follows with the question for it.
        return await ask() if cmd == "prepay_set" and got["success"] else got
    return ask


def _tips(entry):
    return [x["p"] for x in entry.runtime_data.payload()["tips"] if x["id"] == "prepay"]


async def test_entered_worked_out_and_taken_back(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    ask = await _asker(hass, hass_ws_client)
    got = (await ask())["result"]
    assert got["available"] and got["entered"] is None and got["result"] is None
    assert entry.runtime_data._prepay_days is None  # nothing entered: nothing is read

    # 365 x 3.60 and 12 x 10: 1434 EUR against 1800 EUR.
    got = (await ask("prepay_set", data=DATA))["result"]
    x = got["result"]
    assert (x["state"], x["kind"], x["total"], x["paid"], x["diff"]) == ("result", "less", 1430, 1800, -370)
    assert x["begin"] == "2025-06-01" and x["gaps"] == 0 and not x["price_mean"] and not got["base_missing"]
    assert x["months"][0]["eur"] == pytest.approx(30 * 3.6 + 10, abs=0.02)
    assert not _tips(entry)

    x = (await ask("prepay_set", data={**DATA, "pays": [{"month": 6, "eur": 110}, {"month": 0, "eur": 90}]}))["result"]
    assert x["entered"]["pays"] == [{"month": 0, "eur": 90}, {"month": 6, "eur": 110}]
    assert x["result"]["diff"] == 230 and _tips(entry) == [{"eur": 230, "end": "2026-05-31"}]

    # It outlives a reload.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await ask())["result"]["result"]["diff"] == 230
    got = (await ask("prepay_set", data=None))["result"]
    assert got["entered"] is None and got["result"] is None and not _tips(entry)


async def test_the_first_year(hass: HomeAssistant, hass_ws_client) -> None:
    await _setup(hass, since=datetime(2026, 1, 15, tzinfo=TZ))
    ask = await _asker(hass, hass_ws_client)
    x = (await ask("prepay_set", data=DATA))["result"]["result"]
    assert (x["state"], x["since"]) == ("first", "2026-01-15")
    x = (await ask("prepay_set", data={**DATA, "year_kwh": 4000}))["result"]["result"]
    assert (x["state"], x["total"]) == ("rough", 1320)


async def test_what_cannot_be_is_refused(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    ask = await _asker(hass, hass_ws_client)
    bonus = {"kind": "pct", "value": 15, "base": "use", "how": "bill"}
    for wrong in ({"pays": []}, {"pays": [{"month": 3, "eur": 90}]}, {"pays": [{"month": 0, "eur": 90}, {"month": 0, "eur": 95}]},
                  {"pays": [{"month": 0, "eur": 0}]}, {"start": "2026-04-01"}, {"n": 9}, {"bonus": {**bonus, "value": 101}}):
        assert (await ask("prepay_set", data={**DATA, **wrong}))["error"]["code"] == "invalid_format", wrong
    assert entry.runtime_data.sched["prepay"] is None
    x = (await ask("prepay_set", data={**DATA, "bonus": bonus}))["result"]
    assert x["entered"]["bonus"] == bonus and x["result"]["bonus"]["eur"] == 200


async def test_only_admins_change_it(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": f"{DOMAIN}/prepay_set", "data": DATA})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_the_background_check_runs_once_a_day(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    c = entry.runtime_data
    c._prepay_next = 0.0
    c._check_prepay()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c._prepay_days is None and c._prepay_next == 0.0  # nothing entered
    c.sched["prepay"] = {"start": "2025-06-01", "n": 12, "pays": [{"from": "2025-06-01", "eur": 90.0}], "year_kwh": None, "bonus": None}
    c._check_prepay()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.prepay_short()["diff"] == 350
    c._prepay_next = 0.0
    c._check_prepay()
    assert c._prepay_next == 0.0  # nothing left to do today


async def test_earlier_tariffs_and_a_price_that_moves(hass: HomeAssistant, hass_ws_client) -> None:
    # 20 ct before 2026, 30 ct since; what is ahead costs today's price.
    await _setup(hass, tariffs=[{"price": 20, "base_fee": 5}], tariff_from="2026-01-01")
    ask = await _asker(hass, hass_ws_client)
    x = (await ask("prepay_set", data=DATA))["result"]["result"]
    assert x["months"][0]["eur"] == pytest.approx(30 * 2.4 + 5, abs=0.02)
    assert x["months"][11]["eur"] == pytest.approx(31 * 3.6 + 10, abs=0.02)


async def test_months_of_zeitarchiv_stand_in_front(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    month = lambda k, n: {"k": k, "hours": n * 24, "grid_import_kwh": n * 5.0, "import_cost_eur": n * 1.5}  # noqa: E731
    view = View("2025-06", date(2025, 6, 1), {"2025-05": month("2025-05", 31), "2025-08": month("2025-08", 31)}, date(2025, 5, 1),
                "ok", 1, None, fill=frozenset({"2025-08"}))
    days = await async_read_days(hass, entry.runtime_data, view, date(2026, 3, 10))
    assert min(days) == date(2025, 5, 1) and max(days) == date(2026, 3, 9)
    assert days[date(2025, 5, 3)].kwh == days[date(2025, 8, 31)].kwh == pytest.approx(5)
    assert days[date(2025, 6, 1)].kwh == days[date(2025, 9, 1)].kwh == pytest.approx(12)
    assert days[date(2026, 3, 9)].hours == 24 and len(days) == 313
