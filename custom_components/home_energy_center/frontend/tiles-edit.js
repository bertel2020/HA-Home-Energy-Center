// "Anpassen" for the tile start page (beta): order, size and visibility of the tiles, kept on this
// device only (localStorage), like the layout choice itself.
// The builders in tiles.js stay unaware of it: they hand over [id, html] pairs and this module
// rewrites the outer <article> (size, hidden, controls) on the way out.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon, ask } = await import(new URL(`./ui.js${q}`, import.meta.url));

const KEY = "home-energy-center-tiles"; // {order:{all:[ids]}, size:{id:"s"|"m"|"l"}, hidden:[ids], shown:[ids of OFF]}
// Tiles that start hidden: what they say stands on another tile or in its details already.
const OFF = (id) => /^src:(pv\d+|grid)$/.test(id) || ["use", "hp", "surplus", "next", "price", "tariff", "charged"].includes(id);
const isHidden = (c, id) => (OFF(id) ? !c.shown.includes(id) : c.hidden.includes(id));
// Sizes a tile may take, by id prefix. Lists and charts need room (M/L); a single figure reads
// fine small (S) and gains a wider chart or list at M. L spans two rows on wide screens only.
const SIZES = { flow: "ml", car: "ml", ahead: "ml", src: "sm", use: "sm", hp: "sm", apl: "sm", surplus: "sm", next: "sm", price: "sm", today: "sm", tariff: "sm", charged: "sm" };
const sizesOf = (id) => [...(SIZES[id.split(":")[0]] || "sm")];
// Below this width of the start page the grid has two columns and L looks the same as M
// (tiles.js: .hgrid, .ht.l). The choice is kept; the controls offer only what shows a difference.
const NARROW = 720;

