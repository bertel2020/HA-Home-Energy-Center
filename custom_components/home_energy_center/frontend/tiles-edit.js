// "Anpassen" for the pages of the tile view (beta): choice, order and size of the tiles. Which page
// shows and where it is all kept: tiles-pages.js.
// The builders in tiles.js stay unaware of it: they hand over [id, html] pairs and this module
// rewrites the outer <article> (size, controls) on the way out.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon, ask } = await import(new URL(`./ui.js${q}`, import.meta.url));
const { tilesPages, PAGES_STYLE, PLUS } = await import(new URL(`./tiles-pages.js${q}`, import.meta.url));

// Tiles that are not on Start at first: what they say stands on another tile or in its details already.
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
const REMOVE = svg('<path d="M6 6l12 12M18 6 6 18"/>');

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
/* On a phone the bar holds just the two buttons; the grip explains itself, the keys are in #hmhint. */
@container (max-width:519px){.hmfoot.on{flex-wrap:nowrap;padding:8px}.hmfoot.on p{display:none}.hmfoot.on .btn{flex:1 1 auto;padding:0 12px}}
.hmed .ht{box-shadow:none;border-style:dashed;border-color:var(--rule-strong)}
.hmed .ht>:not(.hed){user-select:none;-webkit-user-select:none}
.hed{position:relative;z-index:3;display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:-6px -6px 2px;padding:4px;border-radius:12px;background:var(--surface-alt)}
.hed button{display:grid;place-items:center;min-width:40px;height:40px;padding:0 8px;border:0;border-radius:9px;background:none;color:var(--mute);font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.hed button:hover{color:var(--ink);background:color-mix(in srgb,var(--ink) 7%,transparent)}
.hed .hmv{cursor:grab;touch-action:none;color:var(--ink)}
.hed .hsz{display:flex;gap:2px;margin-right:auto}
.hed .hsz button[aria-pressed=true]{background:var(--surface);color:var(--accent);box-shadow:0 1px 2px rgba(0,0,0,.12)}
.hed .hhd{margin-left:auto}
/* A narrow tile (S on a phone) puts the sizes on a row of their own under grip and remove. */
.hed{container:hed/inline-size}
@container hed (max-width:229px){.hed .hsz{order:3;flex:1 1 100%;margin:0}.hed .hsz button{flex:1}}
.ht.drag{z-index:5;cursor:grabbing;border-style:solid;border-color:var(--accent);box-shadow:0 18px 40px -12px rgba(0,0,0,.35)}
.ht.drag .hmv{cursor:grabbing}
@media (prefers-reduced-motion:no-preference){.hmed .ht:not(.drag){transition:border-color .15s,background .15s}}
${PAGES_STYLE}`;

export const tilesEdit = (Base) => class extends tilesPages(Base) {
  // What holds the sizes: the own page shown, else Start.
  _hmCfg() { return this._pg() || this._hmC; }

  // The tiles of the page shown, in order, as far as there is data for them.
  _hmList() {
    const all = [...(this._hmAll?.keys() || [])], c = this._hmC, p = this._pg();
    if (p) return p.tiles.filter((id) => all.includes(id));
    return merge(c.order.all.filter((id) => all.includes(id)), all).filter((id) => !isHidden(c, id));
  }

  // Puts a tile on the page shown (at the end, or at a place) or takes it off.
  _hmPut(id, on, at = Infinity) {
    const c = this._hmC, p = this._pg(), list = this._hmList().filter((x) => x !== id);
    if (!p) {
      const k = OFF(id) ? "shown" : "hidden", listed = OFF(id) === on;
      c[k] = [...c[k].filter((x) => x !== id), ...(listed ? [id] : [])];
    } else if (!on) p.tiles = p.tiles.filter((x) => x !== id);
    if (on) {
      list.splice(Math.min(at, list.length), 0, id);
      this._hmOrder("all", list);
    } else this._hmStore();
    this._renderHome();
  }

  // The tiles as HTML. list: [[id, html], …]; empty html means the tile has no data.
  _hmGrid(list) {
    const c = this._hmCfg(), ed = !!this._hmEdit, p = this._pg();
    this._hmWire();
    this._hmNarrow = (this.shadowRoot.getElementById("hm")?.clientWidth || 0) < NARROW;
    const byId = this._hmAll = new Map(list.filter(([, h]) => h));
    const shown = this._hmList();
    this._hmIds = { all: shown };
    const add = `<button type="button" class="btn${shown.length ? "" : " primary"}" data-ed="add">${PLUS}${esc(t("pg.add"))}</button>`;
    const out = shown.length ? `<div class="hgrid" data-sec="all">${shown.map((id, i) => this._hmTile(id, byId.get(id), i, shown.length, ed, c)).join("")}</div>`
      : `<div class="hmempty"><h2>${esc(p?.tiles.length ? p.name : t("pg.empty", { name: p?.name || t("pg.start") }))}</h2><p>${esc(t(p?.tiles.length ? "pg.emptyData" : "pg.emptyText"))}</p>${this._pgFail ? "" : add}</div>`;
    const foot = ed
      ? `<div class="hmfoot on"><p><b>${esc(t("home.ed.title"))}</b><span>${esc(t("home.ed.hint"))}</span></p>${shown.length ? add : ""}<button type="button" class="btn primary" data-ed="done">${esc(t("home.ed.done"))}</button></div>`
      : this._pgFail ? "" : `<div class="hmfoot"><button type="button" class="btn" data-ed="on">${uiIcon("sliders", 18)}${esc(t("home.ed.title"))}</button></div>`;
    return `<div class="${ed ? "hmed" : ""}">${out}</div>${foot}`;
  }

  _hmTile(id, html, i, n, ed, c) {
    const sizes = sizesOf(id), def = (html.match(/^<article class="ht (s|m|l)/) || [])[1] || "s";
    const size = sizes.includes(c.size[id]) ? c.size[id] : def;
    // What the controls offer and mark: on a narrow page an L tile shows as M and is offered as M.
    const offer = this._hmNarrow ? sizes.filter((s) => s !== "l") : sizes, cur = this._hmNarrow && size === "l" ? "m" : size;
    let h = html.replace(/^<article class="ht (s|m|l)/, `<article data-tile="${esc(id)}" class="ht ${size}`);
    if (!ed) return h;
    const name = unesc((html.match(/<span class="htn">([^<]*)<\/span>/) || [])[1] || id);
    const ctl = `<div class="hed" role="group" aria-label="${esc(name)}">`
      + `<button type="button" class="hmv" data-ed="move" aria-label="${esc(t("home.ed.move", { name, i: i + 1, n }))}" aria-describedby="hmhint">${GRIP}</button>`
      + (offer.length > 1 ? `<div class="hsz" role="group" aria-label="${esc(t("home.ed.size"))}">${offer.map((s) => `<button type="button" data-ed="size" data-s="${s}" aria-pressed="${s === cur}" aria-label="${esc(`${t("home.ed.size")} ${t(`home.ed.${s}`)}`)}">${s.toUpperCase()}</button>`).join("")}</div>` : "")
      + `<button type="button" class="hhd" data-ed="rm" aria-label="${esc(t("pg.rmOf", { name }))}" title="${esc(t("pg.rm"))}">${REMOVE}</button></div>`;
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
    const p = this._pg();
    if (p) p.tiles = merge(ids, p.tiles);
    else this._hmC.order[key] = merge(ids, this._hmC.order[key]);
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

  // Takes a tile off the page; the message brings it back to where it was.
  _hmRemove(id) {
    const name = this._hmName(id), at = this._hmList().indexOf(id), page = this._pg()?.id || "";
    this._hmPut(id, false);
    const list = this._hmList(), next = list[Math.min(at, list.length - 1)];
    if (next) this._hmFocus(next, ".hhd"); else this.shadowRoot.querySelector("#hm [data-ed=add]")?.focus();
    this._toast(t("pg.removed", { name }), false, { label: t("pg.undo"), run: () => {
      // On the page it was taken from, which need not be the one shown now.
      const now = this._pgId;
      this._pgId = page;
      if ((this._pg()?.id || "") === page) this._hmPut(id, true, at);
      this._pgId = now;
      this._renderHome();
    } });
  }

  async _hmEditMode(on) {
    if (on) {
      // Another device may have arranged since: start from what is stored now.
      await this._pgLoad(true);
      if (this._pgFail) { this._toast(t("pg.noLoad"), true); return; }
      if (!this._tiles() || this._tab !== "") return;
    }
    this._hmEdit = !!on;
    this._hmDragEnd(true);
    this._renderHome();
    this._pgBar();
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
      if (!this._hmEdit) {
        if (b) this._hmEditMode(true).then(() => { if (this._hmEdit && b.dataset.ed === "add") this._pgAdd(); });
        return;
      }
      if (!b && e.target.closest(".ht")) { e.stopPropagation(); e.preventDefault(); return; }
      if (!b) return;
      e.stopPropagation();
      const id = b.closest("[data-tile]")?.dataset.tile, ed = b.dataset.ed;
      if (ed === "done") this._hmEditMode(false);
      else if (ed === "add") this._pgAdd();
      else if (ed === "rm" && id) this._hmRemove(id);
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
      else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this._hmRemove(id); }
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
      this.shadowRoot.querySelector("#pgs .pgset")?.focus();
      return;
    }
    Object.assign(this._hmC, { order: { all: [] }, size: {}, hidden: [], shown: [] }); // the own pages stay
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
    this._hmScroller().scrollBy(0, v);
    this._hmDragAt();
  }

  // What scrolls the panel: an element around it, or the page itself.
  _hmScroller() {
    let n = this;
    while ((n = n.parentNode || n.host) && n !== document) {
      if (n.nodeType === 1) { const s = getComputedStyle(n).overflowY; if ((s === "auto" || s === "scroll") && n.scrollHeight > n.clientHeight) return n; }
    }
    return document.scrollingElement;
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
