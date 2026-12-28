"""The questions over Home Assistant's real Assist, and over the panel's websocket."""

from datetime import timedelta

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.trafficlight import Hour, as_dict, judge

from .test_init import MAPPING, W, _states

CONF = {**MAPPING, "battery_soc": "sensor.soc", "consumers": ["sensor.heat", "sensor.dish"],
        "appliances": ["sensor.dish"]}


async def _setup(hass: HomeAssistant, conf=CONF) -> MockConfigEntry:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    _states(hass)
    hass.states.async_set("sensor.soc", "62", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.dish", "0", {**W, "friendly_name": "Spülmaschine (Küche)"})
    entry = MockConfigEntry(domain=DOMAIN, data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def ask(hass: HomeAssistant, text: str, lang: str = "de") -> str | None:
    """What Assist says; None where it did not understand."""
    r = await conversation.async_converse(hass, text, None, Context(), language=lang)
    return None if r.response.error_code else r.response.speech["plain"]["speech"]


async def test_assist_answers(hass: HomeAssistant) -> None:
    await _setup(hass)
    assert (await ask(hass, "Wie viel Strom verbrauchen wir gerade?")).startswith("Gerade 2,7 Kilowatt.")
    assert (await ask(hass, "How much power are we using right now?", "en")).startswith("2.7 kilowatts right now.")
    assert await ask(hass, "Was braucht gerade am meisten Strom?") == "sensor.heat mit 1,3 Kilowatt."
    assert "62 Prozent" in await ask(hass, "Reicht der Akku noch?")
    # No recorder here, so no forecast: it says so.
    assert "weiß ich gerade nicht" in await ask(hass, "Wann soll ich die Spülmaschine Küche starten?")
    # No car: that one is not offered, and nothing else is taken away from Home Assistant.
    assert await ask(hass, "Wann ist das Auto voll?") is None
    assert await ask(hass, "Starte die Spülmaschine Küche") is None


async def test_off_and_unloaded(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    q = "Wie viel Strom verbrauchen wir gerade?"
    client = await hass_ws_client(hass)
    for on in (False, True):
        await client.send_json_auto_id({"type": "home_energy_center/questions/set", "on": on})
        assert (await client.receive_json())["result"] == {"on": on}
        await hass.async_block_till_done()
        assert (await ask(hass, q) is not None) is on
        await client.send_json_auto_id({"type": "home_energy_center/questions", "text": q})
        assert ((await client.receive_json())["result"]["key"] == "power") is on
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await ask(hass, q) is None


async def test_a_new_name_is_learnt(hass: HomeAssistant) -> None:
    await _setup(hass)
    hass.states.async_set("sensor.dish", "0", {**W, "friendly_name": "Geschirrspüler"})
    assert await ask(hass, "Wann soll ich den Geschirrspüler starten?") is None
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert await ask(hass, "Wann soll ich den Geschirrspüler starten?") is not None
    assert await ask(hass, "Wann soll ich die Spülmaschine Küche starten?") is None


async def test_the_panel_lists_them(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    await _setup(hass)
    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "home_energy_center/questions", "lang": "de"})
    res = (await user.receive_json())["result"]
    assert res["on"] and res["ready"]
    assert [x["key"] for x in res["list"]] == ["start", "now", "power", "top", "battery", "cost"]
    assert res["list"][0]["q"] == "Wann soll ich Spülmaschine (Küche) starten?" and all(x["a"] for x in res["list"])
    await user.send_json_auto_id({"type": "home_energy_center/questions/set", "on": False})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"


async def test_without_assist(hass: HomeAssistant, hass_ws_client) -> None:
    """The panel answers all the same."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/questions", "lang": "en"})
    res = (await client.receive_json())["result"]
    assert res["ready"] is False and res["list"]
    await client.send_json_auto_id({"type": "home_energy_center/questions", "text": "How much power are we using?"})
    assert "kilowatts" in (await client.receive_json())["result"]["a"]


@pytest.mark.parametrize("key", ["start", "now", "power", "top", "battery", "car", "sun", "cost", "why"])
async def test_a_fault_is_said(hass: HomeAssistant, key: str, monkeypatch) -> None:
    entry = await _setup(hass)

    async def broken(*_a):
        raise ValueError

    monkeypatch.setattr(entry.runtime_data, "_async_facts", broken)
    assert "weiß ich gerade nicht" in await entry.runtime_data.async_answer(key, "de", "tomorrow" if key == "sun" else None)


@pytest.mark.parametrize(("plan", "price", "unit"), [
    ({"prefer": "cheap"}, 0.3, "eur"), ({"prefer": "cheap"}, None, None), ({"prefer": "sun"}, 0.3, "kwh"),
    ({"prefer": "green", "grams": True}, 0.3, "g"), ({"prefer": "green", "grams": False}, 0.3, None)])
async def test_what_a_run_counts_in(hass: HomeAssistant, monkeypatch, plan, price, unit) -> None:
    """The planner's cost is money, grams or kWh, by what it planned with."""
    c = (await _setup(hass)).runtime_data
    now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hours = [now + timedelta(hours=k) for k in range(30)]
    monkeypatch.setattr(c, "_history", (0, 0, {"hours": [{"t": h.isoformat(), "kind": "forecast", "price": price} for h in hours]}))
    assert c._run_unit(plan, [(now, now + timedelta(hours=2)), (hours[20], hours[22])]) == unit


async def test_a_later_start_counted_otherwise_is_not_compared(hass: HomeAssistant, monkeypatch) -> None:
    """Grams up to the finish time, money beyond it: nothing to compare."""
    c = (await _setup(hass)).runtime_data
    now = dt_util.utcnow()

    async def preview(_eid, within=None):
        at = now + timedelta(hours=15 if within else 0)
        return {"start": at.isoformat(), "finish": (now + timedelta(hours=6)).isoformat(), "program": {"minutes": 90}, "sun": 0,
                **({"prefer": "cheap", "grams": False, "cost": 0.2} if within else {"prefer": "green", "grams": True, "cost": 400.0, "now_cost": 400.0})}

    monkeypatch.setattr(c, "async_appliance_preview", preview)
    facts = await c._async_run_facts("sensor.dish")
    assert facts["unit"] == "g" and "later" not in facts


async def test_the_currency_is_home_assistants(hass: HomeAssistant, monkeypatch) -> None:
    entry = await _setup(hass)
    hass.config.currency = "CHF"
    co = entry.runtime_data

    async def ahead():
        return {"totals": {"today": {"hours": 5, "cost_eur": 2.5}}}

    monkeypatch.setattr(co, "_async_look_ahead", ahead)
    assert await co.async_answer("cost", "de") == "Bis jetzt 2 Franken 50."


async def test_the_next_good_time_has_its_own_price(hass: HomeAssistant) -> None:
    co = (await _setup(hass)).runtime_data
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    costs = [0.4, 0.4, 0.16, 0.16, 0.3, 0.3, 0.1, 0.1]
    co.light = as_dict(judge([Hour(t0 + timedelta(hours=i), c) for i, c in enumerate(costs)], t0))
    facts = co._light_facts()
    assert facts["next"] == t0 + timedelta(hours=2) and facts["next_cost"] == pytest.approx(0.16)
