"""Reading the mapped entities, their names, the event log and service calls."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from homeassistant.const import ATTR_FRIENDLY_NAME, ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import State, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from ..const import (
    LIMIT_ENTITIES,
    BALCONY_SETTINGS, BATTERY_SETTINGS, CONF_EV_POWER, CONF_NAMES, CONF_EV_SOC, CONF_GRID_POWER, CONF_HOUSE_POWER, CONF_EV_CAPACITY,
    CONF_EV_CAPACITY_ENTITY, SCHEDULE_LOG_SIZE,
)
from ..model import Snapshot, setting_value, to_watts
from .common import CALL_TIMEOUT_S, _LOGGER

# Words a power sensor's name ends with that say what is measured, not what the device is.
POWER_SUFFIX = re.compile(r"[\s_-]+(?:aktuelle\s+)?(?:leistung|wirkleistung|power|active\s+power|current\s+power)$", re.IGNORECASE)


class BaseMixin:
    """Reading the mapped entities, their names, the event log and service calls."""

    def _state(self, entity_id: str | None) -> State | None:
        return self.hass.states.get(entity_id) if entity_id else None

    def _is_stale(self, state: State) -> bool:
        return (dt_util.utcnow() - state.last_reported).total_seconds() > self.stale_after_s

    def _stale_ids(self) -> set[str]:
        out: set[str] = set()
        if not self.stale_after_s:
            return out
        for eid in (self.conf.get(CONF_GRID_POWER), self.conf.get(CONF_HOUSE_POWER)):
            st = self._state(eid)
            if st and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN) and self._is_stale(st):
                out.add(eid)
        return out

    def _number(self, entity_id: str | None) -> float | None:
        st = self._state(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(st.state)
        except ValueError:
            return None

    def ev_capacity(self) -> float | None:
        """The car's battery size in kWh: from its entity where one is set and usable, else the number."""
        ent = self.conf.get(CONF_EV_CAPACITY_ENTITY)
        st = self._state(ent)
        value = setting_value(self._number(ent), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), "kwh") if st else None
        return round(value, 3) if value else self.conf.get(CONF_EV_CAPACITY)

    def settings(self) -> dict[str, Any]:
        """The settings with each value of the home battery and the balcony storage read from its entity where one is set and usable."""
        conf = dict(self.conf)
        for key, ent, kind in (*BATTERY_SETTINGS, *BALCONY_SETTINGS):
            st = self._state(conf.get(ent))
            value = setting_value(self._number(conf.get(ent)), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), kind) if st else None
            if value is not None:
                conf[key] = round(value, 3)
        return conf

    def limit_of(self, entity_id: str | None) -> dict[str, Any] | None:
        """A charge limit the panel may set: a usable number entity in %, with its own range."""
        st = self._state(entity_id)
        if st is None or entity_id.split(".", 1)[0] not in ("number", "input_number"):
            return None
        value = setting_value(self._number(entity_id), st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), "pct")
        if value is None:
            return None
        low, high, step = (st.attributes.get(k) for k in ("min", "max", "step"))
        return {"entity": entity_id, "value": value, "min": float(low if low is not None else 0),
                "max": float(high if high is not None else 100), "step": float(step or 1)}

    def limits(self, battery: str) -> dict[str, dict[str, Any] | None]:
        """The settable minimum and maximum charge level of the home battery or the balcony storage."""
        return {which: self.limit_of(self.conf.get(LIMIT_ENTITIES[battery, which])) for which in ("min", "max")}

    def _watts(self, entity_id: str | None, invert: bool = False) -> float | None:
        st = self._state(entity_id)
        value = self._number(entity_id)
        if st is None or value is None:
            return None
        return to_watts(value, st.attributes.get(ATTR_UNIT_OF_MEASUREMENT), invert)

    def name_of(self, entity_id: str) -> str:
        """Own name set in the panel, else the friendly name, else the entity id."""
        own = (self.conf.get(CONF_NAMES) or {}).get(entity_id)
        if own:
            return str(own)
        st = self._state(entity_id)
        return str(st.attributes.get(ATTR_FRIENDLY_NAME, entity_id)) if st else entity_id

    def car_name(self) -> str:
        """The car's name: an own name for it, else its device's (where its charge level comes from).

        Empty without either: the wallbox's name is not the car's, the panel then says "Auto".
        """
        power, soc = self.conf[CONF_EV_POWER], self.conf.get(CONF_EV_SOC)
        own = (self.conf.get(CONF_NAMES) or {}).get(power)
        if own:
            return str(own)
        if soc:
            ent = er.async_get(self.hass).async_get(soc)
            dev = dr.async_get(self.hass).async_get(ent.device_id) if ent and ent.device_id else None
            if dev and (dev.name_by_user or dev.name):
                return str(dev.name_by_user or dev.name)
        return ""

    def label_of(self, entity_id: str) -> str:
        """The device's name for a power sensor: "Solarbank Leistung" reads as "Solarbank"."""
        name = self.name_of(entity_id)
        if (self.conf.get(CONF_NAMES) or {}).get(entity_id):
            return name
        return POWER_SUFFIX.sub("", name).strip() or name

    def icon_of(self, entity_id: str) -> str | None:
        """The icon set on the entity (e.g. "mdi:heat-pump"), a hint for the panel's symbol."""
        st = self._state(entity_id)
        icon = st.attributes.get("icon") if st else None
        return str(icon) if icon else None


    @property
    def surplus_w(self) -> float | None:
        """Solar power left after the house (without the car): what a car could take now."""
        return self.surplus_of(self.data)

    def surplus_of(self, s: Snapshot | None) -> float | None:
        if s is None or s.house is None:
            return None
        # What goes from the balcony modules straight into their storage is not there to take.
        return max(0.0, s.pv_total - s.bank_dc - (s.house - s.ev))

    @callback
    def _log(self, kind: str, **data: Any) -> None:
        """Remember a decision of the automation, so the panel can say why it did what it did."""
        log = list(self.sched.get("log") or [])
        if self.dry and not kind.startswith("dry"):
            data["dry"] = True  # decided in the dry run: nothing was switched
        log.append({"at": dt_util.utcnow().isoformat(timespec="seconds"), "k": kind,
                    **{k: v for k, v in data.items() if v is not None}})
        self.sched["log"] = log[-SCHEDULE_LOG_SIZE:]

    async def _async_call(self, domain: str, service: str, data: dict[str, Any]) -> bool:
        try:
            async with asyncio.timeout(CALL_TIMEOUT_S):  # a cloud that hangs must not hold the Energy Center
                await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - a failing wallbox integration must not break the Energy Center
            _LOGGER.warning("Could not call %s.%s for %s: %s", domain, service, data.get("entity_id"), err)
            return False
        return True
