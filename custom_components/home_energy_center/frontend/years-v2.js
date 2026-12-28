// All years of the balance in the V2 design: one sentence, one row per year, and the months of all years
// side by side. The bars show one year against the mean of the others; the heat map below stands in the
// same columns, one row per year, and a tap on a field chooses year and month for both.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t }, { shareBar, tariffRow, prepayRow, hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("balance-v2.js")]);

const COLOR = { pv: "pv", house: "mute", imp: "grid" };
const MEASURES = [["pv", "bal.pv"], ["house", "ahead.use"], ["imp", "n.gridIn"]];
const key = (y, i) => `${y}-${String(i + 1).padStart(2, "0")}`;

/** x: the figures yearsHtml has worked out; rows: the figures' rows of the balance. */
export function yearsPage(P, x) {
  const { ys, title, sub, about, own, mix, rows, warn, foot } = x;
  return `<div class="bgrid yg"><section class="card bmain"><div class="chead"><div class="cttl"><h3>${esc(hold(title))}</h3>${sub.length ? `<p class="csub">${esc(sub.join(" · "))}</p>` : ""}</div><span class="btools">${about}</span></div>${shareBar(P, own, mix)}${warn}</section>`
    + yearRows(P, x) + months(P, x)
    + `<div class="bcol"><section class="card brows"><ul>${rows}</ul></section><section class="card brows"><ul>${prepayRow(P)}${tariffRow(P)}</ul></section></div>`
    + (foot ? `<div class="yfoot">${foot}</div>` : "") + "</div>";
}

function yearRows(P, { ys, kwh, eur, note, part, parts, legend }) {
  const top = Math.max(1, ...ys.map((y) => y.house_kwh));
  const cell = (label, v) => `<span class="w"><span class="sr">${esc(label)} </span>${esc(v)}</span>`;
  const row = (y) => {
    const p = part(y), own = P._pc(y.self_sufficiency), saved = p ? `≥ ${eur(p.eur)}` : eur(y.savings_eur);
    return `<li><button type="button" class="yy" data-act="year" data-y="${y.year}"><span class="y"><b>${y.year}</b>${note(y.year) ? `<small>${esc(note(y.year))}</small>` : ""}</span>`
      + `<span class="bw"><span class="ybar" style="width:${(y.house_kwh / top * 100).toFixed(1)}%" aria-hidden="true">${parts(y).map(([c, v]) => `<i style="flex:${v.toFixed(1)};background:var(--${c})"></i>`).join("")}</span><small class="m">${esc(hold(t("yrs.line", { x: kwh(y.house_kwh), p: own })))}</small></span>`
      + cell(t("ahead.use"), kwh(y.house_kwh)) + cell(t("bal.pv"), kwh(y.pv_kwh)) + cell(t("n.gridIn"), kwh(y.grid_import_kwh)) + cell(t("n.feedIn"), kwh(y.grid_export_kwh)) + cell(t("v2.aut"), own)
      + `<span class="s"><b>${esc(saved)}</b><small${p ? "" : ' class="m"'}>${esc(p ? t("yrs.monthsNoPrice", { n: p.months }) : t("yrs.savedLow"))}</small></span>${uiIcon("chev", 16)}</button></li>`;
  };
  const head = ["per.year", "yrs.from.src", "ahead.use", "bal.pv", "n.gridIn", "n.feedIn", "v2.aut", "yrs.saved"].map((k) => `<span>${esc(t(k))}</span>`).join("");
  return `<section class="card yrows"><h3>${esc(t("yrs.table"))}</h3><div class="yh" aria-hidden="true">${head}<span></span></div><ul>${[...ys].reverse().map(row).join("")}</ul><div class="yl">${legend}</div></section>`;
}

// The month chosen last; before that the newest one that is over, so its comparison means something.
function chosen(P, ys, of, now) {
  const p = P._yrPick, has = (k) => of.get(k) != null;
  if (p && has(p)) return p;
  const all = [...of.keys()].filter(has).sort(), over = all.filter((k) => k < now);
  return over[over.length - 1] || all[all.length - 1] || null;
}

