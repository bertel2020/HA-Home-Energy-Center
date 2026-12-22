"""Clock times in messages follow the time format in the recipient's profile."""

from datetime import UTC, datetime

from homeassistant.components.frontend.storage import async_user_store
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.clocktime import async_twelve_hours, clock, twelve_hours


@pytest.mark.parametrize(("time_format", "language", "h12"), [
    ("12", "de", True), ("24", "en", False), ("language", "en", True), ("language", "en-GB", False),
    ("language", "de", False), ("system", "de", False), (None, "en", True), (None, None, True),
])
def test_the_profile_decides_and_else_the_language(time_format, language, h12) -> None:
    assert twelve_hours(time_format, language) is h12


@pytest.mark.parametrize(("hour", "long", "short"), [(0, "00:05", "12:05 AM"), (9, "09:05", "9:05 AM"), (12, "12:05", "12:05 PM"), (14, "14:05", "2:05 PM")])
def test_a_clock_time_in_24_and_12_hours(hour, long, short) -> None:
    at = datetime(2026, 6, 1, hour, 5, tzinfo=dt_util.get_default_time_zone()).astimezone(UTC)
    assert (clock(at, False), clock(at, True)) == (long, short)


async def _profile(hass, user_id: str, **profile) -> None:
    store = await async_user_store(hass, user_id)
    (store[1] if isinstance(store, tuple) else store.data)["language"] = profile


async def test_each_phone_follows_its_own_user(hass) -> None:
    for user, name in (("anna", "Pixel 9"), ("ben", "Ben's iPhone"), ("cleo", "Tablet")):
        MockConfigEntry(domain="mobile_app", entry_id=f"app_{user}", data={"user_id": user, "device_name": name}).add_to_hass(hass)
    await _profile(hass, "anna", language="en", time_format="24")
    await _profile(hass, "ben", language="de", time_format="12")
    assert not await async_twelve_hours(hass, "notify.mobile_app_pixel_9")
    assert await async_twelve_hours(hass, "notify.mobile_app_ben_s_iphone")
    # No profile saved yet, or no phone at all: the language of Home Assistant.
    for language, h12 in (("en", True), ("de", False)):
        hass.config.language = language
        assert await async_twelve_hours(hass, "notify.mobile_app_tablet") is h12
        assert await async_twelve_hours(hass, "notify.display") is h12
    # The phone as a notify entity.
    entity = er.async_get(hass).async_get_or_create("notify", "mobile_app", "ben", config_entry=hass.config_entries.async_get_entry("app_ben"))
    assert await async_twelve_hours(hass, entity.entity_id)


async def test_an_unreadable_profile_does_not_stop_the_message(hass, monkeypatch) -> None:
    MockConfigEntry(domain="mobile_app", data={"user_id": "anna", "device_name": "Pixel"}).add_to_hass(hass)

    async def broken(*_):
        raise OSError

    monkeypatch.setattr("homeassistant.components.frontend.storage.async_user_store", broken)
    hass.config.language = "de"
    assert not await async_twelve_hours(hass, "notify.mobile_app_pixel")
