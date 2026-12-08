"""Websocket API: the panel subscribes and gets a push on every recalculation."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .config_flow import clean, full_schema, validate
from .const import (
    CONF_EV_MODE_ENTITY, CONF_EV_TARGET_ENTITY, DOMAIN, SIGNAL_UPDATE, WS_BALANCE, WS_CONFIG, WS_CONFIG_SET,
    WS_EV_CONTROL, WS_HISTORY, WS_SUBSCRIBE,
)


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Register commands once per Home Assistant start."""
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_history)
    websocket_api.async_register_command(hass, ws_ev_control)
    websocket_api.async_register_command(hass, ws_balance)
    websocket_api.async_register_command(hass, ws_config)
    websocket_api.async_register_command(hass, ws_config_set)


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
    """Stream the cockpit payload. Any logged-in user may read it, like entity states.

    The subscription is bound to a dispatcher signal instead of a coordinator, so it keeps
    working when the config entry reloads after an options change.
    """

    @callback
    def forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], current_payload(hass)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATE, forward)
    connection.send_result(msg["id"])
    forward()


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


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_EV_CONTROL,
        vol.Exclusive("mode", "what"): str,
        vol.Exclusive("target", "what"): vol.Coerce(float),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_ev_control(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set the charge mode or the target of the mapped entities (e.g. evcc). Admins only.

    Only the two entities chosen in the options can be changed, and only to values the
    entity itself offers, so the panel cannot be used to call arbitrary services.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Cockpit is not loaded")
        return
    conf = coordinator.conf
    if "mode" in msg:
        entity_id = conf.get(CONF_EV_MODE_ENTITY)
        state = hass.states.get(entity_id) if entity_id else None
        if state is None or msg["mode"] not in state.attributes.get("options", []):
            connection.send_error(msg["id"], "invalid_mode", "Unknown charge mode")
            return
        service, data = "select_option", {"entity_id": entity_id, "option": msg["mode"]}
    elif "target" in msg:
        entity_id = conf.get(CONF_EV_TARGET_ENTITY)
        state = hass.states.get(entity_id) if entity_id else None
        if state is None or state.domain not in ("number", "input_number"):
            connection.send_error(msg["id"], "not_controllable", "No target entity to change")
            return
        lo, hi = float(state.attributes.get("min", 0)), float(state.attributes.get("max", 100))
        if not lo <= msg["target"] <= hi:
            connection.send_error(msg["id"], "invalid_target", f"Target must be between {lo:g} and {hi:g}")
            return
        service, data = "set_value", {"entity_id": entity_id, "value": msg["target"]}
    else:
        connection.send_error(msg["id"], "invalid_format", "Send mode or target")
        return
    domain = entity_id.split(".", 1)[0]
    try:
        await hass.services.async_call(domain, service, data, blocking=True, context=connection.context(msg))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])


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
        connection.send_error(msg["id"], "not_set_up", "Energy Cockpit is not set up")
        return
    connection.send_result(msg["id"], {"config": dict(entry.options or entry.data)})


@websocket_api.websocket_command({vol.Required("type"): WS_CONFIG_SET, vol.Required("config"): dict})
@websocket_api.require_admin
@callback
def ws_config_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Replace the role mapping. Same checks as the config flow had; the entry reloads itself.

    Field errors come back as a normal result, so the panel can show them next to the field.
    """
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_set_up", "Energy Cockpit is not set up")
        return
    try:
        data = full_schema()(clean(msg["config"]))
    except vol.MultipleInvalid as err:
        errors = {}
        for e in err.errors:
            key = str(e.path[0]) if e.path else "base"
            errors[key] = "required" if "required" in str(e.msg) else "invalid"
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    data = clean(data)
    errors = validate(hass, data)
    if errors:
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    changed = hass.config_entries.async_update_entry(entry, data={}, options=data)
    # A loaded entry reloads through its update listener; a failed one has none, so retry it here.
    if entry.state is not ConfigEntryState.LOADED:
        hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True, "changed": changed})
