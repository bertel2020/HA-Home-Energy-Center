"""Pure energy model for Home Energy Center.

Everything in here is plain Python without Home Assistant imports, so the
balance logic can be unit-tested in isolation. All powers are in watts.

Sign conventions after normalisation:
- grid:    + import from the grid, - export to the grid
- battery: + discharge into the house, - charge
- pv, ev, consumers: always >= 0
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Any

UNIT_FACTORS: dict[str, float] = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}
# Battery settings that may come from an entity: accepted units and the factor to the stored unit.
SETTING_UNITS: dict[str, dict[str, float]] = {
    "kwh": {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0},
    "w": {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0},
    "pct": {"%": 1.0},
}


def setting_value(value: float | None, unit: str | None, kind: str) -> float | None:
    """A battery setting read from an entity, in the unit the fixed number uses; None if unusable."""
    factor = SETTING_UNITS[kind].get(str(unit or "").replace(" ", "").lower())
    if value is None or factor is None or value < 0:
        return None
    return value * factor


def _norm(state: str) -> str:
    return "".join(ch for ch in str(state).strip().lower() if ch not in " _-")


# A wallbox's status words. Plugged: IEC 61851 B, C and D, OCPP Preparing to Finishing, and the
# usual words; not plugged: A, OCPP Available. "ready" and "idle" say nothing about the plug.
PLUGGED = frozenset({
    "connected", "plugged", "pluggedin", "charging", "preparing", "suspendedev", "suspendedevse", "finishing",
    "finished", "complete", "completed", "chargingfinished", "chargingcomplete", "paused", "waitingforcar",
    "verbunden", "eingesteckt", "angeschlossen", "laden", "lädt", "ladend", "ladenbeendet", "pausiert",
})
UNPLUGGED = frozenset({
    "disconnected", "notconnected", "unplugged", "notplugged", "nocar", "novehicle", "available",
    "nichtverbunden", "getrennt", "nichteingesteckt", "keinauto", "keinfahrzeug", "frei",
})


def plug_state(state: str, domain: str = "sensor") -> bool | None:
    """Whether a car is plugged in, from a binary sensor or a wallbox status; None: it does not say."""
    if domain == "binary_sensor":
        return {"on": True, "off": False}.get(state)
    s = _norm(state)
    # IEC 61851 letters, also with the sub-state digit (B1, C2); E and F are faults.
    if s and s[0] in "abcdef" and (len(s) == 1 or (len(s) == 2 and s[1].isdigit())):
        return {"a": False, "b": True, "c": True, "d": True}.get(s[:1])
    if s in UNPLUGGED:
        return False
    return True if s in PLUGGED else None


ON_WORDS = frozenset({"on", "true", "1", "yes", "enabled", "enable", "ein", "an", "ja", "aktiv", "freigegeben"})
OFF_WORDS = frozenset({"off", "false", "0", "no", "disabled", "disable", "aus", "nein", "inaktiv", "gesperrt"})


def on_off(state: str) -> bool | None:
    """On or off from a binary sensor, a switch or a sensor with on/off, true/false, 1/0; None otherwise."""
    s = _norm(state)
    if s in ON_WORDS or s in OFF_WORDS:
        return s in ON_WORDS
    try:
        return float(s) != 0
    except ValueError:
        return None

# Deviation between calculated and measured house load that still counts as plausible.
PLAUSIBLE_ABS_W = 50.0
# Warnings of an hour where a coarse counter was set aside for the power; the panel counts them.
GUARD_WARNINGS = frozenset({"storage_meter_mismatch", "pv_meter_mismatch"})
PLAUSIBLE_REL = 0.05
# Meters never sample at the same instant and the inverter/meter have their own draw, so the
# house-meter comparison needs a wider band than the other plausibility checks.
MISMATCH_ABS_W = 150.0
MISMATCH_REL = 0.10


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
class Cell:
    """A storage beside the first home battery and the first balcony storage."""

    id: str
    w: float | None  # as ``Inputs.battery``, or for a balcony storage as ``Inputs.bank``
    soc: float | None = None
    balcony: bool = False
    pv: str | None = None  # a balcony storage's modules, the key in ``Inputs.pv``
    charge: float | None = None  # its counters, as ``Inputs.battery_charge`` and so on
    discharge: float | None = None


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
    # Past hours only, from the grid meter's counters: both directions on their own, since one hour
    # can hold import and export. None: taken from the sign of ``grid``.
    grid_import: float | None = None
    grid_export: float | None = None
    # A balcony plant with a storage (Anker Solarbank): what it and the house network exchange
    # (+ into the house), and the key in ``pv`` of its modules: DC, behind its battery.
    bank: float | None = None
    bank_soc: float | None = None
    bank_pv: str | None = None
    # Past hours only, from the storages' own counters (W for one hour, >= 0), cell side: what went
    # into the cells and what came out of them. Used only as a pair; None: taken from the power.
    battery_charge: float | None = None
    battery_discharge: float | None = None
    bank_charge: float | None = None
    bank_discharge: float | None = None
    # Past hours only: the power of the PV systems whose part in ``pv`` came from their yield counter.
    # Where the counter puts the house below zero (coarse, or late), that hour takes these instead.
    pv_power: dict[str, float] | None = None
    # Further home batteries and balcony storages.
    more: list[Cell] = field(default_factory=list)

    def homes(self) -> list[tuple[float | None, float | None]]:
        """(power, charge level) of every home battery."""
        return [(self.battery, self.battery_soc), *((c.w, c.soc) for c in self.more if not c.balcony)]

    def banks(self) -> list[tuple[float | None, float | None, str | None]]:
        """(power, charge level, modules) of every balcony storage."""
        return [(self.bank, self.bank_soc, self.bank_pv), *((c.w, c.soc, c.pv) for c in self.more if c.balcony)]


@dataclass(slots=True)
class Flow:
    """One storage's net flow (W): what goes into its cells, what comes out, and of the first what
    comes straight from its own modules."""

    charge: float
    discharge: float
    dc: float = 0.0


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
    # ``battery_*`` above are the home battery and the balcony storage together; of that the latter:
    bank_charge: float = 0.0
    bank_discharge: float = 0.0
    bank_dc: float = 0.0  # from its own modules straight into it, never on the house network
    # Gross energy into and out of both storages together. ``battery_charge``/``battery_discharge``
    # are net per storage (one hour can hold both directions); with counters these are their sums.
    # None: the same as the net values.
    battery_in: float | None = None
    battery_out: float | None = None
    # With further storages each one's own flow: "battery" and "balcony" the first ones, else by id.
    flows: dict[str, Flow] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.battery_in is None:
            self.battery_in = self.battery_charge
        if self.battery_out is None:
            self.battery_out = self.battery_discharge

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict."""
        out = asdict(self)
        if not self.flows:
            del out["flows"]
        return out

    def flow_of(self, key: str) -> Flow:
        """One storage's flow; alone, the home battery is what the balcony storage is not."""
        if key in self.flows:
            return self.flows[key]
        if key == "balcony":
            return Flow(self.bank_charge, self.bank_discharge, self.bank_dc)
        if key == "battery":
            return Flow(self.battery_charge - self.bank_charge, self.battery_discharge - self.bank_discharge)
        return Flow(0.0, 0.0)


