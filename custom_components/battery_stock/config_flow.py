"""Config- und Options-Flow."""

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
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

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
)
from .manager import slugify_type

COMMON_TYPES = [
    "AAA", "AA", "C", "D", "9V",
    "CR2032", "CR2025", "CR2016", "CR123A", "CR2450",
    "LR44", "LR41", "A23", "AAAA",
]  # fmt: skip


def _number(min_: int, max_: int, unit: str | None = None) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=min_,
            max=max_,
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _type_schema(defaults: dict[str, Any], with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME)] = SelectSelector(
            SelectSelectorConfig(
                options=COMMON_TYPES,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    fields[
        vol.Required(CONF_MIN_STOCK, default=defaults.get(CONF_MIN_STOCK, DEFAULT_MIN_STOCK))
    ] = _number(0, 999, "Stk.")
    fields[
        vol.Required(CONF_PACK_SIZE, default=defaults.get(CONF_PACK_SIZE, DEFAULT_PACK_SIZE))
    ] = _number(1, 999, "Stk.")
    fields[vol.Optional(CONF_ORDER_URL, description={"suggested_value": defaults.get(CONF_ORDER_URL)})] = (
        TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
    )
    return vol.Schema(fields)


class BatteryStockConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung: nur bestätigen, Batterietypen kommen danach in den Optionen."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(
                title="Batterievorrat",
                data={},
                options={
                    CONF_BATTERY_TYPES: [],
                    CONF_LEAD_TIME: DEFAULT_LEAD_TIME,
                    CONF_AUTO_DEDUCT: DEFAULT_AUTO_DEDUCT,
                },
            )
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BatteryStockOptionsFlow()


class BatteryStockOptionsFlow(OptionsFlow):
    """Batterietypen verwalten und Einstellungen ändern."""

    def __init__(self) -> None:
        self._edit_key: str | None = None

    # -- Helfer ---------------------------------------------------------
    def _types(self) -> list[dict[str, Any]]:
        return list(self.config_entry.options.get(CONF_BATTERY_TYPES, []))

    def _save(self, **changes: Any) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    # -- Menü -----------------------------------------------------------
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu = ["add_type", "settings"]
        if self._types():
            menu = ["add_type", "edit_type", "remove_type", "settings"]
        return self.async_show_menu(step_id="init", menu_options=menu)

    # -- Typ hinzufügen -------------------------------------------------
    async def async_step_add_type(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input[CONF_NAME]).strip()
            key = slugify_type(name)
            if not name:
                errors[CONF_NAME] = "invalid_name"
            elif any(slugify_type(t[CONF_NAME]) == key for t in self._types()):
                errors[CONF_NAME] = "already_exists"
            else:
                entry = {
                    CONF_NAME: name,
                    CONF_MIN_STOCK: int(user_input[CONF_MIN_STOCK]),
                    CONF_PACK_SIZE: int(user_input[CONF_PACK_SIZE]),
                    CONF_ORDER_URL: user_input.get(CONF_ORDER_URL) or "",
                }
                return self._save(**{CONF_BATTERY_TYPES: [*self._types(), entry]})
        return self.async_show_form(
            step_id="add_type",
            data_schema=_type_schema(user_input or {}, with_name=True),
            errors=errors,
        )

    # -- Typ bearbeiten -------------------------------------------------
    async def async_step_edit_type(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._edit_key = user_input["type"]
            return await self.async_step_edit_type_details()
        options = [t[CONF_NAME] for t in self._types()]
        return self.async_show_form(
            step_id="edit_type",
            data_schema=vol.Schema(
                {
                    vol.Required("type"): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                    )
                }
            ),
        )

    async def async_step_edit_type_details(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        types = self._types()
        idx = next(i for i, t in enumerate(types) if t[CONF_NAME] == self._edit_key)
        if user_input is not None:
            types[idx] = {
                **types[idx],
                CONF_MIN_STOCK: int(user_input[CONF_MIN_STOCK]),
                CONF_PACK_SIZE: int(user_input[CONF_PACK_SIZE]),
                CONF_ORDER_URL: user_input.get(CONF_ORDER_URL) or "",
            }
            return self._save(**{CONF_BATTERY_TYPES: types})
        return self.async_show_form(
            step_id="edit_type_details",
            data_schema=_type_schema(types[idx], with_name=False),
            description_placeholders={"type": self._edit_key or ""},
        )

    # -- Typ entfernen --------------------------------------------------
    async def async_step_remove_type(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            remove = set(user_input["types"])
            kept = [t for t in self._types() if t[CONF_NAME] not in remove]
            return self._save(**{CONF_BATTERY_TYPES: kept})
        options = [t[CONF_NAME] for t in self._types()]
        return self.async_show_form(
            step_id="remove_type",
            data_schema=vol.Schema(
                {
                    vol.Required("types"): SelectSelector(
                        SelectSelectorConfig(options=options, multiple=True)
                    )
                }
            ),
        )

    # -- Allgemeine Einstellungen --------------------------------------
    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            return self._save(
                **{
                    CONF_LEAD_TIME: int(user_input[CONF_LEAD_TIME]),
                    CONF_NOTIFY_SERVICE: (user_input.get(CONF_NOTIFY_SERVICE) or "").strip(),
                    CONF_AUTO_DEDUCT: user_input[CONF_AUTO_DEDUCT],
                }
            )
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LEAD_TIME, default=opts.get(CONF_LEAD_TIME, DEFAULT_LEAD_TIME)
                    ): _number(0, 90, "Tage"),
                    vol.Optional(
                        CONF_NOTIFY_SERVICE,
                        description={"suggested_value": opts.get(CONF_NOTIFY_SERVICE, "")},
                    ): TextSelector(),
                    vol.Required(
                        CONF_AUTO_DEDUCT, default=opts.get(CONF_AUTO_DEDUCT, DEFAULT_AUTO_DEDUCT)
                    ): BooleanSelector(),
                }
            ),
        )
