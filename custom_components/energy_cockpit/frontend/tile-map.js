// Energy flow as tiles with a distribution hub, desktop arrows and a compact mobile layout.
// Pure rendering: the panel builds the model, this draws it. Same model as before:
//   { sources: [Station], consumers: [Station], hub: {label, valueText, mix:[{c,w}], caption} }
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
const SVGNS = "http://www.w3.org/2000/svg";

// Dot speed follows power, in a few steps so a value that wobbles does not restart the animation.
const dur = (w) => (w >= 5000 ? 0.7 : w >= 2000 ? 0.95 : w >= 700 ? 1.3 : w >= 200 ? 1.8 : 2.4);

export const STYLE = `
.tm{position:relative;isolation:isolate;display:grid;grid-template-columns:minmax(0,224px) 168px minmax(0,330px);justify-content:center;align-items:start;gap:clamp(36px,5.5vw,84px);padding:10px 0}
.tm>svg.ln{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible;z-index:-1}
.tm .col,.tm .inactive-list{display:grid;gap:8px;min-width:0}
.tm .src{grid-column:1}.tm .dst{grid-column:3}
.tm .col h4{margin:0;font-size:12px;font-weight:600;color:var(--mute)}
.tm .inactive summary{padding:5px 2px;color:var(--mute);font-size:12px;cursor:pointer}
.tm .inactive-list{margin-top:5px}
.tm .tile{--c:var(--mute);display:grid;grid-template-columns:32px minmax(0,1fr);align-items:center;gap:5px 10px;width:100%;min-height:56px;padding:8px 10px;border:1px solid var(--rule);border-radius:11px;background:var(--surface-alt);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.tm .tile:hover,.tm .tile[aria-pressed=true]{border-color:var(--c)}
.tm .tile:focus-visible,.tm .hub:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.tm .tile[data-primary]{grid-template-columns:44px minmax(0,1fr);gap:8px 12px;padding:13px 14px;border-color:color-mix(in srgb,var(--c) 55%,var(--rule));background:linear-gradient(135deg,color-mix(in srgb,var(--c) 9%,var(--surface-alt)),color-mix(in srgb,var(--c) 3%,var(--surface-alt)))}
.tm .tile[data-primary] .ic{width:44px;height:44px}.tm .tile[data-primary] .ic svg{width:23px;height:23px}
.tm .tile[data-dim]{opacity:.57}
.tm .tile.idle{--c:var(--idle)}
.tm:not(.v) .tile{box-shadow:0 1px 2px color-mix(in srgb,var(--ink) 9%,transparent),0 4px 12px -6px color-mix(in srgb,var(--ink) 14%,transparent)}
.tm:not(.v) .tile:not(.idle):not(.rest){border-left:3px solid var(--c)}
.tm:not(.v) .tile[data-tier=s]{min-height:40px;padding:5px 9px;gap:3px 8px;grid-template-columns:24px minmax(0,1fr);box-shadow:none}
.tm:not(.v) .tile[data-tier=s] .ic{width:24px;height:24px;border-radius:7px}.tm:not(.v) .tile[data-tier=s] .ic svg{width:14px;height:14px}
.tm:not(.v) .tile[data-tier=s] .tile-label{font-size:12px}
.tm:not(.v) .tile[data-tier=s] .tv b{font-size:14px}
.tm:not(.v) .tile[data-tier=s] small,.tm:not(.v) .tile[data-tier=s] .tile-extra{display:none}
.tm:not(.v) .tile[data-tier=l]{padding:10px 12px;grid-template-columns:38px minmax(0,1fr)}
.tm:not(.v) .tile[data-tier=l] .ic{width:38px;height:38px}.tm:not(.v) .tile[data-tier=l] .ic svg{width:20px;height:20px}
.tm:not(.v) .tile[data-tier=l] .tv b{font-size:22px;letter-spacing:-.03em}
.tm .tile-share{margin-left:auto;padding:1px 6px;border-radius:99px;background:color-mix(in srgb,var(--c) 13%,var(--surface));color:color-mix(in srgb,var(--c) 55%,var(--ink));font:600 11px/1.5 var(--mono)}
.tm .tile.idle .tile-share,.tm .tile[data-tier=s] .tile-share{display:none}
.tm .tile.rest{border-style:dashed;background:transparent}
.tm .ic{display:grid;place-items:center;width:32px;height:32px;border-radius:8px;color:var(--c);background:color-mix(in srgb,var(--c) 14%,var(--surface))}
.tm .ic svg{width:17px;height:17px}
.tm .tile-body{min-width:0}
.tm .tile-label{display:flex;align-items:center;gap:6px;color:var(--mute);font-size:13px;line-height:1.2}
.tm .tile-label .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm .tile-label .mix-dot{width:7px;height:7px;flex:none;border-radius:50%;background:var(--origin)}
.tm .tv{display:flex;align-items:baseline;gap:4px;white-space:nowrap}
.tm .tv b,.tm .hub b{font:600 16px/1.2 var(--mono);letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.tm .tv span,.tm .hub b span{font:400 12px var(--sans);color:var(--mute)}
.tm .tile[data-primary] .tv b{font-size:28px;letter-spacing:-.04em}
.tm .src .tv b{font-size:20px}
.tm:not(.v) .dst>.tile:not([data-primary]):not([data-tier]) .tv b{font-size:18px}
.tm .idle .tv b,.tm .tv b.na{color:var(--mute)}
.tm .tv b.na{font:600 13px/1.25 var(--sans);white-space:normal}
.tm .tile-values{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 6px;margin-top:3px}
.tm .tile-status{color:var(--accent);font-size:12px}
.tm .tile[data-primary] .tile-status{flex-basis:100%}
.tm .tile small{display:block;color:var(--faint);font-size:12px;line-height:1.25;margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm:not(.v) .dst>.tile:not([data-primary]) .tile-body{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:baseline;gap:0 6px}
.tm:not(.v) .dst>.tile:not([data-primary]) .tile-values{justify-content:flex-end;margin:0}
.tm:not(.v) .dst>.tile:not([data-primary]) .tile-body small{grid-column:1/-1}
.tm .tile-extra{grid-column:2;min-width:0}
.tm .tile-mix{display:flex;gap:2px;height:4px;border-radius:4px;overflow:hidden}
.tm .tile-mix i{background:var(--origin)}
.sp{display:block;width:100%;height:30px;margin-top:6px;overflow:visible}
.tm .tile .sp{height:20px;margin-top:0}
.tm .socb{display:flex;align-items:center;gap:7px;font:600 11px var(--mono);color:var(--mute)}
.tm .soc-track{flex:1;height:4px;border-radius:4px;background:var(--rule);overflow:hidden}
.tm .socb i{display:block;height:100%;background:var(--c)}
.tm .hub{--glow:var(--mute);position:relative;grid-column:2;align-self:center;display:grid;place-items:center;width:100%;aspect-ratio:1;margin-top:0;padding:14px;border:1px solid color-mix(in srgb,var(--glow) 35%,var(--rule));border-radius:50%;background:radial-gradient(circle at 50% 38%,color-mix(in srgb,var(--glow) 12%,var(--surface-alt)),var(--surface-alt) 72%);box-shadow:0 0 0 5px color-mix(in srgb,var(--glow) 7%,transparent),0 8px 28px -8px color-mix(in srgb,var(--glow) 55%,transparent);color:var(--ink);font:inherit;cursor:pointer}
.tm .hub:hover,.tm .hub[aria-pressed=true]{border-color:var(--accent)}
.tm .hub::before{content:"";position:absolute;inset:6px;border-radius:50%;background:conic-gradient(var(--mix,var(--rule) 0% 100%));mask:radial-gradient(farthest-side,transparent calc(100% - 7px),#000 calc(100% - 6.5px))}
.tm .hub-reading{display:grid;justify-items:center;gap:3px}
.tm .hub b{font-size:34px;letter-spacing:-.045em;white-space:nowrap}
.tm .hub.long b{font-size:27px}
.tm .hub b span{margin-left:4px}
.tm .hub small{font-size:12px;color:var(--mute);text-align:center;line-height:1.25}
.tm .hub .hub-own{white-space:nowrap;font-size:11px;padding:1px 7px;border-radius:99px;background:color-mix(in srgb,var(--glow) 14%,var(--surface));color:var(--ink);font-weight:600}
.tm .hub .hub-est{font-size:11px;color:var(--faint)}
.ln path{stroke-linecap:round;stroke-linejoin:round}.ln .cl,.ln .dt{fill:none}
.ln .wire{opacity:.9;transition:opacity .2s}.ln .wire.dim{opacity:var(--ln-dim,.2)}
.ln .wire.dim .dt{opacity:0}
.ln .dt{animation:tmflow var(--d,1.6s) linear infinite}
.ln .dt.rev{animation-direction:reverse}
.tm.paused .ln .dt,#map.fc .ln .dt{animation-play-state:paused;opacity:0}
#map.fc .ln{opacity:.83}
:host([dark]) #map.fc .ln{opacity:.67}
#map.fc .ln .cl{stroke-dasharray:3 5}
@keyframes tmflow{to{stroke-dashoffset:-24}}
@media(prefers-reduced-motion:reduce){.ln .dt{animation:none;opacity:0}.ln .wire{transition:none}}
.tm.v{grid-template-columns:minmax(0,1fr);gap:10px;padding:4px 0 7px}
.tm.v > .ln{display:none}
.tm.v .col{grid-column:1;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 8px}
.tm.v .col h4,.tm.v .inactive,.tm.v .tile[data-primary],.tm.v .tile:only-of-type{grid-column:1/-1}
.tm.v .dst>.tile:last-of-type:nth-of-type(even){grid-column:1/-1}
.tm.v.three .dst{grid-template-columns:repeat(3,minmax(0,1fr))}
.tm.v.three .dst>.tile:not([data-primary]){grid-column:auto;grid-template-columns:minmax(0,1fr);align-content:start;min-height:84px}
.tm.v.three .dst>.tile:not([data-primary]) .ic{width:21px;height:21px}
.tm.v.three .dst>.tile:not([data-primary]) .tile-extra{grid-column:1}
.tm.v .tile{grid-template-columns:26px minmax(0,1fr);padding:6px 7px;gap:4px 6px}
.tm.v .tile .ic{width:26px;height:26px}
.tm.v .tile[data-primary]{grid-template-columns:40px minmax(0,1fr);padding:9px 10px;gap:7px 10px}
.tm.v .tile[data-primary] .ic{width:40px;height:40px}
.tm.v .tile-label{font-size:12px}
.tm.v .tile-label .nm{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.tm.v .tile b{font-size:14px}.tm.v .src .tile b{font-size:16px}.tm.v .tile[data-primary] b{font-size:23px}
.tm.v .tile .sp{height:17px}
.tm.v .hub{grid-column:1;aspect-ratio:auto;margin:0;padding:7px 10px 10px;border-radius:9px;overflow:hidden;box-shadow:none;background:var(--surface-alt)}
.tm.v .hub .hub-own,.tm.v .hub .hub-est{display:none}
.tm.v .hub::before{inset:auto 0 0;height:3px;border-radius:0;mask:none;background:linear-gradient(to right,var(--mix,var(--rule) 0% 100%))}
.tm.v .hub-reading{display:flex;align-items:baseline;justify-content:center;gap:7px;flex-wrap:wrap}
.tm.v .hub b{font-size:15px;letter-spacing:-.02em}
`;

