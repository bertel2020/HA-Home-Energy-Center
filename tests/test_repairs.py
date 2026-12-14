"""Lasting problems with the car and the wallbox become notes in the repairs, and go away again."""
from datetime import datetime, timedelta, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.repairs import Since, wanted

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _want(now, since, **kw):
    args = dict(wallbox_away=[], fault=None, connected=True, soc_configured=True, soc_at=now - timedelta(hours=1),
                soc_name="Audi", phases_stuck=False, calendar_fails=0, calendar=None)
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


def test_charge_level_too_old_while_plugged_in() -> None:
    since = Since()
    out = _want(T0, since, soc_at=T0 - timedelta(hours=13))
    assert out == {"car_soc_stale": {"name": "Audi", "hours": "13"}}
    assert _want(T0, since, soc_at=T0 - timedelta(hours=13), connected=False) == {}
    assert _want(T0, since, soc_at=None) == {}
    assert "car_soc_stale" in _want(T0 + timedelta(minutes=61), since, soc_at=None)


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
