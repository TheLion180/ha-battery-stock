"""Durchlauftest: Einrichtung, Typ anlegen, Abbuchen, Nachbestellung."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.battery_stock.const import (
    DOMAIN,
    EVENT_BATTERY_NOTES_REPLACED,
    EVENT_REORDER_NEEDED,
)


def _entry():
    return MockConfigEntry(
        domain=DOMAIN,
        title="Batterievorrat",
        data={},
        options={
            "battery_types": [
                {"name": "CR2032", "min_stock": 2, "pack_size": 5, "order_url": ""},
                {"name": "AAA", "min_stock": 4, "pack_size": 8, "order_url": ""},
            ],
            "lead_time_days": 5,
            "auto_deduct": True,
        },
    )


def _eid(hass, suffix):
    reg = er.async_get(hass)
    for e in reg.entities.values():
        if e.unique_id.endswith(suffix):
            return e.entity_id
    raise AssertionError(suffix)


async def test_full_flow(hass: HomeAssistant):
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    events = async_capture_events(hass, EVENT_REORDER_NEEDED)
    stock = _eid(hass, "type_cr2032_stock")
    assert hass.states.get(stock).state == "0"
    # Bestand 0 <= Meldebestand -> Nachbestellung nötig (aber keine Benachrichtigung)
    assert hass.states.get(_eid(hass, "global_reorder_any")).state == "on"

    await hass.services.async_call(
        DOMAIN, "add_batteries", {"entity_id": stock, "amount": 6}, blocking=True
    )
    assert hass.states.get(stock).state == "6"
    assert hass.states.get(_eid(hass, "type_cr2032_reorder")).state == "off"
    assert hass.states.get(_eid(hass, "global_total_stock")).state == "6"

    # Battery Notes meldet Wechsel -> automatisch abbuchen
    hass.bus.async_fire(
        EVENT_BATTERY_NOTES_REPLACED,
        {"battery_type": "CR 2032", "battery_quantity": 1},
    )
    await hass.async_block_till_done()
    assert hass.states.get(stock).state == "5"

    await hass.services.async_call(
        DOMAIN, "use_batteries", {"entity_id": stock, "amount": 3}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(stock).state == "2"
    assert hass.states.get(_eid(hass, "type_cr2032_reorder")).state == "on"
    assert any(e.data["battery_type"] == "CR2032" for e in events)
    assert hass.states.get(_eid(hass, "type_cr2032_days_left")).state not in ("unknown", "unavailable")

    # Number + Button
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": _eid(hass, "type_cr2032_set_stock"), "value": 10}, blocking=True,
    )
    assert hass.states.get(stock).state == "10"
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, "type_cr2032_add_pack")}, blocking=True
    )
    assert hass.states.get(stock).state == "15"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_and_cleanup(hass: HomeAssistant):
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "menu"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_type"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "AA", "min_stock": 4, "pack_size": 10}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert _eid(hass, "type_aa_stock")

    # Typ entfernen -> Entitäten verschwinden
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "remove_type"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"types": ["AAA"]}
    )
    await hass.async_block_till_done()
    reg = er.async_get(hass)
    assert not [e for e in reg.entities.values() if "type_aaa_" in e.unique_id]
