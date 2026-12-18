// Energy flow as ribbons: sources on the left, a distribution bar in the middle, consumers on the
// right. The width of a ribbon is its power. Same model as tile-map.js (the panel builds it):
//   { sources: [Station], consumers: [Station], hub: {label, valueText, mix:[{c,w}], caption} }
// Colours are CSS custom property names without "--" (pv, grid, ret, bat, bat-in, ev, ink, idle).
// The SVG is rebuilt when values change; the running dots take their phase from one shared clock,
// so they do not jump when that happens.

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const f = (n) => n.toFixed(1);
const DOT_S = 1.6;

export const RIBBON_STYLE = `
.rb{--rb-op:.62;position:relative}
:host([dark]) .rb{--rb-op:.74}
.rb svg.rbs{display:block;width:100%;overflow:visible}
.rb .rib{opacity:var(--rb-op);transition:opacity .2s}
.rb .rib.rest{opacity:calc(var(--rb-op) * .55)}
.rb.fresh .rib{animation:rbfade .5s both}
.rb.dim .rib{opacity:.1}.rb.dim .rib.on{opacity:calc(var(--rb-op) + .2)}
.rb .nd{cursor:pointer;transition:opacity .2s}
.rb.dim .nd{opacity:.45}.rb.dim .nd.on{opacity:1}
.rb .nd:focus-visible,.rb .bus:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.rb .fl{fill:none;stroke:var(--ink);stroke-opacity:.38;stroke-width:1.4;stroke-linecap:round;stroke-dasharray:1 15;animation:rbrun ${DOT_S}s linear infinite;pointer-events:none}
.rb.dim .fl{stroke-opacity:.1}.rb.dim .rib.on .fl{stroke-opacity:.55}
.rb.paused .fl,#ribbons.fc .fl{animation-play-state:paused;stroke-opacity:0}
#ribbons.fc .rib{opacity:calc(var(--rb-op) * .65)}
.rb .nm{fill:var(--mute);font-size:13px}
.rb .vl{fill:var(--ink);font-size:19px;font-weight:600;letter-spacing:-.01em}
.rb .vl tspan{fill:var(--mute);font-size:12px;font-weight:400;letter-spacing:0}
.rb .hv{fill:var(--ink);font-size:38px;font-weight:600;letter-spacing:-.03em;text-anchor:middle}
.rb .hv tspan{fill:var(--mute);font-size:15px;font-weight:400;letter-spacing:0}
.rb .hs{fill:var(--mute);font-size:13px;text-anchor:middle}
.rb .hs b{fill:var(--ink);font-weight:600}
.rb .ic{fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.rb .bus{cursor:pointer}
@keyframes rbrun{to{stroke-dashoffset:-16}}
@keyframes rbfade{from{opacity:0}}
@media(prefers-reduced-motion:reduce){.rb .fl{animation:none;stroke-opacity:0}.rb.fresh .rib{animation:none}}
@media(max-width:640px){.rb .vl{font-size:16px}.rb .nm{font-size:12px}.rb .hv{font-size:32px}}
`;

