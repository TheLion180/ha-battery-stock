"""Tests für die reine Bestandslogik (ohne Home Assistant)."""
import importlib.util
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

_path = (
    pathlib.Path(__file__).parent.parent
    / "custom_components"
    / "battery_stock"
    / "models.py"
)
_spec = importlib.util.spec_from_file_location("bs_models", _path)
m = importlib.util.module_from_spec(_spec)
import sys

sys.modules["bs_models"] = m  # dataclasses braucht das Modul in sys.modules
_spec.loader.exec_module(m)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def battery(**kw):
    return m.Item(id="aaa_battery", name="AAA", kind=m.KIND_BATTERY, **kw)


def akku(**kw):
    return m.Item(id="aaa_rechargeable", name="AAA", kind=m.KIND_RECHARGEABLE, **kw)


def test_battery_use_and_add():
    b = battery(stock=4)
    b.use(3, NOW)
    assert b.stock == 1
    b.add(10)
    assert b.stock == 11
    with pytest.raises(m.StockError):
        b.use(12, NOW)
    with pytest.raises(m.StockError):
        b.use(0, NOW)


def test_battery_rejects_akku_actions():
    b = battery(stock=4)
    for fn in (b.mark_empty, b.start_charging, b.finish_charging):
        with pytest.raises(m.StockError):
            fn()
    with pytest.raises(m.StockError):
        b.set_counts(empty=1)


def test_akku_cycle():
    a = akku(stock=4)
    a.use(2, NOW)
    assert (a.stock, a.in_use) == (2, 2)
    a.mark_empty(2)
    assert (a.in_use, a.empty) == (0, 2)
    a.start_charging()  # alle leeren
    assert (a.empty, a.charging) == (0, 2)
    a.finish_charging()  # alle ladenden
    assert (a.charging, a.stock) == (0, 4)
    assert a.total == 4


def test_akku_partial_and_errors():
    a = akku(stock=0, empty=3)
    a.start_charging(2)
    assert (a.empty, a.charging) == (1, 2)
    a.finish_charging(1)
    assert (a.charging, a.stock) == (1, 1)
    with pytest.raises(m.StockError):
        a.start_charging(5)
    with pytest.raises(m.StockError):
        a.mark_empty(1)  # nichts in Benutzung
    a.finish_charging()
    with pytest.raises(m.StockError):
        a.finish_charging()  # nichts lädt mehr
    with pytest.raises(m.StockError):
        akku().start_charging()  # keine leeren


def test_set_counts():
    a = akku(stock=1)
    a.set_counts(stock=5, in_use=1, empty=2, charging=3, min_stock=6)
    assert (a.stock, a.in_use, a.empty, a.charging, a.min_stock) == (5, 1, 2, 3, 6)
    with pytest.raises(m.StockError):
        a.set_counts(stock=-1)


def test_reorder_by_stock_battery():
    b = battery(stock=3, min_stock=2)
    assert b.reorder_reason(NOW, 5) is None
    b.use(1, NOW)
    assert b.reorder_reason(NOW, 5) == m.REASON_STOCK_LOW


def test_reorder_akku_total():
    a = akku(stock=2, empty=1, min_stock=4)
    assert a.reorder_reason(NOW, 5) == m.REASON_TOTAL_LOW
    a.add(1)
    assert a.reorder_reason(NOW, 5) is None
    assert akku(stock=0, min_stock=0).reorder_reason(NOW, 5) is None


def test_forecast():
    b = battery(stock=10, min_stock=0)
    # 28 Stück in den letzten 28 Tagen -> 1 Stück/Tag
    b.log = [((NOW - timedelta(days=d)).isoformat(), 1) for d in range(1, 29)]
    rate = b.consumption_per_day(NOW)
    assert rate == pytest.approx(1.0, abs=0.1)
    assert b.days_left(NOW) == pytest.approx(10, abs=1)
    # Lieferzeit 5 Tage -> bestellen in ~5 Tagen
    date = b.reorder_date(NOW, 5)
    assert date == (NOW + timedelta(days=5)).date() or abs((date - NOW.date()).days - 5) <= 1
    assert b.reorder_reason(NOW, 5) is None
    b.stock = 5  # reicht nur noch 5 Tage = Lieferzeit -> jetzt bestellen
    assert b.reorder_reason(NOW, 5) == m.REASON_FORECAST


def test_forecast_without_history():
    b = battery(stock=5)
    assert b.consumption_per_day(NOW) is None
    assert b.days_left(NOW) is None
    assert b.reorder_date(NOW, 5) is None
    assert battery(stock=0).reorder_date(NOW, 5) == NOW.date()


def test_log_pruned_and_roundtrip():
    b = battery(stock=5)
    old = (NOW - timedelta(days=m.LOG_RETENTION_DAYS + 5)).isoformat()
    b.log = [(old, 2)]
    b.use(1, NOW)
    assert len(b.log) == 1
    clone = m.Item.from_dict(b.to_dict())
    assert clone == b
    a = akku(stock=1, in_use=2, empty=3, charging=4)
    assert m.Item.from_dict(a.to_dict()) == a
