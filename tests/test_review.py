"""The year in review: its days, what was special about them, and the year before."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.devicecheck import DayUse
from custom_components.home_energy_center.review import day_rows, default_year, highlights, month_rows, streak, top_device

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def _day(k: str, house=10.0, grid=5.0, pv=8.0, cost=1.5, hours=24) -> dict:
    return {"k": k, "house": house, "grid": grid, "pv": pv, "imp": grid, "cost": cost, "hours": hours}


def test_the_days() -> None:
    rows = day_rows([_day("2025-05-02", grid=0.2), _day("2025-05-01", hours=12), _day("2025-05-03", house=0.0)])
    assert [(r["d"], r["own"], r["full"]) for r in rows] == [("2025-05-01", 0.5, False), ("2025-05-02", 0.98, True)]
    # A battery charged from the grid takes more than the house: no share below nothing.
    assert day_rows([_day("2025-05-01", grid=12.0)])[0]["own"] == 0


def test_the_longest_row_of_days() -> None:
    assert streak([]) == (0, None)
    assert streak(["2025-02-27", "2025-02-28", "2025-03-01", "2025-05-01", "2025-05-02", "2025-05-03"]) == (3, "2025-02-27")
    assert streak(["2025-05-01", "2025-05-03", "2025-05-04"]) == (2, "2025-05-03")


def test_a_half_recorded_day_or_month_is_no_highlight() -> None:
    series = [_day(f"2025-{m:02d}-{d:02d}", grid=5.0 - m, pv=m, cost=2.0 - m / 10) for m, n in ((4, 30), (5, 31)) for d in range(1, n + 1)]
    broken = _day("2025-06-01", house=3.0, grid=0.0, pv=50.0, cost=0.0, hours=9)
    days, months = day_rows([*series, broken]), month_rows([*series, broken], [])
    assert [m["m"] for m in months] == ["2025-04", "2025-05"]
    best = highlights(days, months, True, True)
    assert best["sun"] == "2025-05-01" and best["dear"] == "2025-04-01" and best["month"]["m"] == "2025-05"
    assert best["free"] == {"n": 31, "row": 31, "first": "2025-05-01"}
    # Without sun it is about the costs.
    plain = highlights(days, months, False, True)
    assert set(plain) == {"dear", "cheap", "month"} and plain["cheap"] == "2025-05-01" and plain["month"]["m"] == "2025-05"
    assert highlights(days, months, False, False) == {} and highlights([], [], True, True) == {}
    # A single month is not the best of anything.
    assert "month" not in highlights(days, months[:1], True, True)


def test_the_year_shown_first() -> None:
    assert default_year(date(2026, 1, 20), date(2024, 5, 1)) == 2025
    assert default_year(date(2026, 1, 20), date(2026, 1, 3)) == 2026
    assert default_year(date(2026, 1, 20), None) == 2026
    assert default_year(date(2026, 2, 1), date(2024, 5, 1)) == 2026


def test_the_device_that_used_the_most() -> None:
    use = lambda kwh, priced: {date(2025, 1, 1) + timedelta(days=k): DayUse(kwh=kwh, hours=24, eur=kwh * 0.3, priced=priced) for k in range(400)}  # noqa: E731
    days = {"sensor.a": use(1.0, 1.0), "sensor.b": use(2.0, 0.5)}
    assert top_device(days, date(2025, 1, 1), date(2026, 1, 1), date(2024, 2, 1)) == {"id": "sensor.b", "kwh": 730.0, "eur": None}
    del days["sensor.b"]
    assert top_device(days, date(2025, 1, 1), date(2026, 1, 1), date(2024, 2, 1)) == {"id": "sensor.a", "kwh": 365.0, "eur": 109.5}
    assert top_device(days, date(2024, 1, 1), date(2025, 1, 1), date(2024, 2, 1)) is None
    assert top_device({}, date(2025, 1, 1), date(2026, 1, 1), date(2024, 2, 1)) is None


async def _house(hass: HomeAssistant, freezer, now: str, first: datetime, **more) -> MockConfigEntry:
    """1 kW from the grid all day; from 2025 on the sun gives the house 1 kW more at noon, for four hours."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(now)
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.roof", "0", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "price": 30, "feed_in": 8, **more})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    grid, roof, t = [], [], first.astimezone(dt_util.UTC)
    row = lambda v: {"start": t, "mean": v, "min": v, "max": v}  # noqa: E731
    while t < dt_util.utcnow().replace(minute=0, second=0, microsecond=0):
        local = t.astimezone(TZ)
        special = (local.month, local.day)
        grid.append(row({(3, 5): 2000.0, (5, 9): 0.0}.get(special, 1000.0)))
        roof.append(row((3000.0 if special == (5, 9) else 1000.0) if local.year >= 2025 and 10 <= local.hour < 14 else 0.0))
        t += timedelta(hours=1)
    for eid, rows in (("sensor.grid", grid), ("sensor.roof", roof)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid, "unit_of_measurement": "W"}, rows)
    await async_wait_recording_done(hass)
    return entry


