// Texts of the panel in every supported language. German is the reference; a key missing in
// another language falls back to it. Values are strings or functions of a parameter object.
// Only the panel imports this module and hands `t` to the other parts, so there is one state.
//
// Adding a language: copy the `en` block, translate it and add the code to LANGS.

let lang = "de"; // text language, one of LANGS
let locale = "de"; // number and date formatting, as Home Assistant sends it (e.g. "en-GB")

const num = (v, d = 1) => Number(v).toLocaleString(locale, { maximumFractionDigits: d });
const kw = (w) => (w >= 1000 ? `${num(w / 1000, 1)} kW` : `${Math.round(w)} W`);
const eur = (v) => Number(v).toLocaleString(locale, { style: "currency", currency: "EUR", maximumFractionDigits: Math.abs(v) >= 10 ? 0 : 2, minimumFractionDigits: Math.abs(v) >= 10 ? 0 : 2 });

const de = {
  // ---------- times ----------
  "day.yesterday": "Gestern", "day.today": "Heute", "day.tomorrow": "Morgen",
  "dayl.yesterday": "gestern", "dayl.today": "heute", "dayl.tomorrow": "morgen",
  hour: ({ h }) => `${h} Uhr`,
  "tl.priceAt": ({ x }) => `${x}/kWh`, "tl.spotAt": ({ x }) => `Börse ${x}/kWh`,
  "tl.cheap": ({ day, a, b, x }) => `Am günstigsten ${day} ${a}–${b} Uhr · Ø ${x}`,
  "tl.note.spot": "Die gelbe Linie zeigt den Börsenpreis mit Aufschlag, wie beim Tarifvergleich. Grün sind die drei günstigsten Stunden am Stück. Dein fester Preis bleibt gleich.",
  "tl.note.tariff": "Die gelbe Linie zeigt deinen Strompreis je Stunde. Grün sind die drei günstigsten Stunden am Stück.",
  "tip.f.sun": ({ x }) => `bis ${x} Sonne`, "tip.f.minPv": ({ x }) => `ab ${x} Überschuss`, "tip.f.perYear": ({ x }) => `≈ ${x} im Jahr`,
  hourRange: ({ day, h }) => `${day} ${h}–${h + 1} Uhr`,
  when: ({ day, h }) => `${day} ${h} Uhr`,
  dur: ({ h, m }) => (h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`),

  // ---------- frame ----------
  "tab.overview": "Übersicht", "tab.car": "Auto & Akku", "tab.balance": "Bilanz",
  "nav.label": "Bereiche", settings: "Einstellungen", close: "Schließen", cancel: "Abbrechen", apply: "Übernehmen",
  "live.connecting": "verbinde …", "live.gridOff": "Netz offline", "live.gridOffTitle": "Der Netzzähler liefert gerade keine Werte",
  "live.stamp": ({ t }) => `Stand ${t}`, "live.title": ({ s }) => `Live, ${s}`,
  "mode.off": "Aus", "mode.pv": "Nur Sonne", "mode.minpv": "Min + Sonne", "mode.now": "Sofort",

  // ---------- states without data ----------
  "msg.noconn.title": "Keine Verbindung zum Cockpit",
  "msg.noconn.text": "Ist Energy Cockpit unter Einstellungen › Geräte &amp; Dienste eingerichtet? Ein neuer Versuch läuft automatisch.",
  "msg.noconn.state": "keine Verbindung", "msg.errLabel": "Fehlermeldung",
  "msg.wait.title": "Einen Moment …", "msg.wait.text": "Warte auf die ersten Werte.",
  "msg.reload.title": "Cockpit lädt neu", "msg.reload.text": "Nach einer Änderung der Einstellungen dauert das ein paar Sekunden.", "msg.reload.state": "wird geladen",
  "msg.setup.title": "Noch nicht eingerichtet",
  "msg.setup.admin": "Wähle zuerst deinen Netzzähler. PV, Akku, Auto und Geräte kannst du danach jederzeit ergänzen.",
  "msg.setup.user": "Ein Admin muss das Cockpit zuerst unter Einstellungen einrichten.",
  "msg.setup.state": "nicht eingerichtet", "msg.setup.btn": "Jetzt einrichten",
  "banner.title": "Netzzähler offline.", "banner.est": "Werte aus dem Hauszähler, Herkunft geschätzt.", "banner.none": "Ohne Hauszähler lässt sich der Verbrauch nicht berechnen.",

  // ---------- names ----------
  "n.sun": "Sonne", "n.bat": "Akku", "n.batOut": "Akku entlädt", "n.batIn": "Akku lädt", "n.grid": "Netz", "n.gridEst": "Netz, geschätzt",
  "n.gridIn": "Netzbezug", "n.feedIn": "Einspeisung", "n.car": "Auto", "n.house": "Haus", "n.houseEst": "Haus, geschätzt",
  "n.rest": "Nicht erfasst", "n.restShort": "Rest", "n.more": ({ n }) => `Weitere (${n})`, "n.moreShort": "Weitere", "n.wallbox": "Wallbox",
  "n.otherHouse": "Übriges Haus",
  estimated: "geschätzt", na: "nicht verfügbar", offline: "offline", now: "jetzt", target: "Ziel",

  // ---------- energy flow ----------
  "flow.title": "Energiefluss", "view.label": "Darstellung", "view.tiles": "Kacheln", "view.band": "Stromband", "view.list": "Wer versorgt wen",
  "motion.pause": "Bewegung anhalten", "motion.resume": "Bewegung fortsetzen",
  "legend.label": "Farben und Bedienung", "legend.hint": "Tippe auf eine Kachel oder das Haus, um Details zu sehen.",
  "st.peak": ({ v }) => `Spitze ${v}`, "st.batOf": ({ a, b }) => `${a} von ${b} kWh`, "st.meterOff": "Zähler offline",
  "st.ofHouse": ({ p }) => `${p} % des Hauses`, "st.unplugged": "nicht angesteckt", "st.noMeter": "ohne eigenen Zähler",
  "pill.on": "liefert", "pill.idle": "ruht", "pill.charging": "lädt", "pill.discharging": "entlädt", "pill.rest": "Ruhe",
  "pill.export": "Einspeisung", "pill.import": "Bezug", "pill.none": "kein Austausch",
  "hub.mixUnknown": "Herkunft unbekannt", "hub.mixEst": "Herkunft geschätzt", "hub.own": ({ p }) => `${p} % eigener Strom`, "hub.ownWord": "eigener Strom",
  noValues: "keine Werte",

  // ---------- headline and key figures ----------
  "hl.past.export": ({ x }) => `Selbst versorgt, ${x} eingespeist`,
  "hl.past.import": ({ x, sun }) => `${x} aus dem Netz${sun != null ? `, Sonne deckte ${sun} %` : ""}`,
  "hl.past.self": ({ x }) => `Selbst versorgt mit ${x}`,
  "hl.fc.export": ({ x }) => `Sonne deckt voraussichtlich alles, ${x} Einspeisung`,
  "hl.fc.sun": ({ p }) => `Sonne deckt voraussichtlich ${p} %`,
  "hl.fc.grid": ({ x }) => `Voraussichtlich ${x} aus dem Netz`,
  "hl.na": "Verbrauch gerade nicht berechenbar",
  "hl.est": ({ x }) => `Das Haus braucht rund ${x}`,
  "hl.export": ({ x }) => `Das Haus versorgt sich selbst und speist ${x} ein`,
  "hl.importBat": ({ x, p }) => `${x} aus dem Netz, der Akku deckt ${p} %`,
  "hl.importSun": ({ x, p }) => `${x} aus dem Netz, die Sonne deckt ${p} %`,
  "hl.import": ({ x }) => `Das Haus zieht ${x} aus dem Netz`,
  "hl.self": ({ x }) => `Das Haus versorgt sich selbst mit ${x}`,
  "kpi.houseFc": "Haus, erwartet", "kpi.houseAvg": "Haus, Mittel", "kpi.own": "Eigener Strom", "kpi.gridFc": "Netz, erwartet",
  "kpi.gridIn": "Netzbezug", "kpi.feedEarns": "Einspeisung bringt", "kpi.costNow": "Kostet gerade", "kpi.surplus": "Überschuss",

  // ---------- timeline ----------
  "tl.play": "Verlauf abspielen", "tl.stop": "Verlauf anhalten", "tl.hour": "Stunde im Verlauf", "tl.about": "Über diese Stunde", "tl.back": "Zurück zu jetzt",
  "tl.live": "Jetzt, live", "tl.fc": ", Prognose",
  "tl.note.fc": ({ solar, days }) => `<strong>Prognose.</strong> Sonne aus der Solarprognose des Energie-Dashboards${solar ? "" : " (keine eingerichtet, daher ohne Sonne)"}, Verbrauch als Mittel der letzten ${days} Tage zur gleichen Stunde.`,
  "tl.note.past": "<strong>Rückblick.</strong> Stundenmittel aus der Langzeitstatistik. Wechsel innerhalb einer Stunde gleichen sich darin aus.",
  "tl.note.all": "<strong>Zeitleiste.</strong> Gestern, heute und morgen als Stundenbalken nach Herkunft. Ziehe oder tippe, um eine Stunde anzusehen; ▶ spielt den Tag ab.",

  // ---------- tips ----------
  tips: "Empfehlungen",
  "tip.window.t": ({ day, start, end }) => `${day} zwischen ${start} und ${end} Uhr waschen, trocknen, spülen`,
  "tip.window.x": ({ peak_w }) => `Dann bleibt laut Prognose am meisten Sonne übrig, bis zu ${kw(peak_w)}. Große Geräte laufen so mit eigenem Strom.`,
  "tip.no_window.t": "Heute und morgen kommt kaum Sonnenüberschuss",
  "tip.no_window.x": "Große Geräte laufen also ohnehin mit Netzstrom. Die Uhrzeit spielt beim festen Preis keine Rolle.",
  "tip.km": ({ soc, km }) => ` ${Math.round(soc)} % reichen für etwa ${num(km, 0)} km.`,
  "tip.ev_wait.t": ({ when }) => `Mit dem Laden bis ${when} warten`,
  "tip.ev_wait.x": ({ need_kwh, cost_eur, km }) => `Dann reicht der Sonnenüberschuss für die fehlenden ${num(need_kwh)} kWh, das spart etwa ${eur(cost_eur)} Netzstrom.${km}`,
  "tip.ev_no_sun.t": "Das Auto nicht auf Sonne warten lassen",
  "tip.ev_no_sun.x": ({ min_pv_kw, km }) => `Für Sonnenladen braucht die Wallbox mindestens ${num(min_pv_kw)} kW Überschuss, der ist weder heute noch morgen zu erwarten.${km}`,
  "tip.bat_empty.t": ({ hour }) => `Der Akku ist gegen ${hour} Uhr leer`,
  "tip.bat_empty.x": "Danach kommt der Strom wieder aus dem Netz. Wer abends kochen oder waschen will, macht das besser vorher.",
  "tip.bat_low.t": ({ peak }) => `Der Akku wird heute nur etwa ${peak} % voll`,
  "tip.bat_low.x": "Die Sonne reicht nicht für mehr. Er entlastet vor allem den frühen Abend.",
  "tip.dynamic.t": ({ cheaper, eur: v }) => (cheaper ? `Mit dynamischem Tarif hättest du diesen Monat etwa ${eur(v)} gespart` : `Dein fester Preis war diesen Monat etwa ${eur(v)} günstiger als ein dynamischer Tarif`),
  "tip.dynamic.x": ({ import_kwh, hours }) => `Gerechnet mit deinem Netzbezug von ${num(import_kwh)} kWh in ${hours} Stunden mit Börsenpreis, plus Aufschlag für Netzentgelte und Steuern.`,
  "tip.base_load.t": ({ w }) => `Nachts läuft eine Grundlast von etwa ${w} W`,
  "tip.base_load.x": ({ year_eur }) => `So viel braucht das Haus, auch wenn alle schlafen${year_eur != null ? `, das sind im Jahr etwa ${eur(year_eur)}` : ""}. Messsteckdosen zeigen, wo sie herkommt.`,
  "tip.unmetered.t": ({ share }) => `${share} % des Verbrauchs von gestern hat keinen eigenen Zähler`,
  "tip.unmetered.x": "Mit Zählern an den großen Verbrauchern zeigt der Plan genauer, wohin der Strom geht.",

  // ---------- detail sheet ----------
  "sh.estHouse": "geschätzt aus dem Hauszähler", "sh.useNow": "Verbrauch gerade", "sh.origin": "Herkunft", "sh.originUnknown": "Herkunft unbekannt.",
  "sh.today": "Heute", "sh.autarkyToday": "Autarkie heute", "sh.gridCosts": "Netz kostet",
  "sh.batCharging": "lädt gerade", "sh.batDischarging": "gibt gerade ab", "sh.batIdle": "in Ruhe",
  "sh.stored": "Gespeichert", "sh.lasts": "Reicht noch", "sh.todayUpTo": "Heute bis", "sh.chargesFrom": "Lädt aus", "sh.socToday": "Ladestand heute", "bat.measured": "Gemessen", "bat.forecast": "Prognose", "bat.curveAria": "Ladestand des Akkus, 24 Stunden zurück und voraus",
  "sh.batOutlook": "Akku-Prognose", "sh.feedFrom": "Einspeisung aus", "sh.price": "Strompreis", "sh.feedRate": "Vergütung",
  "sh.importToday": "Bezug heute", "sh.exportToday": "Einspeisung heute", "sh.gridChart": "(über Null Bezug, darunter Einspeisung)",
  "sh.pvOn": "liefert gerade", "sh.pvIdle": "ruht", "sh.peakToday": "Spitze heute", "sh.soFar": "Bisher heute", "sh.fcToday": "Prognose heute",
  "sh.sunGoes": "Die Sonne geht gerade an", "sh.nothing": "zieht gerade nichts", "sh.comesFrom": "Strom kommt von",
  "sh.soc": "Ladestand", "sh.target": "Ladeziel", "sh.mode": "Lademodus", "sh.contains": "Enthalten",
  "sh.restExplain": "Alles, was das Haus verbraucht und kein Gerät mit eigenem Zähler erklärt.",
  "sh.plan": "Ladeplan", "sh.history": "Verlauf in Home Assistant",
  "sh.batAria": ({ p }) => `Akku ${p}`, reserve: ({ p }) => `Reserve ${p}`,

  // ---------- car and battery ----------
  "car.none": "Kein Auto und kein Akku eingerichtet",
  "car.state.charging": "lädt", "car.state.plugged": "eingesteckt", "car.state.unplugged": "nicht eingesteckt",
  "car.missing": "Für Ladelinie und Ladeplan fehlen Ladestand oder Akkugröße.", "car.add": "Ergänzen",
  "car.aria": ({ soc, km, target }) => `Ladestand ${soc}${km ? `, etwa ${km}` : ""}. Ladeziel ${target}.`,
  "car.reached": "erreicht", "car.missingKwh": "Fehlt", "car.duration": "Dauer", "car.at": ({ kw: v }) => `mit ${v} kW`,
  "car.costGrid": "Kosten aus dem Netz", "car.sunTomorrow": "Sonne bis morgen",
  "car.covers": ({ when }) => `reicht, ab ${when}`, "car.notEnough": ({ when }) => `ab ${when}, reicht nicht`,
  "car.sunNow": ({ x }) => `Gerade ${x} Sonnenstrom übrig, genug fürs Auto.`,
  "car.plugIn": "Einstecken", "car.waiting": "Die Wallbox wartet.",
  "car.solarCan": ({ when }) => `Die Sonne könnte das ab ${when} schaffen.`,
  "car.solarSome": ({ when }) => `Ab ${when} gibt es etwas Überschuss, für das ganze Ziel reicht er nicht.`,
  "car.solarNone": "Auf Sonnenstrom zu warten lohnt sich heute und morgen nicht.",
  "car.chargeAt": ({ kw: v, dur }) => `Mit ${v} kW laden, etwa ${dur}`,
  "car.reachedAt": ({ p, km }) => `${p} erreicht${km ? `, etwa ${km}` : ""}`,
  "car.calc": ({ kwh }) => `Gerechnet mit ${kwh} kWh Akku, ohne Ladeverluste.`,
  "car.adminOnly": "Ändern können nur Admins.",
  "car.modeQ": ({ m }) => `Lademodus „${m}“?`, "car.modeText": ({ car, from, to }) => `Stellt ${car} von „${from}“ auf „${to}“ um.`,
  "car.targetQ": ({ v }) => `Ladeziel ${v} %?`, "car.targetWas": ({ v }) => `Bisher ${v} %.`,
  "car.applied": "Übernommen.", "car.failed": ({ e }) => `Hat nicht geklappt: ${e}`,
  "bat.charging": ({ x }) => `lädt · ${x}`, "bat.discharging": ({ x }) => `entlädt · ${x}`,
  "bat.capHint": "Mit der nutzbaren Kapazität (Einstellungen › Sonne &amp; Akku) rechnet das Cockpit auch den Füllstand voraus.", "bat.capHintLabel": "Hinweis zur Prognose",
  "bat.aria": ({ soc, goal, res }) => `Akku ${soc}${goal ? `, heute voraussichtlich bis ${goal}` : ""}. Reserve ${res}.`,
  "bat.today": "heute", "bat.of": ({ x }) => `von ${x}`, "bat.reserveAt": "Reserve erreicht", "bat.sunset": "Bei Sonnenuntergang",

  // ---------- balance ----------
  "day.title": "Tagesbilanz", "day.label": "Tag", "day.about": "Über die Tagesbilanz", "day.sunFc": "Sonne, Prognose", "day.none": "Für diesen Tag gibt es keine Werte.",
  "day.fc": ({ x }) => `Prognose ${x}`, autarky: "Autarkie",
  "day.missing": ({ n }) => `${n} ohne Statistik`,
  "day.note": ({ upTo }) => `Aus Stundenmitteln der Langzeitstatistik${upTo ? `, heute bis ${upTo}` : ""}.`,
  "day.noteMissing": ({ list }) => `<strong>Ohne Statistik:</strong> ${list}. Solche Sensoren brauchen eine state_class, damit Home Assistant Stundenwerte speichert.`,
  "bal.title": "Monat und Jahr", "bal.computing": "Wird berechnet …", "bal.period": "Zeitraum", "bal.how": "Wie die Bilanz rechnet",
  "bal.head": ({ month, x }) => `Im ${month} hat die Sonne bisher ${x} gespart`,
  "bal.savings": "Ersparnis", "bal.pv": "Sonne erzeugt", "bal.selfUsed": ({ p }) => `${p} selbst genutzt`, "bal.ev": "Auto geladen",
  "bal.dyn": "Dynamischer Tarif", "bal.dynCheaper": "wäre günstiger gewesen", "bal.dynDearer": "wäre teurer gewesen",
  "bal.note": "Aus Stundenmitteln der Langzeitstatistik. <strong>Ersparnis:</strong> was derselbe Verbrauch komplett aus dem Netz gekostet hätte, abzüglich Netzbezug und plus Einspeisevergütung. Ladekosten fürs Auto zählen nur den Anteil aus dem Netz.",
  "bal.noteDyn": " <strong>Dynamischer Tarif:</strong> derselbe Netzbezug zum Börsenpreis plus Aufschlag, verglichen mit dem festen Preis.",

  // ---------- who powers what, band ----------
  "who.consumers": "Verbraucher nach Herkunft", "who.none": "Gerade zieht kein erfasster Verbraucher Strom.",
  "who.idle": ({ list }) => `Ohne Leistung: ${list}`, "who.sources": "Wohin die Quellen liefern",
  "band.nothing": "Gerade fließt kein Strom, den das Cockpit zuordnen kann.",
  "band.flow": ({ a, b, v }) => `${a} nach ${b} ${v}`, "band.aria": ({ list }) => `Stromband: ${list}`,

  // ---------- settings ----------
  "set.adminOnly": "Die Einstellungen können nur Admins ändern.",
  "set.loadFail": ({ e }) => `Die Einstellungen ließen sich nicht laden: ${e}`,
  "set.loading": "Lade Einstellungen …",
  "set.intro": "Ordne hier deine Zähler und Sensoren den Rollen zu. Nach dem Speichern lädt das Cockpit kurz neu. Beim Speichern prüft Home Assistant Einheit und Existenz jeder Entität.",
  "set.introLabel": "Über die Einstellungen",
  "set.unsaved": "Ungespeicherte Änderungen", "set.saving": "Speichere …", "set.discard": "Verwerfen", "set.save": "Speichern",
  "set.more": "Weitere Optionen", "set.help": ({ l }) => `Hilfe: ${l}`, "set.on": "An", "set.off": "Aus",
  "set.remove": ({ n }) => `${n} entfernen`, "set.add": "Hinzufügen", "set.choose": "Auswählen …", "set.clear": ({ l }) => `${l} leeren`,
  "set.gone": "fehlt", "set.search": "Suchen …", "set.searchL": ({ l }) => `${l} suchen`,
  "set.noMatch": ({ q }) => `Keine passende Entität${q ? ` für „${q}“` : ""}.`,
  "set.saved": "Gespeichert. Das Cockpit lädt neu.", "set.noChange": "Keine Änderung.",
  "set.notSaved": ({ list }) => `Nicht gespeichert: ${list}`, "set.check": "Bitte die markierten Felder prüfen.",
  "set.saveFail": ({ e }) => `Speichern fehlgeschlagen: ${e}`,
  "set.sum.ok": "eingerichtet", "set.sum.noGrid": "Netzzähler fehlt", "set.sum.optional": "optional",
  "set.sum.pv": ({ n }) => `${n} PV`, "set.sum.bat": "Akku", "set.sum.devices": ({ n }) => `${n} Geräte`, "set.sum.priceSensor": "Preis-Sensor",
  "set.sec.grid": "Netz", "set.sec.sources": "Sonne & Akku", "set.sec.car": "Auto & Wallbox", "set.sec.loads": "Verbraucher", "set.sec.tariff": "Tarif",
  "set.f.grid_power": "Netzzähler", "set.h.grid_power": "Misst, was zwischen Haus und Netz fließt. Positiv bei Bezug aus dem Netz.",
  "set.f.grid_invert": "Einspeisung zählt positiv", "set.h.grid_invert": "Einschalten, wenn dein Zähler Einspeisung als positiven Wert meldet.",
  "set.f.house_power": "Hauszähler", "set.h.house_power": "Ein zweiter Zähler für das ganze Haus. Springt ein, wenn der Netzzähler ausfällt, und dient zur Plausibilitätsprüfung.",
  "set.f.stale_minutes": "Netzzähler offline nach", "set.h.stale_minutes": "Nur sinnvoll, wenn der Zähler regelmäßig meldet, auch bei gleichem Wert. <strong>0</strong> schaltet die Prüfung aus.",
  "set.f.pv_power": "PV-Anlagen", "set.h.pv_power": "Ein Sensor pro Wechselrichter oder Balkonkraftwerk.",
  "set.f.battery_power": "Hausakku", "set.h.battery_power": "Leistung des Akkus. Positiv, solange er das Haus versorgt.",
  "set.f.battery_soc": "Ladestand",
  "set.f.battery_capacity": "Nutzbare Kapazität", "set.h.battery_capacity": "Nötig für den Füllstand in der Prognose.",
  "set.f.battery_reserve": "Reserve", "set.h.battery_reserve": "Unter diesen Füllstand wird der Akku nicht entladen, auch nicht in der Prognose.",
  "set.f.battery_invert": "Laden zählt positiv", "set.h.battery_invert": "Einschalten, wenn dein Akku Laden als positiven Wert meldet.",
  "set.f.ev_power": "Wallbox-Leistung", "set.f.ev_soc": "Ladestand des Autos", "set.f.ev_capacity": "Akkugröße", "set.f.ev_connected": "Eingesteckt",
  "set.f.ev_mode_entity": "Lademodus", "set.h.ev_mode_entity": "Eine Auswahl-Entität, zum Beispiel der evcc-Modus. Admins können ihn dann im Panel umschalten.",
  "set.f.ev_target_entity": "Ladeziel aus Entität", "set.h.ev_target_entity": "Zum Beispiel das Limit von evcc. Hat Vorrang vor dem festen Ladeziel.",
  "set.f.ev_target": "Festes Ladeziel", "set.f.ev_max_kw": "Maximale Ladeleistung",
  "set.f.ev_min_pv_kw": "Mindestüberschuss", "set.h.ev_min_pv_kw": "Die meisten Wallboxen brauchen mindestens 6 A auf einer Phase, also etwa 1,4 kW.",
  "set.f.ev_consumption": "Verbrauch", "set.h.ev_consumption": "Für die Reichweite in km.",
  "set.f.consumers": "Geräte mit eigenem Zähler", "set.h.consumers": "Jedes Gerät bekommt eine eigene Kachel. Was übrig bleibt, erscheint als „Nicht erfasst“.",
  "set.f.price_entity": "Preis-Sensor", "set.h.price_entity": "Ein Sensor in ct/kWh, EUR/kWh oder EUR/MWh. Ersetzt den festen Preis.",
  "set.f.price": "Fester Strompreis", "set.f.feed_in": "Einspeisevergütung",
  "set.f.dynamic_price_entity": "Börsenpreis zum Vergleich", "set.h.dynamic_price_entity": "Zum Beispiel ein EPEX-Spot-Sensor. Dann zeigt die Bilanz, was ein dynamischer Tarif gekostet hätte.",
  "set.f.dynamic_surcharge": "Aufschlag auf den Börsenpreis", "set.h.dynamic_surcharge": "Netzentgelte, Steuern und Marge pro kWh zusätzlich zum Börsenpreis.",
  "set.err.entity_not_found": "Diese Entität gibt es nicht (mehr).",
  "set.err.invalid_unit": "Braucht die Einheit W, kW oder MW.",
  "set.err.invalid_price_unit": "Braucht eine Preiseinheit wie ct/kWh, EUR/kWh oder EUR/MWh.",
  "set.err.same_as_grid": "Wähle einen anderen Zähler als den Netzzähler.",
  "set.err.required": "Bitte auswählen.",
  "set.err.invalid": "Wert liegt außerhalb des erlaubten Bereichs.",
  "flow.full": "Vollbild", "flow.fullExit": "Vollbild beenden", "day.csv": "Stundenwerte als CSV",
  "set.sug.title": "Im Energie-Dashboard gefunden", "set.sug.apply": "Übernehmen", "set.sug.hide": "Ausblenden",
  "set.sug.done": ({ n }) => `${n} ${n === 1 ? "Feld" : "Felder"} übernommen. Bitte prüfen und speichern.`,
  "set.err.duplicate": "Dieser Sensor ist schon in einer anderen Rolle eingetragen.",
  "chart.own": ({ p }) => `${p} % eigener Strom`, "chart.exp": ({ x }) => `${x} eingespeist`, "chart.aria": "Energie nach Herkunft",
  "today.aria": ({ own }) => `Heute ${own} eigener Strom, zur Bilanz`, "today.upTo": ({ x }) => `bis ${x}`, "today.own": "eigener Strom",
  "bal.vs": ({ d, m }) => `${d} Pp. ggü. ${m}`, "bal.more": "Weitere Werte",
};

const en = {
  "day.yesterday": "Yesterday", "day.today": "Today", "day.tomorrow": "Tomorrow",
  "dayl.yesterday": "yesterday", "dayl.today": "today", "dayl.tomorrow": "tomorrow",
  hour: ({ h }) => `${h}:00`,
  "tl.priceAt": ({ x }) => `${x}/kWh`, "tl.spotAt": ({ x }) => `spot ${x}/kWh`,
  "tl.cheap": ({ day, a, b, x }) => `Cheapest ${day} ${a}:00–${b}:00 · avg ${x}`,
  "tl.note.spot": "The yellow line is the spot price plus surcharge, as in the tariff comparison. Green marks the three cheapest hours in a row. Your fixed price stays the same.",
  "tl.note.tariff": "The yellow line is your electricity price per hour. Green marks the three cheapest hours in a row.",
  "tip.f.sun": ({ x }) => `up to ${x} solar`, "tip.f.minPv": ({ x }) => `needs ${x} surplus`, "tip.f.perYear": ({ x }) => `≈ ${x} a year`,
  hourRange: ({ day, h }) => `${day} ${h}:00–${h + 1}:00`,
  when: ({ day, h }) => `${day} at ${h}:00`,
  dur: ({ h, m }) => (h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`),

  "tab.overview": "Overview", "tab.car": "Car & battery", "tab.balance": "Balance",
  "nav.label": "Sections", settings: "Settings", close: "Close", cancel: "Cancel", apply: "Apply",
  "live.connecting": "connecting …", "live.gridOff": "Grid offline", "live.gridOffTitle": "The grid meter is not reporting values",
  "live.stamp": ({ t }) => `As of ${t}`, "live.title": ({ s }) => `Live, ${s}`,
  "mode.off": "Off", "mode.pv": "Solar only", "mode.minpv": "Min + solar", "mode.now": "Now",

  "msg.noconn.title": "No connection to the cockpit",
  "msg.noconn.text": "Is Energy Cockpit set up under Settings › Devices &amp; services? It retries automatically.",
  "msg.noconn.state": "no connection", "msg.errLabel": "Error message",
  "msg.wait.title": "One moment …", "msg.wait.text": "Waiting for the first values.",
  "msg.reload.title": "Cockpit is reloading", "msg.reload.text": "After a settings change this takes a few seconds.", "msg.reload.state": "loading",
  "msg.setup.title": "Not set up yet",
  "msg.setup.admin": "Pick your grid meter first. Solar, battery, car and devices can be added any time.",
  "msg.setup.user": "An admin needs to set up the cockpit in its settings first.",
  "msg.setup.state": "not set up", "msg.setup.btn": "Set up now",
  "banner.title": "Grid meter offline.", "banner.est": "Values from the home meter, sources estimated.", "banner.none": "Without a home meter, consumption can't be calculated.",

  "n.sun": "Solar", "n.bat": "Battery", "n.batOut": "Battery discharging", "n.batIn": "Battery charging", "n.grid": "Grid", "n.gridEst": "Grid, estimated",
  "n.gridIn": "Grid import", "n.feedIn": "Feed-in", "n.car": "Car", "n.house": "Home", "n.houseEst": "Home, estimated",
  "n.rest": "Unmetered", "n.restShort": "Rest", "n.more": ({ n }) => `More (${n})`, "n.moreShort": "More", "n.wallbox": "Wallbox",
  "n.otherHouse": "Rest of home",
  estimated: "estimated", na: "unavailable", offline: "offline", now: "now", target: "target",

  "flow.title": "Energy flow", "view.label": "View", "view.tiles": "Tiles", "view.band": "Power band", "view.list": "Who powers what",
  "motion.pause": "Pause motion", "motion.resume": "Resume motion",
  "legend.label": "Colours and controls", "legend.hint": "Tap a tile or the home for details.",
  "st.peak": ({ v }) => `Peak ${v}`, "st.batOf": ({ a, b }) => `${a} of ${b} kWh`, "st.meterOff": "Meter offline",
  "st.ofHouse": ({ p }) => `${p} % of the home`, "st.unplugged": "not plugged in", "st.noMeter": "no meter of its own",
  "pill.on": "producing", "pill.idle": "idle", "pill.charging": "charging", "pill.discharging": "discharging", "pill.rest": "idle",
  "pill.export": "Exporting", "pill.import": "Importing", "pill.none": "no exchange",
  "hub.mixUnknown": "Source unknown", "hub.mixEst": "Sources estimated", "hub.own": ({ p }) => `${p} % own power`, "hub.ownWord": "own power",
  noValues: "no values",

  "hl.past.export": ({ x }) => `Self-powered, ${x} fed in`,
  "hl.past.import": ({ x, sun }) => `${x} from the grid${sun != null ? `, solar covered ${sun} %` : ""}`,
  "hl.past.self": ({ x }) => `Self-powered with ${x}`,
  "hl.fc.export": ({ x }) => `Solar should cover everything, ${x} feed-in`,
  "hl.fc.sun": ({ p }) => `Solar should cover ${p} %`,
  "hl.fc.grid": ({ x }) => `About ${x} expected from the grid`,
  "hl.na": "Consumption can't be calculated right now",
  "hl.est": ({ x }) => `The home uses about ${x}`,
  "hl.export": ({ x }) => `The home powers itself and feeds in ${x}`,
  "hl.importBat": ({ x, p }) => `${x} from the grid, the battery covers ${p} %`,
  "hl.importSun": ({ x, p }) => `${x} from the grid, solar covers ${p} %`,
  "hl.import": ({ x }) => `The home draws ${x} from the grid`,
  "hl.self": ({ x }) => `The home powers itself with ${x}`,
  "kpi.houseFc": "Home, expected", "kpi.houseAvg": "Home, average", "kpi.own": "Own power", "kpi.gridFc": "Grid, expected",
  "kpi.gridIn": "Grid import", "kpi.feedEarns": "Feed-in earns", "kpi.costNow": "Costs now", "kpi.surplus": "Surplus",

  "tl.play": "Play history", "tl.stop": "Pause history", "tl.hour": "Hour in history", "tl.about": "About this hour", "tl.back": "Back to now",
  "tl.live": "Now, live", "tl.fc": ", forecast",
  "tl.note.fc": ({ solar, days }) => `<strong>Forecast.</strong> Solar from the Energy dashboard's solar forecast${solar ? "" : " (none set up, so without solar)"}, consumption as the average of the last ${days} days at the same hour.`,
  "tl.note.past": "<strong>Look back.</strong> Hourly means from long-term statistics. Changes within an hour even out.",
  "tl.note.all": "<strong>Timeline.</strong> Yesterday, today and tomorrow as hourly bars by source. Drag or tap to look at an hour; ▶ plays the day.",

  tips: "Tips",
  "tip.window.t": ({ day, start, end }) => `${day} between ${start}:00 and ${end}:00: run the washer, dryer and dishwasher`,
  "tip.window.x": ({ peak_w }) => `That's when the forecast shows the most spare solar, up to ${kw(peak_w)}. Big appliances then run on your own power.`,
  "tip.no_window.t": "Hardly any spare solar today or tomorrow",
  "tip.no_window.x": "Big appliances will run on grid power anyway. With a fixed price, the time of day doesn't matter.",
  "tip.km": ({ soc, km }) => ` ${Math.round(soc)} % is good for about ${num(km, 0)} km.`,
  "tip.ev_wait.t": ({ when }) => `Wait until ${when} to charge`,
  "tip.ev_wait.x": ({ need_kwh, cost_eur, km }) => `Then spare solar covers the missing ${num(need_kwh)} kWh, saving about ${eur(cost_eur)} of grid power.${km}`,
  "tip.ev_no_sun.t": "Don't wait for the sun to charge the car",
  "tip.ev_no_sun.x": ({ min_pv_kw, km }) => `Solar charging needs at least ${num(min_pv_kw)} kW of surplus, and none is expected today or tomorrow.${km}`,
  "tip.bat_empty.t": ({ hour }) => `The battery runs empty around ${hour}:00`,
  "tip.bat_empty.x": "After that, power comes from the grid again. Cooking or washing in the evening is better done before then.",
  "tip.bat_low.t": ({ peak }) => `The battery will only reach about ${peak} % today`,
  "tip.bat_low.x": "There isn't enough sun for more. It mainly helps in the early evening.",
  "tip.dynamic.t": ({ cheaper, eur: v }) => (cheaper ? `A dynamic tariff would have saved you about ${eur(v)} this month` : `Your fixed price was about ${eur(v)} cheaper than a dynamic tariff this month`),
  "tip.dynamic.x": ({ import_kwh, hours }) => `Based on your grid import of ${num(import_kwh)} kWh over ${hours} hours at spot prices, plus a surcharge for grid fees and taxes.`,
  "tip.base_load.t": ({ w }) => `About ${w} W of base load runs at night`,
  "tip.base_load.x": ({ year_eur }) => `That's what the home uses while everyone sleeps${year_eur != null ? `, about ${eur(year_eur)} a year` : ""}. Smart plugs show where it comes from.`,
  "tip.unmetered.t": ({ share }) => `${share} % of yesterday's consumption has no meter of its own`,
  "tip.unmetered.x": "With meters on the big consumers, the cockpit shows more precisely where the power goes.",

  "sh.estHouse": "estimated from the home meter", "sh.useNow": "current consumption", "sh.origin": "Sources", "sh.originUnknown": "Source unknown.",
  "sh.today": "Today", "sh.autarkyToday": "Self-sufficiency today", "sh.gridCosts": "Grid costs",
  "sh.batCharging": "charging now", "sh.batDischarging": "discharging now", "sh.batIdle": "idle",
  "sh.stored": "Stored", "sh.lasts": "Lasts", "sh.todayUpTo": "Today up to", "sh.chargesFrom": "Charging from", "sh.socToday": "Charge level today", "bat.measured": "Measured", "bat.forecast": "Forecast", "bat.curveAria": "Battery charge level, 24 hours back and ahead",
  "sh.batOutlook": "Battery outlook", "sh.feedFrom": "Feed-in from", "sh.price": "Power price", "sh.feedRate": "Feed-in rate",
  "sh.importToday": "Imported today", "sh.exportToday": "Fed in today", "sh.gridChart": "(above zero import, below feed-in)",
  "sh.pvOn": "producing now", "sh.pvIdle": "idle", "sh.peakToday": "Peak today", "sh.soFar": "So far today", "sh.fcToday": "Forecast today",
  "sh.sunGoes": "Where solar goes right now", "sh.nothing": "drawing nothing", "sh.comesFrom": "Power comes from",
  "sh.soc": "Charge level", "sh.target": "Charge target", "sh.mode": "Charging mode", "sh.contains": "Included",
  "sh.restExplain": "Everything the home uses that no device with its own meter accounts for.",
  "sh.plan": "Charging plan", "sh.history": "History in Home Assistant",
  "sh.batAria": ({ p }) => `Battery ${p}`, reserve: ({ p }) => `Reserve ${p}`,

  "car.none": "No car or battery set up",
  "car.state.charging": "charging", "car.state.plugged": "plugged in", "car.state.unplugged": "not plugged in",
  "car.missing": "Charge level or battery size is missing for the charge line and plan.", "car.add": "Add",
  "car.aria": ({ soc, km, target }) => `Charge level ${soc}${km ? `, about ${km}` : ""}. Charge target ${target}.`,
  "car.reached": "reached", "car.missingKwh": "Missing", "car.duration": "Duration", "car.at": ({ kw: v }) => `at ${v} kW`,
  "car.costGrid": "Cost from the grid", "car.sunTomorrow": "Solar until tomorrow",
  "car.covers": ({ when }) => `enough, from ${when}`, "car.notEnough": ({ when }) => `from ${when}, not enough`,
  "car.sunNow": ({ x }) => `${x} of spare solar right now, enough for the car.`,
  "car.plugIn": "Plug in", "car.waiting": "The wallbox is waiting.",
  "car.solarCan": ({ when }) => `Solar could manage this from ${when}.`,
  "car.solarSome": ({ when }) => `From ${when} there is some surplus, but not enough for the full target.`,
  "car.solarNone": "Waiting for solar isn't worth it today or tomorrow.",
  "car.chargeAt": ({ kw: v, dur }) => `Charge at ${v} kW, about ${dur}`,
  "car.reachedAt": ({ p, km }) => `${p} reached${km ? `, about ${km}` : ""}`,
  "car.calc": ({ kwh }) => `Based on a ${kwh} kWh battery, without charging losses.`,
  "car.adminOnly": "Only admins can change this.",
  "car.modeQ": ({ m }) => `Charging mode “${m}”?`, "car.modeText": ({ car, from, to }) => `Switches ${car} from “${from}” to “${to}”.`,
  "car.targetQ": ({ v }) => `Charge target ${v} %?`, "car.targetWas": ({ v }) => `Currently ${v} %.`,
  "car.applied": "Applied.", "car.failed": ({ e }) => `That didn't work: ${e}`,
  "bat.charging": ({ x }) => `charging · ${x}`, "bat.discharging": ({ x }) => `discharging · ${x}`,
  "bat.capHint": "With the usable capacity (Settings › Solar &amp; battery), the cockpit also forecasts the charge level.", "bat.capHintLabel": "About the forecast",
  "bat.aria": ({ soc, goal, res }) => `Battery ${soc}${goal ? `, expected to reach ${goal} today` : ""}. Reserve ${res}.`,
  "bat.today": "today", "bat.of": ({ x }) => `of ${x}`, "bat.reserveAt": "Reserve reached", "bat.sunset": "At sunset",

  "day.title": "Daily balance", "day.label": "Day", "day.about": "About the daily balance", "day.sunFc": "Solar, forecast", "day.none": "No values for this day.",
  "day.fc": ({ x }) => `Forecast ${x}`, autarky: "Self-sufficiency",
  "day.missing": ({ n }) => `${n} without statistics`,
  "day.note": ({ upTo }) => `From hourly means of the long-term statistics${upTo ? `, today up to ${upTo}` : ""}.`,
  "day.noteMissing": ({ list }) => `<strong>No statistics:</strong> ${list}. Such sensors need a state_class so Home Assistant stores hourly values.`,
  "bal.title": "Month and year", "bal.computing": "Calculating …", "bal.period": "Period", "bal.how": "How the balance is calculated",
  "bal.head": ({ month, x }) => `Solar has saved ${x} so far in ${month}`,
  "bal.savings": "Savings", "bal.pv": "Solar produced", "bal.selfUsed": ({ p }) => `${p} used yourself`, "bal.ev": "Car charged",
  "bal.dyn": "Dynamic tariff", "bal.dynCheaper": "would have been cheaper", "bal.dynDearer": "would have been more expensive",
  "bal.note": "From hourly means of the long-term statistics. <strong>Savings:</strong> what the same consumption would have cost entirely from the grid, minus grid import, plus feed-in pay. Car charging costs count only the share from the grid.",
  "bal.noteDyn": " <strong>Dynamic tariff:</strong> the same grid import at spot price plus surcharge, compared with the fixed price.",

  "who.consumers": "Consumers by source", "who.none": "No metered consumer is drawing power right now.",
  "who.idle": ({ list }) => `Not drawing: ${list}`, "who.sources": "Where the sources deliver",
  "band.nothing": "No power is flowing that the cockpit can attribute right now.",
  "band.flow": ({ a, b, v }) => `${a} to ${b} ${v}`, "band.aria": ({ list }) => `Power band: ${list}`,

  "set.adminOnly": "Only admins can change the settings.",
  "set.loadFail": ({ e }) => `Couldn't load the settings: ${e}`,
  "set.loading": "Loading settings …",
  "set.intro": "Assign your meters and sensors to their roles here. After saving, the cockpit reloads briefly. On saving, Home Assistant checks the unit and existence of every entity.",
  "set.introLabel": "About the settings",
  "set.unsaved": "Unsaved changes", "set.saving": "Saving …", "set.discard": "Discard", "set.save": "Save",
  "set.more": "More options", "set.help": ({ l }) => `Help: ${l}`, "set.on": "On", "set.off": "Off",
  "set.remove": ({ n }) => `Remove ${n}`, "set.add": "Add", "set.choose": "Select …", "set.clear": ({ l }) => `Clear ${l}`,
  "set.gone": "missing", "set.search": "Search …", "set.searchL": ({ l }) => `Search ${l}`,
  "set.noMatch": ({ q }) => `No matching entity${q ? ` for “${q}”` : ""}.`,
  "set.saved": "Saved. The cockpit is reloading.", "set.noChange": "No changes.",
  "set.notSaved": ({ list }) => `Not saved: ${list}`, "set.check": "Please check the marked fields.",
  "set.saveFail": ({ e }) => `Saving failed: ${e}`,
  "set.sum.ok": "set up", "set.sum.noGrid": "grid meter missing", "set.sum.optional": "optional",
  "set.sum.pv": ({ n }) => `${n} PV`, "set.sum.bat": "battery", "set.sum.devices": ({ n }) => `${n} devices`, "set.sum.priceSensor": "price sensor",
  "set.sec.grid": "Grid", "set.sec.sources": "Solar & battery", "set.sec.car": "Car & wallbox", "set.sec.loads": "Consumers", "set.sec.tariff": "Tariff",
  "set.f.grid_power": "Grid meter", "set.h.grid_power": "Measures what flows between the home and the grid. Positive when importing.",
  "set.f.grid_invert": "Feed-in counts as positive", "set.h.grid_invert": "Turn on if your meter reports feed-in as a positive value.",
  "set.f.house_power": "Home meter", "set.h.house_power": "A second meter for the whole home. Steps in when the grid meter fails and serves as a plausibility check.",
  "set.f.stale_minutes": "Grid meter offline after", "set.h.stale_minutes": "Only useful if the meter reports regularly, even when the value stays the same. <strong>0</strong> turns the check off.",
  "set.f.pv_power": "Solar systems", "set.h.pv_power": "One sensor per inverter or balcony solar unit.",
  "set.f.battery_power": "Home battery", "set.h.battery_power": "Battery power. Positive while it powers the home.",
  "set.f.battery_soc": "Charge level",
  "set.f.battery_capacity": "Usable capacity", "set.h.battery_capacity": "Needed for the charge level in the forecast.",
  "set.f.battery_reserve": "Reserve", "set.h.battery_reserve": "The battery is not discharged below this level, in the forecast either.",
  "set.f.battery_invert": "Charging counts as positive", "set.h.battery_invert": "Turn on if your battery reports charging as a positive value.",
  "set.f.ev_power": "Wallbox power", "set.f.ev_soc": "Car charge level", "set.f.ev_capacity": "Battery size", "set.f.ev_connected": "Plugged in",
  "set.f.ev_mode_entity": "Charging mode", "set.h.ev_mode_entity": "A select entity, for example the evcc mode. Admins can then switch it in the panel.",
  "set.f.ev_target_entity": "Charge target from entity", "set.h.ev_target_entity": "For example the evcc limit. Takes priority over the fixed charge target.",
  "set.f.ev_target": "Fixed charge target", "set.f.ev_max_kw": "Maximum charging power",
  "set.f.ev_min_pv_kw": "Minimum surplus", "set.h.ev_min_pv_kw": "Most wallboxes need at least 6 A on one phase, about 1.4 kW.",
  "set.f.ev_consumption": "Consumption", "set.h.ev_consumption": "For the range in km.",
  "set.f.consumers": "Devices with their own meter", "set.h.consumers": "Each device gets its own tile. Whatever is left shows as “Unmetered”.",
  "set.f.price_entity": "Price sensor", "set.h.price_entity": "A sensor in ct/kWh, EUR/kWh or EUR/MWh. Replaces the fixed price.",
  "set.f.price": "Fixed power price", "set.f.feed_in": "Feed-in tariff",
  "set.f.dynamic_price_entity": "Spot price for comparison", "set.h.dynamic_price_entity": "For example an EPEX spot sensor. The balance then shows what a dynamic tariff would have cost.",
  "set.f.dynamic_surcharge": "Surcharge on the spot price", "set.h.dynamic_surcharge": "Grid fees, taxes and margin per kWh on top of the spot price.",
  "set.err.entity_not_found": "This entity doesn't exist (any more).",
  "set.err.invalid_unit": "Needs the unit W, kW or MW.",
  "set.err.invalid_price_unit": "Needs a price unit like ct/kWh, EUR/kWh or EUR/MWh.",
  "set.err.same_as_grid": "Pick a different meter than the grid meter.",
  "set.err.required": "Please select one.",
  "set.err.invalid": "Value is outside the allowed range.",
  "flow.full": "Full screen", "flow.fullExit": "Exit full screen", "day.csv": "Hourly values as CSV",
  "set.sug.title": "Found in the Energy dashboard", "set.sug.apply": "Apply", "set.sug.hide": "Dismiss",
  "set.sug.done": ({ n }) => `${n} ${n === 1 ? "field" : "fields"} filled in. Please check and save.`,
  "set.err.duplicate": "This sensor is already assigned to another role.",
  "chart.own": ({ p }) => `${p} % own power`, "chart.exp": ({ x }) => `${x} fed in`, "chart.aria": "Energy by source",
  "today.aria": ({ own }) => `Today ${own} own power, open the balance`, "today.upTo": ({ x }) => `until ${x}`, "today.own": "own power",
  "bal.vs": ({ d, m }) => `${d} pts vs. ${m}`, "bal.more": "More figures",
};