export class TileMap {
  constructor(host, opts) {
    this.host = host;
    this.opts = opts;
    this._t = opts.t || ((k) => k);
    this.sel = null;
    this.sig = "";
    this.tiers = new Map();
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
    this.root.addEventListener("click", (e) => {
      const tile = e.target.closest(".tile,.hub");
      if (!tile) return;
      this.setSelected(this.sel === tile.dataset.k ? null : tile.dataset.k);
      this.opts.onSelect?.(this.sel);
    });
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
    const vertical = width < 640;
    const model = this.opts.build(vertical);
    const sources = model.sources.filter((s) => s.dir !== "out");
    const targets = [...model.consumers, ...model.sources.filter((s) => s.dir === "out")];
    let leader = targets.reduce((best, s) => !s.na && s.value > (best?.value ?? 0) ? s : best, null);
    // The leading tile only changes hands when the newcomer is clearly bigger, so two near-equal
    // loads do not swap places (and rebuild every line) each second.
    const kept = leader && targets.find((s) => s.k === this.leaderKey && !s.na && s.value > 0);
    if (kept && leader.value <= kept.value * 1.15) leader = kept;
    this.leaderKey = leader?.k ?? null;
    // Keep the remaining cards in their familiar order while live values change.
    const ordered = leader ? [leader, ...targets.filter((s) => s !== leader)] : targets;
    const all = [...sources, ...ordered];
    const groups = [sources, ordered].map((stations) => ({
      visible: stations.filter((s) => s.value > 0 || s.na),
      idle: stations.filter((s) => !(s.value > 0) && !s.na),
    }));
    if (this.sel && this.sel !== "house" && !all.some((s) => s.k === this.sel)) {
      this.sel = null;
      this.opts.onSelect?.(null);
    }

    const sig = JSON.stringify([vertical, ...groups.map(({ visible, idle }) => [visible.map((s) => s.k), idle.map((s) => s.k)])]);
    this.root.classList.toggle("three", vertical && width >= 340 && !!leader && groups[1].visible.length === 4);
    let focusKey = null;
    if (sig !== this.sig) {
      this.sig = sig;
      const active = this.root.getRootNode().activeElement;
      if (this.root.contains(active)) focusKey = active.dataset.k;
      const opened = new Set([...this.root.querySelectorAll(".inactive[open]")].map((details) => details.dataset.group));
      this.root.classList.toggle("v", vertical);
      const arrows = ["pv", "grid", "bat", "idle"].map((c) =>
        `<marker id="tm-arrow-${c}" markerWidth="7" markerHeight="7" refX="7" refY="3.5" orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path d="M0 0L7 3.5L0 7Z" style="fill:var(--${c})"/></marker>`).join("");
      const tile = (s) => `<button class="tile" data-k="${esc(s.k)}" type="button" aria-pressed="false"></button>`;
      const column = (cls, key, { visible, idle }) => {
        const open = opened.has(cls) || idle.some((s) => s.k === this.sel || s.k === focusKey);
        const inactive = idle.length ? `<details class="inactive" data-group="${cls}"${open ? " open" : ""}>
          <summary>${esc(this._t("tiles.inactive", { n: idle.length }))}</summary><div class="inactive-list">${idle.map(tile).join("")}</div></details>` : "";
        return `<div class="col ${cls}">${visible.length || idle.length ? `<h4>${esc(this._t(key))}</h4>` : ""}${visible.map(tile).join("")}${inactive}</div>`;
      };
      this.root.innerHTML = `<svg class="ln" aria-hidden="true"><defs>${arrows}</defs></svg>`
        + column("src", "tiles.sources", groups[0])
        + '<button class="hub" data-k="house" type="button" aria-pressed="false"><span class="hub-reading"></span></button>'
        + column("dst", "tiles.destinations", groups[1]);
      this.lines = new Map();
    }
    const weigh = (stations) => {
      const shown = stations.filter((s) => s.value > 0 && !s.na), total = shown.reduce((sum, s) => sum + s.value, 0);
      return (s) => (shown.length > 1 && total > 0 && s.value > 0 && !s.na ? s.value / total : null);
    };
    const shareSrc = weigh(sources), shareDst = weigh(ordered);
    for (const s of sources) this._fill(s, false, false, vertical ? null : shareSrc(s));
    for (const s of ordered) this._fill(s, true, s === leader, vertical ? null : shareDst(s));
    this._hub(model.hub);
    if (!vertical) this._lines(...groups.map(({ visible }) => visible.filter((s) => !s.na && s.lanes.some((lane) => lane.w > 0))));
    this._applySel();
    if (focusKey) this._node(focusKey)?.focus({ preventScroll: true });
  }

