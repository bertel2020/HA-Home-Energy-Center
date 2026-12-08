// Energy Cockpit energy flow as tiles: sources left (or on top), the house as a round hub,
// consumers right (or below), joined by lines with moving dots.
// Pure rendering: the panel builds the model, this draws it. Same model as before:
//   { sources: [Station], consumers: [Station], hub: {label, valueText, mix:[{c,s}], caption} }
//   Station: { k, label, sub, pill, value, na, c, icon, dir: "in"|"out", lanes: [Lane], soc, series }
//   Lane:    { c, w, title, tags, na }
//   series:  { v: [W|null per hour], now, sel, fc, lo, hi }  (today's hours for the sparkline)
// Colours are CSS custom property names without "--" (pv, grid, ret, bat, bat-in, ev, ink, idle).
// DOM nodes are kept across updates (values arrive every second), so the dot animation never restarts.

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const ICONS = {
  sun: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  grid: '<path d="M12 2 7 22M12 2l5 20M8.5 15h7M9.6 10h4.8M5 6h14M7 6l5 4 5-4"/>',
  bat: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10.5v3M6.5 10v4M9.5 10v4"/>',
  car: '<path d="M3 16v-3l2-5h14l2 5v3z"/><circle cx="7.5" cy="16.5" r="1.8"/><circle cx="16.5" cy="16.5" r="1.8"/>',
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
};

// A fitting symbol for a consumer, guessed from its HA icon, name and entity id (German and English).
// The order matters: "Wärmepumpe" must win over "Pumpe", "Warmwasser" over "Wasser"/"Heizung".
const GUESS = [
  ["heatpump", /w(ä|ae)rmepumpe|heat[-_ ]?pump|\bwp\b/],
  ["water", /warmwasser|boiler|water[-_ ]?heater|hot[-_ ]?water|durchlauf|therme|water-boiler/],
  ["heat", /heiz|fbh|fu(ß|ss)boden|floor|heater|heating|radiator|infrarot/],
  ["fan", /klima|air[-_ ]?con|\bac\b|l(ü|ue)ft|ventil|\bfan\b|hvac|dehumid|entfeucht/],
  ["washer", /wasch|washer|washing|trockner|dryer|tumble|sp(ü|ue)l|dish/],
  ["fridge", /k(ü|ue)hl|gefrier|fridge|freezer/],
  ["cook", /herd|ofen|oven|stove|koch|cook|induktion|k(ü|ue)che|kitchen|kettle|toaster|coffee|kaffee/],
  ["server", /server|\bnas\b|rack|netzwerk|network|router|switch\b/],
  ["pc", /schreibtisch|desk|\bpc\b|computer|b(ü|ue)ro|office|monitor|laptop|workstation/],
  ["tv", /\btv\b|fernseh|television|beamer|projector|media|multimedia|sonos|speaker/],
  ["light", /licht|light|lamp|leucht|bulb/],
  ["pool", /pool|teich|pond|pumpe|pump/],
  ["car", /wallbox|auto\b|\bcar\b|ev[-_ ]?charger/],
];
export function guessIcon(...hints) {
  const s = hints.filter(Boolean).join(" ").toLowerCase();
  return GUESS.find(([, re]) => re.test(s))?.[0] || "plug";
}
export const icon = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[k] || ICONS.plug}</svg>`;
const ARROW = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8M6.5 2.5 10 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const SVGNS = "http://www.w3.org/2000/svg";

// Dot speed follows power, in a few steps so a value that wobbles does not restart the animation.
const dur = (w) => (w >= 5000 ? 0.7 : w >= 2000 ? 0.95 : w >= 700 ? 1.3 : w >= 200 ? 1.8 : 2.4);

export const STYLE = `
.tm{position:relative;display:grid;grid-template-columns:minmax(0,1fr) 216px minmax(0,1fr);column-gap:clamp(44px,6vw,96px);align-items:center;padding:6px 0}
.tm>svg.ln{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible}
.tm .col{display:flex;flex-direction:column;gap:10px;position:relative;z-index:1}
.tm .src{grid-column:1}.tm .dst{grid-column:3;gap:8px}
.tile{--c:var(--mute);--tint:color-mix(in srgb,var(--c) 10%,var(--surface));position:relative;overflow:hidden;border-radius:14px;padding:12px 14px;cursor:pointer;
  background:linear-gradient(155deg,var(--tint),var(--surface) 62%);border:1px solid color-mix(in srgb,var(--c) 22%,var(--rule));box-shadow:var(--shadow);
  transition:transform .2s,box-shadow .2s,opacity .25s;outline:none;color:var(--ink)}
