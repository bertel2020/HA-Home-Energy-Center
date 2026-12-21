"""Years of the balance with the early months from Zeitarchiv."""

import asyncio
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.longterm import SUMS, Archive, View, archive_month, closed, merge, month_start, next_month, same_zone

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")
ROW = {"pv": 200.0, "house": 400.0, "import": 250.0, "export": 40.0, "battery_in": 30.0, "battery_out": 25.0,
       "import_cost": 75.0, "avoided_cost": 48.0, "feed_in": 3.2}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


class Failed(Exception):
    def __init__(self, status: int, route_missing: bool = False) -> None:
        super().__init__(status)
        self.status, self.route_missing = status, route_missing


class ZeitarchivAuthError(Exception):
    """Named like its client's, which is how the token turned down is told."""


class Client:
    """Zeitarchiv's client: ROW for every month since 21 November 2023."""

    def __init__(self, currency: str = "EUR") -> None:
        self.asked: list[int] = []
        self.error: Exception | None = None
        self.fail_years: set[int] = set()
        self.lacks: set[str] = set()  # months it has no row for
        self.cars: list[tuple[str, int]] = []  # what was asked of the wallbox's meter
        self.car: dict[str, float | None] = {}  # its month -> kWh; 50 where not named, None where it has nothing
        self.car_status = "ok"
        self.car_error: Exception | None = None
        self.odd_rows: list = []
        self.tz: str | None = None
        self.spec: Any = 1
        self.rows_as: str | None = None  # a key of the rows under another name
        self.currency = currency
        self.first = date(2023, 11, 21)  # the first day it has

    def get_energy(self, entity_ids: list[str], resolution: str, start: str, end: str, tz: str | None = None) -> dict:
        """The one route for counters: here its month resolution for one year of one meter."""
        assert resolution == "month" and len(entity_ids) == 1 and end == f"{int(start[:4]) + 1}-01"
        entity_id, year = entity_ids[0], int(start[:4])
        self.cars.append((entity_id, year))
        if self.car_error:
            raise self.car_error
        if self.car_status != "ok":
            return {"spec_version": 1, "tz": "UTC", "unit": "kWh", "resolution": resolution, "buckets": [],
                    "entities": {entity_id: {"status": self.car_status, "values": [], "complete": []}}}
        labels = [f"{year}-{m:02d}" for m in range(1, 13)]
        return {"spec_version": 1, "tz": "UTC", "unit": "kWh", "resolution": resolution, "buckets": labels,
                "entities": {entity_id: {"status": "ok", "source_unit": "kWh", "values": [self.car.get(m, 50.0) for m in labels],
                                         "complete": [True] * 12}}}

    def get_energy_months(self, year: int) -> dict:
        self.asked.append(year)
        if self.error or year in self.fail_years:
            raise self.error or OSError("gone")
        now = dt_util.now()
        months = [f"{year}-{m:02d}" for m in range(1, 13) if (self.first.year, self.first.month) <= (year, m) <= (now.year, now.month)]
        rows = [{"month": m, **ROW} for m in months if m not in self.lacks] + self.odd_rows
        if self.rows_as:
            rows = [{("verbrauch" if k == "house" else k): v for k, v in r.items()} for r in rows]
        return {"spec_version": self.spec, "new_field": 1, "currency": self.currency, "first_day": self.first.isoformat(), "year": year, "tz": self.tz, "months": rows}


def za(archive: dict) -> dict:
    """Where the months came from, without the list of every one."""
    return {k: archive[k] for k in ("from", "to", "all")}


def zeitarchiv(hass: HomeAssistant, client, state=ConfigEntryState.LOADED) -> MockConfigEntry:
    other = MockConfigEntry(domain="zeitarchiv", state=state)
    other.runtime_data = SimpleNamespace(client=client)
    other.add_to_hass(hass)
    return other


def test_a_month_of_zeitarchiv_in_the_figures_of_the_balance() -> None:
    m = archive_month({"month": "2023-11", **ROW}, date(2023, 11, 21), True)
    assert m["hours"] == 10 * 24
    assert m["net_cost_eur"] == pytest.approx(71.8) and m["savings_eur"] == pytest.approx(51.2)
    assert {k: m["bar"][k] for k in ("sun", "bat", "grid")} == {"sun": 125.0, "bat": 25.0, "grid": 250.0}
    # In another currency, or without a price, there are no amounts.
    assert archive_month({"month": "2023-11", **ROW}, None, False)["savings_eur"] is None
    assert archive_month({"month": "2023-11", **ROW, "avoided_cost": None}, None, True)["savings_eur"] is None
    # Nothing fed in needs no price for it.
    assert archive_month({"month": "2023-11", **ROW, "export": 0, "feed_in": None}, None, True)["savings_eur"] == 48.0
    for bad in ({"month": "2023-11"}, {"month": 3, "house": 1}, {"month": "2023-11", "house": "x"}):
        assert archive_month(bad, None, True) is None


def test_what_the_battery_took_from_the_grid_is_not_the_houses() -> None:
    # 30 kWh went into the battery, 10 of them from the sun, so 20 came from the grid and did not run the house.
    m = archive_month({"month": "2023-11", **ROW, "pv": 10.0, "export": 0.0, "feed_in": None}, None, True)
    assert m["own_kwh"] == pytest.approx(170.0)
    assert {k: m["bar"][k] for k in ("sun", "bat", "grid")} == {"sun": 145.0, "bat": 25.0, "grid": 230.0}
    assert sum(m["bar"][k] for k in ("sun", "bat", "grid")) == m["house_kwh"]
    # More than the grid gave cannot have come from it, and a sunny month charges from the sun alone.
    assert archive_month({"month": "2023-11", **ROW, "import": 5.0, "pv": 0.0}, None, True)["own_kwh"] == pytest.approx(400.0)
    assert archive_month({"month": "2023-11", **ROW}, None, True)["own_kwh"] == pytest.approx(150.0)


