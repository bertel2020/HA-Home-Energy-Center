# Energy Cockpit: Prüfung und Umsetzungsplan

Stand 8. Dezember 2026. Grundlage: das Klick-Mockup (`mockup/index.html`), das Integrationsgerüst 0.1.0 (`custom_components/energy_cockpit`) und deine echte HA (2026.12.1).

## 1. Ergebnis der Gesamtprüfung

### Aufteilung und Panel

- **Fünf statt sechs Bereiche.** „Heute“ und „Prognose“ haben sich überschnitten, weil die Zeitleiste beides schon abdeckt. Neu: **Jetzt · Verlauf · Geräte · Auto & Akku · Daten**.
- **Jetzt** beantwortet drei Fragen in dieser Reihenfolge: Was passiert gerade (Satz), was kostet das (Kostenzeile), was sollte ich tun (eine Empfehlung). Darunter kommt der Plan mit Zeitleiste.
- **Eigene Seite in der Seitenleiste** (panel_custom), kein Dashboard. Damit gibt es eigene Navigation, eigenes Layout und kein Kartenraster. Später kann es eine kleine Lovelace-Karte als Ableger geben (siehe Erweiterungen).
- **Einstellungen gehören in den HA-Dialog** (Options Flow), nicht ins Panel. Das Panel zeigt die Zuordnung nur an und verlinkt dorthin.
  *Geändert am 8. Dezember 2026:* Die Einstellungen liegen jetzt im Panel (Seite „Einstellungen“, nur Admins, Websocket `energy_cockpit/config` und `config/set` mit derselben Prüfung wie früher der Flow). Der Config Flow bestätigt nur noch.

### Darstellung

- Bleibt: **ein** markantes Element, der Liniennetzplan. Alles drumherum bleibt ruhig: Sätze statt Kachelwände, HA-Farben und HA-Schrift.
- **Barrierefreiheit:** Der Plan bekommt eine Tabellenansicht („Als Tabelle zeigen“). Die Züge lassen sich anhalten und stehen bei „Bewegung reduzieren“ von selbst still. Der Zeitregler ist per Tastatur bedienbar und wird mit Uhrzeit vorgelesen.
- **Zustände:** Für erster Start, Netzzähler offline, Neuladen nach Einstellungsänderung, Rückblick, Prognose und Beispiel sagt die Seite jeweils in Worten, was los ist. Eine Farbe allein reicht dafür nie.

### Logik (im Gerüst umgesetzt und getestet)

- Vorzeichen werden pro Rolle vereinheitlicht. Bei dir ist das der Akku der Solarbank, der Laden positiv zählt.
- Bilanz: Haus = Netz + PV + Akku. Die Herkunft wird verursachergerecht verteilt: Einspeisung zuerst aus PV, dann aus dem Akku. Laden zuerst aus PV, dann aus dem Netz.
- **Review-Fund behoben:** Speist ein Akku ins Netz, wurde der Hausverbrauch zu hoch berechnet.
- Ersatzwert, wenn der Netzzähler ausfällt: Der Hauszähler (dein Shelly-Kreis) springt ein, die Seite zeigt den Wert als geschätzt.
- Die Offline-Erkennung über „keine Meldung seit X Minuten“ ist **abschaltbar und standardmäßig aus**. Manche Integrationen melden nur bei Wertänderung, dann gäbe es Fehlalarme. Dein EDL21 meldet laufend, bei dir sind 5 Minuten sinnvoll.
- Die Plausibilitätsprüfung vergleicht die berechnete Bilanz mit dem Hauszähler. Bei dir liegt die Abweichung bei 11 W (0,4 %).
- Preise: Unterstützt werden ein fester Preis oder ein Sensor in ct/kWh, EUR/kWh oder EUR/MWh (EPEX). Andere Einheiten lehnt die Einrichtung ab.

### Sicherheit

