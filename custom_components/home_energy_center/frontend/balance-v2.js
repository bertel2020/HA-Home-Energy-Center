// The balance page in the V2 design. The first card says what the sun saved, how much of the power was
// one's own and when it was used; beside it (below on a phone) every figure has a row of its own, with
// the change against the period before. The tariff comparison is the last row and names its result.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t }, { icon: tileIcon }, { tariffAnswer }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("tariff-v2.js")]);

// A number stays with its unit when the line breaks.
export const hold = (s) => s.replace(/(\d) (ct|€|%|kWh|kW|W)/g, "$1\u00a0$2");

/** Fills a box of the page: the whole page's cards, or (`plain`) one card without figures yet. */
export function balanceBox(P, box, html, plain = false) {
  box.classList.toggle("card", !P._v2);
  box.classList.toggle("bvw", P._v2);
  P._put(box, P._v2 && plain ? balancePlain(P, html) : html);
}

/** A card that only says something ("no data", "computing"); the comparison stays within reach. */
export const balancePlain = (P, html) => `<div class="bgrid"><section class="card">${html}</section><section class="card brows"><ul>${pageRows(P)}</ul></section></div>`;

/** The share of own power as a bar. own: 0 to 1; mix: what came from the sun and the battery. */
export function shareBar(P, own, mix) {
  if (own == null) return "";
  const p = P._pc(own), rest = 100 - Math.round(own * 100), src = mix.sun + mix.bat;
  const parts = [["pv", src > 0 ? own * mix.sun / src : own], ["bat", src > 0 ? own * mix.bat / src : 0], ["grid", 1 - own]].filter((x) => x[1] > 0.002);
  return `<div class="bownbar"><p><span>${esc(t("v2.autP", { p })).replace(esc(p), `<b>${esc(p)}</b>`)}</span>${rest > 0 ? `<span>${esc(`${rest} % ${t("n.grid")}`)}</span>` : ""}</p>`
    + `<div aria-hidden="true">${parts.map(([c, v]) => `<i style="flex:${v.toFixed(4)};background:var(--${c})"></i>`).join("")}</div></div>`;
}

/** Sun, battery and grid over the bars of the chart, without the hours still ahead. */
export const mixOf = (items) => items.reduce((a, x) => (x && !x.fc ? { sun: a.sun + (x.sun || 0), bat: a.bat + (x.bat || 0) } : a), { sun: 0, bat: 0 });

/** The whole page of one period. tools: the buttons beside the heading; unit: what one bar stands for. */
export function balanceCards(P, { title, sub = [], tools, own, mix, auto = "", unit, chart, rows, note = "", foot = "", label = "" }) {
  return `<div class="bgrid"><section class="card bmain"><div class="chead"><div class="cttl"><h3>${esc(hold(title))}</h3>${sub.length ? `<p class="csub">${esc(sub.join(" · "))}</p>` : ""}</div><span class="btools">${tools}</span></div>`
    + shareBar(P, own, mix) + (chart ? `<p class="bcap">${esc(t(unit === "year" ? "yrs.chart" : `bal.per.${unit}`))}</p>${chart}` : "") + auto + foot + "</section>"
    + `<div class="bcol"><section class="card brows"><ul${label ? ` aria-label="${esc(label)}"` : ""}>${rows}</ul>${note}</section>`
    + `<section class="card brows"><ul>${pageRows(P)}</ul></section></div></div>`;
}

function row({ ic, c, n, sub = "", v = "", d = "", open = "", to = "", more = "" }) {
  const act = to ? ` data-act="bview" data-k="${to}"${more}` : open ? ` data-act="ahead" data-k="${open}" aria-haspopup="dialog"` : "", tag = act ? "button" : "div";
  return `<li><${tag}${act ? ` type="button"${act}` : ""} class="brow" style="--c:var(--${c})"><span class="bi">${["euro", "card", "star"].includes(ic) ? uiIcon(ic, 20) : tileIcon(ic)}</span><span class="n">${esc(n)}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span>`
    + `<span class="v">${v ? `<b>${esc(hold(v))}</b>` : ""}${d ? `<small>${esc(d)}</small>` : ""}</span>${act ? uiIcon("chev", 16) : ""}</${tag}></li>`;
}