def _clean(value: float | None) -> float:
    return max(0.0, value) if value is not None else 0.0


@dataclass(slots=True)
class _Storage:
    """Both storages for one reading: net per storage (for balance and attribution) and gross sums."""

    battery: float  # net of both, + into the house
    charge: float  # net per storage, summed
    discharge: float
    bank_charge: float
    bank_discharge: float
    bank_dc: float
    gross_in: float
    gross_out: float
    metered: bool  # a net value came from counters, not from the power
    flows: dict[str, Flow] = field(default_factory=dict)  # each one's, with further storages


def _storage(inputs: Inputs, own: float, counters: bool) -> _Storage:
    """The storages from their power, or with ``counters`` from their counter pairs where there are any."""
    home_pair = counters and inputs.battery_charge is not None and inputs.battery_discharge is not None
    bank_pair = counters and inputs.bank_charge is not None and inputs.bank_discharge is not None
    # The home battery's net comes from its counters; the balcony storage's stays the AC exchange less
    # its modules, its counters only stand in when that exchange is unknown.
    home = inputs.battery_discharge - inputs.battery_charge if home_pair else inputs.battery or 0.0
    ac_counted = bank_pair and inputs.bank is None
    ac = inputs.bank_discharge - inputs.bank_charge + own if ac_counted else inputs.bank or 0.0
    # Own modules feed the battery first; what it does not pass on to the house stays in it. So the
    # cells see the AC exchange less the modules, and the house balance comes out the same.
    bank = ac - own
    bank_dc = max(0.0, own - max(0.0, ac))
    bank_charge, bank_discharge = max(0.0, -bank), max(0.0, bank)
    home_in, home_out = (inputs.battery_charge, inputs.battery_discharge) if home_pair else (max(0.0, -home), max(0.0, home))
    bank_in, bank_out = (inputs.bank_charge, inputs.bank_discharge) if bank_pair else (bank_charge, bank_discharge)
    out = _Storage(
        battery=home + bank, charge=max(0.0, -home) + bank_charge, discharge=max(0.0, home) + bank_discharge,
        bank_charge=bank_charge, bank_discharge=bank_discharge, bank_dc=bank_dc,
        gross_in=home_in + bank_in, gross_out=home_out + bank_out, metered=home_pair or ac_counted,
    )
    if inputs.more:
        out.flows = {"battery": Flow(max(0.0, -home), max(0.0, home)), "balcony": Flow(bank_charge, bank_discharge, bank_dc)}
    for cell in inputs.more:
        _add_cell(out, inputs, cell, counters)
    return out


