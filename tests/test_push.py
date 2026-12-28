"""The most important notices on the phone: when one goes out, when it waits, and what it says."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.home_energy_center.config_flow import full_schema, validate
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.coordinator.push import FALLBACK, _Words
from custom_components.home_energy_center.diagnostics import async_get_config_entry_diagnostics
from custom_components.home_energy_center.push import News, car_news, forget, money, pick, remind_at

from .test_weekly import W, _setup

TZ = ZoneInfo("Europe/Berlin")
PHONE = "notify.mobile_app_pixel"


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def ev(depart: datetime, need: float = 18.0, connected: bool | None = False, short: float = 0.0, max_kw: float = 11.0) -> dict:
    return {"connected": connected, "max_kw": max_kw, "name": "ID.3", "schedule": {
        "state": "ok", "next": {"at": depart.isoformat()}, "plan": {"need_kwh": need, "feasible": not short, "short_kwh": short}}}


@pytest.mark.parametrize(("depart", "need_h", "due"), [
    (at(2, 7), 1.6, at(1, 20, 30)),  # tomorrow morning: before the messages stop for the night
    (at(2, 7), 11, at(1, 19)),  # a long charge: twelve hours before
    (at(2, 7), 14, at(1, 16, 30)),  # and earlier still where that is not enough
    (at(2, 17), 2, at(2, 8)),  # in the afternoon: the same morning
    (at(2, 17), 10, at(1, 20, 30)),  # unless the time from then on is too short
    (at(1, 23), 2, at(1, 20, 0) + timedelta(minutes=30)),  # late in the evening
])
def test_when_to_remind_of_the_car(depart, need_h, due) -> None:
    assert remind_at(depart, need_h, 8, 21, TZ) == due


def test_what_there_is_to_say_about_the_car() -> None:
    say = lambda x, now: car_news(x, now, 8, 21, TZ)  # noqa: E731
    seven = at(2, 7)
    assert say(ev(seven), at(1, 20, 29)) is None
    assert say(ev(seven), at(1, 20, 30)) == ("away", {"at": seven, "kwh": 18.0})
    assert say(ev(seven, short=5.0), at(1, 20, 30))[0] == "away_late"
    assert say(ev(seven, need=0.5), at(1, 20, 30)) is None and say(ev(seven, connected=None), at(1, 20, 30)) is None
    # Unplugged at five: it left early.
    assert say(ev(seven), at(2, 5)) is None
    assert say(ev(seven, connected=True, short=6.0), at(1, 18)) == ("short", {"at": seven, "kwh": 6.0})
    assert say(ev(seven, connected=True, short=6.0), at(2, 6, 45)) is None and say(ev(at(4, 7), connected=True, short=6.0), at(1, 18)) is None
    assert say({}, at(1, 18)) is None and say({"schedule": {"next": {"at": seven.isoformat()}, "state": "no_forecast"}}, at(1, 18)) is None


def test_what_goes_out_and_what_waits() -> None:
    fault, more, run = News("fault:ev", "fault", ""), News("more:a", "more", ""), News("run:b", "run", "")
    on = lambda topic: topic != "run"  # noqa: E731
    assert pick([fault, more, run], {}, [], on, True, False) == ([fault, more], [], [])
    assert pick([fault, more, run], {"fault:ev": ""}, [], on, True, False) == ([more], [], [])
    assert pick([fault, more, run], {}, [], on, False, False) == ([], [], ["fault:ev", "more:a"])
    assert pick([fault, more, run], {}, [], on, False, True) == ([fault], [], ["more:a"])
    # In the morning: several as one, a single one as it is, and what is over not at all.
    assert pick([fault, more], {}, ["fault:ev", "more:a"], on, True, False) == ([], [fault, more], [])
    assert pick([more], {}, ["fault:ev", "more:a"], on, True, False) == ([more], [], [])


def test_an_occasion_is_over() -> None:
    now, gone = at(2, 8), {}
    sent = {f"car:ev:{at(2, 7).isoformat()}": "", f"car:ev:{at(3, 7).isoformat()}": "", "pay:2026-12-01": "", "pay:2027-03-31": "",
            "use:2026-12-01": "", "use:2026-12-02": "", "fault:ev": "", "more:a": "", "run:b": ""}
    assert forget(sent, gone, now, "2026-12-02", lambda k: k == "run:b")
    assert set(sent) == {f"car:ev:{at(3, 7).isoformat()}", "pay:2027-03-31", "use:2026-12-02", "fault:ev", "run:b"}
    # A fault that comes back at once is the same one.
    assert not forget(sent, gone, now + timedelta(minutes=20), "2026-12-02", lambda k: True) and not gone
    assert not forget(sent, gone, now + timedelta(minutes=21), "2026-12-02", lambda k: k == "run:b")
    assert forget(sent, gone, now + timedelta(minutes=52), "2026-12-02", lambda k: k == "run:b") and "fault:ev" not in sent


def test_the_words(freezer) -> None:
    freezer.move_to(at(1, 20, 30))
    en = _Words({}, "en", "GBP", True)
    seven = {"at": dt_util.as_utc(datetime(2026, 12, 2, 7, tzinfo=dt_util.get_default_time_zone())), "kwh": 18.0, "car": None}
    assert en(News("car:ev:x", "away", "", seven))[0] == "The car is not plugged in"
    assert "AM" in en(News("car:ev:x", "away", "", seven))[1] and en(News("car:ev:x", "short", "", {**seven, "car": "ID.3"}))[0].startswith("ID.3 ")
    assert en(News("pay:x", "pay", "", {"eur": 148.2, "end": "2027-03-31"}))[1].startswith("About £150 to pay later by 31 March.")
    assert money("150", "CHF", "en") == "150 CHF" and money("150", "EUR", "de") == "150 €"
    for n in (News("fault:ev", "fault", "", {"wallbox": None, "idle": True}), News("fault:grid", "meter", ""),
              News("run:a", "run", "", {"name": "Fan", "hours": 6, "usual": 1}), News("use:x", "use", "", {"kwh": 14.2, "usual": 9.8}),
              News("use:x", "base", "", {"w": 320, "usual": 180}), News("more:a", "more", "", {"name": "Fridge", "pct": 28, "vs": "before", "year_eur": 31.4})):
        assert all(x and "{" not in x for x in en(n))


# ---------------------------------------------------------------------- in Home Assistant


async def _push(hass, freezer, when: datetime, **conf):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    freezer.move_to(when)
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("binary_sensor.fault", "off")
    hass.states.async_set("sensor.heater", "1500", W)
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    co = await _setup(hass, push_notify=[PHONE], ev_power="sensor.wallbox", ev_fault="binary_sensor.fault", consumers=["sensor.heater"], **conf)
    return co, phone


async def _tick(hass, co) -> None:
    co._report()
    co._check_push()
    await hass.async_block_till_done()


def _runs(co, *hours: int) -> None:
    co._history = (None, None, {"anomalies": {"runs": [{"i": 0, "id": "sensor.heater", "hours": h, "usual_h": 2} for h in hours]}})


async def test_a_fault_is_told_once(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 14))
    hass.states.async_set("binary_sensor.fault", "on")
    await hass.async_block_till_done()
    await _tick(hass, co)
    freezer.move_to(at(1, 14, 4))
    await _tick(hass, co)
    assert not phone  # may pass by itself
    freezer.move_to(at(1, 14, 5))
    await _tick(hass, co)
    await _tick(hass, co)
    assert len(phone) == 1
    data = phone[0].data
    assert data["title"] == "Wallbox meldet einen Fehler" and data["message"] == "Das Auto lädt gerade nicht. Schau nach, was die Wallbox anzeigt."
    assert data["data"]["url"] == data["data"]["clickAction"] == "/home-energy-center/auto"
    # Loaded anew, by a restart or by saving the settings: not again, also not while the wallbox is away.
    entry = co.config_entry
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    co = entry.runtime_data
    hass.states.async_set("binary_sensor.fault", "unavailable")
    for minute in (6, 20, 59):
        freezer.move_to(at(1, 14, minute))
        await _tick(hass, co)
    hass.states.async_set("binary_sensor.fault", "on")
    for minute in (0, 10):
        freezer.move_to(at(1, 15, minute))
        await _tick(hass, co)
    assert len(phone) == 1
    # Gone for good, the next one is a new one.
    hass.states.async_set("binary_sensor.fault", "off")
    for minute in (11, 45):
        freezer.move_to(at(1, 15, minute))
        await _tick(hass, co)
    assert co.sched["push_sent"] == {}
    hass.states.async_set("binary_sensor.fault", "on")
    for minute in (46, 52):
        freezer.move_to(at(1, 15, minute))
        await _tick(hass, co)
    assert len(phone) == 2


async def test_the_night_waits_for_the_morning(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 23))
    hass.states.async_set("binary_sensor.fault", "on")
    _runs(co, 6)
    for minute in (0, 10):
        freezer.move_to(at(1, 23, minute))
        await _tick(hass, co)
    assert not phone and len(co.sched["push_wait"]) == 2
    freezer.move_to(at(2, 8))
    await _tick(hass, co)
    await _tick(hass, co)
    assert len(phone) == 1 and phone[0].data["title"] == "2 Meldungen aus der Nacht"
    assert phone[0].data["message"] == "Wallbox meldet einen Fehler.\nsensor.heater läuft seit 6 Stunden."
    assert phone[0].data["data"]["url"] == "/home-energy-center/glocke"


async def test_what_is_over_by_the_morning_is_not_told(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 23))
    hass.states.async_set("binary_sensor.fault", "on")
    _runs(co, 6)
    for minute in (0, 10):
        freezer.move_to(at(1, 23, minute))
        await _tick(hass, co)
    hass.states.async_set("binary_sensor.fault", "off")
    freezer.move_to(at(2, 8))
    await _tick(hass, co)
    assert len(phone) == 1 and phone[0].data["title"] == "sensor.heater läuft seit 6 Stunden"
    assert phone[0].data["message"] == "Sonst sind es etwa 2 Stunden am Stück."
    assert phone[0].data["data"]["url"] == "/home-energy-center/geraet/sensor.heater"


async def test_a_fault_at_night_if_wished(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 23), push_night=True)
    hass.states.async_set("binary_sensor.fault", "on")
    _runs(co, 6)
    for minute in (0, 10):
        freezer.move_to(at(1, 23, minute))
        await _tick(hass, co)
    assert len(phone) == 1 and phone[0].data["title"] == "Wallbox meldet einen Fehler"


async def test_the_car(hass: HomeAssistant, freezer, monkeypatch) -> None:
    co, phone = await _push(hass, freezer, at(1, 20))
    view = ev(at(2, 7))
    monkeypatch.setattr(co, "_ev_payload", lambda: view)
    await _tick(hass, co)
    freezer.move_to(at(1, 20, 29))
    await _tick(hass, co)
    assert not phone
    freezer.move_to(at(1, 20, 31))
    await _tick(hass, co)
    assert phone[0].data["title"] == "Auto ist nicht eingesteckt"
    assert phone[0].data["message"] == "Bis morgen um 7 Uhr fehlen 18 kWh. Steck es heute Abend ein, dann reicht die Zeit."
    # Plugged in too late for all of it: the same departure is not told of twice.
    view.update(ev(at(2, 7), connected=True, short=5.0))
    for minute in (32, 50):
        freezer.move_to(at(1, 20, minute))
        await _tick(hass, co)
    assert len(phone) == 1
    # The departure is private: a bug report says only how many were told.
    diag = await async_get_config_entry_diagnostics(hass, co.config_entry)
    assert diag["schedule"]["push_sent"] == 1 and diag["mapping"]["push_notify"] == "**REDACTED**"


async def test_the_daily_checks(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10))
    co._device_rows = [{"id": "sensor.heater", "name": "Kühlschrank", "icon": None, "sym": None, "pct": 28, "more_eur": 31.2, "vs": "year", "high": True}]
    co._prepay = {"kind": "more", "diff": 148.0, "end": "2027-03-31"}
    co._history = (None, None, {"anomalies": {"runs": [], "usage": {"kwh": 14.2, "usual_kwh": 9.8, "hours": 10}, "base_load": None}})
    await _tick(hass, co)
    assert [(c.data["title"], c.data["message"], c.data["data"]["url"]) for c in phone] == [
        ("Kühlschrank braucht mehr", "28 % mehr als vor einem Jahr, das sind etwa 31 € im Jahr.", "/home-energy-center/geraetecheck"),
        ("Dein Abschlag reicht nicht", "Etwa 150 € Nachzahlung bis zum 31. März. Noch kannst du den Abschlag anpassen.", "/home-energy-center/abschlag"),
    ]
    # Called all right in the panel, it is still the same case until it is back to normal.
    co._device_rows[0].update(high=False)
    await _tick(hass, co)
    assert "more:sensor.heater" in co.sched["push_sent"]
    co._device_rows[0].update(pct=5)
    await _tick(hass, co)
    assert "more:sensor.heater" not in co.sched["push_sent"]


async def test_the_plant_check(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10))
    row = {"sym": None, "pct": -31, "state": "high", "since": "2026-11-12"}
    co._plant_rows = [{"id": "sensor.roof", "kind": "pv", "name": "Dach West", **row}, {"id": "battery", "kind": "store", "name": "Speicher", **row, "pct": -19}]
    await _tick(hass, co)
    assert [(c.data["title"], c.data["message"], c.data["data"]["url"]) for c in phone] == [
        ("Dach West bringt weniger", "31 % weniger als vor einem Jahr, und das seit zwei Wochen.", "/home-energy-center/anlagencheck"),
        ("Speicher fasst weniger", "19 % weniger als vor einem Jahr, und das seit zwei Wochen.", "/home-energy-center/anlagencheck"),
    ]
    # Less for more than a year: compared with the last good one, and said so.
    co._plant_rows = [{**co._plant_rows[0], "id": "sensor.east", "name": "Dach Ost", "back": 2}, *co._plant_rows]
    await _tick(hass, co)
    assert phone[2].data["message"] == "31 % weniger als im letzten guten Jahr, und das seit zwei Wochen."
    co._plant_rows = co._plant_rows[1:]
    # Called all right, or a week without a verdict: still the same case.
    co._plant_rows = [{**co._plant_rows[0], "state": "fine"}, {**co._plant_rows[1], "state": "few", "since": None}]
    await _tick(hass, co)
    assert {"less:sensor.roof", "less:battery"} <= set(co.sched["push_sent"])
    co._plant_rows = [{**x, "state": "ok", "since": None} for x in co._plant_rows]
    await _tick(hass, co)
    assert not [k for k in co.sched["push_sent"] if k.startswith("less:")]


async def test_the_use_is_told_when_switched_on(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10), push_on=["use"], push_off=["run"])
    co._history = (None, None, {"anomalies": {"runs": [{"i": 0, "id": "sensor.heater", "hours": 6, "usual_h": 2}],
                                              "usage": {"kwh": 14.2, "usual_kwh": 9.8, "hours": 10}, "base_load": {"w": 320, "usual_w": 180}}})
    await _tick(hass, co)
    await _tick(hass, co)
    assert len(phone) == 1 and phone[0].data["message"] == "Heute schon 14 kWh, sonst um diese Zeit etwa 9,8 kWh."


async def test_the_meter(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10))
    hass.states.async_set("sensor.grid", "unavailable")
    await hass.async_block_till_done()
    await co.async_refresh()
    for minute in (0, 14):
        freezer.move_to(at(1, 10, minute))
        await _tick(hass, co)
    assert not phone
    freezer.move_to(at(1, 10, 15))
    await _tick(hass, co)
    assert phone[0].data["title"] == "Stromzähler liefert keine Werte"


async def test_without_recipients_nothing_is_worked_out(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10))
    co.conf["push_notify"] = []
    _runs(co, 6)
    await _tick(hass, co)
    assert not phone and co.sched["push_sent"] == {}


async def test_several_recipients(hass: HomeAssistant, freezer) -> None:
    co, phone = await _push(hass, freezer, at(1, 10))
    hass.states.async_set("notify.tablet", "unknown")
    entity = async_mock_service(hass, "notify", "send_message")
    co.conf["push_notify"] = [PHONE, "notify.tablet"]
    _runs(co, 6)
    await _tick(hass, co)
    assert len(phone) == len(entity) == 1 and entity[0].data["entity_id"] == "notify.tablet" and "data" not in entity[0].data


async def test_the_test(hass: HomeAssistant, hass_ws_client) -> None:
    hass.config.language = "de"
    await _setup(hass)  # also before anything is saved
    hass.states.async_set("notify.tablet", "unknown")
    phone, entity = async_mock_service(hass, "notify", "mobile_app_pixel"), async_mock_service(hass, "notify", "send_message")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/push/test", "targets": [PHONE, "notify.tablet"]})
    assert (await client.receive_json())["result"] == {"sent": True} and phone[0].data["title"] == entity[0].data["title"] == "Probe: Meldungen aufs Handy"
    await client.send_json_auto_id({"type": f"{DOMAIN}/push/test", "targets": [PHONE, "notify.gone"]})
    assert (await client.receive_json())["result"] == {"sent": False} and len(phone) == 2
    await client.send_json_auto_id({"type": f"{DOMAIN}/push/test", "targets": ["light.kitchen"]})
    assert not (await client.receive_json())["success"]


async def test_a_fault_in_here_keeps_nothing_else_from_running(hass: HomeAssistant, freezer, monkeypatch, caplog) -> None:
    co, _ = await _push(hass, freezer, at(1, 10))

    def broken():
        raise RuntimeError

    monkeypatch.setattr(co, "_push_due", broken)
    co._on_tick(None)
    co._on_tick(None)
    await hass.async_block_till_done()
    assert caplog.text.count("Could not work out the messages for the phone") == 1


async def test_the_settings_are_checked(hass: HomeAssistant) -> None:
    async_mock_service(hass, "notify", "mobile_app_pixel")
    assert "push_notify" not in validate(hass, {"push_notify": [PHONE]})
    assert validate(hass, {"push_notify": [PHONE, PHONE]})["push_notify"] == "invalid"
    assert validate(hass, {"push_notify": ["light.kitchen"]})["push_notify"] == "invalid"
    assert validate(hass, {"push_notify": ["notify.gone"]})["push_notify"] == "entity_not_found"
    given = {"grid_power": "sensor.grid", "push_notify": [PHONE], "push_from": 7, "push_to": 22, "push_night": True, "push_on": ["use"], "push_off": ["car"]}
    assert {k: v for k, v in full_schema()(given).items() if k in given} == given
    with pytest.raises(Exception):
        full_schema()({"grid_power": "sensor.grid", "push_from": 3})
    with pytest.raises(Exception):
        full_schema()({"grid_power": "sensor.grid", "push_off": ["else"]})


def test_every_text_is_translated() -> None:
    import json
    from pathlib import Path

    texts = json.loads(Path("custom_components/home_energy_center/strings.json").read_text(encoding="utf-8"))["exceptions"]
    assert {k: v["message"] for k, v in texts.items() if k.startswith("push_")} == FALLBACK
