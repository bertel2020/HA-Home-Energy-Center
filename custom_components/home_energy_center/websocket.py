"""Websocket API: the panel subscribes and gets a push on every recalculation."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT, __version__ as HA_VERSION
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration

from .archive import archive_state, set_recorded
from .away import MAX_DAYS
from .config_flow import clean, full_schema, validate
from .const import (
    CONF_BALCONIES, CONF_BATTERIES, CONF_WALLBOXES,
    LIMIT_SETTINGS, WS_LIMIT,
    CONF_EV_MODE_ENTITY, CONF_FORECAST_SOURCES, CONF_APPLIANCE_SETUP, CONF_PV_EXTRAS, CONF_SWITCH_DEVICES, DOMAIN, ON_PLUG_CHOICES, PRICE_UNITS, SIGNAL_UPDATE, WS_ARCHIVE, WS_ARCHIVE_SET, WS_BALANCE, WS_BALANCE_DAY, WS_BALANCE_PERIOD, WS_BALANCE_YEARS, WS_BASELOAD, WS_BASELOAD_SET, WS_CARCHECK, WS_CARCHECK_SAY, WS_CONFIG, WS_DAY_WHY, WS_DEVICE_FINE, WS_DEVICES, WS_PLANT, WS_PLANT_CAPACITY, WS_PLANT_SAY, WS_PREPAY, WS_PREPAY_SET, WS_REVIEW, WS_TARIFF, WS_WHATIF,
    WS_AUTO_DAY, WS_BANK, WS_CONFIG_SET, WS_HOUSE, WS_EV_CONTROL, WS_EV_SCHEDULE, WS_FORECAST, WS_HISTORY, WS_TODAY_FINE, WS_SESSIONS, WS_SESSIONS_PERIOD, WS_SUBSCRIBE, WS_SUGGEST, WS_APPLIANCE, WS_DIAGNOSTICS, WS_QUESTIONS, WS_QUESTIONS_SET, WS_CHEAP_TEST, WS_PUSH_TEST, WS_AWAY, WS_AWAY_LOOK, MAX_PUSH_TARGETS,
)
from .coordinator.common import CALL_TIMEOUT_S
from .coordinator.plant import CAPACITY_KWH
from .history import async_dashboard_sources, async_forecast_status, async_today_fine
from .model import UNIT_FACTORS
from .sessions import UNITS
from .suggest import suggest
from .counters import EUR, KWH
from .diagnostics import async_get_config_entry_diagnostics


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Register commands once per Home Assistant start."""
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_appliance)
    websocket_api.async_register_command(hass, ws_history)
    websocket_api.async_register_command(hass, ws_today_fine)
    websocket_api.async_register_command(hass, ws_ev_control)
    websocket_api.async_register_command(hass, ws_ev_schedule)
    websocket_api.async_register_command(hass, ws_bank)
    websocket_api.async_register_command(hass, ws_house)
    websocket_api.async_register_command(hass, ws_limit)
    websocket_api.async_register_command(hass, ws_balance)
    websocket_api.async_register_command(hass, ws_balance_period)
    websocket_api.async_register_command(hass, ws_balance_day)
    websocket_api.async_register_command(hass, ws_day_why)
    websocket_api.async_register_command(hass, ws_auto_day)
    websocket_api.async_register_command(hass, ws_balance_years)
    websocket_api.async_register_command(hass, ws_review)
    websocket_api.async_register_command(hass, ws_whatif)
    websocket_api.async_register_command(hass, ws_tariff)
    websocket_api.async_register_command(hass, ws_devices)
    websocket_api.async_register_command(hass, ws_device_fine)
    websocket_api.async_register_command(hass, ws_baseload)
    websocket_api.async_register_command(hass, ws_baseload_set)
    websocket_api.async_register_command(hass, ws_plant)
    websocket_api.async_register_command(hass, ws_plant_say)
    websocket_api.async_register_command(hass, ws_plant_capacity)
    websocket_api.async_register_command(hass, ws_carcheck)
    websocket_api.async_register_command(hass, ws_carcheck_say)
    websocket_api.async_register_command(hass, ws_prepay)
    websocket_api.async_register_command(hass, ws_prepay_set)
    websocket_api.async_register_command(hass, ws_sessions)
    websocket_api.async_register_command(hass, ws_sessions_period)
    websocket_api.async_register_command(hass, ws_config)
    websocket_api.async_register_command(hass, ws_config_set)
    websocket_api.async_register_command(hass, ws_suggest)
    websocket_api.async_register_command(hass, ws_forecast)
    websocket_api.async_register_command(hass, ws_archive)
    websocket_api.async_register_command(hass, ws_archive_set)
    websocket_api.async_register_command(hass, ws_diagnostics)
    websocket_api.async_register_command(hass, ws_questions)
    websocket_api.async_register_command(hass, ws_questions_set)
    websocket_api.async_register_command(hass, ws_cheap_test)
    websocket_api.async_register_command(hass, ws_push_test)
    websocket_api.async_register_command(hass, ws_away)
    websocket_api.async_register_command(hass, ws_away_look)


