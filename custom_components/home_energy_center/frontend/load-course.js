// How good the load forecast is: the line under "Today and tomorrow" and the sheet it opens, with the
// rating, the last days against what was expected, the course of the error and how the forecast works.
// The figures come ready from the backend (loadcourse.py) as forecast.load_course.

const q = new URL(import.meta.url).search;
const [{ esc, uiIcon }, { t }] = await Promise.all(["ui.js", "i18n.js"].map((f) => import(new URL(`./${f}${q}`, import.meta.url))));

export const COURSE_KEY = "fc:load";
const DAYS = 30; // of the first chart, and of the course's short range

export const COURSE_STYLE = `
.lcrow{display:flex;align-items:center;gap:12px;width:100%;min-height:56px;margin-top:12px;padding:9px 12px;border:1px solid transparent;border-radius:12px;background:var(--surface-alt);font:inherit;color:inherit;text-align:left;cursor:pointer}
.lcrow:hover{border-color:var(--rule-strong)}.lcrow:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.lcrow>svg{flex:none;color:var(--mute)}.lcrow>svg:last-child{transform:rotate(-90deg)}.lcrow>span:not(.lcw){flex:1;min-width:0}.lcrow b{display:block;font-weight:500;font-size:14px}.lcrow small{display:block;font-size:13px;color:var(--mute)}
.lcw{flex:none;padding:3px 10px;border-radius:99px;font-size:13px;font-weight:500;background:var(--accent-soft);color:var(--ink)}.lcw.warn{background:var(--warn-soft);color:var(--ink)}.lcw.none{background:none;border:1px solid var(--rule-strong);color:var(--mute)}
.lcv{margin:4px 0 0;font-size:20px;font-weight:500;line-height:1.3;max-width:32ch;text-wrap:balance}
.sheet .lc h4{margin:24px 0 0;font-size:15px;font-weight:600;color:var(--ink)}.lc .sub{margin:2px 0 0;font-size:13px;color:var(--mute)}
.lch{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px 12px}
.lcp{position:relative;height:150px;margin:18px 0 0 36px}.lcp.m{margin-top:30px}.lcp svg{display:block;width:100%;height:100%;overflow:visible}
.lcp .g{stroke:var(--rule);stroke-width:1}.lcp .use{fill:color-mix(in srgb,var(--use) 42%,var(--surface))}
.lcp .fc,.lcp .pl{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.lcp .pl{stroke:color-mix(in srgb,var(--faint) 62%,var(--surface))}
.lcp .mk{stroke:var(--mute);stroke-width:1.5;stroke-dasharray:6 4}.lcp .dt{fill:none;stroke:var(--faint);stroke-width:8;stroke-linecap:round;opacity:.5}.lcp .end{fill:none;stroke:var(--accent);stroke-width:9;stroke-linecap:round}
.lcp .y{position:absolute;right:calc(100% + 8px);transform:translateY(-50%);font-size:12px;color:var(--faint);white-space:nowrap;font-variant-numeric:tabular-nums}
.lcp .mkl{position:absolute;top:-17px;font-size:12px;font-weight:500;color:var(--ink);white-space:nowrap}.lcp .mkl.e{transform:translateX(-100%)}
.lcx{position:relative;height:18px;margin:4px 0 0 36px;font-size:12px;color:var(--faint)}.lcx span{position:absolute;transform:translateX(-50%);white-space:nowrap}.lcx span.a{transform:none}.lcx span.z{transform:translateX(-100%)}
.lcl{display:flex;flex-wrap:wrap;gap:4px 16px;margin-top:6px;font-size:13px;color:var(--mute)}.lcl span{display:inline-flex;align-items:center;gap:7px}.lcl i{width:10px;height:10px;border-radius:2px;background:color-mix(in srgb,var(--use) 42%,var(--surface))}.lcl i.l{width:16px;height:2px;border-radius:1px;background:var(--accent)}.lcl i.p{background:color-mix(in srgb,var(--faint) 62%,var(--surface))}
.lcn{margin:8px 0 0;font-size:13px;line-height:1.45;color:var(--mute);max-width:68ch}
.lcs{list-style:none;margin:8px 0 0;padding:0;border-top:1px solid var(--rule)}.lcs li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:1px 16px;padding:10px 0;border-bottom:1px solid var(--rule);font-size:14px}
.lcs b{font-weight:500}.lcs p{grid-column:1;margin:0;font-size:13px;line-height:1.45;color:var(--mute)}.lcs em{grid-column:2;grid-row:1/3;align-self:center;font-style:normal;font-weight:500;text-align:right;font-variant-numeric:tabular-nums}
.lc details.more{margin-top:8px;border-top:0}.lc .ahtab{margin-top:4px}.lctab{max-height:260px;overflow:auto}
@media(max-width:600px){.lcv{font-size:18px}.lc .seg{display:flex;width:100%}.lc .seg button{flex:1;justify-content:center}}
`;

