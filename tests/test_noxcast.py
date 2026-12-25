"""Noxcast as the forecast: the hours of one system, the range, and a fresh start after a change."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center import noxcast
from custom_components.home_energy_center.calibrate import CAUTIOUS, ForecastLog
from custom_components.home_energy_center.config_flow import full_schema, validate
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import forecast_sources

KWH = {"unit_of_measurement": "kWh"}


def _hours(day: int, value: float) -> dict[str, float]:
    return {f"2026-12-{day}T{h:02}:00:00+01:00": value for h in range(10, 14)}


@pytest.fixture
def nox(hass: HomeAssistant):
    """One entry with a roof and a balcony, as Noxcast sets them up."""
    entry = MockConfigEntry(domain="noxcast", title="Noxcast")
    entry.add_to_hass(hass)
    reg = er.async_get(hass)

    def add(owner: str, key: str, state: str, attrs: dict) -> str:
        e = reg.async_get_or_create("sensor", "noxcast", f"{owner}_{key}", config_entry=entry, suggested_object_id=f"{owner}_{key}")
        hass.states.async_set(e.entity_id, state, attrs)
        return e.entity_id

    return entry, add


def test_another_source_starts_over() -> None:
    log = ForecastLog({"2026-12-14T11:00:00+00:00": [500.0, 900.0]})
    assert log.use(["solar"]) and log.rows  # kept before the source was stored: taken over
    assert not log.use(["solar"]) and not log.use([])  # nothing configured for a moment: not a change
    assert log.rows
    assert log.use(["nox"]) and log.rows == {}
    assert log.data() == {"rows": {}, "source": ["nox"]}


async def test_the_hours_of_one_system(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    add(entry.entry_id, "energy_today", "19", {**KWH, "hourly": _hours(15, 4.0)})
    today = add("bank", "energy_today", "4", {**KWH, "hourly": _hours(15, 1.0)})
    add("bank", "energy_expected_today", "2", {**KWH, "hourly": _hours(15, 0.5)})
    add("bank", "energy_tomorrow", "3", {**KWH, "hourly": _hours(16, 0.75)})
    out = noxcast.system_forecast(hass, today)
    assert out[datetime(2026, 12, 15, 9, tzinfo=timezone.utc)] == 500  # the latest expectation, not the morning's
    assert out[datetime(2026, 12, 16, 9, tzinfo=timezone.utc)] == 750
    assert len(out) == 8
    for key in ("energy_today", "energy_expected_today", "energy_tomorrow"):
        hass.states.async_set(f"sensor.bank_{key}", "unavailable")
    assert noxcast.system_forecast(hass, today) is None


async def test_the_bank_reads_its_own_system(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    eid = add("bank", "energy_today", "4", {**KWH, "hourly": _hours(15, 1.0)})
    load = add(entry.entry_id, "load_tomorrow", "29", {**KWH, "hourly": _hours(16, 1.2)})
    for e in ("sensor.grid", "sensor.roof", "sensor.bank_out", "sensor.bank_pv"):
        hass.states.async_set(e, "100", {"unit_of_measurement": "W"})
    conf = {"grid_power": "sensor.grid", "pv_power": ["sensor.roof"], "balcony_power": "sensor.bank_out",
            "balcony_pv": "sensor.bank_pv", "balcony_forecast": eid}
    assert "balcony_forecast" not in validate(hass, conf)
    assert validate(hass, {**conf, "balcony_forecast": load})["balcony_forecast"] == "no_forecast_entry"
    own = MockConfigEntry(domain=DOMAIN, data=conf)
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    await hass.async_block_till_done()
    coord = own.runtime_data
    coord._bank_fc_read = None
    with patch("custom_components.home_energy_center.coordinator.balcony.async_entry_forecast") as total:
        first = await coord.async_bank_forecast()
        assert set(first.values()) == {1000.0}
        # Gone for a moment: what was known stays, and it looks again at the next turn.
        hass.states.async_set(eid, "unavailable")
        coord._bank_fc_read = None
        assert await coord.async_bank_forecast() == first and coord._bank_fc_read is None
    total.assert_not_called()


async def test_the_range_sets_the_cautious_share(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    eid = entry.entry_id
    assert noxcast.poor_day_share(hass, [eid]) is None
    add(eid, noxcast.REST, "2", KWH)
    add(eid, noxcast.TOMORROW, "8", KWH)
    assert noxcast.poor_day_share(hass, [eid]) is None  # no range yet
    add(eid, noxcast.REST, "2", {**KWH, "p10": 1.0, "p90": 3.0})
    add(eid, noxcast.TOMORROW, "8", {**KWH, "p10": 4.0, "p90": 10.0})
    assert noxcast.poor_day_share(hass, [eid]) == 0.67
    assert noxcast.poor_day_share(hass, [eid, "other"]) is None  # mixed with another forecast
    assert noxcast.poor_day_share(hass, None) is None

    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W"})
    own = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    coord = own.runtime_data
    assert coord.cautious_share()[0] == CAUTIOUS
    coord.forecast_log.use([eid])
    assert coord.cautious_share()[0] == 0.67


async def test_details_for_the_panel(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    eid = entry.entry_id
    forecast = {"today_pv_kwh": 10.0, "left_pv_kwh": 4.0, "tomorrow_pv_kwh": 16.0}
    assert noxcast.details(hass, [eid], forecast) == {"today": None, "tomorrow": None, "error": None, "shade": []}
    add(eid, noxcast.REST, "2", {**KWH, "p10": 1.0, "p90": 3.0})
    add(eid, noxcast.TOMORROW, "8", {**KWH, "p10": 4.0, "p90": 10.0})
    add(eid, "forecast_error", "26.5", {"days": 2})
    start = datetime(2026, 12, 15, 9, tzinfo=timezone.utc)
    add("roof", "shade_today", "90", {"periods": [{"start": start.isoformat(), "end": (start + timedelta(minutes=90)).isoformat()}]})
    out = noxcast.details(hass, [eid], forecast)
    assert out["today"] == [8.0, 12.0] and out["tomorrow"] == [8.0, 20.0]  # around the own forecast, what came is certain
    assert out["error"] is None  # two days say too little
    assert len(out["shade"]) == 1 and len(out["shade"][0]["times"][0][0]) == 5
    add(eid, "forecast_error", "18.4", {"days": 12})
    assert noxcast.details(hass, [eid], forecast)["error"] == {"percent": 18, "days": 12}
    assert noxcast.details(hass, ["other"], forecast) is None


async def _dashboard(hass: HomeAssistant, *ids: str) -> None:
    from homeassistant.components.energy.data import async_get_manager

    await (await async_get_manager(hass)).async_update({"energy_sources": [
        {"type": "solar", "stat_energy_from": "sensor.roof_kwh", "config_entry_solar_forecast": list(ids)},
        {"type": "solar", "stat_energy_from": "sensor.bank_kwh", "config_entry_solar_forecast": None},
    ]})


async def _own(hass: HomeAssistant, minor: int = 3, **conf) -> MockConfigEntry:
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W"})
    own = MockConfigEntry(domain=DOMAIN, data={}, options={"grid_power": "sensor.grid", **conf}, minor_version=minor)
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    await hass.async_block_till_done()
    return own


async def test_the_dashboards_choice_is_taken_over_once(hass: HomeAssistant, nox, hass_ws_client) -> None:
    entry, _ = nox
    await _dashboard(hass, "gone", entry.entry_id)
    own = await _own(hass, minor=2)
    assert own.minor_version == 3 and own.options["forecast_sources"] == [entry.entry_id]
    # From here on the dashboard has no say; it is only offered where nothing is chosen.
    await _dashboard(hass)
    assert forecast_sources(hass, own.options) == [entry.entry_id]
    await _dashboard(hass, entry.entry_id)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "home_energy_center/config/suggest"})
    assert (await ws.receive_json())["result"]["config"] == {"forecast_sources": [entry.entry_id]}


async def test_the_own_choice_counts(hass: HomeAssistant, nox) -> None:
    entry, _ = nox
    await _dashboard(hass, entry.entry_id)
    own = await _own(hass)  # set up with this version: nothing is taken over silently
    assert "forecast_sources" not in own.options and forecast_sources(hass, own.options) == []
    assert forecast_sources(hass, {"forecast_sources": ["gone", entry.entry_id]}) == [entry.entry_id]
    conf = {"grid_power": "sensor.grid", "forecast_sources": [entry.entry_id]}
    assert validate(hass, full_schema()(conf)) == {}


async def test_the_settings_list_every_forecast(hass: HomeAssistant, nox, hass_ws_client, hass_read_only_access_token) -> None:
    entry, add = nox
    other = MockConfigEntry(domain="forecast_solar", title="Home")
    other.add_to_hass(hass)
    MockConfigEntry(domain="plug", title="No forecast").add_to_hass(hass)
    own = await _own(hass, forecast_sources=[entry.entry_id])
    noon = dt_util.start_of_local_day() + timedelta(days=1, hours=12)

    async def wh_hours(hass: HomeAssistant, entry_id: str) -> dict:
        return {"wh_hours": {(noon - timedelta(days=1)).isoformat(): 9000, noon.isoformat(): 1500, (noon + timedelta(hours=1)).isoformat(): 700}}

    async def nothing(hass: HomeAssistant, entry_id: str) -> None:
        return None

    async def history() -> dict:
        return {"available": True, "forecast": {"has_solar_forecast": True, "tomorrow_pv_kwh": 1.9}}

    add(entry.entry_id, "forecast_error", "unknown", {"days": 2})
    add("roof", "shade_today", "0", {"periods": []})
    add("roof", "energy_tomorrow", "3", KWH)
    admin = await hass_ws_client(hass)
    with patch.object(own.runtime_data, "async_history", history), patch(
            "homeassistant.components.energy.websocket_api.async_get_energy_platforms", return_value={"noxcast": wh_hours, "forecast_solar": nothing}):
        await admin.send_json_auto_id({"type": "home_energy_center/forecast"})
        result = (await admin.receive_json())["result"]
    # Today's noon is in the forecast: it still counts before noon and drops out after it, so only its kind is fixed.
    left = result["available"][1]["today_left_kwh"]
    assert left is None or left >= 0
    assert result["available"][0]["today_left_kwh"] is None
    assert result == {
        "available": [
            {"id": other.entry_id, "domain": "forecast_solar", "name": "Forecast.Solar", "title": "Home", "tomorrow_kwh": None, "today_left_kwh": None, "noxcast": None},
            {"id": entry.entry_id, "domain": "noxcast", "name": "Noxcast", "title": "Noxcast", "tomorrow_kwh": 2.2, "today_left_kwh": left,
             "noxcast": {"range": False, "shade": True, "error": None, "days": 2, "need": 7}},
        ],
        "sources": [entry.entry_id], "ready": True, "tomorrow_kwh": 1.9,
        # The modules choose per system, not per entry; Forecast.Solar has no entity here to stand for it.
        "bank": [{"entity_id": "sensor.roof_energy_tomorrow", "entry": entry.entry_id, "name": "Noxcast", "title": "sensor.roof_energy_tomorrow", "domain": "noxcast", "tomorrow_kwh": None, "today_left_kwh": None}],
    }
    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/forecast"})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"


async def test_each_system_is_a_choice_for_the_modules(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    add(entry.entry_id, "energy_tomorrow", "19", {**KWH})  # the sum of all systems is no choice of its own
    roof = add("roof", "energy_tomorrow", "8", {**KWH})
    bank = add("bank", "energy_tomorrow", "2", {**KWH})
    add("bank", "energy_today", "3", {**KWH})  # not the one that names the system
    assert sorted(noxcast.systems(hass, entry.entry_id)) == sorted([(roof, roof), (bank, bank)])
    assert noxcast.systems(hass, "unknown") == []


async def test_a_lone_sum_stays_a_choice(hass: HomeAssistant, nox) -> None:
    entry, add = nox
    total = add(entry.entry_id, "energy_tomorrow", "19", {**KWH})
    assert [e for e, _ in noxcast.systems(hass, entry.entry_id)] == [total]


def test_what_a_forecast_still_expects_today_counts_the_hour_going_on_only_with_its_rest() -> None:
    """The rest of today: past hours drop out, the hour going on counts with what is left of it, tomorrow is not today."""
    from custom_components.home_energy_center.history import _left_today_kwh  # noqa: PLC0415

    now = dt_util.utcnow().replace(minute=30, second=0, microsecond=0)
    hour = now.replace(minute=0)
    series = {hour - timedelta(hours=1): 5000.0, hour: 1000.0, hour + timedelta(hours=1): 2000.0,
              dt_util.start_of_local_day() + timedelta(days=1, hours=12): 9000.0}
    with patch("custom_components.home_energy_center.history.dt_util.utcnow", return_value=now):
        left = _left_today_kwh(series)
    end_of_day = dt_util.start_of_local_day() + timedelta(days=1)
    expected = 500.0 + (2000.0 if hour + timedelta(hours=1) < end_of_day else 0.0)
    assert left == round(expected / 1000, 1)
    assert _left_today_kwh({}) is None
