"""The car check: charging loss by power, consumption and battery against a year ago."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.home_energy_center.carcheck import bad, evaluate, keep, per10, power_class
from custom_components.home_energy_center.config_flow import validate
from custom_components.home_energy_center.sessions import SessionTracker

from .test_init import MAPPING
from .test_weekly import W, _setup

TODAY, TZ = date(2026, 12, 28), ZoneInfo("Europe/Berlin")
CAP = 80.0


def stamp(days_ago, hour=12):
    d = TODAY - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, hour, tzinfo=TZ).isoformat()


def charge(days_ago, kw=11.0, kwh=30.0, loss=8.0, grid=1.0, size=CAP, price=0.30, **more):
    """A measured charge: 30 % of rise and what the wallbox gave for it."""
    s = {"start": stamp(days_ago), "end": stamp(days_ago, 15), "kwh": kwh, "minutes": round(kwh / kw * 60), "grid_kwh": round(kwh * grid, 2),
         "pv_kwh": round(kwh * (1 - grid), 2), "bat_kwh": 0.0, "cost_eur": round(kwh * grid * price, 2)}
    if loss is not None:
        s.update(loss=round(loss), pct=30.0, pct_kwh=round(size * 0.3 / (1 - loss / 100), 2))
    return {**s, **more}


def drive(days_ago, per100=18.0, base=None, km=80.0):
    return {"at": stamp(days_ago), "km": km, "drop": per100 * km / 100 / CAP * 100, "per100": per100, "base": base or per100}


def check(sessions=(), drives=(), **more):
    return evaluate(list(sessions), list(drives), **{"cap": CAP, "health": None, "told": False, "price": 0.30, "feed": 0.08, "fine": {}, "today": TODAY, "tz": TZ, **more})


# ---------- the loss ----------


@pytest.mark.parametrize(("kw", "cls"), [(1.4, 0), (2.9, 0), (3.7, 1), (7.4, 2), (11.0, 3), (22.0, 3)])
def test_the_power_of_a_charge(kw, cls):
    assert power_class(charge(1, kw)) == cls


def test_what_was_measured():
    assert per10(charge(1, loss=20), CAP) == pytest.approx(10.0)
    old = {k: v for k, v in charge(1, loss=20).items() if k not in ("pct", "pct_kwh")}
    assert per10(old, CAP) == pytest.approx(10.0)  # from before the rise was kept
    assert per10(charge(1, loss=None), CAP) is None and per10(old, None) is None


def test_slow_charging_costs():
    slow = [charge(d, 2.0, loss=18, grid=0.8) for d in range(1, 340, 8)]
    x = check(slow + [charge(d) for d in range(2, 340, 12)])["loss"]
    assert [c["loss"] for c in x["classes"]] == [18, None, None, 8]
    kwh = 30.0 * len(slow)
    lost = kwh * (1 - 0.82 / 0.92)
    assert x["extra_kwh"] == pytest.approx(lost, rel=0.01) and x["extra_grid"] == pytest.approx(lost * 0.8, rel=0.01)
    assert x["eur"] == pytest.approx(lost * (0.8 * 0.30 + 0.2 * 0.08), rel=0.02)
    assert x["slow"] and x["classes"][0]["high"] and not x["classes"][3]["high"] and not x["sunny"]
    assert x["since"] is None  # about a year: the cost is per year


def test_slow_charging_with_sun_is_worth_it():
    x = check([charge(d, 2.0, loss=18, grid=0.05) for d in range(1, 340, 20)] + [charge(d) for d in range(2, 340, 12)])["loss"]
    assert not x["slow"] and x["sunny"] and x["eur"] < 20


def test_too_few_charges_have_no_loss():
    x = check([charge(1, 2.0, loss=18), charge(3, 2.0, loss=18), charge(5), charge(7), charge(20)])["loss"]
    assert x["classes"][0]["loss"] is None and x["classes"][0]["n"] == 2 and x["classes"][3]["loss"] == 8
    assert (x["all"], x["slow"], x["eur"], x["since"]) == (8, False, 0.0, (TODAY - timedelta(days=20)).isoformat())


def test_charges_without_a_measurement_count_for_nothing():
    x = check([charge(d, loss=None) for d in range(1, 90, 5)])["loss"]
    assert x["all"] is None and x["measured"] == 0 and x["n"] == 18


def test_another_car_and_old_charges_stay_out():
    x = check([charge(d, other=True) for d in range(1, 9)] + [charge(d) for d in range(400, 420)])["loss"]
    assert x["n"] == 0


def test_a_capacity_entered_too_big_is_no_gain():
    """More in the battery than the wallbox gave: the loss is 0, not negative."""
    x = check([charge(d, size=90.0, loss=4) for d in range(1, 30, 3)], cap=95.0)["loss"]
    assert x["classes"][3]["loss"] == 0


def test_without_a_price_there_is_no_cost():
    s = [charge(d, 2.0, loss=18, cost_eur=0.0, noprice_kwh=30.0) for d in range(1, 340, 8)] + [charge(d) for d in range(2, 340, 12)]
    x = check(s, price=None)["loss"]
    assert x["eur"] is None and not x["slow"] and x["extra_kwh"] > 0


# ---------- the consumption ----------


def test_consumption_as_a_year_ago():
    x = check(drives=[drive(d) for d in range(1, 760, 5)])["drive"]
    assert (x["state"], x["pct"], x["now"], x["since"]) == ("ok", 0, 18.0, None)
    assert len(x["months"]) == 12 and x["months"][-1]["m"] == "2026-12" and x["months"][0]["prev"] == 18.0
    assert x["summer"] == 18.0 and "ratio" not in x["months"][0]


def test_consumption_is_higher_for_weeks():
    x = check(drives=[drive(d, 20.7 if d < 70 else 18.0) for d in range(1, 760, 5)])
    assert (x["drive"]["state"], x["drive"]["pct"], x["drive"]["since"]) == ("high", 15, "2026-11")
    assert bad(x) == [("drive", 15)]


def test_the_cold_is_no_higher_consumption():
    """More as driven, the same at 15 °C."""
    x = check(drives=[drive(d, 24.0 if d < 70 else 18.0, base=18.0) for d in range(1, 760, 5)])["drive"]
    assert (x["state"], x["pct"], x["now"]) == ("ok", 0, 24.0)


def test_one_long_trip_is_no_verdict():
    trip = [drive(d) for d in range(5, 760, 5)] + [drive(2, 26.0, km=900.0)]
    x = check(drives=trip)["drive"]
    assert x["state"] == "watch" and x["pct"] >= 10


def test_consumption_without_a_year_before():
    assert check()["drive"]["state"] == "new"
    x = check(drives=[drive(d) for d in range(1, 90, 5)])["drive"]
    assert (x["state"], x["pct"], x["now"]) == ("new", None, 18.0)
    # Driven a year ago, but hardly now.
    assert check(drives=[drive(d) for d in range(60, 760, 5)])["drive"]["state"] == "few"


def test_consumption_called_all_right():
    d = [drive(d, 20.7 if d < 70 else 18.0) for d in range(1, 760, 5)]
    x = check(drives=d, fine={"drive": 15})
    assert x["drive"]["state"] == "fine" and bad(x) == []
    assert check(drives=d, fine={"drive": 10})["drive"]["state"] == "high"  # clearly worse since


# ---------- the battery ----------


def ages(share, **more):
    return [charge(d, size=CAP * (share if d < 100 else 1.0), **more) for d in range(1, 760, 6)]


def test_a_battery_that_ages_as_usual():
    x = check(ages(0.98))["batt"]
    assert (x["state"], x["pct"], x["cls"]) == ("ok", -2, 3) and x["now"] == pytest.approx(8.52, abs=0.02)


def test_a_battery_that_holds_less():
    x = check(ages(0.85))
    assert (x["batt"]["state"], x["batt"]["pct"]) == ("high", -15) and x["batt"]["since"] and bad(x) == [("batt", 15)]
    assert check(ages(0.85), fine={"batt": 15})["batt"]["state"] == "fine"


def test_the_health_from_the_car_is_better_than_the_trend():
    x = check(ages(0.85), health=93.0, told=True)
    assert (x["batt"]["state"], x["batt"]["health"]) == ("ok", 93.0) and bad(x) == []


def test_faster_charging_is_no_weaker_battery():
    """Slow until last year, fast since: fewer kWh for the same level, but only for the smaller loss."""
    s = [charge(d, 11.0 if d < 100 else 2.0, loss=8 if d < 100 else 22) for d in range(1, 760, 6)]
    x = check(s)["batt"]
    assert x["state"] in ("new", "few") and x["pct"] is None


def test_without_a_capacity_only_the_battery_is_compared():
    x = check(ages(0.85), [drive(3)], cap=None)
    assert x["loss"] is None and x["drive"] is None and x["batt"]["state"] == "high"


def test_two_years_of_drives_are_kept():
    assert len(keep([drive(d) for d in (900, 801, 799, 1)], TODAY)) == 2


# ---------- in Home Assistant ----------

PCT = {"unit_of_measurement": "%"}


@pytest.fixture
def morning(freezer):
    """Before the access token is made, or it would come from the future."""
    freezer.move_to(datetime(2026, 12, 28, 10, tzinfo=TZ))
    return freezer


async def _car(hass, freezer, **conf):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    freezer.move_to(datetime(2026, 12, 28, 10, tzinfo=TZ))
    hass.states.async_set("sensor.wallbox", "0", W)
    hass.states.async_set("sensor.level", "50", PCT)
    hass.states.async_set("sensor.wallbox2", "0", W)
    return await _setup(hass, ev_power="sensor.wallbox", ev_soc="sensor.level", ev_capacity=CAP, ev_odometer="sensor.km", **conf)


def _weak(unit) -> None:
    unit.sessions = SessionTracker(ages(0.85))


async def _ask(client, **msg):
    await client.send_json_auto_id(msg)
    return await client.receive_json()


async def test_the_check_and_its_notice(morning, freezer, hass: HomeAssistant, hass_ws_client) -> None:
    co = await _car(hass, freezer)
    client = await hass_ws_client(hass)
    x = (await _ask(client, type="home_energy_center/carcheck"))["result"]
    assert x["available"] and x["odometer"] and not x["health"] and x["drive"]["state"] == "new" and x["loss"]["n"] == 0
    _weak(co)
    tips = lambda: [t["p"] for t in co.payload()["tips"] if t["id"] == "car_odd"]  # noqa: E731
    co.async_update_listeners()
    assert [(p["kind"], p["pct"], p["box"]) for p in tips()] == [("batt", 15, "")]
    # Called all right: no notice any more, and it can be taken back.
    x = (await _ask(client, type="home_energy_center/carcheck/say", part="batt", on=True))["result"]
    assert x["batt"]["state"] == "fine" and co.sched["carcheck"] == {"batt": 15} and tips() == []
    x = (await _ask(client, type="home_energy_center/carcheck/say", part="batt", on=False))["result"]
    assert x["batt"]["state"] == "high" and co.sched["carcheck"] == {} and len(tips()) == 1
    # Back to normal, it is forgotten.
    await co.async_car_say("batt", True)
    co.sessions = SessionTracker(ages(1.0)[:-1])
    assert co.car_check()["batt"]["state"] == "ok" and co.sched["carcheck"] == {}


async def test_the_health_sensor(hass: HomeAssistant, freezer) -> None:
    hass.states.async_set("sensor.soh", "unavailable", PCT)
    co = await _car(hass, freezer, ev_health="sensor.soh")
    _weak(co)
    assert co.car_check()["batt"]["state"] == "ok"  # not said yet, as after a start: no false alarm
    hass.states.async_set("sensor.soh", "93", PCT)
    assert co.car_check()["batt"]["state"] == "ok" and co.car_check_view()["batt"]["health"] == 93.0
    assert validate(hass, {**MAPPING, "ev_power": "sensor.wallbox", "ev_health": "sensor.gone"})["ev_health"] == "entity_not_found"


async def test_every_wallbox_has_its_own(morning, freezer, hass: HomeAssistant, hass_ws_client) -> None:
    co = await _car(hass, freezer, wallboxes=[{"id": "wb2", "name": "Garage", "ev_power": "sensor.wallbox2", "ev_capacity": CAP}])
    box = co.boxes[1]
    _weak(box)
    client = await hass_ws_client(hass)
    assert (await _ask(client, type="home_energy_center/carcheck"))["result"]["batt"]["state"] == "new"
    assert (await _ask(client, type="home_energy_center/carcheck", box="wb2"))["result"]["batt"]["state"] == "high"
    assert not (await _ask(client, type="home_energy_center/carcheck", box="wb9"))["success"]
    assert [x["box"] for b in co.boxes for x in b.car_odd()] == ["wb2"]
    await _ask(client, type="home_energy_center/carcheck/say", part="batt", on=True, box="wb2")
    assert box.sched["carcheck"] == {"batt": 15} and co.sched["carcheck"] == {}


async def test_the_message_on_the_phone(hass: HomeAssistant, freezer) -> None:
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    co = await _car(hass, freezer, push_notify=["notify.mobile_app_pixel"])

    async def tick():
        co._report()
        co._check_push()
        await hass.async_block_till_done()

    _weak(co)
    co.drives = [drive(d, 20.7 if d < 70 else 18.0) for d in range(760, 0, -5)]
    await tick()
    name = co.car_name()
    assert [(c.data["title"], c.data["message"], c.data["data"]["url"]) for c in phone] == [
        (f"{name} verbraucht mehr", "15 % mehr je 100 km als vor einem Jahr, und das seit Wochen. Die Temperatur ist schon herausgerechnet.", "/home-energy-center/auto-check"),
        (f"{name}: Der Akku fasst wohl weniger", "Für denselben Ladestand reichen 15 % weniger Strom als vor einem Jahr.", "/home-energy-center/auto-check"),
    ]
    # Called all right it is still the same case; back to normal it is over.
    await co.async_car_say("batt", True)
    await tick()
    assert "carcheck:ev:batt" in co.sched["push_sent"] and len(phone) == 2
    co.sessions = SessionTracker(ages(1.0)[:-1])
    await tick()
    assert "carcheck:ev:batt" not in co.sched["push_sent"] and "carcheck:ev:drive" in co.sched["push_sent"]


async def test_the_drives_are_kept(hass: HomeAssistant, freezer) -> None:
    co = await _car(hass, freezer)
    for d in (900, 3):
        co.keep_drive(drive(d))
    assert len(co.drives) == 1 and co._session_data()["drives"] == co.drives


async def test_the_drives_learned_before_are_taken_over(hass: HomeAssistant, freezer, hass_storage) -> None:
    hass_storage["home_energy_center.ev_schedule"] = {"version": 1, "minor_version": 1, "key": "home_energy_center.ev_schedule", "data": {"cons": [drive(9), drive(3)]}}
    co = await _car(hass, freezer)
    assert len(co.drives) == 2


async def test_a_measured_charge_keeps_its_rise() -> None:
    t = SessionTracker()
    now = dt_util.utcnow()
    for k in range(5):
        t.observe(now + timedelta(minutes=10 * k), 11000.0, (0.0, 0.0, 1.0), 0.3, 20.0 + k, True)
    t.current.update(eta_kwh=6.0, eta_w=5.4, pct=6.8, pct_kwh=6.0)
    done = t.observe(now + timedelta(minutes=50), 0.0, None, 0.3, 27.0, False)
    assert (done["loss"], done["pct"], done["pct_kwh"]) == (10, 6.8, 6.0)