const pc = (v) => `${Math.round(v)} %`;
const pc1 = (v, lang) => `${v.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;
const date = (iso, lang, o = { day: "numeric", month: "short" }) => new Date(`${iso}T12:00:00`).toLocaleDateString(lang, o);
const word = (c) => `<span class="lcw${c.state === "learning" ? " none" : c.state === "good" ? "" : " warn"}">${esc(t(`lc.w.${c.state}`))}</span>`;

const how = (c) => (c.state === "learning" ? t("lc.row.learning", { n: c.n, need: c.need }) : t("lc.row.off", { p: pc(c.pct) }));

/** What the line in the V2 design says: [sheet, label, value, small]; null while the backend has nothing to say. */
export const courseLine = (c) => (c ? [COURSE_KEY, t("lc.title"), t(`lc.w.${c.state}`), how(c)] : null);

/** The line that opens the sheet; "" while the backend has nothing to say. */
export function courseRow(c) {
  if (!c) return "";
  const sub = how(c);
  return `<button type="button" class="lcrow" data-act="ahead" data-k="${COURSE_KEY}" aria-haspopup="dialog">${uiIcon("gauge", 20)}<span><b>${esc(t("lc.row"))}</b><small>${esc(sub)}</small></span>${word(c)}${uiIcon("chev", 18)}</button>`;
}

// A round top and step for a scale from 0, with four or five lines.
function scaleOf(max) {
  const raw = Math.max(max, 1e-6) / 4, ten = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * ten).find((x) => x >= raw);
  return { step, top: Math.ceil(max / step - 1e-9) * step || step };
}

// The frame of every chart: lines and labels of the scale, the drawing, the labels below at their share of the width.
function plot({ top, step, unit = "", lang, draw, marks = "", ticks, aria, hv = "" }) {
  const y = (v) => 100 - (v / top) * 100;
  const lines = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  return `<div class="lcp${marks ? " m" : ""}"><svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="${esc(aria)}"${hv ? ` data-hv="${hv}"` : ""}>`
    + lines.map((v) => `<line class="g" x1="0" x2="100" y1="${y(v)}" y2="${y(v)}" vector-effect="non-scaling-stroke"/>`).join("") + draw(y) + "</svg>"
    + lines.map((v) => `<span class="y" style="top:${y(v)}%" aria-hidden="true">${esc(v.toLocaleString(lang, { maximumFractionDigits: 1 }) + unit)}</span>`).join("") + marks
    + `</div><div class="lcx" aria-hidden="true">${ticks.map(([x, l]) => `<span${x < 4 ? ' class="a"' : x > 96 ? ' class="z"' : ""} style="left:${x.toFixed(2)}%">${esc(l)}</span>`).join("")}</div>`;
}

const path = (pts) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(2)} ${y.toFixed(2)}`).join("");
const line = (cls, pts) => `<path class="${cls}" d="${path(pts)}" vector-effect="non-scaling-stroke"/>`;
// Up to four labels, so they fit a phone; the last day is always among them.
const ticksOf = (n) => { const k = Math.max(1, Math.ceil(n / 4)), out = []; for (let i = n - 1; i >= 0; i -= k) out.unshift(i); return out; };

