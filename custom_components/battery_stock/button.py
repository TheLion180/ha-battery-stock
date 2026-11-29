"""Buttons: eine Batterie entnehmen / eine Packung einlagern."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BatteryStockConfigEntry
from .entity import BatteryTypeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BatteryStockConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager = entry.runtime_data
    entities: list[ButtonEntity] = []
    for bt in manager.types.values():
        entities.append(UseOneButton(manager, bt))
        entities.append(AddPackButton(manager, bt))
    async_add_entities(entities)


class UseOneButton(BatteryTypeEntity, ButtonEntity):
    """Eine Batterie entnehmen (zählt als Verbrauch)."""

    _attr_icon = "mdi:battery-minus"

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "use_one")

    async def async_press(self) -> None:
        await self._manager.async_use(self._key, 1)


class AddPackButton(BatteryTypeEntity, ButtonEntity):
    """Eine Packung (Packungsgröße) einlagern."""

    _attr_icon = "mdi:battery-plus"

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "add_pack")

    async def async_press(self) -> None:
        await self._manager.async_add(self._key, self._bt.pack_size)