def test_a_sum_without_one_price_is_no_sum() -> None:
    a = archive_month({"month": "2023-11", **ROW}, None, True)
    b = archive_month({"month": "2023-12", **ROW, "import_cost": None}, None, True)
    both = merge(None, [a, b])
    assert both["house_kwh"] == 800 and both["self_sufficiency"] == 0.375 and both["savings_eur"] == 102.4
    assert both["import_cost_eur"] is None and both["net_cost_eur"] is None
    assert za(both["archive"]) == {"from": "2023-11", "to": "2023-12", "all": True}
    assert merge(None, []) is None and merge(a, []) is a
    # What is priced still adds up, with the number of months that are not: "at least", not the sum.
    assert both["partial"] == {"import_cost_eur": {"eur": 75.0, "months": 1}, "net_cost_eur": {"eur": 71.8, "months": 1}}
    c = archive_month({"month": "2024-01", **ROW, "avoided_cost": None}, None, True)
    gap = merge(None, [a, c])
    assert gap["savings_eur"] is None and gap["partial"]["savings_eur"] == {"eur": 51.2, "months": 1}
    assert merge(None, [a])["partial"] == {}
    # No month with a price, no "at least" either; and an own part with a gap of its own is no base for one.
    assert "savings_eur" not in merge(None, [c])["partial"]
    own = {k: 1.0 for k in SUMS} | {"hours": 24, "self_sufficiency": 0.5, "price_est_hours": 0, "savings_eur": None, "net_cost_eur": 1.0, "import_cost_eur": 1.0, "feed_in_eur": 1.0, "self_consumption": None, "series": []}
    assert "savings_eur" not in merge(own, [a])["partial"]
    assert next_month("2024-12") == "2025-01" and next_month("2024-08") == "2024-09"


async def _setup(hass: HomeAssistant, freezer, start: datetime | None, hole: tuple[datetime, datetime] | None = None, today: str = "2026-03-10 11:30:00+00:00", keep=None):
    await hass.config.async_set_time_zone("Europe/Berlin")
    await hass.config.async_update(currency="EUR")
    freezer.move_to(today)
    for eid, w in (("sensor.grid", "100"), ("sensor.roof", "0")):
        hass.states.async_set(eid, w, {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "price": 30, "feed_in": 8})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if start:
        # 1 kW from the grid and 500 W from the sun, all the time.
        begin, end = start.astimezone(dt_util.UTC), dt_util.utcnow().replace(minute=0)
        times = [begin + timedelta(hours=i) for i in range(int((end - begin) / timedelta(hours=1)))]
        times = [t for t in times if (not hole or not hole[0] <= t < hole[1]) and (not keep or keep(t))]
        for eid, value in (("sensor.grid", 1000.0), ("sensor.roof", 500.0)):
            import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
                                     "statistic_id": eid, "unit_of_measurement": "W"},
                              [{"start": t, "mean": value, "min": value, "max": value} for t in times])
    await async_wait_recording_done(hass)
    entry.runtime_data._balance = None
    entry.runtime_data.longterm.archive.waits = ()  # a busy app is not waited for: the clock stands still here
    return entry.runtime_data


async def test_early_months_come_from_zeitarchiv(hass: HomeAssistant, freezer) -> None:
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))

    got = await c.async_balance_years()
    assert got["archive"] == "ok" and got["first_day"] == "2023-11-21"
    assert [y["year"] for y in got["years"]] == [2023, 2024, 2025, 2026]
    y23, y24, y25, y26 = got["years"]
    assert za(y23["archive"]) == {"from": "2023-11", "to": "2023-12", "all": True} and y23["house_kwh"] == 800
    # January to August from Zeitarchiv, then 122 days (and the hour of the clock change) at 1.5 kW.
    assert za(y24["archive"]) == {"from": "2024-01", "to": "2024-08", "all": False}
    assert y24["house_kwh"] == 8 * 400 + (122 * 24 + 1) * 1.5
    assert [x["k"] for x in y24["series"]] == [f"2024-{m:02d}" for m in range(1, 13)]
    assert y25["archive"] is None and y26["archive"] is None and y25["house_kwh"] == 8760 * 1.5
    assert client.asked == [2024, 2023]  # only what Home Assistant does not have

    year = await c.async_balance_period("year", -2)
    assert year["period"]["house_kwh"] == y24["house_kwh"] and year["first_month"] == "2023-11"
    assert year["period"]["ev_kwh"] is None and year["before"] is None  # 2023 is no whole year
    month = await c.async_balance_period("month", -20)
    assert month["label"] == "2024-07" and month["period"]["archive"]["all"] and month["period"]["savings_eur"] == 51.2
    assert (await c.async_balance_period("year", -1))["before"]["label"] == "2024"
    assert (await c.async_balance_period("year", -4))["period"] is None
    assert client.asked == [2024, 2023]


async def test_a_month_home_assistant_has_in_part_comes_whole(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2025, 11, 20, 8, tzinfo=TZ))
    got = await c.async_balance_years()
    y25 = got["years"][2]
    assert y25["archive"]["to"] == "2025-11" and y25["house_kwh"] == 11 * 400 + 744 * 1.5
    assert (await c.async_balance_period("month", -4))["period"]["house_kwh"] == 400


