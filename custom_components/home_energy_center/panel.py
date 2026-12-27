"""Sidebar panel registration."""

from __future__ import annotations

import hashlib
import inspect
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant

from .const import NAME, PANEL_ELEMENT, PANEL_ICON, PANEL_URL, STATIC_URL

FRONTEND_DIR = Path(__file__).parent / "frontend"
PANEL_FILE = FRONTEND_DIR / "home-energy-center-panel.js"
# The dashboard card, loaded on every dashboard; the URL it was added with, to take it away again.
CARD_FILE = "home-energy-center-card.js"
DATA_CARD_URL = "home_energy_center_card_url"
CARD_PATH = f"{STATIC_URL}/{CARD_FILE}"

_LOGGER = logging.getLogger(__name__)


async def async_register_static(hass: HomeAssistant) -> None:
    """Serve only the bundled frontend folder. Static paths cannot be removed, so this runs once."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=True)]
    )


def _file_hash() -> str:
    """Hash over every frontend module and blueprint; the panel passes it on to its own imports."""
    digest = hashlib.sha256()
    for path in sorted([*FRONTEND_DIR.rglob("*.js"), *FRONTEND_DIR.rglob("*.yaml")]):
        digest.update(path.relative_to(FRONTEND_DIR).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


async def async_register_panel(hass: HomeAssistant) -> None:
    """Add the sidebar entry and the dashboard card. A content hash in the URL busts the long browser cache."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    version = await hass.async_add_executor_job(_file_hash)
    # The panel keeps its header and bottom bar clear of the status and navigation bar itself,
    # so content no longer scrolls up behind the status bar. Older Home Assistant has no such option.
    extra = {}
    if "handle_safe_area" in inspect.signature(panel_custom.async_register_panel).parameters:
        extra["handle_safe_area"] = True
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=NAME,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/home-energy-center-panel.js?v={version}",
        require_admin=False,
        config={},
        **extra,
    )
    # The card shares the panel's modules and their hash, so both always load the same files.
    card_url = f"{CARD_PATH}?v={version}"
    frontend.add_extra_js_url(hass, card_url)
    hass.data[DATA_CARD_URL] = card_url
    await _async_card_resource(hass, card_url)


async def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the sidebar entry and the dashboard card."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)
    if card_url := hass.data.pop(DATA_CARD_URL, None):
        frontend.remove_extra_js_url(hass, card_url)
    await _async_card_resource(hass, None)


def _resources(hass: HomeAssistant) -> ResourceStorageCollection | None:
    """The dashboard resources, if they are kept in storage (with YAML they are the user's)."""
    data = hass.data.get("lovelace")
    res = data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
    return res if isinstance(res, ResourceStorageCollection) else None


async def _async_card_resource(hass: HomeAssistant, url: str | None) -> None:
    """Keep the card in the dashboard resources, at the current version; None takes it out.

    add_extra_js_url alone misses a page that was opened after a restart but before this
    integration was set up: its card stays "Custom element doesn't exist" until a reload
    (home-assistant/frontend#56060). Dashboards fetch their resources over the websocket once
    connected, so with this entry the card is there on them too. The card defines itself once,
    however often it is loaded.
    """
    if (res := _resources(hass)) is None:
        return
    try:
        if not res.loaded:
            await res.async_load()
            res.loaded = True
        ours = [i for i in res.async_items() if str(i.get("url", "")).split("?")[0] == CARD_PATH]
        keep = ours[0] if ours and url else None
        for item in ours:
            if item is not keep:
                await res.async_delete_item(item["id"])
        if url and keep is None:
            await res.async_create_item({"res_type": "module", "url": url})
        elif keep and (keep.get("url") != url or keep.get("type") != "module"):
            await res.async_update_item(keep["id"], {"res_type": "module", "url": url})
    except Exception:  # noqa: BLE001 - the card still comes with add_extra_js_url
        _LOGGER.warning("Could not update the dashboard resource of the card", exc_info=True)
