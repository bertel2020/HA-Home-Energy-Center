"""Events for the notices: each fires once on its edge, only after being armed."""

from datetime import datetime, timedelta, timezone

from custom_components.home_energy_center.events import EventLog

T0 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _p(soc=None, reserve=10, ev=None, price=0.3):
    bat = {"soc": soc, "reserve": reserve} if soc is not None else None
    return {"sources": {"battery": bat}, "ev": ev, "price": price}


def _ids(log):
    return [e["id"] for e in log.recent()]


def test_reserve_fires_once_after_being_armed():
    log = EventLog()
    log.observe(T0, _p(soc=10))  # at reserve from the start: not news
    assert _ids(log) == []
    log.observe(T0 + timedelta(hours=1), _p(soc=40))
    log.observe(T0 + timedelta(hours=2), _p(soc=10.3))
    log.observe(T0 + timedelta(hours=2, minutes=1), _p(soc=10.3))  # same payload again
    assert _ids(log) == ["bat_reserve"]
    assert log.recent()[0]["p"] == {"soc": 10, "reserve": 10}


def test_full_needs_a_dip_below_the_rearm_level():
    log = EventLog()
    log.observe(T0, _p(soc=100))
    log.observe(T0 + timedelta(hours=1), _p(soc=97))
    log.observe(T0 + timedelta(hours=2), _p(soc=99.5))
    assert _ids(log) == []
    log.observe(T0 + timedelta(hours=3), _p(soc=90))
    log.observe(T0 + timedelta(hours=4), _p(soc=99.2))
    assert _ids(log) == ["bat_full"]


def test_full_is_reached_at_the_charge_limit():
    log = EventLog()
    for hours, soc in enumerate((70, 80)):
        log.observe(T0 + timedelta(hours=hours), {"sources": {"battery": {"soc": soc, "reserve": 10, "max_soc": 80}}})
    assert _ids(log) == ["bat_full"]


def test_flapping_is_quiet_for_half_an_hour():
    log = EventLog()
    log.observe(T0, _p(soc=90))
    log.observe(T0 + timedelta(minutes=1), _p(soc=100))
    log.observe(T0 + timedelta(minutes=2), _p(soc=90))
    log.observe(T0 + timedelta(minutes=3), _p(soc=100))
    assert _ids(log) == ["bat_full"]


def test_plug_in_reminder_when_the_next_date_needs_energy():
    log = EventLog()
    def car(connected, hours_ahead, need=30.0):
        at = (T0 + timedelta(hours=hours_ahead)).isoformat()
        return {"name": "Auto", "w": 0, "connected": connected,
                "schedule": {"next": {"at": at}, "state": "ok", "deadline": at, "plan": {"feasible": True, "need_kwh": need}}}
    log.observe(T0, _p(ev=car(False, 14)))  # too far ahead: armed
    log.observe(T0 + timedelta(minutes=5), _p(ev=car(False, 12)))
    assert _ids(log) == ["ev_plug"] and log.recent()[0]["p"]["kwh"] == 30.0
    log.observe(T0 + timedelta(minutes=10), _p(ev=car(False, 11.9)))
    assert _ids(log) == ["ev_plug"]  # once
    log2 = EventLog()
    log2.observe(T0, _p(ev=car(True, 10)))
    log2.observe(T0 + timedelta(minutes=5), _p(ev=car(False, 10, need=0.2)))  # nothing to charge
    assert _ids(log2) == []


def test_added_events_join_the_log():
    log = EventLog()
    log.add(T0, "ev_charged", kwh=32.0)
    assert _ids(log) == ["ev_charged"]


def test_plan_falling_short_and_negative_price():
    log = EventLog()
    sched = lambda ok: {"name": "Auto", "w": 0, "schedule": {"next": {"soc": 80}, "state": "ok", "deadline": "2026-12-10T07:00:00+01:00",  # noqa: E731
                                                             "plan": {"feasible": ok, "short_kwh": 0 if ok else 4.5}}}
    log.observe(T0, _p(ev=sched(True), price=0.1))
    log.observe(T0 + timedelta(minutes=5), _p(ev=sched(False), price=-0.02))
    assert sorted(_ids(log)) == ["price_negative", "sched_short"]
    short = next(e for e in log.recent() if e["id"] == "sched_short")
    assert short["p"]["kwh"] == 4.5


def test_events_older_than_a_day_are_dropped():
    log = EventLog()
    log.observe(T0, _p(soc=50))
    log.observe(T0 + timedelta(minutes=1), _p(soc=100))
    log.observe(T0 + timedelta(hours=25), _p(soc=100))
    assert _ids(log) == []


def test_each_wallbox_has_its_own_reminder():
    log = EventLog()
    def car(connected, hours_ahead, **box):
        at = (T0 + timedelta(hours=hours_ahead)).isoformat()
        return {"name": "Auto", "connected": connected, **box,
                "schedule": {"next": {"at": at}, "state": "ok", "deadline": at, "plan": {"feasible": True, "need_kwh": 20.0}}}
    def both(connected, hours_ahead):
        p = _p(ev=car(connected, hours_ahead))
        p["evs"] = [{**car(True, hours_ahead), "box": ""}, car(connected, hours_ahead, box="wb2", box_name="Garage")]
        return p
    log.observe(T0, both(False, 14))  # armed, each on its own
    log.observe(T0 + timedelta(minutes=5), both(False, 12))
    plugs = [e["p"] for e in log.recent() if e["id"] == "ev_plug"]
    # The first one's and the Garage's, though the same event within half an hour.
    assert [p.get("wb") for p in plugs] == ["Garage", None]
