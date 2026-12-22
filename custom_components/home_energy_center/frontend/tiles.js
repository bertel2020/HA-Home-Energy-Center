// The start page as tiles (beta, "Aufbau: Kacheln" in the look settings). Each tile is a short
// summary of what the panel already holds: the station model of the energy flow, the car's model,
// the house devices, the timeline and the tariff comparison. Nothing is worked out here that the
// tabs do not show already. A tile opens the existing sheet or tab until the detail frame follows.

const q = new URL(import.meta.url).search;
const { t } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon } = await import(new URL(`./ui.js${q}`, import.meta.url));
const { icon: tileIcon, spark, guessIcon } = await import(new URL(`./tile-map.js${q}`, import.meta.url));
const { carSummary } = await import(new URL(`./carplan.js${q}`, import.meta.url));
const { modeName } = await import(new URL(`./shared.js${q}`, import.meta.url));
const { tilesEdit, EDIT_STYLE } = await import(new URL(`./tiles-edit.js${q}`, import.meta.url));

export const HOME_STYLE = `
#hm{max-width:1400px;margin:0 auto;container-type:inline-size}
.hmhead{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 24px;margin:4px 0 14px}
.hmhead h2{flex:1 1 340px;margin:0;font-size:clamp(22px,2.6vw,30px);font-weight:600;letter-spacing:-.02em;line-height:1.2}
.hmhead h2 em{font-style:normal;color:color-mix(in srgb,var(--c) 75%,var(--ink))}
.hmhead .kpis{margin:0}
.hgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;grid-auto-flow:row dense}
.ht{position:relative;display:flex;flex-direction:column;gap:8px;min-width:0;padding:16px;border:1px solid var(--rule);border-radius:calc(var(--r) + 4px);background:var(--surface);box-shadow:var(--shadow);transition:border-color .15s,box-shadow .15s}
.ht.m,.ht.l{grid-column:span 2}.ht.l{grid-row:span 2}
/* Middle widths: six narrow columns, so two M tiles or one L and one S fill a row. */
@container (min-width:720px) and (max-width:1099px){.hgrid{grid-template-columns:repeat(6,minmax(0,1fr))}.ht.s{grid-column:span 2}.ht.m{grid-column:span 3}.ht.l{grid-column:span 4}.ht.m.wide{grid-column:1/-1}}
@container (max-width:719px){.hgrid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
@container (max-width:719px){.ht.l{grid-row:auto}.ht{padding:13px;gap:7px}}
.hto{position:absolute;inset:0;z-index:1;width:100%;padding:0;border:0;border-radius:inherit;background:none;cursor:pointer}
.hto:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ht:has(.hto:hover){border-color:var(--rule-strong);box-shadow:var(--lift)}
.hth{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;min-width:0}
.hti{flex:none;display:grid;place-items:center;width:30px;height:30px;border-radius:10px;color:color-mix(in srgb,var(--c) 80%,var(--ink));background:color-mix(in srgb,var(--c) 15%,var(--surface))}
.hti svg{width:17px;height:17px}
/* The title keeps its words whole where it can: the pill moves to a line of its own first. */
.htn{flex:1 1 auto;min-width:0;font-size:15px;font-weight:600;line-height:1.25;overflow-wrap:break-word;hyphens:auto;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.htp{flex:none;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:2px 8px;border-radius:99px;background:var(--surface-alt);color:var(--mute);font-size:12px;font-weight:500}
.htp.on{background:color-mix(in srgb,var(--c) 16%,var(--surface));color:color-mix(in srgb,var(--c) 55%,var(--ink))}
.htp.warn{background:var(--warn-soft);color:var(--warnc)}
.htp.bad{background:var(--danger-soft);color:var(--danger)}
.htv{font-size:28px;font-weight:600;letter-spacing:-.02em;line-height:1.1;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.htv small{font-size:15px;font-weight:400;letter-spacing:0;color:var(--mute)}
.hts{margin:0;font-size:13px;line-height:1.4;color:var(--mute)}
.hts.warn{color:var(--warnc)}.hts.bad{color:var(--danger)}
.ht.na{border-style:dashed;background:var(--surface-alt);box-shadow:none}.ht.na .htv{color:var(--faint)}
.ht.warn{border-color:color-mix(in srgb,var(--warnc) 40%,var(--rule))}.ht.bad{border-color:color-mix(in srgb,var(--danger) 45%,var(--rule))}
.htz{min-height:0}.htz svg{display:block;width:100%;height:36px;overflow:visible}
.htbar{display:flex;gap:2px;height:8px;overflow:hidden;border-radius:4px;background:var(--surface-alt)}.htbar i{background:var(--c)}
.htgoal{position:relative;height:9px;border-radius:5px;background:var(--surface-alt)}
.htgoal u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--mute)}.htgoal i,.htgoal b{position:absolute;top:0;bottom:0}.htgoal i{left:0;border-radius:5px;background:var(--c)}
.htgoal b{background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--c) 40%,transparent) 0 4px,transparent 4px 8px)}
.htr{position:relative;z-index:2;display:grid;grid-template-columns:minmax(0,10em) minmax(40px,1fr) 5.2em;gap:12px;align-items:center;width:100%;min-height:32px;padding:3px 0;border:0;border-radius:6px;background:none;color:var(--ink);font:inherit;font-size:13px;text-align:left;cursor:pointer}
.htr:hover .n{color:var(--ink);text-decoration:underline}.htr:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.htr .n{overflow:hidden;color:var(--mute);text-overflow:ellipsis;white-space:nowrap}
.htr .b{height:7px;border-radius:4px;background:var(--surface-alt)}.htr .b i{display:block;height:100%;border-radius:4px;background:var(--c)}
.htr .v{text-align:right;font-weight:500;font-variant-numeric:tabular-nums}
.htl{display:flex;flex-direction:column;gap:6px;margin:0;padding:0;list-style:none;font-size:13px}
.htl li{display:flex;flex-wrap:wrap;gap:0 10px;min-width:0}.htl b{flex:none;min-width:6.4em;font-weight:600;white-space:nowrap}.htl span{flex:1 1 12em;min-width:0;color:var(--mute)}
.htl .bad{color:var(--danger)}
.htsay{margin:0;font-size:20px;font-weight:600;letter-spacing:-.01em;line-height:1.25;overflow-wrap:anywhere}.htsay.bad{color:var(--danger)}.htsay.warn{color:var(--warnc)}
.htd{margin:0;padding:0;list-style:none;font-size:14px}
.htd li{display:flex;gap:12px;justify-content:space-between;padding:7px 0;border-top:1px solid var(--rule)}.htd li:first-child{border-top:0}
.htd span{min-width:0;overflow-wrap:anywhere}.htd span:last-child{color:var(--mute);text-align:right}.htd .bad{color:var(--danger)}
.htlg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--mute)}.htlg i{display:inline-block;width:9px;height:9px;margin-right:6px;border-radius:3px;background:var(--c)}
.htax{position:relative;height:17px;font-size:12px;line-height:17px;color:var(--faint);font-variant-numeric:tabular-nums}
.htax span{position:absolute;transform:translateX(-50%);white-space:nowrap}.htax span.a{transform:none}
.htpl{display:block;width:100%;height:58px;overflow:visible}
.hcols{display:flex;align-items:flex-end;gap:2px;height:72px}.hcols div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:1px;height:100%}.hcols i{display:block;border-radius:2px 2px 0 0}
.hcols .fc{opacity:.45}
.ht.l .hcols{flex:1 1 92px;height:auto;min-height:92px;max-height:190px;margin-top:auto}
.hflow{display:grid;grid-template-columns:minmax(0,.85fr) auto minmax(0,1.15fr);gap:14px 12px;align-items:center}
.hflow ul{margin:0;padding:0;list-style:none}.hflow h3{margin:0 0 4px;padding:0 6px;font-size:12px;font-weight:500;color:var(--faint)}
.hfr{position:relative;z-index:2;display:flex;align-items:center;gap:9px;width:100%;min-height:36px;padding:0 6px;border:0;border-radius:8px;background:none;color:var(--ink);font:inherit;font-size:14px;text-align:left;cursor:pointer}
.hfr:hover{background:var(--surface-alt)}.hfr:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.hfr i{flex:none;width:9px;height:9px;border-radius:3px;background:var(--c)}
.hfr span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hfr b{font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.off>.hfr{color:var(--faint)}.off>.hfr i{opacity:.4}
.hhub{display:grid;place-items:center;width:112px;height:112px;border-radius:50%;background:radial-gradient(closest-side,var(--surface) 87%,transparent 88%),var(--mix,var(--rule));text-align:center}
.hhub b{display:block;font-size:24px;font-weight:600;letter-spacing:-.02em;line-height:1.1;font-variant-numeric:tabular-nums}.hhub small{font-size:12px;color:var(--mute)}
/* On a phone the headline above already names the figure of the ring. */
@container (max-width:719px){.ht.l .hcols{flex:none;height:72px;min-height:0}.htv{font-size:23px}.hhub{display:none}.hflow{grid-template-columns:minmax(0,1fr);gap:8px}.htr{grid-template-columns:minmax(0,8em) minmax(30px,1fr) 4.8em}}
.hq{position:relative;z-index:2;display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;margin-top:auto;padding-top:8px;border-top:1px solid var(--rule)}
.hq+.hq{margin-top:0}
.hq>span{flex:1 1 6em;min-width:0;font-size:13px;font-weight:500;color:var(--mute)}
.hq .sw{position:relative;flex:none;width:52px;height:44px;margin:-6px -4px -6px 0;padding:0;border:0;background:none;cursor:pointer}
.hq .sw::before{content:"";position:absolute;left:4px;top:9px;width:44px;height:26px;border-radius:99px;background:var(--rule-strong);transition:background .15s}
.hq .sw::after{content:"";position:absolute;left:7px;top:12px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);transition:transform .15s}
.hq .sw[aria-checked=true]::before{background:var(--accent)}.hq .sw[aria-checked=true]::after{transform:translateX(18px)}
.hq .sw:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:12px}
.hseg{position:relative;z-index:2;display:flex;gap:4px;margin-top:auto;padding:3px;border-radius:12px;background:var(--surface-alt)}
.hseg button{flex:1 1 0;min-width:0;min-height:40px;padding:0 8px;border:0;border-radius:9px;background:none;color:var(--mute);font:inherit;font-size:13px;font-weight:600;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hseg button:hover{color:var(--ink)}
.hseg button[aria-pressed=true]{background:var(--surface);color:color-mix(in srgb,var(--c) 60%,var(--ink));box-shadow:0 1px 2px rgba(0,0,0,.12)}
.hseg button:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.hseg button:disabled{cursor:default;opacity:.55}
@media (prefers-reduced-motion:reduce){.ht,.hq .sw::before,.hq .sw::after{transition:none}}
${EDIT_STYLE}`;

