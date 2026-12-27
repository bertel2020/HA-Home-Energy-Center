// Balance over all years: what the sun has saved since the beginning, one bar per year, the years as
// a table and the months side by side. Years before Home Assistant's statistics come from Zeitarchiv.

const q = new URL(import.meta.url).search;
const [{ esc, uiIcon, info }, { t, getCurrency }] = await Promise.all(["ui.js", "i18n.js"].map((f) => import(new URL(`./${f}${q}`, import.meta.url))));

export const YEARS_STYLE = `
#years{display:grid;gap:16px}#years[hidden]{display:none}#years>*{min-width:0}
.yc{display:flex;gap:clamp(6px,3vw,40px);margin-top:22px;overflow-x:auto;padding:3px}
.yc button{flex:1 1 0;min-width:44px;max-width:120px;margin:0 auto;padding:0;border:0;background:none;font:inherit;color:inherit;cursor:pointer;border-radius:6px}
.yc button:focus-visible,.yt button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.yc .col{display:flex;flex-direction:column;justify-content:flex-end;gap:5px;height:196px;border-bottom:1px solid var(--rule-strong)}
.yc .v{font-size:13px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}.yc .b{display:flex;flex-direction:column;min-height:2px;border-radius:5px 5px 0 0;overflow:hidden}
.yc .b i{display:block;background:var(--c)}.yc button:hover .b{filter:brightness(1.07)}
.yc .n{display:block;margin-top:6px;font-size:13px;font-weight:600}.yc .n small{display:block;min-height:16px;font-size:11.5px;font-weight:400;color:var(--faint);white-space:nowrap}
.yl{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:12px;color:var(--mute)}.yl span{display:inline-flex;align-items:center;gap:6px}.yl i{width:9px;height:9px;border-radius:2px;background:var(--c)}
.srcl{display:flex;gap:8px;align-items:flex-start;margin:14px 0 0;padding-top:12px;border-top:1px solid var(--rule);font-size:13px;color:var(--mute)}.srcl svg{flex:none;margin-top:1px}
.srcl span{flex:1;min-width:0}.srcl .btn{flex:none}
.yt{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}.yt th{padding:6px 8px;font-size:12.5px;font-weight:500;color:var(--mute);text-align:right}
.yt td{padding:0 8px;height:48px;border-top:1px solid var(--rule);text-align:right;white-space:nowrap}.yt :is(th,td):first-child{text-align:left;padding-left:0}.yt :is(th,td):last-child{padding-right:0}
.yt button{min-height:44px;padding:0;border:0;background:none;font:inherit;color:inherit;text-align:left;cursor:pointer;border-radius:6px}.yt button:hover b{color:var(--accent)}
.yt b{font-size:15px;font-weight:600}.yt small{display:block;font-size:12px;color:var(--faint)}.yt .m{display:none}
.mxw{overflow-x:auto;container-type:inline-size}.mxg{display:grid;gap:4px;align-items:center;font-size:13px;font-variant-numeric:tabular-nums}.mxg .h{font-size:12px;color:var(--faint);text-align:center}.mxg b{font-weight:600}
.mxg .c{display:grid;place-items:center;height:38px;border-radius:7px;background:color-mix(in srgb,var(--c) var(--p),var(--surface))}.mxg .c.no{background:none;border:1px dashed var(--rule-strong);color:var(--faint)}
.mxg .c.z{position:relative;overflow:hidden}.mxg .c.z::after{content:"";position:absolute;top:0;right:0;border-style:solid;border-width:0 9px 9px 0;border-color:transparent var(--faint) transparent transparent;opacity:.7}
.mxk{display:flex;gap:6px;align-items:center;margin:10px 0 0;font-size:12px;color:var(--mute)}.mxk i{width:9px;height:9px;background:linear-gradient(45deg,transparent 50%,var(--faint) 50%);opacity:.7}
.mxg.tall{display:none}
@media (max-width:600px){.yc{gap:6px}.yc .col{height:160px}.yc .v{font-size:11.5px}.yt .w,.yt thead{display:none}.yt .m{display:block}.yt td{height:56px;padding:6px 0}.yt tr:first-child td{border-top:0}.srcl{flex-wrap:wrap}}
/* By the width of the card, not of the window: beside HA's sidebar a tablet is narrow too. 12 months need about 630px. */
@container (max-width:639px){.mxg.wide{display:none}.mxg.tall{display:grid;font-size:12.5px}}
`;

