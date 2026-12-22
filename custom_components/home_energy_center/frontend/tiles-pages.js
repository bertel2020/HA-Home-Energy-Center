// Pages of the tile view (beta). "Start" is fixed; further pages are made by the user, each with a
// name, a symbol, an address of its own (/seite/<slug>) and the tiles picked for it. A tile may lie
// on several pages, with its own size on each. Pages and arrangement are kept per user in Home
// Assistant (frontend user data), so they are the same on every device.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon } = await import(new URL(`./ui.js${q}`, import.meta.url));
const { icon: tileIcon } = await import(new URL(`./tile-map.js${q}`, import.meta.url));

const DATA_KEY = "home_energy_center_tiles"; // {order:{all}, size, hidden, shown} of Start, pages:[{id, name, icon, tiles, size}]
// Before the pages the arrangement of the start page was kept on the device.
const OLD_KEY = "home-energy-center-tiles";
export const PAGE_SEG = "seite";
const RETRY_MS = 10000, NAME_MAX = 24;

const UI = new Set(["clock", "euro", "history", "tiles"]);
const SYMBOLS = ["tiles", "house", "car", "sun", "bat", "grid", "heatpump", "washer", "plug", "euro", "clock", "history"];
const symbol = (k) => (UI.has(k) ? uiIcon(k, 18) : tileIcon(SYMBOLS.includes(k) ? k : "house"));
export const PLUS = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';

// The list of "Kachel hinzufügen": tiles by id prefix, in groups.
const GROUPS = [["power", ["flow", "src", "use"]], ["devices", ["car", "charged", "apl", "hp", "surplus"]], ["outlook", ["ahead", "next", "price", "today", "tariff"]]];
const descKey = (id) => (id === "src:bal" || id === "src:bat" ? "store" : id === "src:grid" ? "grid" : id.startsWith("src:") ? "pv" : id.split(":")[0]);

const strings = (x) => (Array.isArray(x) ? [...new Set(x.filter((v) => typeof v === "string"))] : []);
const sizes = (x) => (x && typeof x === "object" && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).filter(([, v]) => ["s", "m", "l"].includes(v))) : {});
// Whatever is stored, in the shape the code relies on.
function clean(c) {
  c = c && typeof c === "object" ? c : {};
  const seen = new Set();
  return {
    order: { all: strings(c.order?.all) }, size: sizes(c.size), hidden: strings(c.hidden), shown: strings(c.shown),
    pages: (Array.isArray(c.pages) ? c.pages : []).filter((p) => p && typeof p.id === "string" && /^[a-z0-9-]+$/.test(p.id) && !seen.has(p.id) && seen.add(p.id))
      .map((p) => ({ id: p.id, name: String(p.name || p.id).slice(0, NAME_MAX), icon: SYMBOLS.includes(p.icon) ? p.icon : "tiles", tiles: strings(p.tiles), size: sizes(p.size) })),
  };
}

const slug = (s) => s.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

