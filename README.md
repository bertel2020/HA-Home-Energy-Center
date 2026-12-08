# Energy Cockpit

Live-Energiefluss deines Hauses als eigene Seite in der Home-Assistant-Seitenleiste. Netz, PV, Balkonkraftwerk, Akku, Wallbox und Verbraucher erscheinen als Liniennetzplan: Das Haus ist der Umsteigeknoten, jede Linie zeigt, woher der Strom kommt.

> **Status:** frühes Gerüst (0.1.0). Rechenmodell, Einrichtung, Sensoren und Live-Daten laufen. Den Liniennetzplan aus dem Mockup bekommt das Panel in Phase 1, siehe [docs/PLAN.md](docs/PLAN.md).

## Was die Integration macht

- **Rollen statt Geräte:** Du ordnest deine vorhandenen Sensoren zu (Netzzähler, PV, Akku, Wallbox, Verbraucher). Die Integration spricht keine Hardware selbst an.
- **Vorzeichen vereinheitlicht:** Ob dein Akku Laden positiv oder negativ zählt, stellst du einmal ein. Danach rechnet alles einheitlich.
- **Bilanz und Herkunft:** Hausverbrauch, Anteil von Sonne, Akku und Netz, nicht erfasster Rest und Netzkosten pro Stunde.
- **Ausfälle sichtbar:** Liefert der Netzzähler länger als 5 Minuten nichts, springt ein optionaler Hauszähler ein, und die Seite sagt das deutlich.
- **Sensoren:** Hausverbrauch, nicht erfasster Verbrauch, Autarkie und Netzkosten pro Stunde, nutzbar in Automationen.

## Installation

### Über HACS (empfohlen)

[![HACS-Repository in My Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bertel2020&repository=HA-Energy-Cockpit&category=integration)
[![Energy Cockpit zu My Home Assistant hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=energy_cockpit)

1. Über den ersten Button das Energy-Cockpit-Repository in HACS öffnen.
2. **Energy Cockpit** herunterladen und Home Assistant neu starten.
3. Über den zweiten Button die Integration hinzufügen. Alternativ in Home
   Assistant **Einstellungen → Geräte & Dienste → Integration hinzufügen →
   Energy Cockpit** öffnen.

Falls der erste Button nicht funktioniert, in HACS unter **Integrationen →
Benutzerdefinierte Repositories** `https://github.com/bertel2020/HA-Energy-Cockpit`
als Kategorie **Integration** eintragen.

### Manuell

Das Verzeichnis `custom_components/energy_cockpit` nach
`/config/custom_components/energy_cockpit` kopieren und Home Assistant neu
starten.

## Einrichtung

Die Einrichtung hat vier kurze Schritte. Alles außer dem Netzzähler ist optional und lässt sich später unter **Konfigurieren** ändern.

1. **Netz:** Netzleistung (positiv bei Bezug) und optional ein Zähler für das ganze Haus.
2. **Quellen:** PV-Sensoren (einer pro Anlage), Akkuleistung und Ladestand.
3. **Auto und Verbraucher:** Wallbox, Ladestand und Akkugröße des Autos, Verbraucher mit eigenem Zähler.
4. **Tarif:** fester Preis und Einspeisevergütung, oder ein Preis-Sensor für dynamische Tarife.

Danach erscheint **Energy Cockpit** in der Seitenleiste.

Voraussetzung ist Home Assistant 2025.1 oder neuer.

## Entwicklung

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Das Klick-Mockup liegt unter `mockup/index.html`.
