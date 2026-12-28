"""Nobody at home: which period counts, what the forecast and the car make of it, and what runs in the empty house."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.home_energy_center.away import Watch, culprit, days_of, from_events, kind_of, odd_limit, says_away
from custom_components.home_energy_center.config_flow import full_schema, validate
from custom_components.home_energy_center.diagnostics import async_get_config_entry_diagnostics
from custom_components.home_energy_center.history import build_timeline
from custom_components.home_energy_center.loadcourse import LoadCourse, plain_days, profile_days
from custom_components.home_energy_center.planner import next_appointment, resting_departures

from .test_weekly import W, _setup

TZ = ZoneInfo("Europe/Berlin")
PHONE = "notify.mobile_app_pixel"
WEEK = [{"t": "07:00", "goal": None, "unit": "%"}] * 5 + [None, None]


def at(day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=TZ)


def event(a, b, title: str = "Urlaub Ostsee") -> dict:
    return {"start": a if isinstance(a, str) else a.isoformat(), "end": b if isinstance(b, str) else b.isoformat(), "summary": title}


# ---------------------------------------------------------------------- the rules


def test_absences_in_a_calendar() -> None:
    read = lambda events, word="urlaub": from_events(events, word, "calendar.a", TZ)  # noqa: E731
    [p] = read([event(at(9, 10), at(17, 18)), event(at(9, 10), at(12), "Messe")])
    assert (p.start, p.end, p.title, p.rest) == (at(9, 10), at(17, 18), "Urlaub Ostsee", at(9, 10))
    # Whole days: up to the end of the last one, and a departure on the first morning still counts.
    [p] = read([event("2027-01-09", "2027-01-18")])
    assert (p.start, p.end, p.rest) == (at(9), at(18), at(9, 12))
    # Too short, over midnight in two events, and without a word every event.
    assert read([event(at(9, 10), at(9, 11), "Urlaub beantragen")]) == []
    assert [(p.start, p.end) for p in read([event("2027-01-11", "2027-01-12"), event("2027-01-09", "2027-01-11")])] == [(at(9), at(12))]
    assert len(read([event(at(9, 10), at(17), "Messe")], "")) == 1 and read([{"summary": "Urlaub"}, event("x", "y")]) == []


def test_what_an_entity_says() -> None:
    assert says_away("input_boolean.a", "on") and says_away("input_boolean.a", "off") is False
    assert says_away("alarm_control_panel.a", "armed_vacation") and not says_away("alarm_control_panel.a", "armed_away")
    assert says_away("person.a", "Work") and says_away("zone.home", "0") and not says_away("zone.home", "2") and not says_away("group.a", "home")
    assert says_away("person.a", "unavailable") is None and says_away("person.a", None) is None
    assert kind_of("group.a", "on") == "sw" and kind_of("group.a", "home") == "per" and kind_of("light.a") is None and kind_of("zone.work") is None and kind_of("zone.home") == "per"


def test_days_that_were_no_normal_ones() -> None:
    assert days_of([(at(9, 10), at(11, 5))], TZ) == {date(2027, 1, 9), date(2027, 1, 10)}
    assert days_of([(at(9, 20), at(9, 23))], TZ) == set()


def test_what_is_too_much() -> None:
    assert odd_limit(120) == 270 and odd_limit(400) == 800
    assert culprit(1320, 120, {"a": 1200, "b": 60}) == "a" and culprit(1320, 120, {"a": 1200}, {"a"}) == "" and culprit(500, 120, {"b": 90}) == ""
    w = Watch()
    assert w.look(at(1, 10), True) is None and w.look(at(1, 10, 30), False) is None
    assert w.look(at(1, 10, 35), True) is None and w.look(at(1, 11), True) == at(1, 10)  # a thermostat's pause
    assert w.look(at(1, 11, 1), False) and w.look(at(1, 11, 12), False) is None and w.since is None


def test_departures_rest() -> None:
    now, rest = at(7, 18), (at(9, 10), at(17, 18))  # a Thursday
    find = lambda now, rest=None, **kw: next_appointment(now, WEEK, kw.get("days"), TZ, kw.get("calendar"), rest)["at"]  # noqa: E731
    assert find(now, rest) == at(8, 7) and find(at(9, 11)) == at(11, 7) and find(at(9, 11), rest) == at(18, 7)
    # The departure into the holiday itself stays.
    trip = [{"at": at(9, 10), "goal": None, "unit": "%"}, {"at": at(12, 10), "goal": None, "unit": "%"}]
    assert find(at(8, 8), rest, calendar=trip) == at(9, 10) and find(at(9, 10), rest, calendar=trip) == at(18, 7)
    assert find(at(9, 11), (at(9, 10), at(9, 10) + timedelta(days=60))) == datetime(2027, 3, 11, 7, tzinfo=TZ)
    assert resting_departures(now, WEEK, None, TZ, None, rest) == (5, at(18, 7)) and resting_departures(now, None, None, TZ, None, rest) == (0, None)


def test_the_normal_days_come_from_before() -> None:
    today = date(2027, 1, 18)
    away = {date(2027, 1, 9) + timedelta(days=k) for k in range(9)}
    assert plain_days(today) == [today - timedelta(days=k) for k in range(1, 8)]
    assert plain_days(today, away) == [date(2027, 1, 8) - timedelta(days=k) for k in range(7)]
    kinds = {today - timedelta(days=k): (today - timedelta(days=k)).weekday() < 5 for k in range(-1, 40)}
    assert not away & set(profile_days(today, kinds, set(kinds), away=away)[today])
    course = LoadCourse({"kwh": {"2027-01-08": 9.0, "2027-01-09": 3.0}, "said": {"2027-01-09": [9.0, 9.0]}})
    assert course.forget(away) and course.data()["kwh"] == {"2027-01-08": 9.0} and not course.said and not course.forget(away)


def _hours(first: datetime, n: int) -> list[datetime]:
    return [first.astimezone(dt_util.UTC) + timedelta(hours=k) for k in range(n)]


def _timeline(now: datetime, **kw):
    start = now.replace(hour=0) - timedelta(days=9)
    load, heat = {}, {}
    for t in _hours(start, int((now - start).total_seconds() // 3600)):
        h = t.astimezone(TZ).hour
        heat[t] = 300.0
        load[t] = (120.0 if h < 5 else 500.0) + 300.0
    conf = {"grid_power": "sensor.grid", "consumers": ["sensor.hp"], "hp_device": "sensor.hp"}
    return build_timeline(conf, {"sensor.grid": load, "sensor.hp": heat}, {}, now, TZ, lambda t: 0.3, lambda t: 0.08, **kw)


def test_the_forecast_of_an_empty_house() -> None:
    now = at(8, 12)
    out = _timeline(now, empty=lambda t: at(8, 18) <= t)
    assert out["empty"] == {"w": 120.0, "day_kwh": 10.08, "usual_kwh": 17.3}
    fc = {datetime.fromisoformat(h["t"]): h["snapshot"] for h in out["hours"] if h["kind"] == "forecast"}
    assert fc[at(8, 17)]["house"] == pytest.approx(800) and fc[at(8, 18)]["house"] == pytest.approx(420)
    assert fc[at(9, 12)]["house"] == pytest.approx(420) and out["forecast"]["load_tomorrow"]["kwh"] == pytest.approx(10.08)
    assert _timeline(now)["forecast"]["load_tomorrow"]["kwh"] == pytest.approx(17.3)


# ---------------------------------------------------------------------- in Home Assistant


async def _house(hass, freezer, when: datetime, **conf):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    freezer.move_to(when)
    for e in ("sensor.wallbox", "sensor.heater"):
        hass.states.async_set(e, "0", W)
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    co = await _setup(hass, push_notify=[PHONE], ev_power="sensor.wallbox", consumers=["sensor.heater"], **conf)
    co.sched["week"] = WEEK
    co._history = (None, dt_util.utcnow(), {"empty": {"w": 120.0, "day_kwh": 2.9, "usual_kwh": 9.4}, "hours": []})
    return co, phone


async def _to(hass, co, freezer, when: datetime, grid: float | None = None, heater: float | None = None) -> dict:
    freezer.move_to(when)
    if grid is not None:
        hass.states.async_set("sensor.grid", str(grid), W)
        hass.states.async_set("sensor.heater", str(heater or 0), W)
    await co.async_refresh()
    co._on_tick(None)
    await hass.async_block_till_done()
    return co.away_payload()


async def test_a_period_by_hand(hass: HomeAssistant, freezer) -> None:
    co, _ = await _house(hass, freezer, at(7, 18))
    assert co.away_payload()["period"] is None and not co.is_away
    await co.async_set_away(at(9, 10), at(17, 18))
    x = co.away_payload()
    assert not x["active"] and x["period"]["rest"] == {"n": 5, "next": "2027-01-18T06:00:00+00:00"} and not x["period"]["src"]
    assert co.empty_at()(at(9, 10)) and not co.empty_at()(at(9, 9)) and date(2027, 1, 9) in co.away_days(ahead=True) and not co.away_days()
    x = await _to(hass, co, freezer, at(9, 10))
    assert x["active"] and co.is_away and co.payload()["away"]["active"]
    assert co._schedule({"soc": None}, 11.0, 1.4)["next"]["at"] == at(18, 7).isoformat()
    x = await _to(hass, co, freezer, at(17, 18))
    assert not x["active"] and x["last"]["from"] == "2027-01-09T09:00:00+00:00" and co.sched["away"]["manual"] is None
    assert len(co.away_days()) == 9
    assert (await _to(hass, co, freezer, at(18, 23)))["last"] and (await _to(hass, co, freezer, at(19, 1)))["last"] is None
    diag = await async_get_config_entry_diagnostics(hass, co.config_entry)
    assert diag["schedule"]["away"]["past"] == 1 and "2027-01-09" not in str(diag["schedule"]["away"])


async def test_back_early(hass: HomeAssistant, freezer) -> None:
    co, _ = await _house(hass, freezer, at(9, 10))
    await co.async_set_away(at(9, 10), at(17, 18))
    assert co.is_away
    freezer.move_to(at(12, 9))
    await co.async_end_away()
    assert not co.is_away and co.away_period(dt_util.utcnow()) is None and co.away_payload()["last"]["to"] == "2027-01-12T08:00:00+00:00"


async def test_a_switch_says_so(hass: HomeAssistant, freezer) -> None:
    hass.states.async_set("input_boolean.urlaub", "off")
    co, _ = await _house(hass, freezer, at(9, 9), away_entity="input_boolean.urlaub")
    freezer.move_to(at(9, 10))
    hass.states.async_set("input_boolean.urlaub", "on")
    x = await _to(hass, co, freezer, at(9, 10))
    assert x["active"] and x["period"]["to"] is None and x["period"]["rest"] is None and co.away_rest() is None
    # Not to be read for a moment: it goes on.
    hass.states.async_set("input_boolean.urlaub", "unavailable")
    assert (await _to(hass, co, freezer, at(10, 10)))["active"]
    hass.states.async_set("input_boolean.urlaub", "on")
    # The return entered by hand: the departures rest until then, and the switch still on does not begin a new one.
    await co.async_set_away(at(10, 10), at(12, 18))
    x = co.away_payload()
    assert x["period"]["from"] == "2027-01-09T09:00:00+00:00" and x["period"]["to"] and co.away_rest()
    assert not (await _to(hass, co, freezer, at(12, 18)))["active"] and not (await _to(hass, co, freezer, at(13, 8)))["active"]
    hass.states.async_set("input_boolean.urlaub", "off")
    await _to(hass, co, freezer, at(14, 8))
    hass.states.async_set("input_boolean.urlaub", "on")
    assert (await _to(hass, co, freezer, at(14, 9)))["active"]
    await co.async_end_away()
    assert not co.is_away and not (await _to(hass, co, freezer, at(14, 10)))["active"] and hass.states.get("input_boolean.urlaub").state == "on"


async def test_persons_count_after_a_while(hass: HomeAssistant, freezer) -> None:
    hass.states.async_set("zone.home", "2")
    co, _ = await _house(hass, freezer, at(9, 9), away_entity="zone.home")
    freezer.move_to(at(9, 10))
    hass.states.async_set("zone.home", "0")
    assert not (await _to(hass, co, freezer, at(10, 9)))["active"]
    x = await _to(hass, co, freezer, at(10, 10))
    assert x["active"] and x["period"]["from"] == "2027-01-09T09:00:00+00:00"
    hass.states.async_set("zone.home", "1")
    assert not (await _to(hass, co, freezer, at(10, 11)))["active"]


async def test_a_calendar_says_so(hass: HomeAssistant, freezer) -> None:
    events, fail = [event(at(9, 10), at(17, 18)), event("2027-02-01", "2027-02-05")], []

    async def get_events(call):
        if fail:
            raise ValueError
        return {"calendar.familie": {"events": events}}

    hass.services.async_register("calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY)
    hass.states.async_set("calendar.familie", "off")
    co, _ = await _house(hass, freezer, at(7, 18), away_entity="calendar.familie", away_word="Urlaub")
    x = await _to(hass, co, freezer, at(7, 18))
    assert x["period"]["title"] == "Urlaub Ostsee" and x["period"]["src"] and x["period"]["rest"]["n"] == 5 and x["entity"]["kind"] == "cal"
    # Not away at all: the next event counts.
    await co.async_end_away()
    assert co.away_payload()["period"]["from"].startswith("2027-01-31")
    co.sched["away"]["skip"] = None
    assert (await _to(hass, co, freezer, at(9, 10)))["active"]
    fail.append(1)
    co._away_read = None
    assert (await _to(hass, co, freezer, at(10, 10)))["active"]
    look = await co.async_look_away("calendar.familie", "Messe")
    assert look == {"kind": "cal", "ok": False}
    fail.clear()
    assert (await co.async_look_away("calendar.familie", "Messe"))["from"] is None and (await co.async_look_away("calendar.familie", ""))["title"] == "Urlaub Ostsee"


async def test_a_calendar_event_corrected_by_hand(hass: HomeAssistant, freezer) -> None:
    async def get_events(call):
        return {"calendar.familie": {"events": [event(at(9, 10), at(17, 18))]}}

    hass.services.async_register("calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY)
    hass.states.async_set("calendar.familie", "off")
    co, _ = await _house(hass, freezer, at(7, 18), away_entity="calendar.familie", away_word="Urlaub")
    assert (await _to(hass, co, freezer, at(7, 18)))["period"]["src"]
    await co.async_set_away(at(10, 12), at(16, 18))
    # The event's own start no longer counts, nor does its end.
    x = await _to(hass, co, freezer, at(9, 12))
    assert not x["active"] and x["period"]["from"] == "2027-01-10T11:00:00+00:00" and not x["period"]["src"]
    assert (await _to(hass, co, freezer, at(10, 13)))["active"]
    x = await _to(hass, co, freezer, at(16, 19))
    assert not x["active"] and x["period"] is None and x["last"]


async def test_something_runs_in_the_empty_house(hass: HomeAssistant, freezer) -> None:
    co, phone = await _house(hass, freezer, at(9, 10))
    await co.async_set_away(at(9, 10), at(17, 18))
    for minute in (1, 12):
        await _to(hass, co, freezer, at(9, 10, minute), 130)
    assert (await _to(hass, co, freezer, at(13, 14), 130))["odd"] is None
    # The car charges: no news.
    hass.states.async_set("sensor.wallbox", "11000", W)
    await _to(hass, co, freezer, at(13, 14, 30), 11130)
    assert (await _to(hass, co, freezer, at(13, 15, 40), 11130))["odd"] is None
    hass.states.async_set("sensor.wallbox", "0", W)
    await _to(hass, co, freezer, at(13, 16), 1330, 1200)
    assert (await _to(hass, co, freezer, at(13, 16, 59), 1330, 1200))["odd"] is None and not phone
    x = await _to(hass, co, freezer, at(13, 17), 1330, 1200)
    assert (x["odd"]["id"], x["odd"]["w"], x["n_odd"], x["w"]) == ("sensor.heater", 1200, 1, 1330)
    assert phone[0].data["title"] == "Im leeren Haus läuft etwas" and "seit einer Stunde 1,2 kW" in phone[0].data["message"]
    assert phone[0].data["data"]["url"].endswith("/abwesend")
    await _to(hass, co, freezer, at(13, 18), 1330, 1200)
    assert len(phone) == 1
    await co.async_fine_away()
    assert co.away_odd() is None and (await _to(hass, co, freezer, at(13, 20), 1330, 1200))["odd"] is None
    # Something without a meter on top of it.
    await _to(hass, co, freezer, at(13, 20, 1), 2330, 1200)
    x = await _to(hass, co, freezer, at(13, 21, 2), 2330, 1200)
    assert x["odd"]["id"] == "" and x["n_odd"] == 2
    x = await _to(hass, co, freezer, at(13, 21, 5), 130)
    x = await _to(hass, co, freezer, at(13, 21, 16), 130)
    assert x["odd"] is None and co.sched["away"]["run"]["odd"][-1]["to"]


async def test_tips_and_the_cheap_message_pause(hass: HomeAssistant, freezer) -> None:
    from custom_components.home_energy_center.recommend import recommendations

    hours = [{"kind": "now", "day": "a", "hour": 9}] + [{"kind": "forecast", "day": "a", "hour": 10 + k, "surplus": 2000} for k in range(4)]
    assert [t["id"] for t in recommendations({}, {"hours": hours}, None)] == ["window"]
    assert recommendations({}, {"hours": hours}, None, away=True) == []


async def test_over_the_websocket(hass: HomeAssistant, freezer, hass_ws_client) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass)  # its token is one of today
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(at(7, 18))
    [entry] = hass.config_entries.async_entries("home_energy_center")
    entry.runtime_data.conf["ev_power"], entry.runtime_data.sched["week"] = "sensor.wallbox", WEEK

    async def ask(**msg):
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    away = "home_energy_center/away"
    x = await ask(type=f"{away}/look", **{"from": "2027-01-09T10:00", "to": "2027-01-17T18:00"})
    assert x["result"] == {"rest": {"n": 5, "next": "2027-01-18T06:00:00+00:00"}}
    for data in ({"do": "set"}, {"do": "set", "from": "2027-01-09T10:00", "to": "2027-01-09T10:00"}, {"do": "set", "from": "2027-01-09T10:00", "to": "2027-05-01T10:00"},
                 {"do": "set", "from": "2027-01-01T10:00", "to": "2027-01-02T10:00"}, {"do": "end", "from": "2027-01-09T10:00", "to": "2027-01-10T10:00"}):
        assert not (await ask(type=away, data=data))["success"]
    x = await ask(type=away, data={"do": "set", "from": "2027-01-09T10:00", "to": "2027-01-17T18:00"})
    assert x["result"]["period"]["to"] == "2027-01-17T17:00:00+00:00"
    assert (await ask(type=away, data={"do": "end"}))["result"]["period"] is None


def test_the_settings(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "1", W)
    hass.states.async_set("calendar.a", "off")
    good = {"grid_power": "sensor.grid", "away_entity": "calendar.a", "away_word": "Urlaub", "away_after": 24}
    assert "away_entity" not in validate(hass, full_schema()(good))
    assert validate(hass, {**good, "away_entity": "light.a"})["away_entity"] == "invalid"
    assert validate(hass, {**good, "away_entity": "calendar.b"})["away_entity"] == "entity_not_found"
