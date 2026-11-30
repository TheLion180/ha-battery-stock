"""Reine Logik für den Batterievorrat (ohne Home-Assistant-Importe, daher einfach testbar)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

KIND_BATTERY = "battery"
KIND_RECHARGEABLE = "rechargeable"
KINDS = (KIND_BATTERY, KIND_RECHARGEABLE)

LOG_RETENTION_DAYS = 180
FORECAST_MAX_WINDOW = 90
FORECAST_MIN_WINDOW = 14

REASON_STOCK_LOW = "stock_low"
REASON_FORECAST = "forecast"
REASON_TOTAL_LOW = "total_low"


class StockError(ValueError):
    """Ungültige Aktion auf dem Bestand (Text ist für den Nutzer gedacht)."""


def _positive(count: int | None, default: int = 1) -> int:
    value = default if count is None else int(count)
    if value < 1:
        raise StockError("Die Anzahl muss mindestens 1 sein.")
    return value


def _non_negative(value: int, label: str) -> int:
    value = int(value)
    if value < 0:
        raise StockError(f"{label} darf nicht negativ sein.")
    return value


@dataclass
class Item:
    """Ein Bestandseintrag: Bezeichnung + Art (Batterie oder Akku)."""

    id: str
    name: str
    kind: str
    min_stock: int = 2
    stock: int = 0
    in_use: int = 0
    empty: int = 0
    charging: int = 0
    # Verbrauchsprotokoll nur für Einwegbatterien: [(ISO-Zeitstempel, Anzahl)]
    log: list[tuple[str, int]] = field(default_factory=list)

    # ------------------------------------------------------------------ Basis
    @property
    def is_rechargeable(self) -> bool:
        return self.kind == KIND_RECHARGEABLE

    @property
    def total(self) -> int:
        return self.stock + self.in_use + self.empty + self.charging

    @property
    def label(self) -> str:
        return f"{self.name} {'Akku' if self.is_rechargeable else 'Batterie'}"

    def _require_rechargeable(self) -> None:
        if not self.is_rechargeable:
            raise StockError(f"{self.label}: Diese Aktion gibt es nur für Akkus.")

    # ----------------------------------------------------------------- Aktionen
    def add(self, count: int | None = 1) -> None:
        """Neu gekaufte Stücke zum Bestand hinzufügen."""
        self.stock += _positive(count)

    def use(self, count: int | None = 1, now: datetime | None = None) -> None:
        """Stücke aus dem Bestand entnehmen."""
        count = _positive(count)
        if count > self.stock:
            raise StockError(
                f"{self.label}: Nur {self.stock} im Bestand, {count} angefordert."
            )
        self.stock -= count
        if self.is_rechargeable:
            self.in_use += count
        else:
            self._log_use(count, now or datetime.now().astimezone())

    def mark_empty(self, count: int | None = 1) -> None:
        """Akkus sind leer: von „in Benutzung“ nach „leer“."""
        self._require_rechargeable()
        count = _positive(count)
        if count > self.in_use:
            raise StockError(
                f"{self.label}: Nur {self.in_use} in Benutzung, {count} angefordert. "
                "Mit „Bestand korrigieren“ kannst du die Zahlen anpassen."
            )
        self.in_use -= count
        self.empty += count

    def start_charging(self, count: int | None = None) -> None:
        """Leere Akkus ins Ladegerät legen (ohne Anzahl: alle leeren)."""
        self._require_rechargeable()
        count = self.empty if count is None else _positive(count)
        if count == 0:
            raise StockError(f"{self.label}: Es gibt keine leeren Akkus zum Laden.")
        if count > self.empty:
            raise StockError(
                f"{self.label}: Nur {self.empty} leer, {count} angefordert."
            )
        self.empty -= count
        self.charging += count

    def finish_charging(self, count: int | None = None) -> None:
        """Akkus sind voll: von „lädt“ zurück in den Bestand (ohne Anzahl: alle)."""
        self._require_rechargeable()
        count = self.charging if count is None else _positive(count)
        if count == 0:
            raise StockError(f"{self.label}: Es lädt gerade kein Akku.")
        if count > self.charging:
            raise StockError(
                f"{self.label}: Nur {self.charging} laden gerade, {count} angefordert."
            )
        self.charging -= count
        self.stock += count

    def set_counts(
        self,
        *,
        stock: int | None = None,
        in_use: int | None = None,
        empty: int | None = None,
        charging: int | None = None,
        min_stock: int | None = None,
    ) -> None:
        """Zahlen direkt korrigieren."""
        if not self.is_rechargeable and any(
            v is not None for v in (in_use, empty, charging)
        ):
            raise StockError(
                f"{self.label}: „In Benutzung“, „Leer“ und „Lädt“ gibt es nur für Akkus."
            )
        if stock is not None:
            self.stock = _non_negative(stock, "Bestand")
        if in_use is not None:
            self.in_use = _non_negative(in_use, "In Benutzung")
        if empty is not None:
            self.empty = _non_negative(empty, "Leer")
        if charging is not None:
            self.charging = _non_negative(charging, "Lädt")
        if min_stock is not None:
            self.min_stock = _non_negative(min_stock, "Mindestbestand")

    # ----------------------------------------------------------------- Prognose
    def _log_use(self, count: int, now: datetime) -> None:
        self.log.append((now.isoformat(), count))
        cutoff = now - timedelta(days=LOG_RETENTION_DAYS)
        self.log = [
            (ts, n) for ts, n in self.log if datetime.fromisoformat(ts) >= cutoff
        ]

    def consumption_per_day(self, now: datetime) -> float | None:
        """Durchschnittlicher Verbrauch (Stück/Tag) – nur für Einwegbatterien."""
        if self.is_rechargeable or not self.log:
            return None
        entries = [(datetime.fromisoformat(ts), n) for ts, n in self.log]
        first = min(ts for ts, _ in entries)
        span_days = (now - first).total_seconds() / 86400
        window = min(FORECAST_MAX_WINDOW, max(FORECAST_MIN_WINDOW, span_days))
        cutoff = now - timedelta(days=window)
        consumed = sum(n for ts, n in entries if ts >= cutoff)
        return consumed / window if consumed else None

    def days_left(self, now: datetime) -> float | None:
        """Wie viele Tage der Bestand bei bisherigem Verbrauch noch reicht."""
        rate = self.consumption_per_day(now)
        if not rate:
            return None
        return self.stock / rate

    def reorder_date(self, now: datetime, lead_time_days: int):
        """Spätester Bestelltag (Reichweite minus Lieferzeit)."""
        if self.is_rechargeable:
            return None
        if self.stock <= 0:
            return now.date()
        left = self.days_left(now)
        if left is None:
            return None
        return (now + timedelta(days=left - lead_time_days)).date()

    def reorder_reason(self, now: datetime, lead_time_days: int) -> str | None:
        """Grund für eine Nachbestellung oder None, wenn alles in Ordnung ist."""
        if self.is_rechargeable:
            if self.min_stock > 0 and self.total < self.min_stock:
                return REASON_TOTAL_LOW
            return None
        if self.stock <= self.min_stock:
            return REASON_STOCK_LOW
        date = self.reorder_date(now, lead_time_days)
        if date is not None and date <= now.date():
            return REASON_FORECAST
        return None

    # ------------------------------------------------------------ Speicherung
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "min_stock": self.min_stock,
            "stock": self.stock,
            "in_use": self.in_use,
            "empty": self.empty,
            "charging": self.charging,
            "log": [[ts, n] for ts, n in self.log],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Item:
        return cls(
            id=data["id"],
            name=data["name"],
            kind=data["kind"],
            min_stock=int(data.get("min_stock", 2)),
            stock=int(data.get("stock", 0)),
            in_use=int(data.get("in_use", 0)),
            empty=int(data.get("empty", 0)),
            charging=int(data.get("charging", 0)),
            log=[(str(ts), int(n)) for ts, n in data.get("log", [])],
        )
