"""Basisklassen für Entitäten."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_UPDATE
from .manager import BatteryStockManager, BatteryType


class BatteryStockEntity(Entity):
    """Gemeinsame Basis: Gerät + automatisches Aktualisieren."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: BatteryStockManager) -> None:
        self._manager = manager
        entry = manager.entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Batterievorrat",
            manufacturer="Batterievorrat",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_UPDATE.format(entry_id=self._manager.entry.entry_id),
                self._handle_update,
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class BatteryTypeEntity(BatteryStockEntity):
    """Entität, die zu einem Batterietyp gehört."""

    def __init__(self, manager: BatteryStockManager, bt: BatteryType, kind: str) -> None:
        super().__init__(manager)
        self._key = bt.key
        self._bt = bt
        self._attr_translation_key = kind
        self._attr_translation_placeholders = {"type": bt.name}
        self._attr_unique_id = f"{manager.entry.entry_id}_type_{bt.key}_{kind}"
