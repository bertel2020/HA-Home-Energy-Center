# Energy Cockpit

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/energy_cockpit/brand/dark_logo@2x.png">
  <img src="custom_components/energy_cockpit/brand/logo@2x.png" width="360" alt="Energy Cockpit">
</picture>

Live-Energiefluss deines Hauses als eigene Seite in der Home-Assistant-Seitenleiste. Netz, PV, Balkonkraftwerk, Akku, Wallbox und Verbraucher erscheinen als Kacheln rund um das Haus, verbunden durch Leitungen, auf denen der Strom sichtbar fließt.

> **Status:** Vorabversion (0.1.0), noch nicht in einer echten Installation erprobt. Energiefluss, Verlauf mit Prognose sowie Auto und Akku sind umgesetzt, siehe [docs/PLAN.md](docs/PLAN.md).

## Was die Integration macht

- **Rollen statt Geräte:** Du ordnest deine vorhandenen Sensoren zu (Netzzähler, PV, Akku, Wallbox, Verbraucher). Die Integration spricht keine Hardware selbst an.
- **Vorzeichen vereinheitlicht:** Ob dein Akku Laden positiv oder negativ zählt, stellst du einmal ein. Danach rechnet alles einheitlich.
- **Bilanz und Herkunft:** Hausverbrauch, Anteil von Sonne, Akku und Netz, nicht erfasster Rest und Netzkosten pro Stunde.
- **Energiefluss:** Quellen links, Verbraucher rechts, das Haus als runder Knoten mit Herkunftsring in der Mitte. Jede Kachel zeigt Leistung, Zustand und den heutigen Verlauf, Akku und Auto den Ladestand. „Wer versorgt wen“ klappt pro Verbraucher eine Leiste nach Herkunft auf, die „Flussbänder“ zeigen den Strom als breite Bänder über einen Verteilerbalken (die Breite ist die Leistung), das „Stromband“ alle Flüsse direkt als Sankey-Diagramm. Ein Klick auf eine Kachel oder das Haus öffnet Details: Tagesverlauf, Herkunft des Stroms, Kennzahlen und den Verlauf in Home Assistant. Die Bewegung lässt sich anhalten.
- **Verlauf und Prognose:** Eine Zeitleiste von gestern bis morgen Abend. Vergangene Stunden kommen aus der Langzeitstatistik, die Prognose aus der Solarprognose deines Energie-Dashboards und deinem Verbrauch der letzten 7 Tage. Liefert ein Preis-Sensor die kommenden Stunden mit (zum Beispiel EPEX Spot, Nord Pool, Tibber-artige Listen), zeigt die Zeitleiste darunter die Preiskurve und markiert die drei günstigsten Stunden am Stück. Bei festem Tarif ist das der Börsenpreis aus dem Tarifvergleich. Dazu eine Tagesbilanz mit Kosten und einem Stundendiagramm. Auf der Übersicht fasst die Leiste „Heute“ Sonne, Haus, Netzbezug und Einspeisung bis jetzt zusammen.
- **Datenprüfung:** Vergleicht deine Zuordnung mit den Werten von jetzt und meldet, was nicht stimmen kann: derselbe Wert unter zwei Sensoren (zum Beispiel doppelt angelegte Integrationen), eine Bilanz, die nicht aufgeht (vertauschtes Vorzeichen), Abweichung vom Hauszähler, Sensoren ohne Wert oder Verlauf, unglaubwürdige Einheiten und nicht erfasster Verbrauch. Als Karte im Reiter Bilanz, auf der Übersicht erscheint bei Auffälligkeiten ein Hinweis.
- **Ladeplan:** Du sagst, wann das Auto bereit sein soll. Das Cockpit rechnet aus Sonnenprognose, Strompreisen (fest oder stündlich) und Wallbox-Leistung die günstigsten Ladestunden, zeigt Kosten, Ersparnis gegenüber sofort Laden und die Ladefenster. Auf Wunsch schaltet es den Lademodus (zum Beispiel von evcc) stündlich selbst um, siehe unten.
- **Auto und Akku:** Ladelinie und Fahrplan bis zum Ladeziel, ob sich Warten auf Sonne lohnt, Füllstand des Hausakkus als Kurve 24 Stunden zurück und voraus. Lademodus und Ladeziel (zum Beispiel von evcc) können Admins direkt im Panel ändern.
- **Empfehlungen:** Wann große Geräte am besten laufen, ob das Auto auf Sonne warten sollte, wann der Akku leer ist, wie hoch die Grundlast nachts ist. Dazu Auffälligkeiten im Vergleich zu den letzten 7 Tagen: ein Gerät läuft ungewöhnlich lange am Stück, die Grundlast ist höher als sonst oder der Verbrauch bis jetzt deutlich höher als üblich. In der Bilanz als Karten mit Symbol und Kennzahl.
- **Monats- und Jahresbilanz:** Ersparnis durch die Sonne, Autarkie, Ladekosten fürs Auto, ein Diagramm pro Tag oder Monat, der Vergleich mit dem Vormonat und auf Wunsch der Vergleich mit einem dynamischen Börsenstrom-Tarif.
- **Ausfälle sichtbar:** Liefert der Netzzähler keine Werte, springt ein optionaler Hauszähler ein, und die Seite sagt das deutlich.
- **Deutsch und Englisch:** Das Panel folgt der Sprache von Home Assistant.
- **Sensoren:** Hausverbrauch, nicht erfasster Verbrauch, Autarkie, PV-Überschuss, Netzkosten pro Stunde und „Genug Sonne fürs Auto“, nutzbar in Automationen.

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