  _node(key) {
    return this.root.querySelector(`[data-k="${CSS.escape(key)}"]`);
  }

  // Tile size follows the share of its column (with a margin, so a wobbling value does not flip it).
  _tier(k, share, primary) {
    const was = this.tiers.get(k);
    let tier = null;
    if (share != null && !primary) {
      if (share >= (was === "l" ? 0.12 : 0.17)) tier = "l";
      else if (share < (was === "s" ? 0.05 : 0.035)) tier = "s";
    }
    this.tiers.set(k, tier);
    return tier;
  }

  _fill(s, target, primary = false, share = null) {
    const el = this._node(s.k);
    const tier = this._tier(s.k, share, primary);
    if (tier) el.dataset.tier = tier; else delete el.dataset.tier;
    const color = s.c === "ink" ? (primary ? "accent" : "mute") : s.c;
    const label = target && s.k === "bat" ? this._t("n.batIn") : target && s.k === "grid" ? this._t("n.feedIn") : s.label;
    const status = s.k === "ev" ? s.pill : !target && (s.k === "grid" || s.k === "bat") && !s.na ? s.pill : "";
    const caption = s.k === "ev" ? s.caption : !target || ["bat", "grid", "rest", "more"].includes(s.k) ? s.sub : "";
    const parts = target && !s.na ? s.lanes.filter((lane) => lane.w > 0) : [];
    const origin = (lane) => this._t(({ pv: "n.sun", bat: "n.bat", grid: lane.na ? "n.gridEst" : "n.grid" })[lane.c]);
    const tone = (lane) => lane.na ? "idle" : lane.c;
    const mixLabel = parts.map((lane) => `${origin(lane)} ${this.opts.fmt(lane.w)}`).join(", ");
    const mixTotal = parts.reduce((sum, lane) => sum + lane.w, 0);
    const dot = parts.length === 1 ? `<i class="mix-dot" style="--origin:var(--${tone(parts[0])})" title="${esc(mixLabel)}"></i>` : "";
    const mix = parts.length > 1 ? `<span class="tile-extra tile-mix" aria-hidden="true" title="${esc(mixLabel)}">`
      + parts.map((lane) => `<i style="--origin:var(--${tone(lane)});flex:${lane.w / mixTotal * 100}"></i>`).join("") + "</span>" : "";
    const text = s.na ? this._t("na") : this.opts.fmt(s.value);
    const [num, unit] = s.na ? [this._t("offline"), ""] : splitUnit(text);
    const extra = s.soc != null && s.k === "bat"
      ? `<span class="tile-extra socb"><span class="soc-track"><i style="width:${Math.max(0, Math.min(100, s.soc))}%"></i></span>${Math.round(s.soc)} %</span>`
      : !target && s.series ? `<span class="tile-extra">${spark(s.series, color, false)}</span>` : "";
    el.classList.toggle("idle", !(s.value > 0) || !!s.na);
    el.toggleAttribute("data-primary", primary);
    el.classList.toggle("rest", s.k === "rest");
    el.style.setProperty("--c", `var(--${color})`);
    el.setAttribute("aria-label", [label, text, status, caption, s.k === "bat" && s.soc != null ? this._t("sh.batAria", { p: `${Math.round(s.soc)} %` }) : "", mixLabel].filter(Boolean).join(", "));
    el.title = label;
    el.innerHTML = `<span class="ic">${icon(s.icon)}</span><span class="tile-body"><span class="tile-label"><span class="nm">${esc(label)}</span>${dot}</span>`
      + `<span class="tile-values"><span class="tv"><b${s.na ? ' class="na"' : ""}>${esc(num)}</b>${unit ? `<span>${esc(unit)}</span>` : ""}</span>`
      + (status ? `<span class="tile-status">${esc(status)}</span>` : "")
      + (share != null ? `<span class="tile-share">${share < 0.01 ? "&lt;1" : Math.round(share * 100)} %</span>` : "") + "</span>"
      + (caption ? `<small>${esc(caption)}</small>` : "") + "</span>" + mix + extra;
  }

