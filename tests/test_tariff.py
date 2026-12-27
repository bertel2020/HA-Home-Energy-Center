"""The tariff comparison: the sums, what moving the car would save, and the fetched prices."""

from datetime import UTC, datetime, timedelta
import random
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant

from custom_components.home_energy_center.spot import SpotHistory, hourly, spot_zone
from custom_components.home_energy_center.tariff import Hour, compare, compare_dynamic, full_days, shift_car

TZ = ZoneInfo("Europe/Berlin")
START = datetime(2026, 1, 1, tzinfo=TZ).astimezone(UTC)


def _hours(n: int, seed: int = 1, start: datetime = START) -> list[Hour]:
    r = random.Random(seed)
    return [Hour(start + timedelta(hours=i), r.uniform(0, 3), 0.30, r.uniform(-0.02, 0.25)) for i in range(n)]


def test_the_difference_splits_into_base_fee_level_and_timing() -> None:
    hours = _hours(2000)
    r = compare(hours, surcharge=0.20, vat=0.19, base_fix=10, base_dyn=15, shift={}, tz=TZ)
    assert abs(r["base_eur"] + r["level_eur"] + r["timing_eur"] - r["difference_eur"]) < 1e-9
    assert abs(sum(m["delta_eur"] for m in r["months"]) - r["difference_eur"]) < 1e-6
    # At the threshold as surcharge both cost the same.
    same = compare(hours, surcharge=r["threshold_ct"] / 100, vat=0.19, base_fix=10, base_dyn=15, shift={}, tz=TZ)
    assert abs(same["difference_eur"]) < 1e-6
    assert r["shifted_eur"] == r["dynamic_eur"] and r["car_kwh"] == 0


def test_months_and_hours_carry_what_the_tiles_open_up() -> None:
    hours = _hours(2000)
    r = compare(hours, surcharge=0.20, vat=0.19, base_fix=10, base_dyn=15, shift={}, tz=TZ)
    assert abs(sum(m["kwh"] for m in r["months"]) - r["import_kwh"]) < 1e-6
    assert all(abs(m["fix_ct"] - 30) < 1e-6 for m in r["months"])
    assert len(r["profile"]) == 24 and abs(sum(p["kwh"] for p in r["profile"]) - r["import_kwh"]) < 1e-6
    # The calculator's line: the difference at another surcharge is linear in it.
    other = compare(hours, surcharge=0.12, vat=0.19, base_fix=10, base_dyn=15, shift={}, tz=TZ)
    assert abs(r["difference_eur"] + (12 - 20) * r["import_kwh"] / 100 - other["difference_eur"]) < 1e-6


def test_the_vat_applies_to_the_spot_price() -> None:
    r = compare([Hour(START, 1.0, 0.30, 0.10)], surcharge=0.20, vat=0.19, base_fix=0, base_dyn=0, shift={}, tz=TZ)
    assert round(r["dynamic_eur"], 4) == 0.319 and round(r["difference_eur"], 4) == 0.019


def test_only_night_charges_move_to_the_cheap_hours() -> None:
    evening = datetime(2026, 3, 2, 19, tzinfo=TZ)
    price = lambda t: 0.05 if t.astimezone(TZ).hour == 3 else 0.20  # noqa: E731

    def session(begin: datetime, kwh: float) -> dict:
        return {"start": begin.isoformat(), "slots": [[begin.astimezone(UTC).isoformat(), 0.0, 0.0, kwh, 0.0]]}

    moved = shift_car([session(evening, 8.0)], price, 11.0, lambda d: 7, TZ)
    assert list(moved) == [evening.astimezone(UTC)]
    kwh, saved = moved[evening.astimezone(UTC)]
    assert kwh == 8.0 and abs(saved - 8 * 0.15) < 1e-9
    # Not more in the cheap hour than the wallbox can give.
    kwh, saved = shift_car([session(evening, 8.0)], price, 5.0, lambda d: 7, TZ)[evening.astimezone(UTC)]
    assert abs(saved - 5 * 0.15) < 1e-9
    assert shift_car([session(evening.replace(hour=12), 8.0)], price, 11.0, lambda d: 7, TZ) == {}
    assert shift_car([session(evening, 8.0)], price, 11.0, lambda d: 2, TZ) == {}  # gone before the cheap hour
    assert full_days(_hours(48), TZ) == 2


