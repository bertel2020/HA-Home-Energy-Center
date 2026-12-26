// The "Auto" page in the V2 design: two cards. The first answers whether the car is ready in time and
// holds what the user wants (goal, departure); the second how it charges and what comes of it, with the
// hours up to the departure. What is worked out for them (model, plan, notes) comes from carplan.js.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, info }, { t, clock, when: whenText }, { icon: tileIcon },
  { model, statusParts, choiceOpts, chargerNote, autoNote, departures, carBar, blindBar, liveNow, planRows, freeRows, planHover, planAria, noSunText, ctShort, ct, pct, share, MODE_ICON }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("carplan.js")]);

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

// The state beside the car's name: plugged in, charging and with what, or until when it waits.
function stateLine(P, ev, sc, m) {
  const p = m.p, w0 = m.wins[0], now = sc.now;
  if (p.state === "charging") return `${now?.mode === "pv" ? t("bar.pill.sun") : up(t("car.state.charging"))} · ${P._fmt(ev.w)}`;
  if (!["plugged", "unplugged"].includes(p.state)) return "";
  const st = up(t(`car.state.${p.state}`));
  const waits = p.state === "plugged" && sc.auto && !sc.paused && !ev.charger?.foreign && now?.why === "plan" && now.mode === "off" && w0?.start > 0;
  return waits ? t("cv.waits", { st, at: soon(w0.from) ? m.hm(w0.from) : m.tm(w0.from) }) : st;
}

// The answer on top: whether the car is ready in time, how far it gets, or what it waits for; with
// one line below. b: what the charge bar worked out (null without a charge level).
function answer(P, ev, sc, m, b) {
  const { nx, plan, p } = m;
  const at = nx ? dayTime(P, m, nx.at) : "";
  const range = m.soc != null && m.kmPer != null ? t("cv.range", { km: kmTxt(m, m.soc) }) : "";
  const depLine = nx ? t("bar.dep", { when: P._schedWhen(nx.at) }) : t("bar.noDep");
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
  const rate = b.charging ? ev.w / 1000 : p.rate_kw || ev.max_kw;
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
    return m.chosen === "smart" ? { head: t("cv.ready", { at, p: goal != null ? pct(goal) : "" }), rest: t("cv.doneAt", { at: atTime(P, m, finish) }), sub }
      : { head: t("cv.ready", { at: dayTime(P, m, finish), p: goal != null ? pct(goal) : "" }), rest: depLine, sub };
  }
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

