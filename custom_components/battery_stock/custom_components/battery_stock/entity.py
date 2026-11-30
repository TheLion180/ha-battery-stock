"""Gemeinsame Basisklasse für alle Entitäten."""
from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, GLOBAL_ID, SIGNAL_UPDATE
from .manager import BatteryStockManager
from .models import Item


class BatteryStockEntity(Entity):
    """Entität, die zu einem Eintrag (oder zum Gesamt-Gerät) gehört."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        manager: BatteryStockManager,
        item_id: str,
        key: str,
        translation_key: str,
    ) -> None:
        self._manager = manager
        self._item_id = item_id
        self._attr_unique_id = f"{item_id}__{key}"
        self._attr_translation_key = translation_key
        if item_id == GLOBAL_ID:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, GLOBAL_ID)},
                name="Batterievorrat",
                manufacturer="Batterievorrat",
                model="Übersicht",
            )
        else:
            item = manager.items[item_id]
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, item_id)},
                name=item.label,
                manufacturer="Batterievorrat",
                model="Akku" if item.is_rechargeable else "Batterie",
                via_device=(DOMAIN, GLOBAL_ID),
            )

    @property
    def item(self) -> Item:
        return self._manager.items[self._item_id]

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
