// The tariff comparison in the V2 design. The first card answers which tariff was cheaper, compares both
// costs and carries the slider for the offer: sentence, bars, reasons and months follow it. Beside it (below
// on a phone) what the difference is made of and what one can do, then the months. In here a difference is
// always dynamic minus fixed, whichever of them is one's own: above zero dynamic costs more.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }] = await Promise.all([mod("ui.js"), mod("i18n.js")]);

// A number stays with its unit when the line breaks.
const hold = (s) => String(s).replace(/(\d) (ct|€|%|kWh)/g, "$1\u00a0$2");
const cls = (v) => (Math.round(v) === 0 ? "" : v > 0 ? "tarup" : "tardn");

// Whole euros: over a year the cents say nothing.
function words(lang) {
  const eur = (v) => (Math.round(v) || 0).toLocaleString(lang, { style: "currency", currency: getCurrency(), maximumFractionDigits: 0, minimumFractionDigits: 0 });
  const num = (v) => v.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return { lang, eur, num, ct: (v) => `${num(v)} ct`, signed: (v) => `${Math.round(v) === 0 ? "" : v > 0 ? "+" : "−"}${eur(Math.abs(v))}` };
}

/** Every figure at one offer: s is the surcharge of a dynamic offer, or the price of a fixed one. */
export function tariffAt(x, sur = null) {
  const own = x.mode === "dynamic", def = own ? x.offer_ct : x.surcharge_ct, s = sur ?? def, o = s - def, work = o * x.import_kwh / 100;
  const fix = own ? x.offer_eur + work : x.fixed_eur, dyn = own ? x.paid_eur : x.dynamic_eur + work;
  const months = x.months.map((m) => ({
    k: m.k, kwh: m.kwh, d: (own ? -1 : 1) * (m.delta_eur + o * (m.kwh || 0) / 100),
    fix: m.fix_ct == null ? null : m.fix_ct + (own ? o : 0), dyn: m.dynamic_ct == null ? null : m.dynamic_ct + (own ? 0 : o),
  }));
  // Where both cost the same.
  const even = def - (own ? x.offer_eur - x.paid_eur : x.dynamic_eur - x.fixed_eur) / x.import_kwh * 100;
  return { own, def, s, moved: Math.abs(o) > 0.04, fix, dyn, d: dyn - fix, level: own ? null : x.level_eur + work, months, even };
}

function sentence(a, w) {
  const v = { x: w.eur(Math.abs(a.d)), c: w.ct(a.s) }, k = Math.round(a.d) === 0 ? "even" : a.d > 0 ? "fix" : "dyn";
  return hold(t(`tar.v.${a.moved ? "at" : "is"}.${a.own ? "own" : "fixed"}.${k}`, v));
}

/** The answer in one sentence, as the row of the balance names it. */
export const tariffAnswer = (P, x) => sentence(tariffAt(x), words(P._lang));

/** The scale of the slider: the offer and the point where both cost the same lie on it. */
export function offerRange(a) {
  const near = [a.def, ...(a.even >= 0 && a.even <= 100 ? [a.even] : [])], hi = Math.max(...near), lo = Math.min(...near);
  return a.own ? [Math.max(0, Math.floor((lo - 8) / 5) * 5), Math.ceil((hi + 8) / 5) * 5] : [0, Math.max(30, Math.ceil(hi * 1.5 / 5) * 5)];
}