# Which wallbox a car's command is for: none, the first one; "wb2" and so on, a further one.
_BOX = {vol.Optional("box"): vol.All(str, vol.Match(r"^wb[0-9]{1,3}$"))}


def _box(coordinator: Any, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> Any:
    """The wallbox a command names; None (and an error sent) when there is no such one."""
    if not msg.get("box"):
        return coordinator
    box = next((b for b in coordinator.boxes[1:] if b.box_id == msg["box"]), None)
    if box is None:
        connection.send_error(msg["id"], "unknown_box", "No such wallbox")
    return box


@callback
def _coordinator(hass: HomeAssistant) -> Any:
    for entry in hass.config_entries.async_entries(DOMAIN):
        # runtime_data is set before the entry reaches LOADED, so check the coordinator itself.
        coordinator = getattr(entry, "runtime_data", None)
        if coordinator is not None and not coordinator.closing and coordinator.data is not None:
            return coordinator
    return None


@callback
def current_payload(hass: HomeAssistant) -> dict[str, Any]:
    """Payload of the loaded entry, or a marker while it is (re)loading or not set up."""
    coordinator = _coordinator(hass)
    return coordinator.payload() if coordinator else {"loaded": False}


@websocket_api.websocket_command({vol.Required("type"): WS_SUBSCRIBE})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Stream the Energy Center payload. Any logged-in user may read it, like entity states.

    The subscription is bound to a dispatcher signal instead of a coordinator, so it keeps
    working when the config entry reloads after an options change.
    """

    @callback
    def forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], current_payload(hass)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATE, forward)
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command({vol.Required("type"): WS_FORECAST})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_forecast(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The solar forecasts to choose from, for the settings. Admins only, like the settings."""
    entry = _entry(hass)
    conf = dict(entry.options or entry.data) if entry else {}
    connection.send_result(msg["id"], await async_forecast_status(hass, conf, _coordinator(hass)))


@websocket_api.websocket_command({vol.Required("type"): WS_HISTORY})
@websocket_api.async_response
async def ws_history(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Hourly timeline: yesterday and today from statistics, the rest as forecast.

    Readable by every logged-in user, like the energy dashboard's statistics.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    connection.send_result(msg["id"], await coordinator.async_history())


@websocket_api.websocket_command({vol.Required("type"): WS_TODAY_FINE})
@websocket_api.async_response
async def ws_today_fine(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Today in five-minute steps. Readable by every logged-in user, like the timeline."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"slots": []})
        return
    connection.send_result(msg["id"], await async_today_fine(hass, coordinator.conf, dt_util.now()))


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_EV_CONTROL,
        vol.Required("mode"): str,
        **_BOX,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_ev_control(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set the charge mode (the Energy Center's own or a mapped mode entity). Admins only.

    Only the mode entity chosen in the setup can be changed, and only to an option it offers,
    so the panel cannot be used to call arbitrary services.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    if (coordinator := _box(coordinator, connection, msg)) is None:
        return
    conf = coordinator.conf
    if coordinator.own_control:
        try:
            await coordinator.async_set_own_mode(msg["mode"])
        except ValueError:
            connection.send_error(msg["id"], "invalid_mode", "Unknown charge mode")
            return
        connection.send_result(msg["id"])
        return
    entity_id = conf.get(CONF_EV_MODE_ENTITY)
    state = hass.states.get(entity_id) if entity_id else None
    if state is None or msg["mode"] not in state.attributes.get("options", []):
        connection.send_error(msg["id"], "invalid_mode", "Unknown charge mode")
        return
    try:
        async with asyncio.timeout(CALL_TIMEOUT_S):
            await hass.services.async_call(state.domain, "select_option", {"entity_id": entity_id, "option": msg["mode"]},
                                           blocking=True, context=connection.context(msg))
    except TimeoutError:
        connection.send_error(msg["id"], "failed", f"{entity_id} did not answer within {CALL_TIMEOUT_S} s")
        return
    except (HomeAssistantError, vol.Invalid) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])


_TIME = vol.All(str, vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$"))
_GOAL = {vol.Optional("goal", default=None): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=1, max=2000))),
         vol.Optional("unit", default="%"): vol.In(("%", "km", "kWh"))}
# "off": no departure, the time and goal are kept for when it is switched on again.
_DAY = vol.Any(None, vol.Schema({vol.Required("t"): _TIME, **_GOAL, vol.Optional("off"): True}))


def _iso(value: Any) -> str:
    """A date and time with offset, as the panel sends it."""
    parsed = dt_util.parse_datetime(value) if isinstance(value, str) else None
    if parsed is None:
        raise vol.Invalid("expected an ISO date and time")
    if parsed.tzinfo is None:  # without an offset it is Home Assistant's local time
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return parsed.isoformat()


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_EV_SCHEDULE,
        vol.Optional("auto"): bool,
        vol.Optional("week"): vol.Any(None, vol.All([_DAY], vol.Length(min=7, max=7))),
        vol.Optional("once"): vol.Any(None, vol.Schema({vol.Required("at"): _iso, **_GOAL})),
        # One date that differs from the weekly plan: a time and goal, no departure ({"off": true}), or None for the week again.
        vol.Optional("day"): vol.Schema({
            vol.Required("date"): vol.All(str, vol.Match(r"^\d{4}-\d\d-\d\d$")),
            vol.Required("entry"): vol.Any(None, vol.Schema({vol.Required("off"): True}), _DAY),
        }),
        vol.Optional("free"): bool,
        vol.Optional("min_soc"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100))),
        vol.Optional("target"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=10, max=100))),
        vol.Optional("strategy"): vol.In(("cheap", "sun", "now", "green")),
        vol.Optional("hold"): bool,
        # How to charge: off, smart (this once: single) or now; what smart puts first; how fast now is.
        vol.Optional("choice"): vol.In(("off", "smart", "single", "now")),
        vol.Optional("prefer"): vol.In(("cheap", "sun", "green")),
        vol.Optional("speed"): vol.In(("slow", "fast", "fixed")),
        # "Now" at a fixed current (A), and for an amount (kWh) instead of up to the goal.
        vol.Optional("amps"): vol.All(vol.Coerce(int), vol.Range(min=1, max=80)),
        vol.Optional("by_amount"): bool,
        vol.Optional("amount_kwh"): vol.All(vol.Coerce(float), vol.Range(min=1, max=200)),
        vol.Optional("blind_kwh"): vol.All(vol.Coerce(float), vol.Range(min=1, max=200)),
        vol.Optional("other_car"): bool,
        vol.Optional("dry_run"): bool,
        vol.Optional("blind_unit"): vol.In(("kWh", "km")),
        vol.Optional("blind_km"): vol.All(vol.Coerce(float), vol.Range(min=5, max=1000)),
        vol.Optional("loss_fixed"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=40))),
        vol.Optional("price_cap"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=-1, max=2))),
        vol.Optional("gentle"): bool,
        vol.Optional("pv_share"): vol.All(vol.Coerce(int), vol.Range(min=25, max=100)),
        vol.Optional("bat_help"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=10, max=100))),
        vol.Optional("on_plug"): vol.In(ON_PLUG_CHOICES),
        # Someone else had switched the wallbox: the Energy Center drives it again.
        vol.Optional("take_over"): True,
        **_BOX,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_ev_schedule(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change the charging settings: appointments, minimum level, strategy, price limit, automation.

    Admins only. Only the keys sent change. The automation needs a mode entity that offers off,
    now and a solar mode; it then only ever writes one of those to that one entity, and the
    appointment's goal to the target entity (number only).
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    hub = coordinator
    if (coordinator := _box(hub, connection, msg)) is None:
        return
    if msg.get("auto") and not coordinator.can_automate():
        connection.send_error(msg["id"], "not_controllable", "Needs the wallbox, or a charge mode entity with off, now and a solar mode")
        return
    changes = {k: v for k, v in msg.items() if k not in ("type", "id", "box")}
    if coordinator is not hub and "bat_help" in changes:  # the home battery is the house's, for every car
        await hub.async_set_schedule({"bat_help": changes.pop("bat_help")})
    if changes or coordinator is hub:
        await coordinator.async_set_schedule(changes)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_BANK,
        vol.Optional("on"): bool,
        vol.Optional("take_over"): True,
        vol.Optional("fallback"): vol.Any(None, vol.All(str, vol.Length(min=1, max=64))),
        vol.Optional("day"): bool,
        vol.Optional("store"): vol.All(str, vol.Length(max=16)),  # a further plant's id
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_bank(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Balcony battery: drive it or not, take over again, the mode it is left in. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    if (plant := next((p for p in coordinator.plants if p.store_id == msg.get("store", "")), None)) is None:
        connection.send_error(msg["id"], "not_found", "There is no such balcony plant")
        return
    if msg.get("on") and not plant.bank_can_control():
        connection.send_error(msg["id"], "not_controllable", "Needs the modules, an output number and a mode select with a manual option")
        return
    await plant.async_set_bank({k: v for k, v in msg.items() if k not in ("type", "id", "store")})
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): WS_HOUSE, vol.Optional("battery"): bool, vol.Optional("bat"): vol.All(str, vol.Length(max=16)), vol.Optional("devices"): bool, vol.Optional("heat_pump"): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_house(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Home battery and switched devices: automation on or off. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    await coordinator.async_set_house({k: v for k, v in msg.items() if k in ("battery", "bat", "devices", "heat_pump")})
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_LIMIT,
        vol.Required("battery"): vol.In(("home", "balcony")),
        vol.Optional("store"): vol.All(str, vol.Length(max=16)),  # a further storage's id
        vol.Required("which"): vol.In(("min", "max")),
        vol.Required("value"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_limit(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set a battery's minimum or maximum charge level. Admins only.

    Only the number entity chosen in the setup for that limit is written, within its own range.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    units = coordinator.batteries if msg["battery"] == "home" else coordinator.plants
    if (unit := next((u for u in units if u.store_id == msg.get("store", "")), None)) is None:
        connection.send_error(msg["id"], "not_found", "There is no such storage")
        return
    limit = unit.limits(msg["battery"])[msg["which"]]
    if limit is None:
        connection.send_error(msg["id"], "not_settable", "No number entity is configured for this limit")
        return
    entity_id = limit["entity"]
    value = min(limit["max"], max(limit["min"], msg["value"]))
    minimum = msg["which"] == "min"
    other = unit.settings().get(LIMIT_SETTINGS[msg["battery"], "max" if minimum else "min"])
    if other is not None and (value > float(other) if minimum else value < float(other)):
        connection.send_error(msg["id"], "conflict", "The minimum charge level cannot be above the maximum")
        return
    try:
        async with asyncio.timeout(CALL_TIMEOUT_S):
            await hass.services.async_call(entity_id.split(".", 1)[0], "set_value", {"entity_id": entity_id, "value": value},
                                           blocking=True, context=connection.context(msg))
    except TimeoutError:
        connection.send_error(msg["id"], "failed", f"{entity_id} did not answer within {CALL_TIMEOUT_S} s")
        return
    except (HomeAssistantError, vol.Invalid) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): WS_TARIFF})
@websocket_api.async_response
async def ws_tariff(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fixed against dynamic tariff over the past year."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_tariff())


@websocket_api.websocket_command({vol.Required("type"): WS_DEVICES})
@websocket_api.async_response
async def ws_devices(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What every device costs in a year and whether it uses more than before."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_devices())


@websocket_api.websocket_command({vol.Required("type"): WS_DEVICE_FINE, vol.Required("device"): str, vol.Required("fine"): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_device_fine(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A device's higher use is all right, or no longer. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], await coordinator.async_device_fine(msg["device"], msg["fine"]))


@websocket_api.websocket_command({vol.Required("type"): WS_BASELOAD})
@websocket_api.async_response
async def ws_baseload(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What the house draws day and night, and what is known of it."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_baseload())


@websocket_api.websocket_command({
    vol.Required("type"): WS_BASELOAD_SET,
    vol.Required("do"): vol.In(["add", "edit", "remove"]),
    vol.Optional("item"): vol.All(str, vol.Length(max=40)),
    vol.Optional("name"): vol.All(str, vol.Length(max=200)),
    vol.Optional("w"): vol.All(vol.Coerce(float), vol.Range(min=1, max=20000)),
    vol.Optional("off"): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_baseload_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep, change or remove something found while searching for the base load. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], await coordinator.async_baseload_set(msg["do"], msg.get("item"), msg.get("name"), msg.get("w"), msg.get("off")))


@websocket_api.websocket_command({vol.Required("type"): WS_PLANT})
@websocket_api.async_response
async def ws_plant(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What every storage holds and every roof yields, against a year ago."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_plant())


@websocket_api.websocket_command({
    vol.Required("type"): WS_PLANT_SAY, vol.Required("part"): str, vol.Required("do"): vol.In(("fine", "restart")), vol.Required("on"): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_plant_say(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A part is all right as it is, or is to be compared anew from now on; or no longer. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], await coordinator.async_plant_say(msg["part"], msg["do"], msg["on"]))


@websocket_api.websocket_command({
    vol.Required("type"): WS_PLANT_CAPACITY, vol.Required("part"): str,
    vol.Required("kwh"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=CAPACITY_KWH[0], max=CAPACITY_KWH[1]))),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_plant_capacity(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Take the measured capacity of a storage into the settings, or put the one before back. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    try:
        coordinator.plant_capacity(msg["part"], msg["kwh"])
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): WS_CARCHECK, **_BOX})
@callback
def ws_carcheck(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What a car loses while charging, what it uses, and whether its battery holds less than a year ago."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    if (box := _box(coordinator, connection, msg)) is not None:
        connection.send_result(msg["id"], box.car_check_view())


@websocket_api.websocket_command({
    vol.Required("type"): WS_CARCHECK_SAY, vol.Required("part"): vol.In(("drive", "batt")), vol.Required("on"): bool, **_BOX,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_carcheck_say(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A car's higher consumption or weaker battery is all right, or no longer. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    if (box := _box(coordinator, connection, msg)) is not None:
        connection.send_result(msg["id"], await box.async_car_say(msg["part"], msg["on"]))


@websocket_api.websocket_command({vol.Required("type"): WS_PREPAY})
@websocket_api.async_response
async def ws_prepay(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Whether the monthly payment to the supplier covers the year up to the bill."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_prepay())


def _prepay_data(data: dict[str, Any]) -> dict[str, Any]:
    """What the fields cannot tell one by one."""
    months = [p["month"] for p in data["pays"]]
    if len(set(months)) != len(months) or 0 not in months:
        raise vol.Invalid("one amount per month, the first one from the begin on")
    if data["start"] > dt_util.now().date():
        raise vol.Invalid("the billing year has not begun yet")
    bonus = data.get("bonus")
    if bonus and bonus["kind"] == "pct" and bonus["value"] > 100:
        raise vol.Invalid("a bonus of more than 100 %")
    return data


def _amount(low: float, high: float) -> Any:
    return vol.All(vol.Coerce(float), vol.Range(min=low, max=high))


_PREPAY = vol.All({
    vol.Required("start"): cv.date,
    vol.Required("n"): vol.All(int, vol.Range(min=10, max=12)),
    vol.Required("pays"): vol.All([{vol.Required("month"): vol.All(int, vol.Range(min=0, max=11)), vol.Required("eur"): _amount(1, 2000)}],
                                  vol.Length(min=1, max=12)),
    vol.Optional("year_kwh"): vol.Any(None, _amount(1, 200000)),
    vol.Optional("bonus"): vol.Any(None, {
        vol.Required("kind"): vol.In(("pct", "eur")), vol.Required("value"): _amount(0.01, 2000),
        vol.Required("base"): vol.In(("use", "all")), vol.Required("how"): vol.In(("bill", "cash")),
    }),
}, _prepay_data)


@websocket_api.websocket_command({vol.Required("type"): WS_PREPAY_SET, vol.Required("data"): vol.Any(None, _PREPAY)})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_prepay_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What is paid each month, or None to end the check. Admins only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], await coordinator.async_prepay_set(msg["data"]))


@websocket_api.websocket_command({vol.Required("type"): WS_BALANCE})
@websocket_api.async_response
async def ws_balance(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Month, last month and year: energy, savings, car charging and tariff comparison."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    connection.send_result(msg["id"], await coordinator.async_balance())


@websocket_api.websocket_command({
    vol.Required("type"): WS_BALANCE_PERIOD,
    vol.Required("unit"): vol.In(("month", "year")),
    vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=-600, max=0)),
})
@websocket_api.async_response
async def ws_balance_period(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """An earlier month or year of the balance, and the same one a year before."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    connection.send_result(msg["id"], await coordinator.async_balance_period(msg["unit"], msg["offset"]))


@websocket_api.websocket_command({
    vol.Required("type"): WS_BALANCE_DAY,
    vol.Required("day"): vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
})
@websocket_api.async_response
async def ws_balance_day(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """One earlier day of the balance, from the recorder's hourly statistics."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    try:
        day = date.fromisoformat(msg["day"])
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "invalid day")
        return
    connection.send_result(msg["id"], await coordinator.async_balance_day(day))


@websocket_api.websocket_command({
    vol.Required("type"): WS_DAY_WHY,
    vol.Required("day"): vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
})
@websocket_api.async_response
async def ws_day_why(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Why a finished day cost more or less than usual."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    try:
        day = date.fromisoformat(msg["day"])
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "invalid day")
        return
    connection.send_result(msg["id"], await coordinator.async_day_why(day))


@websocket_api.websocket_command({
    vol.Required("type"): WS_AUTO_DAY,
    vol.Required("day"): vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
})
@callback
def ws_auto_day(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """What the automation did on a day."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    try:
        day = date.fromisoformat(msg["day"])
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "invalid day")
        return
    connection.send_result(msg["id"], coordinator.day_report(day))


@websocket_api.websocket_command({vol.Required("type"): WS_BALANCE_YEARS, vol.Optional("retry", default=False): bool,
                                  vol.Optional("refresh", default=False): bool})
@websocket_api.async_response
async def ws_balance_years(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Every year there is data for, the early ones from Zeitarchiv."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False, "reason": "not_loaded"})
        return
    # Reading everything anew asks Zeitarchiv for all years: for an administrator only.
    connection.send_result(msg["id"], await coordinator.async_balance_years(msg["retry"], msg["refresh"] and connection.user.is_admin))


@websocket_api.websocket_command({
    vol.Required("type"): WS_REVIEW, vol.Optional("year"): vol.All(vol.Coerce(int), vol.Range(min=1970, max=9000)),
})
@websocket_api.async_response
async def ws_review(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A year in review, day by day; without a year the one worth looking back at now."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_review(msg.get("year")))


@websocket_api.websocket_command({vol.Required("type"): WS_WHATIF})
@websocket_api.async_response
async def ws_whatif(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The past year with more modules or a bigger battery."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    connection.send_result(msg["id"], await coordinator.async_whatif())


@websocket_api.websocket_command({vol.Required("type"): WS_SESSIONS, **_BOX})
@callback
def ws_sessions(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Every recorded charging session, newest first: for the CSV file."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"sessions": []})
        return
    if (coordinator := _box(coordinator, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"sessions": coordinator.all_sessions()})


@websocket_api.websocket_command({
    vol.Required("type"): WS_SESSIONS_PERIOD,
    vol.Optional("unit", default="week"): vol.In(UNITS),
    vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=-1000, max=0)),
    vol.Optional("car", default="own"): vol.In(("own", "other", "all")),
    **_BOX,
})
@callback
def ws_sessions_period(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Charging history of one day, week, month, year or all: bars, totals, the period before, sessions."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_result(msg["id"], {"available": False})
        return
    if (coordinator := _box(coordinator, connection, msg)) is None:
        return
    connection.send_result(msg["id"], coordinator.session_period(msg["unit"], msg["offset"], msg["car"]))


@callback
def _entry(hass: HomeAssistant) -> Any:
    """The config entry, loaded or not: settings stay editable when setup failed."""
    entries = hass.config_entries.async_entries(DOMAIN)
    return entries[0] if entries else None


@websocket_api.websocket_command({vol.Required("type"): WS_CONFIG})
@websocket_api.require_admin
@callback
def ws_config(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Current role mapping for the settings page. Admins only."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_set_up", "Home Energy Center is not set up")
        return
    connection.send_result(msg["id"], {"config": dict(entry.options or entry.data)})


@websocket_api.websocket_command({vol.Required("type"): WS_CONFIG_SET, vol.Required("config"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Replace the role mapping. Same checks as the config flow had; the entry reloads itself.

    Field errors come back as a normal result, so the panel can show them next to the field.
    """
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_set_up", "Home Energy Center is not set up")
        return
    try:
        data = full_schema()(clean(msg["config"]))
    except vol.MultipleInvalid as err:
        errors = {}
        for e in err.errors:
            key = str(e.path[0]) if e.path else "base"
            # Extras of one PV system are named like in validate(), so the panel can mark the field.
            if key == CONF_PV_EXTRAS and len(e.path) > 2:
                key = f"pvx~{e.path[2]}~{e.path[1]}"
            elif key == CONF_SWITCH_DEVICES and len(e.path) > 2:
                key = f"sw~{e.path[2]}~{e.path[1]}"
            elif key == CONF_APPLIANCE_SETUP and len(e.path) > 2:
                key = f"ap~{e.path[2]}~{e.path[1]}"
            elif (prefix := {CONF_WALLBOXES: "wb", CONF_BATTERIES: "bat", CONF_BALCONIES: "bk"}.get(key)) and len(e.path) > 2:
                boxes = msg["config"].get(key) or []
                i = e.path[1]
                box_id = boxes[i].get("id") if isinstance(i, int) and i < len(boxes) and isinstance(boxes[i], dict) else i
                key = f"{prefix}~{box_id}~{e.path[2]}"
            errors[key] = "required" if "required" in str(e.msg) else "invalid"
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    data = clean(data)
    errors = validate(hass, data)
    if errors:
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    # A wallbox or battery that is replaced goes back first, while the Energy Center still knows it.
    lost = await entry.runtime_data.async_release_replaced(data) if entry.state is ConfigEntryState.LOADED else []
    changed = hass.config_entries.async_update_entry(entry, data={}, options=data)
    # A loaded entry reloads through its update listener; a failed one has none, so retry it here.
    if entry.state is not ConfigEntryState.LOADED:
        hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True, "changed": changed, **({"not_released": lost} if lost else {})})


@websocket_api.websocket_command({vol.Required("type"): WS_ARCHIVE})
@websocket_api.require_admin
@callback
def ws_archive(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Which counters and mapped entities Zeitarchiv records. Admins only."""
    entry = _entry(hass)
    connection.send_result(msg["id"], archive_state(hass, entry, KWH + EUR) if entry else {"state": "none"})


@websocket_api.websocket_command({
    vol.Required("type"): WS_ARCHIVE_SET, vol.Required("counters"): {vol.In(KWH + EUR): bool},
    vol.Optional("sources", default={}): {str: bool},
})
@websocket_api.require_admin
@callback
def ws_archive_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Choose counters and mapped entities for Zeitarchiv by its label; those not named stay as they are."""
    if (entry := _entry(hass)) is None:
        connection.send_result(msg["id"], {"state": "none"})
        return
    set_recorded(hass, entry, KWH + EUR, msg["counters"], msg["sources"])
    connection.send_result(msg["id"], archive_state(hass, entry, KWH + EUR))


@websocket_api.websocket_command({vol.Required("type"): WS_DIAGNOSTICS})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_diagnostics(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The same diagnostics as on Home Assistant's integration page, for a file from the panel. Admins only."""
    if (entry := _entry(hass)) is None:
        connection.send_error(msg["id"], "not_set_up", "Home Energy Center is not set up")
        return
    connection.send_result(msg["id"], {
        "home_assistant": HA_VERSION, "version": str((await async_get_integration(hass, DOMAIN)).version),
        "created": dt_util.utcnow().isoformat(timespec="seconds"),
        "data": await async_get_config_entry_diagnostics(hass, entry),
    })


# Words that mark the main power or charge sensor of a device among several candidates.
_POWER_WORDS = ("power", "leistung", "wirkleistung", "rate")
_SOC_WORDS = ("soc", "ladestand", "state_of_charge", "battery_level", "akku")


def _common(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a.split(".")[-1], b.split(".")[-1]):
        if x != y:
            break
        n += 1
    return n


@websocket_api.websocket_command({vol.Required("type"): WS_SUGGEST})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_suggest(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Role mapping proposed from the Energy dashboard. Admins only; reads, never writes."""
    try:
        from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

        prefs = (await async_get_manager(hass)).data
    except Exception:  # noqa: BLE001 - energy not set up or changed: nothing to suggest
        prefs = None

    reg = er.async_get(hass)

    def attrs(eid: str) -> dict[str, Any]:
        st = hass.states.get(eid)
        return dict(st.attributes) if st else {}

    def is_power(eid: str) -> bool:
        return eid.startswith("sensor.") and DOMAIN not in eid and attrs(eid).get(ATTR_UNIT_OF_MEASUREMENT) in UNIT_FACTORS

    def siblings(eid: str) -> list[str]:
        entry = reg.async_get(eid)
        if not entry or not entry.device_id:
            return []
        return [e.entity_id for e in er.async_entries_for_device(reg, entry.device_id) if e.entity_id != eid]

    def best(eid: str, cands: list[str], words: tuple[str, ...], device_class: str) -> str | None:
        if not cands:
            return None
        score = lambda c: (attrs(c).get(ATTR_DEVICE_CLASS) == device_class,  # noqa: E731
                           any(w in c for w in words), _common(c, eid))
        return max(cands, key=score)

    def power_of(eid: str) -> str | None:
        return best(eid, [c for c in siblings(eid) if is_power(c)], _POWER_WORDS, "power")

    def soc_of(eid: str) -> str | None:
        cands = [c for c in siblings(eid) if c.startswith("sensor.")
                 and (attrs(c).get(ATTR_DEVICE_CLASS) == "battery" or attrs(c).get(ATTR_UNIT_OF_MEASUREMENT) == "%")]
        return best(eid, cands, _SOC_WORDS, "battery")

    def is_price(eid: str) -> bool:
        return str(attrs(eid).get(ATTR_UNIT_OF_MEASUREMENT, "")).replace(" ", "").lower() in PRICE_UNITS

    def is_meter(eid: str) -> bool:
        return (str(attrs(eid).get(ATTR_UNIT_OF_MEASUREMENT, "")).lower() in ("wh", "kwh", "mwh")
                and str(attrs(eid).get("state_class", "")).startswith("total"))

    config = suggest(prefs, is_power=is_power, power_of=power_of, soc_of=soc_of, is_price=is_price, is_meter=is_meter)
    if sources := await async_dashboard_sources(hass):
        config[CONF_FORECAST_SOURCES] = sources
    connection.send_result(msg["id"], {"config": config})


@websocket_api.websocket_command({
    vol.Required("type"): WS_APPLIANCE,
    vol.Required("appliance"): str,
    vol.Required("action"): vol.In(("preview", "ready", "start", "cancel")),
    vol.Exclusive("finish", "deadline"): cv.time,
    vol.Exclusive("within", "deadline"): vol.All(vol.Coerce(float), vol.Range(min=1, max=2880)),
    vol.Exclusive("sun", "deadline"): bool,  # in the sunniest hours, those the tip names
})
@websocket_api.async_response
async def ws_appliance(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """An appliance with a start window: what "ready" would plan, ready, start now, cancel.

    Open to every user, like the appliance's button entity: whoever loads the machine sets it going.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    eid, action = msg["appliance"], msg["action"]
    if eid not in coordinator.appliance_ids:
        connection.send_error(msg["id"], "not_found", f"{eid} is not an appliance with a start window")
        return
    if action == "preview":
        connection.send_result(msg["id"], await coordinator.async_appliance_dialog(
            eid, msg.get("finish"), msg.get("within"), msg.get("sun", False)))
        return
    if action == "ready":
        await coordinator.async_appliance_ready(eid, msg.get("finish"), msg.get("within"), msg.get("sun", False))
    elif action == "start":
        await coordinator.async_appliance_start(eid)
    else:
        await coordinator.async_appliance_cancel(eid)
    connection.send_result(msg["id"], coordinator.appliance_view(eid))


@websocket_api.websocket_command({
    vol.Required("type"): WS_QUESTIONS, vol.Optional("lang", default="en"): str,
    vol.Optional("text"): vol.All(str, vol.Length(max=200)),
})
@websocket_api.async_response
async def ws_questions(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What the house answers, with its answers of now; or, with a text, the answer to that. Open to every user."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], await (
        coordinator.async_ask(msg["text"]) if "text" in msg else coordinator.async_questions(msg["lang"])))


@websocket_api.websocket_command({vol.Required("type"): WS_QUESTIONS_SET, vol.Required("on"): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_questions_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Answer questions or not. Admins only."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    await coordinator.async_set_voice(msg["on"])
    connection.send_result(msg["id"], {"on": msg["on"]})


@websocket_api.websocket_command({vol.Required("type"): WS_CHEAP_TEST, vol.Required("target"): vol.All(str, vol.Match(r"^notify\.[a-z0-9_]+$"))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cheap_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the message about cheap electricity as a test, also to a target not saved yet. Admins only."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], {"sent": await coordinator.async_test_cheap(msg["target"])})


@websocket_api.websocket_command({
    vol.Required("type"): WS_PUSH_TEST,
    vol.Required("targets"): vol.All([vol.All(str, vol.Match(r"^notify\.[a-z0-9_]+\Z"))], vol.Length(min=1, max=MAX_PUSH_TARGETS)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_push_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send a test of the notices on the phone, also to targets not saved yet. Admins only."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    connection.send_result(msg["id"], {"sent": await coordinator.async_test_push(msg["targets"])})


def _away_time(text: str) -> datetime:
    """A local time as the panel writes it ("2027-01-09T10:00"), in Home Assistant's time zone."""
    at = datetime.fromisoformat(cv.string(text))
    return at if at.tzinfo else at.replace(tzinfo=dt_util.get_default_time_zone())


def _away_span(data: dict[str, Any]) -> dict[str, Any]:
    """What the fields cannot tell one by one."""
    if ("from" in data) != ("to" in data) or (data.get("do") == "set") != ("from" in data):
        raise vol.Invalid("a period has a begin and an end")
    if "from" in data and not timedelta(0) < data["to"] - data["from"] <= timedelta(days=MAX_DAYS):
        raise vol.Invalid(f"the end after the begin, at most {MAX_DAYS} days")
    if "from" in data and data["to"] <= dt_util.utcnow():
        raise vol.Invalid("the period is over")
    return data


@websocket_api.websocket_command({
    vol.Required("type"): WS_AWAY,
    vol.Required("data"): vol.All({
        vol.Required("do"): vol.In(("set", "end", "fine")), vol.Optional("from"): _away_time, vol.Optional("to"): _away_time,
    }, _away_span),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_away(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Nobody at home: enter the period, end it, or call what runs all right. Admins only."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    data = msg["data"]
    if data["do"] == "set":
        await coordinator.async_set_away(data["from"], data["to"])
    else:
        await (coordinator.async_end_away() if data["do"] == "end" else coordinator.async_fine_away())
    connection.send_result(msg["id"], coordinator.away_payload())


@websocket_api.websocket_command({
    vol.Required("type"): WS_AWAY_LOOK,
    vol.Optional("entity"): cv.entity_id, vol.Optional("word", default=""): vol.All(str, vol.Length(max=60)),
    vol.Optional("from"): _away_time, vol.Optional("to"): _away_time,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_away_look(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Before saving: what an entity says right now, or which departures would rest in a period. Admins only."""
    if (coordinator := _coordinator(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Home Energy Center is not loaded")
        return
    out: dict[str, Any] = {}
    if "from" in msg and "to" in msg and timedelta(0) < msg["to"] - msg["from"] <= timedelta(days=MAX_DAYS):
        out["rest"] = coordinator.away_departures(msg["from"], msg["to"])
    if "entity" in msg:
        out["entity"] = await coordinator.async_look_away(msg["entity"], msg["word"])
    connection.send_result(msg["id"], out)
