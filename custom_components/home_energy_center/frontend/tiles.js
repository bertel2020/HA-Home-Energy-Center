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
.hmhead{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 24px;margin:4px 0 6px}
.hmhead h2{flex:1 1 340px;margin:0;font-size:clamp(22px,2.6vw,30px);font-weight:600;letter-spacing:-.02em;line-height:1.2}
.hmhead h2 em{font-style:normal;color:color-mix(in srgb,var(--c) 75%,var(--ink))}
.hmhead .kpis{margin:0}
.hmsec{margin:22px 2px 10px;font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--faint)}
.hgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;grid-auto-flow:row dense}
@container (max-width:1099px){.hgrid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@container (max-width:719px){.hgrid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
.ht{position:relative;display:flex;flex-direction:column;gap:8px;min-width:0;padding:16px;border:1px solid var(--rule);border-radius:calc(var(--r) + 4px);background:var(--surface);box-shadow:var(--shadow);transition:border-color .15s,box-shadow .15s}
.ht.m,.ht.l{grid-column:span 2}.ht.l{grid-row:span 2}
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
.htsoc{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}.htsoc p{flex:1 1 7em}.htsoc svg{flex:none;width:56px;height:56px}
.htsoc circle{fill:none;stroke-width:4}.htsoc .bg{stroke:var(--surface-alt)}.htsoc .fg{stroke:var(--c);stroke-linecap:round}
.htsoc text{font:600 10px var(--sans);fill:var(--ink)}
.htbar{display:flex;gap:2px;height:8px;overflow:hidden;border-radius:4px;background:var(--surface-alt)}.htbar i{background:var(--c)}
.htgoal{position:relative;height:9px;border-radius:5px;background:var(--surface-alt)}
.htgoal i,.htgoal b{position:absolute;top:0;bottom:0}.htgoal i{left:0;border-radius:5px;background:var(--ev)}
.htgoal b{background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--ev) 40%,transparent) 0 4px,transparent 4px 8px)}
.htr{position:relative;z-index:2;display:grid;grid-template-columns:minmax(0,10em) minmax(40px,1fr) 5.2em;gap:12px;align-items:center;width:100%;min-height:32px;padding:3px 0;border:0;border-radius:6px;background:none;color:var(--ink);font:inherit;font-size:13px;text-align:left;cursor:pointer}
.htr:hover .n{color:var(--ink);text-decoration:underline}.htr:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.htr .n{overflow:hidden;color:var(--mute);text-overflow:ellipsis;white-space:nowrap}
.htr .b{height:7px;border-radius:4px;background:var(--surface-alt)}.htr .b i{display:block;height:100%;border-radius:4px;background:var(--c)}
.htr .v{text-align:right;font-weight:500;font-variant-numeric:tabular-nums}
.htl{display:flex;flex-direction:column;gap:6px;margin:0;padding:0;list-style:none;font-size:13px}
.htl li{display:flex;flex-wrap:wrap;gap:0 10px;min-width:0}.htl b{flex:none;min-width:6.4em;font-weight:600;white-space:nowrap}.htl span{flex:1 1 12em;min-width:0;color:var(--mute)}
.htl .bad{color:var(--danger)}
.htnums{display:flex;flex-wrap:wrap;gap:6px 24px}.htnums b{display:block;font-size:24px;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.htnums span{font-size:13px;color:var(--mute)}
.hcols{display:flex;align-items:flex-end;gap:2px;height:72px}.hcols div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:1px;height:100%}.hcols i{display:block;border-radius:2px 2px 0 0}
.hcols .fc{opacity:.45}
.ht.l .hcols{flex:1;height:auto;min-height:72px;margin-top:auto}
@container (max-width:719px){.ht.l .hcols{flex:none;height:72px}}
.hflow{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:10px 16px;align-items:center}
.hflow ul{display:flex;flex-direction:column;gap:7px;margin:0;padding:0;list-style:none;font-size:13px}
.hflow li{display:flex;align-items:center;gap:8px;min-width:0}.hflow li i{flex:none;width:9px;height:9px;border-radius:3px;background:var(--c)}
.hflow li span{flex:1;min-width:0;overflow:hidden;color:var(--mute);text-overflow:ellipsis;white-space:nowrap}.hflow li b{font-weight:600;font-variant-numeric:tabular-nums}
.hflow li.off{opacity:.55}
.hhub{display:grid;place-items:center;width:104px;height:104px;border-radius:50%;background:var(--ink);color:var(--surface);text-align:center}
.hhub b{display:block;font-size:22px;font-weight:600;letter-spacing:-.02em}.hhub small{font-size:11px;opacity:.75}
@container (max-width:719px){.htv{font-size:23px}.hhub{width:84px;height:84px}.hhub b{font-size:18px}.hflow{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px 14px}.hhub{grid-column:1/-1;grid-row:1;justify-self:center}.htsoc svg{width:48px;height:48px}.htr{grid-template-columns:minmax(0,8em) minmax(30px,1fr) 4.8em}}
.hq{position:relative;z-index:2;display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;margin-top:auto;padding-top:8px;border-top:1px solid var(--rule)}
.hq+.hq{margin-top:0}
.hq>span{flex:1 1 6em;min-width:0;font-size:13px;font-weight:500;color:var(--mute)}
.hq .sw{position:relative;flex:none;width:52px;height:44px;margin:-6px -4px -6px 0;padding:0;border:0;background:none;cursor:pointer}
.hq .sw::before{content:"";position:absolute;left:4px;top:9px;width:44px;height:26px;border-radius:99px;background:var(--rule-strong);transition:background .15s}
.hq .sw::after{content:"";position:absolute;left:7px;top:12px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);transition:transform .15s}
.hq .sw[aria-checked=true]::before{background:var(--accent)}.hq .sw[aria-checked=true]::after{transform:translateX(18px)}
.hq .sw:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:12px}
.hq .lnk{flex:none;min-height:36px;padding:0 12px;border:1px solid var(--rule-strong);border-radius:99px;background:var(--surface);color:var(--ink);font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.hq .lnk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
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
const qbtn = (text, btn, label, act) => `<div class="hq"><span aria-hidden="true">${esc(text)}</span><button type="button" class="lnk" data-act="${act}" aria-label="${esc(label)}">${esc(btn)}</button></div>`;
// The automation of the house (battery, devices on surplus, heat pump): on and off, for admins.
const qhouse = (part, on, title) => qsw(t("home.auto"), `${t("home.auto")}, ${title}`, on, `house-${part}`, ` data-on="${on ? "" : "1"}"`);

const ring = (soc) => {
  const r = 15, len = 2 * Math.PI * r, v = Math.max(0, Math.min(100, soc));
  return `<svg viewBox="0 0 36 36" aria-hidden="true"><circle class="bg" cx="18" cy="18" r="${r}"/><circle class="fg" cx="18" cy="18" r="${r}" stroke-dasharray="${(v / 100 * len).toFixed(1)} ${len.toFixed(1)}" transform="rotate(-90 18 18)"/><text x="18" y="21.5" text-anchor="middle">${Math.round(v)}%</text></svg>`;
};

export const tilesHome = (Base) => class extends tilesEdit(Base) {
  // The whole start page: the sentence on top, then three groups of tiles.
  _renderHome() {
    // A tile being dragged was moved in the DOM by hand; the render waits for the drop.
    if (this._hmDrag?.on) { this._hmLate = true; return; }
    const box = this.shadowRoot.getElementById("hm"), d = this._data, v = this._shown || d;
    const s = v?.snapshot;
    if (!s) { this._put(box, ""); return; }
    // The sheets read the station model; the map builds it only while it shows.
    const model = this._model = this._stations(this.clientWidth < 640, true);
    const { gridNa, stale } = this._liveState(d);
    const hl = this._headline(s, "live");
    const head = `<div class="hmhead"><h2>${esc(hl.text).replace(/\u0001(.*?)\u0002/g, `<em style="--c:var(--${hl.c})">$1</em>`)}</h2><ul class="kpis">${this._kpis(v, gridNa, "live")}</ul></div>`;
    const bad = (d.checks || []).filter((c) => (c.level === "warn" || c.level === "error") && c.id !== "grid_off");
    const banner = (stale ? `<div class="banner" role="status"><span><strong>${esc(t("banner.title"))}</strong> ${esc(t(s.estimated ? "banner.est" : "banner.none"))}</span></div>` : "")
      + (bad.length ? `<div class="banner" role="status"><span>${esc(t("chk.banner", { n: bad.length }))}</span><button type="button" class="lnk" data-act="notices">${esc(t("chk.open"))}</button></div>` : "");
    if (this._tarDue?.()) this._loadTariff();
    // Each tile with a stable id: the order, size and visibility chosen in "Anpassen" hang on it.
    this._put(box, head + banner + this._hmGrid([
      ["now", t("tab.now"), [["flow", this._hmFlow(model)], ...model.sources.map((st) => [`src:${st.k}`, this._hmSource(st)]), ["use", this._hmUse(model)]]],
      ["control", t("home.sec.control"), [...this._hmCars(), ["hp", this._hmHeatPump()], ["apl", this._hmAppliances()], ["surplus", this._hmSurplus()]]],
      ["ahead", t("home.sec.ahead"), [["ahead", this._hmAhead()], ["next", this._hmNext()], ["price", this._hmPrice()], ["today", this._hmToday()], ["tariff", this._hmTariff()], ["charged", this._hmCharged()]]],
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
      items.forEach((el) => { el.style.gridColumn = ""; });
      if (this._hmEdit) continue;
      const gr = g.getBoundingClientRect(), cs = getComputedStyle(g);
      const cols = cs.gridTemplateColumns.split(" ").length, gap = parseFloat(cs.columnGap) || 0;
      const cw = (gr.width - gap * (cols - 1)) / cols;
      if (!gr.width || cols < 2) continue;
      const rects = items.map((el) => el.getBoundingClientRect());
      items.forEach((el, i) => {
        const r = rects[i];
        if (gr.right - r.right < cw / 2) return;
        if (rects.some((o, j) => j !== i && o.left >= r.right - 1 && o.top < r.bottom - 1 && o.bottom > r.top + 1)) return;
        el.style.gridColumn = `${Math.round((r.left - gr.left) / (cw + gap)) + 1} / -1`;
      });
    }
  }

  // Energy flow: where the power comes from and where it goes, round the house's total.
  // "More" and "rest" carry the text colour (white in dark mode): their dot takes the neutral grey.
  _hmFlow(model) {
    const hub = model.hub, row = (st) => `<li class="${st.value > 0 ? "" : "off"}" style="--c:var(--${st.c === "ink" ? "mute" : st.c})"><i></i><span>${esc(st.short || st.label)}</span><b>${st.na ? "–" : esc(this._fmt(st.value))}</b></li>`;
    const src = model.sources.filter((st) => st.dir !== "out" || st.value > 0);
    const use = [...model.consumers].sort((a, b) => b.value - a.value).slice(0, 5);
    const [n, u] = (hub.valueText || "–").split(" ");
    const viz = `<div class="hflow"><ul>${src.map(row).join("")}</ul><div class="hhub"><div><b>${esc(n)}</b><small>${esc(u || "")} ${esc(t("n.house"))}</small></div></div><ul>${use.map(row).join("")}</ul></div>`
      + this._hmDayCols(false);
    return tile({ size: "l", c: "accent", ic: "house", title: t("flow.title"), pill: t("flow.live"), tone: "on", viz, open: { act: "ahead", k: "house" }, label: hub.valueText });
  }

  // A source: a PV system, the balcony storage, the home battery or the grid.
  _hmSource(st) {
    const [n, u] = st.na ? ["–", ""] : this._fmt(st.value).split(" ");
    const tone = st.na ? "warn" : st.state === "charging" || st.state === "discharging" || st.state === "on" || (st.k === "grid" && st.value > 0) ? "on" : "";
    let viz = "", sub = st.sub || "", subTone = "", label = "";
    if (st.soc != null) label = [pct(st.soc), sub].filter(Boolean).join(", ");
    if (st.soc != null) viz = `<div class="htsoc">${ring(st.soc)}<p class="hts">${esc([sub, st.reserve != null ? t("home.reserve", { p: pct(st.reserve) }) : ""].filter(Boolean).join(" · "))}</p></div>`, sub = "";
    else if (st.series) viz = `<div class="htz">${spark(st.series, st.c, true)}</div>`;
    const hb = st.k === "bat" ? this._data.house?.battery : null;
    if (hb?.on) {
      const plan = (hb.plan || [])[0];
      sub = plan ? t("home.batPlan", { at: this._hm(plan.t) }) : t(hb.charging ? "house.bat.charging" : hb.locked && hb.held ? "house.bat.held" : hb.locked ? "house.bat.locked" : "house.bat.idle", { t: hb.held ? this._hm(hb.held) : "" });
    }
    if (hb?.foreign?.length) { sub = t("house.bat.foreign"); subTone = "warn"; }
    let quick = "";
    if (this._hass?.user?.is_admin) {
      const bank = (st.k === "bat" || st.k === "bal") && this._data.sources?.[st.k === "bat" ? "battery" : "balcony"]?.bank;
      if (bank?.can) quick += bank.foreign ? qbtn(t("bank.paused"), t("bank.take"), `${t("bank.take")}, ${st.label}`, "bank-take")
        : qsw(t("bank.title"), `${t("bank.title")}, ${st.label}`, !!bank.on, bank.on ? "bank-off" : "bank-on");
      if (hb) quick += qhouse("battery", !!hb.on, st.label);
    }
    return tile({ quick, c: st.c === "bat-in" ? "bat" : st.c, ic: st.icon, title: st.label, pill: st.pill, tone, value: n, unit: u, sub, subTone, viz, label: label || sub, state: st.na ? "na" : "", open: st.k === "bat" || st.k === "bal" ? { act: "dw", k: st.k } : { act: "ahead", k: st.k } });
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
      const charging = ev.w > 0, plugged = ev.connected !== false;
      const pill = sum?.note ? sum.note : sum?.hand ? t("home.carHand", { m: sum.hand }) : charging ? `${t("pill.charging")} ${this._fmt(ev.w)}` : t(plugged ? "st.plugged" : "home.unplugged");
      const tone = sum?.note ? "bad" : sum?.hand ? "warn" : charging ? "on" : "";
      const goal = m?.nx && m.goal != null ? m.goal : null;
      const soc = ev.soc;
      const viz = soc != null ? `<div class="htgoal" aria-hidden="true"><i style="width:${Math.min(100, soc)}%"></i>${goal != null && goal > soc ? `<b style="left:${soc}%;width:${Math.min(100, goal) - soc}%"></b>` : ""}</div>` : "";
      // What the automation does now, else the plan's sentence with departure and goal.
      const sub = sum?.st ? [sum.st.head, sum.st.sub].filter(Boolean).join(" · ") : sum?.head || "";
      return [`car:${ev.box || ""}`, tile({ size: "m", c: "ev", ic: "car", title, pill, tone, value: soc != null ? pct(soc) : "–", sub, viz, state: sum?.note ? "bad" : "", quick: this._hmCarQuick(ev, m, title),
        open: { act: "dw", k: "car", wb: many ? ev.box || "" : null } })];
    });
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
      sub: p.foreign?.length ? t("house.hp.foreign") : [p.on ? t(`house.hp.s${p.state}`) : t("house.hp.offText"), ...parts].join(" · "), subTone: p.foreign?.length ? "warn" : "",
      open: { act: "dw", k: "apl" } });
  }

  _hmAppliances() {
    const list = this._data.appliances || [];
    if (!list.length) return "";
    const busy = list.filter((x) => x.state !== "off" && x.state !== "done").length, failed = list.filter((x) => x.state === "failed").length;
    const rows = list.slice(0, 3).map((x) => `<li><span class="${x.state === "failed" ? "bad" : ""}">${esc(x.name)}${x.state === "off" ? "" : ` · ${esc(t(`ap.st.${x.state}`))}`}</span></li>`).join("");
    return tile({ c: "dev", ic: guessIcon(list[0].icon, list[0].name), title: t("ap.title"), pill: failed ? t("home.problems", { n: failed }) : "", tone: failed ? "bad" : "",
      value: t("home.ofOn", { a: busy, b: list.length }), viz: `<ul class="htl">${rows}</ul>`, state: failed ? "bad" : "", open: { act: "dw", k: "apl" }, label: list.map((x) => (x.state === "off" ? x.name : `${x.name} ${t(`ap.st.${x.state}`)}`)).join(", ") });
  }

  _hmSurplus() {
    const dv = this._data.house?.devices;
    if (!dv?.items?.length) return "";
    const on = dv.items.filter((x) => x.on).length;
    return tile({ c: "dev", ic: "plug", title: t("house.dev.title"), pill: t(dv.on ? "house.on" : "house.off"), tone: dv.on ? "on" : "",
      quick: this._hass?.user?.is_admin ? qhouse("devices", !!dv.on, t("house.dev.title")) : "",
      value: t("home.ofOn", { a: on, b: dv.items.length }), sub: dv.items.map((x) => x.name).join(", "), open: { act: "dw", k: "apl" } });
  }

  // Hours as columns: today's measured mix, or the forecast from now to the end of tomorrow.
  _hmDayCols(ahead) {
    const h = this._hist;
    if (!h?.hours) return "";
    const ni = h.now_index, rows = ahead ? h.hours.slice(ni, ni + 36) : h.hours.filter((e) => this._dayKey(e.day) === "today");
    const parts = rows.map((e, i) => { const s = !ahead && e === h.hours[ni] ? this._data.snapshot : e.snapshot; return s ? [s.pv_to_house || 0, s.battery_to_house || 0, s.grid_to_house || 0] : [0, 0, 0]; });
    const max = Math.max(1, ...parts.map((p) => p[0] + p[1] + p[2]));
    const col = (p, fc) => `<div${fc ? ' class="fc"' : ""}>${[["pv", p[0]], ["bat", p[1]], ["grid", p[2]]].filter(([, w]) => w > 0).map(([c, w]) => `<i style="height:${(w / max * 100).toFixed(1)}%;background:var(--${c})"></i>`).join("")}</div>`;
    return `<div class="hcols" aria-hidden="true">${parts.map((p, i) => col(p, !ahead && rows[i].kind === "forecast")).join("")}</div>`;
  }

  _hmAhead() {
    const h = this._hist;
    if (!h) return "";
    const f = h.forecast || {}, ch = h.price_curve?.cheap, H = h.hours;
    const cheap = ch && H[ch.start] ? t("plan.cheap", { day: t(`plan.day.${this._dayKey(H[ch.start].day)}`), span: t("plan.span", { a: H[ch.start].hour, b: (H[ch.end - 1].hour + 1) % 24 }), ct: this._ct(ch.avg) }) : "";
    const value = f.tomorrow_pv_kwh != null ? this._kwh(f.tomorrow_pv_kwh) : "";
    return tile({ size: "m", c: "pv", ic: "sun", title: t("ahead.title"), pill: value ? t("home.sunTomorrow") : "", value, sub: cheap, viz: this._hmDayCols(true), open: { act: "dw", k: "plan" } });
  }

  _hmPrice() {
    const d = this._data, h = this._hist;
    if (d.price == null) return "";
    const [n, ...u] = this._ct(d.price).split(" ");
    let viz = "", sub = "";
    if (h?.hours) {
      const ni = h.now_index, pk = h.price_curve?.key || "price", vals = h.hours.slice(ni, ni + 36).map((e) => e[pk] ?? null), known = vals.filter((x) => x != null);
      if (known.length > 3 && Math.max(...known) - Math.min(...known) > 0.005) {
        const lo = Math.min(...known), hi = Math.max(...known), X = (i) => (i / (vals.length - 1) * 100).toFixed(1), Y = (x) => (32 - (x - lo) / (hi - lo) * 28).toFixed(1);
        const ch = h.price_curve?.cheap, band = ch && ch.end > ni ? `<rect x="${X(Math.max(0, ch.start - ni))}" y="0" width="${(X(ch.end - ni) - X(Math.max(0, ch.start - ni))).toFixed(1)}" height="36" fill="var(--ok)" opacity=".14"/>` : "";
        const path = vals.map((x, i) => (x == null ? "" : `${i && vals[i - 1] != null ? "L" : "M"}${X(i)},${Y(x)}`)).join("");
        viz = `<div class="htz"><svg viewBox="0 0 100 36" preserveAspectRatio="none" aria-hidden="true">${band}<path d="${path}" fill="none" stroke="var(--grid)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg></div>`;
        if (ch && h.hours[ch.start]) sub = t("home.cheapAt", { span: t("plan.span", { a: h.hours[ch.start].hour, b: (h.hours[ch.end - 1].hour + 1) % 24 }), ct: this._ct(ch.avg) });
      }
    }
    return tile({ c: "grid", ic: "euro", title: t("ahead.price"), value: n, unit: u.join(" ") || "ct", sub, viz, open: { act: "dw", k: "plan" } });
  }

  _hmNext() {
    if (!this._hist) return "";
    const evs = this._nextEvents().slice(0, 4);
    const viz = evs.length ? `<ul class="htl">${evs.map((x) => `<li><b>${esc(x.at)}</b><span>${esc(x.text)}</span></li>`).join("")}</ul>` : `<p class="hts">${esc(t("next.none"))}</p>`;
    return tile({ size: "m", c: "mute", ic: "clock", title: t("next.title"), viz, open: { act: "dw", k: "plan", to: "tips" }, label: evs.map((x) => `${x.at} ${x.text}`).join(", ") });
  }

  _hmToday() {
    const tot = this._hist?.totals?.today;
    if (!tot) return "";
    const own = tot.self_sufficiency;
    const list = [own != null ? [pct(own * 100), t("home.own")] : null, [this._kwh(tot.house_kwh), t("today.use")], [this._kwh(tot.pv_kwh), t("n.sun")], tot.cost_eur != null ? [this._money(tot.cost_eur), t("pt.cost")] : null].filter(Boolean);
    const nums = list.map(([b, s]) => `<div><b>${esc(b)}</b><span>${esc(s)}</span></div>`).join("");
    // The figures sit outside the tile's button: its name carries them for screen readers.
    return tile({ size: "m", c: "accent", ic: "history", title: t("today.title"), pill: t("tab.balance"), viz: `<div class="htnums">${nums}</div>${this._hmDayMix()}`, open: { act: "dw", k: "bilanz" }, label: list.map(([b, s]) => `${s} ${b}`).join(", ") });
  }

  // Today's house use by source, as one bar.
  _hmDayMix() {
    const h = this._hist;
    let sun = 0, bat = 0, grid = 0;
    for (const e of h.hours) if (e.kind === "past" && this._dayKey(e.day) === "today" && e.snapshot) { sun += e.snapshot.pv_to_house || 0; bat += e.snapshot.battery_to_house || 0; grid += e.snapshot.grid_to_house || 0; }
    const all = sun + bat + grid;
    return all > 0 ? `<div class="htbar" aria-hidden="true">${[["pv", sun], ["bat", bat], ["grid", grid]].filter(([, w]) => w > 0).map(([c, w]) => `<i style="flex:${w};background:var(--${c})"></i>`).join("")}</div>` : "";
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
