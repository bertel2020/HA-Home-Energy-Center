// "What if" in the V2 design: what more modules or a bigger battery would have made of the measured year.
// The server sends every choice at once; here they are only looked up and put into money. The modules
// count first, the battery on top of them, so that both parts always add up to the figure in the headline.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon }, { hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const LOW = 5; // EUR a year: less than that is nothing
const NEW_CT = 8; // what a new system gets at most, until the user says otherwise

const n1 = (P, v) => v.toLocaleString(P._lang, { maximumFractionDigits: 1 });
const kwh = (P, v) => P._kwh(v, 0).replace(" ", "\u00a0");
const eur = (P, v) => v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: 0, maximumFractionDigits: 0 });
const pc = (P, v) => P._pc(v);
const month = (P, i, f = "long") => new Date(2024, i, 1, 12).toLocaleDateString(P._lang, { month: f });
const date = (P, iso, o) => new Date(`${iso}T12:00:00`).toLocaleDateString(P._lang, o);
const symbol = (P) => (0).toLocaleString(P._lang, { style: "currency", currency: getCurrency(), maximumFractionDigits: 0 }).replace(/[\d\s\u00a0]/g, "");

/** What was typed as a number: "3.500", "3 500", "3500,50" and "3500.50" all mean what they say; else NaN. */
export function readNumber(text) {
  const s = String(text).replace(/[\s\u00a0\u202f'’]/g, "").replace(/^[^\d.,-]+|[^\d]+$/g, "");
  if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) return Number(s.replace(/\./g, "").replace(",", "."));
  if (/^\d{1,3}(,\d{3})+(\.\d+)?$/.test(s)) return Number(s.replace(/,/g, ""));
  return /^\d+([.,]\d+)?$/.test(s) ? Number(s.replace(",", ".")) : NaN;
}

const data = (P) => P._ww?.data || null;
const sel = (P) => (P._wwSel ??= { a: 0, b: 0, ca: "", cb: "", feed: null, m: null });
const newFeed = (P, x) => { const v = sel(P).feed == null ? NaN : readNumber(sel(P).feed); return v >= 0 ? v : Math.min(x.feed_now * 100, NEW_CT); };
const at = (x, b, a) => x.runs[b][a];
/** What is fed in brings: with modules at a rate of their own it is shared out by the power of both. */
function revenue(P, x, b, a) {
  const r = at(x, b, a), more = x.modules[b];
  return more ? (x.kwp * r.exp_eur + more * r.exp * newFeed(P, x) / 100) / (x.kwp + more) : r.exp_eur;
}
/** From one choice to another: all in whole euros, and its two parts so that they add up. */
function part(P, x, from, to) {
  const net = at(x, ...to).save - at(x, ...from).save, all = Math.round(net + revenue(P, x, ...to) - revenue(P, x, ...from)), saved = Math.round(net);
  return { all, net: saved, feed: all - saved };
}
const modules = (P, x, b) => part(P, x, [0, 0], [b, 0]);
const battery = (P, x, b, a) => part(P, x, [b, 0], [b, a]);
const chosen = (P, x) => ({ b: Math.min(sel(P).b, x.modules.length - 1), a: Math.min(sel(P).a, x.sizes.length - 1) });

/** The time the figures stand for, inside a sentence. */
const span = (P, x) => (x.since ? t("ww.since", { m: date(P, x.since, { month: "long" }) }) : t("ww.lastYear"));
const per = (P, x) => (x.since ? span(P, x) : t("ww.aYear"));
const signed = (P, v) => `${v < 0 ? "−" : ""}${eur(P, Math.abs(v))}`;

// ---------- the sizes ----------

function bars(P, x, w) {
  const isB = w === "b", { a, b } = chosen(P, x), list = isB ? x.modules : x.sizes, on = isB ? b : a;
  const v = list.map((_, i) => (isB ? modules(P, x, i) : battery(P, x, b, i)).all), max = Math.max(20, ...v.map(Math.abs)), none = !isB && !x.has_battery;
  const label = (s) => (s ? `${none ? "" : "+"}${n1(P, s)}` : t(none ? "ww.none" : "ww.today"));
  const say = (s, i) => (s ? t(isB ? "ww.optB" : "ww.optA", { n: n1(P, s), x: signed(P, v[i]), per: per(P, x) }) : t(none ? "ww.noBat" : "ww.asToday"));
  return `<div class="wb" role="radiogroup" aria-label="${esc(t(isB ? "ww.modules" : none ? "ww.aBat" : "ww.moreBat"))}" style="--c:var(--${isB ? "pv" : "bat"})">${list.map((s, i) =>
    `<button type="button" role="radio" data-act="ww-pick" data-w="${w}" data-i="${i}" aria-checked="${i === on}" tabindex="${i === on ? 0 : -1}" aria-label="${esc(say(s, i))}"><span class="p">${s ? esc(signed(P, v[i])) : ""}<i${v[i] < 0 ? ' class="neg"' : ""} style="--v:${s ? (Math.abs(v[i]) / max).toFixed(3) : 0}"></i></span>${esc(label(s))}</button>`).join("")}</div>`;
}

/** Up to which size is a battery worth it? Where the next step brings less than half of what the first one does per kWh. */
function advice(P, x) {
  const { b } = chosen(P, x), v = x.sizes.map((_, i) => battery(P, x, b, i).all), S = x.sizes, last = S.length - 1;
  const step = S.slice(1).map((s, i) => (v[i + 1] - v[i]) / (s - S[i])), k = step.findIndex((s, i) => i && s < step[0] / 2);
  if (Math.max(...v.map(Math.abs)) < LOW * 4) return t(x.has_battery ? "ww.sayNothing" : "ww.sayNothingA");
  if (v[last] < 0 && Math.max(...v) < LOW) return t(x.has_battery ? "ww.sayCosts" : "ww.sayCostsA");
  if (k < 0) return t("ww.sayEach", { x: eur(P, v[last] / S[last]), per: per(P, x) });
  return t("ww.sayFirst", { n: n1(P, S[k]), x: eur(P, v[k] / S[k]), per: per(P, x), y: signed(P, Math.round((v[last] - v[k]) / (S[last] - S[k]))) });
}

const split = (P, p) => t(p.net >= 0 ? "ww.lessGrid" : "ww.moreGrid", { x: eur(P, Math.abs(p.net)) }) + (p.feed ? `, ${t(p.feed > 0 ? "ww.moreFeed" : "ww.lessFeed", { x: eur(P, Math.abs(p.feed)) })}` : "");

/** When the price of an offer is back; as HTML. */
function payback(P, w, eu) {
  const raw = sel(P)[`c${w}`].trim(), c = readNumber(raw), y = c / eu;
  if (eu < LOW) return esc(t(eu < 0 ? "ww.payCosts" : "ww.payLittle"));
  if (!raw) return esc(hold(t("ww.payTen", { x: eur(P, eu * 10) })));
  if (!(c > 0)) return esc(t("ww.payWhat", { x: (3500).toLocaleString(P._lang) }));
  const n = Math.round(y), what = y > 25 ? t("ww.payNever", { c: eur(P, c) }) : y < 1 ? t("ww.paySoon", { c: eur(P, c) }) : t(n === 1 ? "ww.payYear" : "ww.payYears", { c: eur(P, c), n });
  return esc(what) + (w === "a" && y > 10 ? `<span class="wflag">${uiIcon("warn", 15)}${esc(t("ww.warranty"))}</span>` : "");
}

const bad = (raw, ok) => (raw?.trim() && !ok(readNumber(raw)) ? ' aria-invalid="true"' : "");
const field = (k, label, value, unit, hint, invalid) => `<label class="wf"><span>${esc(label)}</span><span><input type="text" data-ww="${k}" inputmode="decimal" autocomplete="off" value="${esc(value)}" placeholder="${esc(hint)}"${invalid}><i>${esc(unit)}</i></span></label>`;

function later(P, x) {
  if (!x.since) return t("ww.payGaps");
  const d = new Date(`${x.since}T12:00:00`);
  d.setFullYear(d.getFullYear() + 1);
  return t("ww.payLater", { m: d.toLocaleDateString(P._lang, { month: "long", year: "numeric" }) });
}

const setup = (P, title, text, button, page) => `<div class="wk"><div class="t"><h4>${esc(title)}</h4></div><p class="wsay">${esc(text)}</p>${P._hass?.user?.is_admin ? `<button type="button" class="btn wgo" data-act="dw-set" data-k="${page}">${esc(button)}</button>` : ""}</div>`;
const roofNames = (P, ids) => ids.map((id) => P._data?.sources?.pv?.find((p) => p.id === id)?.name || id).join(", ");

function block(P, x, w) {
  const isB = w === "b", none = !isB && !x.has_battery, title = t(isB ? "ww.modules" : none ? "ww.aBat" : "ww.moreBat");
  if (isB && x.kwp == null) return x.missing_peak.length ? setup(P, title, t("ww.needPeak"), t("ww.setPeak"), "sun") : "";
  if (!isB && x.need_capacity) return setup(P, title, t("ww.needCap"), t("ww.setCap"), "sun");
  const c = chosen(P, x), size = isB ? x.modules[c.b] : x.sizes[c.a], more = x.modules[c.b], p = isB ? modules(P, x, c.b) : battery(P, x, c.b, c.a), S = sel(P);
  const now = isB ? (x.missing_peak.length ? t("ww.like", { x: roofNames(P, x.roofs) }) : t("ww.nowB", { n: n1(P, x.kwp) })) : x.has_battery ? t("ww.nowA", { n: n1(P, x.battery) }) : "";
  const sub = `${now} ${t(isB ? "ww.scaleB" : "ww.scaleA", { cur: symbol(P), per: per(P, x) })}${!isB && more ? t("ww.onTop", { n: n1(P, more) }) : ""}`.trim();
  const note = !size ? "" : isB ? (x.car ? t("ww.carNote") : "") : x.dynamic ? t("ww.dynNote") : "";
  const pays = x.full ? (p.all >= LOW ? field(`c${w}`, t("ww.offer"), S[`c${w}`], symbol(P), t("ww.optional"), bad(S[`c${w}`], (v) => v > 0)) : "") : "";
  return `<div class="wk"><div class="t"><h4>${esc(title)}</h4><b>${size ? `${none ? "" : "+"}${esc(n1(P, size))}\u00a0${isB ? "kWp" : "kWh"}` : esc(t(none ? "ww.none" : "ww.asNow"))}</b></div><small>${esc(hold(sub))}</small>${bars(P, x, w)}`
    + (isB ? "" : `<p class="wsay">${esc(hold(advice(P, x)))}</p>`)
    + (size ? `<div class="wx"><p class="wr"><b>${esc(`${signed(P, p.all)} ${per(P, x)}`)}</b>: ${esc(split(P, p))}.</p>${isB ? field("feed", t("ww.newFeed"), S.feed ?? n1(P, newFeed(P, x)), "ct", "", bad(S.feed, (v) => v >= 0)) : ""}${pays}`
      + `<p class="wr" aria-live="polite">${x.full ? payback(P, w, p.all) : esc(later(P, x))}</p>${note ? `<p class="dcnote">${esc(note)}</p>` : ""}</div>` : "") + "</div>";
}

// ---------- the page ----------

const what = (P, x, b, a) => [b && t("ww.whatB", { n: n1(P, x.modules[b]) }), a && t(x.has_battery ? "ww.whatA" : "ww.whatNew", { n: n1(P, x.sizes[a]) })].filter(Boolean).join(` ${t("ww.and")} `);

function question(x) {
  const m = x.kwp != null, a = !x.need_capacity;
  return t(m && a ? (x.has_battery ? "ww.askBoth" : "ww.askBothA") : a ? (x.has_battery ? "ww.askBat" : "ww.askABat") : m ? "ww.askMod" : "ww.askNone");
}

function autarky(P, name, r, house) {
  const own = Math.min(r.own, house), bat = Math.min(r.bat, own);
  return `<div class="bownbar wbar"><p><span>${esc(name)}</span><span><b>${esc(pc(P, house ? own / house : 0))}</b> ${esc(t("v2.aut"))}</span></p><div aria-hidden="true"><i style="flex:${(own - bat).toFixed(1)};background:var(--pv)"></i>${bat > 1 ? `<i style="flex:${bat.toFixed(1)};background:var(--bat)"></i>` : ""}<i style="flex:${(house - own).toFixed(1)};background:var(--grid)"></i></div></div>`;
}

function figures(P, x, now, r, any, b) {
  const sun = [x.measured.sun, x.measured.sun + x.yield * x.modules[b]], diff = (p, n) => { const d = Math.round(n) - Math.round(p); return d ? `${d > 0 ? "+" : "−"}${kwh(P, Math.abs(d))}` : t("ww.same"); };
  const rows = [["n.gridIn", now.imp, r.imp], ["n.feedIn", now.exp, r.exp], ["bal.pv", ...sun], ["ww.fromBat", now.bat_out, r.bat_out]].filter((z) => z[1] + z[2] > 1);
  return `<section class="card ww2"><h4 class="rvt">${esc(x.since ? t("ww.sinceCap", { m: date(P, x.since, { month: "long" }) }) : t("ww.lastYearCap"))}</h4><table class="rvz"><thead><tr><td></td><th scope="col">${esc(t("ww.measured"))}</th>${any ? `<th scope="col">${esc(t("ww.choice"))}</th>` : ""}</tr></thead><tbody>`
    + rows.map(([n, p, v]) => `<tr><th scope="row">${esc(t(n))}</th><td>${esc(kwh(P, p))}</td>${any ? `<td><b>${esc(kwh(P, v))}</b><small>${esc(diff(p, v))}</small></td>` : ""}</tr>`).join("") + "</tbody></table></section>";
}

const monthOf = (P, x) => (x.months.includes(sel(P).m) ? sel(P).m : x.months.includes(new Date(`${x.until}T12:00:00`).getMonth()) ? new Date(`${x.until}T12:00:00`).getMonth() : x.months[x.months.length - 1]);
/** Months in their order; a short time begins with its first one, not with January. */
const order = (x) => { const s = x.since ? Number(x.since.slice(5, 7)) - 1 : 0; return [...x.months].sort((p, q2) => (p - s + 12) % 12 - (q2 - s + 12) % 12); };
function reading(P, x, i) {
  const { a, b } = chosen(P, x), first = x.since && Number(x.since.slice(5, 7)) - 1 === i && x.since.slice(8) !== "01";
  return `${first ? t("ww.from", { d: date(P, x.since, { day: "numeric", month: "long" }) }) : month(P, i)}: ${kwh(P, at(x, 0, 0).m[i])}${a || b ? t("ww.withChoice", { x: kwh(P, at(x, b, a).m[i]) }) : ""}`;
}

function months(P, x, now, r, any) {
  const all = order(x), max = Math.max(1, ...now.m, ...r.m), on = monthOf(P, x), cols = ` style="grid-template-columns:repeat(${all.length},minmax(0,1fr))"`;
  return `<section class="card ww3"><h4 class="rvt">${esc(t("ww.byMonth"))}</h4><p class="wtip">${esc(reading(P, x, on))}</p><div class="dcp wwp"${cols}>${all.map((i) => `<span${i === on ? ' class="on"' : ""}><i class="p" style="height:${(now.m[i] / max * 100).toFixed(1)}%"></i>${any ? `<i class="n" style="height:${(r.m[i] / max * 100).toFixed(1)}%"></i>` : ""}</span>`).join("")}`
    + `<input type="range" data-ww="m" min="0" max="${all.length - 1}" value="${all.indexOf(on)}" aria-label="${esc(t("ww.pickMonth"))}" aria-valuetext="${esc(reading(P, x, on))}"></div><div class="dcx" aria-hidden="true"${cols}>${all.map((i) => `<span>${esc(month(P, i, "narrow"))}</span>`).join("")}</div>`
    + (any ? `<div class="dcl"><span><i class="p"></i>${esc(t("ww.lgMeasured"))}</span><span><i class="n"></i>${esc(t("ww.lgChoice"))}</span></div>` : "") + "</section>";
}

function method(P, x) {
  const ct = (v) => (v * 100).toLocaleString(P._lang, { maximumFractionDigits: 1 }), change = P._hass?.user?.is_admin ? ` <button type="button" class="wlnk" data-act="dw-set" data-k="tariff">${esc(t("ww.change"))}</button>` : "";
  const list = [esc(t("ww.how1")), x.price != null && esc(hold(t(x.price_known ? "ww.howPrice" : "ww.howPriceNow", { p: ct(x.price), f: ct(x.feed) }))) + change, x.kwp != null && !x.need_capacity && esc(t("ww.howOrder")),
    x.kwp != null && esc(t("ww.howLike")), x.kwp != null && esc(t("ww.howFeed")), x.car && !x.need_capacity && esc(t(x.car_help ? "ww.howCarHelp" : x.has_battery ? "ww.howCar" : "ww.howCarNew")),
    x.net_only && esc(t("ww.howNet")), esc(t("ww.howNot"))].filter(Boolean);
  return `<section class="card ww4"><details class="wd"><summary>${esc(t("ww.how"))}${uiIcon("chev", 18)}</summary><ul>${list.map((s) => `<li>${s}</li>`).join("")}</ul></details></section>`;
}

const answer = (ic, c, title, sub) => `<div class="dcans" style="--c:var(--${c})" aria-live="polite"><span class="bi">${tileIcon(ic)}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>`;

/** The whole page, in every state. */
export function whatifPage(P) {
  const e = P._ww, x = data(P), say = (title, text, more = "") => `<div class="bgrid"><section class="card">${answer("roof", "mute", title, text)}${more}</section></div>`;
  if (!x) return !e || e.loading ? say(t("ww.title"), t("ww.computing")) : say(t("ww.title"), t("ww.failed"), `<div class="dcfoot"><button type="button" class="btn" data-act="ww-retry">${esc(t("retry"))}</button></div>`);
  if (!x.available) return say(t("ww.title"), t(x.reason === "pv" ? "ww.noSun" : "ww.unavailable"));
  if (x.state === "held") return say(t("ww.cannot"), t("ww.cannotText"));
  if (x.state !== "ok") return say(t("ww.few"), x.since ? t("ww.fewSince", { d: date(P, x.since, { day: "numeric", month: "long" }) }) : t("ww.fewText"));
  const { a, b } = chosen(P, x), any = a || b, now = at(x, 0, 0), r = at(x, b, a), M = modules(P, x, b).all, T = battery(P, x, b, a).all, sum = M + T;
  const basis = x.since ? t("ww.basisSince", { d: date(P, x.since, { day: "numeric", month: "long" }) }) : t(x.full ? "ww.basis" : "ww.basisGaps");
  const one = !b && a && !x.has_battery, had = { w: what(P, x, b, a), s: span(P, x), x: eur(P, Math.abs(sum)), one };
  const title = !any ? question(x) : t(Math.abs(sum) < LOW ? "ww.hadNothing" : sum < 0 ? "ww.hadCost" : "ww.hadGain", had);
  const sub = !any ? `${t("ww.choose")} ${basis}` : a && b ? `${t("ww.parts", { m: signed(P, M), a: signed(P, T) })} ${basis}` : basis;
  const hints = [x.off != null && t("ww.off", { p: pc(P, Math.abs(x.off)) }), x.held && t("ww.held")].filter(Boolean).join(" ");
  return `<div class="bgrid rvw"><div class="rvl"><section class="card bmain">${answer(b && !a ? "roof" : "bat", b && !a ? "pv" : "bat", title, sub)}<div class="wbs">${autarky(P, t("ww.measured"), now, x.measured.house)}${any ? autarky(P, t("ww.withIt"), r, x.measured.house) : ""}</div>`
    + `<div class="dcl wlg"><span><i style="background:var(--pv)"></i>${esc(t("ww.lgSun"))}</span>${now.bat + r.bat > 1 ? `<span><i style="background:var(--bat)"></i>${esc(t("ww.lgBat"))}</span>` : ""}<span><i style="background:var(--grid)"></i>${esc(t("ww.lgGrid"))}</span></div>${hints ? `<p class="dcnote whint">${esc(hints)}</p>` : ""}${block(P, x, "b")}${block(P, x, "a")}</section></div>`
    + `<div class="rvr">${figures(P, x, now, r, any, b)}${months(P, x, now, r, any)}${method(P, x)}</div></div>`;
}

// ---------- what the user does ----------

export function pickWhatif(P, w, i) {
  sel(P)[w] = i;
  P._showWhatif();
  P.shadowRoot.querySelector(`#whatif [data-w="${w}"][data-i="${i}"]`)?.focus({ preventScroll: true });
}

/** The arrow keys go through the sizes. */
export function keyWhatif(P, e) {
  const b = e.target.closest?.("#whatif [data-w]"), n = b && { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key];
  if (!n) return;
  e.preventDefault();
  const i = Number(b.dataset.i) + n;
  if (i >= 0 && i < b.parentElement.children.length) pickWhatif(P, b.dataset.w, i);
}

function showMonth(P, i) {
  const x = data(P), box = P.shadowRoot.querySelector("#whatif .wwp"), m = x && order(x)[i];
  if (!box || m == null) return;
  sel(P).m = m;
  const text = reading(P, x, m), input = box.querySelector("input");
  box.querySelectorAll(":scope>span").forEach((s, k) => s.classList.toggle("on", k === i));
  box.previousElementSibling.textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The fields and the month; true when it was one of them. */
export function inputWhatif(P, el) {
  const k = el.dataset?.ww;
  if (!k) return false;
  if (k === "m") showMonth(P, Number(el.value));
  else { sel(P)[k] = el.value; P._showWhatif(); }
  return true;
}

export function hoverWhatif(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".wwp");
  if (!box) return;
  const r = box.getBoundingClientRect(), n = box.querySelectorAll(":scope>span").length, i = Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / r.width * n)));
  if (i !== Number(box.querySelector("input").value)) showMonth(P, i);
}