async def test_a_month_with_a_gap_in_the_statistics_comes_from_zeitarchiv(hass: HomeAssistant, freezer) -> None:
    client = Client()
    zeitarchiv(hass, client)
    # September to the day before yesterday, but of December only the first four days.
    c = await _setup(hass, freezer, datetime(2025, 9, 1, tzinfo=TZ), (datetime(2025, 12, 5, tzinfo=TZ), datetime(2026, 1, 1, tzinfo=TZ)))
    got = await c.async_balance_years()
    y25, y26 = got["years"][2], got["years"][3]
    assert y25["archive"]["fill"] == ["2025-12"]
    # September to November and the 4 days are not counted twice: the month comes whole from Zeitarchiv.
    assert y25["house_kwh"] == pytest.approx(8 * 400 + 400 + (91 * 24 + 1) * 1.5, abs=2)
    assert y25["archive"]["keys"][-1] == "2025-12" and y25["archive"]["to"] == "2025-08"
    assert [x["k"] for x in y25["series"]] == [f"2025-{m:02d}" for m in range(1, 13)]
    assert y26["archive"] is None and c.longterm.info()["filled_months"] == ["2025-12"]
    month = await c.async_balance_period("month", -3)
    assert month["label"] == "2025-12" and month["period"]["house_kwh"] == 400 and month["period"]["archive"]["all"]
    assert (await c.async_balance_period("month", -4))["period"].get("archive") is None  # November is its own


async def test_the_year_before_is_not_compared_with_a_gap_month_taken_whole(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    # March 2025 is a gap; it is 30 March 2026 now, and 30 days of last March cannot be had from a whole month
    # (87 days of this year against 90 would pass for the same span).
    c = await _setup(hass, freezer, datetime(2025, 1, 1, tzinfo=TZ), (datetime(2025, 3, 5, tzinfo=TZ), datetime(2025, 4, 1, tzinfo=TZ)),
                     "2026-03-30 11:30:00+00:00")
    assert c.longterm.info()["filled_months"] == []  # not looked at before the balance is
    running = await c.async_balance_period("year", 0)
    assert c.longterm.info()["filled_months"] == ["2025-03"]
    assert running["before"] is None
    assert (await c.async_balance_period("year", -1))["period"]["archive"]["fill"] == ["2025-03"]


async def test_a_gap_year_that_cannot_be_read_does_not_cost_the_early_months(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.fail_years = {2026}
    zeitarchiv(hass, client)
    # A gap in February of this year, which Zeitarchiv cannot give now; the months before Home Assistant it can.
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ), (datetime(2026, 2, 5, tzinfo=TZ), datetime(2026, 3, 1, tzinfo=TZ)))
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and c.longterm.archive.partial
    assert [y["year"] for y in got["years"]] == [2023, 2024, 2025, 2026]
    assert za(got["years"][1]["archive"]) == {"from": "2024-01", "to": "2024-08", "all": False}
    assert got["years"][3]["archive"] is None  # February stays the own one


async def test_a_month_with_one_hour_a_day_is_a_gap(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    # December has data every day, but at noon only: a day with one hour is no day.
    thin = lambda t: not (t.astimezone(TZ).strftime("%Y-%m") == "2025-12" and t.astimezone(TZ).hour != 12)  # noqa: E731
    c = await _setup(hass, freezer, datetime(2025, 9, 1, tzinfo=TZ), keep=thin)
    await c.async_balance_years()
    assert c.longterm.info()["filled_months"] == ["2025-12"]


def test_the_sign_hint_of_the_own_hours_stays_in_a_merged_year() -> None:
    a = archive_month({"month": "2025-12", **ROW}, None, True)
    own = {k: 1.0 for k in SUMS} | {"hours": 24, "self_sufficiency": 0.5, "price_est_hours": 0, "savings_eur": 1.0, "net_cost_eur": 1.0, "import_cost_eur": 1.0,
                                    "feed_in_eur": 1.0, "self_consumption": None, "series": [], "battery_sign_suspect": True}
    assert merge(own, [a], frozenset({"2025-12"}))["battery_sign_suspect"] is True
    assert merge({**own, "battery_sign_suspect": False}, [a])["battery_sign_suspect"] is False and merge(None, [a])["battery_sign_suspect"] is False


def test_months_that_only_fill_a_gap_leave_the_tariff_comparison_of_the_own_hours() -> None:
    a = archive_month({"month": "2025-12", **ROW}, None, True)
    b = archive_month({"month": "2024-01", **ROW}, None, True)
    own = {k: 1.0 for k in SUMS} | {"hours": 24, "self_sufficiency": 0.5, "price_est_hours": 0, "savings_eur": 1.0, "net_cost_eur": 1.0, "import_cost_eur": 1.0,
                                    "feed_in_eur": 1.0, "self_consumption": None, "series": [], "dynamic": {"hours": 24, "difference_eur": -1.0},
                                    "ev_kwh": 120.0, "ev_cost_eur": 30.0, "ev_ct_kwh": 25.0}
    kept = merge(own, [a], frozenset({"2025-12"}))
    assert kept["dynamic"] == {"hours": 24, "difference_eur": -1.0}
    # The car is at least what the own hours had, and the month it lacks is named.
    assert (kept["ev_kwh"], kept["ev_cost_eur"], kept["ev_ct_kwh"], kept["ev_without"]) == (120.0, 30.0, 25.0, ["2025-12"])
    for gone in (merge(own, [a, b], frozenset({"2025-12"})), merge(own, [a]), merge(None, [a], frozenset({"2025-12"}))):
        # A part of the year before Home Assistant has no car and no comparison; nor has a year without own statistics.
        assert gone["dynamic"] is None and gone["ev_kwh"] is None and gone["ev_without"] is None


async def test_a_gap_zeitarchiv_has_no_month_for_stays_the_own_one(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.lacks = {"2025-12"}
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 9, 1, tzinfo=TZ), (datetime(2025, 12, 5, tzinfo=TZ), datetime(2026, 1, 1, tzinfo=TZ)))
    got = await c.async_balance_years()
    assert c.longterm.info()["filled_months"] == [] and got["years"][2]["archive"]["fill"] == []
    # What Home Assistant has stays (September to 4 December, with the hour of the clock change), and January to August are Zeitarchiv's.
    assert got["years"][2]["house_kwh"] == pytest.approx(8 * 400 + (95 * 24 + 1) * 1.5, abs=2)


