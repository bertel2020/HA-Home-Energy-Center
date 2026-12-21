// Home Energy Center dashboard card: type custom:home-energy-center-card.
// One card, four views (now, car, today, next). It shows what the sidebar panel shows and links
// there; on the car view an admin can pick how to charge (off, smart, now), like the tiles there.
// Loaded on every dashboard by the integration (frontend.add_extra_js_url), with the panel's
// cache-busting query, so the shared modules below are the panel's own.

const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, ask }, { t, setLang, setCurrency, setZone, tipText }, { icon: tileIcon, guessPv, ICONS }, { shared }, { carSummary }, { storeFor }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("shared.js"), mod("carplan.js"), mod("card-store.js")]);

const TAG = "home-energy-center-card";
const VIEWS = ["now", "car", "today", "next"];
const PANEL = "/home-energy-center";
const TARGET = { now: "", car: "/auto", today: "/bilanz", next: "/planen" };
const TITLE = { now: "card.v.now", car: "card.v.car", today: "today.title", next: "next.title" };
// The colours of "Next up" in the panel, by the names it gives them.
const EVC = { pv: "pv", bat: "bat", "bat-in": "bat", bkw: "bkw", grid: "grid", ev: "ev", ok: "ev", mute: "mute" };

const STYLE = `
:host{display:block;
  --hec-pv:var(--ec-solar-color,#f2b705);--hec-bkw:var(--ec-balcony-color,#f57c00);--hec-bat:var(--ec-battery-color,#1fa89a);
  --hec-grid:var(--energy-grid-consumption-color,#488fc2);--hec-ret:var(--ec-return-color,#c2417a);--hec-ev:var(--ec-ev-color,#43a047);
  --hec-mute:var(--secondary-text-color);--hec-soft:var(--secondary-background-color,rgba(127,127,127,.12))}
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
.sk{border-radius:6px;background:var(--hec-soft)}
.empty{display:flex;gap:10px;align-items:flex-start;color:var(--secondary-text-color);font-size:13.5px}
.empty b{display:block;color:var(--primary-text-color);font-weight:500;font-size:14px;margin-bottom:2px}
.empty a.l{color:var(--primary-color);font-weight:500}
.stale .val,.stale .lead{opacity:.6}
.stalebar{display:flex;gap:6px;align-items:center;font-size:12.5px;color:var(--secondary-text-color);margin:-4px 0 10px}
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
  .tl{grid-template-columns:1fr}.tl li{display:grid;grid-template-columns:10px 1fr;gap:0 8px}.tl li time{white-space:normal}.tl li i{grid-row:1}.tl li time,.tl li span{grid-column:2}
}`;

class HomeEnergyCenterCard extends shared(HTMLElement) {
  static getStubConfig() {
    return { view: "now" };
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
    this._onStore = (s) => { this._data = s.data; this._hist = s.hist; this._storeErr = s.error; this._settle(); this._render(); };
    this.attachShadow({ mode: "open" });
  }

  setConfig(config) {
    const view = config?.view ?? "now";
    if (!VIEWS.includes(view)) throw new Error(t("card.badView", { v: view }));
    const was = this._config?.view;
    this._config = { controls: true, ...config, view };
    // Another view may need the timeline: register again.
    if (this._store && was !== view) { this._store.remove(this._onStore); this._store.add(this._onStore, this._needsHist()); }
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const relang = setLang(hass.locale?.language || hass.language);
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
    return this._config?.view === "today" || this._config?.view === "next";
  }

  getCardSize() {
    return { now: 4, car: 4, today: 3, next: 3 }[this._config?.view] ?? 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  // ---------- frame ----------

  _href() {
    return this._config.navigation_path || `${PANEL}${TARGET[this._config.view]}`;
  }

  _title() {
    return this._config.title || t(TITLE[this._config.view]);
  }

  _head(extra = "") {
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
    else if (v === "car") body = this._car();
    else if (v === "today") body = this._today();
    else if (v === "next") body = this._next();
    else body = this._now();
    // Keep the focus on a mode button across the re-render a live message brings. The ha-card stays:
    // a new one has not shown its content yet, and what is not shown cannot take the focus.
    const f = this.shadowRoot.activeElement?.dataset?.mode;
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
    }
    this._card.innerHTML = body;
    if (f) this.shadowRoot.querySelector(`[data-mode="${f}"]`)?.focus();
    this._wire();
  }