/** One row per figure. fc: what the sun is expected to bring today; vs: the period compared with. */
export function balanceRows(P, p, { kwh, cost = null, fc = null, vs = null, link = true, bat: withBat = true }) {
  const d = (k) => P._delta(p, vs, k), join = (...a) => a.filter(Boolean).join(", ");
  const open = (k) => (!link || (p.archive && !p.series?.length) ? "" : `pt:${k}`), some = (v) => v > 0.05;
  const has = (k) => !!P._data.sources[k], bat = withBat && (has("battery") || has("balcony") || p.battery_in_kwh > 0 || p.battery_out_kwh > 0);
  // Without a solar system there is neither its power nor, as a rule, anything to feed in.
  const sun = P._data.sources.pv?.length > 0 || has("balcony") || p.pv_kwh > 0;
  const evCt = p.ev_ct_kwh ?? (p.ev_kwh > 0.5 && p.ev_cost_eur != null ? Math.round(p.ev_cost_eur / p.ev_kwh * 1000) / 10 : null);
  const used = p.self_consumption == null ? "" : some(p.pv_kwh) ? t("v2.quotaP", { p: P._pc(p.self_consumption) }) : "";
  return row({ ic: "house", c: "mute", n: t("ahead.use"), v: kwh(p.house_kwh), d: d("house_kwh"), open: open("house") })
    + (sun ? row({ ic: "sun", c: "pv", n: t("bal.pv"), sub: [fc != null ? t("today.fc", { x: kwh(fc) }) : "", used].filter(Boolean).join("\n"), v: kwh(p.pv_kwh), d: d("pv_kwh"), open: open("pv") }) : "")
    + (bat ? row({ ic: "bat", c: "bat", n: t("bal.batOut"), sub: p.battery_sign_suspect ? t("bal.batSign") : some(p.battery_in_kwh) ? t("bal.batIn", { x: kwh(p.battery_in_kwh) }) : "", v: kwh(p.battery_out_kwh || 0), d: d("battery_out_kwh"), open: open("bat") }) : "")
    + row({ ic: "grid", c: "grid", n: t("n.gridIn"), sub: cost != null && some(p.grid_import_kwh) ? P._money(cost) : "", v: some(p.grid_import_kwh) ? kwh(p.grid_import_kwh) : t("bal.noneIn"), d: d("grid_import_kwh"), open: open("grid") })
    + (sun || bat || some(p.grid_export_kwh) ? row({ ic: "grid", c: "ret", n: t("n.feedIn"), sub: p.feed_in_eur > 0 ? P._money(p.feed_in_eur) : "", v: some(p.grid_export_kwh) ? kwh(p.grid_export_kwh) : t("bal.none"), d: d("grid_export_kwh"), open: open("feed") }) : "")
    + (some(p.ev_kwh) ? row({ ic: "car", c: "ev", n: t("bal.ev"), sub: P._evWithout(p) || (evCt != null ? join(P._money(p.ev_cost_eur), `${evCt.toLocaleString(P._lang)} ct/kWh`) : ""), v: P._evMin(p) + kwh(p.ev_kwh), d: p.ev_without?.length || P._per === "day" ? "" : d("ev_kwh"), open: open("ev") }) : "");
}

/** The ways to the balance's pages: looking back, then the checks, then what could be decided. */
export const pageRows = (P) => reviewRow(P) + plantRow(P) + deviceRow(P) + prepayRow(P) + tariffRow(P) + whatifRow(P);

