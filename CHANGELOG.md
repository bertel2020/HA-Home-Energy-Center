# Änderungen

## Unveröffentlicht

### Neu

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

- **Balkonspeicher**: Tagsüber hat das Laden Vorrang, der Akku gibt erst nach Sonnenuntergang ans Haus ab (oder wenn er voll ist); der Schalter *Akku auch tagsüber nutzen* im Panel stellt das bisherige Verhalten wieder her; welche Entität den Sonnenuntergang meldet, wählt man unter Balkonkraftwerk → Steuerung (Sonnenstand: die Sonnen-Entität oder ein Sensor für die Höhe der Sonne in Grad, leer: `sun.sun`)
- **Netzzähler**: Profil, Anomalien, Grundlast und Prognose-Kalibrierung rechnen mit der Leistung und nehmen den Zähler nur, wo die Leistung fehlt; die Summen rechnen weiter mit dem Zähler. Wer Zähler für das Netz eingetragen hat, sieht dadurch eine andere Grundlast und andere Anomalien
- **Erstes Datum und Lückenmonate**: Beide Netzzähler zählen jetzt mit; der erste Monat kann früher liegen, und weniger Monate gelten als Lücke
- **Akku- und Speicherzähler**: Der Vorschlag aus dem Energie-Dashboard übernimmt sie nur noch als Paar
