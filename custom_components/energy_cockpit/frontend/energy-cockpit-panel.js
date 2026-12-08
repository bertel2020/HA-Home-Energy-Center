// Energy Cockpit sidebar panel.
// Vanilla web component without a build step: HA passes `hass`, `narrow` and `panel`.
// Live data arrives as a websocket push (energy_cockpit/subscribe); the transit map
// itself lives in flow-map.js and is loaded with the same cache-busting query as this file.

const { FlowMap } = await import(new URL(`./flow-map.js${new URL(import.meta.url).search}`, import.meta.url));

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const PAUSE_KEY = "energy-cockpit-trains-paused";
const CAP = { vertical: 5, horizontal: 8 };

class EnergyCockpitPanel extends HTMLElement {
  constructor() {
    super();
    this._data = null;
    this._error = null;
    this._unsub = null;
    this._subscribing = false;
    this._retry = 0;
    this._timer = null;
    this._map = null;
    this._paused = localStorage.getItem(PAUSE_KEY) === "1";
    this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._render();
    if (this._menu) this._menu.hass = hass;
    // Subscribe once; failures retry on a timer, never on every hass update.
    if (!this._unsub && !this._subscribing && !this._timer && this.isConnected) this._subscribe();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  set panel(_panel) {}

  connectedCallback() {
    if (this._hass && !this._unsub && !this._timer) this._subscribe();
    if (this._data) this._update();
  }

  disconnectedCallback() {
    if (this._unsub) this._unsub.then((u) => u()).catch(() => {});
    this._unsub = null;
    clearTimeout(this._timer);
    this._timer = null;
    this._map?.destroy();
    this._map = null;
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

  get _lang() {
    return this._hass?.locale?.language || this._hass?.language || "de";
  }

  _fmt(w, digits) {
    if (w == null) return "–";
    if (Math.abs(w) >= 1000) return `${(w / 1000).toLocaleString(this._lang, { minimumFractionDigits: digits ?? 2, maximumFractionDigits: digits ?? 2 })} kW`;
    return `${Math.round(w).toLocaleString(this._lang)} W`;
  }

  _money(eur) {
    if (Math.abs(eur) < 1) return `${Math.round(eur * 100).toLocaleString(this._lang)} ct`;
    return eur.toLocaleString(this._lang, { style: "currency", currency: "EUR" });
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-height:100vh;
          --bg:var(--primary-background-color,#fff);--ink:var(--primary-text-color,#141414);--mute:var(--secondary-text-color,#5b6270);--rule:var(--divider-color,#e2e4e9);--accent:var(--primary-color,#03a9f4);
          --pv:var(--energy-solar-color,#ff9800);--grid:var(--energy-grid-consumption-color,#488fc2);--ret:var(--energy-grid-return-color,#8353d1);
          --bat-in:var(--energy-battery-in-color,#f06292);--bat:var(--energy-battery-out-color,#4db6ac);--ev:var(--ec-ev-color,#43a047);
          --idle:color-mix(in srgb,var(--mute) 45%,var(--bg));--warnc:var(--warning-color,#f9a825);
          background:var(--bg);color:var(--ink);font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif)}
        header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:6px;height:var(--header-height,56px);padding:0 12px 0 4px;background:var(--app-header-background-color,var(--bg));color:var(--app-header-text-color,var(--ink));border-bottom:var(--app-header-border-bottom,1px solid var(--rule))}
        header h1{flex:1;margin:0 0 0 8px;font-size:20px;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .live{display:flex;align-items:center;gap:8px;font-size:14px;white-space:nowrap}
        .live i{width:9px;height:9px;border-radius:50%;background:var(--success-color,#43a047)}
        .live.warn i{background:var(--warnc)}
        main{max-width:1240px;margin:0 auto;padding:24px max(16px,3vw) 48px}
        h2{font-size:clamp(24px,3.2vw,34px);line-height:1.12;margin:0 0 8px;font-weight:700;max-width:30ch;text-wrap:balance}
        .lede{color:var(--mute);margin:0 0 12px;max-width:62ch;line-height:1.5}
        .kpis{margin:0 0 8px;font-size:15px;color:var(--mute);max-width:62ch}.kpis b{color:var(--ink);font-variant-numeric:tabular-nums}
        .banner{padding:12px 16px;border-radius:12px;margin:0 0 16px;border:1px solid color-mix(in srgb,var(--warnc) 55%,transparent);background:color-mix(in srgb,var(--warnc) 16%,var(--bg));max-width:72ch}
        .hint{padding:12px 16px;border-radius:12px;margin:0 0 16px;border:1px solid var(--rule);max-width:72ch}
        a{color:var(--accent)}
        #map{width:100%;margin:8px 0 0;overflow:hidden}
        #map svg{display:block;font-family:inherit;fill:var(--ink)}
        .ln{transition:opacity .25s}
        .st{cursor:pointer;outline:none}
        .st:focus-visible .ring{stroke:var(--accent);stroke-width:3}
        .pulse{animation:pl 1.6s ease-out infinite;transform-box:fill-box;transform-origin:center}
        @keyframes pl{from{opacity:.9;transform:scale(.7)}to{opacity:0;transform:scale(1.5)}}
        @media(prefers-reduced-motion:reduce){.pulse{animation:none;opacity:0}.ln{transition:none}}
        .legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:8px 0 0;padding:0;list-style:none;font-size:14px;color:var(--mute)}
        .legend li{display:flex;align-items:center;gap:8px}.legend i{width:22px;height:6px;border-radius:3px;background:var(--c)}
        .tools{display:flex;flex-wrap:wrap;gap:8px 20px;margin:10px 0 0}
        .lnk{font:inherit;font-weight:600;color:var(--accent);background:none;border:0;padding:4px 0;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
        :focus-visible{outline:2px solid var(--accent);outline-offset:2px}
        table{border-collapse:collapse;width:100%;max-width:760px;margin:12px 0 4px;font-variant-numeric:tabular-nums}
        th,td{padding:8px 10px;border-bottom:1px solid var(--rule);text-align:right;font-weight:400}
        th:first-child,td:first-child{text-align:left;padding-left:0}
        thead th{color:var(--mute);font-size:14px}tbody th{font-weight:600}
        tbody small{display:block;color:var(--mute);font-weight:400;font-size:13px}
        .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
        .empty{max-width:56ch}
      </style>
      <header><span id="menu"></span><h1>Energy Cockpit</h1><div class="live" id="live" role="status"><i aria-hidden="true"></i><span>verbinde …</span></div></header>
      <main>
        <div id="msg"><p class="lede">Warte auf die ersten Werte …</p></div>
        <section id="view" hidden>
          <div id="banner"></div>
          <h2 id="head"></h2>
          <p class="kpis" id="kpis"></p>
          <p class="lede" id="lede"></p>
          <div id="hint"></div>
          <div id="map"></div>
          <ul class="legend" aria-label="Farben">
            <li><i style="--c:var(--pv)"></i>Sonne</li><li><i style="--c:var(--bat)"></i>Akku entlädt</li><li><i style="--c:var(--bat-in)"></i>Akku lädt</li>
            <li><i style="--c:var(--grid)"></i>Netzbezug</li><li><i style="--c:var(--ret)"></i>Einspeisung</li><li><i style="--c:var(--ev)"></i>Auto</li>
          </ul>
          <div class="tools">
            <button class="lnk" type="button" id="tabbtn" aria-expanded="false" aria-controls="tab">Als Tabelle zeigen</button>
            <button class="lnk" type="button" id="motbtn" aria-pressed="false">Züge anhalten</button>
          </div>
          <div id="tab" hidden></div>
        </section>
      </main>`;
    // ha-menu-button is provided by the HA frontend; it opens the sidebar on narrow screens.
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this.shadowRoot.getElementById("menu").replaceWith(menu);
    this._menu = menu;

    const $ = (id) => this.shadowRoot.getElementById(id);
    $("tabbtn").addEventListener("click", () => {
      const open = $("tab").hidden;
      $("tab").hidden = !open;
      $("tabbtn").setAttribute("aria-expanded", open);
      $("tabbtn").textContent = open ? "Tabelle ausblenden" : "Als Tabelle zeigen";
      if (open) this._renderTable();
    });
    const mot = $("motbtn");
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) mot.hidden = true;
    const syncMot = () => { mot.setAttribute("aria-pressed", this._paused); mot.textContent = this._paused ? "Züge fahren lassen" : "Züge anhalten"; };
    syncMot();
    mot.addEventListener("click", () => {
      this._paused = !this._paused;
      localStorage.setItem(PAUSE_KEY, this._paused ? "1" : "0");
      this._map?.setPaused(this._paused);
      syncMot();
    });
  }

  // ---------- model for the map and the table ----------

  _stations(vertical) {
    const d = this._data, s = d.snapshot, fmt = (w) => this._fmt(w);
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    // Without a grid meter the grid share is only estimated: grey lines, no trains.
    const gridNa = s.estimated || s.grid_import == null;
    const pvKeys = d.sources.pv.map((_, i) => `pv${i}`);
    const share = (part, total) => (total > 0 ? part / total : 0);
    const sources = [];

    d.sources.pv.forEach((p, i) => {
      const w = p.w ?? 0;
      sources.push({ k: pvKeys[i], label: p.name, sub: "Sonne", value: w, na: p.w == null, c: "pv", icon: "sun", dir: "in",
        lanes: [{ c: "pv", w, share: 1, title: `${p.name} → Haus: ${fmt(w)}`, tags: [] }] });
    });

    const bat = d.sources.battery;
    if (bat) {
      const soc = bat.soc != null ? ` ${Math.round(bat.soc)} %` : "";
      const charging = s.battery_charge > 0;
      const v = charging ? s.battery_charge : s.battery_discharge;
      const lanes = charging
        ? [{ c: "pv", w: s.pv_to_battery, share: share(s.pv_to_battery, v), title: `Sonne → Akku: ${fmt(s.pv_to_battery)}`, tags: pvKeys },
           { c: "grid", w: s.grid_to_battery, share: share(s.grid_to_battery, v), title: `Netz → Akku: ${fmt(s.grid_to_battery)}`, tags: ["grid"] }]
        : [{ c: "bat", w: s.battery_discharge, share: 1, title: `Akku → Haus: ${fmt(s.battery_discharge)}`, tags: [] }];
      sources.push({ k: "bat", label: `Akku${soc}`, sub: charging ? "lädt" : v > 0 ? "entlädt" : "Ruhe", value: v, c: charging ? "bat-in" : "bat", icon: "bat", dir: charging ? "out" : "in", lanes });
    }

    const exp = s.grid_export > 0;
    const price = (eur) => (eur == null ? "" : `, ${(eur * 100).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct/kWh`);
    sources.push({
      k: "grid", label: "Netz", na: gridNa, icon: "grid",
      sub: gridNa ? "Zähler offline" : exp ? `Einspeisung${price(d.feed_in)}` : s.grid_import > 0 ? `Bezug${price(d.price)}` : "kein Austausch",
      value: exp ? s.grid_export : s.grid_import ?? 0, c: exp ? "ret" : "grid", dir: exp ? "out" : "in",
      lanes: exp
        ? [{ c: "pv", w: s.pv_to_grid, share: share(s.pv_to_grid, s.grid_export), title: `Sonne → Netz: ${fmt(s.pv_to_grid)}`, tags: pvKeys },
           { c: "bat", w: s.battery_to_grid, share: share(s.battery_to_grid, s.grid_export), title: `Akku → Netz: ${fmt(s.battery_to_grid)}`, tags: ["bat"] }]
        : [{ c: "grid", w: s.grid_import ?? 0, share: 1, na: gridNa, title: gridNa ? "Netz → Haus: geschätzt" : `Netz → Haus: ${fmt(s.grid_import)}`, tags: [] }],
    });

    // Consumers carry one lane per origin, in the proportions of the house mix.
    const origin = (name, w, na) => [
      { c: "pv", s: mix.sun, tags: pvKeys, n: "Sonne" },
      { c: "bat", s: mix.battery, tags: ["bat"], n: "Akku" },
      { c: "grid", s: mix.grid, tags: ["grid"], n: "Netz", na: gridNa },
    ].filter((l) => l.s > 0.01).map((l) => ({ c: l.c, w: w * l.s, share: l.s, na: l.na || na, tags: l.tags, title: `${l.n} → ${name}: ${l.na ? "geschätzt" : fmt(w * l.s)}` }));
    let consumers = d.consumers.map((c, i) => ({ k: `c${i}`, label: c.name, value: c.w ?? 0, na: c.w == null, icon: "plug", c: "ink", lanes: origin(c.name, c.w ?? 0, c.w == null) }));

    // Narrow screens and long lists: the smallest consumers move into one "Weitere" station.
    const fixed = (d.ev ? 1 : 0) + (s.rest != null ? 1 : 0);
    const cap = (vertical ? CAP.vertical : CAP.horizontal) - fixed;
    if (consumers.length > cap) {
      const keep = new Set([...consumers].sort((a, b) => b.value - a.value).slice(0, Math.max(0, cap - 1)).map((c) => c.k));
      const kept = consumers.filter((c) => keep.has(c.k)), rest = consumers.filter((c) => !keep.has(c.k));
      const w = rest.reduce((a, c) => a + c.value, 0);
      kept.push({ k: "more", label: `Weitere (${rest.length})`, short: "Weitere", sub: rest.map((c) => c.label).join(", "), value: w, icon: "dots", c: "ink", lanes: origin("Weitere", w, false), members: rest });
      consumers = kept;
    }
    if (d.ev) {
      const w = d.ev.w ?? 0, soc = d.ev.soc != null ? `Auto ${Math.round(d.ev.soc)} %` : "Auto";
      consumers.push({ k: "ev", label: d.ev.name, short: "Wallbox", sub: w > 0 ? `${soc}, lädt` : soc, value: w, na: d.ev.w == null, icon: "car", c: "ev", pulse: true, lanes: origin(d.ev.name, w, d.ev.w == null) });
    }
    if (s.rest != null) consumers.push({ k: "rest", label: "Nicht erfasst", short: "Rest", sub: "ohne eigenen Zähler", value: s.rest, icon: "dots", c: "ink", lanes: origin("Nicht erfasst", s.rest, false) });
    // Selecting a consumer also lights up every line that feeds the house.
    const consumerKeys = consumers.map((c) => c.k);
    for (const st of sources) if (st.dir === "in") for (const l of st.lanes) l.tags.push(...consumerKeys);

    const big = mix.battery > mix.sun ? [mix.battery, "Akku"] : mix.sun > 0 ? [mix.sun, "Sonne"] : [mix.grid, "Netz"];
    const hub = {
      label: s.estimated ? "Haus, geschätzt" : "Haus",
      valueText: s.house == null ? "–" : this._fmt(s.house),
      mix: [{ c: "pv", s: mix.sun }, { c: "bat", s: mix.battery }, { c: gridNa ? "idle" : "grid", s: mix.grid }],
      caption: s.mix == null ? "Herkunft unbekannt" : s.estimated ? "Herkunft geschätzt" : `${Math.round(big[0] * 100)} % ${big[1]}`,
    };
    return { sources, consumers, hub };
  }

  // ---------- rendering ----------

  _update() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const msg = $("msg"), view = $("view"), live = $("live");
    if (!msg) return;
    const showMsg = (title, text, state) => {
      live.classList.add("warn");
      live.lastElementChild.textContent = state;
      msg.innerHTML = `<div class="empty"><h2>${esc(title)}</h2><p class="lede">${text}</p></div>`;
      msg.hidden = false;
      view.hidden = true;
    };
    if (this._error) {
      showMsg("Das Cockpit bekommt gerade keine Daten", `${esc(this._error)}. Prüfe unter Einstellungen › Geräte &amp; Dienste, ob Energy Cockpit eingerichtet und geladen ist. Ein neuer Versuch läuft automatisch.`, "keine Verbindung");
      return;
    }
    const d = this._data;
    if (d && d.loaded === false) {
      showMsg("Energy Cockpit startet gerade neu", "Nach einer Änderung der Zuordnung dauert das ein paar Sekunden. Ist es nicht eingerichtet, findest du es unter Einstellungen › Geräte &amp; Dienste.", "wird geladen");
      return;
    }
    const s = d?.snapshot;
    if (!s) return;
    msg.hidden = true;
    view.hidden = false;

    const gridNa = s.warnings.includes("grid_unavailable");
    const stale = (d.stale || []).length > 0 || gridNa;
    live.classList.toggle("warn", stale);
    live.lastElementChild.textContent = stale ? "Netz: keine Daten" : `Stand ${new Date(d.updated).toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit" })}`;
    $("banner").innerHTML = stale
      ? `<div class="banner" role="status"><strong>Der Netzzähler liefert gerade keine Werte.</strong> ${s.estimated ? "Der Hausverbrauch kommt aus dem Hauszähler, die Herkunft ist geschätzt." : "Ohne Hauszähler als Ersatz lässt sich der Verbrauch nicht berechnen."}</div>`
      : "";

    $("head").textContent = this._headline(s);
    $("kpis").innerHTML = this._costLine(d, gridNa);
    $("lede").textContent = this._lede(d, s);
    $("hint").innerHTML = !d.consumers.length && this._hass?.user?.is_admin
      ? `<div class="hint">Noch keine Verbraucher zugeordnet. Unter <a href="/config/integrations/integration/energy_cockpit">Energy Cockpit › Konfigurieren</a> kannst du Messsteckdosen und Zähler hinzufügen, dann bekommt jeder eine eigene Linie.</div>`
      : "";

    if (!this._map) {
      this._map = new FlowMap($("map"), {
        build: (vertical) => (this._model = this._stations(vertical)),
        fmt: (w) => this._fmt(w),
      });
      this._map.setPaused(this._paused);
    }
    this._map.draw();
    if (!$("tab").hidden) this._renderTable();
  }

  _headline(s) {
    const pct = (v) => Math.round(v * 100);
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    if (s.house == null) return "Ohne Netzzähler lässt sich der Hausverbrauch gerade nicht berechnen";
    if (s.estimated) return `Netzwerte fehlen gerade, das Haus braucht rund ${this._fmt(s.house)}`;
    if (s.grid_export > 0) return `Das Haus versorgt sich selbst und speist ${this._fmt(s.grid_export)} ein`;
    if (s.grid_import > 0) {
      if (mix.battery > mix.sun) return `Das Haus zieht ${this._fmt(s.grid_import)} aus dem Netz, der Akku deckt ${pct(mix.battery)} %`;
      if (mix.sun > 0) return `Das Haus zieht ${this._fmt(s.grid_import)} aus dem Netz, die Sonne deckt ${pct(mix.sun)} %`;
      return `Das Haus zieht ${this._fmt(s.grid_import)} komplett aus dem Netz`;
    }
    return `Das Haus versorgt sich gerade selbst mit ${this._fmt(s.house)}`;
  }

  _costLine(d, gridNa) {
    if (gridNa) return "Was der Strom gerade kostet, lässt sich ohne Netzzähler nicht sagen.";
    if (d.cost_rate == null) return "";
    if (d.cost_rate > 0) return `Netzbezug kostet gerade <b>${esc(this._money(d.cost_rate))} pro Stunde</b>.`;
    if (d.cost_rate < 0) return `Die Einspeisung bringt gerade <b>${esc(this._money(-d.cost_rate))} pro Stunde</b>, der Strom im Haus kostet nichts.`;
    return "Das Haus läuft gerade ohne Netz und kostet nichts.";
  }

  _lede(d, s) {
    const parts = [];
    const top = d.consumers.filter((c) => c.w > 0).sort((a, b) => b.w - a.w)[0];
    if (top && s.house > 0) parts.push(`Am meisten zieht gerade ${top.name} mit ${this._fmt(top.w)}, rund ${Math.round(Math.min(1, top.w / s.house) * 100)} % des Hauses.`);
    if (d.ev && d.ev.w > 0) parts.push(`${d.ev.name} lädt mit ${this._fmt(d.ev.w)}.`);
    if (s.battery_charge > 0) parts.push(`Der Akku lädt mit ${this._fmt(s.battery_charge)}.`);
    else if (s.battery_discharge > 0) parts.push(`Der Akku gibt ${this._fmt(s.battery_discharge)} ab.`);
    if (s.warnings.includes("consumers_exceed_house")) parts.push("Die Verbraucher zusammen messen mehr als das Haus. Prüfe, ob ein Zähler doppelt zugeordnet ist.");
    return parts.join(" ");
  }

  _renderTable() {
    const m = this._model;
    if (!m) return;
    const s = this._data.snapshot, mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    const pc = (v) => `${Math.round(v * 100)} %`;
    const val = (st) => (st.na ? "nicht verfügbar" : this._fmt(st.value));
    const row = (st, withMix) => `<tr><th scope="row">${esc(st.label)}${st.sub ? `<small>${esc(st.sub)}</small>` : ""}</th><td>${esc(val(st))}</td>`
      + (withMix && st.value > 0 ? `<td>${pc(mix.sun)}</td><td>${pc(mix.battery)}</td><td>${pc(mix.grid)}</td>` : "<td>–</td><td>–</td><td>–</td>") + "</tr>";
    const consumers = m.consumers.flatMap((c) => c.members || [c]);
    this.shadowRoot.getElementById("tab").innerHTML = `<table><caption class="sr">Quellen und Verbraucher mit Herkunft des Stroms</caption>
      <thead><tr><th scope="col">Linie</th><th scope="col">Leistung</th><th scope="col">Sonne</th><th scope="col">Akku</th><th scope="col">Netz</th></tr></thead><tbody>`
      + m.sources.map((st) => row(st, false)).join("") + consumers.map((st) => row(st, true)).join("")
      + `<tr><th scope="row">Haus gesamt</th><td><b>${esc(m.hub.valueText)}</b></td><td>${pc(mix.sun)}</td><td>${pc(mix.battery)}</td><td>${pc(mix.grid)}</td></tr></tbody></table>`;
  }
}

if (!customElements.get("energy-cockpit-panel")) customElements.define("energy-cockpit-panel", EnergyCockpitPanel);
