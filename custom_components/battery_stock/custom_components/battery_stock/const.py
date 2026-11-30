"""Konstanten für Batterievorrat."""
from __future__ import annotations

from homeassistant.const import Platform

from .models import KIND_BATTERY, KIND_RECHARGEABLE, KINDS  # noqa: F401

DOMAIN = "battery_stock"
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]

STORAGE_VERSION = 1
STORAGE_KEY = DOMAIN
SAVE_DELAY = 2

SIGNAL_UPDATE = f"{DOMAIN}_update"

CONF_LEAD_TIME = "lead_time_days"
DEFAULT_LEAD_TIME = 5
DEFAULT_MIN_STOCK = 2

# Kennung des „Gesamt“-Geräts (kann nie mit einer Item-ID kollidieren,
# weil Item-IDs immer auf _battery oder _rechargeable enden).
GLOBAL_ID = "global_overview"

ATTR_COUNT = "count"
ATTR_STOCK = "stock"
ATTR_IN_USE = "in_use"
ATTR_EMPTY = "empty"
ATTR_CHARGING = "charging"
ATTR_MIN_STOCK = "min_stock"

SERVICE_ADD = "add"
SERVICE_USE = "use"
SERVICE_MARK_EMPTY = "mark_empty"
SERVICE_START_CHARGING = "start_charging"
SERVICE_FINISH_CHARGING = "finish_charging"
SERVICE_SET_COUNTS = "set_counts"
