// The V2 design: a second look for the sidebar panel, chosen per device in the settings. The classic
// design stays as it is; with V2 this module adds its styles (after all others) and its controls.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));

export const DESIGN_KEY = "home-energy-center-design"; // "classic" or "v2"

const V2_STYLE = `
:host{--r:18px;--card-shadow:none;--shadow:none;--card-line:var(--rule);--lift:0 6px 20px #06181a10;--header-height:64px;font-variant-numeric:tabular-nums}
:host(:not([scheme])){--surface:#fff;--surface-alt:#edf4f3;--page:#f1f5f5;--ink:#123036;--rule:#d8e4e4;--rule-strong:#b5cac9;--mute:#435e62;--faint:#526d71;--accent:#006f62;--accent-soft:#daf1eb;--accent-ink:#fff;--grid:#428fd4;--pv:#f1b322;--bat:#1aa58e;--use:#348b81;--ev:#339459}
:host([dark]:not([scheme])){--page:#0d171c;--surface:#17262d;--surface-alt:#20343b;--ink:#eff7f7;--mute:#bdd0d3;--faint:#a5bcc1;--rule:#30454b;--rule-strong:#4b6067;--accent:#78e3ca;--accent-soft:#1d4744;--accent-ink:#0c292a;--grid:#60a8ef;--pv:#ffbf40;--bat:#42c9b3;--use:#71c5b9;--ev:#7ad897;--ok:#7adb9f;--warnc:#ffd07a;--warn-soft:#493b28}
header{padding-inline:14px 26px;gap:14px}.wm{letter-spacing:-.03em}.brand svg{width:34px;height:34px}
nav.links{gap:28px}.nl{font-size:15px}.nl svg{width:19px;height:19px}
.card,.ht,.set section.st-sec{border:1px solid var(--rule);box-shadow:none;background:var(--surface);border-radius:var(--r)}
:host([dark]) .card,:host([dark]) .ht{border-color:var(--rule);box-shadow:none}
.card:not(.flow),.ht{padding:20px}.card.flow{padding:18px 22px 15px}
.ftitle h2,.hmhead h2{letter-spacing:-.025em;font-size:clamp(20px,2.1vw,28px);font-weight:620}
.ftitle{justify-content:space-between}.fhead{align-items:center}
.chead h3,.st-sech h3,.dwh h2,.sheet .shd h3{font-size:19px;letter-spacing:-.02em}
.kpi,.chip{border-radius:10px}
.vtoolbar,.vmetrics,.vviews,.vtiles,.vzhead,.vzcontrols,.vzaxis,.vexpand,.vbutton,.vmetric{display:flex;align-items:center}
.vtoolbar{justify-content:space-between;flex-wrap:wrap;gap:10px;padding:12px 0 0;margin:14px 0 16px;border-top:1px solid var(--rule)}
.vtoolbar[hidden],.vrail[hidden],.vtiles[hidden]{display:none}
.vbutton,.vexpand,.vmetric{background:none;color:var(--mute);font:550 14px var(--sans);border:0;gap:6px;cursor:pointer;min-height:38px;justify-content:center;padding:0 12px;border-radius:9px}
.vbutton:hover,.vexpand:hover,.vmetric:hover{background:var(--surface-alt);color:var(--accent)}
.vmetric{flex-direction:column;align-items:flex-start;gap:2px;min-width:122px;padding:3px 14px;font-size:13px;font-weight:450}
.vmetric b{font-size:20px;font-weight:600;letter-spacing:-.03em;color:var(--ink)}.vmetric:first-child{padding-left:0}
.vmetric+.vmetric{border-left:1px solid var(--rule);border-radius:0}
.vviews,.seg,.hseg{border-radius:12px;background:var(--surface-alt);padding:4px;gap:3px}
.vbutton[aria-pressed=true],.seg button[aria-pressed=true],.hseg button[aria-pressed=true]{color:var(--accent);background:var(--surface);box-shadow:0 1px 3px #001c2612;border-radius:9px}
.vtiles{padding:0;margin:0 0 12px;border:0;justify-content:flex-end}
.vtiles .vviews{border:1px solid var(--rule);background:var(--surface)}
.vtiles .vbutton[aria-pressed=true]{background:var(--accent-soft)}
.vrail{margin-bottom:14px}.vrail .tl{border:0;padding:0;margin:0}
#hm[data-hour]:before{display:block;content:attr(data-hour);padding:12px;background:var(--accent-soft);color:var(--accent);margin-bottom:14px;border-radius:12px}
#hm .htn{font-weight:610;font-size:16px;letter-spacing:-.015em}
#hm .htv,.sheet .big b,.stat b,.tm .tv b{letter-spacing:-.03em;font-weight:600}
#hm .htv{font-size:32px}.ht .hts{font-size:14px}.ht .htgoal{height:9px}
#hm .ht[data-tile=flow]{--surface:#103739;--ink:#f4fffc;--mute:#c7e1dc;--faint:#bad5d2;--surface-alt:#21494a;--rule:#38605f;--accent:#89ead1;--grid:#67b4ff;--pv:#ffc347;--use:#78d6c6;background:var(--surface);color:var(--ink);border-color:#295455}
#hm .ht[data-tile=flow] :is(.htn,.hfr,.hth){color:var(--ink)}.hflow .hhub{width:108px;height:108px}.hflow .hfr{padding:0 2px;gap:6px;min-height:40px}.hflow .hfr .sp{width:20%;height:22px;margin:0;flex:none}.hflow{grid-template-columns:1fr auto 1.15fr;gap:10px}
.hflow .hfr span{white-space:normal;overflow-wrap:anywhere;line-height:1.2}.hfr .sp,.micro .sp{pointer-events:all}
.hflow h3{font-size:13px}.hflow .hhub b{font-size:25px}.ht .hcols{gap:3px}.ht .hcols .fc{opacity:.52}
.tm:before{display:none}.tm .hub :is(.halo,.ticks){opacity:0}.tm .hub .disc{box-shadow:none;background:var(--surface);border-color:var(--rule)}
.tm .tile,.tm .tile[data-primary]{box-shadow:none;border:1px solid var(--rule);background:var(--surface);border-radius:14px}
.tm .tile:hover,.tm .tile[aria-pressed=true]{box-shadow:none;border-color:var(--c);background:var(--surface-alt)}
.tm .tile .jw,.sheet .shd .jw{color:color-mix(in srgb,var(--c) 72%,var(--ink));background:color-mix(in srgb,var(--c) 15%,var(--surface));box-shadow:none}
.tm .tile-label{font-size:14px;font-weight:560;color:var(--ink)}.tm .tile small{font-size:12px}
.tm .dst .tile:has(.micro){grid-template-columns:auto minmax(0,1fr) 18% auto;gap:7px}.tm .dst .micro .sp{margin:0;height:24px}
.tm .dst .tile .tv b{font-size:18px}.tm .dst .tv{min-width:58px;justify-content:flex-end}
.tm .dst .tile .nm{white-space:normal;overflow-wrap:anywhere}.tm .dst .tile{min-height:58px}
.tm .src .tile .spw .sp{height:24px}
.tlo .cheap{border-radius:8px;padding:6px 10px}.tl{border-color:var(--rule);padding-top:16px}.tlo{align-items:center}.tl .play{color:var(--accent);background:var(--accent-soft)}
.card .stat,.sheet .stat{background:var(--surface-alt);border-radius:13px;box-shadow:none}.card .stat b{font-weight:600}
.chart>svg[data-hv]{height:185px}.chart.soc .socp svg{height:118px}
:is(.btn,.seg button,.hseg button,.dwsub button){border-radius:10px}
.seg button,.hseg button,.dwsub button{min-height:38px}
.dwscrim,.scrim{background:#03141770;backdrop-filter:blur(2px)}
.dw,.sheet,:host([dark]) .sheet,.npanel,.pop{background:var(--surface);border:1px solid var(--rule);box-shadow:0 20px 70px -20px #00101466}
.dw{border-radius:22px}.dw .dwb{background:var(--page)}.dwsub button[aria-pressed=true]{color:var(--accent);background:var(--accent-soft);border-color:transparent}
.sheet .shd,.dw .dwh{padding:16px 18px;gap:8px}.sheet .shd{border-bottom:1px solid var(--rule)}
.sheet .sbd{padding-top:18px}.sheet .sbd .big{margin:0}.sheet .sbd .big b{font-size:42px}
.sheet .sbd h4{font-size:14px;color:var(--mute);font-weight:540}
.sheet .sbd>.sp{height:120px;padding:4px 0;background:repeating-linear-gradient(to top,var(--rule) 0 1px,transparent 1px 33.333%);box-sizing:border-box}
.sheet .sft{padding:12px 18px}.sheet .mix-trace{gap:14px}.sheet .mix-trace b{font-size:15px}
.sheet .sbd:has(>.vexpand){display:flow-root}.sbd>.vexpand{margin:14px 0 0 auto}
@media(min-width:1000px){.sheet{width:min(475px,43vw)}}
#pl .phead{padding:20px 24px;border-radius:18px;background:#103739;color:white}#pl .phead .ps{color:#c1dfdb}#pl .ph{font-size:24px;letter-spacing:-.025em}
#pl .tc{box-shadow:none;border-radius:14px}
#au .xtabs,.per .view{background:var(--surface-alt);border:0;border-radius:13px;padding:4px}
#au .xtab[aria-selected=true],.per .view button[aria-pressed=true]{color:var(--accent);border:0;background:var(--surface);border-radius:10px}
#au .xtab{border:0}.per .view{border:1px solid var(--rule)}
.set .st-grid{gap:12px}.set .st-sec button[data-tile]{box-shadow:none;border-radius:13px;background:var(--surface-alt)}
.set .st-sec button[data-tile]:hover{border-color:var(--accent)}.set [data-jump]{border-radius:9px}
.vexpand{font-size:13px;color:var(--accent);gap:7px;min-height:36px;background:var(--accent-soft)}
.chart>.vexpand,.xtl>.vexpand,.xstrip>.vexpand{margin:10px 0 0 auto}
.vzoom{box-sizing:border-box;position:fixed;inset:0;border:none;background:var(--page);color:var(--ink);width:100%;height:100%;max-width:none;max-height:none;padding:0;margin:0;font:16px var(--sans);overscroll-behavior:contain}
.vzoom::backdrop{background:var(--page)}.vzpanel{margin:0 auto;width:min(94%,1220px);padding:26px 0 44px}
.vzhead,.vzaxis{justify-content:space-between;gap:14px}.vzhead h2{font-size:23px;margin:0;line-height:1.25}.vzhead button,.vzcontrols button{border:1px solid var(--rule);background:var(--surface);min-height:44px}
.vzoom .vzcanvas{position:relative;margin:32px 0 10px;height:clamp(156px,40vh,470px);background:repeating-linear-gradient(to top,var(--rule) 0 1px,transparent 1px 25%);touch-action:none;cursor:crosshair}
.vzoom .vzcanvas>:first-child{display:block!important;width:100%!important;height:100%!important;margin:0;pointer-events:none}
.vzline{position:absolute;top:0;bottom:0;border-left:2px dashed var(--ink);pointer-events:none}
.vzaxis{color:var(--mute);font-size:13px}.vzaxis span:last-child{text-align:right}
.vzcontrols{gap:12px;margin:16px 0}.vzcontrols input{width:0;flex:1;accent-color:var(--accent);height:40px}
.vzread{background:var(--surface);border:1px solid var(--rule);padding:18px 22px;border-radius:16px;margin-bottom:12px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(224px,100%),1fr));gap:10px 28px}
.vzread b,.vzread small{grid-column:1/-1}.vzread span{display:flex;gap:9px;align-items:center;color:var(--mute)}.vzread em{margin-left:auto;font-style:normal;font-weight:620;color:var(--ink)}.vzread i{width:10px;height:10px;border-radius:3px;background:var(--c)}
:where(.vbutton,.vexpand,.vmetric):focus-visible{outline:2px solid var(--accent)}
@container(max-width:719px){.hflow{grid-template-columns:minmax(0,1fr) auto;gap:8px}.hflow .hhub{display:grid;width:97px;height:97px}.hflow>div:last-child{grid-column:1/-1}.hflow .hfr{min-height:36px}.hflow .hfr .sp{width:22%}}
@media(max-width:760px){:host{--header-height:54px;--r:15px}header{padding-inline:5px 12px}.brand svg{width:28px;height:28px}.bnav .nl{font-size:12px}.card.flow,.card:not(.flow),.ht{padding:13px}
.vtoolbar{margin:9px 0;gap:10px}.vviews,.vmetrics{width:100%;justify-content:space-between}.vmetric{flex:1;min-width:0;font-size:12px;padding:1px 6px}.vmetric b{font-size:17px}
.vbutton{padding:0 6px;flex:1;font-size:13px}.vtiles .vbutton{font-size:12px;padding:0 2px}.vtiles{margin:0 0 10px}
.vtiles .vviews{gap:2px}.vtiles .vbutton:last-child{flex:1.3}
.tlo{margin-left:0}.tlo .cheap{margin:0;order:4}.tlo .vexpand{margin-left:auto}.tm.v .dst .tile{padding:9px 8px}
.sheet .shd,.dw .dwh{padding:12px}.sheet .shd h3{font-size:17px}.sheet .sbd .big b{font-size:34px}
.sheet .sbd>.sp{height:98px}.sheet .sbd{padding:14px}.vzhead h2{font-size:18px}.vzread{padding:13px;font-size:14px}.vzaxis{font-size:12px}
#pl .phead{padding:15px}#pl .ph{font-size:19px}
}
@media(max-width:600px){
.tm.v .src .tile-extra:not(.socb){display:block;grid-column:3;grid-row:1/span 2;width:56px}
.tm.v .src .tile:has(.spw){grid-template-columns:auto minmax(0,1fr) 56px auto;gap:1px 7px;padding:10px 8px}
.tm.v .src .tile:has(.spw) .tv{grid-column:4}.tm.v .src .tile .nm{white-space:normal}
.tm.v .src .tile:has(.spw) .tile-label{flex-wrap:wrap;gap:2px 6px}
.vzcanvas{max-height:34vh}.vzcontrols button{min-width:44px}
}
@media(max-width:365px){.tm.v .src .tile:has(.spw){grid-template-columns:auto minmax(0,1fr) auto}.tm.v .src .tile:has(.spw) .tv{grid-column:3}.tm.v .src .tile-extra:not(.socb){grid-row:3;grid-column:2/-1;width:100%}.vtiles .vviews{flex-wrap:wrap}.vviews .vbutton{font-size:12px}.hflow .hfr .sp{width:16%}.vmetric{font-size:11px}}


@media(max-width:720px){
.card.flow .vtoolbar:not(.vtiles){order:-1!important;margin:0 0 12px;border:0;padding:0}
.flow .fhead:has(#head.hl):has(#fwhen[hidden]){min-height:0;margin:3px 0}
.flow .fhead:has(#head.hl) .kpis{position:static;width:auto;height:auto;clip:auto;white-space:normal;overflow:visible}
.flow .fhead:has(#head.hl) .ftitle{flex:1}
}
.hflow .hfr{gap:5px}.hflow .hfr span{hyphens:auto}
@container(min-width:720px){.hflow{grid-template-columns:1fr auto 1fr}.hflow .hfr .sp{width:17%}.hflow .hfr:first-child{padding-inline:0}.hflow .hfr span{font-size:13px}}
.vsoc{display:block;width:100%;margin-top:auto}.vsoc .sp{height:36px;margin:2px 0}
.ht .htd li{padding:7px 0;border-top:1px solid var(--rule);font-size:14px}
#hm .ht:has(.vsoc) .hto{z-index:1}.ht .vsoc .sp{position:relative;z-index:2;pointer-events:none}
#hm .ht .htd li span:last-child{font-weight:550;color:var(--ink)}
:host([layout=tiles]) .vtiles{justify-content:space-between}
.vtiles:before{content:attr(data-title);font-weight:620;font-size:19px;letter-spacing:-.02em}
@media(max-width:760px){.vtiles:before{display:none}}
@media(min-width:1050px){
#se .set:not(.st-indlg){max-width:1220px;grid-template-columns:226px minmax(0,1fr);align-items:start;gap:18px}
#se .set:not(.st-indlg)>*{grid-column:2}
#se .set:not(.st-indlg)>.intro{grid-column:1/-1}
#se .set:not(.st-indlg)>.jump{grid-column:1;grid-row:2/span 12;position:sticky;top:calc(var(--hec-head) + 10px);overflow:auto;max-height:calc(100vh - var(--hec-head) - 30px);display:flex;flex-direction:column;mask-image:none;background:var(--surface);padding:10px;border-radius:var(--r);border:1px solid var(--rule);margin:0;gap:3px}
#se .jump [data-jump]{border:0;min-height:43px;justify-content:flex-start;font-size:14px;font-weight:510;color:var(--mute)}
#se .jump [data-jump]:hover,#se .jump [data-jump].vactive{background:var(--accent-soft);color:var(--accent)}
#se .set>section,#se .set .lookslot{scroll-margin-top:calc(var(--hec-head) + 10px)}
#se .st-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
}
.set .st-tile>i{height:0}.set .st-tile .st-body{padding:13px;gap:11px}.set .st-head b{font-size:14px}.set .st-add{background:var(--surface)!important}
.set .st-tile:not(.bad){border-color:transparent}.set .st-tile:not(.bad):hover{border-color:var(--accent)}.set .st-head svg{color:color-mix(in srgb,var(--c) 74%,var(--ink))}
.set .st-val{letter-spacing:-.025em;font-size:21px}.set .st-val.st-long{font-size:15px}.set .st-val small{letter-spacing:0}
#car .xbar{background:#103739;color:white;--surface:#103739;--ink:#f4fffc;--faint:#b7d4d1;--mute:#c2dcd8;--ev:#71ddbc;--rule:#3a605e;--accent:#8aead3;--surface-alt:#264b4b;--ev-ink:#8aeccc;border-radius:16px;padding:18px 15px 15px;margin-top:14px}
#car .xfc{margin-top:14px;padding:14px 14px 10px;border-color:var(--rule);background:var(--surface-alt);border-radius:14px}
#car .xplot{height:110px}
#car .xmode{border-radius:14px;box-shadow:none}
#car .xmode:not([aria-pressed=true]) .ic{background:var(--surface-alt)}
#car .xtab{min-height:40px}
#car .xtab span{font-size:14px}
#car .xtabs{gap:3px}
#car .xauto.hand{line-height:1.55}
#bi .card>.chead h3{font-size:clamp(18px,2vw,24px)}
#bi .card .stat{padding:14px}
@media(max-width:600px){#bi .card .stat{padding:10px}#car .xbar{padding:16px 3px 13px}#car .xtab span{font-size:12px}#car .xfc{padding:10px}.set .st-tile .st-body{padding:10px;gap:7px}.set .st-head b{font-size:13px}}

.ycompare,.vkey{display:flex;align-items:center;gap:12px;color:var(--mute);font-size:13px;flex-wrap:wrap;margin-top:12px}
.ycompare{border-top:1px solid var(--rule);padding-top:12px}.ycompare span{flex:1;min-width:120px}.ycompare b{display:block;color:var(--ink);font-weight:550;font-size:19px;margin-top:5px}
.vkey span:before{content:'';display:inline-block;width:17px;border-top:2px solid currentColor;vertical-align:middle;margin-right:6px}.vkey span+span:before{border-top-style:dashed}
@media(min-width:1001px){.sheet{width:min(720px,85vw);max-height:90vh}.sheet .sbd{padding-inline:24px}.sheet .sbd>.sp{height:145px}}
`;

