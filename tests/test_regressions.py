"""Faults found in the review of December 2026: each of these went wrong once."""

from datetime import datetime, timedelta, timezone
import time
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.bank import Stepper, Watch
from custom_components.home_energy_center.calibrate import CAUTIOUS_LO, cautious
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.coordinator import house
from custom_components.home_energy_center.history import _hours
from custom_components.home_energy_center.planner import charge_schedule, slots_from_hours
from custom_components.home_energy_center.snow import snowed_in

from .test_init import MAPPING, W, _own_wallbox, _states

PCT = {ATTR_UNIT_OF_MEASUREMENT: "%"}
AMPS = {"min": 6, "max": 16, "step": 1, ATTR_UNIT_OF_MEASUREMENT: "A"}


def _prices(coordinator, cheap_utc=(18, 19, 20, 21), quarters=False) -> None:
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = []
    for i in range(14):
        t = t0 + timedelta(hours=i)
        local = t.astimezone(dt_util.get_default_time_zone())
        p = 0.10 if t.hour in cheap_utc else 0.40
        hours.append({"t": t.isoformat(), "day": local.date().isoformat(), "hour": local.hour, "price": p, "surplus": 0,
                      "kind": "now" if i == 0 else "forecast", **({"quarters": [p, p + 0.001, p, p + 0.001]} if quarters else {})})
    coordinator._history = (t0, dt_util.utcnow(), {"available": True, "hours": hours, "tariff_dynamic": True})


async def _step(hass, freezer, co, when: str, soc: float, quarters=False) -> None:
    freezer.move_to(f"2026-12-09 {when}+00:00")
    _prices(co, quarters=quarters)
    hass.states.async_set("sensor.car_soc", str(soc), PCT)
    await co.async_refresh()
    await hass.async_block_till_done()
    await co._async_run_schedule()
    await co.async_drive_charger()


# ------------------------------------------------------------------ the car's plan

@pytest.mark.parametrize(("strategy", "quarters", "steps"), [
    ("cheap", False, ("18:59:50", "19:00:05", "19:59:50", "20:00:05", "20:59:58", "21:00:05")),
    ("now", False, ("18:59:50", "19:00:05", "19:59:50", "20:00:05", "20:59:58", "21:00:05")),
    ("cheap", True, ("18:14:50", "18:15:05", "18:29:50", "18:44:52", "18:45:05", "19:14:55", "19:15:05", "19:44:58")),
])
async def test_a_charge_goes_on_over_the_end_of_an_hour(hass: HomeAssistant, freezer, strategy, quarters, steps) -> None:
    freezer.move_to("2026-12-09 18:01:00+00:00")
    hass.states.async_set("sensor.car_soc", "20", PCT)
    entry, _ = await _own_wallbox(hass, ev_soc="sensor.car_soc", ev_target=80, ev_capacity=77)
    co = entry.runtime_data
    hass.states.async_set("sensor.grid", "12000", W)
    _prices(co, quarters=quarters)
    ready_by = (dt_util.now() + timedelta(hours=9)).strftime("%H:00")
    await co.async_set_schedule({"week": [{"t": ready_by}] * 7, "auto": True, "strategy": strategy})
    await hass.async_block_till_done()
    for n, when in enumerate(steps):
        await _step(hass, freezer, co, when, 22 + 3 * n, quarters)
        assert (when, co.sched["mode"], hass.states.get("switch.wb_charge").state) == (when, "now", "on")
    assert [e["to"] for e in co.sched["log"] if e["k"] == "mode"] == ["now"]


