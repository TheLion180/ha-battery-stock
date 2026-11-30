"""Integrationstest in einer echten Home-Assistant-Testumgebung."""
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.battery_stock.const import CONF_LEAD_TIME, DOMAIN


async def _setup(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={CONF_LEAD_TIME: 5}, unique_id=DOMAIN
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _eid(hass, unique_id):
    return er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, unique_id
    ) or er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, unique_id)


async def test_full_flow(hass: HomeAssistant):
    entry = await _setup(hass)
    manager = entry.runtime_data

    # Gleiche Bezeichnung als Batterie UND Akku
    manager.add_item("AAA", "battery", 2, 6)
    manager.add_item("AAA", "rechargeable", 0, 4)
    with pytest.raises(Exception):
        manager.add_item("AAA", "battery", 2, 1)  # Duplikat
    # Neu laden, damit Entitäten entstehen (macht der Optionsdialog genauso)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    stock_b = _eid(hass, "aaa_battery__stock")
    stock_a = _eid(hass, "aaa_rechargeable__stock")
    assert stock_b and stock_a and stock_b != stock_a
    assert hass.states.get(stock_b).state == "6"
    assert hass.states.get(stock_a).state == "4"

    # Batterie entnehmen
    await hass.services.async_call(
        DOMAIN, "use", {"entity_id": stock_b, "count": 2}, blocking=True
    )
    assert hass.states.get(stock_b).state == "4"

    # Akku-Kreislauf
    await hass.services.async_call(
        DOMAIN, "use", {"entity_id": stock_a, "count": 3}, blocking=True
    )
    await hass.services.async_call(
        DOMAIN, "mark_empty", {"entity_id": stock_a, "count": 3}, blocking=True
    )
    await hass.services.async_call(
        DOMAIN, "start_charging", {"entity_id": stock_a}, blocking=True
    )
    assert hass.states.get(_eid(hass, "aaa_rechargeable__charging")).state == "3"
    await hass.services.async_call(
        DOMAIN, "finish_charging", {"entity_id": stock_a}, blocking=True
    )
    assert hass.states.get(stock_a).state == "4"
    assert hass.states.get(_eid(hass, "aaa_rechargeable__charging")).state == "0"

    # Akku-Aktion auf Batterie -> sauberer Fehler
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "start_charging", {"entity_id": stock_b}, blocking=True
        )

    # Nachbestellung: Bestand auf Mindestbestand senken
    await hass.services.async_call(
        DOMAIN, "set_counts", {"entity_id": stock_b, "stock": 2}, blocking=True
    )
    assert hass.states.get(_eid(hass, "aaa_battery__needs_reorder")).state == "on"
    assert hass.states.get(_eid(hass, "global_overview__any_reorder")).state == "on"
    assert hass.states.get(_eid(hass, "global_overview__reorder_count")).state == "1"

    # Persistenz: speichern und neu laden
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(stock_b).state == "2"

    # Eintrag löschen -> Entitäten verschwinden nach Reload
    entry.runtime_data.remove_item("aaa_battery")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _eid(hass, "aaa_battery__stock") is None
    assert _eid(hass, "aaa_rechargeable__stock") is not None


async def test_options_flow(hass: HomeAssistant):
    entry = await _setup(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "menu"
    assert result["menu_options"] == ["add_item", "settings"]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_item"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"name": "AA", "kind": "rechargeable", "min_stock": 4, "stock": 8},
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert "aa_rechargeable" in entry.runtime_data.items

    # Duplikat wird abgelehnt
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_item"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"name": "AA", "kind": "rechargeable", "min_stock": 4, "stock": 8},
    )
    assert result["errors"] == {"base": "already_exists"}
