"""Prices listed in sensor attributes, cheapest window and the timeline's price curve."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from custom_components.home_energy_center.history import add_price_curve, build_timeline, price_function
from custom_components.home_energy_center.prices import cheapest_window, hourly_prices
from custom_components.home_energy_center.rates import Tariffs

NOW = datetime(2026, 12, 8, 10, 20, tzinfo=UTC)
H10 = datetime(2026, 12, 8, 10, tzinfo=UTC)


def state(value, **attrs):
    return SimpleNamespace(state=str(value), attributes=attrs)


def test_epex_spot_list():
    data = [{"start_time": "2026-12-08T11:00:00+01:00", "end_time": "2026-12-08T12:00:00+01:00", "price_per_kwh": 0.30312},
            {"start_time": "2026-12-08T12:00:00+01:00", "end_time": "2026-12-08T13:00:00+01:00", "price_per_kwh": 0.29923}]
    got = hourly_prices(state(0.30312, data=data, unit_of_measurement="€/kWh"), NOW)
    assert got == {H10: 0.30312, H10 + timedelta(hours=1): 0.29923}


def test_quarter_hours_are_averaged_and_lists_merged():
    q = [{"start": (H10 + timedelta(minutes=15 * i)).isoformat(), "value": v} for i, v in enumerate([10, 20, 30, 40])]
    tomorrow = [{"start": (H10 + timedelta(days=1)).isoformat(), "value": 5}]
    got = hourly_prices(state(25, raw_today=q, raw_tomorrow=tomorrow, unit_of_measurement="ct/kWh"), NOW)
    assert got == {H10: 25.0, H10 + timedelta(days=1): 5.0}


def test_list_in_other_unit_is_scaled_to_the_state():
    # State in ct/kWh, list in EUR/MWh (factor 0.1).
    data = [{"startsAt": H10.isoformat(), "total": 250.0}, {"startsAt": (H10 + timedelta(hours=1)).isoformat(), "total": 180.0}]
    got = hourly_prices(state(25.0, prices=data), NOW)
    assert got[H10] == 25.0 and round(got[H10 + timedelta(hours=1)], 6) == 18.0


def test_no_list_no_prices():
    assert hourly_prices(state(0.3, friendly_name="Preis", today=[0.1, 0.2]), NOW) == {}
    assert hourly_prices(None, NOW) == {}


def test_cheapest_window():
    vals = [0.1, 0.1, 0.1, 0.4, 0.3, None, 0.2, 0.15, 0.2, 0.25]
    assert cheapest_window(vals, 3) == {"start": 6, "end": 9, "avg": 0.1833}
    assert cheapest_window(vals, 0)["start"] == 0
    assert cheapest_window([0.1, None], 0) is None


def hours(n, now_i):
    return [{"t": (H10 + timedelta(hours=i - now_i)).isoformat(), "kind": "past" if i < now_i else "now" if i == now_i else "forecast",
             "price": 0.284 if i != now_i else None} for i in range(n)]


def test_curve_from_spot_with_fixed_tariff():
    res = {"hours": hours(12, 2), "now_index": 2}
    spot = {H10 + timedelta(hours=k): 0.3 - 0.02 * k for k in range(-2, 6)}
    add_price_curve(res, False, lambda t: spot.get(t), 0.284)
    assert res["hours"][2]["price"] == 0.284
    assert "spot" in res["hours"][0] and "spot" not in res["hours"][11]
    curve = res["price_curve"]
    assert curve["key"] == "spot" and curve["lo"] == 0.2 and curve["hi"] == 0.34
    assert curve["cheap"]["start"] == 5 and curve["cheap"]["end"] == 8


def test_flat_price_draws_no_curve():
    res = {"hours": hours(12, 2), "now_index": 2}
    add_price_curve(res, True, None, 0.284)
    assert res["price_curve"] is None


def test_co2_from_a_sensor_in_grams_or_a_green_share() -> None:
    from types import SimpleNamespace

    from custom_components.home_energy_center.prices import hourly_co2

    now = datetime(2026, 12, 10, 12, 20, tzinfo=UTC)
    grams = SimpleNamespace(state="320", attributes={"unit_of_measurement": "gCO2eq/kWh", "forecast": [
        {"datetime": "2026-12-10T13:00:00+00:00", "carbon_intensity": 250}]})
    hours, g = hourly_co2(grams, now)
    assert g and hours[datetime(2026, 12, 10, 12, tzinfo=UTC)] == 320 and hours[datetime(2026, 12, 10, 13, tzinfo=UTC)] == 250
    share = SimpleNamespace(state="70", attributes={"unit_of_measurement": "%", "forecast": [
        {"start": "2026-12-10T13:00:00+00:00", "gsi": 40}]})
    hours, g = hourly_co2(share, now)
    assert not g and hours[datetime(2026, 12, 10, 12, tzinfo=UTC)] == 30 and hours[datetime(2026, 12, 10, 13, tzinfo=UTC)] == 60


def test_quarter_prices_around_zero_keep_their_unit():
    # EPEX in EUR/kWh with quarters around 0 ct: the mean of the hour (0.00075) against the current
    # quarter (0.004) once looked like a factor of 10, and the whole list came out ten times too high.
    q = [{"start_time": (H10 + timedelta(minutes=15 * i)).isoformat(), "price_per_kwh": v}
         for i, v in enumerate([0.001, -0.002, 0.0, 0.004])]
    q.append({"start_time": (H10 + timedelta(hours=1)).isoformat(), "price_per_kwh": 0.08})
    got = hourly_prices(state(0.004, data=q, unit_of_measurement="€/kWh"), H10 + timedelta(minutes=50))
    assert got[H10 + timedelta(hours=1)] == 0.08 and round(got[H10], 6) == 0.00075


def test_price_near_zero_does_not_decide_the_unit():
    # The list is in ct/kWh like the state, but the current hour is at 0.1 ct while the rest is far higher.
    data = [{"startsAt": H10.isoformat(), "total": 0.1}, {"startsAt": (H10 + timedelta(hours=1)).isoformat(), "total": 25.0},
            {"startsAt": (H10 + timedelta(hours=2)).isoformat(), "total": 28.0}]
    got = hourly_prices(state(0.9, prices=data), NOW)
    assert got[H10 + timedelta(hours=1)] == 25.0


def test_an_hour_the_list_does_not_have_is_not_known_ahead():
    """Its price is today's in its place: fine for a sum, no ground for "cheap tomorrow"."""
    coordinator = SimpleNamespace(conf={"price_entity": "sensor.p"}, newest_price=lambda: 0.18, price_factor=lambda: 1.0,
                                  price_measured=lambda: 0.18, tariffs=Tariffs({}, UTC))
    later = H10 + timedelta(hours=14)
    for means in ({}, {"sensor.p": {H10 - timedelta(hours=1): 0.2}}):
        price = price_function(coordinator, means, {H10: 0.18, H10 + timedelta(hours=1): 0.2})
        assert price.ahead(H10 + timedelta(hours=1)) and not price.ahead(later) and price(later) == 0.18
        # A sensor without a list: its value holds, as long as it has one.
        assert price_function(coordinator, means, {}).ahead(later)
        gone = SimpleNamespace(**{**vars(coordinator), "price_measured": lambda: None})
        assert not price_function(gone, means, {}).ahead(later)
    assert price_function(SimpleNamespace(**{**vars(coordinator), "conf": {}}), {}, {}).ahead(later)  # a fixed price


def test_the_timeline_says_which_prices_are_not_known():
    def price(t):
        return 0.18

    price.ahead = lambda t: t < H10 + timedelta(hours=3)
    hours = build_timeline({"grid_power": "sensor.grid"}, {"sensor.grid": {H10 - timedelta(hours=k): 500.0 for k in range(1, 200)}},
                           {}, NOW, UTC, price, lambda t: 0.08)["hours"]
    ahead = [h for h in hours if h["kind"] == "forecast"]
    assert ahead and all(h.get("price_known", True) == (datetime.fromisoformat(h["t"]) < H10 + timedelta(hours=3)) for h in ahead)
