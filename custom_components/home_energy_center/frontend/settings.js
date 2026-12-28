// Settings page of the panel: the whole role mapping, saved through home_energy_center/config/set.
// The server validates again (units, existence) and reloads the entry; this page only offers
// fitting entities, hides fields that do not apply yet and keeps explanations behind "i" buttons.

// With the same cache-busting query as this file, so an update never pairs it with an old ui.js.
const { esc, info, uiIcon, morph } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));
const { getCurrency, clockText } = await import(new URL(`./i18n.js${new URL(import.meta.url).search}`, import.meta.url));
const { VoiceCard, VOICE_STYLE } = await import(new URL(`./voice.js${new URL(import.meta.url).search}`, import.meta.url));
const { ArchiveCard, ARCHIVE_STYLE } = await import(new URL(`./archive.js${new URL(import.meta.url).search}`, import.meta.url));
const { ABOUT_STYLE, aboutPage } = await import(new URL(`./about.js${new URL(import.meta.url).search}`, import.meta.url));
const { DevicesPage, DEVICES_STYLE } = await import(new URL(`./devices.js${new URL(import.meta.url).search}`, import.meta.url));
const { ForecastTile, FORECAST_STYLE } = await import(new URL(`./forecast.js${new URL(import.meta.url).search}`, import.meta.url));

// Fees are in Home Assistant's currency; the price units (ct/kWh) stay as they are.
const unitText = (f) => {
  if (f.unit !== "€") return f.unit;
  try { return new Intl.NumberFormat("en", { style: "currency", currency: getCurrency() }).formatToParts(0).find((x) => x.type === "currency")?.value || "€"; } catch { return "€"; }
};

// Error codes from the server; texts in i18n.js as set.err.<code>.
// A number out of range names its range.
const errText = (t, code, f) => { if (code === "invalid" && f?.t === "num") return t("set.err.range", f); const k = `set.err.${code}`, v = t(k); return v === k ? code : v; };

const POWER_UNITS = ["W", "kW", "MW"];
const PRICE_UNITS = ["eur/kwh", "€/kwh", "ct/kwh", "cent/kwh", "c/kwh", "eur/mwh", "€/mwh"];
const unitOf = (st) => String(st?.attributes?.unit_of_measurement ?? "");
// By the entity registry: entity ids can be renamed, or stem from an earlier name of the integration.
let registry = null;
const own = (id) => (registry?.[id]?.platform ? registry[id].platform === "home_energy_center" : id.includes("home_energy_center"));
const setting = (id) => /^(sensor|number|input_number)\./.test(id) && !own(id);
const textSensor = (id, st) => id.startsWith("sensor.") && !unitOf(st) && !own(id);

// The same reading as the server (model.py plug_state, on_off), for the note under the field.
const word = (s) => String(s ?? "").trim().toLowerCase().replace(/[\s_-]/g, "");
const PLUGGED = new Set(["connected", "plugged", "pluggedin", "charging", "preparing", "suspendedev", "suspendedevse", "finishing",
  "finished", "complete", "completed", "chargingfinished", "chargingcomplete", "paused", "waitingforcar",
  "verbunden", "eingesteckt", "angeschlossen", "laden", "lädt", "ladend", "ladenbeendet", "pausiert"]);
const UNPLUGGED = new Set(["disconnected", "notconnected", "unplugged", "notplugged", "nocar", "novehicle", "available",
  "nichtverbunden", "getrennt", "nichteingesteckt", "keinauto", "keinfahrzeug", "frei"]);
const plugState = (st) => {
  if (st.entity_id.startsWith("binary_sensor.")) return { on: true, off: false }[st.state] ?? null;
  const s = word(st.state);
  if (/^[a-f]\d?$/.test(s)) return { a: false, b: true, c: true, d: true }[s[0]] ?? null;
  return UNPLUGGED.has(s) ? false : PLUGGED.has(s) ? true : null;
};
const ON = new Set(["on", "true", "1", "yes", "enabled", "enable", "ein", "an", "ja", "aktiv", "freigegeben"]);
const OFF = new Set(["off", "false", "0", "no", "disabled", "disable", "aus", "nein", "inaktiv", "gesperrt"]);
const onOff = (st) => {
  const s = word(st.state);
  if (ON.has(s) || OFF.has(s)) return ON.has(s);
  return s !== "" && Number.isFinite(Number(s)) ? Number(s) !== 0 : null;
};
// Extras of one PV system live in the draft as flat keys (pvx~field~sensor), so pickers, clearing,
// numbers and errors work like everywhere else; saving folds them back into pv_extras.
const PVX = {
  energy: { kind: "meter", help: true },
  status: { kind: "status", help: true },
  fault: { kind: "fault", help: true },
  peak_kw: { t: "num", unit: "kWp", min: 0.1, max: 1000, step: 0.01, help: true },
  strings: { kind: "power", multi: true, max: 8, help: true },
};
const pvxKey = (field, id) => `pvx~${field}~${id}`;
const pvxField = (field, id) => { const k = pvxKey(field, id); return (FIELDS[k] ??= { ...PVX[field], k, tk: `pvx_${field}`, pv: id, section: "sun" }); };
// Balcony modules behind a storage have no inverter of their own: status and fault are the storage's.
const BANK_PVX = ["energy", "peak_kw", "strings"];
// A device's own energy counter lives in the draft as cm~sensor; saving folds it into consumer_meters.
const cmKey = (id) => `cm~${id}`;
const cmField = (id) => (FIELDS[cmKey(id)] ??= { k: cmKey(id), tk: "cmeter", kind: "meter", help: true, dev: id, section: "loads" });
// What else a switched device is told; in the draft as sw~field~switch, saved as switch_devices.
const SWX = {
  power: { t: "num", unit: "W", min: 10, max: 100000, step: 10, need: true, help: true },
  before_car: { t: "bool", help: true },
  min_on: { t: "num", unit: "min", min: 0, max: 1440, step: 1, def: 15, help: true },
  min_off: { t: "num", unit: "min", min: 0, max: 1440, step: 1, def: 10, help: true },
  sensor: { kind: "power", help: true },
};
// The roles of one switch each: an entity may serve in one of them only.
const SWITCH_ROLES = ["ev_enable", "battery_lock", "battery_grid_charge", "hp_block", "hp_boost"];
const swKey = (field, id) => `sw~${field}~${id}`;
const swField = (field, id) => { const k = swKey(field, id); return (FIELDS[k] ??= { ...SWX[field], k, tk: `swx_${field}`, sw: id, section: "switched" }); };
// An appliance with a start window, by its power sensor; in the draft as ap~field~sensor, saved as appliance_setup.
const APX = {
  start: { kind: "apstart", help: true },
  ready: { kind: "binary", help: true },
  finish: { t: "num", unit: "h", min: 0, max: 23, step: 1, def: 18, help: true },
  prefer: { t: "seg", opts: ["sun", "cheap", "green"], def: "sun", help: true, wide: true },
  minutes: { t: "num", unit: "min", min: 5, max: 1440, step: 5, def: 120, help: true },
  kwh: { t: "num", unit: "kWh", min: 0.05, max: 20, step: 0.05, def: 1, help: true },
  off_after: { t: "bool", help: true, onoffOf: "start" },
  notify: { kind: "push", help: true },
};
const apKey = (field, id) => `ap~${field}~${id}`;
const apField = (field, id) => {
  const k = apKey(field, id), x = APX[field];
  return (FIELDS[k] ??= { ...x, k, tk: `apx_${field}`, ap: id, section: "appliances", ...(x.onoffOf ? { onoffOf: apKey(x.onoffOf, id) } : {}) });
};
// Further wallboxes: in the draft as wb~id~field (the first one keeps the flat ev_* keys) and
// their order as wb_list; saved as wallboxes. Their errors come back under the same keys.
const WB_MAX = 3;
export const wbKey = (id, k) => `wb~${id}~${k}`;
// A wallbox's own fields: every ev_* but the weather and the CO₂, which are the house's.
const isBoxKey = (k) => typeof k === "string" && k.startsWith("ev_") && k !== "ev_weather" && k !== "ev_co2";
// Further storages the same way: bk~id~field with bk_list. conf: where they are saved, own: which fields
// are theirs, main: the first one's sensor, which its name hangs on (in names, as the first one's).
export const STORES = {
  bk: { conf: "balconies", sid: "balcony", main: "balcony_pv", own: (k) => typeof k === "string" && k.startsWith("balcony_"), max: 3 },
  bat: { conf: "batteries", sid: "battery", main: "battery_power", own: (k) => typeof k === "string" && k.startsWith("battery_"), max: 3 },
};
export const STORE_OF = Object.fromEntries(Object.entries(STORES).map(([kind, x]) => [x.sid, kind]));
const UNIT_KEYS = { wb: isBoxKey, ...Object.fromEntries(Object.entries(STORES).map(([kind, x]) => [kind, x.own])) };
const unitKind = (id) => id.replace(/\d+$/, "");
const unitKey = (id, k) => `${unitKind(id)}~${id}~${k}`;
const UNIT_ERR = /^(wb|bk|bat)~/;
// Roles of a storage only one of them may hold.
const STORE_ONCE = ["balcony_output", "balcony_mode", "balcony_forecast", "battery_lock", "battery_grid_charge"];
const flatten = (config) => {
  const { pv_extras: extras, consumer_meters: meters, switch_devices: switches, appliance_setup: appliances, wallboxes, ...out } = config;
  for (const [kind, x] of Object.entries(STORES)) {
    const list = out[x.conf];
    delete out[x.conf];
    if (list?.length) out[`${kind}_list`] = list.map((u) => u.id);
    for (const { id, ...u } of list || []) for (const [k, v] of Object.entries(u)) out[unitKey(id, k)] = structuredClone(v);
  }
  // One forecast alone was kept as text before.
  for (const [k, v] of Object.entries(out)) if (/(^|~)balcony_forecast$/.test(k) && typeof v === "string") out[k] = [v];
  if (wallboxes?.length) out.wb_list = wallboxes.map((b) => b.id);
  for (const { id, ...x } of wallboxes || []) for (const [k, v] of Object.entries(x)) out[wbKey(id, k)] = structuredClone(v);
  for (const [id, x] of Object.entries(switches || {})) for (const [field, v] of Object.entries(x)) out[swField(field, id).k] = v;
  for (const [id, x] of Object.entries(appliances || {})) for (const [field, v] of Object.entries(x)) if (APX[field]) out[apField(field, id).k] = v;
  for (const [id, meter] of Object.entries(meters || {})) out[cmField(id).k] = meter;
  for (const [id, x] of Object.entries(extras || {})) for (const [field, v] of Object.entries(x)) out[pvxField(field, id).k] = structuredClone(v);
  return out;
};
// A first set of groups, from the devices' symbols: [text key, symbols that belong to it, the group's symbol].
const GROUP_SUG = [
  ["heating", ["heatpump", "heat", "water", "sauna"], "heat"],
  ["appliances", ["washer", "dryer", "dish", "fridge", "cook", "coffee"], "washer"],
  ["it", ["tv", "pc", "server", "wifi"], "pc"],
];
const GROUP_HIDE_KEY = "home-energy-center-group-sug-hidden";
const MAX_GROUPS = 20;
// Group colours on offer: key (for the label) and colour. No colour chosen means the consumer colour.
const GROUP_COLORS = [["coral", "#D2604A"], ["amber", "#C98A2B"], ["olive", "#8A9A3B"], ["mint", "#2F9A7A"], ["sky", "#3B9AD9"], ["indigo", "#5E6AD2"], ["violet", "#B04FB8"], ["rose", "#D6578A"], ["slate", "#6B7A8F"], ["sand", "#9C8247"]];
const newId = () => `g${Math.random().toString(36).slice(2, 8)}`;
// What an earlier tariff can say; the limits are those of the fields of the newest one.
const RATES = ["price", "feed_in", "base_fee"];
const MAX_TARIFFS = 20;
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const sameName = (a, b) => a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();
// Suggestions put aside on this device, as "field=value": a different find is offered again.
const HIDE_KEY = "home-energy-center-sug-hidden";
// The wallboxes folded up on the settings page ("car": the first one), kept in this browser.
const FOLD_KEY = "home-energy-center-wb-folded";
const readFolded = () => { try { return new Set(JSON.parse(localStorage.getItem(FOLD_KEY) || "[]")); } catch { return new Set(); } };
const readHidden = () => { try { return new Set(JSON.parse(localStorage.getItem(HIDE_KEY) || "[]")); } catch { return new Set(); } };
// Changes not saved yet, kept for this browser tab while the panel is gone (another page of Home Assistant, a reload).
const DRAFT_KEY = "home-energy-center-draft";
const takeDraft = () => {
  try {
    const x = JSON.parse(sessionStorage.getItem(DRAFT_KEY) || "null");
    sessionStorage.removeItem(DRAFT_KEY);
    if (!x?.draft || !x.saved) return null;
    for (const k of Object.keys(x.draft)) {
      const [kind, a, b] = k.split("~");
      if (kind === "cm") cmField(a); else if (kind === "pvx" && PVX[a]) pvxField(a, b);
      else if (kind === "sw" && SWX[a]) swField(a, b); else if (kind === "ap" && APX[a]) apField(a, b);
    }
    return x;
  } catch { return null; }
};
const READS = { ev_connected: [plugState, "plug"], ev_car_plugged: [plugState, "plug"], ev_enabled_state: [onOff, "en"] };

// What kind of source for the absence an entity is, as in away.py.
const awayKind = (id, st) => {
  if (String(id).startsWith("zone.") && id !== "zone.home") return undefined;
  const kind = { calendar: "cal", input_boolean: "sw", switch: "sw", binary_sensor: "sw", alarm_control_panel: "al", person: "per", device_tracker: "per", group: "per", zone: "per" }[String(id || "").split(".")[0]];
  return kind === "per" && ["on", "off"].includes(st?.state) ? "sw" : kind;
};

// Which entities a picker offers.
const KINDS = {
  power: (id, st) => id.startsWith("sensor.") && POWER_UNITS.includes(unitOf(st)) && !own(id),
  soc: (id, st) => id.startsWith("sensor.") && (unitOf(st) === "%" || st.attributes.device_class === "battery") && !own(id),
  price: (id, st) => /^(sensor|input_number|number)\./.test(id) && PRICE_UNITS.includes(unitOf(st).replace(/\s/g, "").toLowerCase()),
  target: (id) => /^(number|input_number|sensor)\./.test(id) && !own(id),
  mode: (id) => /^(select|input_select)\./.test(id) && !own(id),
  amps: (id, st) => id.startsWith("sensor.") && ["A", "mA"].includes(unitOf(st)) && !own(id),
  current: (id, st) => /^(number|input_number)\./.test(id) && unitOf(st) === "A" && !own(id),
  enable: (id) => /^(switch|input_boolean|button|input_button)\./.test(id) && !own(id),
  // How an appliance is started: a remote-start button, a socket, or a script.
  apstart: (id) => /^(button|input_button|switch|input_boolean|script)\./.test(id) && !own(id),
  disable: (id) => /^(button|input_button)\./.test(id) && !own(id),
  binary: (id) => id.startsWith("binary_sensor.") && !own(id),
  // A Workday sensor: it knows the holidays.
  workday: (id) => id.startsWith("binary_sensor.") && !own(id) && (!registry?.[id]?.platform || registry[id].platform === "workday"),
  // §14a: the grid operator's signal (on: throttled).
  signal: (id) => /^(binary_sensor|input_boolean|switch)\./.test(id) && !own(id),
  // Whether somebody is at home: a calendar, a switch or helper, an alarm panel, persons.
  away: (id, st) => !!awayKind(id, st) && !own(id),
  meter: (id, st) => id.startsWith("sensor.") && ["Wh", "kWh", "MWh"].includes(unitOf(st)) && String(st.attributes.state_class || "").startsWith("total") && !own(id),
  // Plugged in: a binary sensor, or the wallbox status as text (A to F, "charging", ...).
  plug: (id, st) => (id.startsWith("binary_sensor.") && !own(id)) || textSensor(id, st),
  enstate: (id, st) => (/^(binary_sensor|switch)\./.test(id) && !own(id)) || textSensor(id, st),
  fault: (id) => /^(binary_sensor|sensor)\./.test(id) && !own(id),
  // Where the sun stands: the sun entity, or an elevation sensor in degrees.
  sun: (id, st) => id.startsWith("sun.") || (id.startsWith("sensor.") && !own(id) && ["°", "deg"].includes(unitOf(st))),
  celsius: (id, st) => id.startsWith("sensor.") && !own(id) && ["°C", "°F"].includes(unitOf(st)),
  status: (id) => id.startsWith("sensor.") && !own(id),
  refresh: (id) => /^(button|input_button|script)\./.test(id) && !own(id),
  script: (id) => id.startsWith("script.") && !own(id),
  calendar: (id) => id.startsWith("calendar.") && !own(id),
  notify: (id) => id.startsWith("notify.") && !own(id),
  // Where a message reaches someone: a notify entity, or a notify action such as the phone app's (listed as notify.<name>).
  push: (id) => id.startsWith("notify.") && !own(id),
  phase: (id) => /^(switch|input_boolean|select|input_select|number|input_number)\./.test(id) && !own(id),
  energy: (id, st) => id.startsWith("sensor.") && ["Wh", "kWh", "MWh"].includes(unitOf(st)) && !own(id),
  sensor: (id) => id.startsWith("sensor.") && !own(id),
  // Outside temperature: a weather entity (with its forecast) or a temperature sensor.
  odo: (id, st) => id.startsWith("sensor.") && !own(id) && (["km", "mi"].includes(unitOf(st)) || st.attributes.device_class === "distance"),
  health: (id, st) => id.startsWith("sensor.") && !own(id) && unitOf(st) === "%",
  temp: (id, st) => id.startsWith("weather.") || (id.startsWith("sensor.") && !own(id) && (["°C", "°F"].includes(unitOf(st)) || st.attributes.device_class === "temperature")),
  // A battery value from an entity instead of a fixed number (ent: on the number field).
  kwh: (id, st) => setting(id) && ["wh", "kwh", "mwh"].includes(unitOf(st).replace(/\s/g, "").toLowerCase()),
  w: (id, st) => setting(id) && POWER_UNITS.includes(unitOf(st)),
  pct: (id, st) => setting(id) && unitOf(st) === "%",
  // What a storage gives the home, as a number that can be set; a forecast of solar yield.
  // A listed device that has no other task: the one that measures the heat pump.
  hpdev: () => true,
  onoff: (id) => /^(switch|input_boolean)\./.test(id) && !own(id),
  lock: (id, st) => (/^(switch|input_boolean)\./.test(id) || (/^(number|input_number)\./.test(id) && POWER_UNITS.includes(unitOf(st)))) && !own(id),
  outnum: (id, st) => /^(number|input_number)\./.test(id) && POWER_UNITS.includes(unitOf(st)) && !own(id),
  fcast: (id, st) => id.startsWith("sensor.") && !own(id) && ["Wh", "kWh", "W", "kW"].includes(unitOf(st)),
};

