"""Lasting problems with the car and the wallbox become notes in the repairs, and go away again."""
from datetime import datetime, timedelta, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.notes import Since, wanted

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _want(now, since, **kw):
    args = dict(wallbox_away=[], fault=None, connected=True, soc_configured=True, soc_at=now - timedelta(hours=1),
                soc_name="Audi", plugged_at=None, soc_missed=False, soc_hours=12, phases_stuck=False, calendar_fails=0, calendar=None)
    args.update(kw)
    return wanted(now=now, since=since, **args)


def test_only_what_lasts_becomes_a_note() -> None:
    since = Since()
    assert _want(T0, since, wallbox_away=["number.wb"]) == {}
    assert _want(T0 + timedelta(minutes=16), since, wallbox_away=["number.wb"]) == {
        "wallbox_unavailable": {"entities": "number.wb"}}
    assert _want(T0 + timedelta(minutes=17), since) == {}
    # Back for a moment and away again: the 15 minutes start again.
    assert _want(T0 + timedelta(minutes=18), since, wallbox_away=["number.wb"]) == {}


def test_charge_level_overdue_while_plugged_in() -> None:
    since, old = Since(), T0 - timedelta(hours=13)
    out = _want(T0, since, soc_at=old, soc_missed=True)
    assert out == {"car_soc_stale": {"name": "Audi", "hours": "13"}}
    assert _want(T0, since, soc_at=old, soc_missed=True, connected=False) == {}
    assert _want(T0, since, soc_at=None) == {}
    assert "car_soc_stale" in _want(T0 + timedelta(minutes=61), since, soc_at=None)


def test_a_car_that_just_stands_there_is_no_problem() -> None:
    days = T0 - timedelta(days=3)
    assert _want(T0, Since(), soc_at=days) == {}
    # The level changed last on the way home, shortly before plugging in.
    assert _want(T0, Since(), soc_at=days, plugged_at=days + timedelta(minutes=20)) == {}
    # Already old when plugged in: the car had long stopped reporting. It gets the same time to do so.
    assert "car_soc_stale" in _want(T0, Since(), soc_at=days, plugged_at=T0 - timedelta(hours=13))
    assert _want(T0, Since(), soc_at=days, plugged_at=T0 - timedelta(hours=1)) == {}


def test_hours_are_a_choice() -> None:
    old = T0 - timedelta(hours=30)
    assert "car_soc_stale" in _want(T0, Since(), soc_at=old, soc_missed=True, soc_hours=24)
    assert _want(T0, Since(), soc_at=old, soc_missed=True, soc_hours=48) == {}
    since = Since()
    for minutes in (0, 61):  # off: not even when the level is missing altogether
        assert _want(T0 + timedelta(minutes=minutes), since, soc_at=None, soc_hours=0) == {}
    assert _want(T0, Since(), soc_at=old, soc_missed=True, soc_hours=0) == {}


def test_fault_phases_and_calendar() -> None:
    out = _want(T0, Since(), fault={"name": "KEBA", "state": "E 4"}, phases_stuck=True, calendar="calendar.car", calendar_fails=3)
    assert set(out) == {"wallbox_fault", "phases_failed", "calendar_unreadable"}
    assert "calendar_unreadable" not in _want(T0, Since(), calendar="calendar.car", calendar_fails=2)


async def test_notes_appear_and_go(hass: HomeAssistant) -> None:
    from .test_init import MAPPING, W, _states

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.wb_fault", "E 4")
    entry = MockConfigEntry(domain=DOMAIN, data={
        **MAPPING, "ev_power": "sensor.wallbox", "ev_current": "number.wb_current", "ev_enable": "switch.wb_charge",
        "ev_fault": "sensor.wb_fault"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    reg = ir.async_get(hass)
    coordinator._sync_issues()
    assert reg.async_get_issue(DOMAIN, f"{entry.entry_id}_wallbox_fault") is not None
    hass.states.async_set("sensor.wb_fault", "0")
    coordinator._sync_issues()
    assert reg.async_get_issue(DOMAIN, f"{entry.entry_id}_wallbox_fault") is None
    # Deleting the integration takes its notes along.
    hass.states.async_set("sensor.wb_fault", "E 4")
    coordinator._sync_issues()
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert reg.async_get_issue(DOMAIN, f"{entry.entry_id}_wallbox_fault") is None


async def test_missed_report_of_the_charge_level(hass: HomeAssistant) -> None:
    from homeassistant.util import dt as dt_util

    from custom_components.home_energy_center.carstate import Reading

    from .test_init import MAPPING, W, _states

    _states(hass)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.car_soc", "50", {"unit_of_measurement": "%"})
    hass.states.async_set("number.car_limit", "80", {"unit_of_measurement": "%"})
    entry = MockConfigEntry(domain=DOMAIN, data={
        **MAPPING, "ev_power": "sensor.wallbox", "ev_soc": "sensor.car_soc", "ev_car_limit": "number.car_limit"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c, now = entry.runtime_data, dt_util.utcnow()
    issue = f"{entry.entry_id}_car_soc_stale"
    reg = ir.async_get(hass)

    def charged(kwh: float, value: float, hours: int) -> None:
        at = now - timedelta(hours=hours)
        c._soc_reading = Reading(value, at, "sensor.car_soc")
        c._energy.points.clear()
        c._energy.points.extend([(at, 0.0), (now, kwh)])
        c._energy.total = kwh

    charged(0.0, 50, 13)
    c._sync_issues()
    assert reg.async_get_issue(DOMAIN, issue) is None
    charged(5.0, 80, 13)  # at its limit: the energy heated the car
    c._sync_issues()
    assert reg.async_get_issue(DOMAIN, issue) is None
    charged(5.0, 50, 14)
    c._sync_issues()
    assert reg.async_get_issue(DOMAIN, issue) is not None
    # The energy record forgets, the note stays until the car reports again.
    c._energy.points.clear()
    c._sync_issues()
    assert reg.async_get_issue(DOMAIN, issue) is not None
    c.sched["other_car"] = True
    c._sync_issues()
    assert reg.async_get_issue(DOMAIN, issue) is None


def test_warning_can_be_saved_as_off() -> None:
    import pytest
    import voluptuous as vol

    from custom_components.home_energy_center.config_flow import full_schema

    from .test_init import MAPPING

    assert full_schema()({**MAPPING, "ev_soc_warn": 0})["ev_soc_warn"] == 0
    assert "ev_soc_warn" not in full_schema()(dict(MAPPING))
    with pytest.raises(vol.Invalid, match="ev_soc_warn"):
        full_schema()({**MAPPING, "ev_soc_warn": 5})
