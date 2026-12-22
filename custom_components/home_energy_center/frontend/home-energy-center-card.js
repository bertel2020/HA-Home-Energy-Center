// Home Energy Center dashboard card: type custom:home-energy-center-card.
// One card, four views (now, car, today, next). It shows what the sidebar panel shows and links
// there; on the car view an admin can pick how to charge (off, smart, now), like the tiles there.
// Loaded on every dashboard by the integration (frontend.add_extra_js_url), with the panel's
// cache-busting query, so the shared modules below are the panel's own.

const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, ask }, { t, setLang, setCurrency, setZone, tipText }, { icon: tileIcon, guessPv, guessIcon, ICONS }, { shared, AP_STYLE, AP_COLOR }, { carSummary }, { storeFor }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("shared.js"), mod("carplan.js"), mod("card-store.js")]);

const TAG = "home-energy-center-card";
// The four views; several of them make tabs. Two small ones fit a narrow column of their own.
const VIEWS = ["now", "car", "today", "next", "appliances"];
const ALL = [...VIEWS, "tabs", "status", "source"];
const PANEL = "/home-energy-center";
const TARGET = { now: "", car: "/auto", today: "/bilanz", next: "/planen", status: "", appliances: "/geraete" };
const TITLE = { now: "card.v.now", car: "card.v.car", today: "today.title", next: "next.title", status: "card.v.now", appliances: "ap.title" };
// What a view is made of; each part can be hidden (hide: [...]). The header is the title row.
const PARTS = { now: ["header", "lead", "split", "sources"], car: ["header", "soc", "plan", "controls"], today: ["header", "kpis", "own"], next: ["header", "events", "tip"], appliances: ["header", "buttons"], status: ["split"], source: [] };
// The rows of "Energy now", in this order unless sources: [...] says otherwise; a single value can also be the car.
const SOURCES = ["pv", "bank", "battery", "grid"];
const ONE = [...SOURCES, "car"];
const WB_KEY = "home-energy-center-wallbox"; // the panel's: which wallbox its Auto tab shows
// The colours of "Next up" in the panel, by the names it gives them.
const EVC = { pv: "pv", bat: "bat", "bat-in": "bat", bkw: "bkw", grid: "grid", ev: "ev", ok: "ev", mute: "mute", dev: "dev" };