- Das Panel liest nur. Der Websocket liefert dieselben Werte, die jeder angemeldete HA-Nutzer ohnehin sieht. Admin-Pflicht braucht es dafür nicht.
- Steuerung (Lademodus, Ladeziel) kommt später **nur über HA-Dienste mit den Rechten des Nutzers** (`hass.callService`). Das Panel bekommt keine eigenen Rechte.
- Alle Namen aus HA werden vor der Ausgabe escaped, damit kein XSS über Entitätsnamen möglich ist.
- Es werden keine Tokens oder Zugangsdaten gespeichert. Die Diagnose enthält nur Entitäts-IDs und Leistungswerte.
- Ausgeliefert wird nur der eigene `frontend/`-Ordner. Der Cache-Bust läuft über einen Inhalts-Hash.

### Performance

- Die Integration fragt nicht ab, sie reagiert auf Zustandsänderungen der zugeordneten Sensoren. Schübe werden in 1 s zusammengefasst. Die Rechnung ist O(Anzahl Sensoren).
- Das Panel bekommt Push-Daten über den Websocket statt aller HA-Zustände. Es baut den Plan nur bei Größenänderung neu auf und aktualisiert sonst nur die Werte (Phase 1).
- Die Züge laufen über requestAnimationFrame mit etwa 30 fps. Sie pausieren, wenn der Plan nicht sichtbar ist, und lassen sich abschalten, was für Wandtablets wichtig ist.
- Der Verlauf kommt aus der Langzeitstatistik (Stundenwerte) statt aus der Rohhistorie. Das sind 72 Werte pro Sensor statt Tausender.

### Was im Mockup noch geschätzt ist

- Die Aufteilung auf die Verbraucher im Rückblick. Die Integration nimmt dafür die echten Stundenwerte aus der Statistik.
- Der Stundenverlauf der Prognose. Die Integration liest die Stundenwerte direkt aus Forecast.Solar (`energy/solar_forecast`).
- Der Verbrauch in der Prognose („wie gestern“). Später wird daraus ein Mittel über die letzten 7 Tage gleichen Wochentyps.

## 2. Umsetzungsplan

### Phase 0: Gerüst ✓ (erledigt)

- Config Flow mit vier Schritten und Options Flow, beide mit Prüfung von Einheit und Existenz.
- Ereignisgetriebener Coordinator, Rechenmodell mit 10 Modelltests.
- 4 Sensoren: Hausverbrauch, nicht erfasst, Autarkie und Netzkosten pro Stunde.
- Seitenleisten-Panel mit Live-Websocket. Es bleibt nach einem Neuladen verbunden und versucht es bei Fehlern mit Wartezeit erneut.
- Diagnose, Übersetzungen DE/EN, README, HACS-Datei.
- 14 Tests insgesamt, alle grün (HA 2025.1).

### Phase 1: Liniennetz im echten Panel (weitgehend erledigt, Prüfung in echter HA offen)

1. Plan-Renderer aus dem Mockup als eigenes Modul übernehmen (`frontend/flow-map.js`): route, offset, Abrundung, Gehäuse, Spuren pro Herkunft, Stationen, Züge.
2. Den Plan aus der Zuordnung erzeugen statt fest verdrahtet: beliebig viele PV-Quellen und Verbraucher, Akku als Zwischenstation, Wallbox als Endstation.
3. Kopfsatz, Kostenzeile und Zustände wie im Mockup, also Offline, Neuladen, erster Start.
4. Tabellenansicht und Schalter für die Züge, Tastaturauswahl der Stationen.
5. Prüfung in echter HA: Seitenleiste, schmal und breit, hell und dunkel, Companion-App. Offen.

Nachtrag 8. Dezember 2026: Der Liniennetzplan ist durch Kacheln mit Leitungen ersetzt (`frontend/tile-map.js`, Entwürfe in `mockup/energiefluss-varianten.html`). Die Tabelle ist den Versorgungsleisten („Wer versorgt wen“) gewichen, schmal werden 6 Verbraucher gezeigt. Das Stromband (Sankey) war eine zweite Ansicht; am 9. Dezember 2026 gestrichen, weil es fast dasselbe zeigte wie die Flussbänder.

