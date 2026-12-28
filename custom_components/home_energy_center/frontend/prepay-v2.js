// The prepayment check in the V2 design: does the monthly payment cover the year up to the bill? The first
// card answers that and shows what the power costs month by month beside the payment; the cards next to it
// (below on a phone) show the sum, the payment that would fit and where things stand. A window takes the entries.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("balance-v2.js")]);

const nb = (s) => s.replace(/ /g, "\u00a0");
const cur = (P, v, d) => v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: d, maximumFractionDigits: d });
const eur = (P, v) => cur(P, v, 0);
const pay = (P, v) => cur(P, v, v % 1 ? 2 : 0); // cents only where there are some
const sign = (P) => new Intl.NumberFormat(P._lang, { style: "currency", currency: getCurrency() }).formatToParts(1).find((x) => x.type === "currency").value;
const at = (iso) => new Date(`${iso}T12:00:00`);
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const date = (P, x, o = { day: "numeric", month: "long", year: "numeric" }) => at(x).toLocaleDateString(P._lang, o);
const month = (P, x, m = "long") => date(P, x, { month: m });
const first = (x) => x.endsWith("-01"); // a billing month that is a month of the calendar
const ten = (v) => Math.round(v / 10) * 10;
/** The same day n months later; the last one where the month is shorter. */
export function plusMonths(x, n) {
  const d = at(x), out = new Date(d.getFullYear(), d.getMonth() + n, 1, 12);
  out.setDate(Math.min(d.getDate(), new Date(out.getFullYear(), out.getMonth() + 1, 0).getDate()));
  return iso(out);
}
/** The begin of the billing year that is running, from any of its begins. */
export function yearBegin(start, today) {
  const n = 12 * (Number(today.slice(0, 4)) - Number(start.slice(0, 4))), b = plusMonths(start, n);
  return b <= today ? b : plusMonths(start, n - 12);
}
const dayBefore = (x) => { const d = at(x); d.setDate(d.getDate() - 1); return iso(d); };

const admin = (P) => !!P._hass?.user?.is_admin;
const known = (x) => (x?.result?.state === "result" || x?.result?.state === "rough" ? x.result : null);

/** The answer in a few words, for the row in the balance and in the settings; "" while it is not known. */
export function prepayWords(P) {
  const x = P._pp, r = known(x);
  if (!x?.available) return "";
  if (!x.entered) return t(admin(P) ? "pp.rowNone" : "pp.rowNoneUser");
  if (!r) return x.result ? t("pp.rowFirst") : "";
  return r.kind === "fit" ? t("pp.fits") : t(`pp.row.${r.kind}`, { x: eur(P, Math.abs(r.diff)) });
}

// ---------- the months ----------

const nowAt = (r) => Math.max(0, r.months.findIndex((m) => m.state === "now"));

function readout(P, r, i) {
  const m = r.months[i], to = dayBefore(plusMonths(r.begin, i + 1));
  const name = first(m.from) ? month(P, m.from) : t("pp.fromTo", { a: date(P, m.from, { day: "numeric", month: "short" }), b: date(P, to, { day: "numeric", month: "short" }) });
  if (m.state === "now") return t("pp.readNow", { m: name, a: eur(P, m.known), b: eur(P, m.eur) });
  return t(m.state === "next" ? "pp.readNext" : "pp.read", { m: first(m.from) ? `${name} ${m.from.slice(0, 4)}` : name, x: eur(P, m.eur) });
}