function months(P, { ys, measure, num, kwh, fromZa, anyZa }) {
  const lang = P._lang, now = P._haNow().date.slice(0, 7);
  const of = new Map(ys.flatMap((y) => (y.series || []).map((m) => [m.k, m[measure]])));
  const pick = chosen(P, ys, of, now);
  if (!pick) return "";
  const year = Number(pick.slice(0, 4)), at = Number(pick.slice(5)) - 1, max = Math.max(1, ...[...of.values()].filter((v) => v != null));
  const name = (i, month) => new Date(2024, i, 1, 12).toLocaleDateString(lang, { month });
  // The running month is not over: it does not count towards the mean of the others.
  const mean = (i) => {
    const v = ys.filter((y) => y.year !== year && key(y.year, i) !== now).map((y) => of.get(key(y.year, i))).filter((z) => z != null);
    return v.length ? v.reduce((a, z) => a + z, 0) / v.length : null;
  };
  const all = Array.from({ length: 12 }, (_, i) => i), v = of.get(pick), m = mean(at), p = m > 0 ? Math.round((v / m - 1) * 100) : null;
  const seg = MEASURES.map(([k, n]) => `<button type="button" data-act="mx" data-k="${k}" aria-pressed="${k === measure}">${esc(t(n))}</button>`).join("");
  const bars = all.map((i) => {
    const w = of.get(key(year, i)), o = mean(i);
    return `<button type="button" data-act="mxp" data-k="${key(year, i)}" aria-pressed="${i === at}"${w == null ? " disabled" : ""} aria-label="${esc(`${name(i, "long")} ${year}: ${w == null ? t("yrs.none") : kwh(w)}`)}">${w == null ? "" : `<i style="height:${(w / max * 82).toFixed(1)}%"></i>`}${o == null ? "" : `<u style="bottom:calc(24px + ${(o / max * 82).toFixed(1)}%)"></u>`}<em><span class="lw">${esc(name(i, "short"))}</span><span class="ln">${esc(name(i, "narrow"))}</span></em></button>`;
  }).join("");
  const field = (y, i) => {
    const k = key(y, i), w = of.get(k), za = w != null && fromZa(k), when = `${name(i, "long")} ${y}`;
    return w == null ? `<span class="no"><span class="sr">${esc(`${when}: ${t("yrs.none")}`)}</span></span>`
      : `<button type="button" data-act="mxp" data-k="${k}" aria-pressed="${k === pick}"${za ? ' class="z"' : ""} style="--q:${(w / max).toFixed(3)}" aria-label="${esc(`${when}: ${kwh(w)}${za ? ` (${t("yrs.za")})` : ""}`)}"><span>${esc(num(w))}</span></button>`;
  };
  const heat = [...ys].reverse().map((y) => `<div class="hr${y.year === year ? " on" : ""}"><span aria-hidden="true">${y.year}</span><div class="hm12">${all.map((i) => field(y.year, i)).join("")}</div></div>`).join("");
  const cmp = pick === now ? t("yrs.today") : p == null ? "" : t("yrs.cmp", { p });
  return `<section class="card ymon" data-m="${measure}" style="--c:var(--${COLOR[measure]})"><div class="ymh"><h3>${esc(t("yrs.months"))}</h3><div class="seg" role="group" aria-label="${esc(t("yrs.months"))}">${seg}</div></div>`
    + `<div class="mb12">${bars}</div>${heat}`
    + `<div class="yscale" aria-hidden="true">${esc(t("yrs.little"))}${[0, .25, .5, .75, 1].map((s) => `<i style="--q:${s}"></i>`).join("")}${esc(t("yrs.much"))}${anyZa ? `<span><i class="z"></i>${esc(t("yrs.za"))}</span>` : ""}</div>`
    + `<div class="yl"><span><i style="--c:var(--${COLOR[measure]})"></i>${year}</span>${ys.length > 1 ? `<span><i class="ln"></i>${esc(t("yrs.mean"))}</span>` : ""}</div>`
    + `<div class="ypick" aria-live="polite"><span><b>${esc(`${name(at, "long")} ${year}`)}</b>${cmp ? `<small>${esc(cmp)}</small>` : ""}</span><b>${esc(kwh(v))}</b></div></section>`;
}

