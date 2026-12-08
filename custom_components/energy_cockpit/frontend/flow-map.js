// Energy Cockpit transit map: sources -> house -> consumers as a metro-style line plan.
// Ported from mockup/index.html. Pure rendering: the panel builds the model, this draws it.
//
// Model (returned by the build callback, which gets `vertical` so the panel can group
// small consumers on narrow screens):
//   { sources: [Station], consumers: [Station], hub: {label, value, mix:[{c,s}], caption} }
//   Station: { k, label, sub, value, na, c, icon, dir: "in"|"out", lanes: [Lane], pulse }
//   Lane:    { c, w (watts), title, tags: [station keys], na }
// Colours are CSS custom property names without the leading "--" (pv, grid, ret, bat, bat-in, ev, ink, idle).

const NS = "http://www.w3.org/2000/svg";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const cut = (s, n) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s);

export const ICONS = {
  sun: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  grid: '<path d="M12 2 7 22M12 2l5 20M8.5 15h7M9.6 10h4.8M5 6h14M7 6l5 4 5-4"/>',
  bat: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10.5v3M6.5 10v4M9.5 10v4"/>',
  car: '<path d="M3 16v-3l2-5h14l2 5v3z"/><circle cx="7.5" cy="16.5" r="1.8"/><circle cx="16.5" cy="16.5" r="1.8"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
  dots: '<circle cx="6" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18" cy="12" r="1.3"/>',
};

// Line width from power: square root keeps 50 W visible and 11 kW from flooding the map.
export const lineWidth = (w) => (w > 0 ? Math.max(4, Math.min(26, 3 + Math.sqrt(w) * 0.48)) : 3);

const clean = (P) => {
  P = P.filter((p, i) => !i || Math.hypot(p.x - P[i - 1].x, p.y - P[i - 1].y) > 0.5);
  return P.length < 2 ? [P[0], { x: P[0].x + 0.01, y: P[0].y + 1 }] : P;
};

// Orthogonal route with one 45° diagonal in the middle, like a metro map.
function route(a, b, vert) {
  if (!vert) {
    const dx = b.x - a.x, dy = b.y - a.y, s = Math.sign(dx) || 1, d = Math.min(Math.abs(dy), Math.abs(dx)), m = (Math.abs(dx) - d) / 2;
    return [a, { x: a.x + s * m, y: a.y }, { x: a.x + s * (m + d), y: b.y }, b];
  }
  const dx = b.x - a.x, dy = b.y - a.y, s = Math.sign(dy) || 1, d = Math.min(Math.abs(dx), Math.abs(dy)), m = (Math.abs(dy) - d) / 2;
  return [a, { x: a.x, y: a.y + s * m }, { x: b.x, y: a.y + s * (m + d) }, b];
}

const nrm = (p, q) => { const dx = q.x - p.x, dy = q.y - p.y, l = Math.hypot(dx, dy) || 1; return { x: -dy / l, y: dx / l }; };

// Parallel offset of a polyline (mitre joins), used for lanes side by side in one corridor.
function offset(P, d) {
  P = clean(P);
  if (!d) return P;
  return P.map((p, i) => {
    const n1 = i > 0 ? nrm(P[i - 1], p) : null, n2 = i < P.length - 1 ? nrm(p, P[i + 1]) : null;
    if (!n1 || !n2) { const n = n1 || n2; return { x: p.x + n.x * d, y: p.y + n.y * d }; }
    let nx = n1.x + n2.x, ny = n1.y + n2.y;
    const l = Math.hypot(nx, ny);
    if (l < 1e-6) return { x: p.x + n1.x * d, y: p.y + n1.y * d };
    nx /= l; ny /= l;
    const c = nx * n1.x + ny * n1.y;
    return { x: p.x + nx * d / c, y: p.y + ny * d / c };
  });
}

