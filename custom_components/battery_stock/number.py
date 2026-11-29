"""Number-Entität zum direkten Setzen des Bestands (z. B. nach Inventur)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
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
    async_add_entities(StockNumber(manager, bt) for bt in manager.types.values())


class StockNumber(BatteryTypeEntity, NumberEntity):
    """Bestand direkt eintragen (Inventur)."""

    _attr_icon = "mdi:counter"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 9999
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "Stk."

    def __init__(self, manager, bt) -> None:
        super().__init__(manager, bt, "set_stock")

    @property
    def native_value(self) -> float:
        return self._manager.stock(self._key)

    async def async_set_native_value(self, value: float) -> None:
        # Inventur-Korrektur: verändert den Bestand, aber nicht den Verbrauchsverlauf
        await self._manager.async_set(self._key, int(value))