  _hub(h) {
    const el = this._node("house");
    const total = h.mix.reduce((sum, part) => sum + part.w, 0);
    let end = 0;
    const mix = h.mix.filter((part) => part.w > 0).map((part) => {
      const start = end;
      end += part.w / total * 100;
      return `var(--${part.c}) ${start.toFixed(2)}% ${end.toFixed(2)}%`;
    }).join(", ");
    if (mix) el.style.setProperty("--mix", mix);
    else el.style.removeProperty("--mix");
    const biggest = h.mix.reduce((best, part) => (part.w > (best?.w ?? 0) ? part : best), null);
    el.style.setProperty("--glow", biggest && biggest.c !== "idle" ? `var(--${biggest.c})` : "var(--mute)");
    const own = total > 0 ? h.mix.filter((part) => part.c === "pv" || part.c === "bat").reduce((sum, part) => sum + part.w, 0) / total : null;
    el.setAttribute("aria-label", [h.label, h.valueText, h.caption].filter(Boolean).join(", "));
    const [num, unit] = splitUnit(h.valueText);
    el.classList.toggle("long", num.length > 4);
    el.firstElementChild.innerHTML = `<b>${esc(num)}${unit ? `<span>${esc(unit)}</span>` : ""}</b>`
      + `<small>${esc(h.label)}</small>`
      + (own != null ? `<small class="hub-own">${esc(this._t("hub.own", { p: `${h.caption ? "≈ " : ""}${Math.round(own * 100)}` }))}</small>` : "") + (h.caption ? `<small class="hub-est">${esc(h.caption)}</small>` : "");
  }