def _add_cell(out: _Storage, inputs: Inputs, cell: Cell, counters: bool) -> None:
    """A further storage, reckoned as the first one of its kind, on top of the sums."""
    pair = counters and cell.charge is not None and cell.discharge is not None
    if cell.balcony:
        own = _clean(inputs.pv.get(cell.pv)) if cell.pv else 0.0
        counted = pair and cell.w is None
        ac = cell.discharge - cell.charge + own if counted else cell.w or 0.0
        net, dc = ac - own, max(0.0, own - max(0.0, ac))
    else:
        counted, dc = pair, 0.0
        net = cell.discharge - cell.charge if pair else cell.w or 0.0
    charge, discharge = max(0.0, -net), max(0.0, net)
    out.flows[cell.id] = Flow(charge, discharge, dc)
    out.battery += net
    out.charge += charge
    out.discharge += discharge
    if cell.balcony:
        out.bank_charge += charge
        out.bank_discharge += discharge
        out.bank_dc += dc
    out.gross_in += cell.charge if pair else charge
    out.gross_out += cell.discharge if pair else discharge
    out.metered = out.metered or counted


def _grid_flows(inputs: Inputs, grid: float, estimated: bool, pv_total: float, discharge: float) -> tuple[float, float]:
    """Import and export of the hour: from the grid's counters where there are any, else from the mean."""
    grid_import = max(0.0, grid)
    grid_export = max(0.0, -grid)
    if not estimated:
        bought, sold = inputs.grid_import, inputs.grid_export
        if bought is not None and sold is not None:
            grid_import, grid_export = bought, sold
        elif bought is not None or sold is not None:
            # One counter: the mean is import less export, which gives the other direction. Not where
            # that cannot be (more fed in than there was to feed): a coarse counter or the catch-up
            # after a gap would invent energy, so the sign of the mean stays.
            spare = (pv_total + discharge) * 1.05 + PLAUSIBLE_ABS_W
            if bought is not None:
                grid_import = bought
                if 0.0 <= bought - grid <= spare:
                    grid_export = bought - grid
            else:
                grid_export = sold
                if sold <= spare:
                    grid_import = max(0.0, grid + sold)
    return grid_import, grid_export


def compute(inputs: Inputs) -> Snapshot:
    """Derive flows, house load and origin mix from normalised readings."""
    snap, balance = _compute(inputs)
    if balance is not None and balance < -PLAUSIBLE_ABS_W and inputs.pv_power:
        # A yield counter that is coarse or lags behind can leave an hour with less sun than was fed in.
        # Where the PV power adds up, that hour is taken from the power.
        fixed, again = _compute(replace(inputs, pv={**inputs.pv, **inputs.pv_power}, pv_power=None))
        if again is not None and again >= -PLAUSIBLE_ABS_W:
            fixed.warnings.append("pv_meter_mismatch")
            return fixed
    return snap


