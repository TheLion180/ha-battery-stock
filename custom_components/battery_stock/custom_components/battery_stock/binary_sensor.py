"""Binärsensoren: Muss nachbestellt werden?"""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import GLOBAL_ID
from .entity import BatteryStockEntity
from .manager import BatteryStockManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager: BatteryStockManager = entry.runtime_data
    entities: list[BatteryStockEntity] = [AnyReorderBinarySensor(manager)]
    entities += [NeedsReorderBinarySensor(manager, item.id) for item in manager.items.values()]
    async_add_entities(entities)


class NeedsReorderBinarySensor(BatteryStockEntity, BinarySensorEntity):
    """An, wenn dieser Eintrag nachbestellt werden sollte."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager: BatteryStockManager, item_id: str) -> None:
        super().__init__(manager, item_id, "needs_reorder", "needs_reorder")

    @property
    def is_on(self) -> bool:
        return self._manager.reorder_reason(self.item) is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"grund": self._manager.reorder_reason(self.item)}


class AnyReorderBinarySensor(BatteryStockEntity, BinarySensorEntity):
    """An, sobald irgendein Eintrag nachbestellt werden sollte."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager: BatteryStockManager) -> None:
        super().__init__(manager, GLOBAL_ID, "any_reorder", "any_reorder")

    @property
    def is_on(self) -> bool:
        return bool(self._manager.items_needing_reorder())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"einträge": [i.label for i in self._manager.items_needing_reorder()]}
