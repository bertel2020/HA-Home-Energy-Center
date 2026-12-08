"""Pure energy model for Energy Cockpit.

Everything in here is plain Python without Home Assistant imports, so the
balance logic can be unit-tested in isolation. All powers are in watts.

Sign conventions after normalisation:
- grid:    + import from the grid, - export to the grid
- battery: + discharge into the house, - charge
- pv, ev, consumers: always >= 0
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

UNIT_FACTORS: dict[str, float] = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}

# Deviation between calculated and measured house load that still counts as plausible.
PLAUSIBLE_ABS_W = 50.0
PLAUSIBLE_REL = 0.05


def to_watts(value: float | None, unit: str | None, invert: bool = False) -> float | None:
    """Convert a raw reading to watts and apply the configured sign."""
    if value is None:
        return None
    factor = UNIT_FACTORS.get(unit or "W")
    if factor is None:
        return None
    watts = value * factor
    return -watts if invert else watts


@dataclass(slots=True)
class Inputs:
    """Normalised readings. None means unavailable or stale."""

    grid: float | None
    pv: dict[str, float | None] = field(default_factory=dict)
    battery: float | None = None
    battery_soc: float | None = None
    ev: float | None = None
    ev_soc: float | None = None
    consumers: dict[str, float | None] = field(default_factory=dict)
    house_meter: float | None = None


@dataclass(slots=True)
class Mix:
    """Origin of the house load as shares between 0 and 1."""

    sun: float = 0.0
    battery: float = 0.0
    grid: float = 0.0


@dataclass(slots=True)
class Snapshot:
    """Derived state of the house at one moment."""

    grid_import: float | None
    grid_export: float | None
    pv_total: float
    pv_to_house: float
    pv_to_battery: float
    grid_to_battery: float
    battery_charge: float
    battery_discharge: float
    house: float | None
    ev: float
    consumers_measured: float
    rest: float | None
    mix: Mix | None
    self_sufficiency: float | None
    estimated: bool
    plausibility_delta: float | None
    warnings: list[str] = field(default_factory=list)
    pv_to_grid: float = 0.0
    battery_to_grid: float = 0.0
    battery_to_house: float = 0.0
    grid_to_house: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict."""
        return asdict(self)


def _clean(value: float | None) -> float:
    return max(0.0, value) if value is not None else 0.0


def compute(inputs: Inputs) -> Snapshot:
    """Derive flows, house load and origin mix from normalised readings."""
    warnings: list[str] = []
    pv_total = sum(_clean(v) for v in inputs.pv.values())
    if any(v is None for v in inputs.pv.values()):
        warnings.append("pv_unavailable")
    battery = inputs.battery or 0.0
    charge = max(0.0, -battery)
    discharge = max(0.0, battery)
    ev = _clean(inputs.ev)
    consumers_measured = sum(_clean(v) for v in inputs.consumers.values())

    estimated = False
    grid = inputs.grid
    if grid is None:
        warnings.append("grid_unavailable")
        if inputs.house_meter is None:
            return Snapshot(
                grid_import=None, grid_export=None, pv_total=pv_total, pv_to_house=0.0,
                pv_to_battery=0.0, grid_to_battery=0.0, battery_charge=charge,
                battery_discharge=discharge, house=None, ev=ev,
                consumers_measured=consumers_measured, rest=None, mix=None,
                self_sufficiency=None, estimated=True, plausibility_delta=None,
                warnings=warnings,
            )
        # Fallback: estimate the grid from the measured house load.
        grid = inputs.house_meter - pv_total - battery
        estimated = True

    grid_import = max(0.0, grid)
    grid_export = max(0.0, -grid)

    # Balance: everything that comes in minus what goes out.
    house = max(0.0, grid + pv_total + battery)

    # Attribution. Export comes from PV first, the rest from the battery.
    pv_to_grid = min(pv_total, grid_export)
    battery_to_grid = min(discharge, grid_export - pv_to_grid)
    discharge_to_house = discharge - battery_to_grid
    pv_available = pv_total - pv_to_grid
    # Charging comes from PV first, then from the grid (clamped against sensor lag).
    pv_to_battery = min(charge, pv_available)
    grid_to_battery = min(grid_import, charge - pv_to_battery)
    pv_to_house = pv_available - pv_to_battery
    grid_to_house = grid_import - grid_to_battery

    mix: Mix | None = None
    self_sufficiency: float | None = None
    parts = pv_to_house + discharge_to_house + grid_to_house
    if house > 0 and parts > 0:
        mix = Mix(sun=pv_to_house / parts, battery=discharge_to_house / parts, grid=grid_to_house / parts)
        self_sufficiency = mix.sun + mix.battery

    rest = max(0.0, house - consumers_measured - ev)
    if consumers_measured + ev > house * (1 + PLAUSIBLE_REL) + PLAUSIBLE_ABS_W:
        warnings.append("consumers_exceed_house")

    delta: float | None = None
    if inputs.house_meter is not None and not estimated:
        delta = house - inputs.house_meter
        if abs(delta) > max(PLAUSIBLE_ABS_W, PLAUSIBLE_REL * max(house, 1.0)):
            warnings.append("balance_mismatch")

    return Snapshot(
        grid_import=grid_import, grid_export=grid_export, pv_total=pv_total,
        pv_to_house=pv_to_house, pv_to_battery=pv_to_battery,
        grid_to_battery=grid_to_battery, battery_charge=charge,
        battery_discharge=discharge, house=house, ev=ev,
        consumers_measured=consumers_measured, rest=rest, mix=mix,
        self_sufficiency=self_sufficiency, estimated=estimated,
        plausibility_delta=delta, warnings=warnings,
        pv_to_grid=pv_to_grid, battery_to_grid=battery_to_grid,
        battery_to_house=discharge_to_house, grid_to_house=grid_to_house,
    )


def cost_rate(snapshot: Snapshot, price_eur_kwh: float | None, feed_in_eur_kwh: float | None) -> float | None:
    """Current grid cost in EUR per hour (negative = earning from feed-in)."""
    if snapshot.grid_import is None or price_eur_kwh is None:
        return None
    cost = snapshot.grid_import / 1000 * price_eur_kwh
    if snapshot.grid_export and feed_in_eur_kwh is not None:
        cost -= snapshot.grid_export / 1000 * feed_in_eur_kwh
    return cost