Stand 8. Dezember 2026: Schritte 1 bis 4 sind umgesetzt (`frontend/flow-map.js`, Panel neu) und auf der Testseite `dev/panel-harness.html` mit Beispieldaten aus dem echten Rechenmodell geprüft, bei 1280 und 375 px, hell und dunkel. Mehr als 8 Verbraucher (schmal: 5) werden zu „Weitere“ zusammengefasst; die Tabelle zeigt sie einzeln. Ohne Netzzähler sind die Netzlinien grau und ohne Züge.

### Phase 2: Verlauf und Prognose (umgesetzt, Prüfung in echter HA offen)

1. ✓ Websocket-Befehl `energy_cockpit/history`: Stundenmittel aus der Langzeitstatistik, Leistungen vom Recorder in W umgerechnet. Ergebnis 5 Minuten zwischengespeichert, damit mehrere Panels die Datenbank nicht mehrfach abfragen.
2. ✓ Prognose: Sonne aus den Solarprognosen, die im Energie-Dashboard eingetragen sind (Forecast.Solar, Solcast, …), Verbrauch als Mittel der letzten 7 Tage zur gleichen Stunde. Die PV-Prognose wird im Verhältnis der Arrays der letzten 7 Tage aufgeteilt.
3. ✓ Zeitleiste im Panel: gestern, heute und morgen als Balken nach Herkunft, Prognose blass, abspielbar, per Tastatur bedienbar. Überschrift und Kostenzeile wechseln in Vergangenheit oder Prognose.
4. ✓ Tagesbilanz: Haus, Netzbezug mit Kosten, Einspeisung, Sonne, Autarkie für gestern und heute bis zur letzten vollen Stunde, dazu PV-Prognose heute und morgen. Kostenzeile live mit „Heute bis 11 Uhr: …“.
5. Offen: Prognosequelle pro Array wählbar. Bis dahin zählt, was im Energie-Dashboard eingetragen ist; doppelt eingetragene Prognosen (Forecast.Solar und Solcast für dasselbe Dach) werden addiert.

Grenzen, die im Panel auch so beschrieben sind:
- Stundenmittel gleichen Wechsel innerhalb einer Stunde aus (kurz Bezug, kurz Einspeisung).
- Sensoren ohne `state_class` haben keine Langzeitstatistik; das Panel nennt sie unter der Tagesbilanz.
- Akku und Auto fehlen in der Prognose noch (kommt mit Phase 3).

### Phase 3: Auto und Akku (umgesetzt, Prüfung in echter HA offen)

1. ✓ Neuer Einrichtungsschritt „Auto und Wallbox“: Ladestand, Akkugröße, Ladeziel (fest oder Entität wie das evcc-Limit), Lademodus (Auswahl-Entität wie der evcc-Modus), eingesteckt, maximale Ladeleistung, Mindestüberschuss, Verbrauch. Beim Akku dazu nutzbare Kapazität und Reserve.
2. ✓ Ladelinie und Fahrplan: fehlende kWh, Dauer bei voller oder aktueller Leistung, Kosten, Reichweite in km, und ob der Sonnenüberschuss laut Prognose bis morgen Abend reicht.
3. ✓ evcc lesend und steuernd: Lademodus und Ladeziel im Panel. Websocket-Befehl `energy_cockpit/ev_control` nur für Admins (`require_admin`), nur für die zwei zugeordneten Entitäten und nur mit Werten, die die Entität selbst anbietet (Optionen bzw. min/max). Im Panel mit Rückfrage; andere Nutzer sehen die Werte nur.
4. ✓ Hausakku: Die Prognose lässt den Akku Stunde für Stunde laufen (Überschuss lädt, Defizit entlädt bis zur Reserve). Daraus „schafft heute etwa N %“, „reicht noch etwa N Std.“ und wann die Reserve erreicht ist. Die Prognose-Stunden der Zeitleiste enthalten jetzt den Akku.
5. ✓ Benachrichtigung: Sensoren „Genug Sonne fürs Auto“ (an ab Mindestüberschuss, aus erst unter 70 % davon) und „PV-Überschuss“, dazu der Blueprint `blueprints/automation/energy_cockpit/pv_surplus_for_ev.yaml` für eine Meldung aufs Handy.

