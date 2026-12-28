// The year in review in the V2 design: what the sun saved, every day of the year as a field, the days worth
// naming and the year before beside it. Hovering a field reads its day, a click keeps it; the arrow keys go
// through the days. The page never projects anything: a year that is not over says up to when it counts.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon, guessPv }, { hold, shareBar }, { deviceIcon }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js"), mod("devicecheck-v2.js")]);

const at = (iso) => new Date(`${iso}T12:00:00`);
const date = (P, iso, o = { day: "numeric", month: "long" }) => at(iso).toLocaleDateString(P._lang, o);
const month = (P, i, f = "long") => new Date(2024, i, 1, 12).toLocaleDateString(P._lang, { month: f });
const kwh = (P, v, d = 0) => P._kwh(v, d).replace(" ", "\u00a0");
const eur = (P, v) => v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: 0, maximumFractionDigits: 0 });

/** What a field's colour can show. zero: the scale begins at nothing, else at the lowest day. */
const MEASURES = {
  own: { n: "v2.aut", c: "accent", v: (d) => d.own, zero: true },
  pv: { n: "rv.sun", c: "pv", v: (d) => d.pv, zero: true },
  eur: { n: "rv.costs", c: "grid", v: (d) => d.eur },
  house: { n: "ahead.use", c: "use", v: (d) => d.house },
};
const data = (P) => P._revs?.[P._revYear ?? "now"]?.data || null;
/** A year without solar power, also one before the roof was there, is told by its costs and its use. */
const sunny = (x) => x.total.pv_kwh >= 1;
const priced = (x) => x.total.import_cost_eur != null;
const measures = (P, x) => (sunny(x) ? ["own", "pv", priced(x) && "eur"] : [priced(x) && "eur", "house"]).filter(Boolean);
const measure = (P, x) => { const all = measures(P, x); return all.includes(P._revM) ? P._revM : all[0]; };
const chosen = (P, x) => x.days.find((d) => d.d === P._revD) || x.days.find((d) => d.d === (x.best.sun || x.best.dear)) || x.days[x.days.length - 1];

/** The answer in a few words, for the row on the balance page. */
export function reviewWords(P, year = null) {
  const x = P._revs?.[year ?? "now"]?.data;
  return x?.total ? headline(P, x) : "";
}

function headline(P, x) {
  const from = x.since ? t("rv.since", { m: date(P, x.since, { month: "long" }) }) : String(x.year), T = x.total;
  if (sunny(x)) return T.savings_eur >= 1 ? t("rv.saved", { y: from, x: eur(P, T.savings_eur) }) : t("rv.plain", { y: x.year });
  return priced(x) ? t("rv.cost", { y: from, x: eur(P, T.import_cost_eur) }) : t("rv.plain", { y: x.year });
}

const versus = (a, b) => { const p = b > 0 ? Math.round((a / b - 1) * 100) : null; return p == null ? "–" : p ? t(p > 0 ? "rv.more" : "rv.less", { p: Math.abs(p) }) : t("rv.same"); };

function subline(P, x) {
  const T = x.total, B = x.before, out = [];
  if (sunny(x) && T.self_sufficiency != null) {
    const n = B?.self_sufficiency != null ? Math.round(T.self_sufficiency * 100) - Math.round(B.self_sufficiency * 100) : null;
    const than = n == null ? "" : n ? t(Math.abs(n) === 1 ? "rv.point" : "rv.points", { n: Math.abs(n), more: n > 0, y: x.year - 1 }) : t("rv.pointsSame", { y: x.year - 1 });
    out.push(t(T.battery_out_kwh >= 1 ? "rv.fromBoth" : "rv.fromSun", { p: P._pc(T.self_sufficiency), than }));
  } else out.push(t("rv.used", { x: kwh(P, T.house_kwh), than: B?.house_kwh > 0 ? t(Math.round((T.house_kwh / B.house_kwh - 1) * 100) ? "rv.usedThan" : "rv.usedSame", { v: versus(T.house_kwh, B.house_kwh), y: x.year - 1 }) : "" }));
  if (x.left) out.push(t(x.left === 1 ? "rv.leftOne" : "rv.left", { n: x.left }));
  return out.join(" ");
}

