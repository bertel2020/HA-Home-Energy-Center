# Home Energy Center

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/home_energy_center/brand/dark_logo@2x.png">
  <img src="custom_components/home_energy_center/brand/logo@2x.png" width="360" alt="Home Energy Center">
</picture>

Live-Energiefluss deines Hauses als eigene Seite in der Home-Assistant-Seitenleiste. Netz, PV, Balkonkraftwerk, Akku, Wallbox und Verbraucher erscheinen als Kacheln rund um das Haus, verbunden durch Leitungen, auf denen der Strom sichtbar fließt.

> **Status:** Vorabversion (0.1.0), noch nicht in einer echten Installation erprobt. Energiefluss, Verlauf mit Prognose sowie Auto und Akku sind umgesetzt.

## Was die Integration macht

- **Rollen statt Geräte:** Du ordnest deine vorhandenen Sensoren zu (Netzzähler, PV, Akku, Wallbox, Verbraucher). Die Integration spricht keine Hardware selbst an: Sie liest deine Entitäten und steuert, wenn du Wallbox oder Solarbank dafür zuordnest, auch nur über deren Entitäten.
- **Vorzeichen vereinheitlicht:** Ob dein Akku Laden positiv oder negativ zählt, stellst du einmal ein. Danach rechnet alles einheitlich.
- **Bilanz und Herkunft:** Hausverbrauch, Anteil von Sonne, Akku und Netz, nicht erfasster Rest und Netzkosten pro Stunde.
- **Energiefluss:** Quellen links, Verbraucher rechts, das Haus als runder Knoten mit Herkunftsring in der Mitte. Jede Kachel zeigt Leistung, Zustand und den heutigen Verlauf, Akku und Auto den Ladestand. „Wer versorgt wen“ klappt pro Verbraucher eine Leiste nach Herkunft auf, die „Flussbänder“ zeigen den Strom als breite Bänder über einen Verteilerbalken (die Breite ist die Leistung). Ein Klick auf eine Kachel oder das Haus öffnet Details: Tagesverlauf, Herkunft des Stroms, Kennzahlen und den Verlauf in Home Assistant. Die Bewegung lässt sich anhalten.
- **Verlauf und Prognose:** Eine Zeitleiste von gestern bis morgen Abend. Vergangene Stunden kommen aus der Langzeitstatistik, die Prognose aus der Solarprognose deines Energie-Dashboards und deinem Verbrauch der letzten 7 Tage. Mit einer Wetter-Entität unter „Wetter“ lernt das Energy Center außerdem, wie stark dein Verbrauch mit der Kälte steigt, und setzt kältere Tage entsprechend höher an (mildere niedriger). Das beginnt nach etwa zwei Wochen mit erfassten Tagen und nur, wenn der Zusammenhang deutlich ist; über 12 °C ändert sich nichts. Bringt die Anlage in den letzten zwei Stunden mehr oder weniger als erwartet, passt das Energy Center die nächsten Stunden daran an. Kommt vom Dach trotz Sonnenprognose fast nichts und bleibt es unter 4 °C, liegt vermutlich Schnee auf den Modulen: Dann zählt die Dachanlage nicht mit, bis sie wieder liefert oder es taut. Das braucht eine Wetter-Entität unter „Wetter“ (Einstellungen, Haus & Netz). Hält ein Wechselrichter die Einspeisung auf null und regelt ab, zählt das nicht als schlechtes Wetter. Liefert ein Preis-Sensor die kommenden Stunden mit (zum Beispiel EPEX Spot, Nord Pool, Tibber-artige Listen), zeigt die Zeitleiste darunter die Preiskurve und markiert die drei günstigsten Stunden am Stück. Bei festem Tarif ist das der Börsenpreis aus dem Tarifvergleich. Dazu eine Tagesbilanz mit Kosten und einem Stundendiagramm. Auf der Übersicht fasst die Leiste „Heute“ Sonne, Haus, Netzbezug und Einspeisung bis jetzt zusammen.
- **Datenprüfung:** Vergleicht deine Zuordnung mit den Werten von jetzt und meldet, was nicht stimmen kann: derselbe Wert unter zwei Sensoren (zum Beispiel doppelt angelegte Integrationen), eine Bilanz, die nicht aufgeht (vertauschtes Vorzeichen), Abweichung vom Hauszähler, Sensoren ohne Wert oder Verlauf, unglaubwürdige Einheiten und nicht erfasster Verbrauch. Als Karte im Reiter Bilanz, auf der Übersicht erscheint bei Auffälligkeiten ein Hinweis.
- **Laden nach Bedarf (Reiter Auto):** Oben stehen der Ladestand mit Ziel, darunter unter „Wann fährst du?“ die Abfahrten der nächsten sieben Tage und darunter die Kacheln zur Wahl, wie geladen wird. Ein Tipp auf einen Tag öffnet Uhrzeit, Ziel und „Keine Fahrt“; jede Änderung gilt sofort, entweder nur an diesem Tag oder jede Woche an diesem Wochentag. Ein abweichender Tag trägt einen Punkt, verfällt danach und lässt sich mit „Wie im Wochenplan“ zurücksetzen. Das Energy Center rechnet aus Sonnenprognose, Strompreisen (fest, stündlich oder viertelstündlich; bei Viertelstundenpreisen dauert jede Ladung und jede Pause mindestens eine halbe Stunde) und Wallbox-Leistung die Ladestunden bis zum nächsten Termin, zeigt Kosten, Ersparnis gegenüber sofort Laden und die Ladefenster. Unter den Kacheln steht in Sätzen, warum es gerade so lädt: etwa der Preis jetzt gegen den Mittelwert der geplanten Stunden, der Überschuss gegen die Schwelle zum Start und was die Ladung bis zur Abfahrt kostet. Standardziel, Mindeststand, Preisgrenze und „Akku schonen“ (im Alltag höchstens 80 %) stehen im Reiter Einstellungen, der Plan als Diagramm oder Liste im Reiter Plan, was die Automatik getan hat, nach Tagen im Reiter Verlauf. Auf Wunsch schaltet es den Lademodus stündlich selbst um, siehe unten.
- **Abfahrten aus einem Kalender:** Jeder Termin mit Uhrzeit in einem zugeordneten Kalender ist eine Abfahrt, etwa der Ladeplan aus der App des Autos oder ein eigener Kalender. Steht im Titel oder in der Beschreibung ein Ziel wie „80 %“ oder „250 km“ (auch „312,4 km“ oder „1.200 km“), gilt es für diese Fahrt. Der früheste Termin gewinnt gegen den Wochenplan; die Tageskacheln zeigen ihn mit einer Markierung, darunter stehen die nächsten Termine.
- **Grünster Strom:** Mit einem Sensor für den CO₂-Gehalt des Netzstroms (g/kWh, etwa Electricity Maps) oder einem Grünstrom-Anteil (%, etwa ein Grünstromindex) gibt es unter *Intelligent* den Vorrang *Grün*: erst die Sonne, dann die Stunden mit dem saubersten Netzstrom. Listet der Sensor die kommenden Stunden in einem Attribut, plant das Energy Center damit voraus; bei g/kWh zeigt die Kachel, wie viel CO₂ der Netzstrom etwa bringt.
- **Preisgrenze:** Kostet Strom höchstens so viel, lädt das Auto immer, auch mit Abfahrt und nach dem Ziel weiter bis zum Limit im Auto. Darüber lädt es nur, was die Abfahrt braucht.
- **Ladevorgänge (Reiter Auto):** Jede Ladung mit kWh, Sonnenanteil, Kosten, ct/kWh und Dauer, dazu pro Monat Kosten je 100 km und auf Wunsch der Vergleich mit einem Verbrenner. Eine Tabelle fasst die letzten 30 Tage, 365 Tage und das laufende Jahr zusammen: geladen, Sonnenanteil, mittlerer Preis, Kosten und was die Sonne gespart hat. Während einer Ladung stehen dort Rest bis zum Ziel und das voraussichtliche Ende. Mit einem Zählerstand der Wallbox kommen die kWh aus dem Zähler, solange er zu den Leistungswerten passt. „Alle Ladungen als CSV“ lädt jede Ladung als Tabelle herunter, etwa für die Abrechnung eines Dienstwagens. Meldungen: Ladung beendet (mit kWh, Sonne, Kosten), Auto abends nicht eingesteckt, obwohl der nächste Termin Energie braucht, und Termin nicht zu halten.
- **Daten vom Auto:** Den Ladestand dürfen mehrere Integrationen liefern, es zählt der neueste Wert. Zwischen zwei Meldungen der Cloud rechnet das Energy Center mit der geladenen Energie weiter. Eine Taste oder ein Skript „Fahrzeugdaten aktualisieren“ drückt es nach dem Einstecken und während der Ladung ab und zu, nie öfter als alle 30 Minuten. Ist das Ladelimit im Auto eine Zahl, die sich setzen lässt, hebt es das Limit für ein höheres Ziel an und stellt es danach zurück; wer das Limit in der App selbst ändert, behält seinen Wert. Den Verbrauch kann eine Entität des Autos liefern, sonst gilt der eingetragene Wert.
- **Hinweis an ein Display:** An eine Notify-Entität, etwa das Display der Wallbox, schickt das Energy Center den Plan als kurze Zeile wie „05:00 80 %“, wenn er sich ändert, höchstens alle 10 Minuten.
- **Probleme in den Reparaturen:** Unter Einstellungen → Reparaturen erscheint, was länger anhält: Wallbox seit 15 Minuten nicht erreichbar, Wallbox meldet einen Fehler, Ladestand seit 12 Stunden veraltet, obwohl das Auto steckt, Phasen schalten nicht um, Kalender nicht lesbar. Jeder Hinweis verschwindet von selbst, sobald das Problem weg ist.
- **Auto und Akku:** Ladelinie und Fahrplan bis zum Ladeziel, ob sich Warten auf Sonne lohnt, Füllstand des Hausakkus als Kurve 24 Stunden zurück und voraus. Lademodus und Ladeziel können Admins direkt im Panel ändern.
- **Empfehlungen:** Wann große Geräte am besten laufen, ob das Auto auf Sonne warten sollte, wann der Akku leer ist, wie hoch die Grundlast nachts ist. Dazu Auffälligkeiten im Vergleich zu den letzten 7 Tagen: ein Gerät läuft ungewöhnlich lange am Stück, die Grundlast ist höher als sonst oder der Verbrauch bis jetzt deutlich höher als üblich. In der Bilanz als Karten mit Symbol und Kennzahl.
- **Monats- und Jahresbilanz:** Ersparnis durch die Sonne, Autarkie, Ladekosten fürs Auto, ein Diagramm pro Tag oder Monat, der Vergleich mit dem Vormonat und auf Wunsch der Vergleich mit einem dynamischen Börsenstrom-Tarif.
- **Was die Automatik gebracht hat:** Bei den Ladevorgängen steht je Ladung, ob das Ziel erreicht wurde und was sie gegenüber Sofortladen ab dem Einstecken gespart oder mehr gekostet hat, dazu die Summe für den Zeitraum. Sofortladen ist gerechnet, nicht gemessen: dieselbe Menge mit den Preisen und dem Sonnenüberschuss dieser Stunden, der Hausakku zählt bei beidem gleich. Den Vergleich gibt es für Ladungen nach Strategie (Günstig, Sonne, Grün) mit Steckersignal, ab dem Update.
- **Tarifvergleich:** Unten in der Bilanz (Monat und Jahr) steht, ob dein fester oder ein dynamischer Tarif in den letzten 12 Monaten günstiger gewesen wäre, mit demselben Netzbezug in denselben Stunden: Börsenpreis mit Mehrwertsteuer plus Aufschlag, beide mit Grundpreis. Getrennt davon, was das Laden des Autos in den günstigsten Nachtstunden gebracht hätte, der Unterschied je Monat und der Aufschlag, unter dem sich ein Angebot lohnt. Wer schon dynamisch ist, vergleicht gegen ein eingetragenes Festpreis-Angebot. Ein Ergebnis gibt es ab 30 vollständigen Tagen, hochgerechnet wird nicht. Die Börsenpreise kommen aus einem Spot-Sensor (erst ab seiner Einrichtung) oder, wenn unter Einstellungen, Tarif, *Vergangene Börsenpreise laden* eingeschaltet ist, von [Energy-Charts](https://energy-charts.info) (Fraunhofer ISE; Daten: Bundesnetzagentur | SMARD.de, CC BY 4.0). Nur dann fragt das Energy Center im Internet an und sendet Gebotszone und Zeitraum, sonst nichts. Das geht für Deutschland, Luxemburg und Österreich.
- **Ausfälle sichtbar:** Liefert der Netzzähler keine Werte, springt ein optionaler Hauszähler ein, und die Seite sagt das deutlich.
- **Deutsch und Englisch:** Das Panel folgt der Sprache von Home Assistant.
- **Sensoren:** Hausverbrauch, nicht erfasster Verbrauch, Autarkie, PV-Überschuss, Netzkosten pro Stunde, „Genug Sonne fürs Auto“ und „Sonnenanteil beim Laden“ (Anteil Sonne inkl. Hausakku an den Ladungen dieses Monats, die letzte Ladung in den Attributen), nutzbar in Automationen.
- **Zähler:** Fortlaufende kWh für Haus (mit Auto) und Auto, jeweils auch aus Sonne, Akku und Netz, dazu Energie in den und aus dem Akku sowie Kosten des Netzbezugs, Erlös der Einspeisung, Ersparnis und Ladekosten in Euro. Es gibt nur die Zähler, die zu deiner Zuordnung passen. Sie beginnen bei 0, überstehen Neustarts und lassen sich im Energie-Dashboard oder in einem Langzeitarchiv verwenden. Gerechnet wird aus den Leistungssensoren mit dem Preis des Moments, ohne Grundgebühr; ein neuer Tarif ändert also nichts an dem, was schon gezählt ist. Kleine Abweichungen zum Stromzähler sind normal, und solange Home Assistant nicht läuft, wird nicht gezählt.
- **Wallbox selbst regeln:** Mit dem Ladestrom der Wallbox (Zahl in A) und einem Schalter oder zwei Tasten für Start und Stopp regelt das Energy Center die Wallbox selbst. Dafür gibt es die Auswahl-Entität **Lademodus**: *Aus*, *Nur Sonne* (Ladestrom folgt dem Überschuss, Start nach einer Minute mit genug Sonne, Stopp nach drei Minuten ohne), *Sonne + Minimum* (immer mit dem kleinsten Strom, mehr mit Überschuss) und *Sofort* (höchster Strom). Am Ladeziel hört es auf. Mit einer Phasenumschaltung lädt es bei wenig Sonne auf einer Phase und schaltet bei genug Sonne wieder auf drei; geschaltet wird nur bei gestoppter Ladung, und greift das Umschalten dreimal nicht, lädt es eine Stunde auf den bisherigen Phasen weiter. Dasselbe gilt, wenn sich die Ladung dafür nicht sicher anhalten lässt: Ohne Leistungswert wird nicht umgeschaltet. Übernimmt die Wallbox den Ladestrom nicht und würde mit mehr laden als vorgesehen, startet das Energy Center nicht oder hält an und zeigt den Grund; ebenso, wenn sich die Ladung nicht starten oder anhalten lässt. Schaltet jemand anderes die Wallbox (App, Taster, eine Automation), erkennt das Energy Center das und hält sich heraus, bis eine Kachel gewählt wird. Fehler und Status der Wallbox zeigt es an, ebenso ein Auto, das trotz Freigabe nichts nimmt. Eine andere Steuerung wie evcc darf die Wallbox dann nicht gleichzeitig steuern.
- **Hausakku einbeziehen:** Unter Einstellungen, Akku, *Steuerung* lassen sich eine Entladesperre (ein Schalter oder die Entladegrenze in Watt) und ein Schalter für das Netzladen zuordnen. Die **Hausakku-Automatik** sperrt das Entladen, solange das Auto mehr braucht, als die Sonne übrig hat (außer der Akku darf beim Laden helfen), und lädt in günstigen Stunden aus dem Netz, wenn das bis morgen Abend mindestens die eingestellte Mindestersparnis bringt. Netzladen braucht einen Tarif mit Stundenpreisen. Zurückgenommen wird nur, was das Energy Center selbst geschaltet hat, auch beim Herunterfahren von Home Assistant; schaltet jemand anderes um, hält es sich heraus. Hängt Home Assistant während des Netzladens, lädt der Akku weiter, bis es wieder läuft. Noch nicht an echter Hardware erprobt.
- **Geräte bei Überschuss:** Unter Einstellungen, *Geräte schalten*, stehen Schalter mit ihrem Leistungsbedarf, etwa Heizstab oder Pumpe. Die **Geräte-Automatik** schaltet sie nach zwei Minuten Überschuss ein und nach drei Minuten ohne wieder aus, mit Mindestlaufzeit und Mindestpause, je Gerät vor oder nach dem Auto. Der Überschuss zählt erst, wenn der Hausakku nicht entlädt; was in den Akku lädt, bleibt ihm. Schaltest du ein Gerät, das die Automatik eingeschaltet hat, selbst aus, lässt sie es in Ruhe, bis du die Automatik neu einschaltest. Das und die Mindestzeiten gelten auch über einen Neustart hinweg.
- **Lastgrenze:** Unter Einstellungen, Netz, *Lastgrenze* stehen der höchste Netzbezug in kW und wahlweise bis zu drei Stromsensoren mit dem höchsten Strom je Phase. Wird es zu viel, nimmt das Energy Center zuerst die geschalteten Geräte zurück, dann das Netzladen des Hausakkus, zuletzt den Ladestrom; reicht der kleinste Ladestrom nicht, hält die Ladung an und geht weiter, sobald fünf Minuten lang Platz ist. Fehlt der Netzzähler, lädt das Auto nur mit dem kleinsten Strom. Geregelt wird nur, was das Energy Center selbst steuert, spätestens alle 30 Sekunden; es schützt den Anschluss nicht so schnell wie eine Sicherung. Der Autoplan kennt die Last im Haus nicht und kann darum mit mehr Leistung rechnen, als später frei ist. Die Phasenzahl schaltet die Lastgrenze nicht um.
- **Probebetrieb:** Unter Auto › Einstellungen lässt sich der Probebetrieb einschalten. Das Energy Center rechnet dann alles wie sonst, schaltet aber weder die Wallbox noch das Ladelimit im Auto. Unter den Kacheln steht, was es jetzt tun würde und was die Wallbox tut, dazu wie oft sich beide einig waren. Im Verlauf steht jeder Start, Stopp und Phasenwechsel, den es ausgelöst hätte. So lässt es sich neben einer bestehenden Steuerung ausprobieren, bevor es die Wallbox übernimmt.
- **Wenn das Energy Center aufhört:** Fährt Home Assistant herunter oder wird das Energy Center deaktiviert oder gelöscht, lässt es die Wallbox so zurück, wie in der Kachel *Start und Stopp* eingestellt. *Passend zum Modus* heißt: *Sofort* lädt weiter, *Sonne + Minimum* bleibt beim kleinsten Strom, alles andere hält an, damit nichts ungewollt aus dem Netz lädt. Beim Speichern der Einstellungen läuft eine Ladung ohne Pause weiter. Nur wenn dabei die Steuerentitäten der Wallbox oder der Solarbank wechseln oder wegfallen, gibt das Energy Center das bisherige Gerät vorher so zurück, als würde es aufhören, und sagt es, wenn das nicht ging. Nach einem Neustart hält das Energy Center eine laufende Ladung nicht an, bevor der Plan wieder steht (höchstens zwei Minuten). Gegen ein hängendes Home Assistant hilft nur die Wallbox selbst: Ein optionales Skript *Rückfall der Wallbox* bekommt `timeout` (Sekunden, 0 heißt aus) und `current` (Ampere, 0 heißt anhalten); solange die Wallbox lädt, schickt das Energy Center seinen Ladestrom mindestens jede Minute erneut. Beispiel für eine KEBA mit der Integration, die `keba.set_failsafe` pro Gerät anbietet (die KEBA fällt höchstens auf 6 A, anhalten kann ihr Rückfall nicht):

  ```yaml
  alias: KEBA Rückfall
  fields:
    timeout: {}
    current: {}
  sequence:
    - action: keba.set_failsafe
      data:
        device_id: DEINE_KEBA_GERAETE_ID
        mode: "{{ timeout | int > 0 }}"
        timeout: "{{ [timeout | int, 1] | max }}"
        fallback_value: "{{ [current | int, 6] | max }}"
        persist: false
  ```
- **Schalter „Lade-Automatik“:** dasselbe wie „Lademodus automatisch schalten“ im Panel, für Automationen, Skripte und Sprachassistenten. Gibt es mit eigener Wallbox-Regelung oder einem zugeordneten evcc-Lademodus; die Attribute nennen Strategie, Pause und die letzte Entscheidung.
- **Wie laden, Vorrang, Sofort-Laden und Mindest-Ladestand** als Auswahl- und Zahl-Entitäten (unter Konfiguration), gleichwertig zu den Kacheln und Feldern im Reiter Auto; 0 % heißt kein Mindeststand. „Wie laden“ kennt auch *Intelligent, einmalig*, damit eine Automation es setzen kann.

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

### Umstieg von Energy Cockpit

So hieß die Integration früher. Einstellungen, Ladehistorie und Entitäten lassen sich übernehmen:

1. Vorher ein Backup von Home Assistant anlegen.
2. Home Energy Center installieren und Home Assistant neu starten. Den alten Eintrag *Energy Cockpit* dabei **nicht löschen**, sonst sind seine Einstellungen weg.
3. Die Integration *Home Energy Center* hinzufügen und **Von Energy Cockpit übernehmen** wählen.
4. Prüfen, ob alles da ist. Danach den deaktivierten Eintrag *Energy Cockpit* löschen, den Ordner `custom_components/energy_cockpit` entfernen und neu starten.

Die Entitäts-IDs bleiben (`sensor.energy_cockpit_…`), damit Verlauf, Automationen und Dashboards weiterlaufen. Die Panel-Adresse ist neu: `/home-energy-center`.

## Einrichtung

Beim Hinzufügen der Integration gibt es nur einen Bestätigungsschritt. Danach erscheint **Home Energy Center** in der Seitenleiste. Die Zuordnung machst du dort unter dem Zahnrad oben rechts (nur für Admins). Das Panel bietet zu jeder Rolle nur passende Entitäten an, mit Suche und aktuellem Wert:

- **Netz:** Netzleistung (Pflicht, positiv bei Bezug), optional die Zählerstände für Bezug und Einspeisung in kWh (Bilanz und Verlauf rechnen dann damit statt mit dem Leistungssensor; ist nur einer eingetragen, ergibt sich die andere Richtung aus ihm und dem Stundenmittel der Leistung) und ein Zähler für das ganze Haus.
- **Photovoltaik** und **Akku:** PV-Sensoren (einer pro Anlage), Akkuleistung, Ladestand, nutzbare Kapazität und Reserve. Im Dialog jeder PV-Anlage lassen sich unter **Mehr zum Wechselrichter** Ertragszähler, Status, Störung, Nennleistung und Strings ergänzen: Das Detailblatt zeigt dann den Ertrag von heute und diesem Monat, die Auslastung, kWh je kWp und die Strings, eine Störung erscheint als Hinweis. Beim Akku gibt es Störung und Temperatur.
- **Balkonkraftwerk:** ein eigener Bereich, auch neben Dachanlage und Hausakku. Ohne Speicher genügt die Solarleistung. Mit Speicher (zum Beispiel einer Anker Solarbank) kommen seine Abgabe ans Haus, Ladestand, Kapazität, Reserve und maximale Abgabe dazu, auf Wunsch die Steuerung und die Prognose der Module. Kommen Reserve und Ladelimit beim Speicher oder beim Hausakku aus einer Zahl-Entität (bei der Solarbank *SoC Minimum* und *SoC Maximum*), lassen sie sich unter *Planen* als Schieber im Ladebalken verstellen (nur Admins). Im Energiefluss ist es eine Kachel mit Solarleistung, Ladestand und Abgabe. Wer seine Solarbank bisher unter *Akku* eingetragen hatte, findet sie nach dem Update hier wieder.
- **Auto & Wallbox:** Wallbox-Leistung, Ladestand und Akkukapazität, ein Sensor oder der Status der Wallbox für „eingesteckt“ und zum Regeln Ladestrom, Laden starten/stoppen und Phasen (bei einer Keba P30 zum Beispiel `number.…_charging_current`, `button.…_enable` und `button.…_disable`). Wer evcc nutzt, trägt stattdessen in der Kachel *Ladeleistung* den evcc-Lademodus ein. Ebenfalls in den Kacheln, alle optional: weitere Quellen für den Ladestand, „Fahrzeugdaten aktualisieren“, das Ladelimit im Auto (mit „Limit im Auto anheben“), Verbrauch aus einer Entität, Kilometerstand, Phasenumschaltung, Zählerstand der Wallbox, Fehler und Status der Wallbox, Abfahrten aus einem Kalender, Hinweis an ein Display und der CO₂-Sensor für „Grünster Strom“.
- **Verbraucher:** Geräte mit eigenem Zähler. Das Symbol (Wärmepumpe, Heizung, Waschmaschine, Server …) wird aus Icon, Name und Entity-ID erraten. Je Gerät lässt sich zusätzlich ein Energiezähler in kWh eintragen: Die Kachel in den Einstellungen und das Detailblatt zeigen dann den Verbrauch heute und diesen Monat, das Detailblatt auch die Kosten des Netzanteils. Geräte lassen sich in **Gruppen** fassen (etwa Heizung oder Hausgeräte), im Dialog eines Geräts oder über *Gruppen* im Kopf der Karte; ein Vorschlag aus den Symbolen hilft beim Anfang. Im Energiefluss steht eine Gruppe ab zwei Geräten als eine Kachel mit der Summe, ihr Detailblatt zeigt die einzelnen Geräte.
- **Tarif:** fester Preis und Einspeisevergütung oder ein Preis-Sensor, optional ein Börsenpreis (zum Beispiel EPEX) mit Aufschlag für den Tarifvergleich. Unter **Frühere Tarife** stehen alte Preise mit „gültig ab“ (Strompreis, Einspeisung, Grundpreis): Bilanz, Verlauf und Tarifvergleich rechnen dann jeden Tag mit dem Tarif, der damals galt. Auch ein künftiger Wechsel lässt sich vorab eintragen.

Ist das Energie-Dashboard schon eingerichtet, schlägt die Seite die Zuordnung daraus vor: Netzzähler, PV, Akku, Geräte und Preise. Wo das Dashboard nur Energiezähler (kWh) kennt, nimmt sie den Leistungssensor desselben Geräts. Der Vorschlag füllt nur leere Felder; prüfen und speichern musst du selbst.

Jede Angabe liegt in einer Kachel; ein Tipp öffnet ihre Felder in einem Dialog, *Übernehmen* behält die Änderung, *Abbrechen* verwirft sie, und gespeichert wird erst mit *Speichern* unten. Die Vorzeichen von Netz und Akku stehen im Dialog des jeweiligen Sensors, selten Gebrauchtes dort mit dabei: die Offline-Erkennung beim Netzzähler, maximale Abgabe und Wirkungsgrad von Akku und Balkonspeicher (bei diesem zum Beispiel 800 W und etwa 81 %) bei *Kapazität und Reserve*. Beim Speichern prüft Home Assistant Einheit und Existenz jeder Entität und lehnt einen Sensor ab, der schon in einer anderen Rolle steht, weil er sonst doppelt zählt. Danach lädt das Energy Center kurz neu. Werte von ausgeblendeten Feldern bleiben erhalten: Wer den Akku austrägt und später wieder einträgt, muss Kapazität und Reserve nicht neu eingeben.

**Wandtablet:** `/home-energy-center/fluss` zeigt die Übersicht ohne Reiter und Zahnrad. Der Knopf ⛶ am Energiefluss schaltet auf Vollbild. Die Tagesbilanz lässt sich als CSV mit Stundenwerten herunterladen.

Voraussetzung ist Home Assistant 2025.1 oder neuer. Für den Verlauf brauchen die Sensoren eine `state_class`, sonst speichert Home Assistant keine Stundenwerte; das Panel nennt fehlende Sensoren.

### Ladeplan automatisch umsetzen

Der Plan wird angezeigt, sobald ein Termin ansteht. Umgeschaltet wird über drei Kacheln im Reiter Auto (nur Admins, beim ersten Mal mit Rückfrage); eine Kachel zu wählen heißt, das Energy Center steuert. Unter der gewählten Kachel stehen ihre Optionen:

- *Aus* hält die Wallbox aus, bis eine andere Kachel gewählt wird, auch gegen den Mindeststand.
- *Intelligent* plant bis zur Abfahrt. Der *Vorrang* sagt, was zuerst zählt: *Günstig* (die billigsten Stunden, nur mit stündlichen Preisen), *Sonne* (erst der Überschuss, Netz so spät wie möglich) oder *Grün* (mit CO₂-Sensor); jede Wahl zeigt ihre Kosten. *Gilt: Immer* ist der Normalfall, *Einmalig* lädt diese eine Ladung bis zum Ziel und schaltet danach auf *Aus*, ebenso beim Abstecken.
- *Sofort* lädt jetzt bis zum Ziel. *Schnell* mit voller Leistung, *Langsam* mit dem kleinsten Strom und mit Sonne mehr (der Modus „Sonne + Minimum“; mit Phasenumschaltung auf einer Phase). Reicht langsam nicht bis zur Abfahrt, lädt es schnell. Nach dem Abstecken gilt wieder die Wahl von vorher.

Voll laden heißt: das Ziel auf 100 % ziehen oder das Standardziel auf 100 % stellen (dann „Akku schonen“ aus). Die frühere Einstellung *Bis voll laden: Ein* wird beim Update genau so umgestellt. Unter den Kacheln steht, was das Energy Center gerade tut und worauf es wartet, dazu der Modus der Wallbox. Wird sie anderswo von Hand umgestellt (etwa in der evcc-App), zeigt das Energy Center das dort an und hält sich heraus, bis eine Kachel gewählt wird. Das Ladeziel liegt im Energy Center: Es lässt sich auf der Ladeleiste ziehen oder über die Entität `number.home_energy_center_charge_target` setzen. Geschaltet wird der eigene Lademodus (Aus, Nur Sonne, Sonne + Minimum, Sofort), sobald das Energy Center die Wallbox regelt. Mit evcc braucht es einen Lademodus mit `off`, `now` und einem Sonnenmodus (`pv` bei älteren, `smart` bei neueren evcc-Versionen). Dann gilt:

- Unter dem Mindeststand lädt das Auto sofort. Mit Termin steht der Modus pro Stunde auf `now` (Netz nötig), Sonne oder `off` (warten); wird die Zeit knapp, lädt es sofort mit voller Leistung. Ohne Termin lädt es mit Sonne, mit Netzstrom nur unter der Preisgrenze (oder immer bei *Sofort*). Unter der Preisgrenze lädt es immer, auch mit Termin und über dessen Ziel hinaus bis zum Limit im Auto.
- Von sich aus schaltet es höchstens einmal pro Stunde und nie bei ausgestecktem Auto; eine Wahl in den Kacheln wirkt sofort.
- Ändert jemand den Modus von Hand (oder evcc), pausiert die Automatik bis zum Termin, auch über einen Neustart hinweg.
- Beim Ausschalten oder bei ausgestecktem Auto bekommt der Modus den Wert zurück, den er vorher hatte (auch nach einem Neustart).
- Ein- und ausschalten geht auch über den Schalter `switch.home_energy_center_lade_automatik` (englisch `…_charging_automation`); er ist nicht verfügbar, solange der Lademodus nicht schaltbar ist.
- Ist der Lademodus beim Zurückgeben gerade nicht erreichbar, holt das Energy Center es nach, sobald er wieder da ist.
- Unter „Was die Automatik getan hat“ stehen die letzten 20 Entscheidungen mit Grund, Ladestand und Strompreis: umgeschaltet, pausiert, zurückgegeben. Dieselbe Liste steht in der Diagnose der Integration.
- Ladeverluste lernt das Energy Center aus dem Anstieg des Ladestands gegen die Energie der Wallbox (aus ihrem Zählerstand, wenn eingetragen), getrennt nach 1 und 3 Phasen; bis dahin rechnet es mit 10 %, auf Wunsch mit einem festen Wert. Im Verlauf steht bei jeder Ladung der gemessene Verlust, wenn er sich messen ließ.
- Knappe Abfahrt: Rechnet der Plan mit Sonne, die sich danach nicht mehr aus dem Netz ersetzen ließe, plant er nur mit dem, was ein trüber Tag bringt. Diesen Anteil lernt das Energy Center aus der eigenen Prognose gegen den gemessenen Ertrag der letzten drei Wochen (der schlechteste Tag von fünf gegen den Durchschnitt), bis dahin 70 %. Mit Luft bis zur Abfahrt bleibt es bei der vollen Prognose, denn fehlende Sonne lässt sich dann später noch ersetzen.
- Mit dem Kilometerstand lernt das Energy Center den Verbrauch aus den eigenen Fahrten: Ladestand beim Ausstecken gegen den beim Wiedereinstecken, über die gefahrenen km, auf mildes Wetter umgerechnet. Ab 3 Fahrten ersetzt er den festen Wert; ein Verbrauchssensor des Autos geht vor. Ob Sonnenüberschuss zuerst in den Hausakku oder ins Auto geht, regelt der Wechselrichter; das Energy Center zeigt es nur an.

### Meldung „Genug Sonne fürs Auto“

[![Blueprint in My Home Assistant importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fbertel2020%2FHA-Home-Energy-Center%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhome_energy_center%2Fpv_surplus_for_ev.yaml)

Der Blueprint meldet aufs Handy, sobald der Überschuss für die Wallbox reicht und das Auto nicht eingesteckt ist. Solange das Repository privat ist, funktioniert der Import-Button nicht; dann die Datei `blueprints/automation/home_energy_center/pv_surplus_for_ev.yaml` nach `/config/blueprints/automation/home_energy_center/` kopieren.

Den Blueprint gibt es auch auf Englisch (`pv_surplus_for_ev_en.yaml`):

[![Englischen Blueprint in My Home Assistant importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fbertel2020%2FHA-Home-Energy-Center%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhome_energy_center%2Fpv_surplus_for_ev_en.yaml)

## Entwicklung

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
```
