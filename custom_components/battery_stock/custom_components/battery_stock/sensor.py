"""Sensoren: Bestände, Reichweite und Nachbestelldatum."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import GLOBAL_ID
from .entity import BatteryStockEntity
from .manager import BatteryStockManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager: BatteryStockManager = entry.runtime_data
    entities: list[BatteryStockEntity] = [ReorderCountSensor(manager)]

    for item in manager.items.values():
        if item.is_rechargeable:
            entities += [
                CountSensor(manager, item.id, "stock", "stock_rechargeable", "stock"),
                CountSensor(manager, item.id, "in_use", "in_use", "in_use"),
                CountSensor(manager, item.id, "empty", "empty", "empty"),
                CountSensor(manager, item.id, "charging", "charging", "charging"),
                CountSensor(manager, item.id, "total", "total", "total"),
            ]
        else:
            entities += [
                CountSensor(manager, item.id, "stock", "stock_battery", "stock"),
                DaysLeftSensor(manager, item.id),
                ReorderDateSensor(manager, item.id),
            ]

    async_add_entities(entities)


class CountSensor(BatteryStockEntity, SensorEntity):
    """Stückzahl (Bestand, in Benutzung, leer, lädt, gesamt)."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "Stk."

    def __init__(
        self,
        manager: BatteryStockManager,
        item_id: str,
        key: str,
        translation_key: str,
        attr: str,
    ) -> None:
        super().__init__(manager, item_id, key, translation_key)
        self._attr = attr

    @property
    def native_value(self) -> int:
        return getattr(self.item, self._attr)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._attr != "stock":
            return None
        item = self.item
        attrs: dict[str, Any] = {
            "art": "Akku" if item.is_rechargeable else "Batterie",
            "mindestbestand": item.min_stock,
        }
        reason = self._manager.reorder_reason(item)
        attrs["nachbestellen"] = reason is not None
        return attrs


class DaysLeftSensor(BatteryStockEntity, SensorEntity):
    """Wie viele Tage der Bestand (Einwegbatterien) voraussichtlich reicht."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(self, manager: BatteryStockManager, item_id: str) -> None:
        super().__init__(manager, item_id, "days_left", "days_left")

    @property
    def native_value(self) -> float | None:
        left = self.item.days_left(dt_util.now())
        return None if left is None else round(left, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        rate = self.item.consumption_per_day(dt_util.now())
        return {
            "verbrauch_pro_woche": None if rate is None else round(rate * 7, 2),
        }


class ReorderDateSensor(BatteryStockEntity, SensorEntity):
    """Spätester Bestelltag unter Berücksichtigung der Lieferzeit."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, manager: BatteryStockManager, item_id: str) -> None:
        super().__init__(manager, item_id, "reorder_date", "reorder_date")

    @property
    def native_value(self) -> date | None:
        return self.item.reorder_date(dt_util.now(), self._manager.lead_time)


class ReorderCountSensor(BatteryStockEntity, SensorEntity):
    """Anzahl der Einträge, die nachbestellt werden müssen."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "Einträge"

    def __init__(self, manager: BatteryStockManager) -> None:
        super().__init__(manager, GLOBAL_ID, "reorder_count", "reorder_count")

    @property
    def native_value(self) -> int:
        return len(self._manager.items_needing_reorder())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"einträge": [i.label for i in self._manager.items_needing_reorder()]}
