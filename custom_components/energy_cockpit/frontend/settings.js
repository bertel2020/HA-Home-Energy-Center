// Settings page of the panel: the whole role mapping, saved through energy_cockpit/config/set.
// The server validates again (units, existence) and reloads the entry; this page only offers
// fitting entities, hides fields that do not apply yet and keeps explanations behind "i" buttons.

import { esc, info, uiIcon } from "./ui.js";

// Error codes from the server; texts in i18n.js as set.err.<code>.
const errText = (t, code) => { const k = `set.err.${code}`, v = t(k); return v === k ? code : v; };

const POWER_UNITS = ["W", "kW", "MW"];
const PRICE_UNITS = ["eur/kwh", "€/kwh", "ct/kwh", "cent/kwh", "c/kwh", "eur/mwh", "€/mwh"];
const unitOf = (st) => String(st?.attributes?.unit_of_measurement ?? "");
const own = (id) => id.includes("energy_cockpit");

// Which entities a picker offers.
const KINDS = {
  power: (id, st) => id.startsWith("sensor.") && POWER_UNITS.includes(unitOf(st)) && !own(id),
  soc: (id, st) => id.startsWith("sensor.") && (unitOf(st) === "%" || st.attributes.device_class === "battery"),
  price: (id, st) => /^(sensor|input_number|number)\./.test(id) && PRICE_UNITS.includes(unitOf(st).replace(/\s/g, "").toLowerCase()),
  target: (id) => /^(number|input_number|sensor)\./.test(id) && !own(id),
  mode: (id) => /^(select|input_select)\./.test(id),
  current: (id, st) => /^(number|input_number)\./.test(id) && unitOf(st) === "A" && !own(id),
  enable: (id) => /^(switch|input_boolean|button|input_button)\./.test(id) && !own(id),
  disable: (id) => /^(button|input_button)\./.test(id) && !own(id),
  binary: (id) => id.startsWith("binary_sensor.") && !own(id),
  fault: (id) => /^(binary_sensor|sensor)\./.test(id) && !own(id),
  status: (id) => id.startsWith("sensor.") && !own(id),
  refresh: (id) => /^(button|input_button|script)\./.test(id) && !own(id),
  calendar: (id) => id.startsWith("calendar.") && !own(id),
  notify: (id) => id.startsWith("notify.") && !own(id),
  phase: (id) => /^(switch|input_boolean|select|input_select|number|input_number)\./.test(id) && !own(id),
  energy: (id, st) => id.startsWith("sensor.") && ["Wh", "kWh", "MWh"].includes(unitOf(st)) && !own(id),
  sensor: (id) => id.startsWith("sensor.") && !own(id),
};