def _compute(inputs: Inputs) -> tuple[Snapshot, float | None]:
    """compute, and the house's balance before it is cut at zero (None without one)."""
    warnings: list[str] = []
    pv_total = sum(_clean(v) for v in inputs.pv.values())
    if any(v is None for v in inputs.pv.values()):
        warnings.append("pv_unavailable")
    own = _clean(inputs.pv.get(inputs.bank_pv)) if inputs.bank_pv else 0.0
    st = _storage(inputs, own, counters=True)
    ev = _clean(inputs.ev)
    consumers_measured = sum(_clean(v) for v in inputs.consumers.values())

    estimated = False
    grid = inputs.grid
    if grid is None and inputs.grid_import is not None and inputs.grid_export is not None:
        grid = inputs.grid_import - inputs.grid_export
    if grid is None:
        warnings.append("grid_unavailable")
        if inputs.house_meter is None:
            return Snapshot(
                grid_import=None, grid_export=None, pv_total=pv_total, pv_to_house=0.0,
                pv_to_battery=0.0, grid_to_battery=0.0, battery_charge=st.charge,
                battery_discharge=st.discharge, house=None, ev=ev,
                consumers_measured=consumers_measured, rest=None, mix=None,
                self_sufficiency=None, estimated=True, plausibility_delta=None,
                warnings=warnings, bank_charge=st.bank_charge, bank_discharge=st.bank_discharge, bank_dc=st.bank_dc,
                battery_in=st.gross_in, battery_out=st.gross_out, flows=st.flows,
            ), None
        # Fallback: estimate the grid from the measured house load.
        grid = inputs.house_meter - pv_total - st.battery
        estimated = True

    grid_import, grid_export = _grid_flows(inputs, grid, estimated, pv_total, st.discharge)
    if st.metered and grid_import - grid_export + pv_total + st.battery < -PLAUSIBLE_ABS_W:
        # A coarse counter can put a whole step into one hour, and the house would give energy. Where
        # the storages' power adds up, that hour is taken from the power, gross sums included.
        power = _storage(inputs, own, counters=False)
        if estimated:
            grid = inputs.house_meter - pv_total - power.battery
        flows = _grid_flows(inputs, grid, estimated, pv_total, power.discharge)
        if flows[0] - flows[1] + pv_total + power.battery >= -PLAUSIBLE_ABS_W:
            st, (grid_import, grid_export) = power, flows
            warnings.append("storage_meter_mismatch")
    battery, charge, discharge, bank_dc = st.battery, st.charge, st.discharge, st.bank_dc
    bank_charge, bank_discharge = st.bank_charge, st.bank_discharge

    # Balance: everything that comes in minus what goes out.
    balance = grid_import - grid_export + pv_total + battery
    house = max(0.0, balance)

    # Attribution. Export comes from PV first, the rest from the battery. What the balcony modules
    # put into their own storage never reaches the house network, so it cannot be fed in.
    pv_to_grid = min(pv_total - bank_dc, grid_export)
    battery_to_grid = min(discharge, grid_export - pv_to_grid)
    discharge_to_house = discharge - battery_to_grid
    pv_available = pv_total - pv_to_grid
    # Charging comes from PV first, then from the grid (clamped against sensor lag).
    pv_to_battery = min(charge, pv_available)
    grid_to_battery = min(grid_import, charge - pv_to_battery)
    # With two batteries one may charge while the other gives: that part does not reach the house.
    discharge_to_house -= min(discharge_to_house, charge - pv_to_battery - grid_to_battery)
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
        if abs(delta) > max(MISMATCH_ABS_W, MISMATCH_REL * max(house, 1.0)):
            warnings.append("balance_mismatch")

    return Snapshot(
        grid_import=grid_import, grid_export=grid_export, pv_total=pv_total,
        pv_to_house=pv_to_house, pv_to_battery=pv_to_battery,
        grid_to_battery=grid_to_battery, battery_charge=charge,
        battery_discharge=discharge, house=house, ev=ev,
        consumers_measured=consumers_measured, rest=rest, mix=mix,
        self_sufficiency=self_sufficiency, estimated=estimated,
        plausibility_delta=delta, warnings=warnings,
        bank_charge=bank_charge, bank_discharge=bank_discharge, bank_dc=bank_dc,
        pv_to_grid=pv_to_grid, battery_to_grid=battery_to_grid,
        battery_to_house=discharge_to_house, grid_to_house=grid_to_house,
        battery_in=st.gross_in, battery_out=st.gross_out, flows=st.flows,
    ), balance


def cost_rate(snapshot: Snapshot, price_eur_kwh: float | None, feed_in_eur_kwh: float | None) -> float | None:
    """Current grid cost in EUR per hour (negative = earning from feed-in)."""
    if snapshot.grid_import is None or price_eur_kwh is None:
        return None
    cost = snapshot.grid_import / 1000 * price_eur_kwh
    if snapshot.grid_export and feed_in_eur_kwh is not None:
        cost -= snapshot.grid_export / 1000 * feed_in_eur_kwh
    return cost