/** The whole page, in every state. */
export function tariffPage(P, x) {
  const admin = !!P._hass?.user?.is_admin, w = words(P._lang);
  const say = (title, text, more = "") => `<section class="card tvone"><h3 class="tva">${esc(title)}</h3>${text ? `<p class="tvs">${esc(text)}</p>` : ""}${more}</section>`;
  if (!x) {
    return P._tarLoading || !P._tarAt ? say(t("tar.title"), t("bal.computing"))
      : say(t("tar.title"), t("tar.failed"), `<button type="button" class="btn" data-act="tar-retry">${esc(t("retry"))}</button>`);
  }
  if (!x.available) return say(t("tar.title"), t("tar.unavailable"));
  const own = x.mode === "dynamic", failed = x.fetch_failed ? `<p class="warn">${esc(t("tar.fetchFailed"))}</p>` : "";
  if (x.state === "setup") {
    return say(t(own ? "tar.v.askFix" : "tar.v.askDyn"), t(x.need === "offer" ? "tar.needOffer" : x.online_possible ? "tar.needSpot" : "tar.needSensor"),
      admin ? `<button type="button" class="btn primary" data-act="dw-set" data-k="tariff">${esc(t("tar.setup"))}</button>` : `<p class="tvs">${esc(t("tar.adminOnly"))}</p>`);
  }
  if (x.state === "waiting") {
    if (x.no_import) return say(t("tar.title"), t("tar.noImport"), failed);
    const left = Math.max(1, x.need_days - x.days), from = new Date(Date.now() + left * 864e5).toLocaleDateString(P._lang, { day: "numeric", month: "long" });
    return say(t("tar.v.wait", { n: left }), t(own ? "tar.v.waitFix" : "tar.v.waitDyn", { d: from }),
      `<div class="tvp" aria-hidden="true"><i style="width:${Math.round(x.days / x.need_days * 100)}%"></i></div><p class="tvs">${esc(t("tar.days", { n: x.days, of: x.need_days }))}</p>${failed}`);
  }
  const a = tariffAt(x, P._tarSur), side = reasons(P, x, a, w) + act(x, a, w);
  return `<div class="tvg${side ? "" : " solo"}">${answer(x, a, w, admin, failed)}${side ? `<div class="tvr">${side}</div>` : ""}</div>${months(P, a, w)}`
    + `<section class="card tvh"><details><summary>${esc(t("tar.how"))}${uiIcon("chev", 18)}</summary><p>${esc(t(own ? "tar.howOwn" : "tar.howText"))}</p>${x.price_flat && !own ? `<p>${esc(hold(t("tar.flat", { c: w.ct(x.fix_ct) })))}</p>` : ""}`
    + `<p>${esc(t("tar.cover", { n: x.hours.toLocaleString(w.lang), of: x.total_hours.toLocaleString(w.lang) }))}</p></details></section>`
    + (x.source === "online" ? `<p class="tvsrc">${esc(t("tar.source"))}</p>` : "");
}

function answer(x, a, w, admin, failed) {
  const day = (k) => new Date(`${k}T12:00:00`).toLocaleDateString(w.lang, { day: "numeric", month: "short", year: "numeric" });
  const when = `${t("tar.periodDates", { a: day(x.first_day), b: day(x.last_day) })}, ${t("tar.kwh", { x: Math.round(x.import_kwh).toLocaleString(w.lang) })}`;
  const sub = x.preliminary ? `${x.winter_missing ? t("tar.v.noWinter") : t("tar.v.early", { n: x.days, of: x.window_days })}: ${when}` : when;
  const top = Math.max(a.fix, a.dyn, 0.01);
  const bar = (name, small, v, c) => `<div class="tvc"><p><span><b>${esc(name)}</b> <small>${esc(hold(small))}</small></span><b>${esc(hold(w.eur(v)))}</b></p><i aria-hidden="true"><i style="width:${Math.max(0, v / top * 100).toFixed(1)}%;background:var(--${c})"></i></i></div>`;
  const each = (v) => `${w.ct(v)} ${t("tar.perKwh")}`;
  const fix = bar(t(a.own ? "tar.v.fixOffer" : "tar.fixed"), each(a.own ? a.s : x.fix_ct), a.fix, "mute");
  const dyn = bar(t("tar.stkDyn"), t("tar.avg", { c: w.ct(a.own ? x.paid_ct : x.dynamic_ct + a.s - a.def) }), a.dyn, "grid");
  return `<section class="card"><h3 class="tva">${esc(sentence(a, w))}</h3><p class="tvs">${esc(hold(sub))}</p>${failed}`
    + (x.base_missing ? `<p class="warn">${esc(t(x.base_missing === "own" ? "tar.baseOwn" : "tar.baseOffer"))}</p>` : "")
    + `<div class="tvcs">${a.own ? dyn + fix : fix + dyn}</div>${offer(x, a, w, admin)}</section>`;
}