// ---------- every day ----------

const words = (P, x, d) => [sunny(x) ? t("v2.autP", { p: P._pc(d.own) }) : t("rv.dayUse", { x: kwh(P, d.house, 1) }), sunny(x) && t("rv.daySun", { x: kwh(P, d.pv, 1) }), priced(x) && t("rv.dayCost", { x: P._money(d.eur) })].filter(Boolean).join(", ") + (d.full ? "" : ` (${t("rv.gaps")})`);
const reading = (P, x, d) => `<div aria-live="polite"><b>${esc(date(P, d.d, { weekday: "long", day: "numeric", month: "long" }))}</b><small>${esc(hold(words(P, x, d)))}</small></div><button type="button" class="btn" data-act="rv-day" data-day="${d.d}">${esc(t("rv.open"))}</button>`;

function fields(P, x) {
  const k = MEASURES[measure(P, x)], at_ = new Map(x.days.map((d) => [d.d, d])), vals = x.days.filter((d) => d.full).map(k.v), sel = chosen(P, x);
  const max = k === MEASURES.own ? 1 : Math.max(0.01, ...vals), min = k.zero || !vals.length ? 0 : Math.min(...vals);
  const q = (d) => Math.max(0, Math.min(1, (k.v(d) - min) / (max - min || 1))).toFixed(3);
  const rows = Array.from({ length: 12 }, (_, m) => {
    const n = new Date(x.year, m + 1, 0, 12).getDate();
    const cells = Array.from({ length: 31 }, (_, i) => {
      const iso = `${x.year}-${String(m + 1).padStart(2, "0")}-${String(i + 1).padStart(2, "0")}`, d = at_.get(iso);
      return i >= n ? '<i class="x"></i>' : !d ? '<i class="no"></i>' : `<i data-day="${iso}"${d === sel ? ' class="on"' : ""} style="--q:${q(d)}"></i>`;
    }).join("");
    return `<div><span>${esc(month(P, m, "short").replace(".", ""))}</span>${cells}</div>`;
  }).join("");
  const own = k === MEASURES.own;
  return `<div class="rvg" tabindex="0" role="slider" aria-label="${esc(t("rv.pick"))}" aria-valuemin="0" aria-valuemax="${x.days.length - 1}" aria-valuenow="${x.days.indexOf(sel)}" aria-valuetext="${esc(`${date(P, sel.d)}: ${words(P, x, sel)}`)}" style="--c:var(--${k.c})">${rows}</div>`
    + `<div class="rvs" style="--c:var(--${k.c})" aria-hidden="true">${esc(own ? "0 %" : t("yrs.little"))}${[0, .25, .5, .75, 1].map((s) => `<i style="--q:${s}"></i>`).join("")}${esc(own ? "100 %" : t("yrs.much"))}</div>`
    + `<div class="rvp">${reading(P, x, sel)}</div>`;
}

function calendar(P, x) {
  const all = measures(P, x), k = measure(P, x);
  if (!x.days.length) return `<p class="dcnote rvn">${esc(t("rv.onlyMonths"))}</p>`;
  const seg = all.length > 1 ? `<div class="seg" role="group" aria-label="${esc(t("rv.colour"))}">${all.map((m) => `<button type="button" data-act="rv-m" data-k="${m}" aria-pressed="${m === k}">${esc(t(MEASURES[m].n))}</button>`).join("")}</div>` : "";
  return `<div class="rvh"><h4>${esc(x.since ? t("rv.daysSince", { d: date(P, x.since) }) : t("rv.days", { y: x.year }))}</h4>${seg}</div>${fields(P, x)}`;
}

