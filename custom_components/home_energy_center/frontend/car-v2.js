// The "Auto" page in the V2 design. The first card holds the charge level, one sentence on whether the car
// is ready in time, the way to charge, and what that way is set to; every setting opens a sheet (on a wide
// screen a small window). The second card is the plan, the hours up to the departure with their
// prices. On a phone the charges and the log are pages of their own. What is worked out for them (model,
// plan, notes) comes from carplan.js.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, info }, { t, clock, when: whenText }, { icon: tileIcon }, { carCheckPage, carCheckWords },
  { model, statusParts, choiceOpts, chargerNote, autoNote, departures, carBar, blindBar, liveNow, srcBar, planRows, freeRows, planHover, planAria, noSunText, barCtl, history: carHistory, ctShort, ct, pct, share, MODE_ICON }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("carcheck-v2.js"), mod("carplan.js")]);

const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// "Morgen um 06:00", "Samstag um 06:00": a moment as the start of a sentence.
function dayTime(P, m, iso) {
  const dd = Math.round((Date.parse(P._haDate(iso)) - Date.parse(P._haNow().date)) / 864e5);
  const day = dd === 0 ? t("dayl.today") : dd === 1 ? t("dayl.tomorrow")
    : new Date(iso).toLocaleDateString(m.lc, { weekday: "long", ...(dd > 6 || dd < 0 ? { day: "numeric", month: "numeric" } : {}), timeZone: P._haTz() });
  return t("cv.at", { day, time: clock(iso, P._haTz()) });
}

// "um 05:00" within the next day, further ahead with its day: "Montag um 05:00".
const soon = (iso) => Date.parse(iso) - Date.now() < 20 * 3600e3;
const atTime = (P, m, iso) => (soon(iso) ? t("cv.atTime", { time: m.hm(iso) }) : dayTime(P, m, iso));

