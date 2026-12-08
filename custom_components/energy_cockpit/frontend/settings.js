// Settings page of the panel: the whole role mapping, saved through energy_cockpit/config/set.
// The server validates again (units, existence) and reloads the entry; this page only offers
// fitting entities, hides fields that do not apply yet and keeps explanations behind "i" buttons.

import { esc, info, uiIcon } from "./ui.js";

const POWER_UNITS = ["W", "kW", "MW"];
const PRICE_UNITS = ["eur/kwh", "€/kwh", "ct/kwh", "cent/kwh", "c/kwh", "eur/mwh", "€/mwh"];
const unitOf = (st) => String(st?.attributes?.unit_of_measurement ?? "");
const own = (id) => id.includes("energy_cockpit");

// Which entities a picker offers.
const KINDS = {
  power: (id, st) => id.startsWith("sensor.") && POWER_UNITS.includes(unitOf(st)) && !own(id),
  soc: (id, st) => id.startsWith("sensor.") && (unitOf(st) === "%" || st.attributes.device_class === "battery"),
  price: (id, st) => id.startsWith("sensor.") && PRICE_UNITS.includes(unitOf(st).replace(/\s/g, "").toLowerCase()),
  target: (id) => /^(number|input_number|sensor)\./.test(id) && !own(id),
  mode: (id) => /^(select|input_select)\./.test(id),
  binary: (id) => id.startsWith("binary_sensor.") && !own(id),
};