const STYLE = `
:host{display:block;
  --hec-pv:var(--ec-solar-color,#f2b705);--hec-bkw:var(--ec-balcony-color,#f57c00);--hec-bat:var(--ec-battery-color,#1fa89a);
  --hec-grid:var(--energy-grid-consumption-color,#488fc2);--hec-ret:var(--ec-return-color,#c2417a);--hec-ev:var(--ec-ev-color,#43a047);
  --hec-mute:var(--secondary-text-color);--hec-dev:var(--ec-appliance-color,#7e57c2);--hec-warnc:var(--warning-color,#ffa600);--hec-danger:var(--error-color,#db4437);--hec-ok:var(--hec-ev);--hec-soft:var(--secondary-background-color,rgba(127,127,127,.12))}
ha-card{overflow:hidden;container-type:inline-size;font-size:14px;line-height:1.4;height:100%;box-sizing:border-box}
a{color:inherit;text-decoration:none}
.link{display:block;padding:14px 16px;border-radius:var(--ha-card-border-radius,12px);outline-offset:-3px}
.link:focus-visible{outline:2px solid var(--primary-color)}
@media (hover:hover){a.link:hover{background:color-mix(in srgb,var(--primary-text-color) 4%,transparent)}}
.hd{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.hd h2{margin:0;font-size:15px;font-weight:500;flex:1;min-width:0;line-height:1.3}
.hd h2 small{color:var(--secondary-text-color);font-size:13px;font-weight:400}
.go{color:var(--secondary-text-color);flex:none;display:flex}.go svg{transform:rotate(-90deg)}
.lead{font-size:16px;font-weight:500;margin:0 0 12px;line-height:1.35}
.lead b{font-weight:600}
.c-grid{color:var(--hec-grid)}.c-pv{color:color-mix(in srgb,var(--hec-pv) 72%,var(--primary-text-color))}.c-ret{color:var(--hec-ret)}.c-ok{color:var(--hec-ev)}
.ico{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;flex:none}
.ico svg{width:18px;height:18px}
.ico.pv{background:color-mix(in srgb,var(--hec-pv) 18%,transparent);color:color-mix(in srgb,var(--hec-pv) 75%,var(--primary-text-color))}
.ico.bkw{background:color-mix(in srgb,var(--hec-bkw) 16%,transparent);color:var(--hec-bkw)}
.ico.bat{background:color-mix(in srgb,var(--hec-bat) 16%,transparent);color:var(--hec-bat)}
.ico.net{background:color-mix(in srgb,var(--hec-grid) 16%,transparent);color:var(--hec-grid)}
.ico.ev{background:color-mix(in srgb,var(--hec-ev) 16%,transparent);color:var(--hec-ev)}
.ico.mute{background:var(--hec-soft);color:var(--secondary-text-color)}
.rows{display:grid;gap:2px}
.row{display:grid;grid-template-columns:32px 1fr auto;align-items:center;gap:10px;padding:5px 0}
.nm{min-width:0}.nm>div{display:flex;flex-wrap:wrap;align-items:center;gap:2px 6px}
.nm small{display:block;color:var(--secondary-text-color);font-size:12px}
.val{font-variant-numeric:tabular-nums;font-weight:500;text-align:right;white-space:nowrap}
.val small{color:var(--secondary-text-color);font-weight:400;font-size:12px}
.pill{display:inline-block;font-size:11.5px;font-weight:500;padding:1px 7px;border-radius:99px;background:var(--hec-soft);color:var(--secondary-text-color)}
.pill.in{background:color-mix(in srgb,var(--hec-grid) 16%,transparent);color:color-mix(in srgb,var(--hec-grid) 80%,var(--primary-text-color))}
.pill.out{background:color-mix(in srgb,var(--hec-ret) 14%,transparent);color:color-mix(in srgb,var(--hec-ret) 80%,var(--primary-text-color))}
.pill.on{background:color-mix(in srgb,var(--hec-bat) 16%,transparent);color:color-mix(in srgb,var(--hec-bat) 80%,var(--primary-text-color))}
.mini{height:4px;border-radius:2px;background:var(--hec-soft);margin-top:4px;width:72px;margin-left:auto;overflow:hidden}
.mini i{display:block;height:100%;border-radius:2px}
.split{display:flex;height:8px;border-radius:4px;overflow:hidden;gap:2px;margin:0 0 6px}
.legend{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--secondary-text-color);margin-bottom:10px}
.legend span{display:inline-flex;align-items:center;gap:5px}.legend i{width:8px;height:8px;border-radius:50%}
.carhd{display:flex;align-items:center;gap:10px}
.carhd .t{flex:1;min-width:0}.carhd .t div{font-weight:500;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.carhd .t small{display:flex;align-items:flex-start;gap:5px;color:var(--secondary-text-color);font-size:12.5px}
.dot{width:7px;height:7px;border-radius:50%;background:var(--hec-ev);flex:none;margin-top:5px}.dot.off{background:var(--disabled-text-color,#9e9e9e)}
.soc{display:flex;align-items:baseline;gap:6px;margin:12px 0 6px;font-variant-numeric:tabular-nums;flex-wrap:wrap}
.soc b{font-size:24px;font-weight:500}.soc b.goal{color:var(--hec-ev)}.soc small,.soc .arr{color:var(--secondary-text-color);font-size:13px}
.bar{position:relative;height:8px;border-radius:4px;background:var(--hec-soft);margin:2px 0 10px}
.bar i{position:absolute;left:0;top:0;bottom:0;border-radius:4px;background:var(--hec-ev)}
.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:var(--primary-text-color);border-radius:1px}
.status{display:flex;gap:8px;align-items:baseline;font-size:13.5px}
.status .k{font-variant-numeric:tabular-nums;font-weight:500;white-space:nowrap}.status .k.on{color:var(--hec-ev)}
.status .s{color:var(--secondary-text-color)}
.warn{display:flex;gap:6px;align-items:flex-start;font-size:13px;margin-top:8px;padding:8px 10px;border-radius:8px;background:color-mix(in srgb,var(--warning-color,#ffa600) 13%,transparent)}
.warn svg{flex:none;color:var(--warning-color,#ffa600);margin-top:1px}
.ctl{padding:0 16px 14px}
.modes{display:grid;grid-template-columns:repeat(var(--n,3),1fr);gap:4px;padding:4px;border-radius:12px;background:var(--hec-soft)}
.modes button{font:inherit;font-size:13.5px;font-weight:500;min-height:44px;border:0;border-radius:9px;background:none;color:var(--primary-text-color);cursor:pointer;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;padding:4px 2px;line-height:1.2}
.modes button small{font-weight:400;font-size:11.5px;color:var(--secondary-text-color)}
.modes button:focus-visible{outline:2px solid var(--primary-color);outline-offset:1px}
.modes button[aria-checked=true]{background:var(--card-background-color,var(--ha-card-background,#fff));color:var(--hec-ev);box-shadow:0 1px 3px rgba(0,0,0,.16)}
.modes button:disabled{cursor:not-allowed;color:var(--disabled-text-color,#9e9e9e)}.modes button[aria-disabled=true]{cursor:progress}
.modes button:disabled small{color:inherit}
.modes button[aria-busy=true]::after{content:"";width:12px;height:12px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:sp 1s linear infinite;margin-top:2px}
@keyframes sp{to{transform:rotate(1turn)}}
.hint{font-size:12.5px;color:var(--secondary-text-color);margin:8px 2px 0;display:flex;gap:6px;align-items:flex-start}
.hint svg{flex:none;margin-top:1px}
.err{font-size:12.5px;color:var(--error-color,#db4437);margin:8px 2px 0}
.err:empty{display:none}
.kpis{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
@container (min-width:460px){.kpis{grid-template-columns:repeat(4,1fr)}}
.kpi{padding:8px 10px;border-radius:10px;background:var(--hec-soft)}
.kpi small{display:flex;align-items:center;gap:5px;color:var(--secondary-text-color);font-size:12px}
.kpi small i{width:8px;height:8px;border-radius:50%;flex:none}
.kpi b{display:block;font-size:19px;font-weight:500;font-variant-numeric:tabular-nums;margin-top:2px;white-space:nowrap}
.kpi b small{display:inline;font-size:12px;font-weight:400}
.kpi .sub{font-size:11.5px;color:var(--secondary-text-color)}
.own{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin-top:10px;font-size:13px;color:var(--secondary-text-color)}
.own .mini{width:auto;flex:1 1 80px;margin:0}.own b{color:var(--primary-text-color);font-weight:500}
.tl{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:8px auto 1fr;gap:8px;align-items:baseline;font-size:13.5px}
.tl li{display:contents}
.tl li i{width:8px;height:8px;border-radius:50%;align-self:center}
.tl li time{color:var(--secondary-text-color);font-variant-numeric:tabular-nums;white-space:nowrap}
.tip{display:flex;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--divider-color);font-size:13px}
.tip svg{flex:none;color:color-mix(in srgb,var(--hec-pv) 75%,var(--primary-text-color));margin-top:1px}
.tip b{display:block;font-weight:500}
.rest{margin:0;color:var(--secondary-text-color);font-size:13.5px}
.tip.first{margin-top:0;padding-top:0;border-top:0}
.ctl.alone{padding:12px 16px}
.panels{display:grid}.panels>div{grid-area:1/1;min-width:0}.panels>.off{visibility:hidden}
.tabbar{display:flex;align-items:center;gap:4px;padding:0 4px 0 8px;border-bottom:1px solid var(--divider-color)}
.tabbar .tt{font-weight:500;font-size:15px;padding:0 8px;white-space:nowrap}
.tabs{display:flex;flex:1;min-width:0;overflow-x:auto;scrollbar-width:none}
.tabs button{font:inherit;font-size:13.5px;font-weight:500;border:0;background:none;color:var(--secondary-text-color);padding:12px 10px 10px;border-bottom:2px solid transparent;cursor:pointer;white-space:nowrap;min-height:44px}
.tabs button[aria-selected=true]{color:var(--primary-color);border-bottom-color:var(--primary-color)}
.tabs button:focus-visible{outline:2px solid var(--primary-color);outline-offset:-4px;border-radius:8px}
@media (hover:hover){.tabs button:hover{color:var(--primary-text-color)}}
.tabbar .open{display:grid;place-items:center;width:40px;height:40px;border-radius:50%;flex:none}
.tabbar .open:focus-visible{outline:2px solid var(--primary-color)}
.link.small{padding:12px 14px}
.small .lead{margin:0 0 8px}.small .lead:last-child{margin:0}
.small .split{margin-top:2px}.small .legend{margin-bottom:0}
.tile{display:flex;align-items:center;gap:12px}
.tile .ico{width:40px;height:40px;border-radius:11px}.tile .ico svg{width:22px;height:22px}
.tile .tt{flex:1;min-width:0}
.tile .lb{color:var(--secondary-text-color);font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tile .vv{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px}
.tile .big{display:block;white-space:nowrap;font-size:21px;font-weight:500;font-variant-numeric:tabular-nums;line-height:1.25}
.tile .big small{font-size:13px;font-weight:400;color:var(--secondary-text-color)}
.tile .mini{position:relative;width:100%;margin:4px 0 2px;overflow:visible}
.tile .mini i{border-radius:2px}
.tile .mini u{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:var(--primary-text-color);border-radius:1px}
@container (max-width:230px){.tile .big small.goal{display:none}}
.tile .sub{color:var(--secondary-text-color);font-size:12px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.sk{border-radius:6px;background:var(--hec-soft)}
.empty{display:flex;gap:10px;align-items:flex-start;color:var(--secondary-text-color);font-size:13.5px}
.empty b{display:block;color:var(--primary-text-color);font-weight:500;font-size:14px;margin-bottom:2px}
.empty a.l{color:var(--primary-color);font-weight:500}
.stale .val,.stale .lead{opacity:.6}
.stalebar{display:flex;gap:6px;align-items:center;font-size:12.5px;color:var(--secondary-text-color);margin:-4px 0 10px}
.aps{list-style:none;margin:0;padding:0 16px 12px;display:grid}
.aps.top{padding-top:12px}
.ap{display:grid;grid-template-columns:32px 1fr auto;column-gap:10px;row-gap:2px;align-items:center;padding:8px 0;border-top:1px solid var(--divider-color)}.ap:first-child{border-top:0;padding-top:0}
.ap .ico{grid-row:1/3;align-self:start;background:color-mix(in srgb,var(--c) 16%,transparent);color:var(--c)}.ap .ico.off{background:var(--hec-soft);color:var(--secondary-text-color)}
.ap .nm{display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;font-weight:500}
.ap .pill{background:color-mix(in srgb,var(--c) 16%,transparent);color:color-mix(in srgb,var(--c) 70%,var(--primary-text-color))}
.ap .what{grid-column:2/4;margin:0;color:var(--secondary-text-color);font-size:13px;line-height:1.4}.ap .what b{color:var(--primary-text-color);font-weight:500}
.ap .sun{color:color-mix(in srgb,var(--hec-pv) 60%,var(--primary-text-color));font-weight:500}.ap .late{display:block;color:var(--hec-warnc)}
.ap .acts{display:flex;flex-wrap:wrap;gap:6px;justify-content:flex-end}
.ap .acts button{font:inherit;font-size:13px;font-weight:500;min-height:36px;padding:0 12px;border-radius:18px;border:1px solid var(--divider-color);background:none;color:var(--primary-color);cursor:pointer;white-space:nowrap}
.ap .acts button.main{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
.ap .acts button:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
.ap .prog{grid-column:2/4;height:4px;border-radius:2px;background:var(--hec-soft);overflow:hidden;margin-top:4px}.ap .prog i{display:block;height:100%;background:var(--hec-ev)}
@container (max-width:360px){.ap .acts{grid-column:2/4;grid-row:3;justify-content:flex-start;margin-top:6px}.ap .prog{grid-row:4}}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
dialog.ask{border:0;border-radius:16px;padding:20px;max-width:min(380px,90vw);background:var(--card-background-color,#fff);color:var(--primary-text-color);box-shadow:0 10px 30px rgba(0,0,0,.3)}
dialog.ask::backdrop{background:rgba(0,0,0,.35)}
dialog.ask h3{margin:0 0 6px;font-size:17px;font-weight:500}dialog.ask p{margin:0 0 16px;color:var(--secondary-text-color);font-size:14px}
dialog.ask .row{display:flex;justify-content:flex-end;gap:8px;padding:0}
dialog.ask .btn{font:inherit;font-weight:500;border:0;border-radius:8px;padding:9px 16px;background:none;color:var(--primary-color);cursor:pointer}
dialog.ask .btn.primary{background:var(--primary-color);color:var(--text-primary-color,#fff)}
dialog.ask .btn:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
@media (prefers-reduced-motion:reduce){.modes button[aria-busy=true]::after{animation:none}}
/* A narrow card (sections, 6 columns): only what matters */
@container (max-width:300px){
  .link{padding:12px}.ctl{padding:0 12px 12px}
  .soc small{display:none}.soc b{font-size:21px}
  .split,.legend,.nm small,.kpi .sub,.modes button small,.row .ico,.row .mini,.carhd .ico{display:none}
  .row{grid-template-columns:1fr auto}
  .kpis{grid-template-columns:1fr;gap:0}.kpi{display:flex;justify-content:space-between;align-items:baseline;gap:8px;padding:4px 0;background:none;border-radius:0}
  .kpi b{font-size:15px;margin:0}.own{margin-top:6px}
  .lead{font-size:15px}
  .tabs button{padding:12px 8px 10px;font-size:13px}.tabbar{padding:0 0 0 4px}.tabbar .tt{display:none}
  .tile{gap:10px}.tile .ico{width:32px;height:32px}.tile .ico svg{width:18px;height:18px}.tile .big{font-size:19px}.tile .go{display:none}
  .tl{grid-template-columns:1fr}.tl li{display:grid;grid-template-columns:10px 1fr;gap:0 8px}.tl li time{white-space:normal}.tl li i{grid-row:1}.tl li time,.tl li span{grid-column:2}
}`;

