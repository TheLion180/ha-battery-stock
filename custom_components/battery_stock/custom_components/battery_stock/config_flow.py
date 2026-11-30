"""Einrichtung und Verwaltung der Einträge (Options-Dialog)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_LEAD_TIME,
    DEFAULT_LEAD_TIME,
    DEFAULT_MIN_STOCK,
    DOMAIN,
    KIND_BATTERY,
    KIND_RECHARGEABLE,
)
from .manager import BatteryStockManager
from .models import StockError


def _number(minimum: int = 0, maximum: int = 1000) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum, max=maximum, step=1, mode=NumberSelectorMode.BOX
        )
    )


def _lead_time_schema(default: int) -> vol.Schema:
    return vol.Schema(
        {vol.Required(CONF_LEAD_TIME, default=default): _number(0, 90)}
    )


class BatteryStockConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einmalige Einrichtung."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(
                title="Batterievorrat",
                data={},
                options={CONF_LEAD_TIME: int(user_input[CONF_LEAD_TIME])},
            )
        return self.async_show_form(
            step_id="user", data_schema=_lead_time_schema(DEFAULT_LEAD_TIME)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BatteryStockOptionsFlow()


class BatteryStockOptionsFlow(OptionsFlow):
    """Einträge anlegen, bearbeiten, löschen und Lieferzeit ändern."""

    def __init__(self) -> None:
        self._item_id: str | None = None

    @property
    def manager(self) -> BatteryStockManager:
        return self.config_entry.runtime_data

    def _finish(self) -> ConfigFlowResult:
        # Neue/entfernte Einträge brauchen neue Entitäten -> Integration neu laden.
        self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        return self.async_create_entry(title="", data=dict(self.config_entry.options))

    def _item_select(self) -> SelectSelector:
        options = [
            SelectOptionDict(value=item.id, label=item.label)
            for item in sorted(self.manager.items.values(), key=lambda i: i.label.lower())
        ]
        return SelectSelector(
            SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
        )

    # ------------------------------------------------------------------ Menü
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        menu = ["add_item"]
        if self.manager.items:
            menu += ["select_edit", "remove_item"]
        menu.append("settings")
        return self.async_show_menu(step_id="init", menu_options=menu)

    # ------------------------------------------------------------- Anlegen
    async def async_step_add_item(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self.manager.add_item(
                    user_input["name"],
                    user_input["kind"],
                    int(user_input["min_stock"]),
                    int(user_input["stock"]),
                )
            except StockError as err:
                errors["base"] = (
                    "already_exists" if "gibt es schon" in str(err) else "invalid_name"
                )
            else:
                return self._finish()

        schema = vol.Schema(
            {
                vol.Required("name"): TextSelector(),
                vol.Required("kind", default=KIND_BATTERY): SelectSelector(
                    SelectSelectorConfig(
                        options=[KIND_BATTERY, KIND_RECHARGEABLE],
                        translation_key="kind",
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Required("min_stock", default=DEFAULT_MIN_STOCK): _number(),
                vol.Required("stock", default=0): _number(),
            }
        )
        return self.async_show_form(
            step_id="add_item",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    # ----------------------------------------------------------- Bearbeiten
    async def async_step_select_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._item_id = user_input["item"]
            return await self.async_step_edit_item()
        return self.async_show_form(
            step_id="select_edit",
            data_schema=vol.Schema({vol.Required("item"): self._item_select()}),
        )

    async def async_step_edit_item(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        item = self.manager.items.get(self._item_id or "")
        if item is None:
            return await self.async_step_init()

        if user_input is not None:
            self.manager.update_item(
                item.id, **{k: int(v) for k, v in user_input.items()}
            )
            return self._finish()

        fields: dict[Any, Any] = {
            vol.Required("min_stock", default=item.min_stock): _number(),
            vol.Required("stock", default=item.stock): _number(),
        }
        if item.is_rechargeable:
            fields[vol.Required("in_use", default=item.in_use)] = _number()
            fields[vol.Required("empty", default=item.empty)] = _number()
            fields[vol.Required("charging", default=item.charging)] = _number()
        return self.async_show_form(
            step_id="edit_item",
            data_schema=vol.Schema(fields),
            description_placeholders={"item": item.label},
        )

    # -------------------------------------------------------------- Löschen
    async def async_step_remove_item(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                errors["confirm"] = "not_confirmed"
            else:
                self.manager.remove_item(user_input["item"])
                return self._finish()
        return self.async_show_form(
            step_id="remove_item",
            data_schema=vol.Schema(
                {
                    vol.Required("item"): self._item_select(),
                    vol.Required("confirm", default=False): BooleanSelector(),
                }
            ),
            errors=errors,
        )

    # --------------------------------------------------------- Einstellungen
    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            days = int(user_input[CONF_LEAD_TIME])
            self.manager.set_lead_time(days)
            return self.async_create_entry(
                title="", data={**self.config_entry.options, CONF_LEAD_TIME: days}
            )
        return self.async_show_form(
            step_id="settings",
            data_schema=_lead_time_schema(self.manager.lead_time),
        )