function chart(P, r) {
  const i = P._ppM ?? nowAt(r), max = Math.max(1, ...r.months.map((m) => m.eur), ...r.groups.map((g) => g[1])) * 1.08, pc = (v) => (Math.max(0, v) / max * 100).toFixed(1);
  let a = 0;
  const runs = r.groups.map(([n, v]) => { const u = { a, b: a + n, v }; a += n; return u; });
  // The amount stands where the bars below it are lowest, away from the edges.
  const label = (u, k) => {
    let c = u.a;
    for (let j = u.a; j < u.b; j++) if (r.months[j].eur < r.months[c].eur) c = j;
    const x = Math.min(k ? 92 : 80, Math.max(20, (k ? (u.a + u.b) / 2 : c + 0.5) / 12 * 100));
    return `<em style="bottom:${pc(u.v)}%;left:${x.toFixed(1)}%">${esc(k ? pay(P, u.v) : t("pp.line", { x: pay(P, u.v) }))}</em>`;
  };
  const line = runs.map((u, k) => `${k ? "L" : "M"}${u.a} ${(100 - pc(u.v)).toFixed(1)}L${u.b} ${(100 - pc(u.v)).toFixed(1)}`).join("");
  return `<div class="dcm"><div class="t"><span>${esc(t("pp.chart"))}</span><b class="ro">${esc(readout(P, r, i))}</b></div>`
    + `<div class="ppc">${r.months.map((m, k) => `<span class="${k === i ? "on" : ""}"><i${m.state === "past" ? "" : ' class="fc"'} style="height:${pc(m.eur)}%">${m.state === "now" && m.eur > 0 ? `<u style="height:${(Math.max(0, m.known) / m.eur * 100).toFixed(1)}%"></u>` : ""}</i></span>`).join("")}`
    + `<svg viewBox="0 0 12 100" preserveAspectRatio="none" aria-hidden="true"><path d="${line}"/></svg>${runs.map(label).join("")}`
    + `<input type="range" min="0" max="11" step="1" value="${i}" data-ppm="1" aria-label="${esc(t("dc.pick"))}" aria-valuetext="${esc(readout(P, r, i))}"></div>`
    + `<div class="dcx" aria-hidden="true">${r.months.map((m) => `<span><span class="lg">${esc(month(P, m.from, "short").replace(".", ""))}</span><span class="sm">${esc(month(P, m.from, "narrow"))}</span></span>`).join("")}</div>`
    + `<div class="dcl"><span><i class="g"></i>${esc(t("pp.measured"))}</span><span><i class="fc"></i>${esc(t("pp.expected"))}</span><span><i class="ln"></i>${esc(t("pp.title"))}</span></div></div>`;
}

/** Another month was chosen: only the mark and the reading change. */
export function pickPrepay(P, box, i) {
  const r = known(P._pp);
  if (!r?.months.length) return;
  P._ppM = i;
  const text = readout(P, r, i), input = box.querySelector("input");
  box.querySelectorAll(":scope>span").forEach((s, n) => s.classList.toggle("on", n === i));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The mouse over the chart chooses the month under it. */
export function hoverPrepay(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".ppc");
  if (!box) return;
  const b = box.getBoundingClientRect(), i = Math.max(0, Math.min(11, Math.floor((e.clientX - b.left) / b.width * 12)));
  if (i !== Number(box.querySelector("input").value)) pickPrepay(P, box, i);
}

// ---------- the page ----------

const answer = (ic, c, title, sub) => `<div class="dcans" style="--c:var(--${c})"><span class="bi">${uiIcon(ic, 24)}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>`;
const foot = (P, text, main = false) => (admin(P) ? `<div class="dcfoot"><button type="button" class="btn${main ? " primary" : ""}" data-act="pp-edit" aria-haspopup="dialog">${esc(t(text))}</button></div>` : "");
const li = (n, sub, v) => `<li><div class="brow nb"><span class="n">${esc(n)}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span><span class="v"><b>${esc(v)}</b></span></div></li>`;
const card = (title, rows, more = "") => `<section class="card brows"><h4 class="dch">${esc(title)}</h4><ul>${rows}</ul>${more}</section>`;

function why(P, r) {
  const end = date(P, r.end), plus = ten(r.paid_now - (r.so_far ?? 0)), rest = r.months.filter((m) => m.state === "next");
  if (r.state === "rough") return t("pp.why.rough");
  if (r.off && r.kind !== "more") return [t(`pp.why.bonus.${r.kind}`, { b: eur(P, r.off), d: end }), r.fit > r.now ? t("pp.why.after") : ""].filter(Boolean).join(" ");
  if (r.kind !== "more") return t(`pp.why.${r.kind}`, { d: end });
  if (plus <= 0 || !rest.length) return t("pp.why.more", { d: end });
  const a = month(P, rest[0].from), b = month(P, rest.at(-1).from), names = !first(r.begin) ? "" : rest.length > 1 ? t("pp.fromTo", { a, b }) : a;
  return `${t("pp.why.plus", { x: eur(P, plus) })} ${names ? t(rest.length > 1 ? "pp.why.restMany" : "pp.why.restOne", { m: names }) : t("pp.why.rest")}`;
}