class HomeEnergyCenterCard extends shared(HTMLElement) {
  static getStubConfig() {
    return { view: "now" };
  }

  // view: tabs with views: [...]; views alone means tabs too. controls: false and show_sources are the
  // first version's names for hide: [controls] and sources.
  static normalize(config) {
    const c = { ...(config || {}) };
    const view = c.view ?? (Array.isArray(c.views) ? "tabs" : "now");
    if (!ALL.includes(view)) throw new Error(t("card.badView", { v: view }));
    const views = view === "tabs" ? (Array.isArray(c.views) ? c.views : []).filter((v, i, a) => VIEWS.includes(v) && a.indexOf(v) === i) : [view];
    if (view === "tabs" && !views.length) views.push("now", "car");
    const hide = new Set(Array.isArray(c.hide) ? c.hide : []);
    if (c.controls === false) hide.add("controls");
    const src = Array.isArray(c.sources) ? c.sources : Array.isArray(c.show_sources) ? c.show_sources : null;
    const source = ONE.includes(c.source) ? c.source : "pv";
    return { ...c, view, views, hide, sources: src ? src.filter((x) => SOURCES.includes(x)) : null, source };
  }

  static async getConfigElement() {
    return document.createElement(`${TAG}-editor`);
  }

  constructor() {
    super();
    this._data = null;
    this._hist = null;
    this._store = null;
    this._busy = null; // the tile being switched to
    this._err = "";
    this._onStore = (s) => { this._raw = s.data; this._data = this._box(s.data); this._hist = s.hist; this._storeErr = s.error; this._settle(); this._render(); };
    this.attachShadow({ mode: "open" });
  }

  setConfig(config) {
    const hadHist = this._needsHist();
    this._config = HomeEnergyCenterCard.normalize(config);
    if (this._raw) this._data = this._box(this._raw);
    if (!(this._tab >= 0 && this._tab < this._config.views.length)) this._tab = 0;
    // Another view may need the timeline: register again.
    if (this._store && hadHist !== this._needsHist()) { this._store.remove(this._onStore); this._store.add(this._onStore, this._needsHist()); }
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const relang = setLang(hass.locale?.language || hass.language, hass.locale?.time_format);
    setCurrency(hass.config?.currency);
    setZone(this._haTz());
    if (first && this.isConnected) this._attach();
    else if (relang) this._render();
  }

  connectedCallback() {
    if (this._hass) this._attach();
  }

  disconnectedCallback() {
    this._store?.remove(this._onStore);
    this._store = null;
  }

  _attach() {
    if (this._store) return;
    this._store = storeFor(this._hass);
    this._store.add(this._onStore, this._needsHist());
    this._render();
  }