// Every section shows its roles as tiles; a tile opens its fields in a dialog.
// list: one tile per listed sensor, the role tiles of the section come after them.
// when (also: a second one): only shown once that field has a value; unless: hidden once it has one;
// need: a note while empty says what is missing without it; needs: the same, once that other field has a value;
// sign: a sign switch that says live what the power sensor's value means with it; t "name": the own name of the sensor in "of";
// rename: the chosen sensor gets an own display name; button: only shown while that field holds a button; helper: while it holds a helper or a button; ent: the number may come from an entity of
// that kind instead, stored as <key>_entity, with the number kept as the fallback.
// add: an empty optional tile invites with "add <tile>" (set.tile.add.<id>) instead of its name;
// start: without this tile the section is empty, so it asks to be added like a PV system does.
// Labels and help texts come from i18n.js: set.sec.<id>, set.f.<key>, set.h.<key> (help: true).
export const SECTIONS = [
  { id: "grid", color: "grid", groups: ["meas", "limits", "more"], tiles: [
    { id: "grid", grp: "meas", icon: "grid", keys: ["grid_power", "grid_invert", "stale_minutes"] },
    { id: "house", grp: "meas", icon: "house", keys: ["house_power"], opt: true },
    { id: "import", grp: "meas", ui: "balance", keys: ["grid_import_energy"] },
    { id: "export", grp: "meas", ui: "balance", keys: ["grid_export_energy"] },
    { id: "limit", grp: "limits", ui: "gauge", keys: ["grid_limit_kw", "grid_current", "grid_fuse_a"], opt: true, any: true },
    { id: "throttle", grp: "limits", ui: "power", keys: ["grid_throttle", "grid_throttle_kw"], opt: true },
    { id: "away", grp: "more", ui: "bag", keys: ["away_entity", "away_word", "away_after"], opt: true },
  ], fields: [
    { k: "grid_power", kind: "power", req: true, help: true },
    { k: "grid_invert", t: "bool", help: true, sign: "grid_power" },
    { k: "grid_import_energy", kind: "meter", when: "grid_power", help: true },
    { k: "grid_export_energy", kind: "meter", when: "grid_power", help: true },
    { k: "house_power", kind: "power", help: true },
    { k: "grid_limit_kw", t: "num", unit: "kW", min: 1, max: 200, step: 0.1, help: true },
    { k: "grid_current", kind: "amps", multi: true, max: 3, needs: "grid_fuse_a", help: true },
    { k: "grid_fuse_a", t: "num", unit: "A", min: 1, max: 80, step: 1, needs: "grid_current", help: true },
    { k: "grid_throttle", kind: "signal", help: true },
    { k: "grid_throttle_kw", t: "num", unit: "kW", min: 1, max: 200, step: 0.1, def: 4.2, when: "grid_throttle", help: true },
    // What says that nobody is at home; away: only for that kind of entity (awayKind); look: below it stands what the entity says.
    { k: "away_entity", kind: "away", help: true, look: ["sw", "al"] },
    { k: "away_word", t: "text", max: 60, when: "away_entity", away: "cal", help: true, look: ["cal"] },
    { k: "away_after", t: "seg", opts: [12, 24, 48], def: 24, when: "away_entity", away: "per", help: true, wide: true, look: ["per"] },
    { k: "stale_minutes", t: "num", unit: "min", min: 0, max: 60, step: 1, def: 0, help: true, adv: true },
  ] },
  { id: "sun", color: "pv", list: "pv_power", fields: [
    { k: "pv_power", kind: "power", multi: true, help: true },
  ] },
  // into: no page of its own, its card stands on the page of that section.
  { id: "battery", color: "bat-in", into: "sun", groups: ["meas", "spec", "ctl"], tiles: [
    { id: "battery", grp: "meas", ui: "battery", start: true, keys: ["battery_power", "battery_invert", "battery_fault", "battery_temp"] },
    { id: "soc", grp: "meas", ui: "level", keys: ["battery_soc"] },
    { id: "meters", grp: "meas", ui: "balance", keys: ["battery_charge_energy", "battery_discharge_energy"], any: true },
    { id: "capacity", grp: "spec", ui: "sliders", keys: ["battery_capacity", "battery_reserve", "battery_max_discharge", "battery_soc_limit", "battery_efficiency"], sub: "battery_reserve" },
    // shared: the saving asked for belongs to both; it is no reason to be set up and stays when one is removed.
    { id: "lock", grp: "ctl", ui: "power", keys: ["battery_lock", "battery_hold", "battery_spread"], shared: "battery_spread", opt: true },
    { id: "gridcharge", grp: "ctl", ui: "bolt", keys: ["battery_grid_charge", "battery_charge_power", "battery_charge_max_soc", "battery_spread"], shared: "battery_spread", opt: true },
  ], fields: [
    { k: "battery_power", kind: "power", help: true },
    { k: "battery_soc", kind: "soc", when: "battery_power", need: true },
    { k: "battery_charge_energy", kind: "meter", when: "battery_power", help: true },
    { k: "battery_discharge_energy", kind: "meter", when: "battery_power", help: true },
    { k: "battery_capacity", t: "num", unit: "kWh", min: 0.1, max: 250, step: 0.1, when: "battery_power", need: true, help: true, ent: "kwh" },
    { k: "battery_reserve", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 10, when: "battery_power", help: true, ent: "pct" },
    { k: "battery_invert", t: "bool", when: "battery_power", help: true, sign: "battery_power" },
    { k: "battery_max_discharge", t: "num", unit: "W", min: 50, max: 50000, step: 10, when: "battery_power", help: true, ent: "w", adv: true },
    { k: "battery_soc_limit", t: "num", unit: "%", min: 50, max: 100, step: 1, when: "battery_power", help: true, ent: "pct", adv: true },
    { k: "battery_efficiency", t: "num", unit: "%", min: 30, max: 100, step: 1, when: "battery_power", help: true, ent: "pct", adv: true },
    { k: "battery_fault", kind: "fault", when: "battery_power", help: true },
    { k: "battery_temp", kind: "celsius", when: "battery_power", help: true },
    { k: "battery_lock", kind: "lock", when: "battery_power", help: true },
    { k: "battery_hold", t: "bool", when: "battery_lock", help: true },
    { k: "battery_grid_charge", kind: "onoff", when: "battery_power", help: true },
    { k: "battery_charge_power", t: "num", unit: "W", min: 100, max: 50000, step: 100, def: 3000, when: "battery_grid_charge", help: true },
    { k: "battery_charge_max_soc", t: "num", unit: "%", min: 50, max: 100, step: 1, def: 100, when: "battery_grid_charge", help: true },
    { k: "battery_spread", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.5, def: 5, when: ["battery_grid_charge", "battery_hold"], help: true },
  ] },
  // The modules make it a balcony plant; what its storage gives the home makes it one with a storage.
  // The headings only show once there is more than the modules.
  { id: "balcony", color: "pv", groups: ["mods", "bmeas", "spec", "ctl"], tiles: [
    { id: "modules", grp: "mods", icon: "balcony", start: true, keys: ["balcony_pv"] },
    { id: "storage", grp: "bmeas", ui: "battery", add: true, keys: ["balcony_power", "balcony_invert", "balcony_fault", "balcony_temp"], opt: true },
    { id: "soc", grp: "bmeas", ui: "level", keys: ["balcony_soc"] },
    { id: "meters", grp: "bmeas", ui: "balance", keys: ["balcony_charge_energy", "balcony_discharge_energy"], any: true },
    { id: "capacity", grp: "spec", ui: "sliders", keys: ["balcony_capacity", "balcony_reserve", "balcony_max_discharge", "balcony_max_soc", "balcony_efficiency"], sub: "balcony_reserve" },
    { id: "control", grp: "ctl", ui: "power", keys: ["balcony_output", "balcony_mode", "balcony_sun"], opt: true },
  ], fields: [
    { k: "balcony_pv", kind: "power", help: true },
    { k: "balcony_power", kind: "power", when: "balcony_pv", help: true },
    { k: "balcony_invert", t: "bool", when: "balcony_power", help: true, sign: "balcony_power" },
    { k: "balcony_fault", kind: "fault", when: "balcony_power", help: true },
    { k: "balcony_temp", kind: "celsius", when: "balcony_power", help: true },
    { k: "balcony_soc", kind: "soc", when: "balcony_power", need: true },
    { k: "balcony_charge_energy", kind: "meter", when: "balcony_power", help: true },
    { k: "balcony_discharge_energy", kind: "meter", when: "balcony_power", help: true },
    { k: "balcony_capacity", t: "num", unit: "kWh", min: 0.1, max: 250, step: 0.1, when: "balcony_power", need: true, help: true, ent: "kwh" },
    { k: "balcony_reserve", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 10, when: "balcony_power", help: true, ent: "pct" },
    { k: "balcony_max_discharge", t: "num", unit: "W", min: 50, max: 50000, step: 10, when: "balcony_power", help: true, ent: "w", adv: true },
    { k: "balcony_max_soc", t: "num", unit: "%", min: 50, max: 100, step: 1, when: "balcony_power", help: true, ent: "pct", adv: true },
    { k: "balcony_efficiency", t: "num", unit: "%", min: 30, max: 100, step: 1, when: "balcony_power", help: true, ent: "pct", adv: true },
    { k: "balcony_output", kind: "outnum", when: "balcony_power", help: true },
    { k: "balcony_mode", kind: "mode", when: "balcony_output", help: true },
    { k: "balcony_sun", kind: "sun", when: "balcony_output", help: true, adv: true },
  ] },
  // What the forecast is made of: the sun per system (forecast.js) and what else is known ahead.
  { id: "forecast", color: "pv", groups: ["fcsun", "fcload", "fcgrid"], tiles: [
    { id: "weather", grp: "fcload", ui: "thermo", keys: ["ev_weather", "outdoor_temp"], opt: true },
    { id: "workday", grp: "fcload", ui: "plan", keys: ["workday"], opt: true },
    { id: "co2", grp: "fcgrid", ui: "leaf", keys: ["ev_co2"], opt: true },
  ], fields: [
    { k: "ev_weather", kind: "temp", help: true }, // for the load forecast, snow on the modules and the car in the cold
    { k: "outdoor_temp", kind: "celsius", help: true }, // what it measures: the load forecast learns the cold from it
    { k: "workday", kind: "workday", help: true }, // holidays count as free days in the load forecast
    { k: "ev_co2", kind: "sensor", help: true }, // how clean the grid power is: for the car and the appliances
  ] },
  { id: "car", color: "ev", groups: ["box", "car", "ctl", "fail", "more"], tiles: [
    { id: "power", grp: "box", ui: "bolt", start: true, keys: ["ev_power", "ev_energy", "ev_mode_entity", "ev_max_kw", "ev_min_pv_kw"] },
    { id: "connected", grp: "box", ui: "plug", keys: ["ev_connected"] },
    { id: "car_soc", grp: "car", ui: "car", keys: ["ev_soc", "ev_soc_more", "ev_car_plugged", "ev_refresh", "ev_soc_warn"] },
    { id: "car_batt", grp: "car", ui: "battery", keys: ["ev_capacity", "ev_consumption", "ev_odometer", "ev_health", "ev_cold_sensor"], sub: "ev_consumption" },
    { id: "limit", grp: "car", ui: "target", keys: ["ev_car_limit", "ev_car_limit_write"] },
    { id: "current", grp: "ctl", ui: "sliders", keys: ["ev_current", "ev_min_current", "ev_max_current"] },
    { id: "startstop", grp: "ctl", ui: "power", keys: ["ev_enable", "ev_disable", "ev_enabled_state", "ev_start_delay", "ev_stop_delay"] },
    { id: "phases", grp: "ctl", ui: "phases", keys: ["ev_phase_switch", "ev_phases"], any: true },
    { id: "faults", grp: "fail", ui: "warn", keys: ["ev_fault", "ev_status"], opt: true, any: true },
    { id: "fallback", grp: "fail", ui: "pause", keys: ["ev_on_stop", "ev_failsafe"] },
    { id: "calendar", grp: "more", ui: "plan", keys: ["ev_calendar"], opt: true },
    { id: "notify", grp: "more", ui: "bell", keys: ["ev_notify"], opt: true },
  ], fields: [
    // The wallbox: what it measures and whether a car is in.
    { k: "ev_power", kind: "power" }, // its name is the car's: set at the charge level
    { k: "ev_connected", kind: "plug", when: "ev_power", help: true },
    // The car: charge level (with the car's name at its pencil), battery and limit.
    { k: "ev_soc", kind: "soc", when: "ev_power", need: true, carName: true },
    { k: "ev_capacity", t: "num", unit: "kWh", min: 1, max: 250, step: 0.1, when: "ev_power", ent: "kwh", need: true },
    { k: "ev_car_limit", kind: "target", when: "ev_power", help: true },
    { k: "ev_car_limit_write", t: "bool", when: "ev_car_limit", settable: "ev_car_limit", help: true },
    { k: "ev_soc_more", kind: "soc", multi: true, when: "ev_soc", help: true },
    { k: "ev_car_plugged", kind: "plug", when: "ev_power", help: true },
    { k: "ev_refresh", kind: "refresh", when: "ev_soc", help: true },
    { k: "ev_soc_warn", t: "seg", opts: [0, 12, 24, 48], def: 12, when: "ev_soc", help: true, wide: true },
    // Steering the wallbox: current, start and stop, phases and what happens when the Home Energy Center lets go.
    { k: "ev_current", kind: "current", when: "ev_power", needs: "ev_enable", help: true },
    { k: "ev_enable", kind: "enable", when: "ev_power", needs: "ev_current", help: true },
    { k: "ev_disable", kind: "disable", when: "ev_power", button: "ev_enable", need: true, help: true },
    { k: "ev_enabled_state", kind: "enstate", when: "ev_power", helper: "ev_enable", help: true },
    { k: "ev_phase_switch", kind: "phase", when: "ev_current", help: true },
    { k: "ev_phases", t: "seg", opts: [1, 3], def: 3, when: "ev_current", help: true, wide: true },
    { k: "ev_min_current", t: "num", unit: "A", min: 1, max: 80, step: 1, when: "ev_current", help: true, amps: "min" },
    { k: "ev_max_current", t: "num", unit: "A", min: 1, max: 80, step: 1, when: "ev_current", help: true, amps: "max" },
    { k: "ev_start_delay", t: "num", unit: "min", min: 0, max: 30, step: 0.5, def: 1, when: "ev_current", help: true },
    { k: "ev_stop_delay", t: "num", unit: "min", min: 0, max: 30, step: 0.5, def: 3, when: "ev_current", help: true },
    { k: "ev_on_stop", t: "seg", opts: ["auto", "keep", "min", "stop"], def: "auto", when: "ev_current", help: true, wide: true },
    { k: "ev_failsafe", kind: "script", when: "ev_current", help: true },
    // Without own control, and extras.
    { k: "ev_energy", kind: "energy", when: "ev_power", help: true },
    { k: "ev_fault", kind: "fault", when: "ev_current", help: true },
    { k: "ev_status", kind: "status", when: "ev_current", help: true },
    { k: "ev_mode_entity", kind: "mode", when: "ev_power", unless: "ev_current", help: true },
    // With own control both follow from the current range and the phases.
    { k: "ev_max_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 11, when: "ev_power", unless: "ev_current", help: true },
    { k: "ev_min_pv_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 1.4, when: "ev_power", unless: "ev_current", help: true },
    { k: "ev_consumption", t: "num", unit: "kWh/100 km", min: 5, max: 50, step: 0.5, def: 20, when: "ev_power", help: true, ent: "sensor" },
    { k: "ev_odometer", kind: "odo", when: "ev_power", help: true },
    { k: "ev_health", kind: "health", when: "ev_power", help: true },
    { k: "ev_cold_sensor", t: "bool", when: "ev_weather", also: "ev_power", help: true },
    { k: "ev_calendar", kind: "calendar", when: "ev_power", help: true },
    { k: "ev_notify", kind: "notify", when: "ev_power", help: true },
  ] },
  { id: "loads", color: "ret", list: "consumers", fields: [
    { k: "consumers", kind: "power", multi: true, help: true },
  ] },
  // What is done with a device: one page with the measured ones, see devices.js.
  { id: "switched", color: "ret", into: "loads", list: "switched", fields: [
    { k: "switched", kind: "onoff", multi: true, help: true },
  ] },
  // Heat pump with SG-Ready.
  { id: "heatpump", color: "ret", into: "loads", fields: [
    { k: "hp_device", kind: "hpdev", help: true },
    { k: "hp_boost", kind: "onoff", help: true },
    { k: "hp_block", kind: "onoff", help: true },
    { k: "hp_sun", t: "bool", when: "hp_boost", help: true },
    { k: "hp_power", t: "num", unit: "W", min: 50, max: 50000, step: 50, def: 1000, when: "hp_sun", help: true },
    { k: "hp_cheap_h", t: "num", unit: "h", min: 0, max: 12, step: 1, def: 0, when: "hp_boost", help: true },
    { k: "hp_dear_h", t: "num", unit: "h", min: 0, max: 6, step: 1, def: 0, when: "hp_block", help: true },
    { k: "hp_throttle", t: "bool", when: "hp_block", help: true },
    // State 4 (both contacts on): only with both contacts.
    { k: "hp_force_w", t: "num", unit: "W", min: 0, max: 50000, step: 100, def: 0, whenAll: ["hp_block", "hp_boost"], help: true },
    { k: "hp_force_h", t: "num", unit: "h", min: 0, max: 6, step: 1, def: 0, whenAll: ["hp_block", "hp_boost"], help: true },
  ] },
  { id: "appliances", color: "ret", into: "loads", list: "appliances", fields: [
    { k: "appliances", kind: "power", multi: true, help: true },
  ] },
  { id: "tariff", color: "faint", groups: ["own", "cmp"], tiles: [
    { id: "price", grp: "own", ui: "euro", keys: ["price", "base_fee"] },
    { id: "feed_in", grp: "own", ui: "euro", keys: ["feed_in"] },
    { id: "past", grp: "own", ui: "history", keys: ["tariffs"], opt: true },
    { id: "gridfee", grp: "own", ui: "clock", keys: ["grid_fee"], opt: true },
    { id: "dynamic", grp: "cmp", ui: "history", keys: ["dynamic_price_entity", "dynamic_surcharge", "dynamic_vat", "dynamic_base_fee", "spot_online"], opt: true, any: true },
    { id: "offer", grp: "cmp", ui: "euro", keys: ["offer_price", "offer_base_fee"], opt: true, any: true },
  ], fields: [
    { k: "price", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 30, help: true, ent: "price" },
    { k: "feed_in", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 8, help: true, ent: "price" },
    { k: "dynamic_price_entity", kind: "price", help: true },
    { k: "dynamic_surcharge", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 20, help: true },
    { k: "base_fee", t: "num", unit: "€", min: 0, max: 100, step: 0.01, help: true },
    { k: "tariffs", t: "tariffs", help: true },
    { k: "tariff_from", t: "tariffs" },
    { k: "grid_fee", t: "gridfee", help: true },
    { k: "dynamic_vat", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 19, help: true },
    { k: "dynamic_base_fee", t: "num", unit: "€", min: 0, max: 100, step: 0.01, help: true },
    { k: "spot_online", t: "bool", help: true },
    { k: "offer_price", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, help: true },
    { k: "offer_base_fee", t: "num", unit: "€", min: 0, max: 100, step: 0.01, help: true },
  ] },
  // Stands on the Zeitarchiv page, below what is recorded there.
  { id: "source", color: "accent", into: "archive", tiles: [
    { id: "source", ui: "history", keys: ["balance_source", "za_entry"] },
  ], fields: [
    // Where the balance takes its counters from; offered once there is a Zeitarchiv (za).
    { k: "balance_source", t: "seg", opts: ["ha", "zeitarchiv"], def: "ha", help: true, wide: true, za: true },
    // Which Zeitarchiv to read from; only asked where there are several (or one is chosen already, to be able to go back).
    { k: "za_entry", t: "zaentry", help: true, wide: true, zaPick: true },
  ] },
  { id: "notify", color: "accent", groups: ["push", "regular"], tiles: [
    { id: "push", grp: "push", ui: "bell", keys: ["push_notify", "push_from", "push_to", "push_night"], opt: true },
    { id: "report", grp: "regular", ui: "balance", keys: ["report_notify"], opt: true },
    { id: "cheap", grp: "regular", ui: "euro", keys: ["cheap_notify", "cheap_when", "cheap_from", "cheap_to"], opt: true },
  ], fields: [
    // who: several recipients to tick; test: a button that sends one; note: a line below the field.
    // pick: a choice whose answers need a line each; hours: two hours in one field, "to" the other key.
    { k: "push_notify", kind: "push", multi: true, t: "who", max: 10, help: true, test: "push" },
    { k: "push_from", t: "hours", to: "push_to", min: 5, max: 12, def: 8, when: "push_notify", note: true },
    { k: "push_to", t: "hours", part: true, min: 18, max: 23, def: 21, when: "push_notify" },
    { k: "push_night", t: "bool", when: "push_notify" },
    // The topics switched against their default, by the switches on the page. Lists: "off" alone would count as nothing set.
    { k: "push_on", t: "topics", multi: true }, { k: "push_off", t: "topics", multi: true },
    { k: "report_notify", kind: "push", help: true },
    { k: "cheap_notify", kind: "push", help: true, test: "cheap" },
    { k: "cheap_when", t: "pick", opts: ["best", "all"], def: "best", when: "cheap_notify", help: true },
    { k: "cheap_from", t: "hours", to: "cheap_to", min: 5, max: 12, def: 8, when: "cheap_notify", help: true },
    { k: "cheap_to", t: "hours", part: true, min: 18, max: 23, def: 21, when: "cheap_notify" },
  ] },
];
// What is told on the phone, each with a switch: symbol, and whether it is on without a choice (as in push.py).
const TOPICS = { car: ["car", true], fault: ["warn", true], away: ["bag", true], run: ["power", true], more: ["gauge", true], less: ["sun", true], carcheck: ["road", true], pay: ["card", true], use: ["balance", false] };
// The sections with a page; the others stand on the page of the one they go into.
const CARDS = SECTIONS.filter((s) => !s.into);
// The pages behind the gear: address, and the group each stands in. "integration" is only a link.
const PAGES = [
  ["energy", [["grid", "haus"], ["sun", "pv"], ["balcony", "balkon"], ["forecast", "prognose"], ["tariff", "tarif"]]],
  ["devices", [["car", "auto"], ["loads", "geraete"]]],
  ["app", [["notify", "benachrichtigungen"], ["look", "darstellung"], ["voice", "sprachassistent"], ["archive", "zeitarchiv"], ["integration"], ["help", "hilfe"]]],
];
export const SETTINGS_SEG = "einstellungen";
const PATHS = Object.fromEntries(PAGES.flatMap(([, list]) => list).filter(([, path]) => path));
const PAGE_IDS = Object.keys(PATHS);
const EVERYONE = ["look", "voice", "help"]; // the rest is for admins
// The address of a page, or of the section inside another one's (the battery is on the sun's).
export const pageSeg = (id) => { const p = PATHS[SECTIONS.find((s) => s.id === id)?.into || id]; return p ? `${SETTINGS_SEG}/${p}` : SETTINGS_SEG; };
// Addresses from before the devices shared a page, in bookmarks and dashboards.
const MOVED = { verbraucher: "loads", schalten: "loads", startfenster: "loads" };
export const segPage = (seg) => PAGE_IDS.find((id) => pageSeg(id) === seg) || (seg.startsWith(`${SETTINGS_SEG}/`) && MOVED[seg.slice(SETTINGS_SEG.length + 1)]) || "";
export const pageName = (t, id) => (id === "archive" ? "Zeitarchiv" : t(CARDS.some((s) => s.id === id) ? `set.sec.${id}` : `set.page.${id}`));
// Power roles that feed the balance: one sensor may hold only one of them.
const METER_KEYS = ["grid_import_energy", "grid_export_energy", "battery_charge_energy", "battery_discharge_energy", "balcony_charge_energy", "balcony_discharge_energy"];
const ROLES = ["grid_power", "house_power", "pv_power", "battery_power", "balcony_pv", "balcony_power", "ev_power", "consumers"];
// A sign switch only comes along from the Energy dashboard together with its power sensor.
const PAIRED = { grid_invert: "grid_power", battery_invert: "battery_power", battery_soc: "battery_power" };
const FIELDS = Object.fromEntries(SECTIONS.flatMap((s) => s.fields.filter((f) => f.t !== "name").flatMap((f) => [[f.k, { ...f, section: s.id }],
  // The entity alternative of a number: its own key, shown inside the number's field.
  ...(f.ent ? [[`${f.k}_entity`, { k: `${f.k}_entity`, kind: f.ent, of: f.k, when: f.when, adv: f.adv, section: s.id }]] : [])])));

// Not an entity but entries of forecast integrations: its tile and dialog are in forecast.js.
FIELDS.forecast_sources = { k: "forecast_sources", multi: true, section: "forecast" };
// The forecasts of the balcony modules are an entity each, picked in the same style (tile "forecast|bank").
FIELDS.balcony_forecast = { k: "balcony_forecast", kind: "fcast", multi: true, section: "forecast", when: "balcony_pv" };
FIELDS.balcony_forecast_in = { k: "balcony_forecast_in", t: "seg", opts: ["own", "total"], section: "forecast", when: "balcony_forecast" };
// The switch a device gets for its task (devices.js): picked here, kept in switched.
FIELDS.dv_switch = { k: "dv_switch", tk: "swx_switch", kind: "onoff", section: "loads" };

export const SETTINGS_STYLE = `
.set{max-width:880px;margin:0 auto;display:grid;gap:16px}
.set .intro{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;margin:0}
.set .intro h2{margin:0;font-size:22px;font-weight:650}
.set .intro p{margin:0;font-size:14px;color:var(--mute)}.set .intro p.gap{color:var(--warnc)}
/* The pages: a grouped list at the side; a dot marks one with a gap. */
.set:not(.st-indlg){max-width:1160px;grid-template-columns:232px minmax(0,1fr);grid-template-rows:auto 1fr auto;gap:16px 22px}
.set:not(.st-indlg)>*{grid-column:2}.stn{align-self:start;position:sticky;top:calc(var(--hec-head,var(--header-height,56px)) + 14px);max-height:calc(100vh - var(--hec-head,var(--header-height,56px)) - 28px);overflow-y:auto;display:flex;flex-direction:column;gap:12px}
.set:not(.st-indlg)>.sthd{grid-column:1/-1;display:grid;gap:16px}
.set:not(.st-indlg)>.stn{grid-column:1;grid-row:2/span 2}
.set:not(.st-indlg)>.stc{grid-row:2}.set:not(.st-indlg)>.savebar{grid-row:3}
.stn section+section{border-top:1px solid var(--rule);padding-top:12px}
.stn h3{margin:0;padding:4px 12px 6px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--ink)}
.stn a{box-sizing:border-box;display:flex;align-items:center;gap:8px;min-height:40px;padding:6px 12px;border-radius:10px;color:var(--mute);font-size:14.5px;text-decoration:none}
.stn a:hover{background:var(--accent-soft);color:var(--ink)}
.stn a>span:not(.sr){flex:1;min-width:0;overflow-wrap:anywhere}
.stn a small,.stn a>svg,.stback,.stn .chp{display:none}
.stn a>i{flex:none;width:8px;height:8px;border-radius:50%;background:var(--warnc)}
.stn a[aria-current=page],.stn.index a.first{background:var(--accent);color:var(--accent-ink);font-weight:500}.stn a[aria-current=page]>i,.stn.index a.first>i{background:currentColor}
.stc{min-width:0;display:grid;gap:16px;align-content:start}.stc h3:focus{outline:none}
/* Narrow: the list of pages with what each is set to, or one page with the way back. */
:host([compact]) .set:not(.st-indlg){grid-template-columns:minmax(0,1fr);grid-template-rows:none;gap:16px}
:host([compact]) .set:not(.st-indlg)>*{grid-column:1;grid-row:auto}
:host([compact]) .set>.stn.index~.stc,:host([compact]) .set>.stn:not(.index),:host([compact]) .set:has(>.stn:not(.index))>.sthd{display:none}
:host([compact]) .stn{position:static;max-height:none;overflow:visible;gap:16px}
:host([compact]) .stn section,:host([compact]) .stn section+section{padding:0;border:1px solid var(--rule);border-radius:14px;background:var(--surface);overflow:hidden}
:host([compact]) .stn h3{padding:12px 16px 6px}
:host([compact]) .stn a,:host([compact]) .stn.index a.first{min-height:58px;padding:8px 14px 8px 16px;border-radius:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font-size:15px;font-weight:500}
:host([compact]) .stn a small{display:block;margin-top:1px;font-size:13px;font-weight:400;color:var(--mute)}
:host([compact]) .stn a>svg{display:block;flex:none;color:var(--faint);transform:rotate(-90deg)}:host([compact]) .stn a>i{display:none}
:host([compact]) .stn .chp{display:block;flex:none;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:600;color:var(--warnc);background:color-mix(in srgb,var(--warnc) 14%,transparent)}
:host([compact]) .stback{display:inline-flex;align-items:center;justify-self:start;min-height:44px;margin:-8px 0 -8px;color:var(--accent);font-weight:600;font-size:15px;text-decoration:none}
.set .card.sug{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:14px 16px;border:1px solid color-mix(in srgb,var(--accent) 35%,var(--rule));background:var(--accent-soft)}
.set .sug .sic{flex:none;width:36px;height:36px;border-radius:10px;display:grid;place-items:center;background:var(--surface);color:var(--accent)}
.set .sug>div{flex:1 1 220px;min-width:0;display:flex;flex-direction:column;gap:2px}
.set .sug span{font-size:14px;color:var(--mute)}
.set .sug .sugl,.set .sug .sugd{flex:1 1 100%;min-width:0;margin:0}.set .sug .sugl{padding:0;list-style:none}
.set .sugl li{display:flex;align-items:center;gap:12px;padding:9px 0;border-top:1px solid color-mix(in srgb,var(--accent) 20%,var(--rule))}
.set .sugl .n{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px;overflow-wrap:anywhere}
.set .sugl b{font-size:14px;font-weight:500;color:var(--ink)}.set .sugl small{font-size:13px;color:var(--mute)}.set .sugl small.id{font-size:12px}
.set .sug .sugl .v{flex:none;font-size:14px;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.set .card{padding:0;overflow:visible}
.set .shead{display:flex;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid var(--rule)}
.set .shead .sic{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 15%,transparent);color:var(--c)}
.set .shead .sic svg{width:18px;height:18px}
.set .shead h3{margin:0;font-size:16px;flex:1}
.set .shead small{color:var(--faint);font-size:13px}
/* A section is washed in its energy colour; its roles are tiles of one height. */
.set section.st-sec{padding:18px;background:radial-gradient(140% 120% at 0% 0%,color-mix(in srgb,var(--c) 17%,transparent),color-mix(in srgb,var(--c) 5%,transparent) 70%),var(--surface);border:1px solid color-mix(in srgb,var(--c) 32%,var(--rule))}
.st-sech{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 12px}
.st-sech h3{flex:1;margin:0;font-size:17px}
.st-sech:not(:last-child){margin-bottom:12px}
.st-ht{flex:1;display:flex;align-items:center;gap:4px;min-width:0}.st-ht h3{flex:0 1 auto;min-width:0}.st-ht h3:has(.st-fold){flex:1}.st-ht .info,.st-wbadd .info,.st-hx .info{flex:none;--hit:-8px}
.st-sec .st-hx{display:flex;align-items:center;gap:4px;margin:16px 0 8px}.st-sec .st-hx h4{margin:0}
.st-sech small{color:var(--faint);font-size:13px}
.st-sech small.gap{color:var(--warnc);font-weight:500}
.st-sec>p{margin:4px 0 12px;font-size:13.5px;color:var(--mute)}
.st-sec h4{margin:16px 0 8px;font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--mute)}
.st-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.st-gbtn{min-height:30px;padding:3px 12px;font-size:13px;align-self:center}
.set .f.st-name{max-width:420px;margin:12px 0 16px}
.st-fold{display:flex;align-items:center;gap:8px;width:100%;min-height:44px;margin:-10px 0;padding:0;border:0;background:none;color:inherit;font:inherit;text-align:left;cursor:pointer}
.st-fold svg{flex:none;color:var(--mute)}.st-fold[aria-expanded=false]>svg{transform:rotate(-90deg)}
.st-ic{display:grid;color:var(--c)}.st-ic svg{width:20px;height:20px}.st-fold .st-ic svg{color:inherit;transform:none}
.st-live{font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}.st-wbbar.st-unrm{margin:16px 0 0}
.st-wbb{margin-top:8px}.st-wbb>p{margin:4px 0 12px;font-size:13.5px;color:var(--mute)}
.st-wbbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:4px 0 8px}.st-wbbar .num.nm{flex:1 1 200px;max-width:320px}.st-wbbar .btn{min-height:40px}
.st-wbbar [data-act="wb-up"] svg{transform:rotate(180deg)}
.st-wbadd{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;margin:-4px 0 4px}.st-wbadd small{color:var(--mute);font-size:13px}
.st-gh{display:flex;align-items:center;flex-wrap:wrap;gap:2px 8px;margin:16px 0 8px;min-height:32px}
.st-gh svg{width:17px;height:17px;flex:none;color:var(--c)}
.set .st-sec .st-gh h4{margin:0}
.st-gh .n{font-size:12px;color:var(--faint);border:1px solid var(--rule);border-radius:99px;padding:0 7px}
.st-gh .s{flex:1;text-align:right;font-size:12.5px;color:var(--mute);font-variant-numeric:tabular-nums}
.st-gh .ib svg{color:var(--mute)}
.st-gempty{margin:0;font-size:13px;color:var(--faint)}
.st-gsug{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:0 0 12px;padding:12px 14px;border-radius:12px;background:var(--surface);border:1px solid var(--card-line);font-size:13.5px}
.st-gsug>span:first-child{flex:1;min-width:220px;display:flex;flex-direction:column;gap:2px;color:var(--mute)}
.st-gsug b{color:var(--ink)}
.st-gsug .acts{display:flex;gap:8px}
.st-chips{display:flex;flex-wrap:wrap;gap:8px}
.st-chip svg{width:16px;height:16px}
.st-chip[aria-pressed="true"]{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent);background:var(--accent-soft)}
.st-gnew{display:flex;gap:8px;margin-top:8px}
.st-gnew label{flex:1;min-width:0}
.st-gl{display:flex;align-items:center;gap:8px;min-height:46px;border-bottom:1px solid var(--rule)}
.st-gl>svg{width:18px;height:18px;flex:none;color:var(--gc,var(--use))}
.st-gl b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.st-gl small{color:var(--faint);font-size:12.5px}
.st-gl [data-gmove="-1"] svg{transform:rotate(180deg)}
.st-gl .ib:disabled{opacity:.3;cursor:default}
.st-tfh{display:flex;align-items:center;gap:8px;font-size:13.5px}
.st-tfh>span{flex:1;min-width:0}
.st-tf .st-tfh>span{white-space:nowrap}
/* Only the dates can clash, so only they are marked. */
.set .f.bad .st-tfr .num{border-color:var(--rule-strong);box-shadow:none}
.set .num.st-day{width:auto;flex:none}
.set .num.st-day input{width:auto;text-align:left}
.st-tf{display:flex;flex-direction:column;gap:8px;padding:10px 12px;border:1px solid var(--rule);border-radius:12px}
.st-gfs{display:flex;flex-direction:column;gap:8px;margin-top:14px}.st-gfs>b{font-size:13.5px;font-weight:600}
.st-gfw{display:grid;grid-template-columns:max-content minmax(0,1fr) auto minmax(0,1fr) auto;align-items:center;gap:8px}
.set .st-gfw .num.st-day{width:auto;min-width:0}.set .st-gfw .num.st-day input{width:100%;min-width:0}
.set .seg.st-gfq{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}.st-gfq button{padding-left:4px;padding-right:4px;white-space:nowrap}
@media(max-width:460px){.st-gfw{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr) auto}.st-gfw .seg{grid-column:1/-1;justify-self:start}}
.st-gfm{margin-top:14px}
.st-tfr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.st-tfr label{display:flex;flex-direction:column;gap:4px;min-width:0;font-size:12.5px;color:var(--mute)}
@media(max-width:460px){.st-tfr{grid-template-columns:1fr}.st-tfr label{flex-direction:row;align-items:center}.st-tfr label>span:first-child{flex:1}.st-tfr .num{flex:0 0 150px}}
.st-checks{display:flex;flex-direction:column}
.st-check{display:flex;align-items:center;gap:10px;min-height:44px;padding:4px 2px;border:0;border-bottom:1px solid var(--rule);background:none;font:inherit;color:var(--ink);text-align:left;cursor:pointer}
.st-check i{flex:none;width:18px;height:18px;border-radius:5px;border:1.5px solid var(--rule-strong);display:grid;place-items:center}
.st-check[aria-checked="true"] i{background:var(--accent);border-color:var(--accent)}
.st-check[aria-checked="true"] i::after{content:"";width:9px;height:5px;border:2px solid var(--accent-ink);border-top:0;border-right:0;transform:translateY(-1px) rotate(-45deg)}
.st-check>svg{width:18px;height:18px;flex:none;color:var(--mute)}
.st-check span{flex:1;min-width:0}
.st-check small{color:var(--faint);font-size:12.5px}
@media(max-width:860px){.st-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:620px){.st-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.set section.st-sec{padding:14px 12px}}
/* As tall as the content needs; the grid keeps a row at one height. */
.st-tile,.st-add{min-height:104px;min-width:0;border-radius:12px;font:inherit;color:var(--ink);cursor:pointer}
.st-tile{display:flex;flex-direction:column;padding:0;overflow:hidden;text-align:left;background:var(--surface);border:1px solid var(--card-line);box-shadow:var(--card-shadow)}
.st-tile:hover{border-color:var(--rule-strong)}
.st-tile.bad{border-color:var(--danger);box-shadow:0 0 0 1px var(--danger)}
.st-tile>i{flex:none;height:3px;background:var(--c)}
.st-body{flex:1;min-height:0;width:100%;display:flex;flex-direction:column;gap:5px;padding:10px 12px 11px}
.st-head{display:flex;align-items:flex-start;gap:7px}
.st-head svg{flex:none;width:18px;height:18px;color:var(--c)}
.st-head b{flex:1;min-width:0;font-size:13px;font-weight:600;line-height:1.3;hyphens:auto;overflow-wrap:break-word;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.st-foot{margin-top:auto;display:flex;flex-direction:column;gap:3px;min-width:0}
.st-val{font-size:19px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.st-val.st-long{font-size:14px;line-height:1.3;white-space:normal;overflow-wrap:break-word}
.st-val small{font-size:12px;font-weight:500;color:var(--faint)}.st-val small i{font-style:normal}
/* A device's amount of the day goes under the power, so it is never cut off. */
.st-val.st-wrap{white-space:normal}.st-val.st-wrap small{white-space:nowrap}
.st-val.st-day small{display:block;line-height:1.3}.st-val.st-day small i{display:none}
@media (max-width:600px){.set .intro h2{font-size:18px}.st-val{font-size:16px}.st-val.st-long{font-size:13px}.st-val small{font-size:11.5px}}
.st-meta{font-size:11.5px;color:var(--faint);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.st-meta.st-two{white-space:normal}
.st-meta.st-gap{color:var(--warnc);font-style:normal;font-weight:500}
.st-meta.st-err{color:var(--danger);font-style:normal;font-weight:500}
.st-add{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;padding:8px;text-align:center;background:none;border:1px dashed var(--rule-strong)}
.st-add span{width:28px;height:28px;border-radius:99px;display:grid;place-items:center;border:1px solid var(--rule);background:var(--surface-alt);color:var(--mute)}
.st-add span svg{width:17px;height:17px}
.st-add b{font-size:13px;font-weight:600;max-width:100%;overflow-wrap:break-word;hyphens:auto}
.st-add small{font-size:11.5px;color:var(--faint)}
.st-add:hover span{color:var(--accent);border-color:var(--accent)}
/* The dialog of one tile. Lists open in the flow, so the scrolling body never cuts them off. */
dialog.set-dlg{width:min(480px,calc(100vw - 24px));max-height:min(720px,calc(100dvh - 32px));padding:0;overflow:hidden;border:1px solid var(--rule-strong);border-top:3px solid var(--c);border-radius:14px;background:var(--surface);color:var(--ink);box-shadow:var(--lift)}
dialog.set-dlg[open]{display:flex;flex-direction:column}
dialog.set-dlg::backdrop{background:rgba(0,0,0,.35)}
.st-dh{display:flex;align-items:center;gap:8px;padding:8px 10px 2px 16px}
.st-dh .ib{margin-left:auto}
.st-dh h3{min-width:0;margin:0;font-size:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.set.st-indlg{display:flex;flex-direction:column;gap:12px;max-width:none;width:100%;margin:0;padding:6px 16px 12px;overflow:auto;min-height:0}
.st-indlg h4{margin:0 0 -4px;padding-top:10px;border-top:1px solid var(--rule);font-size:14px;font-weight:600}
.st-indlg .ep-pop{position:static;margin-top:4px;box-shadow:none}
.st-indlg .ep-pop ul{max-height:240px}
.st-df{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;padding:10px 16px;border-top:1px solid var(--rule)}
.st-df .st-rm{margin-right:auto}
/* Asked right under the X, where the eye is. */
.st-ask{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:8px;margin:6px 16px 4px;padding:10px 12px;border-radius:12px;background:color-mix(in srgb,var(--warnc) 16%,var(--surface))}
.st-ask p{flex:1 1 100%;margin:0;font-size:14px;font-weight:500;color:var(--ink)}
.set .fields{display:grid;gap:14px}
.set .f{min-width:0;display:flex;flex-direction:column;gap:6px}
.set .fl{display:flex;align-items:center;gap:2px;font-size:13px;font-weight:600;color:var(--mute);min-height:20px}
.set .fl em{font-style:normal;color:var(--danger);margin-left:2px}
.set .ferr{font-size:13px;color:var(--danger)}
.set .fl .seg{margin:-5px 0 -5px auto;padding:2px;border-radius:8px}
.set .fl .seg button{min-height:24px;padding:0 9px;font-size:12px;border-radius:6px}
.set .fnote{font-size:13px;color:var(--faint)}.set .zasel{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--rule-strong);border-radius:10px;min-height:36px;padding:5px 8px;max-width:100%;box-sizing:border-box}
.set .fnote.fb{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.set .fbi{width:7ch;padding:2px 6px;border:1px solid var(--rule-strong);border-radius:6px;background:var(--surface);color:var(--ink);font:500 13px var(--sans);text-align:right;font-variant-numeric:tabular-nums}
.set .fbi:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 20%,transparent)}
/* A switch sits at the end of its label row; the note says what it means. */
.set .fl .sw{margin:-6px 0 -6px auto;min-height:36px}
.set .fl .info+.sw,.set .fl>span+.sw{margin-left:auto}
.set .fnote.warn{color:var(--warnc)}
.set .f>.seg{align-self:flex-start}
.set .st-pick{display:grid;gap:8px;align-self:stretch}.set .st-pick button{display:grid;grid-template-columns:20px minmax(0,1fr);gap:10px;padding:11px 13px;border:1px solid var(--rule-strong);border-radius:12px;background:var(--surface);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.set .st-pick i{box-sizing:border-box;width:18px;height:18px;margin-top:1px;border:2px solid var(--rule-strong);border-radius:50%}.set .st-pick b{display:block;font-weight:500}.set .st-pick small{display:block;font-size:13px;color:var(--mute)}
.set .st-pick [aria-pressed=true]{border-color:var(--accent);background:var(--accent-soft)}.set .st-pick [aria-pressed=true] i{border:6px solid var(--accent)}.set .st-pick button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.set .st-hours{display:flex;align-items:center;gap:10px}.set .st-test{align-self:flex-start}
.set .st-who{display:grid;gap:8px;align-self:stretch}.set .st-who details{margin:0}.set .st-who details[open]>summary{margin-bottom:8px}.set .st-who details>label+label{margin-top:8px}
.set .st-who label{display:flex;align-items:center;gap:10px;min-height:44px;box-sizing:border-box;padding:6px 13px;border:1px solid var(--rule-strong);border-radius:12px;background:var(--surface);cursor:pointer}
.set .st-who label:has(:checked){border-color:var(--accent);background:var(--accent-soft)}.set .st-who label:has(:focus-visible){outline:2px solid var(--accent);outline-offset:2px}
.set .st-who input{flex:none;width:18px;height:18px;margin:0;accent-color:var(--accent)}.set .st-who span{min-width:0;overflow-wrap:anywhere}.set .st-who small{display:block;font-size:13px;color:var(--warnc)}
/* In two columns: four choices in one row are wider than the dialog. */
.st-indlg .f>.seg{display:grid;grid-template-columns:1fr 1fr;align-self:stretch}.st-indlg .f>.seg button{justify-content:center}
.st-indlg .f>.seg:has(>button:nth-child(3):last-child){grid-template-columns:repeat(3,1fr)}
.set .f.bad .ep-field,.set .f.bad .ep .chip,.set .f.bad .num{border-color:var(--danger);box-shadow:0 0 0 1px var(--danger)}
.ep{position:relative}
.set .f.numbad .ep-field{border-color:var(--rule-strong);box-shadow:none}.set .f.numbad .fbi{border-color:var(--danger);box-shadow:0 0 0 1px var(--danger)}
.ep-field{position:relative;display:flex;align-items:center;gap:10px;width:100%;min-height:48px;padding:4px 40px 4px 12px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.ep-field:hover{border-color:var(--mute)}
.ep-field .tx{flex:1;min-width:0;display:flex;flex-direction:column}
.ep-field .tx b{font-weight:500;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-field .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-field .ph{flex:1;color:var(--faint)}
.ep-field .chev{position:absolute;right:12px;top:50%;transform:translateY(-50%);color:var(--faint);display:grid;pointer-events:none}
.ep .clr{position:absolute;right:38px;top:24px;transform:translateY(-50%);width:30px;height:30px}
.ep.has .ep-field{padding-right:74px}
.ep-pop{position:absolute;z-index:5;left:0;right:0;top:calc(100% + 4px);background:var(--surface);border:1px solid var(--rule-strong);border-radius:12px;box-shadow:var(--lift);overflow:hidden}
.ep-pop .sb{display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid var(--rule);color:var(--faint)}
.ep-pop input{flex:1;min-width:0;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:15px;padding:6px 0}
.ep-pop ul{list-style:none;margin:0;padding:4px;max-height:280px;overflow:auto}
.ep-pop li{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;cursor:pointer}
.ep-pop li[aria-selected=true],.ep-pop li:hover{background:var(--surface-alt)}
.ep-pop li .tx{flex:1;min-width:0;display:flex;flex-direction:column}
.ep-pop li .tx b{font-weight:500;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-pop li .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-pop li .val{font-family:var(--sans);font-size:12px;color:var(--mute);white-space:nowrap;font-variant-numeric:tabular-nums}
.ep-pop .none{padding:14px;color:var(--faint);font-size:14px}
.chips{display:flex;flex-direction:column;gap:6px}
.chip{display:flex;align-items:center;gap:10px;padding:6px 6px 6px 12px;border:1px solid var(--rule);border-radius:10px;background:var(--surface-alt)}
.chip .tx{flex:1;min-width:0;display:flex;flex-direction:column}
.chip .tx b{font-weight:500;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip .nmi{width:100%;min-width:0;margin:-2px 0 0 -6px;padding:1px 5px;border:1px solid transparent;border-radius:6px;background:none;color:var(--ink);font:500 14px/1.35 var(--sans);text-overflow:ellipsis}
.chip .nmi::placeholder{color:var(--ink);opacity:1}
.chip .nmi:hover{border-color:var(--rule-strong)}
.chip .nmi:focus{outline:none;border-color:var(--accent);background:var(--surface);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 18%,transparent)}
.chip .nmi:focus::placeholder{color:var(--faint)}
.set .nmrow{display:flex;align-items:center;gap:10px;font-size:13px;color:var(--faint)}
.set .nmrow span{flex:none}
.set .nmf{flex:1;min-width:0;padding:4px 8px;border:1px solid var(--rule-strong);border-radius:8px;background:var(--surface);color:var(--ink);font:500 14px/1.35 var(--sans)}
.set .nmf::placeholder{color:var(--faint)}
.set .nmf:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 18%,transparent)}
.chip .nmw{display:flex;align-items:center;gap:2px;min-width:0}
.chip .nmw .pen{flex:none;display:grid;place-items:center;width:44px;height:44px;margin:-13px 0 -13px -13px;color:var(--mute);cursor:pointer}
.chip .nmw:hover .pen{color:var(--accent)}
.chip .nmi:focus+.pen{visibility:hidden}
.chip .nmi{field-sizing:content;width:auto;min-width:4ch;max-width:100%}
.set .num.nm input{font:500 15px var(--sans)}
.set .num.nm input::placeholder{color:var(--faint)}
.chip .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep .chip{min-height:48px;background:var(--surface);border-color:var(--rule-strong);padding-right:40px}
/* The clear and choose buttons of a chosen entity sit where the picker has them, so every X lines up. */
.ep .chip:has(.clr){padding-right:74px}
.ep .chip .ib[data-open]{position:absolute;right:2px;top:24px;transform:translateY(-50%)}
/* What the entity reads right now, below its field; updated in place while the dialog is open. */
.set .lv{display:block;font-variant-numeric:tabular-nums}.set .lv:empty{display:none}.set .lv b{font-weight:500;color:var(--ink)}.set .lv .warn b{color:inherit}.chips .lv{margin:4px 0 2px}
.symgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(40px,1fr));gap:4px}
.symk{height:40px;display:grid;place-items:center;padding:0;border-radius:8px;border:1px solid transparent;background:none;color:var(--ink);cursor:pointer}
.symk:hover{background:var(--surface-alt)}
.symk[aria-pressed=true]{border-color:var(--accent);background:var(--accent-soft);color:var(--accent)}
.symk svg{width:20px;height:20px}
.gpal{display:flex;flex-wrap:wrap;align-items:center;gap:9px}
.gpal .gsw{flex:none;width:30px;min-width:0;height:30px;min-height:0;border-radius:50%;padding:0;border:2px solid transparent;background:var(--c);cursor:pointer;position:relative;overflow:hidden}
.gpal .gsw[aria-pressed=true]{box-shadow:0 0 0 2px var(--surface),0 0 0 4px var(--c)}
.gpal .gsw.cust{background:conic-gradient(#e2725b,#e8b64a,#6fb04f,#3fae8c,#3b9ad9,#5e6ad2,#9460d6,#d6578a,#e2725b);box-shadow:none}
.gpal .gsw.cust.on{background:var(--c);box-shadow:0 0 0 2px var(--surface),0 0 0 4px var(--c)}
.gpal .gsw.cust input{position:absolute;inset:0;opacity:0;width:100%;height:100%;cursor:pointer}
.gpal .gsw.cust:focus-within{outline:2px solid var(--accent);outline-offset:2px}
.gpal .auto{height:30px;min-height:0;padding:0 12px;border-radius:15px;border:2px dashed var(--rule-strong);background:var(--surface);color:var(--mute);font:600 12.5px var(--sans);cursor:pointer}
@media (pointer:coarse){.gpal .gsw{width:44px;height:44px}.gpal .auto{height:44px;border-radius:22px}}
.gpal .auto[aria-pressed=true]{border-style:solid;border-color:var(--accent);color:var(--accent);background:var(--accent-soft)}
.st-indlg .symgrid+.btn,.st-indlg .symauto{align-self:flex-start}
.st-indlg .symauto[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}
.st-aw{display:flex;gap:10px;align-items:flex-start;padding:13px 15px;border-radius:14px;background:var(--surface-alt);line-height:1.4}.st-aw svg{flex:none;color:var(--accent)}.st-aw b,.st-aw small{display:block}.st-aw b{font-weight:600}.st-aw small{font-size:13.5px;color:var(--mute)}
.num{display:flex;align-items:center;min-height:48px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);padding:0 12px;gap:8px}
.num:focus-within{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.num input{flex:1;min-width:0;align-self:stretch;border:0;outline:0;background:transparent;color:var(--ink);font:500 16px var(--sans);font-variant-numeric:tabular-nums;padding:0}
.num span{color:var(--faint);font-size:14px;white-space:nowrap}
.sw{display:flex;align-items:center;gap:12px;min-height:48px;padding:0;border:0;background:transparent;color:var(--ink);font:inherit;font-size:15px;cursor:pointer;text-align:left}
.sw i{flex:none;position:relative;width:42px;height:24px;border-radius:12px;background:var(--rule-strong);transition:background .2s}
.sw i::after{content:"";position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.3);transition:transform .2s}
.sw[aria-checked=true] i{background:var(--accent)}.sw[aria-checked=true] i::after{transform:translateX(18px)}
.savebar{position:sticky;bottom:12px;z-index:4;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 12px 10px 18px;border-radius:14px;background:var(--ink);color:var(--page);box-shadow:var(--lift)}
.savebar span{flex:1;font-size:14px;min-width:12ch}
.savebar .btn{border-color:transparent}
@media(max-width:520px){.savebar{padding:12px}.savebar span{flex:1 0 100%}.savebar .btn{flex:1;justify-content:center}}
.savebar .btn:not(.primary){background:transparent;color:var(--page)}
.savebar .btn:not(.primary):hover{background:rgba(127,127,127,.25)}
.set .ro{padding:16px 18px;color:var(--mute)}
@media(prefers-reduced-motion:reduce){.sw i,.sw i::after{transition:none}}
${ARCHIVE_STYLE}${VOICE_STYLE}${ABOUT_STYLE}${FORECAST_STYLE}${DEVICES_STYLE}`;

export class SettingsView {
  /**
   * @param {HTMLElement} host  container inside the panel's shadow root
   * @param {object} ctx  { hass(), icon(k), t(key, params), toast(text), onSaved() }
   */
  constructor(host, ctx) {
    this.host = host;
    this.ctx = ctx;
    const kept = takeDraft();
    this.saved = kept?.saved || null;
    this.draft = kept?.draft || null;
    this.errors = {};
    this.openKey = null; // picker that is open: field key
    this.q = "";
    this.active = 0;
    this.busy = false;
    this.loadError = null;
    this.dlg = null; // the tile whose dialog is open
    this.page = document.createElement("div");
    this.modal = document.createElement("dialog");
    this.modal.className = "set-dlg";
    host.replaceChildren(this.page, this.modal);
    this.archive = new ArchiveCard(ctx, host);
    this.voice = new VoiceCard({ ...ctx, time: () => ctx.now(), changed: () => this._drawNav() });
    this.forecast = new ForecastTile(ctx, this);
    this.devices = new DevicesPage(this, { SWX, APX, FIELDS, sw: swField, ap: apField, cm: cmField });
    // Esc cancels, like the close button; a browser that closes on its own does the same.
    // "Advanced" stays as the user left it while the dialog redraws.
    this.modal.addEventListener("toggle", (e) => { if (this.dlg && e.target.matches?.("details.adv")) this.dlg.advOpen = e.target.open; }, true);
    this.modal.addEventListener("cancel", (e) => { e.preventDefault(); this._leaveDlg(); });
    // A browser lets a second Esc through to close the dialog on its own, without the question:
    // taking the key here means the native cancel never runs. An open picker handles Esc itself.
    this.modal.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || this.openKey || e.isComposing) return;
      e.preventDefault(); e.stopPropagation(); this._leaveDlg();
    });
    // The close event comes late: it may belong to the dialog before the one now open.
    this.modal.addEventListener("close", () => { if (this.dlg && !this.modal.open) { this._back = null; this._shut(false); } });
    host.addEventListener("click", (e) => this._click(e));
    host.addEventListener("input", (e) => this._input(e));
    host.addEventListener("keydown", (e) => this._key(e));
    // Close an open picker on any click outside it. In the dialog it stays: closing would move the
    // buttons away under the pointer.
    this._outside = (e) => {
      const path = e.composedPath();
      if (this.openKey && !this.dlg && !path.some((n) => n.classList?.contains("ep"))) this._close();
    };
    host.getRootNode().addEventListener("pointerdown", this._outside, { signal: ctx.signal });
    ctx.global(window, "pagehide", () => this._keep());
  }

  get hass() { const h = this.ctx.hass(); registry = h?.entities; return h; }

  // While a further wallbox's (or storage's) tile or dialog is drawn or edited, draft and errors are seen
  // through it: its ev_* fields stand for wb~id~ev_*, everything else is the house's as always.
  get draft() { return this._wbCtx && this._draft ? (this._dv ||= this._boxView(this._draft, this._wbCtx)) : this._draft; }
  set draft(v) { this._draft = v; this._dv = null; }
  get errors() { return this._wbCtx ? (this._erv ||= this._boxView(this._errors, this._wbCtx)) : this._errors; }
  set errors(v) { this._errors = v; this._erv = null; }

  _ctxWb(id) { this._wbCtx = id || null; this._dv = this._erv = null; }

  _as(id, fn) {
    const prev = this._wbCtx;
    this._ctxWb(id);
    try { return fn(); } finally { this._ctxWb(prev); }
  }

  _boxView(o, id) {
    const kind = unitKind(id), own = UNIT_KEYS[kind], pre = `${kind}~${id}~`, map = (k) => (own(k) ? pre + k : k);
    return new Proxy(o, {
      get: (t, k) => t[map(k)],
      set: (t, k, v) => { t[map(k)] = v; return true; },
      deleteProperty: (t, k) => { delete t[map(k)]; return true; },
      has: (t, k) => map(k) in t,
      ownKeys: (t) => {
        const keys = Reflect.ownKeys(t);
        return [...keys.filter((k) => typeof k !== "string" || (!own(k) && !k.startsWith(`${kind}~`))),
          ...keys.filter((k) => typeof k === "string" && k.startsWith(pre) && own(k.slice(pre.length))).map((k) => k.slice(pre.length))];
      },
      getOwnPropertyDescriptor: (t, k) => { const d = Reflect.getOwnPropertyDescriptor(t, map(k)); return d && { ...d, configurable: true }; },
    });
  }

  _wbName(id) {
    const list = this._draft?.wb_list || [];
    return this._draft?.[wbKey(id, "name")]?.trim() || this.t("set.wb.default", { n: list.indexOf(id) + 2 });
  }

  _units(kind) { return this._draft?.[`${kind}_list`] || []; }

  // A further wallbox's or storage's name.
  _unitName(id) {
    const x = STORES[unitKind(id)];
    if (!x) return this._wbName(id);
    const main = this._draft?.[unitKey(id, x.main)];
    return (main && this._shown(main)) || this.t(`set.${unitKind(id)}.default`, { n: this._units(unitKind(id)).indexOf(id) + 2 });
  }

  // What the other wallboxes and storages hold in a role the one in view has as well.
  _elsewhere(k) {
    const kind = Object.keys(UNIT_KEYS).find((x) => UNIT_KEYS[x](k)), cur = this._wbCtx && unitKind(this._wbCtx) === kind ? this._wbCtx : null;
    if (!kind) return [];
    return [null, ...this._units(kind)].filter((id) => id !== cur).flatMap((id) => this._as(id, () => (FIELDS[k] && this._visible(FIELDS[k]) ? [this.draft[k]].flat() : []))).filter(Boolean);
  }

  // The modules of every balcony plant.
  _plantPvs() { return this._as(null, () => [this.draft.balcony_pv, ...this._elsewhere("balcony_pv")].filter(Boolean)); }

  // What the settings add to the Zeitarchiv page; nothing without a Zeitarchiv.
  _sourceCard() {
    const s = SECTIONS.find((x) => x.id === "source");
    return s.fields.some((f) => this._visible(f)) ? this._section(s) : "";
  }

  // The cards of a page.
  _cards(s) {
    const own = s.id === "loads" ? (this.devices.orderShown() || this._autos("devices", "heat_pump") ? this._orderCard() : "") : s.id === "car" ? this._boxSections() : SECTIONS.filter((x) => x.into === s.id).map((x) => this._withStores(x)).join("");
    return this._withStores(s) + own;
  }

  _orderCard() {
    const t = this.t;
    return `<section class="card st-sec" id="sec-order" style="--c:var(--ret)" aria-labelledby="sh-order"><div class="st-sech">${this._headInfo(`<h3 id="sh-order">${esc(t("set.dv.order"))}</h3>`, this.devices.orderShown() ? t("set.dv.orderText") : "", t("set.dv.order"))}</div>`
      + (this.devices.orderShown() ? this.devices.orderBody() : "") + `${this._autos("devices", "heat_pump")}</section>`;
  }

  // The automations' switches: they take effect at once, also in the panel, and wait for no saving.
  _autos(...keys) {
    const t = this.t, on = this.ctx.autos(this._wbCtx);
    return keys.filter((k) => on[k] != null).map((k) => `<div class="st-auto"><span id="au-${k}">${esc(t(`set.auto.${k}`))}<small>${esc(t(`set.auto.${k}.${!on[k] ? "off" : k === "devices" && this.devices.orderShown() ? "onOrder" : "on"}`))}</small></span><button type="button" class="sw" role="switch" aria-checked="${!!on[k]}" data-auto="${k}" aria-labelledby="au-${k}"><i></i></button></div>`).join("");
  }

  _topicOn(k) { return TOPICS[k][1] ? !this.draft.push_off?.includes(k) : !!this.draft.push_on?.includes(k); }

  // The topics of the notices on the phone, as far as this home has what they are about; only with a recipient.
  _pushTopics() {
    const t = this.t, d = this.draft;
    if (!d.push_notify?.length) return "";
    const has = { car: d.ev_power, carcheck: d.ev_power, run: d.consumers?.length, more: d.consumers?.length, less: d.pv_power?.length || d.battery_soc || d.balcony_soc };
    return Object.entries(TOPICS).filter(([k]) => !(k in has) || has[k]).map(([k, [icon]]) => {
      const sub = k === "fault" && ![d.ev_fault, ...(d.wb_list || []).map((id) => d[wbKey(id, "ev_fault")])].some(Boolean) ? "set.push.faultMeter" : `set.push.${k}.sub`;
      return `<div class="st-auto" style="--c:var(--accent)">${this.v2 ? uiIcon(icon, 18) : ""}<span id="pu-${k}">${esc(t(`set.push.${k}`))}<small>${esc(t(sub))}</small></span><button type="button" class="sw" role="switch" aria-checked="${this._topicOn(k)}" data-topic="${k}" aria-labelledby="pu-${k}"><i></i></button></div>`;
    }).join("");
  }

  // The error of a field in words.
  _err(k) { return errText(this.t, this.errors[k], FIELDS[k]); }

  // A section, and for a kind of storage there may be several of: a card for each and the way to add one.
  // The first one's card goes with its sensor, as long as there are others.
  _withStores(s) {
    const kind = STORE_OF[s.id], list = kind ? this._units(kind) : [], t = this.t, x = STORES[kind];
    if (!kind || (!list.length && !this._draft[x.main])) return this._section(s);
    return (!list.length || this._draft[x.main] ? this._section(s) : "") + list.map((id) => this._storeSection(s, id)).join("")
      + (list.length < x.max ? `<div class="st-wbadd"><button type="button" class="btn" data-act="un-add" data-id="${kind}">${uiIcon("plus", 18)}${esc(t(`set.${kind}.add`))}</button>${info(esc(t(`set.${kind}.addText`)), t("set.help", { l: t(`set.${kind}.add`) }))}</div>` : "");
  }

  _storeSection(s, id) {
    return this._as(id, () => {
      const [txt, gap] = this._sum(s), html = this._storeBody(s, id).replaceAll(`data-tile="${s.id}|`, `data-tile="${s.id}@${id}|`).replaceAll('data-auto="', `data-store="${id}" data-auto="`).replace(/(id|aria-labelledby)="au-/g, `$1="au-${id}-`);
      return `<section class="card st-sec st-wb" id="sec-${s.id}-${id}" style="--c:var(--${s.color})" aria-labelledby="sh-${s.id}-${id}">${this._storeHead(s, id, txt, gap)}${this._foldBody(id, html)}</section>`;
    });
  }

  // The folding head of one of several storages: its name, what it has, and what it does right now.
  _storeHead(s, id, txt, gap) {
    const d = this.draft, soc = s.id === "balcony" ? d.balcony_soc : d.battery_soc, w = s.id === "balcony" ? d.balcony_power || d.balcony_pv : d.battery_power;
    const live = [w, w && soc].filter((x) => x && this.hass.states[x]).map((x) => this._val(x)).join(" · ");
    const auto = this.ctx.autos(id === s.id ? "" : id)[s.id === "balcony" ? "bank" : "battery"];
    const text = gap || auto == null ? txt : `${txt}, ${this.t(auto ? "set.sum.autoOn" : "set.sum.autoOff")}`;
    return `<div class="st-sech"><h3 id="sh-${id === s.id ? id : `${s.id}-${id}`}"><button type="button" class="st-fold" data-act="wb-fold" data-id="${id}" aria-expanded="${!this._folded.has(id)}" aria-controls="sb-${id}">${uiIcon("chev", 18)}<i class="st-ic">${s.id === "balcony" ? this.ctx.icon("balcony") : uiIcon("battery", 18)}</i><span>${esc(this._storeName(s, id))}</span></button></h3>`
      + `${live && !gap ? `<b class="st-live">${esc(live)}</b>` : ""}<small${gap ? ' class="gap"' : ""}>${esc(text)}</small></div>`;
  }

  // The name of the one in view.
  _storeName(s, id) { return id === s.id ? this._shown(this.draft[STORES[STORE_OF[s.id]].main]) : this._unitName(id); }

  _storeBody(s, id) {
    const t = this.t, kind = STORE_OF[s.id], main = this.draft[STORES[kind].main];
    return `${this._nameField(s, main)}${this._sectionBody(s)}<div class="st-wbbar st-unrm"><button type="button" class="btn st-rm" data-act="un-rm" data-id="${id}">${esc(t(`set.${kind}.remove`))}</button></div>`;
  }

  // A storage's one name, kept with its main sensor.
  _nameField(s, id) {
    const t = this.t;
    return id ? `<div class="f st-name"><span class="fl">${esc(t("set.nameLabel"))}</span><label class="num nm"><input data-nm="${esc(id)}" value="${esc(this.draft.names?.[id] || "")}" placeholder="${esc(this._name((s.id === "balcony" && this.draft.balcony_power) || id))}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.nameFor", { n: t(`set.sec.${s.id}`) }))}"></label></div>` : "";
  }

  // A further one: the smallest number not in use; its first tile opens.
  _addStore(kind) {
    const list = this._units(kind), x = STORES[kind];
    let n = 2;
    while (list.includes(`${kind}${n}`)) n++;
    const id = `${kind}${n}`;
    this._draft[`${kind}_list`] = [...list, id];
    this._fold(id, false);
    this.render();
    this._show(`${x.sid}@${id}|${SECTIONS.find((s) => s.id === x.sid).tiles[0].id}`);
  }

  // id: a further one's, or the section's for the first one, whose fields are then empty. Its name and extras go along.
  _removeStore(id) {
    const kind = STORE_OF[id] || unitKind(id), x = STORES[kind], first = id === x.sid, pre = first ? "" : `${kind}~${id}~`, d = this._draft, main = d[pre + x.main];
    this._fold(id, false); // its number may be used again
    if (!first) {
      d[`${kind}_list`] = this._units(kind).filter((u) => u !== id);
      if (!d[`${kind}_list`].length) delete d[`${kind}_list`];
    }
    for (const o of [d, this._errors]) for (const k of Object.keys(o)) if (first ? x.own(k) : k.startsWith(pre)) delete o[k];
    if (main) {
      if (d.names?.[main]) { const nm = { ...d.names }; delete nm[main]; this._set("names", Object.keys(nm).length ? nm : null); }
      if (kind === "bk") for (const field of Object.keys(PVX)) delete d[pvxKey(field, main)];
    }
    this.render();
    this.ctx.toast(this.t(`set.${kind}.removed`));
  }

  // The further wallboxes' cards, after the first one's, and the way to add one.
  _boxSections() {
    const d = this._draft, list = d.wb_list || [], t = this.t;
    return list.map((id) => this._boxSection(id)).join("")
      + (d.ev_power && list.length < WB_MAX ? `<div class="st-wbadd"><button type="button" class="btn" data-act="wb-add">${uiIcon("plus", 18)}${esc(t("set.wb.add"))}</button>${info(esc(t("set.wb.addText")), t("set.help", { l: t("set.wb.add") }))}</div>` : "");
  }

  // A wallbox folds up to its head: name and what is set up, or what is missing. The rest stays in
  // the page, only hidden, so a field the server refused is still found.
  // A heading with its explanation behind an "i" instead of a line of its own.
  _headInfo(head, text, name) {
    return text ? `<div class="st-ht">${head}${info(esc(text), this.t("set.help", { l: name }))}</div>` : head;
  }

  _foldHead(id, title, txt, gap, help) {
    const head = `<h3 id="sh-${id === "car" ? id : `car-${id}`}"><button type="button" class="st-fold" data-act="wb-fold" data-id="${id}" aria-expanded="${!this._folded.has(id)}" aria-controls="sb-${id}">${uiIcon("chev", 18)}<span>${title}</span></button></h3>`;
    return `<div class="st-sech">${this._headInfo(head, help, id === "car" ? this.draft.names?.[this.draft.ev_power] || this._carPh() : this._wbName(id))}<small${gap ? ' class="gap"' : ""}>${esc(txt)}</small></div>`;
  }

  _foldBody(id, html) { return `<div class="st-wbb" id="sb-${id}"${this._folded.has(id) ? " hidden" : ""}>${html}</div>`; }

  get _folded() { return (this._foldSet ||= readFolded()); }

  _fold(id, shut) {
    if (this._folded.has(id) === shut) return;
    if (shut) this._folded.add(id); else this._folded.delete(id);
    try { localStorage.setItem(FOLD_KEY, JSON.stringify([...this._folded])); } catch { /* no storage: until the page is left */ }
  }

  _boxSection(id) {
    const t = this.t, car = SECTIONS.find((s) => s.id === "car"), list = this._draft.wb_list || [], i = list.indexOf(id);
    return this._as(id, () => {
      const [txt, gap] = this._sum(car);
      const body = this._sectionBody(car).replaceAll('data-tile="car|', `data-tile="car@${id}|`);
      return `<section class="card st-sec st-wb" id="sec-car-${id}" style="--c:var(--ev)" aria-labelledby="sh-car-${id}">`
        + this._foldHead(id, `${i + 2}. <span>${esc(this._wbName(id))}</span>`, txt, gap, t("set.wb.text"))
        + this._foldBody(id, `<div class="st-wbbar">${this._nameInput(`car@${id}`, `<label class="num nm"><input data-wbname="${id}" value="${esc(this._draft[wbKey(id, "name")] || "")}" placeholder="${esc(t("set.wb.default", { n: i + 2 }))}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.wb.name"))}"></label>`)}`
        + (i > 0 ? `<button type="button" class="btn" data-act="wb-up" data-id="${id}">${uiIcon("chev", 16)}${esc(t("set.wb.up"))}</button>` : "")
        + `<button type="button" class="btn st-rm" data-act="wb-rm" data-id="${id}">${esc(t("set.wb.remove"))}</button></div>`
        + body) + "</section>";
    });
  }

  // The field for a name; the V2 design asks for it in a dialog.
  _nameInput(key, html) { return html; }

  // A new one: the smallest number not in use; its first tile opens.
  _addBox() {
    const list = this._draft.wb_list || [];
    let n = 2;
    while (list.includes(`wb${n}`)) n++;
    const id = `wb${n}`;
    this._draft.wb_list = [...list, id];
    this._fold(id, false);
    this.render();
    this._show(`car@${id}|power`);
  }

  _moveBox(id) {
    const list = [...(this._draft.wb_list || [])], i = list.indexOf(id);
    if (i < 1) return;
    [list[i - 1], list[i]] = [list[i], list[i - 1]];
    this._draft.wb_list = list;
    this.render();
    this.page.querySelector(`[data-act="wb-up"][data-id="${id}"]`)?.focus({ preventScroll: true });
  }

  _removeBox(id) {
    const pre = `wb~${id}~`;
    this._fold(id, false); // its number may be used again
    this._draft.wb_list = (this._draft.wb_list || []).filter((x) => x !== id);
    if (!this._draft.wb_list.length) delete this._draft.wb_list;
    for (const k of Object.keys(this._draft)) if (k.startsWith(pre)) delete this._draft[k];
    for (const k of Object.keys(this._errors)) if (k.startsWith(pre)) delete this._errors[k];
    this.render();
    this.ctx.toast(this.t("set.wb.removed"));
  }

  get t() { return this.ctx.t; }

  _label(k) { return this.t(`set.f.${FIELDS[k]?.tk || FIELDS[k]?.of || k}`); }

  // The field definitions of one PV system's extras, registered when first needed.
  _pvFields(id) {
    const bank = id === this.draft.balcony_pv && !!this.draft.balcony_power;
    return Object.entries(PVX).filter(([field]) => !bank || BANK_PVX.includes(field)).map(([field]) => pvxField(field, id));
  }

  // Below a PV system's sensor, or the balcony modules: what else can be told.
  _pvMore(id) {
    return `<h4>${esc(this.t(id === this.draft.balcony_pv ? "set.pvx.bank" : "set.pvx.title"))}</h4>${this._pvFields(id).map((f) => this._field(f)).join("")}`;
  }

  // A number with an entity alternative shows the picker while an entity is set or was chosen.
  _fromEntity(f) { return !!f.ent && (this.draft[`${f.k}_entity`] != null || !!this._entMode?.[f.k]); }

  get _locale() { return this.hass?.locale?.language || this.hass?.language || "de"; }

  async load() {
    this._loadVersion();
    this._loadVoice();
    if (!this._admin) { this.render(); return; }
    try {
      const r = await this.hass.callWS({ type: "home_energy_center/config" });
      const before = this.saved;
      this.saved = flatten(r.config || {});
      if (!this.draft) this.draft = structuredClone(this.saved);
      // What was not changed here follows the server, which also fills in defaults; own changes stay.
      else for (const k of new Set([...Object.keys(before || {}), ...Object.keys(this.saved)])) {
        if (JSON.stringify(this.draft[k]) !== JSON.stringify(before?.[k])) continue;
        if (k in this.saved) this.draft[k] = structuredClone(this.saved[k]); else delete this.draft[k];
      }
      this.loadError = null;
    } catch (err) {
      this.loadError = err?.message || String(err);
    }
    this._renderLoaded();
    this._openWanted();
    this.archive.load().then(() => this._refresh());
    this.forecast.load().then(() => this._refresh());
    // What the Energy dashboard already knows; offered for the empty fields only.
    try {
      this.suggestion = (await this.hass.callWS({ type: "home_energy_center/config/suggest" })).config || {};
    } catch {
      this.suggestion = {};
    }
    this._renderLoaded();
  }

  // An open dialog is left alone: redrawing it would take the focus out of the field in use.
  _renderLoaded() { if (this.dlg) this._renderPage(); else this.render(); }

  _empty(k) {
    const v = this.draft?.[k];
    return v == null || v === "" || (Array.isArray(v) && !v.length);
  }

  // Suggested fields that would fill a gap; a paired switch only with its sensor.
  get _sug() { return this._wbCtx ? {} : flatten(this.suggestion || {}); } // the dashboard knows the first wallbox only

  get _pending() {
    if (!this.draft) return [];
    const sug = this._sug, put = readHidden(), hidden = (k) => put.has(this._sugSig(k, sug));
    // Counters only for devices that are listed, or are about to be.
    const devices = this._empty("consumers") ? (!hidden("consumers") && sug.consumers) || [] : this.draft.consumers;
    const used = new Set(Object.entries(this.draft).filter(([k]) => k.startsWith("cm~")).map(([, v]) => v));
    // Only for fields that are there, or come with a sensor found as well: the counters of a battery need the battery.
    const shows = (f) => this._visible(f) || [f.when || []].flat().some((w) => this._empty(w) && sug[w] != null && !hidden(w));
    return Object.keys(sug).filter((k) => FIELDS[k] && sug[k] != null && !hidden(k) && shows(FIELDS[k]) && (FIELDS[k].dev ? devices.includes(FIELDS[k].dev) && this._empty(k) && !used.has(sug[k])
      : PAIRED[k] ? this._empty(PAIRED[k]) && sug[PAIRED[k]] && !hidden(PAIRED[k]) : this._empty(k)
      || (FIELDS[k].t === "num" && this.draft[k] === FIELDS[k].def && this.saved?.[k] == null)));
  }

  _sugSig(k, sug) { return `${k}=${JSON.stringify(sug[k])}`; }

  _hideSuggestion() {
    const sug = this._sug;
    localStorage.setItem(HIDE_KEY, JSON.stringify([...readHidden(), ...this._pending.map((k) => this._sugSig(k, sug))]));
    this.render();
  }

  _suggestCard() {
    const pending = this._pending, t = this.t, sug = this._sug;
    const keys = pending.filter((k) => !PAIRED[k] && !FIELDS[k].dev), meters = pending.filter((k) => FIELDS[k].dev).length;
    if (!keys.length && !meters) return "";
    const what = [...keys.map((k) => (Array.isArray(sug[k]) ? `${this._label(k)} (${sug[k].length})` : this._label(k))), ...(meters ? [t("set.sug.meters", { n: meters })] : [])].join(", ");
    const rows = this._sugRows(pending, sug); // shown open, they say it all
    return `<div class="card sug" role="region" aria-label="${esc(t("set.sug.title"))}"><span class="sic">${uiIcon("download", 20)}</span>`
      + `<div><b>${esc(t("set.sug.title"))}</b>${rows.startsWith("<details") ? `<span>${esc(what)}</span>` : ""}</div>`
      + `<button type="button" class="btn" data-act="sug-hide">${esc(t("set.sug.hide"))}</button>`
      + `<button type="button" class="btn primary" data-act="sug-apply">${esc(t("set.sug.apply"))}</button>${rows}</div>`;
  }

  // What would be taken over, one by one: the field and whose it is, the sensor and its reading. A long list is folded.
  _sugRows(pending, sug) {
    const t = this.t, rows = [];
    for (const k of pending) {
      const f = FIELDS[k], main = f.section === "battery" && k !== "battery_power" && (this.draft.battery_power || sug.battery_power);
      if (PAIRED[k] && k !== "battery_soc") continue; // a sign goes with its sensor
      const of = f.dev ? this._shown(f.dev) : f.section === "battery" ? (main && this.draft.names?.[main]) || t("set.sec.battery") : "";
      const name = of ? `${of}: ${this._label(k)}` : this._label(k);
      if (f.t === "num") { rows.push([name, "", "", `${Number(sug[k]).toLocaleString(this._locale)} ${unitText(f)}`]); continue; }
      for (const id of [sug[k]].flat()) rows.push([name, this._name(id), id, this._val(id)]);
    }
    const list = `<ul class="sugl">${rows.map(([n, sensor, id, v]) => `<li><span class="n"><b>${esc(n)}</b>${sensor ? `<small>${esc(sensor)}</small><small class="id">${esc(id)}</small>` : ""}</span><span class="v">${esc(v)}</span></li>`).join("")}</ul>`;
    return rows.length > 4 ? `<details class="more sugd"><summary>${esc(t("set.sug.details", { n: rows.length }))} ${uiIcon("chev", 16)}</summary>${list}</details>` : list;
  }

  _applySuggestion() {
    const keys = this._pending;
    const sug = this._sug;
    for (const k of keys) this._set(k, structuredClone(sug[k]));
    this.ctx.toast(this.t("set.sug.done", { n: keys.filter((k) => !PAIRED[k]).length }));
    this.render();
  }

  get dirty() {
    return !!this._draft && JSON.stringify(norm(this._draft)) !== JSON.stringify(norm(this.saved || {}));
  }

  // ---------- rendering ----------

  render() {
    this._renderPage();
    this._renderDialog();
    // Focus the search only when the picker itself caused this render (open, pick, keys).
    if (this.openKey && this._focusPick) {
      this._focusPick = false;
      const input = this.host.querySelector(".ep-pop input");
      input?.focus();
      input?.setSelectionRange(this.q.length, this.q.length);
    }
  }

  // The line under the title: what is missing, and where.
  _intro() {
    const t = this.t, title = `<h2>${esc(t("settings"))}</h2>`;
    if (!this._admin) return `${title}<p>${esc(t("set.adminOnly"))}</p>`;
    if (!this.draft) return title;
    const gaps = SECTIONS.flatMap((s) => [[s, this._sum(s)], ...this._units(STORE_OF[s.id]).map((id) => [s, this._as(id, () => this._sum(s)), id])]).filter(([, [, gap]]) => gap).map(([s, [txt], id]) => `${id ? this._unitName(id) : t(`set.sec.${["sun", "loads"].includes(s.into) && s.id !== "battery" ? s.into : s.id}`)}: ${txt}`);
    return `${title}<p${gaps.length ? ' class="gap"' : ""}>${esc(gaps.length ? t("set.status.gaps", { list: gaps.join("; ") }) : t("set.status.ok"))}</p>`;
  }

  get _admin() { return !!this.hass?.user?.is_admin; }

  // Set up, or still chosen as the source of the balance (to be able to go back).
  get _archivePage() { return this.archive.shown || !!this._draft && !!this._sourceCard(); }

  // The pages this user gets, in their groups; Zeitarchiv only where it is set up.
  _groupsOfPages() {
    return PAGES.map(([g, list]) => [g, list.map(([id]) => id).filter((id) => (this._admin ? id !== "archive" || this._archivePage : EVERYONE.includes(id)))]).filter(([, list]) => list.length);
  }

  get pages() { return this._groupsOfPages().flatMap(([, list]) => list).filter((id) => PATHS[id]); }

  // The page in the address; "" is the list, beside which a wide window shows the first page.
  get _at() { const id = this.ctx.page(); return id && (this._admin || EVERYONE.includes(id)) ? id : ""; }
  get _first() { return this._groupsOfPages()[0][1][0]; }
  get _open() { return this._at || this._first; }

  // [text, gap] of a page: the sections sharing it, the gap first, else what is set up.
  _pageSum(s) {
    const sums = [s, ...SECTIONS.filter((x) => x.into === s.id)].map((x) => this._sum(x)), none = this.t("set.sum.optional");
    if (s.id === "loads") return sums.find(([, g]) => g) || [this.devices.sum() || this.t("set.none"), false];
    if (s.id === "car") for (const id of this._draft.wb_list || []) sums.push(this._as(id, () => this._sum(s)));
    for (const x of [s, ...SECTIONS.filter((y) => y.into === s.id)]) for (const id of this._units(STORE_OF[x.id])) sums.push(this._as(id, () => this._sum(x)));
    const gap = sums.find(([, g]) => g);
    if (gap) return gap;
    // Several balcony plants: which ones.
    if (s.id === "balcony" && this._units("bk").length) return [[this._draft.balcony_pv && this._shown(this._draft.balcony_pv), ...this._units("bk").map((id) => this._unitName(id))].filter(Boolean).join(", "), false];
    return [[...new Set(sums.map(([x]) => x).filter((x) => x !== none))].join(", ") || this.t("set.none"), false];
  }

  // The V2 design gives every page a symbol.
  _pageIcon() { return ""; }

  _nav() {
    const t = this.t, base = this.ctx.base(), at = this._at, first = this._first;
    const row = (id) => {
      const s = CARDS.find((x) => x.id === id), ext = id === "integration";
      const [txt, gap] = s ? (this.draft ? this._pageSum(s) : ["", false]) : [ext ? t("set.page.integrationSub") : id === "archive" ? this.archive.summary : id === "look" ? this.ctx.lookSum() : id === "voice" ? this.voice.summary : this._version ? t("ab.version", { v: this._version }) : t("ab.help"), false];
      return `<a href="${ext ? "/config/integrations/integration/home_energy_center" : `${esc(base)}/${pageSeg(id)}`}"${ext ? "" : ` data-page="${id}"`}${id === first ? ' class="first"' : ""}${id === at ? ' aria-current="page"' : ""}>${this._pageIcon(id)}<span>${esc(id === "balcony" && this._units("bk").length ? t("set.bk.many") : pageName(t, id))}${ext ? " ↗" : ""}<small>${esc(txt)}</small></span>`
        + `${gap ? `<i aria-hidden="true"></i><b class="chp" aria-hidden="true">${esc(t("set.check1"))}</b><span class="sr">, ${esc(t("set.gap"))}</span>` : ""}${uiIcon("chev", 18)}</a>`;
    };
    return this._groupsOfPages().map(([g, list]) => `<section aria-labelledby="sn-${g}"><h3 id="sn-${g}">${esc(t(`set.nav.${g}`))}</h3>${list.map(row).join("")}</section>`).join("");
  }

  // Called with every update of the panel: another page in the address is drawn and starts at its top.
  sync() {
    const autos = JSON.stringify([null, ...Object.keys(STORES).flatMap((k) => this._units(k))].map((id) => this.ctx.autos(id)));
    if (this._autoSeen !== autos) { this._autoSeen = autos; this._refresh(); }
    const was = this._shownPage, at = this._at;
    if (was == null || was === at || !this.page.querySelector(".stn")) return;
    const inside = this.page.contains(this.host.getRootNode().activeElement);
    this._renderPage();
    window.scrollTo(0, 0);
    if (!inside) return;
    // The entry in the side list, or on a phone the page's heading and, back in the list, the row it came from.
    const link = this.page.querySelector(`[data-page="${at || was}"]`), el = link?.offsetParent ? link : this.page.querySelector(".stc h3");
    el?.focus({ preventScroll: true });
    if (!at) el?.scrollIntoView({ block: "nearest" });
  }

  async _loadVersion() {
    if (this._version) return;
    try { this._version = (await this.hass.callWS({ type: "manifest/get", integration: "home_energy_center" })).version; } catch { return; }
    if (this._open === "help" && !this.dlg) this._renderPage(); else this._drawNav();
  }

  _loadVoice() { this.voice.render(); this.voice.load().then(() => this._drawNav()); }

  // A file to attach to a bug report.
  async _diagnostics(btn) {
    btn.disabled = true;
    try {
      const r = await this.hass.callWS({ type: "home_energy_center/diagnostics" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }));
      a.download = `home-energy-center-${this.t("ab.diagFile")}-${r.created.slice(0, 10)}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (err) {
      this.ctx.toast(this.t("ab.diagFail", { e: err?.message || err }), true);
    }
    btn.disabled = false;
    if (btn.isConnected && !this.host.getRootNode().activeElement) btn.focus({ preventScroll: true });
  }

  _drawNav() { const nav = this.page.querySelector(".stn"); if (nav) this._as(null, () => morph(nav, this._nav())); }

  // New readings: the tiles change in place, so focus, clicks and scroll stay.
  _refresh() { this._as(null, () => this._refresh1()); }

  _refresh1() {
    if (!this.draft || this.dlg || this.busy || !this.page.querySelector(".stn")) return;
    morph(this.page.querySelector(".intro"), this._intro());
    morph(this.page.querySelector(".stn"), this._nav());
    const s = CARDS.find((x) => x.id === this._open);
    if (!s && this._open !== "archive") return;
    const box = document.createElement("template");
    box.innerHTML = s ? this._cards(s) : this._sourceCard();
    // The Zeitarchiv answers after the page is drawn: its card comes or goes.
    if (!s && !!box.content.firstChild !== !!this.page.querySelector("#sec-source")) { this._renderPage(); return; }
    for (const card of box.content.children) {
      const el = card.id && this.page.querySelector(`#${card.id}`);
      if (el) morph(el, card.innerHTML);
    }
  }

  // Called with every state change in Home Assistant: at most once a second, and only for chosen entities.
  live() {
    if (this._liveT || !this.draft) return;
    this._liveT = setTimeout(() => {
      this._liveT = null;
      if (!this.draft || !this.host.isConnected) return;
      if (this.dlg) { this._liveNotes(); return; }
      const now = Object.values(this.draft).flat().filter((v) => typeof v === "string").map((id) => this.hass.states[id]);
      if (this._seen?.length === now.length && now.every((st, i) => st === this._seen[i])) return;
      this._seen = now;
      this._refresh();
    }, 1000);
  }

  // An open dialog gets only its notes rewritten, so focus, typing and an open list stay as they are.
  _liveNotes() {
    for (const el of this.modal.querySelectorAll("[data-note]")) {
      const html = this._noteText(el.dataset.note, el.dataset.nk);
      if (el._html !== html) { el._html = html; el.innerHTML = html; }
    }
  }

  _renderPage() { this._as(null, () => this._renderPage1()); }

  _renderPage1() {
    const h = this.page, t = this.t, at = this._at, open = this._open, s = CARDS.find((x) => x.id === open);
    const note = (text) => `<div class="card ro">${esc(text)}</div>`;
    let body = "";
    if (s) body = this.loadError ? note(t("set.loadFail", { e: this.loadError })) : !this.draft ? note(t("set.loading")) : this._cards(s);
    else if (open === "archive") body = this.loadError ? note(t("set.loadFail", { e: this.loadError })) : this.draft ? this._sourceCard() : "";
    else if (open === "help") body = aboutPage(t, this.ctx.logo, [this._version && t("ab.version", { v: this._version }), this.hass?.config?.version && `Home Assistant ${this.hass.config.version}`], this._admin);
    const bar = this.draft && (this.dirty || this.busy);
    h.innerHTML = `<div class="set">
      <div class="sthd"><div class="intro">${this._intro()}</div>${this.draft && (!at || at === this._first) ? this._suggestCard() : ""}</div>
      <nav class="stn${at ? "" : " index"}" aria-label="${esc(t("settings"))}">${this._nav()}</nav>
      <div class="stc"><a class="stback" href="${esc(this.ctx.base())}/${SETTINGS_SEG}" data-page="">‹ ${esc(t("settings"))}</a>${body}</div>
      ${bar ? `<div class="savebar" role="region" aria-label="${esc(t("set.unsaved"))}"><span>${esc(t(this.busy ? "set.saving" : "set.unsaved"))}<small style="display:block;opacity:.75;font-size:12px">${esc(t("set.saveHint"))}</small></span><button type="button" class="btn" data-act="reset"${this.busy ? " disabled" : ""}>${esc(t("set.discard"))}</button><button type="button" class="btn primary" data-act="save"${this.busy ? " disabled" : ""}>${uiIcon("check", 18)}${esc(t("set.save"))}</button></div>` : ""}
    </div>`;
    // Both apply at once instead of waiting to be saved: elements of their own that survive renders.
    const own = { look: this.ctx.top, archive: this.archive.el, voice: this.voice.el }[open];
    // Its answers are those of the moment the page is opened.
    if (open === "voice" && this._shownPage !== at) this._loadVoice();
    if (own) h.querySelector(".stc").insertBefore(own, h.querySelector("#sec-source"));
    h.querySelector(".stc h3")?.setAttribute("tabindex", "-1");
    this._shownPage = at;
  }

  // The tiles of one section.
  _sectionBody(s) {
    const t = this.t;
    if (s.id === "loads") return this.devices.body();
    if (s.list) {
      return `<div class="st-grid">${(this.draft[s.list] || []).map((id) => this._deviceTile(s, id)).join("")}${this._addTile(`${s.id}|+`, t(`set.tile.add.${s.list}`), t("set.tile.pick"))}</div>`;
    }
    if (!s.groups) return `<div class="st-grid">${s.tiles.map((x) => this._tile(s, x)).join("")}</div>`;
    const groups = s.groups.map((g) => {
      const tiles = s.tiles.filter((x) => x.grp === g).map((x) => this._tile(s, x)).join("");
      return [g, g === "fcsun" ? this.forecast.rows() : tiles && `<div class="st-grid">${tiles}</div>${g === "push" ? this._pushTopics() : ""}`];
    }).filter(([, html]) => html);
    const auto = s.id === "battery" ? this._autos("battery") : s.id === "balcony" ? this._autos("bank") : "";
    // A single part needs no heading (the balcony without a storage).
    return groups.map(([g, html]) => `${groups.length > 1 ? this._maybe(`set.gtext.${s.id}.${g}`) ? `<div class="st-hx"><h4>${esc(t(`set.grp.${g}`))}</h4>${info(esc(t(`set.gtext.${s.id}.${g}`)), t("set.help", { l: t(`set.grp.${g}`) }))}</div>` : `<h4>${esc(t(`set.grp.${g}`))}</h4>` : ""}${html}`).join("") + auto;
  }

  _section(s) {
    const t = this.t, d = this.draft, [txt, gap] = s.id === "loads" ? this._pageSum(s) : this._sum(s), many = s.id === "car" && !!d.ev_power;
    const title = many ? `1. <span>${esc(d.names?.[d.ev_power] || this._carPh())}</span>` : esc(t(s.id === "sun" ? "set.grp.sun" : `set.sec.${s.id}`));
    // The first wallbox has the head of the others; its name is the car's, as everywhere in the panel.
    const bar = many ? `<div class="st-wbbar">${this._nameInput("car", `<label class="num nm"><input data-nm="${esc(d.ev_power)}" value="${esc(d.names?.[d.ev_power] || "")}" placeholder="${esc(this._carPh())}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.f.ev_name"))}"></label>`)}</div>` : "";
    const kind = STORE_OF[s.id];
    if (kind && this._units(kind).length) {
      return `<section class="card st-sec st-wb" id="sec-${s.id}" style="--c:var(--${s.color})" aria-labelledby="sh-${s.id}">${this._storeHead(s, s.id, txt, gap)}${this._foldBody(s.id, this._storeBody(s, s.id))}</section>`;
    }
    const plant = kind ? this._nameField(s, d[STORES[kind].main]) : "";
    const help = t(`set.text.${s.id}`), body = `${bar}${plant}${this._sectionBody(s)}`;
    return `<section class="card st-sec" id="sec-${s.id}" style="--c:var(--${s.color})" aria-labelledby="sh-${s.id}">`
      + (many ? this._foldHead("car", title, txt, gap, help) : `<div class="st-sech">${this._headInfo(`<h3 id="sh-${s.id}">${title}</h3>`, help, t(s.id === "sun" ? "set.grp.sun" : `set.sec.${s.id}`))}<small${gap ? ' class="gap"' : ""}>${esc(txt)}</small></div>`)
      + (many ? this._foldBody("car", body) : body) + "</section>";
  }

  // ---------- groups of devices ----------

  _groups() { return this.draft.groups || []; }

  // The group a listed device is in, or null.
  _groupOf(id) {
    const g = this.draft.group_of?.[id];
    return this._groups().some((x) => x.id === g) ? g : null;
  }

  _members(gid) { return (this.draft.consumers || []).filter((id) => this._groupOf(id) === gid); }

  _assign(ids, gid) {
    const of = { ...(this.draft.group_of || {}) };
    for (const id of ids) if (gid) of[id] = gid; else delete of[id];
    this._set("group_of", Object.keys(of).length ? of : null);
  }

  // A group by this name: the one that already has it, or a new one. Returns its id.
  _addGroup(name, ids = [], icon = null) {
    const n = name.trim().slice(0, 40);
    if (!n) return null;
    let g = this._groups().find((x) => sameName(x.name, n));
    if (!g) {
      if (this._groups().length >= MAX_GROUPS) { this.ctx.toast(this.t("set.g.full", { n: MAX_GROUPS }), true); return null; }
      g = { id: newId(), name: n, icon: icon || this.ctx.groupIcon(n, ids[0] && this._symOf(ids[0])) };
      this._set("groups", [...this._groups(), g]);
    }
    this._assign(ids, g.id);
    return g.id;
  }

  _editGroup(gid, change) { this._set("groups", this._groups().map((g) => (g.id === gid ? { ...g, ...change } : g))); }

  _removeGroup(gid) {
    this._assign(this._members(gid), null);
    this._set("groups", this._groups().filter((g) => g.id !== gid));
  }

  _symOf(id) { return this.draft.icons?.[id] || this.ctx.sym("consumers", id); }

  _suggestedGroups() {
    return GROUP_SUG.map(([key, syms, icon]) => ({ name: this.t(`set.g.sug.${key}`), icon, ids: (this.draft.consumers || []).filter((id) => syms.includes(this._symOf(id))) }))
      .filter((g) => g.ids.length > 1);
  }

  // While there are no groups yet: the ones the symbols suggest.
  _groupHint(ids) {
    const t = this.t, sug = ids.length > 2 && !localStorage.getItem(GROUP_HIDE_KEY) ? this._suggestedGroups() : [];
    return sug.length ? `<div class="st-gsug"><span><b>${esc(t("set.g.sugTitle"))}</b>${esc(t("set.g.sugText", { list: sug.map((g) => `${g.name} (${t("set.sum.devices", { n: g.ids.length })})`).join(", ") }))}</span>`
      + `<span class="acts"><button type="button" class="btn" data-act="g-hide">${esc(t("set.g.sugNo"))}</button><button type="button" class="btn primary" data-act="g-sug">${esc(t("set.g.sugYes"))}</button></span></div>` : "";
  }

  // The heading of a group in the list, with what it draws.
  _groupHead(name, list, icon, gid, n = list.length) {
    return `<div class="st-gh">${icon ? this.ctx.icon(icon) : ""}<h4>${esc(name)}</h4><span class="n">${n}</span><span class="s">${esc(this._groupSum(list))}</span>`
      + (gid ? `<button type="button" class="ib" data-tile="loads|g:${esc(gid)}" aria-haspopup="dialog" aria-label="${esc(this.t("set.g.edit", { n: name }))}">${uiIcon("pen", 16)}</button>` : "") + "</div>";
  }

  // What the devices of a group draw now, and their kWh where every one of them has a counter.
  _groupSum(ids) {
    if (!ids.length) return "";
    const watts = ids.map((id) => {
      const st = this.hass.states[id], n = Number(st?.state);
      return st && Number.isFinite(n) ? n * ({ kW: 1000, MW: 1e6 }[unitOf(st)] || 1) : null;
    }).filter((w) => w != null);
    const out = watts.length ? [`${Math.round(watts.reduce((a, w) => a + w, 0)).toLocaleString(this._locale)} W`] : [];
    const kwh = ids.map((id) => (this.draft[cmKey(id)] && this.draft[cmKey(id)] === this.saved?.[cmKey(id)] ? this.ctx.energy(id) : null));
    if (kwh.every(Boolean)) {
      const sum = (k) => kwh.reduce((a, x) => a + (x[k] || 0), 0);
      out.push(this.t("set.cm.today", { v: this.ctx.kwh(sum("today")) }), this.t("set.g.month", { v: this.ctx.kwh(sum("month"), 0) }));
    }
    return out.join(" · ");
  }

  // In a device's dialog: which group it belongs to, or a new one.
  _groupField(id) {
    const t = this.t, cur = this._groupOf(id);
    const chip = (gid, name, icon) => `<button type="button" class="btn st-chip" data-gpick="${esc(gid)}" data-id="${esc(id)}" aria-pressed="${(cur || "") === gid}">${icon ? this.ctx.icon(icon) : ""}${esc(name)}</button>`;
    return `<div class="f" role="group" aria-label="${esc(t("set.group"))}"><span class="fl">${esc(t("set.group"))}</span>`
      + `<div class="st-chips">${chip("", t("grp.none"), null)}${this._groups().map((g) => chip(g.id, g.name, g.icon || "plug")).join("")}</div>${this._newGroupRow(id)}</div>`;
  }

  _newGroupRow(id = "") {
    const t = this.t;
    return `<div class="st-gnew"><label class="num nm"><input data-gnew="${esc(id)}" maxlength="40" spellcheck="false" autocomplete="off" placeholder="${esc(t("set.g.newPh"))}" aria-label="${esc(t("set.g.new"))}"></label>`
      + `<button type="button" class="btn" data-act="g-add">${esc(t("set.g.add"))}</button></div>`;
  }

  _createGroup() {
    const input = this.modal.querySelector("[data-gnew]"), id = input?.dataset.gnew;
    if (!input || !this._addGroup(input.value, id ? [id] : [])) { input?.focus(); return; }
    this.render();
    this.modal.querySelector("[data-gnew]")?.focus();
  }

  // ---------- earlier tariffs ----------

  _day(iso) { return new Date(`${iso}T12:00`).toLocaleDateString(this._locale, { day: "numeric", month: "short", year: "numeric" }); }

  // The newest tariff as a row of the list: what applies now, to start from.
  _newestRates() {
    const d = this.draft, row = {};
    for (const k of RATES) {
      const st = this.hass.states[d[`${k}_entity`]], n = Number(st?.state), unit = unitOf(st).replace(/\s/g, "").toLowerCase();
      // A price sensor with statistics knows its own past: a number here would cover it up.
      if (st && k === "price" && st.attributes.state_class) continue;
      const v = st && Number.isFinite(n) ? Math.round(n * (/^(ct|cent|c)\//.test(unit) ? 1 : unit.endsWith("/mwh") ? 0.1 : 100) * 100) / 100 : d[k] ?? FIELDS[k].def;
      if (v != null) row[k] = v;
    }
    return row;
  }

  _tariffChange() {
    const d = this.draft;
    this._set("tariffs", [{ ...(d.tariff_from ? { from: d.tariff_from } : {}), ...this._newestRates() }, ...(d.tariffs || [])]);
    d.tariff_from = isoDay(new Date());
  }

  _tariffOlder() {
    const all = this.draft.tariffs, { from, ...rest } = all[all.length - 1];
    this._set("tariffs", [...all, rest]);
  }

  _tariffList() {
    const t = this.t, all = this.draft.tariffs || [], full = all.length >= MAX_TARIFFS;
    const day = (attr, v, name) => `<label class="num st-day"><input type="date" ${attr} value="${esc(v || "")}" aria-label="${esc(name)}"></label>`;
    const row = (r, i) => `<div class="st-tf" role="group" aria-label="${esc(t("set.tf.row", { n: i + 1 }))}"><div class="st-tfh"><span>${esc(t("set.tf.from"))}</span>${day(`data-tf="${i}" data-tk="from"`, r.from, t("set.tf.from"))}`
      + `<button type="button" class="ib" data-tfrm="${i}" aria-label="${esc(t("set.tf.remove"))}">${uiIcon("close", 18)}</button></div>`
      + (r.from || i < all.length - 1 ? "" : `<span class="fnote">${esc(t("set.tf.oldest"))}</span>`)
      + `<div class="st-tfr">${RATES.map((k) => `<label><span>${esc(t(`set.tf.${k}`))}</span><span class="num"><input type="number" inputmode="decimal" data-tf="${i}" data-tk="${k}" min="0" max="${FIELDS[k].max}" step="0.01" value="${esc(r[k] ?? "")}" placeholder="–"><span>${esc(FIELDS[k].unit)}</span></span></label>`).join("")}</div></div>`;
    return (all.length ? `<div class="st-tfh"><span>${esc(t("set.tf.newest"))}</span>${day("data-tfnew", this.draft.tariff_from, t("set.tf.newest"))}</div>${all.map(row).join("")}` : `<span class="fnote">${esc(t("set.tf.none"))}</span>`)
      + `<div class="st-chips"><button type="button" class="btn add" data-act="tf-change"${full ? " disabled" : ""}>${uiIcon("plus", 18)}${esc(t("set.tf.change"))}</button>`
      + (all.length ? `<button type="button" class="btn add" data-act="tf-older"${full ? " disabled" : ""}>${uiIcon("plus", 18)}${esc(t("set.tf.older"))}</button>` : "") + "</div>"
      + (all.length ? `<span class="fnote">${esc(t("set.tf.then"))}</span>` : "");
  }

  // ---------- grid fee by the time of day (§14a module 3) ----------

  _gfNew() { return { st: null, ht: null, nt: null, vat: 19, quarters: [1, 2, 3, 4], windows: [], from: isoDay(new Date()) }; }

  _gfPut(change) {
    const cur = this.draft.grid_fee || this._gfNew(), next = { ...cur, ...change };
    for (const k of ["st", "ht", "nt", "vat", "from"]) if (next[k] == null || next[k] === "") delete next[k];
    this._set("grid_fee", next);
  }

  _gfReading(x) {
    const t = this.t, n = (v) => Number(v).toLocaleString(this._locale, { maximumFractionDigits: 2 });
    // The range of the fees, and the windows by their hours ("NT 0–6, HT 17–20").
    const fees = ["nt", "st", "ht"].map((k) => x[k]).filter((v) => v != null);
    const hm = (v) => (clockText(v) !== v ? clockText(v).replace(":00", "") : v?.endsWith(":00") ? String(Number(v.slice(0, 2))) : v || "?");
    const span = (w) => `${t(`set.gf.short.${w.level}`)} ${hm(w.from)}–${hm(w.to)}`;
    return { val: fees.length ? `${n(Math.min(...fees))}–${n(Math.max(...fees))} ct` : t("set.gf.empty"), two: true, meta: (x.windows || []).map(span).join(", ") || t("set.gf.noWin") };
  }

  _gridFee() {
    const t = this.t, x = this.draft.grid_fee || this._gfNew();
    const num = (k, max = 100) => `<label><span>${esc(t(`set.gf.${k}`))}</span><span class="num"><input type="number" inputmode="decimal" data-gf="${k}" min="0" max="${max}" step="0.01" value="${esc(x[k] ?? "")}" placeholder="–"><span>${k === "vat" ? "%" : "ct/kWh"}</span></span></label>`;
    const time = (i, k, v) => `<label class="num st-day"><input type="time" data-gfw="${i}" data-gk="${k}" value="${esc(v || "")}" aria-label="${esc(t(`set.gf.${k}`))}"></label>`;
    const win = (w, i) => `<div class="st-gfw" role="group" aria-label="${esc(t("set.gf.win", { n: i + 1 }))}">`
      + `<span class="seg">${["ht", "nt"].map((lv) => `<button type="button" data-gfw="${i}" data-gk="level" data-v="${lv}" aria-pressed="${w.level === lv}">${esc(t(`set.gf.${lv}`))}</button>`).join("")}</span>`
      + time(i, "from", w.from) + `<span aria-hidden="true">–</span>` + time(i, "to", w.to)
      + `<button type="button" class="ib" data-gfrm="${i}" aria-label="${esc(t("set.gf.remove"))}">${uiIcon("close", 18)}</button></div>`;
    const q = new Set(x.quarters || [1, 2, 3, 4]);
    return `<div class="st-tfr">${num("ht")}${num("st")}${num("nt")}</div><span class="fnote">${esc(t("set.gf.net"))}</span>`
      + `<div class="st-gfs"><b>${esc(t("set.gf.windows"))}</b>${(x.windows || []).map(win).join("") || `<span class="fnote">${esc(t("set.gf.noWin"))}</span>`}`
      + `<div class="st-chips"><button type="button" class="btn add" data-act="gf-add"${(x.windows || []).length >= 8 ? " disabled" : ""}>${uiIcon("plus", 18)}${esc(t("set.gf.add"))}</button></div></div>`
      + `<div class="st-gfs"><b id="gfq">${esc(t("set.gf.quarters"))}</b><span class="seg st-gfq" role="group" aria-labelledby="gfq">${[1, 2, 3, 4].map((k) => `<button type="button" data-gfq="${k}" aria-pressed="${q.has(k)}">${esc(t(`set.gf.q${k}`))}</button>`).join("")}</span><span class="fnote">${esc(t("set.gf.qNote"))}</span></div>`
      + `<div class="st-tfr st-gfm">${num("vat")}<label><span>${esc(t("set.gf.from"))}</span><span class="num st-day"><input type="date" data-gf="from" value="${esc(x.from || "")}"></span></label></div>`;
  }

  // The colour a group shows: its own (lightened in the dark theme like the dashboard does) or the consumer colour.
  _gcol(g) { return /^#[0-9a-f]{6}$/i.test(g.color || "") ? `color-mix(in srgb,${g.color} calc(100% - var(--gl,0%)),#fff)` : "var(--use)"; }

  // All groups: their order, a way into each, and a new one.
  _groupList() {
    const t = this.t, all = this._groups();
    const move = (g, by, off) => `<button type="button" class="ib" data-gmove="${by}" data-g="${esc(g.id)}"${off ? " disabled" : ""} aria-label="${esc(t(by < 0 ? "set.g.up" : "set.g.down", { n: g.name }))}">${uiIcon("chev", 16)}</button>`;
    const rows = all.map((g, i) => `<div class="st-gl" style="--gc:${this._gcol(g)}">${this.ctx.icon(g.icon || "plug")}<b>${esc(g.name)}</b><small>${esc(t("set.sum.devices", { n: this._members(g.id).length }))}</small>`
      + move(g, -1, i === 0) + move(g, 1, i === all.length - 1)
      + `<button type="button" class="ib" data-tile="loads|g:${esc(g.id)}" aria-label="${esc(t("set.g.edit", { n: g.name }))}">${uiIcon("pen", 16)}</button></div>`).join("");
    return `<div class="f">${rows || `<p class="fnote">${esc(t("set.g.nothing"))}</p>`}</div>`
      + `<div class="f"><span class="fl">${esc(t("set.g.new"))}</span>${this._newGroupRow()}</div>`;
  }

  // One group: name, symbol and its devices.
  _groupForm(g) {
    const t = this.t;
    const boxes = (this.draft.consumers || []).map((id) => {
      const of = this._groupOf(id), other = of && of !== g.id ? this._groups().find((x) => x.id === of).name : null;
      return `<button type="button" class="st-check" role="checkbox" aria-checked="${of === g.id}" data-gdev="${esc(id)}"><i aria-hidden="true"></i>${this.ctx.icon(this._symOf(id))}<span>${esc(this._shown(id))}</span>${other ? `<small>${esc(t("set.g.in", { n: other }))}</small>` : ""}</button>`;
    }).join("");
    return `<div class="f"><span class="fl">${esc(t("set.g.name"))}</span><label class="num nm"><input data-gname="${esc(g.id)}" value="${esc(g.name)}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.g.name"))}"></label></div>`
      + `<div class="f" role="group" aria-label="${esc(t("set.sym"))}"><span class="fl">${esc(t("set.sym"))}</span><div class="symgrid">${this.ctx.symKeys("consumers").map((x) => `<button type="button" class="symk" data-gsym="${x}" data-g="${esc(g.id)}" aria-pressed="${g.icon === x}" title="${esc(t(`sym.${x}`))}" aria-label="${esc(t(`sym.${x}`))}">${this.ctx.icon(x)}</button>`).join("")}</div></div>`
      + `<div class="f" role="group" aria-label="${esc(t("set.g.color"))}"><span class="fl">${esc(t("set.g.color"))}</span><div class="gpal">`
      + `<button type="button" class="auto" data-gcol="" data-g="${esc(g.id)}" aria-pressed="${!g.color}">${esc(t("set.g.auto"))}</button>`
      + GROUP_COLORS.map(([n, c]) => `<button type="button" class="gsw" data-gcol="${c}" data-g="${esc(g.id)}" aria-pressed="${(g.color || "").toLowerCase() === c.toLowerCase()}" title="${esc(t(`set.gc.${n}`))}" aria-label="${esc(t(`set.gc.${n}`))}" style="--c:color-mix(in srgb,${c} calc(100% - var(--gl,0%)),#fff)"></button>`).join("")
      + `<label class="gsw cust${/^#[0-9a-f]{6}$/i.test(g.color || "") && !GROUP_COLORS.some((x) => x[1].toLowerCase() === g.color.toLowerCase()) ? " on" : ""}" title="${esc(t("set.g.custom"))}" style="--c:color-mix(in srgb,${esc(g.color || "#2e9e6b")} calc(100% - var(--gl,0%)),#fff)"><input type="color" data-gcolin="${esc(g.id)}" value="${esc(g.color || "#2e9e6b")}" aria-label="${esc(t("set.g.custom"))}${/^#[0-9a-f]{6}$/i.test(g.color || "") && !GROUP_COLORS.some((x) => x[1].toLowerCase() === g.color.toLowerCase()) ? ` ${esc(g.color)}` : ""}"></label></div></div>`
      + `<div class="f" role="group" aria-label="${esc(t("set.g.devices"))}"><span class="fl">${esc(t("set.g.devices"))}</span><div class="st-checks">${boxes}</div></div>`;
  }

  // Opens a group's dialog, asked for from outside the settings; waits for the settings to be there.
  openGroup(gid) {
    this._wantGroup = gid;
    this._openWanted();
  }

  _openWanted() {
    if (this._wantTile && this.draft && !this.dlg) { const key = this._wantTile; this._wantTile = null; this._show(key); return; }
    const gid = this._wantGroup;
    if (!gid || !this.draft || this.dlg || !this._groups().some((g) => g.id === gid)) return;
    this._wantGroup = null;
    this._show(`loads|g:${gid}`);
  }

  // From another page: this tile's dialog, as soon as the page stands.
  openTile(key) { if (this.draft && !this.dlg) this._show(key); else this._wantTile = key; }

  // The fields of a tile that apply right now.
  _fields(tile) { return tile.keys.filter((k) => !(tile.id === "lock" && k === tile.shared && !this.draft.battery_hold)).map((k) => FIELDS[k]).filter((f) => this._visible(f)); }

  // What a tile with several fields says as a whole, instead of the reading of its first one.
  _says(key) {
    const d = this.draft, t = this.t, val = (k) => this._reading(k)?.val, [sid, id] = key.split("|");
    if (id === "meters") {
      const kwh = ["charge", "discharge"].map((x) => {
        const st = this.hass.states[d[`${sid}_${x}_energy`]], n = Number(st?.state), f = { Wh: 0.001, kWh: 1, MWh: 1000 }[unitOf(st)];
        return st && f && Number.isFinite(n) && st.state !== "" ? Math.round(n * f).toLocaleString(this._locale) : "–";
      });
      return { val: `${kwh.join(" / ")} kWh`, meta: t("set.tile.inout") };
    }
    if (key === "battery|lock") return { val: t("set.tile.ready"), long: true, two: true, meta: t(d.battery_hold ? "set.tile.lockHold" : "set.tile.lockCar") };
    if (key === "battery|gridcharge") return { val: t("set.tile.gridTo", { w: val("battery_charge_power"), p: val("battery_charge_max_soc") }), long: true, two: true, meta: t("set.tile.gridFrom", { v: val("battery_spread") }) };
    if (key === "balcony|control") return { val: t("set.tile.ready"), long: true, two: true, meta: t(d.balcony_mode ? "set.tile.outMode" : "set.tile.outOnly") };
    if (key === "car|startstop") return { val: t("set.tile.ready"), long: true, two: true, meta: t("set.tile.delays", { a: d.ev_start_delay ?? 1, b: d.ev_stop_delay ?? 3 }) };
    if (key === "notify|push") return { val: d.push_notify.map((id) => this._name(id)).join(", "), long: true, two: true, meta: t(d.push_night ? "set.push.hoursNight" : "set.push.hours", { a: d.push_from ?? 8, b: d.push_to ?? 21 }) };
    if (key === "notify|report") return { val: this._name(d.report_notify), long: true, two: true, meta: t("set.push.weekly") };
    if (key === "notify|cheap") return { val: this._name(d.cheap_notify), long: true, two: true, meta: val("cheap_when") };
    if (key === "grid|away") { const kind = awayKind(d.away_entity, this.hass.states[d.away_entity]); return { val: this._name(d.away_entity), long: true, two: true, meta: kind === "cal" ? (d.away_word ? t("aw.set.word", { w: d.away_word }) : t("aw.set.every")) : kind === "per" ? t("aw.set.after", { n: d.away_after ?? 24 }) : t(`aw.set.${kind || "sw"}`) }; }
    if (key === "car|fallback") return { ...this._reading("ev_on_stop"), long: true, two: true, meta: t(d.ev_failsafe ? "set.tile.failYes" : "set.tile.failNo") };
    return null;
  }

  _stored(k) { return !this._empty(k) || !this._empty(`${k}_entity`); }

  // A field that applies and is needed, but holds nothing.
  _missing(f) { return !!(f.req || f.need || (f.needs && this.draft[f.needs])) && !this._stored(f.k); }

  // A chosen entity that Home Assistant does not know (any more).
  _gone(k) {
    return [k, `${k}_entity`].some((x) => FIELDS[x]?.kind && [this.draft[x]].flat().some((id) => id && !this.hass.states[id] && !this._svc(id)));
  }

  // The keys of what belongs to one listed system or device, or to the balcony modules.
  _extraKeys(id) { return [...Object.keys(PVX).map((field) => pvxKey(field, id)), cmKey(id), ...Object.keys(SWX).map((field) => swKey(field, id)), ...Object.keys(APX).map((field) => apKey(field, id))]; }

  // What a tile says about one field: {val, meta}, or null while there is nothing to say.
  _reading(k) {
    const f = FIELDS[k], d = this.draft, t = this.t;
    if (f.t === "num") {
      const ent = d[`${k}_entity`];
      if (ent) return { val: this._val(ent), meta: this._name(ent), id: ent };
      const v = d[k] ?? f.def;
      return v == null ? null : { val: `${Number(v).toLocaleString(this._locale, { maximumFractionDigits: 2 })} ${unitText(f)}`, meta: t("set.tile.fixed") };
    }
    if (f.t === "pick") return { val: t(`set.seg.${k}.${d[k] ?? f.def}`), meta: "" };
    if (f.t === "hours") return { val: t("hour", { h: d[k] ?? f.def }), meta: "" };
    if (f.t === "seg") return { val: t(`set.seg.${f.tk || k}.${d[k] ?? f.def}`), meta: k === "balance_source" ? t("set.tile.src") : "", long: k === "balance_source" };
    if (f.t === "bool" || f.t === "zaentry") return null;
    if (f.t === "gridfee") return d.grid_fee ? this._gfReading(d.grid_fee) : null;
    if (f.t === "tariffs") return d.tariffs?.length ? { val: t("set.tf.n", { n: d.tariffs.length }), meta: t("set.tf.since", { d: d.tariff_from ? this._day(d.tariff_from) : "–" }) } : null;
    const id = f.multi ? d[k]?.[0] : d[k];
    if (!id) return null;
    // A button, script or calendar has no reading worth showing: its name says more.
    if (/^(button|input_button|script|calendar|notify)\./.test(id)) return { val: this._name(id), meta: id, id, long: true };
    return { ...this._say(k, id), meta: this._name(id), id };
  }

  // A state in the words of its role: "on" alone does not say what is on. What it cannot read stays as it is.
  _say(k, id) {
    const st = this.hass.states[id], t = this.t, plain = { val: this._val(id) };
    if (!st || ["unavailable", "unknown"].includes(st.state)) return plain;
    // A weather entity's state is the sky; what the Home Energy Center reads is its temperature.
    const temp = k === "ev_weather" && id.startsWith("weather.") ? Number(st.attributes.temperature ?? NaN) : NaN;
    if (Number.isFinite(temp)) return { val: `${temp.toLocaleString(this._locale, { maximumFractionDigits: 1 }).replace("-", "−")} ${st.attributes.temperature_unit || "°C"}` };
    // With a phase switch the Home Energy Center picks the phases itself; the state of the moment is no setting.
    if (k === "ev_phase_switch") return { val: t("set.tile.ph.both"), long: true };
    const read = { ev_connected: [plugState, "plug"], ev_enable: [onOff, "en"], ev_fault: [onOff, "fault"] }[k], v = read?.[0](st);
    return v == null ? plain : { val: t(`set.tile.${read[1]}.${v ? "on" : "off"}`), long: read[1] !== "plug" };
  }

  // The text of a key, or null where there is none.
  _maybe(key) { const v = this.t(key); return v === key ? null : v; }

  // What an empty optional tile is good for; "Optional" where nothing more is said.
  _opt(s, tile) { return this._maybe(`set.opt.${s.id}.${tile.id}`) || this.t("set.tile.optional"); }

  _tile(s, tile) {
    const fields = this._fields(tile);
    if (!fields.length) return "";
    const d = this.draft, t = this.t, key = `${s.id}|${tile.id}`;
    const icon = tile.ui ? uiIcon(tile.ui, 18) : this.ctx.icon(tile.icon);
    const extra = tile.keys.includes("balcony_pv") && d.balcony_pv ? this._extraKeys(d.balcony_pv) : [];
    const err = [...fields.flatMap((f) => [f.k, `${f.k}_entity`]), ...extra].find((k) => this.errors[k]);
    let name = t(`set.tile.${s.id}.${tile.id}`);
    // The car goes by its own name once it has one.
    if (tile.id === "car_soc" && d.ev_soc) name = d.names?.[d.ev_power] || this._carDevice() || name;
    // A number with a default (the surcharge) alone does not make an optional tile set up.
    if (tile.opt && !err && !tile.keys.some((k) => k !== tile.shared && FIELDS[k].def == null && FIELDS[k].t !== "bool" && this._stored(k))) return this._addTile(key, tile.add ? t(`set.tile.add.${tile.id}`) : name, this._opt(s, tile), icon);
    // The first field speaks for the tile; where any of them may (any), the first one that is set.
    const main = tile.any || tile.opt ? fields.find((f) => this._stored(f.k)) || fields.find((f) => f.def != null) || fields[0] : fields[0];
    let r = this._reading(main.k);
    if (r) r = this._says(key) || r;
    const gap = fields.some((f) => this._missing(f)) ? (fields.find((f) => this._missing(f)).kind ? "set.tile.pick" : "set.tile.missing") : [...fields.map((f) => f.k), ...extra].some((k) => this._gone(k)) ? "set.tile.gone" : null;
    // Nothing chosen and nothing needed: an open place, not a finished tile.
    if (!r && !err && !gap) return tile.start ? this._addTile(key, t(`set.tile.add.${tile.id}`), t("set.tile.pick")) : this._addTile(key, name, this._opt(s, tile), icon);
    const sub = tile.sub && r && this._visible(FIELDS[tile.sub]) && this._reading(tile.sub);
    const meta = err ? ["st-err", errText(t, this.errors[err], FIELDS[err])] : gap ? ["st-gap", t(gap)] : r ? sub ? ["st-two", t(`set.tile.sub.${tile.sub}`, { v: sub.val })] : [r.two ? "st-two" : "", r.meta] : ["", ""];
    return this._tileHtml({ key, icon, name, r, err, meta });
  }

  _tileHtml({ key, icon, name, r, err, meta }) {
    return `<button type="button" class="st-tile${err ? " bad" : ""}" data-tile="${esc(key)}" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${icon}<b>${esc(name)}</b></span>`
      + `<span class="st-foot">${r ? `<span class="st-val${r.long ? " st-long" : ""}">${esc(r.val)}</span>` : ""}<span class="st-meta ${meta[0]}"${r?.id ? ` title="${esc(r.id)}"` : ""}>${esc(meta[1])}</span></span></span></button>`;
  }

  // A listed PV system or device as a tile of its own.
  _deviceTile(s, id) {
    // Only this list's own extras: the same sensor may be a consumer and an appliance.
    const own = "pvx~";
    const t = this.t, bad = this.errors[s.list] || Object.keys(this.errors).find((k) => (own && k.startsWith(own) && k.endsWith(`~${id}`)) || (s.list === "consumers" && k === cmKey(id)));
    const counted = s.list === "consumers" && this.draft[cmKey(id)] && this.draft[cmKey(id)] === this.saved?.[cmKey(id)] ? this.ctx.energy(id) : null;
    const gone = !bad && this._deviceGone(id);
    // A PV system says how large it is and where its forecast comes from.
    const peak = this.draft[pvxKey("peak_kw", id)], fc = this.forecast.data ? this.forecast.names(id) : "";
    const how = [peak && `${Number(peak).toLocaleString(this._locale)} kWp`, fc && t("set.tile.fc", { n: fc })].filter(Boolean).join(" · ") || id;
    const msg = bad ? errText(t, this.errors[s.list] || this.errors[bad], FIELDS[bad]) : gone ? t("set.tile.gone") : counted ? t("set.cm.month", { v: this.ctx.kwh(counted.month, 0) }) : how;
    return this._deviceHtml({ key: `${s.id}|=${id}`, id, icon: this.ctx.icon(this.draft.icons?.[id] || this.ctx.sym(s.list, id)), name: this._shown(id), val: this._val(id), bad, gone, counted, msg });
  }

  _deviceHtml({ key, icon, name, val, bad, gone, counted, msg }) {
    const t = this.t;
    return `<button type="button" class="st-tile${bad ? " bad" : ""}" data-tile="${esc(key)}" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${icon}<b>${esc(name)}</b></span>`
      + `<span class="st-foot"><span class="st-val${counted ? " st-day" : ""}">${esc(val)}${counted ? ` <small><i>· </i>${esc(t("set.cm.today", { v: this.ctx.kwh(counted.today) }))}</small>` : ""}</span><span class="st-meta${bad ? " st-err" : gone ? " st-gap" : ""}">${esc(msg)}</span></span></span></button>`;
  }

  _deviceGone(id) { return !this.hass.states[id] || this._extraKeys(id).some((k) => this._gone(k)); }

  _addTile(key, name, sub, icon) {
    return `<button type="button" class="st-add" data-tile="${esc(key)}" aria-haspopup="dialog"><span>${icon || uiIcon("plus", 17)}</span><b>${esc(name)}</b><small>${esc(sub)}</small></button>`;
  }

  // [text, gap]: what is set up, as a short list, or the first gap that keeps something from working.
  _sum(s) {
    const d = this.draft, n = (k) => (d[k] || []).length, t = this.t;
    const list = (...xs) => [xs.filter(Boolean).join(", ") || t("set.sum.optional"), false];
    const fields = s.fields.filter((f) => !f.multi && this._visible(f)), miss = fields.find((f) => this._missing(f));
    if (miss) return [t("set.sum.miss", { l: this._label(miss.k) }), true];
    const dev = s.list && (d[s.list] || []).find((id) => this._deviceGone(id));
    const gone = s.fields.find((f) => f.k !== s.list && this._visible(f) && this._gone(f.k))?.k;
    if (dev || gone) return [t("set.sum.gone", { l: dev ? this._shown(dev) : this._label(gone) }), true];
    if (s.id === "balcony" && d.balcony_pv && this._extraKeys(d.balcony_pv).some((k) => this._gone(k))) return [t("set.sum.gone", { l: this._shown(d.balcony_pv) }), true];
    if (s.id === "grid") return list(t("set.sum.grid"), d.house_power && t("set.sum.house"), (d.grid_import_energy || d.grid_export_energy) && t("set.sum.meters"));
    if (s.id === "notify") return list(d.push_notify?.length && t("set.grp.push"), d.report_notify && t("set.tile.notify.report"), d.cheap_notify && t("set.tile.notify.cheap"));
    if (s.id === "source") return list(this._reading("balance_source").val);
    if (s.id === "sun") return list(n("pv_power") && t("set.sum.pv", { n: n("pv_power") }));
    if (s.id === "battery") return d.battery_power ? list(t("set.sum.bat", { x: this._reading("battery_capacity")?.val || "" }).trim(), (d.battery_charge_energy || d.battery_discharge_energy) && t("set.sum.meters")) : list();
    if (s.id === "balcony") return d.balcony_pv ? list(t(d.balcony_power ? "set.sum.storage" : "set.sum.noStorage"), d.balcony_power && this._reading("balcony_capacity")?.val, d.balcony_power && d.balcony_output && t("set.sum.ctl"), (d.balcony_charge_energy || d.balcony_discharge_energy) && t("set.sum.meters")) : list();
    if (s.id === "forecast") {
      if (this.forecast.data && [null, ...this._units("bk")].some((id) => this._as(id, () => this.forecast.bankIn()) === "ask")) return [t("fc.ask"), true];
      return list((d.forecast_sources?.length || d.balcony_forecast || this._elsewhere("balcony_forecast").length) && t("fc.sun"), d.ev_weather && t("set.tile.forecast.weather"), d.workday && t("set.tile.forecast.workday"), d.ev_co2 && "CO₂");
    }
    if (s.id === "car") {
      if (!d.ev_power) return list();
      return list(t("set.sum.box"), t("set.sum.car"), d.ev_current && d.ev_enable && t("set.sum.ctl"));
    }
    if (s.id === "loads") return list(n("consumers") && t("set.sum.devices", { n: n("consumers") }));
    if (s.id === "appliances") return list(n("appliances") && t("set.sum.devices", { n: n("appliances") }));
    if (s.id === "heatpump") return list((d.hp_boost || d.hp_block) && t("set.sum.hp"));
    if (s.id === "switched") {
      const bare = (d.switched || []).find((id) => this._empty(swKey("power", id)));
      return bare ? [t("set.sum.needPower", { l: this._shown(bare) }), true] : list(n("switched") && t("set.sum.devices", { n: n("switched") }));
    }
    const price = d.price_entity ? t("set.sum.priceSensor") : `${Number(d.price ?? 30).toLocaleString(this._locale, { maximumFractionDigits: 2 })} ct/kWh`;
    return list(price, d.tariffs?.length && t("set.sum.past"), d.dynamic_price_entity && t("set.sum.dyn"), d.offer_price != null && t("set.sum.offer"));
  }

  // ---------- the dialog of a tile ----------

  // What "Remove" clears in a role's dialog: the first tile of a part takes the whole part with it,
  // the values behind it are kept for when it is added again. Required roles and bare defaults stay.
  _removal(tile) {
    if (tile.keys.some((k) => FIELDS[k].req)) return null;
    const keys = tile.start ? tile.keys.slice(0, 1) : tile.keys.filter((k) => k !== tile.shared);
    if (!keys.some((k) => (FIELDS[k].def == null && !this._empty(k)) || !this._empty(`${k}_entity`))) return null;
    return tile.start ? keys : keys.flatMap((k) => (FIELDS[k].ent ? [k, `${k}_entity`] : [k]));
  }

  // What a tile key stands for: a role tile, one listed sensor ("=id") or the choice of a new one ("+").
  _target(key) {
    // "car@wb2|power": a tile of a further wallbox, "balcony@bk2|soc": of a further balcony plant.
    const bar = key.indexOf("|"), [sid, wb] = key.slice(0, bar).split("@"), s = SECTIONS.find((x) => x.id === sid), rest = key.slice(bar + 1);
    const base = { key, s, wb: wb || null };
    if (rest === "+") return { ...base, add: true };
    if (rest === "*") return { ...base, groupList: true };
    if (rest === "bank") return { ...base, forecast: true, bank: true };
    if (rest.startsWith("src:")) return { ...base, forecast: true, pv: rest.slice(4) };
    if (rest === "hp") return { ...base, device: true, id: "" };
    if (rest.startsWith("=") && ["loads", "switched", "appliances"].includes(sid)) return { ...base, device: true, id: rest.slice(1) };
    if (rest.startsWith("g:")) return { ...base, group: rest.slice(2) };
    if (rest.startsWith("=")) return { ...base, id: rest.slice(1) };
    return { ...base, tile: s.tiles.find((x) => x.id === rest) };
  }

  _show(key) {
    // Opened from inside a dialog (a group from the list): closing it returns there.
    this._back = this.dlg ? { dlg: this.dlg, snap: this.snap } : null;
    this.snap = { draft: structuredClone(this._draft), errors: { ...this._errors }, entMode: { ...this._entMode } };
    this.dlg = this._target(key);
    this._ctxWb(this.dlg.wb);
    this.openKey = this.dlg.add ? this.dlg.s.list : null;
    this.q = ""; this.active = 0; this._focusPick = !!this.dlg.add;
    this.modal.style.setProperty("--c", `var(--${this.dlg.s.color})`);
    this.modal.innerHTML = "";
    this.modal.showModal(); // first: nothing in a closed dialog can take the focus
    this.render();
  }

  // Closing without applying: changes made in the dialog are asked about first, so a slip loses nothing.
  // clicks: the click count of the X or "Cancel"; pressed again while asked it discards, a double click does not.
  _leaveDlg(clicks = null) {
    if (!this.dlg) return;
    const changed = !this.dlg.add && JSON.stringify(norm(this._draft)) !== JSON.stringify(norm(this.snap.draft));
    if (!changed) { this._shut(false); return; }
    if (this.dlg.ask && clicks != null) { if (clicks < 2) this._shut(false); return; }
    if (this.dlg.ask) { this.dlg.ask = false; this.render(); return; } // Esc again: back to editing
    this.dlg.ask = true;
    this.render();
    this.modal.querySelector('[data-dlg="stay"]')?.focus();
  }

  // keep: what was changed stays in the draft; otherwise the draft is as it was when the dialog opened.
  _shut(keep) {
    if (!this.dlg) return;
    const { key, s, group } = this.dlg;
    if (keep && this.dlg.device && this.devices.incomplete(this.dlg)) {
      this.dlg.miss = true;
      this.render();
      this.modal.querySelector(".st-sub [data-open],[data-open]")?.focus();
      return;
    }
    if (keep && group && this._groups().some((g) => g.id === group)) {
      const name = this._groups().find((g) => g.id === group).name.trim();
      if (!name || this._groups().some((g) => g.id !== group && sameName(g.name, name))) {
        this.ctx.toast(this.t(name ? "set.g.taken" : "set.g.noName"), true);
        this.modal.querySelector("[data-gname]")?.focus();
        return;
      }
    }
    if (!keep) { this.draft = this.snap.draft; this.errors = this.snap.errors; this._entMode = this.snap.entMode; }
    const back = this._back;
    this._back = null;
    if (back && this.modal.open) {
      this.dlg = back.dlg; this.snap = back.snap; this.openKey = null; this.q = "";
      this._ctxWb(back.dlg.wb);
      this.render();
      this.modal.querySelector(`[data-tile="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
      return;
    }
    this.dlg = null;
    this._ctxWb(null);
    this.openKey = null;
    this.q = "";
    if (this.modal.open) this.modal.close();
    this.render();
    (this.page.querySelector(`[data-tile="${CSS.escape(key)}"]`) || this.page.querySelector(`#sec-${s.id} [data-tile]`) || this.page.querySelector(".stc [data-tile]"))?.focus({ preventScroll: true });
  }

  // Leaving the settings tab: a modal dialog would lock the page behind the other tab.
  leave() { this._back = null; this._shut(false); this.archive.leave(); }

  // The panel goes away, or this build of it: unsaved changes wait in the browser tab for the next one.
  away() { this.leave(); this._keep(); }

  // The same panel is shown again and still holds its changes.
  back() { sessionStorage.removeItem(DRAFT_KEY); }

  _keep() {
    const draft = this.dlg ? (this._back?.snap || this.snap).draft : this._draft;
    try {
      if (this.dirty && draft) sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ draft, saved: this.saved }));
      else sessionStorage.removeItem(DRAFT_KEY);
    } catch { /* no storage: the warning on leaving still stands */ }
  }

  // New figures of the device counters: only the tiles change, and never under an open dialog.
  counted() { if (this.draft && !this.dlg && (this.draft.consumers || []).some((id) => this.draft[cmKey(id)])) this._refresh(); }

  _renderDialog() {
    const d = this.dlg, t = this.t;
    if (!d) return;
    const scroll = this.modal.querySelector(".st-indlg")?.scrollTop || 0, list = this.modal.querySelector(".ep-pop ul")?.scrollTop || 0;
    let title, body, intro = "";
    if (d.add) {
      title = t(`set.tile.add.${d.s.list}`);
      body = `<div class="ep">${this._pop(FIELDS[d.s.list])}</div>`;
    } else if (d.forecast) {
      title = t("fc.for", { n: d.bank ? this._shown(this.draft.balcony_pv) : d.pv ? this._shown(d.pv) : t("fc.all") });
      body = d.bank ? this.forecast.bankBody() : this.forecast.body(d.pv);
    } else if (d.rename) {
      title = t("s2.rename");
      body = this._renameBody(d);
    } else if (d.device) {
      title = this.devices.name(this.devices.find(d.id));
      body = this.devices.dialog(d);
    } else if (d.groupList) {
      title = t("set.groups");
      body = this._groupList();
    } else if (d.group) {
      const g = this._groups().find((x) => x.id === d.group);
      if (!g) { this._shut(true); return; }
      title = t("set.g.title", { n: g.name });
      body = this._groupForm(g);
    } else if (d.id) {
      title = this._shown(d.id);
      body = this._deviceFields(d.s, d.id);
    } else {
      title = t(`set.tile.${d.s.id}.${d.tile.id}`);
      const fields = this._fields(d.tile), adv = fields.filter((f) => f.adv);
      // Some dialogs need a sentence first: what the fields have to do with each other.
      intro = { "grid.limit": true, "car.power": !this.draft.ev_current }[`${d.s.id}.${d.tile.id}`] && this._maybe(`set.intro.${d.s.id}.${d.tile.id}`);
      body = fields.filter((f) => !f.adv).map((f) => this._field(f)).join("");
      // Rarely needed fields are folded away, unless one of them is in use or wrong.
      const open = d.advOpen ?? adv.some((f) => this.errors[f.k] || (f.def == null ? this._stored(f.k) : Number(this.draft[f.k] ?? f.def) !== f.def));
      if (adv.length) body += `<details class="more adv"${open ? " open" : ""}><summary>${esc(t("set.adv"))} ${uiIcon("chev", 16)}</summary>${adv.map((f) => this._field(f)).join("")}</details>`;
    }
    if (d.wb && !d.forecast) title = `${this._unitName(d.wb)}: ${title}`;
    this.modal.setAttribute("aria-label", title);
    // One of several goes as a whole, with the button on its card.
    const rm = d.device ? (d.id || this.devices.hasHp ? 'data-act="dv-rm"' : "") : d.id ? `data-rm="${d.s.list}" data-id="${esc(d.id)}"` : d.group ? 'data-act="rm-group"' : d.tile && !((d.wb || this._units(STORE_OF[d.s.id]).length) && d.tile.start) && this._removal(d.tile) ? 'data-act="rm-tile"' : "";
    this.modal.innerHTML = `<div class="st-dh"><h3>${esc(title)}</h3>${intro ? info(esc(intro), t("set.help", { l: title })) : ""}<button type="button" class="ib" data-dlg="cancel" aria-label="${esc(t("set.dlg.cancel"))}">${uiIcon("close", 18)}</button></div>`
      + (d.ask ? `<div class="st-ask" role="alert"><p>${esc(t("set.dlg.discardAsk"))}</p><button type="button" class="btn" data-dlg="stay">${esc(t("set.dlg.stay"))}</button><button type="button" class="btn primary" data-dlg="drop">${esc(t("set.dlg.discard"))}</button></div>` : "")
      + `<div class="set st-indlg">${body}</div>`
      + `<div class="st-df">${rm ? `<button type="button" class="btn st-rm" ${rm}>${esc(t(d.group ? "set.g.delete" : d.tile?.start ? `set.dlg.remove.${d.s.id}` : "set.dlg.remove"))}</button>` : ""}`
      + `<button type="button" class="btn" data-dlg="cancel">${esc(t("set.dlg.cancel"))}</button>`
      + (d.add ? "" : `<button type="button" class="btn${d.ask ? "" : " primary"}" data-dlg="apply">${esc(t("set.dlg.apply"))}</button>`) + "</div>";
    this.modal.querySelector(".st-indlg").scrollTop = scroll;
    const ul = this.modal.querySelector(".ep-pop ul");
    if (ul) ul.scrollTop = list;
  }

  // One PV system: its name, its sensor, its symbol and what else can be told.
  _deviceFields(s, id) {
    const t = this.t, k = `swap~${s.list}~${id}`;
    FIELDS[k] = { k, tk: "sensor", kind: "power", swap: { list: s.list, id }, req: true, section: s.id };
    return `<div class="f"><span class="fl">${esc(t("set.nameLabel"))}</span><label class="num nm"><input data-nm="${esc(id)}" value="${esc(this.draft.names?.[id] || "")}" placeholder="${esc(this._name(id))}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.nameFor", { n: this._name(id) }))}"></label></div>`
      + this._field(FIELDS[k], this.errors[s.list]) + this._symField(id, s.list) + this._pvMore(id);
  }

  _symField(id, list) {
    const t = this.t, own = this.draft.icons?.[id], cur = own || this.ctx.sym(list, id);
    return `<div class="f" role="group" aria-label="${esc(t("set.symFor", { n: this._shown(id) }))}"><span class="fl">${esc(t("set.sym"))}</span>`
      + `<button type="button" class="btn symauto" data-symset="" data-id="${esc(id)}" aria-pressed="${!own}">${esc(t("set.symAuto"))}</button>`
      + `<div class="symgrid">${this.ctx.symKeys(list).map((x) => `<button type="button" class="symk" data-symset="${x}" data-id="${esc(id)}" aria-pressed="${cur === x}" title="${esc(t(`sym.${x}`))}" aria-label="${esc(t(`sym.${x}`))}">${this.ctx.icon(x)}</button>`).join("")}</div></div>`;
  }

  _visible(f) {
    const d = this.draft;
    // A field goes with its parent, also when that one is hidden itself and only keeps its value.
    // Several parents: shown with any of them.
    if (f.when && ![f.when].flat().some((w) => d[w] && this._visible(FIELDS[w]))) return false;
    if (f.whenAll && !f.whenAll.every((w) => d[w] && this._visible(FIELDS[w]))) return false;
    if (f.also && !d[f.also]) return false;
    // Writing needs a limit that can be set: a number, not a sensor.
    if (f.settable && !/^(input_)?number\./.test(d[f.settable] || "")) return false;
    if (f.unless && d[f.unless]) return false;
    if (f.away && awayKind(d.away_entity, this.hass.states[d.away_entity]) !== f.away) return false;
    // Switching off after the run only means something for a socket.
    if (f.onoffOf && !/^(switch|input_boolean)\./.test(d[f.onoffOf] || "")) return false;
    // Only with a Zeitarchiv, or where it is chosen already (to be able to go back).
    if (f.za && !this.archive?.shown && d[f.k] !== "zeitarchiv") return false;
    // The chosen entry also reads the months before Home Assistant, so the field does not depend on the balance's source.
    if (f.zaPick && !(this.archive?.data?.entries?.length > 1 || d[f.k])) return false;
    if (f.button && !/^(input_)?button\./.test(d[f.button] || "")) return false;
    if (f.helper && !/^(input_boolean|input_button|button)\./.test(d[f.helper] || "")) return false;
    return true;
  }

  _field(f, listErr) {
    if (f.part) return ""; // stands in the field of the other key
    const ek = `${f.k}_entity`, byEnt = this._fromEntity(f);
    const err = listErr || this.errors[f.k] || (f.ent ? this.errors[ek] : null), t = this.t, name = this._label(f.k);
    // With an entity chosen, a refused number is the fallback below it, not the entity.
    const numBad = byEnt && !listErr && !!this.errors[f.k];
    const src = f.ent ? `<span class="seg" role="group" aria-label="${esc(t("set.src", { l: name }))}">${["num", "ent"].map((v) => `<button type="button" data-src="${f.k}" data-v="${v}" aria-pressed="${byEnt === (v === "ent")}">${esc(t(`set.src.${v}`))}</button>`).join("")}</span>` : "";
    // Help texts may hold simple markup (<strong>), so they are not escaped.
    const on = !!this.draft[f.k];
    const sw = f.t === "bool" ? `<button type="button" class="sw" role="switch" aria-checked="${on}" data-sw="${f.k}" aria-labelledby="fn-${f.k}"><i></i></button>` : "";
    const label = `<span class="fl" id="fl-${f.k}"><span id="fn-${f.k}">${esc(name)}</span>${f.req ? '<em aria-hidden="true">*</em>' : ""}${f.help ? info(t(`set.h.${f.tk || f.k}`), t("set.help", { l: name })) : ""}${src}${sw}</span>`;
    let ctl;
    if (byEnt) {
      // The value that applies while the entity has none, editable right here.
      const fb = this.draft[f.k] ?? f.def ?? "";
      ctl = this._picker(FIELDS[ek], f.k, numBad ? null : err) + (err && !numBad ? "" : this._note("now", this.draft[ek]))
        + `<label class="fnote fb">${esc(t("set.fbPre"))}<input class="fbi" type="number" inputmode="decimal" data-num="${f.k}" min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(fb)}" aria-label="${esc(t("set.fbL", { l: name }))}"${numBad ? ` aria-invalid="true" aria-describedby="fe-${f.k}"` : ""}>${esc(unitText(f))}</label>`;
    } else if (f.t === "seg") {
      const raw = this.draft[f.k] ?? f.def, cur = typeof f.opts[0] === "number" ? Number(raw) : raw;
      ctl = `<span class="seg" role="group" aria-labelledby="fl-${f.k}">${f.opts.map((v) => `<button type="button" data-seg="${f.k}" data-v="${v}" aria-pressed="${cur === v}">${esc(t(`set.seg.${f.tk || f.k}.${v}`))}</button>`).join("")}</span>`
        + (f.k === "ev_phases" && this.draft.ev_phase_switch ? `<span class="fnote">${esc(t("set.ph.switch"))}</span>` : "");
    } else if (f.t === "pick") {
      const cur = this.draft[f.k] ?? f.def;
      ctl = `<span class="st-pick" role="group" aria-labelledby="fn-${f.k}">${f.opts.map((v) => `<button type="button" data-seg="${f.k}" data-v="${v}" aria-pressed="${cur === v}"><i></i><span><b>${esc(t(`set.seg.${f.k}.${v}`))}</b><small>${esc(t(`set.pick.${f.k}.${v}`))}</small></span></button>`).join("")}</span>`;
    } else if (f.t === "hours") {
      const one = (x, l) => `<select class="zasel" data-hour="${x.k}" aria-label="${esc(t(l))}">${Array.from({ length: x.max - x.min + 1 }, (_, i) => x.min + i).map((h) => `<option value="${h}"${h === Number(this.draft[x.k] ?? x.def) ? " selected" : ""}>${esc(t("hour", { h }))}</option>`).join("")}</select>`;
      ctl = `<span class="st-hours">${one(f, "set.hours.from")}<span>${esc(t("set.hours.and"))}</span>${one(FIELDS[f.to], "set.hours.to")}</span>`;
    } else if (f.t === "who") {
      ctl = this._who(f);
    } else if (f.t === "zaentry") {
      ctl = this._zaEntry(f);
    } else if (f.t === "tariffs") {
      ctl = this._tariffList();
    } else if (f.t === "gridfee") {
      ctl = this._gridFee();
    } else if (f.t === "bool") {
      ctl = f.sign ? this._note("sign", f.k) : "";
    } else if (f.t === "text") {
      ctl = `<label class="num txt"><input type="text" data-text="${f.k}" maxlength="${f.max}" value="${esc(this.draft[f.k] ?? "")}" autocomplete="off" aria-labelledby="fn-${f.k}"></label>`;
    } else if (f.t === "num") {
      const v = this.draft[f.k] ?? f.def ?? "", amps = f.amps ? this._amps() : null;
      const ph = amps ? ` placeholder="${amps[f.amps]}"` : "";
      ctl = `<label class="num"><input type="number" inputmode="decimal" data-num="${f.k}" min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}"${ph} aria-labelledby="fn-${f.k}"${err ? ` aria-invalid="true" aria-describedby="fe-${f.k}"` : ""}><span>${esc(unitText(f))}</span></label>`
        + (amps ? `<span class="fnote" data-kw="${f.k}">${esc(this._ampsNote(f, amps))}</span>` : "");
    } else if (f.multi) {
      const ids = this.draft[f.k] || [];
      ctl = `<div class="chips" role="list" aria-labelledby="fn-${f.k}">${ids.map((id) => `<div role="listitem"><div class="chip">${this._entName(id)}<button type="button" class="ib" data-rm="${f.k}" data-id="${esc(id)}" aria-label="${esc(t("set.remove", { n: this._shown(id) }))}">${uiIcon("close", 18)}</button></div>${this._note("now", id)}</div>`).join("")}</div>`
        + `<div class="ep">${this.openKey === f.k ? this._pop(f) : ""}<button type="button" class="btn add" data-open="${f.k}" aria-expanded="${this.openKey === f.k}">${uiIcon("plus", 18)}${esc(t("set.add"))}</button></div>`;
    } else {
      const id = this.draft[f.k], d = this.draft;
      // Battery, wallbox and the car's charge level: once chosen they show as a chip with the name at a pencil.
      const nm = f.carName && d.ev_power ? { id: d.ev_power, ph: this._carPh(), label: t("set.f.ev_name") } : f.rename ? {} : null;
      ctl = (id && nm ? this._one(f, err, nm) : this._picker(f, f.k, err))
        + (err && !this.hass.states[f.swap?.id || id] ? "" : f.look ? "" : READS[f.k] ? this._note("read", f.k) : this._note("now", f.swap?.id || id));
    }
    if (f.look?.includes(awayKind(this.draft.away_entity, this.hass.states[this.draft.away_entity])) && !this.errors.away_entity) ctl += `<span class="lv" data-note="away" data-nk="${f.k}">${this._awayNote()}</span>`;
    if (f.note) ctl += `<span class="fnote">${esc(t(`set.note.${f.k}`))}</span>`;
    if (f.test && this.draft[f.k] && !err) ctl += `<button type="button" class="btn st-test" data-test="${f.k}">${esc(t("set.cheap.test"))}</button>`;
    if (!f.req && !err && this._missing(f)) ctl += `<span class="fnote warn">${esc(t(`set.need.${f.tk || f.k}`))}</span>`;
    return `<div class="f${err ? " bad" : ""}${numBad ? " numbad" : ""}">${label}${ctl}${err ? `<span class="ferr" id="fe-${f.k}">${esc(errText(t, err, f))}</span>` : ""}</div>${f.k === "balcony_pv" && this.draft[f.k] ? this._pvMore(this.draft[f.k]) : ""}`;
  }

  // Everyone a message can go to, to tick: the phones first, the rest folded away unless there is nothing else.
  _who(f) {
    const t = this.t, on = this.draft[f.k] || [], full = on.length >= f.max;
    const all = [...new Set([...on, ...this._options({ k: f.k, kind: f.kind }, Infinity)])].sort((a, b) => this._name(a).localeCompare(this._name(b)));
    const first = (id) => on.includes(id) || id.startsWith("notify.mobile_app_"), main = all.filter(first), rest = all.filter((id) => !first(id));
    const row = (id) => `<label><input type="checkbox" data-who="${f.k}" value="${esc(id)}"${on.includes(id) ? " checked" : full ? " disabled" : ""}><span>${esc(this._name(id))}${this.hass.states[id] || this._svc(id) ? "" : `<small>${esc(t("set.now.gone"))}</small>`}</span></label>`;
    return `<div class="st-who" role="group" aria-labelledby="fn-${f.k}">${main.map(row).join("")}`
      + (!rest.length ? "" : main.length ? `<details class="more"${this.dlg?.whoOpen ? " open" : ""}><summary>${esc(t("set.push.others", { n: rest.length }))} ${uiIcon("chev", 16)}</summary>${rest.map(row).join("")}</details>` : rest.map(row).join(""))
      + `</div><span class="fnote">${esc(t(!all.length ? "set.push.nobody" : full ? "set.full" : on.length ? "set.push.each" : "set.push.none", { n: f.max }))}</span>`;
  }

  // The Zeitarchiv entries to choose from; "the first one" (nothing saved) is the way it has always been. An entry that is
  // chosen but gone stays in the list under its id, so the page does not pretend that another one is read.
  _zaEntry(f) {
    const t = this.t, list = this.archive?.data?.entries || [], cur = this.draft[f.k] || "";
    const opts = [["", t("set.za.first")], ...list.map((e) => [e.id, e.loaded ? e.title : t("set.za.off", { n: e.title })])];
    if (cur && !list.some((e) => e.id === cur)) opts.push([cur, t("set.za.gone")]);
    return `<select class="zasel" data-zaentry="${f.k}" aria-labelledby="fn-${f.k}">${opts.map(([v, n]) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>`
      + (cur && !list.some((e) => e.id === cur && e.loaded) ? `<span class="fnote warn">${esc(t("set.za.warn"))}</span>` : "");
  }

  // The wallbox's current range as the current entity allows it; the old kW limit narrows the top
  // while no largest current replaces it.
  _amps() {
    const st = this.hass.states[this.draft.ev_current], a = st?.attributes || {}, d = this.draft;
    let max = Math.floor(Number(a.max ?? 16));
    const ph = d.ev_phase_switch ? 3 : Number(d.ev_phases ?? 3);
    if (d.ev_max_kw && !d.ev_max_current) max = Math.min(max, Math.floor(d.ev_max_kw * 1000 / (230 * ph) * 1.01));
    return { min: Math.ceil(Number(a.min ?? 6)), max, ph };
  }

  // What a current means in kW: the smallest on one and three phases, the largest on the phases wired.
  _ampsNote(f, amps) {
    const n = Number(this.draft[f.k]) || amps[f.amps], kw = (p) => `${(n * 230 * p / 1000).toLocaleString(this._locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kW`;
    return f.amps === "min" ? this.t("set.kw.min", { a: kw(1), b: kw(3) }) : this.t("set.kw.max", { v: kw(amps.ph), n: amps.ph });
  }

  // A note that follows the entity: what it reads, what the Home Energy Center makes of it, or which way power flows.
  _note(kind, key) {
    return key ? `<span class="lv" data-note="${kind}" data-nk="${esc(key)}">${this._noteText(kind, key)}</span>` : "";
  }

  _noteText(kind, key) {
    return kind === "away" ? this._awayNote() : kind === "sign" ? this._signNote(FIELDS[key]) : kind === "read" ? this._readNote(FIELDS[key]) : this._nowNote(key);
  }

  // What the chosen entity says about the absence right now, asked of the server; typing waits for a pause.
  _awayNote() {
    const d = this.draft, id = d.away_entity, kind = awayKind(id, this.hass.states[id]), t = this.t;
    if (!id || !kind) return "";
    const word = kind === "cal" ? (d.away_word || "").trim() : "", key = [id, word, this.hass.states[id]?.state].join("|"), x = this._awaySeen?.key === key ? this._awaySeen.x : null;
    if (this._awayAsk !== key) {
      this._awayAsk = key;
      clearTimeout(this._awayTimer);
      this._awayTimer = setTimeout(async () => {
        const r = await this.hass.callWS({ type: "home_energy_center/away/look", entity: id, word }).catch(() => null);
        if (this._awayAsk !== key) return;
        this._awaySeen = { key, x: r?.entity || { ok: false } };
        this._liveNotes();
      }, 300);
    }
    const when = (iso) => new Date(iso).toLocaleString(this._locale, { weekday: "short", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: this.hass.config?.time_zone });
    const [head, sub] = !x ? [t("aw.set.reading"), ""] : !x.ok ? [t("aw.set.failed"), ""]
      : kind === "cal" ? (x.from ? [x.title || t("aw.set.found"), t("aw.range", { a: when(x.from), b: when(x.to) })] : [t("aw.set.noEvent"), t(word ? "aw.set.noWord" : "aw.set.noOne", { w: word })])
        : x.away ? [t("aw.set.away"), t("aw.set.since", { x: when(x.since) })] : [t("aw.set.home"), ""];
    return `<span class="st-aw">${uiIcon(kind === "cal" ? "plan" : "check", 20)}<span><b>${esc(head)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span></span>`
      + `<span class="fnote">${esc(t(`aw.set.${kind}`))} ${esc(t(kind === "cal" ? "aw.set.hand" : "aw.set.open"))}</span>`;
  }

  // What an entity reads right now. Scripts, buttons, calendars and the like have no reading worth showing.
  _nowNote(id) {
    const st = this.hass.states[id], t = this.t;
    if (!id) return "";
    if (!st) return this._svc(id) ? "" : `<span class="fnote warn">${esc(t("set.now.gone"))}</span>`;
    if (/^(script|scene|button|input_button|calendar|notify)\./.test(id)) return "";
    if (["unavailable", "unknown"].includes(st.state)) return `<span class="fnote warn">${esc(t("set.now.none"))}</span>`;
    return `<span class="fnote">${this._withVal("set.now", this._val(id))}</span>`;
  }

  // A note's text with the reading in it set off from the words around it.
  _withVal(key, v) {
    return esc(this.t(key, { v: "\u0001" })).replace("\u0001", () => `<b>${esc(v)}</b>`);
  }

  // A sign switch, said for the sensor's value right now: which way the power flows with this setting.
  _signNote(f) {
    const st = this.hass.states[this.draft[f.sign]], n = Number(st?.state);
    if (!st || !Number.isFinite(n)) return "";
    const w = n * ({ kW: 1000, MW: 1e6 }[unitOf(st)] || 1) * (this.draft[f.k] ? -1 : 1), t = this.t;
    const dir = Math.abs(w) < 20 ? "zero" : w > 0 ? "pos" : "neg";
    return `<span class="fnote">${esc(t(`set.sign.${f.k}.${dir}`))}</span>`;
  }

  // The car is named after the wallbox sensor; without an own name it takes the name of the car's device,
  // which the charge level sensor belongs to.
  _carPh() {
    return this._carDevice() || this._name(this.draft.ev_power);
  }

  _carDevice() {
    const soc = this.hass.entities?.[this.draft.ev_soc], dev = soc?.device_id && this.hass.devices?.[soc.device_id];
    return dev ? dev.name_by_user || dev.name : null;
  }

  // A chosen entity as a chip: its name at a pencil, the id, a button to choose another.
  _one(f, err, nm) {
    const id = this.draft[f.k], t = this.t, name = this._label(f.k);
    return `<div class="ep has"><div class="chip">${this._entName(id, nm)}`
      + (!f.req ? `<button type="button" class="ib clr" data-clr="${f.k}" aria-label="${esc(t("set.clear", { l: name }))}">${uiIcon("close", 16)}</button>` : "")
      + `<button type="button" class="ib" data-open="${f.k}" aria-haspopup="listbox" aria-expanded="${this.openKey === f.k}" aria-label="${esc(t("set.change", { l: name }))}"${err ? ` aria-describedby="fe-${f.k}"` : ""}>${uiIcon("chev", 18)}</button>`
      + `</div>${this.openKey === f.k ? this._pop(f) : ""}</div>`;
  }

  // What the Home Energy Center reads from a status entity right now, so a sensor that does not fit shows at once.
  _readNote(f) {
    const st = this.hass.states[this.draft[f.k]], r = READS[f.k];
    if (!r || !st || ["unavailable", "unknown"].includes(st.state)) return this._nowNote(this.draft[f.k]);
    const v = r[0](st);
    return `<span class="fnote${v == null ? " warn" : ""}">${this._withVal(`set.read.${r[1]}.${v == null ? "unknown" : v ? "on" : "off"}`, this.hass.formatEntityState?.(st) ?? st.state)}</span>`;
  }

  // One entity picker; lid names the field whose label and error it uses.
  _picker(f, lid, err) {
    const id = f.swap ? f.swap.id : this.draft[f.k], t = this.t, name = this._label(f.k);
    return `<div class="ep${id ? " has" : ""}"><button type="button" class="ep-field" data-open="${f.k}" id="ep-${f.k}" aria-haspopup="listbox" aria-expanded="${this.openKey === f.k}" aria-labelledby="fn-${lid} ep-${f.k}"${err ? ` aria-describedby="fe-${lid}"` : ""}>`
      + (id ? this._ent(id) : `<span class="ph">${esc(t("set.choose"))}</span>`) + `<span class="chev">${uiIcon("chev", 18)}</span></button>`
      + (id && !f.req ? `<button type="button" class="ib clr" data-clr="${f.k}" aria-label="${esc(t("set.clear", { l: name }))}">${uiIcon("close", 16)}</button>` : "")
      + (this.openKey === f.k ? this._pop(f) : "") + "</div>";
  }

  _name(id) {
    const n = this.hass.states[id]?.attributes?.friendly_name;
    if (n) return n;
    // A notify action: the phone app's by the device's name, the others by their own.
    const m = this._svc(id) && id.slice(7);
    if (!m) return id;
    if (m === "persistent_notification") return this.t("set.push.ha");
    const dev = m.startsWith("mobile_app_") ? m.slice(11) : m;
    const nice = dev.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
    return m.startsWith("mobile_app_") ? this.t("set.push.app", { n: nice }) : nice;
  }

  // Whether an id is a notify action rather than an entity.
  _svc(id) {
    return !!id?.startsWith("notify.") && !this.hass.states[id] && !!this.hass.services?.notify?.[id.slice(7)];
  }

  _val(id) {
    const st = this.hass.states[id];
    if (id.startsWith("notify.")) return ""; // a notify entity reads when it last sent, which says nothing here
    if (!st) return this.t("set.gone");
    if (st.state === "unavailable" || st.state === "unknown") return "–";
    const u = unitOf(st), n = Number(st.state);
    const price = /^(EUR|€)\s*\/\s*kWh$/i.test(u || "");
    return Number.isFinite(n) ? `${n.toLocaleString(this._locale, price ? { minimumFractionDigits: 3, maximumFractionDigits: 3 } : { maximumFractionDigits: Math.abs(n) >= 100 ? 0 : 2 }).replace("-", "−")}${u ? ` ${u}` : ""}` : this.hass.formatEntityState?.(st) ?? st.state;
  }

  // The name shown in the Home Energy Center: an own name if one is set, otherwise the entity's.
  _shown(id) {
    return this.draft.names?.[id] || this._name(id);
  }

  // A listed PV system or device: its name is an inline field, the pencil belongs to its label and leads into it;
  // empty means the entity's own name.
  // nm.id names another entity (the car is named after the wallbox sensor), nm.ph and nm.label its default and label.
  _entName(id, nm = {}) {
    const key = nm.id || id, own = this.draft.names?.[key] || "", name = nm.ph || this._name(id);
    const aria = nm.label || this.t("set.nameFor", { n: name });
    return `<span class="tx"><label class="nmw"><input class="nmi" data-nm="${esc(key)}" value="${esc(own)}" placeholder="${esc(name)}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(aria)}" title="${esc(this.t("set.nameHint"))}"><span class="pen" aria-hidden="true">${uiIcon("pen", 14)}</span></label>`
      + `<small>${esc(id)}</small></span>`;
  }

  // Readings stand in the open list only, to compare; a chosen entity has its reading below the field.
  _ent(id, val) {
    return `<span class="tx"><b>${esc(this._name(id))}</b><small>${esc(id)}</small></span>${val ? `<span class="val">${esc(this._val(id))}</span>` : ""}`;
  }

  // The counter fields in use, as [draft key, counter]: a hidden one (of a storage without its power sensor) is not used.
  _meterRoles() {
    const d = this.draft, out = [];
    for (const k of [...METER_KEYS, "ev_energy"]) if (d[k] && this._visible(FIELDS[k])) out.push([k, d[k]]);
    for (const k of METER_KEYS) for (const id of this._elsewhere(k)) out.push([null, id]);
    for (const id of [...(d.pv_power || []), ...this._plantPvs()]) if (d[pvxKey("energy", id)]) out.push([pvxKey("energy", id), d[pvxKey("energy", id)]]);
    for (const id of d.consumers || []) if (d[cmKey(id)]) out.push([cmKey(id), d[cmKey(id)]]);
    return out;
  }

  _meterRole(k) { return METER_KEYS.includes(k) || k === "ev_energy" || k.startsWith("pvx~energy~") || k.startsWith("cm~"); }

  _options(f, most = 80) {
    const q = this.q.trim().toLowerCase(), taken = new Set(f.multi ? this.draft[f.k] || [] : []);
    // A sensor already in another power role is not offered again: it would count twice.
    if (f.tk === "pvx_strings") {
      // A string is a part of a system: nothing that already feeds the balance, and in one system only.
      for (const r of ROLES) [this.draft[r], ...this._elsewhere(r)].flat().filter(Boolean).forEach((id) => taken.add(id));
      for (const [k, v] of Object.entries(this.draft)) if (k.startsWith("pvx~strings~")) v.forEach((id) => taken.add(id));
    }
    // One counter serves one role: a second one would count it twice. Over every counter role: grid, storages,
    // the PV systems' yield, the wallbox and the devices.
    if (this._meterRole(f.k)) for (const [k, v] of this._meterRoles()) if (k !== f.k) taken.add(v);
    // A switch does one job: a role, a device on surplus, or starting one appliance.
    const starts = () => Object.entries(this.draft).filter(([k, v]) => k.startsWith("ap~start~") && k !== f.k && v).forEach(([, v]) => taken.add(v));
    const onoff = f.k === "switched" || f.k === "dv_switch" || f.swap?.list === "switched" || SWITCH_ROLES.includes(f.k);
    if (onoff) { for (const k of ["switched", ...SWITCH_ROLES]) if (k !== f.k && FIELDS[k] && this._visible(FIELDS[k])) [this.draft[k]].flat().filter(Boolean).forEach((id) => taken.add(id)); starts(); }
    if (onoff || f.kind === "apstart") for (const k of ["battery_lock", "battery_grid_charge"]) this._elsewhere(k).forEach((id) => taken.add(id));
    if (STORE_ONCE.includes(f.k)) this._elsewhere(f.k).forEach((id) => taken.add(id));
    // The other wallboxes start and stop with switches and buttons of their own.
    if (onoff || f.kind === "apstart") for (const id of [null, ...(this._draft.wb_list || [])]) for (const k of ["ev_enable", "ev_disable"]) if (id !== (this._wbCtx || null) || k !== f.k) taken.add(this._draft[id ? wbKey(id, k) : k]);
    if (f.kind === "hpdev") return this.devices.entries().filter((e) => e.meter && !e.ap && !e.sw && (this.draft.consumers || []).includes(e.meter)).map((e) => e.meter).filter((id) => !q || id.toLowerCase().includes(q) || this._shown(id).toLowerCase().includes(q));
    if (f.kind === "apstart") { for (const k of ["switched", ...SWITCH_ROLES, "ev_disable", "ev_refresh", "ev_phase_switch", "ev_failsafe"]) if (FIELDS[k] && this._visible(FIELDS[k])) [this.draft[k]].flat().filter(Boolean).forEach((id) => taken.add(id)); starts(); }
    if (f.dev) for (const [k, v] of Object.entries(this.draft)) if (k.startsWith("cm~") && k !== f.k) taken.add(v);
    // Another sensor for a listed system or device: nothing already listed there either.
    const role = f.swap?.list || f.k;
    if (f.swap) (this.draft[role] || []).forEach((id) => taken.add(id));
    if (ROLES.includes(role)) for (const r of ROLES) [...(r !== role && this._visible(FIELDS[r]) ? [this.draft[r]].flat() : []), ...(r === "ev_power" ? [] : this._elsewhere(r))].filter(Boolean).forEach((id) => taken.add(id));
    // The strings of a PV system are a part of it: as a system or a device of their own they would count twice.
    if (ROLES.includes(role)) for (const [k, v] of Object.entries(this.draft)) if (k.startsWith("pvx~strings~")) v.forEach((id) => taken.add(id));
    const ok = KINDS[f.kind];
    if (f.max && (this.draft[f.k] || []).length >= f.max) return [];
    // The notify actions (the phone app's, the legacy ones) are no entities: they join as notify.<name>.
    const svc = f.kind === "push" ? Object.keys(this.hass.services?.notify || {}).filter((n) => n !== "send_message" && !this.hass.states[`notify.${n}`]).map((n) => [`notify.${n}`, { attributes: { friendly_name: this._name(`notify.${n}`) } }]) : [];
    const list = [...Object.entries(this.hass.states), ...svc]
      .filter(([id, st]) => ok(id, st) && !taken.has(id))
      .filter(([id, st]) => !q || id.toLowerCase().includes(q) || String(st.attributes.friendly_name || "").toLowerCase().includes(q))
      .map(([id]) => id);
    list.sort((a, b) => this._name(a).localeCompare(this._name(b)));
    return list.slice(0, most);
  }

  _pop(f) {
    const opts = this._options(f), t = this.t, name = this._label(f.k);
    this._opts = opts;
    this.active = Math.min(this.active, Math.max(0, opts.length - 1));
    return `<div class="ep-pop"><div class="sb">${uiIcon("search", 18)}<input type="search" data-q="${f.k}" value="${esc(this.q)}" placeholder="${esc(t("set.search"))}" aria-label="${esc(t("set.searchL", { l: name }))}" role="combobox" aria-expanded="true" aria-controls="lb-${f.k}" aria-activedescendant="${opts.length ? `op-${this.active}` : ""}" autocomplete="off"></div>`
      + (opts.length
        ? `<ul role="listbox" id="lb-${f.k}" aria-label="${esc(name)}">${opts.map((id, i) => `<li role="option" id="op-${i}" data-pick="${esc(id)}" aria-selected="${i === this.active}">${this._ent(id, true)}</li>`).join("")}</ul>`
        : `<p class="none">${esc(f.max && (this.draft[f.k] || []).length >= f.max ? t("set.full", { n: f.max }) : t("set.noMatch", { q: this.q }))}</p>`) + "</div>";
  }

  // ---------- interaction ----------

  _set(k, v) {
    if (v === "" || v == null || (Array.isArray(v) && !v.length)) delete this.draft[k];
    else this.draft[k] = v;
    delete this.errors[k];
    if (k === "tariffs" && !this.draft.tariffs) delete this.draft.tariff_from;
  }

  _close() {
    const k = this.openKey;
    this.openKey = null;
    this.q = "";
    this.render();
    this.host.querySelector(`[data-open="${k}"]`)?.focus();
  }

  _click(e) {
    // Links carry real addresses (open in a new tab works); a plain click stays in the panel.
    const to = e.target.closest("a[data-page]");
    if (to && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.button) { e.preventDefault(); this.ctx.go(to.dataset.page); return; }
    const t = e.target.closest("button,li");
    if (!t) return;
    const d = t.dataset;
    if (d.tile) { this._show(d.tile); return; }
    if (d.auto) { this.ctx.setAuto(d.auto, t.getAttribute("aria-checked") !== "true", d.store || ""); return; }
    if (d.omove) {
      this.devices.move(d.id, Number(d.omove));
      this.render();
      (this.page.querySelector(`[data-omove="${d.omove}"][data-id="${CSS.escape(d.id)}"]:not([disabled])`) || this.page.querySelector(`[data-omove][data-id="${CSS.escape(d.id)}"]:not([disabled])`))?.focus({ preventScroll: true });
      return;
    }
    if (d.job) { this.devices.setTask(this.dlg, d.job); this.openKey = null; this.render(); this.modal.querySelector(`[data-job="${d.job}"]`)?.focus({ preventScroll: true }); return; }
    if (d.act === "dv-flow") { this.devices.toggleFlow(this.dlg); this.render(); this.modal.querySelector('[data-act="dv-flow"]')?.focus({ preventScroll: true }); return; }
    if (d.act === "dv-rm") { this.devices.remove(this.dlg); this.dlg.want = null; this.dlg.device = false; this._shut(true); return; }
    if (d.dlg === "stay") { this.dlg.ask = false; this.render(); this.modal.querySelector(".st-indlg input,.st-indlg button")?.focus(); return; }
    if (d.dlg === "cancel") { this._leaveDlg(e.detail); return; }
    if (d.dlg) { this._shut(d.dlg === "apply"); return; }
    if ("symset" in d) {
      const ic = { ...(this.draft.icons || {}) };
      if (d.symset) ic[d.id] = d.symset; else delete ic[d.id];
      this._set("icons", Object.keys(ic).length ? ic : null);
      this.render();
      this.host.querySelector(`[data-symset="${d.symset}"]`)?.focus();
      return;
    }
    if ("gpick" in d) {
      this._assign([d.id], d.gpick || null);
      this.render();
      this.modal.querySelector(`[data-gpick="${CSS.escape(d.gpick)}"]`)?.focus();
      return;
    }
    if (d.gcol != null && d.g) { this._editGroup(d.g, { color: d.gcol || undefined }); this.render(); this.modal.querySelector(`[data-gcol="${d.gcol}"]`)?.focus(); return; }
    if (d.gsym) { this._editGroup(d.g, { icon: d.gsym }); this.render(); this.modal.querySelector(`[data-gsym="${d.gsym}"]`)?.focus(); return; }
    if (d.gdev) {
      const gid = this.dlg.group;
      this._assign([d.gdev], this._groupOf(d.gdev) === gid ? null : gid);
      this.render();
      this.modal.querySelector(`[data-gdev="${CSS.escape(d.gdev)}"]`)?.focus();
      return;
    }
    if (d.gmove) {
      const list = [...this._groups()], i = list.findIndex((g) => g.id === d.g), j = i + Number(d.gmove);
      if (i < 0 || j < 0 || j >= list.length) return;
      [list[i], list[j]] = [list[j], list[i]];
      this._set("groups", list);
      this.render();
      this.modal.querySelector(`[data-gmove="${d.gmove}"][data-g="${d.g}"]:not([disabled])`)?.focus();
      return;
    }
    if (d.act === "prepay") { this.ctx.prepay.open(); return; }
    if (d.act === "diag") { this._diagnostics(t); return; }
    if (d.act === "tf-change" || d.act === "tf-older") {
      const change = d.act === "tf-change";
      if (change) this._tariffChange(); else this._tariffOlder();
      this.render();
      this.modal.querySelector(change ? "[data-tfnew]" : `[data-tf="${this.draft.tariffs.length - 2}"][data-tk="from"]`)?.focus();
      return;
    }
    if (d.act === "gf-add") {
      const w = this.draft.grid_fee?.windows || [];
      this._gfPut({ windows: [...w, { level: w.some((v) => v.level === "nt") ? "ht" : "nt", from: "", to: "" }] });
      this.render();
      this.modal.querySelector(`[data-gfw="${w.length}"][data-gk="from"]`)?.focus();
      return;
    }
    if (d.gfrm != null) {
      this._gfPut({ windows: this.draft.grid_fee.windows.filter((_, i) => i !== Number(d.gfrm)) });
      this.render();
      this.modal.querySelector('[data-act="gf-add"]')?.focus();
      return;
    }
    if (d.gfq) {
      const q = new Set(this.draft.grid_fee?.quarters || [1, 2, 3, 4]), k = Number(d.gfq);
      if (q.has(k) && q.size > 1) q.delete(k); else q.add(k);
      this._gfPut({ quarters: [...q].sort() });
      this.render();
      this.modal.querySelector(`[data-gfq="${k}"]`)?.focus();
      return;
    }
    if (d.gfw != null && d.gk === "level") {
      this._gfPut({ windows: this.draft.grid_fee.windows.map((w, i) => (i === Number(d.gfw) ? { ...w, level: d.v } : w)) });
      this.render();
      this.modal.querySelector(`[data-gfw="${d.gfw}"][data-v="${d.v}"]`)?.focus();
      return;
    }
    if (d.tfrm) {
      this._set("tariffs", this.draft.tariffs.filter((_, i) => i !== Number(d.tfrm)));
      this.render();
      this.modal.querySelector('[data-act="tf-change"]')?.focus();
      return;
    }
    if (d.act === "g-add") { this._createGroup(); return; }
    if (d.act === "g-sug") { for (const g of this._suggestedGroups()) this._addGroup(g.name, g.ids, g.icon); this.render(); return; }
    if (d.act === "g-hide") { try { localStorage.setItem(GROUP_HIDE_KEY, "1"); } catch { /* no storage: offered again */ } this.render(); return; }
    if (d.act === "rm-group") { this._removeGroup(this.dlg.group); this._shut(true); return; }
    if (d.open) {
      if (this.openKey === d.open) { this._close(); return; }
      this.openKey = d.open; this.q = ""; this.active = 0; this._focusPick = true; this.render(); return;
    }
    if (d.pick) { this._focusPick = true; this._pick(d.pick); return; }
    if (d.topic) {
      const key = TOPICS[d.topic][1] ? "push_off" : "push_on", was = this.draft[key] || [];
      this._set(key, was.includes(d.topic) ? was.filter((x) => x !== d.topic) : [...was, d.topic].sort());
      this.render();
      this.page.querySelector(`[data-topic="${d.topic}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (d.test) {
      const to = this.draft[d.test];
      t.disabled = true;
      this.hass.callWS(d.test === "push_notify" ? { type: "home_energy_center/push/test", targets: to } : { type: "home_energy_center/cheap/test", target: to }).then((r) => r.sent, () => false)
        .then((ok) => { t.textContent = this.t(ok ? "set.cheap.sent" : "set.cheap.failed"); t.disabled = false; });
      return;
    }
    if (d.seg) { this._set(d.seg, Number.isFinite(Number(d.v)) ? Number(d.v) : d.v); this.render(); this.host.querySelector(`[data-seg="${d.seg}"][data-v="${d.v}"]`)?.focus(); return; }
    if (d.src) {
      const ent = d.v === "ent";
      this._entMode = { ...this._entMode, [d.src]: ent };
      if (ent) { this.openKey = `${d.src}_entity`; this.q = ""; this.active = 0; this._focusPick = true; }
      else { this._set(`${d.src}_entity`, null); this.openKey = null; }
      this.render();
      if (!ent) this.host.querySelector(`[data-num="${d.src}"]`)?.focus();
      return;
    }
    if (d.clr) { this._set(d.clr, null); this.render(); return; }
    if (d.rm) {
      this._set(d.rm, (this.draft[d.rm] || []).filter((x) => x !== d.id));
      if (this.draft.icons?.[d.id]) { const ic = { ...this.draft.icons }; delete ic[d.id]; this._set("icons", Object.keys(ic).length ? ic : null); }
      if (this.draft.names?.[d.id]) { const nm = { ...this.draft.names }; delete nm[d.id]; this._set("names", Object.keys(nm).length ? nm : null); }
      if (d.rm === "consumers") { this._set(cmKey(d.id), null); this._assign([d.id], null); }
      if (d.rm === "switched") for (const field of Object.keys(SWX)) this._set(swKey(field, d.id), null);
      if (d.rm === "appliances") for (const field of Object.keys(APX)) this._set(apKey(field, d.id), null);
      if (this.dlg?.id === d.id) this._shut(true); else this.render();
      return;
    }
    if (d.act === "rm-tile") {
      for (const k of this._removal(this.dlg.tile)) this._set(k, null);
      this._shut(true);
      return;
    }
    if (d.sw) { this._set(d.sw, !this.draft[d.sw]); if (!this.draft[d.sw]) this.draft[d.sw] = false; this.render(); this.host.querySelector(`[data-sw="${d.sw}"]`)?.focus(); return; }
    if (d.act === "wb-fold") {
      this._fold(d.id, !this._folded.has(d.id));
      this._renderPage();
      this.page.querySelector(`[data-act="wb-fold"][data-id="${d.id}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (d.act === "wb-add") { this._addBox(); return; }
    if (d.act === "wb-up") { this._moveBox(d.id); return; }
    if (d.act === "wb-rm") { this._removeBox(d.id); return; }
    if (d.act === "un-add") { this._addStore(d.id); return; }
    if (d.act === "un-rm") { this._removeStore(d.id); return; }
    if (d.act === "sug-apply") { this._applySuggestion(); return; }
    if (d.act === "sug-hide") { this._hideSuggestion(); return; }
    if (d.act === "reset") { this.draft = structuredClone(this.saved); this.errors = {}; this._entMode = {}; this.render(); return; }
    if (d.act === "save") this.save();
  }

  _pick(id) {
    const f = FIELDS[this.openKey];
    if (!f) return;
    if (f.swap) { this._swap(f.swap, id); return; }
    if (f.k === "dv_switch") { this.devices.pickSwitch(this.dlg, id); this.openKey = null; this.q = ""; this.render(); this.modal.querySelector(".st-sub input")?.focus(); return; }
    if (this.dlg?.add) {
      // A new system or device: on to its dialog, where Cancel still takes it back.
      this._set(f.k, [...(this.draft[f.k] || []), id]);
      this.dlg = this._target(`${this.dlg.s.id}|=${id}`);
      this.openKey = null;
      this.q = "";
      this.render();
      this.modal.querySelector("input")?.focus();
    } else if (f.multi) {
      this._set(f.k, [...(this.draft[f.k] || []), id]);
      this.q = "";
      this.render(); // stays open to add more
    } else {
      // A calendar holds more than holidays: a word to start with, unless there was a calendar before.
      if (f.k === "away_entity" && awayKind(id) === "cal" && awayKind(this.draft.away_entity) !== "cal") this._set("away_word", this.t("aw.word"));
      this._set(f.k, id);
      this._close();
    }
  }

  // Another sensor for a listed system or device: its place, name, symbol and extras move along.
  _swap({ list, id }, to) {
    const d = this.draft;
    // A measured device may be an appliance too, and stand for a switch or the heat pump: all of it moves along.
    const lists = ["consumers", "appliances"].includes(list) ? ["consumers", "appliances"].filter((l) => d[l]?.includes(id)) : [list];
    for (const l of lists) d[l] = d[l].map((x) => (x === id ? to : x));
    if (d.hp_device === id && lists.includes("consumers")) d.hp_device = to;
    for (const sw of d.switched || []) if (d[swKey("sensor", sw)] === id && lists.includes("consumers")) d[swKey("sensor", sw)] = to;
    if (list === "pv_power" && d.forecast_of) d.forecast_of = Object.fromEntries(Object.entries(d.forecast_of).map(([e, pv]) => [e, pv.map((x) => (x === id ? to : x))]));
    for (const map of ["names", "icons", "group_of"]) if (d[map]?.[id] != null) { d[map] = { ...d[map], [to]: d[map][id] }; delete d[map][id]; }
    for (const field of Object.keys(PVX)) if (d[pvxKey(field, id)] != null) { d[pvxKey(field, to)] = d[pvxKey(field, id)]; delete d[pvxKey(field, id)]; }
    if (d[cmKey(id)] != null) { d[cmField(to).k] = d[cmKey(id)]; delete d[cmKey(id)]; }
    for (const field of Object.keys(SWX)) if (d[swKey(field, id)] != null) { d[swField(field, to).k] = d[swKey(field, id)]; delete d[swKey(field, id)]; }
    if (lists.includes("appliances")) for (const field of Object.keys(APX)) if (d[apKey(field, id)] != null) { d[apField(field, to).k] = d[apKey(field, id)]; delete d[apKey(field, id)]; }
    delete this.errors[cmKey(id)];
    delete this.errors[list];
    this.dlg = { ...this._target(`${this.dlg.s.id}|=${this.dlg.id === id || !this.dlg.device ? to : this.dlg.id}`), was: this.dlg.was };
    this.openKey = null;
    this.q = "";
    this.render();
    this.modal.querySelector(`[data-open^="swap~"]`)?.focus();
  }

  _input(e) {
    const t = e.target;
    if (t.dataset.wbname) {
      const id = t.dataset.wbname;
      this._draft[wbKey(id, "name")] = t.value;
      const h = this.page.querySelector(`#sh-car-${id} span`);
      if (h) h.textContent = this._wbName(id);
      this._syncBar();
      return;
    }
    if (t.dataset.text) { this._set(t.dataset.text, t.value); this._syncBar(); this._liveNotes(); return; }
    if (t.dataset.hour) { this._set(t.dataset.hour, Number(t.value)); this.render(); this.host.querySelector(`[data-hour="${t.dataset.hour}"]`)?.focus(); return; }
    if (t.dataset.who) {
      const k = t.dataset.who, was = this.draft[k] || [];
      if (this.dlg) this.dlg.whoOpen = !!this.modal.querySelector(".st-who details")?.open;
      this._set(k, t.checked ? [...was, t.value] : was.filter((id) => id !== t.value));
      this.render();
      this.modal.querySelector(`[data-who="${k}"][value="${CSS.escape(t.value)}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (t.dataset.zaentry) { this._set(t.dataset.zaentry, t.value); this.render(); this.host.querySelector(`[data-zaentry="${t.dataset.zaentry}"]`)?.focus(); return; }
    if (t.dataset.fcb != null) {
      this.forecast.toggleBank(t.dataset.fcb, t.checked);
      this.render();
      this.modal.querySelector(`[data-fcb="${CSS.escape(t.dataset.fcb)}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (t.dataset.fcs) {
      this.forecast.toggle(t.dataset.fcs, t.checked, this.dlg.pv);
      this.render();
      this.modal.querySelector(`[data-fcs="${CSS.escape(t.dataset.fcs)}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (t.dataset.q) {
      this.q = t.value;
      this.active = 0;
      const f = FIELDS[t.dataset.q];
      const pop = this.host.querySelector(".ep-pop");
      const tmp = document.createElement("div");
      tmp.innerHTML = this._pop(f);
      pop.lastElementChild.replaceWith(tmp.firstElementChild.lastElementChild);
      t.setAttribute("aria-activedescendant", this._opts.length ? "op-0" : "");
      return;
    }
    if (t.dataset.gcolin != null) { this._editGroup(t.dataset.gcolin, { color: t.value }); t.closest(".gpal")?.querySelectorAll("[aria-pressed]").forEach((b) => b.setAttribute("aria-pressed", "false")); t.parentElement.classList.add("on"); t.setAttribute("aria-label", `${t.getAttribute("aria-label").replace(/ #[0-9a-f]{6}$/i, "")} ${t.value}`); t.parentElement.style.setProperty("--c", `color-mix(in srgb,${t.value} calc(100% - var(--gl,0%)),#fff)`); return; }
    if (t.dataset.gname != null) {
      this._editGroup(t.dataset.gname, { name: t.value });
      this._syncBar();
      return;
    }
    if (t.dataset.nm != null) {
      const nm = { ...(this.draft.names || {}) }, v = t.value.trim();
      if (v) nm[t.dataset.nm] = v; else delete nm[t.dataset.nm];
      this._set("names", Object.keys(nm).length ? nm : null);
      const h = !this.dlg && t.dataset.nm === this.draft.ev_power && this.page.querySelector("#sh-car span");
      if (h) h.textContent = v || this._carPh();
      const st = !this.dlg && t.closest(".st-wb")?.querySelector(".st-fold>span");
      if (st && t.closest(".st-name")) st.textContent = this._shown(t.dataset.nm);
      this._syncBar();
      return;
    }
    if (t.dataset.gf || (t.dataset.gfw != null && t.dataset.gk)) {
      if (t.dataset.gf) this._gfPut({ [t.dataset.gf]: t.dataset.gf === "from" ? t.value : t.value === "" ? null : Number(t.value) });
      else this._gfPut({ windows: this.draft.grid_fee.windows.map((w, i) => (i === Number(t.dataset.gfw) ? { ...w, [t.dataset.gk]: t.value } : w)) });
      delete this.errors.grid_fee;
      t.closest(".f")?.classList.remove("bad");
      t.closest(".f")?.querySelector(".ferr")?.remove();
      this._syncBar();
      return;
    }
    if (t.dataset.tf || t.dataset.tfnew != null) {
      const k = t.dataset.tk, v = k && k !== "from" ? (t.value === "" ? null : Number(t.value)) : t.value;
      if (k) this._set("tariffs", this.draft.tariffs.map((r, i) => {
        if (i !== Number(t.dataset.tf)) return r;
        const { [k]: _, ...rest } = r;
        return v == null || v === "" ? rest : { ...rest, [k]: v };
      }));
      else { this._set("tariff_from", v); delete this.errors.tariffs; }
      t.closest(".f").classList.remove("bad");
      t.closest(".f").querySelector(".ferr")?.remove();
      this._syncBar();
      return;
    }
    if (t.dataset.num) {
      const k = t.dataset.num;
      this._set(k, t.value === "" ? null : Number(t.value));
      const f = FIELDS[k], kwn = t.closest(".f").querySelector("[data-kw]");
      if (f?.amps && kwn) kwn.textContent = this._ampsNote(f, this._amps());
      t.closest(".f").classList.remove("bad");
      t.closest(".f").querySelector(".ferr")?.remove();
      this._syncBar();
    }
  }

  // Update only the save bar while typing, so the number field keeps its focus.
  _syncBar() {
    const bar = this.host.querySelector(".savebar");
    if (!!bar === this.dirty) return;
    // Only the page: the dialog with the field being typed in stays as it is.
    this._renderPage();
  }

  _key(e) {
    if (e.key === "Enter" && e.target.dataset.gnew != null) { e.preventDefault(); this._createGroup(); return; }
    if (!this.openKey) return;
    const n = this._opts?.length || 0;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (this.dlg?.add) this._shut(false); else this._close(); return; }
    if (!e.target.dataset.q) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!n) return;
      this.active = (this.active + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
      this.host.querySelectorAll(".ep-pop li").forEach((li, i) => li.setAttribute("aria-selected", i === this.active));
      this.host.querySelector(`#op-${this.active}`)?.scrollIntoView({ block: "nearest" });
      e.target.setAttribute("aria-activedescendant", `op-${this.active}`);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (n) { this._focusPick = true; this._pick(this._opts[this.active]); }
    }
  }

  // The first tile with an error, on the open page or else on any other.
  _firstBad() {
    const box = document.createElement("template");
    for (const s of [...CARDS, { id: "archive" }].sort((a, b) => (b.id === this._open) - (a.id === this._open))) {
      box.innerHTML = this._as(null, () => (s.id === "archive" ? this._sourceCard() : this._cards(s)));
      const el = box.content.querySelector(".bad[data-tile]");
      if (el) return { page: s.id, tile: el.dataset.tile };
    }
    return null;
  }

  async save() {
    // Fill defaults for visible number fields, like the server would.
    // Hidden fields (battery removed, price from a sensor) are kept, so adding the battery again
    // brings back its capacity and reserve. If only they fail the check (a stale entity nobody
    // can see), save once more without them.
    const shown = {}, hidden = {};
    for (const [k, v] of Object.entries(this.draft)) if (FIELDS[k] && !FIELDS[k].pv && !FIELDS[k].dev && !FIELDS[k].sw && !FIELDS[k].ap) (this._visible(FIELDS[k]) ? shown : hidden)[k] = v;
    for (const f of Object.values(FIELDS)) if (!f.sw && !f.ap && (f.t === "num" || f.t === "seg") && shown[f.k] == null && f.def != null && this._visible(f)) shown[f.k] = f.def;
    let out = { ...hidden, ...shown };
    // Own symbols, only for sensors still listed.
    const listed = new Set([...(this.draft.pv_power || []), ...(this.draft.consumers || []), ...(this.draft.switched || []), ...(this.draft.appliances || [])]);
    const switches = {};
    for (const id of this.draft.switched || []) {
      const x = {};
      for (const field of Object.keys(SWX)) if (!this._empty(swKey(field, id))) x[field] = this.draft[swKey(field, id)];
      if (Object.keys(x).length) switches[id] = x;
    }
    if (Object.keys(switches).length) out.switch_devices = switches;
    // Appliances: only what is set; a socket's switch-off goes with the socket.
    const setup = {};
    for (const id of this.draft.appliances || []) {
      const x = {};
      for (const field of Object.keys(APX)) if (!this._empty(apKey(field, id)) && this._visible(apField(field, id))) x[field] = this.draft[apKey(field, id)];
      if (x.off_after === false) delete x.off_after;
      if (Object.keys(x).length) setup[id] = x;
    }
    if (Object.keys(setup).length) out.appliance_setup = setup;
    // Which systems a forecast covers: only where it is not simply all of them.
    const pvs = this.draft.pv_power || [];
    const covers = Object.fromEntries(Object.entries(this.draft.forecast_of || {}).filter(([id]) => (this.draft.forecast_sources || []).includes(id))
      .map(([id, pv]) => [id, pv.filter((x) => pvs.includes(x))]).filter(([, pv]) => pv.length && pv.length < pvs.length));
    if (Object.keys(covers).length) out.forecast_of = covers;
    if (!(this.draft.consumers || []).includes(out.hp_device) || !(out.hp_boost || out.hp_block)) delete out.hp_device;
    if (!out.balcony_forecast?.length) delete out.balcony_forecast_in;
    const extras = {}, strings = [];
    const banked = new Set([null, ...this._units("bk")].map((id) => this._as(id, () => this.draft.balcony_power && this.draft.balcony_pv)));
    for (const id of [...(this.draft.pv_power || []), ...this._plantPvs()]) {
      const x = {};
      for (const field of banked.has(id) ? BANK_PVX : Object.keys(PVX)) if (!this._empty(pvxKey(field, id))) x[field] = this.draft[pvxKey(field, id)];
      if (Object.keys(x).length) extras[id] = x;
      strings.push(...(x.strings || []));
    }
    if (Object.keys(extras).length) out.pv_extras = extras;
    const meters = Object.fromEntries((this.draft.consumers || []).filter((id) => !this._empty(cmKey(id))).map((id) => [id, this.draft[cmKey(id)]]));
    if (Object.keys(meters).length) out.consumer_meters = meters;
    // Further wallboxes: what is set of each, in their order; the server fills in the defaults.
    const boxes = (this._draft.wb_list || []).map((id) => {
      const pre = `wb~${id}~`, x = { id };
      for (const [k, v] of Object.entries(this._draft)) if (k.startsWith(pre) && v !== "" && v != null && !(Array.isArray(v) && !v.length)) x[k.slice(pre.length)] = structuredClone(v);
      if (typeof x.name === "string") x.name = x.name.trim();
      if (!x.name) delete x.name;
      return x;
    });
    if (boxes.length) out.wallboxes = boxes;
    // Further storages: only the fields that apply; the server fills in the defaults.
    for (const [kind, x] of Object.entries(STORES)) {
      const list = this._units(kind).map((id) => this._as(id, () => ({ id, ...Object.fromEntries(Object.entries(FIELDS)
        .filter(([k, f]) => x.own(k) && !this._empty(k) && this._visible(f)).map(([k]) => [k, structuredClone(this.draft[k])])) })));
      if (list.length) out[x.conf] = list;
    }
    const groups = this._groups().map((g) => ({ ...g, name: g.name.trim() })).filter((g) => g.name);
    if (groups.length) out.groups = groups;
    const groupOf = Object.fromEntries(Object.entries(this.draft.group_of || {}).filter(([id, g]) => (this.draft.consumers || []).includes(id) && groups.some((x) => x.id === g)));
    if (Object.keys(groupOf).length) out.group_of = groupOf;
    const named = new Set([...listed, ...strings, this.draft.battery_power, ...this._elsewhere("battery_power"), ...this._plantPvs(), this.draft.ev_power,
      ...(this.draft.wb_list || []).map((id) => this.draft[wbKey(id, "ev_power")])].filter(Boolean));
    const icons = Object.fromEntries(Object.entries(this.draft.icons || {}).filter(([id]) => listed.has(id)));
    if (Object.keys(icons).length) out.icons = icons;
    const names = Object.fromEntries(Object.entries(this.draft.names || {}).map(([id, n]) => [id, String(n).trim()]).filter(([id, n]) => n && named.has(id)));
    if (Object.keys(names).length) out.names = names;
    // Storage without modules is no valid balcony plant: its value is not sent, so it is not kept after saving either.
    if (!out.balcony_pv) delete out.balcony_power;
    // A hidden switch (of a removed wallbox or battery) that a visible role uses now would be refused as a double.
    const used = new Set([...(shown.switched || []), ...SWITCH_ROLES.map((k) => shown[k])].filter(Boolean));
    for (const k of SWITCH_ROLES) if (k in hidden && used.has(hidden[k])) delete out[k];
    this.busy = true;
    this.render();
    const sent = structuredClone(this.draft);
    try {
      const send = () => this.hass.callWS({ type: "home_energy_center/config/set", config: out });
      let r = await send();
      const errs = Object.keys(r.errors || {});
      // The retry drops only the hidden fields: names, symbols, groups, meters and extras stay.
      if (!r.ok && errs.length && errs.every((k) => k in hidden)) { out = Object.fromEntries(Object.entries(out).filter(([k]) => !(k in hidden))); r = await send(); }
      if (r.ok) {
        this.saved = flatten(out);
        // What was changed while it was being saved stays, as a new change.
        const now = this.draft;
        this.draft = flatten(out);
        for (const k of new Set([...Object.keys(now), ...Object.keys(sent)])) {
          if (JSON.stringify(now[k]) === JSON.stringify(sent[k])) continue;
          if (k in now) this.draft[k] = now[k]; else delete this.draft[k];
        }
        this.errors = {};
        if (r.not_released) this.ctx.toast([...new Set(r.not_released.map((x) => x.split("~")[0]))].map((x) => this.t(`set.lost.${x}`)).join(" "), true);
        else this.ctx.toast(this.t(r.changed ? "set.saved" : "set.noChange"));
        this.ctx.onSaved?.();
        if (r.changed) this.forecast.reload(() => this._refresh());
      } else {
        this.errors = r.errors || {};
        const unseen = Object.keys(this.errors).filter((k) => !UNIT_ERR.test(k) && (!FIELDS[k] || !this._visible(FIELDS[k])));
        this.ctx.toast(unseen.length
          ? this.t("set.notSaved", { list: unseen.map((k) => `${FIELDS[k] ? this._label(k) : { names: this.t("set.nameLabel"), icons: this.t("set.sym"), groups: this.t("set.groups"), group_of: this.t("set.group") }[k] || k} (${errText(this.t, this.errors[k], FIELDS[k])})`).join(", ") })
          : this.t("set.check"), true);
      }
    } catch (err) {
      this.ctx.toast(this.t("set.saveFail", { e: err?.message || err }), true);
    } finally {
      this.busy = false;
      this.render();
      // Show the first field the server refused, in its tile's dialog.
      const bad = Object.keys(this.errors).length && this._firstBad();
      if (bad) { if (bad.page !== this._open) this.ctx.go(bad.page); if (/^(car|balcony|battery)[@|]/.test(bad.tile)) { const at = this._target(bad.tile); this._fold(at.wb || at.s.id, false); this._renderPage(); } this._show(bad.tile); }
    }
  }
}

const norm = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== "" && v != null && v !== false && !(Array.isArray(v) && !v.length)).sort(([a], [b]) => a.localeCompare(b)));
