"""Sidebar panel registration."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import NAME, PANEL_ELEMENT, PANEL_ICON, PANEL_URL, STATIC_URL

FRONTEND_DIR = Path(__file__).parent / "frontend"
PANEL_FILE = FRONTEND_DIR / "home-energy-center-panel.js"
# The dashboard card, loaded on every dashboard; the URL it was added with, to take it away again.
CARD_FILE = "home-energy-center-card.js"
DATA_CARD_URL = "home_energy_center_card_url"


async def async_register_static(hass: HomeAssistant) -> None:
    """Serve only the bundled frontend folder. Static paths cannot be removed, so this runs once."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=True)]
    )


def _file_hash() -> str:
    """Hash over every frontend module; the panel passes it on to its own imports."""
    digest = hashlib.sha256()
    for path in sorted(FRONTEND_DIR.rglob("*.js")):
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
    card_url = f"{STATIC_URL}/{CARD_FILE}?v={version}"
    frontend.add_extra_js_url(hass, card_url)
    hass.data[DATA_CARD_URL] = card_url


@callback
def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the sidebar entry and the dashboard card."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)
    if card_url := hass.data.pop(DATA_CARD_URL, None):
        frontend.remove_extra_js_url(hass, card_url)