Bewusst vereinfacht: keine Ladeverluste, keine Leistungsgrenzen des Hausakkus, das Auto lädt in der Prognose nicht. *Nachtrag 9. Dezember 2026:* Für den Hausakku gibt es optional eine maximale Abgabe (W) und einen Wirkungsgrad (%, Hin- und Rückweg je zur Hälfte); die Prognose lässt den Rest aus dem Netz kommen und rechnet den Verlust ein.

### Phase 4: Empfehlungen und Optimierung (umgesetzt, Prüfung in echter HA offen)

1. Regelwerk für Empfehlungen (`recommend.py`): bestes 3-Stunden-Fenster aus der PV-Prognose, „Auto nicht auf Sonne warten lassen“, Akku leer oder wird nicht voll, Grundlast in der Nacht, nicht erfasster Verbrauch, Tarifvergleich. Die wichtigste Empfehlung steht unter der Kostenzeile, alle im Abschnitt „Empfehlungen“.
2. Tarifvergleich: optionaler Börsenpreis-Sensor (zum Beispiel EPEX) plus Aufschlag für Netzentgelte und Steuern im Schritt „Tarif“. Verglichen wird derselbe stündliche Netzbezug zum festen und zum Börsenpreis. Gerechnet wird nur über Stunden, für die der Börsenpreis in der Statistik liegt.
3. Monats- und Jahresbilanz (`balance.py`, Websocket `energy_cockpit/balance`): Haus, Sonne mit Eigenverbrauch, Autarkie, Netzbezug, Einspeisung, Ersparnis durch Sonne, Ladekosten Auto, dynamischer Tarif. Wird erst geladen, wenn der Abschnitt in Sicht kommt, und eine Stunde zwischengespeichert.

Vereinfachungen: Alles aus Stundenmitteln der Langzeitstatistik. Ersparnis heißt: derselbe Verbrauch komplett aus dem Netz, abzüglich tatsächlichem Netzbezug, plus Einspeisevergütung. Ladekosten fürs Auto zählen nur den Netzanteil der jeweiligen Stunde.

### Phase 5: Veröffentlichung (CI umgesetzt, Repo bleibt vorerst privat)

1. GitHub-Repo, HACS-Validierung, hassfest, CI mit pytest (`.github/workflows/validate.yml`, `tests.yml`). Die Brands-Prüfung ist ausgesetzt, bis Logo und Icon bei `home-assistant/brands` liegen. Die HACS-Prüfung läuft erst, wenn das Repo öffentlich ist, weil die HACS-Action private Repos ablehnt.
2. Release-Post (Facebook und HA-Forum) mit echten Screenshots: zurückgestellt.

### UI-Überarbeitung (8. Dezember 2026)

- Tabs **Übersicht · Auto & Akku · Bilanz** plus Einstellungen (Zahnrad), mit eigener URL pro Tab (`/energy-cockpit/bilanz`), Zurück und Direktlink.
- Kopfbereich mit kurzer Überschrift und Kennzahl-Chips statt Fließtext. Erklärungen stecken hinter ⓘ-Popovers, Empfehlungen in einer aufklappbaren Leiste.
- Energiefluss: Umschalter Kacheln / Flussbänder / Liste (Flussbänder: `frontend/flow-ribbons.js`, Quellen links, ein Verteilerbalken in der Mitte, Verbraucher rechts, die Breite eines Bandes ist die Leistung; Entwurf in `mockup/flussband.html`). Ein Klick auf eine Kachel oder das Haus öffnet ein Detail-Sheet (rechts, auf dem Handy von unten) mit Tagesverlauf, Herkunft, Kennzahlen und „Verlauf in Home Assistant“.
- Auto & Akku als Karten mit Kennzahlen; Ladeziel per Regler, Bestätigung über einen eigenen Dialog statt `confirm()`.
- Bilanz als Kennzahlen mit Umschalter (Gestern/Heute/Morgen, Monat/Vormonat/Jahr) statt Tabellen.
- Mehrsprachig von Anfang an: alle Panel-Texte in `frontend/i18n.js` (Deutsch und Englisch), Sprache folgt Home Assistant und wechselt ohne Neuladen. Das Backend liefert Empfehlungen und Ladezeitpunkte nur noch als Kennung und Zahlen (`{id, c, prio, p}`, `{day, hour}`), die Texte baut das Panel. Eine weitere Sprache ist ein weiterer Block in `i18n.js`.