const kmTxt = (m, v) => (m.kmPer != null ? `${Math.round(v * m.kmPer).toLocaleString(m.lc)} km` : "");
const rowsOf = (list) => (list.length ? `<dl class="vdl">${list.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v.replace(/(\d) (?=\D)/g, "$1\u00a0"))}</dd>`).join("")}</dl>` : "");

// The state beside the car's name, with a dot: plugged in, or charging and with what.
function stateLine(P, ev, sc, m) {
  const p = m.p;
  if (p.state === "charging") {
    const sun = sc.now?.mode === "pv";
    return [sun ? "sun" : "grid", `${sun ? t("bar.pill.sun") : up(t("car.state.charging"))} · ${P._fmt(ev.w)}`];
  }
  return ["plugged", "unplugged"].includes(p.state) ? [p.state === "plugged" ? "in" : "", up(t(`car.state.${p.state}`))] : null;
}

// "Now" for an amount while it charges: its own card below says everything, so the sentence on top is not needed.
const amountRuns = (ev, sc, b) => !!ev.amount && (ev.w || 0) > 100 && ev.connected !== false && !!sc.auto && !sc.paused && !ev.charger?.foreign
  && !(b && b.shown != null && b.need < 0.05);

function amountCard(P, m, ev) {
  const { kwh, done } = ev.amount, num = (v) => v.toLocaleString(m.lc, { minimumFractionDigits: 1, maximumFractionDigits: 1 }), kw = (v) => `${num(v / 1000)} kW`;
  const end = new Date(Date.now() + Math.max(0, kwh - done) / (ev.w / 1000) * 3.6e6).toISOString(), day = Math.round((Date.parse(P._haDate(end)) - Date.parse(P._haNow().date)) / 864e5);
  const to = day === 0 ? m.hm(end) : day === 1 ? `${t("dayl.tomorrow")} ${m.hm(end)}` : m.tm(end), price = P._data?.price;
  return `<div class="vamt"><div><h4>${esc(t("cv.charges", { span: t("cv.to", { to }) }))}</h4><p>${esc(t("x.amt.of", { done: P._kwh(done, 1).replace(/\s*kWh$/, ""), kwh: P._kwh(kwh, 0) }))}</p></div>`
    + `<div><b>${esc(num(ev.w / 1000))}<small> kW</small></b>${price != null ? `<p>${esc(ct(price, m.lc))}</p>` : ""}</div></div><div class="vamb">${srcBar(ev, kw)}</div>`;
}

// The answer on top: whether the car is ready in time, how far it gets, or what it waits for; with
// one line below. b: what the charge bar worked out (null without a charge level).
function answer(P, ev, sc, m, b) {
  const { nx, plan, p } = m;
  const at = nx ? dayTime(P, m, nx.at) : "";
  const range = m.soc != null && m.kmPer != null ? t("cv.range", { km: kmTxt(m, m.soc) }) : "";
  const depLine = nx ? t("bar.dep", { when: P._schedWhen(nx.at) }) : t("bar.noDep");
  if (amountRuns(ev, sc, b) && (b || !nx)) return { head: nx ? depLine : "", sub: "" };
  if (!b) return { head: ev.soc == null && !p.known ? t("x.amt.noSoc") : depLine, sub: ev.soc == null && !p.known && nx ? depLine : "" };
  const goal = b.shown, need = b.need, done = goal != null && need < 0.05;
  // Switched by hand or elsewhere: what the plan says is not what happens.
  const driven = !!sc.auto && !sc.paused && !ev.charger?.foreign;
  if (done) return { head: t("cv.done", { p: pct(m.soc) }), sub: nx ? depLine : range, good: true };
  if (m.chosen === "off") return { head: t("cv.stays", { p: pct(m.soc) }), sub: range };
  // Not plugged in stands beside the car's name already: here, what plugging in brings and by when.
  if (ev.connected === false && !(nx && driven && plan && !plan.feasible)) {
    const w0 = m.wins[0];
    if (nx && driven && plan?.feasible && w0) return { head: t("cv.ready", { at, p: goal != null ? pct(goal) : "" }), sub: w0.start === 0 ? t("cv.plugNow") : t("cv.plugBy", { at: atTime(P, m, w0.from) }) };
    if (!nx && driven && m.chosen === "smart" && p.pv_hours) return { head: t("cv.plugSun", { when: whenText(p.pv_first) }), sub: range };
    return { head: range || t("cv.level", { p: pct(m.soc) }), sub: nx ? depLine : t("cv.plug") };
  }
  if (!driven && !b.charging) return { head: t("cv.level", { p: pct(m.soc) }), sub: range };
  const amt = ev.amount;
  // Smart keeps to its plan, also while it charges slowly now; else the power now, or the wallbox's most, counts.
  // Once without a departure it charges at the smallest current where the wallbox can.
  const once = !nx && driven && m.choice === "single", slow = once && ev.mode_options?.includes("minpv");
  const rate = b.charging ? ev.w / 1000 : (slow && m.slowKw) || p.rate_kw || ev.max_kw;
  const atRate = rate > 0 ? new Date(Date.now() + need / rate * 3.6e6).toISOString() : null;
  if (amt) return { head: atRate ? t("cv.amount", { at: dayTime(P, m, atRate), kwh: P._kwh(amt.kwh, 0) }) : t("x.amt.of", { done: P._kwh(amt.done, 1), kwh: P._kwh(amt.kwh, 0) }), sub: depLine };
  if (nx && driven && plan && !plan.feasible) {
    const reach = m.reach(plan);
    return { head: reach != null ? t("cv.short", { at, p: pct(reach) }) : t("cv.shortNo", { at }), warn: true,
      sub: reach != null && goal > reach ? t("cv.missing", { p: pct(goal - reach) }) : "",
      rest: atRate && goal != null ? t("cv.laterAt", { p: pct(goal), at: atTime(P, m, atRate) }) : "" };
  }
  const single = m.choice === "single" || !driven || m.chosen === "now";
  const finish = driven && plan?.feasible && m.chosen === "smart" ? plan.last_end : plan?.feasible && m.chosen === "now" && !b.charging ? plan.last_end : single ? atRate : null;
  if (nx && finish) {
    const lead = Math.round((Date.parse(nx.at) - Date.parse(finish)) / 60000);
    if (lead < 0) return { head: t("cv.ready", { at: dayTime(P, m, finish), p: goal != null ? pct(goal) : "" }), sub: t("bar.tooLate"), rest: depLine, warn: true };
    const sub = lead >= 5 ? t("bar.buffer", { d: P._dur(lead) }) : "";
    return m.chosen === "smart" ? { head: t("cv.ready", { at, p: goal != null ? pct(goal) : "" }), sub, good: true, ahead: true }
      : { head: t("cv.ready", { at: dayTime(P, m, finish), p: goal != null ? pct(goal) : "" }), rest: depLine, sub, good: true, ahead: true };
  }
  if (once && finish) return { head: t("cv.ready", { at: dayTime(P, m, finish), p: goal != null ? pct(goal) : "" }), rest: t(slow ? "cv.onceNow" : "cv.onceNowFull") };
  if (nx) return { head: depLine, sub: "", rest: plan ? "" : t({ unknown: "sched.unknown" }[sc.state] || "sched.nofc") };
  if (finish) return { head: t("cv.ready", { at: dayTime(P, m, finish), p: goal != null ? pct(goal) : "" }), rest: depLine };
  // No departure: the sun, and the grid only under the price limit.
  if (b.charging) return { head: t(sc.now?.mode === "pv" ? "bar.pill.sun" : "x.h.now"), rest: depLine };
  if (p.pv_hours) {
    const to = m.cap && m.soc != null ? Math.min(goal ?? 100, Math.round(m.soc + p.pv_kwh * m.eta / m.cap * 100)) : null;
    return { head: t("cv.sunFrom", { when: whenText(p.pv_first) }), rest: to != null ? t("cv.sunTo", { p: pct(to) }) : depLine };
  }
  return { head: t("cv.noSun"), rest: depLine };
}

// What the chosen way is set to: rows that each open their sheet, name left and value right. Smart has the departure and what it puts
// first, now its speed and amount, off only the departure.
function cells(P, ev, sc, m, wide) {
  const k = m.chosen, set = sc.settings || {}, { plan, nx } = m;
  if (!k) return "";
  const cell = (sheet, label, value, sub, dis) => `<button type="button" class="vcell" data-x="cvs-${sheet}" aria-haspopup="dialog"${dis ? " disabled" : ""}><em>${esc(label)}</em> <span><b>${esc(value)}</b>${sub ? ` <small>${esc(sub)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
  const dep = cell("dep", t("x.dep.title"), nx ? P._schedWhen(nx.at) : t("cv.depNone"), nx ? t(`cv.dep.${nx.source || "week"}`) : m.free ? t("cv.depOff") : "");
  if (k === "off") return `<div class="vcells">${dep}</div>`;
  if (k === "now") {
    const kw = (v) => `${v.toLocaleString(m.lc, { maximumFractionDigits: 1 })} kW`, amps = P._svVal("amps", set.amps ?? ev.charger?.range?.[1] ?? 16);
    const spd = m.slowKw != null || m.own, by = !!set.by_amount;
    const how = m.speed === "slow" ? t("x.spd.slowSub", { kw: kw(m.slowKw) }) : m.speed === "fixed" ? `${amps} A · ${kw(amps * 230 * (ev.charger?.wired || 3) / 1000)}` : ev.max_kw ? kw(ev.max_kw) : "";
    return `<div class="vcells">${spd ? cell("speed", t("x.opt.speed"), t(`x.spd.${m.speed || "fast"}`), how, !m.admin) : ""}`
      + `${cell("amount", t("x.opt.amount"), by ? P._kwh(P._svVal("kwh", set.amount_kwh ?? 10), 0) : t("x.amt.goal"), by ? t("x.amt.note") : m.goal != null ? pct(m.goal) : "", !m.admin)}</div>`;
  }
  const single = m.choice === "single", slow = ev.mode_options?.includes("minpv"), cap = set.price_cap != null ? t("cv.p.cap", { ct: ctShort(set.price_cap, m.lc).replace(" ", "\u00a0") }) : "";
  let value, note = "";
  if (!nx) {
    // The preference only counts towards a departure: without one, what happens instead.
    value = t(single ? "cv.toGoal" : "cv.sunOnly");
    note = single ? t(slow ? "cv.slowSun" : "cv.fullPower") : cap;
  } else {
    value = [t(`x.pref.${m.prefer}`), single ? t("x.opt.once") : ""].filter(Boolean).join(" · ");
    if (sc.now?.why === "short") note = t("cv.p.short");
    else if (m.prefer !== "sun") note = t(`x.pref.d.${m.prefer}`);
    else if (plan) note = plan.pv_kwh > 0.05 ? (plan.grid_kwh > 0.05 ? t("cv.p.mix", { p: share(plan.pv_share) }) : t("cv.p.allSun")) : t(m.fixed ? "cv.p.noSunFixed" : "cv.p.noSun");
  }
  return `<div class="vcells">${dep}${cell("pref", t("x.opt.prefer"), value, note, !m.admin)}</div>`;
}

// Off, smart, now.
function modes(m) {
  const opts = (m.canOff ? ["off"] : []).concat(m.opts), dis = m.admin && m.canOff ? "" : " disabled";
  return `<div class="vseg" role="radiogroup" aria-label="${esc(t("x.how"))}">${opts.map((k) => `<button type="button" role="radio" data-sched="st-${k}" aria-checked="${k === m.chosen}"${dis}>${uiIcon(MODE_ICON[k], 18)}<span>${esc(t(`x.st.${k}`))}</span></button>`).join("")}</div>`;
}

// The hours ahead as columns: the price of each hour, or the spare sun where the price is always the
// same. The hours the car charges in carry the colour of their source; what they cost on average and the
// dearest hour stand above their columns.
function hours(P, m, { rows, o }, wide) {
  const n = rows.length, dt = o.dt || 1;
  const byPrice = !o.flat && !o.free && rows.some((x) => x.price != null);
  const kw = (x) => ((x.pv || 0) + (x.grid || 0)) / dt;
  const val = (x) => (byPrice ? x.price ?? 0 : Math.max((x.sun || 0) / 1000, kw(x)));
  const lo = Math.min(0, ...rows.map(val)), hi = Math.max(...rows.map(val), byPrice ? 0.01 : 0.1);
  const high = (x) => Math.max(3, (val(x) - lo) / (hi - lo) * 100);
  let sun = false, grid = false, rest = false;
  const cols = rows.map((x) => {
    const c = kw(x) * dt, f = c > 0.005 ? (x.pv || 0) / c : null;
    let bg = "";
    if (f == null) rest = rest || val(x) > 0.02;
    else {
      sun = sun || f > 0.02; grid = grid || f < 0.98;
      bg = f > 0.98 ? "background:var(--pv);" : f < 0.02 ? "background:var(--grid);" : `background:linear-gradient(0deg,var(--pv) ${share(f)},var(--grid) 0);`.replace(" %", "%");
    }
    return `<i style="${bg}height:${high(x).toFixed(1)}%"></i>`;
  }).join("");
  let labels = "";
  if (byPrice) {
    const lb = (i, h, txt, cls) => { const at = (i + 0.5) / n * 100; return `<span class="${cls}${at < 8 ? " s" : at > 92 ? " e" : ""}" style="left:${(at < 8 ? 0 : at > 92 ? 100 : at).toFixed(1)}%;bottom:${h.toFixed(1)}%">${esc(txt)}</span>`; };
    const cents = (v) => `${Math.round(v * 100).toLocaleString(m.lc)} ct`;
    // The window that takes the most from the grid carries the average of all of them.
    const kwh = rows.reduce((a, x) => a + (x.grid || 0), 0);
    let best = null, cur = null;
    rows.forEach((x, i) => {
      if ((x.grid || 0) <= 0.005) { cur = null; return; }
      if (!cur) cur = { a: i, kwh: 0, h: 0 };
      cur.b = i; cur.kwh += x.grid; cur.h = Math.max(cur.h, high(x));
      if (!best || cur.kwh > best.kwh) best = cur;
    });
    const mid = best ? (best.a + best.b) / 2 : null, top = rows.reduce((a, x, i) => (x.price != null && (a < 0 || x.price > rows[a].price) ? i : a), -1);
    if (best && kwh > 0.05) labels += lb(mid, best.h, `⌀ ${cents(rows.reduce((a, x) => a + (x.grid || 0) * (x.price || 0), 0) / kwh)}`, "w");
    if (top >= 0 && (mid == null || Math.abs(top - mid) / n > (wide ? 0.12 : 0.2))) labels += lb(top, high(rows[top]), cents(rows[top].price), "");
  }
  // The time ahead in equal parts, named at their borders; at the end the departure. "10:00 PM" needs more room.
  const start = new Date(rows[0].t).getTime(), step = dt * 3600e3;
  const long = m.hm(rows[0].t).length > 5, parts = long ? 3 : 4;
  const marks = Array.from({ length: parts + 1 }, (_, i) => Math.round(n * i / parts)).filter((x, i, a) => a.indexOf(x) === i && (x === n || x / n <= (o.dep ? (wide ? 0.8 : long ? 0.4 : 0.55) : 0.8)));
  const last = o.dep || new Date(start + n * step).toISOString();
  const ax = marks.map((i) => `<span class="${i === 0 ? "s" : i === n ? `e${o.dep ? " d" : ""}` : ""}" style="left:${(i / n * 100).toFixed(2)}%">${esc(i === 0 ? t("sched.now") : i === n ? (o.dep ? t("x.dep", { at: m.hm(last) }) : m.hm(last)) : m.hm(rows[i].t))}</span>`).join("");
  const key = (c, text) => `<span><i style="background:${c}"></i>${esc(text)}</span>`;
  // Only what the labels and the heading do not say: which colour is which, and what the grey columns are without prices.
  const leg = ((sun && grid) || !byPrice ? (sun ? key("var(--pv)", t("cv.k.sun")) : "") + (grid ? key("var(--grid)", t("cv.k.grid")) : "") : "") + (rest && !byPrice ? key("var(--vidle)", t("cv.k.spare")) : "");
  return `<div class="vchw${labels ? " lab" : ""}"><div class="vch${n > 32 ? " fine" : ""}" data-hv="xsched" role="img" aria-label="${esc(planAria(P, rows, o))}">${cols}</div>${labels ? `<div class="vcl" aria-hidden="true">${labels}</div>` : ""}</div>`
    + `<div class="vax" aria-hidden="true">${ax}</div>${leg ? `<p class="vleg" aria-hidden="true">${leg}</p>` : ""}`;
}

// When it charges, as a heading with one line below.
function planHead(P, ev, sc, m, b) {
  const { plan, wins } = m, now = sc.now?.why;
  if (m.chosen === "off") return { head: t("cv.off"), sub: t("cv.offSub") };
  if (b && b.shown != null && b.need < 0.05) return { head: t("bar.done"), sub: sc.auto && !sc.paused && ev.connected !== false && now === "done" ? t("x.stat.doneSun") : "" };
  const amt = ev.amount;
  if (amt) return { head: t("x.stat.now"), sub: t("x.amt.of", { done: P._kwh(amt.done, 1), kwh: P._kwh(amt.kwh, 0) }) };
  const st = ["min", "short", "cheap", "single"].includes(now) ? statusParts(P, m, true) : null;
  // Below the minimum, or under the price limit, it charges at once, whatever the plan has for later.
  if (st && now !== "short" && !(wins[0]?.start === 0)) return { head: t("x.stat.chargeNow").replace(/\.$/, ""), sub: st.head };
  if (plan && wins.length) {
    const w0 = wins[0], charging = (ev.w || 0) > 100, one = wins.length === 1, end = plan.last_end || w0.to;
    // Within a day the hour is enough; further ahead the weekday stands with it.
    const from = soon(w0.from) ? m.hm(w0.from) : m.tm(w0.from);
    const planned = ev.connected === false || (w0.start === 0 && !charging) || !sc.auto || sc.paused || ev.charger?.foreign;
    const span = w0.start === 0 ? t(planned ? "cv.nowTo" : "cv.to", { to: m.hm(w0.to) }) : t("cv.span", { from, to: m.hm(w0.to) });
    const head = one ? t(planned ? "cv.planned" : "cv.charges", { span }) : t("cv.parts", { n: wins.length, end: m.tm(end) });
    const src = t(`x.src.${plan.pv_kwh > 0.05 ? (plan.grid_kwh > 0.05 ? "mix" : "pv") : "grid"}`);
    const how = m.chosen === "now" ? (m.speed === "fast" ? t("cv.full") : "") : m.fixed || !plan.feasible || plan.grid_kwh <= 0.05 ? "" : t(m.prefer === "green" ? "cv.green" : "cv.cheapest");
    const cau = sc.cautious ? t("x.why.cautious", { p: share(sc.cautious.share) }) : "";
    return { head, sub: st ? st.head : [up([how, src].filter(Boolean).join(", ")), cau].filter(Boolean).join(". ") };
  }
  if (st) return { head: st.head, sub: st.sub };
  if (m.chosen === "now") return { head: t("x.stat.now"), sub: "" };
  if (!m.nx && m.chosen === "smart") return { head: t(m.p.pv_hours ? "cv.sunPlan" : "cv.noPlan"), sub: "" };
  return { head: "", sub: "" };
}

// Beside the plan's heading what it costs, and below what the chosen way is worth against the other.
// Without a departure: the sun expected for the car.
function figures(P, m) {
  const { plan, p } = m;
  if (plan && plan.pv_kwh + plan.grid_kwh > 0.05) {
    const other = m.alts?.[m.chosen === "now" ? m.prefer : "now"], diff = other ? other.cost_eur - plan.cost_eur : 0;
    const reach = plan.feasible ? null : m.reach(plan);
    const cmp = reach != null && m.kmPer != null ? [`${kmTxt(m, reach)} ${t("cv.f.range")}`]
      : m.chosen === "smart" && diff >= 0.01 ? [`${P._money(diff)} ${t("cv.f.less")}`, "good"]
      : m.chosen === "now" && diff <= -0.01 && other.feasible ? [`${P._money(-diff)} ${t("cv.f.more")}`, "warn"]
      : plan.pv_kwh > 0.05 ? [`${share(plan.pv_share)} ${t("cv.f.sun")}`, "good"] : null;
    return { value: P._money(plan.cost_eur || 0), cmp };
  }
  if (!m.nx && m.chosen === "smart" && m.choice !== "single" && p.pv_hours && !p.done) {
    const km = m.kmPer && m.cap ? Math.min(p.pv_kwh, p.need_kwh || p.pv_kwh) * m.eta / m.cap * 100 : null;
    return { value: P._kwh(p.pv_kwh, 1), cmp: km ? [`+${kmTxt(m, km)} ${t("cv.f.km")}`, "good"] : null };
  }
  return { value: "", cmp: null };
}

// The car check, and on a phone the charges and the log, each with its latest in short.
function moreRows(P, ev, sc, wide) {
  const row = (k, icon, title, sub) => `<button type="button" class="vlr" data-x="vsub-${k}">${uiIcon(icon, 20)}<span><b>${esc(title)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
  const check = row("check", "car", t("cc.title"), carCheckWords(P));
  if (wide) return `<section class="vc vlrs all">${check}</section>`;
  const mo = ev.sessions?.months?.[0], last = P._schedLog(sc.log, "rows")?.[0];
  const month = mo?.n ? t("cv.evlSub", { month: new Date(`${mo.month}-15T12:00:00Z`).toLocaleDateString(P._lang, { month: "long", timeZone: "UTC" }), n: mo.n, kwh: P._kwh(mo.kwh, 0), cost: mo.cost_eur != null ? P._money(mo.cost_eur) : "" }) : "";
  return `<section class="vc vlrs">${ev.sessions ? row("evl", "list", t("evl.title"), month) : ""}${row("log", "history", t("x.tab.log"), last ? t("cv.logLast", { x: last.main }) : "")}${check}</section>`;
}

// Whether the page has the room for two columns; then the charges stand below them as ever.
export const carWide = (P) => (P.shadowRoot?.getElementById("carx")?.clientWidth || 0) >= 820;
// The page within the car's page: its settings, the car check, and on a phone the charges or the log.
export const carSub = (P) => (["set", "check"].includes(P._xTab) ? P._xTab : ["evl", "log"].includes(P._xTab) && !carWide(P) ? P._xTab : "");

export function renderCarV2(P, ev, sc) {
  const m = model(P, ev, sc), { nx, plan, p } = m, set = sc.settings || {};
  const wide = carWide(P), sub = carSub(P);
  const other = !!set.other_car, est = !!ev.soc_info?.estimated;
  const name = other ? t("x.other.name") : ev.name;
  const ico = `<span class="cico" style="--c:var(--ev)">${tileIcon("car")}</span>`;
  // The settings are a page of their own, opened from the car's head and closed the same way.
  if (sub === "check") return `<div class="vsubh cc"><button type="button" class="vback" data-x="vset-0">${uiIcon("chev", 18)}<span>${esc(t("tab.car"))}</span></button><h3 class="sr">${esc(t("cc.title"))}</h3></div>${carCheckPage(P)}`;
  if (sub && sub !== "set") {
    return `<div class="vsubh"><button type="button" class="vback" data-x="vset-0">${uiIcon("chev", 18)}<span>${esc(t("tab.car"))}</span></button></div>`
      + (sub === "log" ? `<section class="vc vlogc"><h3>${esc(t("x.tab.log"))}</h3>${carHistory(P, ev, sc, m, true)}</section>` : "");
  }
  if (sub) {
    return `<div class="vhd set"><button type="button" class="vback" data-x="vset-0">${uiIcon("chev", 18)}<span>${esc(name)}</span></button><h3>${esc(t("x.tab.set"))}</h3></div>`;
  }
  const full = carBar(P, ev, m), blind = full ? "" : blindBar(P, ev, m), b = full ? m.bar : null;
  const a = answer(P, ev, sc, m, b);
  const swap = (cls) => `<button type="button" class="${cls}" data-sched="other-${other ? 0 : 1}">${esc(other ? t("x.other.back", { name: ev.name }) : t("x.other.ask"))}</button>`;
  const canSwap = m.admin && (other || (["plugged", "charging"].includes(p.state) && !!ev.soc_info));

  const sheetBtn = (k, label) => `<button type="button" class="btn" data-x="cvs-${k}" aria-haspopup="dialog">${esc(label)}</button>`;

  // 1. The car, its charge with the goal, the answer, and how it charges.
  const st = stateLine(P, ev, sc, m);
  let html = `<section class="vc${wide ? " col" : ""}"><div class="vhd">${ico}<div class="n"><h3>${esc(name)}</h3>${st ? `<p><i class="${st[0]}" aria-hidden="true"></i>${esc(st[1])}</p>` : ""}</div>`
    + `<button type="button" class="vib" data-x="vset-1" aria-label="${esc(t("cv.set"))}" title="${esc(t("cv.set"))}">${uiIcon("sliders", 22)}</button></div>`;
  if (other && m.admin) html += swap("vlnk");
  if (b) {
    const goal = b.shown, ctl = barCtl(P, ev), warn = b.over || a.warn ? " warn" : "", gkm = goal != null ? kmTxt(m, goal) : "";
    const inner = `<em>${esc(t("sched.goal"))}</em><b>${esc(goal != null ? pct(goal) : "–")}</b>${gkm ? `<em>${esc(gkm)}</em>` : ""}`;
    html += `<div class="vlv"><p class="now"><span class="sr">${esc(t("now"))} </span><b>${est ? "≈ " : ""}${Math.round(m.soc)}<small>%</small></b>${p.km_now != null ? `<span>${esc(`${p.km_now.toLocaleString(m.lc)} km`)}</span>` : ""}</p>`
      + (ctl ? `<button type="button" class="vgoal${warn}${b.draft ? " draft" : ""}" data-x="cvs-goal" aria-haspopup="dialog"><span>${inner}</span>${uiIcon("chev", 18)}</button>` : goal != null ? `<p class="vgoal${warn}"><span>${inner}</span></p>` : "")
      + `</div><div class="xbar${a.warn ? " late" : ""}">${b.line}${b.hint}${b.warn}</div>`;
  } else if (blind) html += blind;
  else if (!p.known) {
    html += `<p class="xnote">${esc(t("car.missing"))}</p>${m.admin ? `<div class="acts"><button type="button" class="btn" data-act="goto" data-tab="einstellungen">${uiIcon("gear", 18)}${esc(t("car.add"))}</button></div>` : ""}`;
  }
  // Good only when the car is ready in time; what is just told (the range, the departure) stays plain.
  const line = [a.rest ? esc(a.rest) : "", a.sub ? (a.warn || a.ahead ? `<b class="${a.warn ? "warn" : "good"}">${esc(a.sub)}</b>` : esc(a.sub)) : ""];
  const subLine = (a.warn ? line.reverse() : line).filter(Boolean).join(", ");
  const [ic, tone] = a.warn ? ["warn", "warn"] : a.good ? ["check", "ok"] : ev.connected === false ? ["plug", ""] : m.chosen === "smart" && !nx && m.choice !== "single" ? ["sun", ""] : ["info", ""];
  if (a.head) html += `<div class="vans ${tone}" role="status">${uiIcon(ic, 20)}<p><b>${esc(a.head.replace(/(\d) (?=[%a-z])/gi, "$1\u00a0"))}</b>${subLine ? `<span class="vsub">${subLine}</span>` : ""}</p></div>`;
  if (a.warn && nx && m.admin) html += `<div class="vacts">${sheetBtn("dep", t("cv.depSet"))}${b ? sheetBtn("goal", t("cv.goalSet")) : ""}</div>`;
  if (ev.other_hint && m.admin) html += `<div class="xohint" role="status"><span>${esc(ev.other_hint === "plug" ? t("x.other.hintPlug", { name: ev.name }) : t("x.other.hint", { name: ev.name, kwh: P._kwh(ev.plug_kwh || 0, 1) }))}</span><button type="button" data-sched="other-1">${esc(t("x.other.yes"))}</button></div>`;
  html += `<h3 class="sr">${esc(t("cv.how"))}</h3>${modes(m)}${cells(P, ev, sc, m)}${chargerNote(P, m)}${autoNote(P, m)}`;

  // 2. What comes of it: when it charges, at what cost, and the hours up to the departure.
  const h = planHead(P, ev, sc, m, b);
  // By hand, or driven by someone else: the plan is not what happens, unless it is only there to be read.
  const idle = (sc.auto || sc.can_auto) && (!sc.auto || sc.paused || ev.charger?.foreign), planned = !idle && !ev.amount;
  let data = null;
  if (planned && p.known && plan && m.wins.length) data = planRows(m);
  else if (planned && p.known && !nx && m.chosen === "smart" && m.choice !== "single" && !p.done) data = freeRows(P, m, ev);
  let view = "";
  if (data) {
    planHover(P, m, data.rows, data.o);
    if (data.rows.some((x) => (x.pv || 0) + (x.grid || 0) > 0.005 || (x.sun || 0) > 50)) view = hours(P, m, data, wide);
  }
  const noSun = !nx && data && !p.pv_hours ? noSunText(P, m, ev, data) : "";
  const amount = amountRuns(ev, sc, b), live = amount ? amountCard(P, m, ev) : liveNow(P, ev, sc, m, true, true);
  const price = P._data?.price, kwh = plan ? plan.pv_kwh + plan.grid_kwh : 0, avg = plan && plan.grid_kwh > 0.05 ? plan.slots.reduce((s, x) => s + (x.grid_kwh || 0) * x.price, 0) / plan.grid_kwh : null;
  const det = [];
  const cur = p.state === "charging" ? ev.sessions?.current : null;
  if (cur?.kwh > 0.05) det.push([t("bar.s.since", { at: m.hm(cur.start) }), P._kwh(cur.kwh, 1)]);
  if (b && b.shown != null && b.need >= 0.05 && m.chosen !== "off" && !ev.amount) {
    det.push([t("cv.d.need"), [P._kwh(b.need, 1), kmTxt(m, b.top - m.soc)].filter(Boolean).join(" · ")]);
    const rate = p.rate_kw || ev.max_kw;
    if (rate) det.push([t("cv.d.dur"), `≈ ${P._dur(b.need / rate * 60)}`]);
  }
  if (planned && !m.fixed && avg != null && price != null) det.push([t("cv.d.price"), t("cv.d.priceV", { avg: ctShort(avg, m.lc), now: ctShort(price, m.lc) })]);
  if (planned && kwh > 0.05 && (m.fixed || plan.pv_kwh > 0.05)) det.push([t("cv.d.per"), ct((plan.cost_eur || 0) / kwh, m.lc)]);
  const cold = nx?.cold;
  if (cold && cold.pct >= 3) {
    const n = (v, d = 0) => v.toLocaleString(m.lc, { maximumFractionDigits: d }).replace("-", "−");
    det.push([t("cv.d.cold", { temp: n(cold.temp) }), `${n(cold.cons, 1)} kWh/100 km (+${n(cold.pct)} %)`]);
  }
  const si = ev.soc_info;
  const more = rowsOf(det) + (est ? `<p class="vnote">${esc(t("car.socFrom", { p: pct(si.measured), at: m.tm(si.at), name: si.name }))}</p>` : "")
    + (m.fixed && plan?.pv_kwh > 0.05 ? `<p class="vnote">${esc(t("x.feedNote"))}</p>` : "")
    + (canSwap && !other ? swap("vlnk") : "");
  html += `${wide && more ? `<div class="cvdet">${more}</div>` : ""}</section>`;

  const f = planned ? figures(P, m) : { value: "", cmp: null };
  const cmp = f.cmp ? `<b class="${f.cmp[1] || ""}">${esc(f.cmp[0])}</b>` : "";
  let card = "";
  if (h.head && !idle && !amount) {
    card += `<div class="vph"><h4>${plan ? `${esc(h.head.replace(/\S+$/, ""))}<span>${esc(h.head.match(/\S+$/)[0])} ${info(esc(t("sched.about")), t("fc.car"))}</span>` : esc(h.head)}</h4>${f.value ? `<b>${esc(f.value)}</b>` : ""}</div>`
      + (h.sub || cmp ? `<p class="vps">${h.sub ? `<span>${esc(h.sub)}</span>` : ""}${cmp}</p>` : "");
  }
  card += (noSun ? `<p class="vnote">${esc(noSun)}</p>` : "") + live + view;
  if (wide) {
    // The week stands in the plan's card; its editor is drawn once, in the window while that is open.
    card += `<div class="vweek"><h4>${esc(t("cv.deps"))}</h4>${departures(P, ev, sc, m, true, { edit: P._cvs !== "dep" })}</div>`;
  } else if (more) card += `<div class="vfold"><button type="button" class="vrow" data-x="vmore" aria-expanded="${!!P._moreOpen}" aria-controls="vdet"><span class="l">${esc(t("cv.details"))}</span>${uiIcon("chev", 18)}</button><div id="vdet"${P._moreOpen ? "" : " hidden"}>${P._moreOpen ? more : ""}</div></div>`;
  if (card) html += `<section class="vc vplan${wide ? " col" : ""}">${card}</section>`;
  html += moreRows(P, ev, sc, wide);
  return `<div class="vgrid${wide ? " wide" : ""}">${html}</div>`;
}

// One setting in its sheet: the goal, the departures, what smart puts first, the speed or the amount.
// Every change counts at once; the button only closes.
export function renderCarSheet(P, ev, sc, k) {
  const m = model(P, ev, sc), set = sc.settings || {}, dis = m.admin ? "" : " disabled", { nx, plan } = m;
  let title = "", body = "";
  if (k === "goal") {
    const ctl = barCtl(P, ev);
    if (!ctl || !carBar(P, ev, m)) return "";
    const b = m.bar, g = Math.round(ctl.draft ?? nx?.want ?? m.goal ?? ctl.min), rate = m.p.rate_kw || ev.max_kw, km = kmTxt(m, g);
    const min = P._svVal("min", set.min_soc ?? 0) || 0;
    const need = b.need < 0.05 ? t("cv.gone") : t("cv.missingKwh", { kwh: P._kwh(b.need, 1), d: rate ? P._dur(b.need / rate * 60) : "" });
    title = t("sched.goal");
    body = `<p class="cvbig"><b>${esc(pct(g))}</b>${km ? `<span>${esc(km)}</span>` : ""}</p>`
      + `<input type="range" id="cvg" min="${ctl.min}" max="${ctl.max}" step="${ctl.step}" value="${g}" aria-label="${esc(t("sched.goal"))}" aria-valuetext="${esc([pct(g), km].filter(Boolean).join(", "))}">`
      + `<div class="cvchips">${[60, 80, 100].map((v) => `<button type="button" data-x="cvg-${v}" aria-pressed="${g === v}">${esc(pct(v))}</button>`).join("")}</div>`
      + `<p class="vnote">${esc([need, nx ? t("cv.forDep", { when: P._schedWhen(nx.at) }) : ""].filter(Boolean).join(" "))}</p>${b.warn}`
      + `<div class="cvstp"><span><b>${esc(t("cv.min"))}</b><small>${esc(t("cv.minSub"))}</small></span><span class="xstep"><button type="button" data-x="sv" data-k="min" data-d="-1" aria-label="${esc(t("x.r.less", { n: t("cv.min") }))}"${dis}>−</button>`
      + `<output aria-live="polite">${esc(min ? pct(min) : t("sched.none"))}</output><button type="button" data-x="sv" data-k="min" data-d="1" aria-label="${esc(t("x.r.more", { n: t("cv.min") }))}"${dis}>+</button></span></div>`;
  } else if (k === "dep") {
    title = t("x.dep.title");
    body = departures(P, ev, sc, m, true, { list: true });
  } else if (k === "pref") {
    const cap = set.price_cap != null ? ctShort(set.price_cap, m.lc) : "";
    title = t("x.opt.prefer");
    body = (!nx ? `<p class="vnote">${esc(t("cv.prefNone", { cap }))}</p>` : m.prefers.length < 2 ? `<p class="vnote">${esc(t("cv.prefFixed"))}</p>` : "") + choiceOpts(P, m, "smart", true, "pref");
  } else if (k === "speed" || k === "amount") {
    title = t(`x.opt.${k}`);
    body = choiceOpts(P, m, "now", true, k);
  }
  return `<div class="shd"><h3 id="cvst">${esc(title)}</h3><button type="button" class="cvx" data-x="cvs-close" aria-label="${esc(t("close"))}">${uiIcon("close", 20)}</button></div>`
    + `<div class="sbd">${body}</div><div class="sft"><button type="button" class="btn primary" data-x="cvs-close">${esc(t("cv.ok"))}</button></div>`;
}

export const CARV2_STYLE = `
#car.v.card{--vidle:color-mix(in srgb,var(--ink) 11%,var(--surface));padding:0;border:0;background:none;box-shadow:none;border-radius:0}
#car.v.vset.card{padding:16px 20px 20px;border:1px solid var(--rule);background:var(--surface);border-radius:var(--r)}
#car.v .carcols{margin:0}#car.v .carset{margin:0;padding:0;border:0}
#au{scroll-margin-top:calc(var(--hec-head) + 16px)}.dw #au{scroll-margin-top:12px}
#evlog.vhide,#evlog.vnarrow .vlog{display:none}
.vgrid{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}.vgrid.wide{grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:16px}
.vc{min-width:0;padding:16px;border:1px solid var(--rule);border-radius:var(--r);background:var(--surface)}.vc.col{padding:20px}
/* Only the week in the plan's card: no taller than that. */
.vgrid.wide>.vplan:not(:has(.vch)){align-self:start}
/* Switches in one colour on all pages; the green stays with the charge itself. */
#car.v [aria-checked=true]>.xtgk,#car.v .tgl input:checked,.cvs [aria-checked=true]>.xtgk,.cvs .tgl input:checked{background:var(--accent)}
.vhd{display:flex;align-items:center;gap:12px}.vhd .cico{flex:none;width:40px;height:40px;border-radius:12px}.vhd .cico svg{width:23px;height:23px}
.vhd .n{flex:1;min-width:0}.vhd h3{margin:0;font-size:16px;line-height:1.25;font-weight:600;overflow-wrap:anywhere}
.vhd p{display:flex;align-items:center;gap:6px;margin:0;font-size:13px;color:var(--mute)}.vhd p i{flex:none;width:8px;height:8px;border-radius:50%;background:var(--rule-strong)}.vhd p i.sun{background:var(--pv)}.vhd p i.grid{background:var(--grid)}.vhd p i.in{background:var(--ev)}
.vib{flex:none;display:grid;place-items:center;width:44px;height:44px;margin:-2px -8px -2px 0;padding:0;border:0;border-radius:12px;background:none;color:var(--mute);cursor:pointer}.vib:hover{background:var(--surface-alt);color:var(--ink)}
.vhd.set{justify-content:space-between;padding-bottom:10px;border-bottom:1px solid var(--rule)}.vsubh{margin:-6px 0 2px}
.vback{display:inline-flex;align-items:center;gap:6px;min-height:44px;margin-left:-8px;padding:0 10px 0 6px;border:0;border-radius:12px;background:none;color:var(--accent);font:600 14px var(--sans);cursor:pointer}.vback:hover{background:var(--surface-alt)}.vback svg{transform:rotate(90deg)}
@media (pointer:coarse){.vlogc summary{min-height:44px;box-sizing:border-box;align-items:center}.vlogc label{min-height:44px;align-items:center}}
.vlogc h3{margin:0 0 8px;font-size:16px;font-weight:600}
.vlv{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin-top:14px}.vlv p{margin:0}
.vlv .now{min-width:0}.vlv .now b{display:block;font-size:30px;line-height:1;font-weight:600;letter-spacing:-.03em}.vc.col .vlv .now b{font-size:38px}.vlv .now small{margin-left:3px;font-size:16px;font-weight:500;letter-spacing:0;color:var(--mute)}.vlv .now>span:not(.sr){display:block;margin-top:4px;font-size:13px;color:var(--mute)}
.vgoal{display:flex;align-items:center;gap:4px;min-height:48px;padding:4px 4px 4px 12px;border:0;border-radius:12px;background:none;color:var(--ink);font-family:var(--sans);text-align:right}
button.vgoal{margin:0 -8px -4px 0;cursor:pointer}button.vgoal:hover{background:var(--surface-alt)}.vlv p.vgoal{padding-right:0}
.vgoal>span{display:grid;justify-items:end}.vgoal em{font-style:normal;font-size:12px;line-height:1.35;color:var(--mute)}.vgoal b{font-size:17px;line-height:1.15;font-weight:600;color:var(--ev-ink)}.vgoal.warn b{color:var(--warnc)}.vgoal.draft b{text-decoration:underline dotted 2px;text-underline-offset:4px}
:is(.vgoal,.vcell,.vlr)>svg:last-child{flex:none;color:var(--mute);transform:rotate(-90deg)}
#car.v .xbar{padding:0}#car.v .cbar{height:14px;margin:18px 0 16px}#car.v .cbar.marks{margin-bottom:32px}#car.v .cbar.two{margin-bottom:50px}#car.v .xbar:has(.lb.plus) .cbar{margin-top:32px}
#car.v .cbar .bg{border-radius:7px;background:color-mix(in srgb,var(--ink) 9%,var(--surface));box-shadow:none}#car.v .cbar .fl{background:var(--ev)}
#car.v .cbar .edge,#car.v .cbar .hd::after{display:none}
/* The knob stays on the track at both ends. */
#car.v .cbar .hd{width:26px;height:26px;margin:-13px 0 0 calc(var(--g) * -.26px);border:3px solid var(--ev);background:var(--surface);box-shadow:0 1px 4px color-mix(in srgb,var(--ink) 30%,transparent)}
#car.v .cbar .hd.ro{width:18px;height:18px;margin:-9px 0 0 calc(var(--g) * -.18px)}#car.v .cbar .hd.warn,#car.v .xbar.late .cbar .hd{border-color:var(--warnc)}#car.v .cbar .gh.draft{background:var(--ev)}
#car.v .cbar .gh::before{content:"";position:absolute;inset:-12px;border-radius:50%}
#car.v .cbar .bub{bottom:calc(100% + 10px)}@media (max-width:720px){#car.v .cbar .bub{bottom:calc(100% + 22px)}}
#car.v .cbar .tick.min{top:0;bottom:0;width:2px;border:0;background:var(--surface);opacity:.9}#car.v .cbar .tick.min.warn{background:var(--warnc)}
#car.v .cbar .lb{font-size:12px}#car.v .cbar .lb.tk{top:calc(100% + 8px)}#car.v .cbar .lb.l2{top:calc(100% + 26px)}#car.v .xhero{margin:14px 0 10px}#car.v .xhero .xwhen{display:none}#car.v .xbhint{margin:0 0 4px}
.vans{display:flex;align-items:flex-start;gap:9px;margin-top:10px;font-size:15px;line-height:1.3}.vc.col .vans{font-size:16px}.vans>svg{flex:none;color:var(--mute)}.vans.ok>svg{color:var(--ok)}.vans.warn>svg{color:var(--warnc)}
.vans p{margin:0;min-width:0;text-wrap:pretty}.vans p>b{font-weight:600}.vsub{display:block;font-size:13px;color:var(--mute)}.vsub b{font-weight:600}.vsub b.good{color:var(--ok)}.vsub b.warn{color:var(--warnc)}
.vacts{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0 29px}.vacts .btn{min-height:44px;font-size:13px}
.vseg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:2px;margin-top:16px;padding:4px;border-radius:13px;background:var(--surface-alt)}
/* The middle word is the longest. */
.vseg:has(>:nth-child(3):last-child){grid-auto-flow:row;grid-template-columns:minmax(0,1fr) minmax(0,1.45fr) minmax(0,1fr)}
.vseg button{display:flex;align-items:center;justify-content:center;gap:6px;min-width:0;min-height:44px;padding:0 4px;border:0;border-radius:10px;background:none;color:var(--mute);font:500 14px var(--sans);cursor:pointer}
.vseg button:hover:not(:disabled){color:var(--ink)}.vseg button:disabled{cursor:default}.vseg svg{flex:none}
.vseg [aria-checked=true]{background:var(--surface);color:var(--ink);font-weight:600;box-shadow:0 1px 3px color-mix(in srgb,var(--ink) 16%,transparent)}.vseg [aria-checked=true] svg{color:var(--ev)}
:host([dark]) .vseg [aria-checked=true]{background:color-mix(in srgb,var(--ink) 14%,var(--surface))}
.vcells{margin-top:8px}
.vcell{display:flex;align-items:center;gap:8px;width:100%;min-height:52px;padding:8px 0;border:0;background:none;color:var(--ink);font-family:var(--sans);text-align:left;cursor:pointer}.vcell+.vcell{border-top:1px solid var(--rule)}
.vcell em{flex:none;font-style:normal;font-size:14px;color:var(--mute)}.vcell>span{flex:1;min-width:0;display:grid;text-align:right}.vcell b{font-size:15px;line-height:1.25;font-weight:600;overflow-wrap:anywhere}.vcell small{font-size:13px;line-height:1.3;color:var(--mute);text-wrap:balance}
.vcell:hover:not(:disabled) b{color:var(--accent)}.vcell:disabled{cursor:default}.vcell:disabled>svg{visibility:hidden}
#car.v .xauto.hand{margin:10px 0 0;padding:10px 12px;border:0;border-radius:12px;background:var(--warn-soft);font-size:13px;line-height:1.35}#car.v .xauto.hand .btn{min-height:44px;margin-top:8px;font-size:13px}
.vph{display:flex;align-items:baseline;justify-content:space-between;gap:0 14px}.vph h4{margin:0;font-size:16px;line-height:1.3;font-weight:600}.vph>b{font-size:17px;font-weight:600;white-space:nowrap}.vph h4 span{white-space:nowrap}.vph .info{margin-block:-8px;vertical-align:middle}.vc.col .vph h4{font-size:17px}.vc.col .vph>b{font-size:18px}
.vps{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 14px;margin:1px 0 0;font-size:13px;color:var(--mute)}.vps b{font-weight:600}.vps b.good{color:var(--ok)}.vps b.warn{color:var(--warnc)}
.vamt{display:flex;align-items:flex-end;justify-content:space-between;gap:14px}.vamt h4{margin:0;font-size:16px;line-height:1.3;font-weight:600}.vc.col .vamt h4{font-size:17px}.vamt p{margin:2px 0 0;font-size:13px;color:var(--mute)}
.vamt>div:last-child{flex:none;text-align:right}.vamt b{display:block;font-size:24px;line-height:1;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.vamt small{font-size:15px;font-weight:500;letter-spacing:0;color:var(--mute)}
.vamb .xlsrc{margin-top:12px}.vamb .xlleg{justify-content:space-between;margin-top:8px;font-size:13px}
#car.v .xlv{margin:10px 0 0}#car.v .xlbig b{font-size:17px}#car.v .xlbig span{font-size:13px}
.vchw{position:relative;margin-top:14px}.vchw.lab{margin-top:26px}
.vch{display:flex;align-items:flex-end;gap:2px;height:86px;border-bottom:1px solid var(--rule-strong)}.vch.fine{gap:1px}.vc.col .vch{height:200px}
.vch i{flex:1;min-width:0;border-radius:3px 3px 0 0;background:var(--vidle)}.vch.fine i{border-radius:1px 1px 0 0}
.vcl{position:absolute;inset:0;pointer-events:none}.vcl span{position:absolute;transform:translateX(-50%);margin-bottom:5px;font-size:12px;line-height:1;white-space:nowrap;color:var(--mute)}.vcl .w{color:var(--ink);font-weight:600}.vcl .s{transform:none}.vcl .e{transform:translateX(-100%)}
.vax{position:relative;height:18px;margin-top:5px;font-size:12px;color:var(--mute)}.vax span{position:absolute;transform:translateX(-50%);white-space:nowrap}.vax .s{transform:none}.vax .e{transform:translateX(-100%)}.vax .d{color:var(--ink);font-weight:600}
.vleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:12px;color:var(--mute)}.vleg i{display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:3px}
.vrow{display:flex;align-items:center;gap:12px;width:100%;min-height:48px;padding:6px 0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:400 14px/1.35 var(--sans);text-align:left;cursor:pointer}
.vrow .l{flex:1;color:var(--mute)}.vrow:hover .l{color:var(--ink)}.vrow svg{flex:none;color:var(--mute);transition:transform .15s}.vrow[aria-expanded=true] svg{transform:rotate(180deg)}
.vfold{margin:14px 0 -10px}.vfold:first-child{margin-top:-10px}.vfold:first-child>.vrow{border-top:0}.vfold:has(>div:not([hidden])){margin-bottom:0}
.cvdet{margin-top:20px;padding-top:16px;border-top:1px solid var(--rule)}
.vdl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 16px;margin:0;font-size:13px}.cvdet .vdl{font-size:14px}.vdl dt{color:var(--mute)}.vdl dd{margin:0;text-align:right;text-wrap:balance}
.vnote{margin:10px 0 0;font-size:13px;line-height:1.4;color:var(--mute)}
.vlnk{min-height:44px;padding:0;border:0;background:none;color:var(--accent);font:600 13px var(--sans);cursor:pointer}.vlnk:hover{text-decoration:underline}
.vweek{margin-top:24px;padding-top:14px;border-top:1px solid var(--rule)}.vplan>.vweek:first-child{margin-top:0;padding-top:0;border-top:0}.vweek>h4{margin:0;font-size:14px;font-weight:600}.vweek .xdeps{margin:0;padding:10px 0 0;border:0}
:is(.vweek,.cvs) .xdeps .qh{justify-content:flex-start;margin:6px 0 0}:is(.vweek,.cvs) .xdeps .qh h4{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
:is(.vweek,.cvs) .xdsw{justify-content:space-between;width:100%;min-height:48px;margin:0;padding:0;font-size:14px;color:var(--ink)}:is(.vweek,.cvs) .xdsw:hover:not(:disabled){background:none}:is(.vweek,.cvs) .rest{margin:8px 0 0;font-size:13px}
.vlrs{padding:0 16px}.vlrs.all{grid-column:1/-1}.vlr{display:flex;align-items:center;gap:12px;width:100%;min-height:60px;padding:8px 0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font-family:var(--sans);text-align:left;cursor:pointer}.vlr:first-child{border-top:0}
.vlr>svg{flex:none;color:var(--mute)}.vlr>span{flex:1;min-width:0;display:grid}.vlr b{font-size:14px;font-weight:600}.vlr small{overflow:hidden;font-size:12px;color:var(--mute);text-overflow:ellipsis;white-space:nowrap}
#car.v .xbfine{flex-wrap:wrap;margin-inline:0}@media (pointer:coarse){#car.v .xbfine :is(.xstep button,.seg button){min-width:44px;height:44px}}#car.v .xohint button{min-height:44px;border-radius:12px}#car.v .xbf{flex-wrap:wrap;max-width:100%}
/* A setting of the car: a sheet from below on a phone, a small window on a wide screen. */
dialog.cvs{box-sizing:border-box;width:min(440px,calc(100vw - 32px));max-width:none;max-height:min(720px,calc(100dvh - 48px));padding:0;overflow:hidden;border:1px solid var(--rule);border-radius:20px;background:var(--surface);color:var(--ink);font-size:14px;box-shadow:0 30px 80px -30px rgba(0,0,0,.5)}
dialog.cvs[open]{display:flex;flex-direction:column}dialog.cvs::backdrop{background:#03141770}
.cvs .shd{display:flex;align-items:center;justify-content:space-between;min-height:48px;padding:6px 8px 0 16px}.cvs .shd h3{margin:0;font-size:16px;font-weight:600}
.cvx{display:grid;place-items:center;width:44px;height:44px;padding:0;border:0;border-radius:12px;background:none;color:var(--mute);cursor:pointer}.cvx:hover{background:var(--surface-alt);color:var(--ink)}
.cvs .sbd{flex:1;min-height:0;overflow:auto;padding:0 16px 14px;overscroll-behavior:contain}.cvs .sbd>.vnote{margin:4px 0 12px}
.cvs .sft{padding:10px 16px calc(12px + env(safe-area-inset-bottom))}.cvs .sft .btn{width:100%;min-height:44px}
.cvbig{display:flex;align-items:baseline;justify-content:center;gap:10px;margin:4px 0 0}.cvbig b{font-size:32px;line-height:1.1;font-weight:600;letter-spacing:-.02em}.cvbig span{color:var(--mute)}
#cvg{display:block;width:100%;height:44px;margin:4px 0 0;accent-color:var(--ev);touch-action:none}
.cvchips{display:flex;gap:8px;margin:4px 0 12px}.cvchips button{flex:1;min-height:44px;border:1px solid var(--rule-strong);border-radius:12px;background:var(--surface);color:var(--ink);font:600 14px var(--sans);cursor:pointer}.cvchips [aria-pressed=true]{border-color:var(--ev);background:color-mix(in srgb,var(--ev) 14%,var(--surface))}
.cvstp{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:60px;border-top:1px solid var(--rule)}.cvstp>span:first-child{display:grid;min-width:0}.cvstp b{font-weight:600}.cvstp small{font-size:12px;color:var(--mute)}
#car.v .cvs .xstep{flex:none}#car.v .cvs .xstep button{width:44px;height:44px}
#car.v .cvs .xopts{margin:0;padding:0;border:0;background:none}#car.v .cvs .xopg{border-radius:0;background:none}#car.v .cvs .xopg+.xopg{margin-top:0;padding-top:4px;border-top:1px solid var(--rule)}#car.v .cvs .xopts{gap:4px}#car.v .cvs :is(.xli,.xtg){min-height:56px}#car.v .cvs .xpl{display:none}#car.v .cvs .xfine{flex-wrap:nowrap}
.xdlist{display:grid}.xdl{display:flex;align-items:center;gap:10px;width:100%;min-height:48px;padding:0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:400 14px var(--sans);text-align:left;cursor:pointer}.xdl:first-child{border-top:0}
.xdl>b{flex:none;width:76px;font-weight:600}.xdl>span{flex:1;display:flex;align-items:center;gap:10px;font-variant-numeric:tabular-nums}.xdl small{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--mute)}.xdl em{font-style:normal;color:var(--mute)}.xdl.none>span{color:var(--mute)}.xdl.next>b{color:var(--accent)}.xdl.past{opacity:.6}
.xdl>svg{flex:none;color:var(--mute);transition:transform .15s}.xdl[aria-expanded=true]>svg{transform:rotate(180deg)}.xdl:disabled{cursor:default}
.cvs .xdeps{margin:0;padding:0;border:0}.cvs .xed{margin:0 0 10px}.cvs .xed::before{display:none}.cvs .xed .xrow{flex-wrap:wrap;width:100%}.cvs .xed :is(.xpick,input,.seg button,.lnk){min-height:44px}
:is(.vrow,.vseg button,.vib,.vback,.vlnk,.vgoal,.vcell,.vlr,.cvx,.cvchips button,.xdl):focus-visible{outline:2px solid var(--accent);outline-offset:2px}:is(.xdl,.vlr):focus-visible{outline-offset:-2px}
.vlog{margin-top:18px;border-top:1px solid var(--rule)}.vlog>summary{display:flex;align-items:center;gap:12px;min-height:52px;font-size:16px;font-weight:600;cursor:pointer;list-style:none}.vlog>summary::-webkit-details-marker{display:none}
.vlog>summary svg{margin-left:auto;color:var(--mute);transition:transform .15s}.vlog[open]>summary svg{transform:rotate(180deg)}.vlog>summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:600px){dialog.cvs{width:100%;max-height:86dvh;margin:auto 0 0;border-width:1px 0 0;border-radius:20px 20px 0 0;animation:cvsin .24s cubic-bezier(.2,.8,.2,1)}@keyframes cvsin{from{transform:translateY(40%);opacity:0}}}
@media (max-width:360px){.vseg button{gap:4px;font-size:13px}.vseg svg{width:16px;height:16px}}
@media (prefers-reduced-motion:reduce){.vrow svg,.xdl>svg,.vlog>summary svg{transition:none}dialog.cvs{animation:none}}
`;