/** The sheet. x: { f: the forecast, range: "30" | "all", runs: planned appliance runs, lang, kwh, stat, hv, tip, admin }. */
export function courseSheet(x) {
  const { f, lang, kwh, stat, hv, tip } = x, c = f?.load_course;
  if (!c) return null;
  const learning = c.state === "learning", days = c.days.slice(-DAYS), moved = c.cold_since != null;
  const head = `<p class="lcv">${esc(learning ? t("lc.learning", { n: c.n, need: c.need }) : t("lc.verdict", { w: t(`lc.w.${c.state}`), p: pc(c.pct), kwh: kwh(c.off_kwh) }))}</p>`
    + `<p class="sub">${esc(learning ? t("lc.learningSub") : t("lc.span", { n: c.need }) + (c.before_pct == null ? "" : ` ${t("lc.before", { n: c.need, p: pc(c.before_pct) })}`))}</p>`;
  // Tomorrow as a range: whole kWh, with a decimal in a home that uses little. Nothing if both ends read the same.
  const ends = c.band && f.load_tomorrow ? c.band.map((x) => x * f.load_tomorrow.kwh) : null;
  const [lo, hi] = ends ? ends.map((v) => v.toLocaleString(lang, { maximumFractionDigits: ends[1] < 10 ? 1 : 0 })) : [];
  const band = ends && lo !== hi ? `<p class="lcn">${esc(t("lc.band", { a: lo, b: hi }))}</p>` : "";
  const bias = Math.round(c.bias_pct || 0);
  const figures = learning ? "" : `<div class="stats">${moved ? stat(t("lc.plain"), pc(c.plain_pct), t("lc.plainSub")) : ""}`
    + stat(t("lc.bias"), Math.abs(bias) < 3 ? t("lc.even") : t(bias < 0 ? "lc.low" : "lc.high", { p: pc(Math.abs(bias)) }), t("lc.biasSub"))
    + stat(t("lc.hits"), t("lc.of", { n: c.hits, all: c.need }), t("lc.hitsSub")) + "</div>";

  let first = "";
  if (days.length > 1) {
    const s = scaleOf(Math.max(...days.map((d) => Math.max(d.kwh, d.fc)))), n = days.length, w = 100 / n, mid = (i) => w * (i + 0.5);
    hv("lcdays", { n, c: "accent", at: (i) => {
      const d = days[i];
      return { html: tip(date(d.day, lang, { weekday: "short", day: "numeric", month: "short" }) + (d.temp == null ? "" : ` · ${t("lc.deg", { v: d.temp })}`),
        [["use", t("lc.used"), kwh(d.kwh)], ["accent", t("lc.expected"), kwh(d.fc)]], d.live ? "" : t("lc.calc")) };
    } });
    const live = c.days.find((d) => d.live), hour = f.load_hits?.fc_hour_pct;
    first = `<h4>${esc(t("lc.days"))}</h4><p class="sub">${esc(t("lc.daysSub", { n }))}</p>`
      + plot({ ...s, lang, hv: "lcdays", aria: t("lc.days"), ticks: ticksOf(n).map((i) => [mid(i), date(days[i].day, lang)]),
        draw: (y) => days.map((d, i) => `<rect class="use" x="${(w * i + w * 0.1).toFixed(2)}" width="${(w * 0.8).toFixed(2)}" y="${y(d.kwh).toFixed(2)}" height="${(100 - y(d.kwh)).toFixed(2)}"/>`).join("") + line("fc", days.map((d, i) => [mid(i), y(d.fc)])) })
      + `<div class="lcl"><span><i></i>${esc(t("lc.used"))}</span><span><i class="l"></i>${esc(t("lc.expected"))}</span></div>`
      + (hour == null ? "" : `<p class="lcn">${esc(t("lc.hour", { n: f.load_hits.days.length, p: pc(hour) }))}</p>`)
      + (days[0].live ? "" : `<p class="lcn">${esc(live ? t("lc.calcUntil", { temp: moved, d: date(live.day, lang, { day: "numeric", month: "long" }) }) : t("lc.calcAll", { temp: moved }))}</p>`);
  }

  let second = "";
  if (c.curve.length > 1) {
    const all = x.range !== "30" || c.curve.length <= DAYS, cu = all ? c.curve : c.curve.slice(-DAYS), n = cu.length, at = (i) => (i / (n - 1)) * 100;
    const s = scaleOf(Math.max(5, ...cu.map((p) => Math.max(p[1], moved ? p[2] : 0)))), since = cu.findIndex((p) => p[0] === c.cold_since);
    hv("lccurve", { n, edge: true, line: true, c: "accent", at: (i) => ({ y: 1 - cu[i][1] / s.top, html: tip(t("lc.until", { n: c.need, d: date(cu[i][0], lang) }),
      [["accent", t("lc.fc"), pc(cu[i][1])], ...(moved ? [["faint", t("lc.plain"), pc(cu[i][2])]] : [])]) }) });
    second = `<div class="lch"><div><h4>${esc(t("lc.better"))}</h4><p class="sub">${esc(t("lc.betterSub", { n: c.need }))}</p></div>`
      + (c.curve.length > DAYS ? `<div class="seg" role="group" aria-label="${esc(t("lc.range"))}">${["30", "all"].map((r) => `<button type="button" data-act="lcrange" data-k="${r}" aria-pressed="${(r === "all") === all}">${esc(t(`lc.r.${r}`))}</button>`).join("")}</div>` : "") + "</div>"
      + plot({ ...s, unit: " %", lang, hv: "lccurve", aria: t("lc.better"), ticks: ticksOf(n).map((i) => [at(i), date(cu[i][0], lang)]),
        marks: since > 0 ? `<span class="mkl${at(since) > 55 ? " e" : ""}" style="left:${at(since).toFixed(2)}%">${esc(t("lc.since", { d: date(c.cold_since, lang) }))}</span>` : "",
        draw: (y) => (since > 0 ? `<line class="mk" x1="${at(since)}" x2="${at(since)}" y1="0" y2="100" vector-effect="non-scaling-stroke"/>` : "")
          + (moved ? line("pl", cu.map((p, i) => [at(i), y(p[2])])) : "") + line("fc", cu.map((p, i) => [at(i), y(p[1])])) + `<path class="end" d="M100 ${y(cu[n - 1][1])}h0" vector-effect="non-scaling-stroke"/>` })
      + (moved ? `<div class="lcl"><span><i class="l"></i>${esc(t("lc.fc"))}</span><span><i class="l p"></i>${esc(t("lc.plain"))}</span></div>` : "")
      + `<p class="lcn">${esc(t("lc.curveNote"))}</p>`;
  }

  const kind = f.profile?.tomorrow, temp = f.temp_info, tom = f.temp?.tomorrow;
  const cold = !temp ? [t("lc.coldNone"), t("lc.off")]
    : temp.state === "on" ? [t("lc.coldOn", { n: c.cold?.days ?? 0 }) + (tom == null || Math.abs(tom) < 0.5 ? "" : t(tom > 0 ? "tl.note.colder" : "tl.note.milder", { kwh: Math.abs(tom) })), t("lc.perDeg", { kwh: temp.per_degree })]
      : [t(`tl.note.temp.${temp.state}`, { days: temp.days, need: temp.need }).trim(), t(temp.state === "learning" || temp.state === "warm" ? "lc.w.learning" : "lc.off")];
  // Why these days: the ones that came closer lately. Said only if tomorrow really takes them and they differ.
  const pick = f.profile_pick, told = pick && pick.by_kind === Boolean(kind?.kind) && pick.kind_pct !== pick.plain_pct;
  const near = told ? { n: pick.n, a: pc1(Math.min(pick.kind_pct, pick.plain_pct), lang), b: pc1(Math.max(pick.kind_pct, pick.plain_pct), lang) } : null;
  const why = near ? t(pick.by_kind ? "lc.s.pickKind" : "lc.s.pickPlain", near) : t(kind?.kind ? "lc.s.kindText" : "lc.s.plainText");
  const steps = [
    [t("lc.s.kind"), why, t(`lc.k.${kind?.kind || "plain"}`, { n: kind?.days ?? f.profile_days })],
    [t("lc.s.cold"), ...cold],
    [t("lc.s.runs"), t("lc.s.runsText"), x.runs ? t("lc.runs", { n: x.runs }) : t("lc.none")],
  ];
  const how = `<h4>${esc(t("lc.how"))}</h4><p class="sub">${esc(t("lc.howSub"))}</p><ol class="lcs">${steps.map(([a, b, v]) => `<li><b>${esc(a)}</b><p>${esc(b)}</p><em>${esc(v)}</em></li>`).join("")}</ol>`;

  const more = (title, inner) => `<details class="more"><summary>${uiIcon("chev", 18)}${esc(title)}</summary>${inner}</details>`;
  const pts = c.days.filter((d) => d.felt != null);
  let dots = "";
  if (c.cold && pts.length > 4) {
    const temps = pts.map((d) => d.felt), lo = Math.floor(Math.min(...temps) / 5) * 5, hi = Math.max(15, Math.ceil(Math.max(...temps) / 5) * 5), px = (v) => ((v - lo) / (hi - lo)) * 100;
    const fit = (v) => c.cold.base_kwh + c.cold.per_degree * Math.max(0, 12 - v), s = scaleOf(Math.max(fit(lo), ...pts.map((d) => d.kwh)));
    const step = hi - lo > 25 ? 10 : 5;
    dots = more(t("lc.learnt"), `<p class="sub">${esc(t("lc.learntSub"))}</p>` + plot({ ...s, lang, aria: t("lc.learntAria", { kwh: c.cold.per_degree }),
      ticks: Array.from({ length: Math.floor((hi - lo) / step) + 1 }, (_, i) => lo + i * step).map((v) => [px(v), t("lc.deg", { v })]),
      draw: (y) => `<path class="dt" d="${pts.map((d) => `M${px(d.felt).toFixed(2)} ${y(d.kwh).toFixed(2)}h0`).join("")}" vector-effect="non-scaling-stroke"/>` + line("fc", [lo, 12, hi].map((v) => [px(v), y(Math.max(0, fit(v)))])) }));
  }
  const table = c.days.length ? more(t("lc.table"), `<div class="lctab" tabindex="0"><table class="ahtab"><thead><tr>${["lc.day", "lc.expected", "lc.used", "lc.offBy"].map((k) => `<th scope="col">${esc(t(k))}</th>`).join("")}</tr></thead><tbody>`
    + [...c.days].reverse().map((d) => `<tr><th scope="row">${esc(date(d.day, lang))}</th><td>${esc(kwh(d.fc))}</td><td>${esc(kwh(d.kwh))}</td><td>${d.kwh > 0 ? esc(pc(Math.abs(d.fc - d.kwh) / d.kwh * 100)) : "–"}</td></tr>`).join("") + "</tbody></table></div>") : "";
  return {
    title: t("lc.title"), ic: "house", col: "accent",
    body: `<div class="lc">${head}${band}${figures}${first}${second}${how}${dots}${table}</div>`,
    acts: x.admin && (!temp || temp.state === "no_forecast") ? [`<button type="button" class="btn" data-act="lcset">${uiIcon("thermo", 18)}${esc(t("lc.setup"))}</button>`] : [],
  };
}
