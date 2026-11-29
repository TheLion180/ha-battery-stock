"""Batterievorrat - Bestand, Prognose und Nachbestell-Hinweis für Batterien."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import PLATFORMS
from .manager import BatteryStockManager

type BatteryStockConfigEntry = ConfigEntry[BatteryStockManager]


async def async_setup_entry(hass: HomeAssistant, entry: BatteryStockConfigEntry) -> bool:
    """Integration einrichten."""
    manager = BatteryStockManager(hass, entry)
    await manager.async_setup()
    entry.runtime_data = manager

    _remove_stale_entities(hass, entry, manager)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    # Beim Start einmal prüfen, ob schon nachbestellt werden müsste
    await manager._async_check_notifications()  # noqa: SLF001
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BatteryStockConfigEntry) -> bool:
    """Integration entladen."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_unload()
    return unload_ok


async def _async_options_updated(hass: HomeAssistant, entry: BatteryStockConfigEntry) -> None:
    """Nach Änderung der Optionen (z. B. neuer Batterietyp) neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_stale_entities(
    hass: HomeAssistant, entry: BatteryStockConfigEntry, manager: BatteryStockManager
) -> None:
    """Entitäten gelöschter Batterietypen aus der Registry entfernen."""
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_type_"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        uid = entity.unique_id
        if not uid.startswith(prefix):
            continue
        if not any(uid.startswith(f"{prefix}{key}_") for key in manager.types):
            registry.async_remove(entity.entity_id)
