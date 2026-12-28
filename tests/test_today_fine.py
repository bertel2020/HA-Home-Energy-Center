"""Today in five-minute steps for the curves of the detail sheet."""

from datetime import timedelta

import pytest

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center import history
from custom_components.home_energy_center.history import fine_slots

from .test_init import MAPPING, _states


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def _series(start, *values):
    return {start + timedelta(minutes=5 * i): v for i, v in enumerate(values)}


def test_slots_follow_the_power() -> None:
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    conf = {"grid_power": "sensor.grid"}
    slots = fine_slots(conf, {"sensor.grid": _series(start, 100.0, 900.0)}, dt_util.UTC)
    assert [s["snapshot"]["grid_import"] for s in slots] == [100.0, 900.0]
    assert [s["minute"] for s in slots] == [0, 5]


def test_no_slots_when_a_part_only_has_its_counter() -> None:
    """Without the grid's power the house would come out wrong: the hourly curve stays."""
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    conf = {"grid_import_energy": "sensor.in", "consumers": ["sensor.a"]}
    assert fine_slots(conf, {"sensor.a": _series(start, 50.0)}, dt_util.UTC) == []


def test_a_counter_only_device_leaves_no_rest() -> None:
    """Its use is not known in these steps, so the rest would wrongly contain it."""
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    conf = {"grid_power": "sensor.grid", "consumers": ["sensor.a"], "consumer_meters": {"sensor.a": "sensor.a_kwh"}}
    (slot,) = fine_slots(conf, {"sensor.grid": _series(start, 500.0)}, dt_util.UTC)
    assert slot["consumers"] == [None]
    assert slot["snapshot"]["rest"] is None


async def test_websocket_reads_five_minute_statistics(hass: HomeAssistant, hass_ws_client, freezer) -> None:
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    now = dt_util.now()
    if now.hour < 2:
        freezer.move_to(now.replace(hour=12, minute=30))

    start = dt_util.start_of_local_day()
    meta = {"has_mean": True, "has_sum": False, "name": None, "source": "recorder",
            "statistic_id": "sensor.grid", "unit_of_measurement": "kW"}
    try:
        from homeassistant.components.recorder.models import StatisticMeanType
        meta.update(mean_type=StatisticMeanType.ARITHMETIC, unit_class="power")
    except ImportError:
        pass
    rows = [{"start": start + timedelta(minutes=5 * i), "mean": kw, "min": kw, "max": kw} for i, kw in enumerate((1.0, 3.0))]
    get_instance(hass).async_import_statistics(meta, rows, StatisticsShortTerm)
    await async_wait_recording_done(hass)

    await client.send_json_auto_id({"type": "home_energy_center/today_fine"})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert [s["snapshot"]["grid_import"] for s in msg["result"]["slots"]] == [1000.0, 3000.0]


@pytest.mark.parametrize(("hour", "back"), [(7, timedelta(hours=13)), (20, timedelta(hours=20))])
async def test_reaches_back_past_midnight(hass: HomeAssistant, monkeypatch, hour, back) -> None:
    """The curves show the last 12 hours: in the morning yesterday's evening too, later all of today."""
    seen = []

    async def read(_hass, _conf, start, end, **_kw):
        seen.append(end - start)
        return {}

    monkeypatch.setattr(history, "async_statistics", read)
    now = dt_util.start_of_local_day(dt_util.now().replace(month=6, day=15)) + timedelta(hours=hour)
    await history.async_today_fine(hass, {}, now)
    assert seen == [back]
