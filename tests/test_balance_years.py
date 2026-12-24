"""Earlier months and years of the balance, and the same period a year before."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.balance import before_totals, period_span, year_earlier
from custom_components.home_energy_center.const import DOMAIN

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def test_the_span_of_a_month_or_year() -> None:
    now = datetime(2026, 2, 14, 12, tzinfo=TZ)
    day = lambda *a: datetime(*a, tzinfo=TZ)  # noqa: E731
    assert period_span("month", 0, now, TZ) == (day(2026, 2, 1), day(2026, 3, 1))
    assert period_span("month", -2, now, TZ) == (day(2025, 12, 1), day(2026, 1, 1))
    assert period_span("month", -14, now, TZ) == (day(2024, 12, 1), day(2025, 1, 1))
    assert period_span("year", -3, now, TZ) == (day(2023, 1, 1), day(2024, 1, 1))
    assert year_earlier(day(2028, 2, 29, 7)) == day(2027, 2, 28, 7)


def test_a_half_recorded_year_is_not_compared() -> None:
    full = {"hours": 8760, "house_kwh": 1, "pv_kwh": 1, "grid_import_kwh": 1, "net_cost_eur": 1, "self_sufficiency": 0.5}
    assert before_totals(full, {**full, "hours": 8700}, "2024")["label"] == "2024"
    assert before_totals(full, {**full, "hours": 2900}, "2024") is None
    # February beside January: shorter, but nothing is missing.
    jan, feb = {**full, "hours": 744}, {**full, "hours": 672}
    assert before_totals(jan, feb, "2026-02") is None and before_totals(jan, feb, "2026-02", 28 / 31)["label"] == "2026-02"
    # A car figure that lacks months is no figure to compare with.
    assert before_totals(full, {**full, "ev_kwh": 5, "ev_without": ["2024-02"]}, "2024")["ev_kwh"] is None
    assert before_totals(None, full, "2024") is None and before_totals(full, None, "2024") is None


async def test_stepping_back_through_the_years(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.roof", "0", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={
        "grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "price": 40, "feed_in": 8,
        "tariff_from": "2026-01-01", "tariffs": [{"price": 30}]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    start = datetime(2024, 11, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    end = dt_util.utcnow().replace(minute=0)
    # 1 kW from the grid up to 2025, 2 kW since 2026; the sun gives 500 W throughout.
    turn = datetime(2026, 1, 1, tzinfo=TZ)
    times = [start + timedelta(hours=i) for i in range(int((end - start) / timedelta(hours=1)))]
    for eid, value in (("sensor.grid", lambda t: 2000.0 if t >= turn else 1000.0), ("sensor.roof", lambda t: 500.0)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                                 "statistic_id": eid, "unit_of_measurement": "W"},
                          [{"start": t, "mean": value(t), "min": value(t), "max": value(t)} for t in times])
    await async_wait_recording_done(hass)
    coordinator = entry.runtime_data
    coordinator._balance = None  # worked out before there was anything

    async def ask(unit: str, offset: int = 0) -> dict:
        return await coordinator.async_balance_period(unit, offset)

    assert (await coordinator.async_balance())["first_month"] == "2024-11"

    year = await ask("year", -1)
    assert year["label"] == "2025" and year["period"]["hours"] == 8760
    assert [x["k"] for x in year["period"]["series"]] == [f"2025-{m:02d}" for m in range(1, 13)]
    assert year["period"]["import_cost_eur"] == 2628.0  # at the tariff of that year, not today's
    assert year["before"] is None  # two months of 2024 are no year

    month = await ask("month", -3)
    assert month["label"] == "2025-12" and len(month["period"]["series"]) == 31
    assert month["before"]["label"] == "2024-12" and month["before"]["grid_import_kwh"] == 744.0

    # The month before it: December against November, February against the longer January.
    assert month["prev"]["label"] == "2025-11" and month["prev"]["grid_import_kwh"] == 720.0
    assert (await ask("month", -1))["prev"]["grid_import_kwh"] == 1488.0
    # The running month: February up to the same day and hour, 9 days and 12 hours.
    now = await ask("month")
    assert now["prev"]["label"] == "2026-02" and now["prev"]["hours"] == 9 * 24 + 12
    assert (await ask("month", -16))["prev"] is None  # the first month has none before it

    running = await ask("year")
    assert "prev" not in running
    assert running["period"] is None and running["before"]["label"] == "2025"
    # Up to the same hour of the same day: 68 days and 12 hours.
    assert running["before"]["hours"] == 68 * 24 + 12 and running["before"]["grid_import_kwh"] == 1644.0

    for unit, offset in (("year", -3), ("month", -17), ("year", -600)):
        gone = await ask(unit, offset)
        assert gone["available"] is True and gone["period"] is None and gone["before"] is None


async def test_an_earlier_year_is_read_once(hass: HomeAssistant, freezer, monkeypatch) -> None:
    from custom_components.home_energy_center import balance

    freezer.move_to("2026-12-09 18:20:00+00:00")
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async def first(*_):
        return "2020-01"

    monkeypatch.setattr(balance, "async_first_month", first)
    coordinator = entry.runtime_data
    coordinator._balance = None
    one = await coordinator.async_balance_period("year", -1)
    assert await coordinator.async_balance_period("year", -1) is one
    freezer.move_to("2026-12-09 19:11:00+00:00")
    assert await coordinator.async_balance_period("year", -1) is not one


async def test_the_panel_asks_for_a_period(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/balance_period", "unit": "year", "offset": -1})
    got = (await client.receive_json())["result"]
    assert got == {"available": True, "unit": "year", "label": str(dt_util.now().year - 1), "period": None, "before": None, "first_month": None, "archive": "none"}
    await client.send_json_auto_id({"type": "home_energy_center/balance_period", "unit": "year", "offset": 1})
    assert (await client.receive_json())["success"] is False


async def test_stepping_back_to_any_day(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set("sensor.roof", "0", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "price": 40, "feed_in": 8})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    start = datetime(2026, 2, 1, tzinfo=TZ).astimezone(dt_util.UTC)
    times = [start + timedelta(hours=i) for i in range(int((dt_util.utcnow().replace(minute=0) - start) / timedelta(hours=1)))]
    for eid, watts in (("sensor.grid", 1000.0), ("sensor.roof", 500.0)):
        import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                                 "statistic_id": eid, "unit_of_measurement": "W"},
                          [{"start": t, "mean": watts, "min": watts, "max": watts} for t in times])
    await async_wait_recording_done(hass)
    entry.runtime_data._balance = None
    from datetime import date

    got = await entry.runtime_data.async_balance_day(date(2026, 2, 14))
    assert got["available"] and got["day"] == "2026-02-14" and got["first_day"] == "2026-02-01"
    assert len(got["hours"]) == 24 and got["total"]["hours"] == 24 and got["total"]["grid_import_kwh"] == 24.0
    assert await entry.runtime_data.async_balance_day(date(2026, 2, 14)) is got
    assert (await entry.runtime_data.async_balance_day(date(2026, 3, 20)))["total"] is None  # not yet

    # Before the first month and beyond today: answered empty, without a query and without a cache entry.
    kept = len(entry.runtime_data._days[1])
    for odd in (date(1, 1, 1), date(2000, 1, 1), date(2026, 1, 31), date(9999, 12, 31)):
        got = await entry.runtime_data.async_balance_day(odd)
        assert got["available"] and got["total"] is None and got["hours"] == [] and got["day"] == odd.isoformat()
    assert len(entry.runtime_data._days[1]) == kept


async def test_earlier_days_kept_are_capped(hass: HomeAssistant, freezer, monkeypatch) -> None:
    from datetime import date
    from custom_components.home_energy_center.coordinator import charges

    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data

    async def fake_balance():
        coordinator._balance = ("k", {})
        return {"available": True, "first_month": "2026-01"}

    async def fake_day(hass_, coord, day, balance):
        return {"day": day.isoformat()}

    monkeypatch.setattr(coordinator, "async_balance", fake_balance)
    monkeypatch.setattr(charges, "async_get_day", fake_day)
    monkeypatch.setattr(charges, "MAX_DAYS_KEPT", 3)
    for d in range(1, 8):
        await coordinator.async_balance_day(date(2026, 2, d))
    assert list(coordinator._days[1]) == [date(2026, 2, 5), date(2026, 2, 6), date(2026, 2, 7)]
