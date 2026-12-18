"""Where the balance's counters come from: Home Assistant's statistics, and Zeitarchiv where it is chosen."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.balance import async_first_month
from custom_components.home_energy_center.longterm import async_first_hour, async_gap_months

from .recorder import import_statistics

TZ = ZoneInfo("Europe/Berlin")
HOUR = timedelta(hours=1)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def _power(hass: HomeAssistant, eid: str, start: datetime, end: datetime, w: float = 1000.0) -> None:
    times = [start + HOUR * i for i in range(int((end - start) / HOUR))]
    import_statistics(hass, {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid,
                             "unit_of_measurement": "W"}, [{"start": t, "mean": w, "min": w, "max": w} for t in times])


def _meter(hass: HomeAssistant, eid: str, start: datetime, end: datetime, step: float = 1.0) -> None:
    times = [start + HOUR * i for i in range(int((end - start) / HOUR))]
    import_statistics(hass, {"has_mean": False, "has_sum": True, "name": None, "source": "recorder", "statistic_id": eid,
                             "unit_of_measurement": "kWh"}, [{"start": t, "state": i * step, "sum": i * step} for i, t in enumerate(times)])


async def test_grid_counters_older_than_the_power_set_the_first_month(hass: HomeAssistant, freezer) -> None:
    """T14: the counters from March 2024, the power only from September: the house can be told from March."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2024-11-10 11:30:00+00:00")
    utc = dt_util.UTC
    m_start, p_start, end = (datetime(2024, 3, 1, tzinfo=TZ).astimezone(utc), datetime(2024, 9, 1, tzinfo=TZ).astimezone(utc),
                             datetime(2024, 11, 1, tzinfo=TZ).astimezone(utc))
    _power(hass, "sensor.grid", p_start, end)
    for eid in ("sensor.bought", "sensor.sold"):
        _meter(hass, eid, m_start, end)
    await async_wait_recording_done(hass)
    plain = {"grid_power": "sensor.grid"}
    both = {**plain, "grid_import_energy": "sensor.bought", "grid_export_energy": "sensor.sold"}
    assert await async_first_month(hass, plain) == "2024-09"
    assert await async_first_month(hass, both) == "2024-03"
    # One counter alone cannot tell the house.
    assert await async_first_month(hass, {**plain, "grid_import_energy": "sensor.bought"}) == "2024-09"
    assert await async_first_month(hass, {"grid_import_energy": "sensor.bought", "grid_export_energy": "sensor.sold"}) == "2024-03"
    first = await async_first_hour(hass, both, "2024-03")
    assert first is not None and first.strftime("%Y-%m") == "2024-03"
    # With the counters the months before the power are no gaps.
    assert await async_gap_months(hass, both, "2024-03", first.date(), "2024-11") == []
    assert await async_gap_months(hass, plain, "2024-03", None, "2024-11") == [f"2024-{m:02d}" for m in range(3, 9)]


# ---------------------------------------------------------------- with Zeitarchiv chosen

import asyncio  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.home_energy_center import za_client  # noqa: E402
from custom_components.home_energy_center.const import DOMAIN  # noqa: E402
from custom_components.home_energy_center.source import Source  # noqa: E402

COUNTERS = {"grid_power": "sensor.grid", "grid_import_energy": "sensor.bought", "grid_export_energy": "sensor.sold", "price": 30, "feed_in": 8}
COVERED = datetime(2025, 12, 1, tzinfo=TZ).timestamp()


