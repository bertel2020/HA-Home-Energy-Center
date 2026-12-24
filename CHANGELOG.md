# Änderungen

## Unveröffentlicht

### Geändert

- **Einstellungen neu gegliedert**
  - Jeder Bereich ist eine eigene Seite mit eigener Adresse; links steht eine Leiste mit den Gruppen „Energie“, „Geräte“ und „Allgemein“ statt der Chips
  - Auf dem Handy eine Liste: je Seite steht dabei, was eingerichtet ist, und „Prüfen“, wo etwas fehlt; „‹ Einstellungen“ führt zurück
  - Ungespeicherte Änderungen bleiben beim Seitenwechsel erhalten; lehnt Speichern einen Wert ab, öffnet sich die Seite mit dem Fehler
  - „Darstellung“ ist eine eigene Seite und nicht mehr eingeklappt
  - Neu: „Hilfe und Info“ mit Version, Anleitung, Neuerungen und Fehlermeldung, dazu „Integration ↗“
  - Dort lässt sich eine Diagnose als Datei herunterladen, für eine Fehlermeldung (nur für Administratoren); sie schwärzt jetzt auch Benachrichtigungen und Wetter
  - Die Suche findet auch „Darstellung“, „Zeitarchiv“ und „Hilfe und Info“
- **Einheitliche Begriffe**
  - „Sonnenstrom“ statt „Solarstrom“ und „PV-Erzeugung“, „Solarprognose“ statt „Sonnenprognose“, „Solarleistung“ statt „PV-Leistung“
  - „Eigener Strom“ statt „Autarkie“, „Ladestand“ statt „Füllstand“
  - Mengen heißen „Verbrauch“, „Haus“ steht nur noch für den Ort, an den der Strom fließt
  - Die Glocke, die Suche und die Einstellungen sprechen von „Meldungen“, die Datenprüfung von „Auffälligkeiten“
  - Die Namen der Entitäten in Home Assistant bleiben unverändert
- **V2: „Jetzt“ braucht weniger Höhe**
  - Der Satz, die Chips und die Kennzahlen über dem Energiefluss entfallen; Verbrauch, Netz, Photovoltaik und Speicher stehen in den Kacheln
  - Was der Strom gerade kostet oder die Einspeisung bringt, steht mit dem Anteil eigener Strom von heute unter dem Ring, jetzt auch auf dem Handy
  - Die Aufzählung der Quellen unter dem Ring entfällt, ihre Werte stehen in den Kacheln
  - Die gewählte Stunde („Jetzt, live“) steht als Schild an ihrem Balken; ein Klick darauf führt zurück zu jetzt
- **V2: Ladungen im Reiter Auto übersichtlicher**
  - Tabelle mit einer Zeile je Ladung: Ladestand, Energie, Preis je kWh, Kosten und der Vergleich mit Sofortladen; ein Klick zeigt Dauer, Strategie, Ziel, Außentemperatur und Herkunft
  - In „Jahr“ und „Gesamt“ stehen ältere Monate als Zeile mit Summe und lassen sich aufklappen
  - Der CSV-Export ist ein kleiner Knopf in der Zeile „Ladungen“; ein Menü fragt nach „Dieser Zeitraum“ oder „Alle Ladungen“
- **Bilanz: Was die Automatik getan hat**
  - Beim Tag steht in einer Zeile, was sie wann und warum getan hat: Autos geladen, Hausakku aus dem Netz geladen, seine Ladung aufgehoben oder gesperrt, Wärmepumpe angehoben oder gesperrt, Geräte eingeschaltet
  - Beim Auto dazu, was es gegenüber sofortigem Laden gespart oder mehr gekostet hat
  - Ladungen erscheinen auch rückwirkend, alles andere ab diesem Update und für die letzten 62 Tage
- **Bilanz: Vergleich an den Kacheln**
  - Jede Kachel zeigt, wie viel Prozent mehr oder weniger es ist: gegenüber dem Vortag, dem Vormonat oder dem Vorjahr
  - Heute zählt gestern nur bis zur gleichen Stunde, im laufenden Monat und Jahr der frühere Zeitraum nur bis zum gleichen Tag
  - Fehlen in einem der beiden Zeiträume Daten, entfällt der Vergleich; die Zeile darunter nennt, womit verglichen wird und wie sich die Stromkosten unterscheiden
  - „Punkte mehr als im Vormonat“ vergleicht jetzt ebenfalls nur bis zum gleichen Tag