const month = (k, lang, o = { month: "long", year: "numeric" }) => new Date(`${k}-01T12:00:00`).toLocaleDateString(lang, o);

/** The line that says which months come from Zeitarchiv; "" when none do. */
export function sourceLine(a, lang) {
  if (!a) return "";
  // Months that fill a gap are named apart; from/to then speak of the months in front of the own statistics.
  const fill = a.fill || [], lead = (a.keys || []).filter((k) => !fill.includes(k));
  const fillLine = fill.length ? `<p class="srcl">${uiIcon("history", 17)}<span>${esc(t("yrs.fill", { list: fill.map((k) => month(k, lang)).join(", ") }))}</span></p>` : "";
  if (fill.length && !lead.length) return fillLine;
  const one = a.from === a.to;
  const from = month(a.from, lang, a.from.slice(0, 4) === a.to.slice(0, 4) ? { month: "long" } : undefined);
  const text = a.all ? t("yrs.src") : one ? t("yrs.srcOne", { m: month(a.to, lang) }) : t("yrs.srcPart", { from, to: month(a.to, lang) });
  return `<p class="srcl">${uiIcon("history", 17)}<span>${esc(text)}</span></p>${fillLine}`;
}

// Consecutive months as ranges: "Jan–Nov 2025", or the month alone.
function spans(keys, lang) {
  const out = [];
  for (const k of [...keys].sort()) {
    const last = out[out.length - 1], n = Number(k.slice(0, 4)) * 12 + Number(k.slice(5));
    if (last && last.n + 1 === n) { last.to = k; last.n = n; } else out.push({ from: k, to: k, n });
  }
  return out.map((r) => (r.from === r.to ? month(r.from, lang, { month: "short", year: "numeric" })
    : `${month(r.from, lang, r.from.slice(0, 4) === r.to.slice(0, 4) ? { month: "short" } : { month: "short", year: "numeric" })}–${month(r.to, lang, { month: "short", year: "numeric" })}`)).join(", ");
}

/** Where the balance's meters came from, when Zeitarchiv is chosen for them; "" otherwise. src: one report or several. */
export function counterLine(src, lang) {
  const all = [src].flat().filter((x) => x && x.chosen === "zeitarchiv");
  if (!all.length) return "";
  const months = Object.assign({}, ...all.map((x) => x.months || {}));
  const za = Object.keys(months).filter((k) => months[k] === "za"), ha = Object.keys(months).filter((k) => months[k] !== "za");
  const loading = all.some((x) => x.loading), bad = all.map((x) => x.state).find((st) => ["none", "offline", "busy", "auth", "outdated", "setup", "grid"].includes(st));
  const why = loading ? t("src.why.loading") : bad ? t(`src.why.${bad}`) : ha.some((k) => months[k] === "ha_fallback") ? t("src.why.offline") : t("src.why.part");
  const text = !za.length ? t("src.none", { why })
    : ha.length ? t("src.part", { za: spans(za, lang), ha: spans(ha, lang), why }) : t("src.all", { za: spans(za, lang) });
  return `<p class="srcl">${uiIcon(za.length && !ha.length ? "history" : "info", 17)}<span>${esc(text)}</span></p>`;
}

// Why earlier years may be missing. What only an administrator can change is said to them alone.
function zoneNote(zone) {
  return zone ? `<p class="srcl">${uiIcon("warn", 17)}<span>${esc(t("yrs.zone", { z: zone }))}</span></p>` : "";
}

