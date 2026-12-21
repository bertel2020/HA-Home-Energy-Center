// The detail frame of the tile view (beta): a side panel on wide screens, a sheet from below on
// narrow ones. It holds no content of its own: the sections of the tabs (#pl, #au, #bi) move into it
// while it is open and back when it closes, so their render functions and handlers stay as they are.
// Every detail has its own address (PATH), so a reload, Back and Forward come back to it; Back in the
// browser closes it.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon } = await import(new URL(`./ui.js${q}`, import.meta.url));
const { PAGE_SEG } = await import(new URL(`./tiles-pages.js${q}`, import.meta.url));

// What a tile opens: the tab, the sections shown of it, and where it is set up.
const DETAILS = {
  car: { tab: "auto", title: () => t("tab.car"), set: "car" },
  plan: { tab: "planen", only: ["phead", "tips", "next", "ahead"], title: () => t("ahead.title"), set: "sun" },
  apl: { tab: "planen", only: ["apl"], title: () => t("ap.title"), set: "appliances" },
  bat: { tab: "planen", only: ["bat"], title: () => t("n.bat"), set: "sun" },
  bal: { tab: "planen", only: ["bal"], title: (P) => (P._data?.sources?.balcony?.named ? P._data.sources.balcony.name : t("n.bal")), set: "balcony" },
  bilanz: { tab: "bilanz", bview: "balance", title: () => t("tab.balance"), set: "grid" },
  tariff: { tab: "bilanz", bview: "tariff", title: () => t("tar.title"), set: "tariff" },
};
// A tab's address without a tile chosen (a bookmark, a reload): its first detail.
const FIRST = { planen: "plan", auto: "car", bilanz: "bilanz" };
// The address of each detail. /planen, /auto and /bilanz are the tabs' own; the others exist for the
// tile view only, the tab view shows their tab instead.
const PATH = { car: "auto", plan: "planen", apl: "geraete", bat: "akku", bal: "solarbank", bilanz: "bilanz", tariff: "tarif" };
const BY_PATH = Object.fromEntries(Object.entries(PATH).map(([k, p]) => [p, k]));
const SECTION = { pl: "planen", au: "auto", bi: "bilanz" };
const PLAN_KEYS = ["plan", "apl", "bat", "bal"];

// Only the sections of the chosen detail show; the render functions keep switching the rest as before.
export const DRAWER_STYLE = `
#dw[hidden]{display:none}
.dwscrim{position:fixed;inset:0;z-index:6;background:rgba(6,12,18,.34);animation:fade .2s}
.dw{position:fixed;z-index:7;top:calc(var(--hec-head) + 10px);right:10px;bottom:10px;width:min(780px,calc(100vw - 20px));display:flex;flex-direction:column;overflow:hidden;background:var(--page);border:1px solid var(--rule);border-radius:22px;box-shadow:0 30px 80px -30px rgba(0,0,0,.5);animation:slide .26s cubic-bezier(.2,.8,.2,1)}
.dwh{display:flex;align-items:center;gap:10px;padding:14px 12px 10px 20px;background:var(--surface);border-bottom:1px solid var(--rule)}
.dwh h2{flex:1;min-width:0;margin:0;font-size:19px;font-weight:600;letter-spacing:-.01em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dwh .dwset{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 10px;border-radius:99px;color:var(--mute);font-size:13px;text-decoration:none}
.dwh .dwset:hover{background:var(--surface-alt);color:var(--ink)}.dwh .dwset:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.dwsub{display:flex;gap:6px;padding:10px 16px;overflow-x:auto;background:var(--surface);border-bottom:1px solid var(--rule);scrollbar-width:none}.dwsub::-webkit-scrollbar{display:none}
.dwsub button{flex:none;min-height:34px;padding:0 14px;border:1px solid var(--rule);border-radius:99px;background:var(--surface);color:var(--mute);font:inherit;font-size:14px;cursor:pointer}
.dwsub button:hover{border-color:var(--rule-strong);color:var(--ink)}.dwsub button[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:var(--surface)}
.dwsub button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.dwb{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;padding:16px}
/* Jump targets keep clear of the panel head (panel style); in the frame it does not cover them. */
.dw :is(#tips,#apl,#bat,#bal,#evlog,#bi){scroll-margin-top:12px}
/* One part at a time: the home battery and the balcony storage no longer share a row. */
.dw .pgrid{grid-template-columns:minmax(0,1fr)!important}
.dw #next{margin-bottom:16px}
.dw[data-dk=plan] :is(#apl,#bat,#bal),.dw[data-dk=apl] :is(#phead,#tips,#next,#ahead,#bat,#bal),
.dw[data-dk=bat] :is(#phead,#tips,#next,#ahead,#apl,#bal),.dw[data-dk=bal] :is(#phead,#tips,#next,#ahead,#apl,#bat){display:none!important}
@media (max-width:759px){
  .dw{top:auto;left:0;right:0;bottom:0;width:auto;height:calc(100dvh - var(--hec-head) - 6px);border-radius:22px 22px 0 0;border-bottom:0;animation-name:rise;padding-bottom:var(--hec-bottom,env(safe-area-inset-bottom,0px))}
  .dwh{flex-wrap:wrap;padding:6px 8px 8px 16px;touch-action:none}
  .dwh::before{content:"";flex:0 0 100%;height:4px;margin:2px 0 4px;background:linear-gradient(var(--rule-strong),var(--rule-strong)) center/36px 4px no-repeat;border-radius:2px}
  .dwh .dwset span{display:none}
  .dwb{padding:12px}
}
@media (prefers-reduced-motion:reduce){.dw,.dwscrim{animation:none}}
`;

