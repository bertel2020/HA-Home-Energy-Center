"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture(autouse=True)
def no_reading_ahead(request, monkeypatch):
    """With a recorder, a test fills in its statistics after the setup and then asks for them itself.

    The sensors that read the timeline in the background would keep the one from before, and read the
    recorder's database in memory while it is written, which SQLite does not survive.
    """
    if "recorder_mock" in request.fixturenames:
        monkeypatch.setattr("custom_components.home_energy_center.sensor.PlanSensor._async_show", _only_show)


async def _only_show(self) -> None:
    self.async_write_ha_state()