@pytest.mark.parametrize(("missing", "gap"), [(74, False), (75, True)])
async def test_a_month_is_a_gap_below_nine_tenths_of_its_hours(hass: HomeAssistant, freezer, missing, gap) -> None:
    zeitarchiv(hass, Client())
    # January 2026 has 744 hours; 90 % of them are 669.6.
    c = await _setup(hass, freezer, datetime(2025, 9, 1, tzinfo=TZ),
                     (datetime(2026, 1, 10, tzinfo=TZ), datetime(2026, 1, 10, tzinfo=TZ) + timedelta(hours=missing)))
    await c.async_balance_years()
    assert c.longterm.info()["filled_months"] == (["2026-01"] if gap else [])


async def test_statistics_begun_this_year(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2026, 3, 1, tzinfo=TZ))
    running = await c.async_balance_period("year", 0)
    assert za(running["period"]["archive"]) == {"from": "2026-01", "to": "2026-02", "all": False} and running["before"] is None
    assert running["period"]["house_kwh"] == 800 + (9 * 24 + 12) * 1.5
    assert (await c.async_balance_period("month", 0))["period"] is None


async def test_without_zeitarchiv_the_years_are_the_own_ones(hass: HomeAssistant, freezer) -> None:
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == "none" and got["first_day"] == "2025-02-01"
    assert [(y["year"], y["archive"]) for y in got["years"]] == [(2025, None), (2026, None)]


@pytest.mark.parametrize(("error", "state"), [
    (Failed(409), "setup"), (Failed(404, True), "outdated"), (Failed(429), "busy"), (ZeitarchivAuthError("token"), "auth"),
    (OSError("gone"), "offline")])
async def test_no_answer_leaves_the_own_years(hass: HomeAssistant, freezer, error, state) -> None:
    client = Client()
    client.error = error
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == state and [y["year"] for y in got["years"]] == [2025, 2026]
    # Asked again after a while, and what was worked out without it is void.
    client.error = None
    assert (await c.async_balance_years())["archive"] == state
    c.longterm.archive._at -= 121
    assert [y["year"] for y in (await c.async_balance_years())["years"]] == [2023, 2024, 2025, 2026]
    # Once read, a pause in the connection takes nothing away.
    client.error = OSError("gone")
    c.longterm.archive._at -= 7 * 3600
    assert (await c.async_balance_years())["archive"] == "ok"


async def test_an_older_or_stopped_zeitarchiv(hass: HomeAssistant, freezer) -> None:
    other = zeitarchiv(hass, SimpleNamespace())
    c = await _setup(hass, freezer, None)
    assert (await c.async_balance_years())["archive"] == "outdated"
    other.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    c.longterm.archive._at -= 121
    assert await c.async_balance_years() == {"available": True, "first_day": None, "years": [], "archive": "offline", "archive_partial": False, "archive_tz": None}


async def test_amounts_in_another_currency_stay_out(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client("CHF"))
    c = await _setup(hass, freezer, datetime(2025, 1, 1, tzinfo=TZ))
    years = (await c.async_balance_years())["years"]
    assert years[0]["savings_eur"] is None and years[0]["house_kwh"] == 800 and years[-1]["savings_eur"] is not None


async def test_the_panel_asks_for_the_years(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/balance_years"})
    assert (await client.receive_json())["result"] == {"available": True, "first_day": None, "years": [], "archive": "none", "archive_partial": False, "archive_tz": None}


def test_an_odd_row_is_skipped_not_taken_for_an_error() -> None:
    for bad in ("text", None, {"month": "2026-13", "house": 1}, {"month": "20xx-01", "house": 1}, {"month": "2026-1", "house": 1}):
        assert archive_month(bad, None, True) is None


def test_the_month_an_end_lies_in_counts_unless_it_just_begins() -> None:
    held = {k: {"k": k} for k in ("2026-10", "2026-11", "2026-12", "2027-01")}
    lt = View("2027-01", None, held, None, "ok", 0, None)
    start = month_start("2026-10")
    keys = lambda end: [m["k"] for m in lt.months(start, end)]  # noqa: E731
    assert keys(month_start("2026-12")) == ["2026-10", "2026-11"]  # a span that ends where December begins
    assert keys(month_start("2026-12") + timedelta(days=15, hours=12)) == ["2026-10", "2026-11", "2026-12"]
    lt.cut = "2026-12"
    assert keys(month_start("2027-01")) == ["2026-10", "2026-11"]  # the own statistics have the rest


async def test_without_statistics_the_running_month_comes_from_zeitarchiv(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, None)
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and got["years"][-1]["year"] == 2026
    assert za(got["years"][-1]["archive"]) == {"from": "2026-01", "to": "2026-03", "all": True}
    assert got["years"][-1]["house_kwh"] == 3 * 400
    month = await c.async_balance_period("month", 0)
    assert month["period"]["house_kwh"] == 400 and month["period"]["archive"]["to"] == "2026-03"


async def test_statistics_begun_in_the_running_month_leave_no_gap(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2026, 3, 5, tzinfo=TZ))
    year = (await c.async_balance_years())["years"][-1]
    # The whole of March from Zeitarchiv, since the own statistics lack its first days.
    assert za(year["archive"]) == {"from": "2026-01", "to": "2026-03", "all": True} and year["house_kwh"] == 3 * 400


