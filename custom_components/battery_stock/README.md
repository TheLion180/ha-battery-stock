# Batterievorrat (`battery_stock`)

Home-Assistant-Integration, die zeigt, **wie viele Batterien und Akkus du noch hast** und **wann du nachbestellen musst**.

## Funktionen

- **Eintrag = Bezeichnung + Art.** `AAA` kann es einmal als *Batterie* und einmal als *Akku* geben. Welche Typen du führst, bestimmst du selbst (AA, AAA, 9V, CR2032 …).
- **Batterien (Einweg):** Bestand, Mindestbestand, Verbrauchsprognose („reicht noch X Tage“) und spätester Bestelltag unter Berücksichtigung der Lieferzeit.
- **Akkus (wiederaufladbar):** Kreislauf *im Bestand → in Benutzung → leer → lädt → im Bestand*. Warnung nur, wenn die Gesamtzahl unter eine Mindestanzahl fällt (0 = aus).
- Alles bedienbar über Services, Buttons oder Automationen. Die Zahlen bleiben nach Neustarts erhalten.

## Installation (HACS, eigenes Repository)

1. HACS → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/TheLion180/ha-battery-stock`, Kategorie *Integration*.
2. „Batterievorrat“ installieren und Home Assistant neu starten.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Batterievorrat* und die Lieferzeit angeben.
4. Einträge anlegen: bei der Integration auf **Konfigurieren → Neuen Eintrag anlegen**.

Manuell: den Ordner `custom_components/battery_stock` nach `config/custom_components/` kopieren.

## Entitäten

Pro Eintrag entsteht ein eigenes Gerät, z. B. „AAA Batterie“ oder „AAA Akku“.

| Art | Entitäten |
|---|---|
| Batterie | `Bestand`, `Reicht noch` (Tage), `Nachbestellen bis` (Datum), `Nachbestellen` (Binärsensor) |
| Akku | `Im Bestand (geladen)`, `In Benutzung`, `Leer`, `Lädt`, `Gesamt`, `Nachbestellen` (Binärsensor) |
| Übersicht | `Zum Nachbestellen` (Anzahl, Liste in den Attributen), `Nachbestellung nötig` (Binärsensor) |

**Wann wird nachbestellt?**
- Batterie: Bestand ≤ Mindestbestand **oder** der prognostizierte Bestelltag (Reichweite minus Lieferzeit) ist erreicht. Die Prognose nutzt deinen Verbrauch der letzten 14–90 Tage und braucht dafür ein paar Einträge über „Entnehmen“.
- Akku: Gesamtzahl < Mindestanzahl (nur wenn größer als 0).

## Services

Ziel ist immer ein Eintrag (eine seiner Entitäten oder sein Gerät).

| Service | Wirkung |
|---|---|
| `battery_stock.add` | Neu gekaufte Stücke zum Bestand (Standard 1) |
| `battery_stock.use` | Entnehmen. Akkus wechseln auf „in Benutzung“, Batterien werden verbraucht |
| `battery_stock.mark_empty` | Akkus: *in Benutzung → leer* |
| `battery_stock.start_charging` | Akkus: *leer → lädt* (ohne Anzahl: alle leeren) |
| `battery_stock.finish_charging` | Akkus: *lädt → im Bestand* (ohne Anzahl: alle ladenden) |
| `battery_stock.set_counts` | Zahlen direkt korrigieren (z. B. nach Inventur) |

Beispiel: Akkus sind voll.

```yaml
action: battery_stock.finish_charging
target:
  entity_id: sensor.aaa_akku_im_bestand_geladen
```

## Beispiel-Automation: Benachrichtigung

```yaml
alias: Batterien nachbestellen
triggers:
  - trigger: state
    entity_id: binary_sensor.batterievorrat_nachbestellung_notig
    to: "on"
actions:
  - action: notify.notify
    data:
      title: Batterien nachbestellen
      message: >
        {{ state_attr('binary_sensor.batterievorrat_nachbestellung_notig', 'einträge') | join(', ') }}
```

(Die Entity-IDs können bei dir leicht abweichen.)

## Entwicklung

```bash
pip install pytest-homeassistant-custom-component
pytest tests
```

## Geplant

- Optionaler Lade-Timer und Erkennung „voll“ über eine Smart-Steckdose mit Leistungsmessung
- Branding-Icons für HACS