function offer(x, a, w, admin) {
  const [min, max] = offerRange(a), at = Math.min(1, Math.max(0, (a.even - min) / (max - min))), on = a.even >= min && a.even <= max;
  const guess = !a.own && x.surcharge_guessed, s = Math.min(max, Math.max(min, a.s)), left = a.own ? "fix" : "dyn", right = a.own ? "dyn" : "fix", c = { fix: "mute", dyn: "grid" };
  const note = a.moved ? `${esc(hold(t(guess ? "tar.v.was" : "tar.v.set", { c: w.ct(a.def) })))} <button type="button" data-act="tar-reset">${esc(t("tar.v.reset"))}</button>` : esc(t(guess ? "tar.v.guess" : "tar.v.try"));
  return `<div class="tvo"><label for="tarsur">${esc(t(a.own ? "tar.v.price" : "tar.v.sur"))}<b>${esc(hold(w.ct(s)))}</b></label><p class="tvs">${note}</p>`
    + `<input id="tarsur" type="range" min="${min}" max="${max}" step="0.1" value="${Math.round(s * 10) / 10}" data-act="tar-sur" aria-valuetext="${esc(`${w.ct(s)}: ${sentence(a, w)}`)}" style="--t:${on ? `calc(13px + (100% - 26px)*${at.toFixed(4)})` : at ? "101%" : "-1%"};--l:var(--${c[left]});--r:var(--${c[right]})">`
    + (on ? `<p class="tve" style="--at:${(at * 100).toFixed(1)}%"><span><b>${esc(hold(w.ct(a.even)))}</b> ${esc(t("tar.v.same"))}</span></p>` : "")
    + `<div class="tvt">${at > 0 || on ? `<span>${esc(t(`tar.v.${left}Side`))}</span>` : ""}${at < 1 || on ? `<span>${esc(t(`tar.v.${right}Side`))}</span>` : ""}</div>`
    + (admin ? `<button type="button" class="tvl" data-act="dw-set" data-k="tariff">${esc(t(guess ? "tar.v.enter" : "tar.v.change"))}</button>` : "") + `</div>`;
}

// A row: what it is, its euros; with `inner` it folds open, with `to` it leads to a tab.
function row({ ic, n, sub = "", v, w, inner = "", to = "" }) {
  const body = `<span class="bi">${uiIcon(ic, 20)}</span><span class="n">${esc(n)}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span><span class="v"><b class="${cls(v)}">${esc(hold(w.signed(v)))}</b></span>`;
  if (inner) return `<li><details><summary class="brow">${body}${uiIcon("chev", 18)}</summary><div class="tvi">${inner}</div></details></li>`;
  return to ? `<li><button type="button" class="brow" data-act="goto" data-tab="${to}">${body}${uiIcon("chev", 18)}</button></li>` : `<li><div class="brow">${body}<span></span></div></li>`;
}