### Lücken und Erweiterungen (8. Dezember 2026, Version 0.2.0)

- Vorschlag aus dem Energie-Dashboard (`energy_cockpit/config/suggest`, nur Admins, liest nur): Leistungssensor aus dem Dashboard, sonst der des gleichen Geräts. Unterzähler (`included_in_stat`) bleiben draußen, damit nichts doppelt zählt.
- Ein Sensor darf nur eine Rolle haben: Der Server lehnt Doppelte ab (`duplicate`), der Picker bietet belegte Sensoren nicht mehr an.
- Ausgeblendete Felder bleiben beim Speichern erhalten. Scheitern nur sie an der Prüfung, speichert die Seite ohne sie.
- Wandtablet: Route `/energy-cockpit/fluss` ohne Reiter, Vollbild-Knopf am Energiefluss. CSV-Export der Tagesbilanz.
- Test, dass Deaktivieren das Panel entfernt und Aktivieren es zurückbringt.
- Offen in echter HA: Vollbild (die Testseite im Browser-Pane erlaubt es nicht), Vorschlag mit deinen echten Dashboard-Daten.

### Datenprüfung und Ladeplan (9. Dezember 2026)

- **Datenprüfung** (`check.py`, Feld `checks` im Payload, Karte im Reiter Bilanz, Hinweis auf der Übersicht): doppelte Zuordnung (gleicher Wert unter zwei Sensoren ab 100 W), negative Bilanz (Vorzeichen), Abweichung vom Hauszähler, Verbraucher über Hausverbrauch, Sensoren ohne Wert, unglaubwürdige Einheiten (PV über 50 kW, Wallbox über Maximum), nicht erfasster Rest, fehlende Statistik. Bewusst nicht dabei: Vorzeichen des Akkus gegen den Ladestand prüfen (braucht Verlauf des Ladestands).
- **Ladeplan** (`planner.charge_schedule`, `slots_from_hours`, `next_deadline`): pro Stunde zwei Energieblöcke, Sonne zum Preis der Einspeisevergütung (nur ab Mindestüberschuss) und Netz zum Stundenpreis; die günstigsten Blöcke zuerst, bei gleichem Preis früher. Plan im Payload unter `ev.schedule`.
- **Automatik** (Coordinator, Websocket `energy_cockpit/ev_schedule`, nur Admins): schaltet den Lademodus pro Stunde zwischen `off`, `pv`, `now`. Einstellungen und der Wert zum Zurücksetzen liegen in einem Store, nicht im Mapping (kein Neuladen). Sicherungen: eine Änderung pro Stunde, nie bei ausgestecktem Auto, Pause bei Änderung von Hand, Rückgabe des alten Modus beim Ausschalten.
- Offen in echter HA: Verhalten mit evcc (Modus-Namen, Reaktionszeit), Prognosequalität über Nacht.

## 3. Weitere sinnvolle Erweiterungen (nicht eingeplant)

- **Lovelace-Karte** mit dem kleinen Plan für Dashboards und Wandtablets.
- **Ereignisse im Plan**, zum Beispiel „Waschmaschine fertig“ oder „Auto voll“ als kurze Markierung in der Zeitleiste.
- **Anomalien:** Grundlast ungewöhnlich hoch, Gerät läuft seit Stunden.
- **Mehrere Tarifzonen**, Wärmepumpen-Tarif oder getrennte Zähler.

## 4. Entscheidungen (8. Dezember 2026)

- Panel-Sichtbarkeit: für alle Nutzer, wie im Gerüst. Einstellungen ändern nur Admins.
- evcc: steuerbar aus dem Panel, aber nur für Admins und mit Bestätigung (Phase 3, Schritt 3).
- Repo: erst privat auf GitHub (`bertel2020/HA-Energy-Cockpit`), öffentlich frühestens nach Phase 2 im echten HA.