- **Planen aufgeräumt**
  - Empfehlungen stehen in einer Zeile mit kürzerem Text und der wichtigsten Zahl; „+1“ öffnet die übrigen in derselben Karte
  - Die Karte mit dem Satz über den Kacheln entfällt; die Zahlen stehen in den Kacheln
  - V2: Die Kacheln unter „Heute und morgen“ sind einheitlich: „Günstigste Zeit“ bricht nicht mehr um und ist nicht mehr eigens umrandet
  - Der Hinweis „kaum Sonnenüberschuss“ entfällt
  - Bei festem Preis gibt es keine „günstigste“ und „teuerste Zeit“ mehr (bisher nach Börsenpreis); die Sensoren bleiben unverändert
  - Ein Name links über dem Diagramm verdeckt den Skalenwert nicht mehr

### Behoben

- **Hausakku: Laden und Aufheben werden zusammen geplant**
  - Darf der Akku seine Ladung aufheben, lädt er in den günstigsten Stunden und nicht erst direkt vor den teuren
  - Ohne Aufheben (Schalter aus oder keine Sperre eingerichtet) bleibt der Plan wie bisher
- **„Als Nächstes“**
  - Nennt auch das Netzladen des Hausakkus und die Sperrstunden der Wärmepumpe
  - Sonnenüberschuss endet mit seiner letzten Stunde, nicht mehr nach 24 Stunden
- **Geräte mit Startfenster: Tipp und „Bereit machen“ passen zusammen**
  - Der Dialog bietet die sonnigsten Stunden aus dem Tipp als Wahl an („mit Sonne (morgen 10–13 Uhr)“) und plant dann genau dort
  - Bringt die gewählte Frist wenig Sonne, steht dabei, wann es mehr gibt
- **Auto:** Ein halbes Prozent unter dem Ziel gilt überall als erreicht; der Satz dazu steht nur noch einmal da
- **Photovoltaik-Fenster:** „Prognose heute“ zählt die Balkonmodule nicht mehr zum Dach; ist ihr Anteil unbekannt, entfällt der Wert
- **Darstellung**
  - Planen: Die kleinen farbigen Beschriftungen im Diagramm sind besser lesbar, hell und dunkel; die Farben der Balken bleiben
  - Monats- und Tagesnamen stehen unter ihren Balken (Bilanz, Ladevorgänge)
  - Planen: Der höchste Preis verdeckt das Wort „Preis“ nicht mehr
  - Auto: „Einstellungen“ ist auf schmalen Handys nicht mehr abgeschnitten
  - V2, Auto: „Anderes Auto?“ behält nach einem Klick keinen Rahmen mehr
  - Stunden der Wärmepumpe als Spanne („18–20 Uhr“), „1 Punkt weniger“ und „0 °C“ statt „-0 °C“
  - Auf dem Handy erklärt die Legende der Abfahrten nur noch, was dort zu sehen ist
  - V2: Die zweite Zeile der Verbraucher (Gerätegruppen, Autos) nutzt die ganze Kachelbreite und wird nicht mehr abgeschnitten
  - Auf dem Handy bricht die Ladezeit am Auto um und wird nicht mehr gekürzt; ebenso die Zeile zum Netzladen und die Zeiten des Netzentgelts
  - Lehnt Speichern einen Ersatzwert ab, ist die Zahl rot umrandet und nicht mehr der Sensor
  - V2: Auf dem Handy berühren sich die ersten beiden Kennzahlen nicht mehr
  - Auf schmalen Handys steht der Name in der Kopfleiste auf zwei Zeilen und wird nicht mehr gekürzt

### Neu

- **Feinere Kurven im Detailfenster**
  - „Heute“ zeigt 5-Minuten-Werte bis jetzt, die Prognose bleibt stündlich
  - Ohne Leistungssensor für Netz, PV, Speicher oder Auto (nur Zähler) bleibt die Stundenkurve
- **Suche** über das ganze Panel (Lupe im Kopf oder Strg/⌘ K): Geräte, Seiten und Aktionen in Gruppen, mit der Tastatur bedienbar
- **Kopfleiste und Fenster**
  - „Einstellungen“ ist nur noch das Zahnrad rechts, neben Meldungen und Suche
  - In V2 ist die Kopfleiste so hoch wie die von Home Assistant, der Abstand darunter ist kleiner
  - Detailfenster mit kleineren Abständen; Erklärungen stehen hinter einem (i), auch im Einstellungs-Dialog und bei „Bereit machen“. Esc schließt zuerst die Erklärung
  - Beim Ziehen des Ladeziels steht der Wert mit Reichweite direkt über dem Griff
