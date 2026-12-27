"""What electricity usually costs in the best time of a day, read from Home Assistant's real statistics."""

from __future__ import annotations

from datetime import timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from .recorder import import_statistics
from .test_weekly import _setup

TZ = ZoneInfo("Europe/Berlin")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before hass, so it comes first here."""
    yield


def import_means(hass: HomeAssistant, eid: str, unit: str, values: dict) -> None:
    meta = {"has_mean": True, "has_sum": False, "name": None, "source": "recorder", "statistic_id": eid, "unit_of_measurement": unit}
    import_statistics(hass, meta, [{"start": t, "mean": v, "min": v, "max": v} for t, v in sorted(values.items())])


async def test_the_usual_low_from_the_recorder(hass: HomeAssistant) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.states.async_set("sensor.price", "30", {"unit_of_measurement": "ct/kWh"})
    today = dt_util.start_of_local_day()
    hours = [dt_util.as_utc(today) - timedelta(hours=k) for k in range(1, 24 * 9)]
    import_means(hass, "sensor.price", "ct/kWh", {t: 16.0 if t.astimezone(TZ).hour in (2, 3) else 30.0 for t in hours})
    import_means(hass, "sensor.grid", "W", {t: 500.0 for t in hours})
    await async_wait_recording_done(hass)
    co = await _setup(hass, price_entity="sensor.price")
    assert await co._async_usual_low() == pytest.approx(0.16)