// adv: behind "Weitere Optionen"; when: only shown once that field has a value; unless: hidden once it has one.
const SECTIONS = [
  { id: "grid", title: "Netz", icon: "grid", fields: [
    { k: "grid_power", kind: "power", label: "Netzzähler", req: true, help: "Misst, was zwischen Haus und Netz fließt. Positiv bei Bezug aus dem Netz." },
    { k: "grid_invert", t: "bool", label: "Einspeisung zählt positiv", help: "Einschalten, wenn dein Zähler Einspeisung als positiven Wert meldet." },
    { k: "house_power", kind: "power", label: "Hauszähler", adv: true, help: "Ein zweiter Zähler für das ganze Haus. Springt ein, wenn der Netzzähler ausfällt, und dient zur Plausibilitätsprüfung." },
    { k: "stale_minutes", t: "num", unit: "min", min: 0, max: 60, step: 1, def: 0, label: "Netzzähler offline nach", adv: true, help: "Nur sinnvoll, wenn der Zähler regelmäßig meldet, auch bei gleichem Wert. <strong>0</strong> schaltet die Prüfung aus." },
  ] },
  { id: "sources", title: "Sonne & Akku", icon: "sun", fields: [
    { k: "pv_power", kind: "power", multi: true, label: "PV-Anlagen", help: "Ein Sensor pro Wechselrichter oder Balkonkraftwerk." },
    { k: "battery_power", kind: "power", label: "Hausakku", help: "Leistung des Akkus. Positiv, solange er das Haus versorgt." },
    { k: "battery_soc", kind: "soc", label: "Ladestand", when: "battery_power" },
    { k: "battery_capacity", t: "num", unit: "kWh", min: 0.1, max: 250, step: 0.1, label: "Nutzbare Kapazität", when: "battery_power", help: "Nötig für den Füllstand in der Prognose." },
    { k: "battery_reserve", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 10, label: "Reserve", when: "battery_power", help: "Unter diesen Füllstand wird der Akku nicht entladen, auch nicht in der Prognose." },
    { k: "battery_invert", t: "bool", label: "Laden zählt positiv", when: "battery_power", adv: true, help: "Einschalten, wenn dein Akku Laden als positiven Wert meldet." },
  ] },
  { id: "car", title: "Auto & Wallbox", icon: "car", fields: [
    { k: "ev_power", kind: "power", label: "Wallbox-Leistung" },
    { k: "ev_soc", kind: "soc", label: "Ladestand des Autos", when: "ev_power" },
    { k: "ev_capacity", t: "num", unit: "kWh", min: 1, max: 250, step: 0.1, label: "Akkugröße", when: "ev_power" },
    { k: "ev_connected", kind: "binary", label: "Eingesteckt", when: "ev_power" },
    { k: "ev_mode_entity", kind: "mode", label: "Lademodus", when: "ev_power", help: "Eine Auswahl-Entität, zum Beispiel der evcc-Modus. Admins können ihn dann im Panel umschalten." },
    { k: "ev_target_entity", kind: "target", label: "Ladeziel aus Entität", when: "ev_power", help: "Zum Beispiel das Limit von evcc. Hat Vorrang vor dem festen Ladeziel." },
    { k: "ev_target", t: "num", unit: "%", min: 0, max: 100, step: 1, def: 80, label: "Festes Ladeziel", when: "ev_power", unless: "ev_target_entity" },
    { k: "ev_max_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 11, label: "Maximale Ladeleistung", when: "ev_power", adv: true },
    { k: "ev_min_pv_kw", t: "num", unit: "kW", min: 0.5, max: 50, step: 0.1, def: 1.4, label: "Mindestüberschuss", when: "ev_power", adv: true, help: "Die meisten Wallboxen brauchen mindestens 6 A auf einer Phase, also etwa 1,4 kW." },
    { k: "ev_consumption", t: "num", unit: "kWh/100 km", min: 5, max: 50, step: 0.5, def: 20, label: "Verbrauch", when: "ev_power", adv: true, help: "Für die Reichweite in km." },
  ] },
  { id: "loads", title: "Verbraucher", icon: "plug", fields: [
    { k: "consumers", kind: "power", multi: true, label: "Geräte mit eigenem Zähler", help: "Jedes Gerät bekommt eine eigene Kachel. Was übrig bleibt, erscheint als „Nicht erfasst“." },
  ] },
  { id: "tariff", title: "Tarif", icon: "euro", fields: [
    { k: "price_entity", kind: "price", label: "Preis-Sensor", help: "Ein Sensor in ct/kWh, EUR/kWh oder EUR/MWh. Ersetzt den festen Preis." },
    { k: "price", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 30, label: "Fester Strompreis", unless: "price_entity" },
    { k: "feed_in", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 8, label: "Einspeisevergütung" },
    { k: "dynamic_price_entity", kind: "price", label: "Börsenpreis zum Vergleich", adv: true, help: "Zum Beispiel ein EPEX-Spot-Sensor. Dann zeigt die Bilanz, was ein dynamischer Tarif gekostet hätte." },
    { k: "dynamic_surcharge", t: "num", unit: "ct/kWh", min: 0, max: 200, step: 0.01, def: 20, label: "Aufschlag auf den Börsenpreis", when: "dynamic_price_entity", adv: true, help: "Netzentgelte, Steuern und Marge pro kWh zusätzlich zum Börsenpreis." },
  ] },
];
const FIELDS = Object.fromEntries(SECTIONS.flatMap((s) => s.fields.map((f) => [f.k, { ...f, section: s.id }])));

const ERRORS = {
  entity_not_found: "Diese Entität gibt es nicht (mehr).",
  invalid_unit: "Braucht die Einheit W, kW oder MW.",
  invalid_price_unit: "Braucht eine Preiseinheit wie ct/kWh, EUR/kWh oder EUR/MWh.",
  same_as_grid: "Wähle einen anderen Zähler als den Netzzähler.",
  required: "Bitte auswählen.",
  invalid: "Wert liegt außerhalb des erlaubten Bereichs.",
};

export const SETTINGS_STYLE = `
.set{max-width:880px;margin:0 auto;display:grid;gap:16px}
.set .intro{display:flex;align-items:center;gap:10px;margin:0 0 4px}
.set .intro h2{margin:0;font-size:24px;font-weight:700;flex:1}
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
.chip .tx small{font-size:12px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip .val{font-family:var(--mono);font-size:13px;color:var(--mute);white-space:nowrap}
.add{align-self:flex-start}
.num{display:flex;align-items:center;min-height:48px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);padding:0 12px;gap:8px}
.num:focus-within{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.num input{flex:1;min-width:0;border:0;outline:0;background:transparent;color:var(--ink);font:500 16px var(--mono);font-variant-numeric:tabular-nums;padding:8px 0}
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
   * @param {object} ctx  { hass(), icon(k), toast(text), onSaved() }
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
    this._outside = (e) => { if (this.openKey && !e.composedPath().some((n) => n.classList?.contains("ep"))) this._close(); };
    host.getRootNode().addEventListener("pointerdown", this._outside);
  }

  get hass() { return this.ctx.hass(); }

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
  }

  get dirty() {
    return !!this.draft && JSON.stringify(norm(this.draft)) !== JSON.stringify(norm(this.saved || {}));
  }

  // ---------- rendering ----------

  render() {
    const h = this.host;
    if (!this.hass?.user?.is_admin) {
      h.innerHTML = `<div class="set"><div class="card ro">Die Einstellungen können nur Admins ändern.</div></div>`;
      return;
    }
    if (this.loadError) {
      h.innerHTML = `<div class="set"><div class="card ro">Die Einstellungen ließen sich nicht laden: ${esc(this.loadError)}</div></div>`;
      return;
    }
    if (!this.draft) { h.innerHTML = `<div class="set"><div class="card ro">Lade Einstellungen …</div></div>`; return; }
    const scroll = h.querySelector(".ep-pop ul")?.scrollTop;
    h.innerHTML = `<div class="set">
      <div class="intro"><h2>Einstellungen</h2>${info("Ordne hier deine Zähler und Sensoren den Rollen zu. Nach dem Speichern lädt das Cockpit kurz neu. Beim Speichern prüft Home Assistant Einheit und Existenz jeder Entität.", "Über die Einstellungen")}</div>
      ${SECTIONS.map((s) => this._section(s)).join("")}
      ${this.dirty || this.busy ? `<div class="savebar" role="region" aria-label="Ungespeicherte Änderungen"><span>${this.busy ? "Speichere …" : "Ungespeicherte Änderungen"}</span><button type="button" class="btn" data-act="reset"${this.busy ? " disabled" : ""}>Verwerfen</button><button type="button" class="btn primary" data-act="save"${this.busy ? " disabled" : ""}>${uiIcon("check", 18)}Speichern</button></div>` : ""}
    </div>`;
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
      <div class="shead" style="--c:var(--${color})"><span class="sic">${this.ctx.icon(s.icon)}</span><h3 id="sh-${s.id}">${esc(s.title)}</h3><small>${esc(this._summary(s))}</small></div>
      <div class="fields">${main.map((f) => this._field(f)).join("")}
      ${adv.length ? `<details class="adv"${advErr || this._advOpen?.[s.id] ? " open" : ""} data-sec="${s.id}"><summary>Weitere Optionen ${uiIcon("chev", 16)}</summary><div class="fields">${adv.map((f) => this._field(f)).join("")}</div></details>` : ""}
      </div></section>`;
  }

  _summary(s) {
    const d = this.draft, n = (k) => (d[k] || []).length;
    if (s.id === "grid") return d.grid_power ? "eingerichtet" : "Netzzähler fehlt";
    if (s.id === "sources") return [n("pv_power") ? `${n("pv_power")} PV` : "", d.battery_power ? "Akku" : ""].filter(Boolean).join(" · ") || "optional";
    if (s.id === "car") return d.ev_power ? "eingerichtet" : "optional";
    if (s.id === "loads") return n("consumers") ? `${n("consumers")} Geräte` : "optional";
    return d.price_entity ? "Preis-Sensor" : `${fmtNum(d.price ?? 30)} ct/kWh`;
  }

  _visible(f) {
    const d = this.draft;
    if (f.when && !d[f.when]) return false;
    if (f.unless && d[f.unless]) return false;
    return true;
  }

  _field(f) {
    const err = this.errors[f.k];
    const label = `<span class="fl" id="fl-${f.k}">${esc(f.label)}${f.req ? '<em aria-hidden="true">*</em>' : ""}${f.help ? info(f.help, `Hilfe: ${f.label}`) : ""}</span>`;
    let ctl;
    if (f.t === "bool") {
      const on = !!this.draft[f.k];
      ctl = `<button type="button" class="sw" role="switch" aria-checked="${on}" data-sw="${f.k}" aria-labelledby="fl-${f.k}"><i></i>${on ? "An" : "Aus"}</button>`;
    } else if (f.t === "num") {
      const v = this.draft[f.k] ?? f.def ?? "";
      ctl = `<label class="num"><input type="number" inputmode="decimal" data-num="${f.k}" min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}" aria-labelledby="fl-${f.k}"${err ? ` aria-invalid="true" aria-describedby="fe-${f.k}"` : ""}><span>${esc(f.unit)}</span></label>`;
    } else if (f.multi) {
      const ids = this.draft[f.k] || [];
      ctl = `<div class="chips" role="list" aria-labelledby="fl-${f.k}">${ids.map((id) => `<div class="chip" role="listitem">${this._ent(id)}<button type="button" class="ib" data-rm="${f.k}" data-id="${esc(id)}" aria-label="${esc(this._name(id))} entfernen">${uiIcon("close", 18)}</button></div>`).join("")}</div>`
        + `<div class="ep">${this.openKey === f.k ? this._pop(f) : ""}<button type="button" class="btn add" data-open="${f.k}" aria-expanded="${this.openKey === f.k}">${uiIcon("plus", 18)}Hinzufügen</button></div>`;
    } else {
      const id = this.draft[f.k];
      ctl = `<div class="ep${id ? " has" : ""}"><button type="button" class="ep-field" data-open="${f.k}" aria-haspopup="listbox" aria-expanded="${this.openKey === f.k}" aria-labelledby="fl-${f.k}"${err ? ` aria-describedby="fe-${f.k}"` : ""}>`
        + (id ? this._ent(id) : `<span class="ph">Auswählen …</span>`) + `<span class="chev">${uiIcon("chev", 18)}</span></button>`
        + (id && !f.req ? `<button type="button" class="ib clr" data-clr="${f.k}" aria-label="${esc(f.label)} leeren">${uiIcon("close", 16)}</button>` : "")
        + (this.openKey === f.k ? this._pop(f) : "") + "</div>";
    }
    return `<div class="f${err ? " bad" : ""}${f.multi ? " wide" : ""}">${label}${ctl}${err ? `<span class="ferr" id="fe-${f.k}">${esc(ERRORS[err] || err)}</span>` : ""}</div>`;
  }

  _name(id) {
    return this.hass.states[id]?.attributes?.friendly_name || id;
  }

  _val(id) {
    const st = this.hass.states[id];
    if (!st) return "fehlt";
    if (st.state === "unavailable" || st.state === "unknown") return "–";
    const u = unitOf(st), n = Number(st.state);
    return Number.isFinite(n) ? `${n.toLocaleString(this.hass.locale?.language || "de", { maximumFractionDigits: 2 })}${u ? ` ${u}` : ""}` : st.state;
  }

  _ent(id) {
    return `<span class="tx"><b>${esc(this._name(id))}</b><small>${esc(id)}</small></span><span class="val">${esc(this._val(id))}</span>`;
  }

  _options(f) {
    const q = this.q.trim().toLowerCase(), taken = new Set(f.multi ? this.draft[f.k] || [] : []);
    const ok = KINDS[f.kind];
    const list = Object.entries(this.hass.states)
      .filter(([id, st]) => ok(id, st) && !taken.has(id))
      .filter(([id, st]) => !q || id.toLowerCase().includes(q) || String(st.attributes.friendly_name || "").toLowerCase().includes(q))
      .map(([id]) => id);
    list.sort((a, b) => this._name(a).localeCompare(this._name(b)));
    return list.slice(0, 80);
  }

  _pop(f) {
    const opts = this._options(f);
    this._opts = opts;
    this.active = Math.min(this.active, Math.max(0, opts.length - 1));
    return `<div class="ep-pop"><div class="sb">${uiIcon("search", 18)}<input type="search" data-q="${f.k}" value="${esc(this.q)}" placeholder="Suchen …" aria-label="${esc(f.label)} suchen" role="combobox" aria-expanded="true" aria-controls="lb-${f.k}" aria-activedescendant="${opts.length ? `op-${this.active}` : ""}" autocomplete="off"></div>`
      + (opts.length
        ? `<ul role="listbox" id="lb-${f.k}" aria-label="${esc(f.label)}">${opts.map((id, i) => `<li role="option" id="op-${i}" data-pick="${esc(id)}" aria-selected="${i === this.active}">${this._ent(id)}</li>`).join("")}</ul>`
        : `<p class="none">Keine passende Entität${this.q ? ` für „${esc(this.q)}“` : ""}.</p>`) + "</div>";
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
    if (d.open) {
      if (this.openKey === d.open) { this._close(); return; }
      this.openKey = d.open; this.q = ""; this.active = 0; this._focusPick = true; this.render(); return;
    }
    if (d.pick) { this._focusPick = true; this._pick(d.pick); return; }
    if (d.clr) { this._set(d.clr, null); this.render(); return; }
    if (d.rm) { this._set(d.rm, (this.draft[d.rm] || []).filter((x) => x !== d.id)); this.render(); return; }
    if (d.sw) { this._set(d.sw, !this.draft[d.sw]); if (!this.draft[d.sw]) this.draft[d.sw] = false; this.render(); this.host.querySelector(`[data-sw="${d.sw}"]`)?.focus(); return; }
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
    // Hidden fields do not apply (no battery, no car, price from a sensor): leave them out, so a
    // stale entity there cannot block saving with an error nobody can see.
    const out = {};
    for (const [k, v] of Object.entries(this.draft)) if (FIELDS[k] && this._visible(FIELDS[k])) out[k] = v;
    for (const f of Object.values(FIELDS)) if (f.t === "num" && out[f.k] == null && f.def != null && this._visible(f)) out[f.k] = f.def;
    this.busy = true;
    this.render();
    try {
      const r = await this.hass.callWS({ type: "energy_cockpit/config/set", config: out });
      if (r.ok) {
        this.saved = structuredClone(out);
        this.draft = structuredClone(out);
        this.errors = {};
        this.ctx.toast(r.changed ? "Gespeichert. Das Cockpit lädt neu." : "Keine Änderung.");
        this.ctx.onSaved?.();
      } else {
        this.errors = r.errors || {};
        const unseen = Object.keys(this.errors).filter((k) => !FIELDS[k] || !this._visible(FIELDS[k]));
        this.ctx.toast(unseen.length
          ? `Nicht gespeichert: ${unseen.map((k) => `${FIELDS[k]?.label || k} (${ERRORS[this.errors[k]] || this.errors[k]})`).join(", ")}`
          : "Bitte die markierten Felder prüfen.");
      }
    } catch (err) {
      this.ctx.toast(`Speichern fehlgeschlagen: ${err?.message || err}`);
    } finally {
      this.busy = false;
      this.render();
      this.host.querySelector(".f.bad")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }
}

const norm = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== "" && v != null && !(Array.isArray(v) && !v.length)).sort(([a], [b]) => a.localeCompare(b)));
const fmtNum = (v) => Number(v).toLocaleString("de", { maximumFractionDigits: 2 });