export const DRAWER_HTML = `<div id="dw" hidden><div class="dwscrim" data-act="dw-close"></div><aside class="dw" role="dialog" aria-modal="true" aria-labelledby="dwt"><div class="dwh"></div><div class="dwsub" hidden></div><div class="dwb"></div></aside></div>`;

export const tilesDrawer = (Base) => class extends Base {
  // The detail open now, or null: only in the tile view, on one of the tabs it covers.
  _dwKey() {
    const tab = this._tab;
    if (!this._tiles() || !FIRST[tab] || !this.shadowRoot.getElementById("msg")?.hidden) return null;
    return DETAILS[this._dkey]?.tab === tab ? this._dkey : FIRST[tab];
  }

  // The detail a link to a tab opens in the tile view (data-tab, data-dk for a part of planning),
  // or null where the link keeps going to the tab.
  _dwFor({ tab, dk }) {
    if (!this._tiles() || !FIRST[tab]) return null;
    return DETAILS[dk]?.tab === tab ? dk : FIRST[tab];
  }

  // The tab behind an address: /akku shows planning, an unknown one nothing of its own.
  _segTab(seg) { return seg.startsWith(`${PAGE_SEG}/`) ? "" : BY_PATH[seg] ? DETAILS[BY_PATH[seg]].tab : seg; }

  // Takes on the detail an address names. The tab view follows only the extra addresses
  // (/tarif shows the tariff comparison), so its own tabs keep the view chosen there.
  _dwSeg(seg) {
    this._seg = seg;
    this._pgAddr(seg);
    const k = BY_PATH[seg];
    if (!k || (!this._tiles() && FIRST[seg])) return;
    this._dkey = k;
    if (DETAILS[k].bview) this._bview = DETAILS[k].bview;
    if (this._tiles()) return;
    // Tab view: the tab's own address, scrolled to the part once it is drawn.
    this._dwScroll = DETAILS[k].only?.[0] || null;
    this._dwAddr(DETAILS[k].tab);
  }

  // Swaps the address of the current history entry, so Back still leaves the detail in one step.
  _dwAddr(seg) {
    this._seg = seg;
    const prefix = this._route?.prefix, url = `${prefix}/${seg}`;
    if (!prefix || location.pathname === url) return;
    history.replaceState(history.state, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
  }

  // from: the tile button that opened it; focus goes back there when it closes.
  _dwOpen(key, from = null) {
    const d = DETAILS[key];
    if (!d) return;
    if (!this._dwKey()) this._dwFrom = { el: from, k: key, wb: from?.dataset?.wb };
    if (this._tab === d.tab) { this._dwSeg(PATH[key]); this._dwAddr(PATH[key]); this._update(); this._dwTop(); return; }
    this._go(d.tab, PATH[key]);
    // Its own history entry: back closes it again instead of leaving the page.
    history.replaceState({ ...history.state, ecDw: true }, "");
    this._dwTop();
    requestAnimationFrame(() => this.shadowRoot.querySelector(".dwh [data-act=dw-close]")?.focus({ preventScroll: true }));
  }

  _dwClose() {
    if (!this._dwKey()) return;
    if (history.state?.ecDw) history.back(); else this._go("", this._pgSeg());
  }

  _dwTop() { const b = this.shadowRoot.querySelector(".dwb"); if (b) b.scrollTop = 0; }

  // After every update: the sections in or out of the frame, its head and the switch between parts.
  _dwSync() {
    const $ = (id) => this.shadowRoot.getElementById(id), wrap = $("dw");
    if (!wrap) return;
    const key = this._dwKey(), d = DETAILS[key], body = wrap.querySelector(".dwb");
    const to = this._dwScroll && $(this._dwScroll);
    if (this._tab !== "planen") this._dwScroll = null;
    // Once the timeline is in too: the charts above the part would push it down again.
    else if (to && !to.hidden && to.offsetParent && this._histAt && !this._histLoading) { this._dwScroll = null; requestAnimationFrame(() => to.scrollIntoView({ block: "start" })); }
    for (const [id, tab] of Object.entries(SECTION)) {
      const sec = $(id), inside = sec.parentElement === body;
      if (d?.tab === tab && !inside) body.append(sec);
      else if (d?.tab !== tab && inside) $("se").before(sec);
    }
    // What comes next belongs to the overview of the tabs; here it stands with today and tomorrow.
    const next = $("next"), here = d?.tab === "planen";
    if (here !== !!next.closest("#pl")) { if (here) $("tips").after(next); else $("today").after(next); }
    const was = !wrap.hidden;
    wrap.hidden = !key;
    if (!key) {
      this._dwSubK = null;
      this._syncModal();
      if (was && this._dwFrom) {
        const { el, k, wb } = this._dwFrom;
        const tile = el?.isConnected ? el : this.shadowRoot.querySelector(`#hm .hto[data-act=dw][data-k="${k}"]${wb != null ? `[data-wb="${CSS.escape(wb)}"]` : ""}`);
        tile?.focus({ preventScroll: true });
        this._dwFrom = null;
      }
      return;
    }
    const dw = wrap.querySelector(".dw");
    dw.dataset.dk = key;
    const admin = !!this._hass?.user?.is_admin;
    const set = admin ? `<a class="dwset" href="#" data-act="dw-set" data-k="${d.set}">${uiIcon("gear", 17)}<span>${esc(t("dw.setup"))}</span></a>` : "";
    this._put(wrap.querySelector(".dwh"), `<h2 id="dwt">${esc(d.title(this))}</h2>${set}<button type="button" class="nbtn" data-act="dw-close" aria-label="${esc(t("close"))}">${uiIcon("close", 20)}</button>`);
    // Planning holds four parts; only those with something to show get a button.
    const parts = d.tab === "planen" ? PLAN_KEYS.filter((k) => DETAILS[k].only.some((id) => $(id) && !$(id).hidden)) : [];
    const sub = wrap.querySelector(".dwsub");
    sub.hidden = parts.length < 2;
    this._put(sub, parts.length < 2 ? "" : parts.map((k) => `<button type="button" data-act="dw" data-k="${k}" aria-pressed="${k === key}">${esc(DETAILS[k].title(this))}</button>`).join(""));
    // A phone shows only some of the parts: bring the chosen one into view once, not on every update.
    // Parts may still come in after the frame opens (the timeline loads later): their list counts too.
    const on = sub.querySelector("[aria-pressed=true]"), sk = `${key}|${parts}`;
    const r = on && this._dwSubK !== sk && on.getBoundingClientRect(), b = sub.getBoundingClientRect();
    if (r && b.width) {
      this._dwSubK = sk;
      if (r.left < b.left || r.right > b.right) sub.scrollLeft += r.left - b.left - 16;
    }
    if (d.tab === "planen" && !parts.includes(key) && parts.length) { this._dkey = parts[0]; dw.dataset.dk = parts[0]; this._dwAddr(PATH[parts[0]]); }
    if (!was) this._dwTop();
    this._syncModal();
  }

  // Phone: pull the head down to close the sheet.
  _dwSwipe(signal) {
    let st = null;
    const root = this.shadowRoot;
    root.addEventListener("touchstart", (e) => {
      const head = e.composedPath().find((n) => n.nodeType === 1 && n.classList?.contains("dwh"));
      st = head && !e.composedPath().some((n) => n.tagName === "BUTTON" || n.tagName === "A") && matchMedia("(max-width:759px)").matches
        ? { dw: head.closest(".dw"), y: e.touches[0].clientY, dy: 0, t: Date.now() } : null;
    }, { passive: true, signal });
    root.addEventListener("touchmove", (e) => {
      if (!st) return;
      st.dy = Math.max(0, e.touches[0].clientY - st.y);
      st.dw.style.animation = "none";
      st.dw.style.transition = "none";
      st.dw.style.transform = `translateY(${st.dy}px)`;
    }, { passive: true, signal });
    const end = () => {
      if (!st) return;
      const { dw, dy, t: t0 } = st;
      st = null;
      if (dy > dw.offsetHeight * 0.25 || (dy > 40 && dy / Math.max(1, Date.now() - t0) > 0.5)) {
        dw.style.transition = "transform .18s ease-in";
        dw.style.transform = "translateY(110%)";
        setTimeout(() => { dw.style.transform = dw.style.transition = ""; this._dwClose(); }, 170);
      } else {
        dw.style.transition = "transform .2s cubic-bezier(.2,.8,.2,1)";
        dw.style.transform = "";
      }
    };
    root.addEventListener("touchend", end, { signal });
    root.addEventListener("touchcancel", end, { signal });
  }
};