/** Shows a day's figures; `keep`: it stays chosen, else only while the mouse is on it. */
function show(P, box, iso, keep) {
  const x = data(P), d = x?.days.find((y) => y.d === iso);
  if (!d) return;
  if (keep) P._revD = iso;
  box._over = keep ? null : iso;
  if (box.querySelector("i.on")?.dataset.day === iso) return;
  box.querySelector("i.on")?.classList.remove("on");
  box.querySelector(`[data-day="${iso}"]`)?.classList.add("on");
  box.setAttribute("aria-valuenow", x.days.indexOf(d));
  box.setAttribute("aria-valuetext", `${date(P, d.d)}: ${words(P, x, d)}`);
  box.parentElement.querySelector(".rvp").innerHTML = reading(P, x, d);
}

/** The mouse over the fields reads the day under it; off them the chosen one is back. A finger drawn across chooses. */
export function hoverReview(P, e) {
  const box = P.shadowRoot.querySelector("#review .rvg");
  if (!box) return;
  if (e.pointerType !== "mouse") { if (e.target.closest?.(".rvg")) pickReview(P, P.shadowRoot.elementFromPoint(e.clientX, e.clientY)); return; }
  const f = e.target.closest?.(".rvg [data-day]");
  if (f) show(P, box, f.dataset.day, false);
  else if (box._over && !e.target.closest?.(".rvg")) show(P, box, chosen(P, data(P)).d, true);
}

/** A click on a field keeps its day. */
export function pickReview(P, el) {
  const f = el?.closest?.(".rvg [data-day]");
  if (f) show(P, f.closest(".rvg"), f.dataset.day, true);
  return !!f;
}

/** The arrow keys: a day to the side, a month up or down. */
export function keyReview(P, e) {
  const box = e.target.closest?.(".rvg"), x = box && data(P), n = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -30, ArrowDown: 30, Home: -1e3, End: 1e3 }[e.key];
  if (!x || !n) return;
  e.preventDefault();
  const i = x.days.findIndex((d) => d.d === (box._over || chosen(P, x).d));
  show(P, box, x.days[Math.max(0, Math.min(x.days.length - 1, i + n))].d, true);
}

// ---------- the cards ----------

function row({ ic, c, n, sub = "", v = "", s = "", act = "" }) {
  const tag = act ? "button" : "div";
  return `<li><${tag}${act ? ` type="button" ${act}` : ""} class="brow" style="--c:var(--${c})"><span class="bi">${ic}</span><span class="n">${esc(n)}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span>`
    + `<span class="v"><b>${esc(hold(v))}</b>${s ? `<small>${esc(hold(s))}</small>` : ""}</span>${act ? uiIcon("chev", 16) : ""}</${tag}></li>`;
}

function best(P, x) {
  const b = x.best, day = (iso) => x.days.find((d) => d.d === iso), name = (iso) => date(P, iso), go = (iso, m) => `data-act="rv-pick" data-day="${iso}" data-k="${m}"`;
  const out = [], sun = b.sun && day(b.sun), dear = b.dear && day(b.dear), cheap = b.cheap && day(b.cheap), m = b.month && month(P, Number(b.month.m.slice(5)) - 1);
  if (sun) out.push(row({ ic: tileIcon("sun"), c: "pv", n: t("rv.bestSun"), sub: name(b.sun), v: kwh(P, sun.pv, 1), act: go(b.sun, "pv") }));
  if (b.free) out.push(row({ ic: uiIcon("leaf", 20), c: "accent", n: t("rv.free"), sub: b.free.row > 1 ? t("rv.row", { n: b.free.row, d: name(b.free.first) }) : t("rv.freeWhat"), v: String(b.free.n), act: go(b.free.first, "own") }));
  if (m && sunny(x)) out.push(row({ ic: uiIcon("balance", 20), c: "use", n: t("rv.bestMonth"), sub: m, v: P._pc(b.month.own), s: t("v2.aut") }));
  if (dear) out.push(row({ ic: uiIcon("euro", 20), c: "grid", n: t("rv.dear"), sub: name(b.dear), v: P._money(dear.eur), s: t("rv.fromGrid", { x: kwh(P, dear.imp, 1) }), act: go(b.dear, "eur") }));
  if (cheap) out.push(row({ ic: uiIcon("leaf", 20), c: "accent", n: t("rv.cheap"), sub: name(b.cheap), v: P._money(cheap.eur), s: kwh(P, cheap.house, 1), act: go(b.cheap, "eur") }));
  if (m && !sunny(x) && b.month.eur != null) out.push(row({ ic: uiIcon("balance", 20), c: "use", n: t("rv.cheapMonth"), sub: m, v: eur(P, b.month.eur), s: kwh(P, b.month.house) }));
  return out.length ? `<section class="card brows rv2"><h4 class="dch">${esc(t("rv.best"))}</h4><ul>${out.join("")}</ul></section>` : "";
}