function missing(state, admin, partial) {
  if (state === "offline" || state === "busy" || (state === "ok" && partial)) return `<p class="srcl">${uiIcon("warn", 17)}<span>${esc(t(state === "ok" ? "yrs.partial" : `yrs.${state}`))}</span><button type="button" class="btn" data-act="years-retry">${esc(t("retry"))}</button></p>`;
  return admin && (state === "setup" || state === "outdated" || state === "auth") ? `<p class="srcl">${uiIcon("info", 17)}<span>${esc(t(`yrs.${state}`))}</span></p>` : "";
}

// Closed years are kept for good: an administrator can have them read anew, e.g. after a tariff changed in Zeitarchiv.
function refreshBtn(state, admin) {
  return admin && state === "ok" ? `<p class="srcl"><button type="button" class="btn" data-act="years-refresh" title="${esc(t("yrs.refreshTip"))}">${esc(t("yrs.refresh"))}</button></p>` : "";
}

/** d: the answer of balance_years; measure: pv, house or imp. */
export function yearsHtml(d, { lang, admin, measure, money, pc, stat, v2 = null }) {
  const ys = d.years, num = (v) => Math.round(v).toLocaleString(lang), kwh = (v) => `${num(v)} kWh`;
  const eur = (v) => (v == null ? "–" : v.toLocaleString(lang, { style: "currency", currency: getCurrency(), maximumFractionDigits: 0, minimumFractionDigits: 0 }));
  if (!ys.length) return `<section class="card"><div class="chead"><h3>${esc(t("yrs.title"))}</h3></div><p class="rest">${esc(t("bal.noData"))}</p>${missing(d.archive, admin, d.archive_partial)}</section>`;
  const sum = (k) => ys.reduce((a, y) => a + (y[k] || 0), 0);
  const total = { pv: sum("pv_kwh"), house: sum("house_kwh"), imp: sum("grid_import_kwh"), exp: sum("grid_export_kwh") };
  const own = ys.reduce((a, y) => a + y.house_kwh * (y.self_sufficiency || 0), 0);
  const part = (y) => (y.savings_eur == null ? y.partial?.savings_eur : null);
  const unpriced = ys.filter((y) => y.savings_eur == null && !part(y)).map((y) => y.year), gaps = ys.filter((y) => part(y)).map((y) => y.year), saved = sum("savings_eur") + ys.reduce((a, y) => a + (part(y)?.eur || 0), 0);
  const last = ys[ys.length - 1].year, first = d.first_day || `${ys[0].year}-01-01`;
  const note = (y) => (first.slice(0, 4) === String(y) && first.slice(5) !== "01-01" ? t("yrs.from", { d: new Date(`${first}T12:00:00`).toLocaleDateString(lang, { day: "numeric", month: "short" }) }) : y === last ? t("yrs.today") : "");
  const since = month(first.slice(0, 7), lang);

  const sub = [total.house > 0 ? t("bal.own", { p: pc(own / total.house) }) : "", unpriced.length && saved > 0 ? t("yrs.without", { list: unpriced.join(", ") }) : "", gaps.length ? t("yrs.withoutMonths", { list: gaps.join(", ") }) : ""].filter(Boolean);
  const top = Math.max(1, ...ys.map((y) => y.house_kwh));
  const parts = (y) => [["pv", "sun"], ["bat", "bat"], ["grid", "grid"]].map(([c, k]) => [c, (y.series || []).reduce((a, m) => a + (m[k] || 0), 0)]).filter((x) => x[1] > 0);
  const used = new Set(ys.flatMap((y) => parts(y).map((x) => x[0])));
  const bars = ys.map((y) => `<button type="button" data-act="year" data-y="${y.year}" aria-label="${esc(t("yrs.open", { y: y.year, x: kwh(y.house_kwh) }))}"><span class="col"><span class="v">${esc(num(y.house_kwh))}</span>`
    + `<span class="b" style="height:${(y.house_kwh / top * 85).toFixed(1)}%">${parts(y).map(([c, v]) => `<i style="flex:${v.toFixed(1)};--c:var(--${c})"></i>`).join("")}</span></span>`
    + `<span class="n">${y.year}<small>${esc(note(y.year))}</small></span></button>`).join("");
  const legend = [["pv", v2 ? "nw.sun" : "n.sun"], ["bat", "n.bat"], ["grid", "n.grid"]].filter(([c]) => used.has(c)).map(([c, k]) => `<span><i style="--c:var(--${c})"></i>${esc(t(k))}</span>`).join("");
  const tiles = stat(t("bal.pv"), kwh(total.pv), total.pv > 0 ? t("bal.selfUsed", { p: pc(Math.max(0, total.pv - total.exp) / total.pv) }) : "", "", { ic: "sun", c: "pv" })
    + stat(t("ahead.use"), kwh(total.house), "", "", { ic: "house", c: "mute" }) + stat(t("n.gridIn"), kwh(total.imp), "", "", { ic: "grid", c: "grid" })
    + stat(t("n.feedIn"), kwh(total.exp), "", "", { ic: "grid", c: "ret" });
  const ranges = ys.map((y) => y.archive).filter(Boolean);
  // Months from Zeitarchiv in front of the own ones, and those that fill a gap in them.
  const keys = ys.flatMap((y) => y.archive?.keys || []), filled = ys.flatMap((y) => y.archive?.fill || []), lead = keys.filter((k) => !filled.includes(k));
  const src = (lead.length ? sourceLine({ from: lead[0], to: lead[lead.length - 1], all: ys.every((y) => y.archive?.all) }, lang) : ranges.length && !keys.length ? sourceLine({ from: ranges[0].from, to: ranges[ranges.length - 1].to, all: ys.every((y) => y.archive?.all) }, lang) : "")
    + (filled.length ? `<p class="srcl">${uiIcon("history", 17)}<span>${esc(t("yrs.fill", { list: filled.map((k) => month(k, lang)).join(", ") }))}</span></p>` : "")
    + counterLine(ys.map((y) => y.source), lang);
  const about = info(t("bal.note") + (ranges.length ? t("yrs.note") : ""), t("bal.how"));
  const fromZa = (k) => (keys.length ? keys.includes(k) : ys.some((y) => y.archive && k >= y.archive.from && k <= y.archive.to)), anyZa = ranges.length > 0;
  if (v2) return v2({ ys, title: saved > 0 ? t("yrs.head", { m: since, x: eur(saved) }) : t("yrs.headPlain", { m: since }), sub: sub.slice(total.house > 0 ? 1 : 0), about, own: total.house > 0 ? own / total.house : null,
    mix: Object.fromEntries(["sun", "bat"].map((k) => [k, ys.reduce((a, y) => a + (y.series || []).reduce((b, m) => b + (m[k] || 0), 0), 0)])),
    total, measure, num, kwh, eur, note, part, parts, legend, fromZa, anyZa, warn: zoneNote(d.archive_tz) + missing(d.archive, admin, d.archive_partial),
    foot: src + (admin && d.archive === "ok" ? `<p>${esc(t("yrs.kept"))} <button type="button" class="ylink" data-act="years-refresh" title="${esc(t("yrs.refreshTip"))}">${esc(t("yrs.reread"))}</button></p>` : "") });
  let html = `<section class="card"><div class="chead"><div class="cttl"><h3>${esc(saved > 0 ? t("yrs.head", { m: since, x: money(saved) }) : t("yrs.headPlain", { m: since }))}</h3>${sub.length ? `<p class="csub">${esc(sub.join(", "))}</p>` : ""}</div>${about}</div>`
    + `<p class="csub">${esc(t("yrs.chart"))}</p><div class="yc">${bars}</div><div class="yl">${legend}</div><div class="stats">${tiles}</div>${src}${zoneNote(d.archive_tz)}${missing(d.archive, admin, d.archive_partial)}${refreshBtn(d.archive, admin)}</section>`;

  const rows = [...ys].reverse();
  const th = ["bal.pv", "ahead.use", "n.gridIn", "n.feedIn"].map((k) => `<th scope="col" class="w">${esc(t(k))}</th>`).join("");
  html += `<section class="card"><div class="chead"><h3>${esc(t("yrs.table"))}</h3></div><table class="yt"><thead><tr><th scope="col">${esc(t("per.year"))}</th>${th}<th scope="col" class="w">${esc(t("yrs.own"))}</th><th scope="col">${esc(t("yrs.saved"))}</th></tr></thead><tbody>`
    + rows.map((y) => `<tr><td><button type="button" data-act="year" data-y="${y.year}"><b>${y.year}</b>${note(y.year) ? `<small>${esc(note(y.year))}</small>` : ""}<small class="m">${esc(`${t("n.sun")} ${kwh(y.pv_kwh)}`)}</small></button></td>`
      + ["pv_kwh", "house_kwh", "grid_import_kwh", "grid_export_kwh"].map((k) => `<td class="w">${esc(kwh(y[k]))}</td>`).join("")
      + `<td class="w">${esc(pc(y.self_sufficiency))}</td><td><b>${esc(part(y) ? `≥ ${eur(part(y).eur)}` : eur(y.savings_eur))}</b>${part(y) ? `<small>${esc(t("yrs.monthsNoPrice", { n: part(y).months }))}</small>` : `<small class="m">${esc(t("bal.own", { p: pc(y.self_sufficiency) }))}</small>`}</td></tr>`).join("") + "</tbody></table></section>";

  // The same months of every year: years down on a wide card, side by side on a phone.
  const of = new Map(ys.flatMap((y) => (y.series || []).map((m) => [m.k, m[measure]]))), max = Math.max(1, ...of.values());
  const names = Array.from({ length: 12 }, (_, i) => new Date(2024, i, 1, 12).toLocaleDateString(lang, { month: "short" }));
  const color = { pv: "pv", house: "accent", imp: "grid" }[measure];
  const cell = (y, i) => {
    const k = `${y}-${String(i + 1).padStart(2, "0")}`, v = of.get(k), when = `${names[i]} ${y}`, za = v != null && fromZa(k);
    return v == null ? `<span class="c no"><span aria-hidden="true">–</span><span class="sr">${esc(`${when}: ${t("yrs.none")}`)}</span></span>`
      : `<span class="c${za ? " z" : ""}" title="${esc(za ? `${when} · ${t("yrs.za")}` : when)}" style="--c:var(--${color});--p:${Math.round(8 + v / max * 46)}%"><span class="sr">${esc(when)}${za ? ` (${esc(t("yrs.za"))})` : ""}: </span>${esc(num(v))}</span>`;
  };
  const wide = `<div class="mxg wide" style="grid-template-columns:48px repeat(12,minmax(44px,1fr))"><span></span>${names.map((n) => `<span class="h" aria-hidden="true">${esc(n)}</span>`).join("")}${rows.map((y) => `<b>${y.year}</b>${names.map((_, i) => cell(y.year, i)).join("")}`).join("")}</div>`;
  const tall = `<div class="mxg tall" style="grid-template-columns:40px repeat(${ys.length},minmax(48px,1fr))"><span></span>${ys.map((y) => `<span class="h" aria-hidden="true">${y.year}</span>`).join("")}${names.map((n, i) => `<b>${esc(n)}</b>${ys.map((y) => cell(y.year, i)).join("")}`).join("")}</div>`;
  const seg = [["pv", "n.sun"], ["house", "ahead.use"], ["imp", "n.gridIn"]].map(([k, n]) => `<button type="button" data-act="mx" data-k="${k}" aria-pressed="${k === measure}">${esc(t(n))}</button>`).join("");
  return html + `<section class="card"><div class="chead"><div class="cttl"><h3>${esc(t("yrs.months"))}</h3><p class="csub">${esc(t("yrs.monthsSub"))}</p></div><div class="seg" role="group" aria-label="${esc(t("yrs.months"))}">${seg}</div></div><div class="mxw">${wide}${tall}</div>${anyZa ? `<p class="mxk"><i aria-hidden="true"></i>${esc(t("yrs.zaKey"))}</p>` : ""}</section>`;
}