  _wire() {
    const root = this.shadowRoot;
    root.querySelectorAll("a[data-nav]").forEach((a) => a.addEventListener("click", (e) => {
      // New tab, new window or a download stay the browser's.
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const href = a.getAttribute("href");
      if (!href.startsWith("/")) return;
      e.preventDefault();
      history.pushState(null, "", href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }));
    root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => this._pick(b.dataset.mode)));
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

  _now() {
    const d = this._data, s = d.snapshot || {}, src = d.sources || {};
    const stale = (d.stale || []).length > 0 || s.estimated || s.grid_import == null;
    const show = this._config.show_sources;
    const want = (k) => !Array.isArray(show) || show.includes(k);
    const rows = [];
    const kwh = (x) => x.toLocaleString(this._lang, { maximumFractionDigits: 1 });
    (src.pv || []).forEach((p) => {
      // The balcony modules stand with their storage, as in the panel.
      if (p.own && src.balcony) return;
      if (!want("pv")) return;
      const label = p.balcony && !p.named ? t("n.bal") : p.name, w = p.w ?? 0;
      rows.push(this._row(ICONS[p.sym] ? p.sym : guessPv(p.name, p.id), "pv", label, p.peak_kw ? t("st.peak", { v: this._fmt(p.peak_kw * 1000) }) : "", t(w > 0 ? "pill.on" : "pill.idle"), w > 0 ? "on" : "", p.w == null ? "–" : this._w(w)));
    });
    const net = (a, b) => (a - b < 0.5 ? 0 : a - b);
    const storage = (k, bat, label, charge, discharge) => {
      const st = charge > 0 ? "charging" : discharge > 0 ? "discharging" : "rest";
      const sub = bat.soc != null && bat.capacity_kwh ? t("st.batOf", { a: kwh(bat.soc / 100 * bat.capacity_kwh), b: kwh(bat.capacity_kwh) }) : "";
      const soc = bat.soc != null ? `${Math.round(bat.soc)} %<div class="mini" role="img" aria-label="${Math.round(bat.soc)} %"><i style="width:${Math.max(0, Math.min(100, bat.soc))}%;background:var(--hec-${k})"></i></div>` : "–";
      const w = charge > 0 ? charge : discharge;
      rows.push(this._row(k === "bkw" ? "balcony" : "bat", k, label, [w > 0 ? this._fmt(w) : "", sub].filter(Boolean).join(" · "), t(`pill.${st}`), st === "rest" ? "" : "on", soc));
    };
    const bc = s.bank_charge ?? 0, bd = s.bank_discharge ?? 0;
    if (src.balcony && want("bank")) storage("bkw", src.balcony, src.balcony.named ? src.balcony.name : t("n.bal"), bc, bd);
    if (src.battery && want("battery")) storage("bat", src.battery, t("n.bat"), net(s.battery_charge ?? 0, bc), net(s.battery_discharge ?? 0, bd));
    if (want("grid")) {
      const na = s.estimated || s.grid_import == null, exp = s.grid_export > 0;
      const price = exp ? d.feed_in : d.price;
      const sub = na ? t("st.meterOff") : price != null ? `${(Math.round(price * 1000) / 10).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct/kWh` : "";
      rows.push(this._row("grid", "net", t("n.grid"), sub, t(na ? "offline" : exp ? "pill.export" : s.grid_import > 0 ? "pill.import" : "pill.none"), exp ? "out" : s.grid_import > 0 ? "in" : "", na ? "–" : this._w(exp ? s.grid_export : s.grid_import ?? 0)));
    }
    // Where the house's power comes from now, as a bar.
    const mix = s.mix, parts = mix && !s.estimated && s.house > 0
      ? [["pv", "n.sun", mix.sun], ["bat", "n.bat", mix.battery], ["grid", "n.grid", mix.grid]].filter((x) => x[2] > 0.005) : [];
    const split = parts.length
      ? `<div class="split" role="img" aria-label="${esc(parts.map(([, k, v]) => `${t(k)} ${this._fmt(v * s.house)}`).join(", "))}">${parts.map(([c, , v]) => `<i style="flex:${v};background:var(--hec-${c})"></i>`).join("")}</div>`
        + `<div class="legend" aria-hidden="true">${parts.map(([c, k, v]) => `<span><i style="background:var(--hec-${c})"></i>${esc(t(k))} ${esc(this._fmt(v * s.house))}</span>`).join("")}<span>${esc(t("n.house"))} ${esc(this._fmt(s.house))}</span></div>` : "";
    const staleBar = stale ? `<div class="stalebar">${uiIcon("warn", 14)}${esc(t("card.stale"))}</div>` : "";
    return this._link(this._head() + staleBar + `<p class="lead">${this._lead(this._headline(s))}</p>` + split + `<div class="rows">${rows.join("")}</div>`, stale ? "stale" : "");
  }

