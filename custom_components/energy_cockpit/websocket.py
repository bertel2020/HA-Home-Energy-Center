"""Websocket API: the panel subscribes and gets a push on every recalculation."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_UPDATE, WS_HISTORY, WS_SUBSCRIBE


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Register commands once per Home Assistant start."""
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_history)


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