function parts(P, x) {
  const T = x.total, out = [], plant = P._hasPlant?.() ? 'data-act="bview" data-k="plant"' : "";
  if (T.ev_kwh >= 10) out.push(row({ ic: tileIcon("car"), c: "ev", n: t("n.car"), sub: sunny(x) && T.ev_without?.length ? t("rv.evPart") : sunny(x) && T.ev_own_kwh != null ? t("rv.evOwn", { p: P._pc(T.ev_own_kwh / T.ev_kwh) }) : "", v: kwh(P, T.ev_kwh), s: x.km ? t("rv.km", { n: (Math.round(x.km / 100) * 100 || x.km).toLocaleString(P._lang) }) : "", act: 'data-act="goto" data-tab="auto"' }));
  if (T.battery_out_kwh >= 1) out.push(row({ ic: tileIcon("bat"), c: "bat", n: t("n.bat"), sub: x.cycles ? t(x.cycles === 1 ? "rv.cycle" : "rv.cycles", { n: x.cycles.toLocaleString(P._lang) }) : "", v: kwh(P, T.battery_out_kwh), s: t("rv.given"), act: plant }));
  const by = T.pv_by, sys = (P._data?.sources?.pv || []).map((s) => ({ s, v: by?.[s.id] ?? null })).filter((y) => y.v >= 1).sort((a, b) => b.v - a.v);
  if (T.pv_kwh >= 1) {
    const top = sys.length > 1 ? sys[0] : null, only = P._data?.sources?.pv?.length === 1 ? P._data.sources.pv[0] : null, s = top?.s || only;
    out.push(row({ ic: tileIcon(s ? s.sym || guessPv(s.name, s.id) : "roof"), c: "pv", n: s?.name || t("n.sun"), sub: top ? sys.slice(1).map((y) => `${y.s.name} ${kwh(P, y.v)}`).join("\n") : "", v: kwh(P, top ? top.v : T.pv_kwh), act: plant }));
  }
  if (x.device) out.push(row({ ic: tileIcon(deviceIcon(x.device)), c: "use", n: x.device.name, sub: t("rv.device"), v: kwh(P, x.device.kwh), s: x.device.eur != null ? eur(P, x.device.eur) : "", act: `data-act="ahead" data-k="dev:${esc(x.device.id)}" aria-haspopup="dialog"` }));
  return out.length ? `<section class="card brows rv4"><h4 class="dch">${esc(t("rv.parts"))}</h4><ul>${out.join("")}</ul></section>` : "";
}