function spread(P, r) {
  if (r.range < 10) return "";
  const lo = r.diff - r.range, hi = r.diff + r.range, n = (v) => (/^\d/.test(eur(P, v)) ? v.toLocaleString(P._lang) : eur(P, v)), // "80 bis 220 €", but "€80 to €220"
     w = (v) => t(v >= 0 ? "pp.due" : "pp.credit", { x: eur(P, Math.abs(v)) });
  return lo >= 0 ? t("pp.spread", { a: n(lo), b: t("pp.due", { x: eur(P, hi) }) }) : hi <= 0 ? t("pp.spread", { a: n(-hi), b: t("pp.credit", { x: eur(P, -lo) }) }) : t("pp.spread", { a: w(lo), b: w(hi) });
}

function bonusRow(P, b) {
  const sub = b.how === "cash" ? t("pp.bonusCash") : b.kind === "pct" ? t(`pp.bonusPct.${b.base}`, { p: b.value.toLocaleString(P._lang) }) : t("pp.bonusBill");
  const v = eur(P, b.eur);
  return li(t("pp.bonus"), sub, b.how === "cash" ? v : b.kind === "pct" ? t("pp.about", { x: `−${v}` }) : `−${v}`);
}

function sideCards(P, x, r) {
  const more = r.kind === "more", over = r.diff >= 0, late = r.off && r.fit > r.now;
  const until = first(r.next) ? month(P, r.end) : date(P, r.end, { day: "numeric", month: "long" });
  const range = spread(P, r), text = (s) => `<p class="pprng">${esc(hold(s))}</p>`;
  const sum = card(t("pp.until", { d: date(P, r.end) }), li(t("pp.costs"), t(x.base_missing ? "pp.costsNoBase" : "pp.costsSub"), t("pp.about", { x: eur(P, r.total) })) + (r.bonus ? bonusRow(P, r.bonus) : "")
    + li(t("pp.yours"), r.groups.map(([n, v]) => t("pp.times", { n, x: nb(pay(P, v)) })).join(", "), pay(P, r.paid)),
    `<p class="dcsum"><span>${esc(t(over ? "pp.dueName" : "pp.creditName"))}</span><span>${esc(t("pp.about", { x: eur(P, Math.abs(r.diff)) }))}</span></p>${range ? text(range) : ""}`
    + (x.base_missing && admin(P) ? `<button type="button" class="ppadd" data-act="dw-set" data-k="tariff">${esc(t("pp.addBase"))}</button>` : ""));
  const next = more && r.fit <= r.now ? li(t("pp.fromOn", { d: date(P, r.next) }), t("pp.enough"), pay(P, r.now))
    : li(r.off ? t("pp.fromOnBare", { d: date(P, r.next) }) : t("pp.wholeYear"), t("pp.instead", { x: pay(P, r.now) }), eur(P, r.fit));
  const fit = r.kind === "fit" && !late ? "" : card(t("pp.fitting"), (more && r.left ? li(t("pp.even", { m: until }), r.left === 1 ? t("pp.lastOne") : t("pp.lastMany", { n: r.left }), eur(P, r.even)) : "") + next, text(t("pp.supplier")));
  const now = r.state === "rough" ? "" : card(t("pp.today"), li(t("pp.paid"), t("pp.paidSub", { n: r.paid_n, of: r.n }), pay(P, r.paid_now)) + li(t("pp.used"), "", eur(P, r.so_far)));
  const note = [t(r.state === "rough" ? "pp.noteRough" : x.result.price_mean ? "pp.noteMean" : "pp.note"), r.gaps ? t(r.gaps === 1 ? "pp.gap" : "pp.gaps", { n: r.gaps }) : "", t("pp.noteFeed")].filter(Boolean).join(" ");
  return `<div class="bcol">${sum}${fit}${now}<p class="dcnote">${esc(hold(note))}</p></div>`;
}

