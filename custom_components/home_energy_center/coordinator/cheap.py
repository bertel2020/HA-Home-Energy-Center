"""Sends the message "electricity is cheap now"."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ..cheap import ALL, BEST, SUNNY, USUAL_DAYS, Good, day_low, good_time, hour_cost, special, usual
from ..clocktime import async_twelve_hours
from ..const import (
    CONF_CHEAP_FROM, CONF_CHEAP_NOTIFY, CONF_CHEAP_TO, CONF_CHEAP_WHEN, DEFAULT_CHEAP_FROM, DEFAULT_CHEAP_TO, DOMAIN,
)
from ..trafficlight import Hour
from .common import _LOGGER
from .weekly import number

URL = "/home-energy-center/ampel"
EVENING = 17  # from this hour on it is "this evening"

FALLBACK = {
    "cheap_now_title": "Electricity is cheap right now",
    "cheap_now": "Until {end} a kWh costs about {cost}, {later} up to {dear}. Good for the washing machine, dryer or dishwasher.",
    "cheap_sun": "Your own sun lasts until {end}. A kWh costs you about {cost}, {later} up to {dear}. Good for the washing machine, dryer or dishwasher.",
    "cheap_evening": "this evening",
    "cheap_after": "after that",
    "cheap_night_title": "Electricity is cheap tonight",
    "cheap_night": "From {start} to {end} a kWh costs about {cost} instead of {dear} now. Tip: set the washing machine's start timer this evening.",
    "cheap_night_upto": "From {start} to {end} a kWh costs about {cost}, otherwise up to {dear}. Tip: set the washing machine's start timer this evening.",
    "cheap_test": "Test: {title}",
}


def oclock(at: datetime, lang: str, h12: bool) -> str:
    """A full hour the way one says it: "4 PM", "16 Uhr" or "16:00"."""
    at = dt_util.as_local(at)
    if h12:
        return f"{at.hour % 12 or 12} {'AM' if at.hour < 12 else 'PM'}"
    return f"{at.hour} Uhr" if lang.startswith("de") and not at.minute else f"{at:%H:%M}"


class CheapMixin:
    """Tells when electricity is cheap, if wished: at most once a day."""

    def _cheap_init(self) -> None:
        self._cheap_usual: tuple[datetime, float | None] | None = None  # worked out in this hour
        self._cheap_busy = False

    def _cheap_good(self) -> Good | None:
        """The good time to tell of now; None too when today's message is out already or nobody is at home."""
        if not self.conf.get(CONF_CHEAP_NOTIFY) or self.is_away or self.sched.get("cheap_sent") == dt_util.now().date().isoformat():
            return None
        return good_time(self.light_now, dt_util.utcnow(), int(self.conf.get(CONF_CHEAP_FROM, DEFAULT_CHEAP_FROM)),
                         int(self.conf.get(CONF_CHEAP_TO, DEFAULT_CHEAP_TO)), dt_util.get_default_time_zone())

    def cheap_due(self) -> bool:
        return not self._cheap_busy and self._cheap_good() is not None

    async def async_cheap_tick(self) -> None:
        """Send the message when it is due; a fault in here is logged once an hour at most."""
        good = self._cheap_good()
        if good is None or self._cheap_busy:
            return
        self._cheap_busy = True
        try:
            if self.conf.get(CONF_CHEAP_WHEN, BEST) != ALL and not special(good.cost, await self._async_usual_low()):
                return
            # Kept first: a target that fails is not tried again every 30 seconds.
            self.sched["cheap_sent"] = dt_util.now().date().isoformat()
            await self._store.async_save(self.sched)
            await self._async_tell_cheap(self.conf[CONF_CHEAP_NOTIFY], good)
        finally:
            self._cheap_busy = False

    async def _async_usual_low(self) -> float | None:
        """What the best time of the last days cost, from the recorder: asked once an hour."""
        hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        if self._cheap_usual is None or self._cheap_usual[0] != hour:
            try:
                value = await self._async_read_lows()
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Could not read what electricity usually costs", exc_info=True)
                value = None
            self._cheap_usual = (hour, value)
        return self._cheap_usual[1]

    async def _async_read_lows(self) -> float | None:
        from ..balance import _async_means  # noqa: PLC0415 - heavy: only when it is asked for
        from ..history import _hours, _inputs_at, price_function  # noqa: PLC0415
        from ..model import compute  # noqa: PLC0415

        if "recorder" not in self.hass.config.components:
            return None
        conf, tz = self.conf, dt_util.get_default_time_zone()
        end = dt_util.start_of_local_day()
        start = dt_util.start_of_local_day(end - timedelta(days=USUAL_DAYS) + timedelta(hours=3))  # over a clock change
        means, _ = await _async_means(self.hass, conf, start, end)
        price, feed_in = price_function(self, means), self.feed_in_function()

        def work() -> float | None:
            days: dict[date, list[float]] = {}
            for t in _hours(start, end):
                value = price(t)
                if value is None or not price.known(t):
                    continue
                snap = compute(_inputs_at(conf, means, t, counters=True))
                spare = 0.0 if snap.house is None else snap.pv_total - snap.bank_dc - snap.house
                days.setdefault(t.astimezone(tz).date(), []).append(hour_cost(value, spare, feed_in(t)))
            return usual(day_low(costs) for costs in days.values())

        return await self.hass.async_add_executor_job(work)

    # ------------------------------------------------------------------ sending

    async def async_test_cheap(self, target: str) -> bool:
        """The message as it would look, with the good time of now or an example."""
        now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        good = good_time(self.light_now, dt_util.utcnow(), 0, 24, dt_util.get_default_time_zone())
        example = Good(False, now, now + timedelta(hours=4), 0.19, 0.0, 0.19, Hour(now + timedelta(hours=8), 0.33))
        return await self._async_tell_cheap(target, good or example, test=True)

    async def _async_tell_cheap(self, target: str, good: Good, test: bool = False) -> bool:
        from homeassistant.helpers.translation import async_get_translations  # noqa: PLC0415

        lang = self.hass.config.language or "en"
        texts = await async_get_translations(self.hass, lang, "exceptions", [DOMAIN])

        def text(key: str, **values: Any) -> str:
            raw = texts.get(f"component.{DOMAIN}.exceptions.{key}.message") or FALLBACK[key]
            try:
                return raw.format(**values)
            except (KeyError, IndexError, ValueError):
                return FALLBACK[key].format(**values)

        h12 = await async_twelve_hours(self.hass, target)
        ct = lambda eur: f"{number(round(eur * 100) or 0, 0, lang)} ct"  # noqa: E731
        values = {"start": oclock(good.start, lang, h12), "end": oclock(good.end, lang, h12), "cost": ct(good.cost)}
        if good.night:
            title = text("cheap_night_title")
            # "instead of now" only where now is dear itself.
            instead = good.now - good.cost >= (good.dear.cost - good.cost) / 2
            message = text("cheap_night", **values, dear=ct(good.now)) if instead else text("cheap_night_upto", **values, dear=ct(good.dear.cost))
        else:
            title = text("cheap_now_title")
            dear = dt_util.as_local(good.dear.t)
            later = text("cheap_evening" if dear.date() == dt_util.now().date() and dear.hour >= EVENING else "cheap_after")
            message = text("cheap_sun" if good.sun >= SUNNY else "cheap_now", **values, later=later, dear=ct(good.dear.cost))
        if test:
            title = text("cheap_test", title=title)
        if self.hass.states.get(target) is not None:
            return await self._async_call("notify", "send_message", {"entity_id": target, "message": message, "title": title})
        data: dict[str, Any] = {"message": message, "title": title}
        if target.split(".", 1)[1].startswith("mobile_app_"):
            # Over with the good time: Android takes the message away then.
            data["data"] = {"url": URL, "clickAction": URL, "tag": f"{DOMAIN}_cheap",
                            "timeout": max(60, int((good.end - dt_util.utcnow()).total_seconds()))}
        return await self._async_call("notify", target.split(".", 1)[1], data)