function round(P, r) {
  P = clean(P);
  let s = `M${P[0].x.toFixed(1)},${P[0].y.toFixed(1)}`;
  for (let i = 1; i < P.length - 1; i++) {
    const p = P[i], a = P[i - 1], b = P[i + 1], la = Math.hypot(p.x - a.x, p.y - a.y), lb = Math.hypot(b.x - p.x, b.y - p.y);
    const rr = Math.min(r, la / 2, lb / 2);
    const u = { x: p.x - (p.x - a.x) / la * rr, y: p.y - (p.y - a.y) / la * rr }, v = { x: p.x + (b.x - p.x) / lb * rr, y: p.y + (b.y - p.y) / lb * rr };
    s += `L${u.x.toFixed(1)},${u.y.toFixed(1)}Q${p.x.toFixed(1)},${p.y.toFixed(1)} ${v.x.toFixed(1)},${v.y.toFixed(1)}`;
  }
  const e = P[P.length - 1];
  return `${s}L${e.x.toFixed(1)},${e.y.toFixed(1)}`;
}

const corridorWidth = (st) => {
  const t = st.lanes.filter((l) => l.w > 0).reduce((a, l) => a + Math.max(2.5, l.lw), 0);
  return t || 3;
};

export class FlowMap {
  /**
   * @param {HTMLElement} host  element the map fills (its width drives the layout)
   * @param {object} opts  { build(vertical) -> model, fmt(w) -> string, onSelect(key) }
   */
  constructor(host, opts) {
    this.host = host;
    this.opts = opts;
    this.sel = null;
    this.paused = false;
    this.trains = [];
    this.visible = true;
    this.width = 0;
    this.reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.svg = document.createElementNS(NS, "svg");
    this.svg.setAttribute("role", "group");
    this.svg.setAttribute("aria-label", "Energiefluss als Liniennetzplan");
    host.appendChild(this.svg);
    this._ro = new ResizeObserver(() => {
      const w = host.clientWidth;
      if (w && w !== this.width) { this.width = w; this.draw(); }
    });
    this._ro.observe(host);
    this._io = new IntersectionObserver((es) => { this.visible = es[0].isIntersecting; });
    this._io.observe(host);
    this._last = 0;
    this._raf = requestAnimationFrame(this._loop);
  }

  destroy() {
    cancelAnimationFrame(this._raf);
    this._ro.disconnect();
    this._io.disconnect();
    this.svg.remove();
  }

  select(key) {
    this.sel = this.sel === key ? null : key;
    this.opts.onSelect?.(this.sel);
    this.draw();
  }