function figures(P, x) {
  const T = x.total, B = x.before, sun = sunny(x), pick = [["house_kwh", "ahead.use", kwh], sun && ["pv_kwh", "bal.pv", kwh], ["grid_import_kwh", "n.gridIn", kwh], sun && ["grid_export_kwh", "n.feedIn", kwh], ["import_cost_eur", "rv.gridCost", eur], sun && ["savings_eur", "yrs.saved", eur]];
  const rows = pick.filter((r) => r && T[r[0]] != null && (T[r[0]] >= 0.5 || B?.[r[0]] >= 0.5)).map(([k, n, f]) => `<tr><th scope="row">${esc(t(n))}</th><td><b>${esc(f(P, T[k]))}</b></td>${B ? `<td class="p">${esc(B[k] == null ? "–" : f(P, B[k]))}</td><td>${esc(B[k] == null ? "–" : versus(T[k], B[k]))}</td>` : ""}</tr>`).join("");
  const notes = [B && x.left ? t("rv.sameDay", { d: date(P, x.until) }) : "", x.since ? t("rv.begins", { d: date(P, x.since, { day: "numeric", month: "long", year: "numeric" }) }) : "",
    priced(x) ? t("rv.noBase") : t("rv.noPrice"), x.days.length && x.days[0].d.slice(5, 7) !== (x.since || `${x.year}-01`).slice(5, 7) ? t("rv.partMonths", { m: date(P, x.days[0].d, { month: "long" }) }) : "", T.price_est_hours ? `${t("bal.priceEst", { n: T.price_est_hours, of: T.hours })}.` : ""].filter(Boolean).join(" ");
  return `<section class="card rv3"><h4 class="rvt">${esc(B ? t("rv.compared", { y: x.year - 1 }) : t("rv.figures", { y: x.year }))}</h4><table class="rvz"><thead><tr><td></td><th scope="col">${x.year}</th>${B ? `<th scope="col" class="p">${x.year - 1}</th><th scope="col">${esc(t("rv.change"))}</th>` : ""}</tr></thead><tbody>${rows}</tbody></table>${notes ? `<p class="dcnote">${esc(hold(notes))}</p>` : ""}</section>`;
}

/** The years to step through, beside the way back. */
export function reviewYears(P) {
  // While a year is read, the others' answers know which years there are: the buttons stay, and so does the focus.
  const x = data(P) || (P._revYear && { year: P._revYear, years: Object.values(P._revs || {}).find((e) => e.data?.years)?.data.years });
  if (!x?.years || x.years[0] === x.years[1]) return "";
  const b = (d, to, turn) => `<button type="button" class="ib" data-act="rv-year" data-y="${to}" data-d="${d}" aria-label="${esc(t(d < 0 ? "per.prev" : "per.next"))}"${to < x.years[0] || to > x.years[1] ? " disabled" : ""}>${uiIcon("chev", 18).replace("<svg", `<svg style="transform:rotate(${turn}deg)"`)}</button>`;
  return `<span class="rvy">${b(-1, x.year - 1, 90)}<b aria-live="polite">${x.year}</b>${b(1, x.year + 1, -90)}</span>`;
}

const answer = (P, x, title, sub) => { const sun = !x || sunny(x); return `<div class="dcans" style="--c:var(--${x ? (sun ? "pv" : "grid") : "mute"})"><span class="bi">${sun ? tileIcon("sun") : uiIcon("euro", 24)}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>`; };

/** The whole page, in every state. */
export function reviewPage(P) {
  const e = P._revs?.[P._revYear ?? "now"], x = e?.data, say = (title, text, more = "") => `<div class="bgrid"><section class="card">${answer(P, null, title, text)}${more}</section></div>`;
  if (!x) return !e || e.loading ? say(t("rv.title"), t("rv.computing")) : say(t("rv.title"), t("rv.failed"), `<div class="dcfoot"><button type="button" class="btn" data-act="rv-retry">${esc(t("retry"))}</button></div>`);
  if (!x.available) return say(t("rv.title"), t("rv.unavailable"));
  if (!x.total) return say(t("rv.none", { y: x.year }), t("rv.noneText"));
  const T = x.total;
  // How much of one's own power came through a storage: what it gave, at most all of it.
  const own = (T.self_sufficiency || 0) * T.house_kwh, bat = Math.min(T.battery_out_kwh || 0, own);
  const bar = sunny(x) && T.self_sufficiency != null ? shareBar(P, T.self_sufficiency, { sun: own - bat, bat }) : "";
  return `<div class="bgrid rvw"><div class="rvl"><section class="card bmain">${answer(P, x, headline(P, x), subline(P, x))}${bar}${calendar(P, x)}</section>${figures(P, x)}</div><div class="rvr">${best(P, x)}${parts(P, x)}</div></div>`;
}