/** The way to the year in review: beside a year always, beside a month around the turn of the year. */
export function reviewRow(P) {
  const now = P._haNow().date, day = now.slice(5), year = P._per === "year" ? Number(P._balPart?.()?.label) || null : null;
  if (P._per !== "year" && !(P._per === "month" && (day >= "12-15" || day <= "01-31"))) return "";
  const show = year || P._revs?.now?.data?.year || Number(now.slice(0, 4)) - (day <= "01-31" ? 1 : 0);
  if (P._revs?.now?.data?.available === false) return "";
  return row({ ic: "star", c: "accent", n: t("rv.rowTitle", { y: show }), sub: P._reviewWords(year) || t("rv.rowSub"), to: "review", more: year ? ` data-y="${year}"` : "" });
}

/** The way to the plant check, with its answer; nothing without a storage or PV system. */
export function plantRow(P) {
  if (!P._hasPlant?.() || (P._plant && !P._plant.parts?.length)) return "";
  return row({ ic: "roof", c: P._plant?.parts.some((x) => x.state === "high") ? "warnc" : "pv", n: t("pc.title"), sub: P._plantWords(), to: "plant" });
}

/** The way to the device check, with its answer as far as there is one; nothing without devices. */
export function deviceRow(P) {
  if (!P._data?.consumers?.length) return "";
  const list = P._dev?.devices || [], high = list.filter((x) => x.high), rated = list.filter((x) => !x.weather && x.pct != null);
  const sub = high.length > 1 ? t("dc.rowMany", { n: high.length }) : high.length ? t("dc.rowOne", { name: high[0].name, x: t(`dc.more.${high[0].vs}`, { p: high[0].pct }) })
    : !list.length ? "" : !rated.length ? t("dc.rowNew") : t(rated.some((x) => x.ok || x.pct >= 10) ? "dc.headOk" : "dc.rowCalm");
  return row({ ic: "plug", c: high.length ? "warnc" : "use", n: t("dc.title"), sub, to: "devices" });
}

/** The way to the prepayment check, with its answer; nothing where it cannot work. */
export function prepayRow(P) {
  if (P._pp && !P._pp.available) return "";
  return row({ ic: "card", c: P._pp?.result?.kind === "more" ? "warnc" : "accent", n: t("pp.title"), sub: P._ppWords?.() || "", to: "prepay" });
}

/** The way to "what if": beside a year and all years only, the list is long enough beside a day or a month. */
export function whatifRow(P) {
  if (!["year", "all"].includes(P._per) || !P._data?.sources?.pv?.length || P._ww?.data?.available === false) return "";
  return row({ ic: "bat", c: "bat", n: t("ww.title"), sub: t(P._data.sources.battery ? "ww.row" : "ww.rowA"), to: "whatif" });
}

/** The way to the tariff comparison, with its answer as far as there is one. */
export function tariffRow(P) {
  const x = P._tar, dyn = P._per === "month" || P._per === "year" ? P._balDyn?.() : null;
  let sub = "";
  if (x?.state === "result") sub = tariffAnswer(P, x) + (x.preliminary ? ` (${t("tar.prelim").toLowerCase()})` : "");
  else if (dyn) sub = `${t("bal.dyn")}: ${P._money(Math.abs(dyn.difference_eur))} ${t(dyn.difference_eur <= 0 ? "bal.dynShortCheaper" : "bal.dynShortDearer")}`;
  else if (x?.state === "waiting" && !x.no_import) sub = t("tar.days", { n: x.days, of: x.need_days });
  else if (x?.state === "setup") sub = t("bal.tarSetup");
  return row({ ic: "euro", c: "accent", n: t("tar.title"), sub, to: "tariff" });
}

/** Above the tariff comparison: the way back to the balance. */
export const balanceBack = () => `<button type="button" class="bback" data-act="bview" data-k="balance">${uiIcon("chev", 18)}${esc(t("tab.balance"))}</button>`;

