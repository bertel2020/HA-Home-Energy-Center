"""Events for the notices: each fires once on its edge, only after being armed."""

from datetime import datetime, timedelta, timezone

from custom_components.energy_cockpit.events import EventLog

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


def test_flapping_is_quiet_for_half_an_hour():
    log = EventLog()
    log.observe(T0, _p(soc=90))
    log.observe(T0 + timedelta(minutes=1), _p(soc=100))
    log.observe(T0 + timedelta(minutes=2), _p(soc=90))
    log.observe(T0 + timedelta(minutes=3), _p(soc=100))
    assert _ids(log) == ["bat_full"]


def test_car_done_only_after_a_real_run_that_reached_the_target():
    log = EventLog()
    car = lambda w, soc: {"name": "Auto", "w": w, "soc": soc, "target": 80, "connected": True}  # noqa: E731
    log.observe(T0, _p(ev=car(3000, 50)))
    log.observe(T0 + timedelta(minutes=20), _p(ev=car(0, 60)))  # paused by a cloud, target not reached
    assert _ids(log) == []
    log.observe(T0 + timedelta(minutes=30), _p(ev=car(3000, 60)))
    log.observe(T0 + timedelta(minutes=35), _p(ev=car(0, 80)))  # too short a run
    assert _ids(log) == []
    log.observe(T0 + timedelta(hours=1), _p(ev=car(3000, 70)))
    log.observe(T0 + timedelta(hours=2), _p(ev=car(0, 80)))
    assert _ids(log) == ["ev_done"]
    assert log.recent()[0]["p"] == {"name": "Auto", "soc": 80}


def test_plan_falling_short_and_negative_price():
    log = EventLog()
    sched = lambda ok: {"name": "Auto", "w": 0, "schedule": {"ready_by": "07:00", "state": "ok", "deadline": "2026-12-10T07:00:00+01:00",  # noqa: E731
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
