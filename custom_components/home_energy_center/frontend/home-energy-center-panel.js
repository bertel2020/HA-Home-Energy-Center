// Home Energy Center sidebar panel.
// Vanilla web component without a build step: HA passes `hass`, `narrow`, `route` and `panel`.
// Live data arrives as a websocket push (home_energy_center/subscribe). The energy flow tiles live in
// tile-map.js, shared UI pieces in ui.js and the settings page in settings.js; all are loaded with
// the same cache-busting query as this file.

const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ TileMap, STYLE: TILE_STYLE, icon: tileIcon, spark, guessIcon, guessPv, ICONS, splitUnit }, { FlowRibbons, RIBBON_STYLE }, { esc, uiIcon, info, wirePopovers, ask, morph, isStore, storesOf, firstStores, BASE_STYLE }, { SettingsView, SETTINGS_STYLE, SETTINGS_SEG, pageSeg, segPage, pageName }, { t, setLang, setCurrency, setZone, getLang, getLocale, csvFormat, clock, clockText, when: whenText, tipText, tipShort, checkText }, { FLAT_STYLE }, { renderCarX, waitText, wall, barCtl, dayEntry, tripTime, unitTxt, unitDefault, carTabState, model: carModel, history: carHistory, CARX_STYLE }, { YEARS_STYLE, yearsHtml, sourceLine, counterLine }, { TARIFF_STYLE, tariffResult, calcWords }, { shared, ANOMALY, modeName, AP_STYLE }, { tilesHome, HOME_STYLE }, { tilesDrawer, DRAWER_STYLE, DRAWER_HTML }, { v2Look }, { openPalette, PALETTE_STYLE }, { renderCarV2, renderCarSheet, carWide, carSub, CARV2_STYLE }, { courseRow, courseLine, courseSheet, COURSE_KEY, COURSE_STYLE }, { planPlace, planFit, planResize, planAnswer, planCard, sheetTabs, storageV2, appliancesV2, devicesV2, tipsV2 }, { balanceBox, balancePlain, balanceCards, balanceRows, balanceBack, reviewRow, mixOf }, { yearsPage }, { stationSheet, periodBody, deviceRows, scrubSheet, scrubNow }, { noticesV2 }, { allSheet }, { v2Settings, arrangeLook, archiveCards }, { tariffPage }, { devicePage, deviceSheet, deviceIcon, pickMonth, hoverMonth }, { plantPage, plantSheet, plantIcon, plantWords, pickPlant, hoverPlant }, { carCheckSheet, pickCar, hoverCar }, { reviewPage, reviewYears, reviewWords, hoverReview, pickReview, keyReview }, { whatifPage, pickWhatif, keyWhatif, inputWhatif, hoverWhatif }, { prepayPage, prepayWords, openPrepay, pickPrepay, hoverPrepay }, { lightSheet, pickHour, hoverHour, saveBlueprint }, { awayPlan, awaySheet, openAway }, { askIcon, askList }, { basePage, baseBack, baseAct, inputBase }, { whySheet, whyRow, pickWhy, hoverWhy }] =
  await Promise.all([mod("tile-map.js"), mod("flow-ribbons.js"), mod("ui.js"), mod("settings.js"), mod("i18n.js"), mod("look-flat.js"), mod("carplan.js"), mod("years.js"), mod("tariff-view.js"), mod("shared.js"), mod("tiles.js"), mod("drawer.js"), mod("look-v2.js"), mod("palette.js"), mod("car-v2.js"), mod("load-course.js"), mod("plan-v2.js"), mod("balance-v2.js"), mod("years-v2.js"), mod("sheet-v2.js"), mod("notices-v2.js"), mod("now-v2.js"), mod("settings-v2.js"), mod("tariff-v2.js"), mod("devicecheck-v2.js"), mod("plantcheck-v2.js"), mod("carcheck-v2.js"), mod("review-v2.js"), mod("whatif-v2.js"), mod("prepay-v2.js"), mod("light-v2.js"), mod("away-v2.js"), mod("voice.js"), mod("baseload-v2.js"), mod("daycost-v2.js")]);
const { BACKDROP_KEY, BACKDROPS, backdrop, applyBackdrop } = await mod("backdrop-v2.js");

const PAUSE_KEY = "home-energy-center-trains-paused";
const VIEW_KEY = "home-energy-center-flow-view";
const FC_KEY = "home-energy-center-forecast-style"; // the car's forecast: "chart" or "strip"
const CAP = { vertical: 6, horizontal: 6 };
const HISTORY_REFRESH_MS = 5 * 60 * 1000;
const PLAY = "M7 4.5v15l13-7.5z", PAUSE = "M6.5 5h4v14h-4zM13.5 5h4v14h-4z";
// Route segments stay German (bookmarks keep working); the labels come from i18n.js.
const TABS = [["", "tab.now", "now"], ["planen", "tab.plan", "plan"], ["auto", "tab.car", "car"], ["bilanz", "tab.balance", "balance"]];
const SCHEME_KEY = "home-energy-center-scheme";
const LOOK_KEY = "home-energy-center-look";
const LOOKS = ["soft", "flat"];
// When the notices were last opened, and the unusual things seen then (for the badge).
const SEEN_KEY = "home-energy-center-notices-seen";
const EVENT_COLOR = { bat_reserve: "bat", bat_full: "bat-in", bal_reserve: "bkw", bal_full: "bkw", ev_charged: "ev", ev_plug: "warnc", sched_short: "warnc", price_negative: "ok", base_less: "ok", base_same: "mute", ev_foreign: "warnc", bank_foreign: "warnc", ev_stalled: "warnc", ev_fault: "danger" };
const SCHEMES = ["zeitarchiv", "home_assistant", "modern"];
const MODE_KEY = "home-energy-center-mode";
const FOLD_KEY = "home-energy-center-car-tabs-folded";
const IDLE_KEY = "home-energy-center-log-idle-hidden";
// The car card in full or compact form, a choice of this device.
const CARV_KEY = "home-energy-center-car-view";
// The price line in the timeline of "Now": shown unless this device turned it off.
const TLP_KEY = "home-energy-center-timeline-price";
const CTL_KEY = "home-energy-center-control-open";
const WB_KEY = "home-energy-center-wallbox"; // several wallboxes: the one the Auto tab shows
const LAYOUT_KEY = "home-energy-center-layout"; // the start page on this device: "tabs" or "tiles" (beta)
const MODES_LOOK = ["auto", "light", "dark"];
// The integration's icon (brand/icon.png) as a vector, so it stays sharp in the menu bar.
const LOGO = (id) => `<svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#173839"/><stop offset="1" stop-color="#0B2025"/></linearGradient></defs>`
  + `<rect width="64" height="64" rx="15" fill="url(#${id})"/>`
  + `<path d="M15 47.5V29.2c0-1.2.5-2.3 1.4-3l13.2-11a3.8 3.8 0 0 1 4.8 0l13.2 11c.9.7 1.4 1.8 1.4 3v18.3c0 1.4-1.1 2.5-2.5 2.5h-29c-1.4 0-2.5-1.1-2.5-2.5z" fill="none" stroke="#75E4C5" stroke-width="4.6" stroke-linejoin="round"/>`
  + `<path d="M19.5 34.5h6.2c4 0 4.6-9.6 8.6-9.6s4.6 9.6 8.6 9.6h3.4" fill="none" stroke="#FFB641" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const icon = (k) => (["gear", "info", "euro", "tip", "history"].includes(k) ? uiIcon(k, 18) : tileIcon(k));

// IBM Plex, bundled like in the Zeitarchiv app, so both share one look and need no CDN.
// @font-face does not work inside a shadow root, so the faces go into the document once.
if (!document.getElementById("home-energy-center-fonts")) {
  const base = new URL("./fonts/", import.meta.url).href;
  const LAT = "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD";
  const EXT = "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF";
  const face = (fam, w, file, range) => `@font-face{font-family:'${fam}';font-style:normal;font-weight:${w};font-display:swap;src:url(${base}${file}.woff2) format('woff2');unicode-range:${range}}`;
  const st = document.createElement("style");
  st.id = "home-energy-center-fonts";
  st.textContent = [
    face("IBM Plex Sans", "100 700", "ibm-plex-sans-latin", LAT), face("IBM Plex Sans", "100 700", "ibm-plex-sans-latin-ext", EXT),
  ].join("");
  document.head.append(st);
}

const STYLE = `
${BASE_STYLE}
:host{--hec-top:var(--safe-area-inset-top,0px);--hec-head:calc(var(--header-height,56px) + var(--hec-top));box-sizing:border-box;padding-left:var(--safe-area-content-inset-left,var(--safe-area-inset-left,0px));padding-right:var(--safe-area-content-inset-right,var(--safe-area-inset-right,0px))}:host(:not([compact])){padding-bottom:var(--safe-area-inset-bottom,0px)}:host([hapad]){--hec-top:0px;padding:0}
header{position:sticky;top:0;z-index:6;display:flex;align-items:center;gap:22px;height:var(--hec-head);padding:var(--hec-top) 14px 0 4px;background:var(--surface);border-bottom:1px solid var(--rule)}
/* Menu bar after the Zeitarchiv app: logo and word mark, links with an underline for the open page,
   the notices bell, and on narrow screens the pages in a bar at the bottom. */
.brand{display:flex;align-items:center;gap:9px;flex:none;padding:0 4px 0 8px;color:var(--ink);text-decoration:none}
.brand svg{width:30px;height:30px;border-radius:7px;flex:none}
.wm{font-size:18px;font-weight:700;letter-spacing:-.01em;white-space:nowrap}.wm b{font-weight:700;color:var(--accent)}
nav.links{display:flex;align-items:stretch;gap:22px;height:100%;margin-left:auto}
.nl{position:relative;display:flex;align-items:center;gap:6px;font-size:14px;font-weight:500;color:var(--mute);text-decoration:none;white-space:nowrap}
.nl:hover{color:var(--accent)}
.nl[aria-current=page]{color:var(--accent);font-weight:600}
nav.links .nl[aria-current=page]::after{content:"";position:absolute;left:0;right:0;bottom:0;height:2px;background:var(--accent);border-radius:2px 2px 0 0}
.ni{position:relative;display:flex;font-style:normal}
.cardot{position:absolute;top:-3px;right:-4px;width:8px;height:8px;border-radius:50%;box-sizing:border-box;background:var(--ev)}
.cardot[hidden]{display:none}
.cardot.run{animation:cardot 1.6s ease-in-out infinite}
.cardot.wait{background:var(--surface);border:2px solid var(--ev)}
.cardot.idle{background:var(--faint)}
.cardot.warn{background:var(--warnc)}
@keyframes cardot{50%{opacity:.3}}
@media(prefers-reduced-motion:reduce){.cardot.run{animation:none}}
.ntc{position:relative;flex:none}
.nbtn{position:relative;display:grid;place-items:center;width:36px;height:36px;border-radius:9px;border:0;background:none;color:var(--mute);cursor:pointer}
.nbtn:hover{background:var(--surface-alt);color:var(--ink)}.nbtn[aria-expanded=true]{background:var(--accent-soft);color:var(--accent)}
.nbadge{position:absolute;top:0;right:0;min-width:18px;height:18px;padding:0 4px;border-radius:99px;background:var(--warnc);color:var(--surface);font:600 12px/1 var(--sans);display:flex;align-items:center;justify-content:center;border:2px solid var(--surface);font-variant-numeric:tabular-nums}
.nbadge.err{background:var(--danger)}
.npanel{position:absolute;top:calc(100% + 10px);right:0;width:440px;max-width:calc(100vw - 32px);max-height:min(70vh,560px);overflow:auto;padding:14px;background:var(--surface);border:1px solid var(--rule);border-radius:12px;box-shadow:var(--lift);z-index:20}
.npanel .chead{margin-bottom:2px}.npanel .rest{padding:4px 2px;margin:0}
.npanel .nsec{margin:14px 0 8px;font-size:13px;font-weight:600;color:var(--faint)}
.nnew{display:inline-block;margin-left:8px;padding:1px 7px;border-radius:99px;font-size:12px;font-weight:600;vertical-align:1px;color:var(--accent);background:var(--accent-soft)}
.nev{list-style:none;margin:0;padding:0}
.nev li{position:relative;display:grid;grid-template-columns:10px 5.6em 1fr;gap:12px;align-items:start;padding:6px 0;font-size:14px}
.nev li>span{display:flex;align-items:baseline;gap:10px}.nev li>.nnew,.nev li>span>.nnew{flex:none;margin:0}.nev time{color:var(--mute);font-variant-numeric:tabular-nums}
.nev.slog{margin-top:8px}.nev.slog li{grid-template-columns:10px 7.2em 1fr}.nev.slog.g li{grid-template-columns:10px 3.4em 1fr}.nev.slog small{display:block;color:var(--mute);font-size:13px;margin-top:2px}
.nev i{width:10px;height:10px;margin-top:5px;border-radius:50%;background:var(--c);box-shadow:0 0 0 3px var(--surface);position:relative;z-index:1}
.nev li:not(:last-child)::after{content:"";position:absolute;top:22px;bottom:-8px;left:4.5px;border-left:1px solid var(--rule)}
.nlk{display:inline-flex;align-items:baseline;gap:0;max-width:100%;margin:-2px 0 -2px -8px;padding:2px 8px;border:1px solid transparent;border-radius:8px;background:none;line-height:1.4;font:inherit;color:inherit;text-align:left;cursor:pointer}.nlk:is(:hover,:focus-visible){border-color:var(--rule);background:color-mix(in srgb,var(--accent) 6%,var(--surface))}
.nmore{margin-top:14px;border-top:1px solid var(--rule);padding-top:10px}
.nmore summary{display:flex;align-items:center;gap:6px;cursor:pointer;list-style:none;font-size:13px;font-weight:600;color:var(--mute)}.nmore summary::-webkit-details-marker{display:none}
.nmore summary svg{transition:transform .15s}.nmore[open] summary svg{transform:rotate(180deg)}.nmore .chk{margin-top:10px}.nmore .sub{font-size:12px;margin:8px 0 0}
.nbadge.new{background:var(--accent)}
.bnav{display:none}
.look .lookb{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;padding:16px 18px}.look .lookb+.lookb{padding-top:0}
.look .lookb p{flex:1 1 220px;margin:0;font-size:13px;color:var(--mute)}
.look .lookb .ll{flex:0 0 9em;font-size:14px;font-weight:600}
.look:not(.s2) .s2h{display:none}
.look .lookn{margin:0;padding:0 18px 16px;font-size:13px;color:var(--mute)}
@media (max-width:600px){.look .lookview{display:none}.look .lookb .ll{flex-basis:100%}}
/* compact: set from the panel's own width, which the HA sidebar narrows, not from the window. */
:host([compact]){--hec-bottom:var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px));--bnav:calc(58px + var(--hec-bottom));display:flex;flex-direction:column}
:host([compact]) main{flex:1;width:100%;box-sizing:border-box}
:host([compact]) nav.links{display:none}
:host([compact]) .bnav{position:sticky;bottom:0;z-index:6;display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,160px);justify-content:center;height:var(--bnav);box-sizing:border-box;padding-bottom:var(--hec-bottom);background:var(--surface);border-top:1px solid var(--rule)}
.bnav .nl{flex-direction:column;justify-content:center;gap:3px;min-width:0;font-size:12px}
/* The open page: a soft pill behind its icon and a line along the bottom of its cell. */
.bnav .nl svg{box-sizing:content-box;width:20px;height:20px;padding:4px 16px;border-radius:16px;transition:background-color .15s}
.bnav .nl[aria-current=page] svg{background:var(--accent-soft)}
.bnav .nl[aria-current=page]::after{content:"";position:absolute;left:0;right:0;bottom:0;height:2px;background:var(--accent);border-radius:2px 2px 0 0}
.bnav .ni .cardot{top:1px;right:12px}
@media (prefers-reduced-motion:reduce){.bnav .nl svg{transition:none}}
:host([compact]) .toast{bottom:calc(var(--bnav) + 16px)}
:host([compact]) .savebar{bottom:calc(var(--bnav) + 8px)}
:host([compact]) header{gap:4px;padding-right:8px}
:host([compact]) .brand{flex:0 1 auto;min-width:0;padding-right:0}:host([compact]) .wm{min-width:0;overflow:hidden;text-overflow:ellipsis}
@media (max-width:420px){:host([compact]) .wm{font-size:15px;letter-spacing:-.02em}:host([compact]) .brand{gap:7px}:host([compact]) .brand svg{width:26px;height:26px}}
/* Small phones: the name on two lines instead of cut off. */
@media (max-width:389px){:host([compact]) .wm{line-height:1.15}:host([compact]) .wm b{display:block}}
@media (max-width:339px){:host([compact]) .wm{font-size:13px}:host([compact]) .brand{padding-left:2px}}
:host([compact]) :is(header,main){max-width:100vw;overflow-x:clip}
:host([compact]) .hacts{margin-left:auto}
:host([compact]) .npanel{position:fixed;top:62px;left:12px;right:12px;width:auto;max-width:none}
main{padding:12px max(12px,2.5vw) 48px}
[hidden]{display:none!important}
/* The overview's statement is the flow card's title: what the house does now, then the key figures as pills. */
.fhead{align-items:flex-start;margin-bottom:10px}.fhead>.info{margin-block:0}
/* Sentence and pills share one line where they fit; the sentence stays a calm 17-20 px. */
.ftitle{flex:1 1 300px;min-width:0;display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px}
.ftitle>small{flex:1 0 100%;font-size:13px;color:var(--mute)}
.ftitle h2{flex:0 1 auto;font-size:clamp(17px,1.6vw,20px);line-height:1.25;font-weight:650;letter-spacing:0}
/* The one figure the sentence is about, in the colour of its flow. */
.ftitle h2 em{font-style:normal;font-variant-numeric:tabular-nums;white-space:nowrap;color:color-mix(in srgb,var(--c,var(--ink)) 65%,var(--ink))}
h2{font-size:clamp(22px,2.8vw,30px);line-height:1.15;margin:0;font-weight:700;letter-spacing:-.01em;text-wrap:balance}
/* Key figures: one-line pills under the title, label then value; the hover read-out explains each. */
.kpis{display:flex;flex-wrap:wrap;gap:6px;margin:0;padding:0;list-style:none}.kpis:empty{display:none}
.kpis li{display:flex;min-width:0;background:var(--surface);border-radius:99px;box-shadow:0 0 0 1px var(--card-line,var(--rule))}
.kpi{display:flex;align-items:center;gap:6px;min-width:0;min-height:28px;padding:0 11px;border-radius:99px}
.kpi small{font-size:12.5px;color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi b{display:flex;align-items:center;font:600 13.5px/1 var(--sans);font-variant-numeric:tabular-nums;white-space:nowrap}
.kpi.good b{color:var(--ok)}.kpi.warn b{color:var(--warnc)}
.banner{display:flex;gap:10px;align-items:flex-start;padding:10px 14px;border-radius:12px;margin:0 0 16px;border:1px solid color-mix(in srgb,var(--warnc) 45%,transparent);background:var(--warn-soft);font-size:14px}
.banner svg{flex:none;color:var(--warnc);margin-top:1px}
.flow{padding:12px 16px 14px}
/* A card that holds tiles (the flow, figure tiles) is a shade darker than the tiles on it, so they
   stand out; in dark mode the tiles are the lighter ones. */
:host{--tile-bg:var(--surface)}:host([dark]){--tile-bg:color-mix(in srgb,var(--surface),#fff 5%)}
.card.flow,.card:has(.stats){--bg:color-mix(in srgb,var(--surface-alt) 55%,var(--surface))}
:host([dark]) .card.flow,:host([dark]) .card:has(.stats){--bg:color-mix(in srgb,var(--page) 55%,var(--surface))}
.flow .chead{flex-wrap:wrap}
/* Today so far and what comes next, side by side under the flow; on narrow screens "next" first. */
.nowx{margin-top:16px}
.chead .lnk{display:inline-flex;align-items:center;gap:2px;flex:none;background:none;border:0;padding:4px 2px 4px 6px;border-radius:8px;font:inherit;font-size:14px;font-weight:600;color:var(--accent);cursor:pointer}
.chead .lnk svg{transform:rotate(-90deg);transition:transform .15s}.chead .lnk:hover{text-decoration:underline;text-underline-offset:3px}.chead .lnk:hover svg{transform:rotate(-90deg) translateY(2px)}
.chead .upto{font-size:13px;color:var(--faint)}
.today .mixbar{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;background:var(--surface-alt);margin:6px 0 0}.today .mixbar i{height:100%}
.today .mixl{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:13px;color:var(--mute)}
.today .mixl span{display:flex;align-items:center;gap:6px}.today .mixl i{width:8px;height:8px;border-radius:2px;background:var(--c)}.today .mixl b{font-weight:600;color:var(--ink)}
.next ol{list-style:none;margin:4px 0 0;padding:0;display:grid;grid-template-columns:10px minmax(5.4em,max-content) minmax(0,1fr);column-gap:12px}
.next li{position:relative;grid-column:1/-1;display:grid;grid-template-columns:subgrid;align-items:start;padding:6px 0;font-size:14px}
.next li time{color:var(--mute);font-variant-numeric:tabular-nums;white-space:nowrap}
.next li i{width:10px;height:10px;margin-top:5px;border-radius:50%;background:var(--c);box-shadow:0 0 0 3px var(--surface);position:relative;z-index:1}
.next li:not(:last-child)::after{content:"";position:absolute;top:22px;bottom:-8px;left:4.5px;border-left:1px solid var(--rule)}
.next .tipx{display:flex;gap:10px;align-items:flex-start;margin-top:12px;padding-top:12px;border-top:1px solid var(--rule);font-size:14px}
.next .tipx svg{flex:none;margin-top:1px;color:var(--accent)}.next .tipx b{display:block;font-weight:600}.next .tipx p{margin:2px 0 0;color:var(--mute)}
button.kpi{font:inherit;color:inherit;text-align:left;cursor:pointer;background:none;border:0;padding-right:8px;transition:background-color .15s}
button.kpi>svg{flex:none;width:16px;height:16px;margin-left:-3px;color:var(--faint);transform:rotate(-90deg);transition:transform .15s,color .15s}
button.kpi:hover{background:color-mix(in srgb,var(--ink) 5%,var(--surface))}button.kpi:hover>svg{color:var(--accent);transform:rotate(-90deg) translateY(2px)}
button.kpi:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
/* Hover read-out: one box and one guide for every chart, fixed so re-renders don't move them. */
.hvt{position:fixed;z-index:20;pointer-events:none;max-width:260px;padding:8px 11px;border-radius:11px;background:var(--surface);color:var(--ink);border:1px solid var(--rule);box-shadow:var(--lift),0 12px 30px -14px rgba(0,0,0,.4);font-size:13px;line-height:1.4}
.hvt b{display:block;font-weight:600;margin-bottom:3px}
.hvt span{display:flex;align-items:center;gap:7px;color:var(--mute);white-space:nowrap}
.hvt span i{flex:none;width:8px;height:8px;border-radius:2px;background:var(--c)}
.hvt span.sum{padding-top:4px;margin-top:2px;border-top:1px solid var(--line,rgba(128,128,128,.25));color:var(--ink);font-weight:600}
.hvt em{margin-left:auto;padding-left:16px;font-style:normal;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.hvt small{display:block;margin-top:4px;padding-top:4px;border-top:1px solid var(--rule);color:var(--mute);font-size:12px}
.hvg{position:fixed;z-index:19;pointer-events:none}
.hvg.ln{border-left:1px dashed color-mix(in srgb,var(--ink) 50%,transparent)}
.hvg.col{border-radius:4px;background:color-mix(in srgb,var(--ink) 8%,transparent)}
.hvg i{position:absolute;left:-5.5px;width:10px;height:10px;margin-top:-5px;border-radius:50%;background:var(--c);box-shadow:0 0 0 2px var(--surface)}
.dd{position:relative;flex:none}
.ddb{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 10px 0 12px;border-radius:10px;border:1px solid var(--rule);background:var(--surface);color:var(--ink);font:inherit;font-size:14px;font-weight:500;cursor:pointer}
.ddb:hover{border-color:var(--rule-strong)}.ddb svg{width:16px;height:16px;color:var(--mute)}
.ddm{position:absolute;right:0;top:calc(100% + 6px);z-index:5;min-width:230px;padding:6px;border-radius:14px;background:var(--surface);border:1px solid var(--rule);box-shadow:var(--lift)}
.ddm button{display:flex;width:100%;align-items:center;gap:10px;min-height:38px;border:0;background:none;padding:0 10px;border-radius:9px;color:var(--ink);font:inherit;font-size:14px;text-align:left;cursor:pointer}
.ddm button:hover,.ddm button:focus-visible{background:var(--surface-alt)}
.ddm button svg{flex:none;width:18px;height:18px;color:var(--mute)}
.ddm button[aria-checked=true]{font-weight:600}.ddm button[aria-checked=true]::after{content:"";margin-left:auto;width:8px;height:8px;border-radius:50%;background:var(--accent)}
.per{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:10px;margin:0 0 16px}
.per .step{display:flex;align-items:center;gap:4px;position:relative}
.dpick{min-width:9ch;min-height:38px;padding:0 12px;border:0;border-radius:10px;background:none;color:var(--ink);font:inherit;font-weight:600;cursor:pointer;text-align:center}
.dpick:hover,.dpick[aria-expanded=true]{background:var(--surface-alt)}.dpick:focus-visible{outline:2px solid var(--accent);outline-offset:1px}.dpick .ls{display:none}
.cal{position:absolute;z-index:6;top:calc(100% + 8px);left:50%;transform:translateX(-50%);width:300px;padding:12px;border-radius:16px;background:var(--surface);border:1px solid var(--rule);box-shadow:var(--lift)}
.calh{display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}.calh b{font-weight:600}
.calw,.calg{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}.calw span{font-size:12px;color:var(--faint);padding:4px 0}
.calg button{height:38px;border:0;border-radius:10px;background:none;color:var(--ink);font:inherit;font-size:14px;font-variant-numeric:tabular-nums;cursor:pointer}
.calg button:hover:not(:disabled),.calg button:focus-visible{background:var(--surface-alt)}.calg button:disabled{color:var(--faint);opacity:.4;cursor:default}
.calg button.now{box-shadow:inset 0 0 0 1.5px var(--accent)}.calg button[aria-pressed=true]{background:var(--accent);color:#fff;font-weight:600}
.cal.wide{width:240px}.calg.g3{grid-template-columns:repeat(3,1fr)}.calg.g4{grid-template-columns:repeat(4,1fr)}.cal.wide .calg button{height:44px}
.cal .calt{width:100%;margin-top:8px;justify-content:center}
.per .step b{min-width:9ch;text-align:center;font-weight:600}
.evlog .evstep{display:flex;align-items:center;gap:4px}.evlog .evstep b{min-width:13ch;text-align:center}
.per .sp{flex:1}
.per .view{margin-right:auto}.per .pc{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:10px}
.ahead .stats{margin-top:8px}
/* Day and period switches drop below a long heading instead of squeezing it. */
#bi .chead{flex-wrap:wrap;row-gap:10px}#bi .chead .cttl{flex:1 1 160px;min-width:0}#bi .chead .cttl h3{margin:0}#bi .chart{margin-top:22px}
.chart rect.bd.fut{fill:var(--mute);opacity:.08}#day>.rest{margin:12px 0 0}
.per .step b .ls{display:none}
@media (max-width:600px){.dpick{min-width:0}.dpick .lf{display:none}.dpick .ls{display:inline}.cal{left:0;transform:none;width:min(300px,calc(100vw - 48px))}.per{gap:8px}.per .view{flex:1 0 100%}.per .view button{flex:1;justify-content:center}.per .pc{flex:1 0 100%;flex-wrap:wrap;justify-content:space-between;gap:8px}.per .seg:not(.view){flex:1 1 auto;display:flex}.per .seg:not(.view) button{flex:1;justify-content:center;padding-inline:6px}.per .step{gap:0;flex:none}.per .step b{min-width:0}.per .step b .lf{display:none}.per .step b .ls{display:inline}#bi .stats>:last-child:nth-child(odd){grid-column:1/-1}}
/* Phones: Bilanz/Tarifvergleich as slim tabs, the period switch over the full width, then the date on the left with both arrows on the right. */
@media (max-width:600px){
  .per{gap:12px}
  .per .view{display:flex;gap:0;padding:0;background:none;border:0;border-bottom:1px solid var(--rule);border-radius:0;overflow:visible}
  .per .view button{min-height:44px;margin-bottom:-1px;border-radius:0;border-bottom:2px solid transparent;background:none;box-shadow:none;font-size:15px}
  .per .view button[aria-pressed=true]{background:none;box-shadow:none;border-bottom-color:var(--ink)}
  .per .pc{flex-direction:column;align-items:stretch;gap:6px}
  .per .pc .seg{order:-1;flex:none;display:flex}
  .per .pc .seg button{flex:1;justify-content:center;min-height:44px;padding-inline:6px;font-size:14px}
  .per .step{width:100%}.per .step .dpick{order:-1;margin-right:auto;min-height:44px;padding-left:0;text-align:left;font-size:16px}
  .per .dpick .lf{display:inline}.per .dpick .ls{display:none}
  .per .pc>b{font-size:16px}
}
#map,#ribbons{width:100%}
${TILE_STYLE}
${HOME_STYLE}
${DRAWER_STYLE}
${RIBBON_STYLE}
.legend{display:grid;grid-template-columns:auto 1fr;gap:6px 10px;align-items:center;margin:4px 0 0;font-size:13px}
.legend.intl{display:none}.legend .bkw{display:none}:host([has-bkw]) .legend .bkw{display:block}
.legend i{width:20px;height:6px;border-radius:3px;background:var(--c)}
.tl{margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--rule)}
.tlrow{display:flex;align-items:center;gap:10px}
.play{flex:none;width:40px;height:40px;border-radius:50%;border:1px solid var(--rule);background:var(--surface-alt);color:var(--ink);display:grid;place-items:center;cursor:pointer}
.play:hover{border-color:var(--rule-strong)}
.play svg{width:18px;height:18px;fill:currentColor}
.strip{position:relative;flex:1;min-width:0;height:62px;border-radius:8px}
.strip svg{display:block;width:100%;height:62px}
.strip input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
.strip:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:3px}
.tlo{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;margin:6px 0 0 50px;font-size:14px;color:var(--mute);min-height:30px}
.tlo output{color:var(--ink);font-family:var(--sans);font-weight:600;font-variant-numeric:tabular-nums}
.tlo .btn{min-height:30px;padding:0 10px;font-size:13px}
.tlo .cheap{margin-left:auto;font-size:12px;font-weight:600;padding:3px 9px;border-radius:99px;color:color-mix(in srgb,var(--ok) 70%,var(--ink));background:color-mix(in srgb,var(--ok) 13%,transparent)}
.bars{display:flex;flex-direction:column;gap:14px;padding:4px 0}
.bars h4{font-size:13px;font-weight:600;color:var(--faint);margin:6px 0 -4px}
.lrow .lh{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:15px}
.lrow .lh span{display:flex;align-items:center;gap:8px;min-width:0}
.lrow .lh i{flex:none;width:10px;height:10px;border-radius:3px;background:var(--c)}
.lrow .lh b{font-family:var(--sans);font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.lbar{height:10px;margin-top:6px;border-radius:5px;background:var(--surface-alt);overflow:hidden}
.lbar div{display:flex;gap:2px;height:100%;transition:width .5s}
.lbar i{height:100%;border-radius:2px;transition:flex-grow .5s}
.lrow p{margin:4px 0 0;font-size:13px;color:var(--faint)}
.rest{margin:0;font-size:13px;color:var(--faint)}.rest.vs{margin-top:12px;color:var(--mute)}
/* Plan page, top to bottom: what is coming, when what runs, the devices, then the storage side by side. */
.pgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.stack>.ahead .chart svg{height:128px}
.pgrid:has(>#bat[hidden]),.pgrid:has(>#bal[hidden]){grid-template-columns:minmax(0,1fr)}.pgrid:has(>#bat[hidden]):has(>#bal[hidden]):not(:has(>.xst:not([hidden]))){display:none}@media(min-width:1001px){#pl .pgrid:has(>section:not([hidden])~section:not([hidden])){grid-template-columns:repeat(2,minmax(0,1fr))}}
.bshare{margin:0 0 12px;padding:10px 12px;border-radius:12px;background:var(--surface-alt);font-size:13.5px}.bshare>b{display:block;margin-bottom:8px;font-weight:600}.bshare .sb{display:flex;gap:2px;height:8px}.bshare .sb i{min-width:3px;border-radius:99px;background:var(--bkw);opacity:.45}.bshare .sb i.me{opacity:1}.bshare ul{display:flex;flex-wrap:wrap;gap:2px 16px;margin:7px 0 0;padding:0;list-style:none}.bshare small{display:block;margin-top:5px;color:var(--mute);font-size:12.5px}
@media (max-width:980px){.pgrid{grid-template-columns:minmax(0,1fr)}}
.apl .devs{list-style:none;margin:4px 0 0;padding:0;display:grid}
.apl .dev{display:grid;grid-template-columns:auto 1fr auto;column-gap:12px;row-gap:2px;align-items:center;padding:12px 0;border-top:1px solid var(--rule)}.apl .dev:first-child{border-top:0;padding-top:4px}
.apl .ico{grid-row:1/3;width:40px;height:40px;border-radius:12px;display:grid;place-items:center;color:var(--c);background:color-mix(in srgb,var(--c) 14%,transparent)}.apl .ico svg{width:22px;height:22px}.apl .ico.off{color:var(--mute);background:var(--surface-alt)}
.apl .nm{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;min-width:0}.apl .nm b{font-weight:600}
.apl .acts{display:flex;flex-wrap:wrap;gap:6px;justify-content:flex-end}
.apl .what{grid-column:2/4;margin:0;color:var(--mute);font-size:14px;line-height:1.45}.apl .what b{color:var(--ink);font-weight:600}.apl .sun{color:color-mix(in srgb,var(--pv) 55%,var(--ink));font-weight:600}
.apl .what .shrt{display:none}
.apl .late,.apd .late{display:block;color:var(--warnc);font-size:13px;margin-top:2px}
.apl .prog{grid-column:2/4;height:6px;border-radius:3px;background:var(--surface-alt);overflow:hidden;margin-top:6px}.apl .prog i{display:block;height:100%;background:var(--ev);border-radius:3px}
@container (max-width:460px){.apl .acts{grid-column:2/4;justify-content:flex-start;margin-top:6px;order:5}
.apl .what .lg{display:none}.apl .what .shrt{display:inline}
.apl .dev.idle{padding:9px 0;row-gap:0}.apl .dev.idle:first-child{padding-top:2px}.apl .dev.idle .what{grid-column:2;font-size:13px}
.apl .dev.idle .acts{grid-column:3;grid-row:1/3;margin:0;order:0}
.apl .dev.idle .btn{position:relative;min-height:36px;padding:0 12px;border-color:var(--rule-strong);background:none;color:var(--accent);font-size:13px}
.apl .dev.idle .btn::after{content:"";position:absolute;inset:-5px 0}}
.apl{container-type:inline-size}
#house{display:grid}#house>.bank{padding:14px 0 2px;margin-top:4px;border-top:1px solid var(--rule)}#aplin[hidden]+#house>.bank:first-child{border-top:0;margin-top:0;padding-top:2px}#house h4{display:flex;align-items:center;gap:8px;margin:0 0 6px;font-size:12px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--faint)}#house h4 .badge{text-transform:none;letter-spacing:0}#house p{margin:0 0 8px;font-size:14px;line-height:1.45;color:var(--mute)}#house p.warn{color:color-mix(in srgb,var(--warnc) 70%,var(--ink))}#house .swh{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:44px;margin:-10px 0 0}#house .swh h4{margin:0;min-width:0}#house .swh .sw{flex:none;gap:8px;min-height:44px;font-size:13px;color:var(--mute)}.hdev{list-style:none;margin:6px 0 10px;padding:0;display:grid;gap:6px}.hdev li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline}.hdev small{color:var(--mute);margin-left:auto}
.chart rect.bd{opacity:.16}.chart rect.bd.sun{fill:var(--pv)}.chart rect.bd.cheap{fill:var(--ok)}.chart rect.bd.car{fill:var(--ev);opacity:1}
.chart line.tk{stroke:var(--rule-strong);stroke-dasharray:3 3}
.chart .tkl{position:absolute;top:0;margin-left:4px;font-size:11px;color:var(--faint);pointer-events:none}
.bleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:12px;color:var(--mute)}.bleg span{display:inline-flex;align-items:center;gap:6px}
.bleg i{width:12px;height:10px;border-radius:2px;opacity:.45}.bleg i.sun{background:var(--pv)}.bleg i.cheap{background:var(--ok)}.bleg i.car{background:var(--ev);height:4px;opacity:1}
.ahead .chead .cttl{flex:1;min-width:0}.ahead .chead .cttl{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 12px}.ahead .chead .cttl h3{margin:0;flex:none}.ahead .chead .csub{margin:0}.ahead .chart{margin-top:20px}.ahead .chart .mixl{margin-top:4px}.csub{margin:2px 0 0;font-size:13px;color:var(--faint)}
.stat.sunw{background:color-mix(in srgb,var(--pv) 8%,var(--surface));border-color:color-mix(in srgb,var(--pv) 30%,var(--rule))}
button.stat.carw{background:color-mix(in srgb,var(--ev) 7%,var(--surface));border-color:color-mix(in srgb,var(--ev) 28%,var(--rule))}
button.stat.carw:hover{background:color-mix(in srgb,var(--ev) 13%,var(--surface))}
button.stat{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;width:100%;text-align:left;font:inherit;color:inherit;cursor:pointer}button.stat:hover{border-color:var(--rule-strong)}button.stat:focus-visible{outline:2px solid var(--accent);outline-offset:2px}button.stat small>svg{flex:none;width:16px;height:16px;margin-left:auto;color:var(--faint);transform:rotate(-90deg)}
.chart path.pvl{fill:none;stroke:color-mix(in srgb,var(--pv) 55%,var(--ink));stroke-width:2;stroke-linejoin:round;stroke-linecap:round;pointer-events:none}.chart .mixl .pvll i{width:14px;height:2px;background:color-mix(in srgb,var(--pv) 55%,var(--ink))}
.chart path.pvlo{fill:none;stroke:color-mix(in srgb,var(--pv) 55%,var(--ink));stroke-width:1.6;stroke-dasharray:4 3;pointer-events:none}.chart .mixl .pvll.lo i{height:0;background:none;border-top:2px dashed color-mix(in srgb,var(--pv) 55%,var(--ink))}
.sheet .chart{margin-top:14px}.sheet .shi{flex:none;margin-left:-8px}.sheet .shi:empty{display:none}.pop p{margin:0}.pop p+p{margin-top:8px}.ahtab{width:100%;margin:16px 0 0;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}.ahtab th,.ahtab td{padding:7px 0 7px 10px;border-bottom:1px solid var(--rule);text-align:right;font-weight:400}.ahtab thead th{color:var(--faint);font-size:12px}.ahtab tr>:first-child{padding-left:0;text-align:left}.ahtab .lk{display:inline-flex;align-items:center;gap:6px;min-height:32px;padding:3px 9px 3px 8px;margin:3px 0;border:1px solid var(--rule);border-radius:99px;background:var(--surface);font:inherit;font-weight:inherit;color:inherit;text-align:left;cursor:pointer}.ahtab .lk .pvdot{margin-right:0}.ahtab .pvdot{display:inline-block;width:8px;height:8px;margin-right:8px;border-radius:2px;background:var(--c)}
@media (max-width:600px){.ahead .stats>:last-child:nth-child(odd){grid-column:1/-1}}
/* Small words in an energy colour are mixed with the ink, so they reach 4.5:1 in every scheme; yellow needs more of it. */
.pband{position:relative;height:30px;margin:18px 0 0}.dlanes{margin:4px 0 0}.dband{position:relative;height:12px;margin:18px 0 0;border-bottom:1px solid color-mix(in srgb,var(--rule) 60%,transparent)}.dband .pbl{position:absolute;left:0;top:-15px;font-size:11px;font-weight:600;color:var(--mute)}.dband>i{position:absolute;top:2px;height:8px;border-radius:4px;background:var(--dc)}.dband .cl{position:absolute;top:-3px;margin-left:5px;font-size:11px;font-weight:600;color:color-mix(in srgb,var(--dc) var(--dcp,60%),var(--ink));white-space:nowrap}.dband .cl.e{margin:0 5px 0 0}.dband .cl.none{right:0;color:var(--faint);font-weight:500}.dband.ap{--dc:var(--dev)}.dband.ap.go>i{background:repeating-linear-gradient(135deg,var(--dev) 0 6px,color-mix(in srgb,var(--dev) 60%,transparent) 6px 12px)}.cband{position:relative;height:40px;margin:22px 0 0}.cband .pbl{position:absolute;left:0;top:-15px;font-size:11px;font-weight:600;color:var(--mute)}.cband button.pbl{top:-19px;display:inline-flex;align-items:center;min-height:24px;padding:0 2px 0 0;border:0;background:none;font:inherit;font-size:11px;font-weight:600;color:var(--ev-ink);cursor:pointer;z-index:1}.cband button.pbl:hover{text-decoration:underline}.cband button.pbl:focus-visible{outline:2px solid var(--accent);outline-offset:1px;border-radius:4px}.cband button.pbl>span{margin-left:3px;font-size:13px;line-height:1}.dband.bl{--dc:var(--bat)}.cband rect.s{fill:var(--pv)}.cband rect.g{fill:var(--grid)}
.cband .cl{position:absolute;bottom:0;margin-left:5px;font-size:11px;font-weight:600;color:var(--mute);white-space:nowrap}.cband .cl.e{margin:0 5px 0 0}.cband .cl.s{color:color-mix(in srgb,var(--pv) 48%,var(--ink))}.cband .cl.g{color:color-mix(in srgb,var(--grid) 60%,var(--ink))}
.cband .cdep{position:absolute;top:-8px;bottom:0;border-left:1.5px solid var(--ev)}.cband .cdep>span{position:absolute;top:0;left:0;display:flex;gap:5px;align-items:center;font-size:11px;font-weight:600;color:var(--ev-ink);white-space:nowrap}.cband .cdep.e>span{left:auto;right:1px;flex-direction:row-reverse}.cband .cdep b{padding:0 4px;border-radius:3px;background:var(--ev-ink);color:var(--surface);font-weight:600}
.chart .cband svg,.stack>.ahead .chart .cband svg,.chart .pband svg,.stack>.ahead .chart .pband svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.pband path{fill:none;stroke:var(--warnc);stroke-width:1.8;stroke-linejoin:round}.pband rect.cw{fill:var(--ok);opacity:.14}
.pband .pbl{position:absolute;left:0;top:-15px;font-size:11px;font-weight:600;color:var(--mute)}
.pband .pv{position:absolute;margin-bottom:3px;transform:translateX(-50%);font-size:11px;font-weight:600;color:var(--mute);white-space:nowrap;font-variant-numeric:tabular-nums}
.pband .pv{color:var(--warnc)}.pband .pv.lo{color:color-mix(in srgb,var(--ok) 70%,var(--ink))}.pband .pv.s{transform:none}.pband .pv.e{transform:translateX(-100%)}
.chart .bdl{position:absolute;top:-4px;transform:translate(-50%,-100%);font-size:11px;font-weight:600;white-space:nowrap;pointer-events:none}
.chart .bdl.s{transform:translate(-20%,-100%)}.chart .bdl.e{transform:translate(-80%,-100%)}
.chart .bdl.sun{color:color-mix(in srgb,var(--pv) 48%,var(--ink))}.chart .bdl.cheap{color:var(--ok)}.chart .bdl.car{color:var(--ev-ink)}
.chart:has(.bdl.crn){margin-top:38px!important}.chart .bdl.crn{top:-20px}
@media(max-width:600px){.chart:has(.bdl.up){margin-top:38px!important}.chart .bdl.up{top:-20px}}
.chart .axis.pos{position:relative;display:block;height:16px}.chart .axis.pos span{position:absolute;transform:translateX(-50%);white-space:nowrap}
.chart .axis.pos span.s{transform:none}.chart .axis.pos span.e{transform:translateX(-100%)}
#tips{margin:0 0 16px}:is(#tips,#apl,#bat,#bal,.xst,#evlog,#bi){scroll-margin-top:calc(var(--hec-head) + 16px)}#tips:focus{outline:none}.phead{margin:0 0 16px}.phead .ph{margin:0;font-size:20px;font-weight:700;line-height:1.3;color:var(--ink)}@media (max-width:600px){.phead .ph{font-size:17px}}.phead .ps{margin:3px 0 0;font-size:14px;color:var(--mute)}

.pleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin:6px 0 0;font-size:12px;color:var(--mute)}.pleg span{display:inline-flex;align-items:center;gap:5px}.pleg i{width:10px;height:10px;border-radius:2px}
.carcols{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:0 28px;align-items:start}
.carcols:has(>#sched[hidden]){grid-template-columns:minmax(0,1fr)}
.carcols>.sched{margin-top:18px;padding-top:2px;border-top:1px solid var(--rule)}
.carcols>.carset{border-top:1px solid var(--rule);padding-top:0}
@media (min-width:861px){.carcols:not(:has(>#sched[hidden]))>.carset{border-left:1px solid var(--rule);padding-left:28px}.carcols>.sched{padding-top:14px}}
.carcols:has(>#sched[hidden])>.carset{margin-top:16px}
@media (max-width:860px){.carcols{grid-template-columns:minmax(0,1fr)}}
.carset .cs{padding:16px 0;border-bottom:1px solid var(--rule)}.carset .cs:last-of-type{border-bottom:0}
.carset h4{margin:0 0 10px;font-size:15px;font-weight:600}.carset .cl{display:block;font-size:13px;font-weight:600;color:var(--mute);margin:12px 0 6px}.carset h4+.cl{margin-top:0}
.carset .ctl{margin-top:12px;padding-top:0;border-top:0}
.tgl{display:flex;align-items:center;justify-content:space-between;gap:14px;margin-top:14px;cursor:pointer}.tgl b{display:block;font-size:14px;font-weight:600}.tgl small{display:block;font-size:13px;color:var(--mute)}
.tgl input{appearance:none;flex:none;width:42px;height:24px;border-radius:12px;background:var(--rule-strong);position:relative;cursor:pointer;transition:background .15s;margin:0}
.tgl input::after{content:"";position:absolute;left:3px;top:3px;width:18px;height:18px;border-radius:50%;background:#fff;transition:transform .15s;box-shadow:0 1px 2px rgba(0,0,0,.25)}
.tgl input:checked{background:var(--ev)}.tgl input:checked::after{transform:translateX(18px)}.tgl input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (prefers-reduced-motion:reduce){.tgl input,.tgl input::after{transition:none}}
.car .quick .chips{flex-direction:row;align-items:center}.car .chips .chip{flex:none;width:auto;display:inline-flex;align-items:center}
.car .nxt b{font-size:20px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px;align-items:start}
.stack{display:grid;gap:16px}
.cico{flex:none;width:34px;height:34px;border-radius:10px;display:grid;place-items:center;color:var(--c);background:color-mix(in srgb,var(--c) 15%,transparent)}
.cico svg{width:18px;height:18px}
.badge{font-size:12px;font-weight:600;padding:4px 9px;border-radius:99px;color:color-mix(in srgb,var(--c,var(--mute)) 60%,var(--ink));background:color-mix(in srgb,var(--c,var(--mute)) 14%,transparent);white-space:nowrap}
.big{display:flex;align-items:baseline;gap:6px;margin:2px 0 0}
.big b{font-family:var(--sans);font-size:34px;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.big span{color:var(--mute)}
.sub{margin:2px 0 0;color:var(--mute);font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px;margin:12px 0 0}
.stats:not(:has(>.tardet,>#tardet)){grid-auto-rows:1fr}
:is(#bat,#bal,.xst) .stats{grid-template-columns:repeat(2,minmax(0,1fr))}:is(#bat,#bal,.xst) details.sctl{margin-top:14px;border-top:1px solid var(--rule)}:is(#bat,#bal,.xst) details.sctl>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:8px;min-height:48px;padding:4px 0}:is(#bat,#bal,.xst) details.sctl>summary::-webkit-details-marker{display:none}:is(#bat,#bal,.xst) details.sctl>summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:8px}:is(#bat,#bal,.xst) details.sctl>summary h4{margin:0;font-size:14px;font-weight:600}:is(#bat,#bal,.xst) details.sctl>summary .sv{flex:1;min-width:0;font-size:13px;line-height:1.3;color:var(--mute)}:is(#bat,#bal,.xst) details.sctl[open]>summary .sv{visibility:hidden}:is(#bat,#bal,.xst) details.sctl>summary svg{flex:none;color:var(--faint);transition:transform .15s}:is(#bat,#bal,.xst) details.sctl[open]>summary svg{transform:rotate(180deg)}:is(#bat,#bal,.xst) .bank{padding:0 0 2px}:is(#bat,#bal,.xst) .bank h5.hpt{margin:0 0 6px;font-size:12px;font-weight:600;color:var(--mute)}:is(#bat,#bal,.xst) ul.hplan{list-style:none;margin:0 0 4px;padding:0;display:grid;gap:4px}:is(#bat,#bal,.xst) ul.hplan li{display:flex;justify-content:space-between;gap:10px;padding:6px 10px;border-radius:9px;background:var(--surface-alt);font-size:13px;font-variant-numeric:tabular-nums}:is(#bat,#bal,.xst) ul.hplan li span{color:var(--mute)}:is(#bat,#bal,.xst) .bank p{margin:0 0 10px;color:var(--mute);font-size:13px;line-height:1.45}:is(#bat,#bal,.xst) .bank p.fine{margin:10px 0 0;font-size:12px}:is(#bat,#bal,.xst) .bank p.warn{color:color-mix(in srgb,var(--warnc) 70%,var(--ink))}:is(#bat,#bal,.xst) .bset{margin:10px 0 0}:is(#bat,#bal,.xst) .bset h5{margin:0;padding:10px 14px 0;font-size:12px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--faint)}:is(#bat,#bal,.xst) .bset .row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:10px 0;border-top:1px solid var(--rule)}:is(#bat,#bal,.xst) .bset .row>div{flex:1 1 200px;min-width:0}:is(#bat,#bal,.xst) .bset .row b{display:block;font-size:14px;font-weight:600}:is(#bat,#bal,.xst) .bset .row small{display:block;margin-top:2px;font-size:12.5px;line-height:1.4;color:var(--mute)}:is(#bat,#bal,.xst) .bset select{flex:none;font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--rule);border-radius:8px;min-height:44px;padding:0 8px;max-width:100%}:is(#bat,#bal,.xst) .sw{position:relative;flex:none;width:52px;height:48px;padding:0;border:0;background:none;cursor:pointer}:is(#bat,#bal,.xst) .sw::before{content:"";position:absolute;left:4px;top:11px;width:44px;height:26px;border-radius:99px;background:var(--rule-strong);transition:background .15s}:is(#bat,#bal,.xst) .sw::after{content:"";position:absolute;left:7px;top:14px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);transition:transform .15s}:is(#bat,#bal,.xst) .sw[aria-checked=true]::before{background:var(--accent)}:is(#bat,#bal,.xst) .sw[aria-checked=true]::after{transform:translateX(18px)}:is(#bat,#bal,.xst) .sw:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:12px}:is(#bat,#bal,.xst) details.bset>summary{list-style:none;cursor:pointer;padding:10px 14px;min-height:44px;display:flex;flex-direction:column;gap:2px;justify-content:center}:is(#bat,#bal,.xst) details.bset>summary::-webkit-details-marker{display:none}:is(#bat,#bal,.xst) details.bset>summary:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:12px}:is(#bat,#bal,.xst) details.bset>summary .bsh{display:flex;align-items:center;justify-content:space-between}:is(#bat,#bal,.xst) details.bset>summary h5{padding:0}:is(#bat,#bal,.xst) details.bset>summary svg{color:var(--faint);transition:transform .15s}:is(#bat,#bal,.xst) details.bset[open]>summary svg{transform:rotate(180deg)}:is(#bat,#bal,.xst) details.bset>summary small{font-size:12.5px;line-height:1.4;color:var(--mute)}:is(#bat,#bal,.xst) details.bset[open]>summary{border-bottom:1px solid var(--rule)}
:is(#bat,#bal,.xst) .stats:empty{display:none}:is(#bat,#bal,.xst) ul.facts{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0;padding:0;list-style:none}:is(#bat,#bal,.xst) ul.facts li{padding:5px 11px;border-radius:99px;border:1px solid var(--rule);background:var(--surface-alt);font-size:13px;color:var(--mute)}:is(#bat,#bal,.xst) ul.facts li b{color:var(--ink);font-weight:600}
:is(#bat,#bal,.xst) dl.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:6px;margin:10px 0 0}:is(#bat,#bal,.xst) dl.kv>div{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 8px;padding:9px 12px;border-radius:12px;background:var(--surface-alt)}:is(#bat,#bal,.xst) dl.kv dt{flex-basis:100%;font-size:12.5px;color:var(--mute)}:is(#bat,#bal,.xst) dl.kv dd{margin:0;font-size:12.5px;color:var(--mute)}:is(#bat,#bal,.xst) dl.kv dd b{font-size:17px;color:var(--ink);font-variant-numeric:tabular-nums}
:is(#bat,#bal,.xst) .bgo{display:flex;align-items:center;gap:12px;margin-top:2px;padding-top:12px;border-top:1px solid var(--rule)}:is(#bat,#bal,.xst) .bgo span{font-size:12.5px;line-height:1.35;color:var(--faint)}:is(#bat,#bal,.xst) .stats>:last-child:nth-child(odd){grid-column:1/-1}
/* Key figures: a white tile with a hairline, an optional coloured symbol, the number large with a quiet unit,
   and a thin bar where the figure has a reference (share of the forecast, of the use, ...). */
/* Tiles: side facts in a card, flat and slim, and all equally tall (the line for euros, km or a
   note is kept free when a tile has none). */
.stat{--c:var(--mute);container-type:inline-size;padding:9px 12px;border-radius:12px;background:var(--surface-alt);border:1px solid transparent;box-shadow:none;min-width:0}
.stat small{display:flex;align-items:center;gap:7px;font-size:12px;line-height:1.25;color:var(--mute)}
.stat small i{width:8px;height:8px;border-radius:2px;background:var(--c)}
.stat .si{flex:none;width:22px;height:22px;border-radius:7px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 72%,var(--ink))}.stat .si svg{width:14px;height:14px}
.stat b{display:block;margin-top:2px;font-family:var(--sans);font-size:20px;font-weight:600;letter-spacing:-.02em;line-height:1.15;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
@media (max-width:600px){.stat b{font-size:clamp(17px,15cqi,20px)}.stat b .u{font-size:12px}.stat small{font-size:12px}.stat em{font-size:11.5px}:host .chead h3{font-size:15px;line-height:1.3}:host .csub{font-size:12.5px}:host .sheet .shd h3{font-size:16px;line-height:1.25;white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}}
.stat b .u{display:inline-block;white-space:nowrap;margin-left:3px;font-size:12px;font-weight:500;letter-spacing:0;color:var(--faint)}
.autol{margin:10px 0 0;padding:9px 12px;border-radius:10px;background:var(--accent-soft);font-size:13px;line-height:1.45;color:var(--ink)}.autol b{font-weight:600}.autol summary{display:flex;align-items:center;gap:12px;margin:-9px -12px;padding:9px 12px;min-height:44px;box-sizing:border-box;list-style:none;cursor:pointer;border-radius:10px}.autol summary::-webkit-details-marker{display:none}.autol summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.autol .more{display:inline-flex;align-items:center;gap:4px;margin-left:auto;font-weight:600;color:var(--accent);white-space:nowrap}.autol[open] .more svg{transform:rotate(180deg)}.autol ul{list-style:none;margin:9px 0 0;padding:0;display:grid;gap:4px}
.stat b .dl{display:inline-block;white-space:nowrap;margin-left:8px;font-size:12px;font-weight:500;letter-spacing:0;color:var(--mute)}
.stat .sb{display:flex;gap:1px;height:5px;margin-top:12px;border-radius:3px;overflow:hidden;background:var(--surface-alt)}.stat .sb i{display:block;min-width:2px}
.stat em,.stat:not(:has(em,.sb))::after{display:block;font-style:normal;font-size:11.5px;line-height:1.35;color:var(--faint);margin-top:1px}
.stat:not(:has(em,.sb))::after{content:"\u00a0"}
.stat.hl{background:color-mix(in srgb,var(--accent) 7%,var(--surface));border-color:color-mix(in srgb,var(--accent) 22%,var(--rule))}.stat.hl b{color:var(--accent)}
.stat.hl small,.stat.hl em{color:var(--mute)}
.line{position:relative;height:14px;margin:52px 11px 46px}
.line .rail{position:absolute;left:0;right:0;top:0;height:14px;border-radius:7px;background:var(--rule)}
.line .fill{position:absolute;left:0;top:0;height:14px;border-radius:7px;background:var(--c)}
.line .plan{position:absolute;top:0;height:14px;background:color-mix(in srgb,var(--c) 30%,var(--surface));border-radius:0 7px 7px 0}
.line .res{position:absolute;top:-6px;width:2px;height:26px;margin-left:-1px;background:var(--mute)}
.line .lim{position:absolute;top:50%;width:4px;height:22px;margin:-13px 0 0 -4px;box-sizing:content-box;border:2px solid var(--surface);border-radius:6px;background:var(--ink);box-shadow:0 1px 4px rgba(0,0,0,.25);cursor:ew-resize;touch-action:none;z-index:2}
.line .lim::before{content:"";position:absolute;inset:-11px -13px}.line .lim:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.line .lb{position:absolute;transform:translateX(calc(var(--p,50) * -1%));font-size:13px;line-height:1.3;color:var(--mute);white-space:nowrap;text-align:center}
.line .lb b{display:block;color:var(--ink);font-family:var(--sans);font-size:16px;font-weight:600;font-variant-numeric:tabular-nums}
.line .lb.up{bottom:calc(100% + 12px)}.line .lb.dn{top:calc(100% + 12px)}
.line .lb.e{text-align:right}.line .lb.s{text-align:left}
.ctl{display:grid;gap:14px;margin:16px 0 0;padding:14px 0 0;border-top:1px solid var(--rule)}
.ctl label,.ctl .cl{display:block;font-size:13px;font-weight:600;color:var(--mute);margin:0 0 6px}
.seg.full{display:flex;width:100%}.seg.full button{flex:1;justify-content:center}
.range{display:flex;align-items:center;gap:12px}
.range input{flex:1;accent-color:var(--accent);height:44px;min-width:0}
.range output{font-family:var(--sans);font-weight:600;min-width:4ch;text-align:right;font-variant-numeric:tabular-nums}
.range .btn{min-height:32px}
.err{color:var(--danger);font-size:14px;margin:0}.err:empty{display:none}
details.more{margin:14px 0 0;border-top:1px solid var(--rule)}
details.more summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:6px;padding:12px 0 2px;font-size:14px;font-weight:600;color:var(--accent)}
details.more summary::-webkit-details-marker{display:none}
details.more summary svg{transition:transform .2s}details.more[open] summary svg{transform:rotate(180deg)}
.route{list-style:none;margin:12px 0 0;padding:0}
.route li{position:relative;padding:0 0 16px 32px}
.route li::before{content:"";position:absolute;left:0;top:3px;width:10px;height:10px;border-radius:50%;border:4px solid var(--ev);background:var(--bg)}
.route li::after{content:"";position:absolute;left:7px;top:23px;bottom:3px;width:4px;border-radius:2px;background:var(--ev);opacity:.35}
.route li:last-child::after{display:none}.route li.todo::before{border-color:var(--ink)}
.route b{display:block;font-weight:600}.route span{color:var(--mute);font-size:14px}
.empty{display:flex;flex-direction:column;align-items:flex-start;gap:10px;max-width:560px;margin:8vh auto 0;padding:28px}
.empty .cico{width:48px;height:48px;border-radius:14px}.empty .cico svg{width:26px;height:26px}
.empty h2{font-size:24px}.empty p{margin:0;color:var(--mute);line-height:1.5}
.chk{display:flex;flex-direction:column;gap:8px}
.chk article{display:flex;gap:12px;align-items:flex-start;padding:12px 14px;border:1px solid var(--rule);border-radius:12px;background:color-mix(in srgb,var(--c) 6%,var(--surface))}
.chk .tci svg{width:18px;height:18px}.chk h4{margin:2px 0 4px;font-size:14px;line-height:1.35;font-weight:600}.chk p{margin:0;color:var(--mute);font-size:13px;line-height:1.45}
.chk .badge{margin-left:auto;flex:none}.chk article>div{min-width:0;flex:1}
.banner .lnk{margin-left:auto;flex:none;background:none;border:0;padding:0 2px;font:inherit;font-weight:600;color:var(--accent);cursor:pointer;text-decoration:underline}
.sched{margin-top:16px;padding-top:14px;border-top:1px solid var(--rule)}.carh{flex-wrap:wrap;row-gap:12px;align-items:center}.carh .cico{width:44px;height:44px;border-radius:12px}.carh .cico svg{width:24px;height:24px}.carn{flex:1 1 200px;min-width:0}.carn h3{margin:0;font-size:22px;font-weight:650;line-height:1.2}.cst{display:block;margin-top:2px;font-size:14px;color:var(--mute)}.cst.on{color:color-mix(in srgb,var(--ev) 70%,var(--ink));font-weight:600}.csrc{display:block;margin-top:2px;font-size:13px;color:var(--faint)}.autob{flex:0 1 330px;display:flex;flex-direction:column;align-items:stretch;padding:10px 14px;border-radius:14px;border:1px solid color-mix(in srgb,var(--ev) 35%,var(--rule));background:color-mix(in srgb,var(--ev) 8%,var(--surface))}.autob .tgl{margin:0}.autob .tgl b{font-size:15px}.autob.off,.autob.need{border-color:var(--rule);background:var(--surface)}.autob.paused{border-color:color-mix(in srgb,var(--warnc) 45%,var(--rule));background:color-mix(in srgb,var(--warnc) 9%,var(--surface))}.autob.paused .tgl input:checked{background:var(--warnc)}.autob .lnk{align-self:flex-start;margin-top:4px;padding-left:0}.autob .tgl input:disabled{opacity:.5;cursor:not-allowed}.car #carbody>.line{margin:56px 11px 26px}@media (max-width:620px){.autob{flex-basis:100%}}.sched>.chead{margin-bottom:0}.sched .chead h4{margin:0;font-size:15px;font-weight:600;flex:1}
#au *{font-variant-numeric:tabular-nums}
.evlog .evcur{margin:-10px 0 16px;color:var(--ev-ink);font-weight:600}.evlog .evhw{container-type:inline-size;position:relative;z-index:3;margin-bottom:18px}.evlog .evhead{display:grid;grid-template-columns:minmax(max-content,1fr) auto minmax(max-content,1fr);align-items:center;gap:10px 14px}.evlog .evhead>.chead{justify-self:start;margin:0}.evlog .evhead>.chead h3{flex:none}.evlog .evhead>.evcar,.evlog .evhead>.evcn{justify-self:center}.evlog .evlab{font-weight:600}.evlog .stats+.chart{margin-top:24px}
.evlog .evper{justify-self:end;display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:8px 12px}.evlog .evstep b{font-size:15px}
.evlog .evcn{display:inline-flex;align-items:center;gap:7px;font-size:14px;font-weight:600}.evlog .evcn svg,.evlog .evcar .ddb>svg:first-child{color:var(--ev)}
.evlog .evcar .ddm{left:0;right:auto;min-width:260px}.evlog .evcar .ddm small{margin-left:auto;padding-left:16px;font-size:13px;font-weight:400;color:var(--faint);font-variant-numeric:tabular-nums;white-space:nowrap}
.evlog .evsum{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px}.evlog .evsum b{font-family:var(--sans);font-size:29px;font-weight:600;line-height:1.1;font-variant-numeric:tabular-nums;letter-spacing:-.02em}.evlog .evsum span{color:var(--mute);font-size:15px}
.evlog .evmix{display:flex;gap:2px;height:10px;margin:14px 0 8px;border-radius:5px;overflow:hidden}.evlog .evmix i{min-width:3px;background:var(--c)}
.evlog .evmixl{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--mute)}.evlog .evmixl span{display:flex;align-items:center;gap:6px}.evlog .evmixl i{width:8px;height:8px;border-radius:2px;background:var(--c)}.evlog .evmixl b{font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.evlog .evnums{grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-top:18px}.evlog .evnums+.chart{margin-top:28px}
@media (max-width:600px){.evlog .evsum b{font-size:21px}.evlog .evsum span{font-size:13px}.evlog .evnums{grid-template-columns:repeat(2,minmax(0,1fr))}.evlog .evnums>:last-child:nth-child(odd){grid-column:1/-1}}
@container (max-width:960px){.evlog .evhead{grid-template-columns:minmax(0,1fr) auto}.evlog .evhead>.evper{grid-column:1/-1;justify-self:stretch}}
/* In a narrow card the car stands at the right end of the title's row; the title has the car icon already. */
@container (max-width:420px){.evlog .evhead{grid-template-columns:auto minmax(0,1fr)}.evlog .evhead>.evcar,.evlog .evhead>.evcn{justify-self:end;min-width:0;max-width:100%}.evlog .evcn{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500;color:var(--mute)}.evlog .evcn svg,.evlog .evcar .ddb>svg:first-child{display:none}.evlog .evcar .ddb{max-width:100%}.evlog .evcar .ddb>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.evlog .evcar .ddb>svg{flex:none}.evlog .evcar .ddm{left:auto;right:0}}
@media (max-width:600px){.evlog .evper{width:100%}.evlog .evper .evstep{width:100%;justify-content:space-between}.evlog .evper .seg{display:flex;width:100%}.evlog .evper .seg button{flex:1;justify-content:center;padding-inline:4px}}.evlog .evcsv{display:flex;flex-wrap:wrap;gap:8px}.evl li>span:first-child{min-width:0}.evl .evn small{white-space:nowrap}.evlog .evm{margin:12px 0 0;font-weight:600}.evlog .evh{margin:18px 0 8px;font-size:15px;font-weight:600}
.vevh{display:flex;align-items:center;gap:12px;margin:18px 0 4px}.evlog .vevh .evh{margin:0}
.vcsv{display:inline-flex;align-items:center;gap:6px;min-height:32px;margin:0 -10px 0 auto;padding:0 10px;border:0;border-radius:9px;background:none;color:var(--accent);font:600 13px/1.2 var(--sans);cursor:pointer}
.vcsv:hover{background:var(--surface-alt)}.vcsv:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
@media(pointer:coarse){.vcsv{min-height:44px;margin-block:-6px}.vevh .xmi{min-height:44px}}
.vevh .xmpop{min-width:150px}
.evp{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}.evp th{font-size:12px;font-weight:600;color:var(--mute);text-align:right;padding:4px 6px}.evp th:first-child,.evp td:first-child{text-align:left;padding-left:0}.evp td{text-align:right;padding:8px 6px;border-top:1px solid var(--rule)}.evpw{overflow-x:auto}.xstat .why{display:block;margin-top:2px;font-size:13px;color:var(--mute)}.evcsv{margin:12px 0 0}.evl{list-style:none;margin:0;padding:0}.evl li{display:grid;grid-template-columns:minmax(0,1fr) 64px 6.5em 6.5em;gap:4px 12px;align-items:center;padding:10px 0;border-top:1px solid var(--rule)}
.evl b{display:block;font-weight:600;font-size:14px}.evl small{display:block;color:var(--mute);font-size:13px}.evl .evn{text-align:right}
.evbar{display:flex;height:8px;border-radius:4px;background:var(--surface-alt);overflow:hidden}.evbar i{display:block;height:100%;background:var(--c)}
@media (max-width:520px){.evl li{grid-template-columns:minmax(0,1fr) 6em 6em}.evl .evbar{grid-column:1/-1;grid-row:2}}

.evlog .unitin{display:flex;align-items:center;gap:6px}.evlog .unitin input{flex:1;width:0;font:inherit;font-size:14px;min-height:36px;padding:5px 8px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink)}.evlog .unitin span{font-size:13px;color:var(--mute);white-space:nowrap}
.car .nxt{margin:4px 0 0;display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline}.car .nxt b{font-weight:600}.car .nxt span{color:var(--mute);font-size:14px}
.car .nowm{margin:4px 0 0;font-size:14px}
.car .quick{margin:14px 0 0;padding:12px 14px;border-radius:12px;background:color-mix(in srgb,var(--ev) 10%,transparent)}.car .quick>span{display:block;font-weight:600;font-size:14px;margin-bottom:8px}
.car .chips{display:flex;flex-wrap:wrap;gap:8px}.car .chip{font:inherit;font-size:14px;min-height:34px;padding:0 14px;border-radius:17px;border:1px solid var(--rule-strong);background:var(--surface);color:var(--ink);cursor:pointer}.car .chip:hover{border-color:var(--ev)}
.sched input[type=time],.sched input[type=number],.sched input[type=datetime-local],.sched select{font:inherit;font-size:14px;min-height:36px;padding:5px 8px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);min-width:0;box-sizing:border-box}
.sched input:disabled,.sched select:disabled{opacity:.6}
.sched .row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.sched .row2 select,.sched .row2 .unitin{width:100%}
.sched .unitin{display:flex;align-items:center;gap:6px}.sched .unitin input{flex:1;width:0}.sched .unitin span{font-size:13px;color:var(--mute);white-space:nowrap}
.sched .prio{display:flex;gap:8px;align-items:flex-start;margin:0;font-size:14px}.sched .prio svg{flex:none;margin-top:2px;color:var(--mute)}
.sbars{display:flex;align-items:flex-end;gap:2px;height:72px;margin-top:14px}
.sbars .sb{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;border-bottom:1px solid var(--rule-strong)}
.sbars .sb i{display:block;border-radius:3px 3px 0 0}.sbars .sb.now{box-shadow:inset 0 -3px 0 var(--ink)}
.sax{display:flex;justify-content:space-between;font-size:12px;color:var(--mute);margin-top:4px;font-variant-numeric:tabular-nums}
.sched .win{margin:12px 0 0}.sched .win li{padding-bottom:12px}
/* Recommendations: one card, one line each; the first one opens the others. */
.ptips{container-type:inline-size}.tipb{overflow:hidden;border:1px solid var(--rule);border-radius:14px;background:var(--surface);box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(20,25,45,.08))}
.tip1{display:flex;gap:12px;align-items:center;min-height:46px;padding:8px 14px;box-sizing:border-box}.tipb article.tip1{border-top:1px solid var(--rule)}.tipb>article.tip1:first-child{border-top:0}
.tip1 .tci{width:28px;height:28px;border-radius:8px;color:color-mix(in srgb,var(--c) 72%,var(--ink))}.tip1 .tci svg{width:17px;height:17px}
.tipt{flex:1;min-width:0;display:flex;flex-wrap:wrap;gap:0 10px;align-items:baseline}.tipt h4{margin:0;font-size:14px;line-height:1.35;font-weight:600}.tipt p{margin:0;font-size:13px;line-height:1.45;color:var(--mute)}
.tipv{flex:none;font-size:13px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}.tipt p .tipv{display:none}
.tipn{flex:none;display:inline-flex;align-items:center;gap:4px;padding-left:12px;border-left:1px solid var(--rule);font-size:13px;font-weight:600;color:var(--accent)}.tipn svg{transition:transform .15s}.tmore[open] .tipn svg{transform:rotate(180deg)}
.tmore>summary{list-style:none;cursor:pointer}.tmore>summary::-webkit-details-marker{display:none}.tmore>summary:focus-visible{outline:2px solid var(--accent);outline-offset:-3px;border-radius:13px}
@container (max-width:560px){.tip1{align-items:flex-start;padding:10px 12px}.tipt{display:block}.tipt p{margin-top:1px}.tip1>.tipv{display:none}.tipt p .tipv{display:inline;color:var(--ink)}.tipn{line-height:19px}}
.tci{flex:none;display:grid;place-items:center;width:32px;height:32px;border-radius:9px;color:var(--c);background:color-mix(in srgb,var(--c) 14%,transparent)}.tci svg{width:18px;height:18px}
.dot{flex:none;width:10px;height:10px;margin-top:6px;border-radius:50%;background:var(--c)}
/* Detail sheet: drawer on the right, bottom sheet on phones. */
.scrim{position:fixed;inset:0;z-index:8;background:rgba(0,0,0,.32);animation:fade .2s}
.sheet{position:fixed;z-index:9;top:calc(var(--hec-head) + 12px);right:12px;bottom:12px;width:min(400px,calc(100vw - 24px));display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--rule);border-radius:18px;box-shadow:var(--lift),0 20px 50px -20px rgba(0,0,0,.35);animation:slide .22s ease-out;--bg:var(--surface)}
.sheet .shd{display:flex;align-items:center;gap:10px;padding:14px 12px 10px 16px}
.sheet .shd .shsp{flex:1}.sheet .shd .shper{margin-left:4px;font-weight:500;color:var(--mute)}.sheet .shd .sedit{flex:none;margin-left:-6px;color:var(--mute)}.sheet .shd .sedit:hover{color:var(--ink)}
.sheet .shd h3{flex:0 1 auto;margin:0;font-size:17px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sheet .sbd{flex:1;overflow:auto;padding:0 16px 16px;overscroll-behavior:contain}
.sheet .sp{height:84px;margin:6px 0 0}
.sheet .axis{display:flex;justify-content:space-between;font-size:12px;color:var(--faint);margin-top:2px}
.sheet h4{font-size:13px;font-weight:600;color:var(--faint);margin:12px 0 6px}
.sheet .mixbar{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;background:var(--surface-alt)}
/* One grid for all rows (subgrid), so every arrow starts and ends at the same place, whatever the width of its figure. */
.sheet .mix-trace{display:grid;grid-template-columns:minmax(0,1fr) minmax(32px,.65fr) auto;gap:8px 10px;margin:6px 0 12px}
.sheet .mix-trace>:is(div,button){display:grid;grid-column:1/-1;grid-template-columns:subgrid;align-items:center;font-size:14px}
.sheet .mix-trace b{text-align:right}
.sheet .mixl .lk,.sheet .mix-trace .lk{font:inherit;color:inherit;text-align:left;cursor:pointer;min-height:32px}.sheet .mixl .lk{display:inline-flex;align-items:center;gap:6px;padding:3px 9px 3px 8px;border:1px solid var(--rule);border-radius:99px;background:var(--surface)}.sheet .mix-trace .lk{width:100%;padding:3px 8px;margin:0 -8px;border:1px solid transparent;border-radius:10px;background:none}
/* One look for every link of the sheet: a chip (or a row) with a small arrow; border and tint on hover and focus. */
:is(.ahtab,.sheet .mixl) .lk::after,.sheet .mix-trace .lk>span::after,.nlk::after{content:"";display:inline-block;width:5px;height:5px;margin-left:6px;border:solid var(--faint);border-width:1.5px 1.5px 0 0;transform:rotate(45deg)}
:is(.ahtab,.sheet .mixl) .lk::after{margin-left:0}
:is(.ahtab,.sheet .mixl) .lk:is(:hover,:focus-visible){border-color:var(--accent);background:color-mix(in srgb,var(--accent) 6%,var(--surface))}
.sheet .mix-trace>.lk{width:auto;margin:0 -9px}
.sheet .mix-trace .lk:is(:hover,:focus-visible){border-color:var(--rule);background:var(--surface-alt)}
.sheet .mix-trace svg{width:100%;height:12px;color:var(--c)}
.sheet .mix-trace b{font:600 14px var(--sans);white-space:nowrap;font-variant-numeric:tabular-nums}
.sheet .mixbar i{height:100%}
.sheet .mixl{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:13px;color:var(--mute)}
.sheet .mixl span{display:flex;align-items:center;gap:6px}.sheet .mixl i{width:8px;height:8px;border-radius:2px;background:var(--c)}
.sheet .mixl b{font-family:var(--sans);font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.acts{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 0}
.members{list-style:none;margin:0;padding:0}
.members li{display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-bottom:1px solid var(--rule);font-size:14px}
.members li:last-child{border:0}
.gmembers{list-style:none;margin:0;padding:0}
.gmembers li+li{border-top:1px solid var(--rule)}
.gmembers :is(button,.gm){display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:3px 9px;width:100%;min-height:44px;padding:8px 2px;border:0;background:none;font:inherit;font-size:14px;color:var(--ink);text-align:left;cursor:pointer}
.gmembers .gm{cursor:default}.gmembers .ic svg{display:block;width:17px;height:17px;color:var(--c,var(--use))}
.gmembers b{font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.gmembers .bar{grid-column:2/4;height:4px;border-radius:99px;background:var(--surface-alt);overflow:hidden}
.gmembers .bar i{display:block;height:100%;background:var(--c,var(--use))}
.gmembers small{grid-column:2/4;font-size:12px;color:var(--faint)}
.bars h5{display:flex;justify-content:space-between;gap:12px;margin:4px 0 -6px;font-size:13px;font-weight:600}
.bars h5 b{font-variant-numeric:tabular-nums}
.members b{font-family:var(--sans);font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
@keyframes slide{from{opacity:0;transform:translateX(24px)}}
/* Sheet finish, same as the tiles: soft lift, rim light in dark, jewel icon, big sans reading, footer actions */
.scrim{background:rgba(6,12,18,.28);backdrop-filter:blur(2px)}
.sheet{border-radius:24px;border-color:color-mix(in srgb,var(--ink) 12%,transparent);box-shadow:0 30px 80px -30px rgba(0,0,0,.5);animation-duration:.28s;animation-timing-function:cubic-bezier(.2,.8,.2,1)}
:host([dark]) .sheet{border-color:transparent;background:linear-gradient(var(--surface),var(--surface)) padding-box,linear-gradient(180deg,rgba(255,255,255,.16),rgba(255,255,255,.04) 45%,rgba(255,255,255,.02)) border-box}
.sheet .shd{gap:10px;padding:10px 10px 8px 14px}
.sheet .jw{flex:none;display:grid;place-items:center;width:40px;height:40px;border-radius:13px;color:#fff;--c2:color-mix(in srgb,var(--c),#fff 40%);
  background:linear-gradient(160deg,var(--c2) -10%,var(--c) 70%);box-shadow:0 1px 0 rgba(255,255,255,.45) inset,0 -6px 12px -6px rgba(0,0,0,.25) inset,0 6px 14px -6px color-mix(in srgb,var(--c) 75%,transparent)}
.sheet .jw svg{width:20px;height:20px;stroke-width:1.9}
.sheet .jw.plain{background:color-mix(in srgb,var(--ink) 6%,transparent);color:var(--mute);box-shadow:none}
.sheet .sbd{padding:0 16px 14px}
.sheet .big{gap:5px;margin:4px 0 0}
.sheet .big b{font:500 40px/1 var(--sans);letter-spacing:-.035em}
.sheet .big span{font-size:16px}
.sheet .sub{margin:8px 0 0}
.sheet .pvfault{display:flex;align-items:center;gap:6px;color:var(--warnc);font-weight:500}
.sheet .stats{grid-template-columns:repeat(2,minmax(0,1fr));margin:10px 0 0}
.sheet .stat b,.sheet .mix-trace b,.sheet .mixl b,.sheet .members b{font-family:var(--sans);letter-spacing:-.01em}
.sheet .mixbar{height:10px;border-radius:5px}
.sheet .sp{height:96px}
.sheet .members li{padding:9px 0;border-color:color-mix(in srgb,var(--ink) 8%,transparent)}
.sheet .sft{display:flex;flex-wrap:wrap;gap:8px;padding:10px 16px 12px;border-top:1px solid color-mix(in srgb,var(--ink) 8%,transparent)}
.sheet .sft:empty{display:none}
.sheet .sft .btn{flex:1 1 160px;min-height:44px;border-radius:12px}.sheet .sft .btn svg{flex:none;width:18px;height:18px}
.sheet .sft .btn:first-child{background:var(--ink);color:var(--surface);border-color:var(--ink)}
@keyframes fade{from{opacity:0}}

.chart{margin:6px 0 4px;position:relative}
.chart .ymax{position:absolute;left:0;top:-2px;transform:translateY(-100%);font:500 11px var(--sans);color:var(--faint);pointer-events:none;font-variant-numeric:tabular-nums}
.chart svg{display:block;width:100%;height:150px}
.chart .ymin{display:block;text-align:right;font:500 11px var(--sans);color:var(--faint);font-variant-numeric:tabular-nums}
.chart g.fc rect:not(.hit){opacity:.38}
.chart .axis{display:flex;justify-content:space-between;font-size:12px;color:var(--faint);margin-top:4px}
.chart .mixl{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:12px;color:var(--mute)}
.chart .mixl span{display:flex;align-items:center;gap:6px}.chart .mixl i{width:8px;height:8px;border-radius:2px;background:var(--c)}.chart .mixl .fcl i{opacity:.38}
.chart.soc .ymax{top:4px;transform:translateY(-100%)}.chart.soc .socp{position:relative}.chart.soc .ymid{position:absolute;left:0;top:50%;transform:translateY(-100%);font:500 11px var(--sans);color:var(--faint);pointer-events:none;font-variant-numeric:tabular-nums}
.chart.soc line.gl{stroke:var(--rule);stroke-width:1}
.chart.soc{margin-top:14px}.chart.soc svg{height:84px;overflow:visible}
.soc .ln{fill:none;stroke:var(--c);stroke-width:2;stroke-linejoin:round}.soc .ln.fc{stroke-dasharray:4 4;opacity:.7}
.soc .ar{fill:var(--c);opacity:.12}.soc .rs{stroke:var(--mute);stroke-dasharray:2 3;opacity:.6}.soc .nw{stroke:var(--rule-strong)}
.soc .mixl i{width:14px;height:2px;border-radius:1px}.soc .mixl i.d{background:repeating-linear-gradient(90deg,var(--c) 0 3px,transparent 3px 5px)}.soc .mixl i.r{background:repeating-linear-gradient(90deg,var(--mute) 0 2px,transparent 2px 4px)}
${SETTINGS_STYLE}
@media(min-width:1001px){
  .scrim{background:rgba(6,12,18,.42)}
  .sheet{top:50%;left:50%;right:auto;bottom:auto;transform:translate(-50%,-50%);width:min(680px,calc(100vw - 48px));max-height:min(80vh,760px);animation-name:pop}
  .sheet .stats{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
  .sheet .snav:not([hidden]){display:grid}
}
.sheet .sback{display:none;place-items:center}.sheet .sback:not([hidden]){display:grid}.sheet .sback svg{transform:rotate(90deg)}
.sheet .snav{display:none;place-items:center}.sheet .snav svg{transform:rotate(90deg)}.sheet .snav.nx svg{transform:rotate(-90deg)}.sheet .snav[hidden]{display:none}
@keyframes pop{from{opacity:0;transform:translate(-50%,-48%) scale(.97)}to{opacity:1;transform:translate(-50%,-50%)}}
:host(:fullscreen){overflow:auto;background:var(--page)}
:host(.kiosk) nav.links,:host(.kiosk) .bnav,:host(.kiosk) .hacts,:host(.kiosk) .nowx{display:none!important}
/* Notices, search and settings as icons at the right end of the header. */
.hacts{display:flex;align-items:center;gap:2px;flex:none}.tgear[aria-current=page]{background:var(--accent-soft);color:var(--accent)}
:host([layout=tiles]) nav.links,:host([layout=tiles]) .bnav{display:none!important}:host([layout=tiles]) .hacts{margin-left:auto}
:host([compact][layout=tiles]){--bnav:var(--hec-bottom)}
@media(max-width:1000px){
  /* The sheet's surface reaches under the system navigation bar; its content stops above it. */
  .sheet{top:auto;left:0;right:0;bottom:0;width:auto;max-height:86vh;border-radius:24px 24px 0 0;animation-name:rise;padding-bottom:var(--hec-bottom,var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)))}
  .sheet::before{content:"";align-self:center;width:36px;height:4px;border-radius:2px;background:var(--rule-strong);margin:8px 0 -4px}
}
@keyframes rise{from{transform:translateY(24px);opacity:0}}
@media(max-width:720px){
  .wm{font-size:16px}
  main{padding-top:10px}
  .card{padding:14px 12px;border-radius:12px}.flow{padding:10px 10px 12px}
  .flow .chead .ftitle{flex:1 1 100%}
  /* Phones: the info button sits beside the heading; no full screen. */
  .flow .fhead{position:relative}.flow .fhead>.info{position:absolute;top:0;right:0}
  .flow #fsbtn{display:none}
  .flow .ftitle>small,.flow .ftitle h2{padding-right:52px}
  /* The play button joins the read-out row; bars and prices get the full width. */
  .tl{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:10px}.tlrow{display:contents}
  .tl .strip{grid-row:1;grid-column:1/-1}.tl .play{grid-row:2;grid-column:1;align-self:start;margin-top:6px}.tl .tlo{grid-row:2;grid-column:2}
  .tlo{margin-left:0}
  .kpi small{font-size:12px}
  /* Phones: sentence and key figures stay for screen readers only; the house sheet has the same figures.
     Live, only the legend button is left in the row: it moves below the tiles, at the right, so the tiles start at the card's top.
     A moment from the timeline keeps its hour (and the button beside it). */
  .flow #head.hl,.flow .fhead:has(#head.hl) .kpis{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;padding:0}
  .flow:has(.fhead #head.hl):has(#fwhen[hidden]){display:flex;flex-direction:column}
  .flow:has(.fhead #head.hl):has(#fwhen[hidden])>*{order:2}.flow:has(.fhead #head.hl):has(#fwhen[hidden])>#map{order:0}
  .flow .fhead:has(#head.hl):has(#fwhen[hidden]){order:1;margin:4px 0 0;min-height:0;justify-content:flex-end}
  .flow .fhead:has(#head.hl):has(#fwhen[hidden])>.info{position:static}
  /* The chips can still take the keyboard focus (one opens the balance): then they show, like a skip link. */
  .flow .fhead:has(#head.hl) .kpis:focus-within{position:static;width:auto;height:auto;overflow:visible;clip:auto;white-space:normal;margin:0 0 10px}
  .chart svg{height:120px}
}
@media(prefers-reduced-motion:reduce){.lbar div,.lbar i,details.more summary svg{transition:none}.sheet,.scrim{animation:none}}
/* Small controls keep their look but get a 44 px hit area: an invisible frame around them (--hit sets how far). */
.info,.ib,.chead .lnk,.banner .lnk,.xauto .lnk,.xq .lnk,.xed .lnk,.xlink,.brand,.tm .chip{position:relative}
.info::after,.ib::after,.chead .lnk::after,.banner .lnk::after,.xauto .lnk::after,.xq .lnk::after,.xed .lnk::after,.xlink::after,.brand::after,.tm .chip::after{content:"";position:absolute;inset:var(--hit,-8px)}
.ib{--hit:-4px}.ib.clr{--hit:-7px}.chead .lnk,.banner .lnk,.xauto .lnk,.xq .lnk,.xed .lnk,.xlink{--hit:-9px -4px}.brand{--hit:-7px 0}.tm .chip{--hit:-8px -2px}
/* Several wallboxes: which one the Auto tab shows; on a phone over the whole width. */
.wbsel{width:fit-content;max-width:100%;overflow-x:auto}.wbsel button{min-height:40px;font-weight:600}
@media (max-width:600px){.wbsel{display:flex;width:auto}.wbsel button{flex:1;justify-content:center}}
/* On touch screens the compact controls become real 44 px targets; with a mouse they stay as they are. */
@media(pointer:coarse){
  .nbtn,.ib{min-width:44px;min-height:44px}.nbtn,.ib{width:44px;height:44px}
  .ddb,.seg button{min-height:44px}
  .info{width:44px;height:44px;margin:-8px}.ep .ib.clr{width:44px;height:44px}
  .info::after,.ib::after{display:none}
  .btn,.tlo .btn,.range .btn,.ddm button,.play,details.more summary,.nmore summary,.set details.adv summary{min-height:44px}
  button.kpi{position:relative}button.kpi::after{content:"";position:absolute;inset:-6px -2px}.play{min-width:44px}
  .sched input[type=time],.sched input[type=number],.sched input[type=datetime-local],.sched select,.evlog .unitin input{min-height:44px}
  .sched .chip{min-height:44px}
  .set .num input,.set input.fbi{min-height:44px}
}
${CARX_STYLE}
${CARV2_STYLE}
${YEARS_STYLE}
${COURSE_STYLE}
${TARIFF_STYLE}
${FLAT_STYLE}
`;

const TIP_ICON = { window: "washer", ev_wait: "car", ev_no_sun: "car", bat_empty: "bat", bat_low: "bat", dynamic: "grid", base_load: "plug", unmetered: "dots", base_high: "house", usage_high: "house", device_more: "plug", car_odd: "car" };

// A lane label beside its block (from a to z, shares of the row): after it, or before it with "e".
const laneEdges = (a, z, before) => `data-e="${before ? 1 : 0}" data-a="${(a * 100).toFixed(2)}" data-z="${(z * 100).toFixed(2)}" style="${before ? `right:${(100 - a * 100).toFixed(2)}%` : `left:${(z * 100).toFixed(2)}%`}"`;
const lanePut = (el, before) => {
  el.classList.toggle("e", before);
  el.style.left = before ? "" : `${el.dataset.z}%`;
  el.style.right = before ? `${(100 - el.dataset.a).toFixed(2)}%` : "";
};

class HomeEnergyCenterPanel extends tilesDrawer(tilesHome(shared(HTMLElement))) {
  constructor() {
    super();
    this._data = null;
    this._error = null;
    this._unsub = null;
    this._subscribing = false;
    this._retry = 0;
    this._timer = null;
    this._map = null;
    this._ribbons = null;
    this._paused = localStorage.getItem(PAUSE_KEY) === "1";
    // The "Stromband" view is gone: a saved choice of it shows the flow ribbons.
    this._view = { band: "ribbons" }[localStorage.getItem(VIEW_KEY)] || localStorage.getItem(VIEW_KEY) || "tiles";
    this._tab = "";
    this._hist = null; // timeline from home_energy_center/history
    this._daySel = null; // date open in the departures strip, "YYYY-MM-DD"
    this._dayScope = "once"; // a change there applies to that date only, or to its weekday every week
    this._dayGoal = null; // goal being dragged in that day's editor
    this._dayUnit = null; // unit of the goal chosen there (%, km, kWh)
    this._xGoal = null; // goal dragged in view B, not applied yet
    this._xTab = "plan"; // the car card's tab: plan, set or sess
    this._fcStyle = localStorage.getItem(FC_KEY) === "strip" ? "strip" : "chart";
    this._wb = localStorage.getItem(WB_KEY) || ""; // "": the first wallbox
    this._xFold = localStorage.getItem(FOLD_KEY) === "1"; // the tabs' content folded away
    this._hideIdle = localStorage.getItem(IDLE_KEY) === "1"; // the log without the entries outside any charge
    this._carCompact = localStorage.getItem(CARV_KEY) === "compact";
    this._tlPrice = localStorage.getItem(TLP_KEY) !== "0";
    this._layout = localStorage.getItem(LAYOUT_KEY) === "tiles" ? "tiles" : "tabs";
    try { this._ctlOpen = JSON.parse(localStorage.getItem(CTL_KEY) || "{}") || {}; } catch { this._ctlOpen = {}; }
    this._hv = {}; // hover read-outs of the charts, by the key in their data-hv attribute
    this._idx = null; // selected hour index, null = live
    this._histAt = 0;
    this._histTimer = null;
    this._playTimer = null;
    this._sheetK = null; // key of the station shown in the detail sheet
    this._dayK = "today";
    this._per = "day"; // period in the balance tab: day, month or year
    this._bview = "balance"; // balance tab: the balance itself or the tariff comparison
    this._tarOpen = null; // tariff tile whose working out is open
    this._tarMonth = null;
    this._tarSur = null; // surcharge in the calculator, ct/kWh
    this._off = 0; // how many periods back: yesterday, last month, the year before last
    this._balPer = {}; // earlier months and years, loaded when stepped to
    this._partTries = {}; // how often one of them was asked again because Zeitarchiv was not there yet
    this.attachShadow({ mode: "open" });
    // Home Assistant may create the element and assign hass, route ... before this class is defined
    // (the modules above load first). Those values then sit as own properties and hide the setters:
    // take them off and hand them to the setters, in the order HA set them.
    for (const k of ["panel", "hass", "narrow", "route"]) {
      if (Object.prototype.hasOwnProperty.call(this, k)) {
        const v = this[k];
        delete this[k];
        this[k] = v;
      }
    }
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._applyDark();
    const relang = setLang(hass.locale?.language || hass.language, hass.locale?.time_format);
    setCurrency(hass.config?.currency);
    setZone(this._haTz());
    if (first) this._render();
    else if (relang) this._rerender();
    if (this._menu) this._menu.hass = hass;
    if (this._tab === "einstellungen") this._settings?.live();
    // Subscribe once; failures retry on a timer, never on every hass update.
    if (!this._unsub && !this._subscribing && !this._timer && this.isConnected) this._subscribe();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  set panel(_panel) {}

  // HA passes the route below the panel URL, e.g. {prefix: "/home-energy-center", path: "/bilanz"}.
  set route(route) {
    this._route = route;
    // Own pages of the tile view have two parts: /seite/<name>.
    const [, first = "", page = ""] = (route?.path || "").split("/"), seg = (first === "seite" || first === SETTINGS_SEG) && page ? `${first}/${page}` : first, tab = first === SETTINGS_SEG ? first : this._segTab(seg);
    const known = [...TABS.map((t) => t[0]), "einstellungen"];
    // /home-energy-center/fluss: the overview without navigation, for wall tablets.
    this._kioskRoute = seg === "fluss";
    this._syncKiosk();
    // From a message on the phone, the overview with a window open: .../ampel the energy light's, .../glocke the notices,
    // .../geraet/<power sensor> a device's, .../abwesend the one about the empty house.
    if ((seg === "ampel" || seg === "abwesend" || seg === "glocke" || (seg === "geraet" && page)) && route.prefix) {
      this._want = { k: seg, id: decodeURIComponent(page), at: Date.now() };
      history.replaceState(null, "", route.prefix);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
    }
    if (!known.includes(tab)) { this._dwSeg(""); this._setTab(""); if (this._want) this._update(); return; }
    // Only a new address picks the detail (Back, Forward, a link): HA hands the same route on again.
    const moved = seg !== this._seg, same = tab === this._tab && this._tabShown;
    if (moved) this._dwSeg(seg);
    this._setTab(tab);
    if (moved && same) this._update();
    if (this._bvFrom && same && this._bview === "balance") this._bvFocus(this._bvFrom);
    this._bvFrom = null;
    if (this._ccFrom && same && this._xTab === "plan") this._carDraw("plan", "check");
    this._ccFrom = false;
  }

  connectedCallback() {
    // The panel keeps clear of the status bar itself (handle_safe_area). A Home Assistant that pads
    // the panel anyway keeps its padding, and the panel adds none of its own on top.
    this.toggleAttribute("hapad", !!this.parentElement?.style.paddingTop);
    // Coming back to a hidden tab: fetch a stale timeline at once, not with the next live message,
    // which may be a while when nothing changes.
    this._onVis ??= () => { if (!document.hidden && this._data?.loaded && this._data.configured !== false && Date.now() - this._histAt > HISTORY_REFRESH_MS) this._loadHistory(); };
    document.addEventListener("visibilitychange", this._onVis);
    // Closing or reloading the page with unsaved settings: the browser asks first.
    this._onLeave ??= (e) => { if (this._settings?.dirty) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", this._onLeave);
    for (const [target, type, fn] of this._globals || []) target.addEventListener(type, fn);
    this._settings?.back();
    if (this._hvScroll) window.addEventListener("scroll", this._hvScroll, { capture: true, passive: true });
    if (this._hass && !this._unsub && !this._timer) this._subscribe();
    if (this._data) this._update();
  }

  // Listeners outside the panel: off while it is not shown, or they would keep it alive for good.
  _global(target, type, fn) {
    this._globals.push([target, type, fn]);
    if (this.isConnected) target.addEventListener(type, fn);
  }

  disconnectedCallback() {
    for (const [target, type, fn] of this._globals || []) target.removeEventListener(type, fn);
    this._sheetHist = false;
    this._hmQuit();
    if (this._unsub) this._unsub.then((u) => u()).catch(() => {});
    this._unsub = null;
    clearTimeout(this._timer);
    this._timer = null;
    this._map?.destroy();
    this._map = null;
    this._ribbons?.destroy();
    this._ribbons = null;
    clearInterval(this._histTimer);
    this._histTimer = null;
    document.removeEventListener("visibilitychange", this._onVis);
    window.removeEventListener("beforeunload", this._onLeave);
    this._settings?.away();
    this._stopPlay();
    if (this._hvScroll) window.removeEventListener("scroll", this._hvScroll, { capture: true });
  }

  _subscribe() {
    this._subscribing = true;
    const sub = this._hass.connection.subscribeMessage(
      (msg) => {
        // A car without an own or device name is "Auto"; the wallbox's name stays its own.
        if (msg?.ev && !msg.ev.name) msg.ev.name = t("n.car");
        for (const e of msg?.evs || []) if (!e.name) e.name = t("n.car");
        firstStores(msg);
        this._raw = msg;
        this._data = this._boxView(msg);
        this.toggleAttribute("has-bkw", !!msg?.sources?.balcony);
        this._error = null;
        this._retry = 0;
        if (msg.loaded && msg.configured !== false && !this._histLoading && !document.hidden && Date.now() - this._histAt > HISTORY_REFRESH_MS) this._loadHistory();
        if (msg.loaded && this._tab === "bilanz" && this._balDue()) this._loadBalance();
        this._update();
      },
      { type: "home_energy_center/subscribe" },
    );
    this._unsub = sub;
    sub
      .catch((err) => {
        if (this._unsub !== sub) return;
        this._error = err?.message || String(err);
        this._unsub = null;
        this._update();
        const wait = Math.min(60, 5 * 2 ** this._retry++) * 1000;
        this._timer = setTimeout(() => { this._timer = null; if (this.isConnected) this._subscribe(); }, wait);
      })
      .finally(() => { this._subscribing = false; });
  }

  // Several wallboxes: on the Auto tab "ev" is the chosen one's, everywhere else the first one's.
  _boxView(msg) {
    if (!msg?.evs || this._tab !== "auto" || !this._wb) return msg;
    const e = msg.evs.find((x) => x.box === this._wb);
    return e ? { ...msg, ev: e } : msg;
  }

  // The wallbox a car's command is for: only from the Auto tab, and only a further one;
  // a tile of the start page names its car itself.
  _evWs(msg, ev) {
    const box = ev ? ev.box || null : this._tab === "auto" && this._data?.ev?.box ? this._data.ev.box : null;
    return this._hass.callWS(box ? { ...msg, box } : msg);
  }

  // Every car with its wallbox, the first one first; with one wallbox just that one.
  _cars() {
    return this._raw?.evs || (this._raw?.ev ? [this._raw.ev] : []);
  }

  // What one car drew in an hour of the timeline: further wallboxes by their id, the first one the rest of the sum.
  _carW(e, box) {
    const others = e.ev_boxes || {};
    if (box) return others[box] ?? null;
    return e.ev == null ? null : Math.max(0, e.ev - Object.values(others).reduce((a, w) => a + w, 0));
  }

  _boxName(e) {
    return e.box_name || e.charger_name || e.name;
  }

  _pickWb(id) {
    if (id === (this._data?.ev?.box || "")) return;
    this._wb = id;
    if (id) localStorage.setItem(WB_KEY, id); else localStorage.removeItem(WB_KEY);
    this._data = this._boxView(this._raw);
    this._evr = null; this._evrKey = null; // the charging history is the other car's
    this._update();
  }

  _renderWbSel() {
    const el = this.shadowRoot.getElementById("wbsel"), evs = this._raw?.evs;
    el.hidden = !evs;
    if (!evs) return;
    const cur = this._data?.ev?.box || "";
    this._put(el, evs.map((e) => `<button type="button" data-wb="${esc(e.box)}" aria-pressed="${e.box === cur}">${esc(e.box_name || e.charger_name || e.name)}</button>`).join(""));
  }

  // ---------- navigation ----------

  // seg: the address, when it is a detail's rather than the tab's own (/akku shows planning).
  _go(tab, seg = tab) {
    if (tab === this._tab && seg === this._seg) return;
    const prefix = this._route?.prefix, same = tab === this._tab;
    if (prefix) {
      // The sheet's own entry makes way for the new page.
      history[this._sheetHist ? "replaceState" : "pushState"](null, "", `${prefix}${seg ? `/${seg}` : ""}`);
      this._sheetHist = false;
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }
    this._dwSeg(seg);
    this._setTab(tab);
    if (same) this._update();
  }

  _setTab(tab) {
    const $ = (id) => this.shadowRoot.getElementById(id);
    if (tab === this._tab && this._tabShown) return;
    const was = this._tab;
    this._tab = tab;
    if (!$("ov")) return; // _render() shows it once the DOM exists
    this._tabShown = true;
    if (was === "einstellungen" && tab !== was && this._settings.dirty) { this._settings.leave(); if (this._settings.dirty) this._toast(t("set.kept"), true); }
    const prefix = this._route?.prefix || location.pathname.split("/").slice(0, 2).join("/");
    this.shadowRoot.querySelectorAll("a[data-tab]").forEach((a) => {
      a.href = `${prefix}${a.dataset.tab ? `/${a.dataset.tab}` : ""}`;
      if (!a.classList.contains("nl") && !a.classList.contains("tgear")) return;
      if (a.dataset.tab === tab) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    this._closeSheet(false);
    this._cvsClose(false);
    if (["evl", "log"].includes(this._xTab)) this._xTab = "plan";
    // The card may have picked the wallbox on the way here.
    if (tab === "auto") this._wb = localStorage.getItem(WB_KEY) || "";
    if (this._raw && (was === "auto" || tab === "auto")) {
      this._data = this._boxView(this._raw);
      if (this._raw.evs) { this._evr = null; this._evrKey = null; }
    }
    if (tab === "einstellungen") this._settings.load();
    else this._settings.leave();
    if (tab === "bilanz" && this._data?.loaded && this._balDue()) this._loadBalance();
    this._update();
    if (tab === "") requestAnimationFrame(() => (this._view === "ribbons" ? this._ribbons : this._map)?.draw());
  }

  // ---------- timeline data ----------

  async _loadHistory() {
    if (this._histLoading || !this._hass) return;
    this._histLoading = true;
    this._histAt = Date.now();
    if (!this._histTimer) this._histTimer = setInterval(() => { if (!document.hidden) this._loadHistory(); }, HISTORY_REFRESH_MS);
    try {
      const h = await this._hass.callWS({ type: "home_energy_center/history" });
      // Keep the selected hour across refreshes by its timestamp.
      const selT = this._idx != null ? this._hist?.hours[this._idx]?.t : null;
      // With a fixed price the curve is the exchange price: no cheapest time to plan around.
      if (h?.price_curve?.key === "spot") h.price_curve.cheap = null;
      this._hist = h.available ? h : null;
      const i = selT && this._hist ? this._hist.hours.findIndex((x) => x.t === selT) : -1;
      this._idx = i < 0 || i === this._hist?.now_index ? null : i;
    } catch (err) {
      this._hist = null;
      console.debug("Home Energy Center: history unavailable", err);
    } finally {
      this._histLoading = false;
    }
    this._update();
    if (this._tab === "einstellungen") this._settings.counted();
  }

  // Selected hour of the timeline, or null while showing live values.
  _hour() {
    const h = this._hist;
    if (!h || this._idx == null || this._idx === h.now_index) return null;
    return h.hours[this._idx] || null;
  }

  // Live payload, or the same shape filled with the selected hour.
  _viewData() {
    const d = this._data, e = this._hour();
    if (!e) return d;
    if (!e.snapshot) return { ...d, hour: e, snapshot: null };
    return {
      ...d, hour: e, snapshot: e.snapshot, stale: [], price: e.price,
      cost_rate: e.price == null ? null : (e.snapshot.grid_import / 1000) * e.price,
      sources: { pv: d.sources.pv.map((p, i) => ({ ...p, w: e.pv?.[i] ?? null })), battery: d.sources.battery && { ...d.sources.battery, soc: e.battery_soc }, balcony: d.sources.balcony && { ...d.sources.balcony, soc: e.bank_soc },
        ...Object.fromEntries(["balconies", "batteries"].filter((k) => d.sources[k]).map((k) => [k, d.sources[k].map((b) => ({ ...b, soc: b.store ? e.store_socs?.[b.store] ?? null : k === "balconies" ? e.bank_soc : e.battery_soc }))])) },
      consumers: d.consumers.map((c, i) => ({ ...c, w: e.consumers?.[i] ?? null })),
      ev: d.ev && { ...d.ev, w: e.ev, soc: e.ev_soc },
      // With several wallboxes each car with what it drew and its charge level then.
      evs: this._raw?.evs && this._raw.evs.map((ev) => ({ ...ev, w: this._carW(e, ev.box), soc: ev.box ? e.ev_socs?.[ev.box] ?? null : e.ev_soc, schedule: null })),
    };
  }

  _hourLabel(e) {
    return t("hourRange", { day: t(`day.${this._dayKey(e.day)}`), h: e.hour });
  }

  // act: a button in the message, {label, run}, e.g. to undo.
  _toast(text, bad = false, act = null) {
    this.shadowRoot.querySelector(".toast")?.remove();
    const el = document.createElement("div");
    el.className = bad ? "toast bad" : "toast";
    el.setAttribute("role", bad ? "alert" : "status");
    el.innerHTML = `${uiIcon(bad ? "warn" : "check", 18)}<span>${esc(text)}</span>${act ? `<button type="button" class="tact">${esc(act.label)}</button>` : ""}`;
    el.querySelector(".tact")?.addEventListener("click", () => { el.remove(); act.run(); });
    this.shadowRoot.appendChild(el);
    // The message goes above the save bar of the settings or the bar of "Anpassen", not over their buttons.
    const bar = this.shadowRoot.querySelector(".savebar,.hmfoot.on")?.getBoundingClientRect();
    if (bar?.height) el.style.bottom = `${Math.round(window.innerHeight - bar.top + 8)}px`;
    setTimeout(() => el.remove(), bad || act ? 7000 : 3500);
  }

  // Kiosk look (route /fluss or full screen): no tabs, no settings, no tip bar.
  _syncKiosk() {
    // :fullscreen also matches inside HA's nested shadow roots, where document.fullscreenElement
    // only names the outermost host.
    const fs = this.isConnected && this.matches(":fullscreen");
    this.classList.toggle("kiosk", !!(this._kioskRoute || fs));
    const b = this.shadowRoot.getElementById("fsbtn");
    if (b) {
      const label = t(fs ? "flow.fullExit" : "flow.full");
      b.innerHTML = uiIcon(fs ? "shrink" : "expand", 18);
      b.setAttribute("aria-label", label);
      b.title = label;
      b.setAttribute("aria-pressed", fs);
    }
  }

  async _toggleFull() {
    try {
      if (this.matches(":fullscreen")) await document.exitFullscreen();
      else { this._go(""); await this.requestFullscreen(); }
    } catch (err) {
      console.debug("Home Energy Center: full screen refused", err);
    }
  }

  // Hourly values of the day shown in the daily balance, as a CSV file. Separator and decimal mark
  // follow the locale (csvFormat), so spreadsheet apps open it without an import dialog.
  _csv() {
    const h = this._hist, d = this._data;
    if (!h || !d) return;
    const rows = h.hours.map((e, i) => ({ ...e, snapshot: e.snapshot || (i === h.now_index ? d.snapshot : null) }))
      .filter((e) => this._dayKey(e.day) === this._dayK);
    if (!rows.length) return;
    const { sep, decimal } = csvFormat();
    const num = (v) => (v == null ? "" : decimal(Math.round(v * 100) / 100));
    const q = (x) => (/[";,\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x);
    const timeZone = this._haTz();
    const more = storesOf(d).filter((x) => x.id); // further storages: a column for each one's level
    const head = ["time", "utc_offset", "kind", "house_w", "grid_import_w", "grid_export_w", "pv_w", "battery_charge_w", "battery_discharge_w", "rest_w", "battery_soc", ...(d.sources.balcony ? ["balcony_soc"] : []), "price_eur_kwh",
      ...more.map((x) => `${x.b.name} (%)`), ...d.sources.pv.map((p) => `${p.name} (W)`), ...d.consumers.map((c) => `${c.name} (W)`), ...(d.ev ? [`${d.ev.charger_name || d.ev.name} (W)`] : [])];
    const lines = rows.map((e) => {
      const s = e.snapshot || {};
      // Home Assistant's clock, with its offset: the autumn's two 2 o'clock hours stay apart.
      const at = new Date(e.t);
      const local = at.toLocaleString("sv-SE", { timeZone, hour12: false }).slice(0, 16);
      const offset = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "longOffset" }).formatToParts(at).find((x) => x.type === "timeZoneName").value.slice(3) || "+00:00";
      return [local, offset, e.kind, ...[s.house, s.grid_import, s.grid_export, s.pv_total, s.battery_charge, s.battery_discharge, s.rest, e.battery_soc, ...(d.sources.balcony ? [e.bank_soc] : []), e.price].map(num),
        ...more.map((x) => num(x.soc(e))), ...d.sources.pv.map((_, i) => num(e.pv?.[i])), ...d.consumers.map((_, i) => num(e.consumers?.[i])), ...(d.ev ? [num(e.ev)] : [])].join(sep);
    });
    const blob = new Blob(["\ufeff" + [head.map(q).join(sep), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `home-energy-center-${rows[0].day}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // Every charging session as a CSV file, for a company car's bill or the tax return. Times in
  // Home Assistant's zone; separator and decimal mark like the daily values.
  async _evCsv(rows = null, tag = "") {
    if (!rows) {
      try {
        rows = (await this._evWs({ type: "home_energy_center/sessions" })).sessions || [];
      } catch (err) {
        this._toast(t("evl.csvFail", { e: err?.message || err }), true);
        return;
      }
    }
    if (!rows.length) return;
    const { sep, decimal } = csvFormat(), timeZone = this._haTz();
    const num = (v, d = 2) => (v == null ? "" : decimal(+v.toFixed(d)));
    const q = (x) => (/[";,\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x);
    const when = (iso) => (iso ? new Date(iso).toLocaleString("sv-SE", { timeZone, hour12: false }).slice(0, 16) : "");
    const head = ["start", "end", "minutes", "kwh", "solar_kwh", "battery_kwh", "grid_kwh", "solar_share", "cost_eur", "ct_kwh",
      "kwh_without_price", "soc_from", "soc_to", "from_meter", "other_car", "way", "temp_c", "throttled"];
    const lines = rows.map((s) => [when(s.start), when(s.end), num(s.minutes, 0), num(s.kwh), num(s.pv_kwh), num(s.bat_kwh ?? 0), num(s.grid_kwh),
      num(s.pv_share, 3), num(s.cost_eur), num(s.ct_kwh, 1), num(s.noprice_kwh ?? 0), num(s.soc_from, 0), num(s.soc_to, 0), s.metered ? "1" : "0",
      s.other ? "1" : "0", s.mode || "", num(s.temp_c, 1), s.throttled ? "1" : "0"].join(sep));
    const blob = new Blob(["\ufeff" + [head.map(q).join(sep), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `home-energy-center-ladungen-${tag || when(new Date().toISOString()).slice(0, 10)}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // The language changed: build everything again in the new one.
  _rerender() {
    this._map?.destroy();
    this._map = null;
    this._ribbons?.destroy();
    this._ribbons = null;
    this._tabShown = false;
    this._sheetK = null;
    this._render();
    if (this._data) this._update();
  }

  _render() {
    // Listeners on the shadow root, host and window live as long as this build.
    this._ac?.abort();
    this._ac = new AbortController();
    for (const [target, type, fn] of this._globals || []) target.removeEventListener(type, fn);
    this._globals = [];
    this._barRo?.disconnect();
    this._barRo = null;
    const signal = this._ac.signal;
    this._ros?.forEach((r) => r.disconnect());
    this._ros = [];
    const admin = !!this._hass?.user?.is_admin;
    const link = ([k, n, ic]) => `<a class="nl" href="#" data-tab="${k}">${k === "auto" ? `<i class="ni">${uiIcon(ic, 16)}<i class="cardot" hidden></i></i>` : uiIcon(ic, 16)}<span>${t(n)}</span>${k === "auto" ? `<span class="sr carsay"></span>` : ""}</a>`;
    const links = TABS.map(link).join("");
    const wm = `<span class="wm">Home Energy <b>Center</b></span>`;
    this.setAttribute("layout", this._layout);
    this.shadowRoot.innerHTML = `<style>${STYLE}${AP_STYLE}${PALETTE_STYLE}</style>
      <header>
        <span id="menu"></span>
        <a class="brand" href="#" data-tab="" aria-label="Home Energy Center">${LOGO("ec-logo-bg")}${wm}</a>
        <nav class="links" aria-label="${t("nav.label")}">${links}</nav>
        <nav class="pgs" id="pgs" aria-label="${esc(t("pg.nav"))}" hidden></nav>
        <div class="hacts"><div class="ntc"><button type="button" class="nbtn" id="bell" aria-haspopup="true" aria-expanded="false" aria-controls="npanel">${uiIcon("bell", 19)}<span class="nbadge" id="nbadge" hidden></span></button><div class="npanel" id="npanel" hidden></div></div>
        <button type="button" class="nbtn" id="palbtn" aria-haspopup="dialog" aria-keyshortcuts="Control+K Meta+K" aria-label="${esc(t("pal.title"))}" title="${esc(t("pal.title"))} (${/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K"})">${uiIcon("search", 19)}</button>
        <a class="nbtn tgear" href="#" data-tab="einstellungen" aria-label="${esc(t("settings"))}" title="${esc(t("settings"))}">${uiIcon("gear", 19)}</a></div>
      </header>
      <main>
        <div id="msg"></div>
        <section id="hm" hidden></section>
        <section id="ov" hidden>
          <div id="banner"></div>
          <div class="card flow">
            <div class="chead fhead">
              <div class="ftitle"><small id="fwhen" hidden></small><h2 id="head"></h2><ul class="kpis" id="kpis"></ul></div>
              <button type="button" class="ib" id="fsbtn"${document.fullscreenEnabled ? "" : " hidden"}></button>
              ${info(`<div class="legend">${[["pv", "n.sun"], ["bkw", "n.bal"], ["bat", "n.batOut"], ["bat-in", "n.batIn"], ["grid", "n.gridIn"], ["ret", "n.feedIn"], ["use", "n.consumers"], ["ev", "n.car"]].map(([c, k]) => `<i style="--c:var(--${c})"${c === "bkw" ? " class=\"bkw\"" : ""}></i>${c === "bkw" ? `<span class="bkw">${esc(t(k))}</span>` : esc(t(k))}`).join("")}</div><p style="margin:10px 0 0">${esc(t("legend.hint"))}</p>`, t("legend.label"))}
            </div>
            <div id="map"></div>
            <div id="ribbons" hidden></div>
            <div id="who" hidden></div>
            <div class="tl" id="tl" hidden>
              <div class="tlrow">
                <button class="play" type="button" id="play" aria-label="${t("tl.play")}"><svg viewBox="0 0 24 24" aria-hidden="true"><path id="playic" d="${PLAY}"/></svg></button>
                <div class="strip" data-hv="tl"><svg id="tlsvg" aria-hidden="true"></svg><input type="range" id="tlr" min="0" max="71" step="1" aria-label="${t("tl.hour")}"></div>
              </div>
              <div class="tlo"><output id="tlo" for="tlr"></output><span id="tlinfo">${info('<span id="tlnote"></span>', t("tl.about"))}</span><button class="btn" type="button" id="tlnow" hidden>${t("tl.back")}</button><span class="cheap" id="tlcheap" hidden></span></div>
            </div>
          </div>
          <div class="grid2 nowx"><section class="card today" id="today" hidden></section><section class="card next" id="next" hidden></section></div>
        </section>
        <section id="pl" hidden><h2 class="sr">${t("tab.plan")}</h2><section class="ptips" id="tips" tabindex="-1" hidden></section><div class="stack"><section class="card ahead" id="ahead" hidden></section><section class="card apl" id="apl" hidden><div class="chead" id="aplhd"></div><ul class="devs" id="aplin" hidden></ul><div id="house" hidden></div></section><div class="pgrid"><section class="card" id="bat" hidden></section><section class="card" id="bal" hidden></section></div></div></section>
        <section id="au" hidden><h2 class="sr">${t("tab.car")}</h2><div class="stack"><div class="seg wbsel" role="group" id="wbsel" aria-label="${esc(t("wb.pick"))}" hidden></div><section class="card car x vb" id="car" hidden><div id="carx"></div><dialog class="cvs" id="cvs" aria-labelledby="cvst"></dialog><div class="carcols" id="carcols"><div class="sched" id="sched" hidden></div><div class="sched carset" id="carset" hidden></div></div></section><section class="card evlog" id="evlog" hidden></section>`
          + `<section class="card empty" id="noev" hidden><span class="cico" style="--c:var(--ev)">${tileIcon("car")}</span><h2>${esc(t("car.none.title"))}</h2><p>${esc(t("car.none.text"))}</p>${admin ? `<button type="button" class="btn primary" data-act="goto" data-tab="einstellungen">${uiIcon("gear", 18)}${esc(t("settings"))}</button>` : ""}</section></div></section>
        <section id="bi" hidden><h2 class="sr">${t("tab.balance")}</h2><div class="per" id="per"></div><div class="stack"><section class="card" id="day" hidden></section><section class="card" id="balance" hidden></section><div id="years" hidden></div><section class="card" id="tariff" hidden></section><div class="bvw" id="devices" hidden></div><div class="bvw" id="baseload" hidden></div><div class="bvw" id="plant" hidden></div><div class="bvw" id="review" hidden></div><div class="bvw" id="whatif" hidden></div><div class="bvw" id="prepay" hidden></div></div></section>
        <section id="se" hidden></section>
      </main>
      <nav class="bnav" aria-label="${t("nav.label")}">${links}</nav>
      ${DRAWER_HTML}
      <div id="sheetwrap"></div>
      <div class="hvg" id="hvg" aria-hidden="true" hidden><i></i></div><div class="hvt" id="hvt" aria-hidden="true" hidden></div>`;
    // ha-menu-button is provided by the HA frontend; it opens the sidebar on narrow screens.
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this.shadowRoot.getElementById("menu").replaceWith(menu);
    this._menu = menu;

    const $ = (id) => this.shadowRoot.getElementById(id);
    wirePopovers(this.shadowRoot, signal);
    this._wireHover();
    // How the Home Energy Center looks on this device: its own settings page.
    const look = Object.assign(document.createElement("section"), { className: "card look" });
    const scheme = this._scheme();
    look.innerHTML = `<div class="shead" style="--c:var(--accent)"><span class="sic">${uiIcon("palette", 18)}</span><h3 id="lookh">${esc(t("scheme.title"))}</h3></div>`
      // Each choice with its name on the left, as in the settings cards; one note for all three.
      + `<div class="lookb"><span class="ll" id="lookd">${esc(t("v2.design"))}<span class="s2h">${info(esc(t("v2.note")), t("set.help", { l: t("v2.design") }))}</span></span><div class="seg" role="group" aria-labelledby="lookd">${["v2", "classic"].map((k) => `<button type="button" data-design="${k}" aria-pressed="${(k === "v2") === this._v2}">${esc(t(`v2.d.${k}`))}</button>`).join("")}</div><p>${esc(t("v2.note"))}</p></div>`
      + `<div class="lookb"><span class="ll" id="lookl">${esc(t("layout.title"))}<span class="s2h">${info(esc(t("layout.note")), t("set.help", { l: t("layout.title") }))}</span></span><div class="seg" role="group" aria-labelledby="lookl">${["tabs", "tiles"].map((k) => `<button type="button" data-layout="${k}" aria-pressed="${k === this._layout}">${esc(t(`layout.${k}`))}</button>`).join("")}</div><p>${esc(t("layout.note"))}</p></div>`
      + `<div class="lookb lookview"><span class="ll" id="lookv">${esc(t("flow.title"))}</span><div class="seg" role="group" aria-labelledby="lookv">${["tiles", "ribbons", "list"].map((v) => `<button type="button" data-view="${v}" aria-pressed="${v === this._view}">${esc(t(`view.${v}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb"${matchMedia("(prefers-reduced-motion: reduce)").matches ? " hidden" : ""}><span class="ll" id="lookmo">${esc(t("view.motion"))}</span><div class="seg" role="group" aria-labelledby="lookmo">${[["on", !this._paused], ["off", this._paused]].map(([k, is]) => `<button type="button" data-motion="${k}" aria-pressed="${is}">${esc(t(`set.${k}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb lookcar"><span class="ll" id="lookf">${esc(t("fc.car"))}</span><div class="seg" role="group" aria-labelledby="lookf">${["chart", "strip"].map((v) => `<button type="button" data-fc="${v}" aria-pressed="${v === this._fcStyle}">${esc(t(`fc.${v}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb"><span class="ll" id="looktp">${esc(t("tlp.title"))}</span><div class="seg" role="group" aria-labelledby="looktp">${[["on", this._tlPrice], ["off", !this._tlPrice]].map(([k, is]) => `<button type="button" data-tlp="${k}" aria-pressed="${is}">${esc(t(`set.${k}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb lookcar"><span class="ll" id="lookcv">${esc(t("carv.title"))}</span><div class="seg" role="group" aria-labelledby="lookcv">${["full", "compact"].map((v) => `<button type="button" data-carv="${v}" aria-pressed="${(v === "compact") === this._carCompact}">${esc(t(`carv.${v}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb"><span class="ll" id="lookc">${esc(t("scheme.colors"))}</span><div class="seg" role="group" aria-labelledby="lookc">${SCHEMES.map((k) => `<button type="button" data-scheme="${k}" aria-pressed="${k === scheme}">${esc(t(`scheme.${k}`))}</button>`).join("")}</div></div>`
      + `<div class="lookb lookbg"><span class="ll" id="lookbg">${esc(t("bg.title"))}<span class="s2h">${info(esc(t("bg.note")), t("set.help", { l: t("bg.title") }))}</span></span><div class="seg" role="group" aria-labelledby="lookbg">${BACKDROPS.map((k) => `<button type="button" data-bg="${k}" aria-pressed="${k === backdrop()}">${esc(t(`bg.${k}`))}</button>`).join("")}</div><p>${esc(t("bg.note"))}</p></div>`
      + `<div class="lookb"><span class="ll" id="looks">${esc(t("look.title"))}<span class="s2h">${info(esc(t("look.note")), t("set.help", { l: t("look.title") }))}</span></span><div class="seg" role="group" aria-labelledby="looks">${LOOKS.map((k) => `<button type="button" data-look="${k}" aria-pressed="${k === this._look()}">${esc(t(`look.${k}`))}</button>`).join("")}</div><p>${esc(t("look.note"))}</p></div>`
      + `<div class="lookb"><span class="ll" id="lookm">${esc(t("scheme.mode"))}<span class="s2h">${info(esc(t("scheme.note")), t("set.help", { l: t("scheme.mode") }))}</span></span><div class="seg" role="group" aria-labelledby="lookm">${MODES_LOOK.map((k) => `<button type="button" data-mode-look="${k}" aria-pressed="${k === this._mode()}">${esc(t(`scheme.m.${k}`))}</button>`).join("")}</div><p>${esc(t("scheme.note"))}</p></div>`;
    look.addEventListener("click", (e) => {
      const press = (attr, on) => look.querySelectorAll(`[${attr}]`).forEach((x) => x.setAttribute("aria-pressed", x === on));
      const ly = e.target.closest("[data-layout]");
      if (ly) { this._setLayout(ly.dataset.layout); return; }
      const de = e.target.closest("[data-design]");
      if (de) { this._setDesign(de.dataset.design); return; }
      const v = e.target.closest("[data-view]");
      if (v) { this._setView(v.dataset.view); return; }
      const f = e.target.closest("[data-fc]");
      if (f) {
        this._fcStyle = f.dataset.fc;
        this._fcOpen = false;
        localStorage.setItem(FC_KEY, this._fcStyle);
        press("data-fc", f);
        this._update();
        return;
      }
      const tp = e.target.closest("[data-tlp]");
      if (tp) {
        this._tlPrice = tp.dataset.tlp === "on";
        localStorage.setItem(TLP_KEY, this._tlPrice ? "1" : "0");
        press("data-tlp", tp);
        if (this._data) this._renderTimeline();
        if (this._hist) this._renderAhead();
        return;
      }
      const cv = e.target.closest("[data-carv]");
      if (cv) {
        this._carCompact = cv.dataset.carv === "compact";
        localStorage.setItem(CARV_KEY, cv.dataset.carv);
        press("data-carv", cv);
        if (this._data) this._renderCar();
        return;
      }
      const mot = e.target.closest("[data-motion]");
      if (mot) {
        this._paused = mot.dataset.motion === "off";
        localStorage.setItem(PAUSE_KEY, this._paused ? "1" : "0");
        this._map?.setPaused(this._paused);
        this._ribbons?.setPaused(this._paused);
        press("data-motion", mot);
        return;
      }
      const m = e.target.closest("[data-mode-look]");
      if (m) {
        localStorage.setItem(MODE_KEY, m.dataset.modeLook);
        look.querySelectorAll("[data-mode-look]").forEach((x) => x.setAttribute("aria-pressed", x === m));
        this._applyDark();
        return;
      }
      const bg = e.target.closest("[data-bg]");
      if (bg) {
        localStorage.setItem(BACKDROP_KEY, bg.dataset.bg);
        press("data-bg", bg);
        applyBackdrop(this);
        return;
      }
      const l = e.target.closest("[data-look]");
      if (l) {
        localStorage.setItem(LOOK_KEY, l.dataset.look);
        look.querySelectorAll("[data-look]").forEach((x) => x.setAttribute("aria-pressed", x === l));
        this._applyLook();
        return;
      }
      const b = e.target.closest("[data-scheme]");
      if (!b) return;
      localStorage.setItem(SCHEME_KEY, b.dataset.scheme);
      look.querySelectorAll("[data-scheme]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      this._applyScheme();
    });
    this._settings?.away(); // a rebuild (another language) keeps unsaved changes
    arrangeLook(look, this._v2, t);
    this._settings = new (v2Settings(SettingsView))($("se"), {
      v2: () => this._v2, v2Archive: (a) => this._v2 && archiveCards(a),
      top: look, logo: LOGO("ec-logo-ab"),
      // The page in the address, the way to another one, and the panel's own address.
      page: () => segPage(this._seg || ""), go: (id) => this._go(SETTINGS_SEG, pageSeg(id)),
      base: () => this._route?.prefix || location.pathname.split("/").slice(0, 2).join("/"),
      now: () => clock(new Date()),
      lookSum: () => [t(`v2.d.${this._v2 ? "v2" : "classic"}`), t(`layout.${this._layout}`), t(`scheme.m.${this._mode()}`)].join(", "),
      hass: () => this._hass, icon, t, toast: (text, bad) => this._toast(text, bad), signal,
      global: (...x) => this._global(...x),
      // The automations there are, on or off (null: not set up), and their switches.
      // id: a further storage's, then only what is its own.
      autos: (id) => {
        const h = this._data?.house, bank = storesOf(this._data).find((x) => x.kind === "bal" && x.id === (id || ""))?.b.bank;
        return { battery: this._houseBat(id)?.on, bank: bank?.on, ...(id ? {} : { devices: h?.devices?.on, heat_pump: h?.heat_pump?.on }) };
      },
      setAuto: (k, on, id) => (k === "bank" ? this._bankWS({ on, take_over: true }, id) : this._houseWS({ [k]: on, ...(id ? { bat: id } : {}) })),
      // A group's symbol: what its name says, otherwise that of its first device.
      groupIcon: (name, first) => { const g = guessIcon(name); return g === "plug" ? first || g : g; },
      // Symbols for PV systems and devices: the guess without an own choice, and what can be picked.
      sym: (k, id) => (k === "pv_power" ? guessPv(this._hass?.states[id]?.attributes?.friendly_name, id) : guessIcon(this._hass?.states[id]?.attributes?.icon, this._hass?.states[id]?.attributes?.friendly_name, id)),
      symKeys: (k) => (k === "pv_power" ? ["sun", "panel", "roof", "balcony", "carport", "garage", "wind", "house", "bat", "plug"]
        : ["heatpump", "water", "heat", "fan", "sauna", "washer", "dryer", "dish", "fridge", "cook", "coffee", "server", "wifi", "pc", "tv", "light", "pool",
          "tools", "garage", "car", "bike", "bat", "house", "plug"]),
      // The timeline holds positional arrays per PV/consumer: drop it until it is reloaded.
      energy: (id) => this._hist?.consumer_energy?.[id], kwh: (v, digits) => this._kwh(v, digits),
      onSaved: () => { this._histAt = 0; this._fineAt = 0; this._fine = null; this._balAt = 0; this._hist = null; this._idx = null; this._bal = null; this._balPer = {}; this._tarAt = 0; this._tar = null; this._tarSur = null; this._devAt = 0; this._dev = null; this._plantAt = 0; this._plant = null; this._cc = {}; this._revs = {}; this._ww = null; this._ppAt = 0; this._pp = null; this._ppSaves = (this._ppSaves || 0) + 1; },
      // The prepayment check: what stands in its row (null: no row), and its window.
      prepay: {
        words: () => { if (this._pp && !this._pp.available) return null; if (this._data?.loaded && this._ppDue()) setTimeout(() => this._loadPrepay()); return this._ppWords(); },
        open: () => this._editPrepay(),
      },
    });
    // Links carry real addresses (open in a new tab works); a plain click stays in the panel.
    for (const el of this.shadowRoot.querySelectorAll("header,.bnav")) {
      el.addEventListener("click", (e) => {
        const a = e.target.closest("a[data-tab]");
        if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
        e.preventDefault();
        this._go(a.dataset.tab);
      });
    }
    this._pgWire(signal);
    $("bell").addEventListener("click", () => this._notices(!this._nOpen));
    $("palbtn").addEventListener("click", () => this._search());
    // Ctrl/⌘ K from anywhere while the panel shows; kept from Home Assistant's own quick bar.
    this._global(document, "keydown", (e) => {
      if (e.key?.toLowerCase() !== "k" || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || !this.getClientRects().length) return;
      if (this.classList.contains("kiosk") || this.shadowRoot.querySelector("dialog[open]:not(.pal)")) return;
      e.preventDefault();
      e.stopPropagation();
      const open = this.shadowRoot.querySelector("dialog.pal");
      if (open) { open.close(); open.remove(); } else this._search();
    });
    $("npanel").addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); this._notices(false); $("bell").focus(); } });
    this.shadowRoot.addEventListener("click", (e) => { if (this._nOpen && !e.composedPath().some((n) => n.id === "npanel" || n.id === "bell")) this._notices(false); }, { signal });
    // Menu links move to the bottom bar once the top one gets too narrow for them.
    const ro = (fn, el) => { const r = new ResizeObserver(fn); r.observe(el); this._ros.push(r); };
    ro(() => { const c = this.clientWidth < 880; this.toggleAttribute("compact", c); this._pgPlace(); if (c) this._navInset(); }, this);
    // The strip is drawn in pixels, so it follows the panel width.
    ro(() => { if (this._hist && this._data?.snapshot) this._renderTimeline(); }, this.shadowRoot.querySelector(".strip"));
    // The lane labels under "Today and tomorrow" sort themselves out again at another width.
    ro(() => { planResize(this); this._untangle($("ahead")); }, $("ahead"));
    $("tlr").addEventListener("input", (e) => { this._stopPlay(); this._select(+e.target.value); });
    $("tlnow").addEventListener("click", () => { this._stopPlay(); this._select(null); });
    $("play").addEventListener("click", () => (this._playTimer ? this._stopPlay() : this._startPlay()));
    this._wireCar($("car"));
    this._wireSched($("car"));
    this._wireEvLog($("evlog"));
    this._wireLog($("evlog"));
    this._wireLimits($("bat"));
    this._wireLimits($("bal"));
    for (const id of ["bat", "bal"]) ro(() => this._fitLine($(id)), $(id));
    this.shadowRoot.addEventListener("click", (e) => { if (this._cal && !e.composedPath().some((n) => n.classList?.contains("step"))) { this._cal = null; this._renderPeriod(); } }, { signal: this._ac.signal });
    this.shadowRoot.addEventListener("keydown", (e) => { if (e.key === "Escape" && this._cal) { e.stopPropagation(); this._cal = null; this._renderPeriod(); this.shadowRoot.querySelector(".dpick")?.focus(); } });
    this.shadowRoot.addEventListener("keydown", (e) => {
      if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && this._sheetK && !this._covers.matches && !e.composedPath().some((n) => n.nodeType === 1 && /^(INPUT|SELECT|TEXTAREA)$/.test(n.tagName) || n.nodeType === 1 && n.hasAttribute?.("data-x"))) {
        if (this._stepSheet(e.key === "ArrowLeft" ? -1 : 1)) e.preventDefault();
        return;
      }
      // An open explanation takes Esc for itself (the browser closes it).
      if (e.key !== "Escape" || this.shadowRoot.querySelector(".pop:popover-open")) return;
      if (this._nOpen) { this._notices(false); $("bell").focus(); } else if (this._sheetK) this._closeSheet(); else if (this._dwKey()) this._dwClose();
    }, { signal });
    // A click anywhere outside the detail sheet closes it. Tiles and ribbons (data-k) switch the sheet
    // themselves, and the info popovers belong to the page, so those clicks are left alone.
    this._global(document, "click", (e) => {
      if (!this._sheetK) return;
      const inside = e.composedPath().some((n) => n.nodeType === 1 && (n.classList.contains("sheet") || n.classList.contains("pal") || n.hasAttribute("data-k") || n.hasAttribute("popover") || n.hasAttribute("popovertarget")));
      // A link leaves the page anyway; any other click outside takes the sheet's history entry away again.
      if (!inside) this._closeSheet(false, !e.composedPath().some((n) => n.tagName === "A"));
    });
    this._swipeSheet(signal);
    this._dwSwipe(signal);
    this._global(window, "popstate", () => {
      if (this._cvsHist && !history.state?.ecCvs) { this._cvsHist = false; this._cvsClose(false); }
      // Back from a dialog on top of the sheet leaves the sheet open.
      if (!this._sheetHist || history.state?.ecSheet) return;
      this._sheetHist = false;
      if (this._ntcHist) { this._ntcHist = false; this._notices(false); return; }
      this._closeSheet(true, false);
    });
    $("fsbtn").addEventListener("click", () => this._toggleFull());
    // On a phone the timeline's info button also explains the colours (V2), instead of a second button above it.
    const colours = this.shadowRoot.querySelector(".fhead .legend").cloneNode(true);
    colours.classList.add("intl");
    $("tlnote").after(colours);
    this._global(document, "fullscreenchange", () => { this._syncKiosk(); requestAnimationFrame(() => { this._map?.draw(); this._ribbons?.draw(); }); });
    this._syncKiosk();
    // Delegated actions inside cards and the sheet.
    this.shadowRoot.addEventListener("click", (e) => {
      const wb = e.target.closest("#wbsel [data-wb]");
      if (wb) { this._pickWb(wb.dataset.wb); return; }
      if (pickReview(this, e.target)) return;
      const b = e.target.closest("[data-act]");
      if (!b || b.closest(".set")) return;
      const a = b.dataset.act;
      if (a === "bview" && b.dataset.k === "review") this._revYear = Number(b.dataset.y) || null;
      if (a === "close") this._closeSheet();
      else if (a === "more-info") this._moreInfo(b.dataset.id);
      else if (a === "layout") this._setLayout(b.dataset.k);
      else if (a === "goto" && !this._dwFor(b.dataset)) {
        if (b.dataset.tab === this._tab) this._closeSheet();
        this._go(b.dataset.tab);
        if (b.dataset.wb != null) this._pickWb(b.dataset.wb);
        const to = b.dataset.to && this.shadowRoot.getElementById(b.dataset.to);
        if (b.dataset.to === "tips") { this._tipsOpen = true; to?.querySelector("details.tmore")?.setAttribute("open", ""); }
        if (to) requestAnimationFrame(() => { to.scrollIntoView({ block: "start" }); to.focus({ preventScroll: true }); });
      }
      else if (a === "nav") { if (this._stepSheet(Number(b.dataset.d))) this.shadowRoot.querySelector(`.sheet .snav[data-d="${b.dataset.d}"]`)?.focus({ preventScroll: true }); }
      else if (a === "ahead") this._openSheet(b.dataset.k);
      else if (a === "ahswap") { this._sheetK = b.dataset.k; this._renderSheet(); this.shadowRoot.querySelector(`.sheet [data-act=ahswap][data-k="${b.dataset.k}"]`)?.focus({ preventScroll: true }); }
      else if (a === "lcrange") { this._lcRange = b.dataset.k; this._renderSheet(); }
      else if (a === "lcset") { this._closeSheet(false); this._go(SETTINGS_SEG, pageSeg("forecast")); }
      // In the tile view a link to planning, car or balance opens that detail instead of the tab.
      else if (a === "dw" || a === "goto") {
        if (a === "goto" && b.dataset.tab === this._tab) this._closeSheet();
        this._dwOpen(a === "dw" ? b.dataset.k : this._dwFor(b.dataset), b);
        if (b.dataset.wb != null) this._pickWb(b.dataset.wb);
        const to = b.dataset.to && this.shadowRoot.getElementById(b.dataset.to);
        if (b.dataset.to === "tips") { this._tipsOpen = true; to?.querySelector("details.tmore")?.setAttribute("open", ""); }
        // On a phone the charges are a page within the car's page.
        if (to) requestAnimationFrame(() => (to.id === "evlog" && this._v2 && !carWide(this) ? this._carPage("evl") : to.scrollIntoView({ block: "start" })));
      }
      else if (a === "dw-close") this._dwClose();
      else if (a === "hm-car" || a === "hm-mode") this._hmCarAct(a, b.dataset.k, b.dataset.wb);
      else if (a === "dw-set") { e.preventDefault(); this._go(SETTINGS_SEG, pageSeg(b.dataset.k)); }
      else if (a === "nclose") { this._notices(false); $("bell").focus(); }
      else if (a === "nopen") {
        this._notices(false, true); // the window that opens takes over the entry in the history
        const tab = b.dataset.k.startsWith("tab:") && b.dataset.k.slice(4);
        const page = { prepay: "abschlag", baseload: "dauerverbrauch" }[b.dataset.k];
        if (page) { if (this._sheetK) this._closeSheet(); this._go("bilanz", page); }
        else if (!tab) this._openSheet(b.dataset.k);
        else {
          if (this._sheetK) this._closeSheet();
          this._go(tab);
        }
      }
      else if (a === "sheetback") { this._sheetK = this._sheetTrail.pop(); this._renderSheet(); this.shadowRoot.querySelector(".sheet .sbd").scrollTop = 0; this.shadowRoot.querySelector(`.sheet [data-act=${this._sheetTrail.length ? "sheetback" : "close"}]`)?.focus({ preventScroll: true }); }
      else if (a === "station") { if (b.closest(".sheet") && this._sheetK) (this._sheetTrail ??= []).push(this._sheetK); this._sheetK = b.dataset.k; this._renderSheet(); this.shadowRoot.querySelector(".sheet .sbd").scrollTop = 0; this.shadowRoot.querySelector(".sheet [data-act=close]")?.focus({ preventScroll: true }); }
      else if (a === "editgroup") { this._go(SETTINGS_SEG, pageSeg("loads")); this._settings.openGroup(b.dataset.g); }
      else if (a === "notices") { e.stopPropagation(); this._notices(true); }
      else if (a === "bview" && this._dwKey()) this._dwOpen(b.dataset.k === "balance" ? "bilanz" : b.dataset.k);
      else if (a === "bview" && this._v2) this._openView(b.dataset.k);
      else if (a === "bview") { this._bview = b.dataset.k; this._renderPeriod(); this.shadowRoot.getElementById("bi").scrollIntoView({ block: "start" }); }
      else if (a === "lt-blueprint") this._lightBlueprint(b);
      else if (a === "dc-fine") this._deviceFine(b.dataset.k, b.dataset.on === "1");
      else if (a === "plant-fine") this._plantSay(b.dataset.k, "fine", b.dataset.on === "1");
      else if (a === "plant-new") this._plantSay(b.dataset.k, "restart", true);
      else if (a === "plant-take") this._plantTake(b.dataset.k, Number(b.dataset.v));
      else if (a === "plant-retry") this._loadPlant();
      else if (a === "cc-retry") this._loadCarCheck(this._data?.ev?.box || "", true);
      else if (a === "cc-fine") this._carCheckSay(b.dataset.k, b.dataset.box, b.dataset.on === "1");
      else if (a === "rv-retry") this._loadReview();
      else if (a === "ww-retry") this._loadWhatif();
      else if (a === "ww-pick") pickWhatif(this, b.dataset.w, Number(b.dataset.i));
      else if (a === "rv-m") { this._revM = b.dataset.k; this._showReview(); }
      else if (a === "rv-year") { this._revYear = Number(b.dataset.y); this._revD = null; this._renderPeriod(); const at = (d) => this.shadowRoot.querySelector(`#per [data-act=rv-year][data-d="${d}"]:not(:disabled)`); (at(b.dataset.d) || at(-b.dataset.d))?.focus(); }
      else if (a === "rv-pick") { this._revD = b.dataset.day; this._revM = b.dataset.k; this._showReview(); const g = this.shadowRoot.querySelector("#review .rvg"); g?.focus({ preventScroll: true }); g?.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" }); }
      else if (a === "rv-day") {
        this._per = "day"; this._cal = null;
        this._off = Math.max(0, Math.round((Date.parse(this._haNow().date) - Date.parse(b.dataset.day)) / 864e5));
        if (this._dwKey()) this._dwOpen("bilanz"); else { this._bview = "balance"; this._go("bilanz"); }
        this._renderPeriod();
        this.shadowRoot.getElementById("bi").scrollIntoView({ block: "start" });
        this.shadowRoot.querySelector(".dpick")?.focus({ preventScroll: true });
      }
      else if (a === "aw-form") this._editAway();
      else if (a === "aw-end" || a === "aw-fine") this._setAway({ do: a.slice(3) }, b);
      else if (a === "pp-edit") this._editPrepay();
      else if (a === "pp-retry") this._loadPrepay();
      else if (a === "dc-retry") this._loadDevices();
      else if (a === "base") baseAct(this, b);
      else if (a === "base-retry") this._loadBase();
      else if (a === "tar-tile") { this._tarOpen = this._tarOpen === b.dataset.k ? null : b.dataset.k; this._renderTariff(); this.shadowRoot.querySelector(`#tariff [data-k="${this._tarOpen || b.dataset.k}"]`)?.focus({ preventScroll: true }); }
      else if (a === "tar-month") { this._tarMonth = this._tarMonth === b.dataset.k && !this._v2 ? null : b.dataset.k; this._renderTariff(); this.shadowRoot.querySelector(`#tariff [data-act="tar-month"][data-k="${b.dataset.k}"]`)?.focus({ preventScroll: true }); }
      else if (a === "per") { this._per = b.dataset.k; this._off = 0; this._cal = null; this._renderPeriod(); }
      else if (a === "year") { this._per = "year"; this._off = Math.max(0, Number(this._bal.year_label) - Number(b.dataset.y)); this._renderPeriod(); this.shadowRoot.getElementById("bi").scrollIntoView({ block: "start" }); this.shadowRoot.querySelector('#per [data-k="year"]')?.focus({ preventScroll: true }); }
      else if (a === "mxp") { this._yrPick = b.dataset.k; this._renderYears(); }
      else if (a === "mx") { this._mx = b.dataset.k; this._renderYears(); }
      else if (a === "tar-reset") { this._tarSur = null; this._renderTariff(); this.shadowRoot.getElementById("tarsur")?.focus({ preventScroll: true }); }
      else if (a === "tar-retry") { this._tarAt = 0; this._loadTariff(); }
      else if (a === "years-refresh") { this._years = null; this._yearsRefresh = true; this._balPer = {}; this._renderPeriod(); }
      else if (a === "years-retry") { this._years = null; this._yearsRetry = true; this._renderPeriod(); }
      else if (a === "step") { this._off = Math.max(0, this._off - Number(b.dataset.d)); this._cal = null; this._renderPeriod(); }
      else if (a === "cal") { const at = this._per === "day" ? this._haNow(-this._off).date : this._balPart()?.label || this._haNow().date; this._cal = this._cal ? null : { ym: at.slice(0, 7), y: Number(at.slice(0, 4)) }; this._renderPeriod(); this.shadowRoot.querySelector(".cal [aria-pressed=true], .cal .now")?.focus(); }
      else if (a === "calnav" && this._per !== "day") { this._cal.y += Number(b.dataset.d); this._renderPeriod(); this.shadowRoot.querySelector(`.cal [data-act=calnav][data-d="${b.dataset.d}"]`)?.focus(); }
      else if (a === "calpick") { const now = this._haNow().date, [y, m] = b.dataset.k.split("-").map(Number); this._off = Math.max(0, this._per === "year" ? Number(now.slice(0, 4)) - y : (Number(now.slice(0, 4)) * 12 + Number(now.slice(5, 7))) - (y * 12 + m)); this._cal = null; this._renderPeriod(); this.shadowRoot.querySelector(".dpick")?.focus(); }
      else if (a === "calnav") { const [y, m] = this._cal.ym.split("-").map(Number), at = new Date(Date.UTC(y, m - 1 + Number(b.dataset.d), 1)); this._cal.ym = at.toISOString().slice(0, 7); this._renderPeriod(); this.shadowRoot.querySelector(`.cal [data-act=calnav][data-d="${b.dataset.d}"]`)?.focus(); }
      else if (a === "calday") { this._off = Math.max(0, Math.round((Date.parse(this._haNow().date) - Date.parse(b.dataset.day)) / 864e5)); this._cal = null; this._renderPeriod(); this.shadowRoot.querySelector(".dpick")?.focus(); }
      else if (a === "scrubnow") scrubNow(this, b);
      else if (a === "csv") this._csv();
      else if (a === "bal-retry") { if (this._bal) { this._balPer = {}; this._renderPeriod(); } else { this._balAt = 0; this._loadBalance(); } }
      else if (a === "dryoff") this._evWs({ type: "home_energy_center/ev_schedule", dry_run: false }).catch((err) => this._toast(t("car.failed", { e: err?.message || err }), true));
      else if (a === "takeover") this._evWs({ type: "home_energy_center/ev_schedule", take_over: true }).catch((err) => this._toast(t("car.failed", { e: err?.message || err }), true));
      else if (a === "ap-more") { this._apMore = this._apMore === b.dataset.id ? null : b.dataset.id; this._renderAppliances(); }
      else if (a.startsWith("ap-")) { this._apMore = null; this._apAct(a, b.dataset.id); }
      else if (a === "house-battery" || a === "house-devices" || a === "house-heat_pump") this._houseWS({ [a.slice(6)]: b.dataset.on === "1", ...(b.dataset.store ? { bat: b.dataset.store } : {}) });
      else if (a === "bank-day") this._bankWS({ day: b.getAttribute("aria-checked") !== "true" }, b.dataset.store);
      else if (a === "bank-on" || a === "bank-off" || a === "bank-take") this._bankWS(a === "bank-take" ? { take_over: true } : { on: a === "bank-on", take_over: true }, b.dataset.store);
    }, { signal });
    // The calculator of the tariff tab: the figures follow the slider without drawing the card again.
    this.shadowRoot.addEventListener("input", (e) => {
      if (e.target.dataset?.scrub) { scrubSheet(this, e.target); return; } // the point on a window's curve
      if (e.target.dataset?.dcm) { pickMonth(this, e.target.closest(".dcp"), Number(e.target.value)); return; } // the month in the device check
      if (e.target.dataset?.ccm) { pickCar(this, e.target.closest(".ccp"), Number(e.target.value)); return; } // and in the car check
      if (e.target.dataset?.pcm) { pickPlant(this, e.target.closest(".pcp"), Number(e.target.value)); return; } // the month in the plant check
      if (inputBase(this, e.target)) return; // the name of what was found
      if (inputWhatif(this, e.target)) return; // an offer, a rate or the month in "what if"
      if (e.target.dataset?.ppm) { pickPrepay(this, e.target.closest(".ppc"), Number(e.target.value)); return; } // the month in the prepayment check
      if (e.target.dataset?.why) { pickWhy(this, e.target.closest(".whyp"), Number(e.target.value)); return; } // the hour in a day's costs
      if (e.target.dataset?.lt) { pickHour(this, e.target.closest(".ltb"), Number(e.target.value)); return; } // the hour in the energy light
      if (e.target.dataset?.act !== "tar-sur" || !this._tar) return;
      if (this._v2) { this._tarSur = Number(e.target.value); this._renderTariff(); return; } // there everything follows
      const s = Number(e.target.value), w = calcWords(this._tar, s, (v) => this._money(v)), $ = (id) => this.shadowRoot.getElementById(id);
      this._tarSur = s;
      $("tarsurv").textContent = `${s.toLocaleString(this._lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ct`;
      e.target.setAttribute("aria-valuetext", `${$("tarsurv").textContent}: ${w.text}, ${w.words}`);
      $("tarres").textContent = w.text; $("tarres").className = w.cls; $("tarresw").textContent = w.words;
    }, { signal });
    this.shadowRoot.addEventListener("keydown", (e) => { keyReview(this, e); keyWhatif(this, e); }, { signal });
    this.shadowRoot.addEventListener("pointermove", (e) => { hoverMonth(this, e); hoverPlant(this, e); hoverCar(this, e); hoverReview(this, e); hoverWhatif(this, e); hoverPrepay(this, e); hoverHour(this, e); hoverWhy(this, e); }, { signal });
    this.shadowRoot.addEventListener("change", (e) => {
      const s = e.target.closest?.("select[data-bank-fb]");
      if (s) this._bankWS({ fallback: s.value || null }, s.dataset.store);
    }, { signal });
    this._applyScheme();
    this._applyLook();
    this._setTab(this._tab);
  }

  // Light or dark: this device's choice, or Home Assistant's on "auto".
  _mode() {
    const v = localStorage.getItem(MODE_KEY);
    return MODES_LOOK.includes(v) ? v : "auto";
  }

  _applyDark() {
    const m = this._mode();
    this.toggleAttribute("dark", m === "auto" ? !!this._hass?.themes?.darkMode : m === "dark");
    // With the scheme "Home Assistant" the panel takes the colours of the active HA theme, but only while it
    // follows HA's light or dark: the theme's variables are those of HA's mode, not of a mode forced here.
    this.toggleAttribute("hamode", m === "auto");
  }

  _scheme() {
    const v = localStorage.getItem(SCHEME_KEY);
    return SCHEMES.includes(v) ? v : "zeitarchiv";
  }

  _look() {
    const v = localStorage.getItem(LOOK_KEY);
    return LOOKS.includes(v) ? v : "soft";
  }

  _applyLook() {
    if (this._look() === "flat") this.setAttribute("look", "flat");
    else this.removeAttribute("look");
  }

  _applyScheme() {
    const v = this._scheme();
    if (v === "zeitarchiv") this.removeAttribute("scheme");
    else this.setAttribute("scheme", v);
  }

  // keep: closed because a window or page opens, which takes the history entry along.
  _notices(open, keep = false) {
    const p = this.shadowRoot.getElementById("npanel");
    if (!p) return;
    // On a phone they cover the page like a window (V2): going back closes them.
    if (open && this._v2 && !this._nOpen && !this._sheetHist && this._covers.matches) {
      history.pushState({ ...history.state, ecSheet: true }, "");
      this._sheetHist = this._ntcHist = true;
    } else if (!open && this._ntcHist) {
      this._ntcHist = false;
      if (!keep) {
        this._sheetHist = false;
        if (history.state?.ecSheet) history.back();
      }
    }
    this._nOpen = open;
    p.hidden = !open;
    this.shadowRoot.getElementById("bell").setAttribute("aria-expanded", open);
    if (open) {
      // What was new when the panel opened stays marked while it is open; the badge clears.
      this._seenBefore = this._seen();
      localStorage.setItem(SEEN_KEY, JSON.stringify({ at: new Date().toISOString(), an: this._anoms().map((x) => this._anomKey(x)) }));
      this._renderNotices();
      this._renderBell();
      requestAnimationFrame(() => (p.querySelector("button,[tabindex]") || p).focus({ preventScroll: true }));
    }
  }

  // Replace a card's content only when it changed: keeps open popovers, focus and clicks intact.
  _put(el, html) {
    if (el._html === html) return false;
    if (el._html == null) el.innerHTML = html;
    else morph(el, html);
    el._html = html;
    return true;
  }

  // ---------- model for the map ----------

  // The hours of one value for the sparklines; the current hour comes from the live data. V2: the 12 hours
  // before and after now, or around an hour of the timeline further away (roll). Else today's hours.
  _series(get, range = {}) {
    const h = this._hist, d = this._data;
    if (!h || !d?.snapshot) return null;
    const today = this._days().today, idx = [];
    h.hours.forEach((e, i) => { if (e.day === today) idx.push(i); });
    if (idx.length < 2) return null;
    const day = idx.filter((i) => i <= h.now_index), roll = !!this._v2 && h.now_index != null;
    if (roll) {
      const at = this._idx ?? h.now_index, mid = at > h.now_index - 12 && at <= h.now_index + 12 ? h.now_index : at;
      const from = Math.max(0, Math.min(mid - 12, h.hours.length - 25));
      idx.splice(0, idx.length, ...h.hours.slice(from, from + 25).map((_, i) => from + i));
    }
    const live = {
      snapshot: d.snapshot, pv: d.sources.pv.map((p) => p.w), consumers: d.consumers.map((c) => c.w),
      ev: d.ev?.w ?? null, battery_soc: d.sources.battery?.soc ?? null, bank_soc: d.sources.balcony?.soc ?? null,
      store_socs: Object.fromEntries(storesOf(d).filter((x) => x.id).map((x) => [x.id, x.b.soc])),
    };
    // Several wallboxes: the hours count all cars in ev; live the server gives the further ones as ev_boxes (the rest is without them).
    const boxes = this._raw?.snapshot?.ev_boxes;
    if (boxes) {
      live.ev_boxes = boxes;
      live.ev = (this._raw.ev?.w || 0) + Object.values(boxes).reduce((a, w) => a + (w || 0), 0);
    }
    const val = (i) => { const e = i === h.now_index ? live : h.hours[i]; return e.snapshot || i === h.now_index ? get(e) ?? null : null; };
    const v = idx.map(val), now = idx.indexOf(h.now_index), ahead = idx.findIndex((i) => h.hours[i].kind === "forecast");
    const fc = roll && ahead > 0 && now >= 0 ? now : ahead; // rolling: the dashed part begins at "now", in the middle
    const sel = idx.indexOf(this._idx ?? h.now_index);
    return { v, fc: fc < 0 ? null : fc, sel: sel < 0 ? null : sel, now, first: h.hours[idx[0]].hour, get, start: h.hours[idx[0]].t,
      roll, at: idx.map((i) => h.hours[i]), today: day.map(val), ...range }; // today: up to now, for the day's figures
  }

  // The five-minute values of today and the last hours, read only while a sheet shows a curve.
  async _loadFine() {
    if (this._fineBusy || !this._hass || Date.now() - (this._fineAt || 0) < 240000) return;
    this._fineBusy = true;
    this._fineAt = Date.now();
    try {
      this._fine = (await this._hass.callWS({ type: "home_energy_center/today_fine" })).slots;
    } catch (err) {
      this._fine = null;
      console.debug("Home Energy Center: five-minute values unavailable", err);
    } finally {
      this._fineBusy = false;
    }
    if (this._sheetK) this._renderSheet();
  }

  // An hourly series in five-minute steps: measured up to now, then the forecast hours joined as before.
  // Null without such values, then the hourly one is drawn. Figures and tile curves stay hourly.
  _fineSeries(sr) {
    if (!sr.get || !this._fine?.length || sr.now < 0) return null;
    const start = Date.parse(sr.start), n = sr.v.length * 12, v = Array(n).fill(null);
    const now = Math.min(n - 1, Math.max(0, Math.floor((Date.now() - start) / 300000)));
    let found = false;
    for (const slot of this._fine) {
      const i = Math.round((Date.parse(slot.t) - start) / 300000);
      if (i < 0 || i >= now) continue;
      v[i] = sr.get({ ...slot, fine: true }) ?? null;
      found ||= v[i] != null;
    }
    if (!found) return null;
    v[now] = sr.v[sr.now];
    let at = now;
    for (let k = sr.now + 1; k < sr.v.length; k++) {
      const to = k * 12, y = sr.v[k];
      if (y == null || to <= at) continue;
      const from = v[at] ?? y;
      for (let i = at + 1; i <= to; i++) v[i] = from + (y - from) * (i - at) / (to - at);
      at = to;
    }
    if (at > now) v.fill(v[at], at + 1); // the last hour lasts to midnight
    const sel = sr.sel == null ? null : sr.sel === sr.now ? now : sr.sel * 12;
    // Rolling: cut to 12 hours on each side, so "now" is exactly in the middle and not at its full hour.
    const roll = sr.roll && sr.now === 12 && n === 300, off = roll ? Math.max(0, Math.min(11, now - 144)) : 0;
    return { ...sr, v: roll ? v.slice(off, off + 289) : v, fc: sr.fc == null ? null : now - off, sel: sel == null ? null : Math.max(0, sel - off), now: now - off, hourly: sr.v, off, startMs: start + off * 300000 };
  }

  // merge: the tiles show a balcony plant and its storage as one tile (the ribbons keep both apart).
  _stations(vertical, merge = false) {
    const d = this._shown, fmt = (w) => this._fmt(w);
    let s = d.snapshot;
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    // Without a grid meter the grid share is only estimated: grey lines, no trains.
    const gridNa = s.estimated || s.grid_import == null;
    const pvKeys = d.sources.pv.map((_, i) => `pv${i}`);
    const share = (part, total) => (total > 0 ? part / total : 0);
    const sources = [];
    const stores = storesOf(d);
    // The balcony modules sit behind their storage: only its AC exchange with the house is a line.
    // ac > 0: it gives to the house, ac < 0: it takes from the house.
    const behind = new Map(); // by the index of the modules
    if (merge) for (const x of stores) {
      const i = x.kind === "bal" ? d.sources.pv.findIndex((p) => p.own && (p.store || "") === x.id) : -1;
      if (i < 0) continue;
      const modW = Math.max(0, d.sources.pv[i].w ?? 0), flow = x.discharge - x.charge + modW, ac = Math.abs(flow) < 1 ? 0 : flow;
      behind.set(i, { k: x.k, dc: x.dc, modW, ac, modOut: Math.max(0, Math.min(modW, ac)) }); // modOut: module power that goes on into the house
    }
    const roofKeys = pvKeys.filter((_, i) => !behind.has(i));
    const pvTags = [...roofKeys, ...[...behind.values()].filter((x) => x.modOut > 0).map((x) => x.k)];
    const batTags = [...stores.filter((x) => x.kind === "bat"), ...stores.filter((x) => x.kind === "bal")].map((x) => x.k);

    d.sources.pv.forEach((p, i) => {
      const w = p.w ?? 0, series = this._series((e) => e.pv?.[i]);
      const peak = series ? Math.max(0, ...series.today.filter((x) => x != null)) : 0;
      // Behind a storage the modules feed that, not the house directly. Without an own name the plant is called what it is.
      const label = this._pvLabel(p), own = behind.get(i);
      if (own) {
        // Forecast hours carry no value for the modules: a dash, not "unavailable".
        own.bank = { id: p.id, label: t("bank.mods"), title: t("bank.modsTitle"), w: own.modW, na: p.w == null, fc: d.hour?.kind === "forecast", peak, series, icon: ICONS[p.sym] ? p.sym : guessPv(p.name, p.id), ac: own.ac };
        return;
      }
      sources.push({ k: pvKeys[i], id: p.id, label, sub: peak > 0 ? t("st.peak", { v: fmt(peak) }) : t("n.sun"), state: w > 0 ? "on" : "idle", pill: t(w > 0 ? "pill.on" : "pill.idle"), value: w, na: p.w == null, c: "pv", icon: ICONS[p.sym] ? p.sym : guessPv(p.name, p.id), dir: "in", peak,
        series, lanes: [{ c: "pv", w, share: 1, title: p.own ? `${label}: ${fmt(w)}` : `${label} → ${t("n.house")}: ${fmt(w)}`, tags: [] }] });
    });

    // The home battery and the balcony storage, each with its own part of what charges and gives.
    const dc = s.bank_dc || 0; // balcony modules straight into their storage: nothing else can take that
    const acCharge = Math.max(0, (s.battery_charge ?? 0) - dc);
    const storage = ({ k, kind, b: bat, charge, discharge, dc: inner, soc, many }) => {
      const own = [...behind.values()].find((x) => x.k === k), mods = own?.bank, { ac = 0, modOut = 0 } = own || {};
      const label = kind === "bal" ? (bat.named || many ? bat.name : t("n.bal")) : many ? bat.name : t("n.bat");
      const charging = charge > 0, v = charging ? charge : discharge;
      // What it takes from the house network, split like everything that charges now.
      const part = acCharge > 0 ? Math.max(0, charge - inner) / acCharge : 0;
      const sunAc = Math.max(0, s.pv_to_battery - dc) * part, gridIn = s.grid_to_battery * part;
      // With its modules in the tile the line carries the AC exchange; the module part never is on it while charging.
      const sunIn = mods ? sunAc : sunAc + inner, takes = mods ? ac < 0 : charging, all = mods ? -ac : v;
      const lanes = takes
        ? [{ c: "pv", w: sunIn, share: share(sunIn, all), title: `${t("n.sun")} → ${label}: ${fmt(sunIn)}`, tags: roofKeys },
           { c: "grid", w: gridIn, share: share(gridIn, all), title: `${t("n.grid")} → ${label}: ${fmt(gridIn)}`, tags: ["grid"] }]
        : mods
          ? [{ c: "bkw", w: modOut, share: share(modOut, ac), title: `${mods.label} → ${t("n.house")}: ${fmt(modOut)}`, tags: [] },
             { c: "bat", w: Math.max(0, ac - modOut), share: share(ac - modOut, ac), title: `${t("n.bat")} → ${t("n.house")}: ${fmt(ac - modOut)}`, tags: [] }]
          : [{ c: "bat", w: discharge, share: 1, title: `${label} → ${t("n.house")}: ${fmt(discharge)}`, tags: [] }];
      const kwh = (x) => x.toLocaleString(this._lang, { maximumFractionDigits: 1 });
      const sub = bat.soc != null && bat.capacity_kwh ? t("st.batOf", { a: kwh(bat.soc / 100 * bat.capacity_kwh), b: kwh(bat.capacity_kwh) }) : "";
      const state = charging ? "charging" : v > 0 ? "discharging" : "rest";
      // Where its discharge goes, in the proportions of both together.
      const out = share(discharge, s.battery_discharge);
      sources.push({ k, id: bat.id, label, many, sub, state, pill: t(`pill.${state}`), soc: bat.soc, cap: bat.capacity_kwh, reserve: bat.reserve, value: v, c: kind === "bal" ? "bkw" : charging ? "bat-in" : "bat", icon: mods?.icon || "bat", dir: takes ? "out" : "in", lanes,
        sunAc, toHouse: s.battery_to_house * out, toGrid: s.battery_to_grid * out,
        ...(mods ? { bank: mods, flow: Math.abs(ac) } : {}),
        series: this._series(soc, { lo: 0, hi: 100, unit: "pct" }) });
    };
    stores.forEach(storage);

    const exp = s.grid_export > 0;
    const price = (eur) => (eur == null ? "" : `${(Math.round(eur * 1000) / 10 || 0).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct/kWh`);
    sources.push({
      k: "grid", id: d.grid_id, label: t("n.grid"), na: gridNa, icon: "grid",
      pill: t(gridNa ? "offline" : exp ? "pill.export" : s.grid_import > 0 ? "pill.import" : "pill.none"),
      sub: gridNa ? t("st.meterOff") : exp ? (d.feed_in != null ? price(d.feed_in) : "") : d.price != null ? price(d.price) : "",
      series: this._series((e) => (e.snapshot ? (e.snapshot.grid_import ?? 0) - (e.snapshot.grid_export ?? 0) : null), { unit: "signed" }),
      value: exp ? s.grid_export : s.grid_import ?? 0, c: exp ? "ret" : "grid", dir: exp ? "out" : "in",
      lanes: exp
        ? [{ c: "pv", w: s.pv_to_grid, share: share(s.pv_to_grid, s.grid_export), title: `${t("n.sun")} → ${t("n.grid")}: ${fmt(s.pv_to_grid)}`, tags: pvTags },
           { c: "bat", w: s.battery_to_grid, share: share(s.battery_to_grid, s.grid_export), title: `${t("n.bat")} → ${t("n.grid")}: ${fmt(s.battery_to_grid)}`, tags: batTags }]
        : [{ c: "grid", w: s.grid_import ?? 0, share: 1, na: gridNa, title: `${t("n.grid")} → ${t("n.house")}: ${gridNa ? t("estimated") : fmt(s.grid_import)}`, tags: [] }],
    });

    // A consumer has no measured origin: the house mix is the same for every device, so showing it per device would
    // only look like a measurement. Its strand is neutral; only the car gets a solar lane, and only when surplus charging says so.
    const origin = (name, w, na) => [{ c: "mute", neutral: true, w, share: 1, na, tags: [...pvTags, ...batTags, "grid"], title: `${name}: ${na ? t("estimated") : fmt(w)}` }];
    const ofHouse = (w) => (s.house > 0 && w > 0 ? t("st.ofHouse", { p: Math.round(Math.min(1, w / s.house) * 100) }) : "");
    let consumers = d.consumers.map((c, i) => ({ k: `c${i}`, i, id: c.id, label: c.name, sub: ofHouse(c.w), value: c.w ?? 0, na: c.w == null, icon: ICONS[c.sym] ? c.sym : guessIcon(c.icon, c.name, c.id), c: "use",
      series: this._series((e) => e.consumers?.[i]), lanes: origin(c.name, c.w ?? 0, c.w == null), group: c.group, idx: [i] }));

    // A group with two devices or more is one station with their sum; a single device stands for itself.
    // Colours of groups that are gone no longer stay on the host.
    for (const v of [...this.style].filter((x) => x.startsWith("--gc-"))) if (!(d.groups || []).some((g) => `--gc-${String(g.id).replace(/[^a-z0-9_-]/gi, "")}` === v)) this.style.removeProperty(v);
    for (const g of d.groups || []) {
      const gc = this._groupColor(g);
      const members = consumers.filter((c) => c.group === g.id && !c.members);
      if (members.length < 2) continue;
      const w = members.reduce((a, c) => a + c.value, 0), idx = members.flatMap((c) => c.idx);
      const station = { k: `g:${g.id}`, gid: g.id, group: g.id, label: g.name, sub: t("grp.running", { a: members.filter((c) => c.value >= 5).length /* below 5 W is standby, not running */, b: members.length }),
        value: w, na: members.every((c) => c.na), icon: ICONS[g.icon] ? g.icon : "plug", c: gc, members, idx, lanes: origin(g.name, w, false),
        series: this._series((e) => (e.consumers && !(e.fine && idx.some((j) => e.consumers[j] == null)) ? idx.reduce((a, j) => a + (e.consumers[j] ?? 0), 0) : null)) };
      consumers.splice(consumers.indexOf(members[0]), 1, station);
      consumers = consumers.filter((c) => !members.includes(c));
    }

    // Narrow screens and long lists: the smallest consumers move into one "Weitere" station.
    // The car only appears while it is plugged in (or draws power); without a plug reading it stays.
    // With several wallboxes each car its own station, named by its wallbox, in their order.
    // An hour of the timeline has each car with what it drew (hours from before that as their sum go to the first).
    const several = !!this._raw?.evs, many = several && (!d.hour || !!d.evs);
    const shown = (many ? (d.hour ? d.evs : this._cars()) : d.ev ? [d.ev] : []).filter((e) => e.connected !== false || e.w > 0);
    const fixed = shown.length + (s.rest != null ? 1 : 0);
    const cap = (vertical ? CAP.vertical : CAP.horizontal) - fixed;
    if (consumers.length > cap) {
      const keep = new Set([...consumers].sort((a, b) => b.value - a.value).slice(0, Math.max(0, cap - 1)).map((c) => c.k));
      const kept = consumers.filter((c) => keep.has(c.k)), rest = consumers.filter((c) => !keep.has(c.k));
      const w = rest.reduce((a, c) => a + c.value, 0);
      const ids = rest.flatMap((c) => c.idx);
      kept.push({ k: "more", label: t("n.more", { n: rest.length }), short: t("n.moreShort"), sub: rest.map((c) => c.label).join(", "), value: w, icon: "dots", c: "ink", lanes: origin(t("n.moreShort"), w, false), members: rest,
        series: this._series((e) => (e.consumers && !(e.fine && ids.some((j) => e.consumers[j] == null)) ? ids.reduce((a, j) => a + (e.consumers[j] ?? 0), 0) : null)) });
      consumers = kept;
    }
    for (const ev of shown) {
      const w = ev.w ?? 0, soc = ev.soc != null ? `${Math.round(ev.soc)} %` : "";
      // Plugged in and the plan waits for its hours: the tile stays and says from when.
      const sc = ev.schedule, first = sc?.plan?.first;
      const waits = !(w > 0) && ev.connected !== false && sc?.auto && !sc.paused && sc.now?.why === "plan" && sc.now.mode === "off" && first
        ? waitText(this, sc) : "";
      // A plugged-in car stays a tile while it waits, with its charge level.
      const plugged = ev.connected === true && !(w > 0);
      const pill = w > 0 ? t("pill.charging") : "", caption = [plugged ? t("st.plugged") : "", soc, waits].filter(Boolean).join(", ");
      const sub = [caption, pill].filter(Boolean).join(", "), label = many ? this._boxName(ev) : several ? t("n.car") : ev.name;
      consumers.push({ k: ev.box ? `ev~${ev.box}` : "ev", id: ev.id, label, short: many ? label : t("n.wallbox"), sub, pill, caption, value: w, na: ev.w == null, icon: "car", c: "ev", pulse: true, keep: !!waits || plugged,
        series: this._series(several ? (e) => this._carW(e, ev.box) : (e) => e.ev), lanes: origin(label, w, ev.w == null) });
    }
    if (s.rest != null) consumers.push({ k: "rest", label: t("n.rest"), short: t("n.restShort"), sub: t("st.noMeter"), value: s.rest, icon: "dots", c: "ink",
      series: this._series((e) => e.snapshot?.rest), lanes: origin(t("n.rest"), s.rest, false) });
    // Link a source only to destinations it is contributing to at the displayed time.
    const destinations = [...consumers, ...sources.filter((st) => st.dir === "out")];
    for (const st of sources.filter((source) => source.dir === "in")) {
      for (const lane of st.lanes) lane.tags.push(...destinations
        .filter((target) => target.lanes.some((part) => part.w > 0 && (part.neutral || part.c === lane.c) && part.tags.includes(st.k)))
        .map((target) => target.k));
    }

    // Surplus: solar left after the house without the car. It goes to the battery, the car or the grid;
    // those targets form their own group and their solar lines turn green.
    // Live the further wallboxes come as ev_boxes; an hour of the timeline has all cars in ev already.
    const evW = (s.ev ?? d.ev?.w ?? 0) + Object.values(s.ev_boxes || {}).reduce((a, w) => a + (w || 0), 0);
    const sur = s.house == null ? 0 : Math.min(s.pv_total, Math.max(0, s.pv_total - dc - (s.house - evW)));
    const grouped = sur >= 50;
    if (grouped) {
      for (const st of destinations) {
        if (!isStore(st.k) && !["grid", "ev"].includes(st.k) && !st.k.startsWith("ev~") || (st.sunAc != null && st.sunAc < 50)) continue;
        st.grp = "sur";
        for (const lane of st.lanes) if (lane.c === "pv") lane.tone = "ok";
      }
      // The car is steered by the surplus: what it takes from it is solar by cause, the rest stays neutral.
      // Several cars share it in the order of their wallboxes, as the control does.
      let left = Math.min(sur, evW);
      for (const car of destinations.filter((st) => st.c === "ev" && (st.k === "ev" || st.k.startsWith("ev~")))) {
        const cw = car.value, carSun = Math.min(left, cw);
        left -= carSun;
        if (car.na || carSun < 50 || !(cw > 0)) continue;
        car.lanes = [{ c: "pv", w: carSun, share: carSun / cw, tone: "ok", tags: pvTags, title: `${t("n.sun")} → ${car.label}: ${fmt(carSun)}` },
          ...(cw - carSun > 0 ? [{ ...car.lanes[0], w: cw - carSun }] : [])];
        for (const st of sources) if (st.dir === "in") for (const lane of st.lanes) if (lane.c === "pv" && !lane.tags.includes(car.k)) lane.tags.push(car.k);
      }
    }
    const hidden = [...behind.values()].reduce((a, x) => a + x.dc, 0); // one tile with its modules: what stays in it is on no line
    const distributed = s.house == null ? null : s.house + s.battery_charge - hidden + (s.grid_export ?? 0);
    const hub = {
      label: t("tiles.distributed"),
      value: distributed,
      valueText: fmt(distributed),
      houseText: s.house == null ? "" : fmt(s.house), // all consumers, cars included
      mix: distributed == null ? [] : [{ c: "pv", w: s.pv_total - hidden - (grouped ? sur : 0), lw: s.pv_total - hidden }, ...(grouped ? [{ c: "ok", w: sur, n: "hub.surplus" }] : []),
        { c: "bat", w: s.battery_discharge }, { c: gridNa ? "idle" : "grid", w: s.grid_import ?? 0 }],
      groups: grouped ? { house: t("tiles.grpHouse", { x: fmt(Math.max(0, s.house - evW)) }), sur: t("tiles.grpSur", { x: fmt(d.ev ? Math.min(sur, evW) : sur) }) } : null,
      caption: distributed == null ? t("hub.mixUnknown") : s.estimated ? t("hub.mixEst") : "",
      // Same figure as the headline chip and the balance: share of the house from sun and battery.
      own: distributed != null && s.mix ? (this._headShare(s) === Math.round((s.mix.sun + s.mix.battery) * 100) ? null : s.mix.sun + s.mix.battery) : undefined,
    };
    return { sources, consumers, hub };
  }

  // ---------- rendering ----------

  // ---------- tiles (beta) ----------

  // The start page as tiles: chosen on this device, never on the wall-tablet route /fluss.
  _tiles() { return this._layout === "tiles" && !this._kioskRoute; }

  _setView(k) {
    this._view = k;
    localStorage.setItem(VIEW_KEY, k);
    this.shadowRoot.querySelectorAll("[data-view]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.view === k));
    this._update();
  }

  // The design was switched: the settings, where that is done, follow at once.
  _styleSettings() { arrangeLook(this._settings.ctx.top, this._v2, t); this._settings.restyle(); }

  _setLayout(k) {
    this._layout = k === "tiles" ? "tiles" : "tabs";
    localStorage.setItem(LAYOUT_KEY, this._layout);
    this.setAttribute("layout", this._layout);
    this.shadowRoot.querySelectorAll("[data-layout]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.layout === this._layout));
    this._update();
    if (!this._tiles() && this._tab === "") requestAnimationFrame(() => (this._view === "ribbons" ? this._ribbons : this._map)?.draw());
  }

  _showMsg(title, text, action = "") {
    const $ = (id) => this.shadowRoot.getElementById(id);
    this._put($("msg"), `<div class="card empty"><span class="cico" style="--c:var(--accent)">${tileIcon("house")}</span><h2>${esc(title)}</h2><p>${text}</p>${action}</div>`);
    $("msg").hidden = false;
    for (const id of ["hm", "ov", "pl", "au", "bi"]) $(id).hidden = true;
  }

  // How the live data is: the grid meter gone, or sensors that stopped reporting.
  _liveState(d) {
    const gridNa = d.snapshot.warnings.includes("grid_unavailable");
    return { gridNa, stale: (d.stale || []).length > 0 || gridNa };
  }

  // A lost connection, and a car level read over an hour ago, as findings for the bell next to the data check from the server.
  _liveIssues() {
    if (this._error) return [{ id: "noconn", level: "error", p: { err: this._error } }];
    const si = this._data?.ev?.soc_info;
    if (!si || si.estimated || Date.now() - new Date(si.at).getTime() <= 3600e3) return [];
    const timeZone = this._haTz(), d = new Date(si.at), hm = clock(d, timeZone);
    const at = this._sameDay(d, new Date()) ? hm : `${d.toLocaleDateString(this._lang, { weekday: "short", timeZone })} ${hm}`;
    return [{ id: "soc_old", level: "warn", p: { at, name: si.name } }];
  }

  // What the car does right now, on its tab in the top and the bottom bar.
  _renderCarDot() {
    const { k, tip } = this._error ? { k: "", tip: "" } : carTabState(this);
    this.shadowRoot.querySelectorAll('a.nl[data-tab="auto"]').forEach((a) => {
      const dot = a.querySelector(".cardot"), say = a.querySelector(".carsay");
      dot.className = `cardot ${k}`;
      dot.hidden = !k;
      a.title = tip;
      say.textContent = tip ? `, ${tip}` : "";
    });
  }

  _update() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    if (!$("msg")) return;
    const tab = this._tab;
    if (tab !== "" || !this._tiles()) this._hmQuit(); // arranging only while the start page shows
    // No timeline yet (the first live message came before the data was ready): try again, at most every 30 s.
    const msg = this._data;
    if (!this._hist && !this._histLoading && msg?.loaded && msg.configured !== false && !document.hidden && Date.now() - this._histAt > 30000) this._loadHistory();
    $("se").hidden = tab !== "einstellungen";
    this._pgBar();
    this._renderBell();
    this._renderCarDot();
    if (tab === "einstellungen") {
      $("msg").hidden = true;
      for (const id of ["hm", "ov", "pl", "au", "bi"]) $(id).hidden = true;
      this._dwSync();
      this._settings.sync();
      return;
    }
    if (this._error) {
      this._showMsg(t("msg.noconn.title"), `${t("msg.noconn.text")} ${info(esc(this._error), t("msg.errLabel"))}`);
      return;
    }
    const d = this._data;
    if (!d) { this._showMsg(t("msg.wait.title"), esc(t("msg.wait.text"))); return; }
    if (this._want && d.loaded !== false && (this._want.k !== "ampel" || d.light?.color)) { const w = this._want; this._want = null; if (Date.now() - w.at < 30000 && tab === "") requestAnimationFrame(() => this._openWanted(w)); }
    if (d.loaded === false) {
      this._showMsg(t("msg.reload.title"), esc(t("msg.reload.text")));
      return;
    }
    if (d.configured === false) {
      const admin = this._hass?.user?.is_admin;
      this._showMsg(t("msg.setup.title"), esc(t(admin ? "msg.setup.admin" : "msg.setup.user")),
        admin ? `<button type="button" class="btn primary" data-act="goto" data-tab="einstellungen">${uiIcon("gear", 18)}${esc(t("msg.setup.btn"))}</button>` : "");
      return;
    }
    const s = d.snapshot;
    if (!s) return;
    $("msg").hidden = true;
    const tiles = this._tiles(), behind = tiles && !!this._dwKey(); // the tiles stay behind an open detail
    $("hm").hidden = !(tiles && (tab === "" || behind));
    $("ov").hidden = tab !== "" || tiles;
    $("pl").hidden = tab !== "planen";
    $("au").hidden = tab !== "auto";
    // The car tab only once a car is mapped; a bookmark to it without one says how to add it.
    this.shadowRoot.querySelectorAll('a.nl[data-tab="auto"]').forEach((a) => a.toggleAttribute("hidden", !d.ev));
    $("noev").hidden = tab !== "auto" || !!d.ev;
    $("bi").hidden = tab !== "bilanz";
    this._dwSync(); // into the detail frame before rendering, so widths are measured there

    const { gridNa, stale } = this._liveState(d);

    // From here on: what the timeline shows, live or a past/forecast hour.
    const v = this._viewData(), e = v.hour, kind = e?.kind || "live";
    this._shown = v;

    if (tiles && (tab === "" || behind)) this._renderHome();
    if (tab === "") { if (!tiles) this._renderOverview(v, e, kind, stale, gridNa); }
    else if (tab === "planen") { planPlace(this); this._renderAppliances(); this._renderAhead(); this._renderBattery(); this._renderTips(); planFit(this); if (tiles) this._renderNext(); }
    else if (tab === "auto") { this._renderWbSel(); this._renderCar(); this._renderSched(); this._renderEvLog(); }
    else if (tab === "bilanz") this._renderPeriod();
    this._dwSync();
    if (this._sheetK) this._renderSheet();
    if (this._hvPt) this._hover();
  }

  _renderOverview(v, e, kind, stale, gridNa) {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const s = this._data.snapshot;
    // The data check speaks up here only for real trouble; the grid meter has its own banner.
    const bad = (this._data.checks || []).filter((c) => (c.level === "warn" || c.level === "error") && c.id !== "grid_off");
    this._put($("banner"), (stale && !e
      ? `<div class="banner" role="status">${uiIcon("warn", 18)}<span><strong>${esc(t("banner.title"))}</strong> ${esc(t(s.estimated ? "banner.est" : "banner.none"))}</span></div>`
      : "")
      + (bad.length && !e
        ? `<div class="banner" role="status">${uiIcon("warn", 18)}<span>${esc(t("chk.banner", { n: bad.length }))}</span><button type="button" class="lnk" data-act="notices">${esc(t("chk.open"))}</button></div>`
        : ""));
    const vs = v.snapshot;
    // Live needs no label; a moment from the timeline names its hour.
    $("fwhen").hidden = !e;
    $("fwhen").textContent = e ? this._hourLabel(e) : "";
    $("map").classList.toggle("fc", kind === "forecast");
    $("map").hidden = !vs || this._view !== "tiles";
    $("ribbons").hidden = !vs || this._view !== "ribbons";
    $("ribbons").classList.toggle("fc", kind === "forecast");
    $("who").hidden = !vs || this._view !== "list";
    if (!vs) {
      $("head").textContent = t("noValues");
      $("head").classList.remove("hl");
      this._put($("kpis"), "");
    } else {
      const hl = this._headline(vs, kind);
      // The figure is wrapped in markers by _headline; everything else is escaped as text.
      $("head").innerHTML = esc(hl.text).replace(/\u0001(.*?)\u0002/g, `<em style="--c:var(--${hl.c})">$1</em>`);
      $("head").classList.add("hl");
      this._put($("kpis"), this._kpis(v, gridNa && !e, kind));
      if (!this._map) {
        this._map = new TileMap($("map"), {
          build: (vertical) => (this._model = this._stations(vertical, true)),
          fmt: (w) => this._fmt(w),
          t,
          onSelect: (k) => (k ? this._openSheet(k) : this._closeSheet(false)),
          micro: () => this._v2,
        });
        this._map.setPaused(this._paused);
      }
      if (!this._ribbons) {
        this._ribbons = new FlowRibbons($("ribbons"), {
          build: (narrow) => (this._model = this._stations(narrow)),
          fmt: (w) => this._fmt(w),
          t, icons: ICONS, split: splitUnit,
          onSelect: (k) => (k ? this._openSheet(k) : this._closeSheet(false)),
        });
        this._ribbons.setPaused(this._paused);
      }
      // The map also builds the model the list and the sheet use.
      if (this._view === "tiles") this._map.draw();
      else if (this._view === "ribbons") this._ribbons.draw();
      else this._model = this._stations(this.clientWidth < 640);
      if (this._view === "list") this._renderWho();
    }
    this._renderTimeline();
    this._renderToday(); this._renderNext();
  }

  // Key figures as chips instead of sentences.
  _kpis(d, gridNa, kind, day = true) {
    const s = d.snapshot, chips = [];
    const chip = (label, value, cls = "", tip = "") => chips.push(`<li><div class="kpi ${cls}"${tip ? ` data-tip="${esc(t(tip))}" tabindex="0"` : ""}><small>${esc(label)}</small><b>${esc(value)}</b>${tip ? `<span class="sr">${esc(t(tip))}</span>` : ""}</div></li>`);
    const own = s.mix && !s.estimated ? Math.round((s.mix.sun + s.mix.battery) * 100) : null;
    if (kind !== "live") {
      chip(t(kind === "forecast" ? "kpi.houseFc" : "kpi.houseAvg"), this._fmt(s.house));
      if (own != null) chip(t("kpi.own"), `${own} %`, own >= 50 ? "good" : "");
      chip(t(kind === "forecast" ? "kpi.gridFc" : "kpi.gridIn"), s.grid_import > 0 && d.cost_rate != null ? `${this._money(d.cost_rate)}` : "0 ct");
      return chips.join("");
    }
    if (gridNa) chip(t("n.grid"), t("offline"), "warn");
    // Skip the chip when the headline already names the same share ("the sun covers 27 %").
    if (own != null && this._headShare(s) !== own) chip(t("kpi.ownNow"), `${own} %`, own >= 50 ? "good" : "", "hv.ownNow");
    if (!gridNa && d.cost_rate != null) {
      if (d.cost_rate < 0) chip(t("kpi.feedEarns"), t("kpi.perHour", { x: this._money(-d.cost_rate) }), "good", "hv.feedEarns");
      else chip(t("kpi.costNow"), t("kpi.perHour", { x: this._money(d.cost_rate) }), "", "hv.costNow");
    }
    if (d.surplus_w > 50) chip(t("kpi.surplus"), this._fmt(d.surplus_w), "good", "hv.surplus");
    const today = this._hist?.totals?.today?.self_sufficiency;
    if (day && today != null) chips.push(`<li><button type="button" class="kpi" data-act="goto" data-tab="bilanz" data-tip="${esc(t("hv.ownToday"))}" aria-label="${esc(t("kpi.ownTodayAria", { p: `${Math.round(today * 100)} %` }))}"><small>${esc(t("kpi.ownToday"))}</small><b>${Math.round(today * 100)} %</b>${uiIcon("chev", 16)}</button></li>`);
    return chips.join("");
  }

  // ---------- hover read-outs ----------

  // One read-out for all charts. A chart registers a source under the key in its data-hv
  // attribute: n slots, line (dashed guide and a dot) or column guide, and at(i) → { html, y }
  // with y as a share of the chart height. Other elements may carry a plain data-tip text.
  // The pointer position is kept, so the read-out follows the live data under a resting mouse.
  _wireHover() {
    const root = this.shadowRoot;
    const at = (e) => { this._hvPt = [e.clientX, e.clientY]; this._hover(); };
    const signal = this._ac.signal;
    root.addEventListener("pointermove", at, { signal });
    root.addEventListener("pointerdown", at, { signal });
    // The battery settings stay open or shut over the re-draws.
    root.addEventListener("toggle", (e) => {
      const d = e.target;
      if (d.matches?.("details.tmore")) { this._tipsOpen = d.open; return; }
      if (!d.matches?.("details.sctl") || d.dataset.force || !!this._ctlOpen[d.dataset.ctl] === d.open) return;
      this._ctlOpen[d.dataset.ctl] = d.open;
      localStorage.setItem(CTL_KEY, JSON.stringify(this._ctlOpen));
    }, { capture: true, signal });
    // Keyboard: a focused element with an explanation shows it like a hover does.
    root.addEventListener("focusin", (e) => {
      const el = e.target.closest?.("[data-tip]");
      if (!el || el instanceof SVGElement || !el.matches(":focus-visible")) return;
      const r = el.getBoundingClientRect();
      this._hvPt = [r.left + r.width / 2, r.top + r.height / 2];
      this._hover();
    }, { signal });
    root.addEventListener("focusout", (e) => {
      if (e.target.closest?.("[data-tip]") && this._hvPt) { this._hvPt = null; this._hover(); }
    }, { signal });
    // A finger lifts before anyone reads the box: on touch it stays until the next tap or scroll.
    this.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") { this._hvPt = null; this._hover(); } }, { signal });
    if (this._hvScroll) window.removeEventListener("scroll", this._hvScroll, { capture: true });
    this._hvScroll = () => { if (this._hvPt) { this._hvPt = null; this._hover(); } };
    window.addEventListener("scroll", this._hvScroll, { capture: true, passive: true, signal });
  }

  _hvSource(el) {
    const k = el.dataset.hv;
    if (k.startsWith("s:")) {
      const st = this._station(k.slice(2));
      return st?.series ? this._seriesHv(st.series, st.c === "ink" ? "mute" : st.c, st.label) : null;
    }
    return this._hv[k] || null;
  }

  // The hours of a station, as drawn by spark(): points on the edges, the same value range.
  _seriesHv(sr, c, name) {
    const v = sr.v, n = v.length, vals = v.filter((x) => x != null);
    const lo = sr.lo ?? Math.min(0, ...vals), hi = sr.hi ?? Math.max(1, ...vals), H = 30;
    return {
      n, edge: true, line: true, c,
      at: (i) => {
        const x = v[i], when = i === sr.now ? t("now") : sr.fc != null && i >= sr.fc ? t("bat.forecast") : "";
        const time = sr.hourly ? new Date(sr.startMs + i * 300000).toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._hass?.config?.time_zone }) : t("hour", { h: sr.at?.[i]?.hour ?? (sr.first ?? 0) + i });
        const dk = sr.roll ? this._dayKey(sr.at[Math.min(sr.at.length - 1, sr.hourly ? Math.floor((i + sr.off) / 12) : i)].day) : "today";
        const title = (dk === "today" ? "" : `${t(`day.${dk}`)}, `) + time + (when ? ` · ${when}` : "");
        const shown = sr.hourly && i > sr.now ? sr.hourly[Math.floor((i + (sr.off || 0)) / 12)] ?? x : x; // a forecast is one value per hour
        if (x == null) return { html: this._tipHtml(title, [], t("noValues")) };
        const signed = sr.unit === "signed";
        const row = [signed && shown < 0 ? "ret" : c, signed ? t(shown < 0 ? "n.feedIn" : "n.gridIn") : name, sr.unit === "pct" ? `${Math.round(shown)} %` : this._fmt(Math.abs(shown))];
        return { y: (H - 2 - (x - lo) / (hi - lo || 1) * (H - 4)) / H, html: this._tipHtml(title, [row]) };
      },
    };
  }

  _tipHtml(title, rows, foot = "") {
    return `<b>${esc(title)}</b>${rows.map(([c, l, v]) => c === "sum" ? `<span class="sum">${esc(l)}<em>${esc(v)}</em></span>` : `<span><i style="--c:var(--${c})"></i>${esc(l)}<em>${esc(v)}</em></span>`).join("")}${foot ? `<small>${esc(foot)}</small>` : ""}`;
  }

  _hover() {
    const box = this.shadowRoot.getElementById("hvt"), g = this.shadowRoot.getElementById("hvg");
    if (!box) return;
    const off = () => { box.hidden = true; g.hidden = true; };
    const pt = this._hvPt;
    if (!pt) return off();
    const el = this.shadowRoot.elementFromPoint(pt[0], pt[1])?.closest("[data-hv],[data-tip]");
    if (!el) return off();
    const r = el.getBoundingClientRect();
    let html, x, above, below;
    if (el.dataset.hv != null) {
      const src = this._hvSource(el);
      if (!src?.n || !r.width) return off();
      const f = Math.max(0, Math.min(0.9999, (pt[0] - r.left) / r.width));
      const i = src.edge ? Math.round(f * (src.n - 1)) : Math.floor(f * src.n);
      const it = src.at(i);
      if (!it) return off();
      x = r.left + (src.edge ? i / Math.max(1, src.n - 1) : (i + 0.5) / src.n) * r.width;
      const cw = r.width / src.n;
      g.className = `hvg ${src.line ? "ln" : "col"}`;
      Object.assign(g.style, { left: `${src.line ? x : r.left + i * cw}px`, top: `${r.top}px`, width: `${src.line ? 0 : cw}px`, height: `${r.height}px` });
      g.style.setProperty("--c", `var(--${src.c || "ink"})`);
      const dot = g.firstElementChild;
      dot.hidden = it.y == null;
      if (it.y != null) dot.style.top = `${it.y * r.height}px`;
      g.hidden = false;
      html = it.html;
      above = r.top; below = r.bottom;
    } else {
      g.hidden = true;
      html = esc(el.dataset.tip);
      // A ribbon is large: the box goes to the pointer. A key figure gets it above its centre.
      const free = el instanceof SVGElement;
      x = free ? pt[0] : r.left + r.width / 2;
      above = free ? pt[1] - 6 : r.top;
      below = free ? pt[1] + 18 : r.bottom;
    }
    if (box._html !== html) { box.innerHTML = html; box._html = html; }
    box.hidden = false;
    const w = box.offsetWidth, h = box.offsetHeight;
    // Inside the detail sheet the box stays within the sheet, not just the window.
    const fr = el.closest(".sheet")?.getBoundingClientRect() || { left: 0, right: innerWidth, top: 0 };
    const lo = Math.max(8, fr.left + 8), hi = Math.min(innerWidth, fr.right) - w - 8;
    const top = above - h - 8 >= fr.top + 8 ? above - h - 8 : below + 8;
    box.style.left = `${Math.max(lo, Math.min(hi, x - w / 2))}px`;
    box.style.top = `${top}px`;
  }

  // ---------- recommendations ----------

  // "Heute bisher": the full hours of today by source, with the totals so far.
  _renderToday() {
    const box = this.shadowRoot.getElementById("today"), h = this._hist, tot = h?.totals?.today;
    box.hidden = !tot;
    if (!tot) return;
    let sun = 0, bat = 0, grid = 0, last = null;
    for (const e of h.hours) {
      if (e.kind !== "past" || this._dayKey(e.day) !== "today" || !e.snapshot) continue;
      sun += e.snapshot.pv_to_house || 0; bat += e.snapshot.battery_to_house || 0; grid += e.snapshot.grid_to_house || 0;
      last = e.hour;
    }
    const fc = h.forecast?.today_pv_kwh, all = sun + bat + grid;
    const mixParts = [["pv", "n.sun", sun], ["bat", "n.bat", bat], ["grid", "n.grid", grid]].filter((x) => all > 0 && x[2] > all * 0.005);
    const pc = (x) => `${Math.round(x * 100)} %`;
    const stats = this._stat(t("n.sun"), this._kwh(tot.pv_kwh), fc != null && fc > tot.pv_kwh ? t("today.fcOf", { p: pc(tot.pv_kwh / fc), x: this._kwh(fc) }) : "", "",
      { ic: "sun", c: "pv", bar: fc > tot.pv_kwh ? [["pv", tot.pv_kwh / fc]] : null, open: "ah:today" })
      + this._stat(t("n.gridIn"), this._kwh(tot.grid_import_kwh), [tot.cost_eur != null ? this._money(tot.cost_eur) : "", tot.cost_eur && tot.grid_import_kwh > 0.5 ? `${this._ct(tot.cost_eur / tot.grid_import_kwh)}/kWh` : ""].filter(Boolean).join(", "), "",
        { ic: "grid", c: "grid", bar: tot.house_kwh > 0 ? [["grid", tot.grid_import_kwh / tot.house_kwh]] : null, open: "td:grid" })
      + this._stat(t("today.use"), this._kwh(tot.house_kwh), mixParts.map(([, k, w]) => `${pc(w / all)} ${t(k)}`).join(", "), "",
        { ic: "house", c: "mute", bar: mixParts.length ? mixParts.map(([k, , w]) => [k, w / all]) : null, open: "td:house" })
      + this._stat(t("n.feedIn"), this._kwh(tot.grid_export_kwh || 0), tot.feed_in_eur ? this._money(tot.feed_in_eur) : "", "", { ic: "grid", c: "ret", open: "td:feed" });
    this._put(box, `<div class="chead"><h3>${esc(t("today.title"))}</h3>${last != null ? `<span class="upto">${esc(t("today.upTo", { h: t("hour", { h: last + 1 }) }))}</span>` : ""}`
      + `<button type="button" class="lnk" data-act="goto" data-tab="bilanz">${esc(t("tab.balance"))}${uiIcon("chev", 16)}</button></div>`
      + (all > 0 ? "" : `<p class="rest">${esc(t("today.none"))}</p>`) + `<div class="stats">${stats}</div>`);
  }

  _renderNext() {
    const box = this.shadowRoot.getElementById("next");
    // In the detail of the tiles the tips stand right above: only the steps here.
    const evs = this._nextEvents(), above = this._tiles(), tips = above ? [] : this._nextTips(evs).map(tipText), listed = above ? 0 : this._planTips().length;
    box.hidden = !this._hist && !tips.length;
    if (box.hidden) return;
    const list = evs.length
      ? `<ol>${evs.map((x) => `<li style="--c:var(--${x.c})"><i aria-hidden="true"></i><time>${esc(x.at)}</time><span>${esc(x.text)}</span></li>`).join("")}</ol>`
      : `<p class="rest">${esc(t("next.none"))}</p>`;
    const tip = tips.length
      ? `<div class="tipx">${uiIcon("tip", 18)}<div><b>${esc(tips[0].title)}</b><p>${esc(tips[0].text)}</p></div></div>` : "";
    this._put(box, `<div class="chead"><h3>${esc(t("next.title"))}</h3>${listed ? `<button type="button" class="lnk" data-act="goto" data-tab="planen" data-to="tips">${esc(t(listed > 1 ? "note.all" : "note.plan", { n: listed }))}${uiIcon("chev", 16)}</button>` : ""}</div>`
      + (this._hist ? list : "") + tip);
  }

  // ---------- data check ----------

  _seen() {
    try { return JSON.parse(localStorage.getItem(SEEN_KEY)) || { at: null, an: [] }; } catch { return { at: null, an: [] }; }
  }

  _anomKey(x) {
    if (x.id === "device_more" || x.id === "plant_less") return `${x.id}:${x.p.id}`; // lasts for weeks: new only once
    if (x.id === "car_odd") return `${x.id}:${x.p.box}:${x.p.kind}`;
    if (x.id === "prepay") return `${x.id}:${x.p.end}`; // the same until the bill
    return `${x.id}:${new Date().toDateString()}:${x.p?.name || ""}`;
  }

  _anoms() {
    return (this._data?.tips || []).filter((x) => ANOMALY.has(x.id));
  }

  _unseen(seen = this._seen()) {
    const evs = (this._data?.events || []).filter((e) => !seen.at || e.at > seen.at);
    const an = this._anoms().filter((x) => !(seen.an || []).includes(this._anomKey(x)));
    return { evs, an };
  }

  _evTime(iso) {
    const timeZone = this._haTz(), d = new Date(iso), hm = clock(d, timeZone);
    return this._sameDay(d, new Date()) ? hm : `${t("dayl.yesterday")} ${hm}`;
  }

  // The notices: what happened in the last 24 hours, what is unusual today, the data check.
  _renderNotices() {
    const box = this.shadowRoot.getElementById("npanel"), d = this._data || {};
    if (!box) return;
    const seen = this._seenBefore || this._seen(), fresh = this._unseen(seen);
    const evColor = (e) => (/^ba[tl]_/.test(e.id) && this._evStore(e).startsWith("bat") ? EVENT_COLOR[e.id.replace("bal_", "bat_")] : EVENT_COLOR[e.id]) || "mute";
    if (this._v2) { this._put(box, noticesV2(this, { checks: [...this._liveIssues(), ...(d.checks || [])], events: d.events || [], an: this._anoms(), fresh, tipIcon: TIP_ICON, color: evColor })); return; }
    const isNew = (on) => (on ? `<span class="nnew">${esc(t("ntc.new"))}</span>` : "");
    const checks = [...this._liveIssues(), ...(d.checks || [])], bad = checks.filter((c) => c.level === "error" || c.level === "warn"), quiet = checks.filter((c) => !bad.includes(c));
    const color = { error: "danger", warn: "warnc", info: "mute", ok: "ok" };
    const icon = { error: "warn", warn: "warn", info: "info", ok: "check" };
    const check = (c) => {
      const { title, text } = checkText(c);
      return `<article style="--c:var(--${color[c.level]})"><span class="tci">${uiIcon(icon[c.level], 18)}</span><div><h4>${this._noticeLink(this._noticeKey("check", c), esc(title))}</h4><p>${esc(text)}</p></div></article>`;
    };
    const evs = d.events || [], an = this._anoms();
    let html = `<div class="chead"><h3>${esc(t("notices"))}</h3></div>`;
    if (bad.length) html += `<h4 class="nsec">${esc(t("chk.title"))}</h4><div class="chk">${bad.map(check).join("")}</div>`;
    if (an.length) {
      html += `<h4 class="nsec">${esc(t("ntc.anom"))}</h4><div class="chk">${an.map((x) => {
        const { title, text } = tipText(x);
        return `<article style="--c:var(--warnc)"><span class="tci">${x.id === "prepay" ? uiIcon("card", 18) : tileIcon(x.id === "long_run" ? guessIcon(x.p?.icon, x.p?.name) : x.id === "device_more" ? deviceIcon(x.p) : x.id === "plant_less" ? plantIcon(x.p) : TIP_ICON[x.id] || "dots")}</span><div><h4>${this._noticeLink(this._noticeKey("tip", x), esc(title))}${isNew(fresh.an.includes(x))}</h4><p>${esc(text)}</p></div></article>`;
      }).join("")}</div>`;
    }
    html += `<h4 class="nsec">${esc(t("ntc.events"))}</h4>`
      + (evs.length ? `<ol class="nev">${evs.map((e) => `<li style="--c:var(--${evColor(e)})"><i aria-hidden="true"></i><time>${esc(this._evTime(e.at))}</time><span>${isNew(fresh.evs.includes(e))}${this._noticeLink(this._noticeKey("event", e), esc(this._evText(e)))}</span></li>`).join("")}</ol>`
        : `<p class="rest">${esc(t("ntc.noEvents"))}</p>`);
    if (quiet.length) html += `<details class="nmore"><summary>${esc(t("ntc.setup", { n: quiet.length }))} ${uiIcon("chev", 16)}</summary><div class="chk">${quiet.map(check).join("")}</div><p class="sub">${esc(t("chk.about"))}</p></details>`;
    this._put(box, html);
  }

  _renderBell() {
    const bad = [...this._liveIssues(), ...(this._data?.checks || [])].filter((c) => c.level === "warn" || c.level === "error");
    const { evs, an } = this._unseen();
    const n = bad.length + evs.length + an.length;
    const badge = this.shadowRoot.getElementById("nbadge");
    badge.hidden = !n;
    badge.textContent = n > 9 ? "9+" : n;
    badge.classList.toggle("err", bad.some((c) => c.level === "error"));
    badge.classList.toggle("new", !bad.length);
    this.shadowRoot.getElementById("bell").setAttribute("aria-label", n ? `${t("notices")}, ${t("ntc.count", { n })}` : t("notices"));
    if (this._nOpen) this._renderNotices();
  }

  // At the top of the page, under its sentence: the first recommendation on one line, the others one tap away.
  _renderTips() {
    const box = this.shadowRoot.getElementById("tips"), tips = this._planTips();
    box.hidden = !tips.length;
    if (box.hidden) return;
    if (this._v2) { this._put(box, tipsV2(this, tips, TIP_ICON)); return; }
    // On narrow screens the figure stands before the sentence instead of at the right end.
    const line = (x) => {
      const { title, text, value } = tipShort(x), v = value ? `<span class="tipv">${esc(value)}</span>` : "";
      return `<span class="tci">${tileIcon(TIP_ICON[x.id] || "dots")}</span><div class="tipt"><h4>${esc(title)}</h4><p>${v}${v && text ? '<span class="tipv">, </span>' : ""}${esc(text)}</p></div>${v}`;
    };
    const color = (x) => `style="--c:var(--${x.c === "ink" ? "mute" : x.c})"`, row = (x) => `<article class="tip1" ${color(x)}>${line(x)}</article>`;
    const [first, ...rest] = tips, n = rest.length;
    this._put(box, `<h3 class="sr">${esc(t("tips"))}</h3><div class="tipb">${n
      ? `<details class="tmore"${this._tipsOpen ? " open" : ""}><summary class="tip1" ${color(first)}>${line(first)}<span class="tipn"><span aria-hidden="true">+${n}</span><span class="sr">${esc(t("tips.more", { n }))}</span>${uiIcon("chev", 16)}</span></summary>${rest.map(row).join("")}</details>`
      : row(first)}</div>`);
  }

  // ---------- detail sheet ----------

  _openSheet(k) {
    const opener = this.shadowRoot.activeElement;
    this._sheetFrom = opener?.dataset?.k || k;
    // On a phone the sheet covers the page: going back closes it instead of leaving the page.
    if (!this._sheetK && !this._sheetHist && this._covers.matches) {
      history.pushState({ ...history.state, ecSheet: true }, "");
      this._sheetHist = true;
    }
    this._sheetK = k;
    this._sheetTrail = [];
    if (k === "light") this._lightI = 0;
    this._renderSheet();
    const sbd = this.shadowRoot.querySelector(".sheet .sbd");
    if (sbd) sbd.scrollTop = 0;
    this.shadowRoot.querySelector(".sheet [data-act=close]")?.focus({ preventScroll: true });
  }

  // The window a message on the phone is about.
  _openWanted({ k, id }) {
    if (k === "glocke") { this._notices(true); return; }
    if (k === "abwesend") { if (this._v2 && (this._data.away?.period || this._data.away?.last)) this._openSheet("away"); return; }
    const key = k === "ampel" ? "light" : this._stationBy((s) => s.id === id)?.k || `dev:${id}`;
    if (this._v2 || !/^(light|dev:)/.test(key)) this._openSheet(key);
  }

  // Home Assistant's dialog opens behind the sheet, so the sheet closes first. On a phone its history entry has
  // to be gone before the dialog adds its own, or going back would close the dialog at once.
  _moreInfo(entityId) {
    const show = () => this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
    const wait = this._sheetK && this._sheetHist && history.state?.ecSheet;
    if (wait) window.addEventListener("popstate", () => setTimeout(show), { once: true });
    if (this._sheetK) this._closeSheet();
    if (!wait) show();
  }

  // back: take the sheet's own history entry away again; not when the page is being left anyway.
  _closeSheet(restore = true, back = true) {
    if (!this._sheetK) return;
    const k = this._sheetFrom;
    this._sheetK = null;
    this._sheetTrail = [];
    if (this._sheetHist) {
      this._sheetHist = false;
      if (back && history.state?.ecSheet) history.back();
    }
    this.shadowRoot.getElementById("sheetwrap").innerHTML = "";
    this._syncModal();
    this._map?.setSelected(null);
    this._ribbons?.setSelected(null);
    if (restore && k) this.shadowRoot.querySelector(`:is(#map,#nwf,#nwu,.nwb,#ribbons,#today,#day,#balance,#ahead,#devices,#plant,#review,#whatif,#prepay) [data-k="${CSS.escape(k)}"]`)?.focus({ preventScroll: true });
  }

  // Phone: pull the sheet down to close it. Starts on the header or on the content when that is scrolled to the top.
  _swipeSheet(signal) {
    const root = this.shadowRoot;
    let st = null;
    const sheetOf = (e) => e.composedPath().find((n) => n.nodeType === 1 && (n.classList.contains("sheet") || (this._v2 && n.id === "npanel")));
    root.addEventListener("touchstart", (e) => {
      st = null;
      if (!(this._sheetK || this._nOpen) || !this._covers.matches || e.touches.length !== 1) return;
      const sheet = sheetOf(e);
      if (!sheet) return;
      const path = e.composedPath();
      if (path.some((n) => n.nodeType === 1 && (n.tagName === "svg" || n.tagName === "INPUT" || n.tagName === "SELECT" || n.tagName === "TEXTAREA"))) return;
      const sbd = sheet.querySelector(".sbd") || sheet; // the notices scroll as a whole
      if (path.includes(sbd) && sbd.scrollTop > 0) return;
      st = { sheet, y: e.touches[0].clientY, x: e.touches[0].clientX, dy: 0, drag: false, t: Date.now() };
    }, { passive: true, signal });
    root.addEventListener("touchmove", (e) => {
      if (!st) return;
      const dy = e.touches[0].clientY - st.y, dx = e.touches[0].clientX - st.x;
      if (!st.drag) {
        if (dy < 0 || Math.abs(dx) > Math.abs(dy)) { if (Math.abs(dx) > 8 || dy < -8) st = null; return; }
        if (dy < 8) return;
        st.drag = true;
        st.sheet.style.animation = "none";
        st.sheet.style.transition = "none";
      }
      e.preventDefault();
      st.dy = Math.max(0, dy);
      st.sheet.style.transform = `translateY(${st.dy}px)`;
    }, { passive: false, signal });
    const end = () => {
      if (!st) return;
      const { sheet, dy, drag, t } = st;
      st = null;
      if (!drag) return;
      const fast = dy / Math.max(1, Date.now() - t) > 0.5;
      if (dy > sheet.offsetHeight * 0.3 || (fast && dy > 40)) {
        sheet.style.transition = "transform .18s ease-in";
        sheet.style.transform = "translateY(110%)";
        setTimeout(() => {
          if (sheet.id === "npanel") { sheet.removeAttribute("style"); this._notices(false); } else if (sheet.isConnected) this._closeSheet();
        }, 170);
      } else {
        sheet.style.transition = "transform .2s cubic-bezier(.2,.8,.2,1)";
        sheet.style.transform = "";
      }
    };
    root.addEventListener("touchend", end, { signal });
    root.addEventListener("touchcancel", end, { signal });
  }

  // While the sheet is open (a dialog on the desktop too), the page behind it is out of reach for keyboard and screen readers.
  _syncModal() {
    const sheet = this.shadowRoot.querySelector(".sheet"), on = !!sheet, dw = this.shadowRoot.getElementById("dw");
    // The detail frame of the tiles is modal too; a sheet opened from inside it goes on top of it.
    this.shadowRoot.querySelectorAll("header,.pgs,main,.bnav").forEach((el) => el.toggleAttribute("inert", on || (dw && !dw.hidden)));
    dw?.toggleAttribute("inert", on);
    if (on) sheet.setAttribute("aria-modal", "true"); else sheet?.removeAttribute("aria-modal");
  }

  get _covers() { return (this._coversMq ??= matchMedia("(max-width:1000px)")); }

  // A group's colour name for `var(--…)`: its own colour, lightened in the dark theme through --gl, or the consumer colour.
  _groupColor(g) {
    const name = `gc-${String(g.id).replace(/[^a-z0-9_-]/gi, "")}`;
    if (!/^#[0-9a-f]{6}$/i.test(g.color || "")) { this.style.removeProperty(`--${name}`); return "use"; }
    this.style.setProperty(`--${name}`, `color-mix(in srgb,${g.color} calc(100% - var(--gl,0%)),#fff)`);
    return name;
  }

  _station(k) { return this._stationBy((s) => s.k === k); }

  // One storage by its key ("bat", "bal~bk2"), as it is now.
  _store(k) { return storesOf(this._data).find((x) => x.k === k); }
  _storeName(k) { const x = this._store(k), kind = k.slice(0, 3); return x && (x.many || (kind === "bal" && x.b.named)) ? x.b.name : t(`n.${kind}`); }
  // The automation of a home battery.
  _houseBat(id) { const h = this._data?.house; return id ? h?.batteries?.[id] : h?.battery; }

  // What the search finds: the devices behind the pages (each opens its sheet), the pages and settings, and actions.
  _searchEntries() {
    const d = this._shown || this._data, admin = !!this._hass?.user?.is_admin, out = [];
    const open = (k) => () => this._openSheet(k);
    if (d?.snapshot && this._shown) {
      const m = this._stations(this.clientWidth < 640);
      this._model ??= m;
      const walk = (list, group) => list.forEach((s) => {
        if (s.label && !s.more) out.push({ group: "devices", label: s.label, sub: [group, s.na ? "" : this._fmt(s.value)].filter(Boolean).join(" · "), keys: [s.id], icon: tileIcon(s.icon), searchOnly: true, run: open(s.k) });
        if (s.members) walk(s.members, s.label);
      });
      walk([...m.sources, ...m.consumers], "");
      out.push({ group: "devices", label: t("n.house"), sub: t("tiles.distribution"), icon: tileIcon("house"), searchOnly: true, run: open("house") });
    }
    for (const x of d?.appliances || []) out.push({ group: "devices", label: x.name, sub: t("ap.title"), keys: [x.id], icon: tileIcon("washer"), searchOnly: true, run: () => this._go("planen") });
    for (const [tab, name, ic] of [...TABS, ["einstellungen", "settings", "gear"]]) {
      if (tab === "auto" && !d?.ev) continue;
      out.push({ group: "pages", label: t(name), icon: uiIcon(ic, 17), run: () => this._go(tab) });
    }
    for (const id of this._settings.pages) out.push({ group: "pages", label: pageName(t, id), keys: ["sun", "loads", "forecast", "archive", "voice", "notify"].includes(id) ? [t(`set.find.${id}`)] : [], sub: t("settings"), icon: uiIcon("gear", 17), searchOnly: true, run: () => this._go(SETTINGS_SEG, pageSeg(id)) });
    if (this._hist?.forecast?.load_course) out.push({ group: "pages", label: t("lc.title"), sub: t("tab.plan"), keys: [t("lc.row")], icon: uiIcon("gauge", 17), searchOnly: true, run: open(COURSE_KEY) });
    if (this._v2 && d?.light) out.push({ group: "pages", label: t("lt.title"), sub: t("tab.now"), keys: [t("lt.find")], icon: tileIcon("light"), searchOnly: true, run: open("light") });
    if (this._v2 && d?.consumers?.length) out.push({ group: "pages", label: t("dc.title"), sub: t("tab.balance"), keys: [t("dc.find")], icon: tileIcon("plug"), searchOnly: true, run: () => this._go("bilanz", "geraetecheck") });
    if (this._v2 && d && this._base?.available !== false) out.push({ group: "pages", label: t("bl.title"), sub: t("dc.title"), keys: [t("bl.find")], icon: tileIcon("plug"), searchOnly: true, run: () => this._go("bilanz", "dauerverbrauch") });
    if (this._v2 && d?.price != null && !d.snapshot?.estimated) out.push({ group: "pages", label: t("why.title.yesterday"), sub: t("tab.balance"), keys: [t("why.find")], icon: uiIcon("euro", 17), searchOnly: true, run: () => this._openWhy() });
    if (this._v2 && d && this._hasPlant() && this._plant?.available !== false) out.push({ group: "pages", label: t("pc.title"), sub: t("tab.balance"), keys: [t("pc.find")], icon: tileIcon("roof"), searchOnly: true, run: () => this._go("bilanz", "anlagencheck") });
    if (this._v2 && d?.ev?.schedule) out.push({ group: "pages", label: t("cc.title"), sub: t("tab.car"), keys: [t("cc.find")], icon: uiIcon("car", 17), searchOnly: true, run: () => this._go("auto", "auto-check") });
    if (this._v2 && d && this._revs?.now?.data?.available !== false) out.push({ group: "pages", label: t("rv.title"), sub: t("tab.balance"), keys: [t("rv.find")], icon: uiIcon("star", 17), searchOnly: true, run: () => { this._revYear = null; this._go("bilanz", "jahresrueckblick"); } });
    if (this._v2 && d?.sources?.pv?.length && this._ww?.data?.available !== false) out.push({ group: "pages", label: t("ww.title"), sub: t("tab.balance"), keys: [t("ww.find")], icon: tileIcon("bat"), searchOnly: true, run: () => this._go("bilanz", "was-waere-wenn") });
    if (this._v2 && d && this._pp?.available !== false) out.push({ group: "pages", label: t("pp.title"), sub: t("tab.balance"), keys: [t("pp.find")], icon: uiIcon("card", 17), searchOnly: true, run: () => this._go("bilanz", "abschlag") });
    if (this._v2 && d?.away && (d.away.period || d.away.last || admin)) out.push({ group: "pages", label: t("aw.row"), sub: t("tab.plan"), keys: [t("aw.find")], icon: uiIcon("bag", 17), searchOnly: true, run: () => (d.away.period || d.away.last ? this._openSheet(d.away.period ? "away" : "away:sum") : this._editAway()) });
    const act = (key, icon, run, extra = {}) => out.push({ group: "actions", label: t(`pal.a.${key}`), icon: uiIcon(icon, 17), run, ...extra });
    act("notices", "bell", () => this._notices(true));
    if (document.fullscreenEnabled) act("full", "expand", () => this._toggleFull());
    act(this._v2 ? "classic" : "v2", "spark", () => this._setDesign(this._v2 ? "classic" : "v2"), { keys: ["design"] });
    if (admin) act("integration", "arrow", () => { history.pushState(null, "", "/config/integrations/integration/home_energy_center"); window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } })); }, { keys: ["integration"] });
    return out;
  }

  _search() {
    if (this.shadowRoot.querySelector("dialog.pal")) return;
    if (this._nOpen) this._notices(false);
    openPalette(this.shadowRoot, this._searchEntries(), {
      ask: (text) => this._hass.callWS({ type: "home_energy_center/questions", text }),
      go: (key) => this._goAnswer(key),
      list: async () => {
        const r = await askList(this._hass);
        return r.on ? r.list.map((x) => ({ group: "questions", label: x.q, icon: askIcon(x), fill: x.q })) : [];
      },
    });
  }

  // The costs of yesterday: its day in the balance, with their window open.
  _openWhy() {
    this._go("bilanz");
    this._per = "day"; this._off = 1; this._cal = null;
    this._renderPeriod();
    this._openSheet(`why:${this._haNow(-1).date}`);
  }

  // Where the panel shows more about an answer.
  _goAnswer(key) {
    if (key === "now" && this._v2 && this._data?.light) this._openSheet("light");
    else if (key === "cost") this._go("bilanz");
    else if (key === "why") this._openWhy();
    else if (key === "car") this._go("auto");
    else if (["start", "sun"].includes(key)) this._go("planen");
    else if (key === "power" && this._shown) this._openSheet("house");
    else this._go("");
  }

  _stationBy(match) {
    const m = this._model;
    if (!m) return null;
    const find = (list) => {
      for (const s of list) { const hit = match(s) ? s : s.members && find(s.members); if (hit) return hit; }
      return null;
    };
    return find([...m.sources, ...m.consumers]);
  }

  // The sheet a notice is about, when it names one device or storage: the notice's title then opens it.
  _noticeKey(kind, x) {
    const p = x.p || {};
    const own = (k) => (this._station(k) ? k : null);
    if (kind === "event" && x.id.startsWith("base_")) return this._v2 ? "baseload" : null;
    if (kind === "event") return /^ba[tl]_/.test(x.id) ? own(this._evStore(x)) : /^(ev_|sched_)/.test(x.id) && x.id !== "ev_foreign" ? own(p.box ? `ev~${p.box}` : "ev") : null;
    if (x.id === "device_more") return this._v2 ? `dev:${p.id}` : null;
    if (x.id === "plant_less") return this._v2 ? `plant:${p.id}` : null;
    if (x.id === "car_odd") return this._v2 ? `cc:${p.kind}:${p.box}` : null;
    if (x.id === "prepay") return this._v2 ? "prepay" : null;
    if (kind === "tip") return x.id === "long_run" ? this._stationBy((s) => s.id && s.id === p.id)?.k || null : x.id === "base_high" || x.id === "usage_high" ? "td:house" : null;
    // The car: its sheet on "Jetzt" when it has one there, else its page ("tab:auto"); an old level always leads to the page.
    if (x.id === "soc_old") return "tab:auto";
    if (x.id === "ev_over_max") return own("ev") || "tab:auto";
    if (x.id === "pv_huge") return "td:pv";
    if (x.id === "storage_full_charging" || x.id === "battery_fault") return this._stationBy((s) => s.label === p.name)?.k || null;
    return null;
  }

  // The storage an event is about. "box": which one of several; home batteries with a name report like the balcony's.
  _evStore(e) {
    const id = e.p?.box || "";
    return id === "battery" ? "bat" : /^bat\d/.test(id) ? `bat~${id}` : `${e.id.slice(0, 3)}${id ? `~${id}` : ""}`;
  }

  // A further wallbox's event says which one: its car as "Auto · Garage", else the wallbox in front.
  _evText(e) {
    const p = e.p || {};
    if (!p.wb) return t(`ev.${e.id}`, p);
    if (["ev_charged", "ev_plug", "ev_foreign", "ev_stalled"].includes(e.id)) return t(`ev.${e.id}`, { ...p, name: `${p.name || t("n.car")} · ${p.wb}` });
    return `${p.wb}: ${t(`ev.${e.id}`, p)}`;
  }

  _noticeLink(k, inner) {
    return k ? `<button type="button" class="nlk" data-act="nopen" data-k="${esc(k)}">${inner}</button>` : inner;
  }

  _chart(series, c, name = "", key = "sheet") {
    if (!series) return "";
    this._loadFine();
    series = this._fineSeries(series) || series;
    const svg = spark(series, c, false, false, key);
    if (!svg) return "";
    this._hv[key] = this._seriesHv(series, c, name);
    const n = series.hourly?.length ?? series.v.length, a = series.first ?? 0;
    return `${svg}<div class="axis">${[a, a + Math.floor(n / 2), a + n].map((h) => `<span>${esc(t("hour", { h }))}</span>`).join("")}</div>`;
  }

  // Energy so far today from the hourly means before the current hour (W·h → kWh).
  _todayKwh(series) {
    if (!series?.today || series.today.length < 2) return null;
    return series.today.slice(0, -1).reduce((a, x) => a + (x ?? 0), 0) / 1000;
  }

  // Where a part of a mix leads: the sheet of that source or sink ("to" is pv, bat, grid, feed or house); not to the sheet that is open.
  _target(to) {
    if (!to) return null;
    if (to.includes(":")) return to !== this._sheetK ? to : null; // a full sheet key, e.g. "pt:pv" of the balance
    const own = (k) => (this._station(k) ? k : null);
    const k = { pv: "td:pv", house: "td:house", feed: "td:feed", grid: own("grid") || "td:grid", bat: own("bat") || own("bal") || this._stationBy((s) => isStore(s.k))?.k || "td:bat" }[to];
    return k && k !== this._sheetK ? k : null;
  }

  // The parts of a mix (bar and legend, or the arrows); a part with a "to" opens that sheet.
  _mix(parts, trace = false) {
    const tot = parts.reduce((a, p) => a + p.w, 0);
    if (!(tot > 0)) return "";
    const open = (p, tag, inner, cls = "") => {
      const k = this._target(p.to);
      return k ? `<button type="button" class="lk ${cls}" data-act="station" data-k="${esc(k)}">${inner}</button>` : `<${tag}${cls ? ` class="${cls}"` : ""}>${inner}</${tag}>`;
    };
    if (trace) return `<div class="mix-trace">${parts.filter((p) => p.w > 0).map((p) => open(p, "div",
      `<span>${esc(p.n)}</span><svg viewBox="0 0 40 12" preserveAspectRatio="none" style="--c:var(--${p.c})" aria-hidden="true">
        <path d="M1 6H38M32 2L38 6L32 10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
      </svg><b>${esc(this._fmt(p.w))}</b>`, "tr")).join("")}</div>`;
    return `<div class="mixbar" role="img" aria-label="${esc(parts.filter((p) => p.w > 0).map((p) => `${p.n} ${Math.round(p.w / tot * 100)} %`).join(", "))}">${parts.map((p) => `<i style="flex-grow:${p.w};background:var(--${p.c})"></i>`).join("")}</div>`
      + `<div class="mixl">${parts.map((p) => open(p, "span", `<i style="--c:var(--${p.c})"></i>${esc(p.n)} <b>${Math.round(p.w / tot * 100)} %</b>`)).join("")}</div>`;
  }

  // A group's kWh (exact once every device has a counter) and its devices, each opening its own sheet.
  _groupFigures(st, d, kwh) {
    const counted = st.members.map((m) => (d.hour ? null : this._hist?.consumer_energy?.[m.id])), have = counted.filter(Boolean);
    const sum = (key) => have.reduce((a, x) => a + (x[key] || 0), 0), all = have.length === st.members.length;
    const part = all ? "" : t("grp.counted", { a: have.length, b: st.members.length });
    const stats = (all ? this._stat(t("sh.soFar"), this._kwh(sum("today"), 2), this._money(sum("today_eur"))) : kwh != null ? this._stat(t("sh.soFar"), this._kwh(kwh, 2)) : "")
      + (have.length ? this._stat(t("sh.month"), this._kwh(sum("month")), part || this._money(sum("month_eur"))) : "");
    return `<div class="stats">${stats}</div><h4>${esc(t("sh.contains"))}</h4>${this._memberRows(st, d, counted)}`;
  }

  // The devices of a group or of "Weitere", each opening its own sheet.
  _memberRows(st, d, counted = st.members.map((m) => (d.hour ? null : this._hist?.consumer_energy?.[m.id]))) {
    const top = Math.max(1, ...st.members.map((m) => m.value));
    const rows = st.members.map((m, i) => ({ m, n: counted[i] })).sort((a, b) => b.m.value - a.m.value || (b.n?.month || 0) - (a.n?.month || 0))
      .map(({ m, n }) => `<li><button type="button" data-act="station" data-k="${esc(m.k)}"><span class="ic">${icon(m.icon)}</span><span class="nm">${esc(m.label)}</span><b>${esc(m.na ? "–" : this._fmt(m.value))}</b>`
        + `<span class="bar" aria-hidden="true"><i style="width:${(Math.max(0, m.value) / top * 100).toFixed(1)}%"></i></span>`
        + (n ? `<small>${esc(t("set.cm.today", { v: this._kwh(n.today) }))} · ${esc(t("set.g.month", { v: this._kwh(n.month, 0) }))}</small>` : "") + "</button></li>").join("");
    return `<ul class="gmembers" style="--c:var(--${st.c})">${rows}</ul>`;
  }

  // How the solar forecast is tuned to the own system (or that it will be).
  _calNote(f) {
    if (!f?.has_solar_forecast) return "";
    const c = f.calibration;
    const now = f.live != null && Math.abs(f.live - 1) >= 0.05 ? esc(t(f.live < 1 ? "tl.note.liveLess" : "tl.note.liveMore", { p: `${Math.round(Math.abs(f.live - 1) * 100)} %` })) : "";
    return (c?.factor != null ? esc(t("tl.note.cal", { p: `${Math.round(c.factor * 100)} %`, days: c.days })) : esc(t("tl.note.calSoon"))) + (f.snow?.length ? esc(t("tl.note.snow", { n: f.snow.length })) : "") + now;
  }

  // The load forecast by the kind of day, then moved by tomorrow's temperature, each said once it is worth a word.
  _tempNote(f) {
    const d = f?.temp?.tomorrow;
    return this._kindNote(f) + (d == null || Math.abs(d) < 0.5 ? "" : esc(t(d > 0 ? "tl.note.colder" : "tl.note.milder", { kwh: Math.abs(d) })));
  }

  _typed(f) {
    return Boolean(f?.profile?.today?.kind || f?.profile?.tomorrow?.kind);
  }

  _kindNote(f) {
    const say = (p) => (p?.kind ? t(`tl.note.${p.kind}`, { n: p.days }) : null);
    const today = say(f?.profile?.today), tomorrow = say(f?.profile?.tomorrow);
    return today || tomorrow ? esc(t("tl.note.kind", { today, tomorrow })) : "";
  }

  // What a tile's sheet is about: the finished hours of a day, or the days or months of a period,
  // each as kWh by flow, with the totals the tiles show.
  _periodData(scope) {
    const h = this._hist;
    if (scope === "td" || this._per === "day") {
      const day = scope === "td" ? "today" : this._dayK, total = h?.totals?.[day];
      if (!total) return null;
      const hours = h.hours.filter((e) => e.kind === "past" && this._dayKey(e.day) === day && e.snapshot);
      const sys = this._data?.sources?.pv || [];
      const rows = hours.map(({ snapshot: s, pv }) => ({ ...Object.fromEntries(Object.entries({
        sun: "pv_to_house", bat: "battery_to_house", grid: "grid_to_house", exp: "grid_export", pv: "pv_total",
        house: "house", imp: "grid_import", bat_in: "battery_charge", bat_out: "battery_discharge", ev: "ev",
      }).map(([k, from]) => [k, (s[from] || 0) / 1000])), ...(sys.length > 1 && pv ? { pv_by: Object.fromEntries(sys.map((u, i) => [u.id, Math.max(0, pv[i] || 0) / 1000])) } : {}) }));
      const label = (i) => t("hour", { h: hours[i].hour });
      // With several wallboxes each car of the day from its hours, its own power as the hour's mix gives it.
      const cars = this._raw?.evs ? this._cars().map((ev) => ev.box || "") : null, by = cars && Object.fromEntries(cars.map((k) => [k, { kwh: 0, own: 0, cost: 0 }]));
      if (by) for (const e of hours) {
        const g = e.snapshot.mix?.grid ?? 1;
        for (const k of cars) { const v = (this._carW(e, k) || 0) / 1000; by[k].kwh += v; by[k].own += v * (1 - g); by[k].cost += v * g * (e.price || 0); }
      }
      const evBy = by && Object.fromEntries(cars.map((k) => [k, { kwh: by[k].kwh, sun: by[k].kwh > 0.05 ? by[k].own / by[k].kwh : null, cost_eur: by[k].cost }]));
      return { total: evBy ? { ...total, ev_by: evBy } : total, rows, label, unit: "Hour", cost: total.cost_eur, devices: day === "today" ? "today" : null,
        title: t(`day.${day}`), axis: hours.length > 2 ? [0, Math.floor(hours.length / 2), hours.length - 1] : hours.map((_, i) => i) };
    }
    const b = this._bal, { p: total, label: pl } = this._balPart() || {};
    if (!total) return null;
    let series = total.series || [], byMonth = this._per === "year";
    // A year with only this month so far shows this month's days, as the chart above the tiles does.
    if (byMonth && !this._off && series.length <= 1 && b.month?.series) { series = b.month.series; byMonth = false; }
    const label = (i) => new Date(`${series[i].k}${byMonth ? "-01" : ""}T12:00:00`).toLocaleDateString(this._lang, byMonth ? { month: "long" } : { day: "numeric", month: "short" });
    return { total, rows: series, label, unit: byMonth ? "Month" : "Day", cost: total.import_cost_eur, devices: this._per === "month" && !this._off ? "month" : null,
      title: pl.length === 4 ? pl : new Date(`${pl}-01T12:00:00`).toLocaleDateString(this._lang, pl.slice(0, 4) === b.year_label ? { month: "long" } : { month: "long", year: "numeric" }),
      axis: series.length > 2 ? [0, Math.floor((series.length - 1) / 2), series.length - 1] : series.map((_, i) => i) };
  }

  // One PV system's name: the own storage's modules, the balcony plant or what it is called.
  // The tile of a PV system, when the map has one: its name then opens that sheet.
  // The balcony modules have no tile of their own: they belong to the storage's tile.
  _pvKey(i) {
    if (i < 0) return null;
    if (this._station(`pv${i}`)) return `pv${i}`;
    const p = this._data?.sources?.pv?.[i], k = p?.store ? `bal~${p.store}` : "bal";
    return p?.balcony && this._station(k) ? k : null;
  }
  _pvOpen(i, inner) { const k = this._pvKey(i); return k ? `<button type="button" class="lk" data-act="station" data-k="${k}">${inner}</button>` : inner; }

  _pvLabel(p) {
    if (p.store != null) return p.own ? t("n.modsOf", { n: p.name }) : p.name; // one of several balcony plants
    return p.own ? t("n.bankPv") : p.balcony && !p.named ? t("n.bal") : p.name;
  }

  // Each car of a period with several wallboxes, most first: its kWh, share, own power and the cost of its grid part.
  // Each row opens the Auto tab with that wallbox.
  _evParts(p, kwh) {
    const by = p.ev_by, cars = this._raw?.evs ? this._cars() : [];
    if (!by || cars.length < 2) return "";
    const parts = cars.map((ev) => ({ ev, c: by[ev.box || ""] })).filter((u) => u.c && u.c.kwh >= 0.05).sort((a, b) => b.c.kwh - a.c.kwh);
    if (!parts.length) return "";
    const top = parts[0].c.kwh, all = parts.reduce((a, u) => a + u.c.kwh, 0);
    return `<h4>${esc(t("pt.evParts"))}</h4><ul class="gmembers">${parts.map(({ ev, c }) => {
      const name = ev.box ? this._boxName(ev) : ev.name || this._boxName(ev);
      const note = [parts.length > 1 ? this._pc(c.kwh / all) : "", c.sun != null ? t("pt.evOwn", { p: this._pc(c.sun) }) : "", c.cost_eur > 0.005 ? this._money(c.cost_eur) : ""].filter(Boolean).join(" · ");
      return `<li style="--c:var(--ev)"><button type="button" data-act="goto" data-tab="auto" data-wb="${esc(ev.box || "")}"><span class="ic">${icon("car")}</span><span class="nm">${esc(name)}</span><b>${esc(kwh(c.kwh))}</b>`
        + `<span class="bar" aria-hidden="true"><i style="width:${(c.kwh / top * 100).toFixed(1)}%"></i></span><small>${esc(note)}</small></button></li>`;
    }).join("")}</ul>`;
  }

  // A PV system's colour: the first three have their own, the rest share a grey.
  _pvColor(i) {
    return ["pv", "pv2", "pv3"][i] || "pvx";
  }

  // The sun of one bar split by PV system: `vals` in the order of the systems (kWh), scaled to `total` so the bar keeps its height.
  // Null with one system or without a split; what the systems do not account for stands as "not split".
  _pvParts(systems, vals, total) {
    if (!systems || systems.length < 2) return null;
    const raw = systems.map((_, i) => Math.max(0, vals[i] || 0)), sum = raw.reduce((a, b) => a + b, 0);
    if (!(sum > 0)) return null;
    const k = total > 0 && sum > total ? total / sum : 1, parts = [];
    let rest = 0;
    raw.forEach((v, i) => {
      const c = this._pvColor(i), v2 = v * k;
      const last = parts[parts.length - 1];
      if (c === "pvx" && last?.c === "pvx") { last.v += v2; last.n = (last.n || 1) + 1; return; }
      parts.push({ c, l: this._pvLabel(systems[i]), v: v2, n: 1 });
    });
    parts.forEach((q) => { if (q.n > 1) q.l = t("chart.others", { n: q.n }); });
    if (total > sum * k + Math.max(0.005, total * 0.03)) rest = total - sum * k;
    if (rest > 0) parts.push({ c: "pvx", l: t("chart.unsplit"), v: rest });
    return parts;
  }

  // The same in the V2 design: a sentence, the chart, then one row per figure. hints: what the parts leave out.
  _periodV2(kind, x, { scope, chart, one, kwh, hints }) {
    const { total: p, rows, label } = x, key = { pv: "pv", bat: "bat_out", grid: "imp", feed: "exp", house: "house", ev: "ev" }[kind];
    const best = rows.reduce((a, r, i) => ((r[key] || 0) > (a < 0 ? 0 : rows[a][key]) ? i : a), -1), m = rows.length ? rows.reduce((a, r) => a + (r[key] || 0), 0) / rows.length : 0;
    const peak = best >= 0 && { n: t("ahead.peak"), s: label(best), v: this._kwh(rows[best][key], 1) }, mean = m > 0 && { n: t(`pt.per${x.unit}`), v: this._kwh(m, x.unit === "Hour" ? 2 : 1) };
    const sum = (k) => rows.reduce((a, r) => a + (r[k] || 0), 0), sys = this._data?.sources?.pv || [];
    if (kind === "pv") {
      const by = p.pv_by, parts = by ? sys.map((s, i) => ({ n: s.name, c: this._pvColor(i), w: by[s.id] || 0, v: kwh(by[s.id] || 0), k: this._pvKey(i) })).filter((q) => q.w >= 0.05).sort((a, b) => b.w - a.w) : [];
      if (parts.length > 1 && p.pv_kwh - parts.reduce((a, q) => a + q.w, 0) > Math.max(1, p.pv_kwh * 0.03)) hints.push(t("pt.pvPartsGap"));
      const split = chart((r) => ({ sun: r.pv || 0, parts: this._pvParts(sys, sys.map((u) => r.pv_by?.[u.id]), r.pv) }), { own: false, single: ["pv", "bal.pv"] });
      return periodBody(this, kind, kwh(p.pv_kwh), { chart: split || one("pv"), list: [p.self_consumption != null && p.pv_kwh > 0.05 && { n: t("v2.quota"), s: t("v2.quotaWhat"), v: this._pc(p.self_consumption) }, ...(parts.length > 1 ? parts : []), mean, peak] });
    }
    if (kind === "house") {
      const leaves = (c) => (c.members ? c.members.flatMap(leaves) : [c]);
      const used = x.devices ? (this._model?.consumers || []).flatMap(leaves).map((c) => ({ c, n: this._hist?.consumer_energy?.[c.id] })).filter((u) => u.n?.[x.devices] >= 0.005).sort((a, b) => b.n[x.devices] - a.n[x.devices]) : [];
      const f = p.house_kwh / ((sum("sun") + sum("bat") + sum("grid")) || 1);
      return periodBody(this, kind, kwh(p.house_kwh), { chart: chart((r) => ({ sun: r.sun || 0, bat: r.bat || 0, grid: r.grid || 0 })),
        mix: [["n.sun", "pv", "sun"], ["n.bat", "bat", "bat"], ["n.grid", "grid", "grid"]].map(([n, c, k]) => ({ n: t(n), c, w: sum(k) * f, v: kwh(sum(k) * f), to: `${scope}:${c}` })),
        list: [p.self_sufficiency != null && { n: t("v2.aut"), s: t("v2.autWhat"), v: this._pc(p.self_sufficiency) }, mean, peak],
        after: deviceRows(t(x.devices === "today" ? "pt.devToday" : "pt.devMonth"), used.map(({ c, n }) => ({ n: c.label, k: c.k, v: this._kwh(n[x.devices], 2), u: this._money(n[`${x.devices}_eur`]) }))) });
    }
    const eur = kind === "grid" ? x.cost : kind === "feed" ? p.feed_in_eur : kind === "ev" ? p.ev_cost_eur : null;
    if (kind === "ev" && (!p.ev_by || this._cars().length < 2) && this._raw?.evs && p.ev_kwh > 0.05) hints.push(t("pt.evPartsGap"));
    const total = { bat: p.battery_out_kwh, grid: p.grid_import_kwh, feed: p.grid_export_kwh, ev: p.ev_kwh }[kind] || 0;
    return periodBody(this, kind, (kind === "ev" ? this._evMin(p) : "") + kwh(total), {
      sub: kind === "ev" ? this._evWithout(p) : "",
      chart: kind === "bat" ? chart((r) => ({ sun: r.bat_out || 0, exp: r.bat_in || 0 }), { own: false, single: ["bat", "bal.batOut"], down: ["bat-load", "pt.charged"] }) || `<p class="sub">${esc(t("pt.none"))}</p>` : one(key),
      list: [kind === "bat" && { n: t("pt.charged"), v: kwh(p.battery_in_kwh || 0) }, eur != null && { n: t(kind === "feed" ? "pt.earned" : "pt.cost"), s: kind !== "ev" && eur > 0 && total > 0.5 ? `${this._ct(eur / total)} ${t("ahead.perKwh")}` : "", v: this._money(eur) }, mean, peak],
      after: kind === "ev" ? this._evParts(p, kwh) : "" });
  }

  // The detail behind a tile of "today so far" (td) or of the balance (pt).
  _periodSheet(scope, kind) {
    const x = this._periodData(scope);
    if (!x) return null;
    const { total: p, rows, label } = x;
    const [ic, col, name] = {
      pv: ["sun", "pv", "bal.pv"], bat: ["bat", "bat", "bal.batOut"], grid: ["grid", "grid", "n.gridIn"], feed: ["grid", "ret", "n.feedIn"],
      house: ["house", "accent", "ahead.use"], ev: ["car", "ev", "bal.ev"],
    }[kind];
    const stats = (list) => `<div class="stats">${list.filter(Boolean).join("")}</div>`;
    const kwh = (v) => this._kwh(v, v < 100 ? 1 : 0);
    const chart = (item, opts = {}) => this._bars(rows.map((r) => ({ sun: 0, bat: 0, grid: 0, exp: 0, fc: false, ...item(r) })),
      { marks: x.axis.map((i) => ({ i, label: label(i), mid: true })), key: "ahsheet", tip: label, ...opts });
    // The strongest hour, day or month, and the mean of them.
    const figures = (key) => {
      const best = rows.reduce((a, r, i) => ((r[key] || 0) > (a < 0 ? 0 : rows[a][key]) ? i : a), -1);
      return best < 0 ? [] : [this._stat(t("ahead.peak"), this._kwh(rows[best][key], 1), label(best))];
    };
    // The mean per hour, day or month: the line under the first tile.
    const mean = (key) => {
      const m = rows.length ? rows.reduce((a, r) => a + (r[key] || 0), 0) / rows.length : 0;
      return m > 0 ? `${t(`pt.per${x.unit}`)}: ${this._kwh(m, x.unit === "Hour" ? 2 : 1)}` : "";
    };
    const one = (key) => chart((r) => ({ sun: r[key] || 0 }), { own: false, single: [col, name] }) || `<p class="sub">${esc(t("pt.none"))}</p>`;
    let body = "";
    const hints = [];
    if (this._v2) body = this._periodV2(kind, x, { scope, chart, one, kwh, hints });
    else if (kind === "pv") {
      const systems = this._data?.sources?.pv || [];
      const split = chart((r) => ({ sun: r.pv || 0, parts: this._pvParts(systems, systems.map((u) => r.pv_by?.[u.id]), r.pv) }), { own: false, single: [col, name] });
      body = (split || one("pv")) + stats([this._stat(t("bal.pv"), kwh(p.pv_kwh), mean("pv")),
        p.self_consumption != null && p.pv_kwh > 0 ? this._stat(t("pt.selfUse"), this._pc(p.self_consumption)) : "", ...figures("pv")]);
      // Each PV system's part, most first (the roof, the balcony plant): only when there are several.
      const sys = this._data?.sources?.pv || [], by = p.pv_by;
      const parts = by ? sys.map((s) => ({ s, v: by[s.id] || 0 })).filter((u) => u.v >= 0.05).sort((a, b) => b.v - a.v) : [];
      if (parts.length > 1) {
        const top = parts[0].v, known = parts.reduce((a, u) => a + u.v, 0);
        body += `<h4>${esc(t("pt.pvParts"))}</h4><ul class="gmembers">${parts.map(({ s, v }) => `<li style="--c:var(--${this._pvColor(sys.indexOf(s))})"><${this._pvKey(sys.indexOf(s)) ? `button type="button" data-act="station" data-k="${this._pvKey(sys.indexOf(s))}"` : 'div class="gm"'}><span class="ic">${icon(ICONS[s.sym] ? s.sym : guessPv(s.name, s.id))}</span><span class="nm">${esc(s.name)}</span><b>${esc(kwh(v))}</b>`
          + `<span class="bar" aria-hidden="true"><i style="width:${(v / top * 100).toFixed(1)}%"></i></span><small>${esc(this._pc(v / known))}</small></${this._pvKey(sys.indexOf(s)) ? "button" : "div"}></li>`).join("")}</ul>`
        ;
        if (p.pv_kwh - known > Math.max(1, p.pv_kwh * 0.03)) hints.push(t("pt.pvPartsGap"));
      }
    } else if (kind === "bat") {
      body = (chart((r) => ({ sun: r.bat_out || 0, exp: r.bat_in || 0 }), { own: false, single: [col, name], down: ["bat-load", "pt.charged"] }) || `<p class="sub">${esc(t("pt.none"))}</p>`) + stats([this._stat(t("bal.batOut"), kwh(p.battery_out_kwh || 0), mean("bat_out")), this._stat(t("pt.charged"), kwh(p.battery_in_kwh || 0)), ...figures("bat_out")]);
    } else if (kind === "grid" || kind === "feed") {
      const feed = kind === "feed", sum = feed ? p.grid_export_kwh : p.grid_import_kwh, eur = feed ? p.feed_in_eur : x.cost;
      // Four tiles: the amount (with its mean per hour, day or month underneath), the money (with the mean price underneath), the peak.
      const key = feed ? "exp" : "imp", fig = figures(key);
      body = one(key) + stats([this._stat(t(name), kwh(sum), mean(key)),
        eur != null ? this._stat(t(feed ? "pt.earned" : "pt.cost"), this._money(eur), eur > 0 && sum > 0.5 ? `${this._ct(eur / sum)} ${t("ahead.perKwh")}` : "") : "", ...fig]);
    } else if (kind === "ev") {
      body = one("ev") + stats([this._stat(t("bal.ev"), this._evMin(p) + kwh(p.ev_kwh), [this._evWithout(p), mean("ev")].filter(Boolean).join(" · ")), p.ev_cost_eur != null ? this._stat(t("pt.cost"), this._money(p.ev_cost_eur)) : "", ...figures("ev")]);
      body += this._evParts(p, kwh);
      if ((!p.ev_by || this._cars().length < 2) && this._raw?.evs && p.ev_kwh > 0.05) hints.push(t("pt.evPartsGap"));
    } else {
      const sum = (key) => rows.reduce((a, r) => a + (r[key] || 0), 0);
      const mix = this._mix([["n.sun", "pv", "sun"], ["n.bat", "bat", "bat"], ["n.grid", "grid", "grid"]].map(([n, c, k]) => ({ n: t(n), c, w: Math.round(sum(k) * 1000), to: `${scope}:${c}` })));
      // What each device with a count used today or this month, most first.
      const leaves = (c) => (c.members ? c.members.flatMap(leaves) : [c]);
      const used = x.devices ? (this._model?.consumers || []).flatMap(leaves).map((c) => ({ c, n: this._hist?.consumer_energy?.[c.id] }))
        .filter((u) => u.n?.[x.devices] >= 0.005).sort((a, b) => b.n[x.devices] - a.n[x.devices]) : [];
      const top = used[0]?.n[x.devices] || 1;
      const list = used.map(({ c, n }) => `<li><button type="button" data-act="station" data-k="${esc(c.k)}"><span class="ic">${icon(c.icon)}</span><span class="nm">${esc(c.label)}</span><b>${esc(this._kwh(n[x.devices], 2))}</b>`
        + `<span class="bar" aria-hidden="true"><i style="width:${(n[x.devices] / top * 100).toFixed(1)}%"></i></span><small>${esc(this._money(n[`${x.devices}_eur`]))}</small></button></li>`).join("");
      body = chart((r) => ({ sun: r.sun || 0, bat: r.bat || 0, grid: r.grid || 0 }))
        + stats([this._stat(t("ahead.use"), kwh(p.house_kwh), mean("house")), p.self_sufficiency != null ? this._stat(t("pt.own"), this._pc(p.self_sufficiency)) : "", ...figures("house")])
        + (mix ? `<h4>${esc(t("sh.origin"))}</h4>${mix}` : "")
        + (list ? `<h4>${esc(t(x.devices === "today" ? "pt.devToday" : "pt.devMonth"))}</h4><ul class="gmembers">${list}</ul>` : "");
    }
    return {
      title: t(name), per: x.title, ic, col, body, hints,
      acts: scope === "td" ? [`<button type="button" class="btn" data-act="goto" data-tab="bilanz">${esc(t("tab.balance"))}</button>`] : [],
    };
  }

  // What Noxcast adds to a day: how sure the forecast is, when something shades the modules, how far off it was lately.
  _noxNotes(n, today) {
    if (!n) return [];
    const band = today ? n.today : n.tomorrow, kwh = (v) => this._kwh(v);
    const said = [
      band && band[1] - band[0] >= 0.1 ? t(today ? "nox.today" : "nox.tomorrow", { a: kwh(band[0]).replace(" kWh", ""), b: kwh(band[1]) }) : "",
      ...(today ? n.shade || [] : []).map((s) => t("nox.shade", { name: s.name, times: s.times.map(([a, b]) => `${clockText(a)}–${clockText(b)}`).join(", ") })),
      n.error ? t("nox.error", { p: n.error.percent, days: n.error.days }) : "",
    ].filter(Boolean);
    return said;
  }

  // The detail behind a tile of the outlook: a day's sun, the sunniest or the cheapest hours.
  _courseSheet() {
    return courseSheet({
      f: this._hist?.forecast, range: this._lcRange || "all", lang: this._lang, admin: !!this._hass?.user?.is_admin,
      runs: (this._data.appliances || []).filter((a) => ["planned", "due", "starting", "running"].includes(a.state)).length,
      kwh: (v) => this._kwh(v), stat: (...a) => this._stat(...a),
      hv: (k, src) => { this._hv[k] = src; }, tip: (title, rows, foot) => this._tipHtml(title, rows, foot),
    });
  }

  _aheadSheet(kind) {
    const h = this._hist;
    if (!h || h.now_index == null) return null;
    const ni = h.now_index, live = this._data.snapshot;
    const stats = (list) => `<div class="stats">${list.filter(Boolean).join("")}</div>`;
    const span = (a, b) => t("ahead.hours", { a, b: (b + 1) % 24 });
    if (kind === "today" || kind === "tomorrow") {
      const day = h.hours.map((e, i) => ({ e, s: i === ni ? live : e.snapshot, fc: i >= ni, now: i === ni })).filter(({ e }) => this._dayKey(e.day) === kind);
      if (!day.length) return null;
      const f = h.forecast, today = kind === "today";
      const fc = today ? f.today_pv_kwh : f.tomorrow_pv_kwh;
      const sum = (get) => day.reduce((a, { s }) => a + (s ? get(s) || 0 : 0), 0) / 1000;
      const pv = sum((s) => s.pv_total), house = sum((s) => s.house), toHouse = sum((s) => s.pv_to_house), toGrid = sum((s) => s.pv_to_grid);
      const peak = day.reduce((a, x) => ((x.s?.pv_total || 0) > (a?.s.pv_total || 0) ? x : a), null);
      const done = h.totals?.today?.pv_kwh, left = fc != null && done != null ? f.left_pv_kwh ?? Math.max(0, fc - done) : null;
      // With several PV systems each bar is split by system; the running hour has only the live power of each.
      const pvSys = this._data.sources?.pv || [];
      const chart = this._bars(day.map(({ e, s, fc: ahead, now }) => (s ? {
        sun: (s.pv_total || 0) / 1000, bat: 0, grid: 0, exp: 0, fc: ahead,
        parts: this._pvParts(pvSys, pvSys.map((p, i) => (now ? p.w : e.pv?.[i]) / 1000), (s.pv_total || 0) / 1000),
      } : null)), {
        axis: [0, Math.floor(day.length / 2), day.length - 1].map((i) => t("hour", { h: day[i].e.hour })), key: "ahsheet", own: false,
        tip: (i) => t("hour", { h: day[i].e.hour }),
      });
      // Into the storage is what the house did not take and did not leave for the grid.
      const mix = this._mix([["n.house", "accent", toHouse, "house"], ["n.bat", "bat", Math.max(0, pv - toHouse - toGrid), "bat"], ["n.feedIn", "ret", toGrid, "feed"]]
        .map(([n, c, w, to]) => ({ n: t(n), c, w: Math.round(w * 1000), to })));
      // With several PV systems (roof, balcony modules, ...): each one's measured hours and its forecast.
      const systems = this._data.sources?.pv || [];
      const perSystem = systems.length < 2 ? "" : (() => {
        const rows = systems.map((p, i) => {
          // The running hour counts only for its rest: what it has made so far is not known per system.
          const rest = 1 - new Date().getMinutes() / 60;
          const vals = day.map(({ e, now, fc: ahead }) => ({ w: now ? p.w : e.pv?.[i], k: now ? rest : 1, ahead }));
          const part = (ahead) => vals.filter((v) => v.ahead === ahead && v.w != null).reduce((a, v) => a + Math.max(0, v.w) * v.k, 0) / 1000;
          const known = vals.filter((v) => v.w != null);
          return { p, had: part(false), left: part(true), peak: Math.max(0, ...known.map((v) => v.w)), has: known.length > 0 };
        }).filter((x) => x.has);
        const total = rows.reduce((a, x) => a + x.had + x.left, 0);
        if (rows.length < 2 || !(total > 0)) return "";
        const label = (p) => this._pvLabel(p);
        const cols = today ? [t("sh.soFar"), t("ahead.still"), t("ahead.fcDay")] : [t("ahead.fcCol"), t("ahead.share"), t("ahead.peak")];
        const cells = (x) => (today ? [this._kwh(x.had), this._kwh(x.left), this._kwh(x.had + x.left)]
          : [this._kwh(x.left), `${Math.round(((x.had + x.left) / total) * 100)} %`, x.peak > 0 ? this._fmt(x.peak) : "–"]);
        return `<h4>${esc(t("ahead.bySystem"))}</h4><table class="ahtab"><thead><tr><th scope="col">${esc(t("ahead.system"))}</th>${cols.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>`
          + rows.map((x) => `<tr><th scope="row">${this._pvOpen(systems.indexOf(x.p), `<i class="pvdot" style="--c:var(--${this._pvColor(systems.indexOf(x.p))})"></i>${esc(label(x.p))}`)}</th>${cells(x).map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
      })();
      const figures = [
        today && done != null ? this._stat(t("sh.soFar"), this._kwh(done)) : "",
        today && left != null ? this._stat(t("ahead.still"), this._kwh(left)) : "",
        fc != null ? this._stat(t("ahead.fcDay"), this._kwh(fc)) : "",
        peak ? this._stat(t("ahead.peak"), this._fmt(peak.s.pv_total), t("hour", { h: peak.e.hour })) : "",
        !today && house > 0 ? this._stat(t("ahead.use"), this._kwh(house), t("chart.own", { p: Math.round((sum((s) => s.pv_to_house + s.battery_to_house) / house) * 100) })) : "",
        !today && house > 0 ? this._stat(t("n.gridIn"), this._kwh(sum((s) => s.grid_to_house))) : "",
      ];
      return {
        title: t(today ? "ahead.sunToday" : "ahead.sunTom"), ic: "sun", col: "pv",
        hints: [chart ? t(today ? "ahead.noteToday" : "ahead.noteTom") : "", ...this._noxNotes(f.noxcast, today)],
        body: (chart || "") + stats(figures) + perSystem + (mix ? `<h4>${esc(t("ahead.where"))}</h4>${mix}` : ""),
        acts: today ? [`<button type="button" class="btn" data-act="goto" data-tab="bilanz">${esc(t("tab.balance"))}</button>`] : [],
      };
    }
    const rows = this._aheadRows();
    const table = (part, cols) => `<table class="ahtab"><thead><tr><th scope="col">${esc(t("ahead.hour"))}</th>${cols.map(([l]) => `<th scope="col">${esc(l)}</th>`).join("")}</tr></thead><tbody>`
      + part.map((x) => `<tr><th scope="row">${esc(span(x.e.hour, x.e.hour))}</th>${cols.map(([, get]) => `<td>${esc(get(x))}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
    const when = (part) => `<p class="sub">${esc(`${t(`dayl.${this._dayKey(part[0].e.day)}`)}, ${span(part[0].e.hour, part[part.length - 1].e.hour)}`)}</p>`;
    const kwh = (w) => (w == null ? "–" : this._kwh(w / 1000));
    if (kind === "sun") {
      const win = this._sunWindow(rows), part = win ? rows.slice(win[0], win[1]) : [];
      if (!part.length) return null;
      const spare = (s) => (s ? Math.max(0, (s.pv_total || 0) - (s.house || 0)) : null);
      const sum = (get) => part.reduce((a, { s }) => a + (s ? get(s) || 0 : 0), 0);
      return {
        title: t("ahead.sunWin"), ic: "sun", col: "pv",
        hints: [t("ahead.sunNote")],
        body: when(part)
          + stats([this._stat(t("ahead.gen"), kwh(sum((s) => s.pv_total))), this._stat(t("ahead.use"), kwh(sum((s) => s.house))), this._stat(t("ahead.spare"), kwh(sum(spare))), this._stat(t("ahead.sparePeak"), this._fmt(win[2]))])
          + table(part, [[t("ahead.gen"), ({ s }) => kwh(s?.pv_total)], [t("ahead.use"), ({ s }) => kwh(s?.house)], [t("ahead.spare"), ({ s }) => kwh(spare(s))]]),
      };
    }
    const ch = h.price_curve?.cheap, dear = kind === "dear";
    if (!ch) return null;
    const pk = h.price_curve.key || "price", win = dear ? this._dearWindow(rows.map(({ e }) => e[pk] ?? null)) : [ch.start - ni, ch.end - ni, ch.avg];
    const part = win ? rows.slice(Math.max(0, win[0]), Math.max(0, win[1])) : [];
    if (!part.length) return null;
    const known = rows.map(({ e }) => e[pk]).filter((v) => v != null), mean = known.reduce((a, v) => a + v, 0) / (known.length || 1), diff = mean - win[2];
    return {
      title: t(dear ? "ahead.dear" : "ahead.cheap"), ic: "euro", col: dear ? "warnc" : "accent",
      hints: [t(dear ? "ahead.dearNote" : "ahead.cheapNote")],
      body: when(part)
        + stats([this._stat(t("ahead.avgWin"), this._ct(win[2])), known.length ? this._stat(t("ahead.avgAll"), this._ct(mean)) : "", known.length && Math.abs(diff) > 0.0005 && diff > 0 === !dear ? this._stat(t(dear ? "ahead.more" : "ahead.save"), this._ct(Math.abs(diff)), t("ahead.perKwh"), dear ? "" : "hl") : ""])
        + table(part, [[t("ahead.price"), ({ e }) => (e[pk] == null ? "–" : this._ct(e[pk]))], [t("n.gridIn"), ({ s }) => kwh(s?.grid_to_house)]]),
    };
  }

  // ic: symbol (tile or ui icon), c: colour name, bar: [[colour, share 0..1], ...].
  _kv(label, value, sub = "") {
    return `<div><dt>${esc(label)}</dt><dd><b>${esc(value)}</b>${sub ? ` ${esc(sub)}` : ""}</dd></div>`;
  }

  _stat(label, value, extra = "", cls = "", { ic = "", c = "", bar = null, open = "", to = "", d = "" } = {}) {
    const v = String(value), m = v.match(/^([≥≈~Ø−+-]?\s?[\d.,]+)\s(\S+)$/);
    const num = m ? `${esc(m[1])}<span class="u">${esc(m[2])}</span>` : esc(v);
    const sym = ic ? `<span class="si">${["euro", "bolt", "leaf", "now", "plan"].includes(ic) ? uiIcon(ic, 15) : tileIcon(ic)}</span>` : "";
    const parts = (bar || []).filter(([, x]) => x > 0.002);
    const sb = bar ? `<span class="sb" aria-hidden="true">${parts.map(([k, x]) => `<i style="flex:0 0 ${(Math.min(1, x) * 100).toFixed(1)}%;background:var(--${k})"></i>`).join("")}</span>` : "";
    const tag = open || to ? "button" : "div", act = to ? ` type="button" data-act="bview" data-k="${to}"` : open ? ` type="button" data-act="ahead" data-k="${open}" aria-haspopup="dialog"` : "";
    return `<${tag} class="stat ${cls}"${act}${c ? ` style="--c:var(--${c})"` : ""}><small>${sym}${esc(label)}${open || to ? uiIcon("chev", 16) : ""}</small><b>${num}${d ? ` <span class="dl">${esc(d)}</span>` : ""}</b>${sb}${extra ? `<em>${esc(extra)}</em>` : ""}</${tag}>`;
  }

  // What a PV system reports beyond its power: fault, status, yield, load and strings.
  // Live values only: a past hour of the timeline has none of the system's extras.
  _pvNums(d, id, series) {
    const fc = this._hist?.forecast, p = d.sources.pv.find((x) => x.id === id) || {}, live = !d.hour;
    const counted = this._hist?.pv_yield?.[id], sofar = counted?.today ?? this._todayKwh(series);
    // The forecast is the sum of all systems: this one's part only when the rest is known.
    const others = d.sources.pv.filter((x) => x.id !== id);
    const roofFc = fc?.today_pv_kwh == null || p.own || others.some((x) => !x.own) ? null
      : !others.length ? fc.today_pv_kwh : fc.today_own_pv_kwh != null ? Math.max(0, fc.today_pv_kwh - fc.today_own_pv_kwh) : null;
    const strings = live ? (p.strings || []).filter((x) => x.w != null) : [], top = Math.max(0, ...strings.map((x) => x.w));
    return { p, live, counted, sofar, roofFc, strings, top };
  }

  _pvFigures(d, id, value, peak, series) {
    const { p, live, counted, sofar, roofFc, strings, top } = this._pvNums(d, id, series);
    return (live && p.fault ? `<p class="sub pvfault">${uiIcon("warn", 16)} ${esc(t("sh.pvFault", { s: p.fault.state === "on" ? p.fault.name : p.fault.state }))}</p>` : "")
      + (live && p.status ? `<p class="sub">${esc(t("sh.pvStatus", { s: p.status }))}</p>` : "")
      + `<div class="stats">${peak > 0 ? this._stat(t("sh.peakToday"), this._fmt(peak)) : ""}${sofar != null ? this._stat(t("sh.soFar"), this._kwh(sofar), t("sh.untilNow")) : ""}${counted ? this._stat(t("sh.month"), this._kwh(counted.month, 0)) : ""}${p.peak_kw && live && value != null ? this._stat(t("sh.load"), `${Math.round((value / (p.peak_kw * 1000)) * 100)} %`, t("sh.ofPeak", { v: p.peak_kw.toLocaleString(this._lang) })) : ""}${p.peak_kw && sofar != null ? this._stat(t("sh.specific"), `${(sofar / p.peak_kw).toLocaleString(this._lang, { maximumFractionDigits: 2 })} kWh/kWp`) : ""}${roofFc != null ? this._stat(t("sh.fcToday"), this._kwh(roofFc)) : ""}</div>`
      + (strings.length ? `<h4>${esc(t("sh.strings"))}</h4><div class="stats">${strings.map((x) => this._stat(x.name, this._fmt(x.w), "", "", { c: "pv", bar: [["pv", top > 0 ? Math.max(0, x.w) / top : 0]] })).join("")}</div>` : "");
  }

  _renderSheet() {
    const wrap = this.shadowRoot.getElementById("sheetwrap");
    const k = this._sheetK, d = this._shown || this._data, s = d?.snapshot;
    if (!s) { this._closeSheet(false); return; }
    // The map builds the model only while it shows; on the other pages the sheet builds its own.
    if (this._tab && this._shown) this._model = this._stations(this.clientWidth < 640);
    const NAMES = { pv: t("n.sun"), bat: t("n.bat"), grid: t("n.grid"), idle: t("n.gridEst") };
    let title, ic, col, body = "", id = null, per = ""; // per: the period of a sheet over a time span, after the name
    const acts = [];
    let hints = []; // explanations: behind the (i) next to the title
    let editG = null; // a group the user may edit: a pen next to its name
    const big = (w, sub) => `<div class="big"><b>${esc(this._fmt(w).split(" ")[0])}</b><span>${esc(this._fmt(w).split(" ")[1] || "")}</span></div>${sub ? `<p class="sub">${esc(sub)}</p>` : ""}`;
    if (k === COURSE_KEY || k.startsWith("all:") || k.startsWith("ah:") || k.startsWith("td:") || k.startsWith("pt:") || k.startsWith("dev:") || k.startsWith("plant:") || k.startsWith("cc:") || k === "light" || k === "light:show" || k === "away" || k === "away:sum" || k.startsWith("why:")) {
      if (k.startsWith("dev:") && this._devDue()) this._loadDevices();
      if (k.startsWith("plant:") && this._plantDue()) this._loadPlant();
      if (k.startsWith("cc:")) this._loadCarCheck(k.split(":")[2]);
      const x = k === COURSE_KEY ? this._courseSheet() : k.startsWith("why:") ? whySheet(this, k.slice(4)) : k.startsWith("light") ? lightSheet(this, k.slice(6)) : k.startsWith("away") ? awaySheet(this, k.slice(5)) : k.startsWith("dev:") ? deviceSheet(this, k.slice(4)) : k.startsWith("plant:") ? plantSheet(this, k.slice(6)) : k.startsWith("cc:") ? carCheckSheet(this, k.slice(3)) : k.startsWith("all:") ? allSheet(this, k.slice(4)) : k.startsWith("ah:") ? this._aheadSheet(k.slice(3)) : this._periodSheet(k.slice(0, 2), k.slice(3));
      if (!x) { this._closeSheet(false); return; }
      ({ title, ic, col, body } = x);
      body = sheetTabs(this, k) + body;
      per = x.per || "";
      hints = (x.hints || []).filter(Boolean);
      acts.push(...(x.acts || []));
    } else if (this._v2) {
      const x = stationSheet(this, k, d);
      if (!x) { this._closeSheet(false); return; }
      ({ title, ic, col, body } = x);
      if (x.hint) hints = [x.hint];
      editG = x.group;
      acts.push(...(x.foot ? [x.foot] : []));
    } else if (k === "house") {
      title = t("tiles.distribution"); ic = "house"; col = "accent";
      const hub = this._model?.hub;
      const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
      const series = this._series((e) => e.snapshot?.house);
      const today = this._hist?.totals?.today;
      // The totals end with the last full hour.
      const upTo = (this._hist?.hours || []).reduce((a, x) => (x.kind === "past" && this._dayKey(x.day) === "today" && x.snapshot ? x.hour + 1 : a), null);
      body = (hub ? big(hub.value, [hub.label, hub.caption].filter(Boolean).join(" · "))
        + this._mix(hub.mix.map((part) => ({ ...part, n: NAMES[part.c] })), true)
        + `<h4>${esc(t("n.house"))}</h4>` : "")
        + big(s.house, t(s.estimated ? "sh.estHouse" : "sh.useNow"))
        + `<h4>${esc(t("sh.origin"))}</h4>${this._mix([{ n: NAMES.pv, c: "pv", w: mix.sun, to: "pv" }, { n: NAMES.bat, c: "bat", w: mix.battery, to: "bat" }, { n: NAMES.grid, c: s.estimated ? "idle" : "grid", w: mix.grid, to: "grid" }]) || `<p class="rest">${esc(t("sh.originUnknown"))}</p>`}`
        + (series ? `<h4>${esc(t("sh.today"))}</h4>${this._chart(series, "mute", t("ahead.use"))}` : "")
        + `<div class="stats">${today ? this._stat(t("sh.today"), this._kwh(today.house_kwh), upTo != null ? t("today.upTo", { h: t("hour", { h: upTo }) }) : "") + this._stat(t("sh.autarkyToday"), today.self_sufficiency == null ? "–" : `${Math.round(today.self_sufficiency * 100)} %`) : ""}`
        + (d.cost_rate != null ? this._stat(t(d.cost_rate < 0 ? "kpi.feedEarns" : "sh.gridCosts"), `${this._money(Math.abs(d.cost_rate))}/h`) : "")
        + (s.rest != null ? this._stat(t("n.rest"), this._fmt(this._station("rest")?.value ?? s.rest)) : "") + "</div>"
        + this._whoHtml();
    } else {
      const st = this._station(k);
      if (!st) { this._closeSheet(false); return; }
      title = st.label; ic = st.icon; col = st.c === "ink" ? "mute" : st.c; id = st.id;
      const series = st.series, kwh = this._todayKwh(series);
      const lanes = (st.lanes || []).filter((l) => l.w > 0);
      // A device with its own counter: exact kWh instead of the sum of the hourly means.
      const counted = k.startsWith("c") && !d.hour ? this._hist?.consumer_energy?.[id] : null;
      if (isStore(k)) {
        const b = this._store(k)?.b || {}, own = storesOf(d).find((x) => x.k === k), live = !d.hour; // fault and temperature have no past hours
        const from = st.state !== "charging" ? "" : this._mix([
          ...(st.bank ? [{ n: st.bank.title, c: "pv", w: own?.dc || 0 }] : []),
          ...(st.dir === "out" ? lanes.map((l) => ({ n: NAMES[l.na ? "idle" : l.c], c: l.na ? "idle" : l.c, w: l.w })) : [])], true);
        body = big(st.value, t(st.state === "charging" ? "sh.batCharging" : st.state === "discharging" ? "sh.batDischarging" : "sh.batIdle"))
          + (live && b.fault ? `<p class="sub pvfault">${uiIcon("warn", 16)} ${esc(t("sh.pvFault", { s: b.fault.state === "on" ? b.fault.name : b.fault.state }))}</p>` : "")
          + (b.soc != null ? this._line(st.c, b.soc, null, { aria: t("sh.batAria", { p: `${Math.round(b.soc)} %` }), marks: [{ v: b.soc, html: `<b>${Math.round(b.soc)} %</b>${esc(t("now"))}` }, { v: b.reserve, dn: true, html: esc(t("reserve", { p: `${Math.round(b.reserve)} %` })) }] }, `<span class="res" style="left:${b.reserve}%"></span>`) : "")
          + `<div class="stats">${b.stored_kwh != null ? this._stat(t("sh.stored"), this._kwh(b.stored_kwh, 2)) : ""}${b.hours_left != null && st.state === "discharging" ? this._stat(t("sh.lasts"), this._dur(b.hours_left * 60)) : ""}${b.outlook?.soc_peak_today > (b.soc ?? 100) + 1 ? this._stat(t("sh.todayUpTo"), `${Math.round(b.outlook.soc_peak_today)} %`) : ""}${live && b.temp ? this._stat(t("sh.temp"), `${b.temp.value.toLocaleString(this._lang, { maximumFractionDigits: 1 })} ${b.temp.unit}`) : ""}</div>`
          + (from ? `<h4>${esc(t("sh.chargesFrom"))}</h4>${from}` : "")
          + (st.state === "discharging" ? this._mix([{ n: t("n.house"), c: "bat", w: st.toHouse, to: "house" }, { n: t("n.feedIn"), c: "bat", w: st.toGrid, to: "feed" }], true) : "")
          + (series ? `<h4>${esc(t("sh.socToday"))}</h4>${this._chart(series, st.c, t("hv.soc"))}` : "")
          + (st.bank ? `<h4>${esc(st.bank.title)}</h4>${big(st.bank.na ? null : st.bank.w)}${this._pvFigures(d, st.bank.id, st.bank.na ? null : st.bank.w, st.bank.peak, st.bank.series)}${this._chart(st.bank.series, "pv", st.bank.title, "bank")}` : "");
        if (st.bank) acts.push(`<button type="button" class="btn" data-act="more-info" data-id="${esc(st.bank.id)}">${uiIcon("history", 18)}${esc(st.bank.title)}</button>`);
      } else if (k === "grid") {
        const today = this._hist?.totals?.today;
        body = big(st.na ? null : st.value, st.na ? t("st.meterOff") : st.pill)
          + (st.c === "ret" && lanes.length ? `<h4>${esc(t("sh.feedFrom"))}</h4>${this._mix(lanes.map((l) => ({ n: NAMES[l.c], c: l.c, w: l.w, to: { pv: "pv", bat: "bat", grid: "grid" }[l.c] })), true)}` : "")
          + (!st.na && st.c === "grid" && st.value > 0 ? this._mix([{ n: t("n.house"), c: "grid", w: s.grid_to_house, to: "house" }, { n: t("n.batIn"), c: "grid", w: s.grid_to_battery, to: "bat" }], true) : "")
          + `<div class="stats">${d.price != null ? this._stat(t("sh.price"), `${(d.price * 100).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct`) : ""}${d.feed_in != null ? this._stat(t("sh.feedRate"), `${(d.feed_in * 100).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct`) : ""}`
          + (today ? this._stat(t("sh.importToday"), this._kwh(today.grid_import_kwh), this._money(today.cost_eur)) + this._stat(t("sh.exportToday"), this._kwh(today.grid_export_kwh)) : "") + "</div>"
          + (series ? `<h4>${esc(t("sh.today"))} <span style="font-weight:400">${esc(t("sh.gridChart"))}</span></h4>${this._chart(series, "grid")}` : "");
      } else if (k.startsWith("pv")) {
        body = big(st.na ? null : st.value, t(st.state === "on" ? "sh.pvOn" : "sh.pvIdle"))
          + this._pvFigures(d, st.id, st.value, st.peak, series)
          + (() => { // The balcony modules charge their own storage (shown there), so they are not part of what this array does.
            const dc = s.bank_dc || 0, rest = (s.pv_total || 0) - dc;
            if (!(rest > 0 && st.value > 0)) return "";
            const f = Math.min(1, st.value / rest), onlyBal = !d.sources?.battery && d.sources?.balcony;
            return `<h4>${esc(t("sh.sunGoes"))}</h4>${this._mix([{ n: t("n.house"), c: "pv", w: s.pv_to_house * f, to: "house" }, { n: onlyBal ? t("n.balIn") : t("n.batIn"), c: "pv", w: Math.max(0, s.pv_to_battery - dc) * f, to: "bat" }, { n: t("n.feedIn"), c: "pv", w: s.pv_to_grid * f, to: "feed" }], true)}`;
          })()
          + (series ? `<h4>${esc(t("sh.today"))}</h4>${this._chart(series, "pv", st.label)}` : "");
      } else if (st.gid) {
        const share = s.house > 0 && st.value > 0 ? t("st.ofHouse", { p: Math.round(Math.min(1, st.value / s.house) * 100) }) : "";
        body = big(st.na ? null : st.value, st.na ? t("na") : share || (st.value > 0 ? "" : t("sh.nothing")))
          + this._groupFigures(st, d, kwh)
          + (series ? `<h4>${esc(t("sh.today"))}</h4>${this._chart(series, col, st.label)}` : "");
        if (this._hass?.user?.is_admin) editG = st.gid;
      } else {
        // A car: its own wallbox's, while live and with several; an hour of the timeline has the sum.
        const wb = k.startsWith("ev~") ? k.slice(3) : k === "ev" ? "" : null;
        const ev = wb == null ? null : (this._raw?.evs && !d.hour && this._raw.evs.find((e) => (e.box || "") === wb)) || this._data.ev, p = ev?.plan;
        const how = this._carHow(ev);
        const share = s.house > 0 && st.value > 0 ? t("st.ofHouse", { p: Math.round(Math.min(1, st.value / s.house) * 100) }) : "";
        body = big(st.na ? null : st.value, st.na ? t("na") : share || (st.value > 0 ? "" : t("sh.nothing")))
          + `<div class="stats">${counted ? this._stat(t("sh.soFar"), this._kwh(counted.today, 2), this._money(counted.today_eur)) + this._stat(t("sh.month"), this._kwh(counted.month), this._money(counted.month_eur)) : kwh != null ? this._stat(t("sh.soFar"), this._kwh(kwh, 2)) : ""}`
          + (ev && ev.soc != null ? this._stat(t("sh.soc"), `${Math.round(ev.soc)} %`, p?.km_now != null ? `≈ ${p.km_now.toLocaleString(this._lang)} km` : "") : "")
          + (ev && ev.target != null ? this._stat(t("sh.target"), `${Math.round(ev.target)} %`) : "")
          + (how ? this._stat(t("sh.mode"), how) : "") + "</div>"
          + (st.members ? `<h4>${esc(t("sh.contains"))}</h4>${this._memberRows(st, d)}` : "")
          + (series ? `<h4>${esc(t("sh.today"))}</h4>${this._chart(series, col, st.label)}` : "");
        if (k === "rest") hints = [t("sh.restExplain")];
        const home = st.group && this._station(`g:${st.group}`);
        if (home) acts.push(`<button type="button" class="btn" data-act="station" data-k="${esc(home.k)}">${tileIcon(home.icon)}${esc(home.label)}</button>`);
        if (ev) acts.push(`<button type="button" class="btn" data-act="goto" data-tab="auto"${this._raw?.evs ? ` data-wb="${esc(wb)}"` : ""}>${tileIcon("car")}${esc(t("sh.plan"))}</button>`);
      }
      if (isStore(k)) acts.push(`<button type="button" class="btn" data-act="goto" data-tab="planen" data-dk="${k}">${esc(t("sh.batOutlook"))}</button>`);
    }
    if (id) acts.push(`<button type="button" class="btn" data-act="more-info" data-id="${esc(id)}">${uiIcon("history", 18)}${esc(t("sh.history"))}</button>`);
    // The shell is built once per opening, so its slide-in runs once; values update inside it.
    if (!wrap.querySelector(".sheet")) {
      wrap.innerHTML = `<div class="scrim" data-act="close"></div><aside class="sheet" role="dialog" aria-labelledby="shtitle">`
        + `<div class="shd"><button type="button" class="ib sback" data-act="sheetback" hidden>${uiIcon("chev")}</button><button type="button" class="ib snav" data-act="nav" data-d="-1" aria-label="${esc(t("sh.prev"))}">${uiIcon("chev")}</button><button type="button" class="ib snav nx" data-act="nav" data-d="1" aria-label="${esc(t("sh.next"))}">${uiIcon("chev")}</button><span class="jw"></span><h3 id="shtitle"></h3><span class="shi"></span><button type="button" class="ib sedit" data-act="editgroup" hidden>${uiIcon("pen", 17)}</button><span class="shsp"></span><button type="button" class="ib" data-act="close" aria-label="${esc(t("close"))}">${uiIcon("close")}</button></div>`
        + `<div class="sbd"></div><div class="sft"></div></aside>`;
      this._syncModal();
    }
    const ico = wrap.querySelector(".shd .jw");
    ico.style.setProperty("--c", `var(--${col})`);
    ico.classList.toggle("plain", col === "mute");
    this._put(ico, icon(ic));
    const h = wrap.querySelector("#shtitle");
    h.textContent = title;
    if (per) h.insertAdjacentHTML("beforeend", ` <span class="shper">${esc(per)}</span>`);
    this._put(wrap.querySelector(".shi"), hints.length ? info(hints.map((x) => `<p>${esc(x)}</p>`).join(""), t("sh.info")) : "");
    const ed = wrap.querySelector(".sedit");
    ed.hidden = !editG;
    if (editG) { ed.dataset.g = editG; ed.setAttribute("aria-label", t("grp.edit")); ed.title = t("grp.edit"); }
    (this._sheetTitles ??= {})[this._sheetK] = per ? `${title} ${per}` : title; // the way back names the sheet it returns to, tile or not
    this._put(wrap.querySelector(".sbd"), body);
    this._put(wrap.querySelector(".sft"), acts.join(""));
    const nb = this._sheetNeighbors();
    // Opened from a list in the sheet (a group, "Weitere"): one step back to that list, instead of the arrows.
    const trail = this._sheetTrail || [], upK = trail[trail.length - 1], upName = upK ? this._sheetTitles?.[upK] || this._station(upK)?.label : null, up = upName ? { label: upName } : null;
    wrap.querySelectorAll(".snav").forEach((b) => { b.hidden = !nb || !!up; });
    const back = wrap.querySelector(".sback");
    back.hidden = !up;
    if (up) back.setAttribute("aria-label", t("sh.backTo", { n: up.label }));
  }

  // Named as on the car page while the Home Energy Center drives; else the wallbox's own mode.
  _carHow(ev) {
    const sc = ev?.schedule, choice = sc?.auto && !sc.paused ? sc.settings?.choice : null;
    return choice ? t(`x.st.${choice === "single" ? "smart" : choice}`) : ev?.mode ? modeName(ev.mode) : "";
  }

  // The tiles of the page behind the sheet, in reading order: the arrows in the dialog step through them.
  _sheetNeighbors() {
    const root = this.shadowRoot, k = this._sheetK;
    const keys = [];
    root.querySelectorAll(":is(#map,#nwf,#nwu,#ribbons,#today,#day,#balance,#ahead,#devices,#plant,#review,#whatif,#prepay) [data-k]").forEach((el) => {
      // SVG nodes (the ribbons' view) have no offsetParent, so what shows is told by its boxes; the ribbons themselves are no tile.
      if (el.closest(".sheet") || el.classList.contains("rib") || (el.dataset.act && el.dataset.act !== "ahead") || !el.getClientRects().length) return;
      if (!keys.includes(el.dataset.k)) keys.push(el.dataset.k);
    });
    const i = keys.indexOf(k);
    return i < 0 || keys.length < 2 ? null : { keys, i };
  }

  _stepSheet(d) {
    const nb = this._sheetNeighbors();
    if (!nb) return false;
    const k = nb.keys[(nb.i + d + nb.keys.length) % nb.keys.length];
    this._sheetK = this._sheetFrom = k;
    this._sheetTrail = [];
    this._renderSheet();
    this._map?.setSelected(k);
    this._ribbons?.setSelected(k);
    const sbd = this.shadowRoot.querySelector(".sheet .sbd");
    if (sbd) sbd.scrollTop = 0;
    return true;
  }

  // ---------- timeline ----------

  _select(i) {
    this._idx = i == null || i === this._hist?.now_index ? null : i;
    this._update();
  }

  _startPlay() {
    const h = this._hist;
    if (!h) return;
    const now = h.now_index ?? 0, last = h.hours.length - 1;
    let i = this._idx ?? now;
    const end = i < now ? now : last;
    if (i >= end) i = i >= last ? 0 : now;
    this._select(i);
    this.shadowRoot.getElementById("playic").setAttribute("d", PAUSE);
    this.shadowRoot.getElementById("play").setAttribute("aria-label", t("tl.stop"));
    this._playTimer = setInterval(() => {
      const cur = this._idx ?? now;
      if (cur >= end) { this._stopPlay(); return; }
      this._select(cur + 1);
    }, 450);
  }

  _stopPlay() {
    if (!this._playTimer) return;
    clearInterval(this._playTimer);
    this._playTimer = null;
    this.shadowRoot.getElementById("playic")?.setAttribute("d", PLAY);
    this.shadowRoot.getElementById("play")?.setAttribute("aria-label", t("tl.play"));
  }

  _renderTimeline() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const h = this._hist;
    $("tl").hidden = !h;
    if (!h) return;
    const hours = h.hours, n = hours.length, now = h.now_index, sel = this._idx ?? now;
    const live = this._data.snapshot;
    const snap = (i) => (i === now ? live : hours[i].snapshot);
    const max = Math.max(1, ...hours.map((_, i) => snap(i)?.house || 0));
    const pc = this._tlPrice ? h.price_curve : null, H = pc ? 98 : 62;
    const svg = $("tlsvg"), W = svg.clientWidth || 600, top = 4, base = 44, bw = W / n;
    svg.parentElement.style.height = svg.style.height = `${H}px`;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    let out = "";
    const days = [];
    hours.forEach((e, i) => {
      if (!i || e.day !== hours[i - 1].day) days.push(i);
      const s = snap(i), x = i * bw + 0.5, w = Math.max(1, bw - 1);
      const op = i === sel ? 1 : e.kind === "forecast" ? 0.32 : 0.75;
      if (!s || !(s.house > 0)) { out += `<rect x="${x}" y="${base - 1}" width="${w}" height="1" style="fill:var(--rule)"/>`; return; }
      const hgt = Math.max(1.5, (s.house / max) * (base - top));
      const m = s.mix || { sun: 0, battery: 0, grid: 1 };
      let y = base;
      for (const [c, sh] of [["grid", m.grid], ["bat", m.battery], ["pv", m.sun]]) {
        if (!(sh > 0)) continue;
        const hh = hgt * sh;
        y -= hh;
        out += `<rect x="${x}" y="${y}" width="${w}" height="${hh}" style="fill:var(--${c});opacity:${op}"/>`;
      }
    });
    days.forEach((i, k) => {
      const label = esc(t(`day.${this._dayKey(hours[i].day)}`));
      if (k) out += `<line x1="${i * bw}" x2="${i * bw}" y1="${top}" y2="${base + 16}" style="stroke:var(--rule)"/>`;
      // The label moves past the now marker when they would touch.
      const mx = now != null ? (now + 0.5) * bw : -99, lw = label.length * 6.5;
      const lx = mx > i * bw - 2 && mx < i * bw + lw + 12 ? mx + 9 : i * bw + 4;
      out += `<text x="${lx}" y="${base + 14}" font-size="12" style="fill:var(--mute)">${label}</text>`;
    });
    if (pc) out += this._priceRow(hours, pc, bw, 66, H - 3, sel);
    if (now != null) out += `<path d="M${(now + 0.5) * bw - 5},${base + 6} l5,-5 l5,5z" style="fill:var(--ink)"/>`;
    out += `<rect x="${sel * bw - 1}" y="${top - 3}" width="${bw + 2}" height="${base - top + 4}" rx="2" fill="none" style="stroke:var(--accent);stroke-width:2"/>`;
    svg.innerHTML = out;
    this._hv.tl = {
      n,
      at: (i) => {
        const e = hours[i], s = snap(i), m = s?.mix;
        const rows = s && s.house != null ? [["mute", t("ahead.use"), this._fmt(s.house)],
          ...(m && !s.estimated ? [["pv", t("n.sun"), m.sun], ["bat", t("n.bat"), m.battery], ["grid", t("n.grid"), m.grid]].filter((r) => r[2] > 0.005).map(([c, l, sh]) => [c, l, this._fmt(s.house * sh)]) : [])] : [];
        const pv = pc ? (i === now && pc.key === "price" ? this._data.price : e[pc.key]) : null;
        if (pv != null) rows.push(["warnc", t("hv.price"), `${this._ct(pv)}/kWh`]);
        return { html: this._tipHtml(i === now ? t("tl.live") : `${this._hourLabel(e)}${e.kind === "forecast" ? t("tl.fc") : ""}`, rows, rows.length ? "" : t("noValues")) };
      },
    };

    const r = $("tlr"), e = hours[sel];
    r.max = n - 1;
    r.value = sel;
    const label = sel === now ? t("tl.live") : `${this._hourLabel(e)}${e.kind === "forecast" ? t("tl.fc") : ""}`;
    r.setAttribute("aria-valuetext", label);
    const pv = pc ? (sel === now && pc.key === "price" ? this._data.price : e[pc.key]) : null;
    $("tlo").textContent = pv != null && sel !== now ? `${label} · ${t(pc.key === "spot" ? "tl.spotAt" : "tl.priceAt", { x: this._ct(pv) })}` : label;
    const ch = pc?.cheap, cel = $("tlcheap");
    cel.hidden = !ch;
    if (ch) {
      const a = hours[ch.start], b = hours[ch.end - 1];
      cel.textContent = t("tl.cheap", { day: t(`dayl.${this._dayKey(a.day)}`), a: a.hour, b: (b.hour + 1) % 24, x: this._ct(ch.avg) });
    }
    $("tlnow").hidden = sel === now;
    const note = e.kind === "forecast" && sel !== now
      ? t("tl.note.fc", { solar: h.forecast.has_solar_forecast, days: this._typed(h.forecast) ? null : h.forecast.profile_days }) + this._tempNote(h.forecast) + this._calNote(h.forecast)
      : t(e.kind === "past" ? "tl.note.past" : "tl.note.all");
    $("tlnote").innerHTML = note + (pc ? `<br><br>${esc(t(pc.key === "spot" ? "tl.note.spot" : "tl.note.tariff"))}` : "");
  }

  // Price per hour as a step line under the day labels, the cheapest hours from now on in green.
  _priceRow(hours, pc, bw, y0, y1, sel) {
    const span = pc.hi - pc.lo || 1, Y = (v) => (y1 - (v - pc.lo) / span * (y1 - y0)).toFixed(1);
    let d = "", pen = false, out = "";
    hours.forEach((e, i) => {
      const v = e[pc.key];
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${(i * bw).toFixed(1)},${Y(v)}H${((i + 1) * bw).toFixed(1)}`;
      pen = true;
    });
    const ch = pc.cheap;
    if (ch) out += `<rect x="${ch.start * bw}" y="${y0 - 2}" width="${(ch.end - ch.start) * bw}" height="${y1 - y0 + 4}" rx="3" style="fill:var(--ok);opacity:.16"/>`;
    out += `<line x1="0" x2="${hours.length * bw}" y1="${y1 + 1.5}" y2="${y1 + 1.5}" style="stroke:var(--rule)"/>`;
    out += `<path d="${d}" fill="none" style="stroke:var(--warnc)" stroke-width="1.6" stroke-linejoin="round"/>`;
    const sv = hours[sel]?.[pc.key];
    if (sv != null) out += `<circle cx="${(sel + 0.5) * bw}" cy="${Y(sv)}" r="3" style="fill:var(--surface);stroke:var(--warnc)" stroke-width="1.6"/>`;
    return out;
  }

  // ---------- car and battery ----------

  _line(c, soc, goal, labels, extra = "") {
    const pos = (v) => `${Math.max(0, Math.min(100, v))}%`;
    const plan = goal != null && goal > soc ? `<div class="plan" style="left:${pos(soc)};width:${pos(goal - soc)}"></div>` : "";
    return `<div class="line" style="--c:var(--${c})" role="${labels.group ? "group" : "img"}" aria-label="${esc(labels.aria)}"><div class="rail"></div><div class="fill" style="width:${pos(soc)}"></div>${plan}${extra}`
      // A label slides along its mark (--p): flush with the bar's ends near them, centred in the middle,
      // its lines aligned to the same side, so a value and the line under it sit one above the other.
      + labels.marks.map((m) => { const p = Math.max(0, Math.min(100, m.v)); return `<span class="lb ${m.dn ? "dn" : "up"}${p >= 65 ? " e" : p <= 35 ? " s" : ""}"${m.k ? ` data-lb="${m.k}"` : ""} style="left:${pos(p)};--p:${p}">${m.html}</span>`; }).join("") + "</div>";
  }

  // Two labels on the same side of a bar that would run into each other are moved apart, within the bar.
  // Measured, not guessed from the values: it depends on the card's width and the language.
  _fitLine(box) {
    const line = box.querySelector(".line");
    if (!line?.clientWidth) return; // not shown: the observer calls again
    const { left, right } = line.getBoundingClientRect(), gap = 12;
    for (const side of ["up", "dn"]) {
      const lbs = [...line.querySelectorAll(`.lb.${side}`)];
      for (const el of lbs) el.style.translate = "";
      if (lbs.length !== 2) continue;
      const [a, b] = lbs.map((el) => ({ el, r: el.getBoundingClientRect() })).sort((x, y) => x.r.left + x.r.right - y.r.left - y.r.right);
      const need = a.r.right + gap - b.r.left;
      if (need <= 0) continue;
      const db = Math.min(need, Math.max(0, right - b.r.right)), da = Math.min(need - db, Math.max(0, a.r.left - left));
      if (db) b.el.style.translate = `${db}px 0`;
      if (da) a.el.style.translate = `${-da}px 0`;
    }
  }

  _goalTxt(g, u) {
    return g == null ? "" : unitTxt(g, u || "%", this._lang);
  }

  // The automation switch in the head of the car card: on, paused, off, or not possible yet.
  // What is missing until the car's target: energy, time, range, grid cost and tomorrow's sun.
  // slim: without energy, time and range, which the charge bar above already shows.
  _carStats(ev, planned = false, slim = false) {
    const p = ev.plan || {};
    if (!p.known) return "";
    const km = (v) => (v == null ? "" : `${v.toLocaleString(this._lang)} km`), pvWhen = whenText(p.pv_first);
    const html = (slim ? "" : (p.done ? this._stat(t("sh.target"), t("car.reached"), "", "hl", { ic: "car", c: "accent" }) : this._stat(t("car.missingKwh"), this._kwh(p.need_kwh), "", "", { ic: "car", c: "ev" }) + this._stat(t("car.duration"), this._dur(p.minutes), t("car.at", { kw: p.rate_kw.toLocaleString(this._lang) })))
      + (p.km_now != null ? this._stat(t("car.range"), km(p.km_now), p.km_target != null && !p.done ? t("car.rangeAt", { km: km(p.km_target) }) : "") : ""))
      + (!planned && !p.done && p.cost_eur != null ? this._stat(t("car.costGrid"), this._money(p.cost_eur), "", "", { ic: "grid", c: "grid" }) : "")
      + (!planned && !p.done && p.pv_hours ? this._stat(t("car.sunTomorrow"), this._kwh(p.pv_kwh), t(p.pv_covers ? "car.covers" : "car.notEnough", { when: pvWhen }), p.pv_covers ? "hl" : "",
        { ic: "sun", c: "pv", bar: p.need_kwh > 0 ? [["pv", Math.min(1, p.pv_kwh / p.need_kwh)]] : null }) : "");
    return html ? `<div class="stats">${html}</div>` : "";
  }

  // What the car does right now, as one line ("Gerade: nur Sonne, kein Termin").
  _carNow(ev, sc) {
    return sc?.now && ev.connected !== false ? `<p class="sub nowm">${esc(t("sched.nowDoes", { m: t(`sched.mode.${sc.now.mode}`), why: t(`sched.why.${sc.now.why}`) }))}</p>` : "";
  }

  _renderCar() {
    const ev = this._data.ev, car = this.shadowRoot.getElementById("car");
    car.hidden = !ev?.schedule;
    const v2 = this._v2, draw = v2 ? renderCarV2 : renderCarX;
    car.classList.toggle("cmp", v2 || !!this._carCompact);
    car.classList.toggle("v", v2);
    car.classList.toggle("vset", v2 && this._xTab === "set");
    this._carSubSync(!!ev?.schedule);
    if (!ev?.schedule) { this._cvsClose(); return; }
    if (v2) this._loadCarCheck(ev.box || "");
    const carx = this.shadowRoot.getElementById("carx");
    this._put(carx, draw(this, ev, ev.schedule));
    this._cvsDraw();
    // The window labels are laid out for the width of their line: when it was not known yet or
    // was off (first render, the strip swapped for the chart), measure it and draw once more.
    const line = carx.querySelector(".xsax,.xwl")?.clientWidth;
    if (line && Math.abs(line - (this._lblW || 0)) > 2) { this._lblW = line; this._put(carx, draw(this, ev, ev.schedule)); }
    this._fitBarLabels(carx);
    if (carx.clientWidth) this._carBoxW = carx.clientWidth; // not _carW: that is the method for a car's power in an hour
    // The window labels under the bars are picked for the width at render time: a card that got
    // noticeably wider or narrower is drawn again, so they fit the new width.
    if (!this._barRo && window.ResizeObserver) (this._barRo = new ResizeObserver(() => {
      this._fitBarLabels(carx);
      if (this._data?.ev) this._carSubSync(!!this._data.ev.schedule);
      if (!carx.clientWidth || Math.abs(carx.clientWidth - (this._carBoxW || 0)) < 16 || this._carRaf) return;
      this._carRaf = requestAnimationFrame(() => { this._carRaf = 0; this._renderCar(); });
    })).observe(carx);
  }

  // On a phone the charges are a page of their own, opened from the car's page (V2).
  _carSubSync(plan) {
    const log = this.shadowRoot.getElementById("evlog"), narrow = this._v2 && plan && !carWide(this);
    log.classList.toggle("vnarrow", narrow);
    log.classList.toggle("vhide", this._v2 && plan && carSub(this) === "check" || narrow && carSub(this) !== "evl");
  }

  // Opens a page within the car's page ("set", "evl", "log", "check") or goes back to it ("plan").
  // The car check has an address and a history entry of its own, as the pages of the balance.
  _carPage(k) {
    const was = this._xTab;
    if (was === "check" && k === "plan" && history.state?.ecView) {
      this._ccFrom = true; // drawn once the browser is back at the car's page
      history.back();
      return;
    }
    if (k === "check") {
      this._go("auto", "auto-check");
      if (this._route?.prefix) history.replaceState({ ...history.state, ecView: true }, "");
    } else if (was === "check") this._go("auto");
    this._xTab = k;
    this._carDraw(k, was);
  }

  _carDraw(k, was) {
    this._renderCarSet(this._data?.ev?.schedule);
    this._renderCar();
    const root = this.shadowRoot, to = k !== "plan" ? ".vback" : was === "set" ? ".vib" : `[data-x="vsub-${was}"]`;
    root.querySelector(`#car ${to}`)?.focus({ preventScroll: true });
    if (k !== "plan") root.getElementById("au").scrollIntoView({ block: "start" });
    else if (was !== "set") root.querySelector(`#car ${to}`)?.scrollIntoView({ block: "center" });
  }

  // One setting of the car in its sheet (V2): goal, departures, preference, speed or amount.
  _cvsOpen(k) {
    const d = this.shadowRoot.getElementById("cvs");
    this._cvs = k;
    this._renderCar();
    if (!this._cvs) return;
    d.querySelector(".sbd").scrollTop = 0;
    if (d.open) return;
    // On a phone going back closes the sheet instead of leaving the page.
    if (this._covers.matches) { history.pushState({ ...history.state, ecCvs: true }, ""); this._cvsHist = true; }
    d.showModal();
  }

  // back: take the sheet's own history entry away again.
  _cvsClose(back = true) {
    const k = this._cvs;
    if (!k) return;
    this._cvs = null;
    if (k === "dep") { this._daySel = null; this._dayGoal = null; this._dayUnit = null; }
    if (this._cvsHist) { this._cvsHist = false; if (back && history.state?.ecCvs) history.back(); }
    const d = this.shadowRoot.getElementById("cvs");
    if (d?.open) d.close();
    if (d) { d.innerHTML = ""; d._html = null; } // the day's editor stands on the page too, once at a time
    if (this._data?.ev?.schedule) this._renderCar();
    // Its opener may have been drawn anew meanwhile.
    this.shadowRoot.querySelector(`#carx [data-x="cvs-${k}"]`)?.focus({ preventScroll: true });
  }

  _cvsDraw() {
    const ev = this._data?.ev;
    if (!this._cvs) return;
    const html = this._v2 && ev?.schedule ? renderCarSheet(this, ev, ev.schedule, this._cvs) : "";
    if (html) this._put(this.shadowRoot.getElementById("cvs"), html); else this._cvsClose();
  }

  // Labels of the charge bar stay inside the card: one that would stick out is moved back in.
  _fitBarLabels(root) {
    const card = root.querySelector(".xbar");
    if (!card) return;
    const box = card.getBoundingClientRect();
    for (const el of root.querySelectorAll(".cbar .lb")) {
      el.style.translate = "";
      const r = el.getBoundingClientRect();
      const dx = r.right > box.right ? box.right - r.right : r.left < box.left ? box.left - r.left : 0;
      if (dx) el.style.translate = `${Math.round(dx)}px 0`;
    }
  }

  // Listeners of the car card, attached once; they read the current payload when used.
  _wireCar(box) {
    this._wireLog(box);
    box.addEventListener("click", async (e) => {
      const ev = this._data.ev;
      if (!ev) return;
      const b = e.target.closest("[data-mode]");
      if (b) this._carMode(ev, b.dataset.mode);
    });
  }

  // What the automation did: which entries are open, and whether those without a charge show.
  _wireLog(box) {
    box.addEventListener("toggle", (e) => {
      if (e.target.id === "logbox") this._logOpen = e.target.open;
      if (e.target.id === "logold") this._logOldOpen = e.target.open;
      if (e.target.dataset?.xopen) (this._xOpen ||= {})[e.target.dataset.xopen] = e.target.open;
    }, true);
    box.addEventListener("change", (e) => {
      if (e.target.id !== "idlerows") return;
      this._hideIdle = !e.target.checked;
      localStorage.setItem(IDLE_KEY, this._hideIdle ? "1" : "0");
      this._renderCar();
      this._renderEvLog();
    });
  }

  // In V2 the log stands folded below the charges it belongs to.
  _carLog() {
    const ev = this._data?.ev, sc = ev?.schedule;
    if (!this._v2 || !sc) return "";
    return `<details class="vlog" data-xopen="carlog"${this._xOpen?.carlog ? " open" : ""}><summary>${esc(t("x.tab.log"))}${uiIcon("chev", 18)}</summary>${carHistory(this, ev, sc, carModel(this, ev, sc), true)}</details>`;
  }

  // The wallbox's own mode, by hand. to: the car a tile of the start page sends to.
  async _carMode(ev, m, to) {
    if (!ev || m === ev.mode) return;
    const auto = !!ev.schedule?.auto;
    if (!(await this._ask(t("car.modeQ", { m: modeName(m) }), t("car.modeText", { car: ev.name, from: modeName(ev.mode), to: modeName(m) }) + (auto ? ` ${t("x.handText")}` : "")))) return;
    // By hand means the Home Energy Center stops switching: it hands back first, then the chosen mode is set.
    if (auto) {
      try { await this._evWs({ type: "home_energy_center/ev_schedule", auto: false }, to); } catch (err) { this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    }
    this._evControl({ mode: m }, to);
  }

  // A tile of the car's plan (off, smart, now) is the automation: what to send, or null.
  // Taking over the wallbox the first time asks once; paused after a change by hand, the same tile
  // takes over again. Smart keeps "this once".
  async _carChoice(sc, k) {
    const cur = sc?.settings?.choice || "smart";
    const same = k === cur || (k === "smart" && cur === "single");
    if (!sc?.auto && !(await this._ask(t("sched.autoQ"), t("x.autoText")))) return null;
    return !sc?.auto || sc.paused || !same ? { auto: true, choice: k === "smart" && cur === "single" ? "single" : k } : null;
  }

  // ---------- charging plan ----------

  _renderSched() {
    const box = this.shadowRoot.getElementById("sched"), ev = this._data.ev, sc = ev?.schedule;
    box.hidden = !sc;
    if (!sc) { this._renderCarSet(null); return; }
    // The plan itself is shown in the car card; this column only holds the settings.
    box.hidden = true;
    this._put(box, "");
    this._renderCarSet(sc);
  }

  // Right column of the car card: dates, strategy, limits, automation and the manual controls.
  _renderCarSet(sc) {
    const box = this.shadowRoot.getElementById("carset"), ev = this._data.ev;
    if (!ev) return;
    const admin = !!this._hass?.user?.is_admin, dis = admin ? "" : " disabled", lc = this._lang;
    const manual = this._carControls(ev, admin);
    if (!sc) {
      box.hidden = !manual;
      this._put(box, manual);
      return;
    }
    box.hidden = false;
    const set = sc.settings || {};
    const tab = this._xTab || "plan";
    let html;
    box.hidden = tab !== "set" || (this._xFold && !this._v2);
    if (box.hidden) { this._put(box, ""); return; }
    {
      // Short rows in groups by topic, the value on the right; longer explanations sit behind "i".
      const modes = ev.mode_options || [];
      const tv = this._svVal("goal", this._tgtDraft ?? ev.target ?? 20), ms = this._svVal("min", set.min_soc ?? 0);
      const cap = this._svVal("cap", set.price_cap ?? null), lim = ev.car_limit != null && ev.car_limit > 0 ? ev.car_limit : null;
      const pctTxt = (v) => (v ? `${Math.round(v)} %` : t("sched.none"));
      const step = (k, out, n) => `<span class="xstep"><button type="button" data-x="sv" data-k="${k}" data-d="-1" aria-label="${esc(t("x.r.less", { n }))}"${dis}>−</button>${out}<button type="button" data-x="sv" data-k="${k}" data-d="1" aria-label="${esc(t("x.r.more", { n }))}"${dis}>+</button></span>`;
      const row = (head, sub, ctl, extra = "") => `<li><p>${head}${sub ? `<small>${sub}</small>` : ""}</p>${ctl}${extra}</li>`;
      // An info button behind a row's name: the button stands beside the name, its popover after the <p>.
      const tip = (text, label) => { const h = info(esc(text), label), i = h.indexOf("<div popover"); return [h.slice(0, i), h.slice(i)]; };
      const group = (cls, ic, title, rows) => (rows ? `<section class="${cls}"><h4>${uiIcon(ic, 16)}${esc(t(title))}</h4><ul class="xrules">${rows}</ul></section>` : "");
      // A switch with its name as the label; the info button stays outside the label.
      const flip = (id, on, name, sub, how) => {
        const [b, pop] = tip(how, name);
        return row(`<label for="${id}">${esc(name)}</label>${b}`, esc(sub), `<span class="tgl"><input type="checkbox" role="switch" id="${id}"${on ? " checked" : ""}${dis}></span>`, pop);
      };
      let goals = "", price = "", sun = "", car = "", behave = "";
      const hasBat = !!(this._data.sources?.battery || this._data.sources?.balcony);
      goals += row(esc(t("x.rule.min")), esc(t("x.r.minSub")), step("min", `<output>${esc(pctTxt(ms))}</output>`, t("sched.min")));
      goals += row(esc(t("x.r.goal")), esc(t("x.r.goalSub")), step("goal", `<output>${tv != null ? `${Math.round(tv)} %` : "–"}</output>`, t("x.set.std")));
      // The car's own limit, read from the car: it explains why "full" may mean less than 100 %.
      if (lim != null) {
        const [b, pop] = tip(t(ev.car_limit_writable ? "x.set.carLimitWrite" : "x.set.carLimitHint"), t("x.r.lim"));
        goals += row(esc(t("x.r.lim")) + b, ev.car_limit_raised != null ? esc(t("x.set.carLimitRaised", { p: `${Math.round(ev.car_limit_raised)} %` })) : "", `<span class="ro">${Math.round(lim)} %</span>`, pop);
      }
      goals += flip("gentle", set.gentle, t("sched.gentle"), t("sched.gentleShort"), t("sched.gentleHint"));
      // The price limit with the next 24 hours of prices: the green hours it always charges in.
      const pr = this._dayPrices(), n = cap == null || !pr ? null : pr.filter((p) => p <= cap + 1e-6).length;
      const capIn = `<span class="pin"><input id="pcap" type="number" inputmode="decimal" step="0.5" min="-50" max="100" value="${cap == null ? "" : +(cap * 100).toFixed(1)}" placeholder="${esc(t("sched.none"))}" aria-label="${esc(t("sched.cap"))}"${dis}><span>ct</span></span>`;
      const capSub = cap == null ? t("x.r.capOffSub") : n == null ? t("x.r.capSub", { lim: lim != null ? `${Math.round(lim)} %` : "100 %" })
        : n ? t("x.r.capHours", { n, lim: lim != null ? `${Math.round(lim)} %` : "100 %" }) : t("x.r.capNone");
      const hi = pr ? Math.max(...pr, 0.01) : 1;
      // Each bar says its hour and price on hover.
      const ctT = (p) => `${(p * 100).toLocaleString(lc, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ct/kWh`;
      const mini = cap != null && pr ? `<span class="xmini" aria-hidden="true">${this._priceHours().map(({ e, p }) => `<i class="${p <= cap + 1e-6 ? "in" : ""}" style="--h:${Math.max(4, Math.round(Math.max(0, p) / hi * 100))}%" data-tip="${esc(`${this._hourLabel(e)} · ${ctT(p)}`)}"></i>`).join("")}</span>` : "";
      const clr = cap != null && admin ? `<button type="button" class="xclr" data-x="sv" data-k="cap" data-d="0" aria-label="${esc(t("x.r.capOff"))}">${uiIcon("close", 14)}</button>` : "";
      const [pb, pp] = tip(t("x.r.capHow"), t("sched.cap"));
      price += row(esc(t("sched.cap")) + pb, esc(capSub), `<span class="xcapc">${step("cap", capIn, t("sched.cap"))}${clr}</span>`, mini + pp);
      // Charging losses: learned from the car's readings, or a fixed value.
      if (ev.eff && ev.capacity_kwh) {
        const f = ev.eff, fixed = this._svVal("loss", set.loss_fixed ?? null), loss = fixed ?? Math.round((1 - f.eta) * 100);
        const by = Object.entries(f.by || {}).sort((a, b) => b[0] - a[0]).map(([ph, x]) => t("x.r.lossPh", { ph: Number(ph), p: Math.round((1 - x.eta) * 100), n: x.n })).join(" · ");
        const sub = fixed != null ? t("x.r.lossFixed") : f.n >= 3 ? t("x.r.lossLearned", { by }) : t("x.r.lossNone", { n: f.n, p: loss });
        const clrL = fixed != null && admin ? `<button type="button" class="xclr" data-x="sv" data-k="loss" data-d="0" aria-label="${esc(t("x.r.lossLearn"))}">${uiIcon("close", 14)}</button>` : "";
        const [lb, lp] = fixed == null && f.n < 3 ? tip(t("x.r.lossHow"), t("x.r.loss")) : ["", ""];
        car += row(esc(t("x.r.loss")) + lb, esc(sub), `<span class="xcapc">${step("loss", `<output>${loss} %</output>`, t("x.r.loss"))}${clrL}</span>`, lp);
      }
      // Consumption: from the car's sensor, learned from its drives, or the number in the settings.
      if (ev.cons && (ev.cons.odometer || ev.cons.n)) {
        const c = ev.cons, per = (v) => `${v.toLocaleString(lc, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kWh/100 km`;
        const sub = c.from === "sensor" ? t("x.r.consSensor") : c.from === "learned" ? t("x.r.consLearned", { n: c.n }) : t("x.r.consNone", { n: c.n });
        const cold = c.cold && c.from !== "learned" ? ` ${t("x.r.consCold")}` : "";
        const [cb, cpp] = c.from !== "sensor" && c.from !== "learned" ? tip(t("x.r.consHow"), t("x.r.cons")) : ["", ""];
        car += row(esc(t("x.r.cons")) + cb, esc(sub + cold), `<span class="ro">${esc(per(c.from === "learned" ? c.learned : ev.consumption))}</span>`, cpp);
      }
      // Solar charging, while the Home Energy Center drives the wallbox itself: how much has to be sun,
      // whether the home battery may help, and what plugging in starts with.
      if (ev.charger) {
        const share = this._svVal("share", set.pv_share ?? 100), bat = this._svVal("bat", set.bat_help ?? null), plug = set.on_plug || "last";
        const full = ev.min_pv_kw ? ev.min_pv_kw / ((set.pv_share ?? 100) / 100) : null;
        const kwT = (v) => `${v.toLocaleString(lc, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kW`;
        const sunKw = full != null ? full * share / 100 : null, gridKw = full != null ? full - sunKw : null;
        sun += row(esc(t("x.r.share")), esc(share >= 100 || full == null ? t("x.r.shareAll") : `${t("x.r.sun")} ${kwT(sunKw)} · ${t("x.r.grid")} ${kwT(gridKw)}`),
          step("share", `<output>${share} %</output>`, t("x.r.shareN")),
          full != null ? `<span class="xneed" aria-hidden="true"><i class="s" style="width:${share}%"></i><i class="g" style="width:${100 - share}%"></i></span>` : "");
        if (hasBat) {
          const [b, pop] = tip(t("x.r.batHow"), t("x.r.bat"));
          sun += row(esc(t("x.r.bat")) + b, esc(t(bat == null ? "x.r.batOff" : "x.r.batOn")), step("bat", `<output>${bat == null ? esc(t("x.r.never")) : `${bat} %`}</output>`, t("x.r.batN")), pop);
        }
        behave += row(esc(t("x.r.plug")), esc(t(`x.r.plug.${plug}`)), `<span class="seg xplug" role="group" aria-label="${esc(t("x.r.plug"))}">`
          + `${["last", "smart", "now", "off"].map((k) => `<button type="button" data-x="plug-${k}" aria-pressed="${plug === k}"${dis}>${esc(t(k === "last" ? "x.plug.last" : `x.st.${k}`))}</button>`).join("")}</span>`);
        // Dry run beside another control: the Home Energy Center works everything out, but switches nothing.
        behave += flip("dry", set.dry_run, t("x.r.dry"), t("x.r.dryShort"), t("x.r.dryHint"));
      }
      html = `<div class="xset"><div class="xsets">`
        + group("e", "target", "x.grp.goal", goals) + group("g", "euro", "x.grp.price", price) + group("p", "sun", "x.grp.sun", sun)
        + group("m", "car", "x.grp.car", car) + group("m", "plug", "x.grp.behave", behave)
        + `</div></div>`;
      // Switching the wallbox by hand is only offered here when the tiles cannot drive it.
      if (modes.length && !sc?.can_auto && !sc?.auto) html += `<section class="cs"><h4 id="modelbl">${esc(t("x.set.wb"))}</h4><div class="seg full" role="group" aria-labelledby="modelbl">`
        + modes.map((x) => `<button type="button" data-mode="${esc(x)}" aria-pressed="${x === ev.mode}"${dis}>${esc(modeName(x))}</button>`).join("") + `</div><p class="rest">${esc(t("x.set.wbHint"))}</p></section>`;
      // The battery goes first. With the Home Energy Center driving the wallbox its row above says so.
      if (!ev.charger && hasBat) html += `<p class="sub prio">${uiIcon("info", 16)}<span>${esc(t("sched.prio"))}</span></p>`;
    }
    if (!admin) html += `<p class="rest">${esc(t("car.adminOnly"))}</p>`;
    html += `<p class="err" id="carerr" role="alert"></p>`;
    this._put(box, html);
  }

  // A stepped value not yet confirmed by the server, else the server's.
  _svVal(k, srv) {
    const d = this._svDraft?.[k];
    if (!d) return srv;
    const same = d.v == null || srv == null ? d.v == srv : Math.abs(d.v - srv) < 1e-6;
    if ((same && d.sent) || Date.now() - d.at > 15000) { delete this._svDraft[k]; return srv; }
    return d.v;
  }

  // The next 24 hours of the timeline that have a price, as {e: hour, p: €/kWh}, or null.
  _priceHours() {
    const h = this._hist, key = h?.price_curve?.key || "price";
    if (!h?.hours?.length) return null;
    const rows = h.hours.slice(h.now_index, h.now_index + 24).map((e) => ({ e, p: e[key] })).filter((r) => r.p != null);
    return rows.length >= 12 ? rows : null;
  }

  _dayPrices() {
    return this._priceHours()?.map((r) => r.p) ?? null;
  }

  // What the automation did and why, newest first; times in Home Assistant's zone.
  _schedLog(log, flat) {
    if (!log?.length) return "";
    const lc = this._lang, timeZone = this._haTz(), today = this._haNow().date, yday = this._haNow(-1).date;
    const hm = (iso) => clock(iso, timeZone);
    const at = (iso) => {
      const d = this._haDate(iso);
      return d === today ? hm(iso) : d === yday ? `${t("dayl.yesterday")} ${hm(iso)}`
        : `${new Date(iso).toLocaleDateString(lc, { weekday: "short", timeZone })} ${hm(iso)}`;
    };
    const until = (iso) => (this._haDate(iso) === today ? hm(iso) : at(iso));
    const mode = (m) => `${t("quote.open")}${modeName(m)}${t("quote.close")}`;
    const pct = (v) => `${Math.round(v)} %`;
    const COLOR = { throttle_on: "warnc", throttle_stop: "warnc", throttle_off: "ok", mode: "ev", pause: "warnc", wait: "warnc", resume: "ok", on: "accent", fail: "danger", foreign: "warnc", take_over: "ok", phases: "accent", plug_choice: "ev", phases_failed: "danger", phases_nostop: "danger", load_stop: "warnc", let_go: "warnc", restart: "mute", other_car: "ev", dry_on: "accent", dry_off: "ok", dry_switch: "mute", dry_phases: "mute", car_limit: "ev", car_limit_back: "ev", car_limit_user: "warnc" };
    const line = (e) => {
      switch (e.k) {
        case "mode": {
          // What the switch means in everyday words; the technical line only for a pairing without one.
          const key = `slog.a.${e.to}.${e.why}`, said = t(key);
          const more = [e.user ? t("slog.byYou") : "", e.soc != null ? t("slog.soc", { p: e.soc }) : "", e.price != null ? t("slog.price", { ct: e.price.toLocaleString(lc) }) : ""].filter(Boolean).join(", ");
          return [said !== key ? said : t("slog.mode", { to: mode(e.to), why: t(`sched.why.${e.why}`) }), more];
        }
        case "foreign": return [t("slog.foreign", { what: e.what }), ""];
        case "phases": return [t("slog.phases", { to: e.to }), ""];
        case "other_car": return [t(e.on ? "slog.other_on" : "slog.other_off")];
        case "dry_switch": return [t(e.on ? "slog.dry_start" : "slog.dry_stop", { a: e.amps }), t(e.real ? "slog.dry_realOn" : "slog.dry_realOff")];
        case "dry_phases": return [t("slog.dry_phases", { to: e.to }), ""];
        case "let_go": return [t("slog.let_go", { why: e.why, to: e.to }), e.failed ? t("slog.let_goFailed") : ""];
        case "restart": return [t("slog.restart", { on: e.on, amps: e.amps != null ? Math.round(e.amps) : null }), ""];
        case "plug_choice": return [t("slog.plug", { m: t(`x.st.${e.to}`) }), ""];
        case "phases_failed": return [t("slog.phasesFailed", { to: e.to }), ""];
        case "phases_nostop": return [t("slog.phasesNoStop", { to: e.to }), ""];
        case "load_stop": return [t("slog.loadStop"), ""];
        case "throttle_stop": return [t("slog.thrStop"), ""];
        case "throttle_on": return [t("slog.thrOn", { kw: (e.kw ?? 4.2).toLocaleString(lc) }), ""];
        case "throttle_off": return [t("slog.thrOff"), ""];
        case "car_limit": return [t("slog.car_limit", { to: pct(e.to), frm: pct(e.frm) }), ""];
        case "car_limit_back": case "car_limit_user": return [t(`slog.${e.k}`, { to: pct(e.to) }), ""];
        case "pause": return [t("slog.pauseMode", { to: mode(e.to), until: until(e.until) }), ""];
        case "release": {
          const back = e.mode ? t("slog.backMode", { m: mode(e.mode) }) : "";
          return [t(`slog.rel.${e.why}`), back ? back[0].toUpperCase() + back.slice(1) : t("slog.backNone")];
        }
        case "fail": return [t("slog.fail", { to: mode(e.to) }), e.error || ""];
        case "now_end": return [t(e.why === "amount" ? "slog.now_amount" : "slog.now_end"), ""];
        default: return [t(`slog.${e.k}`), ""];
      }
    };
    const items = log.map((e) => {
      const [main, s0] = line(e), sub = e.dry ? [s0, t("slog.dryTag")].filter(Boolean).join(" · ") : s0;
      return `<li style="--c:var(--${COLOR[e.k] || "mute"})"><i aria-hidden="true"></i><time datetime="${esc(e.at)}">${esc(at(e.at))}</time><span>${esc(main)}${sub ? `<small>${esc(sub)}</small>` : ""}</span></li>`;
    }).join("");
    if (flat) {
      // The history, newest first. Three or more switches of the mode within minutes of each other
      // are one line; a run of the same entry is one line with how often it came. The latest five
      // rows are open, older ones folded.
      const ms = (iso) => new Date(iso).getTime(), GAP = 10 * 60e3, rows = [];
      for (let i = 0; i < log.length;) {
        const e = log[i];
        let j = i + 1;
        if (e.k === "mode") while (j < log.length && log[j].k === "mode" && Math.abs(ms(log[j - 1].at) - ms(log[j].at)) <= GAP) j += 1;
        if (j - i >= 3) {
          const burst = log.slice(i, j), users = burst.filter((x) => x.user).length, [last] = line(e);
          rows.push({ k: "mode", at: burst[burst.length - 1].at, n: 1,
            main: t("slog.burst", { n: burst.length, from: hm(burst[burst.length - 1].at), to: hm(e.at) }),
            sub: [users ? t(users === burst.length ? "slog.burstAllYou" : "slog.burstYou", { n: users }) : "", t("slog.burstLast", { x: last })].filter(Boolean).join(" ") });
          i = j;
          continue;
        }
        const [main, s0] = line(e), r = rows[rows.length - 1], sub = e.dry ? [s0, t("slog.dryTag")].filter(Boolean).join(" · ") : s0;
        if (r && r.k === e.k && r.main === main && this._haDate(r.at) === this._haDate(e.at)) { r.n += 1; r.at = e.at; }
        else rows.push({ k: e.k, to: e.to, main, sub, at: e.at, n: 1 });
        i += 1;
      }
      // The rows themselves, for the history tab that hangs them under their charges.
      if (flat === "rows") return rows.map((r) => ({ ...r, color: (r.k === "mode" && { now: "grid", pv: "pv", minpv: "pv", off: "mute" }[r.to]) || COLOR[r.k] || "mute" }));
      const dayName = (d, at) => (d === today ? t("dayl.today") : d === yday ? t("dayl.yesterday")
        : new Date(at).toLocaleDateString(lc, { weekday: "long", day: "numeric", month: "long", timeZone }));
      const render = (list) => {
        let html = "", day = null;
        for (const r of list) {
          const d = this._haDate(r.at);
          if (d !== day) { html += `${day === null ? "" : "</ol>"}<h4 class="slogd">${esc(dayName(d, r.at))}</h4><ol class="nev slog g">`; day = d; }
          html += `<li style="--c:var(--${COLOR[r.k] || "mute"})"><i aria-hidden="true"></i><time datetime="${esc(r.at)}">${esc(hm(r.at))}</time><span>${esc(r.main)}${r.n > 1 ? ` <b class="slogn">${esc(t("slog.times", { n: r.n }))}</b>` : ""}${r.sub ? `<small>${esc(r.sub)}</small>` : ""}</span></li>`;
        }
        return day === null ? "" : `${html}</ol>`;
      };
      const OPEN = 5, old = rows.slice(OPEN);
      return render(rows.slice(0, OPEN)) + (old.length ? `<details class="more slogold" id="logold"${this._logOldOpen ? " open" : ""}><summary>${esc(t("slog.older", { n: old.length }))} ${uiIcon("chev", 16)}</summary>${render(old)}</details>` : "");
    }
    return `<details class="more slogb" id="logbox"${this._logOpen ? " open" : ""}><summary>${esc(t("slog.title", { n: log.length }))} ${uiIcon("chev", 16)}</summary><ol class="nev slog">${items}</ol></details>`;
  }

  // Charge mode of the mapped entity, admins only (checked again on the server).
  _carControls(ev, admin) {
    const modes = ev.mode_options || [];
    if (!modes.length) return "";
    let html = `<div class="ctl">`;
    if (modes.length) {
      html += `<div><span class="cl" id="modelbl">${esc(t("sh.mode"))}</span><div class="seg full" role="group" aria-labelledby="modelbl">`
        + modes.map((m) => `<button type="button" data-mode="${esc(m)}" aria-pressed="${m === ev.mode}"${admin ? "" : " disabled"}>${esc(modeName(m))}</button>`).join("") + "</div></div>";
    }
    if (!admin) html += `<p class="rest">${esc(t("car.adminOnly"))}</p>`;
    return html + `<p class="err" id="carerr" role="alert"></p></div>`;
  }

  _wireSched(box) {
    // Arrow keys move between the car card's tabs.
    box.addEventListener("keydown", (e) => {
      const tb = e.target.closest?.(".xtab");
      if (!tb || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const all = [...box.querySelectorAll(".xtab")], i = all.indexOf(tb);
      const n = e.key === "Home" ? 0 : e.key === "End" ? all.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + all.length) % all.length;
      e.preventDefault();
      all[n].click();
    });
    // One change after the other: quick edits must not overtake each other on the way.
    const send = (change, ok = true) => {
      this._schedQ = (this._schedQ || Promise.resolve()).then(async () => {
        try {
          await this._evWs({ type: "home_energy_center/ev_schedule", ...change });
          if (ok) this._toast(t("sched.saved"));
        } catch (e) {
          // A refused switch goes back to what holds.
          box.querySelectorAll("input[type=checkbox]").forEach((x) => { x.checked = x.defaultChecked; });
          this._toast(t("car.failed", { e: e?.message || e }), true);
        }
      });
      return this._schedQ;
    };
    const num = (el) => (el && el.value !== "" && Number.isFinite(Number(el.value)) ? Number(el.value) : null);
    // The weekly plan with some days changed; all days empty means no weekly plan.
    const sendWeek = (days, entry) => {
      const w = [...(this._data?.ev?.schedule?.settings?.week || Array(7).fill(null))];
      for (const d of [].concat(days)) w[d] = entry;
      send({ week: w.some(Boolean) ? w : null });
    };
    // A one-off date as wall-clock time in Home Assistant's zone; the server adds the offset.
    const at = (date, hhmm) => `${date}T${hhmm}:00`;
    box.addEventListener("change", async (e) => {
      const id = e.target.id;
      if (id === "gentle") send({ gentle: e.target.checked });
      if (id === "dry") send({ dry_run: e.target.checked });
      else if (id === "pcap") { const v = num(e.target); if (this._svDraft) delete this._svDraft.cap; send({ price_cap: v == null ? null : v / 100 }); }
    });
    // Trial views: the departure editor, the goal of view B and the folded dates and limits.
    box.addEventListener("input", (e) => {
      const id = e.target.id, v = Number(e.target.value);
      if (id === "xedg" && this._daySel) { this._dayGoal = v; box.querySelector("#xedgo").textContent = unitTxt(v, e.target.dataset.u || "%", this._lang); }
      else if (id === "xq2") {
        const g = Math.round(this._data?.ev?.schedule?.next?.soc ?? NaN);
        this._xGoal = v === g ? null : v;
        box.querySelector("#xq2o").textContent = `${v} %`;
        const pl = this._data?.ev?.plan, k = box.querySelector("#xq2k");
        if (k && pl?.km_now != null && pl.soc) k.textContent = `${Math.round(v * pl.km_now / pl.soc).toLocaleString(this._lang)} km`;
        const bar = box.querySelector(".cbar");
        box.querySelector("#xq2b").hidden = this._xGoal == null || !!bar;
        // The charge bar on top follows the slider and carries the apply button.
        if (bar && !this._barRaf) this._barRaf = requestAnimationFrame(() => { this._barRaf = 0; this._renderCar(); });
      } else return;
      box.querySelector("#carx")._html = box.querySelector("#cvs")._html = ""; // the DOM no longer matches the last render
    });
    // The goal handle on the charge bar: drag it, tap the bar, or use the arrow keys. It changes a
    // draft (the departure's goal or the target entity's value) until applied under the bar.
    const setGoal = (v, focus) => {
      const ctl = barCtl(this);
      if (!ctl || !Number.isFinite(v)) return;
      v = Math.max(ctl.min, Math.min(ctl.max, Math.round(v / ctl.step) * ctl.step));
      const d = ctl.cur != null && Math.round(ctl.cur) === v ? null : v;
      if (ctl.kind === "dep") this._xGoal = d; else this._tgtDraft = d;
      if (this._barRaf) return;
      this._barRaf = requestAnimationFrame(() => {
        this._barRaf = 0;
        this._renderCar();
        if (ctl.kind !== "dep") this._renderCarSet(this._data?.ev?.schedule);
        if (focus) this.shadowRoot.querySelector(".cbar .gh")?.focus({ preventScroll: true });
      });
    };
    // Letting go of the handle sets the goal at once; the draft stays shown until the new value is in.
    const commitGoal = () => {
      clearTimeout(this._goalKeyT);
      const ev = this._data?.ev;
      if (this._goalSent) return;
      if (this._xGoal != null && ev?.schedule?.next) {
        const w = wall(this, ev.schedule.next.at);
        send({ once: { at: at(w.slice(0, 10), w.slice(11)), goal: this._xGoal, unit: "%" } });
      } else if (this._tgtDraft != null) this._setTarget(this._tgtDraft);
      else return;
      this._goalSent = true;
      clearTimeout(this._goalT);
      this._goalT = setTimeout(() => {
        this._goalSent = false; this._xGoal = null; this._tgtDraft = null;
        this._renderCar(); this._renderCarSet(this._data?.ev?.schedule);
      }, 4000);
      this._renderCar();
    };
    // The goal in its sheet: the slider moves the draft, letting go sets it (a moment after the last key).
    box.addEventListener("input", (e) => {
      if (e.target.id !== "cvg") return;
      clearTimeout(this._goalT); clearTimeout(this._goalKeyT); this._goalSent = false;
      setGoal(Number(e.target.value));
      box.querySelector("#cvs")._html = ""; // the DOM no longer matches the last render
    });
    box.addEventListener("change", (e) => {
      if (e.target.id !== "cvg") return;
      clearTimeout(this._goalKeyT);
      this._goalKeyT = setTimeout(commitGoal, 400);
    });
    const cvs = box.querySelector("#cvs");
    cvs.addEventListener("cancel", (e) => { if (e.target !== cvs) return; e.preventDefault(); this._cvsClose(); });
    cvs.addEventListener("close", (e) => { if (e.target === cvs) this._cvsClose(); });
    // Esc closes the sheet alone, not the frame around the page too.
    cvs.addEventListener("keydown", (e) => { if (e.key === "Escape") e.stopPropagation(); });
    // A tap beside it: the dialog itself is only hit there, its content fills it.
    cvs.addEventListener("click", (e) => { if (e.target === cvs) this._cvsClose(); });
    const barAt = (e) => {
      const r = this.shadowRoot.querySelector(".cbar")?.getBoundingClientRect();
      return r?.width ? (e.clientX - r.left) / r.width * 100 : NaN;
    };
    box.addEventListener("pointerdown", (e) => {
      if (e.button || !e.target.closest(".cbar.drag")) return;
      e.preventDefault();
      clearTimeout(this._goalT); this._goalSent = false;
      this._goalHeld = true;
      setGoal(barAt(e));
      this.shadowRoot.querySelector(".cbar .gh")?.classList.add("held");
      const move = (ev) => setGoal(barAt(ev));
      const up = (ev) => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        window.removeEventListener("pointercancel", up);
        this._goalHeld = false;
        this.shadowRoot.querySelector(".cbar .gh")?.classList.remove("held");
        if (ev.type === "pointerup") requestAnimationFrame(commitGoal);
        requestAnimationFrame(() => this.shadowRoot.querySelector(".cbar .gh")?.focus({ preventScroll: true }));
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      window.addEventListener("pointercancel", up);
    });
    box.addEventListener("keydown", (e) => {
      if (!e.target.matches?.(".cbar .gh")) return;
      const ctl = barCtl(this);
      if (!ctl) return;
      const cur = ctl.draft ?? ctl.cur ?? ctl.min;
      const step = { ArrowRight: ctl.step, ArrowUp: ctl.step, ArrowLeft: -ctl.step, ArrowDown: -ctl.step, PageUp: 10, PageDown: -10 }[e.key];
      // Keys move the draft; it is set shortly after the last key, or right away with Enter.
      const moved = step != null || e.key === "Home" || e.key === "End";
      if (moved) { clearTimeout(this._goalT); this._goalSent = false; }
      if (step != null) setGoal(cur + step, true);
      else if (e.key === "Home") setGoal(ctl.min, true);
      else if (e.key === "End") setGoal(ctl.max, true);
      else if (e.key === "Escape" && ctl.draft != null && !this._goalSent) { clearTimeout(this._goalKeyT); this._xGoal = null; this._tgtDraft = null; this._renderCar(); this._renderCarSet(this._data?.ev?.schedule); }
      else if (e.key === "Enter" && ctl.draft != null) commitGoal();
      else return;
      if (moved) { clearTimeout(this._goalKeyT); this._goalKeyT = setTimeout(commitGoal, 900); }
      e.preventDefault();
    });
    // The departures strip: every change applies right away, to that date or to its weekday.
    // t0: a time, "off" (time and goal are kept), "on" (with what was kept), or undefined for a new goal.
    const daySet = (t0) => {
      const date = this._daySel, sc = this._data?.ev?.schedule;
      if (!date || !sc) return;
      const n = this._haNow((Date.parse(`${date}T12:00:00Z`) - Date.parse(`${this._haNow().date}T12:00:00Z`)) / 86400000);
      const { e: e0, mem } = dayEntry(sc, date, n.wd), e = e0 || mem, once = this._dayScope !== "week", now = this._haNow();
      let entry;
      if (t0 === "off") entry = e?.t ? { t: e.t, goal: e.goal ?? null, unit: e.unit || "%", off: true } : { off: true };
      else {
        const tm = t0 === "on" ? tripTime(mem, once && date === now.date ? now.wall.slice(11, 16) : null) : t0 ?? e0?.t;
        if (!tm) return;
        const u = this._dayUnit || e?.unit || "%", g = this._dayGoal, keep = g == null && e?.goal != null && (e.unit || "%") === u;
        const ev = this._data.ev, p = ev.plan || {}, kmPer = p.km_now != null && p.soc ? p.km_now / p.soc : null;
        entry = { t: tm, goal: keep ? e.goal : g ?? unitDefault(u, Math.round(ev.target ?? 80), kmPer), unit: u };
      }
      this._dayGoal = null;
      const week = [...(sc.settings?.week || Array(7).fill(null))];
      if (!once) {
        week[n.wd] = entry.t ? entry : null;
        // The date shows the weekly plan again, with the change.
        send({ week: week.some(Boolean) ? week : null, ...(sc.settings?.days?.[date] ? { day: { date, entry: null } } : {}) });
        return;
      }
      if (!entry.off && `${date}T${entry.t}` <= now.wall) { this._toast(t("sched.onceBad"), true); this._renderCar(); return; }
      const w = week[n.wd], same = w ? w.t === entry.t && (w.goal ?? null) === entry.goal && (w.unit || "%") === entry.unit && !w.off === !entry.off : !entry.t;
      send({ day: { date, entry: same ? null : entry } });
    };
    box.addEventListener("change", (e) => {
      if (e.target.id === "xtime" && this._daySel && /^\d\d:\d\d$/.test(e.target.value)) daySet(e.target.value);
      else if (e.target.id === "xedg" && this._daySel) daySet(undefined);
    });
    box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-x]");
      if (!b || b.disabled) return;
      const a = b.dataset.x, ev = this._data?.ev;
      if (a.startsWith("day-")) {
        const d = a.slice(4);
        this._daySel = this._daySel === d ? null : d;
        this._dayScope = "once"; this._dayGoal = null; this._dayUnit = null;
      } else if (a.startsWith("du-")) {
        // Another unit: the goal starts again from what it means there.
        if (this._dayUnit === a.slice(3)) return;
        this._dayUnit = a.slice(3); this._dayGoal = null;
        daySet(undefined);
        return;
      } else if (a.startsWith("ds-")) {
        const k = a.slice(3), d = this._daySel, sc = ev?.schedule;
        this._dayScope = k;
        // "Every <weekday>" takes what this date shows into the weekly plan.
        const own = d && sc?.settings?.days?.[d];
        if (k === "week" && own) {
          const wd = (new Date(`${d}T12:00:00Z`).getUTCDay() + 6) % 7, week = [...(sc.settings?.week || Array(7).fill(null))];
          week[wd] = own.t ? own : week[wd] && { ...week[wd], off: true };
          send({ week: week.some(Boolean) ? week : null, day: { date: d, entry: null } });
        }
      } else if (a.startsWith("dt-")) { daySet(a.slice(3)); return; }
      else if (a === "trip") { daySet(b.getAttribute("aria-checked") === "true" ? "off" : "on"); return; }
      else if (a === "dreset" && this._daySel) { send({ day: { date: this._daySel, entry: null } }); return; }
      else if (a === "dcopy" && this._daySel) {
        const week = ev?.schedule?.settings?.week || [], w = week[(new Date(`${this._daySel}T12:00:00Z`).getUTCDay() + 6) % 7];
        if (!w) return;
        const same = (x) => x && x.t === w.t && x.goal === w.goal && x.unit === w.unit;
        const other = [0, 1, 2, 3, 4].some((i) => week[i] && !week[i].off && !same(week[i]));
        (async () => { if (!other || await this._ask(t("sched.copyQ"), t("sched.copyText"))) sendWeek([0, 1, 2, 3, 4], w); })();
        return;
      } else if (a === "stallwhy") {
        const n = this.shadowRoot.getElementById("xstall");
        n?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
        n?.focus({ preventScroll: true });
        return;
      } else if (a === "vmore") {
        this._moreOpen = !this._moreOpen;
      } else if (a === "vset-0" || a === "vset-1" || a.startsWith("vsub-")) {
        // V2: the car's settings, the charges or the log in place of its cards, and back.
        this._carPage(a === "vset-0" ? "plan" : a === "vset-1" ? "set" : a.slice(5));
        return;
      } else if (a.startsWith("cvs-")) {
        if (a === "cvs-close") this._cvsClose(); else this._cvsOpen(a.slice(4));
        return;
      } else if (a.startsWith("cvg-")) {
        clearTimeout(this._goalT); this._goalSent = false;
        setGoal(Number(a.slice(4)));
        commitGoal();
        return;
      } else if (a === "fcmore") {
        this._fcOpen = !this._fcOpen;
        this._renderCar();
        this.shadowRoot.querySelector(".xmore")?.focus();
        return;
      } else if (a.startsWith("mtab-")) {
        // From the menu of the compact card: always opens that tab.
        this._xTab = a.slice(5); this._xFold = false;
        localStorage.setItem(FOLD_KEY, "0");
        this._renderCarSet(ev?.schedule);
        this._renderCar();
        this.shadowRoot.querySelector(".xmenu")?.focus();
        return;
      } else if (a.startsWith("tab-") || a === "fold") {
        // The open tab or the arrow folds and unfolds; another tab opens unfolded.
        const k = a === "fold" ? this._xTab || "plan" : a.slice(4);
        this._xFold = a === "fold" || k === (this._xTab || "plan") ? !this._xFold : false;
        localStorage.setItem(FOLD_KEY, this._xFold ? "1" : "0");
        this._xTab = k;
        this._renderCarSet(ev?.schedule);
        this._renderCar();
        this.shadowRoot.querySelector(a === "fold" ? ".xfold" : `#xt-${k}`)?.focus();
        return;
      }
      else if (a.startsWith("plug-")) {
        const v = a.slice(5);
        if ((ev?.schedule?.settings?.on_plug || "last") !== v) send({ on_plug: v });
        return;
      }
      else if (a === "free-0" || a === "free-1") {
        const free = a === "free-1";
        this._xGoal = null;
        if (!!this._data?.ev?.schedule?.settings?.free !== free) send({ free });
        return;
      }
      else if (a === "sv") {
        // Steppers: show at once, send once the clicking stops.
        const k = b.dataset.k, d = Number(b.dataset.d), set = ev?.schedule?.settings || {};
        const dr = (this._svDraft ||= {}), tm = (this._svT ||= {});
        const base = k === "goal" ? ev?.target ?? 20 : k === "min" ? set.min_soc ?? 0 : k === "share" ? set.pv_share ?? 100 : k === "bat" ? set.bat_help ?? null
          : k === "loss" ? set.loss_fixed ?? null : set.price_cap ?? null;
        const cur = dr[k] ? dr[k].v : base;
        let v;
        if (k === "min") v = Math.max(0, Math.min(80, (cur || 0) + d * 5));
        // Whole tens: a value in between, like 75, goes to the next ten.
        else if (k === "share") v = Math.max(30, Math.min(100, (d > 0 ? Math.floor(cur / 10) + 1 : Math.ceil(cur / 10) - 1) * 10));
        // The battery threshold: "never" above 100 %, coming back down from there.
        else if (k === "bat") v = cur == null ? (d < 0 ? 100 : null) : cur + d * 10 > 100 ? null : Math.max(20, cur + d * 10);
        else if (k === "goal") v = Math.max(20, Math.min(100, (cur ?? 20) + d * 5));
        // The loss by hand starts at what was learned; the cross lets it learn again.
        else if (k === "loss") v = d === 0 ? null : Math.max(0, Math.min(40, (cur ?? Math.round((1 - (ev?.eff?.eta ?? 0.9)) * 100)) + d));
        else if (d === 0) v = null;
        else if (cur == null) {
          // A first limit: the cheapest quarter of the next day's hours.
          const pr = this._dayPrices();
          v = pr ? Math.ceil([...pr].sort((x, y) => x - y)[Math.floor(pr.length / 4)] * 200) / 200 : 0.2;
        } else v = Math.max(-0.5, Math.min(1, Math.round((cur + d * 0.005) * 1000) / 1000));
        dr[k] = { v, at: Date.now(), sent: false };
        clearTimeout(tm[k]);
        const go = () => {
          if (dr[k]) { dr[k].sent = true; dr[k].at = Date.now(); }
          if (k === "goal") { if (v !== ev?.target) this._setTarget(v); }
          else send(k === "min" ? { min_soc: v || null } : k === "share" ? { pv_share: v } : k === "bat" ? { bat_help: v } : k === "loss" ? { loss_fixed: v } : { price_cap: v });
        };
        if ((k === "cap" || k === "loss") && d === 0 || (k === "cap" && cur == null)) go(); else tm[k] = setTimeout(go, 700);
        this._renderCarSet(ev?.schedule);
        if (this._cvs) this._renderCar();
        this.shadowRoot.querySelector(`${this._cvs ? "#cvs" : "#carset"} [data-x="sv"][data-k="${k}"][data-d="${d}"]`)?.focus();
        return;
      }
      else if (a === "to-evlog") {
        // From the latest charges to the history: this week, the same car filter.
        this._evq = { unit: "week", offset: 0, car: this._evq?.car || "own" };
        this._evAll = false;
        this._renderEvLog();
        if (this._v2 && !carWide(this)) { this._carPage("evl"); return; }
        this.shadowRoot.getElementById("evlog")?.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      else if (a === "barback") { this._xGoal = null; this._tgtDraft = null; this._renderCarSet(ev?.schedule); }
      else if (a === "tgt" && this._tgtDraft != null) {
        this._setTarget(this._tgtDraft);
        this._tgtDraft = null;
        this._renderCarSet(ev.schedule);
      } else if (a === "goal" && this._xGoal != null && ev?.schedule?.next) {
        const w = wall(this, ev.schedule.next.at);
        send({ once: { at: at(w.slice(0, 10), w.slice(11)), goal: this._xGoal, unit: "%" } });
        this._xGoal = null;
      } else return;
      this._renderCar();
    });
    // Compact: the options of the chosen tile open as a popup; a tap outside or Escape closes it.
    const popClose = (focus) => {
      if (!this._xPop) return;
      this._xPop = false; this._renderCar();
      if (focus) this.shadowRoot.querySelector("#car .xdd")?.focus();
    };
    this.shadowRoot.addEventListener("pointerdown", (e) => {
      // V2 opens them in the card: closing on a tap elsewhere would move what is being tapped.
      if (this._xPop && !this._v2 && !e.composedPath().some((el) => el.classList?.contains("xpop") || el.classList?.contains("xdd"))) popClose(false);
    });
    box.addEventListener("keydown", (e) => { if (e.key === "Escape" && this._xPop) { e.stopPropagation(); popClose(true); } });
    box.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-sched]");
      if (!b || b.disabled) return;
      const a = b.dataset.sched, sc = this._data?.ev?.schedule;
      const cur = sc?.settings?.choice || "smart";
      if (a === "pop") {
        this._xPop = !this._xPop; this._renderCar();
        this.shadowRoot.querySelector("#car .xdd")?.focus();
        return;
      }
      // A choice in the popup closes it; "fixed" and "amount" keep it open for their stepper.
      if (this._xPop && /^(pref-|once-|spd-(slow|fast)$|amt-0$)/.test(a)) { this._xPop = false; this._renderCar(); }
      if (a.startsWith("st-")) {
        this._xPop = false;
        const change = await this._carChoice(sc, a.slice(3));
        if (change) send(change);
      }
      else if (a === "other-1" || a === "other-0") send({ other_car: a === "other-1" });
      else if (a === "bu-kWh" || a === "bu-km") { if ((sc?.settings?.blind_unit || "kWh") !== a.slice(3)) send({ blind_unit: a.slice(3) }); }
      else if (/^(amp|kwh|bkwh|bkm)-/.test(a)) {
        // The current of "fixed" and the amounts: show at once, send once the clicking stops.
        const k = a.startsWith("amp") ? "amps" : a.startsWith("bkwh") ? "bkwh" : a.startsWith("bkm") ? "bkm" : "kwh", d = a.endsWith("--1") ? -1 : 1, ev = this._data?.ev, set = sc?.settings || {};
        const field = { amps: "amps", kwh: "amount_kwh", bkwh: "blind_kwh", bkm: "blind_km" }[k];
        const [lo, hi] = ev?.charger?.range || [6, 16];
        const dr = (this._svDraft ||= {}), tm = (this._svT ||= {});
        const cur = this._svVal(k, k === "amps" ? set.amps ?? hi : set[field] ?? ({ bkwh: 20, bkm: 100 }[k] ?? 10));
        const v = k === "amps" ? Math.max(lo, Math.min(hi, cur + d))
          : k === "bkm" ? Math.max(10, Math.min(1000, cur + d * (cur + d * 0.5 < 100 ? 10 : 25)))
          : Math.max(1, Math.min(100, cur + (cur + d * 0.5 < 10 ? d : d * 5)));
        if (v === cur) return;
        dr[k] = { v, at: Date.now(), sent: false };
        clearTimeout(tm[k]);
        tm[k] = setTimeout(() => { if (dr[k]) { dr[k].sent = true; dr[k].at = Date.now(); } send({ [field]: v }); }, 700);
        const blind = k === "bkwh" || k === "bkm";
        if (!blind) this._xFine = k === "amps" ? "amp" : "kwh";
        this._renderCar();
        if (!blind) this._fineOpen(this._xFine);
        this.shadowRoot.querySelector(`[data-sched="${a}"]`)?.focus();
        return;
      }
      else if ((!sc?.auto || sc.paused) && /^(pref-|once-|spd-|amt-)/.test(a)) {
        // The automation ended since the options were drawn: an option takes over again with its tile.
        if (!sc?.auto && !(await this._ask(t("sched.autoQ"), t("x.autoText")))) return;
        const change = { auto: true, choice: a.startsWith("spd-") || a.startsWith("amt-") ? "now" : a === "once-1" ? "single" : "smart" };
        if (a.startsWith("pref-")) { change.prefer = a.slice(5); if (cur === "single") change.choice = "single"; }
        if (a.startsWith("spd-")) change.speed = a.slice(4);
        if (a.startsWith("amt-")) change.by_amount = a === "amt-1";
        send(change);
        if (a === "spd-fixed" || a === "amt-1") this._fineOpen(a === "amt-1" ? "kwh" : "amp");
      }
      // The chosen "fixed" or "amount" again opens or closes its stepper; choosing it opens it.
      else if (a === "spd-fixed" || a === "amt-1") {
        const f = a === "amt-1" ? "kwh" : "amp", set = sc?.settings || {};
        const chosen = a === "amt-1" ? !!set.by_amount : set.speed === "fixed";
        if (!chosen) { send(a === "amt-1" ? { by_amount: true } : { speed: "fixed" }); this._fineOpen(f); }
        else this._fineOpen(this._xFine === f ? null : f);
      }
      else if (a.startsWith("amt-")) { if (!!sc?.settings?.by_amount !== (a === "amt-1")) send({ by_amount: a === "amt-1" }); }
      else if (a.startsWith("pref-")) { if (sc?.settings?.prefer !== a.slice(5)) send({ prefer: a.slice(5) }); }
      else if (a === "once-0" || a === "once-1") { const k = a === "once-1" ? "single" : "smart"; if (cur !== k) send({ choice: k }); }
      else if (a.startsWith("spd-")) { if ((sc?.settings?.speed || "fast") !== a.slice(4)) send({ speed: a.slice(4) }); }
    });
  }

  // One stepper of the "now" tile at a time, open while it is used: it closes 6 s after the last
  // tap, later while the pointer or the focus is still on it.
  _fineOpen(f) {
    clearTimeout(this._xFineT);
    if (this._xFine !== f) { this._xFine = f; this._xFineAt = Date.now(); this._renderCar(); }
    if (!f) return;
    const close = () => {
      const el = this.shadowRoot.querySelector(".xfine");
      if (el && (el.matches(":hover") || el.contains(this.shadowRoot.activeElement))) { this._xFineT = setTimeout(close, 3000); return; }
      this._xFine = null; this._renderCar();
    };
    this._xFineT = setTimeout(close, 6000);
  }

  _ask(title, text) {
    return ask(this.shadowRoot, title, text, { ok: t("apply"), cancel: t("ap.dismiss") });
  }

  // The charge target: the Home Energy Center's own.
  _setTarget(v) {
    this._evWs({ type: "home_energy_center/ev_schedule", target: v })
      .catch((err) => this._toast(t("car.failed", { e: err?.message || err }), true));
  }

  async _evControl(change, to) {
    const err = to ? null : this.shadowRoot.getElementById("carerr");
    if (err) err.textContent = "";
    try {
      await this._evWs({ type: "home_energy_center/ev_control", ...change }, to);
      this._toast(t("car.applied"));
    } catch (e) {
      if (err) err.textContent = t("car.failed", { e: e?.message || e });
      if (!err?.offsetParent) this._toast(t("car.failed", { e: e?.message || e }), true);
    }
  }

  // The home batteries and the balcony storages, each on a card of its own.
  _renderBattery() {
    const $ = (id) => this.shadowRoot.getElementById(id), stores = storesOf(this._data);
    for (const el of this.shadowRoot.querySelectorAll(".xst")) if (!stores.some((x) => x.k === el.id)) el.remove();
    for (const x of stores) if (x.id && !$(x.k)) {
      const el = document.createElement("section");
      el.className = "card xst";
      el.id = x.k;
      el.hidden = true;
      if (x.kind === "bat") $("bal").before(el); else $("bal").parentElement.append(el);
      this._wireLimits(el);
      const ro = new ResizeObserver(() => this._fitLine(el));
      ro.observe(el);
      this._ros.push(ro);
    }
    for (const k of ["bat", "bal"]) if (!stores.some((x) => x.k === k)) $(k).hidden = true;
    for (const x of stores) this._storageCard(x, x.kind === "bal" ? this._bankShare(x, stores) : "");
    this._ctlSync();
    this._renderHouse();
  }

  // Several balcony storages at work: what they cover together and each one's part.
  _bankShare(x, stores) {
    const on = stores.filter((y) => y.kind === "bal" && y.b.bank && !y.b.bank.dry && !y.b.bank.foreign && !y.b.bank.missing?.length), k = x.b.bank;
    if (!k || !on.length || (on.length < 2 && on.includes(x)) || k.missing?.length) return "";
    if (!on.includes(x)) return `<p class="fine">${esc(t("bank.share.own"))}</p>`;
    const w = (y) => y.b.bank.sent_w ?? y.b.bank.want_w ?? 0, sum = on.reduce((a, y) => a + w(y), 0);
    return `<div class="bshare"><b>${esc(t("bank.share.sum", { w: this._fmt(sum) }))}</b><div class="sb" aria-hidden="true">${on.map((y) => `<i${y === x ? ' class="me"' : ""} style="flex:${Math.max(1, w(y))}"></i>`).join("")}</div>`
      + `<ul>${on.map((y) => `<li>${esc(y.b.name)} <b>${esc(this._fmt(w(y)))}</b></li>`).join("")}</ul><small>${esc(t("bank.share.how", { w: k.out_max_w ? this._fmt(k.out_max_w) : "" }))}</small></div>`;
  }

  // ---------- appliances with a start window ----------

  // One row per appliance: its state in a word, one sentence, at most two buttons.
  _renderAppliances() {
    const box = this.shadowRoot.getElementById("aplin"), list = this._data.appliances;
    box.hidden = !list?.length;
    if (box.hidden) { this._aplCard(); return; }
    if (this._v2) { this._put(box, appliancesV2(this, list)); this._aplCard(); return; }
    const rows = list.map((x) => {
      const r = this._apRow(x);
      const acts = r.acts.map(([act, k, main]) => `<button type="button" class="btn${main ? " primary" : ""}" data-act="${act}" data-id="${esc(x.id)}"${act === "ap-ready" ? ' aria-haspopup="dialog"' : ""}>${esc(t(k))}</button>`).join("");
      // Nothing planned: on a phone one short line with the button beside it; the dialog says where the figures come from.
      const idle = x.state === "off", what = idle ? `<span class="lg">${r.what}</span><span class="shrt">${esc(t("ap.progShort", { d: this._dur(x.program.minutes), x: this._kwh(x.program.kwh, 1) }))}</span>` : r.what;
      return `<li class="dev${idle ? " idle" : ""}"><span class="ico${x.state === "off" ? " off" : ""}" style="--c:var(--${r.c})">${tileIcon(guessIcon(x.icon, x.name))}</span>`
        + `<div class="nm"><b>${esc(x.name)}</b>${x.state !== "off" ? `<span class="badge" style="--c:var(--${r.c})">${esc(t(`ap.st.${x.state}`))}</span>` : ""}</div>`
        + `<div class="acts">${acts}</div><p class="what">${what}</p>`
        + (r.run != null ? `<div class="prog" role="progressbar" aria-label="${esc(x.name)}" aria-valuenow="${Math.round(r.run * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${r.run * 100}%"></i></div>` : "")
        + "</li>";
    }).join("");
    this._put(box, rows);
    this._aplCard();
  }

  // One card for all the devices: the appliances with a start window, then the devices on solar
  // surplus and the heat pump as sections of their own.
  _aplCard() {
    const list = this._data.appliances || [], $ = (id) => this.shadowRoot.getElementById(id);
    const card = $("apl");
    card.hidden = $("aplin").hidden && $("house").hidden;
    if (card.hidden) return;
    const busy = list.filter((x) => x.state !== "off" && x.state !== "done").length;
    this._put($("aplhd"), this._v2 ? `<h3>${esc(t("ap.title"))}</h3>` : `<span class="cico" style="--c:var(--dev)">${tileIcon("washer")}</span><h3>${esc(t("ap.title"))}</h3>${busy ? `<span class="upto">${esc(t("ap.busy", { n: busy, of: list.length }))}</span>` : ""}`);
  }

  _apFail(err) {
    this._toast(t("car.failed", { e: err?.message || err }), true);
  }

  _houseWS(change) {
    this._hass.callWS({ type: "home_energy_center/house", ...change }).catch((err) => this._toast(t("car.failed", { e: err?.message || err }), true));
  }

  // What the Home Energy Center switches beside the car: the home battery (lock, grid charge) and devices on
  // solar surplus. Admins turn each automation on and off.
  _renderHouse() {
    const el = this.shadowRoot.getElementById("house"), h = this._data.house;
    el.hidden = !h;
    if (!h) { this._aplCard(); return; }
    const admin = !!this._hass?.user?.is_admin, timeZone = this._haTz();
    const hm = (iso) => clock(iso, timeZone);
    // The heading with the automation's switch; who may not switch reads its state instead.
    const head = (part, title, on, id = "", name = "") => {
      const label = name ? `${name}: ${t(title)}` : t(title);
      return `<div class="swh"><h4>${esc(label)}</h4>${admin
        ? `<button type="button" class="sw" role="switch" aria-checked="${!!on}" aria-label="${esc(`${t("house.auto")}: ${label}`)}" data-act="house-${part}"${id ? ` data-store="${esc(id)}"` : ""} data-on="${on ? "" : "1"}"><span aria-hidden="true">${esc(t("house.auto"))}</span><i></i></button>`
        : `<span class="badge" style="--c:var(--${on ? "ok" : "mute"})">${esc(t(on ? "house.on" : "house.off"))}</span>`}</div>`;
    };
    let html = "";
    const d = h.devices, bats = [["", h.battery], ...Object.entries(h.batteries || {})];
    for (const [id, b] of bats) if (b && (this.shadowRoot.getElementById(id ? `bat~${id}` : "bat")?.hidden ?? true)) {
      const state = !b.on ? "house.bat.offText" : b.charging ? "house.bat.charging" : b.locked && b.held ? "house.bat.held" : b.locked ? "house.bat.locked" : "house.bat.idle";
      const plan = (b.plan || []).slice(0, 6).map((p) => t("house.bat.hour", { at: hm(p.t), kwh: this._kwh(p.wh / 1000, 1), ct: this._ct(p.price) })).join(", ");
      html += `<div class="bank">${head("battery", "house.bat.title", b.on, id, bats.length > 1 ? this._storeName(id ? `bat~${id}` : "bat") : "")}<p>${esc(t(state, { t: b.held ? hm(b.held) : "" }))}</p>`
        + (b.on && b.limited ? `<p class="fine">${esc(t("house.bat.limited"))}</p>` : "")
        + (b.on && b.throttled ? `<p class="fine">${esc(t("house.bat.throttled"))}</p>` : "")
        + (b.on && plan ? `<p>${esc(t("house.bat.plan", { list: plan }))}</p>` : "")
        + (b.on && b.no_prices ? `<p class="fine">${esc(t("house.bat.noPrices"))}</p>` : "")
        + (b.foreign?.length ? `<p class="warn">${esc(t("house.bat.foreign"))}</p>` : "")
        + "</div>";
    }
    if (d) {
      const rows = d.items.map((x) => {
        const state = x.foreign ? "house.dev.foreign" : x.ours ? "house.dev.ours" : x.on ? "house.dev.manual" : "house.dev.idle";
        const need = x.need_w ? `${this._fmt(x.need_w)}, ${t(x.before_car ? "house.dev.before" : "house.dev.after")}` : t("house.dev.noPower");
        return `<li><b>${esc(x.name)}</b> <span>${esc(t(state))}</span> <small>${esc(need)}</small></li>`;
      }).join("");
      html += `<div class="bank">${head("devices", this._v2 ? "pl.dev.title" : "house.dev.title", d.on)}${this._v2 ? devicesV2(this, d) : `<ul class="hdev">${rows}</ul>`}</div>`;
    }
    const p = h.heat_pump;
    if (p) {
      // SG-Ready: what state it is in and why, and the hours of today it is raised or blocked in.
      // Its lists hold tomorrow's hours too (for the plan): here those of today.
      const today = (list) => (list || []).filter((x) => this._sameDay(new Date(x), new Date()));
      const hours = (list) => this._hourSpans(list);
      const state = !p.on ? t("house.hp.offShort") : t(`house.hp.s${p.state}`) + (p.why ? ` ${t(`house.hp.why.${p.why}`)}` : "");
      html += `<div class="bank">${head("heat_pump", "house.hp.title", p.on)}<p>${esc(state)}</p>`
        + (p.on && today(p.cheap).length ? `<p>${esc(t("house.hp.cheap", { list: hours(today(p.cheap)) }))}</p>` : "")
        + (p.on && today(p.force).length ? `<p>${esc(t("house.hp.force", { list: hours(today(p.force)) }))}</p>` : "")
        + (p.on && today(p.dear).length ? `<p>${esc(t("house.hp.dear", { list: hours(today(p.dear)) }))}</p>` : "")
        + (p.foreign?.length ? `<p class="warn">${esc(t("house.hp.foreign"))}</p>` : "")
        + "</div>";
    }
    el.hidden = !html;
    this._put(el, html);
    this._aplCard();
  }

  // share: how the need is split, above its control.
  _storageCard(x, share) {
    const { k: id, kind, id: store, b, charge, discharge, soc } = x;
    this._ctlNote = this._v2 && b?.soc != null; // with V2 the card itself says when a control is paused
    const auto = kind === "bat" && this._houseBat(store), ctl = this._bankHtml(b?.bank, store, share) + (auto ? this._houseBatHtml(auto, store) : "");
    const box = this.shadowRoot.getElementById(id);
    // The balcony card also holds the control, so it stays without a charge level.
    box.hidden = !b || (b.soc == null && !b.bank);
    if (box.hidden || this._limDrag === id) return; // not under the finger
    if (b.soc == null) {
      this._put(box, `<div class="chead"><span class="cico" style="--c:var(--mute)">${tileIcon("balcony")}</span><h3>${esc(b.name)}</h3></div>${ctl}`);
      return;
    }
    const pct = (v) => `${Math.round(v)} %`, o = b.outlook, peak = o?.soc_peak_today;
    const charging = charge > 0, c = kind === "bal" ? "bkw" : charging ? "bat-in" : "bat";
    const badge = charging ? t("bat.charging", { x: this._fmt(charge) }) : discharge > 0 ? t("bat.discharging", { x: this._fmt(discharge) }) : t("pill.rest");
    const goal = peak != null && peak > b.soc + 1 ? peak : null;
    // Time as the value, the day below it: "19 Uhr" / "heute" fits the small stat box in every language.
    // Already at the reserve: it is reached now, not at the hour the forecast falls below it.
    const reserveAt = b.reserve != null && b.soc <= b.reserve + 0.5 && !charging ? [t("now"), ""] : o?.reserve_at ? [t("hour", { h: o.reserve_at.hour + 1 }), t(`dayl.${o.reserve_at.day === this._hist?.hours[this._hist.now_index]?.day ? "today" : "tomorrow"}`)] : null;
    // The limits with a number entity are handles on the bar. A value just sent holds until the battery
    // reports it; a cloud device can take a while.
    const lim = {};
    for (const w of ["min", "max"]) {
      const l = b.limits?.[w], key = `${id}:${w}`, sent = this._limSent?.[key];
      if (!l || !this._hass?.user?.is_admin) continue;
      if (sent && (Math.abs(l.value - sent.v) < 0.5 || Date.now() > sent.until)) delete this._limSent[key];
      lim[w] = { ...l, v: this._limSent?.[key]?.v ?? l.value };
    }
    const reserve = lim.min?.v ?? b.reserve, top = lim.max?.v ?? b.max_soc ?? 100;
    const handle = (w) => {
      const l = lim[w], txt = t(w === "min" ? "reserve" : "bat.max", { p: pct(l.v) });
      return `<span class="lim" role="slider" tabindex="0" data-lim="${w}" data-bat="${id}" data-step="${l.step}" data-other="${lim[w === "min" ? "max" : "min"]?.v ?? (w === "min" ? b.max_soc ?? 100 : b.reserve ?? 0)}" aria-label="${esc(t(w === "min" ? "bat.limMin" : "bat.limMax"))}" aria-valuemin="${l.min}" aria-valuemax="${l.max}" aria-valuenow="${l.v}" aria-valuetext="${esc(txt)}" style="left:${l.v}%"></span>`;
    };
    const chips = [reserveAt ? [t("bat.reserveAt"), [reserveAt[0], reserveAt[1]].filter(Boolean).join(" ")] : null,
      o?.soc_sunset != null ? [t("bat.sunset"), pct(o.soc_sunset)] : null, ...this._carChips(o?.car, pct)].filter(Boolean);
    const ends = (lim.min ? handle("min") : `<span class="res" style="left:${reserve}%"></span>`)
      + (lim.max ? handle("max") : top < 100 ? `<span class="res" style="left:${top}%"></span>` : "");
    const below = [{ v: reserve, dn: true, k: "min", html: esc(t("reserve", { p: pct(reserve) })) },
      ...(lim.max || top < 100 ? [{ v: top, dn: true, k: "max", html: esc(t("bat.max", { p: pct(top) })) }] : [])];
    const aria = t("bat.aria", { soc: pct(b.soc), goal: goal != null ? pct(goal) : "", res: pct(reserve) });
    if (this._v2) {
      this._put(box, storageV2(this, x, { c, charging, discharging: discharge > 0, goal, icon: kind === "bal" ? "balcony" : "bat", chips: this._carChips(o?.car, pct),
        badge: charging ? t("pl.b.charging", { x: this._fmt(charge) }) : discharge > 0 ? t("pl.b.discharging", { x: this._fmt(discharge) }) : t("pill.rest"),
        line: this._line(c, b.soc, goal, { group: !!(lim.min || lim.max), aria, marks: below }, ends), curve: this._socCurve(b, c, soc, `soc:${id}`), ctl }));
      this._fitLine(box);
      return;
    }
    this._put(box, `<div class="chead"><span class="cico" style="--c:var(--${c})">${tileIcon(kind === "bal" ? "balcony" : "bat")}</span><h3>${esc(b.name)}</h3><span class="badge" style="--c:var(--${charging || discharge > 0 ? c : "mute"})">${esc(badge)}</span>`
      + (!b.capacity_kwh ? info(t("bat.capHint"), t("bat.capHintLabel")) : "") + "</div>"
      + this._line(c, b.soc, goal, {
        group: !!(lim.min || lim.max),
        aria,
        marks: [
          // Now with what is stored, the peak with when it is reached: "Voll / um 13 Uhr".
          { v: b.soc, html: `<b>${pct(b.soc)}</b>${esc(t("now"))}${b.stored_kwh != null ? `, ${esc(this._kwh(b.stored_kwh, 2))}` : ""}` },
          ...(goal != null && goal > b.soc + 6 ? [{ v: goal, html: `<b>${esc(goal >= 99.5 ? t("bat.full") : pct(goal))}</b>${esc(o?.peak_hour != null ? t("bat.at", { h: o.peak_hour % 24 }) : t("bat.today"))}` }] : []),
          ...below,
        ],
      }, ends)
      // What is stored stands at the bar; the tiles say what comes. Without an outlook, the stored energy.
      + `<div class="stats">${b.stored_kwh != null && !reserveAt && o?.soc_sunset == null ? this._stat(t("sh.stored"), this._kwh(b.stored_kwh, 2), b.capacity_kwh ? t("bat.of", { x: this._kwh(b.capacity_kwh, 1) }) : "", "",
        { ic: "bat", c: "bat", bar: b.capacity_kwh ? [["bat", b.stored_kwh / b.capacity_kwh]] : null }) : ""}`
      + (discharge > 0 && b.hours_left != null ? this._stat(t("sh.lasts"), this._dur(b.hours_left * 60)) : "")
      + "</div>"
      // What comes is said in a line of chips, not in tiles that hold one word each.
      + (chips.length ? `<ul class="facts">${chips.map(([l, v]) => `<li>${esc(l)} <b>${esc(v)}</b></li>`).join("")}</ul>` : "")
      + this._socCurve(b, c, soc, `soc:${id}`)
      + ctl);
    this._fitLine(box);
  }

  // The sun the car's plan takes from the home battery, and how full it would get without the car.
  _carChips(car, pct) {
    if (!car) return [];
    const today = this._hist?.hours[this._hist.now_index]?.day;
    const day = car.day === today ? "" : t("dayl.tomorrow").toLowerCase();
    const out = [[t("bat.carTakes", { day }), t("bat.carSun", { x: this._kwh(car.sun_kwh, 1) })]];
    const w = car.peak_without, h = car.peak_hour_without;
    // Only where it makes a difference: a few percent, or full later.
    if (w != null && (w - (car.peak ?? 0) >= 3 || (w >= 99.5 && h != null && car.peak_hour != null && car.peak_hour > h)))
      out.push([t("bat.noCar"), w >= 99.5 && h != null ? t("bat.fullAt", { h: h % 24 }) : pct(w)]);
    return out;
  }

  // A battery's limit handles: dragged, or moved with the arrow keys; sent when let go.
  _wireLimits(box) {
    const signal = this._ac.signal;
    const now = (h) => Number(h.getAttribute("aria-valuenow"));
    // In the entity's own steps, within its range, and never past the other limit.
    const snap = (h, v) => {
      const step = Number(h.dataset.step) || 1;
      const low = Number(h.getAttribute("aria-valuemin")), high = Number(h.getAttribute("aria-valuemax"));
      const min = h.dataset.lim === "min", twin = box.querySelector(`.lim[data-lim="${min ? "max" : "min"}"]`);
      const other = twin ? now(twin) : Number(h.dataset.other);
      const from = min ? low : Math.max(low, Math.min(high, other)), to = min ? Math.min(high, Math.max(low, other)) : high;
      const n = Math.max(Math.ceil((from - low) / step - 1e-9), Math.min(Math.floor((to - low) / step + 1e-9), Math.round((v - low) / step)));
      return Math.round(Math.min(high, low + n * step) * 1000) / 1000;
    };
    const show = (h, v) => {
      const txt = t(h.dataset.lim === "min" ? "reserve" : "bat.max", { p: `${Math.round(v)} %` });
      h.style.left = `${v}%`;
      h.setAttribute("aria-valuenow", v);
      h.setAttribute("aria-valuetext", txt);
      const lb = box.querySelector(`.lb[data-lb="${h.dataset.lim}"]`);
      if (lb) { lb.style.left = `${v}%`; lb.style.setProperty("--p", v); lb.classList.toggle("s", v <= 35); lb.classList.toggle("e", v >= 65); lb.textContent = txt; this._fitLine(box); }
    };
    let drag = null;
    const waiting = {}; // keyboard changes not sent yet, one timer per handle
    const keyOf = (h) => `${h.dataset.bat}:${h.dataset.lim}`;
    const rest = (key) => { const had = key in waiting; clearTimeout(waiting[key]); delete waiting[key]; return had; };
    // Rendered again once nothing is held or waiting: it would set those handles back.
    const done = () => {
      if (drag || Object.keys(waiting).length) return;
      this._limDrag = null; box._html = ""; this._renderBattery();
    };
    const send = (h) => {
      const key = keyOf(h), v = now(h);
      rest(key);
      (this._limSent ||= {})[key] = { v, until: Date.now() + 60000 };
      this._hass.callWS({ type: "home_energy_center/limit", battery: h.dataset.bat.startsWith("bal") ? "balcony" : "home", ...(h.dataset.bat.includes("~") ? { store: h.dataset.bat.split("~")[1] } : {}), which: h.dataset.lim, value: v })
        .catch((err) => { delete this._limSent[key]; this._toast(t("car.failed", { e: err?.message || err }), true); done(); });
      done();
    };
    const at = (e) => {
      const r = drag.h.parentElement.getBoundingClientRect();
      show(drag.h, snap(drag.h, ((e.clientX - r.left) / r.width) * 100));
    };
    box.addEventListener("pointerdown", (e) => {
      const h = e.target.closest(".lim");
      if (!h || e.button) return;
      e.preventDefault();
      h.setPointerCapture(e.pointerId);
      h.focus({ preventScroll: true });
      drag = { h, from: now(h), pending: rest(keyOf(h)) };
      this._limDrag = box.id;
    }, { signal });
    box.addEventListener("pointermove", (e) => { if (drag) at(e); }, { signal });
    box.addEventListener("pointerup", (e) => {
      if (!drag) return;
      at(e);
      const { h, from, pending } = drag;
      drag = null;
      if (pending || now(h) !== from) send(h);
      else done();
    }, { signal });
    box.addEventListener("pointercancel", () => {
      if (!drag) return;
      const { h, pending } = drag;
      drag = null;
      if (pending) send(h);
      else done();
    }, { signal });
    box.addEventListener("keydown", (e) => {
      const h = e.target.closest?.(".lim");
      const by = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, Home: -1e4, End: 1e4 }[e.key];
      if (!h || by == null) return;
      e.preventDefault();
      show(h, snap(h, now(h) + by * (Number(h.dataset.step) || 1)));
      // Sent once the keys rest, not on every step.
      this._limDrag = box.id;
      rest(keyOf(h));
      waiting[keyOf(h)] = setTimeout(() => send(h), 700);
    }, { signal });
  }

  // store: a further plant's id.
  _bankWS(change, store) {
    this._hass.callWS({ type: "home_energy_center/bank", ...(store ? { store } : {}), ...change }).catch((err) => this._toast(t("car.failed", { e: err?.message || err }), true));
  }

  // The balcony battery's control: what it sets (or would set, in the dry run) now, and what the
  // plan changes against charging at once (when it is full, what the peak above its limit loses).
  // Admins switch it on and off, take over after a change from outside, and pick the mode it is left in.
  _bankHtml(k, store = "", share = "") {
    if (!k) return "";
    const at = store ? ` data-store="${esc(store)}"` : "";
    const admin = !!this._hass?.user?.is_admin, live = !k.dry, pre = live ? "bank.on." : "bank.";
    const timeZone = this._haTz(), hm = (iso) => clock(iso, timeZone);
    const p = k.plan, saved = p ? Math.max(0, p.naive_clip_kwh - p.clip_kwh) : 0;
    const note = k.missing.length ? t("bank.missing", { x: k.missing.map((m) => t(`bank.m.${m}`)).join(", ") })
      : k.why ? t(`${pre}why.${k.why}`, { w: this._fmt(k.want_w) }) : "";
    const stats = k.missing.length ? "" : this._kv(t(live ? "bank.on.set" : "bank.would"), this._fmt(k.sent_w ?? k.want_w), t("bank.real", { w: this._fmt(k.real_w) }))
      + (p?.full_at ? this._kv(t("bank.fullAt"), hm(p.full_at), p.held && p.naive_full_at ? t("bank.naiveAt", { x: hm(p.naive_full_at) }) : "") : "")
      + (p && p.naive_clip_kwh >= 0.01 ? this._kv(t("bank.saved"), this._kwh(saved, 2), t("bank.clip", { x: this._kwh(p.naive_clip_kwh, 2) })) : "")
      + this._kv(t("bank.cmds"), String(k.cmds_today ?? 0), t(live ? "bank.on.cmdsHint" : "bank.cmdsHint"));
    const hint = !k.day ? "" : !k.has_forecast ? t("bank.noFc") : !k.forecast ? t("bank.fcWait") : "";
    const badge = k.foreign ? ["bank.paused", "warnc"] : live ? ["bank.live", "ok"] : ["bank.dry", "mute"];
    const foreign = k.foreign ? `<p class="warn">${esc(t("bank.foreign", { what: t(`bank.fw.${k.foreign.what}`) }))}</p>` : "";
    const fail = (live || k.fail === "release") && k.fail ? `<p class="warn">${esc(t(`bank.fail.${k.fail}`))}</p>` : "";
    let ctl = "";
    if (admin && k.can) {
      const btn = k.foreign ? `<button type="button" class="btn primary" data-act="bank-take"${at}>${esc(t("bank.take"))}</button>`
        : k.on ? `<button type="button" class="btn" data-act="bank-off"${at}>${esc(t("bank.stop"))}</button>`
        : `<button type="button" class="btn primary" data-act="bank-on"${at}>${esc(t("bank.start"))}</button>`;
      const prior = k.prior && k.prior !== k.ctl_option ? k.prior : null;
      const opts = [["", prior ? t("bank.fb.prior", { x: prior }) : t("bank.fb.keep")], ...(prior ? [["keep", t("bank.fb.keep")]] : []),
        ...k.options.filter((o) => o !== k.ctl_option && o !== prior).map((o) => [o, o])];
      const day = `<div class="row"><div><b>${esc(t("bank.day.label"))}</b><small>${esc(t(k.day ? "bank.day.on" : "bank.day.off"))}</small></div>`
        + `<button type="button" class="sw" role="switch" aria-checked="${k.day ? "true" : "false"}" aria-label="${esc(t("bank.day.label"))}" data-act="bank-day"${at}></button></div>`;
      const sel = `<label class="row"><div><b>${esc(t("bank.fb.label"))}</b><small>${esc(t("bank.fb.hint"))}</small></div><select data-bank-fb${at}>${opts.map(([v, l]) => `<option value="${esc(v)}"${(k.fallback || "") === v ? " selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
      const meter = k.leave_meter ? `<p class="warn">${esc(t("bank.fb.meter", { x: k.leave }))}</p>` : "";
      ctl = `<div class="bset">${day}${sel}${meter}</div><div class="bgo">${btn}${!k.on && !k.foreign ? `<span>${esc(t("bank.go.dry"))}</span>` : ""}</div>`;
    } else if (!k.can && k.output_id) {
      ctl = `<p class="fine">${esc(t("bank.cannot"))}</p>`;
    }
    const w = this._fmt(k.sent_w ?? k.want_w);
    const sum = k.foreign ? t(`bank.fw.${k.foreign.what}`) : fail ? t("bank.sv.fail") : k.missing.length ? t("bank.sv.missing") : t(live ? "bank.sv.live" : "bank.sv.dry", { w });
    return this._ctlFold(store ? `bank~${store}` : "bank", badge, sum, foreign + fail + share + (note ? `<p>${esc(note)}</p>` : "") + (stats ? `<dl class="kv">${stats}</dl>` : "")
      + (hint ? `<p class="fine">${esc(hint)}</p>` : "") + ctl, !!((k.foreign && !this._ctlNote) || fail || k.missing.length));
  }

  // The redraw keeps a fold open or shut as it is (the user's choice), so a warning opens it here,
  // and once the warning is gone it goes back to what this device chose.
  _ctlSync() {
    this._ctlForced ||= {};
    for (const d of this.shadowRoot.querySelectorAll("details.sctl")) {
      const k = d.dataset.ctl;
      if (d.dataset.force) { d.open = true; this._ctlForced[k] = true; }
      else if (this._ctlForced[k]) { d.open = !!this._ctlOpen[k]; delete this._ctlForced[k]; }
    }
  }

  // A storage's control as one fold: shut, a line with its state and what it does; open, all of it.
  // It opens by itself while something needs a look; otherwise this device remembers open or shut.
  _ctlFold(key, [label, c], sum, body, force) {
    const open = force || !!this._ctlOpen[key];
    return `<details class="sctl" data-ctl="${key}"${force ? ' data-force="1"' : ""}${open ? " open" : ""}><summary><h4>${esc(t("bank.title"))}</h4>`
      + `<span class="badge" style="--c:var(--${c})">${esc(t(label))}</span><span class="sv">${esc(sum)}</span>${uiIcon("chev", 16)}</summary><div class="bank">${body}</div></details>`;
  }

  // The home battery's automation, in the battery's own card.
  _houseBatHtml(b, store = "") {
    const admin = !!this._hass?.user?.is_admin, timeZone = this._haTz();
    const hm = (iso) => clock(iso, timeZone);
    const state = !b.on ? "house.bat.offText" : b.charging ? "house.bat.charging" : b.locked && b.held ? "house.bat.held" : b.locked ? "house.bat.locked" : "house.bat.idle";
    const plan = b.on ? (b.plan || []).slice(0, 6) : [];
    const foreign = !!b.foreign?.length;
    const badge = foreign ? ["house.bat.out", "warnc"] : b.on ? ["house.sOn", "ok"] : ["house.sOff", "mute"];
    const sum = foreign ? t("house.bat.sv.foreign") : !b.on ? t("house.bat.sv.off") : b.charging ? t("house.bat.sv.charging") : b.locked ? t("house.bat.sv.locked")
      : plan.length ? t("house.bat.sv.plan", { at: hm(plan[0].t), kwh: this._kwh(b.plan.reduce((a, x) => a + (x.wh || 0), 0) / 1000, 1) }) : t("house.bat.sv.idle");
    const body = (foreign ? `<p class="warn">${esc(t("house.bat.foreign"))}</p>` : "") + `<p>${esc(t(state, { t: b.held ? hm(b.held) : "" }))}</p>`
      + (b.on && b.limited ? `<p class="fine">${esc(t("house.bat.limited"))}</p>` : "")
      + (b.on && b.throttled ? `<p class="fine">${esc(t("house.bat.throttled"))}</p>` : "")
      + (plan.length ? `<h5 class="hpt">${esc(t("house.bat.planTitle"))}</h5><ul class="hplan">${plan.map((x) => `<li>${esc(hm(x.t))}<span>${esc(`${this._kwh(x.wh / 1000, 1)} · ${this._ct(x.price)}`)}</span></li>`).join("")}</ul>` : "")
      + (b.on && b.no_prices ? `<p class="warn">${esc(t("house.bat.noPrices"))}</p>` : "")
      + (admin ? `<div class="bgo"><button type="button" class="btn${b.on ? "" : " primary"}" data-act="house-battery"${store ? ` data-store="${esc(store)}"` : ""} data-on="${b.on ? "" : "1"}">${esc(t(b.on ? "house.stop" : "house.start"))}</button></div>` : "");
    return this._ctlFold(store ? `house~${store}` : "house", badge, sum, body, (foreign && !this._ctlNote) || !!(b.on && b.no_prices));
  }

  // Charge level over the last and next 24 hours: measured as a solid line with a soft area,
  // the forecast dashed, the reserve as a faint rule and "now" as a vertical mark.
  _socCurve(b, c, soc, hv) {
    const h = this._hist;
    if (!h) return "";
    const ni = h.now_index, from = Math.max(0, ni - 24), to = Math.min(h.hours.length - 1, ni + 24);
    const pts = [];
    for (let i = from; i <= to; i++) {
      const v = i === ni ? b.soc : soc(h.hours[i]);
      pts.push(v == null ? null : Math.max(0, Math.min(100, v)));
    }
    if (pts.filter((v) => v != null).length < 3) return "";
    const W = 10, H = 100, n = pts.length, nowX = (ni - from) * W;
    const y = (v) => (4 + (100 - v) * 0.92).toFixed(2);
    const path = (a, z) => {
      let d = "", pen = false;
      for (let i = a; i <= z; i++) {
        if (pts[i] == null) { pen = false; continue; }
        d += `${pen ? "L" : "M"}${i * W} ${y(pts[i])}`;
        pen = true;
      }
      return d;
    };
    const past = path(0, ni - from), fc = path(ni - from, n - 1);
    const lab = (i) => { const e = h.hours[i]; return `${t(`dayl.${this._dayKey(e.day)}`)} ${t("hour", { h: e.hour })}`; };
    this._hv[hv] = {
      n, line: true, c,
      at: (i) => (pts[i] == null ? null : {
        y: Number(y(pts[i])) / H,
        html: this._tipHtml(lab(from + i) + (from + i === ni ? ` · ${t("now")}` : from + i > ni ? ` · ${t("bat.forecast")}` : ""), [[c, t("hv.soc"), `${Math.round(pts[i])} %`]]),
      }),
    };
    return `<div class="chart soc" style="--c:var(--${c})"><div class="socp"><span class="ymax" aria-hidden="true">100 %</span><span class="ymid" aria-hidden="true">50 %</span><svg data-hv="${hv}" viewBox="${-W / 2} 0 ${(n - 1) * W + W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(t("bat.curveAria") + ". " + t("soc.sum", { min: Math.round(Math.min(...pts.filter((v) => v != null))) + " %", max: Math.round(Math.max(...pts.filter((v) => v != null))) + " %" }))}">`
      + [100, 50].map((v) => `<line class="gl" x1="${-W / 2}" x2="${(n - 1) * W + W / 2}" y1="${y(v)}" y2="${y(v)}" vector-effect="non-scaling-stroke"/>`).join("")
      + (b.reserve != null ? `<line class="rs" x1="${-W / 2}" x2="${(n - 1) * W + W / 2}" y1="${y(b.reserve)}" y2="${y(b.reserve)}" vector-effect="non-scaling-stroke"/>` : "")
      + `<path class="ln" d="${past}" vector-effect="non-scaling-stroke"/><path class="ln fc" d="${fc}" vector-effect="non-scaling-stroke"/>`
      + `<line class="nw" x1="${nowX}" x2="${nowX}" y1="0" y2="${H}" vector-effect="non-scaling-stroke"/></svg></div>`
      + `<div class="axis"><span>${esc(lab(from))}</span><span>${esc(t("now"))}</span><span>${esc(lab(to))}</span></div>`
      + `<div class="mixl"><span><i></i>${esc(t("bat.measured"))}</span><span><i class="d"></i>${esc(t("bat.forecast"))}</span>${b.reserve != null ? `<span><i class="r"></i>${esc(t("reserve", { p: `${Math.round(b.reserve)} %` }))}</span>` : ""}</div></div>`;
  }

  // ---------- day and period balance ----------

  _renderDay() {
    const box = this.shadowRoot.getElementById("day"), h = this._hist;
    if (this._off >= 2) { this._renderOldDay(box); return; }
    box.hidden = !h;
    if (!h) return;
    const f = h.forecast, now = h.hours[h.now_index], today = this._dayK === "today";
    const tot = h.totals[this._dayK], vs = this._dayBefore(tot);
    const stats = tot
      ? this._periodTiles(tot, { kwh: (v) => this._kwh(v), cost: tot.cost_eur, sun: today && f.today_pv_kwh != null ? t("day.fc", { x: this._kwh(f.today_pv_kwh) }) : null,
        sunBar: today && f.today_pv_kwh > 0 ? [["pv", tot.pv_kwh / f.today_pv_kwh]] : null, vs })
      : `<p class="rest">${esc(t("day.none"))}</p>`;
    // Hourly bars of the day by source; forecast hours lighter.
    const items = this._dayItems(this._dayK);
    const chart = this._bars(items.map((x) => x.v), {
      axis: [0, 12, 23].map((hh) => t("hour", { h: hh })),
      tip: (i) => t("hour", { h: items[i].hour }), key: "day",
    });
    const d = this._data;
    const names = new Map([...d.sources.pv, ...d.consumers].map((x) => [x.id, x.name]));
    const missing = (h.missing || []).map((id) => names.get(id) || id);
    // Counters without statistics are told apart from powers: their hours come from the power, nothing is lost.
    const meters = (h.meters_missing || []).map((id) => names.get(id) || this._hass?.states[id]?.attributes?.friendly_name || id);
    const note = esc(t("day.note", { upTo: today && now ? t("hour", { h: now.hour }) : "" }))
      + (missing.length ? `<br><br>${t("day.noteMissing", { list: esc(missing.join(", ")) })}` : "")
      + (meters.length ? `<br><br>${t("day.noteMeters", { list: esc(meters.join(", ")) })}` : "")
      + (tot?.from_power_hours ? `<br><br>${esc(t("bal.fromPower", { n: tot.from_power_hours }))}` : "")
      + (tot?.guard_hours ? `<br><br>${esc(t("bal.guard", { n: tot.guard_hours }))}` : "");
    const own = tot?.self_sufficiency != null ? this._pc(tot.self_sufficiency) : null;
    let head = t("day.title"), sub = [];
    if (tot?.savings_eur > 0) { head = t(today ? "day.saveToday" : "day.saveYesterday", { x: this._money(tot.savings_eur) }); if (own) sub.push(t("bal.own", { p: own })); }
    else if (own) head = t(today ? "day.headToday" : "day.headYesterday", { p: own });
    if (tot?.self_consumption != null) sub.push(t("bal.selfUsed", { p: this._pc(tot.self_consumption) }));
    const csv = `<button type="button" class="ib" data-act="csv" aria-label="${esc(t("day.csv"))}" title="${esc(t("day.csv"))}">${uiIcon("download", 20)}</button>`;
    if (this._v2) {
      const badge = missing.length ? `<span class="badge" style="--c:var(--warnc)">${esc(t("day.missing", { n: missing.length }))}</span>` : "", tools = badge + csv + info(note, t("day.about"));
      if (!tot) { balanceBox(this, box, `<div class="chead">${this._balTitle(t("day.title"), [])}${tools}</div>${stats}${chart}`, true); return; }
      balanceBox(this, box, this._dayCards({ title: tot.savings_eur > 0 ? head : t("day.title"), tools, tot, vs, items, chart, fc: today ? f.today_pv_kwh : null,
        note: t(today ? "day.vsSoFar" : "day.vs", { h: now ? t("hour", { h: now.hour }) : "" }) }));
      return;
    }
    balanceBox(this, box, `<div class="chead">${this._balTitle(head, sub)}${missing.length ? `<span class="badge" style="--c:var(--warnc)">${esc(t("day.missing", { n: missing.length }))}</span>` : ""}${csv}${info(note, t("day.about"))}</div>`
      + this._autoLine() + chart + (tot ? `<div class="stats">${stats}</div>${this._vsNote(tot, vs, t(today ? "day.vsSoFar" : "day.vs", { h: now ? t("hour", { h: now.hour }) : "" }))}` : stats));
  }

  // A day before yesterday, and the one before the day shown to compare with: asked from the server,
  // as the timeline holds only yesterday and today.
  _loadDay() {
    if (this._per !== "day") return;
    this._loadAuto();
    for (const off of [this._off, this._off + 1]) if (off >= 2 && this._off) this._loadOneDay(off);
  }

  async _loadOneDay(off) {
    const day = this._haNow(-off).date, k = `day:${day}`, kept = this._balPer;
    if (kept[k] || !this._hass) return;
    const x = kept[k] = {};
    try {
      const r = await this._hass.callWS({ type: "home_energy_center/balance_day", day });
      if (r.available) { x.data = r; if (r.first_day) this._balFirst = r.first_day.slice(0, 7); }
      else x.fail = true;
    } catch (err) {
      x.fail = true;
      console.debug("Home Energy Center: earlier day unavailable", err);
    }
    if (this._tab === "bilanz" && kept === this._balPer && this._per === "day" && [this._off, this._off + 1].some((o) => day === this._haNow(-o).date)) this._renderPeriod();
  }

  _dayCards({ title, tools, tot, vs, items, chart, note, fc = null }) {
    const day = this._haNow(-this._off).date;
    const kwh = (v) => this._kwh(v);
    return balanceCards(this, { title, tools, own: tot.self_sufficiency, mix: mixOf(items.map((x) => x.v)), auto: this._autoLine(), foot: this._off ? whyRow(this, day) : "", unit: "hour", chart,
      rows: balanceRows(this, tot, { kwh, cost: tot.cost_eur, fc, vs }), note: this._vsNote(tot, vs, note) });
  }

  _renderOldDay(box) {
    const x = this._balPer[`day:${this._haNow(-this._off).date}`];
    box.hidden = false;
    if (!x?.data) {
      balanceBox(this, box, `<div class="chead"><div class="cttl"><h3>${esc(t("day.title"))}</h3></div></div>` + (x?.fail
        ? `<p class="rest">${esc(t("bal.failedPart"))}</p><button type="button" class="btn" data-act="bal-retry">${esc(t("retry"))}</button>` : `<p class="rest">${esc(t("bal.computing"))}</p>`), true);
      return;
    }
    const tot = x.data.total, vs = this._dayBefore(tot), by = new Map(x.data.hours.map((e) => [e.hour, e]));
    if (!tot) { balanceBox(this, box, `<div class="chead"><div class="cttl"><h3>${esc(t("day.title"))}</h3></div></div><p class="rest">${esc(t("day.none"))}</p>`, true); return; }
    const items = Array.from({ length: 24 }, (_, hh) => { const e = by.get(hh); return { hour: hh, v: e ? { sun: e.sun / 1000, bat: e.bat / 1000, grid: e.grid / 1000, exp: e.exp / 1000, fc: false } : null }; });
    const chart = this._bars(items.map((i) => i.v), { axis: [0, 12, 23].map((hh) => t("hour", { h: hh })), tip: (i) => t("hour", { h: items[i].hour }), key: "day" });
    const own = tot.self_sufficiency != null ? this._pc(tot.self_sufficiency) : null, sub = [];
    let head = t("day.title");
    if (tot.savings_eur > 0) { head = t("day.saveDay", { x: this._money(tot.savings_eur) }); if (own) sub.push(t("bal.own", { p: own })); }
    else if (own) head = t("day.headDay", { p: own });
    if (tot.self_consumption != null) sub.push(t("bal.selfUsed", { p: this._pc(tot.self_consumption) }));
    if (this._v2) {
      balanceBox(this, box, this._dayCards({ title: tot.savings_eur > 0 ? head : t("day.title"), tools: info(esc(t("day.note", { upTo: "" })), t("day.about")), tot, vs, items, chart, note: t("day.vs") }));
      return;
    }
    balanceBox(this, box, `<div class="chead">${this._balTitle(head, sub)}${info(esc(t("day.note", { upTo: "" })), t("day.about"))}</div>`
      + this._autoLine() + chart + `<div class="stats">${this._periodTiles(tot, { kwh: (v) => this._kwh(v), cost: tot.cost_eur, vs })}</div>${this._vsNote(tot, vs, t("day.vs"))}`);
  }

  // The calendar under the day's name: any day from the first one with data to today.
  _calHtml() {
    if (this._per !== "day") return this._calGrid();
    const today = this._haNow().date, first = `${this._balFirst || this._bal?.first_month || today.slice(0, 7)}-01`;
    const sel = this._haNow(-this._off).date, ym = this._cal.ym || sel.slice(0, 7), [y, m] = ym.split("-").map(Number);
    const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7, n = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const title = new Date(Date.UTC(y, m - 1, 1, 12)).toLocaleDateString(this._lang, { month: "long", year: "numeric", timeZone: "UTC" });
    const wd = Array.from({ length: 7 }, (_, i) => `<span>${esc(new Date(Date.UTC(2024, 0, 1 + i, 12)).toLocaleDateString(this._lang, { weekday: "short", timeZone: "UTC" }).replace(/\.$/, "").slice(0, 2))}</span>`).join("");
    const nav = (d, dis, rot, lab) => `<button type="button" class="ib" data-act="calnav" data-d="${d}" aria-label="${esc(lab)}"${dis ? " disabled" : ""}>${uiIcon("chev", 18).replace("<svg", `<svg style="transform:rotate(${rot}deg)"`)}</button>`;
    let cells = "<i></i>".repeat(lead);
    for (let d = 1; d <= n; d++) {
      const iso = `${ym}-${String(d).padStart(2, "0")}`, off = iso > today || iso < first;
      cells += `<button type="button" data-act="calday" data-day="${iso}"${iso === sel ? ' aria-pressed="true"' : ""}${iso === today ? ' class="now"' : ""}${off ? " disabled" : ""}>${d}</button>`;
    }
    return `<div class="cal" role="dialog" aria-label="${esc(t("cal.pick"))}"><div class="calh">${nav(-1, `${ym}-01` <= first.slice(0, 7) + "-01", 90, t("cal.prev"))}<b>${esc(title)}</b>${nav(1, ym >= today.slice(0, 7), -90, t("cal.next"))}</div>`
      + `<div class="calw" aria-hidden="true">${wd}</div><div class="calg">${cells}</div><button type="button" class="btn calt" data-act="calday" data-day="${today}">${esc(t("day.today"))}</button></div>`;
  }

  // The same for a month (twelve in a year) and for a year.
  _calGrid() {
    const per = this._per, now = this._haNow().date, first = this._balFirst || this._bal?.first_month || now.slice(0, 7);
    const sel = this._balPart()?.label || "", y = this._cal.y;
    const nav = (d, dis, rot, lab) => `<button type="button" class="ib" data-act="calnav" data-d="${d}" aria-label="${esc(lab)}"${dis ? " disabled" : ""}>${uiIcon("chev", 18).replace("<svg", `<svg style="transform:rotate(${rot}deg)"`)}</button>`;
    let head = "", cells = "";
    if (per === "year") {
      for (let k = Number(first.slice(0, 4)); k <= Number(now.slice(0, 4)); k++) cells += `<button type="button" data-act="calpick" data-k="${k}"${String(k) === sel ? ' aria-pressed="true"' : ""}${String(k) === now.slice(0, 4) ? ' class="now"' : ""}>${k}</button>`;
    } else {
      head = `<div class="calh">${nav(-1, y <= Number(first.slice(0, 4)), 90, t("cal.prevYear"))}<b>${y}</b>${nav(1, y >= Number(now.slice(0, 4)), -90, t("cal.nextYear"))}</div>`;
      for (let m = 1; m <= 12; m++) {
        const k = `${y}-${String(m).padStart(2, "0")}`, name = new Date(Date.UTC(y, m - 1, 1, 12)).toLocaleDateString(this._lang, { month: "short", timeZone: "UTC" });
        cells += `<button type="button" data-act="calpick" data-k="${k}"${k === sel ? ' aria-pressed="true"' : ""}${k === now.slice(0, 7) ? ' class="now"' : ""}${k > now.slice(0, 7) || k < first ? " disabled" : ""}>${esc(name)}</button>`;
      }
    }
    return `<div class="cal wide" role="dialog" aria-label="${esc(t(`cal.pick.${per}`))}">${head}<div class="calg g${per === "year" ? 4 : 3}">${cells}</div></div>`;
  }

  // The Android app can draw the page under the system navigation bar and still report no inset for
  // it: then the page fills the whole screen and the bottom bar would sit under the system buttons.
  _navInset() {
    const probe = document.createElement("div");
    probe.style.cssText = "position:fixed;visibility:hidden;height:var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px))";
    this.shadowRoot.appendChild(probe);
    const inset = probe.offsetHeight;
    probe.remove();
    const under = inset < 1 && /Android/.test(navigator.userAgent) && matchMedia("(pointer:coarse)").matches && window.innerHeight >= screen.height - 1;
    if (under) this.style.setProperty("--hec-bottom", "48px");
    else this.style.removeProperty("--hec-bottom");
  }

  _pc(v) { return v == null ? "–" : `${Math.round(v * 100)} %`; }

  // Heading of a balance card with an optional line below it.
  _balTitle(head, sub) {
    return `<div class="cttl"><h3>${esc(head)}</h3>${sub.length ? `<p class="csub">${esc(sub.join(" · "))}</p>` : ""}</div>`;
  }

  // Months of Zeitarchiv in a year (they fill gaps) have no car in them: what is shown is at least that much.
  _evMin(p) { return p.ev_without?.length ? "≥ " : ""; }

  _evWithout(p) {
    const list = (p.ev_without || []).map((k) => new Date(`${k}-01T12:00:00`).toLocaleDateString(this._lang, { month: "long", year: "numeric" }));
    return list.length ? t("bal.evWithout", { list: list.join(", ") }) : "";
  }

  // What the automation did on the day shown, and why: one sentence each; "" where it did nothing.
  _autoLine() {
    const r = this._balPer[`auto:${this._haNow(-this._off).date}`]?.data;
    if (!r) return "";
    const from = (a, b) => `${clock(new Date(a), this._haTz())}–${clock(new Date(b), this._haTz())}`, why = (w) => t(`auto.why.${w}`);
    // In one go: from when to when. With breaks: how long.
    const when = (x) => ((new Date(x.to) - new Date(x.from)) / 6e4 <= x.minutes * 1.1 + 2 ? t("auto.at", { x: from(x.from, x.to) }) : this._dur(x.minutes));
    const kwh = (v) => this._kwh(v, v < 10 ? 1 : 0), h = r.house, out = [];
    // "Sun" also charges from the grid when there is none: then the mode and where the power came from.
    const carWhy = (c) => {
      const own = c.kwh ? Math.round(c.own_kwh / c.kwh * 100) : 0;
      return c.mode !== "sun" || own >= 90 ? why(c.mode) : own ? t("auto.sunPart", { p: own }) : t("auto.sunGrid");
    };
    for (const c of r.cars) {
      const gain = c.gain_eur == null || Math.abs(c.gain_eur) < 0.01 ? "" : t(c.gain_eur > 0 ? "auto.saved" : "auto.dearer", { x: this._money(Math.abs(c.gain_eur)) });
      out.push(t("auto.car", { name: c.name || t("n.car"), at: t("auto.at", { x: c.times.map(([a, b]) => from(a, b)).join(", ") }), why: carWhy(c), kwh: kwh(c.kwh) }) + gain);
    }
    if (h.charge) out.push(t("auto.charge", { at: when(h.charge), kwh: h.charge.kwh ? kwh(h.charge.kwh) : "" }));
    if (h.hold) out.push(t("auto.hold", { at: when(h.hold) }));
    if (h.spare) out.push(t("auto.spare", { at: when(h.spare) }));
    if (h.hp_boost) out.push(t("auto.boost", { at: when(h.hp_boost), why: why(h.hp_boost.why || "sun") }));
    if (h.hp_block) out.push(t("auto.block", { at: when(h.hp_block), why: why(h.hp_block.why || "dear") }));
    for (const d of r.devices) out.push(t("auto.dev", { name: d.name, at: when(d) }));
    for (const x of r.runs) out.push(t("auto.run", { name: x.name, at: t("auto.at", { x: from(x.from, x.to) }), why: why(x.sun ? "sun" : "plan"), kwh: kwh(x.kwh) }));
    if (!out.length) return "";
    const first = `<b>${esc(t("auto.title"))}:</b> ${esc(out[0])}`, rest = out.slice(1);
    // One more fits below; more than that folds away.
    if (rest.length < 2) return `<div class="autol">${first}${rest.map((x) => `<br>${esc(x)}`).join("")}</div>`;
    return `<details class="autol"><summary><span>${first}</span><span class="more">+${rest.length}${uiIcon("chev", 16)}</span></summary><ul>${rest.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
  }

  // Asked anew with the balance, and today's every five minutes while it is looked at.
  async _loadAuto() {
    const day = this._haNow(-this._off).date, k = `auto:${day}`, kept = this._balPer, x = kept[k];
    if (!this._hass || (x && (this._off || x.busy || Date.now() - x.at < 3e5))) return;
    const y = kept[k] = { at: Date.now(), busy: true, data: x?.data };
    try {
      const r = await this._hass.callWS({ type: "home_energy_center/auto_day", day });
      if (r.available) y.data = r;
    } catch (err) {
      console.debug("Home Energy Center: the automation's day is unavailable", err);
    }
    y.busy = false;
    if (y.data && this._tab === "bilanz" && kept === this._balPer && this._per === "day" && day === this._haNow(-this._off).date) this._renderDay();
  }

  // How much more or less than in the period compared with: "+12 %". Nothing where one of them is
  // (almost) nothing: the percentage would only be a large number or "−100 %".
  _delta(p, q, k) {
    if (!(p[k] > 0.05) || !(q?.[k] >= (this._per === "day" ? 0.5 : 5))) return "";
    const d = Math.round((p[k] / q[k] - 1) * 100);
    return Math.abs(d) > 999 ? "" : `${d > 0 ? "+" : d < 0 ? "−" : "±"}${Math.abs(d).toLocaleString(this._lang)} %`;
  }

  // What the percentages of the tiles stand against; "" when no tile has one.
  _vsNote(p, q, text, more = "") {
    return ["pv_kwh", "battery_out_kwh", "grid_import_kwh", "grid_export_kwh", "house_kwh"].some((k) => this._delta(p, q, k))
      ? `<p class="rest vs">${esc(text + (more ? `, ${more}` : "") + ".")}</p>` : "";
  }

  // The electricity cost against another period, from half a euro on.
  _vsCost(p, q) {
    if (p?.net_cost_eur == null || q?.net_cost_eur == null) return "";
    const eur = p.net_cost_eur - q.net_cost_eur;
    return Math.abs(eur) >= 0.5 ? t(eur > 0 ? "bal.vsMore" : "bal.vsLess", { x: this._money(Math.abs(eur)) }) : "";
  }

  // The day before the one shown; today's only up to the same hour. Not where hours are missing in one of them.
  _dayBefore(tot) {
    const q = this._off ? this._balPer[`day:${this._haNow(-this._off - 1).date}`]?.data?.total : this._hist?.yesterday_so_far;
    return tot && q && Math.abs(q.hours - tot.hours) <= 2 ? q : null;
  }

  // The same tiles in the same order for a day, a month and a year. What the heading already says
  // (savings, own power) is not repeated here.
  _periodTiles(p, { kwh, cost, sun = null, sunBar = null, dyn = null, vs = null }) {
    const d = (k) => this._delta(p, vs, k);
    const bat = !!this._data.sources.battery || !!this._data.sources.balcony || p.battery_in_kwh > 0 || p.battery_out_kwh > 0;
    const evCt = p.ev_ct_kwh ?? (p.ev_kwh > 0.5 && p.ev_cost_eur != null ? Math.round(p.ev_cost_eur / p.ev_kwh * 1000) / 10 : null);
    // A month from Zeitarchiv has no days, so its tiles have nothing more to show.
    const go = (k) => (p.archive && !p.series?.length ? "" : k);
    const none = (v) => (v > 0.05 ? kwh(v) : t("bal.none"));
    return this._stat(t("bal.pv"), kwh(p.pv_kwh), sun ?? "", "",
      { ic: "sun", c: "pv", d: d("pv_kwh"), bar: sun != null ? sunBar : p.self_consumption != null ? [["pv", p.self_consumption]] : null, open: go("pt:pv") })
      + (bat ? this._stat(t("bal.batOut"), kwh(p.battery_out_kwh || 0), (p.battery_sign_suspect ? t("bal.batSign") : t("bal.batIn", { x: kwh(p.battery_in_kwh || 0) })), "", { ic: "bat", c: "bat", d: d("battery_out_kwh"), open: go("pt:bat") }) : "")
      + this._stat(t("n.gridIn"), kwh(p.grid_import_kwh), cost != null ? this._money(cost) : "", "",
        { ic: "grid", c: "grid", d: d("grid_import_kwh"), bar: p.house_kwh > 0 ? [["grid", p.grid_import_kwh / p.house_kwh]] : null, open: go("pt:grid") })
      + this._stat(t("n.feedIn"), none(p.grid_export_kwh), [p.self_consumption != null ? t("bal.selfUsed", { p: this._pc(p.self_consumption) }) : "", p.feed_in_eur > 0 ? this._money(p.feed_in_eur) : ""].filter(Boolean).join(" · "), "", { ic: "grid", c: "ret", d: d("grid_export_kwh"), open: go("pt:feed") })
      + this._stat(t("ahead.use"), kwh(p.house_kwh), p.self_sufficiency != null ? t("bal.own", { p: this._pc(p.self_sufficiency) }) : "", "",
        { ic: "house", c: "mute", d: d("house_kwh"), bar: p.self_sufficiency != null ? [["pv", p.self_sufficiency], ["grid", 1 - p.self_sufficiency]] : null, open: go("pt:house") })
      + (p.ev_kwh > 0.05 ? this._stat(t("bal.ev"), this._evMin(p) + kwh(p.ev_kwh), this._evWithout(p) || (evCt != null ? `${evCt.toLocaleString(this._lang)} ct/kWh, ${this._money(p.ev_cost_eur)}` : ""), "", { ic: "car", c: "ev", d: p.ev_without?.length || this._per === "day" ? "" : d("ev_kwh"), open: go("pt:ev") }) : "")
      + (dyn ? this._stat(t("bal.dyn"), this._money(Math.abs(dyn.difference_eur)), t(dyn.difference_eur <= 0 ? "bal.dynCheaper" : "bal.dynDearer"), "", { ic: "euro", c: "accent", to: "tariff" }) : "");
  }

  // Hours of one day as chart items (kWh per hour), with the live snapshot for the current hour.
  _dayItems(key) {
    const h = this._hist, live = this._data?.snapshot;
    if (!h) return [];
    return h.hours.map((e, i) => ({ e, s: e.snapshot || (i === h.now_index ? live : null) }))
      .filter(({ e }) => this._dayKey(e.day) === key)
      .map(({ e, s }) => ({
        hour: e.hour,
        v: s ? { sun: (s.pv_to_house || 0) / 1000, bat: (s.battery_to_house || 0) / 1000, grid: (s.grid_to_house || 0) / 1000, exp: (s.grid_export || 0) / 1000, fc: e.kind === "forecast" } : null,
      }));
  }

  // Stacked bars (sun, battery, grid) above a base line, feed-in below it. Stretches to the card
  // width; labels stay HTML so they are not distorted. `items` may hold null for gaps.
  // lead: rows for the tooltip of a bar that stand before its sources, as [colour, label, value].
  // bands: hour ranges { a, z, cls } shaded behind the bars; ticks: { i, label } marks between hours.
  _bars(items, { axis = [], marks = null, tip = () => "", key = "bars", bands = [], ticks = [], line = null, low = null, own = true, single = null, down = null, more = "", lead = () => [] } = {}) {
    const n = items.length;
    if (!n || !items.some((x) => x && x.sun + x.bat + x.grid + x.exp > 0)) return "";
    // With several PV systems the sun is stacked per system; an hour or month without that split stands as "not split".
    if (items.some((x) => x?.parts?.length)) {
      items = items.map((x) => (x && !x.parts?.length && x.sun > 0 ? { ...x, parts: [{ c: "pvx", l: t("chart.unsplit"), v: x.sun }] } : x));
    }
    const up = Math.max(0.001, ...items.map((x) => (x ? x.sun + x.bat + x.grid : 0)), ...(line || []).map((v) => v || 0));
    const dn = Math.max(0, ...items.map((x) => x?.exp || 0));
    const H = 100, unit = (H - 2) / (up + dn), base = up * unit + 1, W = 10;
    const kwh = (v) => this._kwh(v, v < 10 ? 1 : 0);
    // A band with top: true is a strip along the top edge (the car's hours), so it reads apart from the shaded ones.
    let g = bands.map((b) => `<rect class="bd ${b.cls}" x="${b.a * W}" y="0" width="${(b.z - b.a) * W}" height="${b.top ? 3 : H}"/>`).join("")
      + ticks.map((k) => `<line class="tk" x1="${k.i * W}" x2="${k.i * W}" y1="0" y2="${H}" vector-effect="non-scaling-stroke"/>`).join("");
    items.forEach((x, i) => {
      if (!x) return;
      let y = base, r = "";
      for (const [c, v] of [["grid", x.grid], ["bat", x.bat], ["pv", x.sun]]) {
        if (!(v > 0)) continue;
        if (c === "pv" && x.parts?.length) {
          for (const q of x.parts) {
            if (!(q.v > 0)) continue;
            const qh = q.v * unit;
            y -= qh;
            r += `<rect x="${i * W + 1.5}" y="${y.toFixed(2)}" width="${W - 3}" height="${qh.toFixed(2)}" style="fill:var(--${q.c})"/>`;
          }
          continue;
        }
        const hh = v * unit;
        y -= hh;
        r += `<rect x="${i * W + 1.5}" y="${y.toFixed(2)}" width="${W - 3}" height="${hh.toFixed(2)}" style="fill:var(--${single && c === "pv" ? single[0] : c})"/>`;
      }
      if (x.exp > 0) r += `<rect x="${i * W + 1.5}" y="${base}" width="${W - 3}" height="${(x.exp * unit).toFixed(2)}" style="fill:var(--${down ? down[0] : "ret"})"/>`;
      g += `<g class="${x.fc ? "fc" : ""}">${r}</g>`;
    });
    // The PV power as a line over the bars. Only around the sunny hours, so it does not lie on the
    // axis all night: each run starts and ends one hour outside them.
    let path = "", pen = false;
    (line || []).forEach((v, i) => {
      if (v == null || !(v > 0 || line[i - 1] > 0 || line[i + 1] > 0)) { pen = false; return; }
      path += `${pen ? "L" : "M"}${(i + 0.5) * W} ${(base - v * unit).toFixed(2)}`;
      pen = true;
    });
    if (path) g += `<path class="pvl" d="${path}" vector-effect="non-scaling-stroke"/>`;
    // A poor day's sun, dashed under the line: where the forecast may well fall short.
    let lpath = "";
    pen = false;
    (low || []).forEach((v, i) => {
      if (v == null || !(line?.[i] > 0 || line?.[i - 1] > 0 || line?.[i + 1] > 0)) { pen = false; return; }
      lpath += `${pen ? "L" : "M"}${(i + 0.5) * W} ${(base - v * unit).toFixed(2)}`;
      pen = true;
    });
    if (lpath) g += `<path class="pvlo" d="${lpath}" vector-effect="non-scaling-stroke"/>`;
    this._hv[key] = {
      n,
      at: (i) => {
        const x = items[i];
        if (!x) return null;
        const tot = x.sun + x.bat + x.grid;
        const sunRows = x.parts?.length ? x.parts.map((q) => [q.c, q.l, q.v]) : null;
        const rows = (single ? [...(sunRows || [[single[0], t(single[1]), x.sun]]), ...(down ? [[down[0], t(down[1]), x.exp]] : [])]
          : [...(sunRows || [["pv", t("n.sun"), x.sun]]), ["bat", t("n.bat"), x.bat], ["grid", t("n.grid"), x.grid], ["ret", t("n.feedIn"), x.exp]])
          .filter((r) => r[2] > 0.0005).map(([c, l, v]) => [c, l, kwh(v)]);
        // Several systems add up to the sun's part.
        if (single && sunRows && sunRows.filter((r) => r[2] > 0.0005).length > 1) rows.splice(sunRows.filter((r) => r[2] > 0.0005).length, 0, ["sum", t("chart.total"), kwh(x.sun)]);
        // An hour's kWh is its mean kW.
        // The sum of what the house used, when it came from more than one source.
        if (!single && rows.filter((r) => r[0] !== "ret").length > 1 && tot > 0.0005) {
          const at = rows.findIndex((r) => r[0] === "ret");
          rows.splice(at < 0 ? rows.length : at, 0, ["sum", t("chart.total"), kwh(tot)]);
        }
        if (lpath && low[i] != null && line[i] > 0.0005) rows.unshift(["pvlo", t("chart.poorDay"), this._fmt(low[i] * 1000)]);
        if (path && line[i] > 0.0005) rows.unshift(["pvl", t("chart.pvPower"), this._fmt(line[i] * 1000)]);
        return { html: this._tipHtml(tip(i) + (x.fc ? ` · ${t("bat.forecast")}` : ""), [...lead(i), ...(rows.length ? rows : [["rule", t("ahead.use"), kwh(0)]])], own && tot > 0 ? t("chart.own", { p: Math.round((x.sun + x.bat) / tot * 100) }) : "") };
      },
    };
    // Feed-in hangs below the line and is not part of the use; null: a gap without data.
    const used = items.some((x) => x && x.sun + x.bat + x.grid > 0);
    const tots = items.map((x) => (x ? (used ? x.sun + x.bat + x.grid : x.exp || 0) : 0));
    const pk = tots.indexOf(Math.max(...tots));
    const sum = t("chart.sum", { total: kwh(tots.reduce((a, b) => a + b, 0)), peak: kwh(tots[pk] || 0), at: tip(Math.max(pk, 0)) });
    // Only what the chart holds: a source with nothing in it is left out.
    const has = (k) => items.some((x) => x?.[k] > 0);
    const split = [];
    items.forEach((x) => x?.parts?.forEach((q) => { if (q.v > 0 && !split.some((u) => u[0] === q.c)) split.push([q.c, q.l, true]); }));
    const legend = single ? [...(split.length ? split : [single]), ...(down && dn > 0 ? [down] : [])]
      : [["pv", "n.sun", "sun"], ["bat", "n.bat", "bat"], ["grid", "n.grid", "grid"]].filter(([, , k]) => has(k)).map(([c, k]) => [c, k]).flatMap((e) => (e[0] === "pv" && split.length ? split : [e])).concat(dn > 0 ? [["ret", "n.feedIn"]] : []);
    const fcl = items.some((x) => x?.fc) ? `<span class="fcl"><i style="--c:var(--${has("grid") ? "grid" : split.length ? "pvx" : "pv"})"></i>${esc(t("bat.forecast"))}</span>` : "";
    // Everything hangs below the line (only charged today): the scale is what hangs, not a "0,0" above it.
    const under = up <= 0.001 && dn > 0;
    return `<div class="chart">${under ? "" : `<span class="ymax" aria-hidden="true">${esc(kwh(up))}</span>`}<svg viewBox="0 0 ${n * W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(t("chart.aria") + ". " + sum)}" data-hv="${key}">`
      + `${g}<line x1="0" x2="${n * W}" y1="${base}" y2="${base}" vector-effect="non-scaling-stroke" style="stroke:var(--rule-strong)"/></svg>`
      + (under ? `<span class="ymin" aria-hidden="true">${esc(this._kwh(dn, dn < 0.1 ? 2 : 1))}</span>` : "")
      + ticks.filter((k) => k.label).map((k) => `<span class="tkl" style="left:${(k.i / n * 100).toFixed(2)}%" aria-hidden="true">${esc(k.label)}</span>`).join("")
      // A band can carry its name above the chart, centred on it (at an edge, kept inside).
      // On a phone, names that would run into each other stand in two rows.
      + bands.filter((b) => b.label).map((b) => ({ b, c: (b.a + b.z) / 2 / n })).sort((x, y) => x.c - y.c).map(({ b, c }, i, all) => {
        // The top-left corner holds the scale maximum, so a name centred in the first third goes up a row too.
        const up = i ? c - all[i - 1].c < 0.36 && !all[i - 1].up : c < 0.3;
        all[i].up = up;
        // At any width: a name starting in the left corner would cover the scale maximum.
        return `<span class="bdl ${b.cls}${up ? " up" : ""}${!i && c < 0.18 ? " crn" : ""}${c < 0.12 ? " s" : c > 0.88 ? " e" : ""}" style="left:${(c * 100).toFixed(2)}%" aria-hidden="true">${esc(b.label)}</span>`;
      }).join("")
      + (marks ? `<div class="axis pos">${marks.map((m) => {
        // mid: a bar's own label, centred under it. At an edge with narrow bars the text stays inside.
        const x = m.mid ? (m.i + 0.5) / n : m.i / n, tight = !m.mid || n > 12;
        const cls = tight && x > 0.9 ? "e" : tight && (m.mid ? x < 0.1 : m.i === 0) ? "s" : "";
        const at = !m.mid ? x : cls === "e" ? (m.i + 1) / n : cls === "s" ? m.i / n : x;
        return `<span class="${cls}" style="left:${(at * 100).toFixed(2)}%">${esc(m.label)}</span>`;
      }).join("")}</div>`
        : `<div class="axis">${axis.map((a) => `<span>${esc(a)}</span>`).join("")}</div>`)
      + `<div class="mixl">${legend.map(([c, k, raw]) => `<span><i style="--c:var(--${c})"></i>${esc(raw ? k : t(k))}</span>`).join("")}${path ? `<span class="pvll"><i></i>${esc(t("chart.pvPower"))}</span>` : ""}${lpath ? `<span class="pvll lo"><i></i>${esc(t("chart.poorDay"))}</span>` : ""}${fcl}${more}</div></div>`;
  }

  // The month or year shown in the balance: its label, its totals (undefined while they load, null
  // without data) and the same one a year earlier.
  _balPart() {
    const b = this._bal, off = this._off;
    if (!b || this._per === "day" || this._per === "all") return null;
    const x = this._balPer[`${this._per}:${off}`];
    const [y, m] = b.month_label.split("-").map(Number), at = new Date(y, m - 1 - off, 1);
    const label = this._per === "year" ? String(y - off) : `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}`;
    const p = !off ? x?.data?.period || b[this._per] : x?.data ? x.data.period : off === 1 && this._per === "month" ? b.last_month || undefined : undefined;
    return { label, p, before: x?.data?.before, prev: x?.data?.prev, fail: !!x?.fail };
  }

  async _loadPart() {
    const k = `${this._per}:${this._off}`, kept = this._balPer;
    if (!this._bal || this._per === "day" || this._per === "all" || kept[k] || !this._hass) return;
    const x = kept[k] = {};
    try {
      const r = await this._hass.callWS({ type: "home_energy_center/balance_period", unit: this._per, offset: -this._off });
      if (r.available) { x.data = r; this._balFirst = r.first_month; }
      else x.fail = true;
      // Zeitarchiv was not there yet (a restart) or busy: this answer lacks its months. Asked again a few
      // times, later each time, instead of being kept until the next hour.
      if (r.available && (r.archive === "offline" || r.archive === "busy")) this._partAgain(kept, k, x);
    } catch (err) {
      x.fail = true;
      console.debug("Home Energy Center: earlier balance unavailable", err);
    }
    // Stepped on or loaded anew meanwhile: what is shown now has its own answer coming.
    if (this._tab === "bilanz" && kept === this._balPer && k === `${this._per}:${this._off}`) this._renderPeriod();
  }

  _partAgain(kept, k, x) {
    const n = (this._partTries[k] || 0) + 1;
    if (n > 4) return;
    this._partTries[k] = n;
    setTimeout(() => {
      if (this._balPer !== kept || kept[k] !== x) return; // loaded anew meanwhile
      delete kept[k];
      if (k === `${this._per}:${this._off}` && this._tab === "bilanz") this._loadPart();
    }, 15000 * 2 ** (n - 1));
  }

  async _loadYears() {
    if (this._years || this._yearsBusy || !this._hass) return;
    const kept = this._balPer;
    this._yearsBusy = true;
    this._yearsFail = false;
    this._renderYears();
    try {
      const r = await this._hass.callWS({ type: "home_energy_center/balance_years", retry: this._yearsRetry === true, refresh: this._yearsRefresh === true });
      if (r.available) this._years = r;
      else this._yearsFail = true;
    } catch (err) {
      this._yearsFail = true;
      console.debug("Home Energy Center: years unavailable", err);
    } finally {
      this._yearsBusy = false;
      this._yearsRetry = false;
      this._yearsRefresh = false;
    }
    // Loaded anew meanwhile: the balance has newer hours, so the years are read again.
    if (kept !== this._balPer) this._years = null;
    if (this._tab === "bilanz" && this._per === "all" && !this._yearsFail) this._renderPeriod();
    else if (this._per === "all") this._renderYears();
  }

  _renderYears() {
    const box = this.shadowRoot.getElementById("years"), d = this._years;
    const wait = `${this._yearsFail && !this._yearsBusy
        ? `<p class="rest">${esc(t("bal.failedPart"))}</p><button type="button" class="btn" data-act="years-retry">${esc(t("retry"))}</button>` : `<p class="rest">${esc(t("bal.computing"))}</p>`}`;
    this._put(box, d ? yearsHtml(d, { lang: this._lang, admin: !!this._hass?.user?.is_admin, measure: this._mx || "pv", money: (v) => this._money(v), pc: (v) => this._pc(v), stat: (...a) => this._stat(...a),
      v2: this._v2 ? ({ total: s, ...x }) => yearsPage(this, { ...x, rows: balanceRows(this, { pv_kwh: s.pv, house_kwh: s.house, grid_import_kwh: s.imp, grid_export_kwh: s.exp, self_consumption: s.pv > 0 ? Math.max(0, s.pv - s.exp) / s.pv : null },
        { kwh: (v) => `${Math.round(v).toLocaleString(this._lang)} kWh`, link: false, bat: false }) }) : null })
      : this._v2 ? balancePlain(this, `<div class="chead"><h3>${esc(t("yrs.title"))}</h3></div>${wait}`) : `<section class="card"><div class="chead"><h3>${esc(t("yrs.title"))}</h3></div>${wait}</section>`);
  }

  // The balance tab's one time control: day, month or year, and steps back as far as there is data.
  _renderPeriod() {
    const box = this.shadowRoot.getElementById("per"), b = this._bal, per = this._per;
    const view = `<div class="seg view" role="group" aria-label="${esc(t("bview.label"))}">${["balance", "tariff"].map((k) => `<button type="button" data-act="bview" data-k="${k}" aria-pressed="${k === this._bview}">${esc(t(`bview.${k}`))}</button>`).join("")}</div>`;
    if (["devices", "baseload", "plant", "review", "whatif", "prepay"].includes(this._bview) && !this._v2) this._bview = "balance"; // V2 only
    // All of them before the first page returns: from one page straight to another, the old one has to go.
    for (const id of ["prepay", "devices", "baseload", "plant", "review", "whatif"]) this.shadowRoot.getElementById(id).hidden = this._bview !== id;
    if (this._bview === "devices") {
      this._put(box, balanceBack());
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      this._put(this.shadowRoot.getElementById("devices"), devicePage(this));
      if (this._data?.loaded && this._devDue()) this._loadDevices();
      if (this._data?.loaded && !this._devLoading && this._baseDue()) this._loadBase();
      return;
    }
    if (this._bview === "baseload") {
      this._put(box, baseBack());
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      this._put(this.shadowRoot.getElementById("baseload"), basePage(this));
      if (this._data?.loaded && this._baseDue(true)) this._loadBase();
      return;
    }
    if (this._bview === "plant") {
      this._put(box, balanceBack());
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      this._put(this.shadowRoot.getElementById("plant"), plantPage(this));
      if (this._data?.loaded && this._plantDue()) this._loadPlant();
      return;
    }
    if (this._bview === "review") {
      this._put(box, balanceBack() + reviewYears(this));
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      if (this._data?.loaded && this._revDue()) this._loadReview(); // draws again: before the page, so it says what it does
      this._put(this.shadowRoot.getElementById("review"), reviewPage(this));
      return;
    }
    if (this._bview === "whatif") {
      this._put(box, balanceBack());
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      if (this._data?.loaded && this._wwDue()) this._loadWhatif(); // draws again: before the page, so it says what it does
      this._put(this.shadowRoot.getElementById("whatif"), whatifPage(this));
      return;
    }
    if (this._bview === "prepay") {
      this._put(box, balanceBack());
      for (const id of ["day", "years", "balance", "tariff"]) this.shadowRoot.getElementById(id).hidden = true;
      this._put(this.shadowRoot.getElementById("prepay"), prepayPage(this));
      if (this._data?.loaded && this._ppDue()) this._loadPrepay();
      return;
    }
    if (this._bview === "tariff") {
      this._put(box, this._v2 ? balanceBack() : view);
      for (const id of ["day", "years", "balance"]) this.shadowRoot.getElementById(id).hidden = true;
      this._renderTariff();
      if (this._data?.loaded && this._tarDue()) this._loadTariff();
      return;
    }
    if (per === "day") this._dayK = this._off ? "yesterday" : "today";
    const month = (label, f = "long") => new Date(`${label}-01T12:00:00`).toLocaleDateString(this._lang, { month: f, year: "numeric" });
    let label, short, canBack = false;
    if (per === "day") {
      const first = this._balFirst || b?.first_month, at = this._haNow(-this._off).date, y = at.slice(0, 4) === this._haNow().date.slice(0, 4);
      const fmt = (o) => new Date(`${at}T12:00:00`).toLocaleDateString(this._lang, o);
      label = this._off < 2 ? t(this._off ? "day.yesterday" : "day.today") : fmt({ weekday: "short", day: "numeric", month: "long", ...(y ? {} : { year: "numeric" }) });
      short = this._off < 2 ? label : fmt({ day: "numeric", month: "numeric" });
      canBack = first ? at > `${first}-01` : !!this._hist && !this._off;
    }
    else if (per === "all") label = this._years?.first_day ? t("yrs.since", { m: month(this._years.first_day.slice(0, 7), "short") }) : "";
    else {
      const l = this._balPart()?.label, first = this._balFirst || b?.first_month;
      label = !l ? "…" : per === "month" ? month(l) : l;
      if (l && per === "month") short = month(l, "short");
      canBack = !!l && !!first && l > first.slice(0, l.length);
    }
    short ??= label;
    box.classList.toggle("all", this._v2 && per === "all");
    const step = per === "all" ? (this._v2 ? "" : `<b>${esc(label)}</b>`) : `<span class="step"><button type="button" class="ib" data-act="step" data-d="-1" aria-label="${esc(t("per.prev"))}"${canBack ? "" : " disabled"}>${uiIcon("chev", 18).replace("<svg", '<svg style="transform:rotate(90deg)"')}</button>`
      + `<button type="button" class="dpick" data-act="cal" aria-haspopup="dialog" aria-expanded="${!!this._cal}" aria-label="${esc(`${t(`cal.pick.${per}`)}: ${label}`)}" aria-live="polite"><span class="lf">${esc(label)}</span><span class="ls" aria-hidden="true">${esc(short)}</span></button>${this._cal ? this._calHtml() : ""}`
      + `<button type="button" class="ib" data-act="step" data-d="1" aria-label="${esc(t("per.next"))}"${this._off ? "" : " disabled"}>${uiIcon("chev", 18).replace("<svg", '<svg style="transform:rotate(-90deg)"')}</button></span>`;
    // Right-aligned: the stepper first, the period switch at the outer edge.
    this._put(box, (this._v2 ? "" : view) + `<div class="pc">${step}<div class="seg" role="group" aria-label="${esc(t("bal.period"))}">${["day", "month", "year", "all"].map((k) => `<button type="button" data-act="per" data-k="${k}" aria-pressed="${k === per}">${esc(t(`per.${k}`))}</button>`).join("")}</div></div>`);
    this.shadowRoot.getElementById("day").hidden = per !== "day" || (this._off < 2 && !this._hist);
    this.shadowRoot.getElementById("years").hidden = per !== "all" || !b;
    if (per === "day") { this._renderDay(); this.shadowRoot.getElementById("balance").hidden = true; this._loadDay(); }
    else { this.shadowRoot.getElementById("day").hidden = true; this._renderBalance(); this._loadPart(); if (per === "all" && b) { this._renderYears(); this._loadYears(); } }
    this._renderTariff();
    // The row at the end names the comparison's result. Read after the balance, which must not wait for it.
    if (this._v2 && b && !this._balLoading && this._data?.loaded && this._tarDue()) this._loadTariff();
    else if (this._v2 && b && !this._balLoading && !this._tarLoading && this._data?.loaded && this._devDue()) this._loadDevices();
    else if (this._v2 && b && !this._balLoading && !this._tarLoading && !this._devLoading && this._data?.loaded && this._ppDue()) this._loadPrepay();
    else if (this._v2 && b && !this._balLoading && !this._tarLoading && !this._devLoading && !this._ppLoading && this._data?.loaded && this._plantDue()) this._loadPlant();
    // The review's row names its result around the turn of the year.
    else if (this._v2 && b && per === "month" && !this._balLoading && !this._tarLoading && !this._devLoading && !this._ppLoading && !this._plantLoading && this._data?.loaded && reviewRow(this) && this._revDue(null)) this._loadReview(null);
  }

  // The month's or year's own comparison with a dynamic tariff; null without one.
  _balDyn() {
    return this._bal?.dynamic_configured && !this._hist?.tariff_dynamic ? this._balPart()?.p?.dynamic || null : null;
  }

  // Charging history: one day, week, month, year or all, stepped back period by period. The server
  // works the period out (energy by hour, so a night charge counts for both days); the push only
  // says whether there is anything and what is charging now.
  async _loadEvPeriod(force = false) {
    const q = this._evq || (this._evq = { unit: "week", offset: 0, car: "own" });
    const key = `${q.unit}|${q.offset}|${q.car}`;
    if (!this._hass || this._evrBusy === key) return;
    if (!force && this._evrKey === key && Date.now() - (this._evrAt || 0) < 60e3) return;
    this._evrBusy = key;
    try {
      const r = await this._evWs({ type: "home_energy_center/sessions_period", ...q });
      if (r?.available === false) return; // still starting: asked again with the next update
      const q2 = this._evq;
      if (`${q2.unit}|${q2.offset}|${q2.car}` === key) {
        this._evr = r; this._evrKey = key; this._evrAt = Date.now(); this._evrErr = null;
        this._renderEvLog();
      }
    } catch (err) {
      this._evrErr = err?.message || String(err);
      this._evrAt = Date.now();
      this._renderEvLog();
    } finally {
      if (this._evrBusy === key) this._evrBusy = null;
    }
  }

  _renderEvLog() {
    const box = this.shadowRoot.getElementById("evlog"), ev = this._data?.ev, ss = ev?.sessions;
    box.hidden = !ss;
    if (!ss) return;
    const lc = this._lang, timeZone = this._haTz();
    const pct = (v) => (v == null ? "–" : `${Math.round(v * 100)} %`);
    const ct = (v) => (v == null ? "–" : `${(Math.round(v * 10) / 10 || 0).toLocaleString(lc, { maximumFractionDigits: 1 })} ct/kWh`);
    const kwh = (v) => this._kwh(v, v < 10 ? 1 : 0);
    const date = (iso, o) => new Date(iso).toLocaleDateString(lc, { ...o, timeZone });
    const hm = (iso) => clock(iso, timeZone);
    const title = `<div class="chead"><span class="cico" style="--c:var(--ev)">${tileIcon("car")}</span><h3>${esc(t("evl.title"))}</h3>${info(`${esc(t("evl.about"))}<br><br>${esc(t("evl.savedHint"))}<br><br>${esc(t("evl.autoHint"))}`, t("evl.title"))}</div>`;
    // An open charge stays open for an hour without power (a cloud does not split it): only "charging" while the car draws.
    const drawing = (ev.w || 0) > 100;
    const running = !ss.current ? "" : `<p class="sub evcur">${esc(t(drawing ? "evl.now" : "evl.paused", { kwh: this._kwh(ss.current.kwh), pv: pct(ss.current.kwh ? (ss.current.pv_kwh + ss.current.bat_kwh) / ss.current.kwh : null) }))}</p>`;
    if (!ss.recent.length && !ss.current) {
      this._put(box, title + `<p class="sub">${esc(t("evl.none"))}</p>` + this._carLog());
      return;
    }
    this._loadEvPeriod();
    const q = this._evq, r = this._evrKey === `${q.unit}|${q.offset}|${q.car}` ? this._evr : null;
    // The period's name: today, KW 50 with its days, December 2026, 2026, since March 2025.
    const label = () => {
      if (!r) return "…";
      const s = r.start, last = new Date(Date.parse(r.end) - 1).toISOString(), y = new Date().getFullYear();
      if (q.unit === "day") {
        const d = this._haDate(s);
        return d === this._haNow().date ? t("day.today") : d === this._haNow(-1).date ? t("day.yesterday")
          : date(s, { weekday: "short", day: "numeric", month: "long", ...(d.slice(0, 4) === String(y) ? {} : { year: "numeric" }) });
      }
      if (q.unit === "week") {
        const [yy, mm, dd] = this._haDate(s).split("-").map(Number), th = Date.UTC(yy, mm - 1, dd + 3);
        const w = 1 + Math.floor((th - Date.UTC(new Date(th).getUTCFullYear(), 0, 1)) / 864e5 / 7);
        return t("evl.week", { w, from: date(s, { day: "numeric", month: "short" }), to: date(last, { day: "numeric", month: "short" }) });
      }
      if (q.unit === "month") return date(s, { month: "long", year: "numeric" });
      if (q.unit === "year") return date(s, { year: "numeric" });
      return r.first ? t("evl.since", { x: date(r.first, { month: "long", year: "numeric" }) }) : t("per.all");
    };
    const seg = (name, keys, cur, lab) => `<div class="seg" role="group" aria-label="${esc(name)}">${keys.map((k) => `<button type="button" data-evl="${k}" aria-pressed="${k.split(":")[1] === cur}">${esc(lab(k.split(":")[1]))}</button>`).join("")}</div>`;
    const stepBtn = (d, dis, rot, lab) => `<button type="button" class="ib" data-evl="p${d}" aria-label="${esc(lab)}"${dis ? " disabled" : ""}>${uiIcon("chev", 18).replace("<svg", `<svg style="transform:rotate(${rot}deg)"`)}</button>`;
    const atFirst = !r || q.unit === "all" || !r.first || Date.parse(r.start) <= Date.parse(r.first);
    // Left: whose charges. The own car by name; a menu only once another car has charged here.
    const carName = ev.name || t("n.car"), cars = r?.cars;
    const carLab = (k) => (k === "own" ? carName : t(`evl.car.${k}L`));
    let car;
    if (cars || q.car !== "own") {
      const of = (k) => (k === "all" ? { n: (cars?.own.n || 0) + (cars?.other.n || 0), kwh: (cars?.own.kwh || 0) + (cars?.other.kwh || 0) } : cars?.[k]);
      const meta = (k) => { const c = of(k); return !cars ? "" : c?.n ? `${t("evl.count", { n: c.n })} · ${kwh(c.kwh)}` : t("evl.car.none"); };
      const open = !!this._evCarOpen;
      car = `<div class="dd evcar"><button type="button" class="ddb" data-evl="cmenu" aria-haspopup="menu" aria-expanded="${open}" aria-controls="evcarm" aria-label="${esc(`${t("evl.car")}: ${carLab(q.car)}`)}">${uiIcon("car", 16)}<span>${esc(carLab(q.car))}</span>${uiIcon("chev", 16)}</button>`
        + `<div class="ddm" id="evcarm" role="menu" aria-label="${esc(t("evl.car"))}"${open ? "" : " hidden"}>${["own", "other", "all"].map((k) => `<button type="button" role="menuitemradio" data-evl="c:${k}" aria-checked="${k === q.car}"><span>${esc(carLab(k))}</span><small>${esc(meta(k))}</small></button>`).join("")}</div></div>`;
    } else {
      car = `<span class="evcn">${uiIcon("car", 16)}${esc(carName)}</span>`;
    }
    // One row: the title, whose charges in the middle, on the right which period and the unit to step by.
    let html = `<div class="evhw"><div class="evhead">${title}${car}<div class="evper">`
      + (q.unit === "all" ? `<b class="evlab" aria-live="polite">${esc(label())}</b>`
        : `<span class="evstep">${stepBtn(-1, atFirst, 90, t("per.prev"))}<b aria-live="polite">${esc(label())}</b>${stepBtn(1, q.offset >= 0, -90, t("per.next"))}</span>`)
      + `${seg(t("bal.period"), ["u:day", "u:week", "u:month", "u:year", "u:all"], q.unit, (k) => t(`per.${k}`))}</div></div></div>${running}`;
    if (!r) {
      html += this._evrErr ? `<p class="err" role="alert">${esc(t("evl.failed", { e: this._evrErr }))}</p>` : `<p class="rest">${esc(t("evl.loading"))}</p>`;
    } else if (!r.total.n) {
      html += `<p class="sub">${esc(t(`evl.empty.${q.unit}`))}</p>`;
    } else {
      const m = r.total, p = r.prev;
      const vs = p && p.kwh >= 0.05 ? Math.round((m.kwh / p.kwh - 1) * 100) : null;
      // The period's sum first, then where it came from as one bar, then the money.
      const cmp = vs == null ? "" : vs === 0 ? t(`evl.same.${q.unit}`) : t(vs > 0 ? "evl.up" : "evl.down", { p: Math.abs(vs), than: t(`evl.than.${q.unit}`) });
      html += `<div class="evsum"><b>${esc(kwh(m.kwh))}</b><span>${esc([t("evl.sumCharged"), t("evl.count", { n: m.n }), m.minutes >= 0.5 ? t("evl.durSum", { d: this._dur(Math.round(m.minutes)) }) : "", cmp].filter(Boolean).join(", "))}</span></div>`;
      const src = [["pv", "n.sun", m.pv_kwh], ["bat", "n.bat", m.bat_kwh], ["grid", "n.grid", m.grid_kwh]], tot = src.reduce((a, x) => a + (x[2] || 0), 0);
      if (tot > 0) {
        const part = src.filter((x) => x[2] > 0).map(([c, k, v]) => [c, k, v / tot]);
        const txt = part.map(([, k, f]) => `${t(k)} ${pct(f)}`).join(", ");
        html += `<div class="evmix" role="img" aria-label="${esc(txt)}">${part.map(([c, , f]) => `<i style="flex:${f.toFixed(4)};--c:var(--${c})"></i>`).join("")}</div>`
          + `<div class="mixl evmixl" aria-hidden="true">${part.map(([c, k, f]) => `<span><i style="--c:var(--${c})"></i>${esc(t(k))} <b>${esc(pct(f))}</b></span>`).join("")}</div>`;
      }
      html += `<div class="stats evnums">` + this._stat(t("evl.cost"), `${m.noprice_kwh >= 0.05 ? "≥ " : ""}${this._money(m.cost_eur)}`,
          m.noprice_kwh >= 0.05 ? t("evl.noPrice", { kwh: m.noprice_kwh.toLocaleString(lc, { maximumFractionDigits: 1 }) }) : ct(m.ct_kwh))
        + (m.eur_100km != null ? this._stat(t("evl.per100"), this._money(m.eur_100km), t("evl.km", { km: m.km.toLocaleString(lc) })) : "")
        + (m.saved_eur ? this._stat(t("evl.bySun"), this._money(m.saved_eur), "", "hl") : "")
        + (m.gain_n ? this._stat(t("evl.byAuto"), this._money(m.gain_eur), t(m.gain_eur < 0 ? "evl.autoWorse" : "evl.autoN", { n: m.gain_n }), m.gain_eur > 0 ? "hl" : "") : "") + "</div>";
      // Bars: hours of the day, days of the week or month, months of the year, years.
      const bars = r.bars, n = bars.length;
      const long = { day: (s) => t("hour", { h: Number(new Date(s).toLocaleTimeString("en-GB", { hour: "2-digit", hour12: false, timeZone })) }), week: (s) => date(s, { weekday: "long", day: "numeric", month: "numeric" }),
        month: (s) => date(s, { weekday: "short", day: "numeric", month: "short" }), year: (s) => date(s, { month: "long", year: "numeric" }), all: (s) => date(s, { year: "numeric" }) }[q.unit];
      const short = { day: long, week: (s) => date(s, { weekday: "short" }), month: (s) => date(s, { day: "numeric", month: "numeric" }),
        year: (s) => date(s, { month: "short" }), all: long }[q.unit];
      const ax = n === 1 ? [0] : q.unit === "week" || n <= 3 ? bars.map((_, i) => i) : [0, Math.floor((n - 1) / 2), n - 1];
      html += this._bars(bars.map((b) => ({ sun: b.pv, bat: b.bat, grid: b.grid, exp: 0, fc: false })), {
        marks: ax.map((i) => ({ i, label: short(bars[i].start), mid: true })), key: "evp",
        tip: (i) => `${long(bars[i].start)}${bars[i].cost ? `, ${this._money(bars[i].cost)}` : ""}`,
      });
      html += this._evList(r, { lc, pct, ct, kwh, date, hm, drawing });
      if (m.noprice_kwh >= 0.05) html += `<p class="rest">${esc(t("evl.noPriceNote"))}</p>`;
    }
    html += this._evListFoot(r) + this._carLog();
    this._put(box, html);
  }

  // The period's charges, newest first; a long list folds after six. V2 shows them as a table.
  _evList(r, { lc, pct, ct, kwh, date, hm, drawing }) {
    const list = this._evAll ? r.sessions : r.sessions.slice(0, 6);
    const mode = (k) => (k === "hand" ? t("evl.hand") : k ? t(`sched.st.${k}`) : "");
    return `${this._evListHead(r)}<ul class="evl">${list.map((s) => {
      const sh = s.kwh ? Math.max(0, Math.min(1, ((s.pv_kwh || 0) + (s.bat_kwh || 0)) / s.kwh)) : 0;
      // Where it came from, as the period's bar: sun, home battery, grid.
      const mix = [["pv", s.pv_kwh], ["bat", s.bat_kwh], ["grid", s.grid_kwh]].filter((x) => x[1] > 0.005), mixT = mix.reduce((a, x) => a + x[1], 0);
      const when = `${date(s.start, { weekday: "short", day: "numeric", month: "numeric" })}, ${hm(s.start)}–${s.cur ? "" : hm(s.end || s.start)}`;
      // The time it charged, pauses left out, so it can be shorter than start to end.
      const sub = [s.minutes >= 0.5 ? t("evl.dur", { d: this._dur(Math.round(s.minutes)) }) : "",
        s.soc_from != null && s.soc_to != null ? `${Math.round(s.soc_from)} → ${Math.round(s.soc_to)} %` : "", mode(s.mode),
        s.temp_c != null ? `${(Math.round(s.temp_c) || 0).toLocaleString(lc)} °C` : ""].filter(Boolean).join(" · ");
      // What became of the plan: the goal, and against charging right away.
      const g = s.gain_eur;
      const auto = [s.goal != null ? t(s.reached ? "evl.goalOk" : "evl.goalNo", { p: s.goal, got: Math.round(s.soc_to) }) : "",
        g == null ? "" : Math.abs(g) < 0.005 ? t("evl.gainSame") : t(g > 0 ? "evl.gainUp" : "evl.gainDown", { x: this._money(Math.abs(g)) })].filter(Boolean).join(" · ");
      return `<li><span><b>${esc(when)}${s.cur ? ` <span class="xlive">${esc(t(drawing ? "x.sess.live" : "x.sess.paused"))}</span>` : ""}${s.other ? ` <span class="xlive oth">${esc(t("x.other.name"))}</span>` : ""}</b>${sub ? `<small>${esc(sub)}</small>` : ""}${auto ? `<small class="evauto">${esc(auto)}</small>` : ""}</span>`
        + `<span class="evbar" role="img" aria-label="${esc(mix.map(([c, v]) => `${t(c === "pv" ? "n.sun" : `n.${c}`)} ${pct(v / mixT)}`).join(", ") || `${t("evl.ownL")} ${pct(sh)}`)}">${mix.map(([c, v]) => `<i style="flex:${(v / mixT).toFixed(4)};--c:var(--${c})"></i>`).join("")}</span>`
        + `<span class="evn"><b>${esc(kwh(s.kwh || 0))}</b><small>${esc(pct(sh))} ${esc(t("evl.own"))}</small></span>`
        + `<span class="evn"><b>${s.noprice_kwh ? "≥ " : ""}${esc(this._money(s.cost_eur || 0))}</b><small>${esc(ct(s.ct_kwh))}</small></span></li>`;
    }).join("")}</ul>`
      + (r.sessions.length > 6 && !this._evAll ? `<p class="evcsv"><button type="button" class="btn" data-evl="more">${esc(t("evl.more", { n: r.sessions.length }))}</button></p>` : "");
  }

  // The export of the charges: a quiet button beside the list's heading. With finished charges in
  // the period it asks which ones; without, only all charges are left and it says so itself.
  _evCsvBtn(r) {
    if (!r?.sessions.some((s) => !s.cur)) return `<button type="button" class="vcsv" data-evl="csv">${uiIcon("download", 16)}${esc(t("evl.csv"))}</button>`;
    const item = (k, label) => `<button type="button" class="xmi" data-evl="${k}" popovertarget="vcsvm" popovertargetaction="hide">${esc(t(label))}</button>`;
    return `<button type="button" class="vcsv" popovertarget="vcsvm" aria-label="${esc(t("v2.csv"))}" title="${esc(t("v2.csv"))}">${uiIcon("download", 16)}CSV</button>`
      + `<div popover id="vcsvm" class="pop xmpop">${item("csvp", "v2.csvPeriod")}${item("csv", "v2.csvAll")}</div>`;
  }
  _evListHead(r) { return `<div class="vevh"><h4 class="evh">${esc(t("evl.list"))}</h4>${r.sessions.length ? this._evCsvBtn(r) : ""}</div>`; }
  _evListFoot(r) { return r?.sessions.length ? "" : `<div class="vevh">${this._evCsvBtn(r)}</div>`; }

  // The car menu: opens on its button or the down arrow, closes on a choice, Escape, Tab or a click elsewhere.
  _evCarMenu(open, focus) {
    this._evCarOpen = open;
    this._renderEvLog();
    const box = this.shadowRoot.getElementById("evlog");
    if (open && focus) (box.querySelector("#evcarm [aria-checked=true]") || box.querySelector("#evcarm button"))?.focus();
    else if (focus) box.querySelector(".evcar .ddb")?.focus();
  }

  _wireEvLog(box) {
    this.shadowRoot.addEventListener("click", (e) => { if (this._evCarOpen && !e.composedPath().some((n) => n.classList?.contains("evcar"))) this._evCarMenu(false); }, { signal: this._ac.signal });
    box.addEventListener("keydown", (e) => {
      if (!e.target.closest?.(".evcar")) return;
      const list = [...box.querySelectorAll("#evcarm button")], i = list.indexOf(this.shadowRoot.activeElement);
      if (e.key === "ArrowDown" && i < 0) { e.preventDefault(); this._evCarMenu(true, true); }
      else if (!this._evCarOpen) return;
      else if (e.key === "Escape") { e.stopPropagation(); this._evCarMenu(false, true); }
      else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && i >= 0) { e.preventDefault(); list[(i + (e.key === "ArrowDown" ? 1 : list.length - 1)) % list.length].focus(); }
      else if (e.key === "Tab") this._evCarMenu(false);
    });
    box.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-evl]");
      if (!b) return;
      const v = b.dataset.evl, q = this._evq || (this._evq = { unit: "week", offset: 0, car: "own" });
      if (v === "csv") { this._evCsv(); return; }
      if (v === "csvp") { this._evCsv((this._evr?.sessions || []).filter((s) => !s.cur), `${q.unit}-${this._haDate(this._evr.start)}`); return; }
      if (v === "more") { this._evAll = true; this._renderEvLog(); return; }
      if (v === "cmenu") { this._evCarMenu(!this._evCarOpen, true); return; }
      if (/^(u:|c:|p-?1$)/.test(v)) {
        if (v.startsWith("u:")) { q.unit = v.slice(2); q.offset = 0; }
        else if (v.startsWith("c:")) { q.car = v.slice(2); this._evCarOpen = false; }
        else q.offset = Math.min(0, q.offset + Number(v.slice(1)));
        this._evAll = false;
        // "Loading" and a short period make the card small, and the browser would then pull the
        // page up under the finger: it keeps reaching the bottom of the window.
        box.style.minHeight = `${Math.max(0, Math.min(box.offsetHeight, window.innerHeight - box.getBoundingClientRect().top))}px`;
        this._renderEvLog();
        if (v.startsWith("c:")) box.querySelector(".evcar .ddb")?.focus();
        return;
      }
    });
  }

  // What is ahead: the forecast hours from now to the end of tomorrow, sun and cheapest hours.
  // The forecast's rows from the running hour on, that one with the live values.
  // The dearest three hours in a row, as a counterpart to the cheapest: [from, to, average], or null.
  _dearWindow(prices) {
    let dear = null;
    for (let i = 0; i + 3 <= prices.length; i++) {
      const w = prices.slice(i, i + 3);
      if (w.some((v) => v == null)) continue;
      const avg = (w[0] + w[1] + w[2]) / 3;
      if (!dear || avg > dear[2]) dear = [i, i + 3, avg];
    }
    return dear;
  }

  _aheadRows() {
    const h = this._hist, ni = h.now_index;
    return h.hours.map((e, i) => ({ e, s: i === ni ? this._data.snapshot : e.snapshot })).slice(ni);
  }

  _renderAhead() {
    const box = this.shadowRoot.getElementById("ahead"), h = this._hist;
    box.hidden = !h;
    if (!h) return;
    const f = h.forecast, ni = h.now_index;
    const rows = this._aheadRows();
    const items = rows.map(({ e, s }) => (s ? { sun: (s.pv_to_house || 0) / 1000, bat: (s.battery_to_house || 0) / 1000, grid: (s.grid_to_house || 0) / 1000, exp: (s.grid_export || 0) / 1000, fc: false } : null));
    const lab = (e) => `${t(`dayl.${this._dayKey(e.day)}`)} ${t("hour", { h: e.hour })}`;
    const n = rows.length, span = (a, z) => t("ahead.hours", { a: rows[a].e.hour, b: (rows[z - 1].e.hour + 1) % 24 });
    const dayOf = (i) => t(`dayl.${this._dayKey(rows[i].e.day)}`);
    const pk = h.price_curve?.key || "price", prices = rows.map(({ e }) => e[pk] ?? null), known = prices.filter((v) => v != null);
    // Three windows worth planning around: the cheapest power, the most sun, and when the car charges.
    const ch = h.price_curve?.cheap, cw = ch ? [ch.start - ni, ch.end - ni] : null;
    // Each car its own row and tile; with several named by their wallbox.
    const many = !!this._raw?.evs, cars = this._cars().map((ev) => {
      const hrs = this._carHours(rows, ev), name = many ? this._boxName(ev) : null;
      return { ev, hrs, name, row: this._carRow(rows, hrs, ev, name) };
    }).filter((c) => c.hrs.length);
    const carRow = { html: cars.map((c) => c.row.html).join("") };
    const sun = this._sunWindow(rows), devRow = this._devRow(rows), apRow = this._apLane(rows), batRow = this._batLane(rows), hpRow = this._hpLane(rows);
    const carTip = (i) => cars.filter((c) => c.row.kwh[i] > 0.05).map((c) => ` · ${c.name || t("ahead.car")} ${this._kwh(c.row.kwh[i], 1)}`).join("");
    // What a poor day brings of the forecast (about one day in five): only where it is clearly less.
    const poor = f.poor_share != null && f.poor_share < 0.95 ? f.poor_share : null;
    const bands = [...(sun ? [{ a: sun[0], z: sun[1], cls: "sun" }] : []), ...(cw ? [{ a: cw[0], z: cw[1], cls: "cheap" }] : []), ];
    // Midnight: where tomorrow begins.
    const mid = rows.findIndex((r, i) => i > 0 && r.e.day !== rows[i - 1].e.day);
    // Hours on the axis every six hours, midnight named as the day it begins.
    const marks = [{ i: 0, label: t("now") }, ...rows.map(({ e }, i) => (i >= Math.max(4, n * 0.15) && i <= n - 3 && e.hour % 6 === 0 ? { i, label: e.hour === 0 ? t("dayl.tomorrow") : t("hour", { h: e.hour }) } : null)).filter(Boolean)];
    const named = new Set();
    const v2 = this._v2;
    if (v2) bands.splice(0, bands.length, ...(cw ? [{ a: cw[0], z: cw[1], cls: "cheap" }] : [])); // the lanes above carry it on
    else for (const b of bands) if (!named.has(b.cls)) { named.add(b.cls); b.label = t(b.cls === "sun" ? "ahead.sunWin" : b.cls === "cheap" ? "ahead.cheap" : "ahead.car"); }
    const chart = n > 1 ? this._bars(items, {
      marks, key: "ahead", bands,
      more: v2 && cw ? `<span class="cw"><i></i>${esc(t("ahead.cheap"))}</span>` : "",
      line: v2 ? null : rows.map(({ s }) => (s ? (s.pv_total || 0) / 1000 : null)),
      low: poor && !v2 ? rows.map(({ e, s }) => (s && e.kind === "forecast" ? (s.pv_total || 0) * poor / 1000 : null)) : null,
      ticks: mid > 0 ? [{ i: mid, label: "" }] : [],
      lead: (i) => (prices[i] != null ? [["warnc", t("sh.price"), `${this._ct(prices[i])}/kWh`]] : []),
      tip: (i) => lab(rows[i].e) + carTip(i)
        + (devRow.on[i].length ? ` · ${devRow.on[i].join(", ")}` : "") + (apRow.on[i].length ? ` · ${apRow.on[i].join(", ")}` : "") + (batRow.on[i] ? ` · ${batRow.name} ${this._kwh(batRow.on[i], 1)}` : "") + (hpRow.on[i] ? ` · ${t("house.hp.title")} ${t(`ahead.hp.${hpRow.on[i]}`, { s: "" }).trim()}` : ""),
    }) : "";
    // Price per hour as a row under the bars, named on the left: the cheapest window green, its
    // cheapest and dearest hour with their price.
    let pband = "";
    const varies = known.length > 1 && Math.max(...known) - Math.min(...known) > 0.005;
    if (chart && varies && this._tlPrice) {
      const lo = Math.min(...known), hi = Math.max(...known), iLo = prices.indexOf(lo), iHi = prices.indexOf(hi);
      const k = (v) => 0.08 + 0.84 * (v - lo) / (hi - lo);
      const lab = (i, cls) => { const c = (i + 0.5) / n; return `<span class="pv ${cls}${c < 0.1 ? " s" : c > 0.9 ? " e" : ""}" style="left:${cls === "hi" ? `max(${(c * 100).toFixed(2)}%,${c < 0.1 ? 40 : 60}px)` : `${(c * 100).toFixed(2)}%`};bottom:${(k(prices[i]) * 100).toFixed(0)}%">${esc(this._ct(prices[i]))}</span>`; }; // the highest one clears the row's name at its left
      let d = "", pen = false;
      prices.forEach((v, i) => {
        if (v == null) { pen = false; return; }
        const y = (100 - k(v) * 100).toFixed(1);
        d += `${pen ? "L" : "M"}${i * 10} ${y}H${(i + 1) * 10}`;
        pen = true;
      });
      const shade = cw ? `<rect class="cw" x="${cw[0] * 10}" y="0" width="${(cw[1] - cw[0]) * 10}" height="100"/>` : "";
      // The market sets tomorrow's prices around midday: until they are here, the empty part says so.
      const end = prices.findLastIndex((v) => v != null) + 1;
      const wait = v2 && mid > 0 && end >= mid && end < n && rows[end].e.day === rows[mid].e.day && n - end > 3 ? t(rows[0].e.hour < 14 ? "ahead.priceSoon" : "ahead.priceLate") : "";
      pband = `<div class="pband" role="img" aria-label="${esc(t("ahead.priceRange", { lo: this._ct(lo), hi: this._ct(hi) }) + (wait ? `. ${wait}` : ""))}"><span class="pbl">${esc(t("ahead.price"))}</span>`
        + `<svg viewBox="0 0 ${n * 10} 100" preserveAspectRatio="none" aria-hidden="true">${shade}<path d="${d}" vector-effect="non-scaling-stroke"/></svg>${lab(iHi, "hi")}${lab(iLo, "lo")}${wait ? `<span class="pw" style="left:${(end / n * 100).toFixed(2)}%"><span>${esc(wait)}</span></span>` : ""}</div>`;
    }
    const dear = varies ? this._dearWindow(prices) : null;
    this._planDear = dear;
    // Sun today: what is still to come, once part of the day is measured.
    const done = h.totals?.today?.pv_kwh, left = f.today_pv_kwh != null && done != null ? f.left_pv_kwh ?? Math.max(0, f.today_pv_kwh - done) : null;
    const sunToday = f.today_pv_kwh == null ? ""
      : left != null && left >= 0.05 ? this._stat(t("ahead.sunLeft"), this._kwh(left), t("ahead.ofFc", { x: this._kwh(f.today_pv_kwh) }), "",
        { ic: "sun", c: "pv", bar: f.today_pv_kwh > 0 ? [["pv", left / f.today_pv_kwh]] : null, open: "ah:today" })
        : done == null ? this._stat(t("ahead.sunToday"), this._kwh(f.today_pv_kwh), t("ahead.fc"), "", { ic: "sun", c: "pv", open: "ah:today" }) : "";
    if (v2) {
      const about = info(t("tl.note.fc", { solar: f.has_solar_forecast, days: this._typed(f) ? null : f.profile_days }) + this._tempNote(f) + this._calNote(f), t("ahead.about"));
      const day = (i) => (this._dayKey(rows[i].e.day) === "tomorrow" ? `${t("dayl.tomorrow")} ` : ""), tom = f.tomorrow_pv_kwh != null;
      const tomTxt = tom ? [t("pl.sunTom", { x: this._kwh(f.tomorrow_pv_kwh) }), poor ? t("ahead.poor", { x: this._kwh(f.tomorrow_pv_kwh * poor) }) : ""].filter(Boolean).join(", ") : "";
      const most = sun ? t("pl.sunMost", { span: `${day(sun[0])}${span(sun[0], sun[1])}` }) : "";
      const todayTxt = f.today_pv_kwh == null ? "" : left != null && left >= 0.05 ? t("pl.sunRest", { x: this._kwh(left) }) : done == null ? t("pl.sunToday", { x: this._kwh(f.today_pv_kwh) }) : "";
      const tabs = [todayTxt ? ["ah:today", t("dayl.today")] : null, tom ? ["ah:tomorrow", t("dayl.tomorrow")] : null, sun ? ["ah:sun", t("ahead.sunWin")] : null].filter(Boolean).map(([k, l]) => [k, l.charAt(0).toUpperCase() + l.slice(1)]);
      this._put(box, planCard(this, {
        answer: planAnswer(this, rows, { cars, cw, prices, left: left ?? (done == null ? f.today_pv_kwh : null), tomorrow: f.tomorrow_pv_kwh }), about, chart,
        lanes: batRow.html + carRow.html + apRow.html + devRow.html + hpRow.html + pband, win: cw ? [cw[0] / n * 100, (cw[1] - cw[0]) / n * 100].map((x) => x.toFixed(2)) : null,
        sun: tabs.length && (todayTxt || tomTxt) ? { tabs, value: todayTxt || tomTxt, small: [todayTxt ? tomTxt : "", most].filter(Boolean).join(" · ") } : null,
        money: cw ? { tabs: [["ah:cheap", t("ahead.cheap")], ...(dear ? [["ah:dear", t("ahead.dear")]] : [])], value: t("pl.cheapAt", { span: `${day(cw[0])}${span(cw[0], cw[1])}`, ct: this._ct(ch.avg) }), small: dear ? t("pl.dearAt", { span: `${day(dear[0])}${span(dear[0], dear[1])}`, ct: this._ct(dear[2]) }) : "" } : null,
        course: courseLine(f.load_course), away: awayPlan(this),
      }));
      this._untangle(box);
      return;
    }
    const sunTom = sun && f.tomorrow_pv_kwh != null && this._dayKey(rows[sun[0]].e.day) === "tomorrow";
    const stats = sunToday
      + (f.tomorrow_pv_kwh != null ? this._stat(t("ahead.sunTomorrow"), this._kwh(f.tomorrow_pv_kwh),
        [poor ? t("ahead.poor", { x: this._kwh(f.tomorrow_pv_kwh * poor) }) : "", sunTom ? t("ahead.mostAt", { span: span(sun[0], sun[1]) }) : poor ? "" : t("ahead.fc")].filter(Boolean).join(", "),
        "", { ic: "sun", c: "pv", open: sunTom ? "ah:sun" : "ah:tomorrow" }) : "")
      + (sun && !sunTom ? this._stat(t("ahead.sunWin"), span(sun[0], sun[1]), `${dayOf(sun[0])}, ${t("ahead.upTo", { x: this._fmt(sun[2]) })}`, "sunw", { ic: "sun", c: "pv", open: "ah:sun" }) : "")
      + (cw ? this._stat(t("ahead.cheap"), span(cw[0], cw[1]), `${dayOf(cw[0])}, Ø ${this._ct(ch.avg)}`, "hl", { ic: "euro", c: "accent", open: "ah:cheap" }) : "")
      + (cw && dear ? this._stat(t("ahead.dear"), span(dear[0], dear[1]), `${dayOf(dear[0])}, Ø ${this._ct(dear[2])}`, "", { ic: "euro", c: "warnc", open: "ah:dear" }) : "")
      + devRow.stat;
    this._put(box, `<div class="chead"><div class="cttl"><h3>${esc(t("ahead.title"))}</h3><p class="csub">${esc(t("ahead.sub"))}</p></div>${info(t("tl.note.fc", { solar: f.has_solar_forecast, days: this._typed(f) ? null : f.profile_days }) + this._tempNote(f) + this._calNote(f), t("ahead.about"))}</div>`
      + (pband || carRow.html || devRow.html || apRow.html || batRow.html || hpRow.html ? chart.replace('<div class="axis pos">', carRow.html + batRow.html + apRow.html + devRow.html + hpRow.html + pband + '<div class="axis pos">') : chart)
      + (stats ? `<div class="stats">${stats}</div>` : "") + courseRow(f.load_course));
    this._untangle(box);
  }

  // The lanes under the chart name their blocks in small print beside them; on a narrow screen two
  // names, or a name and the departure, can land on each other. Each label in turn: where it hits one
  // placed before, to the other side of its block; still hitting, after the one it hits; else hidden
  // (the row's own description and the tiles below say the same).
  _untangle(box) {
    const hit = (a, b) => a.left < b.right + 4 && b.left < a.right + 4 && a.top < b.bottom - 3 && b.top < a.bottom - 3; // a touch of the line above is no hit
    for (const band of box.querySelectorAll(".cband,.dband")) {
      const edge = band.getBoundingClientRect();
      // the departure's flag first gives way to the lane's name, by moving past it
      const flag = band.querySelector(":scope>.cdep>span");
      if (flag) flag.style.transform = "";
      const placed = [...band.querySelectorAll(":scope>.pbl,:scope>.cdep>span,:scope>i")].map((x) => x.getBoundingClientRect()); // with the blocks themselves
      const bad = (r) => r.width > 0 && (r.left < edge.left - 1 || r.right > edge.right + 1 || placed.some((p) => hit(r, p)));
      if (flag && placed.length > 1 && hit(placed[0], placed[1]) && placed[0].right + 6 + placed[1].width <= edge.right) {
        flag.style.transform = `translateX(${(placed[0].right + 6 - placed[1].left).toFixed(0)}px)`;
        placed[1] = flag.getBoundingClientRect();
      }
      for (const cl of band.querySelectorAll(":scope>.cl[data-a]")) {
        cl.style.visibility = ""; cl.style.transform = "";
        lanePut(cl, cl.dataset.e === "1"); // from where it was drawn, also after an earlier pass
        if (bad(cl.getBoundingClientRect())) {
          lanePut(cl, !cl.classList.contains("e"));
          if (bad(cl.getBoundingClientRect())) {
            lanePut(cl, false);
            const r = cl.getBoundingClientRect();
            const dx = Math.max(...placed.filter((p) => hit(r, p) || (p.left >= r.left && hit({ ...r, right: edge.right }, p))).map((p) => p.right + 6)) - r.left;
            if (dx > 0 && r.right + dx <= edge.right && !placed.some((p) => hit({ left: r.left + dx, right: r.right + dx, top: r.top, bottom: r.bottom }, p))) cl.style.transform = `translateX(${dx.toFixed(0)}px)`;
            else { cl.style.visibility = "hidden"; continue; }
          }
        }
        placed.push(cl.getBoundingClientRect());
      }
    }
  }

  // The three hours with the most spare sun ahead, as [from, to, peak W]; the "window" tip names the same.
  _sunWindow(rows) {
    const tip = this._tips().find((x) => x.id === "window")?.p;
    const spare = rows.map(({ s }) => Math.max(0, (s?.pv_total || 0) - (s?.house || 0)));
    if (tip) {
      const a = rows.findIndex(({ e }) => this._dayKey(e.day) === tip.day && e.hour === tip.start);
      if (a >= 0) return [a, Math.min(rows.length, a + Math.max(1, tip.end - tip.start)), tip.peak_w || Math.max(...spare.slice(a, a + tip.end - tip.start))];
    }
    let best = -1, at = -1;
    for (let i = 1; i + 3 <= rows.length; i++) { const v = spare[i] + spare[i + 1] + spare[i + 2]; if (v > best) { best = v; at = i; } }
    return best >= 1500 ? [at, at + 3, Math.max(...spare.slice(at, at + 3))] : null;
  }

  // The hours of the car's charging plan, as [from, to] row ranges.
  _carHours(rows, ev = this._data?.ev) {
    const slots = ev?.schedule?.plan?.slots || [], hour = (v) => Math.floor(new Date(v).getTime() / 3600000);
    const on = new Set(slots.filter((x) => x.kwh > 0.05).map((x) => hour(x.t)));
    const out = [];
    rows.forEach(({ e }, i) => {
      if (!on.has(hour(e.t))) return;
      const w = out[out.length - 1];
      if (w && w[1] === i) w[1] = i + 1; else out.push([i, i + 1]);
    });
    return out;
  }

  // The car's planned charging as a row under the bars: per hour a block as high as what it takes,
  // the sun's part and the grid's; each window named with its kWh, the departure as a flag.
  _carRow(rows, car, ev = this._data.ev, name = null) {
    const n = rows.length, kwh = new Array(n).fill(0), out = { kwh, html: "" };
    if (!car.length || n < 2) return out;
    const hour = (v) => Math.floor(new Date(v).getTime() / 3600000), at = new Map(rows.map(({ e }, i) => [hour(e.t), i]));
    const pv = new Array(n).fill(0), grid = new Array(n).fill(0);
    for (const x of ev.schedule.plan.slots || []) {
      const i = at.get(hour(x.t));
      if (i == null || !(x.kwh > 0.05)) continue;
      pv[i] += x.pv_kwh || 0; grid[i] += x.grid_kwh || 0; kwh[i] += x.kwh;
    }
    const top = Math.max(1, ...kwh);
    let g = "";
    kwh.forEach((v, i) => {
      if (!(v > 0.05)) return;
      const hg = grid[i] / top * 70, hp = pv[i] / top * 70;
      g += `<rect class="g" x="${i * 10 + 1.5}" y="${(100 - hg).toFixed(1)}" width="7" height="${hg.toFixed(1)}"/><rect class="s" x="${i * 10 + 1.5}" y="${(100 - hg - hp).toFixed(1)}" width="7" height="${hp.toFixed(1)}"/>`;
    });
    const labels = car.map(([a, z]) => {
      let s = 0, gr = 0;
      for (let i = a; i < z; i++) { s += pv[i]; gr += grid[i]; }
      const all = s + gr, cls = gr < all * 0.05 ? "s" : s < all * 0.05 ? "g" : "";
      const txt = t(cls === "s" ? "ahead.carSun" : cls === "g" ? "ahead.carGrid" : "ahead.carKwh", { x: this._kwh(all, all < 10 ? 1 : 0) });
      return `<span class="cl ${cls}${a / n > 0.18 ? " e" : ""}" ${laneEdges(a / n, z / n, a / n > 0.18)}>${esc(txt)}</span>`;
    }).join("");
    const nx = ev.schedule.next;
    let flag = "";
    if (nx?.at) {
      const d = new Date(nx.at), i = at.get(hour(nx.at));
      if (i != null) {
        const x = (i + d.getMinutes() / 60) / n, hm = clock(d, this._haTz());
        flag = `<span class="cdep${x > 0.7 ? " e" : ""}" style="left:${(x * 100).toFixed(2)}%"><span><b>${esc(hm)}</b>${esc(nx.soc != null ? t("ahead.depGoal", { p: nx.soc }) : t("ahead.dep"))}</span></span>`;
      }
    }
    out.html = `<div class="cband"><button type="button" class="pbl" data-act="goto" data-tab="auto"${name ? ` data-wb="${esc(ev.box || "")}"` : ""}>${esc(name || t("n.car"))}<span aria-hidden="true">›</span></button><svg viewBox="0 0 ${n * 10} 100" preserveAspectRatio="none" role="img" aria-label="${esc(name ? t("ahead.carRowOf", { n: name }) : t("ahead.carRow"))}">${g}</svg>${labels}${flag}</div>`;
    return out;
  }

  // The switched devices as lanes under the car: when each runs by the forecast, on what would go to
  // the grid, in the order the live control gives it. Only when one of them runs at all; with it a
  // tile for tomorrow, else for today.
  _devRow(rows) {
    const n = rows.length, on = rows.map(() => []), out = { on, html: "", stat: "" };
    const runs = (this._hist?.device_runs || []).filter((r) => r.id !== "heat_pump").map((r) => ({ ...r, at: new Set(r.hours) }));
    const idx = runs.map((r) => rows.map(({ e }, i) => (r.at.has(e.t) ? i : -1)).filter((i) => i >= 0));
    if (n < 2 || !idx.some((x) => x.length)) return out;
    const COLORS = ["#c0587e", "#e07b39", "#9a7a2e", "#5b7fa8"];
    const blocks = (list) => list.reduce((acc, i) => { const w = acc[acc.length - 1]; if (w && w[1] === i) w[1] = i + 1; else acc.push([i, i + 1]); return acc; }, []);
    const span = ([a, z]) => t("ahead.hours", { a: rows[a].e.hour, b: (rows[z - 1].e.hour + 1) % 24 });
    const kwhOf = (r, k) => this._kwh(k * r.need_w / 1000, 1);
    const byDay = {};
    out.html = runs.map((r, k) => {
      const c = COLORS[k % COLORS.length], bl = blocks(idx[k]);
      idx[k].forEach((i) => on[i].push(r.name));
      for (const [a, z] of bl) {
        const d = this._dayKey(rows[a].e.day);
        (byDay[d] ||= { kwh: 0, parts: [] }).kwh += (z - a) * r.need_w / 1000;
        byDay[d].parts.push(`${r.name} ${span([a, z])}`);
      }
      const bars = bl.map(([a, z]) => `<i style="left:${(a / n * 100).toFixed(2)}%;width:${((z - a) / n * 100).toFixed(2)}%"></i>`).join("");
      const labels = bl.map(([a, z]) => `<span class="cl${z / n > 0.6 && a / n > 0.3 ? " e" : ""}" ${laneEdges(a / n, z / n, z / n > 0.6 && a / n > 0.3)}>`
        + `${esc(`${span([a, z])}, ${kwhOf(r, z - a)}`)}</span>`).join("");
      return `<div class="dband" style="--dc:${c}"><span class="pbl">${esc(r.name)}</span>${bars}${labels || `<span class="cl none">${esc(t("ahead.devNot"))}</span>`}</div>`;
    }).join("");
    out.html = `<div class="dlanes" role="img" aria-label="${esc(t("ahead.devRow"))}">${out.html}</div>`;
    // The tile: tomorrow when the devices run then, else today.
    const day = byDay.tomorrow ? "tomorrow" : byDay.today ? "today" : Object.keys(byDay)[0];
    const x = byDay[day];
    if (x) out.stat = this._stat(t("ahead.devs", { day: t(`dayl.${day}`) }), this._kwh(x.kwh, 1), t("ahead.devSun", { list: x.parts.join(", ") }), "devw", { ic: "plug", c: "warnc" });
    return out;
  }

  // The heat pump as a lane under the devices: per hour what its control will do, in its order:
  // blocked in a dear hour, raised in a cheap one, raised on the sun the forecast leaves after the car and the devices.
  _hpLane(rows) {
    const n = rows.length, on = new Array(n).fill(""), out = { on, html: "" }, p = this._data.house?.heat_pump;
    if (n < 2 || !p?.on) return out;
    const hour = (v) => Math.floor(new Date(v).getTime() / 3600000), set = (list) => new Set((list || []).map(hour));
    const dear = set(p.dear), force = set(p.force), cheap = set(p.cheap), sun = set((this._hist?.device_runs || []).find((r) => r.id === "heat_pump")?.hours);
    rows.forEach(({ e }, i) => { const h = hour(e.t); on[i] = dear.has(h) ? "dear" : force.has(h) ? "force" : cheap.has(h) ? "cheap" : sun.has(h) ? "sun" : ""; });
    const bl = [];
    on.forEach((k, i) => { if (!k) return; const w = bl[bl.length - 1]; if (w && w[1] === i && w[2] === k) w[1] = i + 1; else bl.push([i, i + 1, k]); });
    if (!bl.length) return out;
    const col = { dear: "var(--grid)", force: "var(--accent)", cheap: "var(--ok)", sun: "var(--pv)" };
    const span = ([a, z]) => t("ahead.hours", { a: rows[a].e.hour, b: (rows[z - 1].e.hour + 1) % 24 });
    const bars = bl.map(([a, z, k]) => `<i style="left:${(a / n * 100).toFixed(2)}%;width:${((z - a) / n * 100).toFixed(2)}%;background:${col[k]}"></i>`).join("");
    const labels = bl.map(([a, z, k]) => {
      const e = z / n > 0.6 && a / n > 0.3;
      return `<span class="cl${e ? " e" : ""}" style="--dc:${col[k]}${k === "sun" ? ";--dcp:48%" : ""}" ${laneEdges(a / n, z / n, e)}>${esc(t(`ahead.hp.${k}`, { s: span([a, z]) }))}</span>`;
    }).join("");
    out.html = `<div class="dlanes" role="img" aria-label="${esc(t("ahead.hpRow"))}"><div class="dband"><span class="pbl">${esc(t("house.hp.title"))}</span>${bars}${labels}</div></div>`;
    return out;
  }

  // The home battery's grid charging as a lane under the car: the hours its automation charges from
  // the grid, each run with its time and energy.
  _batLane(rows) {
    const all = storesOf(this._data).filter((x) => x.kind === "bat").map((x) => this._batLane1(rows, this._houseBat(x.id), x.b.name));
    if (all.length < 2) return all[0] || this._batLane1(rows, this._houseBat(""), "");
    return { on: rows.map((_, i) => all.reduce((a, x) => a + x.on[i], 0)), html: all.map((x) => x.html).join(""), name: all.filter((x) => x.html).map((x) => x.name).join(", ") || t("n.bat") };
  }

  _batLane1(rows, b, name) {
    const n = rows.length, on = new Array(n).fill(0);
    const out = { on, html: "", name: name || t("n.bat") };
    if (n < 2 || !b?.on || !b.plan?.length) return out;
    const hour = (v) => Math.floor(new Date(v).getTime() / 3600000), at = new Map(rows.map(({ e }, i) => [hour(e.t), i]));
    for (const x of b.plan) { const i = at.get(hour(x.t)); if (i != null && x.wh > 0) on[i] += x.wh / 1000; }
    const bl = [];
    on.forEach((v, i) => { if (!v) return; const w = bl[bl.length - 1]; if (w && w[1] === i) w[1] = i + 1; else bl.push([i, i + 1]); });
    if (!bl.length) return out;
    const span = ([a, z]) => t("ahead.hours", { a: rows[a].e.hour, b: (rows[z - 1].e.hour + 1) % 24 });
    const bars = bl.map(([a, z]) => `<i style="left:${(a / n * 100).toFixed(2)}%;width:${((z - a) / n * 100).toFixed(2)}%"></i>`).join("");
    const labels = bl.map(([a, z]) => {
      const e = z / n > 0.6 && a / n > 0.3, kwh = on.slice(a, z).reduce((x, y) => x + y, 0);
      return `<span class="cl${e ? " e" : ""}" ${laneEdges(a / n, z / n, e)}>${esc(`${span([a, z])}, ${this._kwh(kwh, 1)}`)}</span>`;
    }).join("");
    out.html = `<div class="dlanes" role="img" aria-label="${esc(t("ahead.batRow"))}"><div class="dband bl"><span class="pbl">${esc(this._v2 ? t("pl.batLane", { n: out.name }) : `${out.name} · ${t("ahead.batLane")}`)}</span>${bars}${labels}</div></div>`;
    return out;
  }

  // The appliances with a start window as lanes under the car: each planned or running run from its
  // start to its end, to the minute, with the time and the energy it takes.
  _apLane(rows) {
    const n = rows.length, on = rows.map(() => []), out = { on, html: "" };
    if (n < 2) return out;
    const first = Math.floor(new Date(rows[0].e.t).getTime() / 3600000);
    const pos = (ms) => (ms / 3600000 - first) / n;
    const hm = (ms) => clock(ms, this._haTz());
    const lanes = (this._data.appliances || []).map((x) => {
      const going = x.state === "running" || x.state === "starting";
      const at = going ? x.since : ["planned", "due"].includes(x.state) ? x.start_at : null;
      if (!at) return "";
      const a = new Date(at).getTime(), z = x.plan?.end && !going ? new Date(x.plan.end).getTime() : a + (x.program?.minutes || 0) * 60000;
      const pa = Math.max(0, pos(a)), pz = Math.min(1, pos(z));
      if (!(pz > pa)) return "";
      rows.forEach(({ e }, i) => { const h = new Date(e.t).getTime(); if (h < z && h + 3600000 > a) on[i].push(x.name); });
      const txt = going ? t("ahead.apGoing", { b: hm(z) }) : t("ahead.apRun", { a: hm(a), b: hm(z), kwh: this._kwh(x.program?.kwh || 0, 1) });
      const label = `<span class="cl${pz > 0.6 && pa > 0.3 ? " e" : ""}" ${laneEdges(pa, pz, pz > 0.6 && pa > 0.3)}>`;
      return `<div class="dband ap${going ? " go" : ""}"><span class="pbl">${esc(x.name)}</span><i style="left:${(pa * 100).toFixed(2)}%;width:${((pz - pa) * 100).toFixed(2)}%"></i>${label}${esc(txt)}</span></div>`;
    }).join("");
    if (lanes) out.html = `<div class="dlanes" role="img" aria-label="${esc(t("ahead.apRow"))}">${lanes}</div>`;
    return out;
  }

  // Read again with a new hour (ready ten minutes after it ends) or day, as the server keeps it.
  // After a failure only the time set for the retry counts.
  _balDue() {
    const at = this._balAt || 0, now = Date.now(), hour = (x) => Math.floor((x - 720000) / 3600000); // two minutes for a browser clock that runs ahead
    // A balance that took Home Assistant's counters for now (Zeitarchiv was slow) is read again as soon as the server says the rest came in.
    const late = this._bal?.source?.loading && this._data?.balance_version !== this._balVer;
    return now - at > 3600000 || late || (!this._balFail && (hour(at) !== hour(now) || this._haDate(at) !== this._haDate(now)));
  }

  async _loadBalance() {
    if (this._balLoading || !this._hass) return;
    this._balLoading = true;
    this._balAt = Date.now();
    this._balVer = this._data?.balance_version;
    this._renderBalance();
    try {
      const b = await this._hass.callWS({ type: "home_energy_center/balance" });
      this._bal = b.available ? b : null;
      this._balPer = {};
      this._years = null;
      this._balFail = !b.available;
    } catch (err) {
      this._bal = null;
      this._balFail = true;
      console.debug("Home Energy Center: balance unavailable", err);
    } finally {
      if (this._balFail) this._balAt = Date.now() - 3600000 + 120000;
      this._balLoading = false;
    }
    if (this._tab === "bilanz") this._renderPeriod();
  }

  // The base load: its nights change once a day, how often the meter reports by the minute (now: its page is open).
  _baseDue(now = false) {
    const day = (x) => new Date(x - 720000).toDateString(), at = this._baseAt || 0, age = Date.now() - at;
    return !this._baseLoading && (this._base ? day(at) !== day(Date.now()) || (now && age > (this._base.pace?.ok == null ? 15000 : 60000)) : age > 120000);
  }

  async _loadBase() {
    if (this._baseLoading || !this._hass) return;
    this._baseLoading = true;
    this._baseAt = Date.now();
    const saves = this._baseSaves || 0;
    if (!this._base) this._showBase();
    try {
      const x = await this._hass.callWS({ type: "home_energy_center/baseload" });
      if (saves === (this._baseSaves || 0)) this._base = x; // what was kept meanwhile is newer than this answer
    } catch (err) {
      console.debug("Home Energy Center: base load unavailable", err);
    } finally {
      this._baseLoading = false;
    }
    this._showBase();
  }

  // Keep, change or remove something found; throws where that fails.
  async _setBase(data) {
    const x = await this._hass.callWS({ type: "home_energy_center/baseload/set", ...data });
    this._baseSaves = (this._baseSaves || 0) + 1;
    this._base = x;
    this._baseAt = Date.now();
  }

  _showBase() { if (this._tab === "bilanz") this._renderPeriod(); }

  // Why a day that is over cost what it did. Its answer stays; a failed or missing one is asked for again now and then.
  _why(day) {
    const x = ((this._whys ??= {})[day] ??= { at: 0 }), today = this._haNow().date;
    if (x.on !== today && !x.loading) Object.assign(x, { on: today, data: null, at: 0 });
    if (!x.data && !x.loading && this._hass && Date.now() - x.at > 120000) { x.loading = true; x.at = Date.now(); setTimeout(() => this._loadWhy(day, x)); }
    return x;
  }

  async _loadWhy(day, x) {
    try {
      const d = await this._hass.callWS({ type: "home_energy_center/day_why", day });
      // Just after midnight the day still counts as running, and a start may find no statistics yet.
      if (d.available || !["running", "not_loaded"].includes(d.reason)) x.data = d;
      x.fail = !x.data;
    } catch (err) {
      x.fail = true;
      console.debug("Home Energy Center: day costs unavailable", err);
    }
    x.loading = false;
    if (this._tab === "bilanz" && this._bview === "balance") this._renderPeriod();
    if (this._sheetK === `why:${day}`) this._renderSheet();
  }

  // The device check counts whole days: read when the balance is open, again with a new day.
  _devDue() {
    const day = (x) => new Date(x - 720000).toDateString(), now = Date.now(), at = this._devAt || 0;
    return !this._devLoading && !!this._data?.consumers?.length && (this._dev ? day(at) !== day(now) : now - at > 120000);
  }

  async _loadDevices() {
    if (this._devLoading || !this._hass) return;
    this._devLoading = true;
    this._devAt = Date.now();
    if (!this._dev) this._showDevices();
    try {
      this._dev = await this._hass.callWS({ type: "home_energy_center/devices" });
    } catch (err) {
      console.debug("Home Energy Center: device check unavailable", err);
    } finally {
      this._devLoading = false;
    }
    this._showDevices();
  }

  // After an answer: the page or its row in the balance, and an open window of a device.
  _showDevices() {
    if (this._tab === "bilanz") this._renderPeriod();
    if (this._sheetK?.startsWith("dev:")) this._renderSheet();
  }

  // The plant check: the storages and roofs, as the device check once a day.
  _hasPlant() { return !!this._data?.sources?.pv?.length || storesOf(this._data).length > 0; }
  _plantWords() { return plantWords(this); }

  _plantDue() {
    const day = (x) => new Date(x - 720000).toDateString(), now = Date.now(), at = this._plantAt || 0;
    return !this._plantLoading && this._hasPlant() && (this._plant ? day(at) !== day(now) : now - at > 120000);
  }

  async _loadPlant() {
    if (this._plantLoading || !this._hass) return;
    this._plantLoading = true;
    this._plantAt = Date.now();
    if (!this._plant) this._showPlant();
    try {
      this._plant = await this._hass.callWS({ type: "home_energy_center/plant" });
    } catch (err) {
      console.debug("Home Energy Center: plant check unavailable", err);
    } finally {
      this._plantLoading = false;
    }
    this._showPlant();
  }

  _showPlant() {
    if (this._tab === "bilanz") this._renderPeriod();
    if (this._sheetK?.startsWith("plant:")) this._renderSheet();
  }

  // A part is all right as it is, or is compared anew from today on; both can be taken back.
  async _plantSay(part, what, on) {
    const name = this._plant?.parts?.find((x) => x.id === part)?.name || "";
    try {
      this._plant = await this._hass.callWS({ type: "home_energy_center/plant/say", part, do: what, on });
    } catch (err) { this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    this._closeSheet();
    this._showPlant();
    if (on) this._toast(t(what === "fine" ? "dc.fineDone" : "pc.anewDone", { name }), false, { label: t("dc.undo"), run: () => this._plantSay(part, what, false) });
  }

  // The measured capacity goes into the settings; what is shown follows at once, the integration reloads meanwhile.
  async _plantTake(part, kwh, undo = null) {
    const x = this._plant?.parts?.find((d) => d.id === part);
    if (!x) return;
    const { set, take } = x;
    try {
      await this._hass.callWS({ type: "home_energy_center/plant/capacity", part, kwh });
    } catch (err) { this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    Object.assign(x, undo || { set: kwh, take: null });
    this._closeSheet();
    this._showPlant();
    if (!undo) this._toast(t("pc.taken", { x: `${kwh.toLocaleString(this._lang)} kWh` }), false, { label: t("dc.undo"), run: () => this._plantTake(part, set ?? null, { set, take }) });
  }

  // The car check of one wallbox: quick to work out, so asked for again every ten minutes while its page or the car's shows.
  async _loadCarCheck(box, again = false) {
    const c = ((this._cc ??= {})[box] ??= { at: 0 });
    if (c.loading || !this._hass || !this._data?.loaded || (!again && Date.now() - c.at < (c.data ? 600000 : 120000))) return;
    c.loading = true;
    c.at = Date.now();
    c.failed = false;
    if (again) this._showCarCheck();
    try {
      c.data = await this._hass.callWS({ type: "home_energy_center/carcheck", ...(box ? { box } : {}) });
    } catch (err) {
      console.debug("Home Energy Center: car check unavailable", err);
      c.failed = true;
    } finally {
      c.loading = false;
    }
    this._showCarCheck();
  }

  _showCarCheck() {
    if (this._tab === "auto" && this._data?.ev?.schedule) this._renderCar();
    if (this._sheetK?.startsWith("cc:")) this._renderSheet();
  }

  // The consumption or the battery is all right as it is; can be taken back.
  async _carCheckSay(part, box, on) {
    try {
      this._cc[box].data = await this._hass.callWS({ type: "home_energy_center/carcheck/say", part, on, ...(box ? { box } : {}) });
    } catch (err) { this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    this._closeSheet();
    this._showCarCheck();
    if (on) this._toast(t("dc.fineDone", { name: t(`cc.${part}`) }), false, { label: t("dc.undo"), run: () => this._carCheckSay(part, box, false) });
  }

  // The year in review, for each year that is looked at ("now": the one the server finds worth looking back at).
  // Whole days count, so with a new day it is read again; when Zeitarchiv gave no answer or it failed, after a while.
  _reviewWords(year) { return reviewWords(this, year); }

  _revDue(year = this._revYear) {
    const x = this._revs?.[year ?? "now"], day = (v) => new Date(v - 720000).toDateString(), now = Date.now();
    if (!x) return true;
    if (x.loading) return false;
    return x.data && !["offline", "busy"].includes(x.data.archive) ? day(x.at) !== day(now) : now - x.at > 120000;
  }

  async _loadReview(year = this._revYear) {
    const all = (this._revs ??= {}), k = year ?? "now", x = (all[k] ??= {});
    if (x.loading || !this._hass) return;
    x.loading = true;
    x.at = Date.now();
    if (!x.data) this._showReview();
    try {
      x.data = await this._hass.callWS({ type: "home_energy_center/review", ...(year ? { year } : {}) });
      if (!year && x.data.year) all[x.data.year] ??= { data: x.data, at: x.at }; // the same one, asked for by its number
    } catch (err) {
      console.debug("Home Energy Center: year in review unavailable", err);
    } finally {
      x.loading = false;
    }
    if (this._revs === all) this._showReview();
  }

  // "What if": all choices come at once, for the past year up to yesterday; with a new day they are worked out again.
  _wwDue() {
    const x = this._ww, day = (v) => new Date(v - 720000).toDateString(), now = Date.now();
    return !x || (!x.loading && (x.data ? day(x.at) !== day(now) : now - x.at > 120000));
  }

  async _loadWhatif() {
    const x = (this._ww ??= {});
    if (x.loading || !this._hass) return;
    x.loading = true;
    x.at = Date.now();
    if (!x.data) this._showWhatif();
    try {
      x.data = await this._hass.callWS({ type: "home_energy_center/whatif" });
    } catch (err) {
      console.debug("Home Energy Center: what if unavailable", err);
    } finally {
      x.loading = false;
    }
    if (this._ww === x) this._showWhatif();
  }

  _showWhatif() { if (this._tab === "bilanz") this._renderPeriod(); }

  _showReview() { if (this._tab === "bilanz") this._renderPeriod(); }

  // The prepayment check counts whole days too: read again with a new day; without a result, after a while.
  _ppDue() {
    const day = (x) => new Date(x - 720000).toDateString(), now = Date.now(), at = this._ppAt || 0;
    return !this._ppLoading && !!this._hass && (this._pp && !(this._pp.entered && !this._pp.result) ? day(at) !== day(now) : now - at > 120000);
  }

  // One reading at a time; whoever asks meanwhile waits for the same one.
  _loadPrepay() {
    if (!this._hass) return Promise.resolve();
    return this._ppLoading ? this._ppRun : (this._ppRun = this._readPrepay());
  }

  async _readPrepay() {
    this._ppLoading = true;
    this._ppAt = Date.now();
    this._showPrepay();
    const saves = this._ppSaves || 0;
    try {
      const x = await this._hass.callWS({ type: "home_energy_center/prepay" });
      if (saves === (this._ppSaves || 0)) this._pp = x; // entries kept meanwhile are newer than this answer
      else this._ppAt = 0;
    } catch (err) {
      console.debug("Home Energy Center: prepayment check unavailable", err);
    } finally {
      this._ppLoading = false;
    }
    this._showPrepay();
  }

  _ppWords() { return prepayWords(this); }

  // After an answer: the page or its row, in the balance or in the settings.
  _showPrepay() {
    if (this._tab === "bilanz") this._renderPeriod();
    else if (this._tab === "einstellungen" && !this._settings.dlg) this._settings.render();
  }

  // The window with the entries; they are kept at once, and the result follows.
  async _editPrepay() {
    if (!this._pp) { // never an empty window over entries that are there
      await this._loadPrepay();
      if (!this._pp) { this._toast(t("pp.failed"), true); return; }
    }
    const back = () => this.shadowRoot.querySelector(this._tab === "bilanz" ? "#prepay [data-act=pp-edit]" : "#se [data-act=prepay]")?.focus({ preventScroll: true });
    const keep = async (data) => {
      const x = await this._hass.callWS({ type: "home_energy_center/prepay_set", data });
      this._ppSaves = (this._ppSaves || 0) + 1;
      this._pp = x;
      this._ppM = null;
      this._ppAt = Date.now();
    };
    const before = this._pp?.entered, after = () => { this._showPrepay(); if (this._pp?.entered && !this._pp.result) this._loadPrepay(); };
    openPrepay(this, { save: keep, done: (saved) => {
      if (saved) after();
      back();
      if (!saved) return;
      if (this._pp?.entered) this._toast(t("pp.saved"));
      else this._toast(t("pp.cleared"), false, before ? { label: t("dc.undo"), run: () => keep(before).then(after, (err) => this._toast(t("car.failed", { e: err?.message || err }), true)) } : null);
    } });
  }

  // Nobody at home: what is entered counts at once, here and in the forecast.
  async _keepAway(data) {
    const x = await this._hass.callWS({ type: "home_energy_center/away", data });
    for (const d of new Set([this._data, this._raw])) if (d) d.away = x;
    this._histAt = 0;
    this._update();
  }

  // The dialog with the two times. It opens over the page: an open window goes first and comes back after saving.
  _editAway() {
    if (this._sheetK) this._closeSheet(false);
    openAway(this, {
      save: (from, to) => this._keepAway({ do: "set", from, to }),
      settings: () => { this._go(SETTINGS_SEG, pageSeg("grid")); this._settings.openTile("grid|away"); },
      done: (saved) => {
        if (saved == null) return;
        this.shadowRoot.querySelector('#ahead [data-k="away"],.nwb [data-k="away"]')?.focus({ preventScroll: true });
        if (saved) this._toast(t("aw.saved"));
      },
    });
  }

  async _setAway(data, btn) {
    btn.disabled = true;
    try { await this._keepAway(data); } catch (err) { btn.disabled = false; this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    if (data.do === "end") { this._closeSheet(); this._toast(t(this._data.away.last ? "aw.welcome" : "aw.gone0")); }
    else { this._renderSheet(); this._toast(t("aw.fineDone")); this.shadowRoot.querySelector(".sheet [data-act=close]")?.focus({ preventScroll: true }); }
  }

  // The blueprint that puts the energy light on a lamp: saved in Home Assistant, whose list of blueprints then opens.
  async _lightBlueprint(btn) {
    btn.disabled = true;
    try {
      await saveBlueprint(this);
    } catch (err) { btn.disabled = false; this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    this._closeSheet(false, false);
    history.pushState(null, "", "/config/blueprint/dashboard");
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  // A device's higher use is all right (or no longer).
  async _deviceFine(id, fine) {
    const name = this._dev?.devices?.find((x) => x.id === id)?.name || "";
    try {
      this._dev = await this._hass.callWS({ type: "home_energy_center/device_fine", device: id, fine });
    } catch (err) { this._toast(t("car.failed", { e: err?.message || err }), true); return; }
    this._closeSheet();
    this._showDevices();
    if (fine) this._toast(t("dc.fineDone", { name }), false, { label: t("dc.undo"), run: () => this._deviceFine(id, false) });
  }

  // The comparison reaches back a year: read when the balance is open, again with a new hour.
  _tarDue() {
    const at = this._tarAt || 0, now = Date.now(), hour = (x) => Math.floor((x - 720000) / 3600000);
    return !this._tarLoading && (now - at > 3600000 || (this._tar?.available && hour(at) !== hour(now)));
  }

  async _loadTariff() {
    if (this._tarLoading || !this._hass) return;
    this._tarLoading = true;
    this._tarAt = Date.now();
    this._renderTariff();
    try {
      this._tar = await this._hass.callWS({ type: "home_energy_center/tariff" });
      // Prices that could not be fetched, or too little data: ask again in a while.
      if (this._tar.fetch_failed) this._tarAt = Date.now() - 3600000 + 600000;
    } catch (err) {
      this._tar = null;
      this._tarAt = Date.now() - 3600000 + 120000;
      console.debug("Home Energy Center: tariff comparison unavailable", err);
    } finally {
      this._tarLoading = false;
    }
    if (this._tab === "bilanz" && this._bview === "tariff") this._renderTariff();
    else if (this._tab === "bilanz" && this._v2) this._renderPeriod();
  }

  // Fixed against dynamic over the past year: the answer first, then what it is made of.
  _renderTariff() {
    const box = this.shadowRoot.getElementById("tariff"), x = this._tar;
    if (this._bview !== "tariff") { box.hidden = true; return; }
    box.hidden = false;
    box.classList.toggle("card", !this._v2);
    box.classList.toggle("bvw", this._v2);
    if (this._v2) { this._put(box, tariffPage(this, x)); return; }
    const head = (title, sub = "", badge = "") => `<div class="chead"><div class="cttl"><h3>${esc(title)}</h3>${sub ? `<p class="rest">${esc(sub)}</p>` : ""}</div>${badge ? `<span class="badge" style="--c:var(--warnc)">${esc(badge)}</span>` : ""}</div>`;
    const admin = !!this._hass?.user?.is_admin;
    if (!x) {
      this._put(box, head(t("tar.title")) + (this._tarLoading || !this._tarAt ? `<p class="rest">${esc(t("bal.computing"))}</p>`
        : `<p class="rest">${esc(t("tar.failed"))}</p><button type="button" class="btn" data-act="tar-retry">${esc(t("retry"))}</button>`));
      return;
    }
    if (!x.available) { this._put(box, head(t("tar.title")) + `<p class="rest">${esc(t("tar.unavailable"))}</p>`); return; }
    const failed = x.fetch_failed ? `<p class="warn">${esc(t("tar.fetchFailed"))}</p>` : "";
    if (x.state === "setup") {
      const text = x.need === "offer" ? t("tar.needOffer") : t(x.online_possible ? "tar.needSpot" : "tar.needSensor");
      this._put(box, head(t("tar.title")) + `<p class="rest">${esc(text)}</p>` + (admin ? `<button type="button" class="btn" data-act="goto" data-tab="einstellungen">${esc(t("tar.setup"))}</button>` : `<p class="rest">${esc(t("tar.adminOnly"))}</p>`));
      return;
    }
    if (x.state === "waiting") {
      if (x.no_import) { this._put(box, head(t("tar.title")) + `<p class="rest">${esc(t("tar.noImport"))}</p>` + failed); return; }
      const from = new Date(Date.now() + (x.need_days - x.days) * 864e5).toLocaleDateString(this._lang, { day: "numeric", month: "long" });
      this._put(box, head(t("tar.from", { d: from })) + `<span class="tarbar"><i style="width:${Math.round(x.days / x.need_days * 100)}%;background:var(--accent)"></i></span><p class="rest">${esc(t("tar.days", { n: x.days, of: x.need_days }))}</p>` + failed);
      return;
    }
    const cols = this._tarColsNow();
    if (!this._tarRO) { this._tarRO = new ResizeObserver(() => { if (this._tarOpen && !box.hidden && this._tarColsNow() !== this._tarCols) this._renderTariff(); }); this._tarRO.observe(box); }
    this._tarCols = cols;
    this._put(box, tariffResult(x, { lang: this._lang, money: (v) => this._money(v), kwh: (v, d) => this._kwh(v, d), admin, open: this._tarOpen, month: this._tarMonth, sur: this._tarSur, cols,
      hv: { reg: (k, src) => { this._hv[k] = src; }, tip: (title, rows, foot) => this._tipHtml(title, rows, foot) } }));
    this._tarArrow();
  }

  // Tiles per row as the grid lays them out (at least 200px each, two on a phone): the working out goes under the right row.
  _tarColsNow() {
    const box = this.shadowRoot.getElementById("tariff"), inner = box.querySelector(".stats")?.clientWidth || box.clientWidth - 36;
    return window.matchMedia("(max-width:600px)").matches ? 2 : Math.max(1, Math.floor((inner + 8) / 208));
  }

  // The little arrow of the opened working out points at its tile.
  _tarArrow() {
    const box = this.shadowRoot.getElementById("tariff"), tile = this._tarOpen && box.querySelector(`.stat[data-k="${this._tarOpen}"]`), det = box.querySelector(".tardet");
    if (!tile || !det) return;
    det.style.setProperty("--ax", `${Math.max(14, tile.getBoundingClientRect().left - det.getBoundingClientRect().left + tile.offsetWidth / 2 - 8)}px`);
  }

  _renderBalance() {
    const box = this.shadowRoot.getElementById("balance"), b = this._bal;
    if (this._per === "day" || (b && this._per === "all")) { box.hidden = true; return; }
    if (!b) {
      const fail = this._balFail && !this._balLoading;
      box.hidden = !this._balLoading && !fail;
      balanceBox(this, box, `<div class="chead"><h3>${esc(t("bal.title"))}</h3></div>`
        + (fail ? `<p class="rest">${esc(t("bal.failed"))}</p><button type="button" class="btn" data-act="bal-retry">${esc(t("retry"))}</button>`
          : `<p class="rest">${esc(t("bal.computing"))}</p>`), true);
      return;
    }
    const { p, label, before, prev, fail } = this._balPart(), year = this._per === "year", running = !this._off, lang = this._lang;
    // A month of another year is named with its year.
    const name = (l) => (l.length === 4 ? l : new Date(`${l}-01T12:00:00`).toLocaleDateString(lang, l.slice(0, 4) === b.year_label ? { month: "long" } : { month: "long", year: "numeric" }));
    box.hidden = false;
    if (!p) {
      balanceBox(this, box, `<div class="chead"><h3>${esc(t("bal.headOf", { p: name(label) }))}</h3></div>`
        + (fail ? `<p class="rest">${esc(t("bal.failedPart"))}</p><button type="button" class="btn" data-act="bal-retry">${esc(t("retry"))}</button>`
          : `<p class="rest">${esc(t(p === null ? "bal.noData" : "bal.computing"))}</p>`), true);
      return;
    }
    const kwh = (v) => `${Math.round(v).toLocaleString(lang)} kWh`;
    const x = this._money(p.savings_eur);
    const head = p.savings_eur > 0
      ? (year ? t(running ? "bal.headYear" : "bal.headYearPast", { y: label, x }) : t(running ? "bal.head" : "bal.headPast", { month: name(label), x }))
      : t("bal.headOf", { p: name(label) });
    const sub = [], v2 = this._v2; // with V2 the bar and the rows say how much was own power
    if (!v2 && p.self_sufficiency != null) sub.push(t("bal.own", { p: this._pc(p.self_sufficiency) }));
    if (!v2 && p.self_consumption != null) sub.push(t("bal.selfUsed", { p: this._pc(p.self_consumption) }));
    // This month against last month up to the same day, in percentage points of self-sufficiency.
    const lm = prev;
    const pp = !year && running && lm?.self_sufficiency != null && p.self_sufficiency != null ? Math.round((p.self_sufficiency - lm.self_sufficiency) * 100) : 0;
    if (pp) sub.push(t("bal.cmp", { d: pp, m: name(lm.label) }));
    const stats = this._periodTiles(p, { kwh, cost: p.import_cost_eur, dyn: this._balDyn(), vs: year ? before : prev });
    // Days of the month or months of the year. Days and months still to come are a faint band; a
    // year with only this month so far shows this month's days instead of eleven empty months.
    const has = (x) => x && x.sun + x.bat + x.grid + x.exp > 0;
    const now = new Date(), ym = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
    const dayLabel = (k) => new Date(`${k}T12:00:00`).toLocaleDateString(lang, { day: "numeric", month: "short" });
    const daysOf = (ml, series) => {
      const [yy, mm] = ml.split("-").map(Number), days = new Date(yy, mm, 0).getDate();
      const byK = new Map((series || []).map((x) => [x.k, x]));
      const keys = Array.from({ length: days }, (_, i) => `${ml}-${String(i + 1).padStart(2, "0")}`);
      const items = keys.map((k) => byK.get(k) || null), first = items.findIndex(has);
      return {
        unit: "day", items, marks: [0, Math.floor(days / 2), days - 1].map((i) => ({ i, label: dayLabel(keys[i]), mid: true })), tip: (i) => dayLabel(keys[i]),
        fut: ml === ym ? now.getDate() : days, since: first > 0 ? dayLabel(keys[first]) : null,
      };
    };
    let v;
    const series = p.series || [];
    if (!year) v = daysOf(label, series);
    else {
      const ks = series.filter(has).map((x) => x.k).sort();
      if (ks.length <= 1 && ks[0] === b.month_label && b.month?.series) {
        v = daysOf(b.month_label, b.month.series);
        const first = v.items.findIndex(has);
        v.since = new Date(`${b.month_label}-${String(first + 1).padStart(2, "0")}T12:00:00`).toLocaleDateString(lang, { day: "numeric", month: "long" });
      } else {
        const y = Number(label), m0 = ks.length ? Number(ks[0].slice(5)) : 1;
        const byK = new Map(series.map((x) => [x.k, x]));
        const keys = Array.from({ length: 13 - m0 }, (_, i) => `${y}-${String(m0 + i).padStart(2, "0")}`);
        const mon = (k, f) => new Date(`${k}-01T12:00:00`).toLocaleDateString(lang, { month: f });
        v = {
          unit: "month", items: keys.map((k) => byK.get(k) || null), tip: (i) => mon(keys[i], "long"),
          marks: (keys.length > 2 ? [0, Math.floor((keys.length - 1) / 2), keys.length - 1] : keys.map((_, i) => i)).map((i) => ({ i, label: mon(keys[i], "short"), mid: true })),
          fut: y === now.getFullYear() ? now.getMonth() + 1 - (m0 - 1) : keys.length,
          since: m0 > 1 ? new Date(`${keys[0]}-01T12:00:00`).toLocaleDateString(lang, { month: "long", year: "numeric" }) : null,
        };
      }
    }
    if (v.since) sub.push(t("bal.since", { x: v.since }));
    // How exact the figures are goes behind the "i", as on the day: the heading keeps only the result.
    const exact = [];
    if (!p.archive?.all && (p.price_flat ?? b.price_flat)) exact.push(t("bal.priceFlat"));
    if (p.price_est_hours) exact.push(t("bal.priceEst", { n: p.price_est_hours, of: p.hours }));
    if (p.from_power_hours) exact.push(t("bal.fromPower", { n: p.from_power_hours }));
    if (p.guard_hours) exact.push(t("bal.guard", { n: p.guard_hours }));
    const n = v.items.length;
    const chart = this._bars(v.items, { marks: v.marks, tip: v.tip, key: "bal", bands: v.fut < n ? [{ a: v.fut, z: n, cls: "fut" }] : [] });
    const note = t("bal.note") + (b.dynamic_configured ? t("bal.noteDyn") : "") + exact.map((x) => `<br><br>${esc(x)}`).join("");
    const src = sourceLine(p.archive, lang) + counterLine(running ? p.source || b.source : p.source, lang);
    if (v2) {
      // Against the same month a year ago; the month before only where that one is missing.
      const some = (x) => !!x && ["pv_kwh", "house_kwh", "grid_import_kwh"].some((k) => this._delta(p, x, k)), vs = year || some(before) ? before : prev;
      balanceBox(this, box, balanceCards(this, { title: head, sub, tools: info(note, t("bal.how")), own: p.self_sufficiency, mix: mixOf(v.items), unit: v.unit, chart, label: name(label),
        rows: balanceRows(this, p, { kwh, cost: p.import_cost_eur, vs }), note: this._beforeHtml(p, year ? vs : null, vs, name), foot: src }));
      return;
    }
    balanceBox(this, box, `<div class="chead">${this._balTitle(head, sub)}${info(note, t("bal.how"))}</div>`
      + chart + `<div class="stats" aria-label="${esc(name(label))}">${stats}</div>` + this._beforeHtml(p, before, prev, name) + src);
  }

  // What the tiles compare with (the month or year before), and for a month the same one a year earlier;
  // the running one up to the same day.
  _beforeHtml(p, q, prev, name) {
    const year = this._per === "year", vs = year ? q : prev;
    const tiles = vs ? this._vsNote(p, vs, t(`bal.vs${year ? "Year" : "Month"}${this._off ? "" : "SoFar"}`, { p: name(vs.label) }), this._vsCost(p, vs)) : "";
    if (!q || year) return tiles;
    const pc = (a, b) => { const d = Math.round((a / b - 1) * 100); return `${d > 0 ? "+" : d < 0 ? "−" : "±"}${Math.abs(d).toLocaleString(this._lang)} %`; };
    const parts = [["pv_kwh", "bal.vsSun"], ["house_kwh", "bal.vsHouse"], ["grid_import_kwh", "bal.vsGrid"]]
      .filter(([k]) => q[k] >= 1).map(([k, n]) => `${t(n)} ${pc(p[k], q[k])}`);
    const cost = this._vsCost(p, q);
    if (cost) parts.push(cost);
    if (!parts.length) return tiles;
    return `${tiles}<p class="rest vs">${esc(t(this._off ? "bal.vs" : "bal.vsSoFar", { p: name(q.label), list: parts.join(", ") }))}</p>`;
  }

  // ---------- "Wer versorgt wen" ----------

  _whoHtml() {
    const m = this._model, s = this._shown?.snapshot;
    if (!m || !s) return "";
    const fmt = (w) => this._fmt(w);
    const NAME = { pv: t("n.sun"), bat: t("n.bat"), grid: t("n.grid"), house: t("n.house"), "bat-in": t("n.bat"), ret: t("n.grid"), idle: t("n.gridEst") };
    const leaves = (c) => (c.members ? c.members.flatMap(leaves) : [c]);
    const every = m.consumers.flatMap(leaves), consumers = every.filter((c) => c.value > 0 && !c.na);
    const sources = [
      [NAME.pv, "pv", [["house", s.pv_to_house], ["bat-in", s.pv_to_battery], ["ret", s.pv_to_grid]]],
      [NAME.bat, "bat", [["house", s.battery_to_house], ["ret", s.battery_to_grid]]],
      [NAME.grid, "grid", [["house", s.grid_to_house], ["bat-in", s.grid_to_battery]]],
    ].map(([n, c, parts]) => ({ n, c, parts: parts.filter((p) => p[1] > 0) })).map((x) => ({ ...x, w: x.parts.reduce((a, p) => a + p[1], 0) })).filter((x) => x.w > 0);
    const max = Math.max(1, ...consumers.map((c) => c.value), ...sources.map((x) => x.w));
    const row = (name, c, w, parts) => `<div class="lrow"><div class="lh"><span><i style="--c:var(--${c})"></i>${esc(name)}</span><b>${esc(fmt(w))}</b></div>`
      + `<div class="lbar"><div style="width:${(w / max * 100).toFixed(1)}%">${parts.map(([pc, pw]) => `<i style="flex-grow:${pw};background:var(--${pc === "house" ? "mute" : pc})"></i>`).join("")}</div></div>`
      + (parts.every(([pc]) => pc === "house") ? "" : `<p>${parts.map(([pc, pw]) => `${NAME[pc] || pc} ${esc(fmt(pw))}`).join(", ")}</p>`) + "</div>";
    const line = (c) => row(c.label, c.c === "ink" ? "mute" : c.c, c.value, c.lanes.filter((l) => l.w > 0).map((l) => [l.neutral ? "house" : l.na ? "idle" : l.c, l.w]));
    const idleNote = (list) => {
      const names = list.filter((c) => !(c.value > 0) || c.na).map((c) => c.label);
      return names.length ? `<p class="rest">${esc(t("who.idle", { list: names.join(", ") }))}</p>` : "";
    };
    const groups = ((this._shown || this._data).groups || []).map((g) => ({ name: g.name, list: every.filter((c) => c.group === g.id) })).filter((g) => g.list.length);
    const loose = every.filter((c) => !groups.some((g) => g.list.includes(c)));
    const block = (list) => list.filter((c) => c.value > 0 && !c.na).map(line).join("") + idleNote(list);
    return `<div class="bars"><h4>${esc(t("who.consumers"))}</h4>`
      + (groups.length
        ? groups.map((g) => `<h5>${esc(g.name)}<b>${esc(fmt(g.list.reduce((a, c) => a + (c.na ? 0 : c.value), 0)))}</b></h5>${block(g.list)}`).join("")
          + (loose.length ? `<h5>${esc(t("grp.none"))}</h5>${block(loose)}` : "")
        : (consumers.length ? consumers.map(line).join("") : `<p class="rest">${esc(t("who.none"))}</p>`) + idleNote(every))
      + `<h4>${esc(t("who.sources"))}</h4>` + sources.map((x) => row(x.n, x.c, x.w, x.parts)).join("") + "</div>";
  }

  _renderWho() {
    this._put(this.shadowRoot.getElementById("who"), this._whoHtml());
  }
}

if (!customElements.get("home-energy-center-panel")) customElements.define("home-energy-center-panel", v2Look(HomeEnergyCenterPanel));
