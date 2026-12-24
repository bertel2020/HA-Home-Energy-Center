// The V2 design: the standard look of the sidebar panel. The classic design can still be chosen per
// device in the settings and stays as it is; with V2 this module adds its styles (after all others) and its controls.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon } = await import(new URL(`./ui.js${q}`, import.meta.url));

export const DESIGN_KEY = "home-energy-center-design"; // "v2" (also when nothing is stored) or "classic"

const V2_STYLE = `
.hmfoot:not(.on),#se .lookview{display:none}
:host{--r:18px;--card-shadow:none;--shadow:none;--card-line:var(--rule);--lift:0 6px 20px #06181a10;font-variant-numeric:tabular-nums}
:host(:not([scheme])){--surface:#fff;--surface-alt:#edf4f3;--page:#f1f5f5;--ink:#123036;--rule:#d8e4e4;--rule-strong:#b5cac9;--mute:#435e62;--faint:#526d71;--accent:#006f62;--accent-soft:#daf1eb;--accent-ink:#fff;--grid:#428fd4;--pv:#f1b322;--bat:#1aa58e;--use:#348b81;--ev:#339459}
:host([dark]:not([scheme])){--page:#0d171c;--surface:#17262d;--surface-alt:#20343b;--ink:#eff7f7;--mute:#bdd0d3;--faint:#a5bcc1;--rule:#30454b;--rule-strong:#4b6067;--accent:#78e3ca;--accent-soft:#1d4744;--accent-ink:#0c292a;--grid:#60a8ef;--pv:#ffbf40;--bat:#42c9b3;--use:#71c5b9;--ev:#7ad897;--ok:#7adb9f;--warnc:#ffd07a;--warn-soft:#493b28}
header{padding-inline:14px 26px;gap:14px}.wm{letter-spacing:-.03em}.brand svg{width:34px;height:34px}
nav.links{gap:28px}.nl{font-size:15px}.nl svg{width:19px;height:19px}
.card,.ht,.set section.st-sec{border:1px solid var(--rule);box-shadow:none;background:var(--surface);border-radius:var(--r)}
:host([dark]) .card,:host([dark]) .ht{border-color:var(--rule);box-shadow:none}
.card:not(.flow),.ht{padding:20px}.card.flow{padding:18px 22px 15px}
.ftitle h2,.hmhead h2{letter-spacing:-.02em;font-size:clamp(17px,1.6vw,21px);font-weight:620}
.ftitle{justify-content:space-between}.fhead{align-items:center}
.chead h3,.st-sech h3,.dwh h2,.sheet .shd h3{font-size:19px;letter-spacing:-.02em}
.kpi,.chip{border-radius:10px}
.vtoolbar,.vmetrics,.vviews,.vtiles,.vbutton,.vmetric{display:flex;align-items:center}
.vtoolbar{justify-content:space-between;flex-wrap:wrap;gap:10px;margin:0 0 16px}
.vtoolbar[hidden],.vrail[hidden],.vtiles[hidden]{display:none}
.vbutton,.vmetric{background:none;color:var(--mute);font:550 14px var(--sans);border:0;gap:6px;cursor:pointer;min-height:38px;justify-content:center;padding:0 12px;border-radius:9px}
.vbutton:hover,.vmetric:hover{background:var(--surface-alt);color:var(--accent)}
/* Equal columns, as wide as the longest figure needs; the overflow hides the line before the first one of each row. */
.vmetrics{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:8px 0;flex:0 1 auto;min-width:0;margin-left:-14px;overflow:hidden}.vmetric{flex-direction:column;align-items:flex-start;justify-content:space-between;text-align:left;gap:2px;min-width:0;margin-left:-1px;padding:3px 14px;font-size:13px;font-weight:450}.vmetric span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vmetric b{white-space:nowrap;font-size:20px;font-weight:600;letter-spacing:-.03em;color:var(--ink)}.hflow .hfr b{min-width:4.6em;text-align:right}
.vmetric{border-left:1px solid var(--rule);border-radius:0}
@media(min-width:721px) and (max-width:1000px){.vmetrics{flex:1;grid-auto-flow:row;grid-template-columns:repeat(auto-fit,minmax(118px,1fr))}}
@media(min-width:721px){
.card.flow{position:relative}.card.flow:not(.vsay) .vtoolbar:not(.vtiles){padding-right:84px}
.card.flow:not(.vsay) .fhead{position:absolute;z-index:2;top:20px;right:14px;margin:0;gap:2px}
.card.flow:not(.vsay) .ftitle{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
}
.card.flow .kpis{display:none}
/* The timeline without a line of its own below: the moment is a flag at its bar, the (i) stands under the play button. */
.tl{position:relative}.tl .tlrow{align-items:flex-start}
.tl .tlo{display:block;min-height:0;margin:0}.tl #tlo{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}.tl #tlnow{display:none}
.tl #tlinfo{position:absolute;left:0;bottom:0;width:40px;display:grid;justify-items:center}.tl #tlinfo .info{margin:0;--hit:0 -8px -8px}
.tl .tlo .cheap{display:block;width:fit-content;margin:6px 0 0 auto}.tl .tlo .cheap[hidden]{display:none}
/* Without the price line the strip is lower: a smaller play button leaves the (i) its distance. */
.tl.vlow .play{width:36px;height:36px}.tl.vlow #tlinfo{bottom:-6px;width:36px}
@media(pointer:coarse){.tl #tlinfo .info{height:32px}.tl.vlow .play{width:44px;height:44px}.tl.vlow #tlinfo{width:44px}.tl.vlow .tlrow{min-height:72px}}
.vevh{display:flex;align-items:center;gap:12px;margin:18px 0 4px}.evlog .vevh .evh{margin:0}
.vcsv{display:inline-flex;align-items:center;gap:6px;min-height:32px;margin:0 -10px 0 auto;padding:0 10px;border:0;border-radius:9px;background:none;color:var(--accent);font:600 13px/1.2 var(--sans);cursor:pointer}
.vcsv:hover{background:var(--surface-alt)}.vcsv:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
@media(pointer:coarse){.vcsv{min-height:44px;margin-block:-6px}.vevh .xmi{min-height:44px}}
.vevh .xmpop{min-width:150px}
/* The table of charges; in a narrow card each line has two rows and no column heads. */
.vt{container-type:inline-size;font-size:14px;font-variant-numeric:tabular-nums}.vt ul{list-style:none;margin:0;padding:0}.vt .mu{color:var(--mute)}.vt b{font-weight:600}
.vr{--cd:246px;--cs:minmax(110px,1fr);--cg:122px;display:grid;grid-template-columns:var(--cd) var(--cs) 64px 72px 72px var(--cg) 16px;align-items:center;gap:0 16px;width:100%;min-height:42px;margin:0;padding:5px 0;border:0;border-top:1px solid var(--rule);background:none;color:inherit;font:inherit;text-align:left}
.nosoc .vr{--cd:minmax(0,1fr);--cs:}.nogain .vr{--cg:}
button.vr{cursor:pointer}button.vr:hover{background:color-mix(in srgb,var(--surface-alt) 60%,transparent)}button.vr:focus-visible,.vmore:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:8px}
.vr>svg{color:var(--mute);transform:rotate(-90deg);transition:transform .15s}.vr[aria-expanded=true]>svg{transform:none}
.vr.vlab{min-height:26px;padding:0;border:0;font-size:12px;color:var(--mute)}.vn{text-align:right;white-space:nowrap}.vr small{display:none;font-size:12.5px;color:var(--mute)}
.vt .up,.vt small.up{color:color-mix(in srgb,var(--ok) 72%,var(--ink))}.vt .dn,.vt small.dn{color:color-mix(in srgb,var(--warnc) 72%,var(--ink))}.vown{margin-left:4px;font-size:12px;font-weight:500;white-space:nowrap;color:color-mix(in srgb,var(--ok) 72%,var(--ink))}
.vlv{display:flex;align-items:center;gap:10px;white-space:nowrap}.vlv>span{min-width:76px}.vlv>i{position:relative;flex:1;max-width:160px;height:6px;border-radius:3px;background:var(--surface-alt)}.vlv>i>i{position:absolute;top:0;bottom:0;border-radius:3px;background:var(--ev)}
.vdet{display:flex;flex-wrap:wrap;gap:8px 28px;padding:2px 0 12px;font-size:12.5px;color:var(--mute)}.vdet b{display:block;font-size:14px;font-weight:500;color:var(--ink)}.vmix{display:flex!important;flex-wrap:wrap;gap:0 12px}.vmix i{display:inline-block;width:8px;height:8px;margin-right:5px;border-radius:2px;background:var(--c)}
.vt>ul>li:not(.vmon)+.vmon{margin-top:14px}.vmon>ul{margin:0 0 12px;padding-left:12px;border-left:2px solid var(--rule)}.vmon>ul .vr{--cd:232px}.nosoc .vmon>ul .vr{--cd:minmax(0,1fr)}
.vmore{width:100%;min-height:42px;padding:0;border:0;border-top:1px solid var(--rule);background:none;color:var(--accent);font:600 13px/1.2 var(--sans);text-align:left;cursor:pointer}
@container(max-width:760px){.vt .vr{grid-template-columns:minmax(0,1fr) auto 16px;gap:0 12px;min-height:54px}.vt .vw,.vt .vlab{display:none}.vr small{display:block}}
.vflag{position:absolute;z-index:2;top:46px;padding:1px 8px;border:0;border-radius:7px;background:var(--accent);color:var(--accent-ink);font:600 12px/17px var(--sans);white-space:nowrap;cursor:pointer}
.vflag:disabled{pointer-events:none}.vflag::after{content:"";position:absolute;inset:-6px -4px}.vflag:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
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
.hflow .hhub{width:108px;height:108px}.hflow .hfr{padding:0 2px;gap:6px;min-height:40px}.hflow .hfr .sp{width:20%;height:22px;margin:0;flex:none}.hflow{grid-template-columns:1fr auto 1.15fr;gap:10px}
.hflow .hfr span{white-space:normal;overflow-wrap:anywhere;line-height:1.2}.hfr .sp,.micro .sp{pointer-events:all}
.hflow h3{font-size:13px}.hflow .hhub b{font-size:25px}.ht .hcols{gap:3px}.ht .hcols .fc{opacity:.52}
.tm:before{display:none}.tm .hub :is(.halo,.ticks){opacity:0}.tm .hub .disc{box-shadow:none;background:var(--surface);border-color:var(--rule)}
.tm .tile,.tm .tile[data-primary]{box-shadow:none;border:1px solid var(--rule);background:var(--surface);border-radius:14px}
.tm .tile:hover,.tm .tile[aria-pressed=true]{box-shadow:none;border-color:var(--c);background:var(--surface-alt)}
.tm .tile .jw,.sheet .shd .jw{color:color-mix(in srgb,var(--c) 72%,var(--ink));background:color-mix(in srgb,var(--c) 15%,var(--surface));box-shadow:none}
.tm .tile-label{font-size:14px;font-weight:560;color:var(--ink)}.tm .tile small{font-size:12px}
.tm .dst .tile:has(.micro){grid-template-columns:auto minmax(0,1fr) 18% auto;gap:7px}.tm .dst .micro .sp{margin:0;height:24px}
/* The second line runs below the name, the curve and the reading, so it has the tile's full width. */
.tm .dst .tile:has(.micro){row-gap:3px}.tm .dst .tile:has(.micro) .tile-body{display:contents}.tm .dst .tile:has(.micro) .jw{grid-column:1;grid-row:1/span 2}.tm .dst .tile:has(.micro) .tile-label{grid-column:2;grid-row:1}.tm .dst .tile:has(.micro) .micro{grid-column:3;grid-row:1}.tm .dst .tile:has(.micro) .tv{grid-column:4;grid-row:1}
.tm .dst .tile:has(.micro) .tile-body>:is(small,.tile-origin){grid-column:2/-1;grid-row:2}.tm .dst .tile:has(.micro) .tile-body>small{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;white-space:normal}
.tm .dst .tile:has(.micro):not(:has(small,.tile-origin)) :is(.tile-label,.micro,.tv){grid-row:1/span 2}
.tm .dst .tile .tv b{font-size:18px}.tm .dst .tv{min-width:58px;justify-content:flex-end}
.tm .dst .tile .nm{white-space:normal;overflow-wrap:anywhere}.tm .dst .tile{min-height:58px}
.tm .src .tile .spw .sp{height:24px}
.tlo .cheap{border-radius:8px;padding:6px 10px}.tl{border-color:var(--rule);padding-top:16px}.tlo{align-items:center}.tl .play{color:var(--accent);background:var(--accent-soft)}
.card .stat,.sheet .stat{background:var(--surface-alt);border-radius:13px;box-shadow:none}.card .stat b{font-weight:600}
/* The outlook's tiles look alike: names on one line, the cheapest hours without a frame of their own. */
.ahead .stats{grid-template-columns:repeat(auto-fill,minmax(174px,1fr))}.ahead .stat small{gap:5px}
.card.ahead .stat.hl,#ahead .stat.hl{background:var(--surface-alt);border-color:transparent}#ahead .stat.hl b{color:inherit}#ahead button.stat.hl:hover{border-color:var(--rule-strong)}
@media(max-width:600px){.ahead .stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
.chart>svg[data-hv]{height:185px}.chart.soc .socp svg{height:118px}
:is(.btn,.seg button,.hseg button,.dwsub button){border-radius:10px}
.seg button,.hseg button,.dwsub button{min-height:38px}
.dwscrim,.scrim{background:#03141770;backdrop-filter:blur(2px)}
.dw,.sheet,:host([dark]) .sheet,.npanel,.pop{background:var(--surface);border:1px solid var(--rule);box-shadow:0 20px 70px -20px #00101466}
.dw{border-radius:22px}.dw .dwb{background:var(--page)}.dwsub button[aria-pressed=true]{color:var(--accent);background:var(--accent-soft);border-color:transparent}
.sheet .shd,.dw .dwh{padding:10px 12px;gap:8px}.sheet .shd{border-bottom:1px solid var(--rule)}
.sheet .sbd{padding-top:10px}.sheet .sbd .big{margin:0}.sheet .sbd .big b{font-size:42px}
.sheet .sbd h4{font-size:14px;color:var(--mute);font-weight:540}
.sheet .sbd>.sp{height:120px;padding:4px 0;background:repeating-linear-gradient(to top,var(--rule) 0 1px,transparent 1px 33.333%);box-sizing:border-box}
.sheet .sft{padding:10px 16px}.sheet .mix-trace{gap:14px}.sheet .mix-trace b{font-size:15px}
@media(min-width:1000px){.sheet{width:min(475px,43vw)}}

#pl .tipb{box-shadow:none}
#car:not(.cmp) .xtabs,.per .view{background:var(--surface-alt);border:0;border-radius:13px;padding:4px}
#car:not(.cmp) .xtab[aria-selected=true],.per .view button[aria-pressed=true]{color:var(--accent);border:0;background:var(--surface);border-radius:10px}
#car:not(.cmp) .xtab{border:0}.per .view{border:1px solid var(--rule)}
.set .st-grid{gap:12px}.set .st-sec button[data-tile]{box-shadow:none;border-radius:13px;background:var(--surface-alt)}
.set .st-sec button[data-tile]:hover{border-color:var(--accent)}
:where(.vbutton,.vmetric):focus-visible{outline:2px solid var(--accent)}.vmetric:focus-visible{outline-offset:-2px}
@container(max-width:719px){.hflow{grid-template-columns:minmax(0,1fr) auto;gap:8px}.hflow .hhub{display:grid;width:97px;height:97px}.hflow>div:last-child{grid-column:1/-1}.hflow .hfr{min-height:36px}.hflow .hfr .sp{width:22%}}
@media(max-width:760px){:host{--r:15px}header{padding-inline:5px 12px}.brand svg{width:28px;height:28px}.bnav .nl{font-size:12px}.card.flow,.card:not(.flow),.ht{padding:13px}
.vtoolbar{gap:10px}.vtiles{margin:9px 0}.vviews{width:100%;justify-content:space-between}.vmetric b{font-size:18px}
.vbutton{padding:0 6px;flex:1;font-size:13px}.vtiles .vbutton{font-size:12px;padding:0 2px}.vtiles{margin:0 0 10px}
.vtiles .vviews{gap:2px}.vtiles .vbutton:last-child{flex:1.3}
.tm.v .dst .tile{padding:9px 8px}
.sheet .shd,.dw .dwh{padding:8px 10px}.sheet .shd h3{font-size:17px}.sheet .sbd .big b{font-size:34px}
.sheet .sbd>.sp{height:98px}.sheet .sbd{padding:10px 12px 12px}

}
@media(max-width:600px){
.tm.v .src .tile-extra:not(.socb){display:block;grid-column:3;grid-row:1/span 2;width:56px}
.tm.v .src .tile:has(.spw){grid-template-columns:auto minmax(0,1fr) 56px auto;gap:1px 7px;padding:10px 8px}
.tm.v .src .tile:has(.spw) .tv{grid-column:4}.tm.v .src .tile .nm{white-space:normal}
.tm.v .src .tile:has(.spw) .tile-label{flex-wrap:wrap;gap:2px 6px}
}
@media(max-width:365px){.tm.v .src .tile:has(.spw){grid-template-columns:auto minmax(0,1fr) auto}.tm.v .src .tile:has(.spw) .tv{grid-column:3}.tm.v .src .tile-extra:not(.socb){grid-row:3;grid-column:2/-1;width:100%}.vtiles .vviews{flex-wrap:wrap}.vviews .vbutton{font-size:12px}.hflow .hfr .sp{width:16%}.vmetric{font-size:11px}}


@media(max-width:720px){
.card.flow .vtoolbar:not(.vtiles){order:-1!important;margin:0 0 12px}
.vmetrics{flex:1;margin-left:-6px}.vmetric{font-size:12px;padding:1px 4px 1px 6px}.vmetric b{font-size:17px}.vmetric.wide{display:none}.vmetric span{white-space:normal;overflow:visible;line-height:1.25}
.tl,.tl .tlo{display:block}.tl .tlrow{display:flex}.tl .play{margin:0}
.flow .fhead:has(#head.hl):has(#fwhen[hidden]){min-height:0;margin:3px 0}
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
#se .st-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
}
.set .st-tile>i{height:0}.set .st-tile .st-body{padding:13px;gap:11px}.set .st-head b{font-size:14px}.set .st-add{background:var(--surface)!important}
.set .st-tile:not(.bad){border-color:transparent}.set .st-tile:not(.bad):hover{border-color:var(--accent)}.set .st-head svg{color:color-mix(in srgb,var(--c) 74%,var(--ink))}
.set .st-val{letter-spacing:-.025em;font-size:21px}.set .st-val.st-long{font-size:15px}.set .st-val small{letter-spacing:0}
#car .xfc{margin-top:14px;padding:14px 14px 10px;border-color:var(--rule);background:var(--surface-alt);border-radius:14px}
#car .xfc :is(.xsbar,.xlsrc,.xlgauge){background:color-mix(in srgb,var(--ink) 10%,var(--surface-alt))}#car.cmp .xfc.bare:has(.xstrip.idle){display:none}#car .xplot{--surface:var(--surface-alt)}
#car .xplot{height:110px}
#car .xmode{border-radius:14px;box-shadow:none}
#car:not(.cmp) .xmode:not(.on) .ic{background:var(--surface-alt)}
#car:not(.cmp) .xtab{min-height:40px}
#car .xtab span{font-size:14px}
#car .xtabs{gap:3px}
#car .xauto.hand{line-height:1.55}
#bi .card>.chead h3{font-size:clamp(18px,2vw,24px)}
#bi .card .stat{padding:14px}
@media(max-width:600px){#bi .card .stat{padding:10px}#car .xtab span{font-size:12px}#car .xfc{padding:10px}.set .st-tile .st-body{padding:10px;gap:7px}.set .st-head b{font-size:13px}}

.ycompare,.vkey{display:flex;align-items:center;gap:12px;color:var(--mute);font-size:13px;flex-wrap:wrap;margin-top:12px}
.ycompare{border-top:1px solid var(--rule);padding-top:12px}.ycompare span{flex:1;min-width:120px}.ycompare b{display:block;color:var(--ink);font-weight:550;font-size:19px;margin-top:5px}
.vkey span:before{content:'';display:inline-block;width:17px;border-top:2px solid currentColor;vertical-align:middle;margin-right:6px}.vkey span+span:before{border-top-style:dashed}
@media(min-width:1001px){.sheet{width:min(720px,85vw);max-height:90vh}.sheet .sbd{padding-inline:18px}.sheet .sbd>.sp{height:145px}}
`;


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