/** The whole page, in every state. */
export function prepayPage(P) {
  const x = P._pp, r = known(x), page = (main, side = "") => `<div class="bgrid"><section class="card bmain">${main}</section>${side}</div>`;
  if (x && !x.available) return page(answer("card", "mute", t("pp.title"), t("pp.unavailable")));
  if (P._ppLoading && (!x || (x.entered && !x.result)) || (!x && !P._ppAt)) return page(answer("card", "mute", t("pp.title"), t("pp.computing")));
  if (!x || (x.entered && !x.result)) return page(answer("card", "mute", t("pp.title"), t("pp.failed")) + `<div class="dcfoot"><button type="button" class="btn" data-act="pp-retry">${esc(t("retry"))}</button></div>`);
  if (!x.entered) return page(answer("card", "accent", t("pp.ask"), t(admin(P) ? "pp.askText" : "pp.askUser")) + foot(P, "pp.enter", true));
  if (!r) return page(answer("clock", "mute", t("pp.firstHead"), [x.result.since ? t("pp.firstSince", { d: date(P, x.result.since) }) : t("pp.firstNone"), t("pp.firstText")].join(" ")) + foot(P, "pp.enterUse", true));
  const head = r.kind === "fit" ? t("pp.fits") : t("pp.aboutHead", { x: t(r.kind === "more" ? "pp.due" : "pp.credit", { x: eur(P, Math.abs(r.diff)) }) });
  return page(answer(r.kind === "fit" ? "check" : "card", r.kind === "more" ? "warnc" : "use", head, why(P, r)) + (r.months.length ? chart(P, r) : "") + foot(P, "pp.change"), sideCards(P, x, r));
}

// ---------- the window with the entries ----------

/** A number as typed, in the notation of the language: "1.050,50" or "1,050.50". */
export function typed(text, lang) {
  const comma = (1.1).toLocaleString(lang).includes(","), s = String(text).trim().replace(comma ? /\.(?=\d{3}(\D|$))/g : /,(?=\d{3}(\D|$))/g, "").replace(",", ".");
  return s === "" ? NaN : Number(s);
}

const radios = (name, val, list) => `<div class="ppsg" style="--k:${list.length}">${list.map(([v, n]) => `<label><input type="radio" name="${name}" value="${v}"${String(val) === String(v) ? " checked" : ""}><span>${esc(n)}</span></label>`).join("")}</div>`;

