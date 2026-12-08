// Energy Cockpit sidebar panel.
// Vanilla web component without a build step: HA passes `hass`, `narrow` and `panel`.
// Live data arrives as a websocket push (energy_cockpit/subscribe); the energy flow tiles
// live in tile-map.js and are loaded with the same cache-busting query as this file.

const { TileMap, STYLE: TILE_STYLE } = await import(new URL(`./tile-map.js${new URL(import.meta.url).search}`, import.meta.url));

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const PAUSE_KEY = "energy-cockpit-trains-paused";
const CAP = { vertical: 6, horizontal: 8 };
const HISTORY_REFRESH_MS = 5 * 60 * 1000;
const PLAY = "M7 4.5v15l13-7.5z", PAUSE = "M6.5 5h4v14h-4zM13.5 5h4v14h-4z";

// IBM Plex, bundled like in the Zeitarchiv app, so both share one look and need no CDN.
// @font-face does not work inside a shadow root, so the faces go into the document once.
if (!document.getElementById("energy-cockpit-fonts")) {
  const base = new URL("./fonts/", import.meta.url).href;
  const LAT = "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD";
  const EXT = "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF";
  const face = (fam, w, file, range) => `@font-face{font-family:'${fam}';font-style:normal;font-weight:${w};font-display:swap;src:url(${base}${file}.woff2) format('woff2');unicode-range:${range}}`;
  const st = document.createElement("style");
  st.id = "energy-cockpit-fonts";
  st.textContent = [
    face("IBM Plex Sans", "100 700", "ibm-plex-sans-latin", LAT), face("IBM Plex Sans", "100 700", "ibm-plex-sans-latin-ext", EXT),
    ...["500", "600"].flatMap((w) => [face("IBM Plex Mono", w, `ibm-plex-mono-${w}-latin`, LAT), face("IBM Plex Mono", w, `ibm-plex-mono-${w}-latin-ext`, EXT)]),
  ].join("");
  document.head.append(st);
}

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
    this._hist = null; // timeline from energy_cockpit/history
    this._idx = null; // selected hour index, null = live
    this._histAt = 0;
    this._histTimer = null;
    this._playTimer = null;
    this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.toggleAttribute("dark", !!hass.themes?.darkMode);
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
    clearInterval(this._histTimer);
    this._histTimer = null;
    this._stopPlay();
  }

  _subscribe() {
    this._subscribing = true;
    this._unsub = this._hass.connection.subscribeMessage(
      (msg) => {
        this._data = msg;
        this._error = null;
        this._retry = 0;
        if (msg.loaded && !this._histLoading && Date.now() - this._histAt > 60000) this._loadHistory();
        if (msg.loaded && this._balWanted && Date.now() - (this._balAt || 0) > 3600000) this._loadBalance();
        this._update();
      },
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

  // ---------- timeline data ----------

  async _loadHistory() {
    if (this._histLoading || !this._hass) return;
    this._histLoading = true;
    this._histAt = Date.now();
    if (!this._histTimer) this._histTimer = setInterval(() => { if (!document.hidden) this._loadHistory(); }, HISTORY_REFRESH_MS);
    try {
      const h = await this._hass.callWS({ type: "energy_cockpit/history" });
      // Keep the selected hour across refreshes by its timestamp.
      const selT = this._idx != null ? this._hist?.hours[this._idx]?.t : null;
      this._hist = h.available ? h : null;
      const i = selT && this._hist ? this._hist.hours.findIndex((x) => x.t === selT) : -1;
      this._idx = i < 0 || i === this._hist?.now_index ? null : i;
    } catch (err) {
      this._hist = null;
      console.debug("Energy Cockpit: history unavailable", err);
    } finally {
      this._histLoading = false;
    }
    this._update();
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
      sources: { pv: d.sources.pv.map((p, i) => ({ ...p, w: e.pv?.[i] ?? null })), battery: d.sources.battery && { ...d.sources.battery, soc: e.battery_soc } },
      consumers: d.consumers.map((c, i) => ({ ...c, w: e.consumers?.[i] ?? null })),
      ev: d.ev && { ...d.ev, w: e.ev, soc: e.ev_soc },
    };
  }

  _days() {
    const h = this._hist.hours, now = h[this._hist.now_index] || h[Math.floor(h.length / 2)];
    return { yesterday: h[0].day, today: now.day };
  }

  _hourLabel(e) {
    const d = this._days();
    const day = e.day === d.today ? "Heute" : e.day === d.yesterday ? "Gestern" : "Morgen";
    return `${day} ${e.hour}–${e.hour + 1} Uhr`;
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
          /* Zeitarchiv palette (green-tinted neutrals, teal accent). The energy colours follow HA, as in Zeitarchiv. */
          --page:#F5F6F1;--surface:#FFFFFF;--surface-alt:#EEF1E9;--rule:#E1E6DB;--rule-strong:#CDD5C4;
          --ink:#131C17;--mute:#4B584E;--faint:#677064;--accent:#0C6B5D;--accent-soft:#E1F1EC;
          --warnc:#84681D;--warn-soft:#F5EDD3;--ok:#2E7D46;--danger:#A23B36;
          --shadow:0 1px 2px rgba(19,28,23,.06),0 1px 1px rgba(19,28,23,.04);--lift:0 6px 16px -6px rgba(19,28,23,.16),0 2px 6px rgba(19,28,23,.05);
          --sans:'IBM Plex Sans',system-ui,sans-serif;--mono:'IBM Plex Mono',ui-monospace,monospace;
          --pv:var(--energy-solar-color,#ff9800);--grid:var(--energy-grid-consumption-color,#488fc2);--ret:var(--energy-grid-return-color,#8353d1);
          --bat-in:var(--energy-battery-in-color,#f06292);--bat:var(--energy-battery-out-color,#4db6ac);--ev:var(--ec-ev-color,#43a047);
          /* --bg is "the surface behind me": the page here, the card inside a card. */
          --bg:var(--page);--idle:color-mix(in srgb,var(--mute) 45%,var(--bg));
          background:linear-gradient(180deg,transparent,rgba(19,28,23,.055)) fixed,var(--page);color:var(--ink);font-family:var(--sans);-webkit-font-smoothing:antialiased}
        :host([dark]){
          --page:#0E1512;--surface:#171F1B;--surface-alt:#1E2822;--rule:#2A362F;--rule-strong:#3A483E;
          --ink:#E8ECE4;--mute:#9FAC9B;--faint:#838F85;--accent:#4FC3AE;--accent-soft:#173430;
          --warnc:#D4B65E;--warn-soft:#332B14;--ok:#6FCB88;--danger:#E28A85;--ret:var(--energy-grid-return-color,#a280db);
          --shadow:0 1px 2px rgba(0,0,0,.35);--lift:0 8px 20px -6px rgba(0,0,0,.6),0 2px 6px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.045);
          background:linear-gradient(180deg,transparent,rgba(0,0,0,.3)) fixed,var(--page);color-scheme:dark}
        header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:6px;height:var(--header-height,56px);padding:0 12px 0 4px;background:var(--surface);color:var(--ink);border-bottom:1px solid var(--rule)}
        header h1{flex:1;margin:0 0 0 8px;font-size:20px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .live{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--mute);white-space:nowrap;font-variant-numeric:tabular-nums}
        .live i{width:8px;height:8px;border-radius:50%;background:var(--ok)}
        .live.warn i{background:var(--warnc)}
        main{max-width:1240px;margin:0 auto;padding:28px max(16px,3vw) 56px}
        h2{font-size:clamp(24px,3.2vw,34px);line-height:1.12;margin:0 0 8px;font-weight:700;letter-spacing:-.01em;max-width:30ch;text-wrap:balance}
        .lede{color:var(--mute);margin:0 0 12px;max-width:62ch;line-height:1.5}
        .kpis{margin:0 0 8px;font-size:15px;color:var(--mute);max-width:62ch}.kpis b{color:var(--ink);font-family:var(--mono);font-weight:600;font-variant-numeric:tabular-nums}
        .banner{padding:10px 14px;border-radius:8px;margin:0 0 16px;border:1px solid color-mix(in srgb,var(--warnc) 45%,transparent);background:var(--warn-soft);max-width:72ch}
        .hint{padding:9px 12px;border-radius:8px;margin:0 0 16px;border-left:3px solid var(--accent);background:var(--surface-alt);max-width:72ch}
        a{color:var(--accent)}
        .card{--bg:var(--surface);background:var(--bg);border:1px solid var(--rule);border-radius:12px;box-shadow:var(--shadow),var(--lift);padding:16px 18px;margin:20px 0 0;min-width:0}
        .card>h3:first-child{margin-top:0}
        #map{width:100%;margin:8px 0 0}
        ${TILE_STYLE}
        .legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:8px 0 0;padding:0;list-style:none;font-size:14px;color:var(--mute)}
        .legend li{display:flex;align-items:center;gap:8px}.legend i{width:22px;height:6px;border-radius:3px;background:var(--c)}
        .tools{display:flex;flex-wrap:wrap;gap:8px 20px;margin:10px 0 0}
        .lnk{font:inherit;font-weight:600;color:var(--accent);background:none;border:0;padding:4px 0;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
        :focus-visible{outline:2px solid var(--accent);outline-offset:2px}
        table{border-collapse:collapse;width:100%;max-width:760px;margin:12px 0 4px;font-variant-numeric:tabular-nums}
        th,td{padding:8px 10px;border-bottom:1px solid var(--rule);text-align:right;font-weight:400}
        th:first-child,td:first-child{text-align:left;padding-left:0}
        thead th{color:var(--faint);font-size:13px;font-weight:600;border-bottom:1.5px solid var(--rule-strong);white-space:nowrap}
        tbody tr:last-child>*{border-bottom:0}tbody tr:hover>*{background:var(--surface-alt)}tbody th{font-weight:600}
        tbody small{display:block;color:var(--mute);font-weight:400;font-size:13px}
        #map.fc .ln{opacity:.5}#map.fc .tile{border-style:dashed}
        .who{margin:14px 0 0;border-top:1px solid var(--rule)}
        .who summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;padding:12px 0 6px;font-weight:600;color:var(--ink)}
        .who summary::-webkit-details-marker{display:none}
        .who summary::before{content:"";align-self:center;width:7px;height:7px;border-right:2px solid var(--mute);border-bottom:2px solid var(--mute);transform:rotate(-45deg);transition:transform .2s;margin:0 4px 0 2px}
        .who[open] summary::before{transform:rotate(45deg)}
        .who summary em{font-style:normal;font-weight:400;font-size:14px;color:var(--faint)}
        .bars{display:flex;flex-direction:column;gap:14px;padding:8px 0 4px;max-width:880px}
        .bars h4{font-size:13px;font-weight:600;color:var(--faint);margin:6px 0 -4px}
        .lrow .lh{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:15px}
        .lrow .lh span{display:flex;align-items:center;gap:8px;min-width:0}
        .lrow .lh i{flex:none;width:10px;height:10px;border-radius:3px;background:var(--c)}
        .lrow .lh b{font-family:var(--mono);font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
        .lbar{height:10px;margin-top:6px;border-radius:5px;background:var(--surface-alt);overflow:hidden}
        .lbar div{display:flex;gap:2px;height:100%;transition:width .5s}
        .lbar i{height:100%;border-radius:2px;transition:flex-grow .5s}
        .lrow p{margin:4px 0 0;font-size:13px;color:var(--faint)}
        .bars .rest{margin:-4px 0 0;font-size:13px;color:var(--faint)}
        .band{padding:4px 0 8px;max-width:880px}
        .band svg{display:block;overflow:visible}
        .band text{font-family:var(--sans)}
        .band .v{font-family:var(--mono);font-weight:600;font-variant-numeric:tabular-nums}
        .band .rib{transition:opacity .2s}
        .band:has(.rib:hover) .rib:not(:hover){opacity:.35}
        .band .dt{fill:none;stroke:rgba(255,255,255,.88);stroke-linecap:round;animation:bandflow var(--d,1.6s) linear infinite}
        .band.paused .dt{animation-play-state:paused;opacity:0}
        @keyframes bandflow{to{stroke-dashoffset:-24}}
        @media(prefers-reduced-motion:reduce){.lbar div,.lbar i,.who summary::before,.band .rib{transition:none}.band .dt{animation:none;opacity:0}}
        .tl{margin:14px 0 0;max-width:100%}
        .tlrow{display:flex;align-items:center;gap:10px}
        .play{flex:none;width:40px;height:40px;border-radius:50%;border:1px solid var(--rule);background:var(--surface-alt);color:var(--ink);display:grid;place-items:center;cursor:pointer}
        .play svg{width:20px;height:20px;fill:currentColor}
        .strip{position:relative;flex:1;min-width:0;height:66px;border-radius:8px}
        .strip svg{display:block;width:100%;height:66px}
        .strip input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
        .strip:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:3px}
        .tlo{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;margin:8px 0 0 50px;font-size:14px;color:var(--mute)}
        .tlo output{color:var(--ink);font-family:var(--mono);font-weight:600;font-variant-numeric:tabular-nums}
        .note{font-size:13px;color:var(--mute);max-width:72ch;margin:6px 0 0}
        h3{font-size:17px;font-weight:700;margin:32px 0 4px}
        #daytab,.scroll{overflow-x:auto}
        .nudge{display:flex;gap:10px;align-items:flex-start;margin:0 0 10px;font-size:15px;color:var(--mute);max-width:70ch}
        .nudge svg,.tip svg{flex:none;margin-top:3px}.nudge strong,.tip strong{color:var(--ink);font-weight:600}
        .tiplist{display:grid;gap:12px;max-width:72ch}
        .tip{display:flex;gap:12px;align-items:flex-start}.tip p{margin:0;color:var(--mute);font-size:15px;line-height:1.5}
        td small{display:block;color:var(--mute);font-size:13px}
        #balbody td,#daytab td{white-space:nowrap}#balbody td small{white-space:normal;min-width:9ch}
        .line{position:relative;height:14px;margin:58px 11px 52px}
        .line .rail{position:absolute;left:0;right:0;top:50%;height:4px;margin-top:-2px;border-radius:2px;background:var(--rule)}
        .line .fill{position:absolute;left:0;top:0;height:14px;border-radius:7px;background:var(--c)}
        .line .plan{position:absolute;top:0;height:14px;background:repeating-linear-gradient(90deg,var(--c) 0 10px,transparent 10px 16px);opacity:.45;border-radius:7px}
        .line .st{position:absolute;top:50%;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:var(--bg);border:4px solid var(--ink);box-sizing:border-box}
        .line .st.goal{border-color:var(--c)}
        .line .st.end{width:14px;height:14px;margin:-7px 0 0 -7px;border:3px solid var(--rule)}
        .line .res{position:absolute;top:-6px;width:2px;height:26px;margin-left:-1px;background:var(--mute)}
        .line .lb{position:absolute;transform:translateX(-50%);font-size:13px;line-height:1.3;color:var(--mute);white-space:nowrap;text-align:center}
        .line .lb b{display:block;color:var(--ink);font-family:var(--mono);font-size:16px;font-weight:600;font-variant-numeric:tabular-nums}
        .line .lb.up{bottom:calc(100% + 14px)}.line .lb.dn{top:calc(100% + 14px)}
        .line .lb.e{transform:translateX(-100%);text-align:right}.line .lb.s{transform:translateX(-11px);text-align:left}
        .cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px 40px}
        .route{list-style:none;margin:0;padding:0}
        .route li{position:relative;padding:0 0 18px 36px}
        .route li::before{content:"";position:absolute;left:0;top:2px;width:12px;height:12px;border-radius:50%;border:4px solid var(--ev);background:var(--bg)}
        .route li::after{content:"";position:absolute;left:8px;top:24px;bottom:2px;width:4px;border-radius:2px;background:var(--ev);opacity:.35}
        .route li:last-child::after{display:none}
        .route li.todo::before{border-color:var(--ink)}
        .route b{display:block;font-weight:700}.route span{color:var(--mute);font-size:15px}
        .ctl{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;margin:0 0 14px}
        .ctlname{font-weight:700;min-width:90px}
        .seg{display:inline-flex;flex-wrap:wrap;gap:4px;padding:3px;background:var(--surface-alt);border:1px solid var(--rule);border-radius:8px}
        .seg button{font:inherit;font-size:14px;padding:6px 12px;border:0;border-radius:6px;background:transparent;color:var(--mute);cursor:pointer}
                .seg button[aria-pressed=true]{background:var(--surface);color:var(--ink);font-weight:600;box-shadow:var(--shadow)}
        .seg button:disabled{cursor:default}
        .tgt input{font:inherit;width:4.5em;padding:6px 8px;border:1px solid var(--rule);border-radius:8px;background:var(--bg);color:var(--ink)}
        .err{color:var(--danger);font-size:14px;margin:4px 0 0}.err:empty{display:none}
        .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
        .empty{max-width:56ch}
        @media(max-width:600px){.card{padding:14px 12px;border-radius:10px}#mapcard{padding:8px 8px 14px}.seg{flex-wrap:nowrap}.seg button{padding:6px 8px;font-size:13px;white-space:nowrap}}
      </style>
      <header><span id="menu"></span><h1>Energy Cockpit</h1><div class="live" id="live" role="status"><i aria-hidden="true"></i><span>verbinde …</span></div></header>
      <main>
        <div id="msg"><p class="lede">Warte auf die ersten Werte …</p></div>
        <section id="view" hidden>
          <div id="banner"></div>
          <h2 id="head"></h2>
          <p class="kpis" id="kpis"></p>
          <div id="nudge"></div>
          <p class="lede" id="lede"></p>
          <div id="hint"></div>
          <div class="card" id="mapcard">
          <div id="map"></div>
          <div class="tl" id="tl" hidden>
            <div class="tlrow">
              <button class="play" type="button" id="play" aria-label="Verlauf abspielen"><svg viewBox="0 0 24 24" aria-hidden="true"><path id="playic" d="${PLAY}"/></svg></button>
              <div class="strip"><svg id="tlsvg" aria-hidden="true"></svg><input type="range" id="tlr" min="0" max="71" step="1" aria-label="Stunde im Verlauf"></div>
            </div>
            <p class="tlo"><output id="tlo" for="tlr"></output><button class="lnk" type="button" id="tlnow" hidden>Zurück zu jetzt</button></p>
            <p class="note" id="note"></p>
          </div>
          <ul class="legend" aria-label="Farben">
            <li><i style="--c:var(--pv)"></i>Sonne</li><li><i style="--c:var(--bat)"></i>Akku entlädt</li><li><i style="--c:var(--bat-in)"></i>Akku lädt</li>
            <li><i style="--c:var(--grid)"></i>Netzbezug</li><li><i style="--c:var(--ret)"></i>Einspeisung</li><li><i style="--c:var(--ev)"></i>Auto</li>
          </ul>
          <details class="who" id="whobox"><summary>Wer versorgt wen <em id="whosum"></em></summary><div id="who"></div></details>
          <details class="who" id="bandbox"><summary>Stromband <em id="bandsum"></em></summary><div class="band" id="band"></div></details>
          <div class="tools">
            <button class="lnk" type="button" id="motbtn" aria-pressed="false">Bewegung anhalten</button>
          </div>
          </div>
          <section class="card" id="tips" hidden><h3>Empfehlungen</h3><div class="tiplist" id="tiplist"></div></section>
          <section class="card" id="car" hidden><h3 id="carhead"></h3><p class="lede" id="carlede"></p><div id="carline"></div><div class="cols"><div id="carroute"></div><div id="carctl"></div></div></section>
          <section class="card" id="bat" hidden><h3 id="bathead"></h3><p class="lede" id="batlede"></p><div id="batline"></div></section>
          <section class="card" id="day" hidden><h3>Tagesbilanz</h3><div id="daytab"></div><p class="note" id="missing"></p></section>
          <section class="card" id="balance"><h3 id="balhead">Monats- und Jahresbilanz</h3><div id="balbody"></div></section>
        </section>
      </main>`;
    // ha-menu-button is provided by the HA frontend; it opens the sidebar on narrow screens.
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this.shadowRoot.getElementById("menu").replaceWith(menu);
    this._menu = menu;

    const $ = (id) => this.shadowRoot.getElementById(id);
    $("whobox").addEventListener("toggle", () => { if ($("whobox").open) this._renderWho(); });
    $("bandbox").addEventListener("toggle", () => { this._bandSig = null; if ($("bandbox").open) this._renderBand(); });
    new ResizeObserver(() => { const w = $("band").clientWidth; if (w !== this._bandW && $("bandbox").open) { this._bandW = w; this._bandSig = null; this._renderBand(); } }).observe($("band"));
    // The year balance is the heaviest query: load it only when its section comes into view.
    new IntersectionObserver((es) => {
      this._balWanted = es[0].isIntersecting;
      if (this._balWanted && this._data?.loaded && Date.now() - (this._balAt || 0) > 3600000) this._loadBalance();
    }, { rootMargin: "400px" }).observe($("balance"));
    // The strip is drawn in pixels, so it follows the panel width.
    new ResizeObserver(() => { if (this._hist && this._data) this._renderTimeline(); }).observe(this.shadowRoot.querySelector(".strip"));
    $("tlr").addEventListener("input", (e) => { this._stopPlay(); this._select(+e.target.value); });
    $("tlnow").addEventListener("click", () => { this._stopPlay(); this._select(null); });
    $("play").addEventListener("click", () => (this._playTimer ? this._stopPlay() : this._startPlay()));
    const mot = $("motbtn");
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) mot.hidden = true;
    const syncMot = () => { mot.setAttribute("aria-pressed", this._paused); mot.textContent = this._paused ? "Bewegung fortsetzen" : "Bewegung anhalten"; };
    syncMot();
    mot.addEventListener("click", () => {
      this._paused = !this._paused;
      localStorage.setItem(PAUSE_KEY, this._paused ? "1" : "0");
      this._map?.setPaused(this._paused);
      $("band").classList.toggle("paused", this._paused);
      syncMot();
    });
  }

  // ---------- model for the map and the table ----------

  // Today's hours of one value for the tile sparklines; the current hour comes from the live data.
  _series(get, range = {}) {
    const h = this._hist, d = this._data;
    if (!h || !d?.snapshot) return null;
    const today = this._days().today, idx = [];
    h.hours.forEach((e, i) => { if (e.day === today) idx.push(i); });
    if (idx.length < 2) return null;
    const live = {
      snapshot: d.snapshot, pv: d.sources.pv.map((p) => p.w), consumers: d.consumers.map((c) => c.w),
      ev: d.ev?.w ?? null, battery_soc: d.sources.battery?.soc ?? null,
    };
    const v = idx.map((i) => { const e = i === h.now_index ? live : h.hours[i]; return e.snapshot || i === h.now_index ? get(e) ?? null : null; });
    const fc = idx.findIndex((i) => h.hours[i].kind === "forecast");
    const sel = idx.indexOf(this._idx ?? h.now_index);
    return { v, fc: fc < 0 ? null : fc, sel: sel < 0 ? null : sel, ...range };
  }

  _stations(vertical) {
    const d = this._shown, s = d.snapshot, fmt = (w) => this._fmt(w);
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    // Without a grid meter the grid share is only estimated: grey lines, no trains.
    const gridNa = s.estimated || s.grid_import == null;
    const pvKeys = d.sources.pv.map((_, i) => `pv${i}`);
    const share = (part, total) => (total > 0 ? part / total : 0);
    const sources = [];

    d.sources.pv.forEach((p, i) => {
      const w = p.w ?? 0, series = this._series((e) => e.pv?.[i]);
      const peak = series ? Math.max(0, ...series.v.slice(0, series.fc ?? undefined).filter((x) => x != null)) : 0;
      sources.push({ k: pvKeys[i], label: p.name, sub: peak > 0 ? `Spitze heute ${fmt(peak)}` : "Sonne", pill: w > 0 ? "liefert" : "ruht", value: w, na: p.w == null, c: "pv", icon: "sun", dir: "in",
        series, lanes: [{ c: "pv", w, share: 1, title: `${p.name} → Haus: ${fmt(w)}`, tags: [] }] });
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
      const kwh = (x) => x.toLocaleString(this._lang, { maximumFractionDigits: 1 });
      const sub = bat.soc != null && bat.capacity_kwh ? `${kwh(bat.soc / 100 * bat.capacity_kwh)} von ${kwh(bat.capacity_kwh)} kWh` : soc.trim();
      sources.push({ k: "bat", label: "Akku", sub, pill: charging ? "lädt" : v > 0 ? "entlädt" : "Ruhe", soc: bat.soc, value: v, c: charging ? "bat-in" : "bat", icon: "bat", dir: charging ? "out" : "in", lanes });
    }

    const exp = s.grid_export > 0;
    const price = (eur) => (eur == null ? "" : `${(eur * 100).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct/kWh`);
    sources.push({
      k: "grid", label: "Netz", na: gridNa, icon: "grid",
      pill: gridNa ? "offline" : exp ? "Einspeisung" : s.grid_import > 0 ? "Bezug" : "kein Austausch",
      sub: gridNa ? "Zähler offline" : exp ? (d.feed_in != null ? `Vergütung ${price(d.feed_in)}` : "") : d.price != null ? `Preis ${price(d.price)}` : "",
      series: this._series((e) => (e.snapshot ? (e.snapshot.grid_import ?? 0) - (e.snapshot.grid_export ?? 0) : null)),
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
    const ofHouse = (w) => (s.house > 0 && w > 0 ? `${Math.round(Math.min(1, w / s.house) * 100)} % des Hauses` : "");
    let consumers = d.consumers.map((c, i) => ({ k: `c${i}`, i, label: c.name, sub: ofHouse(c.w), value: c.w ?? 0, na: c.w == null, icon: "plug", c: "ink",
      series: this._series((e) => e.consumers?.[i]), lanes: origin(c.name, c.w ?? 0, c.w == null) }));

    // Narrow screens and long lists: the smallest consumers move into one "Weitere" station.
    const fixed = (d.ev ? 1 : 0) + (s.rest != null ? 1 : 0);
    const cap = (vertical ? CAP.vertical : CAP.horizontal) - fixed;
    if (consumers.length > cap) {
      const keep = new Set([...consumers].sort((a, b) => b.value - a.value).slice(0, Math.max(0, cap - 1)).map((c) => c.k));
      const kept = consumers.filter((c) => keep.has(c.k)), rest = consumers.filter((c) => !keep.has(c.k));
      const w = rest.reduce((a, c) => a + c.value, 0);
      const ids = rest.map((c) => c.i);
      kept.push({ k: "more", label: `Weitere (${rest.length})`, short: "Weitere", sub: rest.map((c) => c.label).join(", "), value: w, icon: "dots", c: "ink", lanes: origin("Weitere", w, false), members: rest,
        series: this._series((e) => (e.consumers ? ids.reduce((a, j) => a + (e.consumers[j] ?? 0), 0) : null)) });
      consumers = kept;
    }
    if (d.ev) {
      const w = d.ev.w ?? 0, soc = d.ev.soc != null ? `${Math.round(d.ev.soc)} %` : "";
      const sub = d.ev.connected === false ? "nicht angesteckt" : [soc, w > 0 ? "lädt" : ""].filter(Boolean).join(", ");
      consumers.push({ k: "ev", label: d.ev.name, short: "Wallbox", sub, value: w, na: d.ev.w == null, icon: "car", c: "ev", pulse: true,
        series: this._series((e) => e.ev), lanes: origin(d.ev.name, w, d.ev.w == null) });
    }
    if (s.rest != null) consumers.push({ k: "rest", label: "Nicht erfasst", short: "Rest", sub: "ohne eigenen Zähler", value: s.rest, icon: "dots", c: "ink",
      series: this._series((e) => e.snapshot?.rest), lanes: origin("Nicht erfasst", s.rest, false) });
    // Selecting a consumer also lights up every line that feeds the house.
    const consumerKeys = consumers.map((c) => c.k);
    for (const st of sources) if (st.dir === "in") for (const l of st.lanes) l.tags.push(...consumerKeys);

    const own = Math.round((mix.sun + mix.battery) * 100);
    const hub = {
      label: s.estimated ? "Haus, geschätzt" : "Haus",
      valueText: s.house == null ? "–" : this._fmt(s.house),
      mix: [{ c: "pv", s: mix.sun }, { c: "bat", s: mix.battery }, { c: gridNa ? "idle" : "grid", s: mix.grid }],
      caption: s.mix == null ? "Herkunft unbekannt" : s.estimated ? "Herkunft geschätzt" : `${own} % eigener Strom`,
      captionHtml: s.mix == null || s.estimated ? null : `<strong${own < 50 ? ' style="color:var(--mute)"' : ""}>${own} %</strong> eigener Strom`,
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

    // From here on: what the timeline shows, live or a past/forecast hour.
    const v = this._viewData(), e = v.hour, kind = e?.kind || "live";
    this._shown = v;
    $("banner").innerHTML = stale && !e
      ? `<div class="banner" role="status"><strong>Der Netzzähler liefert gerade keine Werte.</strong> ${s.estimated ? "Der Hausverbrauch kommt aus dem Hauszähler, die Herkunft ist geschätzt." : "Ohne Hauszähler als Ersatz lässt sich der Verbrauch nicht berechnen."}</div>`
      : "";
    $("hint").innerHTML = !d.consumers.length && this._hass?.user?.is_admin
      ? `<div class="hint">Noch keine Verbraucher zugeordnet. Unter <a href="/config/integrations/integration/energy_cockpit">Energy Cockpit › Konfigurieren</a> kannst du Messsteckdosen und Zähler hinzufügen, dann bekommt jeder eine eigene Linie.</div>`
      : "";

    const vs = v.snapshot, prefix = e ? `${this._hourLabel(e)}: ` : "";
    $("map").hidden = !vs;
    $("map").classList.toggle("fc", kind === "forecast");
    this.shadowRoot.querySelector(".legend").hidden = !vs;
    if (!vs) {
      $("head").textContent = `${prefix}keine Werte`;
      $("kpis").innerHTML = "";
      $("lede").textContent = kind === "forecast"
        ? "Für diese Stunde gibt es weder eine Solarprognose noch Verbrauchswerte aus den letzten Tagen."
        : "Für diese Stunde hat die Langzeitstatistik keine Werte vom Netzzähler.";
    } else {
      $("head").textContent = prefix + this._headline(vs, kind);
      $("kpis").innerHTML = this._costLine(v, gridNa && !e, kind);
      $("lede").textContent = this._lede(v, vs, kind);
      if (!this._map) {
        this._map = new TileMap($("map"), {
          build: (vertical) => (this._model = this._stations(vertical)),
          fmt: (w) => this._fmt(w),
        });
        this._map.setPaused(this._paused);
      }
      this._map.draw();
      this._renderWho();
      this._renderBand();
    }
    this._renderTimeline();
    this._renderTips(!e);
    this._renderCar();
    this._renderBattery();
    this._renderDay();
  }

  _headline(s, kind = "live") {
    const pct = (v) => Math.round(v * 100);
    const f = (w) => this._fmt(w);
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    if (kind === "past") {
      if (s.grid_export > 0) return `Das Haus hat sich selbst versorgt und ${f(s.grid_export)} eingespeist`;
      if (s.grid_import > 0) {
        if (mix.battery > mix.sun) return `Das Haus zog ${f(s.grid_import)} aus dem Netz, der Akku deckte ${pct(mix.battery)} %`;
        if (mix.sun > 0.005) return `Das Haus zog ${f(s.grid_import)} aus dem Netz, die Sonne deckte ${pct(mix.sun)} %`;
        return `Das Haus zog ${f(s.grid_import)} komplett aus dem Netz`;
      }
      return `Das Haus hat sich selbst versorgt, im Mittel mit ${f(s.house)}`;
    }
    if (kind === "forecast") {
      if (s.grid_export > 0) return `Die Sonne soll das ganze Haus decken und etwa ${f(s.grid_export)} einspeisen`;
      if (mix.sun > 0.005) return `Die Sonne soll etwa ${pct(mix.sun)} % des Hauses decken`;
      return `Das Haus braucht voraussichtlich ${f(s.grid_import)} aus dem Netz`;
    }
    if (s.house == null) return "Ohne Netzzähler lässt sich der Hausverbrauch gerade nicht berechnen";
    if (s.estimated) return `Netzwerte fehlen gerade, das Haus braucht rund ${f(s.house)}`;
    if (s.grid_export > 0) return `Das Haus versorgt sich selbst und speist ${f(s.grid_export)} ein`;
    if (s.grid_import > 0) {
      if (mix.battery > mix.sun) return `Das Haus zieht ${f(s.grid_import)} aus dem Netz, der Akku deckt ${pct(mix.battery)} %`;
      if (mix.sun > 0) return `Das Haus zieht ${f(s.grid_import)} aus dem Netz, die Sonne deckt ${pct(mix.sun)} %`;
      return `Das Haus zieht ${f(s.grid_import)} komplett aus dem Netz`;
    }
    return `Das Haus versorgt sich gerade selbst mit ${f(s.house)}`;
  }

  _costLine(d, gridNa, kind = "live") {
    if (kind !== "live") {
      const s = d.snapshot, fc = kind === "forecast" ? " voraussichtlich" : "";
      if (!(s.grid_import > 0)) return kind === "forecast" ? "In dieser Stunde kommt voraussichtlich nichts aus dem Netz." : "In dieser Stunde kam nichts aus dem Netz.";
      return d.cost_rate == null ? "" : `Netzbezug in dieser Stunde${fc}: <b>${esc(this._money(d.cost_rate))}</b>.`;
    }
    if (gridNa) return "Was der Strom gerade kostet, lässt sich ohne Netzzähler nicht sagen.";
    const today = this._hist?.totals?.today;
    const upto = this._hist?.hours[this._hist.now_index]?.hour;
    const sofar = today && today.cost_eur > 0 && upto != null ? ` Heute bis ${upto} Uhr: ${esc(this._money(today.cost_eur))}.` : "";
    if (d.cost_rate == null) return sofar.trim();
    if (d.cost_rate > 0) return `Netzbezug kostet gerade <b>${esc(this._money(d.cost_rate))} pro Stunde</b>.${sofar}`;
    if (d.cost_rate < 0) return `Die Einspeisung bringt gerade <b>${esc(this._money(-d.cost_rate))} pro Stunde</b>, der Strom im Haus kostet nichts.${sofar}`;
    return `Das Haus läuft gerade ohne Netz und kostet nichts.${sofar}`;
  }

  _lede(d, s, kind = "live") {
    if (kind === "forecast") return "";
    const parts = [];
    const top = d.consumers.filter((c) => c.w > 0).sort((a, b) => b.w - a.w)[0];
    const share = top && s.house > 0 ? Math.round(Math.min(1, top.w / s.house) * 100) : 0;
    if (kind === "past") {
      if (top) parts.push(`Am meisten zog ${top.name} mit im Mittel ${this._fmt(top.w)}, rund ${share} % des Hauses.`);
      if (d.ev && d.ev.w > 0) parts.push(`${d.ev.name} hat mit ${this._fmt(d.ev.w)} geladen.`);
      return parts.join(" ");
    }
    if (top && s.house > 0) parts.push(`Am meisten zieht gerade ${top.name} mit ${this._fmt(top.w)}, rund ${share} % des Hauses.`);
    if (d.ev && d.ev.w > 0) parts.push(`${d.ev.name} lädt mit ${this._fmt(d.ev.w)}.`);
    if (s.battery_charge > 0) parts.push(`Der Akku lädt mit ${this._fmt(s.battery_charge)}.`);
    else if (s.battery_discharge > 0) parts.push(`Der Akku gibt ${this._fmt(s.battery_discharge)} ab.`);
    if (s.warnings.includes("consumers_exceed_house")) parts.push("Die Verbraucher zusammen messen mehr als das Haus. Prüfe, ob ein Zähler doppelt zugeordnet ist.");
    return parts.join(" ");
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
    this.shadowRoot.getElementById("play").setAttribute("aria-label", "Verlauf anhalten");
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
    this.shadowRoot.getElementById("play")?.setAttribute("aria-label", "Verlauf abspielen");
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
    const svg = $("tlsvg"), W = svg.clientWidth || 600, top = 4, base = 46, bw = W / n;
    svg.setAttribute("viewBox", `0 0 ${W} 66`);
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
      const label = hours[i].day === this._days().yesterday ? "Gestern" : hours[i].day === this._days().today ? "Heute" : "Morgen";
      if (k) out += `<line x1="${i * bw}" x2="${i * bw}" y1="${top}" y2="${base + 16}" style="stroke:var(--rule)"/>`;
      out += `<text x="${i * bw + 4}" y="${base + 15}" font-size="12" style="fill:var(--mute)">${label}</text>`;
    });
    if (now != null) out += `<path d="M${(now + 0.5) * bw - 5},${base + 6} l5,-5 l5,5z" style="fill:var(--ink)"/>`;
    out += `<rect x="${sel * bw - 1}" y="${top - 3}" width="${bw + 2}" height="${base - top + 4}" rx="2" fill="none" style="stroke:var(--accent);stroke-width:2"/>`;
    svg.innerHTML = out;

    const r = $("tlr"), e = hours[sel];
    r.max = n - 1;
    r.value = sel;
    const label = sel === now ? "Jetzt, live" : `${this._hourLabel(e)}${e.kind === "forecast" ? ", Prognose" : ""}`;
    r.setAttribute("aria-valuetext", label);
    $("tlo").textContent = label;
    $("tlnow").hidden = sel === now;
    $("note").textContent = e.kind === "forecast" && sel !== now
      ? `Prognose: Sonne aus der Solarprognose des Energie-Dashboards${h.forecast.has_solar_forecast ? "" : " (keine eingerichtet, daher ohne Sonne)"}, Verbrauch als Mittel der letzten ${h.forecast.profile_days} Tage zur gleichen Stunde. Akku und Auto sind noch nicht eingerechnet.`
      : e.kind === "past" ? "Rückblick: Stundenmittel aus der Langzeitstatistik. Wechsel innerhalb einer Stunde, etwa kurz Bezug und kurz Einspeisung, gleichen sich darin aus." : "";
  }

  _renderDay() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const h = this._hist;
    $("day").hidden = !h;
    if (!h) return;
    const kwh = (v) => (v == null ? "–" : `${v.toLocaleString(this._lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kWh`);
    const pc = (v) => (v == null ? "–" : `${Math.round(v * 100)} %`);
    const row = (name, t, pvExtra = "") => `<tr><th scope="row">${name}</th>`
      + (t ? `<td>${kwh(t.house_kwh)}</td><td>${kwh(t.grid_import_kwh)}<small>${esc(this._money(t.cost_eur))}</small></td><td>${kwh(t.grid_export_kwh)}</td><td>${kwh(t.pv_kwh)}${pvExtra}</td><td>${pc(t.self_sufficiency)}</td>`
        : `<td>–</td><td>–</td><td>–</td><td>${pvExtra ? pvExtra.replace(/<\/?small>/g, "") : "–"}</td><td>–</td>`) + "</tr>";
    const f = h.forecast, now = h.hours[h.now_index];
    const fcToday = f.today_pv_kwh != null ? `<small>Prognose ${kwh(f.today_pv_kwh)}</small>` : "";
    const fcTomorrow = f.tomorrow_pv_kwh != null ? `<small>Prognose ${kwh(f.tomorrow_pv_kwh)}</small>` : "";
    $("daytab").innerHTML = `<table><caption class="sr">Tagesbilanz aus Stundenmitteln</caption>
      <thead><tr><th scope="col">Tag</th><th scope="col">Haus</th><th scope="col">Netzbezug</th><th scope="col">Einspeisung</th><th scope="col">Sonne</th><th scope="col">Autarkie</th></tr></thead><tbody>`
      + row("Gestern", h.totals.yesterday)
      + row(now ? `Heute bis ${now.hour} Uhr` : "Heute", h.totals.today, fcToday)
      + row("Morgen", null, fcTomorrow) + "</tbody></table>";
    const d = this._data;
    const names = new Map([...d.sources.pv, ...d.consumers].map((x) => [x.id, x.name]));
    const missing = (h.missing || []).map((id) => names.get(id) || id);
    $("missing").textContent = missing.length
      ? `Ohne Langzeitstatistik und daher nicht im Verlauf: ${missing.join(", ")}. Solche Sensoren brauchen eine state_class, damit Home Assistant Stundenwerte speichert.`
      : "Aus Stundenmitteln der Langzeitstatistik.";
  }

  // ---------- car and battery ----------

  _dur(min) {
    const h = Math.floor(min / 60), m = Math.round(min % 60);
    return h ? `${h} Std.${m ? ` ${m} Min.` : ""}` : `${m} Min.`;
  }

  _line(c, soc, goal, labels, extra = "") {
    const pos = (v) => `${Math.max(0, Math.min(100, v))}%`;
    const plan = goal != null && goal > soc ? `<div class="plan" style="left:${pos(soc)};width:${pos(goal - soc)}"></div><span class="st goal" style="left:${pos(goal)}"></span>` : "";
    return `<div class="line" style="--c:var(--${c})" role="img" aria-label="${esc(labels.aria)}"><div class="rail"></div><div class="fill" style="width:${pos(soc)}"></div>${plan}${extra}`
      + `<span class="st now" style="left:${pos(soc)}"></span><span class="st end" style="left:100%"></span>`
      + labels.marks.map((m) => `<span class="lb ${m.dn ? "dn" : "up"}${m.v >= 92 ? " e" : m.v <= 8 ? " s" : ""}" style="left:${pos(m.v)}">${m.html}</span>`).join("") + "</div>";
  }

  _renderCar() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const ev = this._data.ev, box = $("car");
    box.hidden = !ev;
    if (!ev) return;
    const p = ev.plan || {}, pct = (v) => `${Math.round(v)} %`;
    const MODES = { off: "Aus", pv: "Nur Sonne", minpv: "Min + Sonne", now: "Sofort" };
    const modeName = (m) => MODES[m] || m;
    let head;
    if (!p.known) head = `${ev.name}: Ladestand oder Akkugröße fehlen`;
    else if (p.done) head = `Das Auto steht bei ${pct(p.soc)} und hat das Ladeziel erreicht`;
    else head = `Das Auto steht bei ${pct(p.soc)}, bis zum Ladeziel fehlen ${p.need_kwh.toLocaleString(this._lang)} kWh`;
    const state = { charging: `Es lädt gerade mit ${this._fmt(ev.w)}.`, plugged: "Eingesteckt, lädt aber gerade nicht.", unplugged: "Nicht eingesteckt.", unknown: "" }[p.state] || "";
    const sun = this._data.surplus_w;
    const sunNow = p.state !== "charging" && sun != null && sun >= ev.min_pv_kw * 1000 ? ` Gerade sind ${this._fmt(sun)} Sonnenstrom übrig, genug fürs Auto.` : "";
    $("carhead").textContent = head;
    $("carlede").textContent = `${state}${ev.mode ? ` Lademodus: ${modeName(ev.mode)}.` : ""}${sunNow}`.trim();

    if (!p.known) {
      $("carline").innerHTML = "";
      $("carroute").innerHTML = this._hass?.user?.is_admin ? `<p class="note">Für Ladelinie und Fahrplan braucht das Cockpit den Ladestand und die Akkugröße des Autos. Beides lässt sich unter <a href="/config/integrations/integration/energy_cockpit">Konfigurieren</a> ergänzen.</p>` : "";
    } else {
      const km = (v) => (v == null ? "" : `${v.toLocaleString(this._lang)} km`);
      $("carline").innerHTML = this._line("ev", p.soc, p.target, {
        aria: `Ladestand ${pct(p.soc)}${p.km_now != null ? `, etwa ${km(p.km_now)}` : ""}. Ladeziel ${pct(p.target)}.`,
        marks: [
          { v: p.soc, html: `<b>${pct(p.soc)}</b>jetzt` },
          ...(p.target > p.soc + 6 ? [{ v: p.target, html: `<b>${pct(p.target)}</b>Ladeziel` }] : []),
          ...(p.km_now != null ? [{ v: p.soc, dn: true, html: km(p.km_now) }] : []),
          ...(p.km_target != null && p.target > p.soc + 20 ? [{ v: p.target, dn: true, html: `≈ ${km(p.km_target)}` }] : []),
        ],
      });
      const steps = [];
      if (!p.done) {
        if (p.state === "unplugged") steps.push(["todo", "Einstecken", "Die Wallbox wartet."]);
        const price = this._data.price;
        const money = p.cost_eur != null ? ` zum Preis von ${(price * 100).toLocaleString(this._lang, { maximumFractionDigits: 1 })} ct, also etwa ${this._money(p.cost_eur)}` : "";
        const solar = p.pv_covers ? ` Die Sonne könnte das ab ${p.pv_first} schaffen, etwa ${p.pv_kwh.toLocaleString(this._lang)} kWh Überschuss bis morgen Abend.`
          : p.pv_hours ? ` Ab ${p.pv_first} gibt es etwas Überschuss, etwa ${p.pv_kwh.toLocaleString(this._lang)} kWh. Für das ganze Ziel reicht das nicht.`
          : " Auf Sonnenstrom zu warten lohnt sich heute und morgen nicht.";
        steps.push(["", `Mit ${p.rate_kw.toLocaleString(this._lang)} kW laden, etwa ${this._dur(p.minutes)}`, `${p.need_kwh.toLocaleString(this._lang)} kWh${money}.${solar}`]);
      }
      steps.push(["", `${pct(p.target)} erreicht${p.km_target != null ? `, etwa ${km(p.km_target)}` : ""}`, `Gerechnet mit ${ev.capacity_kwh.toLocaleString(this._lang)} kWh Akku, ohne Ladeverluste.`]);
      $("carroute").innerHTML = `<ol class="route">${steps.map(([c, b, t]) => `<li class="${c}"><b>${esc(b)}</b><span>${esc(t)}</span></li>`).join("")}</ol>`;
    }

    // Controls: only the mapped mode and target entities, admins only (checked again on the server).
    const admin = !!this._hass?.user?.is_admin;
    const modes = ev.mode_options || [], tc = ev.target_control;
    let ctl = "";
    if (modes.length) {
      ctl += `<div class="ctl"><span class="ctlname" id="modelbl">Lademodus</span><div class="seg" role="group" aria-labelledby="modelbl">`
        + modes.map((m) => `<button type="button" data-mode="${esc(m)}" aria-pressed="${m === ev.mode}"${admin ? "" : " disabled"}>${esc(modeName(m))}</button>`).join("") + "</div></div>";
    }
    if (tc) {
      ctl += `<div class="ctl"><label class="ctlname" for="tgt">Ladeziel</label><span class="tgt"><input id="tgt" type="number" inputmode="numeric" min="${tc.min}" max="${tc.max}" step="${tc.step}" value="${ev.target ?? ""}"${admin ? "" : " disabled"}> %</span>`
        + (admin ? `<button type="button" class="lnk" id="tgtset">Übernehmen</button>` : "") + "</div>";
    }
    if (ctl && !admin) ctl += `<p class="note">Lademodus und Ladeziel ändern können nur Admins.</p>`;
    const ctlBox = $("carctl");
    // Do not rebuild while someone is typing a new target.
    if (!ctlBox.contains(this.shadowRoot.activeElement) || this.shadowRoot.activeElement?.tagName !== "INPUT") {
      ctlBox.innerHTML = ctl + `<p class="err" id="carerr" role="alert"></p>`;
      ctlBox.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
        const m = b.dataset.mode;
        if (m === ev.mode) return;
        if (confirm(`Lademodus auf „${modeName(m)}“ ändern?`)) this._evControl({ mode: m });
      }));
      ctlBox.querySelector("#tgtset")?.addEventListener("click", () => {
        const v = Number(ctlBox.querySelector("#tgt").value);
        if (!Number.isFinite(v)) return;
        if (confirm(`Ladeziel auf ${v} % ändern?`)) this._evControl({ target: v });
      });
    }
  }

  async _evControl(change) {
    const err = this.shadowRoot.getElementById("carerr");
    if (err) err.textContent = "";
    try {
      await this._hass.callWS({ type: "energy_cockpit/ev_control", ...change });
    } catch (e) {
      if (err) err.textContent = `Hat nicht geklappt: ${e?.message || e}`;
    }
  }

  _renderBattery() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const b = this._data.sources.battery, s = this._data.snapshot, box = $("bat");
    box.hidden = !b || b.soc == null;
    if (box.hidden) return;
    const pct = (v) => `${Math.round(v)} %`, o = b.outlook;
    const kwh = (v) => `${v.toLocaleString(this._lang, { maximumFractionDigits: 2 })} kWh`;
    let head;
    const peak = o?.soc_peak_today;
    if (s.battery_charge > 0) head = `Der Akku lädt mit ${this._fmt(s.battery_charge)}${peak != null && peak > b.soc + 1 ? ` und schafft heute etwa ${pct(peak)}` : ""}`;
    else if (s.battery_discharge > 0) head = `Der Akku gibt ${this._fmt(s.battery_discharge)} ab${b.hours_left != null ? `, das reicht noch etwa ${this._dur(b.hours_left * 60)}` : ""}`;
    else head = `Der Akku steht bei ${pct(b.soc)}`;
    const parts = [];
    if (b.stored_kwh != null) parts.push(`Gespeichert sind ${kwh(b.stored_kwh)} von ${kwh(b.capacity_kwh)}, die Reserve liegt bei ${pct(b.reserve)}.`);
    if (o?.reserve_at) {
      const day = o.reserve_at.day === this._hist?.hours[this._hist.now_index]?.day ? "heute" : "morgen";
      parts.push(`Nach der Prognose erreicht er die Reserve ${day} gegen ${o.reserve_at.hour + 1} Uhr.`);
    }
    if (!b.capacity_kwh) parts.push("Mit der Akkugröße unter Konfigurieren rechnet das Cockpit auch den Füllstand voraus.");
    $("bathead").textContent = head;
    $("batlede").textContent = parts.join(" ");
    const goal = peak != null && peak > b.soc + 1 ? peak : null;
    $("batline").innerHTML = this._line(s.battery_charge > 0 ? "bat-in" : "bat", b.soc, goal, {
      aria: `Akku ${pct(b.soc)}${goal != null && goal > b.soc ? `, heute voraussichtlich bis ${pct(goal)}` : ""}. Reserve ${pct(b.reserve)}.`,
      marks: [
        { v: b.soc, html: `<b>${pct(b.soc)}</b>jetzt` },
        ...(goal != null && goal > b.soc + 6 ? [{ v: goal, html: `<b>${pct(goal)}</b>heute` }] : []),
        { v: b.reserve, dn: true, html: `Reserve ${pct(b.reserve)}` },
      ],
    }, `<span class="res" style="left:${b.reserve}%"></span>`);
  }

  // ---------- recommendations and balance ----------

  _renderTips(live) {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const tips = this._data.tips || [];
    const dot = (c) => `<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" style="fill:var(--${c})"/></svg>`;
    const top = tips[0];
    $("nudge").innerHTML = live && top
      ? `<p class="nudge">${dot(top.c)}<span><strong>${esc(top.title)}.</strong> ${esc(top.text)}${tips.length > 1 ? ` <a href="#tips" id="tipslink">Alle Empfehlungen</a>` : ""}</span></p>`
      : "";
    $("tipslink")?.addEventListener("click", (e) => { e.preventDefault(); $("tips").scrollIntoView({ behavior: "smooth" }); });
    $("tips").hidden = !tips.length;
    $("tiplist").innerHTML = tips.map((t) => `<div class="tip">${dot(t.c)}<p><strong>${esc(t.title)}.</strong> ${esc(t.text)}</p></div>`).join("");
  }

  async _loadBalance() {
    if (this._balLoading || !this._hass) return;
    this._balLoading = true;
    this._balAt = Date.now();
    try {
      const b = await this._hass.callWS({ type: "energy_cockpit/balance" });
      this._bal = b.available ? b : null;
    } catch (err) {
      this._bal = null;
      console.debug("Energy Cockpit: balance unavailable", err);
    } finally {
      this._balLoading = false;
    }
    this._renderBalance();
  }

  _renderBalance() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const b = this._bal, box = $("balance");
    if (!b) { $("balbody").innerHTML = this._balLoading ? `<p class="note">Wird berechnet …</p>` : ""; return; }
    const cols = [["month", b.month_label], ["last_month", b.last_month_label], ["year", b.year_label]].filter(([k]) => b[k]);
    if (!cols.length) { box.hidden = true; return; }
    box.hidden = false;
    const name = (label) => (label.length === 4 ? label : new Date(`${label}-01T12:00:00`).toLocaleDateString(this._lang, { month: "long" }));
    const kwh = (v) => `${Math.round(v).toLocaleString(this._lang)} kWh`;
    const pc = (v) => (v == null ? "–" : `${Math.round(v * 100)} %`);
    const eur = (v) => (v == null ? "–" : this._money(v));
    const rows = [
      ["Haus", (p) => kwh(p.house_kwh)],
      ["Sonne erzeugt", (p) => `${kwh(p.pv_kwh)}<small>${pc(p.self_consumption)} selbst genutzt</small>`],
      ["Autarkie", (p) => pc(p.self_sufficiency)],
      ["Netzbezug", (p) => `${kwh(p.grid_import_kwh)}<small>${eur(p.import_cost_eur)}</small>`],
      ["Einspeisung", (p) => `${kwh(p.grid_export_kwh)}<small>${eur(p.feed_in_eur)}</small>`],
      ["Ersparnis durch Sonne", (p) => `<b>${eur(p.savings_eur)}</b>`],
      ...(b.month?.ev_kwh || b.year?.ev_kwh ? [["Auto geladen", (p) => `${kwh(p.ev_kwh)}<small>${p.ev_ct_kwh != null ? `${p.ev_ct_kwh.toLocaleString(this._lang)} ct/kWh, ${eur(p.ev_cost_eur)}` : "–"}</small>`]] : []),
      ...(b.dynamic_configured ? [["Dynamischer Tarif", (p) => (p.dynamic ? `${eur(Math.abs(p.dynamic.difference_eur))}<small>${p.dynamic.difference_eur <= 0 ? "günstiger" : "teurer"}</small>` : "–")]] : []),
    ];
    const m = b.month;
    $("balhead").textContent = m && m.savings_eur > 0
      ? `Im ${name(b.month_label)} hat die Sonne bisher etwa ${this._money(m.savings_eur)} gespart`
      : "Monats- und Jahresbilanz";
    $("balbody").innerHTML = `<div class="scroll"><table><caption class="sr">Bilanz für Monat, Vormonat und Jahr</caption><thead><tr><th scope="col"></th>${cols.map(([, l]) => `<th scope="col">${esc(name(l))}</th>`).join("")}</tr></thead><tbody>`
      + rows.map(([n, f]) => `<tr><th scope="row">${n}</th>${cols.map(([k]) => `<td>${f(b[k])}</td>`).join("")}</tr>`).join("")
      + `</tbody></table></div><p class="note">Aus Stundenmitteln der Langzeitstatistik. Ersparnis: was derselbe Verbrauch komplett aus dem Netz gekostet hätte, abzüglich Netzbezug und plus Einspeisevergütung. Ladekosten fürs Auto zählen nur den Anteil aus dem Netz.${b.dynamic_configured ? " Dynamischer Tarif: derselbe Netzbezug zum Börsenpreis plus deinem Aufschlag, verglichen mit deinem festen Preis." : ""}</p>`;
  }

  // "Wer versorgt wen": one bar per consumer split by origin, then where each source goes.
  _renderWho() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const m = this._model, s = this._shown?.snapshot;
    if (!m || !s) return;
    const fmt = (w) => this._fmt(w);
    const NAME = { pv: "Sonne", bat: "Akku", grid: "Netz", house: "Haus", "bat-in": "Akku", ret: "Netz", idle: "Netz, geschätzt" };
    const consumers = m.consumers.flatMap((c) => c.members || [c]).filter((c) => c.value > 0 && !c.na);
    const sources = [
      ["Sonne", "pv", [["house", s.pv_to_house], ["bat-in", s.pv_to_battery], ["ret", s.pv_to_grid]]],
      ["Akku", "bat", [["house", s.battery_to_house], ["ret", s.battery_to_grid]]],
      ["Netz", "grid", [["house", s.grid_to_house], ["bat-in", s.grid_to_battery]]],
    ].map(([n, c, parts]) => ({ n, c, parts: parts.filter((p) => p[1] > 0) })).map((x) => ({ ...x, w: x.parts.reduce((a, p) => a + p[1], 0) })).filter((x) => x.w > 0);
    const rows = [...consumers.map((c) => c.value), ...sources.map((x) => x.w)];
    const max = Math.max(1, ...rows);
    const row = (name, c, w, parts) => `<div class="lrow"><div class="lh"><span><i style="--c:var(--${c})"></i>${esc(name)}</span><b>${esc(fmt(w))}</b></div>`
      + `<div class="lbar"><div style="width:${(w / max * 100).toFixed(1)}%">${parts.map(([pc, pw]) => `<i style="flex-grow:${pw};background:var(--${pc === "house" ? "mute" : pc})"></i>`).join("")}</div></div>`
      + `<p>${parts.map(([pc, pw]) => `${NAME[pc] || pc} ${esc(fmt(pw))}`).join(", ")}</p></div>`;
    const idle = m.consumers.flatMap((c) => c.members || [c]).filter((c) => !(c.value > 0) || c.na).map((c) => c.label);
    $("whosum").textContent = consumers.length ? `${consumers.length} ${consumers.length === 1 ? "Verbraucher" : "Verbraucher"} aktiv` : "";
    if (!$("whobox").open) return;
    $("who").innerHTML = `<div class="bars"><h4>Verbraucher nach Herkunft des Stroms</h4>`
      + (consumers.length ? consumers.map((c) => row(c.label, c.c === "ink" ? "mute" : c.c, c.value, c.lanes.filter((l) => l.w > 0).map((l) => [l.na ? "idle" : l.c, l.w]))).join("") : '<p class="rest">Gerade zieht kein erfasster Verbraucher Strom.</p>')
      + (idle.length ? `<p class="rest">Ohne Leistung: ${esc(idle.join(", "))}</p>` : "")
      + `<h4>Wohin die Quellen liefern</h4>` + sources.map((x) => row(x.n, x.c, x.w, x.parts)).join("") + "</div>";
  }
  // "Stromband": a Sankey from the sources on the left to the consumers, the battery and the grid on the right.
  _renderBand() {
    const $ = (id) => this.shadowRoot.getElementById(id);
    const m = this._model, s = this._shown?.snapshot, host = $("band");
    if (!m || !s || !host) return;
    const fmt = (w) => this._fmt(w);
    host.classList.toggle("paused", !!this._paused);
    const L = [{ k: "pv", n: "Sonne", c: "pv" }, { k: "bat", n: "Akku entlädt", c: "bat" }, s.estimated ? { k: "grid", n: "Netz, geschätzt", short: "Netz", c: "idle" } : { k: "grid", n: "Netzbezug", c: "grid" }];
    const R = [];
    const F = [];
    const add = (from, to, w, na) => { if (w > 1) F.push({ from, to, w, na }); };
    let covered = 0;
    for (const c of m.consumers) {
      if (!(c.value > 1) || c.na) continue;
      R.push({ k: c.k, n: c.label, short: c.short, c: c.c === "ink" ? "mute" : c.c });
      for (const l of c.lanes) add(l.c, c.k, l.w, l.na);
      covered += c.value;
    }
    // Without a meter for every device the rest of the house gets its own band.
    const other = (s.house ?? 0) - covered;
    if (other > 20 && m.consumers.length) {
      const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
      R.push({ k: "house", n: "Übriges Haus", short: "Haus", c: "mute" });
      add("pv", "house", other * mix.sun); add("bat", "house", other * mix.battery); add("grid", "house", other * mix.grid, s.estimated);
    } else if (!m.consumers.length && s.house > 1) {
      R.push({ k: "house", n: "Haus", c: "mute" });
      add("pv", "house", s.pv_to_house); add("bat", "house", s.battery_to_house); add("grid", "house", s.grid_to_house, s.estimated);
    }
    if (s.pv_to_battery + s.grid_to_battery > 1) R.push({ k: "batIn", n: "Akku lädt", c: "bat-in" });
    add("pv", "batIn", s.pv_to_battery); add("grid", "batIn", s.grid_to_battery);
    if (s.pv_to_grid + s.battery_to_grid > 1) R.push({ k: "ret", n: "Einspeisung", c: "ret" });
    add("pv", "ret", s.pv_to_grid); add("bat", "ret", s.battery_to_grid);

    const sum = (k, side) => F.filter((f) => f[side] === k).reduce((a, f) => a + f.w, 0);
    const out = (k) => sum(k, "from"), inn = (k) => sum(k, "to");
    const Ls = L.filter((x) => out(x.k) > 0), Rs = R.filter((x) => inn(x.k) > 0);
    const tot = F.reduce((a, f) => a + f.w, 0);
    $("bandsum").textContent = tot > 0 ? `${fmt(tot)} unterwegs` : "";
    if (!$("bandbox").open) return;
    if (!tot) { this._bandSig = null; host.innerHTML = '<p class="note">Gerade fließt kein Strom, den das Cockpit zuordnen kann.</p>'; return; }

    const W = host.clientWidth, narrow = W < 480, gap = 14, box = 26;
    const lab = narrow ? 96 : 140, bw = 10;
    // Absolute scale up to 5 kW, so a quiet night stays a thin band instead of filling the card.
    const k = 220 / Math.max(tot, 5000);
    // Each node gets at least a label's height, so names stay next to their bar.
    const need = (list, v) => list.reduce((a, x) => a + Math.max(box, v(x.k) * k), 0) + gap * (list.length - 1);
    const H = Math.max(160, need(Ls, out) + 30, need(Rs, inn) + 30);
    const place = (list, v) => { let y = (H - need(list, v)) / 2; const p = {}; for (const x of list) { const h = v(x.k) * k, bx = Math.max(box, h); p[x.k] = { y: y + (bx - h) / 2, h, o: y + (bx - h) / 2 }; y += bx + gap; } return p; };
    const pL = place(Ls, out), pR = place(Rs, inn), xL = lab, xR = W - lab - bw, xm = (xL + bw + xR) / 2, x0 = xL + bw, x1 = xR;
    const idx = (list, key) => list.findIndex((x) => x.k === key);
    const flows = [...F].sort((a, b) => idx(R, a.to) - idx(R, b.to) || idx(L, a.from) - idx(L, b.from));
    const dur = (w) => (w >= 5000 ? 0.7 : w >= 2000 ? 0.95 : w >= 700 ? 1.3 : w >= 200 ? 1.8 : 2.4);
    const name = (list, key) => list.find((x) => x.k === key).n;
    const geo = flows.map((f) => {
      const a = pL[f.from].o, b = pR[f.to].o, h = f.w * k;
      pL[f.from].o += h; pR[f.to].o += h;
      return {
        rib: `M${x0},${a}C${xm},${a} ${xm},${b} ${x1},${b}L${x1},${b + h}C${xm},${b + h} ${xm},${a + h} ${x0},${a + h}Z`,
        mid: `M${x0 + 4},${a + h / 2}C${xm},${a + h / 2} ${xm},${b + h / 2} ${x1 - 4},${b + h / 2}`,
        h, title: `${name(L, f.from)} → ${name(R, f.to)}: ${f.na ? "geschätzt" : fmt(f.w)}`,
      };
    });
    const cut = (t, n) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);
    const labels = (list, p, left, v) => {
      let g = "", last = -99;
      for (const x of list) {
        const q = p[x.k], ym = Math.max(q.y + q.h / 2, last + 38); last = ym;
        const tx = left ? xL - 10 : xR + bw + 10, an = left ? "end" : "start";
        g += `<rect data-b="${x.k}" x="${left ? xL : xR}" y="${q.y}" width="${bw}" height="${Math.max(2, q.h)}" rx="3" style="fill:var(--${x.c})"/>`
          + `<text x="${tx}" y="${ym - 4}" text-anchor="${an}" font-size="13" style="fill:var(--mute)">${esc(cut(narrow ? x.short || x.n : x.n, narrow ? 13 : 20))}</text>`
          + `<text data-v="${x.k}" x="${tx}" y="${ym + 14}" text-anchor="${an}" font-size="16" class="v" style="fill:var(--ink)">${esc(fmt(v(x.k)))}</text>`;
      }
      return g;
    };
    // Same bands as last second: move them in place so the dots keep running.
    const sig = `${W}|${H}|${flows.map((f) => `${f.from}>${f.to}:${f.na ? 1 : 0}`).join(",")}|${Ls.map((x) => x.k)}|${Rs.map((x) => x.k)}`;
    if (sig === this._bandSig) {
      const svg = host.firstElementChild;
      geo.forEach((g, i) => {
        const r = svg.querySelector(`[data-r="${i}"]`), d = svg.querySelector(`[data-d="${i}"]`);
        r.setAttribute("d", g.rib); r.firstElementChild.textContent = g.title;
        if (d) { d.setAttribute("d", g.mid); d.setAttribute("stroke-width", Math.min(4, g.h * 0.42).toFixed(1)); const want = `${dur(flows[i].w)}s`; if (d.style.getPropertyValue("--d") !== want) d.style.setProperty("--d", want); }
      });
      const fix = (list, p, left, v) => { let last = -99; for (const x of list) {
        const q = p[x.k], ym = Math.max(q.y + q.h / 2, last + 38); last = ym;
        const b = svg.querySelector(`[data-b="${x.k}"]`); b.setAttribute("y", q.y); b.setAttribute("height", Math.max(2, q.h));
        const t = svg.querySelector(`[data-v="${x.k}"]`); t.textContent = fmt(v(x.k)); t.setAttribute("y", ym + 14); t.previousElementSibling.setAttribute("y", ym - 4);
      } };
      fix(Ls, pL, true, out); fix(Rs, pR, false, inn);
      return;
    }
    this._bandSig = sig;
    let defs = "", ribs = "", dots = "";
    flows.forEach((f, i) => {
      const g = geo[i], c0 = f.na ? "idle" : L.find((x) => x.k === f.from).c, c1 = f.na ? "idle" : R.find((x) => x.k === f.to).c;
      defs += `<linearGradient id="sbg${i}" gradientUnits="userSpaceOnUse" x1="${x0}" x2="${x1}"><stop offset="0" style="stop-color:var(--${c0});stop-opacity:.62"/><stop offset="1" style="stop-color:var(--${c1});stop-opacity:.5"/></linearGradient>`;
      ribs += `<path class="rib" data-r="${i}" fill="url(#sbg${i})" d="${g.rib}"><title>${esc(g.title)}</title></path>`;
      if (!f.na && g.h >= 5) dots += `<path class="dt" data-d="${i}" style="--d:${dur(f.w)}s" stroke-width="${Math.min(4, g.h * 0.42).toFixed(1)}" stroke-dasharray="0 24" d="${g.mid}"/>`;
    });
    const aria = flows.map((f) => `${name(L, f.from)} nach ${name(R, f.to)} ${fmt(f.w)}`).join(", ");
    host.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="Stromband: ${esc(aria)}"><defs>${defs}</defs>${ribs}${dots}${labels(Ls, pL, true, out)}${labels(Rs, pR, false, inn)}</svg>`;
  }
}

if (!customElements.get("energy-cockpit-panel")) customElements.define("energy-cockpit-panel", EnergyCockpitPanel);