/** The V2 design of the panel, the standard: "classic", chosen per device in the settings, leaves the panel as it is. */
export const v2Look = (Base) => class extends Base {
  get _v2() { return localStorage.getItem(DESIGN_KEY) !== "classic"; }

  // V2 and phones have no choice of view: always the map. The stored choice stays for Classic on wider screens.
  get _view() {
    if (!this._phoneMq) (this._phoneMq = matchMedia("(max-width:600px)")).addEventListener("change", () => { if (this.shadowRoot?.querySelector("#map")) this._update(); });
    return this._phoneMq.matches || this._v2 ? "tiles" : this._flowView;
  }

  set _view(k) { this._flowView = k; }

  _setDesign(k) {
    localStorage.setItem(DESIGN_KEY, k === "v2" ? "v2" : "classic");
    this.shadowRoot.querySelectorAll("[data-design]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.design === (this._v2 ? "v2" : "classic")));
    if (this._v2) this._v2Setup();
    else this._v2Teardown();
    this.shadowRoot.querySelectorAll("[data-view]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.view === this._view));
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
    const x = this._vx = { time: false, ev: new Set(), ac: new AbortController() };
    const style = make("style", "", V2_STYLE);
    style.id = "v2css";

    // "Now": the key figures above the map, and the flag of the timeline.
    const bar = make("div", "vtoolbar"), metrics = x.metrics = make("div", "vmetrics");
    bar.append(metrics);
    bar.dataset.v2n = "";
    flow.insertBefore(bar, q("#map"));
    x.flag = button("now", "", "vflag");
    x.flag.dataset.v2n = "";
    q("#tlr").after(x.flag);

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

    root.append(style);
    root.addEventListener("click", (e) => this._v2Click(e), { signal: x.ac.signal });

    window.addEventListener("resize", () => this._v2Queue(), { signal: x.ac.signal });
    this.setAttribute("design", "v2");
    this._v2Queue();
  }

  _v2Teardown() {
    const x = this._vx;
    if (!x) return;
    this._vx = null;
    const root = this.shadowRoot;
    x.ac.abort();
    const tl = root.getElementById("tl"), flow = root.querySelector(".card.flow");
    if (tl && flow && tl.parentNode !== flow) flow.append(tl);
    if (x.time) { this._stopPlay(); this._idx = null; }
    root.querySelectorAll("[data-v2n],#v2css,#map .micro").forEach((el) => el.remove());
    root.querySelectorAll(".vactive").forEach((el) => el.classList.remove("vactive"));
    tl?.classList.remove("vlow");
    flow?.classList.remove("vsay");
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

  _v2Click(e) {
    const b = e.target.closest("[data-v2]"), x = this._vx;
    if (!b || !x) return;
    const act = b.dataset.v2, arg = b.dataset.arg;
    // Not a click "outside the sheet": the figure that opens it would close it again.
    e.stopPropagation();
    if (act === "now") {
      this._stopPlay();
      this._select(null);
      this.shadowRoot.getElementById("tlr").focus({ preventScroll: true });
    }
    else if (act === "tab") this._go(arg);
    else if (act === "ev") { if (!x.ev.delete(arg)) x.ev.add(arg); this._renderEvLog(); }
    else if (act === "open") { x.opener = arg; x.openerEl = b; this._openSheet(arg); }
    else if (act === "dw") this._dwOpen(arg, b);
    else if (act === "edit") {
      if (this._idx != null) { this._stopPlay(); this._select(null); }
      this._hmEditMode(true).then(() => this._v2Queue());
    }
    else if (act === "travel") {
      x.time = !x.time;
      if (!x.time) { this._stopPlay(); this._select(null); }
      this._v2Queue();
    }
  }

  _closeSheet(...args) {
    const x = this._vx, opener = this._sheetK && x?.opener === this._sheetK && x.opener;
    super._closeSheet(...args);
    if (!x) return;
    x.opener = null;
    if (opener && args[0] !== false) x.openerEl?.focus({ preventScroll: true });
  }

  async _hmEditMode(on) {
    await super._hmEditMode(on);
    const x = this._vx;
    if (!x) return;
    x.edit.hidden = !!this._hmEdit;
    if (!this._hmEdit && !x.tm.hidden) x.edit.focus({ preventScroll: true });
  }

  _select(i) {
    if (this._vx && this._tiles() && i != null) this._vx.time = true;
    super._select(i);
  }

  // A card is updated node by node: what V2 put into it steps aside first and comes back after.
  _put(el, html) {
    const x = this._vx;
    if (x && el._html != null && el._html !== html) {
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

  // The export of the charges: a quiet button beside the list's heading. With finished charges in
  // the period it asks which ones; without, only all charges are left and it says so itself.
  _v2Csv(r) {
    if (!r?.sessions.some((s) => !s.cur)) return `<button type="button" class="vcsv" data-evl="csv">${uiIcon("download", 16)}${t("evl.csv")}</button>`;
    const item = (k, label) => `<button type="button" class="xmi" data-evl="${k}" popovertarget="vcsvm" popovertargetaction="hide">${t(label)}</button>`;
    return `<button type="button" class="vcsv" popovertarget="vcsvm" aria-label="${t("v2.csv")}" title="${t("v2.csv")}">${uiIcon("download", 16)}CSV</button>`
      + `<div popover id="vcsvm" class="pop xmpop">${item("csvp", "v2.csvPeriod")}${item("csv", "v2.csvAll")}</div>`;
  }
  _evListHead(r) { return this._vx && r.sessions.length ? `<div class="vevh">${super._evListHead(r)}${this._v2Csv(r)}</div>` : super._evListHead(r); }
  _evListFoot(r) {
    if (!this._vx) return super._evListFoot(r);
    return r?.sessions.length ? "" : `<div class="vevh">${this._v2Csv(r)}</div>`;
  }

  // The charges as a table: one line each, the rest on a click. Over a year or more the newest month
  // stands open, the ones before it are lines with their sums that open the same way.
  _evList(r, f) {
    if (!this._vx || !r.sessions.length) return super._evList(r, f);
    const all = r.sessions, open = this._vx.ev, year = this._haNow().date.slice(0, 4), some = (k) => all.some((s) => s[k] != null);
    const soc = all.some((s) => s.soc_from != null && s.soc_to != null), gain = some("gain_eur");
    const ct = (v) => f.ct(v).replace("/kWh", "");
    const cls = (g) => (g == null || Math.abs(g) < 0.005 ? "mu" : g > 0 ? "up" : "dn");
    const vs = (g) => (g == null ? "–" : Math.abs(g) < 0.005 ? t("v2.evSame") : t(g > 0 ? "v2.evLess" : "v2.evMore", { x: this._money(Math.abs(g)) }));
    const btn = (key, cells, c = "") => `<button type="button" class="vr${c}" data-v2="ev" data-arg="${esc(key)}" aria-expanded="${open.has(key)}">${cells}${uiIcon("chev", 16)}</button>`;
    const nums = (kwh, price, cost, g) => `<span class="vn vw">${esc(f.kwh(kwh))}</span><span class="vn vw mu">${esc(ct(price))}</span>`
      + `<span class="vn"><b>${esc(cost)}</b><small class="${cls(g)}">${esc(g == null ? f.ct(price) : vs(g))}</small></span>${gain ? `<span class="vn vw ${cls(g)}">${esc(vs(g))}</span>` : ""}`;
    const row = (s) => {
      const key = `s${s.start}`, has = s.soc_from != null && s.soc_to != null, a = Math.round(s.soc_from), z = Math.round(s.soc_to);
      const own = s.kwh ? Math.max(0, Math.min(1, ((s.pv_kwh || 0) + (s.bat_kwh || 0)) / s.kwh)) : 0, lvl = has ? `${a} → ${z} %` : "";
      const cost = `${s.noprice_kwh ? "≥ " : ""}${this._money(s.cost_eur || 0)}`;
      const head = `<span class="vd"><b>${esc(f.date(s.start, { weekday: "short", day: "numeric", month: "numeric" }))}</b> <span class="mu">${esc(`${f.hm(s.start)}–${s.cur ? "" : f.hm(s.end || s.start)}`)}</span>`
        + (s.cur ? ` <span class="xlive">${esc(t(f.drawing ? "x.sess.live" : "x.sess.paused"))}</span>` : "") + (s.other ? ` <span class="xlive oth">${esc(t("x.other.name"))}</span>` : "")
        + (own >= 0.005 ? ` <span class="vown">${esc(`${f.pct(own)} ${t("evl.own")}`)}</span>` : "")
        + `<small>${esc([f.kwh(s.kwh || 0), lvl].filter(Boolean).join(" · "))}</small></span>`;
      const bar = soc ? `<span class="vlv vw">${has ? `<span>${esc(lvl)}</span><i aria-hidden="true"><i style="left:${a}%;width:${Math.max(1, z - a)}%"></i></i>` : ""}</span>` : "";
      let more = "";
      if (open.has(key)) {
        const mix = [["pv", "n.sun", s.pv_kwh], ["bat", "n.bat", s.bat_kwh], ["grid", "n.grid", s.grid_kwh]].filter((x) => x[2] >= 0.005 * s.kwh && x[2] > 0.005), sum = mix.reduce((n, x) => n + x[2], 0);
        const facts = [[t("v2.evDur"), s.minutes >= 0.5 ? this._dur(Math.round(s.minutes)) : ""],
          [t("v2.evMode"), s.mode === "hand" ? t("evl.hand") : s.mode ? t(`sched.st.${s.mode}`) : ""],
          [t("sched.goal"), s.goal == null ? "" : t(s.reached ? "v2.evGoalOk" : "v2.evGoalNo", { p: s.goal, got: z })],
          [t("v2.evPrice"), s.ct_kwh == null ? "" : f.ct(s.ct_kwh)],
          [t("v2.evTemp"), s.temp_c == null ? "" : `${(Math.round(s.temp_c) || 0).toLocaleString(f.lc)} °C`]].filter((x) => x[1]);
        more = `<div class="vdet">${facts.map(([k, v]) => `<span>${esc(k)}<b>${esc(v)}</b></span>`).join("")}`
          + (mix.length ? `<span>${esc(t("v2.evFrom"))}<b class="vmix">${mix.map(([c, k, v]) => `<span><i style="--c:var(--${c})"></i>${esc(`${t(k)} ${f.pct(v / sum)}`)}</span>`).join("")}</b></span>` : "") + "</div>";
      }
      return `<li>${btn(key, head + bar + nums(s.kwh || 0, s.ct_kwh, cost, s.gain_eur), s.cur ? " cur" : "")}${more}</li>`;
    };
    const groups = new Map(), byMonth = ["year", "all"].includes(this._evq?.unit) && all.length > 10;
    for (const s of all) { const k = byMonth ? this._haDate(s.start).slice(0, 7) : ""; groups.has(k) ? groups.get(k).push(s) : groups.set(k, [s]); }
    let out = "", first = true;
    for (const [k, list] of groups) {
      if (first) {
        const cut = list.length > 10 && !this._evAll ? 8 : list.length;
        out += list.slice(0, cut).map(row).join("");
        if (cut < list.length) out += `<li><button type="button" class="vmore" data-evl="more">${esc(t("v2.evRest", { n: list.length - cut }))}</button></li>`;
        first = false;
        continue;
      }
      const add = (n) => list.reduce((x, s) => x + (s[n] || 0), 0), kwh = add("kwh"), cost = add("cost_eur"), isOpen = open.has(`m${k}`);
      const name = f.date(list[0].start, { month: "long", ...(k.startsWith(year) ? {} : { year: "numeric" }) });
      out += `<li class="vmon">${btn(`m${k}`, `<span class="vd"><b>${esc(name)}</b> <span class="mu">${esc(t("evl.count", { n: list.length }))}</span><small>${esc(f.kwh(kwh))}</small></span>${soc ? '<span class="vw"></span>' : ""}`
        + nums(kwh, kwh ? cost / kwh * 100 : null, `${add("noprice_kwh") ? "≥ " : ""}${this._money(cost)}`, list.some((s) => s.gain_eur != null) ? add("gain_eur") : null))}${isOpen ? `<ul>${list.map(row).join("")}</ul>` : ""}</li>`;
    }
    const lab = `<div class="vr vlab" aria-hidden="true"><span>${esc(t("v2.evWhen"))}</span>${soc ? `<span>${esc(t("v2.evSoc"))}</span>` : ""}<span class="vn">${esc(t("v2.evKwh"))}</span><span class="vn">${esc(t("v2.evPer"))}</span><span class="vn">${esc(t("evl.cost"))}</span>${gain ? `<span class="vn">${esc(t("v2.evVs"))}</span>` : ""}<span></span></div>`;
    return `${this._evListHead(r)}<div class="vt${soc ? "" : " nosoc"}${gain ? "" : " nogain"}">${lab}<ul>${out}</ul></div>`;
  }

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
    if (!this._data?.snapshot) return this._v2Bars();
    const tiles = this._tiles(), atHome = this._tab === "", home = q("#hm"), tl = q("#tl"), flow = q(".card.flow");
    if (!tiles) x.time = false;
    else if (!atHome) this._stopPlay();
    this._v2Bars();
    x.car.hidden = !this._data.ev;
    x.travel.hidden = !this._hist;
    x.travel.setAttribute("aria-pressed", x.time);
    x.edit.hidden = !!this._hmEdit;
    if (tiles && tl.parentNode !== x.rail) x.rail.append(tl);
    if (!tiles && tl.parentNode !== flow) flow.append(tl);
    if (tiles && atHome && x.time) this._renderTimeline();
    const hour = tiles && atHome && this._idx != null ? this._hour() : null;
    if (hour) home.setAttribute("data-hour", t("v2.travelNote", { h: this._hourLabel(hour) }));
    else home.removeAttribute("data-hour");
    if (!tiles && atHome) this._v2Metrics();
    this._v2Decorate();
  }

  // The figures of the moment on one line, all equally wide: first the powers, then what it costs and the day.
  // On phones only consumption, solar and storage (the class "wide" marks the others).
  _v2Metrics() {
    const x = this._vx, d = this._shown, s = d?.snapshot, items = [], flow = this.shadowRoot.querySelector(".card.flow");
    // The sentence shows only where the figures cannot say it: nothing measured, or estimated.
    flow.classList.toggle("vsay", !s || s.house == null || !!s.estimated);
    if (s) {
      const val = (w) => (w == null ? "–" : this._fmt(w)), live = !d.hour;
      items.push({ label: t("v2.house"), value: val(s.house), k: "house" });
      if (live && this._liveState(this._data).gridNa) items.push({ label: t("n.grid"), value: t("offline"), k: "grid", wide: true });
      else items.push({ label: t(s.grid_export > 0 ? "n.feedIn" : "n.gridIn"), value: val(s.grid_export > 0 ? s.grid_export : s.grid_import), k: "grid", wide: true });
      if (this._data.sources?.pv?.length) items.push({ label: t("n.sun"), value: val(s.pv_total), k: "td:pv" });
      const stores = ["bat", "bal"].map((k) => this._station(k)).filter(Boolean);
      const way = (charge, out) => (charge ? "v2.charges" : out ? "v2.gives" : "v2.ready");
      if (stores.length === 1) {
        const [st] = stores;
        items.push({ label: t(way(s.battery_charge, s.battery_discharge), { name: st.k === "bat" ? t("n.bat") : st.label }), value: val(s.battery_charge || s.battery_discharge || 0), k: st.k });
      } else for (const st of stores) items.push({ label: t(way(st.state === "charging", st.state === "discharging"), { name: st.label }), value: st.na ? "–" : val(st.value), k: st.k });
      if (d.cost_rate != null) {
        const earns = d.cost_rate < 0;
        items.push({ label: t(earns ? "v2.earns" : live ? "kpi.costNow" : "v2.costs"), value: t("v2.perHour", { x: this._money(Math.abs(d.cost_rate)) }), k: "grid", wide: true, tip: live ? t(earns ? "hv.feedEarns" : "hv.costNow") : "" });
      }
      const own = this._hist?.totals?.today?.self_sufficiency;
      if (own != null) {
        const p = `${Math.round(own * 100)} %`;
        items.push({ label: t("v2.autarky"), value: p, tab: "bilanz", wide: true, tip: t("hv.ownToday"), aria: t("v2.autarkyAria", { p }) });
      }
    }
    const html = JSON.stringify(items);
    if (x.metrics.dataset.v === html) return;
    x.metrics.dataset.v = html;
    // The buttons stay where they are while their values tick, so focus stays on them.
    items.forEach(({ label, value, k, tab, wide, tip, aria }, i) => {
      let b = x.metrics.children[i];
      if (!b) { b = button("open", null, "vmetric"); b.append(make("span"), make("b")); x.metrics.append(b); }
      b.classList.toggle("wide", !!wide);
      b.dataset.v2 = tab ? "tab" : "open";
      b.dataset.arg = tab || k;
      if (tip) b.dataset.tip = tip; else delete b.dataset.tip;
      if (aria) b.setAttribute("aria-label", aria); else b.removeAttribute("aria-label");
      b.firstChild.textContent = label;
      b.lastChild.textContent = value;
    });
    while (x.metrics.children.length > items.length) x.metrics.lastChild.remove();
  }

  // The moment the page shows, as a flag at its bar; at another hour than now it leads back.
  _renderTimeline(...a) {
    super._renderTimeline(...a);
    const x = this._vx, strip = x?.flag.parentNode, h = this._hist;
    if (!strip || !h) return;
    const f = x.flag, live = this._idx == null || this._idx === h.now_index, w = strip.clientWidth;
    const all = this.shadowRoot.getElementById("tlo").textContent, label = w < 600 ? all.split(" · ")[0] : all; // no price where it is narrow
    strip.closest(".tl").classList.toggle("vlow", strip.offsetHeight < 90);
    f.disabled = live;
    f.textContent = live ? label : `${label} ✕`;
    if (live) f.removeAttribute("aria-label");
    else f.setAttribute("aria-label", `${all}, ${t("tl.back")}`);
    const at = ((this._idx ?? h.now_index) + 0.5) / h.hours.length * w;
    const left = Math.max(0, Math.min(w - f.offsetWidth, at - f.offsetWidth / 2));
    f.style.left = `${left}px`;
    // A day's name the flag would cut goes.
    for (const n of strip.querySelectorAll("#tlsvg text")) {
      const b = n.getBBox();
      if (b.x < left + f.offsetWidth + 3 && b.x + b.width > left - 3) n.remove();
    }
  }

  _v2Decorate() {
    const sheet = this.shadowRoot.querySelector(".sbd");
    if (!sheet) return;
    const plot = sheet.querySelector("[data-hv]");
    if (plot?.dataset.hv === "sheet" && !sheet.querySelector(".ycompare")) this._v2Yesterday(plot);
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
};