export const REVIEW_STYLE = `
.rvl,.rvr{display:grid;gap:16px;align-content:start;min-width:0}@container (min-width:820px){.bgrid.rvw{grid-template-columns:minmax(0,1.7fr) minmax(300px,1fr);align-items:start}}
@container (max-width:819.9px){.bgrid.rvw{gap:12px}.rvl,.rvr{display:contents}.rv2{order:2}.rv3{order:3}.rv4{order:4}}
.rvh{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 16px;margin-top:22px}.rvh h4,#bi .rvt{margin:0;font-size:17px;line-height:1.3;font-weight:600;letter-spacing:-.015em;color:var(--ink)}#bi .rvt{margin-bottom:10px}
.rvg{margin-top:14px;border-radius:4px;outline-offset:6px;touch-action:pan-y;cursor:pointer}.rvg:focus-visible{outline:2px solid var(--accent)}
.rvg div{display:grid;grid-template-columns:38px repeat(31,minmax(0,1fr));gap:2px;align-items:center;padding-bottom:2px}.rvg span{font-size:12px;line-height:18px;color:var(--mute)}
.rvg i{height:19px;border-radius:3px;background:color-mix(in srgb,var(--c) calc(8% + var(--q)*92%),var(--surface))}.rvg i.no{background:none;box-shadow:inset 0 0 0 1px var(--rule)}.rvg i.x{visibility:hidden}.rvg i.on{position:relative;z-index:1;outline:2px solid var(--ink);outline-offset:1px}
.rvs{display:flex;align-items:center;gap:4px;margin:10px 0 0 40px;font-size:13px;color:var(--mute)}.rvs i{width:20px;height:10px;border-radius:3px;background:color-mix(in srgb,var(--c) calc(8% + var(--q)*92%),var(--surface))}.rvs i:first-of-type{margin-left:4px}.rvs i:last-of-type{margin-right:4px}
.rvp{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px;margin-top:16px;padding-top:14px;border-top:1px solid var(--rule)}.rvp>div{flex:1 1 220px;min-width:0}.rvp b{font-size:15px;font-weight:600}.rvp small{display:block;margin-top:2px;font-size:14px;line-height:1.4;color:var(--mute);font-variant-numeric:tabular-nums}
.dcnote.rvn{margin:18px 0 0}.rv3 .dcnote{margin:12px 0 0}
.rvy{display:flex;align-items:center;margin-left:auto}.rvy b{min-width:52px;font-size:18px;font-weight:600;text-align:center}.rvy .ib{width:44px;height:44px;display:grid;place-items:center}
.rvz{width:100%;border-collapse:collapse;font-size:15px;font-variant-numeric:tabular-nums}.rvz :is(td,th){padding:12px 0 12px 12px;border-top:1px solid var(--rule);font-weight:400;text-align:right;white-space:nowrap;color:var(--mute)}.rvz :is(td,th):first-child{padding-left:0;text-align:left;white-space:normal;color:var(--ink)}.rvz thead :is(td,th){padding-block:0 8px;border:0;font-size:13px}.rvz b{font-weight:600;color:var(--ink)}
@media (max-width:760px){.rvg div{grid-template-columns:28px repeat(31,minmax(0,1fr));gap:1px;padding-bottom:1px}.rvg i{height:17px;border-radius:2px}.rvs{margin-left:29px}.rvh .seg{display:flex;width:100%}.rvh .seg button{flex:1;justify-content:center;padding-inline:4px;min-height:44px}.rvz :is(td,th){padding-left:8px}.rvz .p{display:none}.rvp .btn{width:100%}}
`;