export const WHATIF_STYLE = `
@container (max-width:819.9px){.ww2{order:2}.ww3{order:3}.ww4{order:4}}
.wbs{margin-top:18px}.wbar+.wbar{margin-top:12px}.wbar p b{white-space:nowrap}.dcl.wlg{margin-top:10px}.dcnote.whint{margin:12px 0 0}
.wk{margin-top:22px;padding-top:18px;border-top:1px solid var(--rule)}.wk .t{display:flex;align-items:baseline;justify-content:space-between;gap:12px}#bi .wk h4{margin:0;font-size:17px;line-height:1.3;font-weight:600;letter-spacing:-.015em;color:var(--ink)}.wk .t b{font-size:15px;font-weight:600;white-space:nowrap}.wk>small{display:block;margin-top:2px;font-size:13px;line-height:1.4;color:var(--mute)}
.wb{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:4px;margin-top:12px}.wb button{display:flex;flex-direction:column;align-items:center;min-width:0;padding:0 0 6px;border:0;border-radius:10px;background:none;color:var(--mute);font:inherit;font-size:13px;line-height:18px;font-variant-numeric:tabular-nums;cursor:pointer}
.wb .p{display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:4px;width:100%;--h:130px;height:var(--h);margin-bottom:6px;border-bottom:1px solid var(--rule-strong)}.wb i{display:block;flex:none;width:min(46px,72%);height:calc(var(--v)*(var(--h) - 26px));min-height:2px;border-radius:5px 5px 0 0;background:color-mix(in srgb,var(--c) 38%,var(--surface))}
.wb button:hover{background:var(--surface-alt)}.wb button[aria-checked=true]{color:var(--ink);font-weight:600;background:color-mix(in srgb,var(--accent) 10%,transparent)}.wb button[aria-checked=true] i{background:var(--c)}.wb button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}.wb button i.neg,.wb button[aria-checked=true] i.neg{background:var(--warnc)}
.wsay{margin:10px 0 0;font-size:14px;line-height:1.45;color:var(--mute)}.wgo{margin-top:12px;min-height:44px}
.wx{margin-top:12px;padding:2px 14px 12px;border-radius:12px;background:var(--surface-alt)}.wr{margin:12px 0 0;font-size:15px;line-height:1.45}.wr b{font-weight:600}.wx .dcnote{margin:10px 0 0}.wflag{display:flex;align-items:center;gap:5px;margin-top:4px;font-size:14px;font-weight:600;color:color-mix(in srgb,var(--warnc) 80%,var(--ink))}.wflag svg{flex:none}
.wf{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:10px;font-size:15px}.wf>span:last-child{display:flex;align-items:center;gap:8px}.wf i{min-width:20px;font-style:normal}.wf input{box-sizing:border-box;width:120px;min-height:44px;padding:0 12px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;font-size:16px;text-align:right}.wf input:focus-visible{outline:2px solid var(--accent);outline-offset:1px}.wf input[aria-invalid=true]{border-color:var(--warnc)}
.wtip{margin:0;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}.dcp i.n,.dcl i.n{background:var(--grid)}.ww2 .rvz small{display:block;margin-top:2px;font-size:13px;color:var(--mute)}
.wd summary{display:flex;align-items:center;justify-content:space-between;min-height:32px;font-size:17px;font-weight:600;letter-spacing:-.015em;cursor:pointer;list-style:none}.wd summary::-webkit-details-marker{display:none}.wd summary svg{color:var(--faint)}.wd[open] summary svg{transform:rotate(180deg)}.wd summary:focus-visible{outline:2px solid var(--accent);outline-offset:4px;border-radius:6px}.wd ul{margin:8px 0 0;padding-left:18px;font-size:14px;line-height:1.5;color:var(--mute)}.wd li+li{margin-top:6px}
.wlnk{padding:0;border:0;background:none;color:var(--accent);font:inherit;font-weight:600;text-decoration:underline;cursor:pointer}.wlnk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:760px){.wb .p{--h:112px}.wb{gap:2px}.wb button{font-size:12px}}
`;
