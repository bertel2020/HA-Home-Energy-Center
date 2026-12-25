"""Switch: the charging automation, for automations, scripts and voice assistants."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_BALCONY_MODE, CONF_BALCONY_OUTPUT, CONF_EV_MODE_ENTITY, CONF_EV_POWER, DOMAIN, NAME
from .coordinator import HomeEnergyCenterConfigEntry, HomeEnergyCenterCoordinator
from .entity import device, unique_id
from .roles import bank_power


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeEnergyCenterConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the switch once the Energy Center drives the wallbox or a charge mode entity is mapped.

    A mapping change reloads the entry.
    """
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for box in coordinator.boxes:
        if box.own_control or (box.conf.get(CONF_EV_POWER) and box.conf.get(CONF_EV_MODE_ENTITY)):
            entities.append(ChargingAutomationSwitch(coordinator, box))
    for plant in coordinator.plants:
        if bank_power(plant.conf) and plant.conf.get(CONF_BALCONY_OUTPUT) and plant.conf.get(CONF_BALCONY_MODE):
            entities.append(BankControlSwitch(coordinator, plant))
    if coordinator.house_battery_possible:
        entities.append(HouseSwitch(coordinator, "battery", "house_bat_on", "battery_automation"))
    entities += [BatterySwitch(coordinator, bat) for bat in coordinator.batteries[1:] if bat.house_battery_possible]
    if coordinator.house_devices_possible:
        entities.append(HouseSwitch(coordinator, "devices", "house_dev_on", "device_automation"))
    if coordinator.heat_pump_possible:
        entities.append(HouseSwitch(coordinator, "heat_pump", "house_hp_on", "heat_pump_automation"))
    async_add_entities(entities)


class ChargingAutomationSwitch(CoordinatorEntity[HomeEnergyCenterCoordinator], SwitchEntity):
    """The same as "Lademodus automatisch schalten" in the panel; both stay in step.

    Unavailable while a mapped charge mode entity cannot be driven (it needs off, now and a
    solar mode); the Energy Center's own charge mode always can. Turning it off hands mode and target back, like the panel does.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ev_automation"

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, box: Any = None) -> None:
        super().__init__(coordinator)
        self.box = box or coordinator
        self._attr_unique_id = unique_id(coordinator, self.box, "ev_automation")
        self._attr_device_info = device(coordinator, self.box)

    @property
    def is_on(self) -> bool:
        return bool(self.box.sched.get("auto"))

    @property
    def available(self) -> bool:
        return super().available and self.box.can_automate()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        sc = self.box.sched
        last = (sc.get("log") or [None])[-1] or {}
        return {
            "strategy": sc.get("strategy"),
            "hold_off": bool(sc.get("hold")),
            "choice": self.box.choice(),
            "prefer": sc.get("prefer"),
            "speed": sc.get("speed"),
            "paused_until": sc.get("paused_until"),
            "last_action": last.get("k"),
            "last_action_at": last.get("at"),
            "last_reason": last.get("why"),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.box.can_automate():
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_controllable",
            )
        await self.box.async_set_schedule({"auto": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.box.async_set_schedule({"auto": False})


class BankControlSwitch(CoordinatorEntity[HomeEnergyCenterCoordinator], SwitchEntity):
    """The Energy Center drives the balcony battery's output (off: dry run). Same as in the panel.

    Unavailable while the mode select offers no option the output setpoint applies in.
    Turning it off leaves the bank in the mode the panel says.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "bank_control"

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, plant: Any = None) -> None:
        super().__init__(coordinator)
        self.plant = plant or coordinator
        self._attr_unique_id = unique_id(coordinator, self.plant, "bank_control")
        self._attr_device_info = device(coordinator, self.plant)

    @property
    def is_on(self) -> bool:
        return bool(self.plant.sched.get("bank_on"))

    @property
    def available(self) -> bool:
        return super().available and self.plant.bank_can_control()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        k = self.plant._bank or {}
        foreign = self.plant.sched.get("bank_foreign") or {}
        return {
            "setpoint": k.get("want_w"),
            "reason": k.get("why"),
            "sent": k.get("sent_w"),
            "changes_today": k.get("cmds_today"),
            "foreign": foreign.get("what"),
            "foreign_at": foreign.get("at"),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.plant.bank_can_control():
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="bank_not_controllable")
        await self.plant.async_set_bank({"on": True, "take_over": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.plant.async_set_bank({"on": False})


class HouseSwitch(CoordinatorEntity[HomeEnergyCenterCoordinator], SwitchEntity):
    """The home battery's or the switched devices' automation. Off hands back what it switched."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, part: str, stored: str, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._part, self._stored = part, stored
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.sched.get(self._stored))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_house({self._part: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_house({self._part: False})


class BatterySwitch(HouseSwitch):
    """A further home battery's automation, on that battery's own device."""

    def __init__(self, coordinator: HomeEnergyCenterCoordinator, bat: Any) -> None:
        super().__init__(coordinator, "battery", "", "battery_automation")
        self.bat = bat
        self._attr_unique_id = unique_id(coordinator, bat, "battery_automation")
        self._attr_device_info = device(coordinator, bat)

    @property
    def is_on(self) -> bool:
        return self.bat.bat_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_house({"battery": True, "bat": self.bat.store_id})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_house({"battery": False, "bat": self.bat.store_id})