const ZOOM_ICON = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>`;
const PLOTS = "main .chart [data-hv],.dwb .chart [data-hv],.xplot[data-hv],.xsbar[data-hv],#tariff rect[data-hv]";

const make = (tag, cls, text) => {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
};
// What V2 adds carries data-v2: one delegated handler, and everything goes again with the design.
const button = (act, label, cls = "vbutton", arg = "") => {
  const b = make("button", cls, label);
  b.type = "button";
  b.dataset.v2 = act;
  if (arg) b.dataset.arg = arg;
  return b;
};

/** The V2 design of the panel: chosen per device in the settings, "classic" leaves the panel as it is. */
export const v2Look = (Base) => class extends Base {
  get _v2() { return localStorage.getItem(DESIGN_KEY) === "v2"; }

  _setDesign(k) {
    localStorage.setItem(DESIGN_KEY, k === "v2" ? "v2" : "classic");
    this.shadowRoot.querySelectorAll("[data-design]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.design === (this._v2 ? "v2" : "classic")));
    if (this._v2) this._v2Setup();
    else this._v2Teardown();
    this._update();
    requestAnimationFrame(() => { this._map?.draw(); this._ribbons?.draw(); });
  }

  _render() {
    this._v2Teardown();
    super._render();
    if (this._v2) this._v2Setup();
  }

  _v2Setup() {
    const root = this.shadowRoot, q = (s) => root.querySelector(s), flow = q(".card.flow");
    if (this._vx || !flow) return;
    const x = this._vx = { time: false, zoom: new WeakMap(), ac: new AbortController() };
    const style = make("style", "", V2_STYLE);
    style.id = "v2css";

    // "Now": key figures and the three views of the flow above the map.
    const bar = make("div", "vtoolbar"), metrics = x.metrics = make("div", "vmetrics"), views = x.views = make("div", "vviews");
    for (const [k, label] of [["tiles", t("flow.title")], ["ribbons", t("view.ribbons")], ["list", t("v2.origin")]]) views.append(button("view", label, "vbutton", k));
    bar.append(metrics, views);
    bar.dataset.v2n = "";
    flow.insertBefore(bar, q("#map"));

    // Tile view: the quick links, and the timeline for going back and forth in time.
    const tm = x.tm = make("div", "vtoolbar vtiles"), links = make("div", "vviews");
    tm.dataset.title = t("v2.overview");
    tm.dataset.v2n = "";
    tm.hidden = true;
    x.car = button("dw", t("tab.car"), "vbutton", "car");
    x.travel = button("travel", t("v2.travel"));
    x.edit = button("edit", t("home.ed.title"));
    links.append(button("dw", t("tab.plan"), "vbutton", "plan"), x.car, button("dw", t("tab.balance"), "vbutton", "bilanz"), x.travel, x.edit);
    tm.append(links);
    x.rail = make("section", "vrail card");
    x.rail.dataset.v2n = "";
    x.rail.hidden = true;
    q("#hm").before(tm, x.rail);

    const modal = x.modal = make("dialog", "vzoom");
    modal.setAttribute("aria-label", t("v2.dialog"));
    modal.dataset.v2n = "";
    for (const type of ["click", "keydown"]) modal.addEventListener(type, (e) => e.stopPropagation());
    // Escape closes this layer only; the sheet below stays open.
    modal.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); modal.close(); } });
    modal.addEventListener("close", () => {
      const from = x.from;
      x.from = null;
      modal.replaceChildren();
      if (from?.isConnected) from.focus({ preventScroll: true });
    });
    root.append(modal, style);
    root.addEventListener("click", (e) => this._v2Click(e), { signal: x.ac.signal });

    // Settings: the section in view is marked in the navigation at the side.
    const nav = () => this._v2Nav();
    x.mo = new MutationObserver(nav);
    x.mo.observe(q("#se"), { childList: true, subtree: true });
    window.addEventListener("scroll", nav, { passive: true, signal: x.ac.signal });
    window.addEventListener("resize", () => this._v2Queue(), { signal: x.ac.signal });
    window.addEventListener("popstate", () => this._v2CloseZoom(), { signal: x.ac.signal });
    this.setAttribute("design", "v2");
    this._v2Queue();
  }

  _v2Teardown() {
    const x = this._vx;
    if (!x) return;
    this._vx = null;
    const root = this.shadowRoot;
    x.ac.abort();
    x.mo.disconnect();
    if (x.modal.open) x.modal.close();
    const tl = root.getElementById("tl"), flow = root.querySelector(".card.flow");
    if (tl && flow && tl.parentNode !== flow) flow.append(tl);
    if (x.time) { this._stopPlay(); this._idx = null; }
    root.querySelectorAll("[data-v2n],#v2css,.vexpand,#map .micro").forEach((el) => el.remove());
    root.querySelectorAll(".vactive").forEach((el) => el.classList.remove("vactive"));
    root.getElementById("hm")?.removeAttribute("data-hour");
    this.removeAttribute("design");
  }

  // Off the page V2 lets go of the window, or its listeners would keep the panel alive; back on, it is built again.
  disconnectedCallback() {
    this._v2Teardown();
    super.disconnectedCallback();
  }

  connectedCallback() {
    super.connectedCallback();
    if (this._v2) this._v2Setup();
  }

  set route(route) {
    if (route?.path !== this._route?.path) this._v2CloseZoom();
    super.route = route;
  }

  _v2Click(e) {
    const b = e.target.closest("[data-v2]"), x = this._vx;
    if (!b || !x) return;
    const act = b.dataset.v2, arg = b.dataset.arg;
    // Not a click "outside the sheet": the figure that opens it would close it again.
    e.stopPropagation();
    if (act === "view") this._setView(arg);
    else if (act === "open") { x.opener = arg; this._openSheet(arg); }
    else if (act === "dw") this._dwOpen(arg, b);
    else if (act === "edit") this._hmEditMode(!this._hmEdit).then(() => this._v2Queue());
    else if (act === "travel") {
      x.time = !x.time;
      if (!x.time) { this._stopPlay(); this._select(null); }
      this._v2Queue();
    } else if (act === "zoom") {
      e.preventDefault();
      this._v2Zoom(b);
    }
  }

  _closeSheet(...args) {
    const x = this._vx, opener = this._sheetK && x?.opener;
    super._closeSheet(...args);
    if (!x) return;
    x.opener = null;
    this._v2CloseZoom();
    if (opener && args[0] !== false) x.metrics.querySelector(`[data-arg="${CSS.escape(opener)}"]`)?.focus({ preventScroll: true });
  }

  _v2CloseZoom() {
    const m = this._vx?.modal;
    if (m?.open) { this._vx.from = null; m.close(); }
  }

  _select(i) {
    if (this._vx && this._tiles() && i != null) this._vx.time = true;
    super._select(i);
  }

  // A card is updated node by node: what V2 put into it steps aside first and comes back after.
  _put(el, html) {
    const x = this._vx;
    if (x && el._html != null && el._html !== html) {
      const f = this.shadowRoot.activeElement;
      if (f?.matches(".vexpand") && el.contains(f)) x.refocus = f.getAttribute("aria-label");
      el.querySelectorAll("[data-v2n]").forEach((n) => n.remove());
    }
    return super._put(el, html);
  }

  _update() { super._update(); this._v2Queue(); }
  _renderHome() { super._renderHome(); this._v2Queue(); }
  _renderSheet() { super._renderSheet(); this._v2Queue(); }
  _renderPeriod(...a) { super._renderPeriod(...a); this._v2Queue(); }
  _renderCar(...a) { super._renderCar(...a); this._v2Queue(); }
  _renderBalance(...a) { super._renderBalance(...a); this._v2Queue(); }
  _renderYears(...a) { super._renderYears(...a); this._v2Queue(); }
  _renderAhead(...a) { super._renderAhead(...a); this._v2Queue(); }
  _renderTariff(...a) { super._renderTariff(...a); this._v2Queue(); }
  _renderEvLog(...a) { super._renderEvLog(...a); this._v2Queue(); }

  // Before the detail frame moves the focus back: the quick links have to be there again.
  _dwSync() {
    this._v2Bars();
    super._dwSync();
  }

  _v2Queue() {
    const x = this._vx;
    if (!x || x.queued) return;
    x.queued = true;
    requestAnimationFrame(() => {
      x.queued = false;
      if (this._vx === x) this._v2Draw();
    });
  }

  _v2Bars() {
    const x = this._vx;
    if (!x) return;
    const home = this.shadowRoot.getElementById("hm"), show = this._tiles() && this._tab === "" && !home.hidden;
    x.tm.hidden = !show;
    x.rail.hidden = !show || !x.time || !this._hist;
  }

  _v2Draw() {
    const x = this._vx, root = this.shadowRoot, q = (s) => root.querySelector(s);
    if (!this._data?.snapshot) return;
    const tiles = this._tiles(), atHome = this._tab === "", home = q("#hm"), tl = q("#tl"), flow = q(".card.flow");
    if (!tiles) x.time = false;
    else if (!atHome) this._stopPlay();
    this._v2Bars();
    x.car.hidden = !this._data.ev;
    x.travel.hidden = !this._hist;
    x.travel.setAttribute("aria-pressed", x.time);
    x.edit.textContent = t(this._hmEdit ? "home.ed.done" : "home.ed.title");
    if (tiles && tl.parentNode !== x.rail) x.rail.append(tl);
    if (!tiles && tl.parentNode !== flow) flow.append(tl);
    if (tiles && atHome && x.time) this._renderTimeline();
    const hour = tiles && atHome && this._idx != null ? this._hour() : null;
    if (hour) home.setAttribute("data-hour", t("v2.travelNote", { h: this._hourLabel(hour) }));
    else home.removeAttribute("data-hour");
    for (const b of x.views.children) b.setAttribute("aria-pressed", String(this._view === b.dataset.arg));
    if (!tiles && atHome) this._v2Metrics();
    this._v2Decorate();
    this._v2Nav();
  }

  _v2Metrics() {
    const x = this._vx, s = this._shown?.snapshot, items = [];
    if (s) {
      const val = (w) => (w == null ? "–" : this._fmt(w));
      items.push([t("v2.house"), val(s.house), "house"]);
      if (this._data.sources?.pv?.length) items.push([t("n.sun"), val(s.pv_total), "td:pv"]);
      const stores = ["bat", "bal"].map((k) => this._station(k)).filter(Boolean);
      const way = (charge, out) => (charge ? "v2.charges" : out ? "v2.gives" : "v2.ready");
      if (stores.length === 1) {
        const [st] = stores;
        items.push([t(way(s.battery_charge, s.battery_discharge), { name: st.k === "bat" ? t("n.bat") : st.label }), val(s.battery_charge || s.battery_discharge || 0), st.k]);
      } else for (const st of stores) items.push([t(way(st.state === "charging", st.state === "discharging"), { name: st.label }), st.na ? "–" : val(st.value), st.k]);
    }
    const html = JSON.stringify(items);
    if (x.metrics.dataset.v === html) return;
    x.metrics.dataset.v = html;
    // The buttons stay where they are while their values tick, so focus stays on them.
    items.forEach(([label, value, k], i) => {
      let b = x.metrics.children[i];
      if (!b) { b = button("open", null, "vmetric"); b.append(make("span"), make("b")); x.metrics.append(b); }
      b.dataset.arg = k;
      b.firstChild.textContent = label;
      b.lastChild.textContent = value;
    });
    while (x.metrics.children.length > items.length) x.metrics.lastChild.remove();
  }

  _v2Decorate() {
    const root = this.shadowRoot, q = (s) => root.querySelector(s);
    const strip = q(".strip"), tlo = q(".tlo");
    this._v2Expand(strip, tlo, t("v2.timeline"));
    const sheet = q(".sbd");
    if (sheet) {
      const plot = sheet.querySelector("[data-hv]");
      if (plot?.dataset.hv === "sheet" && !sheet.querySelector(".ycompare")) this._v2Yesterday(plot);
      if (plot) this._v2Expand(plot, sheet, t("v2.curveOf", { x: q("#shtitle")?.textContent || "" }));
    }
    for (const plot of root.querySelectorAll(PLOTS)) {
      if (plot.closest(".vzoom,.sbd") || !plot.getBoundingClientRect().width) continue;
      const box = plot.closest(".chart,.xtl,.xstrip") || plot.ownerSVGElement?.parentElement;
      this._v2Expand(plot, box, plot.dataset.hv === "xsched" ? t("fc.car") : plot.closest("section")?.querySelector("h3")?.textContent || t("v2.curve"));
    }
    const x = this._vx;
    if (x.refocus) {
      const b = root.querySelector(`.vexpand[aria-label="${CSS.escape(x.refocus)}"]`);
      x.refocus = null;
      b?.focus({ preventScroll: true });
    }
  }

  _v2Expand(el, place, title) {
    if (!el || !place || !this._hvSource(el)?.n) return;
    let b = place.querySelector(":scope > .vexpand");
    if (!b) {
      b = button("zoom", null, "vexpand");
      b.dataset.v2n = "";
      b.innerHTML = ZOOM_ICON;
      b.append(make("span", "", t("v2.zoom")));
      place.append(b);
    }
    b.setAttribute("aria-label", t("v2.zoomAria", { x: title }));
    this._vx.zoom.set(b, { el, title });
  }

  // Under a day's curve: the same hour yesterday and yesterday's highest hour, where measured.
  _v2Yesterday(plot) {
    const h = this._hist, k = this._sheetK;
    if (!h || !k) return;
    const get = (e) => {
      if (!e?.snapshot) return null;
      if (/^pv\d+$/.test(k)) return e.pv?.[+k.slice(2)];
      if (/^c\d+$/.test(k)) return e.consumers?.[+k.slice(1)];
      if (k === "grid") return e.snapshot.grid_import - e.snapshot.grid_export;
      return { bat: e.battery_soc, bal: e.bank_soc, house: e.snapshot.house, rest: e.snapshot.rest, ev: e.ev }[k];
    };
    const series = k === "house" ? this._series(get) : this._station(k)?.series;
    const hr = this._hour()?.hour ?? h.hours[h.now_index]?.hour;
    const prev = h.hours.filter((e) => this._dayKey(e.day) === "yesterday");
    const then = get(prev.find((e) => e.hour === hr));
    if (!series || then == null) return;
    const pct = k === "bat" || k === "bal";
    const fmt = (v) => (pct ? `${Math.round(v)} %` : (v < 0 ? "−" : "") + this._fmt(Math.abs(v)));
    const cell = (label, v) => { const s = make("span", "", label); s.append(make("b", "", fmt(v))); return s; };
    const row = make("div", "ycompare"), key = make("div", "vkey");
    row.dataset.v2n = key.dataset.v2n = "";
    row.append(cell(t("v2.yday", { h: hr }), then), cell(t("v2.ydayPeak"), Math.max(...prev.map(get).filter((v) => v != null))));
    key.append(make("span", "", t("v2.measured")));
    if (series.fc != null) key.append(make("span", "", t("bat.forecast")));
    (plot.nextElementSibling?.classList.contains("axis") ? plot.nextElementSibling : plot).after(key, row);
  }

  // A chart on the whole screen: the same data and scale, read by pointer, slider or arrow keys.
  _v2Zoom(from) {
    const x = this._vx, root = this.shadowRoot, q = (s) => root.querySelector(s), { el, title } = x.zoom.get(from) || {};
    const src = el?.isConnected && this._hvSource(el);
    if (!src?.n) return;
    const timeline = el === q(".strip");
    if (timeline) this._stopPlay();
    this._hvPt = null;
    this._hover();
    const graph = timeline ? q("#tlsvg") : el.tagName.toLowerCase() === "rect" ? el.ownerSVGElement : el;
    const copy = graph.cloneNode(true);
    const css = getComputedStyle(graph);
    for (const v of ["--c", "--n", "--p", "--hue"]) if (css.getPropertyValue(v)) copy.style.setProperty(v, css.getPropertyValue(v));
    for (const a of ["id", "data-hv"]) copy.removeAttribute(a);
    copy.querySelectorAll("[data-hv]").forEach((n) => n.removeAttribute("data-hv"));
    // Gradients and clips get their own ids, so the copy does not double the original's.
    const ids = [...copy.querySelectorAll("[id]")].map((n) => { const old = n.id; n.id = `${old}-zoom`; return old; });
    if (ids.length) for (const n of [copy, ...copy.querySelectorAll("*")]) for (const a of [...n.attributes]) {
      let v = a.value;
      for (const id of ids) v = v.replaceAll(`url(#${id})`, `url(#${id}-zoom)`);
      if (v !== a.value) a.value = v;
    }
    const top = make("div", "vzhead");
    const close = button("", t("close"));
    close.onclick = () => x.modal.close();
    top.append(make("h2", "", title), close);
    const wrap = make("div", `vzcanvas ${el.closest(".chart") ? "chart " : ""}${el.closest(".soc") ? "soc " : ""}${el.closest(".xtl") ? "xtl" : ""}`);
    const guide = make("i", "vzline"), value = make("div", "vzread"), controls = make("div", "vzcontrols"), input = make("input"), axis = make("div", "vzaxis");
    value.setAttribute("aria-live", "polite");
    Object.assign(input, { type: "range", min: 0, max: src.n - 1 });
    input.setAttribute("aria-label", t("v2.time"));
    for (const n of [0, Math.floor(src.n / 2), src.n - 1]) {
      const tip = make("div");
      tip.innerHTML = src.at(n)?.html || "";
      axis.append(make("span", "", (tip.querySelector("b")?.textContent || "").split(" · ")[0]));
    }
    const read = (i) => {
      const n = Math.max(0, Math.min(src.n - 1, Math.round(i)));
      input.value = n;
      guide.style.left = `${100 * (src.edge ? n / Math.max(1, src.n - 1) : (n + 0.5) / src.n)}%`;
      value.innerHTML = src.at(n)?.html || "";
      if (!value.innerHTML) value.textContent = t("noValues");
      input.setAttribute("aria-valuetext", value.textContent);
    };
    input.oninput = () => read(+input.value);
    const scrub = (e) => {
      const r = wrap.getBoundingClientRect(), f = (e.clientX - r.left) / r.width;
      read(src.edge ? f * (src.n - 1) : Math.floor(f * src.n));
    };
    wrap.onpointerdown = (e) => { wrap.setPointerCapture(e.pointerId); scrub(e); };
    wrap.onpointermove = (e) => { if (e.buttons || e.pointerType === "mouse") scrub(e); };
    wrap.append(copy, guide);
    const back = button("", "←"), next = button("", "→");
    back.onclick = () => read(+input.value - 1);
    next.onclick = () => read(+input.value + 1);
    back.setAttribute("aria-label", t("v2.prev"));
    next.setAttribute("aria-label", t("v2.next"));
    controls.append(back, input, next);
    const panel = make("div", "vzpanel");
    panel.append(top, wrap, axis, controls, value);
    if (timeline) {
      copy.setAttribute("preserveAspectRatio", "none");
      const show = button("", t("v2.showInFlow"), "btn primary");
      show.onclick = () => {
        const i = +input.value;
        x.from = null;
        x.modal.close();
        this._select(i);
        if (!this._tiles()) q(".flow").scrollIntoView({ block: "start" });
      };
      panel.append(show);
    }
    x.from = from;
    x.modal.replaceChildren(panel);
    // Opens at the hour chosen in the timeline, at 11 o'clock in a day's curve.
    read(timeline ? +q("#tlr").value : src.n === 24 ? 11 : Math.floor(src.n / 2));
    x.modal.showModal();
    input.focus({ preventScroll: true });
  }

  _v2Nav() {
    if (!this._vx || this._tab !== "einstellungen") return;
    const root = this.shadowRoot, items = [...root.querySelectorAll("#se [data-jump]")];
    const at = (b) => (root.querySelector(`#sec-${b.dataset.jump}`) || root.querySelector("#se .look, #se .lookslot"))?.getBoundingClientRect().top;
    const here = items.filter((b) => at(b) < 170).at(-1) || items[0];
    for (const b of items) b.classList.toggle("vactive", b === here);
  }
};