const pct = (v) => `${Math.round(v)} %`;
// Kachel icons from the flow tiles, a few more from the UI set.
const UI_ICONS = new Set(["clock", "euro", "history", "tip", "leaf", "bolt"]);
const ico = (k) => (UI_ICONS.has(k) ? uiIcon(k, 17) : tileIcon(k));

// One tile. open: what a click does, as data attributes of the button over the whole tile.
function tile({ size = "s", c = "accent", ic, title, pill = "", tone = "", value = "", unit = "", sub = "", subTone = "", viz = "", open = null, label = "", state = "", quick = "" }) {
  const attrs = open ? Object.entries(open).filter(([, v]) => v != null).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("") : "";
  const name = [title, pill, value && `${value}${unit ? ` ${unit}` : ""}`, label || sub].filter(Boolean).join(", ");
  return `<article class="ht ${size}${state ? ` ${state}` : ""}" style="--c:var(--${c})">`
    + (open ? `<button type="button" class="hto"${attrs} aria-label="${esc(name)}"></button>` : "")
    + `<div class="hth"><span class="hti">${ico(ic)}</span><span class="htn">${esc(title)}</span>${pill ? `<span class="htp ${tone}">${esc(pill)}</span>` : ""}</div>`
    + (value !== "" ? `<div class="htv">${esc(value)}${unit ? ` <small>${esc(unit)}</small>` : ""}</div>` : "")
    + viz
    + (sub ? `<p class="hts${subTone ? ` ${subTone}` : ""}">${esc(sub)}</p>` : "")
    + quick
    + "</article>";
}

