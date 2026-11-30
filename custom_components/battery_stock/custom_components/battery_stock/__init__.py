"""Batterievorrat – Bestand von Batterien und Akkus in Home Assistant."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_CHARGING,
    ATTR_COUNT,
    ATTR_EMPTY,
    ATTR_IN_USE,
    ATTR_MIN_STOCK,
    ATTR_STOCK,
    CONF_LEAD_TIME,
    DEFAULT_LEAD_TIME,
    DOMAIN,
    GLOBAL_ID,
    PLATFORMS,
    SERVICE_ADD,
    SERVICE_FINISH_CHARGING,
    SERVICE_MARK_EMPTY,
    SERVICE_SET_COUNTS,
    SERVICE_START_CHARGING,
    SERVICE_USE,
)
from .manager import BatteryStockManager
from .models import StockError

_LOGGER = logging.getLogger(__name__)

type BatteryStockConfigEntry = ConfigEntry[BatteryStockManager]

_TARGET = {
    vol.Optional(ATTR_ENTITY_ID): cv.entity_ids,
    vol.Optional(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string]),
}
_COUNT = vol.All(vol.Coerce(int), vol.Range(min=1, max=1000))
_NUMBER = vol.All(vol.Coerce(int), vol.Range(min=0, max=100000))

_COUNT_SCHEMA = vol.Schema({**_TARGET, vol.Optional(ATTR_COUNT): _COUNT})
_SET_COUNTS_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Optional(ATTR_STOCK): _NUMBER,
        vol.Optional(ATTR_IN_USE): _NUMBER,
        vol.Optional(ATTR_EMPTY): _NUMBER,
        vol.Optional(ATTR_CHARGING): _NUMBER,
        vol.Optional(ATTR_MIN_STOCK): _NUMBER,
    }
)

_COUNT_ACTIONS = (
    SERVICE_ADD,
    SERVICE_USE,
    SERVICE_MARK_EMPTY,
    SERVICE_START_CHARGING,
    SERVICE_FINISH_CHARGING,
)


def _get_manager(hass: HomeAssistant) -> BatteryStockManager:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if hasattr(entry, "runtime_data") and entry.runtime_data is not None:
            return entry.runtime_data
    raise ServiceValidationError("Batterievorrat ist nicht eingerichtet.")


def _resolve_item_ids(
    hass: HomeAssistant, manager: BatteryStockManager, data: dict[str, Any]
) -> list[str]:
    """Ziel (Entität oder Gerät) in Eintrags-IDs übersetzen."""
    item_ids: list[str] = []

    ent_reg = er.async_get(hass)
    for entity_id in data.get(ATTR_ENTITY_ID, []):
        entry = ent_reg.async_get(entity_id)
        if entry is None or entry.platform != DOMAIN or not entry.unique_id:
            raise ServiceValidationError(
                f"{entity_id} gehört nicht zu Batterievorrat."
            )
        item_ids.append(entry.unique_id.rsplit("__", 1)[0])

    dev_reg = dr.async_get(hass)
    for device_id in data.get(ATTR_DEVICE_ID, []):
        device = dev_reg.async_get(device_id)
        if device is None:
            raise ServiceValidationError(f"Gerät {device_id} nicht gefunden.")
        for domain, identifier in device.identifiers:
            if domain == DOMAIN:
                item_ids.append(identifier)

    unique = [i for i in dict.fromkeys(item_ids) if i != GLOBAL_ID]
    if not unique:
        raise ServiceValidationError(
            "Bitte einen Batterie- oder Akku-Eintrag als Ziel auswählen."
        )
    unknown = [i for i in unique if i not in manager.items]
    if unknown:
        raise ServiceValidationError(f"Eintrag nicht gefunden: {', '.join(unknown)}")
    return unique


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Services einmalig registrieren."""

    def _make_handler(action: str):
        async def _handler(call: ServiceCall) -> None:
            manager = _get_manager(hass)
            item_ids = _resolve_item_ids(hass, manager, dict(call.data))
            kwargs = {
                k: v
                for k, v in call.data.items()
                if k not in (ATTR_ENTITY_ID, ATTR_DEVICE_ID)
            }
            try:
                for item_id in item_ids:
                    manager.apply(item_id, action, **kwargs)
            except StockError as err:
                raise ServiceValidationError(str(err)) from err

        return _handler

    for action in _COUNT_ACTIONS:
        hass.services.async_register(
            DOMAIN, action, _make_handler(action), schema=_COUNT_SCHEMA
        )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_COUNTS,
        _make_handler(SERVICE_SET_COUNTS),
        schema=_SET_COUNTS_SCHEMA,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BatteryStockConfigEntry) -> bool:
    manager = BatteryStockManager(
        hass, int(entry.options.get(CONF_LEAD_TIME, DEFAULT_LEAD_TIME))
    )
    await manager.async_load()
    entry.runtime_data = manager

    # Gesamt-Gerät anlegen, damit die Einträge darauf verweisen können.
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, GLOBAL_ID)},
        name="Batterievorrat",
        manufacturer="Batterievorrat",
        model="Übersicht",
    )
    _remove_stale_registry_entries(hass, entry, manager)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BatteryStockConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_save_now()
    return unload_ok


def _remove_stale_registry_entries(
    hass: HomeAssistant, entry: ConfigEntry, manager: BatteryStockManager
) -> None:
    """Entitäten und Geräte gelöschter Einträge aus den Registries entfernen."""
    valid = set(manager.items) | {GLOBAL_ID}

    ent_reg = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if ent.unique_id.rsplit("__", 1)[0] not in valid:
            ent_reg.async_remove(ent.entity_id)

    dev_reg = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(dev_reg, entry.entry_id):
        ids = {i for d, i in device.identifiers if d == DOMAIN}
        if ids and not ids & valid:
            dev_reg.async_remove_device(device.id)