  draw() {
    const W = this.host.clientWidth;
    if (!W) return;
    const vert = W < 640;
    const model = this.opts.build(vert);
    const val = (st) => (st.na ? "nicht verfügbar" : this.opts.fmt(st.value));
    for (const st of [...model.sources, ...model.consumers]) for (const l of st.lanes) l.lw = l.w > 0 ? Math.max(2.5, l.share * lineWidth(st.value)) : 0;

    const S = model.sources, C = model.consumers, nS = S.length, nC = C.length;
    const H = vert ? 640 : Math.max(420, Math.max(nS, nC) * 76 + 72);
    this.svg.setAttribute("width", W);
    this.svg.setAttribute("height", H);
    this.svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

    const x0 = vert ? 34 : 212, x1 = vert ? W - 34 : W - 222, y0 = vert ? 84 : 36, y1 = vert ? H - 128 : H - 36;
    const spread = (i, n, a, b) => a + (i + 0.5) / n * (b - a);
    const P = {};
    S.forEach((st, i) => { P[st.k] = vert ? { x: spread(i, nS, x0, x1), y: y0 } : { x: x0, y: spread(i, nS, y0, y1) }; });
    C.forEach((st, i) => { P[st.k] = vert ? { x: spread(i, nC, x0, x1), y: y1 } : { x: x1, y: spread(i, nC, y0, y1) }; });

    // Hub size follows the corridors that dock on it, so fat lines never overlap.
    const gap = 10;
    const need = (list) => list.reduce((a, st) => a + corridorWidth(st) + gap, gap);
    const hc = vert ? { x: W / 2, y: y0 + 0.5 * (y1 - y0) } : { x: x0 + 0.5 * (x1 - x0), y: (y0 + y1) / 2 };
    const hw = vert ? Math.min(W - 80, Math.max(200, need(S), need(C))) : 150;
    const hh = vert ? 88 : Math.min(y1 - y0, Math.max(150, need(S), need(C)));
    const hub = { l: hc.x - hw / 2, r: hc.x + hw / 2, t: hc.y - hh / 2, b: hc.y + hh / 2 };
    const docks = (list, side) => {
      const len = vert ? hw : hh, tot = need(list) - gap;
      let pos = (len - tot) / 2;
      const out = {};
      for (const st of list) {
        const w = corridorWidth(st) + gap;
        const c = pos + w / 2;
        pos += w;
        out[st.k] = vert ? { x: hub.l + c, y: side === "in" ? hub.t : hub.b } : { x: side === "in" ? hub.l : hub.r, y: hub.t + c };
      }
      return out;
    };
    const dockIn = docks(S, "in"), dockOut = docks(C, "out");

    const R = vert ? 16 : 24;
    let under = "", lines = "";
    const segs = [];
    const corridor = (pts, st) => {
      const lanes = st.lanes.filter((l) => l.w > 0);
      const allTags = [st.k, ...new Set(st.lanes.flatMap((l) => l.tags))].join(" ");
      if (!lanes.length) {
        lines += `<path d="${round(pts, R)}" fill="none" stroke="var(--idle)" stroke-width="3" stroke-dasharray="1 8" stroke-linecap="round" class="ln" data-tags="${esc(allTags)}"/>`;
        return;
      }
      const tot = lanes.reduce((a, l) => a + l.lw, 0), main = lanes.reduce((a, l) => (l.w > a.w ? l : a)).c, d0 = round(pts, R);
      under += `<path d="${d0}" fill="none" stroke="var(--${main})" stroke-opacity=".13" stroke-width="${tot + 14}" stroke-linecap="round" stroke-linejoin="round" class="ln" data-tags="${esc(allTags)}"/>`
        + `<path d="${d0}" fill="none" stroke="var(--bg)" stroke-width="${tot + 5}" stroke-linecap="round" stroke-linejoin="round"/>`;
      let o = -tot / 2;
      for (const l of lanes) {
        const d = round(offset(pts, o + l.lw / 2), R), tg = [st.k, ...l.tags].join(" ");
        lines += `<path d="${d}" fill="none" stroke="var(--${l.na ? "idle" : l.c})" stroke-width="${Math.max(2, l.lw - (lanes.length > 1 ? 1.5 : 0))}" stroke-linecap="round" stroke-linejoin="round" class="ln" data-tags="${esc(tg)}"><title>${esc(l.title)}</title></path>`;
        if (!l.na) segs.push({ d, lw: l.lw, w: l.w, tags: [st.k, ...l.tags] });
        o += l.lw;
      }
    };
    for (const st of S) corridor(st.dir === "out" ? route(dockIn[st.k], P[st.k], vert) : route(P[st.k], dockIn[st.k], vert), st);
    for (const st of C) corridor(route(dockOut[st.k], P[st.k], vert), st);

    // Interchange (the house).
    let bar = "", bx = hc.x - 36;
    for (const { c, s } of model.hub.mix) if (s > 0) { bar += `<rect x="${bx}" y="${hc.y + 20}" width="${72 * s}" height="6" style="fill:var(--${c})"/>`; bx += 72 * s; }
    const top = `<g role="img" aria-label="${esc(`${model.hub.label} ${model.hub.valueText}, ${model.hub.caption}`)}"><rect x="${hub.l}" y="${hub.t}" width="${hw}" height="${hh}" rx="${vert ? 22 : 28}" fill="var(--bg)" stroke="var(--ink)" stroke-width="4"/>`
      + `<text x="${hc.x}" y="${hc.y - (vert ? 14 : 26)}" text-anchor="middle" font-size="13" style="fill:var(--mute)">${esc(model.hub.label)}</text>`
      + `<text x="${hc.x}" y="${hc.y + (vert ? 10 : 4)}" text-anchor="middle" class="v" font-size="${vert ? 22 : 26}" font-weight="800" style="fill:var(--ink)">${esc(model.hub.valueText)}</text>`
      + `<clipPath id="hbclip"><rect x="${hc.x - 36}" y="${hc.y + 20}" width="72" height="6" rx="3"/></clipPath><rect x="${hc.x - 36}" y="${hc.y + 20}" width="72" height="6" rx="3" style="fill:var(--rule)"/><g clip-path="url(#hbclip)">${bar}</g>`
      + (vert ? "" : `<text x="${hc.x}" y="${hc.y + 48}" text-anchor="middle" font-size="13" style="fill:var(--mute)">${esc(model.hub.caption)}</text>`) + "</g>";

    // Stations.
    const station = (st, i, src) => {
      const p = P[st.k], on = st.value > 0 && !st.na, col = on ? `var(--${st.c || "ink"})` : "var(--idle)";
      const value = st.na && vert ? "offline" : val(st);
      let g = `<g class="st" tabindex="0" role="button" aria-pressed="${this.sel === st.k}" aria-label="${esc(`${st.label}: ${val(st)}${st.sub ? `, ${st.sub}` : ""}`)}" data-k="${esc(st.k)}"><title>${esc(st.label)}</title>`;
      if (!vert) {
        const hit = src ? `x="0" y="${p.y - 32}" width="${p.x + 14}" height="64"` : `x="${p.x - 16}" y="${p.y - 32}" width="${W - p.x + 12}" height="64"`;
        g += `<rect class="ring" fill="transparent" ${hit} rx="12"/>`;
        g += `<circle cx="${p.x}" cy="${p.y}" r="10" fill="var(--bg)" stroke="${col}" stroke-width="5"/>`;
        if (on && st.pulse) g += `<circle cx="${p.x}" cy="${p.y}" r="16" fill="none" stroke="${col}" stroke-width="2" class="pulse"/>`;
        const ix = src ? 4 : p.x + 24, tx = src ? 42 : p.x + 62, chars = src ? 22 : Math.max(10, Math.floor((W - tx - 8) / 7.4));
        g += `<rect x="${ix}" y="${p.y - 14}" width="28" height="28" rx="8" fill="${col}"/><g transform="translate(${ix + 5},${p.y - 9}) scale(.75)" fill="none" stroke="var(--bg)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${ICONS[st.icon] || ICONS.plug}</g>`;
        g += `<text x="${tx}" y="${p.y - 14}" font-size="13" style="fill:var(--mute)">${esc(cut(st.label, chars))}</text>`
          + `<text x="${tx}" y="${p.y + 5}" class="${st.na ? "" : "v"}" font-size="${st.na ? 14 : 17}" font-weight="${st.na ? 600 : 800}" style="fill:var(--${st.na ? "mute" : "ink"})">${esc(value)}</text>`;
        if (st.sub) g += `<text x="${tx}" y="${p.y + 23}" font-size="13" style="fill:var(--mute)">${esc(cut(st.sub, chars + 4))}</text>`;
      } else {
        const n = src ? nS : nC, slot = (x1 - x0) / Math.max(1, n), chars = Math.max(6, Math.floor((slot + (src ? 0 : slot) - 6) / 6.6));
        const low = !src && i % 2 === 1, ty = src ? p.y - 44 : p.y + (low ? 78 : 36);
        g += `<rect class="ring" fill="transparent" x="${p.x - 38}" y="${src ? p.y - 64 : p.y - 16}" width="76" height="${src ? 80 : low ? 112 : 72}" rx="12"/>`;
        if (low) g += `<line x1="${p.x}" x2="${p.x}" y1="${p.y + 12}" y2="${p.y + 42}" stroke="var(--rule)" stroke-width="1.5"/>`;
        g += `<circle cx="${p.x}" cy="${p.y}" r="8" fill="var(--bg)" stroke="${col}" stroke-width="4"/>`;
        if (on && st.pulse) g += `<circle cx="${p.x}" cy="${p.y}" r="13" fill="none" stroke="${col}" stroke-width="2" class="pulse"/>`;
        g += `<text x="${p.x}" y="${ty}" text-anchor="middle" font-size="13" style="fill:var(--mute)">${esc(cut(st.short || st.label, chars))}</text>`
          + `<text x="${p.x}" y="${ty + 19}" text-anchor="middle" font-size="${st.na ? 14 : 15}" font-weight="${st.na ? 600 : 800}" style="fill:var(--${st.na ? "mute" : "ink"})">${esc(value)}</text>`;
      }
      return `${g}</g>`;
    };
    const stations = S.map((st, i) => station(st, i, true)).join("") + C.map((st, i) => station(st, i, false)).join("");
    const dots = `<defs><pattern id="mapdots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="var(--rule)"/></pattern>`
      + `<radialGradient id="mapfade"><stop offset=".55" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>`
      + `<mask id="mapmask"><rect width="${W}" height="${H}" fill="url(#mapfade)"/></mask></defs><rect width="${W}" height="${H}" fill="url(#mapdots)" mask="url(#mapmask)"/>`;

    // Keep keyboard focus on the same station across redraws (values arrive every second).
    const root = this.svg.getRootNode();
    const focused = root.activeElement?.closest?.(".st")?.dataset.k;
    this.svg.innerHTML = `${dots}<g>${under}</g><g>${lines}</g><g class="trn"></g>${top}${stations}`;
    this.svg.querySelectorAll(".st").forEach((g) => {
      g.addEventListener("click", () => this.select(g.dataset.k));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.select(g.dataset.k); } });
    });
    if (focused) [...this.svg.querySelectorAll(".st")].find((g) => g.dataset.k === focused)?.focus({ preventScroll: true });
    this.svg.querySelectorAll(".ln").forEach((el) => { el.style.opacity = !this.sel || el.dataset.tags.split(" ").includes(this.sel) ? 1 : 0.12; });

    // Trains: count by power, deterministic phase so they do not jump on every update.
    const tg = this.svg.querySelector(".trn");
    this.trains = [];
    for (const s of segs) {
      const path = document.createElementNS(NS, "path");
      path.setAttribute("d", s.d);
      path.setAttribute("visibility", "hidden");
      tg.appendChild(path);
      const len = path.getTotalLength(), n = Math.max(1, Math.min(9, Math.round(s.w / 170))), th = Math.max(2.2, Math.min(5, s.lw - 3));
      const dim = this.sel && !s.tags.includes(this.sel);
      for (let i = 0; i < n; i++) {
        const r = document.createElementNS(NS, "rect");
        r.setAttribute("x", -7); r.setAttribute("y", -th / 2); r.setAttribute("width", 14); r.setAttribute("height", th); r.setAttribute("rx", th / 2); r.setAttribute("fill", "#fff");
        tg.appendChild(r);
        this.trains.push({ r, path, len, o: i / n, m: dim ? 0 : 0.9 });
      }
    }
    this._tick(performance.now());
  }

  _tick(now) {
    const speed = this.reduce || this.paused ? 0 : 62;
    const t0 = this.paused ? this._pausedAt ?? now : now;
    for (const t of this.trains) {
      const u = ((t.o + t0 / 1000 * speed / t.len) % 1 + 1) % 1, l = u * t.len;
      const a = t.path.getPointAtLength(l), b = t.path.getPointAtLength(Math.min(t.len, l + 1));
      const ang = Math.atan2(b.y - a.y, b.x - a.x) * 57.2958, fade = Math.min(1, u * 10, (1 - u) * 10);
      t.r.setAttribute("transform", `translate(${a.x.toFixed(1)},${a.y.toFixed(1)}) rotate(${ang.toFixed(1)})`);
      // Reduced motion or paused: no moving trains at all, the lines carry the information.
      t.r.style.opacity = speed ? fade * t.m : 0;
    }
  }

  setPaused(paused) {
    this.paused = paused;
    this._tick(performance.now());
  }

  _loop = (now) => {
    if (this.visible && !document.hidden && !this.reduce && !this.paused && now - this._last > 33) {
      this._tick(now);
      this._last = now;
    }
    this._raf = requestAnimationFrame(this._loop);
  };
}