- **Design V2** ist die Voreinstellung; „Klassisch“ bleibt unverändert und lässt sich je Gerät wählen: Einstellungen, Darstellung, „Design“
  - Neue Gestaltung für Reiter und Kacheln, hell und dunkel
  - Reiter: Kosten und Anteil eigener Strom unter dem Ring, Mini-Verläufe bei den Verbrauchern
  - Kacheln: Schnellzugriffe auf Planen, Auto, Bilanz und Anpassen, dazu „Zeitreise“ durch gestern, heute und morgen
  - Die Verläufe in den Details zeigen den Vergleich mit gestern
  - Die Ansichten „Flussbänder“ und „Wer versorgt wen“ gibt es in V2 nicht; Klassisch behält sie
- **Mehrere Wallboxen**: bis zu drei weitere unter Einstellungen, Auto & Wallbox, jede mit eigenem Auto, Abfahrtsplan, Strategie, Ladezielen, Ladungen und Regelung
  - Sonne, Lastgrenze und §14a-Drosselung teilen sie sich in ihrer Reihenfolge; eine Wallbox, die jemand anderes steuert, zählt als Hausverbrauch. Geschaltete Geräte, Wärmepumpe und Hausakku sehen alle Autos
  - Prognose, Zeitachse, Bilanz und Wochenbericht rechnen mit allen Autos
  - Panel: Umschalter im Reiter Auto, je Wallbox eine Kachel in Jetzt und eine Spur in Planen, deren Name in den Reiter Auto führt; Protokoll und Ladungen je Wallbox
  - Entitäten je weiterer Wallbox auf einem eigenen Gerät; die der ersten behalten ihre IDs. Befehle der WebSocket-API nennen die Wallbox mit `box`
  - Dashboard-Karte: neue Option `wallbox`
  - Hinweise in den Reparaturen (nicht erreichbar, Fehler, Ladestand veraltet, Phasen, Kalender) und die Meldungen im Panel (Ladung beendet, nicht eingesteckt, Ziel nicht zu schaffen, von außen geschaltet, Fehler) je Wallbox, mit ihrem Namen
  - Vergangene Stunden mit Leistung und Ladestand jedes Autos; „Als Nächstes“ nennt das Ende jedes Ladeplans
  - Bilanz je Auto: kWh, Anteil aus eigenem Strom und Kosten, für Tag, Monat und Jahr
  - Zeitarchiv: die Monate jeder Wallbox mit Energiezähler
- **Geräte mit Startfenster** (Waschmaschine, Spülmaschine, Trockner): bereit melden, Frist sagen, das Home Energy Center startet zur sonnigsten, günstigsten oder saubersten Zeit davor
  - Bereit melden über den Dialog *Bereit machen* im Reiter Planen (Frist wählen, Start, Ende, Kosten und Sonnenanteil im Vergleich zu jetzt sofort sehen), die Taste je Gerät, eine Startfreigabe oder die Aktion `appliance_ready`; `appliance_start` und `appliance_cancel` starten sofort oder nehmen zurück
  - Start über Fernstart-Taste, Steckdose oder Skript, sonst als Nachricht „jetzt starten“; „läuft“, „fertig“ und „Start fehlgeschlagen“ erkennt es am Leistungssensor, auch über einen Neustart hinweg
  - Das Programm lernt es aus den Läufen der letzten 30 Tage, bis dahin gelten Dauer und Energie von Hand; mehrere Geräte teilen sich die Sonne
  - Je Gerät ein Zustands- und ein Startzeit-Sensor, die Taste *Bereit machen* und das Ereignis `home_energy_center_appliance`
  - Nachrichten an eine Notify-Entität, die Home-Assistant-App auf dem Handy (mit Sprung in den Reiter Planen) oder die Benachrichtigungen in Home Assistant: jetzt starten, Start fehlgeschlagen, fertig mit kWh
  - Im Reiter Planen die Karte „Geräte“, geplante Starts in „Als Nächstes“ und je Gerät eine Spur unter der Vorschau „Heute und morgen“; der Tipp für große Geräte entfällt, solange alle geplant sind
  - An einem Tag mit geplantem Lauf rechnet die Hausprognose mit dem Lauf statt mit dem üblichen Verbrauch des Geräts; Hausakku, Netz und Kosten der Vorschau rechnen damit
  - Dashboard-Karte: neue Ansicht `appliances` mit denselben Knöpfen und demselben Dialog, auch als Reiter
