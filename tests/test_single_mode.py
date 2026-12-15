"""„Smart einmalig“ ohne Abfahrt: kleinster Strom, mit Sonne mehr; ohne solchen Modus voll."""
from custom_components.home_energy_center.coordinator.plan import PlanMixin


class _Stub(PlanMixin):
    def __init__(self, options, **sched):
        self.sched = {"price_cap": None, **sched}
        self._options = options
        self._last_why = None

    def _mode_options(self):
        return self._options

    def price_eur_kwh(self):
        return 0.3


def test_single_without_departure_charges_at_smallest_current():
    s = _Stub(["off", "pv", "minpv", "now"], single=True)
    assert s._want_mode({"state": "none"}, False) == {"mode": "minpv", "why": "single"}


def test_single_without_minpv_falls_back_to_now():
    s = _Stub(["off", "pv", "now"], single=True)
    assert s._want_mode({"state": "none"}, False) == {"mode": "now", "why": "single"}


def test_always_without_departure_stays_sun_only():
    s = _Stub(["off", "pv", "minpv", "now"], single=False)
    assert s._want_mode({"state": "none"}, False) == {"mode": "pv", "why": "sun"}
