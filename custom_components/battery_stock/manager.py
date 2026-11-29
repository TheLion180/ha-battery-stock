"""Zentrale Logik: Bestand, Verbrauchsprognose, Nachbestell-Erkennung."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AUTO_DEDUCT,
    CONF_BATTERY_TYPES,
    CONF_LEAD_TIME,
    CONF_MIN_STOCK,
    CONF_NAME,
    CONF_NOTIFY_SERVICE,
    CONF_ORDER_URL,
    CONF_PACK_SIZE,
    DEFAULT_AUTO_DEDUCT,
    DEFAULT_LEAD_TIME,
    DEFAULT_MIN_STOCK,
    DEFAULT_PACK_SIZE,
    DOMAIN,
    EVENT_BATTERY_NOTES_REPLACED,
    EVENT_REORDER_NEEDED,
    HISTORY_DAYS,
    MIN_WINDOW_DAYS,
    SIGNAL_UPDATE,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def normalize(value: str) -> str:
    """'CR 2032', 'cr2032' und 'CR-2032' sollen gleich sein."""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def slugify_type(name: str) -> str:
    """Stabile ID für einen Batterietyp."""
    return normalize(name) or "unbekannt"


@dataclass
class BatteryType:
    """Konfiguration eines Batterietyps."""

    key: str
    name: str
    min_stock: int
    pack_size: int
    order_url: str | None

    @classmethod
    def from_config(cls, data: dict[str, Any]) -> BatteryType:
        return cls(
            key=slugify_type(data[CONF_NAME]),
            name=data[CONF_NAME],
            min_stock=int(data.get(CONF_MIN_STOCK, DEFAULT_MIN_STOCK)),
            pack_size=int(data.get(CONF_PACK_SIZE, DEFAULT_PACK_SIZE)),
            order_url=data.get(CONF_ORDER_URL) or None,
        )


class BatteryStockManager:
    """Hält Bestände, berechnet Prognosen und meldet Nachbestellbedarf."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{STORAGE_KEY}.{entry.entry_id}"
        )
        # key -> {"stock": int, "history": [[iso, qty], ...], "notified": bool}
        self._data: dict[str, dict[str, Any]] = {}
        self.types: dict[str, BatteryType] = {}
        self._unsubs: list = []

    # ------------------------------------------------------------------
    # Lebenszyklus
    # ------------------------------------------------------------------
    async def async_setup(self) -> None:
        stored = await self._store.async_load() or {}
        self._data = stored.get("types", {})
        self._load_types()

        if self.auto_deduct:
            self._unsubs.append(
                self.hass.bus.async_listen(
                    EVENT_BATTERY_NOTES_REPLACED, self._handle_battery_replaced
                )
            )
        # Prognosen ändern sich mit der Zeit -> stündlich neu berechnen
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._async_periodic, timedelta(hours=1)
            )
        )

    async def async_unload(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self._serialize())

    def _load_types(self) -> None:
        self.types = {}
        for raw in self.entry.options.get(CONF_BATTERY_TYPES, []):
            bt = BatteryType.from_config(raw)
            self.types[bt.key] = bt
            if bt.key not in self._data:
                # Neuer Typ mit Bestand 0: nicht sofort melden, sondern erst
                # nach dem ersten Auffüllen bei einer erneuten Unterschreitung.
                self._data[bt.key] = {"stock": 0, "history": [], "notified": True}

    # ------------------------------------------------------------------
    # Optionen
    # ------------------------------------------------------------------
    @property
    def lead_time(self) -> int:
        return int(self.entry.options.get(CONF_LEAD_TIME, DEFAULT_LEAD_TIME))

    @property
    def notify_service(self) -> str | None:
        return self.entry.options.get(CONF_NOTIFY_SERVICE) or None

    @property
    def auto_deduct(self) -> bool:
        return bool(self.entry.options.get(CONF_AUTO_DEDUCT, DEFAULT_AUTO_DEDUCT))

    # ------------------------------------------------------------------
    # Abfragen
    # ------------------------------------------------------------------
    def stock(self, key: str) -> int:
        return int(self._data[key]["stock"])

    @property
    def total_stock(self) -> int:
        return sum(self.stock(k) for k in self.types)

    def consumed(self, key: str, days: int) -> int:
        """Verbrauchte Stück der letzten `days` Tage."""
        cutoff = dt_util.utcnow() - timedelta(days=days)
        total = 0
        for iso, qty in self._data[key]["history"]:
            ts = dt_util.parse_datetime(iso)
            if ts and ts >= cutoff:
                total += int(qty)
        return total

    def daily_rate(self, key: str) -> float | None:
        """Durchschnittlicher Verbrauch pro Tag oder None, wenn zu wenig Daten."""
        history = self._data[key]["history"]
        if not history:
            return None
        first = dt_util.parse_datetime(history[0][0])
        if first is None:
            return None
        now = dt_util.utcnow()
        window = max((now - first).total_seconds() / 86400, MIN_WINDOW_DAYS)
        window = min(window, HISTORY_DAYS)
        total = self.consumed(key, HISTORY_DAYS)
        if total <= 0:
            return None
        return total / window

    def days_left(self, key: str) -> int | None:
        """Tage, bis der Bestand bei gleichem Verbrauch aufgebraucht ist."""
        rate = self.daily_rate(key)
        if not rate:
            return None
        return int(self.stock(key) / rate)

    def order_by(self, key: str) -> datetime | None:
        """Spätester Bestellzeitpunkt.

        Bestellt werden muss, sobald der Meldebestand erreicht ist - abzüglich
        der Lieferzeit. Ohne Verbrauchsdaten gibt es kein Datum (außer wenn der
        Meldebestand schon unterschritten ist -> jetzt).
        """
        now = dt_util.now()
        if self.needs_reorder_now(key):
            return now
        rate = self.daily_rate(key)
        if not rate:
            return None
        days_until_min = (self.stock(key) - self.types[key].min_stock) / rate
        days = max(days_until_min - self.lead_time, 0)
        return now + timedelta(days=days)

    def needs_reorder_now(self, key: str) -> bool:
        return self.stock(key) <= self.types[key].min_stock

    def needs_reorder(self, key: str) -> bool:
        """Meldebestand erreicht ODER mit Lieferzeit knapp."""
        if self.needs_reorder_now(key):
            return True
        order_by = self.order_by(key)
        return order_by is not None and order_by <= dt_util.now()

    @property
    def types_to_order(self) -> list[str]:
        return [self.types[k].name for k in self.types if self.needs_reorder(k)]

    # ------------------------------------------------------------------
    # Änderungen
    # ------------------------------------------------------------------
    async def async_add(self, key: str, amount: int) -> None:
        self._data[key]["stock"] = max(0, self.stock(key) + amount)
        await self._async_changed()

    async def async_use(self, key: str, amount: int = 1) -> None:
        """Batterien entnehmen und im Verbrauchsverlauf festhalten."""
        used = min(amount, self.stock(key))
        self._data[key]["stock"] = self.stock(key) - used
        # Auch wenn der Bestand nicht reicht, zählt der Wechsel als Verbrauch.
        self._data[key]["history"].append([dt_util.utcnow().isoformat(), amount])
        self._prune_history(key)
        await self._async_changed()

    async def async_set(self, key: str, value: int) -> None:
        self._data[key]["stock"] = max(0, int(value))
        await self._async_changed()

    def _prune_history(self, key: str) -> None:
        cutoff = dt_util.utcnow() - timedelta(days=HISTORY_DAYS)
        self._data[key]["history"] = [
            h
            for h in self._data[key]["history"]
            if (ts := dt_util.parse_datetime(h[0])) and ts >= cutoff
        ]

    # ------------------------------------------------------------------
    # Battery Notes
    # ------------------------------------------------------------------
    @callback
    def _handle_battery_replaced(self, event: Event) -> None:
        """Battery Notes meldet einen Batteriewechsel -> Bestand abbuchen."""
        data = event.data
        raw_type = data.get("battery_type") or data.get("battery_type_and_quantity")
        if not raw_type:
            return
        # "2x AAA" -> "AAA", falls nur der kombinierte Text da ist
        raw_type = re.sub(r"^\s*\d+\s*x\s*", "", str(raw_type), flags=re.I)
        key = slugify_type(raw_type)
        if key not in self.types:
            _LOGGER.debug("Batterietyp %s nicht angelegt, ignoriere Wechsel", raw_type)
            return
        try:
            qty = int(data.get("battery_quantity") or 1)
        except (TypeError, ValueError):
            qty = 1
        self.hass.async_create_task(self.async_use(key, qty))

    # ------------------------------------------------------------------
    # Benachrichtigung / Persistenz
    # ------------------------------------------------------------------
    async def _async_periodic(self, _now: datetime) -> None:
        await self._async_changed(save=False)

    async def _async_changed(self, save: bool = True) -> None:
        if save:
            await self._store.async_save(self._serialize())
        await self._async_check_notifications()
        async_dispatcher_send(
            self.hass, SIGNAL_UPDATE.format(entry_id=self.entry.entry_id)
        )

    def _serialize(self) -> dict[str, Any]:
        return {"types": self._data}

    async def _async_check_notifications(self) -> None:
        changed = False
        for key, bt in self.types.items():
            needs = self.needs_reorder(key)
            notified = self._data[key].get("notified", False)
            if needs and not notified:
                self._data[key]["notified"] = True
                changed = True
                await self._async_notify(key, bt)
            elif not needs and notified:
                # Wieder aufgefüllt -> bei der nächsten Unterschreitung erneut melden
                self._data[key]["notified"] = False
                changed = True
        if changed:
            await self._store.async_save(self._serialize())

    async def _async_notify(self, key: str, bt: BatteryType) -> None:
        stock = self.stock(key)
        message = (
            f"Batterievorrat {bt.name}: noch {stock} Stück "
            f"(Meldebestand {bt.min_stock}). Bitte nachbestellen."
        )
        if bt.order_url:
            message += f"\n{bt.order_url}"

        self.hass.bus.async_fire(
            EVENT_REORDER_NEEDED,
            {
                "battery_type": bt.name,
                "stock": stock,
                "min_stock": bt.min_stock,
                "pack_size": bt.pack_size,
                "order_url": bt.order_url,
            },
        )
        persistent_notification.async_create(
            self.hass,
            message,
            title="Batterien nachbestellen",
            notification_id=f"{DOMAIN}_{self.entry.entry_id}_{key}",
        )
        if service := self.notify_service:
            # Erwartet z. B. "notify.mobile_app_pixel" oder nur "mobile_app_pixel"
            domain, _, name = service.partition(".")
            if not name:
                domain, name = "notify", domain
            if self.hass.services.has_service(domain, name):
                await self.hass.services.async_call(
                    domain,
                    name,
                    {"title": "Batterien nachbestellen", "message": message},
                )
            else:
                _LOGGER.warning("Notify-Dienst %s existiert nicht", service)
