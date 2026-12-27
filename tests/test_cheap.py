"""The message about cheap electricity: when it is worth one, what it says and where it goes."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.home_energy_center.cheap import Good, day_low, good_time, hour_cost, special, usual
from custom_components.home_energy_center.config_flow import validate
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.trafficlight import hours_ahead, judge

from .test_weekly import W, _setup

TZ = ZoneInfo("Europe/Berlin")


def light(hour: int, prices: list[float], spare: list[float] | None = None, minute: int = 0):
    now = datetime(2026, 12, 1, hour, minute, tzinfo=TZ)
    start = now.replace(minute=0)
    rows = [{"t": (start + timedelta(hours=k)).isoformat(), "price": p, "spare": spare[k] if spare else 0.0} for k, p in enumerate(prices)]
    return judge(hours_ahead(rows, lambda _t: 0.08, now), now), now


NOON = [0.20, 0.18, 0.18, 0.19, 0.25, 0.30, 0.31, 0.33, 0.32, 0.29, 0.27, 0.25]
NIGHT = [0.38, 0.34, 0.29, 0.25, 0.20, 0.18, 0.17, 0.17, 0.18, 0.26, 0.34, 0.38, 0.40]


def test_a_good_time_by_day() -> None:
    good = good_time(*light(12, NOON), 8, 21, TZ)
    assert not good.night and good.end.astimezone(TZ).hour == 16 and good.cost == pytest.approx(0.1875) and good.dear.cost == 0.33
    assert good.sun == 0
    # Too late for a wash in it, outside the hours for messages, or hardly cheaper.
    assert good_time(*light(12, NOON[2:]), 8, 21, TZ).end.astimezone(TZ).hour == 14
    assert good_time(*light(12, NOON[3:]), 8, 21, TZ) is None
    # Looked at every 30 seconds, and a colour may be held for 10 minutes: two hours begin a little late.
    assert good_time(*light(12, NOON[2:], minute=1), 8, 21, TZ) and good_time(*light(12, NOON[2:], minute=12), 8, 21, TZ)
    assert good_time(*light(12, NOON[2:], minute=30), 8, 21, TZ) is None
    assert good_time(*light(12, NOON), 13, 21, TZ) is None and good_time(*light(12, NOON), 8, 12, TZ) is None
    assert good_time(*light(12, [0.25, 0.25, 0.25, *[0.32] * 9]), 8, 21, TZ) is None
    assert good_time(*light(12, [0.3] * 12), 8, 21, TZ) is None and good_time(None, dt_util.utcnow(), 0, 24, TZ) is None


def test_own_sun_counts_as_the_feed_in_payment() -> None:
    good = good_time(*light(10, [0.3] * 12, [3000.0] * 5 + [0.0] * 7), 8, 21, TZ)
    assert good.sun == 1.0 and good.cost == pytest.approx(0.08) and good.end.astimezone(TZ).hour == 15
    assert hour_cost(0.3, 500, 0.1) == pytest.approx(0.2) and hour_cost(0.3, -200, 0.1) == 0.3


def test_the_night_is_told_the_evening_before() -> None:
    good = good_time(*light(20, NIGHT), 8, 21, TZ)
    assert good.night and good.start.astimezone(TZ).hour == 0 and good.end.astimezone(TZ).hour == 5 and good.now == 0.38
    assert good_time(*light(19, NIGHT), 8, 21, TZ) is None  # still time to wait
    assert good_time(*light(20, NIGHT[:1] + [0.35] * 13 + [0.17] * 3 + [0.36]), 8, 21, TZ) is None  # at ten: told by day


def test_cheaper_than_usual() -> None:
    assert day_low([0.3, 0.2, 0.1, 0.4]) == pytest.approx(0.15) and day_low([0.3]) is None
    assert usual([0.2, None, 0.2, 0.2, 0.2]) is None and usual([0.1, 0.2, 0.2, 0.3, 0.5]) == 0.2
    assert special(0.18, 0.2) and not special(0.185, 0.2) and not special(0.1, None)
    assert not special(0.0, 0.0) and not special(-0.005, 0.0) and special(-0.05, -0.02)


async def _cheap(hass, freezer, prices, hour, **conf):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    freezer.move_to(datetime(2026, 12, 1, hour, tzinfo=TZ))
    co = await _setup(hass, cheap_notify="notify.mobile_app_pixel", **conf)
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    co.light_now = light(hour, prices)[0]
    return co, phone


async def test_it_is_sent_once_a_day(hass: HomeAssistant, freezer) -> None:
    co, phone = await _cheap(hass, freezer, NOON, 12, cheap_when="all")
    assert co.cheap_due()
    await co.async_cheap_tick()
    await co.async_cheap_tick()
    assert len(phone) == 1 and not co.cheap_due() and co.sched["cheap_sent"] == "2026-12-01"
    assert phone[0].data["title"] == "Strom ist gerade günstig"
    assert phone[0].data["message"].startswith("Bis 16 Uhr kostet eine kWh etwa 19 ct, heute Abend bis zu 33 ct.")
    assert phone[0].data["data"]["url"] == "/home-energy-center/ampel" and phone[0].data["data"]["timeout"] == 4 * 3600
    # Loaded anew, by a restart or by saving the settings: still only one.
    entry = co.config_entry
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    co = entry.runtime_data
    co.light_now = light(12, NOON)[0]
    assert co.sched["cheap_sent"] == "2026-12-01" and not co.cheap_due()
    # The next day there may be another one.
    co.sched["cheap_sent"] = "2026-11-30"
    assert co.cheap_due()


async def test_the_evening_message(hass: HomeAssistant, freezer) -> None:
    co, phone = await _cheap(hass, freezer, NIGHT, 20, cheap_when="all")
    await co.async_cheap_tick()
    assert phone[0].data["title"] == "Heute Nacht ist Strom günstig"
    assert phone[0].data["message"].startswith("Von 0 Uhr bis 5 Uhr kostet eine kWh etwa 18 ct statt 38 ct jetzt.")


async def test_only_when_it_is_cheaper_than_usual(hass: HomeAssistant, freezer, monkeypatch) -> None:
    co, phone = await _cheap(hass, freezer, NOON, 12)
    asked, low = [], 0.19

    async def lows():
        asked.append(1)
        return low

    monkeypatch.setattr(co, "_async_read_lows", lows)
    await co.async_cheap_tick()
    await co.async_cheap_tick()
    assert not phone and len(asked) == 1 and co.sched["cheap_sent"] is None  # may still come today
    low = 0.24
    co._cheap_usual = None
    await co.async_cheap_tick()
    assert len(phone) == 1


async def test_a_failed_read_sends_nothing(hass: HomeAssistant, freezer, monkeypatch) -> None:
    co, phone = await _cheap(hass, freezer, NOON, 12)

    async def lows():
        raise RuntimeError

    monkeypatch.setattr(co, "_async_read_lows", lows)
    await co.async_cheap_tick()
    assert not phone and not co._cheap_busy


async def test_what_was_usual_is_read_from_the_past(hass: HomeAssistant, freezer, monkeypatch) -> None:
    """Each day's cheapest two hours in a row, with the sun left over; days without a price do not count."""
    from custom_components.home_energy_center import balance

    co, _phone = await _cheap(hass, freezer, NOON, 12, price_entity="sensor.price", pv_power=["sensor.pv"], feed_in=8.0)
    hass.states.async_set("sensor.price", "0.3", {"unit_of_measurement": "EUR/kWh"})
    hass.config.components.add("recorder")
    spans, days = [], 14

    async def means(_hass, _conf, start, end, source=None):
        spans.append((start, end))
        price, grid, pv = {}, {}, {}
        t = dt_util.as_utc(start)
        while t < end:
            local = t.astimezone(TZ)
            if (end - t).days < days:
                price[t] = 0.2 if local.hour in (2, 3) else 0.3
            sunny = local.hour in (12, 13)
            grid[t], pv[t] = (-2000.0, 2500.0) if sunny else (500.0, 0.0)
            t += timedelta(hours=1)
        return {"sensor.price": price, "sensor.grid": grid, "sensor.pv": pv}, None

    monkeypatch.setattr(balance, "_async_means", means)
    assert await co._async_read_lows() == pytest.approx(0.08)  # noon: all of it own sun
    assert spans == [(datetime(2026, 11, 17, tzinfo=TZ), datetime(2026, 12, 1, tzinfo=TZ))]
    days = 3
    assert await co._async_read_lows() is None


