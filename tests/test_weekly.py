"""The weekly report: counting the week, when it goes out and what it says."""

from __future__ import annotations

from datetime import datetime

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.home_energy_center import balance
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.coordinator.weekly import number, week_start
from custom_components.home_energy_center.heatpump import BLOCK, BOOST, NORMAL

W = {ATTR_UNIT_OF_MEASUREMENT: "W"}


async def _setup(hass: HomeAssistant, **conf):
    hass.states.async_set("sensor.grid", "500", W)
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", **conf})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


def test_numbers_and_the_week() -> None:
    assert number(1234.56, 1, "de") == "1.234,6" and number(1234.56, 1, "en") == "1,234.6"
    sunday = dt_util.as_local(datetime(2026, 12, 20, 22, 30, tzinfo=dt_util.UTC))
    assert week_start(sunday).weekday() == 0 and week_start(sunday).hour == 0


async def test_it_goes_out_on_monday_morning_once(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-16 10:00:00+01:00")  # a Wednesday
    co = await _setup(hass, report_notify="notify.display")
    # Just set up: the first one is next Monday's.
    assert co.report_due() is False and co.sched["report_sent"].startswith("2026-12-14")
    freezer.move_to("2026-12-21 07:59:00+01:00")
    assert co.report_due() is False
    freezer.move_to("2026-12-21 08:00:00+01:00")
    assert co.report_due() is True
    co.sched["report_sent"] = week_start(dt_util.now()).isoformat()
    assert co.report_due() is False
    # Home Assistant was down on Monday: Tuesday still, Wednesday no more.
    co.sched["report_sent"] = "2026-12-14T00:00:00+01:00"
    freezer.move_to("2026-12-22 20:00:00+01:00")
    assert co.report_due() is True
    freezer.move_to("2026-12-23 09:00:00+01:00")
    assert co.report_due() is False


async def test_without_a_target_there_is_no_report(hass: HomeAssistant) -> None:
    co = await _setup(hass)
    assert co.report_due() is False and await co.async_send_report() is False


async def test_the_week_is_counted_and_kept_for_the_report(hass: HomeAssistant, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-17 10:00:00+01:00")
    co = await _setup(hass)
    co.tally_appliance(850.0)
    co.tally_appliance(1150.0)
    co.tally_heat_pump(BOOST, 1000.0)  # the first count only starts the clock
    co.tally_heat_pump(BOOST, 1060.0)
    co.tally_heat_pump(BLOCK, 1090.0)
    co.tally_heat_pump(NORMAL, 1120.0)  # normal counts for nothing
    co.tally_heat_pump(BOOST, 2000.0)  # a long gap (a restart) is left out
    t = co.sched["tally"]
    assert t["ap"] == {"n": 2, "kwh": 2.0} and t["hp"] == {"boost": 60.0, "block": 30.0}
    freezer.move_to("2026-12-21 09:00:00+01:00")
    co.tally_appliance(500.0)
    assert co.sched["tally_prev"]["from"].startswith("2026-12-14") and co.sched["tally"]["ap"]["n"] == 1


async def test_the_report_says_what_the_week_did(hass: HomeAssistant, freezer, monkeypatch) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    freezer.move_to("2026-12-15 12:00:00+01:00")
    co = await _setup(hass, report_notify="notify.mobile_app_pixel")
    assert co.report_due() is False  # the first tick after setting it up: from next Monday on
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    co.tally_appliance(1500.0)
    co.sched["tally"]["hp"] = {"boost": 7200.0, "block": 5400.0}
    co.sessions.sessions.append({"start": "2026-12-16T21:00:00+00:00", "kwh": 20.0, "pv_kwh": 4.0, "bat_kwh": 1.0, "grid_kwh": 15.0, "cost_eur": 4.5})
    co.sessions.sessions.append({"start": "2026-12-17T21:00:00+00:00", "kwh": 9.0, "pv_kwh": 0.0, "grid_kwh": 9.0, "cost_eur": 2.7, "other": True})
    co.sessions.sessions.append({"start": "2026-12-01T21:00:00+00:00", "kwh": 30.0, "pv_kwh": 0.0, "grid_kwh": 30.0, "cost_eur": 9.0})
    spans = []

    async def span(hass, coordinator, start, end, unit, skip=frozenset()):
        spans.append((start, end))
        return {"hours": 168, "house_kwh": 123.45, "pv_kwh": 40.0, "self_sufficiency": 0.31, "net_cost_eur": 25.5, "savings_eur": 11.0}

    monkeypatch.setattr(balance, "_async_span", span)
    freezer.move_to("2026-12-21 08:00:30+01:00")
    await co.async_report_tick()
    await hass.async_block_till_done()
    assert spans == [(datetime(2026, 12, 13, 23, tzinfo=dt_util.UTC), datetime(2026, 12, 20, 23, tzinfo=dt_util.UTC))]
    assert len(phone) == 1
    data = phone[0].data
    assert data["title"] == "Home Energy Center: Woche 14.12. bis 20.12."
    assert data["message"].splitlines() == [
        "Haus: 123,5 kWh, 31 % aus Sonne und Akku", "Sonne: 40,0 kWh", "Strom: 25,50 €, 11,00 € gespart",
        "Auto: 20,0 kWh geladen, 25 % Sonne, 4,50 €",  # another car's charge is not the own car's
        "Geräte: 1× gelaufen, 1,5 kWh", "Wärmepumpe: 2,0 h angehoben, 1,5 h gesperrt"]
    assert data["data"]["url"] == "/home-energy-center/bilanz"
    # Sent: not again this week.
    await co.async_report_tick()
    assert len(phone) == 1


async def test_the_action_sends_it_now(hass: HomeAssistant, monkeypatch) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    hass.states.async_set("notify.display", "unknown")
    co = await _setup(hass, report_notify="notify.display")
    entity = async_mock_service(hass, "notify", "send_message")

    async def span(*_args, **_kw):
        return None

    monkeypatch.setattr(balance, "_async_span", span)
    await hass.services.async_call(DOMAIN, "send_report", {}, blocking=True)
    assert entity[0].data["entity_id"] == "notify.display" and entity[0].data["message"] == "No data for this week."
    co.conf.pop("report_notify")
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "send_report", {}, blocking=True)


async def test_the_target_is_checked(hass: HomeAssistant) -> None:
    from custom_components.home_energy_center.config_flow import validate

    hass.states.async_set("sensor.grid", "100", W)
    async_mock_service(hass, "notify", "mobile_app_pixel")
    base = {"grid_power": "sensor.grid"}
    assert "report_notify" not in validate(hass, {**base, "report_notify": "notify.mobile_app_pixel"})
    assert validate(hass, {**base, "report_notify": "notify.nobody"})["report_notify"] == "entity_not_found"
    assert validate(hass, {**base, "report_notify": "switch.x"})["report_notify"] == "invalid"