async def test_a_running_year_up_to_yesterday(hass: HomeAssistant, freezer) -> None:
    entry = await _house(hass, freezer, "2025-06-10 11:30:00+00:00", datetime(2024, 1, 1, tzinfo=TZ))
    ask = entry.runtime_data.async_review
    got = await ask()
    n = (date(2025, 6, 10) - date(2025, 1, 1)).days
    assert (got["year"], got["years"], got["until"], got["left"], got["since"]) == (2025, [2024, 2025], "2025-06-09", 205, None)
    assert len(got["days"]) == n and got["days"][0]["d"] == "2025-01-01" and got["days"][-1]["d"] == "2025-06-09" and all(d["full"] for d in got["days"])
    total = got["total"]
    hours = 24 * n - 1  # summer time; the dear day and the sunny one make up for each other
    assert total["house_kwh"] == hours + 4 * n + 8
    assert total["grid_import_kwh"] == hours and total["import_cost_eur"] == pytest.approx(hours * 0.3, abs=0.01)
    assert sum(d["eur"] for d in got["days"]) == pytest.approx(total["import_cost_eur"], abs=1)
    # 2024 up to the same day; it had one more, 29 February.
    assert got["before"]["house_kwh"] == hours + 24 and got["before"]["pv_kwh"] == 0
    best = got["best"]
    assert best["dear"] == "2025-03-05" and best["sun"] == "2025-05-09" and best["free"] == {"n": 1, "row": 1, "first": "2025-05-09"} and best["month"]["m"] == "2025-05"
    assert got["km"] is None and got["cycles"] is None and got["device"] is None

    earlier = await ask(year=2024)
    assert (earlier["year"], earlier["left"], len(earlier["days"]), earlier["before"]) == (2024, 0, 365, None)  # 9 May used nothing
    assert (await ask(year=1999))["year"] == 2024 and (await ask(year=2030))["year"] == 2025


async def test_a_year_begun_in_the_middle(hass: HomeAssistant, freezer) -> None:
    entry = await _house(hass, freezer, "2026-01-12 11:30:00+00:00", datetime(2025, 9, 14, tzinfo=TZ))
    got = await entry.runtime_data.async_review()
    # In January the year that is over.
    assert (got["year"], got["years"], got["left"], got["since"]) == (2025, [2025, 2026], 0, "2025-09-14")
    assert got["days"][0]["d"] == "2025-09-14" and got["before"] is None
    now = await entry.runtime_data.async_review(2026)
    assert (now["until"], now["since"], now["before"], len(now["days"])) == ("2026-01-11", None, None, 11)


async def test_read_once_a_day(hass: HomeAssistant, freezer, monkeypatch) -> None:
    entry = await _house(hass, freezer, "2026-03-10 11:30:00+00:00", datetime(2026, 2, 1, tzinfo=TZ))
    c, calls = entry.runtime_data, []
    from custom_components.home_energy_center.coordinator import review
    real = review.async_get_review

    async def counted(*args):
        calls.append(args[3])
        return await real(*args)

    monkeypatch.setattr(review, "async_get_review", counted)
    await c.async_review()
    freezer.move_to("2026-03-10 14:30:00+00:00")
    assert (await c.async_review())["until"] == "2026-03-09" and calls == [2026]
    freezer.move_to("2026-03-10 23:05:00+00:00")  # five past midnight: the last hour is not there yet
    assert (await c.async_review())["until"] == "2026-03-09"
    freezer.move_to("2026-03-10 23:15:00+00:00")
    assert (await c.async_review())["until"] == "2026-03-10" and calls == [2026, 2026]


async def test_the_panel_asks_for_a_year(hass: HomeAssistant, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "home_energy_center/review", "year": 2020})
    got = (await client.receive_json())["result"]
    assert got["available"] and got["years"][0] == got["years"][1] == got["year"]
    await client.send_json_auto_id({"type": "home_energy_center/review", "year": "x"})
    assert not (await client.receive_json())["success"]


async def test_without_statistics(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-03-10 11:30:00+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    got = await entry.runtime_data.async_review()
    assert got["available"] and got["total"] is None and got["days"] == []
