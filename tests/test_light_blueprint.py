"""The blueprint that puts the energy light on a lamp, run as a real automation."""

from pathlib import Path

import pytest
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import parse_yaml
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

FOLDER = Path(__file__).parents[1] / "custom_components/home_energy_center/frontend/blueprints"
SENSOR, LAMP = "sensor.energy_light", "light.hall"


@pytest.mark.parametrize("lang", ["de", "en"])
async def test_the_lamp_follows_the_light(hass: HomeAssistant, freezer, lang: str) -> None:
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2026-06-01 10:00:00+00:00")
    text = await hass.async_add_executor_job((FOLDER / f"energy_light_lamp_{lang}.yaml").read_text)
    blueprint = Blueprint(parse_yaml(text), expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA)
    inputs = BlueprintInputs(blueprint, {"use_blueprint": {"path": "x.yaml", "input": {"light_sensor": SENSOR, "lamp": [LAMP]}}})
    inputs.validate()
    on, off = async_mock_service(hass, "light", "turn_on"), async_mock_service(hass, "light", "turn_off")
    hass.states.async_set(SENSOR, "yellow")
    assert await async_setup_component(hass, "automation", {"automation": inputs.async_substitute()})
    await hass.async_block_till_done()
    on.clear()
    off.clear()

    async def light(state: str, **attrs) -> None:
        hass.states.async_set(SENSOR, state, attrs)
        await hass.async_block_till_done()

    await light("green")
    assert len(on) == 1 and on[0].data["entity_id"] == [LAMP] and on[0].data["brightness_pct"] == 40
    assert list(on[0].data["rgb_color"]) == [0, 200, 60]
    await light("green", cost_now=0.1)  # only a figure changed
    assert len(on) == 1 and not off
    await light("red")
    assert list(on[-1].data["rgb_color"]) == [255, 30, 0]
    await light("unknown")
    assert len(on) == 2 and len(off) == 1

    # The evening ends it, the morning brings it back.
    await light("green")
    freezer.move_to("2026-06-01 22:00:00+00:00")
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert len(off) == 2
    await light("red")
    assert len(on) == 3 and len(off) == 3
    freezer.move_to("2026-06-02 07:00:00+00:00")
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert len(on) == 4 and list(on[-1].data["rgb_color"]) == [255, 30, 0]
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)  # its timers end with it