function reasons(P, x, a, w) {
  if (a.own) return "";
  const vs = (k, p, r) => t(k, { a: p, b: r }), base = x.base_dyn != null || x.base_fix != null;
  const fee = (v) => (v || 0).toLocaleString(w.lang, { style: "currency", currency: getCurrency() });
  return `<section class="card brows"><h3>${esc(t("tar.v.why"))}</h3><p class="tvs">${esc(t("tar.v.whySub"))}</p><ul>`
    + row({ ic: "clock", n: t("tar.v.hours"), sub: vs("tar.v.hoursSub", w.num(x.spot_ct), w.ct(x.spot_mean_ct)), v: x.timing_eur, w, inner: hours(P, x, w) })
    + row({ ic: "euro", n: t("tar.v.level"), sub: vs("tar.v.levelSub", w.num(x.fix_ct + a.level / x.import_kwh * 100), w.ct(x.fix_ct)), v: a.level, w, inner: stack(x, a, w) })
    + (base ? row({ ic: "plan", n: t("tar.base"), sub: vs("tar.v.baseSub", fee(x.base_dyn), fee(x.base_fix)), v: x.base_eur, w }) : "") + `</ul></section>`;
}

// What the car can add, or already did.
function act(x, a, w) {
  const v = a.own ? x.shift_gain_eur : x.dynamic_eur - x.shifted_eur;
  if (!(v >= 0.5)) return "";
  const upTo = a.even + v / x.import_kwh * 100;
  const sub = a.own ? t("tar.v.gainSub", { x: w.eur(x.unshifted_eur) }) : upTo > 0 ? t("tar.v.nightSub", { c: w.ct(upTo) }) : t("tar.carKwh", { x: `${Math.round(x.car_kwh).toLocaleString(w.lang)} kWh` });
  return `<section class="card brows"><h3>${esc(t(a.own ? "tar.v.gain" : "tar.v.act"))}</h3><ul>${row({ ic: "car", n: t(a.own ? "tar.gainSub" : "tar.v.night"), sub, v: -v, w, to: "auto" })}</ul></section>`;
}

// Grid import (bars) and the mean exchange price (line) by hour of the day.
function hours(P, x, w) {
  const p = x.profile, spots = (p || []).map((h) => h.spot_ct).filter((v) => v != null);
  if (!spots.length) return "";
  const most = p.reduce((b, h, i) => (h.kwh > p[b].kwh ? i : b), 0), mx = Math.max(p[most].kwh, 0.001), lo = Math.min(...spots), span = Math.max(...spots) - lo || 1, sum = p.reduce((s, h) => s + h.kwh, 0);
  P._hv.tarhours = {
    n: 24, c: "warnc",
    at: (h) => ({ html: P._tipHtml(t("hour", { h }), [["grid", t("tar.tipBought"), P._kwh(p[h].kwh, 0)], ...(p[h].spot_ct != null ? [["warnc", t("tar.tipSpot"), w.ct(p[h].spot_ct)]] : [])], sum > 0 ? t("tar.tipShare", { p: Math.round(p[h].kwh / sum * 100) }) : "") }),
  };
  const bars = p.map((h, i) => `<rect x="${i * 10 + 1.5}" y="${(100 - h.kwh / mx * 92).toFixed(1)}" width="7" height="${(h.kwh / mx * 92).toFixed(1)}" rx="1.5"/>`).join("");
  let d = "";
  p.forEach((h, i) => { if (h.spot_ct != null) d += `${d ? "L" : "M"}${i * 10 + 5},${(92 - (h.spot_ct - lo) / span * 84).toFixed(1)}`; });
  return (p[most].spot_ct != null ? `<p>${hold(t("tar.dTimeText", { h: `<b>${esc(t("hour", { h: most }))}</b>`, c: `<b>${esc(hold(w.ct(p[most].spot_ct)))}</b>` }))}</p>` : "")
    + `<svg class="tvhr" data-hv="tarhours" viewBox="0 0 240 100" preserveAspectRatio="none" role="img" aria-label="${esc(`${t("tar.v.legOwn")}, ${t("tar.v.legSpot")}`)}">${bars}<path d="${d}" vector-effect="non-scaling-stroke"/></svg>`
    + `<div class="tvx" aria-hidden="true">${[0, 6, 12, 18, 23].map((h) => `<span style="left:${((h + 0.5) / 24 * 100).toFixed(1)}%">${h}</span>`).join("")}</div>`
    + legend([["var(--tvb)", t("tar.v.legOwn")], ["var(--warnc)", t("tar.v.legSpot"), "l"]]);
}

