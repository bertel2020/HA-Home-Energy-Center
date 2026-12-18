"""The Energy Center names itself to Zeitarchiv where its client knows the parameter caller."""

from __future__ import annotations

from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center import za_client


class _New:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def get_energy(self, entity_ids, resolution, start, end, tz=None, gaps=True, caller=None):
        self.calls.append((entity_ids, resolution, start, end, tz, gaps, caller))
        return {"entities": {}}

    def get_energy_months(self, year, caller=None):
        self.calls.append((year, caller))
        return {"months": []}


class _Old:
    def get_energy_months(self, year):
        return {"months": [year]}


def test_the_caller_names_the_energy_center_and_its_version() -> None:
    assert za_client.CALLER.startswith("Home Energy Center ")
    assert za_client.CALLER.split(" ")[-1][0].isdigit()


def test_only_a_client_that_knows_caller_gets_it() -> None:
    new, old = _New(), _Old()
    za_client.with_caller(new.get_energy_months)(2024)
    assert new.calls == [(2024, za_client.CALLER)]
    assert za_client.with_caller(old.get_energy_months)(2024) == {"months": [2024]}


async def test_counters_are_asked_with_the_caller(hass: HomeAssistant) -> None:
    client = _New()
    found = za_client.Found(None, client, True, True, True)
    await za_client.async_energy(hass, found, ["sensor.a"], "day", "2024-01-01", "2024-02-01", gaps=False)
    assert client.calls == [(["sensor.a"], "day", "2024-01-01", "2024-02-01", None, False, za_client.CALLER)]


def _entries(hass: HomeAssistant, *clients):
    out = []
    for client in clients:
        entry = MockConfigEntry(domain="zeitarchiv", state=ConfigEntryState.LOADED)
        entry.runtime_data = SimpleNamespace(client=client)
        entry.add_to_hass(hass)
        out.append(entry)
    return out


async def test_the_first_loaded_entry_is_taken_unless_one_is_chosen(hass: HomeAssistant) -> None:
    first, second = _entries(hass, _New(), _New())
    assert za_client.find(hass).entry is first
    assert za_client.find(hass, entry_id=second.entry_id).entry is second
    assert za_client.find(hass, "get_energy_months", second.entry_id).client is second.runtime_data.client


async def test_a_chosen_entry_that_is_not_loaded_is_not_replaced_by_another(hass: HomeAssistant) -> None:
    (first,) = _entries(hass, _New())
    assert za_client.find(hass, entry_id="gone") is None
    assert za_client.find(hass, entry_id=first.entry_id).entry is first


def test_the_setting_names_an_entry_or_none() -> None:
    assert za_client.chosen({"za_entry": "abc"}) == "abc"
    assert za_client.chosen({}) is None and za_client.chosen({"za_entry": ""}) is None and za_client.chosen({"za_entry": 5}) is None


async def test_other_calls_wait_for_the_lock_and_are_asked_again_after_a_429(hass: HomeAssistant) -> None:
    """The months of a year go through the same lock as the counters and meet a busy app with the same patience."""
    class Busy(Exception):
        status = 429

    answers = [Busy(), {"months": []}]
    asked: list[int] = []

    def months(year):
        asked.append(year)
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    found = za_client.Found(None, SimpleNamespace(), True, True, True)
    slept: list[float] = []

    async def sleep(wait):
        slept.append(wait)

    got = await za_client.async_call(hass, found, months, 2026, sleep=sleep)
    assert got == {"months": []} and asked == [2026, 2026] and slept == [2.0]
    assert not za_client.lock(hass, found.client).locked()