const svg = (d) => `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const GRIP = svg('<circle cx="9" cy="6" r="1.3"/><circle cx="15" cy="6" r="1.3"/><circle cx="9" cy="12" r="1.3"/><circle cx="15" cy="12" r="1.3"/><circle cx="9" cy="18" r="1.3"/><circle cx="15" cy="18" r="1.3"/>');
const EYE = svg('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>');
const EYE_OFF = svg('<path d="M3 3l18 18M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A17 17 0 0 0 2 12s3.6 7 10 7c1.8 0 3.4-.5 4.8-1.3M9.9 9.9a3 3 0 0 0 4.2 4.2"/>');

const unesc = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (_, k) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" })[k]);

// base in its order, then every id of extra that base lacks, right after its nearest earlier
// neighbour in extra. Places new tiles at their default spot, and keeps ids of absent tiles
// (a car that is away) in the stored order instead of dropping them.
function merge(base, extra) {
  const out = [...base];
  extra.forEach((id, i) => {
    if (out.includes(id)) return;
    const prev = extra.slice(0, i).reverse().find((x) => out.includes(x));
    out.splice(prev ? out.indexOf(prev) + 1 : 0, 0, id);
  });
  return out;
}

export const EDIT_STYLE = `
.hmfoot{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:8px 12px;margin:26px 0 8px}
.hmfoot .btn{min-height:40px;gap:8px;border-radius:99px;padding:0 16px}
.hmfoot .btn:not(.primary){color:var(--mute)}.hmfoot .btn:not(.primary):hover{color:var(--ink)}
.hmfoot .btn:focus-visible,.hed button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hmfoot.on{position:sticky;z-index:4;bottom:calc(12px + env(safe-area-inset-bottom,0px));justify-content:flex-end;padding:10px 10px 10px 18px;border:1px solid var(--rule-strong);border-radius:18px;background:var(--surface);box-shadow:var(--lift)}
.hmfoot.on p{flex:1 1 220px;margin:0;font-size:13px;line-height:1.4;color:var(--mute)}.hmfoot.on p b{display:block;font-size:15px;color:var(--ink)}
/* On a phone the bar keeps to one row; the grip explains itself, the keys are in #hmhint. */
@container (max-width:519px){.hmfoot.on{padding:8px 8px 8px 16px}.hmfoot.on p{flex-basis:0}.hmfoot.on p span{display:none}}
.hmed .ht{box-shadow:none;border-style:dashed;border-color:var(--rule-strong)}
.hmed .ht>:not(.hed){user-select:none;-webkit-user-select:none}
.hed{position:relative;z-index:3;display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:-6px -6px 2px;padding:4px;border-radius:12px;background:var(--surface-alt)}
.hed button{display:grid;place-items:center;min-width:40px;height:40px;padding:0 8px;border:0;border-radius:9px;background:none;color:var(--mute);font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.hed button:hover{color:var(--ink);background:color-mix(in srgb,var(--ink) 7%,transparent)}
.hed .hmv{cursor:grab;touch-action:none;color:var(--ink)}
.hed .hsz{display:flex;gap:2px;margin-right:auto}
.hed .hsz button[aria-pressed=true]{background:var(--surface);color:var(--accent);box-shadow:0 1px 2px rgba(0,0,0,.12)}
.hed .hhd{margin-left:auto}.hed .hhd[aria-pressed=true]{color:var(--accent)}
.hed .hgone{flex:1 1 0;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:right;font-size:12px;font-weight:600;color:var(--mute)}
/* A narrow tile (S on a phone) puts the sizes on a row of their own under grip and eye. */
.hed{container:hed/inline-size}
@container hed (max-width:229px){.hed .hsz{order:3;flex:1 1 100%;margin:0}.hed .hsz button{flex:1}}
@container hed (max-width:299px){.hed .hgone{display:none}}
.ht.hid{background:var(--surface-alt)}.ht.hid>:not(.hed){opacity:.4}
.ht.drag{z-index:5;cursor:grabbing;border-style:solid;border-color:var(--accent);box-shadow:0 18px 40px -12px rgba(0,0,0,.35)}
.ht.drag .hmv{cursor:grabbing}
@media (prefers-reduced-motion:no-preference){.hmed .ht:not(.drag){transition:border-color .15s,background .15s}}
`;

export const tilesEdit = (Base) => class extends Base {
  _hmCfg() {
    if (this._hmC) return this._hmC;
    let c = null;
    try { c = JSON.parse(localStorage.getItem(KEY) || "null"); } catch { /* broken entry: start over */ }
    const ok = (x) => (Array.isArray(x) ? x.filter((v) => typeof v === "string") : []);
    c = c && typeof c === "object" ? c : {};
    return (this._hmC = { order: { all: ok(c.order?.all) }, size: c.size && typeof c.size === "object" ? c.size : {}, hidden: ok(c.hidden), shown: ok(c.shown) });
  }

  _hmStore() {
    const c = this._hmC;
    if (!Object.values(c.order).some((x) => x.length) && !Object.keys(c.size).length && !c.hidden.length && !c.shown.length) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, JSON.stringify(c));
  }

  // The tiles as HTML. list: [[id, html], …]; empty html means the tile has no data.
  _hmGrid(list) {
    const c = this._hmCfg(), ed = !!this._hmEdit;
    this._hmWire();
    this._hmNarrow = (this.shadowRoot.getElementById("hm")?.clientWidth || 0) < NARROW;
    const byId = new Map(list.filter(([, h]) => h));
    const order = merge(c.order.all.filter((id) => byId.has(id)), [...byId.keys()]);
    const shown = ed ? order : order.filter((id) => !isHidden(c, id));
    this._hmIds = { all: shown };
    const out = shown.length ? `<div class="hgrid" data-sec="all">${shown.map((id, i) => this._hmTile(id, byId.get(id), i, shown.length, ed, c)).join("")}</div>` : "";
    const foot = ed
      ? `<div class="hmfoot on"><p><b>${esc(t("home.ed.title"))}</b><span>${esc(t("home.ed.hint"))}</span></p><button type="button" class="btn" data-ed="reset">${esc(t("home.ed.reset"))}</button><button type="button" class="btn primary" data-ed="done">${esc(t("home.ed.done"))}</button></div>`
      : `<div class="hmfoot"><button type="button" class="btn" data-ed="on">${uiIcon("sliders", 18)}${esc(t("home.ed.title"))}</button></div>`;
    return `<div class="${ed ? "hmed" : ""}">${out}</div>${foot}`;
  }

  _hmTile(id, html, i, n, ed, c) {
    const sizes = sizesOf(id), def = (html.match(/^<article class="ht (s|m|l)/) || [])[1] || "s";
    const size = sizes.includes(c.size[id]) ? c.size[id] : def, hid = isHidden(c, id);
    // What the controls offer and mark: on a narrow page an L tile shows as M and is offered as M.
    const offer = this._hmNarrow ? sizes.filter((s) => s !== "l") : sizes, cur = this._hmNarrow && size === "l" ? "m" : size;
    let h = html.replace(/^<article class="ht (s|m|l)/, `<article data-tile="${esc(id)}" class="ht ${size}${hid && ed ? " hid" : ""}`);
    if (!ed) return h;
    const name = unesc((html.match(/<span class="htn">([^<]*)<\/span>/) || [])[1] || id);
    const ctl = `<div class="hed" role="group" aria-label="${esc(name)}">`
      + `<button type="button" class="hmv" data-ed="move" aria-label="${esc(t("home.ed.move", { name, i: i + 1, n }))}" aria-describedby="hmhint">${GRIP}</button>`
      + (offer.length > 1 ? `<div class="hsz" role="group" aria-label="${esc(t("home.ed.size"))}">${offer.map((s) => `<button type="button" data-ed="size" data-s="${s}" aria-pressed="${s === cur}" aria-label="${esc(`${t("home.ed.size")} ${t(`home.ed.${s}`)}`)}">${s.toUpperCase()}</button>`).join("")}</div>` : "")
      + (hid ? `<span class="hgone" aria-hidden="true">${esc(t("home.ed.hidden"))}</span>` : "")
      + `<button type="button" class="hhd" data-ed="hide" aria-pressed="${hid}" aria-label="${esc(t("home.ed.hide"))}" title="${esc(t(hid ? "home.ed.show" : "home.ed.hide"))}">${hid ? EYE_OFF : EYE}</button></div>`;
    // While arranging, the tile's own buttons (details, quick actions, rows) are out of reach.
    h = h.replace(/<(button|div)([^>]*?) class="(hto|hq|hseg|htr|hfr)"/g, '<$1$2 inert class="$3"');
    const at = h.indexOf(">");
    return h.slice(0, at + 1) + ctl + h.slice(at + 1);
  }

  _hmSay(text) {
    const el = this.shadowRoot.getElementById("hmlive");
    if (!el) return;
    el.textContent = "";
    setTimeout(() => { el.textContent = text; }, 30); // a fresh node change, so the same text is read again
  }

  _hmFocus(id, sel = ".hmv") {
    this.shadowRoot.querySelector(`#hm [data-tile="${CSS.escape(id)}"] ${sel}`)?.focus({ preventScroll: false });
  }

  _hmSecOf(id) { return Object.keys(this._hmIds || {}).find((k) => this._hmIds[k].includes(id)); }

  _hmPlace(id, i, n) { return t("home.ed.at", { name: this._hmName(id), i, n }); }

  _hmName(id) { return this.shadowRoot.querySelector(`#hm [data-tile="${CSS.escape(id)}"] .hed`)?.getAttribute("aria-label") || id; }

  // A new order for one section, stored with the ids of tiles that are away kept in place.
  _hmOrder(key, ids) {
    const c = this._hmCfg();
    c.order[key] = merge(ids, c.order[key]);
    this._hmStore();
  }

  _hmMove(id, to) {
    const key = this._hmSecOf(id);
    if (!key) return;
    const list = [...this._hmIds[key]], from = list.indexOf(id);
    to = Math.max(0, Math.min(list.length - 1, to));
    if (to === from) { this._hmSay(this._hmPlace(id, from + 1, list.length)); return; }
    list.splice(from, 1);
    list.splice(to, 0, id);
    this._hmOrder(key, list);
    this._renderHome();
    this._hmFocus(id);
    this._hmSay(this._hmPlace(id, to + 1, list.length));
  }

  _hmToggle(id, sel) {
    const c = this._hmCfg(), name = this._hmName(id), was = isHidden(c, id), k = OFF(id) ? "shown" : "hidden";
    c[k] = c[k].includes(id) ? c[k].filter((x) => x !== id) : [...c[k], id];
    this._hmStore();
    this._renderHome();
    this._hmFocus(id, sel);
    this._hmSay(t(was ? "home.ed.shown" : "home.ed.gone", { name }));
  }

  _hmEditMode(on) {
    this._hmEdit = !!on;
    this._hmDragEnd(true);
    this._renderHome();
    this.shadowRoot.querySelector(`#hm .hmfoot [data-ed=${on ? "done" : "on"}]`)?.focus({ preventScroll: true });
    this._hmSay(on ? `${t("home.ed.title")}. ${t("home.ed.hint")}` : t("home.ed.saved"));
  }

  // Leaving the start page (another tab, the tab layout, the panel closed) ends the mode quietly:
  // the next visit starts with the tiles as they are, not with the arranging bar.
  _hmQuit() {
    if (!this._hmEdit) return;
    this._hmEdit = false;
    this._hmDragEnd(true);
  }

  // Listeners on the start page box, once per build of the shadow root (the box is new each time).
  _hmWire() {
    const box = this.shadowRoot.getElementById("hm"), signal = this._ac?.signal;
    if (!box || box._edWired === signal) return;
    box._edWired = signal;
    if (!this.shadowRoot.getElementById("hmlive")) {
      box.insertAdjacentHTML("afterend", `<p class="sr" id="hmlive" aria-live="polite"></p><p class="sr" id="hmhint">${esc(t("home.ed.keys"))}</p>`);
    }
    // In the mode a click on a tile does nothing but arrange: capture it before the panel's handlers.
    box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-ed]");
      if (!this._hmEdit) { if (b?.dataset.ed === "on") this._hmEditMode(true); return; }
      if (!b && e.target.closest(".ht")) { e.stopPropagation(); e.preventDefault(); return; }
      if (!b) return;
      e.stopPropagation();
      const id = b.closest("[data-tile]")?.dataset.tile, ed = b.dataset.ed;
      if (ed === "done") this._hmEditMode(false);
      else if (ed === "reset") this._hmReset();
      else if (ed === "hide" && id) this._hmToggle(id, ".hhd");
      else if (ed === "size" && id) {
        const c = this._hmCfg();
        c.size[id] = b.dataset.s;
        this._hmStore();
        this._renderHome();
        this._hmFocus(id, `[data-s="${b.dataset.s}"]`);
        this._hmSay(t("home.ed.sized", { name: this._hmName(id), s: t(`home.ed.${b.dataset.s}`) }));
      }
    }, { capture: true, signal });
    box.addEventListener("keydown", (e) => {
      const h = this._hmEdit && e.target.closest?.(".hmv");
      if (!h || this._hmDrag) return;
      const id = h.closest("[data-tile]").dataset.tile, key = this._hmSecOf(id), i = this._hmIds[key]?.indexOf(id);
      const to = { ArrowLeft: i - 1, ArrowUp: i - 1, ArrowRight: i + 1, ArrowDown: i + 1, Home: 0, End: Infinity }[e.key];
      if (to != null) { e.preventDefault(); this._hmMove(id, to); }
      else if (e.key === " " || e.key === "Spacebar") { e.preventDefault(); this._hmToggle(id); }
    }, { signal });
    box.addEventListener("pointerdown", (e) => this._hmDown(e), { signal });
    // Crossing the narrow width while arranging changes which sizes are offered; any other width
    // change refits the grid.
    const ro = new ResizeObserver(() => {
      if (this._hmEdit && !box.hidden && box.clientWidth && (box.clientWidth < NARROW) !== this._hmNarrow) this._renderHome();
      // Another width can open or close holes in the grid (see _hmFill); a new height alone cannot.
      else if (box.clientWidth !== box._fillW) this._hmFill?.();
    });
    ro.observe(box);
    signal?.addEventListener("abort", () => ro.disconnect());
    // Esc leaves the mode; first come an open drawer, sheet, notices or dialog, which close themselves.
    this.shadowRoot.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !this._hmEdit) return;
      if (this._hmDrag) { e.stopPropagation(); this._hmDragEnd(true); return; }
      if (this._sheetK || this._dwKey?.() || this._nOpen || e.composedPath().some((n) => n.tagName === "DIALOG")) return;
      e.stopPropagation();
      this._hmEditMode(false);
    }, { capture: true, signal });
  }

  async _hmReset() {
    if (!await ask(this.shadowRoot, t("home.ed.resetQ"), t("home.ed.resetText"), { ok: t("home.ed.reset"), cancel: t("ap.dismiss") })) {
      this.shadowRoot.querySelector("#hm [data-ed=reset]")?.focus();
      return;
    }
    this._hmC = { order: { all: [] }, size: {}, hidden: [], shown: [] };
    this._hmStore();
    this._renderHome();
    this.shadowRoot.querySelector("#hm [data-ed=done]")?.focus();
    this._hmSay(t("home.ed.wasReset"));
  }

  // ---------- drag with mouse, pen or touch (pointer events on the grip) ----------
  // The tile moves in the DOM while dragged; renders are held meanwhile (see _renderHome) and the
  // order is read back from the DOM on release.

  _hmDown(e) {
    const h = this._hmEdit && e.button === 0 && e.target.closest(".hmv");
    if (!h) return;
    const el = h.closest(".ht"), r = el.getBoundingClientRect();
    const d = this._hmDrag = { h, el, id: el.dataset.tile, grid: el.parentElement, x0: e.clientX, y0: e.clientY, gx: e.clientX - r.left, gy: e.clientY - r.top, x: e.clientX, y: e.clientY, on: false, pid: e.pointerId, before: [...el.parentElement.children].map((x) => x.dataset.tile) };
    try { h.setPointerCapture(e.pointerId); } catch { /* pointer already gone */ }
    const move = (ev) => {
      if (ev.pointerId !== d.pid) return;
      d.x = ev.clientX; d.y = ev.clientY;
      if (!d.on && Math.hypot(d.x - d.x0, d.y - d.y0) < 5) return;
      ev.preventDefault();
      if (!d.on) { d.on = true; el.classList.add("drag"); d.tick = setInterval(() => this._hmAutoScroll(), 16); }
      this._hmDragAt();
    };
    const up = (ev) => { if (ev.pointerId === d.pid) this._hmDragEnd(ev.type === "pointercancel"); };
    // On the window, not the grip: moving the tile in the DOM drops the pointer capture.
    const opt = { capture: true, passive: false };
    d.off = () => { removeEventListener("pointermove", move, opt); removeEventListener("pointerup", up, opt); removeEventListener("pointercancel", up, opt); };
    addEventListener("pointermove", move, opt);
    addEventListener("pointerup", up, opt);
    addEventListener("pointercancel", up, opt);
  }

  // Follow the pointer: move the tile before or after the tile under it, then put it under the finger.
  _hmDragAt() {
    const d = this._hmDrag;
    if (!d?.on) return;
    const { el, grid } = d;
    const over = [...grid.children].find((x) => {
      if (x === el) return false;
      const r = x.getBoundingClientRect();
      return d.x >= r.left && d.x <= r.right && d.y >= r.top && d.y <= r.bottom;
    });
    // Only once per tile entered: after a swap of unequal sizes the pointer may still be over it.
    if (over && over !== d.last) {
      const kids = [...grid.children];
      if (kids.indexOf(el) < kids.indexOf(over)) over.after(el); else over.before(el);
    }
    d.last = over || null;
    el.style.transform = "";
    const r = el.getBoundingClientRect();
    el.style.transform = `translate(${d.x - d.gx - r.left}px,${d.y - d.gy - r.top}px)`;
  }

  // Near the top or bottom edge the page scrolls, so a tile can travel further than one screen.
  _hmAutoScroll() {
    const d = this._hmDrag;
    if (!d?.on) return;
    const edge = 64, v = d.y < edge ? -(edge - d.y) / 4 : d.y > innerHeight - edge ? (d.y - innerHeight + edge) / 4 : 0;
    if (!v) return;
    let n = this, sc = null;
    while ((n = n.parentNode || n.host) && n !== document) {
      if (n.nodeType === 1) { const s = getComputedStyle(n).overflowY; if ((s === "auto" || s === "scroll") && n.scrollHeight > n.clientHeight) { sc = n; break; } }
    }
    (sc || document.scrollingElement).scrollBy(0, v);
    this._hmDragAt();
  }

  _hmDragEnd(cancel) {
    const d = this._hmDrag;
    if (!d) return;
    this._hmDrag = null;
    clearInterval(d.tick);
    d.off();
    try { d.h.releasePointerCapture?.(d.pid); } catch { /* already released */ }
    d.el.classList.remove("drag");
    d.el.style.transform = "";
    const box = this.shadowRoot.getElementById("hm");
    if (!d.on) { if (this._hmLate) { this._hmLate = false; this._renderHome(); } return; }
    const ids = [...d.grid.children].map((x) => x.dataset.tile), key = d.grid.dataset.sec;
    const moved = !cancel && ids.join() !== d.before.join();
    if (moved) this._hmOrder(key, ids);
    // The DOM was moved by hand: let the next render sync every node again.
    box._html = "";
    this._hmLate = false;
    this._renderHome();
    this._hmFocus(d.id);
    const list = this._hmIds[key] || [];
    if (moved) this._hmSay(this._hmPlace(d.id, list.indexOf(d.id) + 1, list.length));
  }
};