export const BALANCEV2_STYLE = `
.bvw,#years{container-type:inline-size;min-width:0}.bgrid{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}.bcol{display:grid;gap:16px;align-content:start;min-width:0}
@container (min-width:820px){.bgrid:has(.bcol){grid-template-columns:minmax(0,1.7fr) minmax(300px,1fr);align-items:start}}
/* The date on the left, the switch at the right edge; the calendar hangs under the date. */
.per:has(>.pc:only-child) .pc{flex:1;justify-content:space-between}.per:has(>.pc:only-child) .step .dpick{order:-1;padding-left:0;min-width:0;text-align:left;font-size:18px}.per:has(>.pc:only-child) .step .dpick:is(:hover,[aria-expanded=true]){background:none;color:var(--accent)}
.per:has(>.pc:only-child) .cal{left:0;transform:none}.per:has(>.pc:only-child) .pc>b{display:flex;align-items:center;min-height:44px;font-size:18px}
.per:has(>.bback){justify-content:flex-start}.bback{display:inline-flex;align-items:center;gap:4px;min-height:44px;margin-left:-6px;padding:0 12px 0 4px;border:0;border-radius:10px;background:none;color:var(--accent);font:inherit;font-weight:600;cursor:pointer}.bback svg{transform:rotate(90deg)}.bback:hover{background:var(--surface-alt)}
.bback:focus-visible,.brow:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:10px}
#bi .bmain>.chead{flex-wrap:nowrap;align-items:flex-start;margin:0}#bi .bmain>.chead .cttl{flex:1 1 auto}#bi .bmain>.chead h3{font-size:clamp(19px,1.8vw,22px);line-height:1.22;letter-spacing:-.02em;font-weight:600;text-wrap:balance}#bi .bmain>.chead .csub{margin-top:4px;font-size:14px;color:var(--mute)}
.btools{display:flex;align-items:center;flex:none;gap:4px;height:30px;margin-right:-6px}
.bownbar{margin-top:14px}.bownbar p{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:0 0 7px;font-size:15px;color:var(--mute)}.bownbar b{font-size:17px;font-weight:600;color:var(--ink)}
.bownbar div{display:flex;gap:2px;height:14px;border-radius:7px;overflow:hidden}.bownbar i{display:block;min-width:3px}
.bcap{margin:18px 0 0;font-size:13px;line-height:18px;color:var(--mute)}#bi .bcap+.chart{margin-top:6px}#bi .bcap+.chart>.ymax{left:auto;right:0;top:-7px;font-size:13px;line-height:18px;color:var(--mute)}
#bi .bmain .chart>svg[data-hv]{height:128px}@container (min-width:820px){#bi .bmain .chart>svg[data-hv]{height:230px}}
#bi .bmain .chart :is(.axis,.mixl){font-size:13px;color:var(--mute)}#bi .bmain .chart .axis.pos{height:18px}.bmain .chart rect.bd.fut{opacity:.05}
#bi .bmain .autol{margin:14px 0 0}#bi .bmain .yc{margin-top:8px}
#bi .card.brows{padding-block:6px}.brows ul{list-style:none;margin:0;padding:0}.brows li+li{border-top:1px solid var(--rule)}
.brow{display:grid;grid-template-columns:36px minmax(0,1fr) auto 16px;align-items:center;gap:0 12px;width:100%;min-height:52px;margin:0;padding:6px 0;border:0;background:none;color:inherit;font:inherit;font-size:15px;line-height:1.35;text-align:left}div.brow{grid-template-columns:36px minmax(0,1fr) auto}
button.brow{cursor:pointer}button.brow:hover .n{color:var(--accent)}.brow>svg{color:var(--faint);transform:rotate(-90deg)}
.brow .bi{width:36px;height:36px;border-radius:11px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 72%,var(--ink))}.brow .bi svg{width:20px;height:20px}
.brow .n{min-width:0;overflow-wrap:anywhere}.brow small{display:block;white-space:pre-line;font-size:13px;font-weight:400;color:var(--mute)}.brow .v{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.brow .v b{font-weight:600}
#bi .brows .vs{margin:0;padding:11px 0 10px;border-top:1px solid var(--rule);font-size:13px;color:var(--mute)}
@media (max-width:600px){.bgrid,.bcol{gap:12px}.per:has(>.pc:only-child) .step .dpick{font-size:17px}}
`;