const legend = (items) => `<div class="tvleg">${items.map(([c, n, k]) => `<span><i${k ? ` class="${k}"` : ""} style="background:${c}"></i>${esc(n)}</span>`).join("")}</div>`;

// What a kilowatt-hour is made of, the fixed price above it.
function stack(x, a, w) {
  const vat = x.spot_ct * (x.vat_pct ?? 19) / 100, top = Math.max(x.fix_ct, x.spot_ct + vat + a.s, 0.1);
  const part = (v, c, n) => (v > 0 ? `<i class="${c}" style="width:${(v / top * 100).toFixed(2)}%">${v / top > 0.09 ? esc(n) : ""}</i>` : "");
  return `<div class="tvst"><p>${esc(t("tar.fixed"))}</p><div>${part(x.fix_ct, "f", w.num(x.fix_ct))}</div><p>${esc(t("tar.stkDyn"))}</p><div>${part(x.spot_ct, "e", w.num(x.spot_ct))}${part(vat, "m", w.num(vat))}${part(a.s, "s", w.num(a.s))}</div></div>`
    + legend([["var(--tve)", t("tar.v.legExchange")], ["var(--tvm)", t("tar.legVat")], ["var(--pv)", t("tar.legSur")]]);
}

// Up is dearer, down is cheaper. One month is always chosen, at first the one that differs most.
function months(P, a, w) {
  const ms = a.months, hi = Math.max(0, ...ms.map((m) => m.d)), lo = Math.min(0, ...ms.map((m) => m.d)), span = Math.max(1, hi - lo), zero = 6 + hi / span * 74;
  const first = tariffAt(P._tar).months.reduce((b, m) => (Math.abs(m.d) > Math.abs(b.d) ? m : b)).k, sel = ms.find((m) => m.k === P._tarMonth) || ms.find((m) => m.k === first);
  const name = (k, o) => new Date(`${k}-15T12:00:00`).toLocaleDateString(w.lang, o), long = (k) => name(k, { month: "long", year: "numeric" });
  const cols = ms.map((m) => {
    const h = Math.abs(m.d) / span * 74;
    return `<button type="button" data-act="tar-month" data-k="${esc(m.k)}" aria-pressed="${m === sel}" aria-label="${esc(`${long(m.k)}: ${w.signed(m.d)}`)}"><i class="${m.d > 0 ? "bad" : "good"}" style="top:${(m.d > 0 ? zero - h : zero).toFixed(1)}%;height:${h.toFixed(1)}%"></i>`
      + `<span class="ls">${esc(name(m.k, { month: "short" }))}</span><span class="ln">${esc(name(m.k, { month: "narrow" }))}</span></button>`;
  }).join("");
  const leg = [...(hi >= 0.5 ? [["var(--warnc)", t("tar.v.dearer")]] : []), ...(lo <= -0.5 ? [["var(--ok)", t("tar.v.cheaper")]] : [])];
  const sub = [sel.kwh != null ? P._kwh(sel.kwh, 0) : "", sel.dyn != null && sel.fix != null ? t("tar.v.monthSub", { a: w.ct(sel.dyn), b: w.ct(sel.fix) }) : ""].filter(Boolean).join(", ");
  return `<section class="card tvm"><div class="tvmh"><h3>${esc(t("tar.v.months"))}</h3>${legend(leg)}</div><div class="tvms${ms.length > 8 ? " many" : ""}" style="--n:${ms.length};--zero:${zero.toFixed(1)}%">${cols}</div>`
    + `<div class="tvmr" aria-live="polite"><span><b>${esc(long(sel.k))}</b>${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span><b class="${cls(sel.d)}">${esc(hold(w.signed(sel.d)))}</b></div></section>`;
}