- **Netzentgelt nach Uhrzeit (§14a EnWG, Modul 3)**: Arbeitspreise für Hoch-, Standard- und Niedertarif, Zeitfenster, Quartale und „Gilt ab“ unter Einstellungen, Tarif
  - Der Unterschied zum Standard kommt je Viertelstunde auf den Strompreis: Preis von jetzt, Kostenzähler, Bilanz, Verlauf, Vorschau und Tarifvergleich
  - Auch ein fester Tarif ändert sich damit nach der Uhrzeit: Auto, Netzladen des Hausakkus und Geräte planen in den Niedertarif
  - Die Prüfung lehnt überlappende Zeitfenster, Fenster ohne Länge und fehlende Preise ab
- **Wochenbericht**: jeden Montag ab 8 Uhr eine Nachricht über die letzte Woche an eine Notify-Entität oder die Home-Assistant-App (Tipp öffnet die Bilanz); einzurichten unter Einstellungen, Haus & Netz
  - Hausverbrauch und Anteil aus Sonne und Akku, Sonnenstrom, Kosten und Ersparnis, das Laden des eigenen Autos mit Sonnenanteil und Kosten, die Läufe der Geräte mit Startfenster und die Stunden, in denen die Wärmepumpe angehoben oder gesperrt war
  - War Home Assistant am Montag aus, kommt er bis Dienstagabend nach; der erste Bericht kommt am Montag nach dem Einrichten
  - Neue Aktion `home_energy_center.send_report` schickt ihn sofort
- **Hausakku für teure Stunden aufheben**: neue Option unter Einstellungen, Hausakku (braucht „Entladen sperren“). In günstigen Stunden sperrt das Home Energy Center das Entladen, wenn der Akku sonst für die teuren Stunden danach nicht reicht und jede aufgehobene kWh mindestens die Mindestersparnis bringt; geplant mit Sonne und Hausverbrauch der Vorschau und dem geplanten Netzladen, einmal gesperrt für den Rest der Stunde. Das Panel sagt, ab wann der Strom gebraucht wird
- **Wärmepumpe mit SG-Ready**: zwei Kontakte (Anheben, Sperren) unter Einstellungen, Geräte schalten, und die neue Wärmepumpen-Automatik (auch als Schalter-Entität)
  - Anheben bei Sonnenüberschuss nach Auto und Geräten und wahlweise in den günstigsten Stunden des Tages
  - Sperren wahlweise in den teuersten Stunden (höchstens 2 am Stück) und während der §14a-Drosselung
  - Mindestens 10 Minuten je Zustand, bei Drosselung und Lastgrenze sofort
  - Zustand 4 (beide Kontakte an) nur auf Wunsch: ab einem Sonnenüberschuss in Watt und/oder in den günstigsten Stunden; auf dem Weg dorthin kommt das Anheben vor der Sperre
  - Im Reiter Planen Zustand und Grund, dazu eine Spur unter der Vorschau: gesperrt, angehoben (günstig oder Sonne) und eingeschaltet, heute und morgen
- **Drosselung durch den Netzbetreiber (§14a EnWG)**: Steuersignal und erlaubte Leistung (Standard 4,2 kW) unter Einstellungen, Netz
  - Solange gedrosselt wird, lädt das Auto mit höchstens dieser Leistung aus dem Netz, Sonnenstrom kommt dazu; reicht es nicht für den kleinsten Strom, hält die Ladung an
  - Der Hausakku lädt in der Zeit nicht aus dem Netz
  - Im Reiter Auto der Hinweis „Netzbetreiber drosselt seit …“, im Protokoll Beginn und Ende, an der Ladung der Vermerk *gedrosselt*
  - Ohne eigene Wallbox-Steuerung zeigt das Panel die Drosselung nur an
