"""Clock times in messages, written in 12 or 24 hours the way the recipient's profile says.

The panel knows the profile of whoever looks at it. A message is written on the server: a phone
belongs to the user who signed in to the app there, any other target follows the language of Home
Assistant.
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util, slugify

_LOGGER = logging.getLogger(__name__)

# The languages of Home Assistant that write clock times with AM and PM, as in the browser.
AM_PM = {"ar", "el", "en", "en-us", "es-419", "hi", "ko", "ml", "ta", "te", "ur", "zh-hant"}


def twelve_hours(time_format: str | None, language: str | None) -> bool:
    """Whether a profile means 12 hours. "system" is the device's own format, which only the device
    knows: here the language decides, as without a choice."""
    if time_format in ("12", "24"):
        return time_format == "12"
    return (language or "en").replace("_", "-").lower() in AM_PM


def clock(at: datetime, h12: bool) -> str:
    """A moment as local clock time: "2:05 PM" or "14:05"."""
    at = dt_util.as_local(at)
    return f"{at.hour % 12 or 12}:{at:%M} {'AM' if at.hour < 12 else 'PM'}" if h12 else f"{at:%H:%M}"


def _phone_user(hass: HomeAssistant, target: str) -> str | None:
    """The user of the phone behind a notify entity or a notify action of the phone app."""
    phones = hass.config_entries.async_entries("mobile_app")
    entity = er.async_get(hass).async_get(target)
    for entry in phones:
        if entity is not None:
            if entry.entry_id == entity.config_entry_id:
                return entry.data.get("user_id")
        elif target == f"notify.{slugify(f'mobile_app_{entry.data.get("device_name")}')}":
            return entry.data.get("user_id")
    return None


async def async_twelve_hours(hass: HomeAssistant, target: str) -> bool:
    """Whether clock times in a message to ``target`` are written in 12 hours."""
    profile: dict[str, Any] = {}
    try:
        if user := _phone_user(hass, target):
            from homeassistant.components.frontend.storage import async_user_store  # noqa: PLC0415

            store = await async_user_store(hass, user)
            # A pair of store and data in older versions of Home Assistant, an object since.
            data = store[1] if isinstance(store, tuple) else store.data
            profile = data.get("language") or {}
    except Exception:  # noqa: BLE001 - the message goes out all the same
        _LOGGER.debug("Could not read the time format for %s", target, exc_info=True)
    return twelve_hours(profile.get("time_format"), profile.get("language") or hass.config.language)