async def test_nothing_without_a_target(hass: HomeAssistant, freezer) -> None:
    co, _phone = await _cheap(hass, freezer, NOON, 12, cheap_when="all")
    co.conf.pop("cheap_notify")
    assert not co.cheap_due()


async def test_the_test_message(hass: HomeAssistant, freezer, hass_ws_client, hass_read_only_access_token) -> None:
    admin, reader = await hass_ws_client(hass), await hass_ws_client(hass, hass_read_only_access_token)
    hass.states.async_set("notify.display", "unknown")
    co = await _setup(hass)
    entity = async_mock_service(hass, "notify", "send_message")
    ask = {"type": f"{DOMAIN}/cheap/test", "target": "notify.display"}
    await admin.send_json_auto_id(ask)
    assert (await admin.receive_json())["result"] == {"sent": True}
    assert entity[0].data["title"] == "Test: Electricity is cheap right now" and "19 ct" in entity[0].data["message"]
    assert co.sched["cheap_sent"] is None  # today's own message may still come
    await reader.send_json_auto_id(ask)
    assert (await reader.receive_json())["error"]["code"] == "unauthorized"
    await admin.send_json_auto_id({**ask, "target": "light.kitchen"})
    assert not (await admin.receive_json())["success"]


async def test_the_words_for_sun_and_a_dear_tomorrow(hass: HomeAssistant, freezer) -> None:
    co, phone = await _cheap(hass, freezer, NOON, 12)
    now = dt_util.utcnow()
    dear = co.light_now.worst
    await co._async_tell_cheap("notify.mobile_app_pixel", Good(False, now, now + timedelta(hours=3), 0.0, 1.0, 0.0, dear))
    assert phone[0].data["message"].startswith("Bis 15 Uhr reicht die eigene Sonne. Eine kWh kostet dich etwa 0 ct, heute Abend bis zu 33 ct.")
    await co._async_tell_cheap("notify.mobile_app_pixel", Good(True, now, now + timedelta(hours=3), 0.18, 0.0, 0.2, dear))
    assert "etwa 18 ct, sonst bis zu 33 ct." in phone[1].data["message"]


async def test_the_settings_are_checked(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.grid", "100", W)
    async_mock_service(hass, "notify", "mobile_app_pixel")
    base = {"grid_power": "sensor.grid"}
    assert "cheap_notify" not in validate(hass, {**base, "cheap_notify": "notify.mobile_app_pixel"})
    assert validate(hass, {**base, "cheap_notify": "notify.nobody"})["cheap_notify"] == "entity_not_found"
    assert validate(hass, {**base, "cheap_notify": "switch.x"})["cheap_notify"] == "invalid"