// adv: behind "more options"; when: only shown once that field has a value; unless: hidden once it has one;
// button: only shown while that field holds a button.
// Labels and help texts come from i18n.js: set.sec.<id>, set.f.<key>, set.h.<key> (help: true).
const SECTIONS = [
  { id: "grid", icon: "grid", fields: [
    { k: "grid_power", kind: "power", req: true, help: true },
    { k: "grid_invert", t: "bool", help: true },
    { k: "house_power", kind: "power", adv: true, help: true },
    { k: "stale_minutes", t: "num", unit: "min", min: 0, max: 60, step: 1, def: 0, adv: true, help: true },
  ] },
  { id: "sources", icon: "sun", fields: [
    { k: "pv_power", kind: "power", multi: true, help: true },
    { k: "battery_power", kind: "power", help: true },
    { k: "battery_soc", kind: "soc", when: "battery_power" },
    { k: "battery_capacity", t: "num", unit: "kWh", min: 0.1, max: 250, step: 0.1, when: "battery_power", help: true },
    { k: "battery_reserve", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 10, when: "battery_power", help: true },
    { k: "battery_max_discharge", t: "num", unit: "W", min: 50, max: 50000, step: 10, when: "battery_power", adv: true, help: true },
    { k: "battery_efficiency", t: "num", unit: "%", min: 30, max: 100, step: 1, when: "battery_power", adv: true, help: true },
    { k: "battery_invert", t: "bool", when: "battery_power", adv: true, help: true },
  ] },
  { id: "car", icon: "car", fields: [
    { k: "ev_power", kind: "power" },
    { k: "ev_soc", kind: "soc", when: "ev_power" },
    { k: "ev_soc_more", kind: "soc", multi: true, when: "ev_soc", adv: true, help: true },
    { k: "ev_refresh", kind: "refresh", when: "ev_soc", adv: true, help: true },
    { k: "ev_capacity", t: "num", unit: "kWh", min: 1, max: 250, step: 0.1, when: "ev_power" },
    { k: "ev_connected", kind: "binary", when: "ev_power" },
    { k: "ev_current", kind: "current", when: "ev_power", help: true },
    { k: "ev_enable", kind: "enable", when: "ev_power", help: true },
    { k: "ev_disable", kind: "disable", when: "ev_power", button: "ev_enable", help: true },
    { k: "ev_phases", t: "num", unit: "", min: 1, max: 3, step: 2, def: 3, when: "ev_current", help: true },
    { k: "ev_phase_switch", kind: "phase", when: "ev_current", adv: true, help: true },
    { k: "ev_energy", kind: "energy", when: "ev_power", adv: true, help: true },
    { k: "ev_fault", kind: "fault", when: "ev_current", adv: true, help: true },
    { k: "ev_status", kind: "status", when: "ev_current", adv: true, help: true },
    { k: "ev_mode_entity", kind: "mode", when: "ev_power", unless: "ev_current", adv: true, help: true },
    { k: "ev_target_entity", kind: "target", when: "ev_power", help: true },
    { k: "ev_target", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 80, when: "ev_power", unless: "ev_target_entity" },
    { k: "ev_car_limit", kind: "target", when: "ev_power", help: true },
    { k: "ev_car_limit_write", t: "bool", when: "ev_car_limit", help: true },
    { k: "ev_max_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 11, when: "ev_power", adv: true },
    { k: "ev_min_pv_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 1.4, when: "ev_power", adv: true, help: true },
    { k: "ev_consumption", t: "num", unit: "kWh/100 km", min: 5, max: 50, step: 0.5, def: 20, when: "ev_power", adv: true, help: true },
    { k: "ev_consumption_entity", kind: "sensor", when: "ev_power", adv: true, help: true },
    { k: "ev_calendar", kind: "calendar", when: "ev_power", adv: true, help: true },
    { k: "ev_notify", kind: "notify", when: "ev_power", adv: true, help: true },
    { k: "ev_co2", kind: "sensor", when: "ev_power", adv: true, help: true },
  ] },
  { id: "loads", icon: "plug", fields: [
    { k: "consumers", kind: "power", multi: true, help: true },
  ] },
  { id: "tariff", icon: "euro", fields: [
    { k: "price_entity", kind: "price", help: true },
    { k: "price", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 30, unless: "price_entity" },
    { k: "feed_in", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 8 },
    { k: "dynamic_price_entity", kind: "price", adv: true, help: true },
    { k: "dynamic_surcharge", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 20, when: "dynamic_price_entity", adv: true, help: true },
  ] },
];
// Power roles that feed the balance: one sensor may hold only one of them.
const ROLES = ["grid_power", "house_power", "pv_power", "battery_power", "ev_power", "consumers"];
// A sign switch only comes along from the Energy dashboard together with its power sensor.
const PAIRED = { grid_invert: "grid_power", battery_invert: "battery_power", battery_soc: "battery_power" };
const FIELDS = Object.fromEntries(SECTIONS.flatMap((s) => s.fields.map((f) => [f.k, { ...f, section: s.id }])));


export const SETTINGS_STYLE = `
.set{max-width:880px;margin:0 auto;display:grid;gap:16px}
.set .intro{display:flex;align-items:center;gap:10px;margin:0 0 4px}
.set .intro p{margin:0;font-size:14px;color:var(--mute);max-width:70ch}
.set .sug{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:14px 16px;border:1px solid color-mix(in srgb,var(--accent) 35%,var(--rule));background:var(--accent-soft)}
.set .sug .sic{flex:none;width:36px;height:36px;border-radius:10px;display:grid;place-items:center;background:var(--surface);color:var(--accent)}
.set .sug>div{flex:1 1 220px;min-width:0;display:flex;flex-direction:column;gap:2px}
.set .sug span{font-size:14px;color:var(--mute)}
.set .card{padding:0;overflow:visible}
.set .shead{display:flex;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid var(--rule)}
.set .shead .sic{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 15%,transparent);color:var(--c)}
.set .shead .sic svg{width:18px;height:18px}
.set .shead h3{margin:0;font-size:16px;flex:1}
.set .shead small{color:var(--faint);font-size:13px}
.set .fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px 20px;padding:16px 18px}
.set .f{min-width:0;display:flex;flex-direction:column;gap:6px}
.set .f.wide{grid-column:1/-1}
.set .fl{display:flex;align-items:center;gap:2px;font-size:13px;font-weight:600;color:var(--mute);min-height:20px}
.set .fl em{font-style:normal;color:var(--danger);margin-left:2px}
.set .ferr{font-size:13px;color:var(--danger)}
.set .f.bad .ep-field,.set .f.bad .num{border-color:var(--danger);box-shadow:0 0 0 1px var(--danger)}
.set details.adv{grid-column:1/-1;border-top:1px dashed var(--rule)}
.set details.adv summary{cursor:pointer;list-style:none;display:inline-flex;align-items:center;gap:6px;padding:10px 0 0;font-size:14px;font-weight:600;color:var(--accent)}
.set details.adv summary::-webkit-details-marker{display:none}
.set details.adv summary svg{transition:transform .2s}.set details.adv[open] summary svg{transform:rotate(180deg)}
.set details.adv .fields{padding:14px 0 2px}
.ep{position:relative}
.ep-field{position:relative;display:flex;align-items:center;gap:10px;width:100%;min-height:48px;padding:6px 40px 6px 12px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.ep-field:hover{border-color:var(--mute)}
.ep-field .tx{flex:1;min-width:0;display:flex;flex-direction:column}
.ep-field .tx b{font-weight:500;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-field .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ep-field .ph{flex:1;color:var(--faint)}
.ep-field .val{font-family:var(--mono);font-size:13px;color:var(--mute);white-space:nowrap}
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
.ep-pop li .val{font-family:var(--mono);font-size:12px;color:var(--mute);white-space:nowrap}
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
.chip .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip .val{font-family:var(--mono);font-size:13px;color:var(--mute);white-space:nowrap}
.add{align-self:flex-start}
.symw{position:relative;flex:none;display:flex}
.symb{width:34px;height:34px;display:grid;place-items:center;padding:0;border-radius:8px;border:1px solid var(--rule-strong);background:var(--surface);color:var(--mute);cursor:pointer}
.symb:hover{border-color:var(--mute);color:var(--ink)}
.symb.own{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 55%,var(--rule))}
.symb svg{width:18px;height:18px}
.sympop{position:absolute;z-index:6;left:0;top:calc(100% + 6px);width:min(300px,78vw);padding:10px;background:var(--surface);border:1px solid var(--rule-strong);border-radius:12px;box-shadow:var(--lift)}
.symgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(40px,1fr));gap:4px;margin-top:8px}
.symk{height:40px;display:grid;place-items:center;padding:0;border-radius:8px;border:1px solid transparent;background:none;color:var(--ink);cursor:pointer}
.symk:hover{background:var(--surface-alt)}
.symk[aria-pressed=true]{border-color:var(--accent);background:var(--accent-soft);color:var(--accent)}
.symk svg{width:20px;height:20px}
.symauto[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}
.num{display:flex;align-items:center;min-height:48px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);padding:0 12px;gap:8px}
.num:focus-within{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.num input{flex:1;min-width:0;align-self:stretch;border:0;outline:0;background:transparent;color:var(--ink);font:500 16px var(--mono);font-variant-numeric:tabular-nums;padding:0}
.num span{color:var(--faint);font-size:14px;white-space:nowrap}
.sw{display:flex;align-items:center;gap:12px;min-height:48px;padding:0;border:0;background:transparent;color:var(--ink);font:inherit;font-size:15px;cursor:pointer;text-align:left}
.sw i{flex:none;position:relative;width:42px;height:24px;border-radius:12px;background:var(--rule-strong);transition:background .2s}
.sw i::after{content:"";position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.3);transition:transform .2s}
.sw[aria-checked=true] i{background:var(--accent)}.sw[aria-checked=true] i::after{transform:translateX(18px)}
.savebar{position:sticky;bottom:12px;z-index:4;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 12px 10px 18px;border-radius:14px;background:var(--ink);color:var(--page);box-shadow:var(--lift)}
.savebar span{flex:1;font-size:14px;min-width:12ch}
.savebar .btn{border-color:transparent}
.savebar .btn:not(.primary){background:transparent;color:var(--page)}
.savebar .btn:not(.primary):hover{background:rgba(127,127,127,.25)}
.set .ro{padding:16px 18px;color:var(--mute)}
@media(prefers-reduced-motion:reduce){.sw i,.sw i::after,.set details.adv summary svg{transition:none}}
`;

export class SettingsView {
  /**
   * @param {HTMLElement} host  container inside the panel's shadow root
   * @param {object} ctx  { hass(), icon(k), t(key, params), toast(text), onSaved() }
   */
  constructor(host, ctx) {
    this.host = host;
    this.ctx = ctx;
    this.saved = null;
    this.draft = null;
    this.errors = {};
    this.openKey = null; // picker that is open: field key
    this.q = "";
    this.active = 0;
    this.busy = false;
    this.loadError = null;
    host.addEventListener("click", (e) => this._click(e));
    host.addEventListener("input", (e) => this._input(e));
    host.addEventListener("keydown", (e) => this._key(e));
    // Close an open picker on any click outside it.
    this._outside = (e) => {
      const path = e.composedPath();
      if (this.openKey && !path.some((n) => n.classList?.contains("ep"))) this._close();
      if (this.symOpen && !path.some((n) => n.classList?.contains("symw"))) this._closeSym(false);
    };
    host.getRootNode().addEventListener("pointerdown", this._outside, { signal: ctx.signal });
  }

  get hass() { return this.ctx.hass(); }

  get t() { return this.ctx.t; }

  _label(k) { return this.t(`set.f.${k}`); }

  get _locale() { return this.hass?.locale?.language || this.hass?.language || "de"; }

  async load() {
    if (!this.hass?.user?.is_admin) { this.render(); return; }
    try {
      const r = await this.hass.callWS({ type: "energy_cockpit/config" });
      this.saved = r.config || {};
      if (!this.draft) this.draft = structuredClone(this.saved);
      this.loadError = null;
    } catch (err) {
      this.loadError = err?.message || String(err);
    }
    this.render();
    // What the Energy dashboard already knows; offered for the empty fields only.
    try {
      this.suggestion = (await this.hass.callWS({ type: "energy_cockpit/config/suggest" })).config || {};
    } catch {
      this.suggestion = {};
    }
    this.render();
  }

  _empty(k) {
    const v = this.draft?.[k];
    return v == null || v === "" || (Array.isArray(v) && !v.length);
  }

  // Suggested fields that would fill a gap; a paired switch only with its sensor.
  get _pending() {
    if (!this.draft || this.sugHidden) return [];
    const sug = this.suggestion || {};
    return Object.keys(sug).filter((k) => FIELDS[k] && sug[k] != null && (PAIRED[k] ? this._empty(PAIRED[k]) && sug[PAIRED[k]] : this._empty(k)
      || (FIELDS[k].t === "num" && this.draft[k] === FIELDS[k].def && this.saved?.[k] == null)));
  }

  _suggestCard() {
    const keys = this._pending.filter((k) => !PAIRED[k]), t = this.t, sug = this.suggestion;
    if (!keys.length) return "";
    const what = keys.map((k) => (Array.isArray(sug[k]) ? `${this._label(k)} (${sug[k].length})` : this._label(k))).join(", ");
    return `<div class="card sug" role="region" aria-label="${esc(t("set.sug.title"))}"><span class="sic">${uiIcon("spark", 20)}</span>`
      + `<div><b>${esc(t("set.sug.title"))}</b><span>${esc(what)}</span></div>`
      + `<button type="button" class="btn" data-act="sug-hide">${esc(t("set.sug.hide"))}</button>`
      + `<button type="button" class="btn primary" data-act="sug-apply">${esc(t("set.sug.apply"))}</button></div>`;
  }

  _applySuggestion() {
    const keys = this._pending;
    for (const k of keys) this._set(k, structuredClone(this.suggestion[k]));
    this.ctx.toast(this.t("set.sug.done", { n: keys.filter((k) => !PAIRED[k]).length }));
    this.render();
  }

  get dirty() {
    return !!this.draft && JSON.stringify(norm(this.draft)) !== JSON.stringify(norm(this.saved || {}));
  }

  // ---------- rendering ----------

  render() {
    const h = this.host, t = this.t;
    if (!this.hass?.user?.is_admin) {
      h.innerHTML = `<div class="set"><div class="card ro">${esc(t("set.adminOnly"))}</div></div>`;
      return;
    }
    if (this.loadError) {
      h.innerHTML = `<div class="set"><div class="card ro">${esc(t("set.loadFail", { e: this.loadError }))}</div></div>`;
      return;
    }
    if (!this.draft) { h.innerHTML = `<div class="set"><div class="card ro">${esc(t("set.loading"))}</div></div>`; return; }
    const scroll = h.querySelector(".ep-pop ul")?.scrollTop;
    h.innerHTML = `<div class="set">
      <div class="intro"><h2 class="sr">${esc(t("settings"))}</h2><p>${esc(t("set.intro"))}</p></div>
      ${this._suggestCard()}
      ${SECTIONS.map((s) => this._section(s)).join("")}
      ${this.dirty || this.busy ? `<div class="savebar" role="region" aria-label="${esc(t("set.unsaved"))}"><span>${esc(t(this.busy ? "set.saving" : "set.unsaved"))}</span><button type="button" class="btn" data-act="reset"${this.busy ? " disabled" : ""}>${esc(t("set.discard"))}</button><button type="button" class="btn primary" data-act="save"${this.busy ? " disabled" : ""}>${uiIcon("check", 18)}${esc(t("set.save"))}</button></div>` : ""}
    </div>`;
    // The panel's data check sits right under the heading; it is one element that survives renders.
    if (this.ctx.top) h.querySelector(".intro").after(this.ctx.top);
    // Focus the search only when the picker itself caused this render (open, pick, keys).
    if (this.openKey && this._focusPick) {
      this._focusPick = false;
      const input = h.querySelector(".ep-pop input");
      input?.focus();
      input?.setSelectionRange(this.q.length, this.q.length);
      if (scroll != null) { const ul = h.querySelector(".ep-pop ul"); if (ul) ul.scrollTop = scroll; }
    }
  }

  _section(s) {
    const shown = s.fields.filter((f) => this._visible(f));
    const main = shown.filter((f) => !f.adv), adv = shown.filter((f) => f.adv);
    const advErr = adv.some((f) => this.errors[f.k]);
    const color = { grid: "grid", sources: "pv", car: "ev", loads: "mute", tariff: "accent" }[s.id];
    return `<section class="card" aria-labelledby="sh-${s.id}">
      <div class="shead" style="--c:var(--${color})"><span class="sic">${this.ctx.icon(s.icon)}</span><h3 id="sh-${s.id}">${esc(this.t(`set.sec.${s.id}`))}</h3><small>${esc(this._summary(s))}</small></div>
      <div class="fields">${main.map((f) => this._field(f)).join("")}
      ${adv.length ? `<details class="adv"${advErr || this._advOpen?.[s.id] ? " open" : ""} data-sec="${s.id}"><summary>${esc(this.t("set.more"))} ${uiIcon("chev", 16)}</summary><div class="fields">${adv.map((f) => this._field(f)).join("")}</div></details>` : ""}
      </div></section>`;
  }

  _summary(s) {
    const d = this.draft, n = (k) => (d[k] || []).length, t = this.t, opt = t("set.sum.optional");
    if (s.id === "grid") return t(d.grid_power ? "set.sum.ok" : "set.sum.noGrid");
    if (s.id === "sources") return [n("pv_power") ? t("set.sum.pv", { n: n("pv_power") }) : "", d.battery_power ? t("set.sum.bat") : ""].filter(Boolean).join(" · ") || opt;
    if (s.id === "car") return d.ev_power ? t("set.sum.ok") : opt;
    if (s.id === "loads") return n("consumers") ? t("set.sum.devices", { n: n("consumers") }) : opt;
    return d.price_entity ? t("set.sum.priceSensor") : `${Number(d.price ?? 30).toLocaleString(this._locale, { maximumFractionDigits: 2 })} ct/kWh`;
  }

  _visible(f) {
    const d = this.draft;
    if (f.when && !d[f.when]) return false;
    if (f.unless && d[f.unless]) return false;
    if (f.button && !/^(input_)?button\./.test(d[f.button] || "")) return false;
    return true;
  }

  _field(f) {
    const err = this.errors[f.k], t = this.t, name = this._label(f.k);
    // Help texts may hold simple markup (<strong>), so they are not escaped.
    const label = `<span class="fl" id="fl-${f.k}">${esc(name)}${f.req ? '<em aria-hidden="true">*</em>' : ""}${f.help ? info(t(`set.h.${f.k}`), t("set.help", { l: name })) : ""}</span>`;
    let ctl;
    if (f.t === "bool") {
      const on = !!this.draft[f.k];
      ctl = `<button type="button" class="sw" role="switch" aria-checked="${on}" data-sw="${f.k}" aria-labelledby="fl-${f.k}"><i></i>${esc(t(on ? "set.on" : "set.off"))}</button>`;
    } else if (f.t === "num") {
      const v = this.draft[f.k] ?? f.def ?? "";
      ctl = `<label class="num"><input type="number" inputmode="decimal" data-num="${f.k}" min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}" aria-labelledby="fl-${f.k}"${err ? ` aria-invalid="true" aria-describedby="fe-${f.k}"` : ""}><span>${esc(f.unit)}</span></label>`;
    } else if (f.multi) {
      const ids = this.draft[f.k] || [];
      ctl = `<div class="chips" role="list" aria-labelledby="fl-${f.k}">${ids.map((id) => `<div class="chip" role="listitem">${this._sym(f, id)}${this._entName(id)}<button type="button" class="ib" data-rm="${f.k}" data-id="${esc(id)}" aria-label="${esc(t("set.remove", { n: this._shown(id) }))}">${uiIcon("close", 18)}</button></div>`).join("")}</div>`
        + `<div class="ep">${this.openKey === f.k ? this._pop(f) : ""}<button type="button" class="btn add" data-open="${f.k}" aria-expanded="${this.openKey === f.k}">${uiIcon("plus", 18)}${esc(t("set.add"))}</button></div>`;
    } else {
      const id = this.draft[f.k];
      ctl = `<div class="ep${id ? " has" : ""}"><button type="button" class="ep-field" data-open="${f.k}" aria-haspopup="listbox" aria-expanded="${this.openKey === f.k}" aria-labelledby="fl-${f.k}"${err ? ` aria-describedby="fe-${f.k}"` : ""}>`
        + (id ? this._ent(id) : `<span class="ph">${esc(t("set.choose"))}</span>`) + `<span class="chev">${uiIcon("chev", 18)}</span></button>`
        + (id && !f.req ? `<button type="button" class="ib clr" data-clr="${f.k}" aria-label="${esc(t("set.clear", { l: name }))}">${uiIcon("close", 16)}</button>` : "")
        + (this.openKey === f.k ? this._pop(f) : "") + "</div>";
    }
    return `<div class="f${err ? " bad" : ""}${f.multi ? " wide" : ""}">${label}${ctl}${err ? `<span class="ferr" id="fe-${f.k}">${esc(errText(t, err))}</span>` : ""}</div>`;
  }

  _name(id) {
    return this.hass.states[id]?.attributes?.friendly_name || id;
  }

  _val(id) {
    const st = this.hass.states[id];
    if (!st) return this.t("set.gone");
    if (st.state === "unavailable" || st.state === "unknown") return "–";
    const u = unitOf(st), n = Number(st.state);
    return Number.isFinite(n) ? `${n.toLocaleString(this._locale, { maximumFractionDigits: 2 })}${u ? ` ${u}` : ""}` : st.state;
  }

  // The name shown in the cockpit: an own name if one is set, otherwise the entity's.
  _shown(id) {
    return this.draft.names?.[id] || this._name(id);
  }

  // A listed PV system or device: its name is an inline field; empty means the entity's own name.
  _entName(id) {
    const own = this.draft.names?.[id] || "", name = this._name(id);
    return `<span class="tx"><input class="nmi" data-nm="${esc(id)}" value="${esc(own)}" placeholder="${esc(name)}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(this.t("set.nameFor", { n: name }))}" title="${esc(this.t("set.nameHint"))}">`
      + `<small>${esc(id)}</small></span><span class="val">${esc(this._val(id))}</span>`;
  }

  _ent(id) {
    return `<span class="tx"><b>${esc(this._name(id))}</b><small>${esc(id)}</small></span><span class="val">${esc(this._val(id))}</span>`;
  }

  // The symbol of a PV system or device: its own choice, otherwise the guessed one.
  _sym(f, id) {
    const own = this.draft.icons?.[id], cur = own || this.ctx.sym(f.k, id), open = this.symOpen === id, t = this.t, name = this._shown(id);
    const keys = this.ctx.symKeys(f.k);
    const pop = open ? `<div class="sympop" role="group" aria-label="${esc(t("set.symFor", { n: name }))}">`
      + `<button type="button" class="btn symauto" data-symset="" data-id="${esc(id)}" aria-pressed="${!own}">${esc(t("set.symAuto"))}</button>`
      + `<div class="symgrid">${keys.map((k) => `<button type="button" class="symk" data-symset="${k}" data-id="${esc(id)}" aria-pressed="${own === k}" title="${esc(t(`sym.${k}`))}" aria-label="${esc(t(`sym.${k}`))}">${this.ctx.icon(k)}</button>`).join("")}</div></div>` : "";
    return `<span class="symw"><button type="button" class="symb${own ? " own" : ""}" data-symo="${esc(id)}" aria-expanded="${open}" aria-label="${esc(t("set.symFor", { n: name }))}: ${esc(t(`sym.${cur}`))}">${this.ctx.icon(cur)}</button>${pop}</span>`;
  }

  _closeSym(focus) {
    const id = this.symOpen;
    this.symOpen = null;
    this.render();
    if (focus) this.host.querySelector(`[data-symo="${CSS.escape(id)}"]`)?.focus();
  }

  _options(f) {
    const q = this.q.trim().toLowerCase(), taken = new Set(f.multi ? this.draft[f.k] || [] : []);
    // A sensor already in another power role is not offered again: it would count twice.
    if (ROLES.includes(f.k)) for (const r of ROLES) if (r !== f.k) [this.draft[r]].flat().filter(Boolean).forEach((id) => taken.add(id));
    const ok = KINDS[f.kind];
    const list = Object.entries(this.hass.states)
      .filter(([id, st]) => ok(id, st) && !taken.has(id))
      .filter(([id, st]) => !q || id.toLowerCase().includes(q) || String(st.attributes.friendly_name || "").toLowerCase().includes(q))
      .map(([id]) => id);
    list.sort((a, b) => this._name(a).localeCompare(this._name(b)));
    return list.slice(0, 80);
  }

  _pop(f) {
    const opts = this._options(f), t = this.t, name = this._label(f.k);
    this._opts = opts;
    this.active = Math.min(this.active, Math.max(0, opts.length - 1));
    return `<div class="ep-pop"><div class="sb">${uiIcon("search", 18)}<input type="search" data-q="${f.k}" value="${esc(this.q)}" placeholder="${esc(t("set.search"))}" aria-label="${esc(t("set.searchL", { l: name }))}" role="combobox" aria-expanded="true" aria-controls="lb-${f.k}" aria-activedescendant="${opts.length ? `op-${this.active}` : ""}" autocomplete="off"></div>`
      + (opts.length
        ? `<ul role="listbox" id="lb-${f.k}" aria-label="${esc(name)}">${opts.map((id, i) => `<li role="option" id="op-${i}" data-pick="${esc(id)}" aria-selected="${i === this.active}">${this._ent(id)}</li>`).join("")}</ul>`
        : `<p class="none">${esc(t("set.noMatch", { q: this.q }))}</p>`) + "</div>";
  }

  // ---------- interaction ----------

  _set(k, v) {
    if (v === "" || v == null || (Array.isArray(v) && !v.length)) delete this.draft[k];
    else this.draft[k] = v;
    delete this.errors[k];
  }

  _close() {
    const k = this.openKey;
    this.openKey = null;
    this.q = "";
    this.render();
    this.host.querySelector(`[data-open="${k}"]`)?.focus();
  }

  _click(e) {
    const t = e.target.closest("button,li,summary");
    if (!t) return;
    const d = t.dataset;
    if (t.tagName === "SUMMARY") {
      const det = t.parentElement;
      this._advOpen = { ...this._advOpen, [det.dataset.sec]: !det.open };
      return;
    }
    if (d.symo) { if (this.symOpen === d.symo) this._closeSym(true); else { this.symOpen = d.symo; this.render(); this.host.querySelector(".sympop [aria-pressed=true]")?.focus(); } return; }
    if ("symset" in d) {
      const ic = { ...(this.draft.icons || {}) };
      if (d.symset) ic[d.id] = d.symset; else delete ic[d.id];
      this._set("icons", Object.keys(ic).length ? ic : null);
      this._closeSym(true);
      return;
    }
    if (d.open) {
      if (this.openKey === d.open) { this._close(); return; }
      this.openKey = d.open; this.q = ""; this.active = 0; this._focusPick = true; this.render(); return;
    }
    if (d.pick) { this._focusPick = true; this._pick(d.pick); return; }
    if (d.clr) { this._set(d.clr, null); this.render(); return; }
    if (d.rm) {
      this._set(d.rm, (this.draft[d.rm] || []).filter((x) => x !== d.id));
      if (this.draft.icons?.[d.id]) { const ic = { ...this.draft.icons }; delete ic[d.id]; this._set("icons", Object.keys(ic).length ? ic : null); }
      if (this.draft.names?.[d.id]) { const nm = { ...this.draft.names }; delete nm[d.id]; this._set("names", Object.keys(nm).length ? nm : null); }
      this.render(); return;
    }
    if (d.sw) { this._set(d.sw, !this.draft[d.sw]); if (!this.draft[d.sw]) this.draft[d.sw] = false; this.render(); this.host.querySelector(`[data-sw="${d.sw}"]`)?.focus(); return; }
    if (d.act === "sug-apply") { this._applySuggestion(); return; }
    if (d.act === "sug-hide") { this.sugHidden = true; this.render(); return; }
    if (d.act === "reset") { this.draft = structuredClone(this.saved); this.errors = {}; this.render(); return; }
    if (d.act === "save") this.save();
  }

  _pick(id) {
    const f = FIELDS[this.openKey];
    if (!f) return;
    if (f.multi) {
      this._set(f.k, [...(this.draft[f.k] || []), id]);
      this.q = "";
      this.render(); // stays open to add more
    } else {
      this._set(f.k, id);
      this._close();
    }
  }

  _input(e) {
    const t = e.target;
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
    if (t.dataset.nm != null) {
      const nm = { ...(this.draft.names || {}) }, v = t.value.trim();
      if (v) nm[t.dataset.nm] = v; else delete nm[t.dataset.nm];
      this._set("names", Object.keys(nm).length ? nm : null);
      this._syncBar();
      return;
    }
    if (t.dataset.num) {
      const k = t.dataset.num;
      this._set(k, t.value === "" ? null : Number(t.value));
      t.closest(".f").classList.remove("bad");
      t.closest(".f").querySelector(".ferr")?.remove();
      this._syncBar();
    }
  }

  // Update only the save bar while typing, so the number field keeps its focus.
  _syncBar() {
    const bar = this.host.querySelector(".savebar");
    if (!!bar === this.dirty) return;
    const focus = this.host.getRootNode().activeElement?.dataset?.num;
    this.render();
    if (focus) { const el = this.host.querySelector(`[data-num="${focus}"]`); el?.focus(); }
  }

  _key(e) {
    if (this.symOpen && e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this._closeSym(true); return; }
    if (!this.openKey) return;
    const n = this._opts?.length || 0;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this._close(); return; }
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

  async save() {
    // Fill defaults for visible number fields, like the server would.
    // Hidden fields (battery removed, price from a sensor) are kept, so adding the battery again
    // brings back its capacity and reserve. If only they fail the check (a stale entity nobody
    // can see), save once more without them.
    const shown = {}, hidden = {};
    for (const [k, v] of Object.entries(this.draft)) if (FIELDS[k]) (this._visible(FIELDS[k]) ? shown : hidden)[k] = v;
    for (const f of Object.values(FIELDS)) if (f.t === "num" && shown[f.k] == null && f.def != null && this._visible(f)) shown[f.k] = f.def;
    let out = { ...hidden, ...shown };
    // Own symbols, only for sensors still listed.
    const listed = new Set([...(this.draft.pv_power || []), ...(this.draft.consumers || [])]);
    const icons = Object.fromEntries(Object.entries(this.draft.icons || {}).filter(([id]) => listed.has(id)));
    if (Object.keys(icons).length) out.icons = icons;
    const names = Object.fromEntries(Object.entries(this.draft.names || {}).map(([id, n]) => [id, String(n).trim()]).filter(([id, n]) => n && listed.has(id)));
    if (Object.keys(names).length) out.names = names;
    this.busy = true;
    this.render();
    try {
      const send = () => this.hass.callWS({ type: "energy_cockpit/config/set", config: out });
      let r = await send();
      const errs = Object.keys(r.errors || {});
      if (!r.ok && errs.length && errs.every((k) => k in hidden)) { out = shown; r = await send(); }
      if (r.ok) {
        this.saved = structuredClone(out);
        this.draft = structuredClone(out);
        this.errors = {};
        this.ctx.toast(this.t(r.changed ? "set.saved" : "set.noChange"));
        this.ctx.onSaved?.();
      } else {
        this.errors = r.errors || {};
        const unseen = Object.keys(this.errors).filter((k) => !FIELDS[k] || !this._visible(FIELDS[k]));
        this.ctx.toast(unseen.length
          ? this.t("set.notSaved", { list: unseen.map((k) => `${FIELDS[k] ? this._label(k) : k} (${errText(this.t, this.errors[k])})`).join(", ") })
          : this.t("set.check"));
      }
    } catch (err) {
      this.ctx.toast(this.t("set.saveFail", { e: err?.message || err }));
    } finally {
      this.busy = false;
      this.render();
      this.host.querySelector(".f.bad")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }
}

const norm = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== "" && v != null && !(Array.isArray(v) && !v.length)).sort(([a], [b]) => a.localeCompare(b)));