  _lines(sources, targets) {
    const svg = this.root.querySelector("svg.ln"), box = this.root.getBoundingClientRect();
    const hb = this._node("house").getBoundingClientRect();
    const cx = hb.left + hb.width / 2 - box.left, cy = hb.top + hb.height / 2 - box.top, radius = hb.width / 2;
    const live = new Set();

    for (const [stations, isTarget] of [[sources, false], [targets, true]]) {
      // Width and strength follow the share of this side's total, so a 3 W load stays a thread.
      const side = stations.reduce((sum, s) => sum + s.lanes.reduce((a, lane) => a + Math.max(0, lane.w), 0), 0) || 1;
      const thick = (w) => 1.3 + 8 * Math.sqrt(Math.max(0, w) / side);
      const spread = Math.min(49, 12 * (stations.length - 1)) * Math.PI / 180;
      stations.forEach((s, index) => {
        const bounds = this._node(s.k).getBoundingClientRect();
        const angle = stations.length > 1 ? -spread + 2 * spread * index / (stations.length - 1) : 0;
        const x = (isTarget ? bounds.left : bounds.right) - box.left;
        const y = (bounds.top + bounds.bottom) / 2 - box.top;
        const lanes = s.lanes.filter((lane) => lane.w > 0);
        lanes.forEach((lane, i) => {
          const key = `${s.k}:${lane.c}`;
          live.add(key);
          const offset = (i - (lanes.length - 1) / 2) * Math.max(5, thick(lane.w) + 1.5);
          const dy = radius * Math.sin(angle) + offset;
          const hy = cy + dy, ty = y + offset;
          const hx = cx + (isTarget ? 1 : -1) * (Math.sqrt(Math.max(0, radius ** 2 - dy ** 2)) - 1);
          const mid = (x + hx) / 2;
          const d = `M${f(x)},${f(ty)}C${f(mid)},${f(ty)} ${f(mid)},${f(hy)} ${f(hx)},${f(hy)}`;
          let g = this.lines.get(key);
          if (!g) {
            g = document.createElementNS(SVGNS, "g");
            g.setAttribute("class", "wire");
            g.innerHTML = '<path class="cl"/><path class="dt" stroke-width="4" stroke-dasharray="0 24"/>';
            svg.appendChild(g);
            this.lines.set(key, g);
          }
          const color = lane.na ? "idle" : lane.c;
          const [line, dots] = g.children;
          line.setAttribute("d", d);
          line.setAttribute("style", `stroke:var(--${color});stroke-width:${thick(lane.w).toFixed(1)};stroke-opacity:${(0.5 + 0.5 * Math.sqrt(Math.max(0, lane.w) / side)).toFixed(2)}${lane.w && !lane.na ? "" : ";stroke-dasharray:2 6"}`);
          const end = isTarget ? "marker-start" : "marker-end";
          line.setAttribute(end, `url(#tm-arrow-${color})`);
          dots.setAttribute("d", d);
          dots.style.display = lane.w > 0 && !lane.na ? "" : "none";
          dots.style.stroke = `var(--${color})`;
          dots.setAttribute("stroke-width", Math.max(3.2, thick(lane.w) * 0.55).toFixed(1));
          dots.style.setProperty("--d", `${dur(lane.w)}s`);
          dots.classList.toggle("rev", isTarget);
          g.dataset.tags = [s.k, ...lane.tags].join(" ");
        });
      });
    }
    for (const [key, g] of this.lines) {
      if (!live.has(key)) { g.remove(); this.lines.delete(key); }
    }
  }

  _applySel() {
    const related = new Set();
    for (const line of this.lines?.values() || []) {
      const tags = line.dataset.tags.split(" ");
      const lit = !this.sel || this.sel === "house" || tags.includes(this.sel);
      line.classList.toggle("dim", !lit);
      if (lit) for (const k of tags) related.add(k);
    }
    this.root.querySelectorAll(".tile,.hub").forEach((tile) => {
      const selected = tile.dataset.k === this.sel;
      tile.setAttribute("aria-pressed", selected);
      tile.toggleAttribute("data-dim", !!this.sel && this.sel !== "house" && !selected && !related.has(tile.dataset.k) && !this.root.classList.contains("v"));
    });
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
