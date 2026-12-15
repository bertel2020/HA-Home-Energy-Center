"""Noxcast as the forecast: the hours of one system, the range, and a fresh start after a change."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center import noxcast
from custom_components.home_energy_center.calibrate import CAUTIOUS, ForecastLog
from custom_components.home_energy_center.config_flow import validate
from custom_components.home_energy_center.const import DOMAIN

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


async def test_only_forecasts_that_still_exist_are_sources(hass: HomeAssistant, nox) -> None:
    from homeassistant.components.energy.data import async_get_manager

    from custom_components.home_energy_center.history import async_forecast_sources

    entry, _ = nox
    assert await async_forecast_sources(hass) == []
    hass.config.components.add("energy")
    manager = await async_get_manager(hass)
    await manager.async_update({"energy_sources": [
        {"type": "solar", "stat_energy_from": "sensor.roof_kwh", "config_entry_solar_forecast": ["gone", entry.entry_id]},
        {"type": "solar", "stat_energy_from": "sensor.bank_kwh", "config_entry_solar_forecast": None},
    ]})
    assert await async_forecast_sources(hass) == [entry.entry_id]


async def test_the_settings_name_the_source(hass: HomeAssistant, nox, hass_ws_client, hass_read_only_access_token) -> None:
    entry, add = nox
    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W"})
    own = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    own.add_to_hass(hass)
    assert await hass.config_entries.async_setup(own.entry_id)
    await hass.async_block_till_done()
    coord = own.runtime_data
    asked = []

    async def history(fresh: bool = False):
        asked.append(fresh)
        sources = [entry.entry_id] if fresh else []
        return {"available": True, "forecast": {"sources": sources, "has_solar_forecast": fresh, "tomorrow_pv_kwh": 18.3 if fresh else 0.0}}

    add(entry.entry_id, "forecast_error", "unknown", {"days": 2})
    add("roof", "shade_today", "0", {"periods": []})
    admin = await hass_ws_client(hass)
    with patch.object(coord, "async_history", history), patch(
            "custom_components.home_energy_center.history.async_forecast_sources", return_value=[entry.entry_id]):
        await admin.send_json_auto_id({"type": "home_energy_center/forecast"})
        result = (await admin.receive_json())["result"]
    assert asked == [False, True]  # chosen just now: worked out again
    assert result == {
        "sources": [{"domain": "noxcast", "name": "Noxcast", "title": "Noxcast"}], "tomorrow_kwh": 18.3,
        "noxcast": {"range": False, "shade": True, "error": None, "days": 2, "need": 7},
    }
    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/forecast"})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
