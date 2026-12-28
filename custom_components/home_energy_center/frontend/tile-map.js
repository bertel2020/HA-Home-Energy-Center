// Energy flow as tiles with a distribution hub, desktop lines and a compact mobile layout.
// Pure rendering: the panel builds the model, this draws it. Same model as before:
//   { sources: [Station], consumers: [Station], hub: {label, valueText, mix:[{c,w}], caption} }
//   Station: { k, label, sub, pill, value, na, c, icon, dir: "in"|"out", lanes: [Lane], soc, reserve, series }
//   Lane:    { c, w, title, tags, na }
//   series:  { v: [W|null per hour], now, sel, fc, lo, hi }  (today's hours for the sparkline)
// Colours are CSS custom property names without "--" (pv, grid, ret, bat, bat-in, ev, ink, idle).
// DOM nodes are kept across updates (values arrive every second), so the dot animation never restarts.

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const ICONS = {
  panel: '<path d="M5 4h14l2 10H3z"/><path d="M4 9h16M9.7 4l-.6 10M14.3 4l.6 10M12 14v6M8 20h8"/>',
  sun: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  grid: '<path d="M12 2 7 22M12 2l5 20M8.5 15h7M9.6 10h4.8M5 6h14M7 6l5 4 5-4"/>',
  bat: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10.5v3M6.5 10v4M9.5 10v4"/>',
  car: '<g transform="translate(0 -1)"><path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/></g>', // as on the tab (ui.js), centred
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
  dots: '<circle cx="6" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18" cy="12" r="1.3"/>',
  house: '<path d="M3 11 12 3l9 8M5 9.5V21h14V9.5"/>',
  heatpump: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="1"/><path d="M12 11c0-2.5 1-4 3-4M13 12c2.5 0 4 1 4 3M12 13c0 2.5-1 4-3 4M11 12c-2.5 0-4-1-4-3"/>',
  water: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/><path d="M9.5 14.5a2.5 2.5 0 0 0 2.5 2.5"/>',
  heat: '<path d="M8 3c-1.6 2 1.6 4 0 6s1.6 4 0 6M12 3c-1.6 2 1.6 4 0 6s1.6 4 0 6M16 3c-1.6 2 1.6 4 0 6s1.6 4 0 6M4 20h16"/>',
  washer: '<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="12" cy="13" r="4.5"/><path d="M8 6.5h.01M11 6.5h3"/>',
  fridge: '<rect x="6" y="2.5" width="12" height="19" rx="2"/><path d="M6 10h12M9 5.5v2M9 13v3"/>',
  cook: '<path d="M4 10h16v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM2 10h2M20 10h2M9.5 6.5c0-1.5 1-1.5 1-3M13.5 6.5c0-1.5 1-1.5 1-3"/>',
  server: '<rect x="4" y="3.5" width="16" height="7" rx="1.5"/><rect x="4" y="13.5" width="16" height="7" rx="1.5"/><path d="M8 7h.01M8 17h.01M12 7h4M12 17h4"/>',
  pc: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M9 20h6M12 16v4"/>',
  tv: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="m8 3 4 4 4-4"/>',
  light: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"/>',
  fan: '<circle cx="12" cy="12" r="1.5"/><path d="M12 10.5C12 6 14 4 16.5 5S16 10 13.3 11.2M13.5 12c4.5 0 6.5 2 5.5 4.5S14 16 12.8 13.3M12 13.5c0 4.5-2 6.5-4.5 5.5S8 14 10.7 12.8M10.5 12C6 12 4 10 5 7.5S10 8 11.2 10.7"/>',
  pool: '<path d="M2 14c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 19c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M8 10V5a2 2 0 0 1 4 0M16 10V4"/>',
  dryer: '<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="12" cy="13" r="4.5"/><path d="M8 6.5h.01M11 6.5h5M9.8 13c.7-.9 1.5.9 2.2 0s1.5.9 2.2 0"/>',
  dish: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 8h16M8 5.5h.01M11 5.5h5M8.5 12v5.5M12 12v5.5M15.5 12v5.5"/>',
  coffee: '<path d="M5 9h11v4a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10.5h1.5a2.5 2.5 0 0 1 0 5H15.5M4 21h13M8.5 3.5c0 1.5-1 1.5-1 3M12.5 3.5c0 1.5-1 1.5-1 3"/>',
  bike: '<circle cx="5.5" cy="16" r="3.5"/><circle cx="18.5" cy="16" r="3.5"/><path d="M5.5 16 9 9h7l2.5 7M9 9l3.5 7L16 9M8 6.5h3M16 9l-1-3h2"/>',
  tools: '<path d="M14.5 3.5a5 5 0 0 0-4.3 6.8L3.8 16.7a2 2 0 0 0 2.9 2.9l6.4-6.4a5 5 0 0 0 6.8-4.3l-3 1.3-2.5-1-1-2.5z"/>',
  wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.5 16a5 5 0 0 1 7 0M12 19.5h.01"/>',
  sauna: '<path d="M3 20h18M5 20v-4h14v4M7.5 12c0-1.5 1-1.5 1-3s-1-1.5-1-3M12 12c0-1.5 1-1.5 1-3s-1-1.5-1-3M16.5 12c0-1.5 1-1.5 1-3s-1-1.5-1-3"/>',
  garage: '<path d="M3 21V9l9-5 9 5v12M7 21v-8h10v8M7 16h10"/>',
  roof: '<path d="M2 10.5 12 3l10 7.5M5.5 12h13l1.5 7.5H4zM4.8 15.8h14.4M10 12l-.5 7.5M14 12l.5 7.5"/>',
  balcony: '<path d="M6 3h12l1.5 7h-15zM10 3l-.4 7M14 3l.4 7M3 14h18M3 21h18M6 14v7M10 14v7M14 14v7M18 14v7"/>',
  carport: '<path d="M2 8.5 12 4l10 4.5M5 7.2V21M19 7.2V21M8 18.5v-2.5l1.3-3h5.4l1.3 3v2.5z"/><circle cx="10" cy="19" r=".6"/><circle cx="14" cy="19" r=".6"/>',
  wind: '<circle cx="12" cy="9" r="1.3"/><path d="M12 10.3V21M9 21h6M12 7.7V2.5M13.1 9.6l4.6 2.7M10.9 9.6l-4.6 2.7"/>',
};

// A fitting symbol for a PV system, guessed from its name and entity id; the sun without a hint.
const GUESS_PV = [
  ["balcony", /balkon|balcony|bkw|steckersolar|plug[-_ ]?in/],
  ["carport", /carport/],
  ["garage", /garage/],
  ["wind", /wind/],
  ["roof", /dach|roof/],
];
// Stations with a charge level: the home battery and the balcony storage.
const STORAGE = { has: (k) => /^ba[tl](~|$)/.test(k) }; // "bal~bk2": a further one

export function guessPv(...hints) {
  const s = hints.filter(Boolean).join(" ").toLowerCase();
  return GUESS_PV.find(([, re]) => re.test(s))?.[0] || "sun";
}

