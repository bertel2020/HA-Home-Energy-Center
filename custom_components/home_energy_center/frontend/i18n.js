// Texts of the panel in every supported language, one file per language in lang/.
// German is the reference. A key missing in another language falls back to English, then German.
// Only the panel imports this module and hands `t` to the other parts, so there is one state.
//
// Adding a language (tests/test_languages.py checks that nothing is missing):
//   1. lang/<code>.js: copy en.js and translate the values; keys and {placeholders} stay.
//   2. Add <code> to CODES below.
//   3. ../translations/<code>.json: copy en.json and translate it (setup, entities, repairs).
//   4. Optional: a blueprint in that language, and its words for "plugged in" or "charging" in
//      model.py and settings.js if sensors report their state in that language.

let lang = "de"; // text language, one of CODES
let locale = "de"; // number and date formatting, as Home Assistant sends it (e.g. "en-GB")
let currency = "EUR"; // Home Assistant's currency (hass.config.currency)
let h12 = false; // clock times with AM and PM, as the time format in the Home Assistant profile says
let zone; // the time zone clock times are shown in: Home Assistant's, or the browser's when the profile says so

const num = (v, d = 1) => Number(v).toLocaleString(locale, { maximumFractionDigits: d });
const kw = (w) => (w >= 1000 ? `${num(w / 1000, 1)} kW` : `${Math.round(w)} W`);
const hm = (at, timeZone = zone) => new Date(at).toLocaleTimeString(locale, h12 ? { hour: "numeric", minute: "2-digit", hourCycle: "h12", timeZone } : { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone });
// What a language adds to a clock time in 24 hours only, as " Uhr".
const h24 = (text) => (h12 ? "" : text);
// A full hour, 0 to 24: "4 PM", or in 24 hours the way the language writes it.
const hh = (h, text) => {
  if (!h12) return text ?? `${String(h).padStart(2, "0")}:00`;
  const part = new Intl.DateTimeFormat(locale, { hour: "numeric", hourCycle: "h12", timeZone: "UTC" }).formatToParts(Date.UTC(2023, 0, 1, h % 24)).find((x) => x.type === "dayPeriod")?.value;
  return `${h % 12 || 12} ${part || (h % 24 < 12 ? "AM" : "PM")}`;
};
const money = (v) => (Math.abs(v) < 1 ? `${Math.round(v * 100) || 0} ct` : eur(v));
const eur = (v) => Number(v).toLocaleString(locale, { style: "currency", currency, maximumFractionDigits: Math.abs(v) >= 10 ? 0 : 2, minimumFractionDigits: Math.abs(v) >= 10 ? 0 : 2 });

const date = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric" });

const CODES = ["de", "en"];
const query = new URL(import.meta.url).search; // same cache busting as this file
const packs = await Promise.all(CODES.map((c) => import(new URL(`./lang/${c}.js${query}`, import.meta.url))));
export const LANGS = Object.fromEntries(CODES.map((c, i) => [c, packs[i].default({ num, kw, hm, hh, h24, money, eur, date })]));

/** The time zone for clock times in texts (undefined: the browser's). */
export function setZone(tz) {
  zone = tz;
}

/** Home Assistant's currency for amounts; an unknown code keeps the one before. */
export function setCurrency(code) {
  if (!code || code === currency) return;
  try { (0).toLocaleString("en", { style: "currency", currency: code }); currency = code; } catch { /* keep */ }
}

export function getCurrency() {
  return currency;
}

/** A moment as clock time, in the profile's 12 or 24 hours. */
export const clock = hm;

/** A stored "HH:MM" as clock time. */
export const clockText = (v) => (h12 && /^\d\d?:\d\d/.test(v || "") ? hm(`2023-01-01T${v.slice(0, 5).padStart(5, "0")}:00Z`, "UTC") : v);

// 12 or 24 hours by the profile's time format, worked out as Home Assistant does.
function amPm(format, code) {
  if (format === "12" || format === "24") return format === "12";
  return new Date(2023, 0, 1, 22).toLocaleString(format === "system" ? undefined : code).includes("10");
}

/** Follow Home Assistant's language and time format; returns true when texts have to be built again. */
export function setLang(hassLang, timeFormat) {
  const code = String(hassLang || "de");
  locale = code;
  const base = code.toLowerCase().split(/[-_]/)[0];
  const next = LANGS[base] ? base : "en";
  const ampm = amPm(timeFormat, code), changed = next !== lang || ampm !== h12;
  lang = next;
  h12 = ampm;
  return changed;
}

export const getLang = () => lang;
export const getLocale = () => locale;

/** CSV the way spreadsheet apps of this locale open it: with a decimal comma, ";" between fields. */
export function csvFormat() {
  const comma = (1.5).toLocaleString(locale).includes(",");
  return { sep: comma ? ";" : ",", decimal: (v) => (comma ? String(v).replace(".", ",") : String(v)) };
}

/** Text for `key`, filled with `p`. Unknown keys come back as the key, so gaps are visible. */
export function t(key, p = {}) {
  const v = LANGS[lang][key] ?? LANGS.en[key] ?? LANGS.de[key];
  if (v == null) return key;
  return typeof v === "function" ? v(p) : v;
}

/** "heute 11 Uhr" / "today at 11:00" from {day: "today"|"tomorrow", hour}. */
export const when = (w) => (!w ? "" : typeof w === "string" ? w : t("when", { day: t(`dayl.${w.day}`), h: w.hour }));

// The numbers of a recommendation, with its moments and the car's range as text.
function tipParams(tip) {
  const p = { ...(tip.p || {}) };
  if (p.when && typeof p.when === "object") p.when = when(p.when);
  if (p.day) p.day = t(`day.${p.day}`);
  p.km = p.km_now != null && p.soc != null ? t("tip.km", { soc: p.soc, km: p.km_now }) : "";
  return p;
}

/** Title and sentence of a recommendation from its id and numbers. */
export function tipText(tip) {
  const p = tipParams(tip);
  return { title: t(`tip.${tip.id}.t`, p), text: t(`tip.${tip.id}.x`, p) };
}

/** The same for one line on the plan page: short title, a few words and the key figure (may be empty). */
export function tipShort(tip) {
  const p = tipParams(tip);
  return { title: t(`tip.${tip.id}.s`, p), text: t(`tip.${tip.id}.d`, p), value: t(`tip.${tip.id}.v`, p) };
}

/** Title and sentence of a data-check finding from its id and numbers. */
export function checkText(f) {
  const p = { ...(f.p || {}) };
  if (p.day) p.day = true;
  return { title: t(`chk.${f.id}.t`, p), text: t(`chk.${f.id}.x`, p) };
}