export const TARIFFV2_STYLE = `
#tariff.bvw{--tvb:color-mix(in srgb,var(--grid) 72%,var(--surface));--tve:color-mix(in srgb,var(--grid) 70%,#000);--tvm:color-mix(in srgb,var(--grid) 28%,var(--surface));display:grid;gap:16px;grid-template-columns:minmax(0,1fr)}#tariff.bvw[hidden]{display:none}
.tvg,.tvr{display:grid;gap:16px;grid-template-columns:minmax(0,1fr);align-content:start;min-width:0}@container (min-width:820px){.tvg:not(.solo){grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}.tvg.solo .card,.tvone{max-width:640px}}
#tariff .card h3{margin:0;font-size:17px;line-height:1.3;font-weight:600;letter-spacing:-.02em}#tariff .card h3.tva{font-size:clamp(19px,1.8vw,22px);line-height:1.22;text-wrap:balance}
.tvs{margin:4px 0 0;font-size:14px;line-height:1.45;color:var(--mute)}#tariff.bvw .warn{margin:10px 0 0}.tvone .btn{margin-top:16px;min-height:44px}
.tvcs{display:grid;gap:14px;margin-top:18px}.tvc p{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin:0 0 6px;font-size:15px}.tvc b{font-weight:600;font-variant-numeric:tabular-nums}.tvc p>b{white-space:nowrap}.tvc small{margin-left:4px;font-size:13px;color:var(--mute)}
.tvc>i,.tvp{display:block;height:12px;border-radius:6px;background:var(--surface-alt);overflow:hidden}.tvc>i>i,.tvp i{display:block;height:100%;border-radius:6px}.tvp{margin:16px 0 8px}.tvp i{background:var(--accent)}
.tvo{margin-top:20px;padding-top:16px;border-top:1px solid var(--rule)}.tvo label{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:15px;font-weight:600}.tvo label b{font-size:22px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}.tvo .tvs{margin-top:2px;min-height:21px}
.tvo .tvs button,.tvl{padding:0;border:0;background:none;color:var(--accent);font:inherit;font-weight:600;cursor:pointer}.tvo .tvs button{padding:12px 6px;margin:-12px -2px}.tvl{min-height:44px;margin-top:6px;font-size:15px;text-align:left}:is(.tvo .tvs button,.tvl):hover{text-decoration:underline;text-underline-offset:3px}
.tvo input{appearance:none;-webkit-appearance:none;display:block;width:100%;height:44px;margin:4px 0 0;background:none;cursor:pointer;touch-action:pan-y;--tr:linear-gradient(90deg,var(--l) calc(var(--t) - 2px),var(--surface) calc(var(--t) - 2px) calc(var(--t) + 2px),var(--r) calc(var(--t) + 2px))}
.tvo input::-webkit-slider-runnable-track{height:10px;border-radius:5px;background:var(--tr)}.tvo input::-moz-range-track{height:10px;border-radius:5px;background:var(--tr)}
.tvo input::-webkit-slider-thumb{-webkit-appearance:none;box-sizing:border-box;width:26px;height:26px;margin-top:-8px;border-radius:50%;background:var(--surface);border:3px solid var(--accent);box-shadow:0 1px 4px #0003}.tvo input::-moz-range-thumb{box-sizing:border-box;width:26px;height:26px;border-radius:50%;background:var(--surface);border:3px solid var(--accent)}
.tve{display:flex;margin:-4px 0 4px;font-size:13px;line-height:1.3;color:var(--mute)}.tve span{position:relative;left:var(--at);transform:translateX(calc(var(--at)*-1));white-space:nowrap}.tve b{color:var(--ink);font-weight:600}
.tvt{display:flex;justify-content:space-between;gap:16px;font-size:13px;line-height:1.3;color:var(--mute)}.tvt span:last-child{margin-left:auto;text-align:right}
#tariff .card.brows{padding-block:18px 8px}#tariff .brows ul{margin-top:6px}#tariff .brow{--c:var(--mute);grid-template-columns:36px minmax(0,1fr) auto 18px;min-height:60px}#tariff .brow .bi{background:var(--surface-alt);color:var(--mute)}
#tariff summary{list-style:none;cursor:pointer}#tariff summary::-webkit-details-marker{display:none}#tariff summary>svg{color:var(--mute);transition:transform .15s}#tariff summary.brow>svg{transform:none}#tariff details[open]>summary>svg{transform:rotate(180deg)}#tariff summary.brow:hover .n{color:var(--accent)}
:is(#tariff summary,.tvo input,.tvo button,.tvms button):focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:10px}
#tariff.bvw .tarup{color:color-mix(in srgb,var(--warnc) 80%,var(--ink))}#tariff.bvw .tardn{color:color-mix(in srgb,var(--ok) 80%,var(--ink))}
.tvi{padding:2px 0 16px}.tvi>p{margin:0 0 12px;font-size:14px;line-height:1.5;color:var(--mute)}.tvi>p b{color:var(--ink);font-weight:600}
.tvhr{display:block;width:100%;height:130px}.tvhr rect{fill:var(--tvb)}.tvhr path{fill:none;stroke:var(--warnc);stroke-width:2.5;stroke-linejoin:round}
.tvx{position:relative;height:18px;margin:4px 0 8px;font-size:12px;color:var(--mute)}.tvx span{position:absolute;transform:translateX(-50%)}
.tvleg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--mute)}.tvleg span{display:inline-flex;align-items:center;gap:6px}.tvleg i{width:12px;height:10px;border-radius:3px}.tvleg i.l{height:3px}
.tvst{display:grid;gap:6px;margin-bottom:12px}.tvst p{margin:0;font-size:14px}.tvst div{display:flex;gap:2px;height:32px;margin-bottom:4px}.tvst i{display:grid;place-items:center;border-radius:6px;font-style:normal;font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;font-variant-numeric:tabular-nums}
.tvst .f{background:var(--mute);color:var(--surface)}.tvst .e{background:var(--tve);color:#fff}.tvst .m{background:var(--tvm);color:var(--ink)}.tvst .s{background:var(--pv);color:#172033}
.tvmh{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 16px}.tvms{position:relative;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));height:170px;margin-top:14px}@container (min-width:820px){.tvms{height:200px}}
.tvms::before{content:"";position:absolute;z-index:1;pointer-events:none;left:0;right:0;top:var(--zero);border-top:1px solid var(--rule-strong)}.tvms button{position:relative;min-width:0;padding:0;border:0;border-radius:8px;background:none;color:var(--mute);font:inherit;font-size:12px;cursor:pointer}.tvms button:is(:hover,[aria-pressed=true]){background:var(--surface-alt)}
.tvms i{position:absolute;left:20%;right:20%;max-width:44px;min-height:2px;margin:auto;border-radius:4px}.tvms .bad{background:var(--warnc)}.tvms .good{background:var(--ok)}.tvms span{position:absolute;left:0;right:0;bottom:3px}.tvms [aria-pressed=true] span{color:var(--ink);font-weight:600}
.tvms .ln{display:none}@container (max-width:560px){.many .ls{display:none}.many .ln{display:block}}
.tvmr{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:52px;margin-top:12px;padding-top:12px;border-top:1px solid var(--rule);font-size:15px}.tvmr small{display:block;font-size:13px;line-height:1.4;color:var(--mute)}.tvmr b{font-weight:600}.tvmr>b{white-space:nowrap;font-variant-numeric:tabular-nums}
#tariff .card.tvh{padding-block:6px}.tvh summary{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;font-size:15px;font-weight:500}.tvh p{max-width:760px;margin:4px 0 10px;font-size:14px;line-height:1.5;color:var(--mute)}.tvsrc{margin:0 4px;font-size:12.5px;line-height:1.45;color:var(--mute)}
@media (max-width:600px){#tariff.bvw,.tvg,.tvr{gap:12px}}
`;