// A fitting symbol for a consumer, guessed from its HA icon, name and entity id (German and English).
// The order matters: "Wärmepumpe" must win over "Pumpe", "Warmwasser" over "Wasser"/"Heizung".
const GUESS = [
  ["heatpump", /w(ä|ae)rmepumpe|heat[-_ ]?pump|\bwp\b/],
  ["sauna", /sauna|dampfbad|steam[-_ ]?room/],
  ["water", /warmwasser|boiler|water[-_ ]?heater|hot[-_ ]?water|durchlauf|therme|water-boiler/],
  ["heat", /heiz|fbh|fu(ß|ss)boden|floor|heater|heating|radiator|infrarot/],
  ["fan", /klima|air[-_ ]?con|\bac\b|l(ü|ue)ft|ventil|\bfan\b|hvac|dehumid|entfeucht/],
  ["dryer", /trockner|dryer|tumble/],
  ["dish", /sp(ü|ue)lmaschine|geschirr|dish/],
  ["washer", /wasch|washer|washing/],
  ["fridge", /k(ü|ue)hl|gefrier|fridge|freezer/],
  ["coffee", /kaffee|coffee|espresso|siebtr(ä|ae)ger/],
  ["cook", /herd|ofen|oven|stove|koch|cook|induktion|k(ü|ue)che|kitchen|kettle|toaster/],
  ["wifi", /router|wlan|wi-?fi|fritz|internet|modem/],
  ["server", /server|\bnas\b|rack|netzwerk|network|switch\b/],
  ["pc", /schreibtisch|desk|\bpc\b|computer|b(ü|ue)ro|office|monitor|laptop|workstation/],
  ["tv", /\btv\b|fernseh|television|beamer|projector|media|multimedia|sonos|speaker/],
  ["light", /licht|light|lamp|leucht|bulb/],
  ["pool", /pool|teich|pond|pumpe|pump/],
  ["bike", /e[-_ ]?bike|fahrrad|pedelec|\bbike\b|scooter/],
  ["tools", /werkstatt|workshop|werkzeug|\btools?\b|kompressor|compressor|s(ä|ae)ge|schwei(ß|ss)/],
  ["garage", /garage/],
  ["car", /wallbox|auto\b|\bcar\b|ev[-_ ]?charger/],
];
export function guessIcon(...hints) {
  const s = hints.filter(Boolean).join(" ").toLowerCase();
  return GUESS.find(([, re]) => re.test(s))?.[0] || "plug";
}
export const icon = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[k] || ICONS.plug}</svg>`;
const SVGNS = "http://www.w3.org/2000/svg";

// The hub ring draws itself once when the map is built. @property does not work inside a
// shadow root, so the angle is registered here; without it the ring simply appears.
try { CSS.registerProperty({ name: "--ec-sweep", syntax: "<angle>", inherits: false, initialValue: "360deg" }); } catch { /* already registered or unsupported */ }

// Comet speed follows power, in a few steps so a value that wobbles does not restart the motion.
const dur = (w) => (w >= 5000 ? 1.4 : w >= 2000 ? 1.9 : w >= 700 ? 2.4 : w >= 200 ? 3 : 3.6);
const IDLE_SHOWN = 2;

export const STYLE = `
.tm{--tile:var(--surface);--hair:color-mix(in srgb,var(--ink) 13%,transparent);--hair-2:color-mix(in srgb,var(--ink) 22%,transparent);--ease:cubic-bezier(.2,.8,.2,1);
--lift:0 1px 2px color-mix(in srgb,var(--ink) 8%,transparent),0 4px 10px -4px color-mix(in srgb,var(--ink) 10%,transparent);
--lift-hi:0 2px 4px color-mix(in srgb,var(--ink) 8%,transparent),0 10px 20px -8px color-mix(in srgb,var(--ink) 16%,transparent);
--glow-a:.26;--line-a:.9;--disc:color-mix(in srgb,var(--surface) 88%,transparent);
position:relative;isolation:isolate;display:grid;grid-template-columns:minmax(0,300px) 184px minmax(0,300px);justify-content:center;align-items:center;gap:clamp(36px,5vw,84px);padding:10px 0 8px}
:host([dark]) .tm{--tile:color-mix(in srgb,var(--surface),#fff 5%);--hair:rgba(220,235,225,.1);--hair-2:rgba(220,235,225,.2);--lift:0 1px 0 rgba(255,255,255,.05) inset,0 1px 2px rgba(0,0,0,.4),0 6px 14px -6px rgba(0,0,0,.6);--lift-hi:0 1px 0 rgba(255,255,255,.05) inset,0 2px 4px rgba(0,0,0,.4),0 12px 22px -8px rgba(0,0,0,.7);--glow-a:.34;--line-a:1}
/* A faint light behind the hub in the colour of the biggest source, and a dotted floor that fades out */
.tm::before{content:"";position:absolute;inset:-8px 0;z-index:-2;pointer-events:none;
  background:radial-gradient(closest-side,color-mix(in srgb,var(--glow,var(--mute)) calc(var(--glow-a) * 22%),transparent),transparent 92%) center/min(100%,760px) 100% no-repeat,
    radial-gradient(color-mix(in srgb,var(--ink) 7%,transparent) 1px,transparent 1.2px) 0 0/22px 22px;
  -webkit-mask:radial-gradient(60% 70% at 50% 50%,#000,transparent);mask:radial-gradient(60% 70% at 50% 50%,#000,transparent)}
.tm>svg.ln{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible;z-index:-1}
.tm .col{display:flex;flex-direction:column;gap:9px;min-width:0}
.tm .src{grid-column:1}.tm .mid{grid-column:2}.tm .dst{grid-column:3}
/* The columns stretch and the tiles stay centred; a group heading (house / surplus) stays on top. */
.tm:not(.v) .col{align-self:stretch}.tm:not(.v) .col>h4:first-child{margin-bottom:auto}.tm:not(.v) .col>:first-child:not(h4){margin-top:auto}.tm:not(.v) .col>:last-child{margin-bottom:auto}
.tm .col h4{margin:0 0 0 4px;font:500 13px/1.2 var(--sans);color:var(--faint);font-variant-numeric:tabular-nums}
.tm .col h4.grp-sur{margin-top:8px;padding-top:12px;border-top:1px dashed color-mix(in srgb,var(--ok) 45%,transparent);color:color-mix(in srgb,var(--ok) 80%,var(--ink))}

/* Tiles: plain surface a step off the stage, a visible hairline and a tight shadow */
.tm .tile{--c:var(--mute);position:relative;display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:3px 10px;width:100%;min-height:50px;padding:8px 12px;
  border:1px solid var(--hair);border-radius:18px;background:var(--tile);box-shadow:var(--lift);color:var(--ink);font:inherit;text-align:left;cursor:pointer;
  transition:transform .3s var(--ease),box-shadow .3s var(--ease),border-color .3s,opacity .3s}
@media(hover:hover){.tm .tile:hover{transform:translateY(-1px);box-shadow:var(--lift-hi);border-color:var(--hair-2)}}
.tm .tile:active{transform:scale(.985)}
.tm .tile[aria-pressed=true]{border-color:color-mix(in srgb,var(--c) 70%,transparent)}
.tm .tile:focus-visible,.tm .hub:focus-visible,.tm .chip:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.tm .tile[data-dim]{opacity:.4}
.tm .tile.rest{border-style:dashed;border-color:var(--hair-2)}
.tm .tile.est{border-style:dashed;border-color:color-mix(in srgb,var(--warnc) 50%,transparent)}
.tm .tile.est .jw{filter:saturate(.3)}
.tm .tile.est .tile-status{--c:var(--warnc)}
.tm .tile-body{display:flex;flex-direction:column;gap:5px;min-width:0}
.tm .tile-label{display:flex;align-items:center;gap:8px;min-width:0;color:var(--mute);font-size:13px;font-weight:500;line-height:1.25}
.tm .tile-label .nm{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm .tile-status{flex:none;display:inline-flex;align-items:center;height:21px;padding:0 8px;border-radius:99px;background:color-mix(in srgb,var(--c) 14%,transparent);color:color-mix(in srgb,var(--c) 60%,var(--ink));font:600 12px var(--sans)}
.tm .tv{display:flex;align-items:baseline;gap:4px;white-space:nowrap;font-variant-numeric:tabular-nums}
.tm .tv b{font:500 19px/1.05 var(--sans);letter-spacing:-.03em}
.tm .tv span{font:500 13px var(--sans);color:var(--mute)}
.tm .tv b.na{font:600 14px/1.25 var(--sans);letter-spacing:0;color:var(--mute);white-space:normal}
.tm .tile small{display:block;color:var(--faint);font-size:12px;line-height:1.3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* Origin of a target: a small bar of sun, battery and grid plus the own share */
.tm .tile-origin{display:flex;align-items:center;gap:8px;min-width:0;overflow:hidden;color:var(--faint);font-size:12px;white-space:nowrap}
.tm .tile-origin .mb{display:inline-flex;flex:none;width:44px;height:5px;border-radius:3px;overflow:hidden;gap:1.5px}
.tm .tile-origin .mb i{display:block;height:100%;background:var(--origin)}

/* Icons: one flat square for every tile; solid in its colour while power flows, tinted when idle,
   a quiet neutral square for devices without an energy colour */
.tm .jw{position:relative;display:grid;place-items:center;flex:none;width:34px;height:34px;border-radius:10px;color:#fff;background:var(--c)}
.tm .jw svg{width:18px;height:18px;stroke-width:1.9}
.tm .tile.idle .jw{background:color-mix(in srgb,var(--c) 14%,var(--tile));color:color-mix(in srgb,var(--c) 80%,var(--ink))}
.tm .tile.plain .jw{background:color-mix(in srgb,var(--ink) 8%,var(--tile));color:color-mix(in srgb,var(--ink) 75%,var(--tile))}

/* Sources: big value, caption, today's curve across the tile */
.tm .src .tile{grid-template-columns:auto minmax(0,1fr);align-items:start;padding:10px 12px}
.tm .src .jw{width:36px;height:36px;border-radius:11px}.tm .src .jw svg{width:19px;height:19px}
.tm .src .tv b{font-size:24px;letter-spacing:-.035em}.tm .src .tv span{font-size:13px}
.tm .tile-extra{grid-column:1/-1;min-width:0}
.tm .spw{position:relative;display:block;margin-top:4px}
.tm .spw .sp{margin:0;height:26px}
.tm .spw .now{position:absolute;width:8px;height:8px;margin:-4px 0 0 -4px;border-radius:50%;background:var(--c);box-shadow:0 0 0 3px color-mix(in srgb,var(--c) 22%,transparent)}
.sp{display:block;width:100%;height:30px;margin-top:6px;overflow:visible}
.tm .socb{display:grid;grid-template-columns:1fr auto;align-items:center;gap:10px;margin-top:8px;font:600 14px var(--sans);font-variant-numeric:tabular-nums}
.tm .soc-track{position:relative;height:8px;border-radius:4px;background:color-mix(in srgb,var(--ink) 10%,transparent)}
.tm .soc-track i{position:absolute;inset:0 auto 0 0;border-radius:4px;background:var(--c)}
.tm .soc-track u{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;border-radius:1px;background:var(--mute)}

.tm .dst .tile .tv b{text-align:right}
/* Wide: a source reads like a target, name and caption left, the reading right; the curve runs
   flat below, so the column stays low. */
.tm:not(.v) .src .tile{grid-template-columns:auto minmax(0,1fr) auto;grid-template-rows:auto auto auto;align-items:center;gap:1px 10px;padding:8px 12px}
.tm:not(.v) .src .tile-body{display:contents}
.tm:not(.v) .src .jw{grid-column:1;grid-row:1/span 2}
.tm:not(.v) .src .tile-label{grid-column:2;grid-row:1;gap:6px}
.tm:not(.v) .src .tile small{grid-column:2;grid-row:2}
.tm:not(.v) .src .tile:not(:has(small)) .tile-label{grid-row:1/span 2}
.tm:not(.v) .src .tv{grid-column:3;grid-row:1/span 2;justify-self:end}
.tm:not(.v) .src .tv b{font-size:22px}
.tm:not(.v) .src .tile-extra{grid-row:3;margin-top:4px}
.tm:not(.v) .src .tile-extra.socb{margin-top:8px}
.tm:not(.v) .src .spw{margin-top:0}
.tm:not(.v) .src .spw .sp{height:20px}
/* A storage with its own modules: two rows below the charge level. */
.tm .src .tile .parts{grid-column:1/-1;grid-row:4;display:grid;gap:6px;min-width:0;margin-top:9px;padding-top:8px;border-top:1px solid var(--hair);font-size:13px;color:var(--mute)}
.tm .part{display:flex;align-items:center;gap:8px;min-width:0}
.tm .part>svg{flex:none;width:16px;height:16px;color:var(--p)}
.tm .part .pn{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm .part .mini{flex:1;min-width:0}.tm .part .mini .sp{height:16px;margin:0}
.tm .part b{flex:none;color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.tm .part.off,.tm .part.off>svg,.tm .part.off b{color:var(--faint)}
/* All targets share one size; the biggest only gets an edge in its colour */
.tm .dst .tile{min-height:64px}
.tm .tile[data-primary]{border-color:color-mix(in srgb,var(--c) 60%,var(--tile));box-shadow:0 0 0 1px color-mix(in srgb,var(--c) 60%,var(--tile)),var(--lift)}
/* Battery as a target: its charge level as a slim bar in the second line */
.tm .tile-origin .mb.soc{width:56px;gap:0;background:color-mix(in srgb,var(--ink) 9%,transparent)}
.tm .tile-origin .mb.soc i{background:var(--c)}
.tm .tile-origin .mb.shares{width:56px;gap:1px}
.tm .tile-origin .mb.shares i{background:var(--c)}

/* Idle devices: quiet outlined chips, still reachable */
.tm .vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.tm .dst-sum{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin:0 2px;font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--faint)}
.tm .dst-sum b{font-size:15px;font-weight:600;letter-spacing:0;text-transform:none;color:var(--ink);font-variant-numeric:tabular-nums}
.tm.v .dst-sum{grid-column:1/-1}
.tm .idle-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:4px 0 0;font-size:12px;color:var(--faint)}
.tm .idle-row>span{flex:0 0 100%;margin:0 0 0 2px;font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}
.tm .chip{display:inline-flex;align-items:center;gap:6px;max-width:100%;min-height:28px;padding:3px 10px 3px 7px;border-radius:99px;border:1px solid transparent;background:color-mix(in srgb,var(--mute) 10%,transparent);color:var(--mute);font:500 12px var(--sans);cursor:pointer}
.tm .chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm .chip:hover{border-color:var(--hair-2);color:var(--ink)}
.tm .chip svg{flex:none;width:14px;height:14px}

/* Hub: halo, dial ticks, origin ring with gaps, frosted disc */
.tm .mid{align-self:center;display:grid;justify-items:center;gap:12px;min-width:0}
.tm .hub{position:relative;display:grid;place-items:center;width:100%;aspect-ratio:1;padding:0;border:0;border-radius:50%;background:none;color:var(--ink);font:inherit;cursor:pointer}
.tm .hub>span{position:absolute;border-radius:50%;pointer-events:none}
.tm .hub .halo{inset:-12%;background:conic-gradient(var(--mix,var(--rule) 0% 100%));filter:blur(30px);opacity:var(--glow-a)}
.tm .hub .ticks{inset:-14px;background:repeating-conic-gradient(from -.4deg,color-mix(in srgb,var(--ink) 30%,transparent) 0 .8deg,transparent .8deg 30deg),repeating-conic-gradient(from -.25deg,color-mix(in srgb,var(--ink) 13%,transparent) 0 .5deg,transparent .5deg 6deg);
  -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 7px),#000 calc(100% - 6px));mask:radial-gradient(farthest-side,transparent calc(100% - 7px),#000 calc(100% - 6px))}
.tm .hub .track{inset:0;border:10px solid color-mix(in srgb,var(--ink) 6%,transparent)}
.tm .hub .hub-ring{inset:0;background:conic-gradient(var(--mix,var(--rule) 0% 100%));animation:tmsweep 1.1s var(--ease) both;
  -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 10px),#000 calc(100% - 9px)),conic-gradient(#000 var(--ec-sweep),transparent 0);-webkit-mask-composite:source-in;
  mask:radial-gradient(farthest-side,transparent calc(100% - 10px),#000 calc(100% - 9px)) intersect,conic-gradient(#000 var(--ec-sweep),transparent 0)}
.tm .hub .disc{inset:17px;background:var(--disc);backdrop-filter:blur(10px);border:1px solid var(--hair);box-shadow:var(--lift)}
.tm .hub[aria-pressed=true] .disc{border-color:color-mix(in srgb,var(--accent) 50%,transparent)}
.tm .hub-reading,.tm .hub-peek{position:relative;grid-area:1/1;display:grid;justify-items:center;gap:2px;max-width:76%;text-align:center;transition:opacity .25s var(--ease),transform .25s var(--ease)}
.tm .hub-peek{opacity:0;transform:scale(.96)}
.tm .hub.peeking .hub-peek{opacity:1;transform:none}.tm .hub.peeking .hub-reading{opacity:0;transform:scale(1.04)}
.tm .hub b{display:flex;align-items:baseline;gap:4px;font:500 33px/1 var(--sans);letter-spacing:-.04em;white-space:nowrap;font-variant-numeric:tabular-nums}
.tm .hub.long b{font-size:25px}
.tm .hub b span{font-size:15px;font-weight:500;letter-spacing:0;color:var(--mute)}
.tm .hub small{font-size:12px;color:var(--mute);line-height:1.25;margin-top:3px}
.tm .hub .pk-name{margin:0 0 4px;font-weight:600;color:var(--ink);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm .hub-peek b{font-size:30px}
.tm .hub .hub-own{display:inline-flex;margin-top:7px;padding:3px 9px;border-radius:99px;background:var(--surface);box-shadow:0 0 0 1px var(--card-line,var(--rule));white-space:nowrap;color:var(--mute);font-size:12px;font-weight:600;font-variant-numeric:tabular-nums}
.tm .hub .hub-own.good{box-shadow:0 0 0 1px color-mix(in srgb,var(--bat) 35%,var(--card-line,var(--rule)));color:color-mix(in srgb,var(--bat) 65%,var(--ink))}
.tm .hub .hub-est{font-size:12px;color:var(--faint);margin-top:2px}
.tm .hub-legend{display:flex;flex-wrap:wrap;justify-content:center;gap:4px 12px;margin:0;padding:0;list-style:none;font:500 12px var(--sans);color:var(--mute);font-variant-numeric:tabular-nums}
.tm .hub-legend li{display:flex;align-items:center;gap:6px}
.tm .hub-legend i{width:8px;height:8px;border-radius:3px;background:var(--o)}
@keyframes tmsweep{from{--ec-sweep:0deg}}

/* Lines: tapered by power, a soft glow underneath, comets that travel faster when more flows */
.ln path{fill:none;stroke-linecap:round;stroke-linejoin:round}
.ln .wire{transition:opacity .3s}.ln .wire.dim{opacity:.12}
.ln .hl{filter:blur(4px);opacity:calc(var(--glow-a) * .5)}
.ln .cl{opacity:var(--line-a)}
.ln .port{display:none}
.ln .seat{stroke:var(--disc);stroke-width:2}
/* Points of light travel along every strand, faster when more flows */
.ln .cm{fill:#fff;opacity:.9}
.ln .wire.neutral .hl{opacity:calc(var(--glow-a) * .2)}
.ln .wire.neutral .seat{opacity:.45}
.ln .wire.dim .cm,.tm.paused .ln .cm,#map.fc .ln .cm{display:none}
#map.fc .ln{opacity:.83}
#map.fc .ln .hl{display:none}
:host([dark]) #map.fc .ln{opacity:.67}
#map.fc .ln .cl{stroke-dasharray:3 5}
@media(prefers-reduced-motion:reduce){.ln .cm{display:none}.tm .hub .hub-ring{animation:none}.ln .wire,.tm .tile,.tm .hub-reading,.tm .hub-peek{transition:none}}

/* Narrow: no lines; sources in two columns, the hub as a smaller dial, targets as rows */
.tm.v{grid-template-columns:minmax(0,1fr);gap:18px;padding:4px 0 8px}
.tm.v::before,.tm.v>.ln{display:none}
.tm.v .col{grid-column:1}.tm.v .mid{grid-column:1;gap:12px}
.tm.v .src{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.tm.v .src h4,.tm.v .src .tile.wide{grid-column:1/-1}
.tm.v .hub{width:184px}.tm.v .hub .disc{inset:14px}.tm.v .hub b{font-size:30px}.tm.v .hub.long b{font-size:24px}.tm.v .hub small{font-size:12px}
.tm.v .hub .hub-own{margin-top:6px;padding:3px 9px}
.tm.v .src .tile{padding:12px}
.tm.v .src .jw{width:32px;height:32px;border-radius:10px}.tm.v .src .jw svg{width:18px;height:18px}
.tm.v .src .tv b{font-size:22px}
.tm.v .src .tile-label{flex-wrap:wrap;row-gap:2px}
.tm.v .src .tile-body{grid-column:1/-1}
/* Icon, reading and curve side by side in one row per source: about half as tall. */
  .tm.v .src{grid-template-columns:minmax(0,1fr)}
  .tm.v .src .tile{grid-template-columns:auto minmax(0,1fr) minmax(72px,34%);align-items:center;gap:0 12px}
  .tm.v .src .tile-body{grid-column:2}
  .tm.v .src .tile-extra{grid-column:3;grid-row:1}
  .tm.v .src .spw{margin-top:0}
.tm.v .tile small{white-space:normal}
/* Phones: sources as compact rows, the curve only in the detail sheet; a smaller hub. */
@media (max-width:600px){.tm.v .src .tile-extra:not(.socb){display:none}
  .tm.v .src .tile{grid-template-columns:auto minmax(0,1fr) auto;grid-template-rows:auto auto;align-items:center;gap:0 12px;padding:9px 12px}
  .tm.v .src .tile-body{display:contents}.tm.v .src .jw{grid-column:1;grid-row:1/span 2}
  .tm.v .src .tile-label{grid-column:2;grid-row:1}.tm.v .src .tile small{grid-column:2;grid-row:2}
  .tm.v .src .tv{grid-column:3;grid-row:1/span 2}.tm.v .src .tv b{font-size:18px}.tm.v .tv b{font-size:17px}.tm.v .tv span{font-size:12px}
  .tm.v .src .socb{grid-column:2/-1;grid-row:3;margin-top:6px}
  .tm.v .hub{width:136px}.tm.v .hub .disc{inset:12px}.tm.v .hub .ticks{inset:-11px}.tm.v .hub b{font-size:22px}.tm.v .hub.long b{font-size:18px}.tm.v .hub b span{font-size:13px}.tm.v .hub small{font-size:11px}
  .tm.v .hub .hub-own{margin-top:4px;padding:2px 8px;font-size:11px}
  .tm.v .hub .hub-own+.hub-est{display:none}}
.tm.v .dst .tile small{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}
`;

export class TileMap {
  constructor(host, opts) {
    this.host = host;
    this.opts = opts;
    this._t = opts.t || ((k) => k);
    this.sel = null;
    this.hover = null;
    this.sig = "";
    this.width = 0;
    this.allIdle = new Set();
    this.byKey = new Map();
    this.uid = `tm${Math.random().toString(36).slice(2, 7)}`;
    this.root = document.createElement("div");
    this.root.className = "tm";
    this.root.setAttribute("role", "group");
    this.root.setAttribute("aria-label", this._t("flow.title"));
    host.appendChild(this.root);
    this._ro = new ResizeObserver(() => {
      const w = host.clientWidth;
      if (!w || w === this.width) return;
      this.width = w;
      this.draw();
    });
    this._ro.observe(host);
    this.root.addEventListener("click", (e) => {
      const all = e.target.closest("[data-all]");
      if (all) { this.allIdle.add(all.dataset.all); this.draw(); this._node(all.dataset.first)?.focus(); return; }
      const tile = e.target.closest(".tile,.hub,.chip");
      if (!tile) return;
      this.setSelected(this.sel === tile.dataset.k ? null : tile.dataset.k);
      this.opts.onSelect?.(this.sel);
    });
    // Pointing at a tile lights its lines and lets the hub say what that tile contributes.
    const point = (e) => this._point(e.target.closest?.(".tile")?.dataset.k ?? null);
    this.root.addEventListener("pointerover", point);
    this.root.addEventListener("focusin", point);
    this.root.addEventListener("pointerleave", () => this._point(null));
    this.root.addEventListener("focusout", (e) => { if (!this.root.contains(e.relatedTarget)) this._point(null); });
  }

  destroy() {
    this._ro.disconnect();
    this.root.remove();
  }

  setPaused(p) {
    this.root.classList.toggle("paused", p);
  }

  // Set the selection from outside when the detail sheet closes.
  setSelected(key) {
    this.sel = key;
    this._applySel();
  }

  draw() {
    const width = this.host.clientWidth;
    if (!width) return;
    // Three columns need about 760 px (two tile columns, the hub and the gaps for the lines).
    const vertical = width < 760;
    const model = this.opts.build(vertical);
    // Every station keeps its side: plant, battery and grid on the left, also while they take power
    // in (dir "out"); only their lines turn around. Consumers stand on the right.
    const sources = model.sources;
    const targets = model.consumers;
    let leader = targets.reduce((best, s) => !s.na && s.value > (best?.value ?? 0) ? s : best, null);
    // The leading tile only changes hands when the newcomer is clearly bigger, so two near-equal
    // loads do not swap places (and rebuild every line) each second.
    const kept = leader && targets.find((s) => s.k === this.leaderKey && !s.na && s.value > 0);
    if (kept && leader.value <= kept.value * 1.15) leader = kept;
    this.leaderKey = leader?.k ?? null;
    // Keep the remaining cards in their familiar order while live values change; "rest" stays last.
    const ordered = leader ? [leader, ...targets.filter((s) => s !== leader)] : targets;
    ordered.sort((a, b) => (a.k === "rest") - (b.k === "rest"));
    // With a surplus the targets split into the house and what the surplus feeds.
    const grp = model.hub.groups;
    if (grp) ordered.sort((a, b) => (a.grp === "sur") - (b.grp === "sur"));
    const all = [...sources, ...ordered];
    this.byKey = new Map(all.map((s) => [s.k, s]));
    // Sources always keep their tile, at rest too; only idle consumers shrink to chips.
    const busy = (s) => s.value > 0 || s.na || s.keep;
    const groups = [
      { visible: sources, idle: [] },
      { visible: ordered.filter(busy), idle: ordered.filter((s) => !busy(s)) },
    ];
    if (this.sel && this.sel !== "house" && !all.some((s) => s.k === this.sel)) {
      this.sel = null;
      this.opts.onSelect?.(null);
    }

    const sig = JSON.stringify([vertical, !!grp, !!model.hub.houseText, ordered.filter((s) => s.grp).map((s) => s.k), [...this.allIdle], ...groups.map(({ visible, idle }) => [visible.map((s) => s.k), idle.map((s) => [s.k, s.label])])]);
    let focusKey = null;
    if (sig !== this.sig) {
      this.sig = sig;
      const active = this.root.getRootNode().activeElement;
      if (this.root.contains(active)) focusKey = active.dataset.k;
      this.root.classList.toggle("v", vertical);
      const tile = (s, i, list) => `<button class="tile${vertical && list.length % 2 && i === list.length - 1 ? " wide" : ""}" data-k="${esc(s.k)}" type="button" aria-pressed="false" aria-haspopup="dialog"></button>`;
      // Idle devices: two chips at most, the rest behind "+n" until asked for.
      const chips = (cls, idle) => {
        if (!idle.length) return "";
        const open = this.allIdle.has(cls) || idle.slice(IDLE_SHOWN).some((s) => s.k === this.sel || s.k === focusKey);
        const shown = open ? idle : idle.slice(0, IDLE_SHOWN), hidden = idle.slice(shown.length);
        const names = hidden.map((s) => s.label).join(", ");
        return `<div class="idle-row"><span>${esc(this._t("tiles.idle"))}</span>`
          + shown.map((s) => `<button class="chip" type="button" data-k="${esc(s.k)}" aria-pressed="false" aria-haspopup="dialog" title="${esc(s.label)}">${icon(s.icon)}<span>${esc(s.label)}</span></button>`).join("")
          + (hidden.length ? `<button class="chip" type="button" data-all="${cls}" data-first="${esc(hidden[0].k)}" title="${esc(names)}" aria-label="${esc(this._t("tiles.moreIdle", { n: hidden.length, names }))}">+${hidden.length}</button>` : "")
          + "</div>";
      };
      const column = (cls, key, { visible, idle }) => {
        // What all consumers draw together. The hub cannot say it: its total includes charging and feed-in.
        const sum = cls === "dst" && model.hub.houseText ? `<div class="dst-sum"><span>${esc(this._t(key))}</span><b></b></div>` : "";
        const home = visible.filter((s) => s.grp !== "sur"), sur = visible.filter((s) => s.grp === "sur");
        if (cls !== "dst" || !grp || !sur.length) return `<div class="col ${cls}" role="group" aria-label="${esc(this._t(key))}">${sum}${visible.map(tile).join("")}${chips(cls, idle)}</div>`;
        return `<div class="col ${cls}">${sum}${home.length ? `<h4 data-g="house"></h4>${home.map(tile).join("")}` : ""}`
          + `<h4 class="grp-sur" data-g="sur"></h4>${sur.map(tile).join("")}${chips(cls, idle)}</div>`;
      };
      this.root.innerHTML = `<svg class="ln" aria-hidden="true"></svg>`
        + column("src", "tiles.sources", groups[0])
        + '<div class="mid"><button class="hub" data-k="house" type="button" aria-pressed="false" aria-haspopup="dialog"><span class="halo"></span><span class="ticks"></span><span class="track"></span><span class="hub-ring"></span><span class="disc"></span><span class="hub-reading"></span><span class="hub-peek" aria-hidden="true"></span></button><ul class="hub-legend"></ul></div>'
        + column("dst", "tiles.destinations", groups[1]);
      this.lines = new Map();
      // Whoever puts something into the map does it here, before the lines are measured.
      this.host.dispatchEvent(new Event("tm-build"));
    }
    for (const s of groups[0].visible) this._fill(s, false);
    for (const s of groups[1].visible) this._fill(s, true, s === leader);
    this._hub(model.hub);
    for (const h of this.root.querySelectorAll("h4[data-g]")) h.textContent = grp?.[h.dataset.g] ?? "";
    const sumEl = this.root.querySelector(".dst-sum b");
    if (sumEl) sumEl.textContent = model.hub.houseText;
    if (!vertical) this._lines(...groups.map(({ visible }) => visible.filter((s) => !s.na && s.lanes.some((lane) => lane.w > 0))));
    this._applySel();
    this._peek();
    if (focusKey) this._node(focusKey)?.focus({ preventScroll: true });
  }

  _node(key) {
    return this.root.querySelector(`[data-k="${CSS.escape(key)}"]`);
  }

  _label(s, target) {
    return target && STORAGE.has(s.k) ? (s.many ? this._t("n.storeIn", { n: s.label }) : this._t("n.batIn")) : target && s.k === "grid" ? this._t("n.feedIn") : s.label;
  }

  _fill(s, target, primary = false) {
    const el = this._node(s.k);
    if (!el) return;
    const color = s.c === "ink" ? (primary ? "accent" : "mute") : s.c;
    const label = this._label(s, target);
    const isEv = s.k === "ev" || s.k.startsWith("ev~");
    const status = isEv ? s.pill : !target && (s.k === "grid" || STORAGE.has(s.k)) ? s.pill : "";
    const caption = isEv ? s.caption : !target || STORAGE.has(s.k) || ["grid", "rest", "more"].includes(s.k) ? s.sub : "";
    const text = s.na ? this._t("na") : this.opts.fmt(s.value);
    const [num, unit] = s.na ? [this._t("offline"), ""] : splitUnit(text);
    const value = `<span class="tv"><b${s.na ? ' class="na"' : ""}>${esc(num)}</b>${unit ? `<span>${esc(unit)}</span>` : ""}</span>`;
    const pct = (x) => Math.max(0, Math.min(100, x));
    const socLine = target && STORAGE.has(s.k) && s.soc != null
      ? `<span class="tile-origin"><span class="mb soc" aria-hidden="true"><i style="width:${Math.max(0, Math.min(100, s.soc))}%"></i></span>${esc([`${Math.round(s.soc)} %`, s.sub].filter(Boolean).join(" · "))}</span>` : "";
    const shares = target && s.gid ? s.members.filter((m) => m.value > 0 && !m.na).sort((a, b) => b.value - a.value) : null;
    const groupLine = shares ? `<span class="tile-origin"><span class="mb shares" aria-hidden="true">${shares.map((m, i) => `<i style="flex:${m.value};opacity:${Math.max(0.3, 1 - i * 0.28)}"></i>`).join("")}</span>${esc(s.sub)}</span>` : "";
    const extra = s.soc != null && STORAGE.has(s.k) && !target
      ? `<span class="tile-extra socb"><span class="soc-track"><i style="width:${pct(s.soc)}%"></i>${s.reserve ? `<u style="left:${pct(s.reserve)}%"></u>` : ""}</span>${Math.round(s.soc)} %</span>`
      : !target && s.series ? `<span class="tile-extra">${spark(s.series, color, false, true, `s:${s.k}`)}</span>` : "";
    const inline = target;
    const micro = target && s.series && this.opts.micro?.() ? `<span class="micro">${spark(s.series, color, true, false, `s:${s.k}`)}</span>` : "";
    el.classList.toggle("idle", !(s.value > 0) || !!s.na);
    el.classList.toggle("est", !!s.na && s.k === "grid");
    el.classList.toggle("plain", s.c === "ink" && !primary);
    el.toggleAttribute("data-primary", primary);
    el.classList.toggle("rest", s.k === "rest");
    el.style.setProperty("--c", `var(--${color})`);
    const bank = !target && s.bank ? this._bank(s.bank) : null;
    el.classList.toggle("combo", !!bank);
    el.setAttribute("aria-label", [label, text, status, caption || (s.gid ? s.sub : ""), STORAGE.has(s.k) && s.soc != null ? this._t("sh.batAria", { p: `${Math.round(s.soc)} %` }) : "", bank?.label].filter(Boolean).join(", "));
    el.title = label;
    el.innerHTML = `<span class="jw">${icon(s.icon)}</span><span class="tile-body"><span class="tile-label"><span class="nm">${esc(label)}</span>`
      + (status ? `<span class="tile-status">${esc(status)}</span>` : "") + "</span>"
      + (inline ? "" : value) + (groupLine || socLine || (caption ? `<small>${esc(caption)}</small>` : "")) + "</span>"
      + micro + (inline ? value : "") + extra + (bank?.html || "");
  }

  // A storage with its own modules: what they bring, and what it exchanges with the house.
  _bank(b) {
    const mods = b.na ? (b.fc ? "–" : this._t("na")) : this.opts.fmt(b.w);
    const way = this._t(b.ac < 0 ? "tiles.fromHouse" : "tiles.toHouse"), ex = this.opts.fmt(Math.abs(b.ac || 0));
    const row = (ic, c, name, val, mid = "", off = false) => `<span class="part${off ? " off" : ""}" style="--p:var(--${c})">${icon(ic)}<span class="pn">${esc(name)}</span><span class="mini">${mid}</span><b>${esc(val)}</b></span>`;
    return {
      label: `${b.label} ${mods}, ${way} ${ex}`,
      html: `<span class="parts">${row(b.icon, "bkw", b.label, mods, b.series ? spark(b.series, "bkw", true) : "", !(b.w > 0))}`
        + `${row("house", b.ac < 0 ? "bat-in" : "bat", way, ex, "", !b.ac)}</span>`,
    };
  }

  _hub(h) {
    const el = this._node("house");
    const total = h.mix.reduce((sum, part) => sum + part.w, 0);
    let end = 0;
    const parts = h.mix.filter((part) => part.w > 0), gap = parts.length > 1 ? 1.2 : 0;
    const stops = [];
    parts.forEach((part, i) => {
      const start = end;
      end += part.w / total * 100;
      // The surplus is part of the sun: it joins the sun's arc without a gap.
      const joinPrev = part.c === "ok", joinNext = parts[i + 1]?.c === "ok";
      stops.push(`var(--${part.c}) ${(start + (joinPrev ? 0 : gap / 2)).toFixed(2)}% ${(end - (joinNext ? 0 : gap / 2)).toFixed(2)}%`);
      if (gap && !joinNext) stops.push(`transparent ${(end - gap / 2).toFixed(2)}% ${(end + gap / 2).toFixed(2)}%`);
    });
    const mix = stops.join(", ");
    const names = { pv: "n.sun", bat: "n.bat", grid: "n.grid" };
    this.root.querySelector(".hub-legend").innerHTML = parts.filter((part) => part.n || names[part.c])
      .map((part) => `<li style="--o:var(--${part.c})"><i></i>${esc(this._t(part.n || names[part.c]))} ${esc(this.opts.fmt(part.lw ?? part.w))}</li>`).join("");
    if (mix) el.style.setProperty("--mix", mix);
    else el.style.removeProperty("--mix");
    const biggest = h.mix.reduce((best, part) => (part.w > (best?.w ?? 0) ? part : best), null);
    this.root.style.setProperty("--glow", biggest && biggest.c !== "idle" ? `var(--${biggest.c})` : "var(--mute)");
    const own = h.own !== undefined ? h.own : total > 0 ? h.mix.filter((part) => part.c === "pv" || part.c === "bat" || part.c === "bkw").reduce((sum, part) => sum + part.w, 0) / total : null;
    this.hubTotal = h.value;
    el.setAttribute("aria-label", [h.label, h.valueText, own != null ? this._t("hub.ownLong", { p: Math.round(own * 100) }) : "", h.caption].filter(Boolean).join(", "));
    const [num, unit] = splitUnit(h.valueText);
    el.classList.toggle("long", num.length > 4);
    el.querySelector(".hub-reading").innerHTML = `<b>${esc(num)}${unit ? `<span>${esc(unit)}</span>` : ""}</b>`
      + `<small>${esc(h.label)}</small>`
      + (own != null ? `<small class="hub-own${own >= 0.5 ? " good" : ""}">${esc(this._t("hub.own", { p: `${h.caption ? "≈ " : ""}${Math.round(own * 100)}` }))}</small>` : "") + (h.caption ? `<small class="hub-est">${esc(h.caption)}</small>` : "");
  }

  // What the hub shows while a tile is pointed at: its name, its power and its share of the total.
  _point(key) {
    if (key === this.hover) return;
    this.hover = key;
    this._applySel();
    this._peek();
  }

  _peek() {
    const hub = this._node("house");
    if (!hub) return;
    const s = this.hover && !this.root.classList.contains("v") ? this.byKey.get(this.hover) : null;
    const w = s?.flow ?? s?.value; // a storage with own modules: what is on its line
    hub.classList.toggle("peeking", !!s && !s.na && w > 0);
    if (!s || s.na || !(w > 0)) return;
    const target = s.dir !== "in";
    const [num, unit] = splitUnit(this.opts.fmt(w));
    const p = this.hubTotal > 0 ? Math.round(Math.min(1, w / this.hubTotal) * 100) : null;
    hub.querySelector(".hub-peek").innerHTML = `<small class="pk-name">${esc(this._label(s, target))}</small><b>${esc(num)}${unit ? `<span>${esc(unit)}</span>` : ""}</b>`
      + (p != null ? `<small>${esc(this._t(target ? "hub.peekOut" : "hub.peekIn", { p }))}</small>` : "");
  }

  _lines(sources, targets) {
    const svg = this.root.querySelector("svg.ln"), box = this.root.getBoundingClientRect();
    const hb = this._node("house").getBoundingClientRect();
    const cx = hb.left + hb.width / 2 - box.left, cy = hb.top + hb.height / 2 - box.top, radius = hb.width / 2 - 3;
    const live = new Set();

    // Width and strength follow the share of all that flows the same way (into the hub or out of
    // it), whichever side the tile is on, so a 3 W load stays a thread.
    const total = { in: 0, out: 0 };
    for (const [stations, right] of [[sources, false], [targets, true]]) {
      for (const s of stations) total[right || s.dir === "out" ? "out" : "in"] += s.lanes.reduce((a, lane) => a + Math.max(0, lane.w), 0);
    }

    for (const [stations, right] of [[sources, false], [targets, true]]) {
      const spread = Math.min(52, 13 * (stations.length - 1)) * Math.PI / 180;
      stations.forEach((s, index) => {
        const bounds = this._node(s.k).getBoundingClientRect();
        const angle = stations.length > 1 ? -spread + 2 * spread * index / (stations.length - 1) : 0;
        const out = right || s.dir === "out"; // the hub feeds this tile
        const thick = (w) => 1.6 + 10 * Math.sqrt(Math.max(0, w) / (total[out ? "out" : "in"] || 1));
        const x = (right ? bounds.left : bounds.right) - box.left;
        const y = (bounds.top + bounds.bottom) / 2 - box.top;
        const lanes = s.lanes.filter((lane) => lane.w > 0);
        // Strands of one station run side by side, so a mixed feed shows every origin.
        const widths = lanes.map((lane) => thick(lane.w)), gapW = 1.5;
        const span = widths.reduce((a, w) => a + w, 0) + gapW * (lanes.length - 1);
        let at = -span / 2;
        const end = out && s.c !== "ink" ? s.c : null;
        lanes.forEach((lane, i) => {
          const key = `${s.k}:${lane.c}`;
          live.add(key);
          const color = lane.na ? "idle" : lane.tone || lane.c, to = lane.na ? "idle" : lane.tone || end || color;
          const th = widths[i], offset = at + th / 2;
          at += th + gapW;
          const dy = radius * Math.sin(angle) + offset;
          const hy = cy + dy, ty = y + offset;
          const hx = cx + (right ? 1 : -1) * Math.sqrt(Math.max(0, radius ** 2 - dy ** 2));
          const mid = (x + hx) / 2;
          // Paths always run in the direction of the flow: into the hub or out of it.
          const d = out ? `M${f(hx)},${f(hy)}C${f(mid)},${f(hy)} ${f(mid)},${f(ty)} ${f(x)},${f(ty)}`
            : `M${f(x)},${f(ty)}C${f(mid)},${f(ty)} ${f(mid)},${f(hy)} ${f(hx)},${f(hy)}`;
          let g = this.lines.get(key);
          if (!g) {
            g = document.createElementNS(SVGNS, "g");
            g.setAttribute("class", "wire");
            const id = `${this.uid}-${this.lines.size}-${Math.random().toString(36).slice(2, 6)}`;
            g.innerHTML = `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" y1="0" y2="0"><stop offset=".15"/><stop offset="1"/></linearGradient>`
              + `<path class="hl" stroke="url(#${id})"/><path class="cl" stroke="url(#${id})"/><circle class="port"/><circle class="seat"/>`
              + [0, 1].map(() => `<ellipse class="cm"><animateMotion repeatCount="indefinite" rotate="auto" keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines=".4 0 .6 1"/></ellipse>`).join("");
            svg.appendChild(g);
            this.lines.set(key, g);
          }
          const [grad, halo, line, port, seat, ...comets] = g.children;
          const moving = !lane.na && lane.w > 5;
          grad.setAttribute("x1", f(out ? hx : x));
          grad.setAttribute("x2", f(out ? x : hx));
          grad.children[0].style.stopColor = `var(--${color})`;
          grad.children[1].style.stopColor = `var(--${to})`;
          // Every strand fades a little in the direction of the flow; a neutral one (no known origin) more.
          g.classList.toggle("neutral", !!lane.neutral);
          grad.children[0].style.stopOpacity = lane.neutral ? ".75" : "1";
          grad.children[1].style.stopOpacity = lane.neutral ? ".22" : to === "ret" ? "1" : ".7"; // the feed-in end keeps its colour in full
          halo.setAttribute("d", d);
          halo.setAttribute("stroke-width", (th + 6).toFixed(1));
          line.setAttribute("d", d);
          line.setAttribute("stroke-width", th.toFixed(1));
          line.style.strokeDasharray = moving || lane.w <= 5 ? "" : "5 6";
          const [px, py] = [f(x), f(ty)], [sx, sy] = [f(hx), f(hy)];
          port.setAttribute("cx", px); port.setAttribute("cy", py);
          port.setAttribute("r", Math.max(3.5, th / 2 + 1).toFixed(1));
          port.style.fill = `var(--${to})`;
          seat.setAttribute("cx", sx); seat.setAttribute("cy", sy);
          seat.setAttribute("r", Math.max(2.5, th / 2 + 0.5).toFixed(1));
          seat.style.fill = `var(--${color})`;
          const t = dur(lane.w);
          comets.forEach((cm, n) => {
            cm.style.display = moving ? "" : "none";
            cm.setAttribute("rx", Math.max(2.2, th / 3).toFixed(1));
            cm.setAttribute("ry", Math.max(2.2, th / 3).toFixed(1));
            const motion = cm.firstElementChild;
            // Only touch the motion when something really changed, so the comets glide on.
            if (motion.getAttribute("path") !== d) motion.setAttribute("path", d);
            if (motion.getAttribute("dur") !== `${t}s`) { motion.setAttribute("dur", `${t}s`); motion.setAttribute("begin", `${-(t / 2) * n}s`); }
          });
          g.dataset.tags = [s.k, ...lane.tags].join(" ");
        });
      });
    }
    for (const [key, g] of this.lines) {
      if (!live.has(key)) { g.remove(); this.lines.delete(key); }
    }
  }

  _applySel() {
    const key = this.sel ?? this.hover;
    const related = new Set();
    for (const line of this.lines?.values() || []) {
      const tags = line.dataset.tags.split(" ");
      const lit = !key || key === "house" || tags.includes(key);
      line.classList.toggle("dim", !lit);
      // Only the pointed tile's own lines name its partners; a source feeding every target
      // must not keep all of them lit when one target is pointed at.
      if (tags[0] === key) for (const k of tags) related.add(k);
    }
    this.root.querySelectorAll(".tile,.hub,.chip[data-k]").forEach((tile) => {
      const selected = tile.dataset.k === this.sel;
      tile.setAttribute("aria-pressed", selected);
      if (tile.classList.contains("tile")) tile.toggleAttribute("data-dim", !!key && key !== "house" && tile.dataset.k !== key && !related.has(tile.dataset.k) && !this.root.classList.contains("v"));
    });
  }
}

const f = (n) => n.toFixed(1);

// "1,95 kW" -> ["1,95", "kW"]
export function splitUnit(t) {
  const i = t.lastIndexOf(" ");
  return i > 0 ? [t.slice(0, i), t.slice(i + 1)] : [t, ""];
}

// Hours as a small area chart: measured part solid, forecast dashed, selected hour marked.
export function spark(sr, c, small, dot = false, hv = "") {
  const v = sr.v, n = v.length;
  if (n < 2 || !v.some((x) => x != null && x !== 0)) return "";
  const lo = sr.lo ?? Math.min(0, ...v.filter((x) => x != null)), hi = sr.hi ?? Math.max(1, ...v.filter((x) => x != null));
  const H = 30, X = (i) => (i / (n - 1) * 100).toFixed(2), Y = (x) => (H - 2 - (x - lo) / (hi - lo || 1) * (H - 4)).toFixed(2), zero = Y(Math.max(lo, 0));
  const seg = (from, to) => {
    let d = "", pen = false;
    for (let i = from; i <= to; i++) {
      if (v[i] == null) continue; // a gap is bridged: the line runs straight to the next value
      d += `${pen ? "L" : "M"}${X(i)},${Y(v[i])}`;
      pen = true;
    }
    return d;
  };
  const cut = sr.fc ?? n - 1, past = seg(0, Math.min(cut, n - 1)), fut = sr.fc != null ? seg(cut, n - 1) : "";
  const last = (() => { for (let i = Math.min(cut, n - 1); i >= 0; i--) if (v[i] != null) return i; return null; })();
  const first = v.findIndex((x) => x != null);
  const gid = `sg${Math.random().toString(36).slice(2, 8)}`;
  const defs = `<defs><linearGradient id="${gid}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" style="stop-color:var(--${c})" stop-opacity=".32"/><stop offset="1" style="stop-color:var(--${c})" stop-opacity="0"/></linearGradient></defs>`;
  // One closed shape per run of consecutive hours: a gap in the data must not join the pieces into a wedge.
  const runs = (base) => {
    let out = "";
    for (const r of past.split("M").filter(Boolean)) {
      const pts = r.split("L");
      out += `M${r}L${pts[pts.length - 1].split(",")[0]},${base}L${pts[0].split(",")[0]},${base}Z`;
    }
    return out;
  };
  const area = past && last != null && !small ? `<path d="${runs(zero)}" fill="url(#${gid})" stroke="none"/>` : "";
  const smallArea = past && last != null && small ? `<path d="${runs(H)}" style="fill:var(--${c})" fill-opacity=".2" stroke="none"/><path d="${past}" fill="none" style="stroke:var(--${c})" stroke-opacity=".7" stroke-width="1.2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>` : "";
  const mark = sr.sel != null && sr.sel >= 0 && sr.sel < n && !small
    ? `<line x1="${X(sr.sel)}" x2="${X(sr.sel)}" y1="0" y2="${H}" style="stroke:var(--${c})" stroke-opacity=".55" vector-effect="non-scaling-stroke"/>` : "";
  const svg = `<svg class="sp" viewBox="0 0 100 ${H}" preserveAspectRatio="none" aria-hidden="true"${hv ? ` data-hv="${esc(hv)}"` : ""}>`
    + (small ? "" : defs) + (small ? `<line x1="0" x2="100" y1="${H - 1}" y2="${H - 1}" stroke="var(--rule)" stroke-dasharray="2 3" vector-effect="non-scaling-stroke"/>${smallArea}${sr.roll && fut ? `<path d="${fut}" fill="none" style="stroke:var(--${c})" stroke-opacity=".6" stroke-width="1.2" stroke-dasharray="2 2" vector-effect="non-scaling-stroke"/>` : ""}` : `<line x1="0" x2="100" y1="${zero}" y2="${zero}" stroke="var(--rule)" stroke-dasharray="2 3" vector-effect="non-scaling-stroke"/>${area}`
      + `<path d="${past}" fill="none" style="stroke:var(--${c})" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`
      + (fut ? `<path d="${fut}" fill="none" style="stroke:var(--${c})" stroke-opacity=".55" stroke-width="1.4" stroke-dasharray="3 3" vector-effect="non-scaling-stroke"/>` : "") + mark)
    + "</svg>";
  if (!dot || small || last == null) return svg;
  return `<span class="spw">${svg}<i class="now" style="left:${X(last)}%;top:${(Number(Y(v[last])) / H * 100).toFixed(1)}%"></i></span>`;
}