export const YEARSV2_STYLE = `
.bgrid.yg{grid-template-areas:"main" "years" "months" "col" "foot"}.yg>.bmain{grid-area:main}.yg>.yrows{grid-area:years}.yg>.ymon{grid-area:months}.yg>.bcol{grid-area:col}.yg>.yfoot{grid-area:foot}
@container (min-width:820px){.bgrid.yg{grid-template-areas:"main col" "months col" "years years" "foot foot";grid-template-rows:auto 1fr}}
.yg .card>h3,.ymh h3{margin:0;font-size:17px;line-height:1.3;font-weight:600;letter-spacing:-.015em}
.yrows ul{list-style:none;margin:0;padding:0}.yrows li+li{border-top:1px solid var(--rule)}
.yy,.yh{display:grid;grid-template-columns:58px minmax(0,1fr) auto 16px;gap:2px 12px;align-items:center}.yh,.yy .w{display:none}
.yy{width:100%;min-height:64px;margin:0;padding:9px 0;border:0;background:none;color:inherit;font:inherit;font-size:15px;line-height:1.35;text-align:left;font-variant-numeric:tabular-nums;cursor:pointer}.yy b{font-weight:600}
.yy small{display:block;font-size:13px;color:var(--mute)}.yy .y small{white-space:nowrap}.yy .s{text-align:right;white-space:nowrap}.yy>svg{color:var(--faint);transform:rotate(-90deg)}.yy:hover .y b{color:var(--accent)}
.ybar{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden}.ybar i{display:block;min-width:2px}.ybar+small{margin-top:5px}
.yrows .yl,.ymon .yl{font-size:13px;margin-top:10px}.ymon .yl i.ln{width:18px;height:3px;background:var(--ink)}
@container (min-width:820px){.yy,.yh{grid-template-columns:74px minmax(110px,1fr) repeat(5,minmax(74px,auto)) minmax(90px,auto) 16px;gap:16px}.yy,.yh{grid-template-columns:74px minmax(100px,1fr) repeat(4,88px) 96px 104px 16px}
.yh{display:grid;padding:12px 0 6px;font-size:13px;color:var(--mute);text-align:right}.yh :nth-child(-n+2){text-align:left}.yy .w{display:block;text-align:right;white-space:nowrap}.yy small.m{display:none}.yy{min-height:56px}}
.ymh{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px}
.mb12,.hm12{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:3px}.mb12{height:170px;margin:14px 0 0 40px}
.mb12 button{position:relative;min-width:0;padding:0;border:0;border-radius:8px;background:none;color:var(--mute);font:inherit;cursor:pointer}.mb12 button:disabled{cursor:default}.mb12 [aria-pressed=true]{background:var(--surface-alt)}
.mb12 i,.mb12 u{position:absolute;margin:auto}.mb12 i{left:15%;right:15%;max-width:44px;bottom:24px;min-height:2px;border-radius:4px 4px 0 0;background:var(--c)}.mb12 u{left:4%;right:4%;max-width:58px;height:3px;border-radius:2px;background:var(--ink)}
.mb12 em{position:absolute;left:0;right:0;bottom:3px;font-size:12px;line-height:18px;font-style:normal;text-align:center}.mb12 [aria-pressed=true] em{color:var(--ink);font-weight:600}.mb12 .lw{display:none}
.hr{display:grid;grid-template-columns:40px minmax(0,1fr);align-items:center;margin-top:3px;font-size:13px;color:var(--mute);font-variant-numeric:tabular-nums}.hr.on>span{color:var(--ink);font-weight:600}
/* How strong the colour gets: on a wide card the figures stand on it and must stay readable. */
.ymon{--cap:92}.hm12 button,.yscale i{background:color-mix(in srgb,var(--c) calc(8% + var(--q)*var(--cap)*1%),var(--surface))}
.hm12 button,.hm12 .no{position:relative;box-sizing:border-box;height:34px;min-width:0;padding:0;border:0;border-radius:6px;color:var(--ink);font:inherit;font-weight:500;overflow:hidden}.hm12 button{cursor:pointer}.hm12 button>span{display:none}.hm12 .no{border:1px dashed var(--rule-strong)}
.hm12 [aria-pressed=true]{outline:2px solid var(--accent);outline-offset:1px;font-weight:600}.hm12 .z::after,.yscale i.z::after{content:"";position:absolute;top:0;right:0;border:solid transparent;border-width:0 8px 8px 0;border-right-color:var(--ink);opacity:.45}
@container (min-width:600px){.mb12{height:200px;margin-left:56px}.hr{grid-template-columns:56px minmax(0,1fr)}.hm12 button>span,.mb12 .lw{display:inline}.mb12 .ln{display:none}.hm12 button,.hm12 .no{height:36px}.ymon .yscale{margin-left:56px}
.ymon[data-m=pv]{--cap:84}.ymon[data-m=house]{--cap:34}.ymon[data-m=imp]{--cap:70}:host([dark]) .ymon[data-m=pv]{--cap:40}:host([dark]) .ymon[data-m=house]{--cap:34}:host([dark]) .ymon[data-m=imp]{--cap:47}}
.yscale{display:flex;flex-wrap:wrap;align-items:center;gap:4px 7px;margin:12px 0 0 40px;font-size:13px;color:var(--mute)}.yscale i{position:relative;width:20px;height:10px;border-radius:3px}.yscale span{display:inline-flex;align-items:center;gap:6px;margin-left:10px}.yscale i.z{background:var(--surface-alt);overflow:hidden}
.ypick{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:52px;margin-top:12px;padding-top:12px;border-top:1px solid var(--rule);font-size:15px;line-height:1.4;font-variant-numeric:tabular-nums}.ypick b{font-weight:600}.ypick>b{white-space:nowrap}.ypick small{display:block;font-size:13px;color:var(--mute)}
.yfoot{padding:0 4px;font-size:13px;line-height:1.5;color:var(--mute)}.yfoot .srcl{margin:0 0 6px;padding:0;border:0}.yfoot p{margin:0}.ylink{min-height:44px;padding:0 4px;border:0;background:none;color:var(--accent);font:inherit;font-weight:600;cursor:pointer}
:is(.yy,.mb12 button,.hm12 button,.ylink):focus-visible{outline:2px solid var(--accent);outline-offset:1px;border-radius:8px}
.per.all:has(>.pc:only-child) .pc{justify-content:flex-end}
`;
