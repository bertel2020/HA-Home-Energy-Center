"""The Energy Center names itself to Zeitarchiv where its client knows the parameter caller."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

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
