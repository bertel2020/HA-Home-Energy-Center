"""A button per appliance with a start window: loaded, plan it by the default deadline."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .sensor import _ApplianceEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(ApplianceReadyButton(entry.runtime_data, eid) for eid in entry.runtime_data.appliance_ids)


class ApplianceReadyButton(_ApplianceEntity, ButtonEntity):
    """Ready: to be done by the appliance's default deadline."""

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, eid: str) -> None:
        super().__init__(coordinator, eid, "ready")

    async def async_press(self) -> None:
        await self.coordinator.async_appliance_ready(self._eid)
