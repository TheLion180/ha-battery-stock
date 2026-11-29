# Batterievorrat für Home Assistant

Zeigt dir, **wie viele Batterien du pro Typ noch hast**, und sagt dir, **wann du nachbestellen musst**.
Passt zu [Battery Notes](https://github.com/andrew-codechimp/HA-Battery-Notes): Wechselst du dort eine Batterie, wird sie automatisch vom Vorrat abgebucht.

## Funktionen

- Beliebig viele Batterietypen (AAA, AA, CR2032, …) mit eigenem **Meldebestand**, **Packungsgröße** und optionalem **Bestell-Link**
- Prognose aus deinem tatsächlichen Verbrauch: **Reichweite in Tagen** und **„Bestellen bis“-Datum** (inkl. Lieferzeit)
- **Nachbestell-Hinweis**: Persistente Benachrichtigung, optional zusätzlich Push über einen `notify`-Dienst, plus Event `battery_stock_reorder_needed` für eigene Automationen
- Automatisches Abbuchen bei Battery-Notes-Batteriewechsel (abschaltbar)
- Bedienung per Dashboard: Buttons „Eine entnehmen“ / „Packung einlagern“, Zahlenfeld für Inventur

## Installation (HACS)

1. HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* → URL dieses Repos, Kategorie *Integration*
2. „Batterievorrat“ installieren, Home Assistant neu starten
3. Einstellungen → Geräte & Dienste → *Integration hinzufügen* → **Batterievorrat**
4. Auf der Integration **Konfigurieren** klicken → *Batterietyp hinzufügen*

Manuell: Ordner `custom_components/battery_stock` nach `config/custom_components/` kopieren.

## Entitäten

Pro Batterietyp:

| Entität | Bedeutung |
|---|---|
| `sensor.…_<typ>_bestand` | Aktueller Bestand (Attribute: Meldebestand, Verbrauch 30/365 Tage, Bestell-Link) |
| `sensor.…_<typ>_reichweite` | Tage, bis der Vorrat bei gleichem Verbrauch aufgebraucht ist |
| `sensor.…_<typ>_bestellen_bis` | Datum, bis zu dem du bestellen solltest |
| `binary_sensor.…_<typ>_nachbestellen` | An, wenn nachbestellt werden sollte |
| `number.…_<typ>_bestand_setzen` | Bestand direkt eintragen (Inventur, zählt nicht als Verbrauch) |
| `button.…_<typ>_eine_entnehmen` / `…_packung_einlagern` | Schnell buchen |

Global: `sensor.…_gesamtbestand`, `binary_sensor.…_nachbestellen_noetig` (Attribut `types_to_order`).

## Wann wird „nachbestellen“ gemeldet?

- Bestand ≤ Meldebestand, **oder**
- laut Verbrauchsprognose wird der Meldebestand in weniger Tagen erreicht, als die Lieferzeit beträgt.

Die Prognose braucht etwas Verlauf (mind. 30 Tage Beobachtungszeitraum werden angesetzt, damit ein einzelner Wechsel nichts hochrechnet). Ein neu angelegter Typ mit Bestand 0 löst bewusst keine sofortige Meldung aus.

## Dienste

`battery_stock.add_batteries`, `battery_stock.use_batteries`, `battery_stock.set_stock` – jeweils auf den Bestands-Sensor eines Typs mit `amount`.

## Beispiel: Push mit Bestell-Link

```yaml
automation:
  - alias: Batterien nachbestellen
    triggers:
      - trigger: event
        event_type: battery_stock_reorder_needed
    actions:
      - action: notify.mobile_app_dein_handy
        data:
          title: "Batterien nachbestellen"
          message: "{{ trigger.event.data.battery_type }}: noch {{ trigger.event.data.stock }} Stück"
```

## Für die Veröffentlichung in HACS

- Repo auf GitHub, Beschreibung und Topics setzen, `DEIN_NAME` in `manifest.json` ersetzen
- Mind. ein Release/Tag (z. B. `v0.1.0`) anlegen
- Die Actions *hassfest* und *HACS* (liegen unter `.github/workflows`) müssen grün sein
- Für das Logo in der Oberfläche: Ordner `custom_components/battery_stock/brand/` mit `icon.png` (256×256) und `logo.png` anlegen