  _needsHist() {
    return !!this._config?.views.some((v) => v === "today" || v === "next");
  }

  // Whether a part of the view is shown.
  _has(part) {
    return !this._config.hide.has(part);
  }

  getCardSize() {
    if (this._config?.view === "appliances") return 1 + 2 * Math.max(1, this._apList().length);
    return { now: 4, car: 4, today: 3, next: 3, tabs: 5, status: 2, source: 1 }[this._config?.view] ?? 3;
  }

  getGridOptions() {
    const mini = this._config?.view === "status" || this._config?.view === "source";
    return mini ? { columns: 6, min_columns: 3 } : { columns: 12, min_columns: 6 };
  }

  // ---------- frame ----------

  // The view being drawn: the one of the card, or under tabs the panel at hand (else the open tab).
  _cur() {
    const c = this._config;
    return c.view === "tabs" ? this._rv ?? c.views[this._tab] ?? c.views[0] : c.view;
  }

  _href() {
    const v = this._cur();
    const to = v === "source" ? (this._config.source === "car" ? "/auto" : "") : TARGET[v];
    return this._config.navigation_path || `${PANEL}${to}`;
  }

  _title() {
    return this._config.title || t(TITLE[this._cur()]);
  }

  // The title row; none under tabs (the tab says it), when hidden, or on a small view without a title of its own.
  _head(extra = "") {
    const c = this._config;
    if (c.view === "tabs" || !this._has("header") || ((c.view === "status" || c.view === "source") && !c.title)) return "";
    return `<div class="hd"><h2>${esc(this._title())}${extra}</h2><span class="go">${uiIcon("chev", 18)}</span></div>`;
  }