def test_the_other_way_round_for_a_dynamic_tariff() -> None:
    hours = [Hour(START + timedelta(hours=i), 1.0, 0.35, 0.20 if i % 24 == 3 else 0.40) for i in range(48)]
    r = compare_dynamic(hours, base_own=15, offer=0.35, base_offer=10, car={hours[3].t: 1.0}, tz=TZ)
    assert r["difference_eur"] < 0  # the fixed offer would have been cheaper here
    assert r["shift_gain_eur"] > 0 and r["unshifted_eur"] > r["paid_eur"]
    at = compare_dynamic(hours, base_own=15, offer=r["threshold_ct"] / 100, base_offer=10, car={}, tz=TZ)
    assert abs(at["difference_eur"]) < 1e-6
    # Each month carries its amount and prices, so another offer can be worked out from them.
    more = compare_dynamic(hours, base_own=15, offer=0.40, base_offer=10, car={}, tz=TZ)
    assert abs(sum(m["kwh"] for m in r["months"]) - r["import_kwh"]) < 1e-6
    assert all(abs(m["fix_ct"] - 35) < 1e-6 for m in r["months"])
    for m, n in zip(r["months"], more["months"], strict=True):
        assert abs(m["delta_eur"] + 5 * m["kwh"] / 100 - n["delta_eur"]) < 1e-6 and abs(m["dynamic_ct"] - n["dynamic_ct"]) < 1e-9


async def test_past_prices_are_fetched_once_and_kept(hass: HomeAssistant, aioclient_mock) -> None:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    first = int((now - timedelta(hours=2)).timestamp())
    aioclient_mock.get(
        "https://api.energy-charts.info/price",
        json={"unix_seconds": [first, first + 900, first + 3600], "price": [100, 200, None]},
    )
    assert hourly({"unix_seconds": [first, first + 900], "price": [100, 200]}) == {first: 0.15}
    history = SpotHistory(hass)
    start = now - timedelta(days=2)
    assert list((await history.async_prices("DE-LU", start)).values()) == [0.15]
    assert list((await history.async_prices("DE-LU", start)).values()) == [0.15]
    assert aioclient_mock.call_count == 1
    query = aioclient_mock.mock_calls[0][1].query
    assert set(query) == {"bzn", "start", "end"}  # nothing else leaves the house
    # A new object reads what was stored.
    assert list((await SpotHistory(hass).async_prices("DE-LU", start)).values()) == [0.15]
    hass.config.country = "FR"
    assert spot_zone(hass) is None


async def test_the_card_says_what_is_missing(hass: HomeAssistant, hass_ws_client) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.home_energy_center.const import DOMAIN

    hass.states.async_set("sensor.grid", "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={"grid_power": "sensor.grid"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_energy_center/tariff"})
    assert (await client.receive_json())["result"] == {"available": False}  # no recorder here


async def test_an_empty_answer_counts_as_failed_and_a_429_waits(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get("https://api.energy-charts.info/price", json={"unix_seconds": [], "price": []})
    history = SpotHistory(hass)
    start = datetime.now(UTC) - timedelta(days=2)
    assert await history.async_prices("DE-LU", start) == {}
    assert history.failed is True

    aioclient_mock.clear_requests()
    aioclient_mock.get("https://api.energy-charts.info/price", status=429, headers={"Retry-After": "7200"})
    again = SpotHistory(hass)
    await again.async_prices("DE-LU", start)
    assert again.failed is True and again._wait == 7200
