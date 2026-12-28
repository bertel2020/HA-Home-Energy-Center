<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/home_energy_center/brand/dark_logo@2x.png">
  <img src="custom_components/home_energy_center/brand/logo@2x.png" width="360" alt="Home Energy Center">
</picture>
</p>

<h1 align="center">Home Energy Center</h1>

<p align="center">
  Der Energiefluss deines Hauses als eigene Seite in der Home-Assistant-Seitenleiste, mit Planung, Autoladen und Bilanz.
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-Custom%20Integration-18BCF2.svg?logo=home-assistant&logoColor=white" alt="Home Assistant"></a>
  <a href="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/tests.yml"><img src="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/validate.yml"><img src="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/bertel2020/HA-Home-Energy-Center" alt="Lizenz"></a>
</p>

<p align="center">
  <a href="https://buymeacoffee.com/bertel2020"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee"></a>
  <a href="https://ko-fi.com/bertel2020"><img src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://paypal.me/RobertoMartins"><img src="https://img.shields.io/badge/PayPal-donate-00457C?logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

<p align="center"><em><a href="README.en.md">English version</a></em></p>

Live-Energiefluss deines Hauses als eigene Seite in der Home-Assistant-Seitenleiste. Netz, PV, Balkonkraftwerk, Akku, Wallbox und Verbraucher stehen rund um das Haus, verbunden durch Leitungen, auf denen der Strom sichtbar fließt. Dazu kommen Planung, Autoladen und Bilanz, jeweils mit einem Satz oben, der das Wichtigste sagt.

> **Status:** Version 1.0.0.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/de/jetzt-dunkel.png">
  <img src="images/de/jetzt.png" width="900" alt="Seite „Jetzt“ mit dem Energiefluss">
</picture>
</p>

## Was es kann

- **Jetzt:** ein Satz, woher der Strom kommt und was er kostet, darunter der Energiefluss und eine Zeitleiste von gestern bis morgen
- **Planen:** was als Nächstes läuft, mit Speicher, Auto, Geräten und Strompreis auf einer Zeitachse
- **Auto:** Laden nach Abfahrt, Sonne, Preis oder CO₂, mit mehreren Wallboxen; alternativ steuert evcc die Wallbox
- **Speicher, Geräte, Wärmepumpe:** bei Überschuss oder in günstigen Stunden schalten, mit Lastgrenze und §14a
- **Bilanz:** Tag, Monat, Jahr und Gesamt, dazu Tarifvergleich, Abschlag-Check und Jahresrückblick
- **Prüfen und sparen:** Gerätecheck, Dauerverbrauch, Anlagencheck, Auto-Check und „Was wäre wenn“
- **Bescheid bekommen:** Energie-Ampel, Meldungen aufs Handy, Wochenbericht und Fragen an Assist
- **Ohne eigene Hardware-Anbindung:** du ordnest deine vorhandenen Sensoren zu, gesteuert wird nur über deren Entitäten
- **Deutsch und Englisch**, hell und dunkel, am Desktop und am Handy

## Bilder

<p align="center">
  <img src="images/de/planen.png" width="900" alt="Seite „Planen“">
</p>

<p align="center">
  <img src="images/de/auto.png" width="900" alt="Seite „Auto“">
</p>

<p align="center">
  <img src="images/de/bilanz.png" width="900" alt="Bilanz für einen Monat">
</p>

<p align="center">
  <img src="images/de/handy-jetzt.png" width="250" alt="„Jetzt“ auf dem Handy">
  <img src="images/de/handy-auto.png" width="250" alt="„Auto“ auf dem Handy">
  <img src="images/de/handy-bilanz.png" width="250" alt="Bilanz auf dem Handy, dunkel">
</p>

Die Bilder stammen aus einer Testumgebung mit erfundenen Werten.

## Installation

### Über den Marketplace (empfohlen)