  _render() {
    if (!this._config || !this.shadowRoot) return;
    const v = this._config.view, d = this._data;
    let body;
    if (!this._hass || (!d && !this._storeErr)) body = this._skeleton();
    else if (!d) body = this._empty("info", t("card.error"), esc(this._storeErr));
    else if (d.loaded === false) body = this._empty("house", t("card.starting"), esc(t("card.startingSub")));
    else if (d.configured === false) body = this._empty("info", t("card.notSetUp"), `<a class="l" href="/config/integrations/integration/home_energy_center">${esc(t("card.toIntegrations"))}</a>`);
    else if (v === "tabs") body = this._config.views.map((x) => { this._rv = x; try { return this._view(x); } finally { this._rv = null; } });
    else body = this._view(this._cur());
    if (v === "tabs") body = this._tabs(body);
    // Keep the focus on a mode button or a tab across the re-render a live message brings. The ha-card
    // stays: a new one has not shown its content yet, and what is not shown cannot take the focus.
    const ds = this.shadowRoot.activeElement?.dataset || {};
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${STYLE}${AP_STYLE}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
    }
    this._card.innerHTML = body;
    if (ds.mode) this.shadowRoot.querySelector(`[data-mode="${ds.mode}"]`)?.focus();
    else if (ds.tab) this.shadowRoot.querySelector(`[data-tab="${ds.tab}"]`)?.focus();
    else if (ds.ap) (this.shadowRoot.querySelector(`[data-ap="${ds.ap}"][data-id="${CSS.escape(ds.id)}"]`) || this.shadowRoot.querySelector(`[data-ap][data-id="${CSS.escape(ds.id)}"]`))?.focus();
    this._wire();
  }

  // wallbox: a further wallbox's car instead of the first one's; unknown, the first one stays.
  _box(d) {
    const id = this._config?.wallbox, e = id && d?.evs?.find((x) => x.box === id);
    return e ? { ...d, ev: e } : d;
  }

  _wire() {
    const root = this.shadowRoot;
    root.querySelectorAll("a[data-nav]").forEach((a) => a.addEventListener("click", (e) => {
      // New tab, new window or a download stay the browser's.
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const href = a.getAttribute("href");
      if (!href.startsWith("/")) return;
      e.preventDefault();
      // To the car page: the panel shows the car this card shows.
      if (this._raw?.evs && /\/auto$/.test(href)) {
        const box = this._data?.ev?.box;
        try { if (box) localStorage.setItem(WB_KEY, box); else localStorage.removeItem(WB_KEY); } catch { /* no storage: the panel's last choice */ }
      }
      history.pushState(null, "", href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }));
    root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => this._pick(b.dataset.mode)));
    root.querySelectorAll("[data-ap]").forEach((b) => b.addEventListener("click", () => { this._err = ""; this._apAct(b.dataset.ap, b.dataset.id); }));
    const tabs = [...root.querySelectorAll("[data-tab]")];
    tabs.forEach((b) => {
      b.addEventListener("click", () => this._open(+b.dataset.tab));
      // Arrow keys, Home and End move between the tabs and open them, as tabs do.
      b.addEventListener("keydown", (e) => {
        const n = tabs.length, i = +b.dataset.tab;
        const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
        if (to == null) return;
        e.preventDefault();
        this._open(to);
        root.querySelector(`[data-tab="${to}"]`)?.focus();
      });
    });
  }

  _open(i) {
    if (i === this._tab) return;
    this._tab = i;
    this._render();
  }

  _view(v) {
    if (v === "car") return this._car();
    if (v === "today") return this._today();
    if (v === "next") return this._next();
    if (v === "appliances") return this._appliances();
    if (v === "status") return this._status();
    if (v === "source") return this._source();
    return this._now();
  }

  // Several views in one card: a row of tabs, the open view below; the arrow opens it in the panel.
  // Every tab's view is drawn, all in the same grid cell with only the open one visible: the card
  // keeps the height of the tallest, so switching does not move the cards below.
  _tabs(inner) {
    const c = this._config;
    const tabs = c.views.map((v, i) => `<button type="button" role="tab" id="hect${i}" data-tab="${i}" aria-selected="${i === this._tab}" aria-controls="hecp${Array.isArray(inner) ? i : ""}" tabindex="${i === this._tab ? 0 : -1}">${esc(t(`card.tab.${v}`))}</button>`).join("");
    const panels = Array.isArray(inner)
      ? `<div class="panels">${inner.map((h, i) => `<div role="tabpanel" id="hecp${i}" aria-labelledby="hect${i}"${i === this._tab ? "" : ' class="off" inert'}>${h}</div>`).join("")}</div>`
      : `<div role="tabpanel" id="hecp" aria-labelledby="hect${this._tab}">${inner}</div>`;
    const title = c.title ? `<span class="tt">${esc(c.title)}</span>` : "";
    return `<div class="tabbar">${title}<div class="tabs" role="tablist" aria-label="${esc(c.title || t("card.views"))}">${tabs}</div>`
      + `<a class="go open" href="${esc(this._href())}" data-nav aria-label="${esc(t("card.openPanel", { v: t(TITLE[this._cur()]) }))}">${uiIcon("chev", 18)}</a></div>`
      + panels;
  }

  _link(inner, cls = "", style = "") {
    return `<a class="link ${cls}" href="${esc(this._href())}" data-nav${style ? ` style="${style}"` : ""}>${inner}</a>`;
  }

  _skeleton() {
    const bar = (h, w = "100%", mb = 8) => `<div class="sk" style="height:${h}px;width:${w};margin-bottom:${mb}px"></div>`;
    return `<div class="link" aria-busy="true"><span class="sr">${esc(t("card.loading"))}</span>${bar(16, "40%", 14)}${bar(20, "85%", 14)}${bar(32)}${bar(32)}${bar(32, "100%", 0)}</div>`;
  }

  _empty(ic, title, sub) {
    const i = ic === "house" ? tileIcon("house") : uiIcon(ic, 18);
    return `<div class="link empty"><span class="ico mute">${i}</span><div><b>${esc(title)}</b>${sub}</div></div>`;
  }

  // The figure of a headline sits between \u0001 and \u0002; it gets the colour of its flow.
  _lead(h) {
    const cls = { grid: "c-grid", pv: "c-pv", ret: "c-ret", ok: "c-ok" }[h.c] || "";
    return esc(h.text).replace("\u0001", `<b class="${cls}">`).replace("\u0002", "</b>");
  }

  _w(w) {
    const [n, u] = this._fmt(w).split(" ");
    return `${esc(n)}${u ? `<small> ${esc(u)}</small>` : ""}`;
  }

  // ---------- now ----------

  // The sources of "Energy now", each as { k, ic, c, label, sub, pill, pc, w (or soc) }.
  _items(all = false) {
    const d = this._data, s = d.snapshot || {}, src = d.sources || {};
    const out = [];
    const kwh = (x) => x.toLocaleString(this._lang, { maximumFractionDigits: 1 });
    (src.pv || []).forEach((p) => {
      // The balcony modules stand with their storage, as in the panel.
      if (p.own && src.balcony) return;
      const label = p.balcony && !p.named ? t("n.bal") : p.name, w = p.w ?? 0;
      out.push({ k: "pv", ic: ICONS[p.sym] ? p.sym : guessPv(p.name, p.id), c: "pv", label, sub: p.peak_kw ? t("st.peak", { v: this._fmt(p.peak_kw * 1000) }) : "", pill: t(w > 0 ? "pill.on" : "pill.idle"), pc: w > 0 ? "on" : "", w: p.w, peak: p.peak_kw });
    });
    const net = (a, b) => (a - b < 0.5 ? 0 : a - b);
    const storage = (k, key, bat, label, charge, discharge) => {
      const st = charge > 0 ? "charging" : discharge > 0 ? "discharging" : "rest";
      const sub = bat.soc != null && bat.capacity_kwh ? t("st.batOf", { a: kwh(bat.soc / 100 * bat.capacity_kwh), b: kwh(bat.capacity_kwh) }) : "";
      const w = charge > 0 ? charge : discharge;
      out.push({ k: key, ic: key === "bank" ? "balcony" : "bat", c: k, label, sub: [w > 0 ? this._fmt(w) : "", sub].filter(Boolean).join(" · "), pill: t(`pill.${st}`), pc: st === "rest" ? "" : "on", soc: bat.soc, flow: w, sub2: sub });
    };
    const bc = s.bank_charge ?? 0, bd = s.bank_discharge ?? 0;
    if (src.balcony) storage("bkw", "bank", src.balcony, src.balcony.named ? src.balcony.name : t("n.bal"), bc, bd);
    if (src.battery) storage("bat", "battery", src.battery, t("n.bat"), net(s.battery_charge ?? 0, bc), net(s.battery_discharge ?? 0, bd));
    const na = s.estimated || s.grid_import == null, exp = s.grid_export > 0;
    const price = exp ? d.feed_in : d.price;
    const sub = na ? t("st.meterOff") : price != null ? `${(Math.round(price * 1000) / 10).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct/kWh` : "";
    out.push({ k: "grid", ic: "grid", c: "net", label: t("n.grid"), sub, pill: t(na ? "offline" : exp ? "pill.export" : s.grid_import > 0 ? "pill.import" : "pill.none"), pc: exp ? "out" : s.grid_import > 0 ? "in" : "", w: na ? null : exp ? s.grid_export : s.grid_import ?? 0 });
    // Only the chosen sources, in the chosen order.
    const want = all ? null : this._config.sources;
    return want ? out.filter((x) => want.includes(x.k)).sort((a, b) => want.indexOf(a.k) - want.indexOf(b.k)) : out;
  }

  _stale() {
    const d = this._data, s = d.snapshot || {};
    return (d.stale || []).length > 0 || s.estimated || s.grid_import == null;
  }

  // Where the house's power comes from now, as a bar with its legend.
  _split() {
    const s = this._data.snapshot || {}, mix = s.mix;
    const parts = mix && !s.estimated && s.house > 0
      ? [["pv", "n.sun", mix.sun], ["bat", "n.bat", mix.battery], ["grid", "n.grid", mix.grid]].filter((x) => x[2] > 0.005) : [];
    return parts.length
      ? `<div class="split" role="img" aria-label="${esc(parts.map(([, k, v]) => `${t(k)} ${this._fmt(v * s.house)}`).join(", "))}">${parts.map(([c, , v]) => `<i style="flex:${v};background:var(--hec-${c})"></i>`).join("")}</div>`
        + `<div class="legend" aria-hidden="true">${parts.map(([c, k, v]) => `<span><i style="background:var(--hec-${c})"></i>${esc(t(k))} ${esc(this._fmt(v * s.house))}</span>`).join("")}<span>${esc(t("n.house"))} ${esc(this._fmt(s.house))}</span></div>` : "";
  }

  _staleBar() {
    return this._stale() ? `<div class="stalebar">${uiIcon("warn", 14)}${esc(t("card.stale"))}</div>` : "";
  }

  _now() {
    const s = this._data.snapshot || {};
    const lead = this._has("lead") ? `<p class="lead">${this._lead(this._headline(s))}</p>` : "";
    const split = this._has("split") ? this._split() : "";
    const rows = this._has("sources") ? `<div class="rows">${this._items().map((x) => this._row(x)).join("")}</div>` : "";
    const body = lead + split + rows || `<p class="rest">${esc(t("card.nothing"))}</p>`;
    return this._link(this._head() + this._staleBar() + body, this._stale() ? "stale" : "");
  }

  _soc(x) {
    return `${Math.round(x.soc)} %<div class="mini" role="img" aria-label="${Math.round(x.soc)} %"><i style="width:${Math.max(0, Math.min(100, x.soc))}%;background:var(--hec-${x.c})"></i></div>`;
  }

  _row(x) {
    const val = x.soc !== undefined ? (x.soc != null ? this._soc(x) : "–") : x.w == null ? "–" : this._w(x.w);
    return `<div class="row"><span class="ico ${x.c}">${tileIcon(x.ic)}</span><div class="nm"><div>${esc(x.label)}${x.pill ? `<span class="pill ${x.pc}">${esc(x.pill)}</span>` : ""}</div>${x.sub ? `<small>${esc(x.sub)}</small>` : ""}</div><div class="val">${val}</div></div>`;
  }

  // ---------- small views ----------

  // The sentence about now, with the bar if wanted.
  _status() {
    const s = this._data.snapshot || {};
    return this._link(this._head() + this._staleBar() + `<p class="lead">${this._lead(this._headline(s))}</p>` + (this._has("split") ? this._split() : ""), `small${this._stale() ? " stale" : ""}`);
  }

  // One value as a tile: a source of "Energy now" or the car's charge.
  _source() {
    const k = this._config.source;
    let x;
    if (k === "car") x = this._carItem();
    else if (k === "pv") {
      // Several arrays make one tile with their sum.
      const pv = this._items(true).filter((i) => i.k === "pv");
      const w = pv.some((i) => i.w != null) ? pv.reduce((a, i) => a + (i.w ?? 0), 0) : null;
      x = pv.length === 1 ? pv[0] : pv.length ? { k, ic: "sun", c: "pv", label: t("n.sun"), sub: pv.map((i) => i.label).join(", "), pill: t(w > 0 ? "pill.on" : "pill.idle"), pc: w > 0 ? "on" : "", w } : null;
    } else x = this._items(true).find((i) => i.k === k);
    if (!x) return this._empty("info", t("card.noSource", { s: t(`card.src.${k}`) }), "");
    const label = this._config.title || x.label;
    let big, sub = x.sub, bar = "";
    if (x.soc !== undefined) {
      big = x.soc != null ? `${Math.round(x.soc)} %${x.goal != null ? `<small class="goal"> → ${Math.round(x.goal)} %</small>` : ""}` : "–";
      sub = x.flow > 0 ? [this._fmt(x.flow), x.sub2].filter(Boolean).join(" · ") : x.sub2;
      if (x.soc != null) bar = `<div class="mini" aria-hidden="true"><i style="width:${Math.max(0, Math.min(100, x.soc))}%;background:var(--hec-${x.c})"></i>${x.goal != null ? `<u style="left:${Math.min(100, x.goal)}%"></u>` : ""}</div>`;
    } else big = x.w == null ? "–" : this._w(x.w);
    return this._link(`<div class="tile"><span class="ico ${x.c}">${tileIcon(x.ic)}</span><div class="tt"><div class="lb">${esc(label)}</div><div class="vv"><b class="big">${big}</b>${x.pill ? `<span class="pill ${x.pc}">${esc(x.pill)}</span>` : ""}</div>${bar}${sub ? `<small class="sub">${esc(sub)}</small>` : ""}</div><span class="go">${uiIcon("chev", 18)}</span></div>`, `small${k !== "car" && this._stale() ? " stale" : ""}`);
  }

  // The car as a tile: charge, goal and what it does.
  _carItem() {
    const ev = this._data.ev;
    if (!ev) return null;
    const m = carSummary(this)?.m;
    const soc = m?.soc ?? ev.soc, goal = m?.goal ?? ev.target;
    const plugged = ev.connected === true, charging = ev.w > 100;
    const state = charging ? `${t("card.charging")} ${this._fmt(ev.w)}` : t(plugged ? "card.plugged" : ev.connected === false ? "card.unplugged" : "card.unknown");
    const sub = [state, m?.nx ? t("x.dep", { at: this._schedWhen(m.nx.at) }) : ""].filter(Boolean).join(" · ");
    return { k: "car", ic: "car", c: "ev", label: this._carName(ev), soc: soc ?? null, goal, sub2: sub, flow: 0, pill: "", pc: "" };
  }

  // ---------- car ----------

  // A further wallbox's car also by its wallbox's name: "Auto · Garage".
  _carName(ev) {
    const car = ev.name || t("n.car");
    return ev.box_name ? `${car} · ${ev.box_name}` : car;
  }

  _car() {
    const ev = this._data.ev;
    if (!ev) return this._empty("car", t("card.noCar"), esc(t("card.noCarSub")));
    const sum = carSummary(this), sc = ev.schedule;
    const m = sum?.m, p = ev.plan || {};
    const soc = m?.soc ?? ev.soc, goal = m?.goal ?? ev.target;
    const plugged = ev.connected === true, charging = ev.w > 100;
    const line = [t(charging ? "card.charging" : plugged ? "card.plugged" : ev.connected === false ? "card.unplugged" : "card.unknown"), m?.nx ? t("x.dep", { at: this._schedWhen(m.nx.at) }) : ""].filter(Boolean).join(" · ");
    const km = (x) => (x != null ? `<small>${esc(Math.round(x).toLocaleString(this._lang))} km</small>` : "");
    const socRow = soc != null
      ? `<div class="soc"><b>${Math.round(soc)} %</b>${km(p.km_now)}${goal != null ? `<span class="arr" aria-hidden="true">→</span><span class="sr">${esc(t("card.goal"))}</span><b class="goal">${Math.round(goal)} %</b>${km(p.km_target)}` : ""}</div>`
        + `<div class="bar" role="img" aria-label="${esc(t("card.socAria", { p: Math.round(soc), g: goal != null ? Math.round(goal) : "–" }))}"><i style="width:${Math.max(0, Math.min(100, soc))}%"></i>${goal != null ? `<u style="left:${Math.min(100, goal)}%"></u>` : ""}</div>` : "";
    const what = sum?.hand != null ? t("x.handNow", { m: sum.hand }) : sum?.head || sum?.st?.head || "";
    const status = `<div class="status"><span class="k${charging ? " on" : ""}">${esc(`${((ev.w || 0) / 1000).toLocaleString(this._lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kW`)}</span><span class="s">${esc(what)}</span></div>`;
    const note = sum?.note ? `<div class="warn" role="status">${uiIcon("warn", 15)}<span>${esc(sum.note)}</span></div>` : "";
    // Under tabs the car's name and state stay (they are content), the arrow sits in the tab row.
    const go = this._config.view === "tabs" ? "" : `<span class="go">${uiIcon("chev", 18)}</span>`;
    const head = this._has("header") ? `<div class="carhd"><span class="ico ev">${tileIcon("car")}</span><div class="t"><div>${esc((this._config.view !== "tabs" && this._config.title) || this._carName(ev))}</div><small><span class="dot${plugged ? "" : " off"}"></span>${esc(line)}</small></div>${go}</div>` : "";
    const ctl = this._has("controls") && sc && sum;
    const body = head + (this._has("soc") ? socRow : "") + (this._has("plan") ? status + note : "");
    // Only the buttons left: they need no link above them.
    if (!body) return ctl ? this._modes(sum, "ctl alone") : this._link(`<p class="rest">${esc(t("card.nothing"))}</p>`);
    return this._link(body, "", ctl ? "padding-bottom:10px" : "") + (ctl ? this._modes(sum) : "");
  }

  _modes(sum, cls = "ctl") {
    const admin = !!this._hass?.user?.is_admin;
    // Without the automation possible (no departure set up, no own control) there is nothing to pick.
    const can = sum.m.canOff;
    // While a switch is under way the buttons only say so (aria-disabled): disabled would drop the focus.
    const dis = !admin || !can, wait = this._busy != null;
    const btns = sum.tiles.map((x) => {
      const busy = this._busy === x.k;
      return `<button type="button" role="radio" data-mode="${esc(x.k)}" aria-checked="${x.on}"${busy ? ' aria-busy="true"' : ""}${dis ? " disabled" : wait ? ' aria-disabled="true"' : ""}>${esc(t(`x.st.${x.k}`))}${x.cost && !busy ? `<small>${esc(x.cost)}</small>` : ""}</button>`;
    }).join("");
    const hint = !admin ? `<p class="hint" id="hecna">${uiIcon("lock", 14)}${esc(t("card.adminOnly"))}</p>`
      : !can ? `<p class="hint">${uiIcon("info", 14)}${esc(t("auto.need"))}</p>` : "";
    return `<div class="${cls}"><div class="modes" role="radiogroup" aria-label="${esc(t("card.modes"))}" style="--n:${sum.tiles.length}"${!admin ? ' aria-describedby="hecna"' : ""}>${btns}</div>${hint}<p class="err" role="status">${esc(this._err)}</p></div>`;
  }

  async _pick(k) {
    const sc = this._data?.ev?.schedule;
    if (!sc || this._busy) return;
    const cur = sc.settings?.choice || "smart";
    // Paused after a change by hand, the same tile takes over again. Smart keeps "this once".
    const same = k === cur || (k === "smart" && cur === "single");
    if (sc.auto && !sc.paused && same) return;
    if (!sc.auto && !(await ask(this.shadowRoot, t("sched.autoQ"), t("x.autoText"), { ok: t("apply"), cancel: t("cancel") }))) {
      this.shadowRoot.querySelector(`[data-mode="${k}"]`)?.focus();
      return;
    }
    this._busy = k;
    this._err = "";
    this._render();
    try {
      const box = this._data?.ev?.box;
      await this._hass.callWS({ type: "home_energy_center/ev_schedule", auto: true, choice: k === "smart" && cur === "single" ? "single" : k, ...(box ? { box } : {}) });
      // The new state comes with the next live message; until then the button stays busy.
      clearTimeout(this._busyTimer);
      this._busyTimer = setTimeout(() => { this._busy = null; this._render(); }, 15000);
    } catch (err) {
      this._busy = null;
      this._err = t("card.notSwitched", { e: err?.message || err });
    }
    this._render();
    this.shadowRoot.querySelector(`[data-mode="${k}"]`)?.focus();
  }

  // A live message showing the picked tile ends the wait.
  _settle() {
    if (this._busy == null) return;
    const sc = this._data?.ev?.schedule, ch = sc?.settings?.choice;
    if (sc?.auto && !sc.paused && (ch === this._busy || (this._busy === "smart" && ch === "single"))) { this._busy = null; clearTimeout(this._busyTimer); }
  }

  // ---------- today ----------

  _today() {
    const h = this._hist, tot = h?.totals?.today;
    if (!h) return this._link(this._head() + `<p class="rest">${esc(t("card.loadingTl"))}</p>`);
    if (!tot) return this._link(this._head() + `<p class="rest">${esc(t("today.none"))}</p>`);
    let last = null;
    for (const e of h.hours) if (e.kind === "past" && this._dayKey(e.day) === "today" && e.snapshot) last = e.hour;
    const fc = h.forecast?.today_pv_kwh;
    const k = (c, label, v, sub) => `<div class="kpi"><small><i style="background:var(--hec-${c})"></i>${esc(label)}</small><b>${esc(this._kwh(v ?? 0).replace(" kWh", ""))} <small>kWh</small></b><div class="sub">${esc(sub || "\u00a0")}</div></div>`;
    const kpis = k("pv", t("n.sun"), tot.pv_kwh, fc != null && fc > tot.pv_kwh ? t("card.fcOf", { x: this._kwh(fc) }) : "")
      + k("grid", t("n.gridIn"), tot.grid_import_kwh, tot.cost_eur != null ? this._money(tot.cost_eur) : "")
      + k("mute", t("today.use"), tot.house_kwh, "")
      + k("ret", t("n.feedIn"), tot.grid_export_kwh || 0, tot.feed_in_eur ? this._money(tot.feed_in_eur) : "");
    const own = tot.self_sufficiency;
    const ownRow = own != null ? `<div class="own"><span>${esc(t("kpi.ownToday"))}</span><div class="mini" aria-hidden="true"><i style="width:${Math.round(own * 100)}%;background:var(--hec-pv)"></i></div><b>${Math.round(own * 100)} %</b></div>` : "";
    const upTo = last != null ? ` <small>· ${esc(t("today.upTo", { h: t("hour", { h: last + 1 }) }))}</small>` : "";
    const body = (this._has("kpis") ? `<div class="kpis">${kpis}</div>` : "") + (this._has("own") ? ownRow : "");
    return this._link(this._head(upTo) + (body || `<p class="rest">${esc(t("card.nothing"))}</p>`));
  }

  // ---------- appliances with a start window ----------

  // The appliances to show: all, or those named in appliances: [...] in that order.
  _apList() {
    const all = this._data?.appliances || [], only = this._config?.appliances;
    return Array.isArray(only) && only.length ? only.map((id) => all.find((x) => x.id === id)).filter(Boolean) : all;
  }

  _apFail(err) {
    this._err = t("car.failed", { e: err?.message || err });
    this._render();
  }

  // One row per appliance: its state, one sentence and its buttons; the title row opens the panel.
  // The buttons sit outside the link: whoever loads the machine presses "Get ready" here.
  _appliances() {
    const list = this._apList();
    const head = this._has("header") ? this._head() : "";
    if (!list.length) return this._link(head + `<p class="rest">${esc(t("card.noAppliances"))}</p>`);
    const ctl = this._has("buttons");
    const rows = list.map((x) => {
      const r = this._apRow(x), c = `var(--hec-${AP_COLOR[x.state] || "mute"})`;
      const acts = ctl ? r.acts.map(([act, k, main]) => `<button type="button" data-ap="${act}" data-id="${esc(x.id)}"${main ? ' class="main"' : ""}${act === "ap-ready" ? ' aria-haspopup="dialog"' : ""} aria-label="${esc(`${t(k)}: ${x.name}`)}">${esc(t(k))}</button>`).join("") : "";
      return `<li class="ap" style="--c:${c}"><span class="ico${x.state === "off" ? " off" : ""}">${tileIcon(guessIcon(x.icon, x.name))}</span>`
        + `<div class="nm">${esc(x.name)}${x.state !== "off" ? `<span class="pill">${esc(t(`ap.st.${x.state}`))}</span>` : ""}</div>`
        + `<div class="acts">${acts}</div><p class="what">${r.what}</p>`
        + (r.run != null ? `<div class="prog" role="progressbar" aria-label="${esc(x.name)}" aria-valuenow="${Math.round(r.run * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${r.run * 100}%"></i></div>` : "")
        + "</li>";
    }).join("");
    return (head ? this._link(head, "", "padding-bottom:4px") : "") + `<ul class="aps${head ? "" : " top"}">${rows}</ul>` + (this._err ? `<p class="err" role="status" style="margin:0 16px 12px">${esc(this._err)}</p>` : "");
  }

  // ---------- next ----------

  _next() {
    if (!this._hist) return this._link(this._head() + `<p class="rest">${esc(t("card.loadingTl"))}</p>`);
    const evs = this._nextEvents().slice(0, 3), tips = this._nextTips(evs).map(tipText);
    const list = evs.length
      ? `<ol class="tl">${evs.map((x) => `<li><i style="background:var(--hec-${EVC[x.c] || "mute"})" aria-hidden="true"></i><time>${esc(x.at)}</time><span>${esc(x.text)}</span></li>`).join("")}</ol>`
      : `<p class="rest">${esc(t("next.none"))}</p>`;
    const ev = this._has("events"), tp = this._has("tip");
    const tip = tp && tips.length ? `<div class="tip${ev ? "" : " first"}">${uiIcon("tip", 16)}<div><b>${esc(tips[0].title)}</b> ${esc(tips[0].text)}</div></div>` : "";
    const body = (ev ? list : "") + tip;
    return this._link(this._head() + (body || `<p class="rest">${esc(t(tp && !ev ? "card.noTip" : "card.nothing"))}</p>`));
  }
}

// ---------- editor ----------

class HomeEnergyCenterCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { view: "now", ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    setLang(hass.locale?.language || hass.language, hass.locale?.time_format);
    this._render();
  }

  // The parts the views on the card have; under tabs the title row is the tab row.
  _parts(n) {
    const ps = n.views.concat(n.view === "tabs" ? [] : [n.view]).flatMap((v) => PARTS[v] || []);
    return [...new Set(ps)].filter((x) => !(n.view === "tabs" && x === "header") && !((n.view === "status" || n.view === "source") && x === "header"));
  }

  _schema(n) {
    const opt = (vals, key) => vals.map((v) => ({ value: v, label: t(`${key}${v}`) }));
    const parts = this._parts(n);
    return [
      { name: "view", required: true, selector: { select: { mode: "dropdown", options: opt(ALL, "card.ed.v.") } } },
      ...(n.view === "tabs" ? [{ name: "views", selector: { select: { multiple: true, reorder: true, options: VIEWS.map((v) => ({ value: v, label: t(TITLE[v]) })) } } }] : []),
      ...(n.view === "source" ? [{ name: "source", required: true, selector: { select: { mode: "dropdown", options: opt(ONE, "card.src.") } } }] : []),
      ...(n.views.includes("appliances") ? [{ name: "appliances", selector: { entity: { multiple: true, domain: "sensor" } } }] : []),
      // Several wallboxes: whose car the card shows.
      ...(this._boxes?.length && (n.views.includes("car") || n.views.includes("now") || n.source === "car")
        ? [{ name: "wallbox", selector: { select: { mode: "dropdown", options: [{ value: "", label: t("card.ed.wbFirst") }, ...this._boxes.map((b) => ({ value: b.id, label: b.name || b.id }))] } } }] : []),
      { name: "title", selector: { text: {} } },
      ...(parts.length ? [{ name: "show", selector: { select: { multiple: true, mode: "list", options: opt(parts, "card.p.") } } }] : []),
      ...(n.views.includes("now") ? [{ name: "sources", selector: { select: { multiple: true, reorder: true, options: opt(SOURCES, "card.src.") } } }] : []),
      { name: "navigation_path", selector: { text: {} } },
    ];
  }

  // The further wallboxes, read once from the settings (administrators only, as the editor is).
  async _loadBoxes() {
    if (this._boxesAsked || !this._hass) return;
    this._boxesAsked = true;
    try {
      this._boxes = (await this._hass.callWS({ type: "home_energy_center/config" })).config?.wallboxes || [];
    } catch { this._boxes = []; }
    if (this._boxes.length) this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    this._loadBoxes();
    let n;
    try { n = HomeEnergyCenterCard.normalize(this._config); } catch { n = HomeEnergyCenterCard.normalize({}); }
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t(`card.ed.${s.name}`);
      this._form.computeHelper = (s) => ({
        show: t(this._shown?.includes("controls") ? "card.ed.showHelpCar" : "card.ed.showHelp"),
        sources: t("card.ed.sourcesHelp"),
        views: t("card.ed.viewsHelp"),
        appliances: t("card.ed.appliancesHelp"),
        wallbox: t("card.ed.wbHelp"),
        navigation_path: t("card.ed.pathHelp", { p: `${PANEL}${this._config.view === "source" ? (this._config.source === "car" ? "/auto" : "") : TARGET[this._config.view] ?? ""}` }),
      })[s.name];
      this._form.addEventListener("value-changed", (e) => this._changed(e.detail.value));
      this.append(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = this._schema(n);
    const parts = this._parts(n);
    this._shown = parts;
    this._form.data = {
      view: n.view, title: this._config.title, navigation_path: this._config.navigation_path,
      ...(n.view === "tabs" ? { views: n.views } : {}),
      ...(n.view === "source" ? { source: n.source } : {}),
      appliances: this._config.appliances || [],
      wallbox: this._config.wallbox || "",
      show: parts.filter((x) => !n.hide.has(x)),
      sources: n.sources || SOURCES,
    };
  }

  // Back from the form: only what differs from the defaults goes into the card's YAML.
  _changed(v) {
    // Keys of other editors (layout, visibility) stay; this one's are written anew.
    const c = { type: this._config.type, ...this._config, view: v.view };
    if (!c.type) delete c.type;
    for (const k of ["title", "views", "source", "appliances", "wallbox", "hide", "sources", "show_sources", "controls", "navigation_path"]) delete c[k];
    if (v.title) c.title = v.title;
    // The tabs and the sources keep the order they were dragged into.
    if (v.view === "tabs") c.views = (v.views || []).filter((x, i, a) => VIEWS.includes(x) && a.indexOf(x) === i);
    if (v.view === "tabs" && !c.views.length) c.views = ["now", "car"];
    if (v.view === "source") c.source = v.source || "pv";
    const n = HomeEnergyCenterCard.normalize(c);
    // A part that was not in the list before (another view was picked) starts shown.
    const hide = this._parts(n).filter((x) => this._shown?.includes(x) && !(v.show || []).includes(x));
    if (hide.length) c.hide = hide;
    const src = (Array.isArray(v.sources) ? v.sources : SOURCES).filter((x, i, a) => SOURCES.includes(x) && a.indexOf(x) === i);
    if (n.views.includes("now") && src.join() !== SOURCES.join()) c.sources = src;
    if (v.navigation_path) c.navigation_path = v.navigation_path;
    if (n.views.includes("appliances") && v.appliances?.length) c.appliances = v.appliances;
    if (v.wallbox) c.wallbox = v.wallbox;
    this._config = c;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: c }, bubbles: true, composed: true }));
  }
}

if (!customElements.get(TAG)) customElements.define(TAG, HomeEnergyCenterCard);
if (!customElements.get(`${TAG}-editor`)) customElements.define(`${TAG}-editor`, HomeEnergyCenterCardEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === TAG)) {
  window.customCards.push({ type: TAG, name: "Home Energy Center", description: t("card.desc"), preview: true, documentationURL: "https://github.com/bertel2020/HA-Home-Energy-Center" });
}