Beim Hinzufügen der Integration gibt es nur einen Bestätigungsschritt. Danach erscheint **Energy Cockpit** in der Seitenleiste. Die Zuordnung machst du dort unter dem Zahnrad oben rechts (nur für Admins). Das Panel bietet zu jeder Rolle nur passende Entitäten an, mit Suche und aktuellem Wert:

- **Netz:** Netzzähler (Pflicht, positiv bei Bezug), optional ein Zähler für das ganze Haus.
- **Sonne & Akku:** PV-Sensoren (einer pro Anlage), Akkuleistung, Ladestand, nutzbare Kapazität und Reserve.
- **Auto & Wallbox:** Wallbox-Leistung, Ladestand und Akkugröße, Ladeziel, optional Lademodus und Ladeziel von evcc sowie ein Sensor für „eingesteckt“.
- **Verbraucher:** Geräte mit eigenem Zähler. Das Symbol (Wärmepumpe, Heizung, Waschmaschine, Server …) wird aus Icon, Name und Entity-ID erraten.
- **Tarif:** fester Preis und Einspeisevergütung oder ein Preis-Sensor, optional ein Börsenpreis (zum Beispiel EPEX) mit Aufschlag für den Tarifvergleich.

Ist das Energie-Dashboard schon eingerichtet, schlägt die Seite die Zuordnung daraus vor: Netzzähler, PV, Akku, Geräte und Preise. Wo das Dashboard nur Energiezähler (kWh) kennt, nimmt sie den Leistungssensor desselben Geräts. Der Vorschlag füllt nur leere Felder; prüfen und speichern musst du selbst.

Felder, die selten gebraucht werden (Vorzeichen, Offline-Erkennung, Ladeleistung, maximale Abgabe und Wirkungsgrad des Akkus, zum Beispiel 800 W und etwa 81 % bei einem Balkonkraftwerk mit Speicher), liegen unter **Weitere Optionen**. Beim Speichern prüft Home Assistant Einheit und Existenz jeder Entität und lehnt einen Sensor ab, der schon in einer anderen Rolle steht, weil er sonst doppelt zählt. Danach lädt das Cockpit kurz neu. Werte von ausgeblendeten Feldern bleiben erhalten: Wer den Akku austrägt und später wieder einträgt, muss Kapazität und Reserve nicht neu eingeben.

**Wandtablet:** `/energy-cockpit/fluss` zeigt die Übersicht ohne Reiter und Zahnrad. Der Knopf ⛶ am Energiefluss schaltet auf Vollbild. Die Tagesbilanz lässt sich als CSV mit Stundenwerten herunterladen.

Voraussetzung ist Home Assistant 2025.1 oder neuer. Für den Verlauf brauchen die Sensoren eine `state_class`, sonst speichert Home Assistant keine Stundenwerte; das Panel nennt fehlende Sensoren.

### Ladeplan automatisch umsetzen

Der Plan wird immer angezeigt, sobald unter **Auto & Akku** eine Uhrzeit gewählt ist. Das Umschalten ist ein zweiter, bewusster Schritt (nur Admins, mit Rückfrage) und funktioniert nur, wenn der zugeordnete Lademodus die Auswahl `off`, `pv` und `now` bietet (evcc-Namen). Dann gilt:

- Pro Stunde steht der Modus auf `now` (Netz nötig), `pv` (nur Sonne) oder `off` (warten). Wird die Zeit knapp, lädt das Cockpit sofort mit voller Leistung.
- Es schaltet höchstens einmal pro Stunde und nie bei ausgestecktem Auto.
- Ändert jemand den Modus von Hand (oder evcc), pausiert die Automatik bis zur Fertigzeit.
- Beim Ausschalten, bei erreichtem Ladeziel oder ohne Plan bekommt der Modus den Wert zurück, den er vorher hatte (auch nach einem Neustart).
- Der Plan rechnet ohne Ladeverluste. Das Ladeziel setzt weiter evcc beziehungsweise die Wallbox durch.

### Meldung „Genug Sonne fürs Auto“

[![Blueprint in My Home Assistant importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fbertel2020%2FHA-Energy-Cockpit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fenergy_cockpit%2Fpv_surplus_for_ev.yaml)

Der Blueprint meldet aufs Handy, sobald der Überschuss für die Wallbox reicht und das Auto nicht eingesteckt ist. Solange das Repository privat ist, funktioniert der Import-Button nicht; dann die Datei `blueprints/automation/energy_cockpit/pv_surplus_for_ev.yaml` nach `/config/blueprints/automation/energy_cockpit/` kopieren.

## Entwicklung

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Das [Klick-Mockup für die Übersicht](mockup/uebersicht.html) stellt den Energiefluss in den Mittelpunkt. Der ursprüngliche Entwurf liegt unter `mockup/index.html`. Das echte Panel lässt sich ohne Home Assistant auf der Testseite `dev/panel-harness.html` prüfen (Repository-Ordner mit `python3 -m http.server` ausliefern). Die Beispieldaten erzeugt `.venv/bin/python dev/make_harness_data.py` aus dem echten Rechenmodell.