/** Opens the window. save(data or null) keeps the entries and throws where that fails; done(saved) comes after it closed. */
export function openPrepay(P, { save, done }) {
  const root = P.shadowRoot;
  if (root.querySelector("dialog.ppd")) return;
  const x = P._pp, e = x?.entered, today = x?.day || iso(new Date()), show = (v) => (v == null ? "" : v.toLocaleString(P._lang, { minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2, useGrouping: false }));
  // The use of the last bill is only asked for while a measured year is missing.
  const since = P._balFirst || P._bal?.first_month, asksUse = x?.result ? x.result.state !== "result" : !since || since > plusMonths(today, -12).slice(0, 7);
  const F = { start: e?.start || "", n: e?.n || 12, pays: e ? e.pays.map((p) => ({ month: p.month, eur: show(p.eur) })) : [{ month: 0, eur: "" }], use: show(e?.year_kwh), bonus: e?.bonus ? { ...e.bonus, value: show(e.bonus.value) } : null };
  const d = document.createElement("dialog");
  d.className = "ppd";
  d.setAttribute("aria-labelledby", "pph");
  const $ = (s) => d.querySelector(s), money = sign(P);
  const begin = () => (F.start && F.start <= today ? yearBegin(F.start, today) : null);
  const inp = (id, value, unit, more) => `<span class="ppin"><input id="${id}" inputmode="decimal" autocomplete="off" value="${esc(value)}" ${more}>${unit ? `<span>${esc(unit)}</span>` : ""}</span>`;

  const form = () => {
    const b = begin(), B = F.bonus, many = F.pays.length > 1, from = (i) => (b ? t("pp.from", { d: date(P, plusMonths(b, i)) }) : "…");
    return `<form method="dialog" novalidate><div class="pphd"><span>${esc(t("pp.title"))}</span><button type="button" class="ib" data-pp="close" aria-label="${esc(t("close"))}">${uiIcon("close", 20)}</button></div><div class="ppbd"><h3 id="pph">${esc(t("pp.yourPay"))}</h3><p class="pphl">${esc(t("pp.onBill"))}</p>`
      + `<div class="ppf"><label for="pp-p0">${esc(t("pp.perMonth"))}</label>${F.pays.map((p, k) => `<div class="ppr${k ? " ab" : many ? " two" : ""}">${inp(`pp-p${k}`, p.eur, money, `data-pay="${k}" aria-describedby="pp-e1"${k ? ` aria-label="${esc(t("pp.newPay"))}"` : ""}`)}`
        + (k ? `<span class="ppin"><select data-from="${k}" aria-label="${esc(t("pp.validFrom"))}">${Array.from({ length: 11 }, (_, i) => `<option value="${i + 1}"${i + 1 === p.month ? " selected" : ""}>${esc(from(i + 1))}</option>`).join("")}</select></span><button type="button" class="ib" data-pp="rm" data-k="${k}" aria-label="${esc(t("pp.rmPay"))}">${uiIcon("close", 18)}</button>` : many ? `<span class="ppfix">${esc(from(0))}</span>` : "") + "</div>").join("")}<p class="pper" id="pp-e1" role="alert" hidden></p>`
      + (e && F.pays.length < 5 ? `<button type="button" class="ppadd" data-pp="add">${uiIcon("plus", 18)}${esc(t("pp.changed"))}</button>` : "") + "</div>"
      + `<div class="ppf"><label for="pp-s">${esc(t("pp.begins"))}</label><span class="ppin"><input id="pp-s" type="date" value="${esc(F.start)}" max="${today}" aria-describedby="pp-hs pp-e2"></span><p class="pphl" id="pp-hs">${esc(t("pp.beginsHelp"))}</p><p class="pper" id="pp-e2" role="alert" hidden></p></div>`
      + `<fieldset class="ppf"><legend>${esc(t("pp.perYear"))}</legend>${radios("pp-n", F.n, [[12, "12"], [11, "11"], [10, "10"]])}<p class="pphl">${esc(t("pp.perYearHelp"))}</p></fieldset>`
      + (asksUse ? `<div class="ppf"><label for="pp-u">${esc(t("pp.use"))}</label>${inp("pp-u", F.use, "kWh", 'aria-describedby="pp-hu pp-e3"')}<p class="pphl" id="pp-hu">${esc(t("pp.useHelp"))}</p><p class="pper" id="pp-e3" role="alert" hidden></p></div>` : "")
      + (B ? `<section class="ppb" aria-labelledby="pp-bh"><div class="ppbt"><h4 id="pp-bh">${esc(t("pp.bonusTitle"))}</h4><button type="button" class="ib" data-pp="rmb" aria-label="${esc(t("pp.rmBonus"))}">${uiIcon("close", 18)}</button></div>`
        + `<div class="pp2"><div class="ppf"><label for="pp-b">${esc(t("pp.amount"))}</label>${inp("pp-b", B.value, "", 'aria-describedby="pp-e4"')}</div><fieldset class="ppf"><legend>${esc(t("pp.unit"))}</legend>${radios("pp-bk", B.kind, [["pct", "%"], ["eur", money]])}</fieldset></div><p class="pper" id="pp-e4" role="alert" hidden></p>`
        + (B.kind === "pct" ? `<fieldset class="ppf"><legend>${esc(t("pp.pctOf"))}</legend>${radios("pp-bb", B.base, [["use", t("pp.ofUse")], ["all", t("pp.ofAll")]])}</fieldset>` : "")
        + `<fieldset class="ppf"><legend>${esc(t("pp.payout"))}</legend>${radios("pp-bh", B.how, [["bill", t("pp.withBill")], ["cash", t("pp.apart")]])}</fieldset><p class="pphl">${esc(b ? t("pp.bonusHelp", { d: date(P, dayBefore(plusMonths(b, 12))) }) : t("pp.bonusHelpBare"))}</p></section>`
        : `<button type="button" class="ppadd sep" data-pp="bonus">${uiIcon("plus", 18)}${esc(t("pp.addBonus"))}</button>`)
      + `</div><div class="ppft"><p class="pper" id="pp-e0" role="alert" hidden></p>${e ? `<button type="button" class="btn" data-pp="clear">${esc(t("pp.clear"))}</button>` : ""}<button type="submit" class="btn primary">${esc(t("pp.save"))}</button></div></form>`;
  };
  const read = () => {
    const pick = (n) => $(`[name=${n}]:checked`)?.value;
    d.querySelectorAll("[data-pay]").forEach((i) => { F.pays[i.dataset.pay].eur = i.value; });
    d.querySelectorAll("[data-from]").forEach((i) => { F.pays[i.dataset.from].month = Number(i.value); });
    F.start = $("#pp-s").value; F.n = Number(pick("pp-n"));
    if ($("#pp-u")) F.use = $("#pp-u").value;
    if (F.bonus && $("#pp-b")) Object.assign(F.bonus, { value: $("#pp-b").value, kind: pick("pp-bk") || F.bonus.kind, base: pick("pp-bb") || F.bonus.base, how: pick("pp-bh") || F.bonus.how });
  };
  const draw = (focus) => { const y = d.scrollTop; d.innerHTML = form(); d.scrollTop = y; const f = focus && $(focus); f?.focus({ preventScroll: true }); f?.scrollIntoView({ block: "nearest" }); };
  const close = (saved) => { if (!d.isConnected) return; if (d.open) d.close(); d.remove(); done(saved); };
  const bad = (id, text, field) => { const p = $(id); p.textContent = text; p.hidden = false; const f = field && $(field); f?.setAttribute("aria-invalid", "true"); f?.focus(); return null; };

  /** The entries as they are kept, or null with the first mistake named at its field. */
  const check = () => {
    read();
    d.querySelectorAll(".pper").forEach((p) => { p.hidden = true; });
    d.querySelectorAll("[aria-invalid]").forEach((f) => f.removeAttribute("aria-invalid"));
    const num = (v) => typed(v, P._lang), pays = F.pays.map((p) => ({ month: p.month, eur: Math.round(num(p.eur) * 100) / 100 }));
    for (const [k, p] of pays.entries()) {
      if (!(p.eur >= 1 && p.eur <= 2000)) return bad("#pp-e1", t("pp.err.pay", { a: eur(P, 1), b: eur(P, 2000) }), `#pp-p${k}`);
      if (pays.findIndex((y) => y.month === p.month) !== k) return bad("#pp-e1", t("pp.err.twice"), `[data-from="${k}"]`);
    }
    if (!F.start || F.start > today || F.start < "1990") return bad("#pp-e2", t("pp.err.start"), "#pp-s");
    let use = e?.year_kwh ?? null;
    if ($("#pp-u")) {
      use = F.use.trim() ? num(F.use) : null;
      if (use != null && !(use >= 1 && use <= 200000)) return bad("#pp-e3", t("pp.err.use"), "#pp-u");
    }
    let bonus = null;
    if (F.bonus) {
      const v = num(F.bonus.value), max = F.bonus.kind === "pct" ? 100 : 2000;
      if (!(v >= 0.01 && v <= max)) return bad("#pp-e4", t("pp.err.bonus", { x: F.bonus.kind === "pct" ? "100\u00a0%" : eur(P, 2000) }), "#pp-b");
      bonus = { kind: F.bonus.kind, value: v, base: F.bonus.base, how: F.bonus.how };
    }
    return { start: F.start, n: F.n, pays, year_kwh: use, bonus };
  };
  const send = async (data) => {
    const all = [...d.querySelectorAll(".ppft .btn")];
    all.forEach((b) => { b.disabled = true; });
    try { await save(data); } catch (err) { all.forEach((b) => { b.disabled = false; }); bad("#pp-e0", t("car.failed", { e: err?.message || err })); return; }
    close(true);
  };

  d.addEventListener("submit", (ev) => { ev.preventDefault(); const data = check(); if (data) send(data); });
  d.addEventListener("change", (ev) => {
    const f = ev.target;
    if (f.id === "pp-s") { read(); draw("#pp-s"); } else if (f.name === "pp-bk") { read(); draw(`[name=pp-bk][value=${f.value}]`); }
  });
  d.addEventListener("cancel", (ev) => { ev.preventDefault(); close(false); });
  d.addEventListener("click", (ev) => {
    if (ev.target === d) { const r = d.getBoundingClientRect(); if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) close(false); return; }
    const b = ev.target.closest("[data-pp]"), a = b?.dataset.pp;
    if (!a) return;
    if (a === "close") { close(false); return; }
    if (a === "clear") { send(null); return; }
    read();
    if (a === "add") {
      // Most likely the change is of this month; the next free one where that has its amount already.
      const now = begin() ? Array.from({ length: 12 }, (_, i) => plusMonths(begin(), i)).filter((m) => m <= today).length - 1 : 1, taken = new Set(F.pays.map((p) => p.month));
      const free = Array.from({ length: 11 }, (_, i) => i + 1).filter((m) => !taken.has(m));
      F.pays.push({ month: free.find((m) => m >= now) ?? free.at(-1), eur: "" });
      draw(`#pp-p${F.pays.length - 1}`);
    } else if (a === "rm") { F.pays.splice(Number(b.dataset.k), 1); draw("[data-pp=add]"); }
    else if (a === "bonus") { F.bonus = { kind: "pct", value: "", base: "use", how: "bill" }; draw("#pp-b"); }
    else if (a === "rmb") { F.bonus = null; draw("[data-pp=bonus]"); }
  });
  d.innerHTML = form();
  root.append(d);
  d.showModal();
  $(e && x.result?.state === "first" ? "#pp-u" : "#pp-p0")?.focus();
}