.tile:hover{transform:translateY(-1px);box-shadow:var(--shadow),var(--lift)}
.tile:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.tile[aria-pressed=true]{border-color:var(--c);box-shadow:0 0 0 1px var(--c),var(--lift)}
.tm.sel .tile[aria-pressed=false]{opacity:.55}
.tile.idle{--c:var(--idle);--tint:var(--surface)}
.tile .th{display:flex;align-items:center;gap:10px;font-size:14px;color:var(--mute);min-width:0}
.tile .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tile .ic{flex:none;width:32px;height:32px;border-radius:10px;display:grid;place-items:center;color:var(--c);background:color-mix(in srgb,var(--c) 16%,transparent)}
.tile:not(.idle) .ic{box-shadow:0 0 0 4px color-mix(in srgb,var(--c) 7%,transparent),0 4px 12px -4px color-mix(in srgb,var(--c) 55%,transparent)}
.tile .ic svg{width:18px;height:18px}
.pill{margin-left:auto;flex:none;font-size:12px;line-height:1;padding:5px 8px 5px 7px;border-radius:99px;color:color-mix(in srgb,var(--c) 72%,var(--ink));background:color-mix(in srgb,var(--c) 13%,transparent);display:inline-flex;gap:4px;align-items:center;white-space:nowrap}
.pill svg{width:11px;height:11px}.pill.l svg{transform:rotate(180deg)}
.tile.idle .pill{color:var(--faint);background:var(--surface-alt)}
.tv{display:flex;align-items:baseline;gap:5px;margin-top:6px;white-space:nowrap}
.tv b{font-family:var(--mono);font-weight:600;font-size:28px;line-height:1.1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.tv span{font-size:14px;color:var(--mute)}
.tile.idle .tv b{color:var(--faint)}
.tv b.na{font-family:var(--sans);font-size:16px;font-weight:600;color:var(--mute);letter-spacing:0}
.tile small{display:block;font-size:13px;color:var(--faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-height:1.4em}
.sp{display:block;width:100%;height:30px;margin-top:6px;overflow:visible}
.socb{display:flex;align-items:center;gap:8px;margin-top:8px;font:600 12px var(--mono);color:var(--mute)}
.socb div{flex:1;height:7px;border-radius:4px;background:var(--surface-alt);overflow:hidden;box-shadow:inset 0 0 0 1px var(--rule)}
.socb i{display:block;height:100%;border-radius:4px;background:linear-gradient(90deg,color-mix(in srgb,var(--c) 50%,var(--surface)),var(--c));transition:width .6s}
.tile.sm{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:0 10px;padding:8px 12px 8px 10px;border-radius:12px}
.tile.sm .ic{width:28px;height:28px;border-radius:9px}.tile.sm .ic svg{width:16px;height:16px}
.tile.sm .nm{display:block;font-size:14px;color:var(--ink)}
.tile.sm small{font-size:12px;min-height:0}
.tile.sm .tv{margin:0}.tile.sm .tv b{font-size:18px}.tile.sm .tv span{font-size:12px}.tile.sm .tv b.na{font-size:13px}
.tile.sm .sp{position:absolute;left:0;right:0;bottom:0;height:11px;margin:0;opacity:.75;pointer-events:none}
.hub{grid-column:2;justify-self:center;position:relative;z-index:1;width:min(100%,212px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;text-align:center;
  background:radial-gradient(circle at 50% 32%,var(--surface),var(--surface-alt));box-shadow:var(--lift),0 0 0 1px var(--rule)}
.hub{cursor:pointer;transition:transform .2s,box-shadow .2s;outline:none}
.hub:hover{transform:scale(1.015)}
.hub:focus-visible{outline:2px solid var(--accent);outline-offset:10px}
.hub[aria-pressed=true]{box-shadow:var(--lift),0 0 0 2px var(--accent)}
.tm.sel .tile[aria-pressed=false]:hover{opacity:.85}
.hub::before{content:"";position:absolute;inset:-7px;border-radius:50%;background:var(--ring,var(--rule));-webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 7px),#000 calc(100% - 6px));mask:radial-gradient(farthest-side,transparent calc(100% - 7px),#000 calc(100% - 6px));transition:background .4s}
.hub>div{display:flex;flex-direction:column;align-items:center;gap:1px;padding:0 18px}
.hub .ic{width:28px;height:28px;color:var(--mute)}
.hub .lb{font-size:14px;color:var(--mute)}
.hub b{font-family:var(--mono);font-weight:600;font-size:32px;line-height:1.15;letter-spacing:-.02em;font-variant-numeric:tabular-nums;white-space:nowrap}
.hub b span{font-family:var(--sans);font-size:15px;font-weight:400;color:var(--mute);margin-left:4px;letter-spacing:0}
.hub small{font-size:13px;color:var(--faint);max-width:15ch;line-height:1.35}
.hub small strong{color:var(--ok);font-weight:600}
.ln path{fill:none;stroke-linecap:round;stroke-linejoin:round;transition:opacity .25s}
.ln g{transition:opacity .25s}.ln g.dim{opacity:var(--ln-dim,.2)}.ln g.dim .dt{opacity:0}
.ln .dt{animation:tmflow var(--d,1.6s) linear infinite}
.ln .dt.rev{animation-direction:reverse}
.tm.paused .ln .dt{animation-play-state:paused;opacity:0}
@keyframes tmflow{to{stroke-dashoffset:-24}}
@media(prefers-reduced-motion:reduce){.ln .dt{animation:none;opacity:0}.tile,.hub,.hub::before,.socb i{transition:none}.tile:hover,.hub:hover{transform:none}}
.tm.v{grid-template-columns:minmax(0,1fr);row-gap:30px;padding:0}
.tm.v .col{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:46px;row-gap:10px;grid-column:1}
.tm.v .hub{grid-column:1;width:140px}
.tm.v .hub b{font-size:23px}
.tm.v .hub .lb{font-size:13px}.tm.v .hub>div{padding:0 12px}
.tm.v .hub .ic{width:24px;height:24px}
.tm.v .tile:not(.sm) .tv b{font-size:22px}
.tm.v .tile{padding:10px 11px}
.tm.v .tile .th{gap:8px;font-size:13px}
.tm.v .pill{display:none}
.tm.v .tile.sm{grid-template-columns:auto minmax(0,1fr);row-gap:2px;padding:8px 10px}
.tm.v .tile.sm .tv{grid-column:1/3}
.tm.v .tile.sm .nm{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;line-height:1.25}
`;

export class TileMap {
  /**
   * @param {HTMLElement} host  element the map fills (its width drives the layout)
   * @param {object} opts  { build(vertical) -> model, fmt(w) -> string, t(key) -> text, onSelect(key|null) }
   * The hub is selectable too, with the key "house".
   */
  constructor(host, opts) {
    this.host = host;
    this.opts = opts;
    this._t = opts.t || ((k) => k);
    this.sel = null;
    this.sig = "";
    this.width = 0;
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
    const pick = (t) => { this.select(t.dataset.k); this.opts.onSelect?.(this.sel); };
    this.root.addEventListener("click", (e) => { const t = e.target.closest(".tile,.hub"); if (t) pick(t); });
    this.root.addEventListener("keydown", (e) => {
      const t = e.target.closest(".tile,.hub");
      if (t && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pick(t); }
    });
  }

  destroy() {
    this._ro.disconnect();
    this.root.remove();
  }

  setPaused(p) {
    this.root.classList.toggle("paused", p);
  }

  select(key) {
    this.sel = this.sel === key ? null : key;
    this._applySel();
  }

  // Set the selection from outside (the detail sheet closes), without toggling.
  setSelected(key) {
    this.sel = key;
    this._applySel();
  }

  draw() {
    const W = this.host.clientWidth;
    if (!W) return;
    const vert = W < 640;
    const m = this.opts.build(vert);
    this.model = m;
    const all = [...m.sources, ...m.consumers];
    if (this.sel && this.sel !== "house" && !all.some((s) => s.k === this.sel)) { this.sel = null; this.opts.onSelect?.(null); }
    // Rebuild the skeleton only when the set of stations or the orientation changes.
    const sig = `${vert}|${m.sources.map((s) => s.k).join()}|${m.consumers.map((s) => s.k).join()}`;
    if (sig !== this.sig) {
      this.sig = sig;
      this.root.classList.toggle("v", vert);
      this.root.innerHTML = `<svg class="ln" aria-hidden="true"><defs><filter id="tmglow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2"/><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs></svg>`
        + `<div class="col src">${m.sources.map((s) => this._shell(s, false)).join("")}</div>`
        + `<div class="hub" data-k="house" role="button" tabindex="0" aria-pressed="false"><div></div></div>`
        + `<div class="col dst">${m.consumers.map((s) => this._shell(s, true)).join("")}</div>`;
      this.lines = {};
    }
    for (const s of m.sources) this._fill(s, false, vert);
    for (const s of m.consumers) this._fill(s, true, vert);
    this._hub(m.hub);
    this._lines(m, vert);
    this._applySel();
  }

  _shell(s, small) {
    return `<div class="tile${small ? " sm" : ""}" data-k="${esc(s.k)}" role="button" tabindex="0" aria-pressed="false"></div>`;
  }

  _fill(s, small, vert) {
    const el = this.root.querySelector(`.tile[data-k="${CSS.escape(s.k)}"]`);
    if (!el) return;
    const fmt = this.opts.fmt, on = s.value > 0 && !s.na;
    el.classList.toggle("idle", !on);
    el.style.setProperty("--c", `var(--${s.c === "ink" ? "mute" : s.c})`);
    const text = s.na ? this._t("na") : fmt(s.value);
    el.setAttribute("aria-label", `${s.label}: ${text}${s.sub ? `, ${s.sub}` : ""}${s.pill ? `, ${s.pill}` : ""}`);
    el.title = s.label;
    const [num, unit] = s.na ? [vert ? this._t("offline") : this._t("na"), ""] : splitUnit(text);
    const val = `<div class="tv"><b class="${s.na ? "na" : ""}">${esc(num)}</b>${unit ? `<span>${esc(unit)}</span>` : ""}</div>`;
    // The pill arrow points the way the power flows: into the house for sources, away for the rest.
    const toHouse = s.dir === "in";
    const pill = s.pill ? `<span class="pill${(toHouse === !small) ? "" : " l"}">${on ? ARROW : ""}${esc(s.pill)}</span>` : "";
    const sp = s.series ? spark(s.series, s.c === "ink" ? "mute" : s.c, small) : "";
    const extra = s.soc != null && !small
      ? `<div class="socb"><div><i style="width:${Math.max(0, Math.min(100, s.soc))}%"></i></div>${Math.round(s.soc)} %</div>`
      : sp;
    el.innerHTML = small
      ? `<span class="ic">${icon(s.icon)}</span><div><span class="nm">${esc(s.label).replace(/-/g, "\u2011")}</span><small>${esc(s.sub || "")}</small></div>${val}${extra}`
      : `<div class="th"><span class="ic">${icon(s.icon)}</span><span class="nm">${esc(s.label).replace(/-/g, "\u2011")}</span>${pill}</div>${val}<small>${esc(s.sub || "")}</small>${extra}`;
  }

  _hub(h) {
    const el = this.root.querySelector(".hub");
    const tot = h.mix.reduce((a, x) => a + (x.s > 0 ? x.s : 0), 0);
    let acc = 0;
    const ring = tot > 0
      ? `conic-gradient(${h.mix.filter((x) => x.s > 0).map((x) => { const a = acc; acc += x.s / tot * 100; return `var(--${x.c}) ${a.toFixed(1)}% ${acc.toFixed(1)}%`; }).join(",")})`
      : "var(--rule)";
    el.style.setProperty("--ring", ring);
    el.setAttribute("aria-label", `${h.label} ${h.valueText}, ${h.caption}`);
    const [num, unit] = splitUnit(h.valueText);
    el.firstElementChild.innerHTML = `<span class="ic">${icon("house")}</span><span class="lb">${esc(h.label)}</span><b>${esc(num)}${unit ? `<span>${esc(unit)}</span>` : ""}</b><small>${h.captionHtml || esc(h.caption)}</small>`;
  }

  _lines(m, vert) {
    const svg = this.root.querySelector("svg.ln"), box = this.root.getBoundingClientRect();
    const hb = this.root.querySelector(".hub").getBoundingClientRect();
    const hc = { x: hb.left + hb.width / 2 - box.left, y: hb.top + hb.height / 2 - box.top }, hr = hb.width / 2 + 8;
    const rect = (k) => {
      const r = this.root.querySelector(`.tile[data-k="${CSS.escape(k)}"]`).getBoundingClientRect();
      return { l: r.left - box.left, r: r.right - box.left, t: r.top - box.top, b: r.bottom - box.top, cy: (r.top + r.bottom) / 2 - box.top };
    };
    const paths = {};
    const side = (list, below) => {
      if (!vert) {
        // Columns left and right: curves dock on the hub's left or right arc, spread top to bottom.
        const n = list.length, spread = Math.min(55, 14 * (n - 1)) * Math.PI / 180;
        list.forEach((s, i) => {
          const q = rect(s.k), phi = n > 1 ? -spread + 2 * spread * i / (n - 1) : 0;
          const a = { x: below ? q.l : q.r, y: q.cy };
          const b = { x: hc.x + (below ? 1 : -1) * hr * Math.cos(phi), y: hc.y + hr * Math.sin(phi) };
          const mx = (a.x + b.x) / 2;
          paths[s.k] = `M${f(a.x)},${f(a.y)}C${f(mx)},${f(a.y)} ${f(mx)},${f(b.y)} ${f(b.x)},${f(b.y)}`;
        });
        return;
      }
      // Two columns above or below the hub: each tile drops into its own lane in the gap between the columns.
      const cols = [[], []];
      for (const s of list) { const q = rect(s.k); (q.l < hc.x ? cols[0] : cols[1]).push({ s, q }); }
      const gx = hc.x, R = 8;
      cols.forEach((col, ci) => {
        col.sort((a, b) => a.q.t - b.q.t);
        col.forEach(({ s, q }, j) => {
          const rank = below ? col.length - 1 - j : j;
          const x = gx + (ci ? 1 : -1) * (5 + rank * 7);
          const ax = ci ? q.l : q.r, dir = ci ? -1 : 1;
          const ey = below ? hc.y + Math.sqrt(Math.max(0, hr * hr - (x - gx) ** 2)) : hc.y - Math.sqrt(Math.max(0, hr * hr - (x - gx) ** 2));
          const vy = below ? -1 : 1;
          paths[s.k] = `M${f(ax)},${f(q.cy)}H${f(x - dir * R)}Q${f(x)},${f(q.cy)} ${f(x)},${f(q.cy + vy * R)}V${f(ey)}`;
        });
      });
    };
    side(m.sources, false);
    side(m.consumers, true);

    const live = new Set();
    for (const s of [...m.sources, ...m.consumers]) {
      live.add(s.k);
      let g = this.lines[s.k];
      if (!g) {
        g = document.createElementNS(SVGNS, "g");
        g.dataset.k = s.k;
        g.innerHTML = '<path class="tr" stroke-width="5"/><path class="cl" stroke-width="2.5"/><path class="dt" stroke-width="6" stroke-dasharray="0 24" filter="url(#tmglow)"/>';
        svg.appendChild(g);
        this.lines[s.k] = g;
      }
      const d = paths[s.k], lanes = s.lanes.filter((l) => l.w > 0), on = s.value > 0 && !s.na && lanes.length;
      const main = on ? lanes.reduce((a, l) => (l.w > a.w ? l : a)) : null;
      const c = main ? (main.na ? "idle" : main.c) : "idle";
      const [tr, cl, dt] = g.children;
      for (const p of g.children) p.setAttribute("d", d);
      tr.setAttribute("style", "stroke:var(--rule)");
      cl.setAttribute("style", on ? `stroke:var(--${c});stroke-opacity:.6` : "stroke:var(--idle);stroke-dasharray:2 6");
      const showDots = on && !main.na;
      dt.style.display = showDots ? "" : "none";
      dt.style.stroke = `var(--${c})`;
      const want = `${dur(s.value)}s`;
      if (dt.style.getPropertyValue("--d") !== want) dt.style.setProperty("--d", want);
      // Sources normally flow towards the hub; charging battery and feed-in flow away from it.
      dt.classList.toggle("rev", s.dir === "out" || m.consumers.includes(s));
      g.querySelector("title")?.remove();
      if (main) { const t = document.createElementNS(SVGNS, "title"); t.textContent = lanes.map((l) => l.title).join("\n"); g.appendChild(t); }
      g.dataset.tags = [s.k, ...new Set(s.lanes.flatMap((l) => l.tags))].join(" ");
    }
    for (const k of Object.keys(this.lines)) if (!live.has(k)) { this.lines[k].remove(); delete this.lines[k]; }
  }

  _applySel() {
    this.root.classList.toggle("sel", !!this.sel);
    this.root.querySelectorAll(".tile,.hub").forEach((t) => t.setAttribute("aria-pressed", t.dataset.k === this.sel));
    // The house is fed by every line, so selecting it keeps all of them lit.
    const lit = (g) => !this.sel || this.sel === "house" || g.dataset.tags.split(" ").includes(this.sel);
    for (const g of Object.values(this.lines || {})) g.classList.toggle("dim", !lit(g));
  }
}

const f = (n) => n.toFixed(1);

// "1,95 kW" -> ["1,95", "kW"]
export function splitUnit(t) {
  const i = t.lastIndexOf(" ");
  return i > 0 ? [t.slice(0, i), t.slice(i + 1)] : [t, ""];
}

// Today's hours as a small area chart: measured part solid, forecast dashed, selected hour marked.
export function spark(sr, c, small) {
  const v = sr.v, n = v.length;
  if (n < 2 || !v.some((x) => x != null && x !== 0)) return "";
  const lo = sr.lo ?? Math.min(0, ...v.filter((x) => x != null)), hi = sr.hi ?? Math.max(1, ...v.filter((x) => x != null));
  const H = 30, X = (i) => (i / (n - 1) * 100).toFixed(2), Y = (x) => (H - 2 - (x - lo) / (hi - lo || 1) * (H - 4)).toFixed(2), zero = Y(Math.max(lo, 0));
  const seg = (from, to) => {
    let d = "", pen = false;
    for (let i = from; i <= to; i++) {
      if (v[i] == null) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${X(i)},${Y(v[i])}`;
      pen = true;
    }
    return d;
  };
  const cut = sr.fc ?? n - 1, past = seg(0, Math.min(cut, n - 1)), fut = sr.fc != null ? seg(cut, n - 1) : "";
  const last = (() => { for (let i = Math.min(cut, n - 1); i >= 0; i--) if (v[i] != null) return i; return null; })();
  const first = v.findIndex((x) => x != null);
  const area = past && last != null && !small ? `<path d="${past}L${X(last)},${zero}L${X(first)},${zero}Z" style="fill:var(--${c})" fill-opacity=".16" stroke="none"/>` : "";
  const smallArea = past && last != null && small ? `<path d="${past}L${X(last)},${H}L${X(first)},${H}Z" style="fill:var(--${c})" fill-opacity=".2" stroke="none"/><path d="${past}" fill="none" style="stroke:var(--${c})" stroke-opacity=".7" stroke-width="1.2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>` : "";
  const mark = sr.sel != null && sr.sel >= 0 && sr.sel < n && !small
    ? `<line x1="${X(sr.sel)}" x2="${X(sr.sel)}" y1="0" y2="${H}" style="stroke:var(--${c})" stroke-opacity=".55" vector-effect="non-scaling-stroke"/>` : "";
  return `<svg class="sp" viewBox="0 0 100 ${H}" preserveAspectRatio="none" aria-hidden="true">`
    + (small ? smallArea : `<line x1="0" x2="100" y1="${zero}" y2="${zero}" stroke="var(--rule)" stroke-dasharray="2 3" vector-effect="non-scaling-stroke"/>${area}`
      + `<path d="${past}" fill="none" style="stroke:var(--${c})" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`
      + (fut ? `<path d="${fut}" fill="none" style="stroke:var(--${c})" stroke-opacity=".55" stroke-width="1.4" stroke-dasharray="3 3" vector-effect="non-scaling-stroke"/>` : "") + mark)
    + "</svg>";
}