// A quick switch at the foot of a tile, through the panel's own actions (data-act, data-on).
const qsw = (text, label, on, act, data = "") => `<div class="hq"><span aria-hidden="true">${esc(text)}</span><button type="button" class="sw" role="switch" aria-checked="${on}" aria-label="${esc(label)}" data-act="${act}"${data}></button></div>`;
// The automation of the house (battery, devices on surplus, heat pump): on and off, for admins.
const qhouse = (part, on, title) => qsw(t("home.auto"), `${t("home.auto")}, ${title}`, on, `house-${part}`, ` data-on="${on ? "" : "1"}"`);

// A level as a bar: what is there, hatched up to the goal, a mark at the reserve.
const level = (v, { goal = null, mark = null } = {}) => { const p = Math.max(0, Math.min(100, v)); return `<div class="htgoal" aria-hidden="true"><i style="width:${p}%"></i>${goal != null && goal > p ? `<b style="left:${p}%;width:${Math.min(100, goal) - p}%"></b>` : ""}${mark != null ? `<u style="left:${mark}%"></u>` : ""}</div>`; };
const varies = (list) => { const known = list.filter((x) => x != null); return known.length > 3 && Math.max(...known) - Math.min(...known) > 0.005; };

export const tilesHome = (Base) => class extends tilesEdit(Base) {
  // The whole start page: the sentence on top, then the tiles. Each figure stands in one place only.
  _renderHome() {
    // A tile being dragged was moved in the DOM by hand; the render waits for the drop.
    if (this._hmDrag?.on) { this._hmLate = true; return; }
    const box = this.shadowRoot.getElementById("hm"), d = this._data, v = this._shown || d;
    const s = v?.snapshot;
    if (!s) { this._put(box, v?.hour ? `<p class="card">${esc(t("noValues"))}</p>` : ""); return; }
    if (!this._hmC) { this._pgLoad(); return; } // draws once the stored pages are here
    // The sheets read the station model; the map builds it only while it shows.
    const model = this._model = this._stations(this.clientWidth < 640, true);
    const { gridNa, stale } = this._liveState(d);
    const kind = (this._v2 && v.hour?.kind) || "live";
    const hl = this._headline(s, kind), page = this._pg();
    const head = page ? `<h2 class="sr">${esc(page.name)}</h2>` : `<div class="hmhead"><h2>${esc(hl.text).replace(/\u0001(.*?)\u0002/g, `<em style="--c:var(--${hl.c})">$1</em>`)}</h2><ul class="kpis">${this._kpis(v, gridNa, kind, false)}</ul></div>`;
    const bad = (d.checks || []).filter((c) => (c.level === "warn" || c.level === "error") && c.id !== "grid_off");
    const banner = (stale ? `<div class="banner" role="status"><span><strong>${esc(t("banner.title"))}</strong> ${esc(t(s.estimated ? "banner.est" : "banner.none"))}</span></div>` : "")
      + (bad.length ? `<div class="banner" role="status"><span>${esc(t("chk.banner", { n: bad.length }))}</span><button type="button" class="lnk" data-act="notices">${esc(t("chk.open"))}</button></div>` : "");
    if (this._tarDue?.()) this._loadTariff();
    // Each tile with a stable id: the pages, order and size chosen in "Anpassen" hang on it.
    // Those from "src:pv0" on are not on Start at first (tiles-edit.js, OFF): another tile or its details say the same.
    const src = model.sources.map((st) => [`src:${st.k}`, st]), store = ([, st]) => st.k === "bal" || st.k === "bat";
    this._put(box, head + banner + this._hmGrid([
      ["flow", this._hmFlow(model, s)], ...src.filter(store).map(([id, st]) => [id, this._hmStorage(st)]),
      ["apl", this._hmDevices()], ...this._hmCars(), ["ahead", this._hmAhead()], ["today", this._hmToday()],
      ...src.filter((x) => !store(x)).map(([id, st]) => [id, this._hmSource(st)]), ["use", this._hmUse(model)],
      ["hp", this._hmHeatPump()], ["surplus", this._hmSurplus()], ["next", this._hmNext()], ["price", this._hmPrice()], ["tariff", this._hmTariff()], ["charged", this._hmCharged()],
    ]));
    this._hmFill();
  }

  // A tile with only empty cells to its right in its row (a wide tile did not fit beside it, or a
  // section ends early) stretches to the grid's edge, so no hole is left. The order stays as chosen.
  // While arranging the grid stays as it is: dragging and moving work on the real cells.
  _hmFill() {
    const box = this.shadowRoot.getElementById("hm");
    if (!box || box.hidden) return;
    box._fillW = box.clientWidth;
    for (const g of box.querySelectorAll(".hgrid")) {
      const items = [...g.children];
      items.forEach((el) => { el.style.gridColumn = el.style.gridRow = ""; });
      if (this._hmEdit) continue;
      const gr = g.getBoundingClientRect(), cs = getComputedStyle(g);
      const cols = cs.gridTemplateColumns.split(" ").length, gap = parseFloat(cs.columnGap) || 0;
      const cw = (gr.width - gap * (cols - 1)) / cols;
      if (!gr.width || cols < 2) continue;
      const rects = items.map((el) => el.getBoundingClientRect());
      items.forEach((el, i) => {
        const r = rects[i];
        // Beside a tile over two rows with nothing below: as tall as that one.
        const row = Math.max(...rects.filter((o) => Math.abs(o.top - r.top) < 2).map((o) => o.bottom));
        if (row - r.bottom > gap + 1 && !rects.some((o) => o.top >= r.bottom - 1 && o.top < row - 1 && o.left < r.right - 1 && o.right > r.left + 1)) el.style.gridRow = "span 2";
        if (gr.right - r.right < cw / 2) return;
        if (rects.some((o, j) => j !== i && o.left >= r.right - 1 && o.top < r.bottom - 1 && o.bottom > r.top + 1)) return;
        el.style.gridColumn = `${Math.round((r.left - gr.left) / (cw + gap)) + 1} / -1`;
      });
    }
  }

  // Energy flow: where the house's power comes from now and where it goes, then today by the hour.
  // A storage shows only while it takes part. The smaller consumers, the unnamed and the unmetered
  // ones are one row. "More" and "rest" carry the text colour (white in dark mode): neutral grey.
  _hmFlow(model, s) {
    const spk = (k, c) => {
      const series = this._v2 && this._station(k)?.series;
      return series ? spark(series, c === "ink" ? "mute" : c, true, false, `s:${k}`) : "";
    };
    const row = ({ k, c, label, w, na }) => `<li${w > 0 ? "" : ' class="off"'}><button type="button" class="hfr" data-act="ahead" data-k="${esc(k)}" aria-haspopup="dialog" style="--c:var(--${c === "ink" ? "mute" : c})"><i></i><span>${esc(label)}</span>${spk(k, c)}<b>${na ? "–" : esc(this._fmt(w))}</b></button></li>`;
    const list = (title, rows) => `<div><h3>${esc(title)}</h3><ul>${rows.map(row).join("")}</ul></div>`;
    const of = (st) => ({ k: st.k, c: st.c === "bat-in" ? "bat" : st.c, label: st.k === "grid" && st.dir === "out" ? t("n.feedIn") : st.label, w: st.flow ?? st.value, na: st.na });
    const src = model.sources.map((st) => ({ ...of(st), out: st.dir === "out", store: st.k === "bat" || st.k === "bal" }));
    const from = src.filter((x) => !x.out && (!x.store || x.w >= 1)), out = src.filter((x) => x.out && x.w >= 1);
    const named = model.consumers.filter((c) => c.k !== "more" && c.k !== "rest" && c.value >= 1).sort((a, b) => b.value - a.value);
    const lump = model.consumers.filter((c) => c.k === "more" || c.k === "rest"), keep = Math.max(2, 4 - out.length);
    const small = [...named.slice(keep), ...lump], w = small.reduce((a, c) => a + c.value, 0);
    const n = small.reduce((a, c) => a + (c.k === "rest" ? 0 : c.members?.length || 1), 0);
    const to = [...out, ...named.slice(0, keep).map(of)].sort((a, b) => b.w - a.w);
    if (w >= 1) to.push({ k: "house", c: "mute", label: n ? t("home.others", { n }) : t("n.rest"), w });
    let at = 0;
    const m = s.mix || {}, mix = [["pv", m.sun], ["bat", m.battery], ["grid", m.grid]].filter(([, x]) => x > 0).map(([c, x]) => `var(--${c}) ${(at * 100).toFixed(1)}% ${((at += x) * 100).toFixed(1)}%`);
    const total = this._fmt(s.house), [num, unit = ""] = total.split(" ");
    const viz = `<div class="hflow">${list(t("home.from"), from)}<div class="hhub"${mix.length ? ` style="--mix:conic-gradient(${mix.join(",")})"` : ""}><div><b>${esc(num)}</b><small>${esc(t("home.inHouse", { u: unit }))}</small></div></div>${list(t("home.to"), to)}</div>` + this._hmDayCols();
    return tile({ size: "l", c: "accent", ic: "house", title: t("flow.title"), viz, open: { act: "ahead", k: "house" }, label: total });
  }

  // The home battery or the balcony storage: how full it is and, in one sentence, what it does or
  // does next. Its control is in the details.
  _hmStorage(st) {
    if (st.soc == null) return this._hmSource(st);
    const hb = st.k === "bat" ? this._data.house?.battery : null, bank = this._data.sources?.[st.k === "bat" ? "battery" : "balcony"]?.bank;
    const w = this._fmt(st.value), plan = hb?.on && (hb.plan || [])[0];
    let sub = "", subTone = "";
    if (hb?.foreign?.length) { sub = t("house.bat.foreign"); subTone = "warn"; }
    else if (bank?.foreign) { sub = t("home.st.paused"); subTone = "warn"; }
    else if (st.na) { sub = t("offline"); subTone = "warn"; }
    else if (st.state === "charging") {
      const h = this._hist, H = h?.hours || [], key = st.k === "bat" ? "battery_soc" : "bank_soc";
      const full = st.soc < 98 ? H.find((e, i) => i > h.now_index && this._dayKey(e.day) === "today" && e[key] >= 98) : null;
      sub = t("home.st.charging", { w, full: full ? t("hour", { h: (full.hour + 1) % 24 }) : "" });
    } else if (st.state === "discharging") sub = t("home.st.gives", { w });
    else if (plan) sub = t("home.batPlan", { at: this._hm(plan.t) });
    else if (hb?.on && hb.locked) sub = t(hb.held ? "house.bat.held" : "house.bat.locked", { t: hb.held ? this._hm(hb.held) : "" });
    else sub = t(st.reserve != null && st.soc <= st.reserve + 0.5 ? "home.st.reserve" : st.soc >= 99.5 ? "home.st.full" : "home.st.rest");
    return tile({ c: st.c === "bat-in" ? "bat" : st.c, ic: st.icon, title: st.label, value: pct(st.soc), viz: level(st.soc, { mark: st.reserve }) + (this._v2 && st.series ? `<span class="vsoc">${spark(st.series, "bat", true, false, `s:${st.k}`)}</span>` : ""), sub, subTone, state: subTone, open: { act: "dw", k: st.k } });
  }

  // A source on its own: a PV system, the grid or a storage without a charge level.
  _hmSource(st) {
    const [n, u] = st.na ? ["–", ""] : this._fmt(st.value).split(" ");
    const on = st.state === "charging" || st.state === "discharging" || st.state === "on" || (st.k === "grid" && st.value > 0);
    return tile({ c: st.c === "bat-in" ? "bat" : st.c, ic: st.icon, title: st.label, pill: st.pill, tone: st.na ? "warn" : on ? "on" : "", value: n, unit: u, sub: st.sub || "",
      viz: st.series ? `<div class="htz">${spark(st.series, st.c, true)}</div>` : "", state: st.na ? "na" : "", open: st.k === "bat" || st.k === "bal" ? { act: "dw", k: st.k } : { act: "ahead", k: st.k } });
  }

  // The biggest consumers now, each opening its own sheet; the cars have tiles of their own.
  _hmUse(model) {
    const list = model.consumers.filter((c) => c.c !== "ev").sort((a, b) => b.value - a.value).slice(0, 5);
    if (!list.length) return "";
    const max = Math.max(1, ...list.map((c) => c.value)), house = this._data.snapshot.house;
    const rows = list.map((c) => `<button type="button" class="htr" data-act="ahead" data-k="${esc(c.k)}" style="--c:var(--use)"><span class="n">${esc(c.label)}</span><span class="b"><i style="width:${Math.round(c.value / max * 100)}%"></i></span><span class="v">${c.na ? "–" : esc(this._fmt(c.value))}</span></button>`).join("");
    return `<article class="ht m" style="--c:var(--use)"><div class="hth"><span class="hti">${tileIcon("house")}</span><span class="htn">${esc(t("n.consumers"))}</span>${house != null ? `<span class="htp">${esc(this._fmt(house))}</span>` : ""}</div><div>${rows}</div></article>`;
  }

  // Each car with its wallbox, as [id, html]: charge level now and at the next departure, what the plan does.
  _hmCars() {
    const many = !!this._raw?.evs;
    return this._cars().map((ev) => {
      // The car model reads this._data.ev: each car in turn, then the live data as it was.
      const keep = this._data;
      let sum = null;
      if (ev.schedule) { this._data = { ...keep, ev }; try { sum = carSummary(this); } finally { this._data = keep; } }
      const m = sum?.m;
      const title = many ? this._boxName(ev) : ev.name || t("n.car");
      // Only what the figure, the sentence and the switch below do not say: a fault, steered by hand.
      const pill = sum?.note || (sum?.hand ? t("home.carHand", { m: sum.hand }) : ""), tone = sum?.note ? "bad" : "warn";
      const goal = m?.nx && m.goal != null ? m.goal : null, soc = ev.soc;
      const viz = soc != null ? level(soc, { goal }) : "", sub = this._hmCarSays(ev, sum, goal);
      return [`car:${ev.box || ""}`, tile({ size: "m", c: "ev", ic: "car", title, pill, tone, value: soc != null ? pct(soc) : "–", sub, viz, state: sum?.note ? "bad" : "", quick: this._hmCarQuick(ev, m, title),
        open: { act: "dw", k: "car", wb: many ? ev.box || "" : null } })];
    });
  }

  // One sentence on the car: not here, charging, when it will charge, else what the plan says.
  _hmCarSays(ev, sum, goal) {
    if (ev.connected === false) return `${t("home.unplugged")}.`;
    const m = sum?.m, plan = m?.plan, w0 = m?.wins?.[0];
    const p = goal == null ? "" : pct(plan && !plan.feasible ? m.reach(plan) ?? goal : goal);
    if (ev.w > 0) return t("home.carNow", { w: this._fmt(ev.w), p, at: plan?.last_end ? this._hm(plan.last_end) : "" });
    if (sum?.st?.tone === "wait" && w0 && plan?.last_end) return t("home.carPlan", { from: this._hm(w0.from), at: this._hm(plan.last_end), p });
    return sum?.hand || !sum?.st ? sum?.head || t("st.plugged") : [sum.st.head, sum.st.sub].filter(Boolean).join(" ");
  }

  // How the car charges, as one switch: the plan's ways (off, smart, now), or without the automation
  // the wallbox's own modes. Only for admins; the details explain the rest.
  _hmCarQuick(ev, m, title) {
    if (!this._hass?.user?.is_admin) return "";
    const wb = ` data-wb="${esc(ev.box || "")}"`;
    const seg = (act, list, on, name) => `<div class="hseg" role="group" aria-label="${esc(`${t("x.how")}, ${title}`)}">`
      + list.map((k) => `<button type="button" data-act="${act}" data-k="${esc(k)}"${wb} aria-pressed="${k === on}">${esc(name(k))}</button>`).join("") + "</div>";
    if (m?.canOff) return seg("hm-car", ["off", ...m.opts], m.chosen, (k) => t(`x.st.${k}`));
    const modes = ev.mode_options || [];
    return modes.length ? seg("hm-mode", modes, ev.mode, modeName) : "";
  }

  // A quick action of a car tile: the car is the one of the tile's wallbox, wherever the Auto tab stands.
  async _hmCarAct(a, k, wb) {
    const ev = this._cars().find((e) => (e.box || "") === (wb || ""));
    if (!ev) return;
    if (a === "hm-mode") { this._carMode(ev, k, ev); return; }
    const change = await this._carChoice(ev.schedule, k);
    if (change) this._evWs({ type: "home_energy_center/ev_schedule", ...change }, ev)
      .then(() => this._toast(t("sched.saved")), (e) => this._toast(t("car.failed", { e: e?.message || e }), true));
  }

  _hmHeatPump() {
    const p = this._data.house?.heat_pump;
    if (!p) return "";
    const today = (list) => (list || []).filter((x) => this._sameDay(new Date(x), new Date()));
    const hourOf = (x) => Number(x.toLocaleString("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: this._haTz() }));
    const span = (list) => { const h = list.map((x) => new Date(x)).sort((a, b) => a - b); return h.length ? t("ahead.hours", { a: hourOf(h[0]), b: (hourOf(h[h.length - 1]) + 1) % 24 }) : ""; };
    const parts = p.on ? [today(p.cheap).length ? t("home.hpCheap", { s: span(today(p.cheap)) }) : "", today(p.dear).length ? t("home.hpDear", { s: span(today(p.dear)) }) : ""].filter(Boolean) : [];
    return tile({ c: "use", ic: "heatpump", title: t("house.hp.title"), pill: t(p.on ? "house.on" : "house.off"), tone: p.on ? "on" : "",
      quick: this._hass?.user?.is_admin ? qhouse("heat_pump", !!p.on, t("house.hp.title")) : "",
      sub: p.foreign?.length ? t("house.hp.foreign") : [p.on ? t(`house.hp.s${p.state}`) : t("house.hp.offText"), ...parts].join(" · ").replace(". · ", " · "), subTone: p.foreign?.length ? "warn" : "",
      open: { act: "dw", k: "apl" } });
  }

  // Everything that is switched in the house: a trouble first, then what each does next. The
  // switches of the automation are in the details.
  _hmDevices() {
    const list = this._data.appliances || [], hp = this._data.house?.heat_pump, dv = this._data.house?.devices;
    if (!list.length && !hp && !dv?.items?.length) return "";
    const failed = list.filter((x) => x.state === "failed"), due = list.filter((x) => x.state === "due");
    const one = failed.length === 1 ? failed[0] : !failed.length && due.length === 1 ? due[0] : null; // named on top, not again below
    const outside = !!hp?.foreign?.length;
    const [say, tone] = failed.length ? [failed.length === 1 ? t("home.dev.failed", { name: failed[0].name }) : t("home.problems", { n: failed.length }), "bad"]
      : due.length ? [due.length === 1 ? t("home.dev.due", { name: due[0].name }) : t("home.dev.dueN", { n: due.length }), "warn"]
      : outside ? [t("home.dev.outside"), "warn"] : [t("home.dev.ok"), ""];
    const rank = (x) => ({ failed: 0, due: 1, starting: 2, running: 3, planned: 4 })[x.state] ?? 5;
    const rows = list.filter((x) => x !== one).sort((a, b) => rank(a) - rank(b)).slice(0, 2)
      .map((x) => [x.name, x.state === "planned" && x.start_at ? t("home.dev.starts", { at: this._hm(x.start_at) }) : x.state === "off" ? t("home.dev.none") : t(`ap.st.${x.state}`), x.state === "failed"]);
    if (hp) rows.push([t("house.hp.title"), outside ? t("home.dev.byOther") : hp.on ? t(`house.hp.s${hp.state}`).replace(/\.$/, "") : t("house.off")]);
    if (dv?.items?.length) {
      const names = dv.items.map((x) => x.name);
      // V2 names each device with its state and the power it asks for.
      if (this._v2 && names.length <= 2 && dv.on) for (const x of dv.items) rows.push([x.name, x.on ? `${t("v2.devOn")} · ${this._fmt(x.need_w)}` : t("v2.devOff")]);
      if (!(this._v2 && names.length <= 2 && dv.on)) rows.push([names.length > 2 ? t("house.dev.title") : names.join(", "), dv.on ? t("home.ofOn", { a: dv.items.filter((x) => x.on).length, b: names.length }) : t("house.off")]);
    }
    const viz = `<p class="htsay ${tone}">${esc(say)}</p>` + (rows.length ? `<ul class="htd">${rows.map(([a, b, bad]) => `<li><span>${esc(a)}</span><span${bad ? ' class="bad"' : ""}>${esc(b)}</span></li>`).join("")}</ul>` : "");
    return tile({ size: "m", c: "dev", ic: list.length ? guessIcon(list[0].icon, list[0].name) : "plug", title: t("ap.title"), viz, state: `wide${tone === "bad" ? " bad" : ""}`, open: { act: "dw", k: "apl" }, label: [say, ...rows.map(([a, b]) => `${a} ${b}`)].join(", ") });
  }

  _hmSurplus() {
    const dv = this._data.house?.devices;
    if (!dv?.items?.length) return "";
    const on = dv.items.filter((x) => x.on).length;
    return tile({ c: "dev", ic: "plug", title: t("house.dev.title"), pill: t(dv.on ? "house.on" : "house.off"), tone: dv.on ? "on" : "",
      quick: this._hass?.user?.is_admin ? qhouse("devices", !!dv.on, t("house.dev.title")) : "",
      value: t("home.ofOn", { a: on, b: dv.items.length }), sub: dv.items.map((x) => x.name).join(", "), open: { act: "dw", k: "apl" } });
  }

  // Today's hours as columns by source, measured and then expected.
  _hmDayCols() {
    const h = this._hist;
    if (!h?.hours) return "";
    const now = h.hours[h.now_index], rows = h.hours.filter((e) => this._dayKey(e.day) === "today");
    const parts = rows.map((e) => { const s = e === now ? this._data.snapshot : e.snapshot; return s ? [s.pv_to_house || 0, s.battery_to_house || 0, s.grid_to_house || 0] : [0, 0, 0]; });
    const max = Math.max(1, ...parts.map((p) => p[0] + p[1] + p[2]));
    const col = (p, fc) => `<div${fc ? ' class="fc"' : ""}>${[["pv", p[0]], ["bat", p[1]], ["grid", p[2]]].filter(([, w]) => w > 0).map(([c, w]) => `<i style="height:${(w / max * 100).toFixed(1)}%;background:var(--${c})"></i>`).join("")}</div>`;
    return `<div class="hcols" aria-hidden="true">${parts.map((p, i) => col(p, rows[i].kind === "forecast")).join("")}</div>${this._hmAxis(rows)}`;
  }

  // The hours under a chart, every six; live: the first one is now.
  _hmAxis(rows, live = false) {
    const at = rows.map((e, i) => [e.hour, i]).filter(([h, i]) => h % 6 === 0 && (!live || i > 4) && i < rows.length - 1);
    const lab = (i, text) => `<span${i ? "" : ' class="a"'} style="left:${(i / rows.length * 100).toFixed(1)}%">${esc(text)}</span>`;
    return `<div class="htax" aria-hidden="true">${live ? lab(0, t("now")) : ""}${at.map(([h, i]) => lab(i, t("hour", { h }))).join("")}</div>`;
  }

  // From now to the end of tomorrow: the price with its cheapest hours over the expected sun. With
  // a fixed price the sun alone, and tomorrow's sum as the figure.
  _hmAhead() {
    const h = this._hist;
    if (!h?.hours) return "";
    const ni = h.now_index, rows = h.hours.slice(ni, ni + 36), n = rows.length, tom = h.forecast?.tomorrow_pv_kwh;
    const pk = h.price_curve?.key || "price", vals = rows.map((e) => e[pk] ?? null), dyn = this._data.price != null && varies(vals), ch = dyn ? h.price_curve?.cheap : null;
    const sun = rows.map((e, i) => (i ? e.snapshot : this._data.snapshot)?.pv_total || 0), top = Math.max(...sun);
    if (!dyn && !(top > 0) && tom == null) return "";
    const X = (i) => (i / n * 100).toFixed(2), high = dyn ? 18 : 54;
    let svg = "";
    if (ch && ch.end > ni) { const a = Math.max(0, ch.start - ni), b = Math.min(n, ch.end - ni); svg += `<rect x="${X(a)}" y="0" width="${X(b - a)}" height="58" fill="var(--ok)" opacity=".15"/>`; }
    if (top > 0) svg += sun.map((w, i) => (w > 0 ? `<rect x="${(i / n * 100 + 8 / n).toFixed(2)}" y="${(58 - w / top * high).toFixed(1)}" width="${(84 / n).toFixed(2)}" height="${(w / top * high).toFixed(1)}" fill="var(--pv)" opacity=".75"/>` : "")).join("");
    if (dyn) {
      const known = vals.filter((x) => x != null), lo = Math.min(...known), hi = Math.max(...known);
      // A price holds for its hour: steps, as in the timeline.
      svg += `<path d="${vals.map((x, i) => (x == null ? "" : `${i && vals[i - 1] != null ? "L" : "M"}${X(i)},${(34 - (x - lo) / (hi - lo) * 31).toFixed(1)}H${X(i + 1)}`)).join("")}" fill="none" stroke="var(--grid)" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    }
    const viz = `<svg class="htpl" viewBox="0 0 100 58" preserveAspectRatio="none" aria-hidden="true">${svg}</svg>${this._hmAxis(rows, true)}`;
    const cheap = ch && h.hours[ch.start] ? t("home.cheapest", { day: t(`dayl.${this._dayKey(h.hours[ch.start].day)}`), span: t("plan.span", { a: h.hours[ch.start].hour, b: (h.hours[ch.end - 1].hour + 1) % 24 }), ct: this._ct(ch.avg) }) : "";
    const [num, ...unit] = dyn ? this._ct(this._data.price).split(" ") : tom != null ? this._kwh(tom).split(" ") : [""];
    return tile({ size: "m", c: dyn ? "grid" : "pv", ic: "sun", title: t("ahead.title"), value: num, unit: num && `${unit.join(" ")} ${dyn ? t("now") : t("home.sunTomorrow")}`, viz,
      sub: [cheap, dyn && tom != null ? t("home.sunTom", { x: this._kwh(tom) }) : ""].filter(Boolean).join(" "), open: { act: "dw", k: "plan" } });
  }

  _hmPrice() {
    const d = this._data, ch = this._hist?.price_curve?.cheap, H = this._hist?.hours;
    if (d.price == null) return "";
    const [n, ...u] = this._ct(d.price).split(" ");
    const sub = ch && H?.[ch.start] ? t("home.cheapAt", { span: t("plan.span", { a: H[ch.start].hour, b: (H[ch.end - 1].hour + 1) % 24 }), ct: this._ct(ch.avg) }) : "";
    return tile({ c: "grid", ic: "euro", title: t("ahead.price"), value: n, unit: u.join(" ") || "ct", sub, open: { act: "dw", k: "plan" } });
  }

  _hmNext() {
    if (!this._hist) return "";
    const evs = this._nextEvents().slice(0, 4);
    const viz = evs.length ? `<ul class="htl">${evs.map((x) => `<li><b>${esc(x.at)}</b><span>${esc(x.text)}</span></li>`).join("")}</ul>` : `<p class="hts">${esc(t("next.none"))}</p>`;
    return tile({ size: "m", c: "mute", ic: "clock", title: t("next.title"), viz, open: { act: "dw", k: "plan", to: "tips" }, label: evs.map((x) => `${x.at} ${x.text}`).join(", ") });
  }

  // Today so far: what it cost, and where the house's power came from.
  _hmToday() {
    const tot = this._hist?.totals?.today;
    if (!tot) return "";
    const own = tot.self_sufficiency, use = this._kwh(tot.house_kwh), cost = tot.cost_eur != null;
    const share = own != null ? pct(own * 100) : "";
    const sub = cost ? t("home.today", { x: use, p: share }) : share ? t("home.todayOwn", { p: share }) : "";
    return tile({ size: "m", c: "accent", ic: "history", title: t("today.title"), value: cost ? this._money(tot.cost_eur) : use, unit: t(cost ? "pt.cost" : "today.use"), sub, viz: this._hmDayMix(), open: { act: "dw", k: "bilanz" } });
  }

  // Today's house use by source, as one bar with its legend.
  _hmDayMix() {
    let sun = 0, bat = 0, grid = 0;
    for (const e of this._hist.hours) if (e.kind === "past" && this._dayKey(e.day) === "today" && e.snapshot) { sun += e.snapshot.pv_to_house || 0; bat += e.snapshot.battery_to_house || 0; grid += e.snapshot.grid_to_house || 0; }
    const all = sun + bat + grid, parts = [["pv", "n.sun", sun], ["bat", "n.bat", bat], ["grid", "n.grid", grid]].filter((x) => x[2] > all * 0.005);
    return all > 0 ? `<div class="htbar" aria-hidden="true">${parts.map(([c, , w]) => `<i style="flex:${w};background:var(--${c})"></i>`).join("")}</div><div class="htlg" aria-hidden="true">${parts.map(([c, k]) => `<span style="--c:var(--${c})"><i></i>${esc(t(k))}</span>`).join("")}</div>` : "";
  }

  _hmTariff() {
    const x = this._tar;
    if (!x?.available || x.state === "setup") return "";
    const open = { act: "dw", k: "tariff" };
    if (x.state === "waiting") return tile({ c: "accent", ic: "euro", title: t("tar.title"), sub: t("tar.days", { n: x.days, of: x.need_days }), open });
    const dd = x.difference_eur, dyn = x.mode === "dynamic", money = (v) => this._money(Math.abs(v));
    const sub = Math.abs(dd) < 0.005 ? t("tar.even") : dyn ? t(dd >= 0 ? "tar.dynWon" : "tar.fixWouldWin", { x: money(dd) }) : t(dd >= 0 ? "tar.fixWon" : "tar.dynWouldWin", { x: money(dd) });
    return tile({ c: "accent", ic: "euro", title: t("tar.title"), value: money(dd), sub, open });
  }

  _hmCharged() {
    const kwh = this._hist?.totals?.today?.ev_kwh;
    if (kwh == null || !this._data.ev) return "";
    return tile({ c: "ev", ic: "car", title: t("home.charges"), value: this._kwh(kwh), sub: t("home.chargedToday"), open: { act: "dw", k: "car", to: "evlog" } });
  }
};
