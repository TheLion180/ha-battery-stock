"""Sensoren: Bestand, Reichweite, Bestelldatum, Gesamtbestand."""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BatteryStockConfigEntry
from .const import ATTR_AMOUNT, SERVICE_ADD, SERVICE_SET, SERVICE_USE
from .entity import BatteryStockEntity, BatteryTypeEntity

PARALLEL_UPDATES = 0

_AMOUNT_SCHEMA = {vol.Required(ATTR_AMOUNT): vol.All(vol.Coerce(int), vol.Range(min=0, max=9999))}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BatteryStockConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager = entry.runtime_data
    entities: list[BatteryStockEntity] = [TotalStockSensor(manager)]
    for bt in manager.types.values():
        entities.append(StockSensor(manager, bt))
        entities.append(DaysLeftSensor(manager, bt))
        entities.append(OrderBySensor(manager, bt))
    async_add_entities(entities)

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(SERVICE_ADD, _AMOUNT_SCHEMA, "async_add_batteries")
    platform.async_register_entity_service(SERVICE_USE, _AMOUNT_SCHEMA, "async_use_batteries")
    platform.async_register_entity_service(SERVICE_SET, _AMOUNT_SCHEMA, "async_set_stock")


class StockSensor(BatteryTypeEntity, SensorEntity):
    """Aktueller Bestand eines Batterietyps."""

    _attr_icon = "mdi:battery-heart-variant"
    _attr_native_unit_of_measurement = "Stk."
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "stock")

    @property
    def native_value(self) -> int:
        return self._manager.stock(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self._manager
        bt = self._bt
        return {
            "battery_type": bt.name,
            "min_stock": bt.min_stock,
            "pack_size": bt.pack_size,
            "order_url": bt.order_url,
            "reorder_needed": m.needs_reorder(self._key),
            "consumed_30_days": m.consumed(self._key, 30),
            "consumed_365_days": m.consumed(self._key, 365),
        }

    async def async_add_batteries(self, amount: int) -> None:
        await self._manager.async_add(self._key, amount)

    async def async_use_batteries(self, amount: int) -> None:
        await self._manager.async_use(self._key, amount)

    async def async_set_stock(self, amount: int) -> None:
        await self._manager.async_set(self._key, amount)


class DaysLeftSensor(BatteryTypeEntity, SensorEntity):
    """Reichweite des Vorrats in Tagen (nach bisherigem Verbrauch)."""

    _attr_icon = "mdi:calendar-clock"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "days_left")

    @property
    def native_value(self) -> int | None:
        return self._manager.days_left(self._key)


class OrderBySensor(BatteryTypeEntity, SensorEntity):
    """Datum, bis zu dem nachbestellt werden sollte."""

    _attr_icon = "mdi:cart-arrow-down"
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "order_by")

    @property
    def native_value(self) -> date | None:
        value = self._manager.order_by(self._key)
        return value.date() if value else None


class TotalStockSensor(BatteryStockEntity, SensorEntity):
    """Gesamtzahl aller Batterien."""

    _attr_icon = "mdi:battery-multiple"
    _attr_native_unit_of_measurement = "Stk."
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "total_stock"

    def __init__(self, manager) -> None:
        super().__init__(manager)
        self._attr_unique_id = f"{manager.entry.entry_id}_global_total_stock"

    @property
    def native_value(self) -> int:
        return self._manager.total_stock

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self._manager
        return {"stock_by_type": {bt.name: m.stock(k) for k, bt in m.types.items()}}