  _row(ic, c, label, sub, pill, pc, val) {
    return `<div class="row"><span class="ico ${c}">${tileIcon(ic)}</span><div class="nm"><div>${esc(label)}${pill ? `<span class="pill ${pc}">${esc(pill)}</span>` : ""}</div>${sub ? `<small>${esc(sub)}</small>` : ""}</div><div class="val">${val}</div></div>`;
  }

  // ---------- car ----------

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
    const head = `<div class="carhd"><span class="ico ev">${tileIcon("car")}</span><div class="t"><div>${esc(this._config.title || ev.name || t("n.car"))}</div><small><span class="dot${plugged ? "" : " off"}"></span>${esc(line)}</small></div><span class="go">${uiIcon("chev", 18)}</span></div>`;
    const ctl = this._config.controls && sc && sum;
    return this._link(head + socRow + status + note, "", ctl ? "padding-bottom:10px" : "") + (ctl ? this._modes(sum) : "");
  }

  _modes(sum) {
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
    return `<div class="ctl"><div class="modes" role="radiogroup" aria-label="${esc(t("card.modes"))}" style="--n:${sum.tiles.length}"${!admin ? ' aria-describedby="hecna"' : ""}>${btns}</div>${hint}<p class="err" role="status">${esc(this._err)}</p></div>`;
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
      await this._hass.callWS({ type: "home_energy_center/ev_schedule", auto: true, choice: k === "smart" && cur === "single" ? "single" : k });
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
    return this._link(this._head(upTo) + `<div class="kpis">${kpis}</div>` + ownRow);
  }

  // ---------- next ----------

  _next() {
    if (!this._hist) return this._link(this._head() + `<p class="rest">${esc(t("card.loadingTl"))}</p>`);
    const evs = this._nextEvents().slice(0, 3), tips = this._nextTips(evs).map(tipText);
    const list = evs.length
      ? `<ol class="tl">${evs.map((x) => `<li><i style="background:var(--hec-${EVC[x.c] || "mute"})" aria-hidden="true"></i><time>${esc(x.at)}</time><span>${esc(x.text)}</span></li>`).join("")}</ol>`
      : `<p class="rest">${esc(t("next.none"))}</p>`;
    const tip = tips.length ? `<div class="tip">${uiIcon("tip", 16)}<div><b>${esc(tips[0].title)}</b> ${esc(tips[0].text)}</div></div>` : "";
    return this._link(this._head() + list + tip);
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
    setLang(hass.locale?.language || hass.language);
    this._render();
  }

  _schema() {
    const view = this._config?.view;
    return [
      { name: "view", required: true, selector: { select: { mode: "dropdown", options: VIEWS.map((v) => ({ value: v, label: t(TITLE[v]) })) } } },
      { name: "title", selector: { text: {} } },
      ...(view === "car" ? [{ name: "controls", selector: { boolean: {} } }] : []),
      { name: "navigation_path", selector: { text: {} } },
    ];
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t(`card.ed.${s.name}`);
      this._form.computeHelper = (s) => (s.name === "controls" ? t("card.ed.controlsHelp") : s.name === "navigation_path" ? t("card.ed.pathHelp", { p: `${PANEL}${TARGET[this._config.view] ?? ""}` }) : undefined);
      this._form.addEventListener("value-changed", (e) => {
        const c = { ...e.detail.value };
        for (const k of ["title", "navigation_path"]) if (!c[k]) delete c[k];
        if (c.view !== "car") delete c.controls;
        this._config = c;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: c }, bubbles: true, composed: true }));
      });
      this.append(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = { controls: true, ...this._config };
  }
}

if (!customElements.get(TAG)) customElements.define(TAG, HomeEnergyCenterCard);
if (!customElements.get(`${TAG}-editor`)) customElements.define(`${TAG}-editor`, HomeEnergyCenterCardEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === TAG)) {
  window.customCards.push({ type: TAG, name: "Home Energy Center", description: t("card.desc"), preview: true, documentationURL: "https://github.com/bertel2020/HA-Home-Energy-Center" });
}