export const LANGS = { de, en };

/** Follow Home Assistant's language; returns true when the text language changed. */
export function setLang(hassLang) {
  const code = String(hassLang || "de");
  locale = code;
  const base = code.toLowerCase().split(/[-_]/)[0];
  const next = LANGS[base] ? base : "en";
  const changed = next !== lang;
  lang = next;
  return changed;
}

export const getLang = () => lang;
export const getLocale = () => locale;

/** Text for `key`, filled with `p`. Unknown keys come back as the key, so gaps are visible. */
export function t(key, p = {}) {
  const v = LANGS[lang][key] ?? de[key];
  if (v == null) return key;
  return typeof v === "function" ? v(p) : v;
}

/** "heute 11 Uhr" / "today at 11:00" from {day: "today"|"tomorrow", hour}. */
export const when = (w) => (w ? t("when", { day: t(`dayl.${w.day}`), h: w.hour }) : "");

/** Title and sentence of a recommendation from its id and numbers. */
export function tipText(tip) {
  const p = { ...(tip.p || {}) };
  if (p.when && typeof p.when === "object") p.when = when(p.when);
  if (p.day) p.day = t(`day.${p.day}`);
  p.km = p.km_now != null && p.soc != null ? t("tip.km", { soc: p.soc, km: p.km_now }) : "";
  return { title: t(`tip.${tip.id}.t`, p), text: t(`tip.${tip.id}.x`, p) };
}