- **Karte fürs Dashboard** (`custom:home-energy-center-card`): Energie jetzt, Auto, Heute bisher oder Als Nächstes, mit denselben Sätzen wie im Panel; ein Tipp öffnet die passende Seite
  - Die Auto-Ansicht hat die Kacheln *Aus*, *Intelligent* und *Sofort* (umschalten nur Admins, beim ersten Mal mit Rückfrage)
  - Baukasten: mehrere Ansichten als Reiter in einer Karte, jedes Teil einzeln ausblendbar, Quellen wählbar, Reiter und Quellen im Editor per Ziehen sortierbar; dazu zwei kleine Ansichten, nur der Satz zur Lage oder ein einzelner Wert (PV, Balkonkraftwerk, Akku, Netz, Auto) als Kachel
  - Die Integration trägt die Karte selbst als Dashboard-Ressource ein und hält den Eintrag aktuell, so ist sie auch direkt nach einem Neustart da; Editor im Dashboard, Farben aus dem Thema, schmale Spalten zeigen nur das Nötigste
- **Zähler in der Bilanz**: Für Hausakku (Laden, Entladen), Balkonspeicher (Laden, Entladen) und die Ertragszähler der PV-Anlagen rechnet die Bilanz mit dem Energiezähler statt mit dem Leistungssensor, wie schon beim Netz; auch Auto und Verbraucher mit Zähler
  - Akku- und Speicherzähler gelten nur als Paar und nur mit gesetzter Leistung, und ein Zähler darf nur in einer Rolle stehen
  - Laden und Entladen in derselben Stunde zählen getrennt, die Zuordnung von Sonne, Akku und Netz bleibt je Speicher netto
  - Ein Zähler, der in einer Stunde nicht zur übrigen Bilanz passt, wird für diese Stunde durch die Leistung ersetzt; das Panel nennt die Stunden
  - Nach einer Lücke in der Statistik zählt ein Nachholwert nur noch, wenn die Leistung in der Lücke nichts hatte; kleine Rückgänge eines Zählers verrechnet die Bilanz wie Home Assistant
  - Ein Ertragszähler ohne `state_class` wird beim Speichern abgelehnt
- **Datenquelle der Bilanz**: Mit Zeitarchiv lassen sich die Zähler der Bilanz als Stundenwerte aus dem Archiv holen, wo es sie vollständig hat; sonst gilt die Statistik von Home Assistant (Einstellung unter Netz, voreingestellt *Home Assistant*)
  - Ein Monat kommt für Netz, PV, Akku und Balkon aus einer Quelle; im laufenden Monat gilt das Archiv bis zum letzten vollständigen Stundenwert
  - Bei einem Fehler des Archivs gilt Home Assistant, mit Hinweis unter der Bilanz; abgeschlossene Monate werden je Jahr gespeichert
  - Den laufenden Monat fragt es nach dem ersten Lesen nur ab kurz vor dem letzten vollständigen Stundenwert nach; ganz neu alle 6 Stunden und sobald das Archiv einen Zähler nach einer anderen Regel zählt
  - Braucht ein Zeitarchiv mit der Stunden-Route für Energiezähler
- **Panel**: Die Bilanz und die Tagesnotiz nennen die Stunden aus der Leistung statt aus dem Zähler, die Stunden mit zu grobem Zählerwert und die Zähler ohne Statistik

### Geändert

- **Einstellungen am Handy**: Das Band der Abschnitte läuft beim Scrollen mit und markiert den Abschnitt, in dem man gerade ist
- **Ladestandsleiste der Speicher**: eine gleichmäßige Leiste ohne Ringe, nur Reserve und Maximum sind Griffe, schmaler als bisher
- **Akku im Detailfenster**: „Geladen“ steht heller als „Aus dem Akku“, und wenn nur geladen wurde, nennt die Skala unten den größten Wert statt oben „0,0 kWh“
- **Bilanz am Handy**: die Wahl Tag, Monat, Jahr und Gesamt nimmt die volle Breite ein
- **Jetzt am Handy**
  - Keine Wahl der Flussansicht, es zeigt immer den Energiefluss; breitere Bildschirme behalten die gewählte Ansicht
  - V2: Umbrechende Namen der Kennzahlen stehen linksbündig, die Werte auf einer Linie
