"""Konstanten für Batterievorrat."""

from __future__ import annotations

DOMAIN = "battery_stock"

PLATFORMS = ["sensor", "binary_sensor", "number", "button"]

# --- Config-Entry ---
CONF_BATTERY_TYPES = "battery_types"
CONF_NAME = "name"
CONF_MIN_STOCK = "min_stock"
CONF_PACK_SIZE = "pack_size"
CONF_ORDER_URL = "order_url"
CONF_LEAD_TIME = "lead_time_days"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_AUTO_DEDUCT = "auto_deduct"

DEFAULT_MIN_STOCK = 4
DEFAULT_PACK_SIZE = 4
DEFAULT_LEAD_TIME = 5
DEFAULT_AUTO_DEDUCT = True

# --- Storage ---
STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.data"

# Wie weit die Verbrauchshistorie zurückreicht (Tage)
HISTORY_DAYS = 365
# Mindest-Beobachtungszeitraum für eine Prognose (Tage), verhindert wilde Hochrechnungen
MIN_WINDOW_DAYS = 30

# --- Events ---
EVENT_BATTERY_NOTES_REPLACED = "battery_notes_battery_replaced"
EVENT_REORDER_NEEDED = f"{DOMAIN}_reorder_needed"

# --- Dispatcher ---
SIGNAL_UPDATE = f"{DOMAIN}_update_{{entry_id}}"

# --- Services ---
SERVICE_ADD = "add_batteries"
SERVICE_USE = "use_batteries"
SERVICE_SET = "set_stock"
ATTR_AMOUNT = "amount"