[![Repository in My Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bertel2020&repository=HA-Home-Energy-Center&category=integration)
[![Home Energy Center zu My Home Assistant hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=home_energy_center)

Ab Home Assistant 2026.11 ist der Marketplace (früher HACS) eingebaut.

1. Über den ersten Button das Home-Energy-Center-Repository im Marketplace öffnen.
2. **Install** wählen. Verlangt Home Assistant unter **Einstellungen →
   Reparaturen** einen Neustart, neu starten.
3. Öffnet sich die Einrichtung nicht von selbst, über den zweiten Button die
   Integration hinzufügen. Alternativ in Home Assistant **Einstellungen →
   Geräte & Dienste → Integration hinzufügen → Home Energy Center** öffnen.

Falls der erste Button nicht funktioniert, unter **Einstellungen → Marketplace**
oben rechts **Add from link** wählen und
`https://github.com/bertel2020/HA-Home-Energy-Center` eintragen. Dafür fragt Home
Assistant einmalig nach einer Anmeldung bei GitHub.

Vor Home Assistant 2026.11 geht es über [HACS](https://hacs.xyz): das Repository
unter **Benutzerdefinierte Repositories** als Kategorie **Integration**
eintragen, herunterladen und Home Assistant neu starten.

### Manuell

Das Verzeichnis `custom_components/home_energy_center` nach
`/config/custom_components/home_energy_center` kopieren und Home Assistant neu
starten.

## Schnellstart

1. Integration installieren und hinzufügen; **Home Energy Center** erscheint in der Seitenleiste.
2. Unter dem Zahnrad oben rechts die Sensoren zuordnen. Pflicht ist die Netzleistung; ist das Energie-Dashboard eingerichtet, schlägt die Seite den Rest vor.
3. Speichern. Wallbox, Speicher und Geräte steuert das Home Energy Center erst, wenn du ihre Steuerung zuordnest.

Voraussetzung ist Home Assistant 2025.1 oder neuer. Für den Verlauf brauchen die Sensoren eine `state_class`.

## Dokumentation

| Thema | Inhalt |
|---|---|
| [Funktionen](DOKUMENTATION.md#funktionen) | Alle Seiten und Funktionen im Einzelnen |
| [Einrichtung](DOKUMENTATION.md#einrichtung) | Jede Rolle mit ihren Sensoren |
| [Karte fürs Dashboard](DOKUMENTATION.md#karte-fürs-dashboard) | Ansichten und Optionen der Lovelace-Karte |
| [Ladeplan automatisch umsetzen](DOKUMENTATION.md#ladeplan-automatisch-umsetzen) | Wie das Auto geladen wird |
| [Meldung „Genug Sonne fürs Auto“](DOKUMENTATION.md#meldung-genug-sonne-fürs-auto) | Blueprints, Sprachassistent, Ampel auf einer Lampe |

## Datenschutz in Kürze

- Gerechnet wird in deinem Home Assistant; eine Cloud oder ein Konto braucht es nicht.
- Ins Internet fragt das Home Energy Center nur, wenn du *Vergangene Börsenpreise laden* einschaltest: bei [Energy-Charts](https://energy-charts.info), mit Gebotszone und Zeitraum, sonst nichts.
- Nachrichten gehen über die Benachrichtigungen, die du in Home Assistant eingerichtet hast.
- Die Diagnosedatei schwärzt Abfahrten, Kalender, Wetter, Benachrichtigungen und gefahrene Kilometer, die Namen deiner Geräte nicht; sieh sie vor dem Teilen durch.

## Änderungen

Siehe [CHANGELOG.md](CHANGELOG.md).

## Haftungsausschluss

Home Energy Center ist ein privat entwickeltes, kostenloses Open-Source-Projekt und wird ohne Gewähr und ohne Garantie bereitgestellt. Die Nutzung erfolgt auf eigene Gefahr. Die Integration kann, wenn du es einrichtest, Wallbox, Stromspeicher, Wärmepumpe und Geräte schalten und regeln. Prüfe das Verhalten an deiner eigenen Anlage, bevor du dich darauf verlässt. Sie ersetzt keine Schutzeinrichtung wie eine Sicherung und keine Steuerbox des Netzbetreibers. Beträge und Prognosen sind Schätzungen und keine Abrechnung. Das Projekt ist inoffiziell; genannte Produkt- und Firmennamen sind Marken ihrer Inhaber.

## Unterstützen

🏠 Deine Daten bleiben bei dir. Gefällt dir das Home Energy Center?
Es ist ein Hobbyprojekt und bleibt kostenlos. Du kannst auf drei Arten helfen:

* ⭐ Stern auf GitHub: so wird das Projekt leichter gefunden
* 🐞 Fehler oder Idee melden: als [Issue](https://github.com/bertel2020/HA-Home-Energy-Center/issues/new)
* ☕ Auf einen Kaffee einladen: [Buy Me a Coffee](https://buymeacoffee.com/bertel2020) · [Ko-fi](https://ko-fi.com/bertel2020) · [PayPal](https://paypal.me/RobertoMartins)

🇬🇧 [English version](README.en.md)

## Lizenz

Dieses Projekt steht unter der [MIT-Lizenz](LICENSE).
Copyright 2026 bertel2020.