class Busy(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


class Counters:
    """Zeitarchiv's client for the counters: 2 kWh an hour bought, nothing sold, from 1 December 2025 on."""

    def __init__(self, gaps: bool = True) -> None:
        self.calls: list[tuple] = []
        self.errors: list[Exception] = []
        self.rule = "ha_total_increasing"
        self.bought = 2.0  # kWh an hour of sensor.bought
        self.status: dict[str, str] = {}
        self.running = self.most = 0
        self.hold = 0.0  # seconds each answer takes (in the executor's thread)
        self.gate: threading.Event | None = None  # each answer waits for it
        self._lock = threading.Lock()
        if gaps:
            self.get_energy = self._with_gaps

    def _with_gaps(self, entity_ids, resolution, start, end, tz=None, gaps=True):
        return self._answer(entity_ids, resolution, start, end, tz, gaps)

    def get_energy(self, entity_ids, resolution, start, end, tz=None):  # an older client without the gaps parameter
        return self._answer(entity_ids, resolution, start, end, tz, True)

    def get_energy_months(self, year):
        raise Busy(409)

    def _answer(self, entity_ids, resolution, start, end, tz, gaps):
        with self._lock:
            self.running += 1
            self.most = max(self.most, self.running)
        try:
            if self.hold:
                time.sleep(self.hold)
            if self.gate is not None:
                self.gate.wait(10)
            self.calls.append((tuple(entity_ids), resolution, start, end, gaps))
            if self.errors:
                raise self.errors.pop(0)
            assert resolution == "hour" and (end - start) // 3600 * len(entity_ids) <= 20000
            now = dt_util.utcnow().timestamp()
            buckets = list(range(start, end, 3600))
            ents = {}
            for e in entity_ids:
                status = self.status.get(e, "ok")
                per = self.bought if e == "sensor.bought" else 0.0
                vals = [None if t < COVERED else 0.0 if t >= now else per for t in buckets]
                ents[e] = {"status": status, "values": vals if status == "ok" else [], "covered_from": COVERED, "complete_until": now,
                           "gaps_known_since": COVERED, "rule": self.rule, "rollup_current": True, **({"gaps": []} if gaps else {})}
            return {"spec_version": 1, "buckets": buckets, "entities": ents}
        finally:
            with self._lock:
                self.running -= 1


async def _setup(hass: HomeAssistant, freezer, conf: dict, client=None):
    await hass.config.async_set_time_zone("Europe/Berlin")
    await hass.config.async_update(currency="EUR")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    if client is not None:
        other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
        other.runtime_data = SimpleNamespace(client=client)
        other.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    begin, end = datetime(2026, 1, 1, tzinfo=TZ).astimezone(dt_util.UTC) - HOUR, dt_util.utcnow().replace(minute=0)
    _power(hass, "sensor.grid", begin, end)
    _meter(hass, "sensor.bought", begin, end, 1.0)
    _meter(hass, "sensor.sold", begin, end, 0.0)
    await async_wait_recording_done(hass)
    c = entry.runtime_data
    c._balance = None

    async def no_wait(s: float) -> None:
        c.source.waited.append(s)

    c.source.waited = []
    c.source.sleep = no_wait
    return c


async def test_with_home_assistant_chosen_zeitarchiv_is_never_asked(hass: HomeAssistant, freezer) -> None:
    """T8: the setting Home Assistant (the default) leaves the balance as it was, and the client untouched."""
    client = Counters()
    c = await _setup(hass, freezer, COUNTERS, client)
    got = await c.async_balance()
    assert client.calls == [] and "source" not in got
    # One kWh an hour from Home Assistant's counter.
    assert got["month"]["grid_import_kwh"] == got["month"]["hours"] * 1.0
    await c.async_balance_period("month", -1)
    await c.async_balance_years()
    assert client.calls == []


async def test_with_zeitarchiv_chosen_its_counters_count(hass: HomeAssistant, freezer) -> None:
    client = Counters()
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    got = await c.async_balance()
    src = got["source"]
    assert src["chosen"] == "zeitarchiv" and src["state"] == "ok"
    assert src["months"] == {"2026-01": "za", "2026-02": "za", "2026-03": "za"}
    # Two kWh an hour from Zeitarchiv, every hour of it once.
    assert got["month"]["grid_import_kwh"] == got["month"]["hours"] * 2.0
    assert got["last_month"]["grid_import_kwh"] == 28 * 24 * 2.0
    assert all(call[4] is False for call in client.calls)  # without the list of gaps
    # Kept: the same balance asks nothing again.
    asked = len(client.calls)
    c._balance = None
    await c.async_balance()
    assert len(client.calls) == asked
    info = c.source.info()
    assert info["state"] == "ok" and "sensor.bought" not in str(info)


async def test_an_older_client_without_the_gaps_parameter_is_still_asked(hass: HomeAssistant, freezer) -> None:
    client = Counters(gaps=False)
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    got = await c.async_balance()
    assert got["source"]["months"]["2026-03"] == "za" and all(call[4] is True for call in client.calls)


async def test_a_busy_app_is_asked_again_then_left(hass: HomeAssistant, freezer) -> None:
    """T7: 429, 429, an answer: Zeitarchiv's counters. Three times 429: Home Assistant, busy, nothing kept."""
    client = Counters()
    client.errors = [Busy(429), Busy(429)]
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    got = await c.async_balance()
    assert got["source"]["state"] == "ok" and got["source"]["months"]["2026-03"] == "za" and c.source.waited == [2.0, 5.0]

    client2 = Counters()
    client2.errors = [Busy(429)] * 3
    source = Source(hass)
    source.sleep = c.source.sleep
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=client2)
    for e in hass.config_entries.async_entries("zeitarchiv"):
        e.runtime_data = SimpleNamespace(client=client2)
    supply = await source.async_supply({**COUNTERS, "balance_source": "zeitarchiv"}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert source.state == "busy" and supply.state == "busy" and not any(y["months"] for y in source._saved.values())
    supply.combine({}, {}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert set(supply.report["months"].values()) == {"ha_fallback"}
    # Held back for a while: not asked again at once.
    calls = len(client2.calls)
    await source.async_supply({**COUNTERS, "balance_source": "zeitarchiv"}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert len(client2.calls) == calls


async def test_a_meter_zeitarchiv_does_not_know_keeps_home_assistant(hass: HomeAssistant, freezer) -> None:
    client = Counters()
    client.status = {"sensor.sold": "unknown"}
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    got = await c.async_balance()
    assert set(got["source"]["months"].values()) == {"ha"} and got["source"]["unknown"] == ["sensor.sold"]
    assert got["month"]["grid_import_kwh"] == got["month"]["hours"] * 1.0


async def test_without_zeitarchiv_the_setting_falls_back(hass: HomeAssistant, freezer) -> None:
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"})
    got = await c.async_balance()
    assert got["source"]["state"] == "none" and set(got["source"]["months"].values()) == {"ha"}
    assert got["month"]["grid_import_kwh"] == got["month"]["hours"] * 1.0


async def test_a_missing_zeitarchiv_is_not_tried_again_every_few_seconds(hass: HomeAssistant, freezer) -> None:
    """The fallback's cache key holds for the wait before the next try, which grows; and a Zeitarchiv that turns up is asked at once."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    conf = {**COUNTERS, "balance_source": "zeitarchiv"}
    src = Source(hass)
    start, end = datetime(2026, 1, 1, tzinfo=TZ), datetime(2026, 2, 1, tzinfo=TZ)
    MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.NOT_LOADED).add_to_hass(hass)  # there, but not running
    await src.async_supply(conf, start, end)
    assert src.state == "offline" and src.fails == 1
    held = src.key(conf)
    await src.async_supply(conf, start, end)
    assert src.fails == 1 and src.key(conf) == held  # within the wait: no new try, the same key
    src._failed_at -= 25  # the wait of 20 s is over
    assert src.key(conf) != held
    await src.async_supply(conf, start, end)
    assert src.fails == 2
    client = Counters()
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=client)
    other.add_to_hass(hass)
    assert src.key(conf)[-1] == other.entry_id  # it is there now: another balance
    await src.async_supply(conf, start, end)
    assert src.fails == 0 and client.calls  # asked at once, not after the wait


async def test_a_beginning_that_cannot_be_true_is_not_believed(hass: HomeAssistant, freezer) -> None:
    """A counter said to begin in 1970 would have the years view ask for decades: no reach is taken from it."""
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, Counters())
    meters = [r.meter for r in c.source._wanted(c.conf) if r.role in ("grid_import", "grid_export")]

    def said(covered: float):
        async def ask(*_a, **_k):
            return {"entities": {m: {"status": "ok", "covered_from": covered} for m in meters}, "buckets": []}
        return ask

    c.source._async_ask = said(0)
    assert await c.source.async_reach(c.conf) is None
    c.source._async_ask = said(datetime(2099, 1, 1, tzinfo=TZ).timestamp())
    assert await c.source.async_reach(c.conf) is None
    c.source._async_ask = said(COVERED)
    assert await c.source.async_reach(c.conf) is not None


async def test_one_request_at_a_time(hass: HomeAssistant, freezer) -> None:
    """T13: every counter request of the Energy Center to one client goes through one lock."""
    client = Counters()
    client.hold = 0.05
    await hass.config.async_set_time_zone("Europe/Berlin")
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=client)
    other.add_to_hass(hass)
    found = za_client.find(hass)
    assert found is not None and found.gaps_param
    a = int(datetime(2026, 1, 1, tzinfo=TZ).timestamp())
    await asyncio.gather(*(za_client.async_energy(hass, found, ["sensor.bought"], "hour", a, a + 3600 * 24) for _ in range(4)))
    assert len(client.calls) == 4 and client.most == 1


async def test_the_lock_stays_taken_while_a_timed_out_request_still_runs(hass: HomeAssistant) -> None:
    """After a timeout the thread still asks the app, so the next request waits instead of meeting a busy app."""
    client = Counters()
    client.gate = threading.Event()
    await hass.config.async_set_time_zone("Europe/Berlin")
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=client)
    other.add_to_hass(hass)
    found = za_client.find(hass)
    assert found is not None
    a = int(datetime(2026, 1, 1, tzinfo=TZ).timestamp())
    with pytest.raises(TimeoutError):
        await za_client.async_energy(hass, found, ["sensor.bought"], "hour", a, a + 3600 * 24, timeout=0.05)
    assert za_client.lock(hass, client).locked()
    client.gate.set()
    for _ in range(100):
        if not za_client.lock(hass, client).locked():
            break
        await asyncio.sleep(0.02)
    assert not za_client.lock(hass, client).locked()


async def test_what_is_not_there_in_time_comes_later(hass: HomeAssistant, freezer) -> None:
    """W4: past the time budget the balance takes Home Assistant for now and says so; the rest comes in the background."""
    client = Counters()
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    c.source._months, c.source._saved = {}, {}  # what the start of the Energy Center read already
    c.source._skip_saved = True
    client.gate = threading.Event()
    c.source.budget = 0
    seen: list[int] = []
    c.async_add_listener(lambda: seen.append(1))
    got = await c.async_balance()
    before = c.payload()["balance_version"]
    assert got["source"]["loading"] and got["source"]["state"] == "loading"
    assert set(got["source"]["months"].values()) == {"ha_fallback"}
    assert got["month"]["grid_import_kwh"] == got["month"]["hours"] * 1.0
    client.gate.set()
    await c.source._task
    await hass.async_block_till_done()
    assert seen
    assert c.payload()["balance_version"] > before  # the panel reads the balance again on it
    got = await c.async_balance()  # another key: worked out anew
    assert not got["source"]["loading"] and got["source"]["months"]["2026-03"] == "za"


async def test_one_request_waits_for_zeitarchiv_once_for_all_its_years(hass: HomeAssistant, freezer) -> None:
    """The years view asks year after year: it waits for a slow Zeitarchiv within one budget, not once per year."""
    from unittest.mock import patch

    from custom_components.home_energy_center.source import within_budget

    client = Counters()
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    c.source._months, c.source._saved = {}, {}
    c.source._skip_saved = True
    client.gate = threading.Event()
    c.source.budget = 5
    waits: list[float] = []

    async def slow(tasks, timeout=None):  # the read does not come in time
        waits.append(timeout)
        return set(), set(tasks)

    with patch("custom_components.home_energy_center.source.asyncio.wait", slow), within_budget(0.3):
        for year in (2025, 2026):
            got = await c.source.async_supply(c.conf, datetime(year, 1, 1, tzinfo=TZ), datetime(year, 3, 1, tzinfo=TZ))
            assert got is not None and got.state == "loading"
            freezer.tick(0.4)  # the first wait used the whole budget
    assert waits == [pytest.approx(0.3)]  # the second year does not wait again
    client.gate.set()
    await c.source._task


async def test_closed_months_are_kept_and_read_anew_on_another_rule_or_meter(hass: HomeAssistant, freezer, hass_storage) -> None:
    """T12."""
    client = Counters()
    conf = {**COUNTERS, "balance_source": "zeitarchiv"}
    c = await _setup(hass, freezer, conf, client)
    start, end = datetime(2026, 1, 1, tzinfo=TZ), dt_util.now()
    await c.source.async_supply(conf, start, end)
    assert set(c.source._saved["2026"]["months"]) == {"2026-01", "2026-02"}  # the running month is not kept
    await c.source._store("2026").async_save(c.source._saved["2026"])

    # After a restart: the kept months are not asked again, the running one is.
    n = len(client.calls)
    again = Source(hass)
    await again.async_supply(conf, start, end)
    assert len(client.calls) == n + 1 and client.calls[-1][2] == int(datetime(2026, 3, 1, tzinfo=TZ).timestamp()) - 3600
    # "Ask again" reads February anew, but the file keeps January.
    retried = Source(hass)
    retried.retry()
    await retried.async_supply(conf, datetime(2026, 2, 1, tzinfo=TZ), end)
    assert set(retried._saved["2026"]["months"]) == {"2026-01", "2026-02"}
    n = len(client.calls) - 1  # the counts below go on from here
    # The same counters in other roles: read anew.
    swapped = {**conf, "grid_import_energy": "sensor.sold", "grid_export_energy": "sensor.bought"}
    third = Source(hass)
    await third.async_supply(swapped, start, end)
    assert len(client.calls) == n + 3  # the running month, then the kept ones of another set
    # Another rule in Zeitarchiv: the kept months are of the old one and read anew next time.
    client.rule = "clip"
    fourth = Source(hass)
    await fourth.async_supply(conf, start, end)  # the running month tells the new rule, and the kept ones are read anew
    assert len(client.calls) == n + 5 and client.calls[-1][2] == int(datetime(2026, 1, 1, tzinfo=TZ).timestamp()) - 3600
    await fourth.async_supply(conf, start, end)  # the same rule: nothing more is asked
    assert len(client.calls) == n + 5
    # The same rule again: nothing more is asked.
    await fourth.async_supply(conf, start, end)
    assert len(client.calls) == n + 5


async def test_the_running_month_is_only_topped_up(hass: HomeAssistant, freezer) -> None:
    """Read whole once; then asked only from 3 hours before where Zeitarchiv was complete up to this hour, and only
    those hours change. Whole again after 6 hours, and at once on another rule."""
    client = Counters()
    conf = {**COUNTERS, "balance_source": "zeitarchiv"}
    c = await _setup(hass, freezer, conf, client)
    start, march = datetime(2026, 3, 1, tzinfo=TZ), int(datetime(2026, 3, 1, tzinfo=TZ).timestamp())
    await c.source.async_supply(conf, start, dt_util.now())
    assert client.calls[-1][2] == march - 3600  # whole, with the hour before
    complete = int(dt_util.utcnow().timestamp())  # 11:30, what the client said as complete_until

    client.bought = 3.0
    freezer.tick(timedelta(minutes=11))
    n = len(client.calls)
    supply = await c.source.async_supply(conf, start, dt_util.now())
    hour = complete // 3600 * 3600
    assert client.calls[n:] == [(("sensor.bought", "sensor.sold"), "hour", hour - 3 * 3600, hour + 3600, False)]
    values = supply.months["2026-03"]["sensor.bought"]["values"]
    assert {t for t, v in values.items() if v == 3.0} == {hour - 3 * 3600 + i * 3600 for i in range(4)}
    assert values[march] == 2.0 and len(values) == 31 * 24 - 1  # every hour still there (the switch to summer time)
    assert supply.months["2026-03"]["sensor.bought"]["lead"] is not None

    freezer.tick(timedelta(hours=6))
    n = len(client.calls)
    await c.source.async_supply(conf, start, dt_util.now())
    assert [call[2] for call in client.calls[n:]] == [march - 3600]  # whole again

    hour = int(dt_util.utcnow().timestamp()) // 3600 * 3600  # complete_until of that whole read
    client.rule = "clip"
    freezer.tick(timedelta(minutes=11))
    n = len(client.calls)
    supply = await c.source.async_supply(conf, start, dt_util.now())
    assert [call[2] for call in client.calls[n:]] == [hour - 3 * 3600, march - 3600]  # the top-up tells the rule: whole
    assert all(v["meta"]["rule"] == "clip" for v in supply.months["2026-03"].values())


class Whole(Counters):
    """Zeitarchiv with the grid's and the roof's counters since January 2024, and the dashboard's months since 2023-11."""

    RATES = {"sensor.bought": 2.0, "sensor.sold": 0.0, "sensor.roof_kwh": 0.5}
    SINCE = datetime(2024, 1, 1, tzinfo=TZ).timestamp()

    def __init__(self) -> None:
        super().__init__()
        self.months_asked: list[int] = []

    def get_energy_months(self, year):
        self.months_asked.append(year)
        now = dt_util.now()
        months = [f"{year}-{m:02d}" for m in range(1, 13) if (2023, 11) <= (year, m) <= (now.year, now.month)]
        return {"spec_version": 1, "currency": "EUR", "first_day": "2023-11-01", "year": year, "tz": "Europe/Berlin",
                "months": [{"month": m, "pv": 200.0, "house": 400.0, "import": 250.0, "export": 50.0, "battery_in": 0.0, "battery_out": 0.0} for m in months]}

    def _answer(self, entity_ids, resolution, start, end, tz, gaps):
        self.calls.append((tuple(entity_ids), resolution, start, end, gaps))
        now = dt_util.utcnow().timestamp()
        if resolution == "day":
            first = datetime.fromisoformat(start).replace(tzinfo=TZ)
            last = datetime.fromisoformat(end).replace(tzinfo=TZ)
            labels, d = [], first
            while d < last:
                labels.append(d.date().isoformat())
                d += timedelta(days=1)
            ents = {e: {"status": self.status.get(e, "ok"), "covered_from": self.SINCE, "complete_until": now,
                        "values": [None if datetime.fromisoformat(x).replace(tzinfo=TZ).timestamp() < self.SINCE else 24 * self.RATES.get(e, 0.0) for x in labels]}
                    for e in entity_ids}
            return {"spec_version": 1, "buckets": labels, "entities": ents}
        assert resolution == "hour"
        buckets = list(range(start, end, 3600))
        ents = {}
        for e in entity_ids:
            status = self.status.get(e, "ok")
            vals = [None if t < self.SINCE else 0.0 if t >= now else self.RATES.get(e, 0.0) for t in buckets]
            ents[e] = {"status": status, "values": vals if status == "ok" else [], "covered_from": self.SINCE if status == "ok" else None,
                       "complete_until": now, "gaps_known_since": self.SINCE, "rule": "ha_total_increasing", "rollup_current": True}
        return {"spec_version": 1, "buckets": buckets, "entities": ents}


ROOF = {**COUNTERS, "pv_power": ["sensor.roof"], "balance_source": "zeitarchiv"}


async def _setup_late(hass: HomeAssistant, freezer, conf: dict, client) -> Any:
    """Home Assistant's statistics from June 2025 on."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    await hass.config.async_update(currency="EUR")
    freezer.move_to("2026-03-10 11:30:00+00:00")
    for eid in ("sensor.grid", "sensor.roof"):
        hass.states.async_set(eid, "100", {"unit_of_measurement": "W", "device_class": "power"})
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=client)
    other.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    begin, end = datetime(2025, 6, 1, tzinfo=TZ).astimezone(dt_util.UTC) - HOUR, dt_util.utcnow().replace(minute=0)
    _power(hass, "sensor.grid", begin, end, 1500.0)
    _power(hass, "sensor.roof", begin, end, 500.0)
    _meter(hass, "sensor.bought", begin, end, 1.5)
    _meter(hass, "sensor.sold", begin, end, 0.0)
    _meter(hass, "sensor.roof_kwh", begin, end, 0.5)
    await async_wait_recording_done(hass)
    c = entry.runtime_data
    c._balance = None
    c.source.sleep = lambda s: asyncio.sleep(0)
    return c


async def test_zeitarchivs_counters_go_back_before_home_assistant(hass: HomeAssistant, freezer) -> None:
    """T11: Home Assistant from June 2025, Zeitarchiv's counters of every part from January 2024: the hours begin there."""
    client = Whole()
    conf = {**ROOF, "pv_extras": {"sensor.roof": {"energy": "sensor.roof_kwh"}}}
    c = await _setup_late(hass, freezer, conf, client)
    got = await c.async_balance_years()
    view = c.longterm.view
    assert view.cut == "2024-01" and view.months(datetime(2024, 1, 1, tzinfo=TZ), datetime(2025, 1, 1, tzinfo=TZ)) == []
    years = {y["year"]: y for y in got["years"]}
    # The dashboard's months stand in front: November and December 2023.
    assert set(years) == {2023, 2024, 2025, 2026} and years[2023]["house_kwh"] == 800
    # 2.5 kWh every hour of 2024 (a leap year), from the counters alone; no dashboard month in it. The very first hour of
    # the counters has none before it and does not count, as with Home Assistant's first row.
    assert years[2024]["archive"] is None
    assert years[2024]["house_kwh"] == pytest.approx(8783 * 2.5, abs=0.2) and years[2024]["grid_import_kwh"] == pytest.approx(8783 * 2.0, abs=0.2)


async def test_without_a_counter_for_every_part_the_dashboard_months_stay(hass: HomeAssistant, freezer) -> None:
    """T11: the roof without its counter: before Home Assistant the months are the dashboard's again."""
    client = Whole()
    c = await _setup_late(hass, freezer, ROOF, client)
    got = await c.async_balance_years()
    assert c.longterm.view.cut == "2025-06"
    years = {y["year"]: y for y in got["years"]}
    assert years[2024]["archive"] is not None and years[2024]["house_kwh"] == 12 * 400


async def test_the_counters_come_from_the_entry_that_is_chosen(hass: HomeAssistant, freezer) -> None:
    first, second = Counters(), Counters()
    await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, first)
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=second)
    other.add_to_hass(hass)
    first.calls.clear()
    conf = {**COUNTERS, "balance_source": "zeitarchiv", "za_entry": other.entry_id}
    source = Source(hass)
    assert source.key(conf) != source.key({**conf, "za_entry": None})  # another entry is another answer for the caches
    await source.async_supply(conf, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert second.calls and not first.calls

    # The entry that was chosen is not loaded: no other one takes its place.
    second.calls.clear()
    supply = await Source(hass).async_supply({**conf, "za_entry": "gone"}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert supply.state == "offline" and not first.calls and not second.calls


async def test_stopping_ends_the_reading_in_the_background(hass: HomeAssistant) -> None:
    """An entry that unloads must not leave a reading that holds Zeitarchiv's lock against the one that comes next."""
    src = Source(hass)

    async def forever() -> None:
        await asyncio.sleep(3600)

    src._task = hass.async_create_background_task(forever(), "test reading")
    task = src._task
    src.stop()
    await asyncio.sleep(0)
    assert task.cancelled() and src._task is None
    src.stop()  # nothing to stop: no error


async def test_a_reading_for_another_entry_ends_when_the_entry_changes(hass: HomeAssistant, freezer) -> None:
    """Its answer would land among the months of the new entry and be kept under the new one's name."""
    first, second = Counters(), Counters()
    await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, first)
    other = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
    other.runtime_data = SimpleNamespace(client=second)
    other.add_to_hass(hass)
    conf = {**COUNTERS, "balance_source": "zeitarchiv"}
    src = Source(hass)
    src.budget = 0

    async def forever() -> None:
        await asyncio.sleep(3600)

    await src.async_supply(conf, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    src._task = old = hass.async_create_background_task(forever(), "test reading")
    await src.async_supply({**conf, "za_entry": other.entry_id}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    await asyncio.sleep(0)
    assert old.cancelled() and src._task is not old


async def test_a_refresh_reads_the_closed_months_anew(hass: HomeAssistant, freezer) -> None:
    """Kept for good, but the person can ask for all of it again: nothing is taken from memory or from the store then."""
    client = Counters()
    c = await _setup(hass, freezer, {**COUNTERS, "balance_source": "zeitarchiv"}, client)
    await c.async_balance()
    src = c.source
    closed = [k for k, m in src._months.items() if m.get("closed")]
    assert closed and client.calls
    src.refresh()
    assert not src._months and src._skip_saved and src._task is None
    client.calls.clear()
    await src.async_supply({**COUNTERS, "balance_source": "zeitarchiv"}, datetime(2026, 1, 1, tzinfo=TZ), dt_util.now())
    assert client.calls  # read again, the closed ones too