async def test_one_odd_row_does_not_cost_the_months(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.odd_rows = ["text", {"month": "2026-13", **ROW}, {"month": "20xx-01", **ROW}]
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and [y["year"] for y in got["years"]] == [2023, 2024, 2025, 2026]


async def test_an_older_year_that_fails_keeps_the_newer_ones(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.fail_years = {2023}
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and [y["year"] for y in got["years"]] == [2024, 2025, 2026]
    assert c.longterm.archive.partial and got["archive_partial"]  # the panel says that years may be missing
    # Asked again soon, not after hours; then the missing year comes in.
    client.fail_years = set()
    c.longterm.archive._at -= 121
    assert [y["year"] for y in (await c.async_balance_years())["years"]] == [2023, 2024, 2025, 2026]
    assert not c.longterm.archive.partial
    # A failing second read takes nothing of what was read.
    client.error = OSError("gone")
    c.longterm.archive._at -= 7 * 3600
    assert [y["year"] for y in (await c.async_balance_years())["years"]] == [2023, 2024, 2025, 2026]


async def test_retry_asks_again_at_once(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.error = OSError("gone")
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    assert (await c.async_balance_years())["archive"] == "offline"
    client.error = None
    assert (await c.async_balance_years())["archive"] == "offline"  # not yet: it just failed
    got = await c.async_balance_years(retry=True)
    assert got["archive"] == "ok" and got["years"][0]["year"] == 2023
    # Nothing to retry once all is well.
    asked = len(client.asked)
    await c.async_balance_years(retry=True)
    assert len(client.asked) == asked


async def test_the_panel_can_ask_for_a_retry(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/balance_years", "retry": True})
    assert (await client.receive_json())["result"]["archive"] == "none"


def test_a_year_is_closed_only_a_week_into_the_next() -> None:
    assert not closed(2025, datetime(2026, 1, 7, 23, tzinfo=TZ)) and closed(2025, datetime(2026, 1, 8, tzinfo=TZ))
    assert not closed(2026, datetime(2026, 12, 31, tzinfo=TZ))


def test_zones_that_cut_the_months_alike_are_one() -> None:
    now = datetime(2026, 3, 10, tzinfo=TZ)
    assert same_zone("Europe/Berlin", "Europe/Berlin", now) and same_zone("Europe/Berlin", "Europe/Vienna", now)
    assert not same_zone("Europe/Berlin", "UTC", now) and not same_zone("Europe/Berlin", "America/New_York", now)
    assert not same_zone("Europe/Berlin", "Nowhere/Land", now)


@pytest.mark.parametrize(("zone", "warned"), [(None, None), ("Europe/Berlin", None), ("Europe/Vienna", None), ("America/New_York", "America/New_York")])
async def test_another_time_zone_is_said(hass: HomeAssistant, freezer, zone, warned) -> None:
    client = Client()
    client.tz = zone
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    assert (await c.async_balance_years())["archive_tz"] == warned


async def test_closed_years_are_kept_and_not_asked_again(hass: HomeAssistant, freezer, hass_storage) -> None:
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    first = await c.async_balance_years()
    assert client.asked == [2024, 2023]
    # Read again after the hours it is kept: all of it is closed, so nothing is asked.
    c.longterm.archive._at -= 7 * 3600
    again = await c.async_balance_years()
    assert client.asked == [2024, 2023] and again["years"] == first["years"]
    # It survives a restart: a new archive reads from the store.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    assert set(hass_storage["home_energy_center.zeitarchiv_years"]["data"]["years"]) == {"2023", "2024"}
    fresh = Archive(hass)
    await fresh.async_load("2024-09")
    assert client.asked == [2024, 2023] and fresh.state == "ok" and "2024-01" in fresh.months and fresh.first_day == date(2023, 11, 21)
    # A month later still nothing: a closed year is kept for good.
    freezer.tick(timedelta(days=31))
    c.longterm.archive._at -= 7 * 3600
    await c.async_balance_years()
    # (The statistics end on 10 March, so March, over by now, is a gap that Zeitarchiv's later years are read for.)
    assert client.asked == [2024, 2023, 2026, 2025]
    # Read anew only when the person asks for it, a retry after a failure included.
    client.error = OSError("gone")
    c.longterm.archive._at -= 7 * 3600
    await c.async_balance_years()  # still holds what was read
    client.error = None
    c.longterm.archive.state = "offline"
    await c.async_balance_years(retry=True)
    assert client.asked[-4:] == [2026, 2025, 2024, 2023]


async def test_the_panel_reads_the_closed_years_anew_on_request(hass: HomeAssistant, freezer) -> None:
    """A tariff changed in Zeitarchiv changes the amounts of years that are kept for good: the person can have them read again."""
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    await c.async_balance_years()
    assert client.asked == [2024, 2023]
    await c.async_balance_years(retry=True)  # all is well: nothing to retry
    assert client.asked == [2024, 2023]
    got = await c.async_balance_years(refresh=True)
    assert client.asked == [2024, 2023, 2024, 2023] and got["archive"] == "ok" and got["years"][0]["year"] == 2023
    # And once more nothing, until it is asked for again.
    c.longterm.archive._at -= 7 * 3600
    await c.async_balance_years()
    assert client.asked == [2024, 2023, 2024, 2023]


async def test_kept_years_of_another_zeitarchiv_are_not_used(hass: HomeAssistant, freezer, hass_storage) -> None:
    hass_storage["home_energy_center.zeitarchiv_years"] = {"version": 1, "key": "home_energy_center.zeitarchiv_years", "data": {
        "entry": "someone-else", "spec": 1, "years": {"2024": {"at": dt_util.utcnow().timestamp(), "got": {"spec_version": 1, "first_day": "2023-11-21", "months": [{"month": "2024-02", **ROW, "house": 9999.0}]}}}}}
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    await c.async_balance_years()
    assert client.asked == [2024, 2023] and c.longterm.archive.months["2024-02"]["house_kwh"] == 400


async def test_the_pause_after_a_failure_grows(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.error = OSError("gone")
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    archive = c.longterm.archive
    await c.async_balance_years()
    asked = len(client.asked)
    archive._at -= 21  # 20 s after the first failure it is asked again
    await c.async_balance_years()
    assert len(client.asked) > asked and archive.fails == 2
    asked = len(client.asked)
    archive._at -= 21  # after the second one 40 s are waited
    await c.async_balance_years()
    assert len(client.asked) == asked
    archive._at -= 20
    await c.async_balance_years()
    assert len(client.asked) > asked and archive.fails == 3
    client.error = None
    archive._at -= 81
    assert (await c.async_balance_years())["archive"] == "ok" and archive.fails == 0


@pytest.mark.parametrize("error", [Failed(429), ZeitarchivAuthError("token")])
async def test_a_busy_or_unwilling_zeitarchiv_takes_nothing_away(hass: HomeAssistant, freezer, error) -> None:
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    assert (await c.async_balance_years())["archive"] == "ok"
    client.error = error
    c.longterm.archive._at -= 7 * 3600
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and [y["year"] for y in got["years"]] == [2023, 2024, 2025, 2026]


@pytest.mark.parametrize(("spec", "state"), [(1, "ok"), (2, "ok"), (7, "ok"), (0, "outdated"), ("1", "outdated"), (None, "outdated"), (True, "outdated")])
async def test_a_later_version_that_only_adds_is_read(hass: HomeAssistant, freezer, spec, state) -> None:
    client = Client()
    client.spec = spec
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == state and [y["year"] for y in got["years"]] == ([2023, 2024, 2025, 2026] if state == "ok" else [2025, 2026])


async def test_rows_in_a_form_not_known_are_no_answer(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.spec = 2
    client.rows_as = "verbrauch"
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    got = await c.async_balance_years()
    assert got["archive"] == "outdated" and [y["year"] for y in got["years"]] == [2025, 2026]


async def test_where_the_statistics_begin_is_looked_up_again(hass: HomeAssistant, freezer, monkeypatch) -> None:
    from custom_components.home_energy_center import longterm  # noqa: PLC0415

    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    asked = []
    real = longterm.async_first_hour

    async def counting(hass_, conf, month):
        asked.append((conf.get("grid_power"), conf.get("house_power"), month))
        return await real(hass_, conf, month)

    monkeypatch.setattr(longterm, "async_first_hour", counting)
    lt = c.longterm
    await lt.async_prepare(c.conf, "2025-02")
    await lt.async_prepare(c.conf, "2025-02")
    assert len(asked) == 1  # kept for the next ones
    await lt.async_prepare({**c.conf, "house_power": "sensor.other"}, "2025-02")
    assert len(asked) == 2 and asked[-1][1] == "sensor.other"  # another sensor: not the same first hour
    freezer.tick(timedelta(hours=1, seconds=1))
    await lt.async_prepare({**c.conf, "house_power": "sensor.other"}, "2025-02")
    assert len(asked) == 3  # and after an hour in any case


async def test_the_report_tells_how_zeitarchiv_went(hass: HomeAssistant, freezer) -> None:
    client = Client()
    client.error = Failed(503)
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    await c.async_balance_years()
    info = c.longterm.info()
    assert info["archive"]["state"] == "offline" and info["archive"]["last_error"] == "Failed 503"
    assert info["archive"]["failures_in_a_row"] == 1 and info["archive"]["months"]["count"] == 0
    client.error = None
    c.longterm.archive._at -= 21
    await c.async_balance_years()
    info = c.longterm.info()
    assert info["archive"]["state"] == "ok" and info["archive"]["last_error"] is None and info["archive"]["failures_in_a_row"] == 0
    months = info["archive"]["months"]
    assert months["from"] == "2023-11" and months["count"] == 16 and months["to"] == "2025-02"  # up to the month the statistics begin in
    assert info["archive"]["first_day"] == "2023-11-21" and info["own_first_day"] == "2025-02-01" and info["cut"]
    assert "token" not in str(info) and "127.0.0.1" not in str(info)


async def test_what_a_balance_is_worked_out_with_does_not_change_meanwhile(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    view = await c.longterm.async_prepare(c.conf, "2024-09")
    kept = [m["k"] for m in view.months(month_start("2024-01"), month_start("2024-09"))]
    assert kept and view.first is not None
    # The archive is read anew meanwhile, and gives nothing.
    c.longterm.archive.months, c.longterm.archive.state, c.longterm.archive.first_day = {}, "offline", None
    assert [m["k"] for m in view.months(month_start("2024-01"), month_start("2024-09"))] == kept
    assert view.archive.state == "ok" and view.first is not None


async def test_two_prepared_at_once_each_have_their_own_cut(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    early, late = await asyncio.gather(c.longterm.async_prepare(c.conf, "2024-09"), c.longterm.async_prepare(c.conf, "2025-02"))
    assert (early.cut, late.cut) == ("2024-09", "2025-02")


async def test_the_balance_does_not_wait_for_the_years(hass: HomeAssistant, freezer) -> None:
    zeitarchiv(hass, Client())
    c = await _setup(hass, freezer, datetime(2024, 9, 1, tzinfo=TZ))
    await c.async_balance()
    async with c._longterm_lock:  # years or earlier months are being added up
        c._balance = None
        got = await asyncio.wait_for(c.async_balance(), 60)
        assert got["available"]
        waiting = asyncio.create_task(c.async_balance_years())
        while not c._longterm_lock._waiters:  # the clock is frozen here: look, do not sleep
            assert not waiting.done()
            await asyncio.sleep(0)
    assert [y["year"] for y in (await asyncio.wait_for(waiting, 120))["years"]][0] == 2023


def test_the_wallbox_is_part_of_the_house_and_never_more() -> None:
    assert archive_month({"month": "2023-11", **ROW}, None, True)["ev_kwh"] is None
    m = archive_month({"month": "2023-11", **ROW}, None, True, 60.0)
    assert m["ev_kwh"] == 60.0 and m["bar"]["ev"] == 60.0 and m["house_kwh"] == 400.0
    assert archive_month({"month": "2023-11", **ROW}, None, True, 900.0)["ev_kwh"] == 400.0
    assert archive_month({"month": "2023-11", **ROW}, None, True, -3.0)["ev_kwh"] == 0.0


def test_the_car_of_the_months_in_front_adds_to_the_own_one() -> None:
    a = archive_month({"month": "2023-11", **ROW}, None, True, 60.0)
    b = archive_month({"month": "2023-12", **ROW}, None, True, 40.0)
    both = merge(None, [a, b])
    assert both["ev_kwh"] == 100.0 and both["ev_without"] is None
    assert both["ev_cost_eur"] is None and both["ev_ct_kwh"] is None
    own = {k: 1.0 for k in SUMS} | {"hours": 24, "self_sufficiency": 0.5, "price_est_hours": 0, "savings_eur": 1.0, "net_cost_eur": 1.0, "import_cost_eur": 1.0,
                                    "feed_in_eur": 1.0, "self_consumption": None, "series": [], "ev_kwh": 25.0, "ev_cost_eur": 5.0, "ev_ct_kwh": 20.0, "dynamic": {"x": 1}}
    plus = merge(own, [a, b])
    assert plus["ev_kwh"] == 125.0 and plus["ev_cost_eur"] is None and plus["ev_ct_kwh"] is None
    # A month without a figure makes it "at least", and names the month.
    c = archive_month({"month": "2024-01", **ROW}, None, True)
    least = merge(None, [a, c])
    assert least["ev_kwh"] == 60.0 and least["ev_without"] == ["2024-01"]
    # No month with a figure: no car, as before.
    assert merge(None, [c])["ev_kwh"] is None and merge(None, [c])["ev_without"] is None


async def test_the_wallbox_months_come_from_zeitarchiv_by_its_entity(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    client = Client()
    client.car = {"2024-01": 12.5, "2024-02": None}
    zeitarchiv(hass, client)
    archive = Archive(hass)
    await archive.async_load("2024-09", None, "sensor.wallbox")
    assert archive.state == "ok" and archive.months["2024-01"]["ev_kwh"] == 12.5
    assert archive.months["2024-02"]["ev_kwh"] is None and archive.months["2024-03"]["ev_kwh"] == 50.0
    assert client.cars == [("sensor.wallbox", 2024), ("sensor.wallbox", 2023)]
    assert archive.info()["car"] == {"asked": True, "months": archive.ev_months, "last_error": None}
    assert "sensor.wallbox" not in str(archive.info())
    # Without the meter nothing is asked for it.
    other = Archive(hass)
    await other.async_load("2024-09")
    assert client.cars == [("sensor.wallbox", 2024), ("sensor.wallbox", 2023)] and other.months["2024-01"]["ev_kwh"] is None


async def test_each_wallbox_meter_is_read_and_the_cars_kept_apart(hass: HomeAssistant, freezer) -> None:
    from custom_components.home_energy_center.longterm import ev_meters

    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    assert ev_meters({"ev_energy": "sensor.wallbox"}) == "sensor.wallbox" and ev_meters({}) is None
    meters = ev_meters({"ev_energy": "sensor.wallbox", "wallboxes": [{"id": "wb2", "ev_energy": "sensor.wb2"}, {"id": "wb3"}]})
    assert meters == (("", "sensor.wallbox"), ("wb2", "sensor.wb2"))
    client = Client()
    client.car = {"2024-01": 12.5}
    zeitarchiv(hass, client)
    archive = Archive(hass)
    await archive.async_load("2024-09", None, meters)
    # Both meters, each a year at a time; a month is their sum and each car apart.
    assert sorted(client.cars) == [("sensor.wallbox", 2023), ("sensor.wallbox", 2024), ("sensor.wb2", 2023), ("sensor.wb2", 2024)]
    jan = archive.months["2024-01"]
    assert jan["ev_kwh"] == 25.0 and jan["ev_by"] == {"": {"kwh": 12.5}, "wb2": {"kwh": 12.5}}
    merged = merge(None, [jan, archive.months["2024-02"]])
    assert merged["ev_by"] == {"": {"kwh": 62.5, "sun": None, "cost_eur": None}, "wb2": {"kwh": 62.5, "sun": None, "cost_eur": None}}
    # A month without them apart (a meter that has nothing then): no split for the span.
    feb = {k: v for k, v in archive.months["2024-02"].items() if k != "ev_by"}
    assert "ev_by" not in merge(None, [jan, feb])


async def test_another_meter_is_read_anew_but_the_closed_years_are_not(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    client = Client()
    zeitarchiv(hass, client)
    archive = Archive(hass)
    await archive.async_load("2024-09", None, "sensor.wallbox")
    version, asked = archive.version, list(client.asked)
    # The same meter within the hours it is kept: nothing is asked. Another one: only that, and what was worked out is void.
    await archive.async_load("2024-09", None, "sensor.wallbox")
    assert client.asked == asked and len(client.cars) == 2
    await archive.async_load("2024-09", None, "sensor.charger")
    assert client.asked == asked and client.cars[2:] == [("sensor.charger", 2024), ("sensor.charger", 2023)]
    assert archive.version > version
    # Taking the meter away takes the car away.
    await archive.async_load("2024-09", None, None)
    assert archive.months["2024-01"]["ev_kwh"] is None and len(client.cars) == 4


async def test_no_car_is_no_reason_to_lose_the_months(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    client = Client()
    client.car_error = Failed(404, route_missing=True)
    zeitarchiv(hass, client)
    archive = Archive(hass)
    await archive.async_load("2024-09", None, "sensor.wallbox")
    assert archive.state == "ok" and archive.months["2024-01"]["ev_kwh"] is None
    assert archive.ev_error == "unsupported" and client.cars == [("sensor.wallbox", 2024)]  # the app lacks the route: not asked for the older years
    # Busy, a counter it cannot tell, an answer in a version not known: the same.
    for kind in (Failed(429), OSError("gone"), ValueError("x")):
        client.car_error = kind
        again = Archive(hass)
        await again.async_load("2024-09", None, "sensor.wallbox")
        assert again.state == "ok" and again.months["2024-01"]["ev_kwh"] is None and again.ev_error
    # Busy or too slow is for a moment: asked again soon, as a year that failed. The others are not.
    for kind, soon in ((Failed(429), True), (Failed(409), True), (TimeoutError(), True), (OSError("gone"), False), (Failed(404, True), False)):
        client.car_error = kind
        soonish = Archive(hass)
        await soonish.async_load("2024-09", None, "sensor.wallbox")
        assert soonish.state == "ok" and soonish.partial is soon and soonish.fails == int(soon), kind
    client.car_error, client.car_status = None, "not_energy_counter"
    third = Archive(hass)
    await third.async_load("2024-09", None, "sensor.wallbox")
    assert third.state == "ok" and third.months["2024-01"]["ev_kwh"] is None and third.ev_error == "status not_energy_counter"


async def test_a_client_without_the_wallbox_route_is_still_a_client(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    old = Client()
    old.get_energy = None  # an integration that does not have the method yet
    zeitarchiv(hass, old)
    archive = Archive(hass)
    await archive.async_load("2024-09", None, "sensor.wallbox")
    assert archive.state == "ok" and archive.months["2024-01"]["ev_kwh"] is None and archive.ev_error == "unsupported"


async def test_the_months_come_from_the_entry_that_is_chosen(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-03-10 11:30:00+00:00")
    one, two = Client(), Client()
    first, second = zeitarchiv(hass, one), zeitarchiv(hass, two)
    archive = Archive(hass)

    await archive.async_load("2026-02", za=second.entry_id)
    assert archive.state == "ok" and two.asked and not one.asked

    # Another entry is another answer: asked again at once, not after the time a read is kept.
    two.asked.clear()
    await archive.async_load("2026-02", za=first.entry_id)
    assert one.asked and not two.asked

    await archive.async_load("2026-02")  # nothing chosen: the first one, as before
    assert archive.state == "ok"


async def test_a_chosen_entry_that_is_gone_is_offline_not_another_one(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-03-10 11:30:00+00:00")
    client = Client()
    zeitarchiv(hass, client)
    archive = Archive(hass)
    await archive.async_load("2026-02", za="gone")
    assert archive.state == "offline" and not archive.months and not client.asked


async def test_months_of_one_entry_are_not_held_for_another_that_takes_its_place(hass: HomeAssistant, freezer) -> None:
    """Nothing chosen means the first loaded entry: when that becomes another one that gives no answer, the first one's months are gone."""
    freezer.move_to("2026-03-10 11:30:00+00:00")
    one, two = Client(), Client()
    first = zeitarchiv(hass, one)
    archive = Archive(hass)
    await archive.async_load("2026-02")
    assert archive.state == "ok" and archive.months

    first.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    two.error = OSError("gone")
    zeitarchiv(hass, two)
    archive._at -= 7 * 3600  # read again
    await archive.async_load("2026-02")
    assert archive.state == "offline" and not archive.months

    # The same entry that does not answer for a while keeps what it gave.
    first.mock_state(hass, ConfigEntryState.LOADED)
    two_entry = hass.config_entries.async_entries("zeitarchiv")[1]
    two_entry.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    archive._at -= 7 * 3600
    await archive.async_load("2026-02")
    assert archive.state == "ok" and archive.months
    one.error = OSError("gone")
    archive._at -= 7 * 3600
    await archive.async_load("2026-02")
    assert archive.state == "ok" and archive.months


async def test_the_panel_can_ask_for_a_refresh(hass: HomeAssistant, hass_ws_client) -> None:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/balance_years", "refresh": True})
    assert (await client.receive_json())["result"]["archive"] == "none"


async def test_a_zeitarchiv_loaded_after_a_restart_is_asked_at_once(hass: HomeAssistant, freezer) -> None:
    """Not loaded yet when the panel first asks: no pause of minutes once it is."""
    client = Client()
    other = zeitarchiv(hass, client, state=ConfigEntryState.NOT_LOADED)
    c = await _setup(hass, freezer, datetime(2025, 2, 1, tzinfo=TZ))
    assert (await c.async_balance_years())["archive"] == "offline"
    other.mock_state(hass, ConfigEntryState.LOADED)
    got = await c.async_balance_years()
    assert got["archive"] == "ok" and got["years"][0]["year"] == 2023


async def test_an_archive_that_now_reaches_further_back_is_read_further(hass: HomeAssistant, freezer) -> None:
    """Kept years say where the archive began when they were read; a fresh answer that says earlier wins."""
    client = Client()
    zeitarchiv(hass, client)
    c = await _setup(hass, freezer, datetime(2026, 2, 1, tzinfo=TZ))
    assert [y["year"] for y in (await c.async_balance_years())["years"]] == [2023, 2024, 2025, 2026]
    assert client.asked == [2026, 2025, 2024, 2023]
    client.first = date(2022, 5, 1)  # history imported later
    c.longterm.archive._at -= 7 * 3600
    got = await c.async_balance_years()
    assert [y["year"] for y in got["years"]] == [2022, 2023, 2024, 2025, 2026]
    assert c.longterm.archive.first_day == date(2022, 5, 1) and "2022-05" in c.longterm.archive.months
