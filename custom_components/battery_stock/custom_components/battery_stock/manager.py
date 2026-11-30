"""Verwaltung und Speicherung der Bestandseinträge."""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import SAVE_DELAY, SIGNAL_UPDATE, STORAGE_KEY, STORAGE_VERSION
from .models import KINDS, Item, StockError


class BatteryStockManager:
    """Hält alle Einträge im Speicher und persistiert sie."""

    def __init__(self, hass: HomeAssistant, lead_time: int) -> None:
        self.hass = hass
        self.lead_time = lead_time
        self.items: dict[str, Item] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)

    # ------------------------------------------------------------ Speicherung
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.items = {
            entry["id"]: Item.from_dict(entry) for entry in data.get("items", [])
        }

    @callback
    def _data(self) -> dict[str, Any]:
        return {"items": [item.to_dict() for item in self.items.values()]}

    async def async_save_now(self) -> None:
        await self._store.async_save(self._data())

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    # --------------------------------------------------------------- Einträge
    @staticmethod
    def make_id(name: str, kind: str) -> str:
        return f"{slugify(name)}_{kind}"

    def add_item(self, name: str, kind: str, min_stock: int, stock: int) -> Item:
        name = name.strip()
        if kind not in KINDS:
            raise StockError("Unbekannte Art.")
        if not slugify(name):
            raise StockError("Bitte eine Bezeichnung angeben.")
        item_id = self.make_id(name, kind)
        if item_id in self.items:
            raise StockError("Diese Kombination aus Bezeichnung und Art gibt es schon.")
        item = Item(
            id=item_id,
            name=name,
            kind=kind,
            min_stock=max(0, int(min_stock)),
            stock=max(0, int(stock)),
        )
        self.items[item_id] = item
        self._changed()
        return item

    def remove_item(self, item_id: str) -> None:
        self.items.pop(item_id, None)
        self._changed()

    def update_item(self, item_id: str, **counts: int | None) -> None:
        self.items[item_id].set_counts(**counts)
        self._changed()

    def set_lead_time(self, days: int) -> None:
        self.lead_time = int(days)
        self._changed()

    # ---------------------------------------------------------------- Aktionen
    def apply(self, item_id: str, action: str, **kwargs: Any) -> None:
        """Eine Bestandsaktion ausführen (add, use, mark_empty, …)."""
        item = self.items[item_id]
        count = kwargs.get("count")
        if action == "add":
            item.add(count)
        elif action == "use":
            item.use(count, dt_util.now())
        elif action == "mark_empty":
            item.mark_empty(count)
        elif action == "start_charging":
            item.start_charging(count)
        elif action == "finish_charging":
            item.finish_charging(count)
        elif action == "set_counts":
            item.set_counts(
                stock=kwargs.get("stock"),
                in_use=kwargs.get("in_use"),
                empty=kwargs.get("empty"),
                charging=kwargs.get("charging"),
                min_stock=kwargs.get("min_stock"),
            )
        else:  # pragma: no cover
            raise StockError(f"Unbekannte Aktion: {action}")
        self._changed()

    # ------------------------------------------------------------- Auswertung
    def reorder_reason(self, item: Item) -> str | None:
        return item.reorder_reason(dt_util.now(), self.lead_time)

    def items_needing_reorder(self) -> list[Item]:
        return [i for i in self.items.values() if self.reorder_reason(i)]