export const PAGES_STYLE = `
.pgs{display:none}
:host([layout=tiles]) .pgs:not([hidden]){display:flex;align-items:stretch;gap:22px;min-width:0;overflow-x:auto;scrollbar-width:none}.pgs::-webkit-scrollbar{display:none}
:host([layout=tiles]) header .pgs{height:100%;margin-left:auto}:host([layout=tiles]) header .pgs:not([hidden])+.hacts{margin-left:0}
:host([layout=tiles][compact]) .pgs{position:sticky;top:var(--hec-head);z-index:5;flex:none;box-sizing:border-box;height:46px;max-width:100vw;padding:0 16px;background:var(--surface);border-bottom:1px solid var(--rule)}
:host(.kiosk) .pgs{display:none!important}
.pgs .nl{flex:none}.pgs .nl svg{width:18px;height:18px}
.pgs .nl[aria-current=page]::after{content:"";position:absolute;left:0;right:0;bottom:0;height:2px;background:var(--accent);border-radius:2px 2px 0 0}
.pgs :is(a,button):focus-visible{outline:2px solid var(--accent);outline-offset:-3px;border-radius:6px}
.pgs button{flex:none;align-self:center;display:inline-flex;align-items:center;justify-content:center;gap:6px;min-width:40px;height:40px;padding:0;border:0;border-radius:99px;background:none;color:var(--ink);font:inherit;font-size:14px;font-weight:500;cursor:pointer}
.pgs button:hover{color:var(--accent)}
.pgs .pgset{margin-left:-18px}
.pgs .pgnew{height:36px;padding:0 14px;border:1px dashed var(--rule-strong)}
:host([compact]) .pgs .pgnew{min-width:38px;padding:0}:host([compact]) .pgs .pgnew span{display:none}
.hmempty{display:grid;justify-items:center;gap:12px;max-width:420px;margin:12vh auto 40px;text-align:center}
.hmempty h2{margin:0;font-size:22px;font-weight:600}.hmempty p{margin:0;color:var(--mute)}
.hmempty .btn{min-height:44px;margin-top:6px;border-radius:99px;padding:0 18px}
dialog.pgd{box-sizing:border-box;width:min(440px,calc(100vw - 24px));max-width:none;max-height:calc(100dvh - 32px);padding:0;overflow:hidden;border:1px solid var(--rule);border-radius:22px;background:var(--surface);color:var(--ink);box-shadow:0 30px 80px -30px rgba(0,0,0,.5)}
dialog.pgd[open]{display:flex;flex-direction:column}dialog.pgd::backdrop{background:rgba(6,12,18,.36)}
dialog.pgd.side{height:100dvh;max-height:none;margin:0 0 0 auto;border-width:0 0 0 1px;border-radius:0}
.pgh{display:flex;align-items:center;gap:12px;padding:16px 16px 12px 22px}.pgh h2{flex:1;margin:0;font-size:19px;font-weight:600;letter-spacing:-.01em}
.pgb{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;padding:2px 22px 18px}.pgb>p{margin:0 0 14px;color:var(--mute)}
.pgb h3{margin:18px 0 2px;font-size:13px;font-weight:600;color:var(--mute)}.pgb h3:first-child{margin-top:2px}
.pgf{display:flex;justify-content:flex-end;gap:10px;padding:12px 22px calc(16px + env(safe-area-inset-bottom,0px));border-top:1px solid var(--rule)}
.pgd .btn{min-height:42px;border-radius:99px;padding:0 16px}.pgd .btn.del{color:var(--danger)}
.pgd :is(button,input):focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.pgb label,.pgb .lab{display:block;margin:16px 0 8px;font-weight:600}.pgb label{margin-top:4px}
.pgb input{box-sizing:border-box;width:100%;min-height:46px;padding:0 14px;border:1px solid var(--rule-strong);border-radius:12px;background:var(--page);color:var(--ink);font:inherit;font-size:16px}
.pgb .syms{display:flex;flex-wrap:wrap;gap:8px}.pgb .syms button{display:grid;place-items:center;width:46px;height:46px;padding:0;border:1px solid var(--rule);border-radius:12px;background:none;color:var(--mute);cursor:pointer}
.pgb .syms svg{width:21px;height:21px}.pgb .syms button[aria-pressed=true]{border-color:var(--accent);background:var(--accent-soft);color:var(--accent)}
.pgb .pos{display:flex;flex-wrap:wrap;align-items:center;gap:10px}.pgb .hint{margin:16px 0;font-size:13px;overflow-wrap:anywhere}
.pga{display:flex;align-items:center;gap:12px;box-sizing:border-box;width:100%;min-height:60px;padding:8px 2px;border:0;border-bottom:1px solid var(--rule);background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.pga .hti{width:36px;height:36px}.pga>span:nth-child(2){flex:1;min-width:0}.pga b{display:block;font-size:15px;font-weight:600}.pga small{display:block;font-size:13px;color:var(--mute)}
.pga i{flex:none;display:grid;place-items:center;box-sizing:border-box;width:34px;height:34px;border:1px solid var(--rule-strong);border-radius:50%}
.pga:hover i{border-color:var(--accent);color:var(--accent)}.pga[aria-pressed=true] i{border-color:var(--accent);background:var(--accent);color:var(--accent-ink)}
.toast .tact{flex:none;min-height:34px;margin:-6px -8px -6px 6px;padding:0 12px;border:1px solid currentColor;border-radius:99px;background:none;color:inherit;font:inherit;font-size:13px;font-weight:600;cursor:pointer}
@media (max-width:640px){dialog.pgd,dialog.pgd.side{width:100%;height:fit-content;max-height:88dvh;margin:auto 0 0;border:0;border-radius:22px 22px 0 0}.pgf .btn{flex:1}}
`;

