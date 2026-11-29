"""Binary-Sensoren: Nachbestellung nötig."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BatteryStockConfigEntry
from .entity import BatteryStockEntity, BatteryTypeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BatteryStockConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager = entry.runtime_data
    entities: list[BatteryStockEntity] = [ReorderAnyBinarySensor(manager)]
    entities += [ReorderBinarySensor(manager, bt) for bt in manager.types.values()]
    async_add_entities(entities)


class ReorderBinarySensor(BatteryTypeEntity, BinarySensorEntity):
    """An, wenn dieser Batterietyp nachbestellt werden sollte."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "reorder")

    @property
    def is_on(self) -> bool:
        return self._manager.needs_reorder(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"order_url": self._bt.order_url, "pack_size": self._bt.pack_size}


class ReorderAnyBinarySensor(BatteryStockEntity, BinarySensorEntity):
    """An, sobald irgendein Batterietyp nachbestellt werden sollte."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "reorder_any"

    def __init__(self, manager) -> None:
        super().__init__(manager)
        self._attr_unique_id = f"{manager.entry.entry_id}_global_reorder_any"

    @property
    def is_on(self) -> bool:
        return bool(self._manager.types_to_order)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"types_to_order": self._manager.types_to_order}