// What the chosen way is set to, as a row that opens its options right below; smart says what became of it.
function choiceRow(P, ev, sc, m) {
  const k = m.chosen;
  if (k !== "smart" && k !== "now") return "";
  const set = sc.settings || {}, { plan, nx } = m;
  let label, value, note = "";
  if (k === "smart") {
    label = t("x.opt.prefer");
    value = [t(`x.pref.${m.prefer}`), m.choice === "single" ? t("x.opt.once") : ""].filter(Boolean).join(" · ");
    if (sc.now?.why === "short") note = t("cv.p.short");
    // Once without a departure charges right away, sun or not: not "solar surplus only".
    else if (!nx && m.choice === "single") note = t(ev?.mode_options?.includes("minpv") ? "x.free.singleSlow" : "x.free.singleNow");
    else if (!nx) note = set.price_cap != null ? t("cv.p.cap", { ct: ctShort(set.price_cap, m.lc) }) : t("x.free.smartSun");
    else if (m.prefer !== "sun") note = t(`x.pref.d.${m.prefer}`);
    else if (plan) note = plan.pv_kwh > 0.05 ? (plan.grid_kwh > 0.05 ? t("cv.p.mix", { p: share(plan.pv_share) }) : t("cv.p.allSun")) : t(m.fixed ? "cv.p.noSunFixed" : "cv.p.noSun");
  } else {
    label = t("x.opt.speed");
    value = t(`x.spd.${m.speed || "fast"}`);
    note = set.by_amount ? P._kwh(P._svVal("kwh", set.amount_kwh ?? 10), 0) : t("x.amt.goal");
  }
  const open = !!P._xPop, opts = choiceOpts(P, m, k, true);
  if (!opts) return "";
  return `<button type="button" class="vrow xdd" data-sched="pop" aria-expanded="${open}" aria-controls="vopts"${m.admin ? "" : " disabled"}><span class="l">${esc(label)}</span><span class="v">${esc(value)}${note ? `<small>${esc(note)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`
    + `<div class="xpop" id="vopts" role="group" aria-label="${esc(t(`x.st.${k}`))}"${open ? "" : " hidden"}>${open ? opts : ""}</div>`;
}

// Off, smart, now.
function modes(m) {
  const opts = (m.canOff ? ["off"] : []).concat(m.opts), dis = m.admin && m.canOff ? "" : " disabled";
  return `<div class="vseg" role="radiogroup" aria-label="${esc(t("x.how"))}">${opts.map((k) => `<button type="button" role="radio" data-sched="st-${k}" aria-checked="${k === m.chosen}"${dis}>${uiIcon(MODE_ICON[k], 18)}<span>${esc(t(`x.st.${k}`))}</span></button>`).join("")}</div>`;
}

// The hours ahead as columns: the price of each hour, or the spare sun where the price is always the
// same. The hours the car charges in carry the colour of their source.
function hours(P, m, { rows, o }) {
  const n = rows.length, dt = o.dt || 1;
  const byPrice = !o.flat && !o.free && rows.some((x) => x.price != null);
  const kw = (x) => ((x.pv || 0) + (x.grid || 0)) / dt;
  const val = (x) => (byPrice ? x.price ?? 0 : Math.max((x.sun || 0) / 1000, kw(x)));
  const lo = Math.min(0, ...rows.map(val)), hi = Math.max(...rows.map(val), byPrice ? 0.01 : 0.1);
  let sun = false, grid = false, rest = false;
  const cols = rows.map((x) => {
    const c = kw(x) * dt, f = c > 0.005 ? (x.pv || 0) / c : null;
    let bg = "";
    if (f == null) rest = rest || val(x) > 0.02;
    else {
      sun = sun || f > 0.02; grid = grid || f < 0.98;
      bg = f > 0.98 ? "background:var(--pv);" : f < 0.02 ? "background:var(--grid);" : `background:linear-gradient(0deg,var(--pv) ${share(f)},var(--grid) 0);`.replace(" %", "%");
    }
    return `<i style="${bg}height:${Math.max(3, (val(x) - lo) / (hi - lo) * 100).toFixed(1)}%"></i>`;
  }).join("");
  // The time ahead in equal parts, named at their borders; the last one is the departure. "10:00 PM" needs more room.
  const start = new Date(rows[0].t).getTime(), step = dt * 3600e3;
  const parts = m.hm(rows[0].t).length > 5 ? 3 : 4;
  const marks = Array.from({ length: parts + 1 }, (_, i) => Math.round(n * i / parts)).filter((x, i, a) => a.indexOf(x) === i);
  const last = o.dep || new Date(start + n * step).toISOString();
  const ax = marks.map((i) => `<span class="${i === 0 ? "s" : i === n ? "e" : ""}" style="left:${(i / n * 100).toFixed(2)}%">${esc(i === 0 ? t("sched.now") : i === n ? m.hm(last) : m.hm(rows[i].t))}</span>`).join("");
  const key = (c, text) => `<span><i style="background:${c}"></i>${esc(text)}</span>`;
  const leg = (sun ? key("var(--pv)", t("cv.k.sun")) : "") + (grid ? key("var(--grid)", t("cv.k.grid")) : "") + (rest ? key("var(--vidle)", t(byPrice ? "cv.k.price" : "cv.k.spare")) : "");
  return `<div class="vch${n > 32 ? " fine" : ""}" data-hv="xsched" role="img" aria-label="${esc(planAria(P, rows, o))}">${cols}</div><div class="vax" aria-hidden="true">${ax}</div><p class="vleg" aria-hidden="true">${leg}</p>`;
}

// When it charges, as a heading with one line below.
function planHead(P, ev, sc, m, b) {
  const { plan, wins } = m, now = sc.now?.why;
  if (m.chosen === "off") return { head: t("cv.off"), sub: t("cv.offSub") };
  if (b && b.shown != null && b.need < 0.05) return { head: t("bar.done"), sub: sc.auto && !sc.paused && ev.connected !== false && now === "done" ? t("x.stat.doneSun") : "" };
  const amt = ev.amount, left = amt ? Math.max(0, amt.kwh - amt.done) : 0;
  if (amt) {
    const end = (ev.w || 0) > 100 ? new Date(Date.now() + left / (ev.w / 1000) * 3.6e6).toISOString() : null;
    return { head: end ? t("cv.charges", { span: t("cv.nowTo", { to: m.hm(end) }) }) : t("x.stat.now"), sub: t("x.amt.of", { done: P._kwh(amt.done, 1), kwh: P._kwh(amt.kwh, 0) }) };
  }
  const st = ["min", "short", "cheap", "single"].includes(now) ? statusParts(P, m, true) : null;
  // Below the minimum, or under the price limit, it charges at once, whatever the plan has for later.
  if (st && now !== "short" && !(wins[0]?.start === 0)) return { head: t("x.stat.chargeNow").replace(/\.$/, ""), sub: st.head };
  if (plan && wins.length) {
    const w0 = wins[0], charging = (ev.w || 0) > 100, one = wins.length === 1, end = plan.last_end || w0.to;
    // Within a day the hour is enough; further ahead the weekday stands with it.
    const from = soon(w0.from) ? m.hm(w0.from) : m.tm(w0.from);
    const span = w0.start === 0 ? t("cv.nowTo", { to: m.hm(w0.to) }) : t("cv.span", { from, to: m.hm(w0.to) });
    const planned = ev.connected === false || (w0.start === 0 && !charging) || !sc.auto || sc.paused || ev.charger?.foreign;
    const head = one ? t(planned ? "cv.planned" : "cv.charges", { span }) : t("cv.parts", { n: wins.length, end: m.tm(end) });
    const src = t(`x.src.${plan.pv_kwh > 0.05 ? (plan.grid_kwh > 0.05 ? "mix" : "pv") : "grid"}`);
    const how = m.chosen === "now" ? (m.speed === "fast" ? t("cv.full") : "") : m.fixed || !plan.feasible || plan.grid_kwh <= 0.05 ? "" : t(m.prefer === "green" ? "cv.green" : "cv.cheapest");
    const cau = sc.cautious ? t("x.why.cautious", { p: share(sc.cautious.share) }) : "";
    return { head, sub: st ? st.head : [up([how, src].filter(Boolean).join(", ")), cau].filter(Boolean).join(". ") };
  }
  if (st) return { head: st.head, sub: st.sub };
  if (m.chosen === "now") return { head: t("x.stat.now"), sub: "" };
  return { head: "", sub: "" };
}

// Two figures under the hours: the cost, and what the chosen way is worth against the other.
function figures(P, m) {
  const { plan, p } = m, out = [];
  const fig = (v, l, good) => `<div><b${good ? ' class="good"' : ""}>${esc(v)}</b><span>${esc(l)}</span></div>`;
  if (plan && plan.pv_kwh + plan.grid_kwh > 0.05) {
    const kwh = plan.pv_kwh + plan.grid_kwh;
    out.push(fig(P._money(plan.cost_eur || 0), ct((plan.cost_eur || 0) / kwh, m.lc)));
    const other = m.alts?.[m.chosen === "now" ? m.prefer : "now"], diff = other ? other.cost_eur - plan.cost_eur : 0;
    const reach = plan.feasible ? null : m.reach(plan);
    if (reach != null && m.kmPer != null) out.push(fig(kmTxt(m, reach), t("cv.f.range")));
    else if (m.chosen === "smart" && diff >= 0.01) out.push(fig(P._money(diff), t("cv.f.less"), true));
    else if (m.chosen === "now" && diff <= -0.01 && other.feasible) out.push(fig(P._money(-diff), t("cv.f.more")));
    else if (plan.pv_kwh > 0.05) out.push(fig(share(plan.pv_share), t("cv.f.sun"), true));
  } else if (!m.nx && m.chosen === "smart" && p.pv_hours && !p.done) {
    out.push(fig(P._kwh(p.pv_kwh, 1), t("cv.f.sun"), true));
    const km = m.kmPer && m.cap ? Math.min(p.pv_kwh, p.need_kwh || p.pv_kwh) * m.eta / m.cap * 100 : null;
    if (km) out.push(fig(`+${kmTxt(m, km)}`, t("cv.f.km")));
  }
  return out.length ? `<div class="vfig">${out.join("")}</div>` : "";
}

export function renderCarV2(P, ev, sc) {
  const m = model(P, ev, sc), { nx, plan, p } = m, set = sc.settings || {};
  const wide = (P.shadowRoot?.getElementById("carx")?.clientWidth || 0) >= 820;
  const other = !!set.other_car, est = !!ev.soc_info?.estimated;
  const name = other ? t("x.other.name") : ev.name;
  const ico = `<span class="cico" style="--c:var(--ev)">${tileIcon("car")}</span>`;
  // The settings are a page of their own, opened from the car's head and closed the same way.
  if (P._xTab === "set") {
    return `<div class="vhd set"><button type="button" class="vback" data-x="vset-0">${uiIcon("chev", 18)}<span>${esc(name)}</span></button><h3>${esc(t("x.tab.set"))}</h3></div>`;
  }
  const full = carBar(P, ev, m), blind = full ? "" : blindBar(P, ev, m), b = full ? m.bar : null;
  const a = answer(P, ev, sc, m, b);
  const swap = (cls) => `<button type="button" class="${cls}" data-sched="other-${other ? 0 : 1}">${esc(other ? t("x.other.back", { name: ev.name }) : t("x.other.ask"))}</button>`;
  const canSwap = m.admin && (other || (["plugged", "charging"].includes(p.state) && !!ev.soc_info));

  // 1. The car, the answer, its charge with the goal, and when it leaves.
  const line = [a.rest ? esc(a.rest) : "", a.sub ? `<b class="${a.warn ? "warn" : "good"}">${esc(a.sub)}</b>` : ""];
  const subLine = (a.warn ? line.reverse() : line).filter(Boolean).join(", ");
  let html = `<section class="vc${wide ? " col" : ""}"><div class="vhd">${ico}<div class="n"><h3>${esc(name)}</h3><p>${esc(stateLine(P, ev, sc, m))}</p></div>`
    + `<button type="button" class="vib" data-x="vset-1" aria-label="${esc(t("cv.set"))}" title="${esc(t("cv.set"))}">${uiIcon("sliders", 22)}</button></div>`
    + `<p class="vans" role="status">${esc(a.head)}</p>${subLine ? `<p class="vsub${a.rest || a.warn || a.good ? "" : " plain"}">${subLine}</p>` : ""}`;
  if (other && m.admin) html += swap("vlnk");
  if (b) {
    const goal = b.shown != null && Math.abs(b.shown - m.soc) >= 1;
    html += `<div class="vlv"><span><span class="sr">${esc(t("now"))} </span><b>${est ? "≈ " : ""}${esc(pct(m.soc))}</b>${p.km_now != null ? `<small>${esc(`${p.km_now.toLocaleString(m.lc)} km`)}</small>` : ""}</span>`
      + (goal ? `<span class="g${b.over || a.warn ? " warn" : ""}${b.draft ? " draft" : ""}"><small>${esc(t("sched.goal"))}</small><b>${esc(pct(b.shown))}</b>${m.kmPer != null ? `<small>${esc(kmTxt(m, b.shown))}</small>` : ""}</span>` : "")
      + `</div><div class="xbar">${b.line}${b.hint}${b.warn}</div>`;
  } else if (blind) html += blind;
  else if (!p.known) {
    html += `<p class="xnote">${esc(t("car.missing"))}</p>${m.admin ? `<div class="acts"><button type="button" class="btn" data-act="goto" data-tab="einstellungen">${uiIcon("gear", 18)}${esc(t("car.add"))}</button></div>` : ""}`;
  }
  if (ev.other_hint && m.admin) html += `<div class="xohint" role="status"><span>${esc(ev.other_hint === "plug" ? t("x.other.hintPlug", { name: ev.name }) : t("x.other.hint", { name: ev.name, kwh: P._kwh(ev.plug_kwh || 0, 1) }))}</span><button type="button" data-sched="other-1">${esc(t("x.other.yes"))}</button></div>`;
  const depV = nx ? P._schedWhen(nx.at) : t(m.free ? "cv.depNone" : "sched.freeShort"), open = wide || !!P._depOpen;
  html += `<div class="vfold"><${wide ? "div" : `button type="button" data-x="vdep" aria-expanded="${open}" aria-controls="vweek"`} class="vrow"><span class="l">${esc(t("x.dep.title"))}</span><span class="v">${esc(depV)}</span>${wide ? "" : uiIcon("chev", 18)}</${wide ? "div" : "button"}>`
    + `<div id="vweek"${open ? "" : " hidden"}>${open ? departures(P, ev, sc, m, true) : ""}</div></div></section>`;

  // 2. How it charges, and what comes of it.
  const h = planHead(P, ev, sc, m, b);
  // By hand, or driven by someone else: the plan is not what happens, unless it is only there to be read.
  const idle = (sc.auto || sc.can_auto) && (!sc.auto || sc.paused || ev.charger?.foreign), planned = !idle && !ev.amount;
  let data = null;
  if (!planned) data = null;
  else if (p.known && plan && m.wins.length) data = planRows(m);
  else if (p.known && !nx && m.chosen === "smart" && m.choice !== "single" && !p.done) data = freeRows(P, m, ev);
  let view = "";
  if (data) {
    planHover(P, m, data.rows, data.o);
    if (data.rows.some((x) => (x.pv || 0) + (x.grid || 0) > 0.005 || (x.sun || 0) > 50)) view = hours(P, m, data);
  }
  const noSun = !nx && data && !p.pv_hours ? noSunText(P, m, ev, data) : "";
  const live = liveNow(P, ev, sc, m, true, true);
  const price = P._data?.price, avg = plan && plan.grid_kwh > 0.05 ? plan.slots.reduce((s, x) => s + (x.grid_kwh || 0) * x.price, 0) / plan.grid_kwh : null;
  const det = [];
  const cur = p.state === "charging" ? ev.sessions?.current : null;
  if (cur?.kwh > 0.05) det.push([t("bar.s.since", { at: m.hm(cur.start) }), P._kwh(cur.kwh, 1)]);
  if (b && b.shown != null && b.need >= 0.05 && m.chosen !== "off" && !ev.amount) {
    det.push([t("cv.d.need"), [P._kwh(b.need, 1), kmTxt(m, b.top - m.soc)].filter(Boolean).join(" · ")]);
    const rate = p.rate_kw || ev.max_kw;
    if (rate) det.push([t("cv.d.dur"), `≈ ${P._dur(b.need / rate * 60)}`]);
  }
  if (planned && !m.fixed && avg != null && price != null) det.push([t("cv.d.price"), t("cv.d.priceV", { avg: ctShort(avg, m.lc), now: ctShort(price, m.lc) })]);
  const cold = nx?.cold;
  if (cold && cold.pct >= 3) {
    const n = (v, d = 0) => v.toLocaleString(m.lc, { maximumFractionDigits: d }).replace("-", "−");
    det.push([t("cv.d.cold", { temp: n(cold.temp) }), `${n(cold.cons, 1)} kWh/100 km (+${n(cold.pct)} %)`]);
  }
  const si = ev.soc_info;
  const more = rowsOf(det) + (est ? `<p class="vnote">${esc(t("car.socFrom", { p: pct(si.measured), at: m.tm(si.at), name: si.name }))}</p>` : "")
    + (m.fixed && plan?.pv_kwh > 0.05 ? `<p class="vnote">${esc(t("x.feedNote"))}</p>` : "")
    + (canSwap && !other ? swap("vlnk") : "");
  html += `<section class="vc${wide ? " col" : ""}"><h3 class="sr">${esc(t("cv.how"))}</h3>${modes(m)}${choiceRow(P, ev, sc, m)}${chargerNote(P, m)}${autoNote(P, m)}`
    + (h.head && !idle ? `<div class="vwhen"><h4>${esc(h.head)} ${info(esc(t("sched.about")), t("fc.car"))}</h4>${h.sub ? `<p>${esc(h.sub)}</p>` : ""}</div>` : "")
    + (noSun ? `<p class="vnote">${esc(noSun)}</p>` : "") + live + view + (planned ? figures(P, m) : "")
    + (more ? `<div class="vfold"><button type="button" class="vrow" data-x="vmore" aria-expanded="${!!P._moreOpen}" aria-controls="vdet"><span class="l">${esc(t("cv.details"))}</span><span class="v"></span>${uiIcon("chev", 18)}</button><div id="vdet"${P._moreOpen ? "" : " hidden"}>${P._moreOpen ? more : ""}</div></div>` : "") + "</section>";
  return `<div class="vgrid${wide ? " wide" : ""}">${html}</div>`;
}

export const CARV2_STYLE = `
#car.v.card{--vidle:color-mix(in srgb,var(--ink) 17%,var(--surface));padding:0;border:0;background:none;box-shadow:none;border-radius:0}
#car.v.vset.card{padding:16px 20px 20px;border:1px solid var(--rule);background:var(--surface);border-radius:var(--r)}
#car.v .carcols{margin:0}#car.v .carset{margin:0;padding:0;border:0}
.vgrid{display:grid;gap:12px}.vgrid.wide{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.vc{min-width:0;padding:16px;border:1px solid var(--rule);border-radius:var(--r);background:var(--surface)}
.vc.col{display:flex;flex-direction:column;padding:20px}.vc.col>.vfold{margin-top:auto}
.vhd{display:flex;align-items:center;gap:12px}.vhd .cico{flex:none;width:40px;height:40px;border-radius:12px}.vhd .cico svg{width:23px;height:23px}
.vhd .n{flex:1;min-width:0}.vhd h3{margin:0;font-size:17px;line-height:1.25;font-weight:600;overflow-wrap:anywhere}.vhd p{margin:0;font-size:14px;color:var(--mute)}
.vib{flex:none;display:grid;place-items:center;width:44px;height:44px;margin:-4px -8px -4px 0;padding:0;border:0;border-radius:12px;background:none;color:var(--mute);cursor:pointer}.vib:hover{background:var(--surface-alt);color:var(--ink)}
.vhd.set{justify-content:space-between;padding-bottom:10px;border-bottom:1px solid var(--rule)}
.vback{display:inline-flex;align-items:center;gap:6px;min-height:44px;margin-left:-8px;padding:0 10px 0 6px;border:0;border-radius:12px;background:none;color:var(--accent);font:600 15px var(--sans);cursor:pointer}.vback:hover{background:var(--surface-alt)}.vback svg{transform:rotate(90deg)}
.vans{margin:14px 0 2px;font-size:23px;line-height:1.22;font-weight:600;letter-spacing:-.015em;text-wrap:balance}.vc.col .vans{font-size:26px}
.vsub{margin:0;font-size:15px;color:var(--mute)}.vsub b{font-weight:600}.vsub b.good{color:var(--ok)}.vsub b.warn{color:var(--warnc)}.vsub.plain b{font-weight:400;color:inherit}
.vlv{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:2px 12px;margin:18px 0 0}.vlv b{font-size:19px;font-weight:600}.vlv small{margin-left:5px;font-size:14px;color:var(--mute)}
.vlv .g small:first-child{margin:0 5px 0 0}.vlv .g b{color:color-mix(in srgb,var(--ev) 72%,var(--ink))}.vlv .g.warn b{color:var(--warnc)}.vlv .g.draft b{text-decoration:underline dotted 2px;text-underline-offset:5px}
#car.v .xbar{padding:0}#car.v .cbar{margin:9px 0 12px}#car.v .cbar.marks{margin-bottom:32px}#car.v .cbar.two{margin-bottom:50px}#car.v .xbar:has(.lb.plus) .cbar{margin-top:28px}
#car.v .cbar .lb{font-size:13px}#car.v .xhero{margin:16px 0 10px}#car.v .xhero .xwhen{display:none}
.vrow{display:flex;align-items:center;gap:12px;width:100%;min-height:52px;padding:6px 0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:400 15px/1.35 var(--sans);text-align:left}
button.vrow{cursor:pointer}button.vrow:disabled{cursor:default}button.vrow:hover:not(:disabled) :is(.l,svg){color:var(--ink)}
.vrow .l{flex:none;color:var(--mute)}.vrow .v{flex:1;min-width:0;text-align:right;font-weight:600}.vrow small{display:block;font-size:13px;font-weight:400;color:var(--mute)}
.vrow svg{flex:none;color:var(--mute);transition:transform .15s}.vrow[aria-expanded=true] svg{transform:rotate(180deg)}
.vfold{margin:0 0 -10px}:is(.vnote,.xlv,.vwhen,.xauto,.xohint,.xnote,.acts,.xbar:not(:has(>.cbar:last-child)))+.vfold{margin-top:14px}.xpop+.vfold>.vrow{border-top:0}.xpop+.vfold{margin-top:0!important}.vfold:has(>div:not([hidden]):last-child){margin-bottom:0}
#car.v .vrow.xdd{display:flex;min-height:52px;margin-top:4px;padding:6px 0;border:0;border-bottom:1px solid var(--rule);border-radius:0;background:none;font:400 15px/1.35 var(--sans);white-space:normal}
#car.v .xpop{position:static;width:auto;max-width:none;padding:8px 0;border:0;border-bottom:1px solid var(--rule);border-radius:0;box-shadow:none;background:none}#car.v .xpop[hidden]{display:none}
#car.v .xbfine{flex-wrap:wrap}#car.v .xbf{flex-wrap:wrap;max-width:100%}
#car.v .xli,#car.v .xtg{min-height:44px}
.vseg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:2px;padding:4px;border-radius:13px;background:var(--surface-alt)}
.vseg button{display:flex;align-items:center;justify-content:center;gap:6px;min-width:0;min-height:44px;padding:0 4px;border:0;border-radius:10px;background:none;color:var(--mute);font:500 15px var(--sans);cursor:pointer}
.vseg button:has(+button+button)~button{min-width:0}.vseg button:hover:not(:disabled){color:var(--ink)}.vseg button:disabled{cursor:default}
.vseg [aria-checked=true]{background:var(--surface);color:var(--ink);font-weight:600;box-shadow:0 1px 3px color-mix(in srgb,var(--ink) 16%,transparent)}.vseg [aria-checked=true] svg{color:var(--ev)}
:host([dark]) .vseg [aria-checked=true]{background:color-mix(in srgb,var(--ink) 14%,var(--surface))}
.vwhen{margin-top:14px}.vwhen h4{margin:0;font-size:17px;line-height:1.35;font-weight:600}.vwhen .info{margin-block:-8px;vertical-align:middle}.vwhen p{margin:1px 0 0;font-size:14px;color:var(--mute)}
#car.v .xlv{margin:12px 0 0}#car.v .xlbig b{font-size:19px}#car.v .xlbig span{font-size:14px}
.vch{display:flex;align-items:flex-end;gap:2px;height:72px;margin-top:14px;border-bottom:1px solid var(--rule-strong)}.vch.fine{gap:1px}.vc.col .vch{height:96px}
.vch i{flex:1;min-width:0;border-radius:3px 3px 0 0;background:var(--vidle)}.vch.fine i{border-radius:1px 1px 0 0}
.vax{position:relative;height:18px;margin-top:5px;font-size:13px;color:var(--mute)}.vax span{position:absolute;transform:translateX(-50%);white-space:nowrap}.vax .s{transform:none}.vax .e{transform:translateX(-100%)}
.vleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin:7px 0 0;font-size:13px;color:var(--mute)}.vleg i{display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:3px}
.vfig{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:14px 0}.vfig b{display:block;font-size:21px;line-height:1.25;font-weight:600}.vfig b.good{color:var(--ok)}.vfig span{font-size:14px;color:var(--mute)}
.vdl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 16px;margin:0;padding:0 0 8px;font-size:14px}.vdl dt{color:var(--mute)}.vdl dd{margin:0;text-align:right;text-wrap:balance}
.vnote{margin:8px 0;font-size:13px;color:var(--mute)}
.vlnk{min-height:44px;padding:0;border:0;background:none;color:var(--accent);font:600 14px var(--sans);cursor:pointer}.vlnk:hover{text-decoration:underline}
#vweek .xdeps{margin:0;padding:8px 0 0;border:0}#vweek .xdeps .qh{justify-content:flex-start;margin:6px 0 0}#vweek .xdeps .qh h4{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
#vweek .xdsw{justify-content:space-between;width:100%;min-height:44px;margin:0;padding:0;font-size:15px}#vweek .xdsw:hover:not(:disabled){background:none}#vweek .rest{margin:8px 0 0}
.vlog{margin-top:18px;border-top:1px solid var(--rule)}.vlog>summary{display:flex;align-items:center;gap:12px;min-height:52px;font-size:17px;font-weight:600;cursor:pointer;list-style:none}.vlog>summary::-webkit-details-marker{display:none}
.vlog>summary svg{margin-left:auto;color:var(--mute);transition:transform .15s}.vlog[open]>summary svg{transform:rotate(180deg)}
:is(.vrow,.vseg button,.vib,.vback,.vlnk,.vlog>summary):focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:380px){.vseg button{gap:4px;font-size:14px}.vseg svg{width:16px;height:16px}}
@media (prefers-reduced-motion:reduce){.vrow svg,.vlog>summary svg{transition:none}}
`;