export const tilesPages = (Base) => class extends Base {
  // ---------- stored per user ----------

  // The arrangement; _hmC stays unset until Home Assistant has answered, because showing the
  // defaults meanwhile would make the tiles jump. fresh: ask again, another device may have changed it.
  _pgLoad(fresh = false) {
    if (this._pgBusy) return this._pgBusy;
    if (!this._hass || (!fresh && ((this._hmC && !this._pgFail) || Date.now() - (this._pgAt || 0) < RETRY_MS))) return Promise.resolve();
    this._pgAt = Date.now();
    const at = this._pgSaves || 0;
    return (this._pgBusy = this._hass.callWS({ type: "frontend/get_user_data", key: DATA_KEY }).then((r) => {
      this._pgFail = false;
      if (at !== (this._pgSaves || 0)) return; // changed here while asking: that is newer
      const c = r?.value;
      let old = null;
      if (!c) { try { old = JSON.parse(localStorage.getItem(OLD_KEY) || "null"); } catch { /* broken entry */ } }
      this._hmC = clean(c || old);
      if (old) this._hmStore();
      else if (c) localStorage.removeItem(OLD_KEY);
    }).catch((err) => {
      // The defaults, but nothing to arrange: saving now would overwrite what is stored.
      console.debug("Home Energy Center: tile pages unavailable", err);
      this._pgFail = true;
      this._hmC ??= clean(null);
    }).finally(() => { this._pgBusy = null; this._update(); }));
  }

  _hmStore() {
    this._pgSaves = (this._pgSaves || 0) + 1;
    return this._hass.callWS({ type: "frontend/set_user_data", key: DATA_KEY, value: JSON.parse(JSON.stringify(this._hmC)) })
      .then(() => localStorage.removeItem(OLD_KEY))
      .catch((err) => this._toast(t("pg.saveFail", { e: err?.message || err }), true));
  }

  // ---------- which page ----------

  // The own page shown, or null for Start (also for an address whose page is gone).
  _pg() { return this._hmC?.pages.find((p) => p.id === this._pgId) || null; }

  // The address of a page within the panel.
  _pgSeg(p = this._pg()) { return p ? `${PAGE_SEG}/${p.id}` : ""; }

  // Follows an address of the start page; those of details and settings leave the page as it was.
  _pgAddr(seg) {
    if (seg === "") this._pgId = "";
    else if (seg.startsWith(`${PAGE_SEG}/`)) this._pgId = seg.slice(PAGE_SEG.length + 1);
  }

  _pgGo(p) {
    this._go("", this._pgSeg(p || null));
    this._hmScroller().scrollTop = 0;
  }

  // ---------- the bar ----------

  // In the header where there is room, in a row of its own below it otherwise.
  _pgPlace() {
    const nav = this.shadowRoot.getElementById("pgs"), head = this.shadowRoot.querySelector("header");
    if (!nav) return;
    if (this.hasAttribute("compact")) { if (nav.parentElement === head) head.after(nav); } else if (nav.parentElement !== head) head.querySelector(".hacts").before(nav);
  }

  _pgBar() {
    const nav = this.shadowRoot.getElementById("pgs");
    if (!nav) return;
    if (this._tiles()) this._pgLoad();
    const pages = this._hmC?.pages || [], ed = !!this._hmEdit, on = this._tiles() && (pages.length > 0 || ed);
    nav.hidden = !on;
    if (!on) return;
    const prefix = this._route?.prefix || location.pathname.split("/").slice(0, 2).join("/");
    const here = this._tab === "einstellungen" ? null : this._pg()?.id || "";
    const link = (id, name, ic, seg) => `<a class="nl" href="${esc(prefix)}${seg ? `/${seg}` : ""}" data-pg="${id}"${id === here ? ' aria-current="page"' : ""}>${symbol(ic)}<span>${esc(name)}</span></a>`
      + (ed && id === here ? `<button type="button" class="pgset" data-pe="set" aria-label="${esc(t("pg.editOf", { name }))}" title="${esc(t("pg.edit"))}">${uiIcon("pen", 17)}</button>` : "");
    const drawn = this._put(nav, link("", t("pg.start"), "house", "") + pages.map((p) => link(p.id, p.name, p.icon, this._pgSeg(p))).join("")
      + (ed ? `<button type="button" class="pgnew" data-pe="new" aria-label="${esc(t("pg.new"))}" title="${esc(t("pg.new"))}">${PLUS}<span>${esc(t("pg.new"))}</span></button>` : ""));
    if (!drawn) return;
    const cur = nav.querySelector("[aria-current]"), r = cur?.getBoundingClientRect(), b = nav.getBoundingClientRect();
    if (r && b.width && (r.left < b.left || r.right + (ed ? 44 : 0) > b.right)) nav.scrollLeft += r.left - b.left - 16;
  }

  _pgWire(signal) {
    this._pgPlace();
    this.shadowRoot.getElementById("pgs").addEventListener("click", (e) => {
      const a = e.target.closest("[data-pg]"), b = e.target.closest("[data-pe]");
      if (b) { this._pgForm(b.dataset.pe === "new" ? null : this._pg() || { id: "" }); return; }
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
      e.preventDefault();
      this._pgGo(this._hmC.pages.find((p) => p.id === a.dataset.pg));
    }, { signal });
    // Back in the foreground: another device may have changed the pages.
    this._global(document, "visibilitychange", () => { if (!document.hidden && this._hmC && !this._hmEdit && this._tiles()) this._pgLoad(true); });
  }

  // ---------- dialogs ----------

  // A modal <dialog>: focus trap, Esc and focus return come built in; a click beside it closes it.
  _pgDialog(html, label, cls = "", after = null) {
    const d = document.createElement("dialog");
    d.className = `pgd ${cls}`;
    d.setAttribute("aria-label", label);
    d.innerHTML = html;
    this.shadowRoot.appendChild(d);
    // Gone at once, not with the close event, which the browser may deliver much later.
    d.done = () => { if (!d.isConnected) return; if (d.open) d.close(); d.remove(); after?.(); };
    d.addEventListener("cancel", (e) => { e.preventDefault(); d.done(); });
    d.addEventListener("close", d.done);
    d.addEventListener("click", (e) => { if (e.target === d || e.target.closest("[data-pe=close]")) d.done(); });
    d.showModal();
    return d;
  }

  // Every tile there is data for, in groups; the list stays open to pick several.
  _pgAdd() {
    const all = this._hmAll || new Map(), has = (id) => this._hmList().includes(id);
    const row = (id) => {
      const h = all.get(id), ic = (h.match(/<span class="hti">(<svg.*?<\/svg>)/s) || [])[1] || "", c = (h.match(/style="--c:([^"]*)"/) || [])[1] || "var(--accent)";
      return `<button type="button" class="pga" data-id="${esc(id)}" aria-pressed="${has(id)}" style="--c:${c}"><span class="hti">${ic}</span><span><b>${(h.match(/<span class="htn">([^<]*)</) || [])[1] || esc(id)}</b><small>${esc(t(`pg.d.${descKey(id)}`))}</small></span><i>${has(id) ? uiIcon("check", 18) : PLUS}</i></button>`;
    };
    const groups = GROUPS.map(([g, kinds]) => {
      const ids = kinds.flatMap((k) => [...all.keys()].filter((id) => id.split(":")[0] === k));
      return ids.length ? `<h3>${esc(t(`pg.g.${g}`))}</h3>${ids.map(row).join("")}` : "";
    }).join("");
    const d = this._pgDialog(`<div class="pgh"><h2>${esc(t("pg.add"))}</h2><button type="button" class="btn" data-pe="close">${esc(t("home.ed.done"))}</button></div><div class="pgb">${groups}</div>`, t("pg.add"), "side", () => {
      // The button that opened it may be gone (the empty page has tiles now).
      if (!this.shadowRoot.activeElement) this.shadowRoot.querySelector("#hm [data-ed=add]")?.focus({ preventScroll: true });
    });
    d.addEventListener("click", (e) => {
      const b = e.target.closest(".pga");
      if (!b) return;
      const id = b.dataset.id, on = !has(id);
      this._hmPut(id, on);
      b.setAttribute("aria-pressed", on);
      b.querySelector("i").innerHTML = on ? uiIcon("check", 18) : PLUS;
    });
  }

  // p: null for a new page, {id: ""} for Start, else the page to change.
  _pgForm(p) {
    if (p && !p.id) {
      const s = this._pgDialog(`<div class="pgh"><h2>${esc(t("pg.start"))}</h2></div><div class="pgb"><p>${esc(t("pg.startText"))}</p><button type="button" class="btn" data-pe="reset">${esc(t("home.ed.reset"))}</button></div><div class="pgf"><button type="button" class="btn primary" data-pe="close">${esc(t("home.ed.done"))}</button></div>`, t("pg.start"));
      s.querySelector("[data-pe=reset]").addEventListener("click", () => { s.done(); this._hmReset(); });
      return;
    }
    const pages = this._hmC.pages, title = t(p ? "pg.edit" : "pg.new"), n = pages.length;
    let ic = p?.icon || "tiles", at = p ? pages.indexOf(p) : n;
    const d = this._pgDialog(`<form method="dialog" style="display:contents"><div class="pgh"><h2>${esc(title)}</h2></div><div class="pgb"><label for="pgname">${esc(t("pg.name"))}</label><input id="pgname" type="text" maxlength="${NAME_MAX}" autocomplete="off" autofocus value="${esc(p?.name || "")}" placeholder="${esc(t("pg.namePh"))}">`
      + `<span class="lab" id="pgsym">${esc(t("pg.symbol"))}</span><div class="syms" role="group" aria-labelledby="pgsym">${SYMBOLS.map((k) => `<button type="button" data-k="${k}" aria-label="${esc(t(`pg.s.${k}`))}" title="${esc(t(`pg.s.${k}`))}" aria-pressed="${k === ic}">${symbol(k)}</button>`).join("")}</div>`
      + (p ? (n > 1 ? `<span class="lab">${esc(t("pg.pos"))}</span><div class="pos"><button type="button" class="btn" data-d="-1">${esc(t("pg.left"))}</button><button type="button" class="btn" data-d="1">${esc(t("pg.right"))}</button><span class="at" aria-live="polite"></span></div>` : "")
        + `<p class="hint">${esc(t("pg.addr", { a: `${this._route?.prefix || ""}/${this._pgSeg(p)}` }))}</p><button type="button" class="btn del" data-pe="del">${esc(t("pg.del"))}</button>` : `<p class="hint">${esc(t("pg.everywhere"))}</p>`)
      + `</div><div class="pgf"><button type="button" class="btn" data-pe="close">${esc(t("cancel"))}</button><button type="submit" class="btn primary">${esc(t(p ? "pg.save" : "pg.create"))}</button></div></form>`, title);
    const pos = () => {
      if (!d.querySelector(".at")) return;
      d.querySelector(".at").textContent = t("pg.posAt", { i: at + 1, n });
      d.querySelector("[data-d='-1']").disabled = at === 0;
      d.querySelector("[data-d='1']").disabled = at === n - 1;
    };
    pos();
    d.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b?.dataset.k) { ic = b.dataset.k; d.querySelectorAll(".syms button").forEach((x) => x.setAttribute("aria-pressed", x === b)); }
      else if (b?.dataset.d) { at += Number(b.dataset.d); pos(); }
      else if (b?.dataset.pe === "del") { d.done(); this._pgDelete(p); }
    });
    d.querySelector("form").addEventListener("submit", (e) => {
      e.preventDefault();
      const name = d.querySelector("input").value.trim() || t("pg.new"), list = this._hmC.pages;
      let page = p;
      if (p) {
        // The address stays when the name changes: a wall tablet keeps finding its page.
        Object.assign(p, { name, icon: ic });
        list.splice(list.indexOf(p), 1);
        list.splice(at, 0, p);
      } else {
        const base = slug(name) || PAGE_SEG;
        let id = base;
        for (let i = 2; list.some((x) => x.id === id); i++) id = `${base}-${i}`;
        page = { id, name, icon: ic, tiles: [], size: {} };
        list.push(page);
      }
      this._hmStore();
      d.done();
      if (p) this._update(); else this._pgGo(page);
      requestAnimationFrame(() => this.shadowRoot.querySelector(p ? "#pgs .pgset" : "#hm .hmempty .btn")?.focus({ preventScroll: true }));
    });
  }

  // Gone at once, back with one click: a question would only get in the way.
  _pgDelete(p) {
    const at = this._hmC.pages.indexOf(p);
    if (at < 0) return;
    this._hmC.pages.splice(at, 1);
    this._hmStore();
    this._pgGo(null);
    this._toast(t("pg.deleted", { name: p.name }), false, { label: t("pg.undo"), run: () => {
      const list = this._hmC.pages;
      if (list.some((x) => x.id === p.id)) return;
      list.splice(Math.min(at, list.length), 0, p);
      this._hmStore();
      this._pgGo(p);
    } });
  }
};
