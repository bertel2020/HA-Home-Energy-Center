"""Snow on the roof, read from its own yield and the cold."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_energy_center.calibrate import ForecastLog
from custom_components.home_energy_center.const import DOMAIN
from custom_components.home_energy_center.history import async_snow
from custom_components.home_energy_center.snow import snowed_in, without

from .test_init import MAPPING, _states

TZ = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 1, 10, 7, 0, tzinfo=TZ)
COLD = {NOW.date(): -2.0, NOW.date() + timedelta(days=1): 1.0}


def _data(roof_on, now=NOW, dark=()):
    """20 days with 3 kWh forecast at 11, 12 and 13; the balcony always brings a tenth of it."""
    rows, roof, mods = {}, {}, {}
    for back in range(20, -1, -1):
        day = now.date() - timedelta(days=back)
        for h in (11, 12, 13):
            t = datetime(day.year, day.month, day.day, h, tzinfo=TZ).astimezone(dt_util.UTC)
            if t + timedelta(hours=1) > now:
                continue
            fc = 100.0 if back in dark else 3000.0
            rows[t.isoformat()] = [fc, None]
            roof[t], mods[t] = fc * 0.9 * roof_on(back), fc * 0.1
    return rows, {"roof": roof, "mods": mods}


def test_next_to_nothing_yesterday_and_cold_is_snow() -> None:
    rows, made = _data(lambda back: 0.02 if back <= 2 else 1.0)
    out = snowed_in(rows, made, ["roof"], NOW, TZ, COLD)
    assert out == {"roof": {"share": out["roof"]["share"], "days": sorted(COLD)}}
    assert round(out["roof"]["share"], 3) == 0.9
    # Only its own part goes, the balcony stays; the day after tomorrow is open.
    noon = datetime(2026, 1, 10, 12, tzinfo=TZ).astimezone(dt_util.UTC)
    fc = without({noon: 3000.0, noon + timedelta(days=2): 3000.0}, out, TZ)
    assert round(fc[noon]) == 300 and fc[noon + timedelta(days=2)] == 3000.0


def test_no_snow_when_it_thaws_or_the_roof_yields() -> None:
    rows, made = _data(lambda back: 0.02 if back <= 2 else 1.0)
    today, tomorrow = sorted(COLD)
    assert snowed_in(rows, made, ["roof"], NOW, TZ, {today: 5.0, tomorrow: 0.0}) == {}
    assert snowed_in(rows, made, ["roof"], NOW, TZ, {today: 0.0, tomorrow: 6.0})["roof"]["days"] == [today]
    assert snowed_in(rows, made, ["roof"], NOW, TZ, {}) == {}  # no temperature known
    rows, made = _data(lambda back: 0.4 if back <= 2 else 1.0)  # clouds
    assert snowed_in(rows, made, ["roof"], NOW, TZ, COLD) == {}


def test_today_decides_once_it_should_have_brought_enough() -> None:
    noon = NOW.replace(hour=13)
    rows, made = _data(lambda back: 0.02 if back in (1, 2) else 1.0, noon)
    assert snowed_in(rows, made, ["roof"], noon, TZ, COLD) == {}  # free again since this morning
    rows, made = _data(lambda back: 0.0 if back == 0 else 1.0, noon)
    assert "roof" in snowed_in(rows, made, ["roof"], noon, TZ, COLD)  # fell this night


def test_a_dark_day_says_nothing() -> None:
    rows, made = _data(lambda back: 0.02 if back == 2 else 1.0, dark=(1,))
    assert "roof" in snowed_in(rows, made, ["roof"], NOW, TZ, COLD)


def test_too_little_known_is_no_snow() -> None:
    rows, made = _data(lambda back: 0.0)  # a roof that never yielded is a broken sensor
    assert snowed_in(rows, made, ["roof"], NOW, TZ, COLD) == {}
    assert snowed_in({}, made, ["roof"], NOW, TZ, COLD) == {}
    rows, made = _data(lambda back: 0.02 if back > 2 else 1.0)
    assert snowed_in({k: v for k, v in list(rows.items())[-6:]}, made, ["roof"], NOW, TZ, COLD) == {}


async def test_snow_from_the_weather_entity(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone("Europe/Berlin")
    _states(hass)
    conf = {**MAPPING, "pv_power": ["roof", "mods"], "ev_power": "sensor.car", "ev_weather": "weather.home"}
    entry = MockConfigEntry(domain=DOMAIN, data=MAPPING)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    coord.conf = conf
    degrees = -3.0

    async def forecasts(_call):
        return {"weather.home": {"forecast": [{"datetime": (NOW + timedelta(hours=h)).isoformat(), "temperature": degrees} for h in range(41)]}}

    hass.services.async_register("weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY)
    hass.states.async_set("weather.home", "snowy", {"temperature_unit": "°C"})
    rows, made = _data(lambda back: 0.02 if back <= 2 else 1.0)
    coord.forecast_log = ForecastLog(rows)

    async def stats(_hass, _conf, start, end, power=None, other=None):
        return made

    with patch("custom_components.home_energy_center.history.async_statistics", stats):
        coord._temps_read = None
        out = await async_snow(hass, coord, NOW, TZ)
        assert list(out) == ["roof"] and len(out["roof"]["days"]) == 2  # the second system yields
        degrees, coord._temps_read = 7.0, None
        coord._day_highs = {}
        assert await async_snow(hass, coord, NOW, TZ) == {}
        coord.conf = {k: v for k, v in conf.items() if k != "ev_weather"}
        assert await async_snow(hass, coord, NOW, TZ) == {}