- **Auto-Karte ohne Überschuss**: statt leerer Balken und einer großen „0,0 kW“ steht dort eine Zeile mit Überschuss und Startschwelle
- **Verbrauchsprognose nach Werktag und Wochenende**: Ein Werktag rechnet mit dem Mittel der letzten 7 Werktage, ein Wochenendtag mit dem der letzten 7 Wochenend- und Feiertage, aus den letzten 4 Wochen. Solange von einer Art weniger als 3 Tage da sind, bleibt es beim Mittel der letzten 7 Tage. Ein Sensor der Integration Workday unter Einstellungen, Haus & Netz, „Feiertage“ lässt auch Feiertage als frei zählen. Die Temperatur-Korrektur vergleicht mit denselben Tagen. Der Hinweis zur Vorschau nennt, wie weit der Verbrauch der letzten 7 Tage neben der Prognose lag, nachgerechnet aus den Tagen davor, und wie weit ohne die Trennung
- **Prognose des Hausakkus**: Sie rechnet mit dem, was die Hausakku-Automatik vorhat: In den geplanten Stunden fürs Netzladen lädt der Akku aus dem Netz, und solange *Für teure Stunden aufheben* ihn hält, gibt er nichts ab; Ladestand, Netzbezug und Kosten der Vorschau folgen dem
- **Reiter Planen neu geordnet**: oben der Satz zu Sonne und Preis mit der wichtigsten Empfehlung darunter (weitere zum Aufklappen), dann „Heute und morgen“, dann die Geräte, zuletzt Hausakku und Balkonspeicher nebeneinander. In „Heute und morgen“ zeigt eine neue Spur, wann der Hausakku aus dem Netz lädt; die Kacheln der Autos entfallen, ihre Spuren führen mit einem Tipp auf den Namen in den Reiter Auto. Geräte bei Überschuss und Wärmepumpe stehen als Abschnitte in der Karte „Geräte“. Die zugeklappte Steuerung des Hausakkus nennt die Energie des geplanten Netzladens
- CSV der Ladungen mit der Spalte `throttled` (1: der Netzbetreiber hat die Ladung gedrosselt)
- **Dialog *Bereit machen***: über den Sonnenbalken je Viertelstunde bis zur Frist liegt jetzt der Strompreis als Linie, mit höchstem und niedrigstem Preis und einer Legende (Sonne, Lauf, Strompreis); bei einem Preis, der sich nicht ändert, bleibt es bei den Balken
- **Vorschau „Heute und morgen“**: Die Beschriftungen der Spuren für Auto und Geräte weichen einander, dem Spurnamen und der Abfahrt aus (erst auf die andere Seite ihres Blocks, dann dahinter); was auf einem schmalen Bildschirm nirgends Platz hat, bleibt weg statt zu überlappen. Die Abfahrtsmarke in der Auto-Spur war durch eine Regel des Reiters Auto unsichtbar und ist wieder da
- **Balkonspeicher**:
  - Solange *Akku auch tagsüber nutzen* aus ist, lädt der Akku mit der ganzen Sonne, bis er voll ist; Platz für die Mittagsspitze hält er nur noch bei eingeschaltetem Schalter frei
  - Platz hält er nur noch frei, wenn das wirklich Sonnenstrom rettet. Bisher schob er das Laden auch an Tagen ohne Spitze auf und gab stattdessen ans Haus ab, selbst bei Einspeisung
  - Tagsüber hat das Laden Vorrang, der Akku gibt erst nach Sonnenuntergang ans Haus ab (oder wenn er voll ist); der Schalter *Akku auch tagsüber nutzen* im Panel stellt das bisherige Verhalten wieder her; welche Entität den Sonnenuntergang meldet, wählt man unter Balkonkraftwerk → Steuerung (Sonnenstand: die Sonnen-Entität oder ein Sensor für die Höhe der Sonne in Grad, leer: `sun.sun`)
- **Netzzähler**: Profil, Anomalien, Grundlast und Prognose-Kalibrierung rechnen mit der Leistung und nehmen den Zähler nur, wo die Leistung fehlt; die Summen rechnen weiter mit dem Zähler. Wer Zähler für das Netz eingetragen hat, sieht dadurch eine andere Grundlast und andere Anomalien
- **Erstes Datum und Lückenmonate**: Beide Netzzähler zählen jetzt mit; der erste Monat kann früher liegen, und weniger Monate gelten als Lücke
- **Akku- und Speicherzähler**: Der Vorschlag aus dem Energie-Dashboard übernimmt sie nur noch als Paar

### Behoben

- **Prognose des Balkonspeichers**: Ist *Akku auch tagsüber nutzen* aus, lädt er in der Vorschau tagsüber aus seinen Modulen und gibt erst nach der Sonne ans Haus ab, wie es die Regelung tut; vorher fiel er schon mittags auf die Reserve, sobald das Haus mehr brauchte als die Sonne brachte