export const PREPAY_STYLE = `
.ppc{position:relative;display:grid;grid-template-columns:repeat(12,minmax(0,1fr));height:220px;margin-top:10px;border-bottom:1px solid var(--rule-strong);background:linear-gradient(var(--rule) 0 0) 0 0/100% 1px no-repeat,linear-gradient(var(--rule) 0 0) 0 50%/100% 1px no-repeat}
.ppc>span{display:flex;align-items:flex-end;justify-content:center;border-radius:6px 6px 0 0}.ppc>span.on{background:color-mix(in srgb,var(--accent) 10%,transparent)}
.ppc i{position:relative;display:block;width:min(30px,72%);border-radius:4px 4px 0 0;overflow:hidden}.ppc i,.dcl i.g{background:var(--grid)}.ppc i.fc,.dcl i.fc{background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--grid) 60%,transparent) 0 2px,color-mix(in srgb,var(--grid) 18%,transparent) 2px 6px)}.ppc i u{position:absolute;inset:auto 0 0;background:var(--grid)}
.ppc svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}.ppc path{fill:none;stroke:var(--ink);stroke-width:2px;stroke-dasharray:5 3;vector-effect:non-scaling-stroke}.ppc em{position:absolute;translate:-50% -4px;padding:1px 7px;border-radius:6px;background:var(--surface);font:600 13px/1.4 var(--sans);white-space:nowrap;pointer-events:none}
.ppc input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer;touch-action:pan-y}.ppc:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:4px;border-radius:4px}
.dcl i.ln{width:18px;height:0;border-radius:0;border-top:2px dashed var(--ink);background:none}.dcx .sm{display:none}
div.brow.nb{grid-template-columns:minmax(0,1fr) auto}.pprng{margin:0;padding:0 0 10px;font-size:13px;line-height:1.45;color:var(--mute)}.dcsum+.pprng{margin-top:-6px}
dialog.ppd{box-sizing:border-box;position:fixed;inset:0;margin:auto;width:min(520px,85vw);max-width:none;height:fit-content;max-height:90vh;padding:0;border:1px solid var(--rule);border-radius:22px;background:var(--surface);color:var(--ink);box-shadow:0 20px 70px -20px #00101466;overflow:auto;overscroll-behavior:contain}dialog.ppd::backdrop{background:#03141770;backdrop-filter:blur(2px)}
.ppd *{box-sizing:border-box}.pphd{position:sticky;top:0;z-index:3;display:flex;align-items:center;justify-content:space-between;padding:10px 12px 6px 20px;background:var(--surface);font-size:15px;color:var(--mute)}.ppd .ib{display:grid;place-items:center;flex:none;width:44px;height:44px}
.ppbd{padding:0 20px 16px}.ppbd h3{margin:0;font-size:21px;line-height:1.25;letter-spacing:-.02em;font-weight:600}.ppbd h4{margin:0;font-size:16px;font-weight:600}
.ppf{margin:18px 0 0;padding:0;border:0;min-width:0}.ppf>label,.ppf legend{display:block;margin-bottom:6px;padding:0;font-size:15px;font-weight:600}
.ppin{display:flex;align-items:center;gap:8px;height:48px;padding:0 14px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface)}.ppin:focus-within,.ppsg label:has(:focus-visible){outline:2px solid var(--accent);outline-offset:1px}.ppin:has([aria-invalid]){border-color:var(--danger)}
.ppin>:is(input,select){flex:1;min-width:0;width:100%;height:100%;margin:0;padding:0;border:0;outline:0;background:none;color:var(--ink);font:16px var(--sans)}.ppin option{background:var(--surface)}.ppin>span{color:var(--mute)}
.pphl,.pper{margin:6px 0 0;font-size:13px;line-height:1.45;color:var(--mute)}.pper{color:var(--danger)}
.ppsg{display:grid;grid-template-columns:repeat(var(--k,3),minmax(0,1fr));gap:3px;padding:3px;border-radius:11px;background:var(--surface-alt)}.ppsg label{position:relative;display:grid;place-items:center;min-height:44px;padding:0 6px;border-radius:9px;text-align:center;color:var(--mute);cursor:pointer}.ppsg input{position:absolute;opacity:0}.ppsg label:has(:checked){background:var(--surface);color:var(--ink);font-weight:600;box-shadow:0 0 0 1px var(--rule-strong)}
.ppr{display:grid;gap:8px;align-items:center}.ppr.two,.ppr.ab{grid-template-columns:minmax(0,2fr) minmax(0,3fr) 44px}.ppr+.ppr{margin-top:8px}.ppfix{padding-left:15px;color:var(--mute)}
.ppadd{display:inline-flex;align-items:center;gap:8px;min-height:44px;margin:4px 0 0;padding:0;border:0;background:none;color:var(--accent);font:600 15px var(--sans);text-align:left;cursor:pointer}.ppadd.sep{width:100%;margin-top:18px;padding-top:8px;border-top:1px solid var(--rule)}.ppadd:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:8px}
.ppb{margin-top:20px;padding-top:10px;border-top:1px solid var(--rule)}.ppbt{display:flex;align-items:center;justify-content:space-between}.pp2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}.pp2 .ppf{margin-top:4px}.pp2 .ppsg label{min-height:42px}.ppb>.pphl{margin-top:12px}
.ppft{position:sticky;bottom:0;display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;padding:12px 20px;border-top:1px solid var(--rule);background:var(--surface)}.ppft .pper{flex:1 0 100%;margin:0}.ppft .btn{min-height:44px}
@media (max-width:1000px){dialog.ppd{inset:auto 0 0;width:100%;margin:0;border-width:1px 0 0;border-radius:24px 24px 0 0}.pphd{padding-left:16px}.ppbd{padding-inline:16px}.ppft{padding:12px 16px calc(12px + var(--hec-bottom,var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px))))}.ppft .btn{flex:1}}
@media (max-width:760px){.ppc{height:150px}.dcx .lg{display:none}.dcx .lg+.sm{display:inline}}
@media (max-width:420px){.ppr.two,.ppr.ab{grid-template-columns:minmax(0,4fr) minmax(0,7fr) 36px;gap:6px}.ppr .ppin{padding:0 9px}.ppr .ib{width:36px}.ppfix{padding-left:10px}}
`;
