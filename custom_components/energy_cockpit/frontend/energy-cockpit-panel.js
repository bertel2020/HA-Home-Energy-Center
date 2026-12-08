// Energy Cockpit sidebar panel.
// Vanilla web component without a build step: HA passes `hass`, `narrow` and `panel`.
// Scaffold view: headline, cost line, sources -> house -> consumers. The transit-map
// renderer from the mockup replaces the station list in phase 1 (see docs/PLAN.md).

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class EnergyCockpitPanel extends HTMLElement {
  constructor() {
    super();
    this._data = null;
    this._error = null;
    this._unsub = null;
    this._subscribing = false;
    this._retry = 0;
    this._timer = null;
    this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._render();
    this._menu && (this._menu.hass = hass);
    // Subscribe once; failures retry on a timer, never on every hass update.
    if (!this._unsub && !this._subscribing && !this._timer && this.isConnected) this._subscribe();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this._menu && (this._menu.narrow = narrow);
  }

  set panel(_panel) {}

  connectedCallback() {
    if (this._hass && !this._unsub && !this._timer) this._subscribe();
  }

  disconnectedCallback() {
    if (this._unsub) this._unsub.then((u) => u()).catch(() => {});
    this._unsub = null;
    clearTimeout(this._timer);
    this._timer = null;
  }

  _subscribe() {
    this._subscribing = true;
    this._unsub = this._hass.connection.subscribeMessage(
      (msg) => { this._data = msg; this._error = null; this._retry = 0; this._update(); },
      { type: "energy_cockpit/subscribe" },
    );
    this._unsub
      .catch((err) => {
        this._error = err?.message || String(err);
        this._unsub = null;
        this._update();
        const wait = Math.min(60, 5 * 2 ** this._retry++) * 1000;
        this._timer = setTimeout(() => { this._timer = null; if (this.isConnected) this._subscribe(); }, wait);
      })
      .finally(() => { this._subscribing = false; });
  }

  _fmt(w, digits) {
    if (w == null) return "–";
    const lang = this._hass?.locale?.language || this._hass?.language || "de";
    if (Math.abs(w) >= 1000) return `${(w / 1000).toLocaleString(lang, { minimumFractionDigits: digits ?? 2, maximumFractionDigits: digits ?? 2 })} kW`;
    return `${Math.round(w).toLocaleString(lang)} W`;
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-height:100vh;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif)}
        header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:6px;height:var(--header-height,56px);padding:0 12px 0 4px;background:var(--app-header-background-color,var(--primary-background-color));color:var(--app-header-text-color,var(--primary-text-color));border-bottom:var(--app-header-border-bottom,1px solid var(--divider-color))}
        header h1{flex:1;margin:0 0 0 8px;font-size:20px;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .live{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--secondary-text-color)}
        .live i{width:9px;height:9px;border-radius:50%;background:var(--success-color,#43a047)}
        .live.warn i{background:var(--warning-color,#f9a825)}
        main{max-width:1240px;margin:0 auto;padding:24px max(16px,3vw)}
        h2{font-size:clamp(24px,3.2vw,34px);line-height:1.1;margin:0 0 6px;font-weight:700;max-width:28ch;text-wrap:balance}
        .lede{color:var(--secondary-text-color);margin:0 0 20px;max-width:62ch}
        .banner{padding:12px 16px;border-radius:12px;margin:0 0 16px;border:1px solid var(--warning-color,#f9a825);background:color-mix(in srgb,var(--warning-color,#f9a825) 14%,transparent)}
        .grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,auto) minmax(0,1fr);gap:24px;align-items:center}
        .col{display:grid;gap:10px}
        .st{display:grid;grid-template-columns:12px minmax(0,1fr) auto;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--divider-color)}
        .st i{width:12px;height:12px;border-radius:50%;border:3px solid var(--c,var(--primary-text-color));box-sizing:border-box}
        .st b{font-variant-numeric:tabular-nums;white-space:nowrap}
        .st small{display:block;color:var(--secondary-text-color);font-size:13px}
        .hub{border:3px solid var(--primary-text-color);border-radius:18px;padding:16px 22px;text-align:center;min-width:160px}
        .hub b{display:block;font-size:28px;font-variant-numeric:tabular-nums}
        .mix{display:flex;height:6px;border-radius:3px;overflow:hidden;margin:10px 0 6px;background:var(--divider-color)}
        .mix span{display:block}
        .mute{color:var(--secondary-text-color);font-size:13px}
        .empty{max-width:52ch}
        @media(max-width:760px){.grid{grid-template-columns:minmax(0,1fr)}.hub{justify-self:center}}
      </style>
      <header><span id="menu"></span><h1>Energy Cockpit</h1><div class="live" id="live" role="status"><i aria-hidden="true"></i><span>verbinde …</span></div></header>
      <main id="main"><p class="lede">Warte auf die ersten Werte …</p></main>`;
    // ha-menu-button is provided by the HA frontend; it opens the sidebar on narrow screens.
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this.shadowRoot.getElementById("menu").replaceWith(menu);
    this._menu = menu;
  }

  _update() {
    const main = this.shadowRoot.getElementById("main");
    const live = this.shadowRoot.getElementById("live");
    if (!main) return;
    if (this._error) {
      live.classList.add("warn");
      live.lastElementChild.textContent = "keine Verbindung";
      main.innerHTML = `<div class="empty"><h2>Das Cockpit bekommt gerade keine Daten</h2><p class="lede">${esc(this._error)}. Prüfe unter Einstellungen › Geräte & Dienste, ob Energy Cockpit eingerichtet und geladen ist.</p></div>`;
      return;
    }
    const d = this._data;
    if (d && d.loaded === false) {
      live.classList.add("warn");
      live.lastElementChild.textContent = "wird geladen";
      main.innerHTML = `<div class="empty"><h2>Energy Cockpit startet gerade neu</h2><p class="lede">Nach einer Änderung der Zuordnung dauert das ein paar Sekunden. Ist es nicht eingerichtet, findest du es unter Einstellungen › Geräte &amp; Dienste.</p></div>`;
      return;
    }
    const s = d?.snapshot;
    if (!s) return;
    const stale = (d.stale || []).length > 0 || s.warnings.includes("grid_unavailable");
    live.classList.toggle("warn", stale);
    live.lastElementChild.textContent = stale ? "Netz: keine Daten" : `Stand ${new Date(d.updated).toLocaleTimeString(this._hass?.language || "de", { hour: "2-digit", minute: "2-digit" })}`;

    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    const pct = (v) => Math.round(v * 100);
    let head;
    if (s.house == null) head = "Ohne Netzzähler lässt sich der Hausverbrauch gerade nicht berechnen";
    else if (s.grid_export > 0) head = `Das Haus speist ${this._fmt(s.grid_export)} ein und deckt sich komplett selbst`;
    else if (s.grid_import > 0) head = `Das Haus zieht ${this._fmt(s.grid_import)} aus dem Netz, die Sonne deckt ${pct(mix.sun)} %`;
    else head = `Das Haus versorgt sich gerade selbst mit ${this._fmt(s.house)}`;
    const cost = d.cost_rate == null ? "" : d.cost_rate >= 0
      ? `Netzbezug kostet gerade <b>${esc(d.cost_rate.toLocaleString("de", { style: "currency", currency: "EUR" }))} pro Stunde</b>.`
      : `Die Einspeisung bringt gerade <b>${esc((-d.cost_rate).toLocaleString("de", { style: "currency", currency: "EUR" }))} pro Stunde</b>.`;

    const row = (name, sub, w, color) => `<div class="st" style="--c:${color}"><i></i><span>${esc(name)}${sub ? `<small>${esc(sub)}</small>` : ""}</span><b>${esc(this._fmt(w))}</b></div>`;
    const sources = [
      row("Netz", s.grid_export > 0 ? "Einspeisung" : "Bezug", s.grid_export > 0 ? s.grid_export : s.grid_import, s.grid_export > 0 ? "var(--energy-grid-return-color,#8353d1)" : "var(--energy-grid-consumption-color,#488fc2)"),
      ...d.sources.pv.map((p) => row(p.name, "PV", p.w, "var(--energy-solar-color,#ff9800)")),
      d.sources.battery ? row(d.sources.battery.name, d.sources.battery.soc != null ? `${Math.round(d.sources.battery.soc)} %` : "", s.battery_discharge || -s.battery_charge, "var(--energy-battery-out-color,#4db6ac)") : "",
    ].join("");
    const loads = [
      ...d.consumers.map((c) => row(c.name, "", c.w, "var(--primary-text-color)")),
      d.ev ? row(d.ev.name, d.ev.soc != null ? `Auto ${Math.round(d.ev.soc)} %` : "", d.ev.w, "var(--ec-ev-color,#43a047)") : "",
      s.rest != null ? row("Nicht erfasst", "Rest zum Hausverbrauch", s.rest, "var(--secondary-text-color)") : "",
    ].join("");

    main.innerHTML = `
      ${stale ? `<div class="banner" role="status"><strong>Der Netzzähler liefert gerade keine Werte.</strong> ${s.estimated ? "Der Hausverbrauch kommt aus dem Hauszähler, die Herkunft ist geschätzt." : ""}</div>` : ""}
      <h2>${esc(head)}</h2>
      <p class="lede">${cost}</p>
      <div class="grid">
        <div class="col" aria-label="Quellen">${sources}</div>
        <div class="hub" role="img" aria-label="Haus ${esc(this._fmt(s.house))}, ${pct(mix.sun)} Prozent Sonne, ${pct(mix.battery)} Prozent Akku, ${pct(mix.grid)} Prozent Netz">
          <span class="mute">Haus</span><b>${esc(this._fmt(s.house))}</b>
          <div class="mix"><span style="width:${pct(mix.sun)}%;background:var(--energy-solar-color,#ff9800)"></span><span style="width:${pct(mix.battery)}%;background:var(--energy-battery-out-color,#4db6ac)"></span><span style="width:${pct(mix.grid)}%;background:var(--energy-grid-consumption-color,#488fc2)"></span></div>
          <span class="mute">${s.self_sufficiency == null ? "Herkunft unbekannt" : `${pct(s.self_sufficiency)} % Autarkie`}</span>
        </div>
        <div class="col" aria-label="Verbraucher">${loads}</div>
      </div>`;
  }
}

if (!customElements.get("energy-cockpit-panel")) customElements.define("energy-cockpit-panel", EnergyCockpitPanel);