def test_the_last_seconds_of_an_hour_read_like_the_hour() -> None:
    t0 = datetime(2026, 12, 9, 18, tzinfo=timezone.utc)
    hours = [{"t": (t0 + timedelta(hours=i)).isoformat(), "day": "2026-12-09", "hour": 18 + i, "price": p, "surplus": 2000,
              "kind": "now" if i == 0 else "forecast"} for i, p in enumerate((0.1, 0.4, 0.4))]

    def first(need: float, sec: int, surplus: float) -> str:
        now = t0 + timedelta(minutes=59, seconds=sec)
        slots = slots_from_hours(hours, now, surplus, 0.3, t0 + timedelta(hours=3))
        return charge_schedule(slots=slots, need_kwh=need, max_kw=11, min_pv_kw=1.4, feed_in=0.08)["slots"][0]["mode"]

    assert first(15, 50, 0) == "now"
    assert first(3, 50, 2000) == "pv"
    hours[0]["price"] = 0.5
    assert first(2, 50, 2000) == "pv"
    assert first(2, 50, 0) == "off"


async def test_the_goal_ends_grid_charging_at_once(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-12-09 18:05:00+00:00")
    hass.states.async_set("sensor.car_soc", "55", PCT)
    entry, _ = await _own_wallbox(hass, ev_soc="sensor.car_soc", ev_target=80)
    co = entry.runtime_data
    hass.states.async_set("sensor.grid", "12000", W)
    _prices(co, cheap_utc=(18,))
    ready_by = (dt_util.now() + timedelta(hours=7)).strftime("%H:00")
    await co.async_set_schedule({"week": [{"t": ready_by, "goal": 60, "unit": "%"}] * 7, "auto": True})
    await hass.async_block_till_done()
    assert co.sched["mode"] == "now"
    await _step(hass, freezer, co, "18:15:00", 60)
    assert co.sched["mode"] == "pv" and hass.states.get("switch.wb_charge").state == "off"


async def test_a_minimum_level_without_a_battery_size_plans(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-12-09 18:05:00+00:00")
    hass.states.async_set("sensor.car_soc", "20", PCT)
    entry, _ = await _own_wallbox(hass, ev_soc="sensor.car_soc", ev_target=80)
    co = entry.runtime_data
    co.conf.pop("ev_capacity")
    _prices(co)
    ready_by = (dt_util.now() + timedelta(hours=9)).strftime("%H:00")
    co.sched.update(week=[{"t": ready_by, "goal": 10, "unit": "kWh"}] * 7, min_soc=30, auto=True)
    co._payload = None
    assert co.payload()["ev"]["schedule"]["now"]["why"] == "min"


async def test_a_fault_in_the_report_does_not_stop_the_control(hass: HomeAssistant, monkeypatch, caplog) -> None:
    entry, _ = await _own_wallbox(hass)
    co, drove = entry.runtime_data, []

    def broken() -> None:
        raise ZeroDivisionError

    async def drive() -> None:
        drove.append(1)

    monkeypatch.setattr(co, "_observe_events", broken)
    monkeypatch.setattr(co, "async_drive_charger", drive)
    co._on_tick(None)
    co._on_tick(None)
    await hass.async_block_till_done()
    assert len(drove) == 2 and caplog.text.count("the control goes on") == 1


async def test_the_failsafe_hears_from_us_while_the_wallbox_keeps_less(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-06-09 10:00:00+00:00")
    entry, _ = await _own_wallbox(hass, ev_failsafe="script.wb_failsafe")
    co, sent, t0 = entry.runtime_data, [], time.monotonic()

    async def clamp(call: ServiceCall) -> None:  # takes at most 13 A, whatever it is told
        sent.append(time.monotonic() - t0)
        hass.states.async_set("number.wb_current", str(min(13, call.data["value"])), AMPS)

    hass.services.async_register("number", "set_value", clamp)
    hass.states.async_set("sensor.grid", "-5000", W)
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.wallbox", "8970", W)
    hass.states.async_set("number.wb_current", "13", AMPS)
    co.sched["mode"] = "minpv"
    await co.async_refresh()
    for _ in range(40):
        freezer.tick(30)
        await co.async_drive_charger()
    assert co._failsafe[0] > 0
    assert max(b - a for a, b in zip(sent, sent[1:])) <= 60 and sent[-1] > 1100
    assert co.sched["foreign"] is None


async def test_a_phase_switch_that_never_takes_is_given_up_with_the_sun_too(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-06-09 10:00:00+00:00")
    hass.states.async_set("select.wb_phases", "3p", {"options": ["1p", "3p"]})
    entry, _ = await _own_wallbox(hass, ev_phase_switch="select.wb_phases")
    co, sent = entry.runtime_data, []

    async def deaf(call: ServiceCall) -> None:
        sent.append(call.data["option"])

    hass.services.async_register("select", "select_option", deaf)
    hass.states.async_set("sensor.grid", "-2000", W)
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("switch.wb_charge", "off")
    co.sched["mode"] = "pv"
    await co.async_refresh()
    for _ in range(100):  # 50 minutes
        freezer.tick(30)
        await co.async_drive_charger()
    assert sent == ["1p"] * 3 and co._phase_stuck is not None
    assert [e["k"] for e in co.sched["log"]].count("phases_failed") == 1


async def test_phase_failures_hours_apart_do_not_add_up(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-06-09 10:00:00+00:00")
    entry, _ = await _own_wallbox(hass)
    co = entry.runtime_data
    for hours in (0, 2, 4):
        assert co._phase_failed(float(hours * 3600), 1, 3) is False
    assert co._phase_tries == 1 and co._phase_stuck is None
    assert [co._phase_failed(1e5 + i * 60, 1, 3) for i in range(3)] == [False, False, True]


async def test_a_cloud_is_no_sign_that_the_car_takes_nothing(hass: HomeAssistant, freezer, monkeypatch) -> None:
    freezer.move_to("2026-06-09 10:00:00+00:00")
    entry, _ = await _own_wallbox(hass)
    co = entry.runtime_data
    sun, left = co.ev_min_pv_kw() * 1000 + 500, [0.0]
    monkeypatch.setattr(type(co), "surplus_w", property(lambda self: left[0]))
    co.inputs.ev, co.inputs.grid, co.inputs.battery, left[0] = 0.0, -sun, 0.0, sun
    assert co._car_takes_none(0.0, True) is False and co._car_idle == 0.0
    co.inputs.grid, left[0] = 0.0, 0.0  # the cloud: the wallbox rightly does not start
    assert co._car_takes_none(60.0, True) is False and co._car_idle is None
    co.inputs.grid, left[0] = -sun, sun  # the sun is back: counted from the start again
    assert co._car_takes_none(1e4, True) is False and co._car_idle == 1e4
    assert co._car_takes_none(1e4 + 1e3, True) is True
    co.inputs.ev = None  # no reading: not known that it takes nothing
    assert co._car_takes_none(1e4 + 1e3, True) is False and co._car_passed is None


# ------------------------------------------------------------------ battery, balcony, devices

def _switches(hass: HomeAssistant) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []

    async def switch(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    for service in ("turn_on", "turn_off"):
        hass.services.async_register("homeassistant", service, switch)
    return calls


async def _setup(hass: HomeAssistant, **conf):
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid", **conf})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_the_lock_stays_off_while_home_assistant_stops(hass: HomeAssistant) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "5000", W)
    hass.states.async_set("switch.lock", "off")
    hass.states.async_set("sensor.batt", "500", W)
    hass.states.async_set("sensor.car", "7000", W)
    entry = await _setup(hass, battery_power="sensor.batt", battery_lock="switch.lock", ev_power="sensor.car")
    co = entry.runtime_data
    await co.async_set_house({"battery": True})
    assert hass.states.get("switch.lock").state == "on"
    await co._on_ha_stop(None)
    co._on_tick(None)
    await hass.async_block_till_done()
    assert calls == [("turn_on", "switch.lock"), ("turn_off", "switch.lock")]


async def test_without_a_history_everything_is_handed_back(hass: HomeAssistant) -> None:
    _switches(hass)
    hass.states.async_set("sensor.grid", "6000", W)
    for eid in ("switch.charge", "switch.rod"):
        hass.states.async_set(eid, "off")
    hass.states.async_set("sensor.batt", "0", W)
    entry = await _setup(hass, battery_power="sensor.batt", battery_grid_charge="switch.charge", grid_limit_kw=5.0,
                         switched=["switch.rod"], switch_devices={"switch.rod": {"power": 1500}})
    co = entry.runtime_data
    co.sched["house_bat_on"] = co.sched["house_dev_on"] = True
    assert await co._async_hold("charge", "switch.charge") and await co._async_hold("dev:switch.rod", "switch.rod")

    async def broken():
        raise ZeroDivisionError

    co.async_history = broken
    await co.async_refresh()
    await co.async_house_tick()
    assert hass.states.get("switch.charge").state == hass.states.get("switch.rod").state == "off"


async def test_a_car_that_takes_nothing_leaves_the_sun_to_the_devices(hass: HomeAssistant, monkeypatch) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "-5000", W)
    hass.states.async_set("switch.rod", "off")
    hass.states.async_set("sensor.car", "0", W)
    hass.states.async_set("select.mode", "pv", {"options": ["off", "pv", "minpv", "now"]})
    hass.states.async_set("binary_sensor.plug", "on")
    entry = await _setup(hass, switched=["switch.rod"], switch_devices={"switch.rod": {"power": 1500}},
                         ev_power="sensor.car", ev_mode_entity="select.mode", ev_connected="binary_sensor.plug")
    co, clock = entry.runtime_data, [1000.0]
    monkeypatch.setattr(house.time, "monotonic", lambda: clock[0])
    await co.async_set_house({"devices": True})
    for _ in range(4):  # the car has the first chance
        clock[0] += 61
        await co.async_house_tick()
    assert calls == []
    for _ in range(10):
        clock[0] += 61
        await co.async_house_tick()
    assert calls == [("turn_on", "switch.rod")]
    # It starts to charge after all: it counts again.
    hass.states.async_set("sensor.car", "3000", W)
    await co.async_refresh()  # not left to the debouncer: its timer runs on the clock this test moves
    assert co._car_for_devices().wants is True


async def test_grid_charging_does_not_follow_every_kettle(hass: HomeAssistant, monkeypatch) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "500", W)
    hass.states.async_set("switch.charge", "off")
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.batt_soc", "40", PCT)
    entry = await _setup(hass, battery_power="sensor.batt", battery_soc="sensor.batt_soc", battery_grid_charge="switch.charge")
    co, clock, want = entry.runtime_data, [10000.0], [True]
    hour = dt_util.utcnow().replace(minute=5, second=0, microsecond=0)
    monkeypatch.setattr(house.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(house.dt_util, "utcnow", lambda: hour)
    monkeypatch.setattr(co, "_grid_charge_now", lambda hold=False, bat=None: (want[0], [], None))
    co.sched["house_bat_on"] = True
    for n in range(20):  # ten minutes, the plan changes its mind every 30 s
        want[0] = n % 2 == 0
        await co.async_house_tick()
        clock[0] += 30
    assert calls == [("turn_on", "switch.charge")]
    # Full enough: off at once, however short it ran.
    want[0] = False
    co._charge_since = clock[0]
    hass.states.async_set("sensor.batt_soc", "100", PCT)
    await co.async_refresh()  # not left to the debouncer: its timer runs on the clock this test moves
    await co.async_house_tick()
    assert calls[-1] == ("turn_off", "switch.charge")


async def test_the_battery_is_held_for_the_dear_hours(hass: HomeAssistant, monkeypatch) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "500", W)
    hass.states.async_set("switch.lock", "off")
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.batt_soc", "40", PCT)
    entry = await _setup(hass, battery_power="sensor.batt", battery_soc="sensor.batt_soc", battery_lock="switch.lock", battery_hold=True)
    co, dear = entry.runtime_data, "2026-12-21T17:00:00+00:00"
    held = [dear]
    monkeypatch.setattr(co, "_grid_charge_now", lambda hold=False, bat=None: (False, [], held[0] if hold else None))
    co.sched["house_bat_on"] = True
    await co.async_house_tick()
    assert calls == [("turn_on", "switch.lock")]
    assert co._house_view["held"] == dear and co._house_view["plan"] == []
    # Within the hour the plan may waver: the lock stays.
    held[0] = None
    await co.async_house_tick()
    assert calls == [("turn_on", "switch.lock")]
    # The next hour gives it back.
    co._held = (None, None)
    await co.async_house_tick()
    assert calls[-1] == ("turn_off", "switch.lock") and co._house_view["held"] is None


async def test_the_forecast_gets_the_hours_the_battery_is_held_in(hass: HomeAssistant, freezer) -> None:
    # Early in an hour: just before its end the first hour weighs next to nothing, and the plan shifts.
    freezer.move_to("2026-12-09 10:10:00+00:00")
    hass.states.async_set("sensor.grid", "500", W)
    hass.states.async_set("switch.lock", "off")
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.batt_soc", "40", PCT)
    entry = await _setup(hass, battery_power="sensor.batt", battery_soc="sensor.batt_soc", battery_lock="switch.lock",
                         battery_hold=True, battery_capacity=10)
    co = entry.runtime_data
    hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    at = [hour + timedelta(hours=i) for i in range(4)]
    hours = [{"t": t.isoformat(), "kind": "forecast", "price": p, "snapshot": {"house": w, "pv_total": 0.0}}
             for t, p, w in zip(at, (0.20, 0.50, 0.50, 0.50), (1000.0, 2000.0, 2000.0, 2000.0))]
    co._history = (0.0, None, {"tariff_dynamic": True, "hours": hours})
    charge, plan, held_for = co._grid_charge_now(True)
    assert not charge and plan == [] and held_for == at[1].isoformat()
    # Only while the automation is on does the forecast run the battery by it.
    assert co.bat_plan() == (set(), {})
    co.sched["house_bat_on"] = True
    assert co.bat_plan() == ({at[0]}, {})


async def test_without_the_option_nothing_is_held(hass: HomeAssistant, monkeypatch) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "500", W)
    hass.states.async_set("switch.lock", "off")
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.batt_soc", "40", PCT)
    entry = await _setup(hass, battery_power="sensor.batt", battery_soc="sensor.batt_soc", battery_lock="switch.lock")
    co, asked = entry.runtime_data, []
    monkeypatch.setattr(co, "_grid_charge_now", lambda hold=False, bat=None: asked.append(hold) or (False, [], "2026-12-21T17:00:00+00:00"))
    co.sched["house_bat_on"] = True
    await co.async_house_tick()
    assert calls == [] and asked == []


def test_the_output_goes_down_to_its_smallest_value() -> None:
    step = Stepper()
    assert step.want(0, 130, 800, 100) == 130
    assert step.want(1000, 100, 800, 100) == 100


def test_days_without_any_sun_do_not_divide_by_zero() -> None:
    now = datetime(2026, 1, 20, 12, tzinfo=timezone.utc)
    rows = {(now - timedelta(days=d, hours=h)).isoformat(): [1500.0, 0.0] for d in range(1, 9) for h in range(4)}
    assert cautious(rows, now, timezone.utc) == (CAUTIOUS_LO, 8)
    made = {"roof": {datetime.fromisoformat(k): 0.0 for k in rows}}
    made["roof"][now - timedelta(days=20)] = 3000.0
    assert snowed_in(rows, made, ["roof"], now, timezone.utc, {}) == {}


def test_the_value_from_before_is_nobody_else() -> None:
    watch = Watch()
    watch.note_sent(0, 800)  # what stood there before the first own value
    watch.note_sent(0, 200)
    assert watch.foreign(30, value=800, mode=None, control=None) is None
    assert watch.foreign(30, value=500, mode=None, control=None) == "output"


# ------------------------------------------------------------------ data and setup

def test_hours_are_full_utc_hours_in_every_time_zone() -> None:
    for name, first in (("Europe/Berlin", 0), ("Asia/Kolkata", 0), ("Asia/Kathmandu", 0)):
        tz = ZoneInfo(name)
        day = datetime(2026, 6, 15, tzinfo=tz)
        hours = _hours(day, day + timedelta(days=1))
        assert len(hours) == 24 and all(t.minute == 0 for t in hours)
        assert hours[0].astimezone(tz).date() == hours[-1].astimezone(tz).date() == day.date()
        assert hours[0].astimezone(tz).hour == first


async def test_notes_go_after_a_reload_and_when_disabled(hass: HomeAssistant) -> None:
    _states(hass)
    hass.states.async_set("sensor.wb_fault", "E 4")
    entry, _ = await _own_wallbox(hass, ev_fault="sensor.wb_fault")
    note = lambda: ir.async_get(hass).async_get_issue(DOMAIN, f"{entry.entry_id}_wallbox_fault")  # noqa: E731
    entry.runtime_data._sync_issues()
    assert note() is not None
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set("sensor.wb_fault", "0")
    await hass.async_block_till_done()
    entry.runtime_data._sync_issues()
    assert note() is None
    hass.states.async_set("sensor.wb_fault", "E 4")
    entry.runtime_data._sync_issues()
    assert note() is not None
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert note() is None


async def test_set_up_again_it_switches_nothing_and_counts_from_zero(hass: HomeAssistant) -> None:
    entry, _ = await _own_wallbox(hass)
    co = entry.runtime_data
    await co.async_set_schedule({"auto": True, "choice": "now", "min_soc": 30})
    co.sched.update(mode="now", bank_on=True, house_bat_on=True, house_dev_on=True)
    co.counters.totals["house"] = 1234.5
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    again = MockConfigEntry(domain=DOMAIN, data=dict(entry.data))
    again.add_to_hass(hass)
    assert await hass.config_entries.async_setup(again.entry_id)
    await hass.async_block_till_done()
    co = again.runtime_data
    assert not any(co.sched[k] for k in ("auto", "bank_on", "house_bat_on", "house_dev_on", "hold"))
    assert co.sched["mode"] == "pv" and co.choice() == "smart" and co.counters.totals["house"] == 0
    assert co.sched["min_soc"] == 30  # what the user set stays


async def test_a_wrong_value_names_its_device(hass: HomeAssistant, hass_ws_client) -> None:
    _states(hass)
    hass.states.async_set("switch.rod", "off")
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {
        **MAPPING, "switched": ["switch.rod"], "switch_devices": {"switch.rod": {"power": 5}}}})
    assert (await client.receive_json())["result"] == {"ok": False, "errors": {"sw~power~switch.rod": "invalid"}}


def test_no_dynamic_tariff_tip_for_a_house_that_has_one() -> None:
    """Comparing "your fixed price" with a dynamic tariff makes no sense when the own price is dynamic."""
    from custom_components.home_energy_center import recommend

    balance = {"month": {"dynamic": {"difference_eur": 12.0, "import_kwh": 100, "hours": 300}}}
    fn = next(getattr(recommend, n) for n in ("recommendations", "tips", "recommend", "build") if hasattr(recommend, n))
    ids = lambda dynamic: [x["id"] for x in fn({}, {"tariff_dynamic": dynamic}, balance)]  # noqa: E731
    assert "dynamic" in ids(False)
    assert "dynamic" not in ids(True)


async def test_grid_charging_pauses_while_the_grid_operator_throttles(hass: HomeAssistant, monkeypatch) -> None:
    calls = _switches(hass)
    hass.states.async_set("sensor.grid", "500", W)
    hass.states.async_set("switch.charge", "off")
    hass.states.async_set("sensor.batt", "0", W)
    hass.states.async_set("sensor.batt_soc", "40", PCT)
    hass.states.async_set("binary_sensor.box", "on")
    entry = await _setup(hass, battery_power="sensor.batt", battery_soc="sensor.batt_soc", battery_grid_charge="switch.charge",
                         grid_throttle="binary_sensor.box")
    co = entry.runtime_data
    monkeypatch.setattr(co, "_grid_charge_now", lambda hold=False, bat=None: (True, [], None))
    co.sched["house_bat_on"] = True
    await co.async_house_tick()
    assert calls == [] and co._house_view["throttled"] is True
    hass.states.async_set("binary_sensor.box", "off")
    await hass.async_block_till_done()
    await co.async_house_tick()
    assert calls == [("turn_on", "switch.charge")]