export class FlowRibbons {
  constructor(host, opts) {
    this.host = host;
    this.opts = opts;
    this._t = opts.t || ((k) => k);
    this.sel = null;
    this.sig = "";
    this.width = 0;
    this.root = document.createElement("div");
    this.root.className = "rb";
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
      const n = e.target.closest("[data-k]");
      if (!n) return;
      this.setSelected(this.sel === n.dataset.k ? null : n.dataset.k);
      this.opts.onSelect?.(this.sel);
    });
    this.root.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const n = e.target.closest("[data-k]");
      if (!n) return;
      e.preventDefault();
      n.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    });
    this.root.addEventListener("pointerover", (e) => { const n = e.pointerType === "mouse" && e.target.closest(".nd"); if (n) this._hover(n.dataset.k); });
    this.root.addEventListener("pointerout", (e) => { if (e.pointerType === "mouse" && e.target.closest(".nd")) this._hover(null); });
    this.root.addEventListener("focusin", (e) => { const n = e.target.closest(".nd"); if (n) this._hover(n.dataset.k); });
    this.root.addEventListener("focusout", () => this._hover(null));
  }

  destroy() {
    this._ro.disconnect();
    this.root.remove();
  }

  setPaused(p) {
    this.root.classList.toggle("paused", p);
  }

  setSelected(key) {
    this.sel = key;
    if (!key) this.hover = null;
    this._apply();
  }

  _hover(key) {
    this.hover = key;
    this._apply();
  }

  _apply() {
    const key = this.hover || this.sel;
    const lit = key && key !== "house" ? key : null;
    this.root.classList.toggle("dim", !!lit);
    this.root.querySelectorAll("[data-k]").forEach((n) => {
      n.classList.toggle("on", !!lit && n.dataset.k === lit);
      if (n.classList.contains("nd")) n.setAttribute("aria-pressed", n.dataset.k === this.sel);
    });
  }

  // Names longer than their room end in "…"; the whole name stays as the tooltip.
  _fit() {
    for (const el of this.root.querySelectorAll(".nm[data-w]")) {
      const max = Number(el.dataset.w), full = el.textContent;
      if (!(max > 0) || el.getComputedTextLength() <= max) continue;
      let lo = 0, hi = full.length;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        el.textContent = `${full.slice(0, mid).trimEnd()}…`;
        if (el.getComputedTextLength() <= max) lo = mid; else hi = mid - 1;
      }
      el.textContent = `${full.slice(0, lo).trimEnd()}…`;
      el.insertAdjacentHTML("afterbegin", `<title>${esc(full)}</title>`);
    }
  }

  draw() {
    const W = this.host.clientWidth;
    if (!W) return;
    const { fmt, icons, split } = this.opts, narrow = W < 640;
    const model = this.opts.build(narrow);
    const colour = (s) => (s.c === "ink" ? "mute" : s.c);
    const live = (s) => !s.na && s.value > 0;
    const src = model.sources.filter((s) => s.dir !== "out" && live(s));
    const dst = [...model.consumers, ...model.sources.filter((s) => s.dir === "out")].filter(live);
    const inTotal = src.reduce((a, s) => a + s.value, 0), outTotal = dst.reduce((a, s) => a + s.value, 0);
    const total = Math.max(inTotal, outTotal);
    if (!(total > 0)) {
      this.sig = "";
      this.pic = ""; // the next picture is drawn even when it equals the one before the gap
      this.root.innerHTML = `<p class="rest" style="margin:6px 4px">${esc(this._t("band.nothing"))}</p>`;
      return;
    }

    const labelW = narrow ? 112 : Math.min(210, Math.max(150, W * 0.2)), busW = 12, busX = W / 2 - busW / 2;
    const xl = labelW, xr = W - labelW, SLOT = 52, GAP = 8, TOP = 84;
    const scale = Math.min(0.056, 250 / total);
    const th = (w) => Math.max(3, w * scale);
    const stackH = (list) => list.reduce((a, s) => a + Math.max(SLOT, th(s.value)), 0) + GAP * Math.max(0, list.length - 1);
    const stripe = (list) => list.reduce((a, s) => a + th(s.value), 0);
    const busH = Math.max(stripe(src), stripe(dst)), colH = Math.max(stackH(src), stackH(dst), busH);
    const H = TOP + colH + 8, busY = TOP + (colH - busH) / 2;
    const phase = -((performance.now() / 1000) % DOT_S).toFixed(2);

    const sig = JSON.stringify([narrow, src.map((s) => s.k), dst.map((s) => s.k)]);
    const fresh = sig !== this.sig;
    this.sig = sig;

    let defs = "", rib = "", nodes = "";
    const ribbon = (x0, ya, yb, x1, za, zb) => {
      const m = (x0 + x1) / 2;
      return `M${f(x0)},${f(ya)}C${f(m)},${f(ya)} ${f(m)},${f(za)} ${f(x1)},${f(za)}L${f(x1)},${f(zb)}C${f(m)},${f(zb)} ${f(m)},${f(yb)} ${f(x0)},${f(yb)}Z`;
    };
    const centre = (x0, y0, x1, y1) => { const m = (x0 + x1) / 2; return `M${f(x0)},${f(y0)}C${f(m)},${f(y0)} ${f(m)},${f(y1)} ${f(x1)},${f(y1)}`; };

    const side = (list, left) => {
      let y = TOP + (colH - stackH(list)) / 2, bus = busY + (busH - stripe(list)) / 2;
      list.forEach((s, i) => {
        const t = th(s.value), slot = Math.max(SLOT, t), cy = y + slot / 2, p = bus, q = bus + t;
        y += slot + GAP; bus += t;
        const id = `${left ? "l" : "r"}${i}`, c = colour(s), x0 = left ? xl : xr, x1 = left ? busX : busX + busW;
        const a = cy - t / 2, b = cy + t / 2;
        defs += `<linearGradient id="rb${id}" gradientUnits="userSpaceOnUse" x1="${f(x0)}" x2="${f(x1)}" y1="0" y2="0">`
          + (left ? `<stop offset="0" stop-color="var(--${c})"/><stop offset="1" stop-color="var(--${c})" stop-opacity=".55"/>`
            : `<stop offset="0" stop-color="var(--${c})" stop-opacity=".55"/><stop offset="1" stop-color="var(--${c})"/>`) + "</linearGradient>";
        rib += `<g class="rib${s.k === "rest" ? " rest" : ""}" data-k="${esc(s.k)}"><path d="${left ? ribbon(x0, a, b, x1, p, q) : ribbon(x1, p, q, x0, a, b)}" fill="url(#rb${id})"/>`
          + `<path class="fl" style="animation-delay:${phase}s" d="${left ? centre(x0, cy, x1, (p + q) / 2) : centre(x1, (p + q) / 2, x0, cy)}"/></g>`;
        const text = fmt(s.value), [num, unit] = split(text);
        const off = narrow ? 0 : 28, tx = left ? off : xr + 16 + off, ix = left ? 0 : xr + 16, mx = left ? xl - 6 : xr;
        const mark = s.k === "rest" ? ` fill="none" stroke="var(--${c})" stroke-dasharray="3 3" stroke-width="1.5"` : ` fill="var(--${c})"`;
        nodes += `<g class="nd" data-k="${esc(s.k)}" tabindex="0" role="button" aria-pressed="false" aria-label="${esc(`${s.label}, ${text}`)}">`
          + `<rect x="${mx}" y="${f(a)}" width="6" height="${f(Math.max(t, 3))}" rx="3"${mark}/>`
          + (narrow ? "" : `<g transform="translate(${ix},${f(cy - 11)})"><svg class="ic" viewBox="0 0 24 24" width="22" height="22" style="stroke:var(--${c})">${icons[s.icon] || icons.plug}</svg></g>`)
          + `<text x="${tx}" y="${f(cy - 3)}" class="nm" data-w="${f(left ? xl - 12 - tx : W - tx)}">${esc(s.k === "grid" && s.dir === "out" ? this._t("n.feedIn") : s.label)}</text>`
          + `<text x="${tx}" y="${f(cy + 17)}" class="vl">${esc(num)}${unit ? `<tspan dx="3">${esc(unit)}</tspan>` : ""}</text></g>`;
      });
    };
    side(src, true);
    side(dst, false);

    // the bar shows where the power comes from, in the colours of the sources
    let acc = 0, stops = "";
    for (const s of src) {
      const h = th(s.value) / (stripe(src) || 1) * 100;
      stops += `<stop offset="${f(acc)}%" stop-color="var(--${colour(s)})"/><stop offset="${f(acc + h)}%" stop-color="var(--${colour(s)})"/>`;
      acc += h;
    }
    defs += `<linearGradient id="rbbus" x1="0" x2="0" y1="0" y2="1">${stops}</linearGradient>`;

    const h = model.hub, [hn, hu] = split(h.valueText || fmt(total));
    const totalMix = (h.mix || []).reduce((a, p) => a + p.w, 0);
    const own = h.own !== undefined ? h.own : totalMix > 0 ? h.mix.filter((p) => p.c === "pv" || p.c === "bat" || p.c === "bkw").reduce((a, p) => a + p.w, 0) / totalMix : null;
    const hub = `<text class="hv" x="${f(W / 2)}" y="36">${esc(hn)}${hu ? `<tspan dx="5">${esc(hu)}</tspan>` : ""}</text>`
      + (own != null ? `<text class="hs" x="${f(W / 2)}" y="58"><tspan style="fill:var(--ink);font-weight:600">${h.caption ? "≈ " : ""}${Math.round(own * 100)} %</tspan> ${esc(this._t("hub.ownRest"))}</text>` : "");

    this.root.classList.toggle("fresh", fresh);
    const html = `<svg class="rbs" viewBox="0 0 ${W} ${f(H)}" height="${f(H)}" role="group" aria-label="${esc(this._t("flow.title"))}"><defs>${defs}</defs>${hub}`
      + `<g>${rib}</g><rect class="bus" data-k="house" tabindex="0" role="button" aria-label="${esc([h.label, h.valueText].filter(Boolean).join(", "))}" x="${f(busX)}" y="${f(busY)}" width="${busW}" height="${f(busH)}" rx="6" fill="url(#rbbus)" stroke="transparent" stroke-width="14" pointer-events="all"/>${nodes}</svg>`;
    // The same picture stays as it is; a new one keeps the keyboard where it was.
    const pic = html.replaceAll(`animation-delay:${phase}s`, "");
    if (pic !== this.pic) {
      const at = this.root.getRootNode().activeElement, k = this.root.contains(at) ? at.dataset.k : null;
      this.pic = pic;
      this.root.innerHTML = html;
      this._fit();
      if (k) this.root.querySelector(`[tabindex][data-k="${CSS.escape(k)}"]`)?.focus({ preventScroll: true });
    }
    this._apply();
  }
}
