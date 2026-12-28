// The car's charging plan on the "Auto" page: the charge with its goal, when the car leaves and
// how to charge on top, the plan and the settings in tabs below.
// Works on fixed and dynamic prices: with the same price in every hour the timeline shows the
// sun instead of prices.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, info }, { t, clock, clockText, when: whenText }, { icon: tileIcon }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js")]);

const TIMES = ["06:00", "06:30", "07:00", "07:30", "08:00", "12:00", "17:00", "18:00"];

// The same price in every hour of the plan: then only the sun makes a difference.
const isFixed = (slots) => slots.length > 0 && Math.max(...slots.map((s) => s.price)) - Math.min(...slots.map((s) => s.price)) < 0.002;

// Neighbouring hours with charging, as windows.
function windows(slots) {
  const out = [];
  slots.forEach((x, i) => {
    if (x.kwh <= 0.05) return;
    const w = out[out.length - 1];
    if (w && w.end === i) { w.end = i + 1; w.items.push(x); } else out.push({ start: i, end: i + 1, items: [x] });
  });
  for (const w of out) {
    w.kwh = w.items.reduce((a, x) => a + x.kwh, 0);
    w.pv = w.items.reduce((a, x) => a + x.pv_kwh, 0);
    w.grid = w.kwh - w.pv;
    w.src = w.pv > 0.05 && w.grid > 0.05 ? "mix" : w.pv > 0.05 ? "pv" : "grid";
    w.from = w.items[0].t;
    w.to = w.items[w.items.length - 1].end || new Date(new Date(w.items[w.items.length - 1].t).getTime() + 3600000).toISOString();
    const g = w.items.filter((x) => x.grid_kwh > 0);
    w.price = g.length ? g.reduce((a, x) => a + x.price * x.grid_kwh, 0) / g.reduce((a, x) => a + x.grid_kwh, 0) : null;
  }
  return out;
}

// When the waiting car charges, for its tile on "Jetzt", in the card's words: the one window it
// names ("Mo 01:00–05:00"), else where the first one starts.
export function waitText(P, sc) {
  const plan = sc?.state === "ok" ? sc.plan : null, wins = plan?.slots ? windows(plan.slots) : [];
  const lc = P._lang, timeZone = P._haTz(), today = P._haNow().date;
  const hm = (iso) => clock(iso, timeZone);
  const tm = (iso) => (P._haDate(iso) === today ? hm(iso) : `${new Date(iso).toLocaleDateString(lc, { weekday: "short", timeZone })} ${hm(iso)}`);
  const first = wins[0]?.from || plan?.first;
  if (!first) return "";
  return plan.feasible && wins.length === 1 && wins[0].src !== "mix"
    ? t("ev.waitsSpan", { from: tm(wins[0].from), to: hm(wins[0].to) }) : t("ev.waitsFrom", { at: tm(first) });
}

// Everything both views need, worked out once per render.
export function model(P, ev, sc) {
  const lc = P._lang, timeZone = P._haTz();
  const hm = (iso) => clock(iso, timeZone);
  const today = P._haNow().date;
  // A time, with the weekday when it is not today.
  const tm = (iso) => (P._haDate(iso) === today ? hm(iso) : `${new Date(iso).toLocaleDateString(lc, { weekday: "short", timeZone })} ${hm(iso)}`);
  const p = ev.plan || {}, nx = sc.next, plan = sc.state === "ok" ? sc.plan : null;
  // Without a dynamic tariff (one that lists the coming hours) there is no "cheapest" to choose.
  const fixed = sc.dynamic === false || (plan ? isFixed(plan.slots) : false);
  const set = sc.settings || {};
  // Three ways to charge: off, smart (always, or this once and then off) and now.
  const choice = set.choice || (set.hold ? "off" : set.strategy === "now" ? "now" : "smart");
  const opts = ["smart", "now"];
  // What smart puts first. Without a departure, or at a flat price, "cheapest" is the same as
  // solar first; "green" needs a sensor for how clean grid power is, and a departure.
  const prefers = (fixed || !nx ? ["sun"] : ["cheap", "sun"]).concat(nx && sc.alts?.green ? ["green"] : []);
  const prefer = prefers.includes(set.prefer) ? set.prefer : "sun";
  const own = !!ev.own_control;
  const speed = sc.slow_kw != null && set.speed === "slow" ? "slow" : own && set.speed === "fixed" ? "fixed" : "fast";
  // The tiles are the automation. With the automation off (the wallbox by hand) no tile is chosen.
  const canOff = !!sc.can_auto || !!sc.auto;
  // Paused, because the wallbox was switched elsewhere, no tile is chosen either.
  const chosen = !sc.auto || sc.paused ? null : choice === "single" ? "smart" : choice;
  const cap = ev.capacity_kwh, soc = p.soc;
  const goal = nx?.soc ?? p.target;
  // Share of the wallbox's energy that ends up in the battery (learned, or 90 %).
  const eta = ev.eff?.eta ?? 0.9;
  const reach = (a) => (soc == null || !cap || !plan ? null : Math.min(100, Math.round(soc + (plan.need_kwh - a.short_kwh) * eta / cap * 100)));
  const kmPer = p.km_now != null && soc ? p.km_now / soc : null;
  // "Off" charges nothing: the plan the server keeps for the other ways is not shown as the car's.
  const shown = chosen === "off" ? null : plan;
  return { lc, hm, tm, p, nx, plan: shown, fixed, free: !!sc.settings?.free, opts, chosen, choice, prefer, prefers, speed, own, slowKw: sc.slow_kw, back: set.back, canOff, auto: !!sc.auto, cap, soc, goal, reach, eta, kmPer, alts: sc.alts, admin: !!P._hass?.user?.is_admin, wins: shown ? windows(shown.slots) : [] };
}

export const pct = (v) => `${Math.round(v)} %`;
const CHIP = "\u0001", GOAL = "\u0002";

// The sentence on top: what happens until the next departure. Departure and goal are chips
// that open the editor.
function headline(P, m) {
  const { nx, plan, fixed, goal } = m;
  // "Off" charges nothing: no line on how it would charge or on a plan still to come.
  const off = m.chosen === "off";
  if (!nx) return { text: t(m.free ? "x.head.free" : "x.head.none"), sub: off ? "" : t(`sched.noNextHow.${m.chosen === "now" ? "now" : m.choice === "single" ? "single" : (P._data?.ev?.schedule?.settings?.price_cap ?? null) != null ? "sun" : "sunOnly"}`) };
  const args = { when: CHIP, goal: GOAL };
  if (!plan) {
    const st = P._data.ev.schedule.state;
    return { text: t(st === "done" ? "x.head.done" : "x.head.wait", args), sub: st === "done" || off ? "" : t({ unknown: "sched.unknown", no_forecast: "sched.nofc" }[st] || "sched.nofc") };
  }
  let text;
  if (!plan.feasible) text = t("x.head.short", { ...args, reach: pct(m.reach(plan)) });
  else if (fixed && plan.pv_share >= 0.05) text = t(plan.grid_kwh <= 0.05 ? "x.head.allSun" : "x.head.sun", { ...args, p: share(plan.pv_share) });
  else text = t(plan.cost_eur <= 0.005 ? "x.head.allSun" : "x.head.cost", { ...args, cost: P._money(plan.cost_eur) });
  const parts = [];
  if (m.wins.length) parts.push(t("x.sub.plan", { wins: m.wins.slice(0, 2).map((w) => t("x.win", { from: w.start === 0 ? t("sched.now") : m.tm(w.from), to: m.hm(w.to), src: t(`x.src.${w.src}`) })).join(t("x.and")) + (m.wins.length > 2 ? " …" : "") }));
  if (plan.feasible && plan.last_end) {
    const lead = Math.round((Date.parse(nx.at) - Date.parse(plan.last_end)) / 60000);
    parts.push(lead >= 30 ? t("x.sub.lead", { at: m.tm(plan.last_end), lead: P._dur(lead) }) : t("x.sub.ready", { at: m.tm(plan.last_end) }));
  }
  const now = m.alts?.now;
  if (now && m.chosen !== "now" && now.cost_eur - plan.cost_eur >= 0.01) parts.push(t("x.sub.now", { x: P._money(now.cost_eur) }));
  if (P._data.ev.connected === false) parts.unshift(t("sched.unplugged"));
  return { text, sub: parts.join(" ") };
}

export const share = (s) => `${Math.round(s * 100)} %`;

// Sentence with the two chips in place of their markers.
function sentence(P, m, text, chips) {
  const nx = m.nx;
  const chip = (label, open) => chips
    ? `<button type="button" class="xchip" data-x="edit" aria-expanded="${open}">${esc(label)}${uiIcon("chev", 16)}</button>`
    : `<em>${esc(label)}</em>`;
  const open = false;
  return esc(text)
    .replace(CHIP, nx ? chip(P._schedWhen(nx.at), open) : "")
    .replace(GOAL, nx ? chip(m.goal != null ? pct(m.goal) : "–", open) : "");
}

// The width of a label in its own font (11 px, weight 600 unless said), measured, not guessed.
function textW(P, text, weight = 600) {
  const c = P._lblCtx || (P._lblCtx = document.createElement("canvas").getContext("2d"));
  if (!c) return text.length * 6.6;
  const host = P.shadowRoot?.getElementById("carx");
  const family = (host && getComputedStyle(host).getPropertyValue("--sans").trim()) || (host && getComputedStyle(host).fontFamily) || "sans-serif";
  c.font = `${weight} 11px ${family}`;
  return Math.ceil(c.measureText(text).width);
}

// Hours up to the departure: price (dynamic) or sun (fixed) behind, the charging in front,
// the car's charge level as a line.
// The charging windows of the rows, each named with its time and amount. A label that would run
// into the one before it says less, or nothing (the hover still tells).
// lr, rr: room the labels at the ends ("now", the departure) take, in px.
function winLabels(P, m, rows, dt, src = false, lr = 0, rr = 0) {
  const n = rows.length, kwh = (x) => (x.pv || 0) + (x.grid || 0);
  // The line's own width, as the panel measured it after the last render (it draws again when that
  // was off); before the first one, the card's width less its padding.
  const width = Math.max(200, P._lblW || (P.shadowRoot?.getElementById("carx")?.clientWidth || P.clientWidth) - 64);
  let out = "", edge = lr;
  for (let i = 0; i < n;) {
    if (kwh(rows[i]) <= 0.005) { i++; continue; }
    let j = i, sum = 0, grid = 0;
    while (j < n && kwh(rows[j]) > 0.005) { sum += kwh(rows[j]); grid += rows[j].grid || 0; j++; }
    const end = new Date(new Date(rows[j - 1].t).getTime() + dt * 3600e3).toISOString();
    const amount = P._kwh(sum, sum < 10 ? 1 : 0), span = `${i === 0 ? t("sched.now") : m.tm(rows[i].t)}–${m.hm(end)} · ${amount}`;
    const from = src ? ` ${t(`x.src.${grid < 0.005 ? "pv" : grid > sum - 0.005 ? "grid" : "mix"}`)}` : "";
    for (const text of [...(from ? [span + from] : []), span, amount]) {
      // Placed by the same share of the free room as its window has of the line: never outside.
      // One that would run into the departure moves left, to end just before it.
      const w = textW(P, text), at = (i + j) / 2 / n, left = Math.min(at * (width - w), width - rr - w);
      if (left < edge) continue;
      const pos = left < at * (width - w) ? `right:${rr}px` : `left:${(at * 100).toFixed(2)}%;transform:translateX(-${(at * 100).toFixed(2)}%)`;
      out += `<span class="${grid > sum / 2 ? "grid" : "pv"}" style="${pos}">${esc(text)}</span>`;
      edge = left + w + 8;
      break;
    }
    i = j;
  }
  return out;
}

// The hours ahead as one narrow strip: only when the car charges, and from what.
function planStrip(P, m, rows, o = {}) {
  const n = rows.length;
  const pos = (i) => `${(i / n * 100).toFixed(2)}%`;
  let seg = "";
  for (let i = 0; i < n;) {
    const src = (x) => ((x.grid || 0) > 0.005 ? "grid" : (x.pv || 0) > 0.005 ? "pv" : "");
    const k = src(rows[i]);
    if (!k) { i++; continue; }
    let j = i; while (j < n && src(rows[j]) === k) j++;
    seg += `<i class="${k}" style="left:${pos(i)};width:${pos(j - i)}"></i>`;
    i = j;
  }
  const depT = o.dep ? t("x.dep", { at: m.hm(o.dep) }) : "", nowT = (rows[0].pv || 0) + (rows[0].grid || 0) > 0.005 ? "" : t("sched.now");
  const dep = depT ? `<b>${esc(depT)}</b>` : "";
  // Nothing to charge and no departure: an empty bar over a lone "now" says nothing, the chart stays one tap away.
  if (!seg && !o.dep) return `<div class="xstrip idle none"></div>`;
  return `<div class="xstrip${seg ? "" : " idle"}"><div class="xsbar${o.dep ? " dep" : ""}" data-hv="xsched" role="img" aria-label="${esc(planAria(P, rows, o))}">${seg}</div>`
    + `<div class="xsax">${nowT ? `<em>${esc(nowT)}</em>` : ""}${winLabels(P, m, rows, o.dt || 1, true, nowT ? textW(P, nowT, 400) + 8 : 0, depT ? textW(P, depT) + 8 : 0)}${dep}</div></div>`;
}

export function planAria(P, rows, o) {
  const sum = (k) => rows.reduce((a, x) => a + (x[k] || 0), 0);
  return `${t(o.dep ? "x.aria" : "x.aria.free")}. ${sum("pv") > 0 ? `${t("x.leg.pv")} ${P._kwh(sum("pv"), 1)}. ` : ""}${sum("grid") > 0 ? `${t("x.leg.grid")} ${P._kwh(sum("grid"), 1)}.` : ""}`;
}

// What the hover says about one hour, in the chart and in the strip.
export function planHover(P, m, rows, o) {
  P._hv.xsched = {
    n: rows.length,
    at: (i) => {
      const x = rows[i], r = [];
      if (x.price != null && !o.flat) r.push(["mute", t("x.tip.price"), ctShort(x.price, m.lc)]);
      if (x.sun > 0) r.push(["pv", t("x.tip.sun"), P._fmt(x.sun)]);
      if (x.pv > 0) r.push(["pv", t("x.tip.pv"), P._kwh(x.pv, 1)]);
      if (x.grid > 0) r.push(["grid", t("x.tip.grid"), P._kwh(x.grid, 1)]);
      return { html: P._tipHtml(i === 0 ? t("sched.now") : m.tm(x.t), r, x.pv > 0 || x.grid > 0 ? "" : t("hv.noCharge")) };
    },
  };
}

// The hours ahead as one chart: the price as a step line on top, the charging hours as columns
// by source (grid, sun) at the bottom, the forecast sun as a soft area behind them, and each
// charging window named above. rows: { t, price (€/kWh or null), sun (spare W), pv, grid (kWh) },
// each o.dt hours long (1, or 0.25 with quarter-hour prices).
function planChart(P, m, rows, o = {}) {
  const n = rows.length;
  if (!n) return "";
  const pos = (i) => `${(i / n * 100).toFixed(2)}%`;
  const dt = o.dt || 1;
  const top = Math.max(0.1, o.rate || 0, ...rows.map((x) => ((x.pv || 0) + (x.grid || 0)) / dt));
  // Nothing charges and there is no departure: the sun against its start threshold is the point, so the
  // area is scaled to that and not to the wallbox's most.
  const thr = o.thr || 0, maxSun = Math.max(0, ...rows.map((x) => x.sun || 0));
  const sunOnly = !!o.free && thr > 0 && !rows.some((x) => (x.pv || 0) + (x.grid || 0) > 0.005);
  const sMax = sunOnly ? Math.max(1, thr * 1.35, maxSun * 1.15) : Math.max(1, top * 1000, maxSun);
  const sunH = sunOnly ? (o.flat ? 78 : 40) : 62;  // with the price line above, the sun keeps to the lower part
  // Nights a little darker, so "tonight" and "tomorrow" read at a glance.
  const hour24 = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: P._haTz() });
  const hr = (x) => Number(hour24.format(new Date(x.t)));
  let night = "";
  for (let i = 0; i < n;) {
    const h = hr(rows[i]);
    if (!o.free && (h >= 21 || h < 6)) { let j = i; while (j < n && (hr(rows[j]) >= 21 || hr(rows[j]) < 6)) j++; night += `<i class="xnight" style="left:${pos(i)};width:${pos(j - i)}"></i>`; i = j; } else i++;
  }
  // The hours the car charges, as a band over the full height: when it charges reads at a glance.
  let band = "";
  for (let i = 0; i < n;) {
    if ((rows[i].pv || 0) + (rows[i].grid || 0) > 0.005) { let j = i; while (j < n && (rows[j].pv || 0) + (rows[j].grid || 0) > 0.005) j++; band += `<i class="xchgb" style="left:${pos(i)};width:${pos(j - i)}"></i>`; i = j; } else i++;
  }
  // Hours under the price limit: where the grid would charge.
  let cheap = "";
  if (o.free && o.cap != null) {
    for (let i = 0; i < n;) {
      const ok = (x) => x.price != null && x.price <= o.cap + 1e-6;
      if (ok(rows[i])) { let j = i; while (j < n && ok(rows[j])) j++; cheap += `<i class="xcheap" style="left:${pos(i)};width:${pos(j - i)}"></i>`; i = j; } else i++;
    }
  }
  // Sun forecast: an area under the columns.
  const sunPts = rows.map((x, i) => `${i + 0.5},${(100 - Math.min(1, (x.sun || 0) / sMax) * sunH).toFixed(1)}`);
  const sun = rows.some((x) => x.sun > 0) ? `<svg class="xsunf${sunOnly ? " strong" : ""}" viewBox="0 0 ${n} 100" preserveAspectRatio="none" aria-hidden="true"><path d="M0,100 L0.5,${sunPts[0].split(",")[1]} L${sunPts.join(" L")} L${n},100 Z"/></svg>` : "";
  const bars = rows.map((x, i) => {
    const c = (x.grid > 0 ? `<i style="height:${(x.grid / dt / top * 62).toFixed(1)}%;background:var(--grid)"></i>` : "")
      + (x.pv > 0 ? `<i style="height:${(x.pv / dt / top * 62).toFixed(1)}%;background:var(--pv)"></i>` : "");
    return `<div class="xb">${c ? `<span class="ch">${c}</span>` : ""}</div>`;
  }).join("");
  // The price as a step line in the upper part, with its cheapest and dearest hour.
  let price = "";
  const pr = rows.map((x) => x.price);
  const known = pr.filter((v) => v != null);
  if (!o.flat && known.length > 2 && Math.max(...known) - Math.min(...known) >= 0.005) {
    const lo = Math.min(...known, o.cap ?? Infinity), hi = Math.max(...known), span = hi - lo || 1;
    const y = (v) => (20 + (1 - (v - lo) / span) * 34).toFixed(1);
    let d = "", prev = null;
    pr.forEach((v, i) => { if (v == null) { prev = null; return; } d += prev == null ? `M${i},${y(v)} H${i + 1}` : ` V${y(v)} H${i + 1}`; prev = v; });
    const capLine = o.cap != null ? `<path class="cap" d="M0,${y(o.cap)} H${n}" vector-effect="non-scaling-stroke"/>` : "";
    price = `<svg class="xprice" viewBox="0 0 ${n} 100" preserveAspectRatio="none" aria-hidden="true">${capLine}<path d="${d}" vector-effect="non-scaling-stroke"/></svg>`;
    const iLo = pr.indexOf(Math.min(...known)), iHi = pr.indexOf(hi);
    const lab = (i, cls) => `<span class="xpv ${cls}${i < n * 0.08 ? " s" : i > n * 0.92 ? " e" : ""}" style="left:${pos(i + 0.5)};top:${y(pr[i])}%">${esc(ctShort(pr[i], m.lc))}</span>`;
    price += lab(iHi, "hi") + (iLo !== iHi ? lab(iLo, "lo") : "");
    if (o.cap != null) price += `<span class="xpv cap e" style="left:100%;top:${y(o.cap)}%">${esc(t("x.ch.cap", { ct: ctShort(o.cap, m.lc) }))}</span>`;
  }
  if (sunOnly) {
    const ty = (100 - Math.min(1, thr / sMax) * sunH).toFixed(1);
    price += `<div class="xthr" style="top:${ty}%"><em>${esc(P._fmt(thr, 1))}</em></div>`;
    if (maxSun >= 50) {
      const iPk = rows.findIndex((x) => x.sun === maxSun);
      price += `<span class="xpv pk${iPk < n * 0.12 ? " s" : iPk > n * 0.88 ? " e" : ""}" style="left:${pos(iPk + 0.5)};top:${(100 - Math.min(1, maxSun / sMax) * sunH).toFixed(1)}%">${esc(t("x.ch.peak", { kw: P._fmt(maxSun, 1), at: m.tm(rows[iPk].t) }))}</span>`;
    }
  }
  const step = Math.max(1, Math.ceil(n / (P.clientWidth < 600 ? 4 : 8)));
  const ax = rows.map((x, i) => (i % step === 0 ? `<span style="left:${pos(i)}">${esc(i === 0 ? t("sched.now") : m.hm(x.t))}</span>` : "")).join("");
  const dep = o.dep ? `<span class="xdep">${esc(t("x.dep", { at: m.hm(o.dep) }))}</span>` : "";
  return `<div class="xtl"><div class="xwl" aria-hidden="true">${winLabels(P, m, rows, dt)}</div><div class="xplot${o.dep ? " dep" : ""}" data-hv="xsched" role="img" aria-label="${esc(planAria(P, rows, o))}">${night}${cheap}${band}${sun}<div class="xbars">${bars}</div>${price}${dep}</div><div class="xax">${ax}</div></div>`;
}

// The plan until the departure: the hours and how to draw them.
export function planRows(m) {
  const { plan, fixed } = m, s = plan.slots;
  return { rows: s.map((x) => ({ t: x.t, price: x.price, sun: x.surplus || 0, pv: x.pv_kwh || 0, grid: x.grid_kwh || 0 })),
    o: { flat: fixed, dt: plan.quarters ? 0.25 : 1, rate: m.p.rate_kw, dep: m.nx?.at } };
}

// Without a departure: the coming day from the timeline's forecast, with the hours in which the
// sun alone is enough for the car, and the price limit for grid power.
export function freeRows(P, m, ev) {
  const h = P._hist;
  if (!h?.hours?.length || h.now_index == null) return null;
  // The price only matters with a price limit; the switch for the price curve counts here too.
  const capEur = P._data?.ev?.schedule?.settings?.price_cap;
  const pc = P._tlPrice !== false && capEur != null ? h.price_curve : null, minW = (ev.min_pv_kw || 0) * 1000, maxW = (ev.max_kw || 11) * 1000;
  const rows = h.hours.slice(h.now_index, h.now_index + 30).map((e, i) => {
    const sn = i === 0 ? P._data.snapshot : e.snapshot;
    const spare = e.surplus ?? (sn && sn.pv_total != null ? Math.max(0, (sn.pv_total || 0) - (sn.house || 0)) : 0);
    const pv = minW > 0 && spare >= minW && m.p.state !== "unplugged" ? Math.min(spare, maxW) / 1000 : 0;
    return { t: e.t, price: pc ? e[pc.key] ?? null : null, sun: spare, pv, grid: 0 };
  });
  if (rows.length < 6) return null;
  return { rows, o: { flat: !pc, free: true, thr: minW, rate: maxW / 1000, cap: pc ? capEur : null } };
}

// Without a departure and with no hour of sun enough for the car: why it waits, and when the grid would step in.
export function noSunText(P, m, ev, data) {
  const rows = data?.rows;
  if (!rows?.length) return "";
  const cap0 = P._data?.ev?.schedule?.settings?.price_cap, price0 = P._data?.price;
  if (cap0 != null && price0 != null && price0 <= cap0 + 1e-6) return "";  // under the limit it charges now; the status says why
  const best = rows.reduce((a, x) => ((x.sun || 0) > (a.sun || 0) ? x : a), rows[0]);
  const out = [t("x.free.noSun", { h: rows.length, need: P._fmt((ev.min_pv_kw || 0) * 1000, 1), kw: best.sun >= 50 ? P._fmt(best.sun, 1) : "", at: m.tm(best.t) })];
  const cap = P._data?.ev?.schedule?.settings?.price_cap, price = P._data?.price;
  if (cap != null && !(price != null && price <= cap + 1e-6)) {
    const i = rows.findIndex((x, k) => k > 0 && x.price != null && x.price <= cap + 1e-6);
    out.push(t("x.free.noSunCap", { ct: ctShort(cap, m.lc), at: i > 0 ? m.tm(rows[i].t) : "" }));
  }
  return out.join(" ");
}

// The ways to charge as large tiles, as on the evcc card: off first, then the strategies,
// each with what it would mean for the next departure.
export const MODE_ICON = { off: "power", smart: "spark", now: "bolt" };
// What a plan means, in short: cost, and when ready, or how far it gets; for "smart" the saving.
function planLine(P, m, a, k) {
  let sub = "", warn = false, good = false;
  if (!a.feasible) { sub = t("x.reach", { p: pct(m.reach(a)) }); warn = true; } else if (a.last_end) sub = t("x.readyAt", { at: m.tm(a.last_end) });
  if (k === "smart" && a.feasible) {
    if (m.prefer === "green" && a.co2_kg != null) sub = t("x.co2", { kg: a.co2_kg.toLocaleString(m.lc, { maximumFractionDigits: 1 }) });
    else if (!m.fixed && a.saving_eur >= 0.01) { sub = t("x.saves", { x: P._money(a.saving_eur) }); good = true; }
    else if (m.fixed && a.pv_kwh > 0.05) sub = t("x.sunShare", { p: share(a.pv_share) });
  }
  return { v: P._money(a.cost_eur), sub, warn, good };
}
const PREF_ICON = { cheap: "euro", sun: "sun", green: "leaf" };
// The plan behind a tile, for its cost: the chosen preference for smart, the chosen speed for now.
function tileAlt(P, m, k) {
  const alts = m.nx ? m.alts : null;
  const slowOk = alts?.slow?.feasible;  // too little time for the slow plan: it charges fast, as planned
  return k === "smart" ? alts?.[m.prefer] : k === "now" && !P._data?.ev?.amount ? alts?.[m.speed === "slow" && slowOk ? "slow" : "now"] : null;
}
function options(P, m) {
  const { chosen } = m;
  const opts = (m.canOff ? ["off"] : []).concat(m.opts);
  const dis = m.admin && m.canOff ? "" : " disabled";
  const tiles = `<div class="xmodes" role="radiogroup" aria-label="${esc(t("x.how"))}" style="--n:${opts.length}">` + opts.map((k) => {
    const on = k === chosen;
    const a = tileAlt(P, m, k);
    const set = P._data?.ev?.schedule?.settings || {};
    let v = "", sub = "", warn = false, good = false;
    if (k === "off") sub = t(["smart", "now", "single"].includes(set.on_plug) ? "x.off.holdPlug" : "x.off.hold");
    else if (a) ({ v, sub, warn, good } = planLine(P, m, a, k));
    else if (k === "smart") sub = t(m.choice === "single" ? (P._data?.ev?.mode_options?.includes("minpv") ? "x.free.singleSlow" : "x.free.singleNow") : set.price_cap != null ? "x.free.smart" : "x.free.smartSun");
    else sub = t(k === "now" && set.by_amount ? "x.free.nowAmt" : `x.free.${k}`);
    // What the way does; what happens right now stands under the charge bar, so the tiles keep their height.
    const line = `<span class="ln">${v ? `<span class="v">${esc(v)}</span>` : ""}${sub ? `<small class="${warn ? "warn" : good ? "good" : ""}">${esc(sub)}</small>` : ""}</span>`;
    return `<div class="xmode ${k}${on ? " on" : ""}"><button type="button" class="xmb" data-sched="st-${k}" role="radio" aria-checked="${on}"${dis}>`
      + `<span class="ic">${uiIcon(MODE_ICON[k], 22)}</span><span class="xnm"><b>${esc(t(`x.st.${k}`))}</b>${line}</span>`
      + `<span class="xrd" aria-hidden="true">${uiIcon("check", 13)}</span></button></div>`;
  }).join("") + "</div>";
  // Compact: the tiles as one switch, its options beside it, and what the chosen way does once.
  if (P._carCompact) {
    // Beside the switch, what the chosen way is set to; a tap opens its options as a list.
    let dd = "";
    if (chosen === "smart" || chosen === "now") {
      const key = chosen === "smart" ? m.prefer : m.speed || "fast";
      const ic = chosen === "smart" ? PREF_ICON[m.prefer] || "spark" : { slow: "leaf", fast: "bolt", fixed: "sliders" }[key] || "bolt";
      const pop = P._xPop ? `<div class="xpop" role="dialog" aria-label="${esc(t(`x.st.${chosen}`))}">${choiceOpts(P, m, chosen, true)}</div>` : "";
      dd = `<div class="xddw"><button type="button" class="xdd" data-sched="pop" aria-haspopup="dialog" aria-expanded="${!!P._xPop}"${m.admin ? "" : " disabled"}>`
        + `<span class="pi ${esc(key)}">${uiIcon(ic, 16)}</span><span>${esc(choiceSum(P, m, chosen))}</span><span class="cv">${uiIcon("chev", 14)}</span></button>${pop}</div>`;
    }
    // No line under the switch: the button beside it names what smart and now are set to, and the
    // plan box above says what "off" does.
    return `<div class="xcrow">${tiles}${dd}</div>` + chargerNote(P, m) + autoNote(P, m);
  }
  return tiles + choiceOpts(P, m, chosen) + chargerNote(P, m) + autoNote(P, m);
}

// At the foot of each tile its options, without a label: for smart what it puts first and whether
// always or this once; for now how fast. Each with a small icon, the label stays for screen readers.
// part: only that group ("speed" or "amount" of now), as in the sheets of the V2 page, its stepper always open.
export function choiceOpts(P, m, k, pop = false, part = "") {
  const alts = m.nx ? m.alts : null, dis = m.admin ? "" : " disabled";
  const sw = (label, items) => pop
    ? `<span class="xpl">${esc(label)}</span><div class="xlist" role="group" aria-label="${esc(label)}">` + items.map(([key, ic, txt, small, on, open, desc]) => `<button type="button" class="xli" data-sched="${key}" aria-pressed="${on}"${on && open != null ? ` aria-expanded="${open}"` : ""}${dis}>`
      + `<span class="xli-i" aria-hidden="true">${uiIcon(ic || "check", 16)}</span><span class="xli-t"><b>${esc(txt)}</b>${desc ? `<em>${esc(desc)}</em>` : ""}</span>${small ? `<small>${esc(small)}</small>` : ""}</button>`).join("") + "</div>"
    : `<div class="xsw${items.length > 2 ? " n3" : ""}" role="group" aria-label="${esc(label)}">`
    + items.map(([key, ic, txt, small, on, open]) => `<button type="button" data-sched="${key}" aria-pressed="${on}"${on && open != null ? ` aria-expanded="${open}"` : ""}${dis}><span>${ic ? uiIcon(ic, 14) : ""}${esc(txt)}</span>${small ? `<small>${esc(small)}${on && open != null ? `<i class="xmore${open ? " up" : ""}" aria-hidden="true">${uiIcon("chev", 11)}</i>` : ""}</small>` : ""}</button>`).join("") + "</div>";
  // Each switch keeps its stepper in the same box, so opening one never moves the other switch.
  const grp = (x, fine = "") => `<div class="xopg">${x}${fine}</div>`;
  let rows = "";
  if (k === "smart") {
    // "Sun first" without any sun in the plan charges just like "cheapest": it says so instead of the same price.
    const same = (p) => p === "sun" && m.prefers.includes("cheap") && alts?.sun && alts?.cheap && (alts.sun.pv_kwh || 0) <= 0.05 && Math.abs(alts.sun.cost_eur - alts.cheap.cost_eur) < 0.005;
    const cost = (p) => (alts?.[p] ? P._money(alts[p].cost_eur) : "");
    if (m.prefers.length > 1) rows += grp(sw(t("x.opt.prefer"), m.prefers.map((p) => [`pref-${p}`, PREF_ICON[p] || "spark", t(`x.pref.${p}`), pop ? cost(p) : same(p) ? t("x.pref.sameCheap") : cost(p), p === m.prefer, null, t(same(p) ? "x.pref.d.sunSame" : `x.pref.d.${p}`)])));
    // In the popup "this once" is a switch: on, it charges once to the goal and then stays off.
    const once = m.choice === "single";
    if (pop) rows += `<div class="xopg"><button type="button" class="xtg" role="switch" aria-checked="${once}" data-sched="once-${once ? 0 : 1}"${dis}><span class="xli-t"><b>${esc(t("x.opt.onceOnly"))}</b><em>${esc(t(m.nx || !part ? "x.opt.onceSub" : P._data?.ev?.mode_options?.includes("minpv") ? "cv.onceFree" : "cv.onceFull"))}</em></span><i class="xtgk" aria-hidden="true"></i></button></div>`;
    else rows += grp(sw(t("x.opt.when"), [["once-0", "", t("x.opt.always"), "", !once], ["once-1", "", t("x.opt.once"), "", once]]));
  } else if (k === "now") {
    const ev = P._data?.ev, set = ev?.schedule?.settings || {}, ch = ev?.charger;
    const kw = (v) => `${v.toLocaleString(m.lc, { maximumFractionDigits: 1 })} kW`;
    const step = (key, label, out, less, more) => `<span class="xstep"><button type="button" data-sched="${key}--1" aria-label="${esc(less)}"${dis}>−</button>`
      + `<output aria-live="polite" aria-label="${esc(label)}">${esc(out)}</output><button type="button" data-sched="${key}-1" aria-label="${esc(more)}"${dis}>+</button></span>`;
    // How fast: dynamic (smallest current, more with sun), fast, or a fixed current of the Home Energy Center's own drive.
    const [lo, hi] = ch?.range || [6, 16], ph = ch?.wired || 3;
    const amps = Math.max(lo, Math.min(hi, P._svVal("amps", set.amps ?? hi)));
    const ampKw = amps * 230 * ph / 1000;
    const spd = [];
    if (m.slowKw != null) spd.push(["spd-slow", "leaf", t("x.spd.slow"), m.own ? kw(m.slowKw) : t("x.spd.slowSub", { kw: kw(m.slowKw) }), m.speed === "slow"]);
    spd.push(["spd-fast", "bolt", t("x.spd.fast"), ev?.max_kw ? kw(ev.max_kw) : "", m.speed === "fast"]);
    // The current and the amount are set now and then: their steppers open on a tap of the chosen
    // option and close again by themselves, the value stays in the option.
    const fine = P._xFine;
    if (m.own) spd.push(["spd-fixed", "sliders", t("x.spd.fixed"), kw(ampKw), m.speed === "fixed", fine === "amp"]);
    // Fading in only right after opening, not on every new drawing.
    const fresh = Date.now() - (P._xFineAt || 0) < 300 ? " fresh" : "";
    const ampRow = m.speed === "fixed" && (part || fine === "amp" || spd.length < 2) ? `<div class="xfine${fresh}"><span>${esc(t("x.amp.lbl", { n: ph }))}</span>${step("amp", t("x.amp.aria"), `${amps} A`, t("x.amp.less"), t("x.amp.more"))}</div>` : "";
    if (part !== "amount" && (spd.length > 1 || ampRow)) rows += grp(spd.length > 1 ? sw(t("x.opt.speed"), spd) : "", ampRow);
    // How much: up to the goal, or an amount in kWh, after which "now" ends.
    const byAmt = !!set.by_amount, kwh = P._svVal("kwh", set.amount_kwh ?? 10);
    const goal = m.goal ?? ev?.target;
    const amount = sw(t("x.opt.amount"), [["amt-0", "target", t("x.amt.goal"), goal != null ? pct(goal) : "", !byAmt],
      ["amt-1", "battery", t("x.amt.kwh"), P._kwh(kwh, 0), byAmt, fine === "kwh"]]);
    let kwhRow = "";
    if (byAmt && (part || fine === "kwh")) {
      const cons = ev?.consumption, add = cons ? Math.round(kwh * m.eta / cons * 100) : null;
      const to = m.soc != null && m.cap ? Math.min(100, Math.round(m.soc + kwh * m.eta / m.cap * 100)) : null;
      const note = [add ? `≈ +${add.toLocaleString(m.lc)} km` : "", to != null ? t("x.amt.to", { p: pct(to) }) : ""].filter(Boolean).join(" · ");
      kwhRow = `<div class="xfine${fresh}"><span>${esc(note || t("x.amt.note"))}</span>${step("kwh", t("x.amt.aria"), P._kwh(kwh, 0), t("x.amt.less"), t("x.amt.more"))}</div>`;
    }
    if (part !== "speed") rows += grp(amount, kwhRow);
  }
  return rows ? `<div class="xopts ${k}">${rows}</div>` : "";
}

// What the chosen tile is set to, in a few words: for smart what it puts first and "once", for now how fast and how much.
function choiceSum(P, m, k) {
  const set = P._data?.ev?.schedule?.settings || {};
  if (k === "smart") {
    // What it puts first, even when that is the only way left (no departure, or a flat price: then the sun).
    return [t(`x.pref.${m.prefer}`), m.choice === "single" ? t("x.opt.once") : ""].filter(Boolean).join(" · ");
  }
  const speed = m.slowKw != null || m.own ? t(`x.spd.${m.speed || "fast"}`) : "";
  return [speed, set.by_amount ? P._kwh(P._svVal("kwh", set.amount_kwh ?? 10), 0) : t("x.amt.goal")].filter(Boolean).join(" · ");
}

// While the Home Energy Center is in charge: what it does now, until when, and why; with a tone for the dot:
// charging with sun, from the grid, waiting, or idle.
export function statusParts(P, m, brief = false) {
  const ev = P._data?.ev, sc = ev?.schedule, now = sc?.now;
  // Someone else drives the wallbox: what the plan would do is not what happens.
  if (!sc?.auto || sc.paused || !now || ev.charger?.foreign) return null;
  const price = P._data?.price;
  const { plan, nx } = m, w0 = m.wins[0], end = plan?.last_end ? m.tm(plan.last_end) : "";
  let k, sub = "", tone = "", arg = {};
  if (ev.connected === false) { k = "unplugged"; tone = "idle"; }
  else if (now.why === "hold") { k = "hold"; tone = "idle"; }
  else if (now.why === "min") { k = "min"; arg = { p: pct(sc.settings?.min_soc ?? 0) }; tone = "grid"; }
  else if (now.why === "short") {
    k = "short"; tone = "grid";
    if (plan && nx) sub = t("x.stat.reach", { at: m.tm(nx.at), p: pct(m.reach(plan) ?? m.goal) });
  }
  // With a departure the sentence on top already says that the goal is reached.
  else if (now.why === "done") k = brief && nx && sc.state === "done" ? "doneSun" : "done";
  else if (now.why === "single") {
    k = now.mode === "minpv" ? "single" : "singleFull"; tone = "grid";
    // Done when the missing energy is in, at the power it charges with now (else the wallbox's most).
    const need = m.p.need_kwh, kwNow = ev.w > 100 ? ev.w / 1000 : (sc.slow_kw ?? ev.max_kw);
    if (need > 0.05 && kwNow > 0) sub = t("x.stat.until", { end: m.tm(new Date(Date.now() + need / kwNow * 3600000).toISOString()) });
  }
  else if (now.mode === "minpv") k = "slow";
  else if (now.why === "plan" && now.mode === "off") {
    // Solar first: the sun when the first window has some, else the grid comes last, before leaving;
    // with a dynamic tariff and no sun at all in the plan, the grid goes into the cheapest hours.
    const sunny = m.prefer === "sun" || m.fixed, noSun = m.prefer === "sun" && !m.fixed && (plan?.pv_kwh || 0) <= 0.05;
    k = m.prefer === "green" ? "waitGreen" : !sunny ? "waitCheap" : noSun ? "waitNoSun" : !w0 || w0.src !== "grid" ? "waitSun" : "waitLate";
    tone = "wait";
    // When it starts stands in the plan's head already if that names the window.
    if (w0 && !namesSpan(m)) sub = t("x.stat.from", { at: m.tm(w0.from), end });
  }
  else if (now.why === "plan") { k = now.mode === "pv" ? "chargeSun" : "chargeNow"; if (now.mode !== "pv") tone = "grid"; }
  else if (now.why === "strategy") { k = "now"; tone = "grid"; }
  else if (now.why === "cheap") { k = "cheap"; tone = "grid"; }
  else k = "sun";
  if (end && ["slow", "chargeSun", "chargeNow"].includes(k)) sub = t("x.stat.until", { end });
  const head = t(`x.stat.${k}`, arg);
  const why = [];
  if (now.why === "plan" && now.mode === "off" && m.fixed && P._data?.surplus_w != null && ev.min_pv_kw) why.push(t("x.why.sunWait", { now: P._fmt(P._data.surplus_w), need: P._fmt(ev.min_pv_kw * 1000) }));
  const capped = sc.settings?.price_cap != null && price != null && price <= sc.settings.price_cap + 1e-6;
  if (capped && (now.why === "cheap" || (now.why === "plan" && now.mode === "now"))) why.push(t("x.why.cap", { now: ct(price, m.lc), cap: ct(sc.settings.price_cap, m.lc) }));
  return { head, sub, why, tone };
}

// What the dashboard card shows of the car: the same model, status and tiles as the car tab, as data.
export function carSummary(P) {
  const ev = P._data?.ev, sc = ev?.schedule;
  if (!ev || !sc) return null;
  const m = model(P, ev, sc), ch = ev.charger;
  const tiles = (m.canOff ? ["off"] : []).concat(m.opts).map((k) => {
    const a = k === "off" ? null : tileAlt(P, m, k);
    return { k, on: k === m.chosen, cost: a ? P._money(a.cost_eur) : "" };
  });
  const own = ch && !ch.dry && !ch.foreign;
  const note = ch?.fault ? t("x.fault.head", ch.fault) : own && ch.stalled ? t("x.stall.head") : own && ch.fail ? t(`x.fail.${ch.fail}.head`) : "";
  // The car tab's sentence on top, with the departure and the goal as plain words.
  const h = headline(P, m), nx = m.nx;
  const text = h.text.replace(CHIP, nx ? P._schedWhen(nx.at) : "").replace(GOAL, nx && m.goal != null ? pct(m.goal) : "–");
  return { m, head: text, st: statusParts(P, m, true), tiles, note, hand: !sc.auto || sc.paused ? (ev.mode ? P._modeName(ev.mode) : "–") : null };
}

// The dot on the car's tab: a problem, charging, waiting to charge, plugged in, or nothing; with
// the same words as the card for the tooltip.
export function carTabState(P) {
  const ev = P._data?.ev;
  if (!ev) return { k: "", tip: "" };
  const sc = ev.schedule, ch = ev.charger, now = sc?.now;
  const fail = ch && !ch.dry && !ch.foreign ? ch.fail : null, stalled = ch && !ch.dry && !ch.foreign && ch.stalled;
  if (ch?.fault) return { k: "warn", tip: t("x.fault.head", ch.fault) };
  if (stalled || fail) return { k: "warn", tip: t(stalled ? "x.stall.head" : `x.fail.${fail}.head`) };
  const waits = ev.connected !== false && sc?.auto && !sc.paused && !ch?.foreign && now && now.why !== "done"
    && (now.mode === "pv" || (now.why === "plan" && now.mode === "off"));
  const k = ev.w > 0 ? "run" : waits ? "wait" : ev.connected === true ? "idle" : "";
  const st = sc ? statusParts(P, model(P, ev, sc)) : null;
  const plug = k === "run" ? "tabcar.run" : ev.connected === true ? "tabcar.idle" : ev.connected === false ? "tabcar.away" : "";
  return { k, tip: st ? [st.head, st.sub].filter(Boolean).join(" ") : plug ? t(plug) : "" };
}

// Under the tiles, when the Home Energy Center drives the wallbox itself: someone else switched it, the car
// takes nothing although it may, or the wallbox reports a fault.
// §14a: the grid operator throttles. Said whoever drives the wallbox; with its own control the
// Home Energy Center holds to it, else the wallbox's own control has to.
function throttleNote(P, m) {
  const th = P._data?.throttle;
  if (!th) return "";
  const kw = th.kw.toLocaleString(P._lang), own = !!P._data?.ev?.charger, held = P._data?.ev?.charger?.limit;
  const text = own ? t(held?.stopped && held.by === "throttle" ? "x.thr.stopped" : "x.thr.own", { kw, a: held?.amps }) : t("x.thr.other", { kw });
  return `<p class="xauto hand" role="status">${uiIcon("info", 16)}<span><b>${esc(t("x.thr.head", { at: m.tm(th.since) }))}</b> ${esc(text)}</span></p>`;
}

export function chargerNote(P, m) {
  const ch = P._data?.ev?.charger;
  if (!ch) return throttleNote(P, m);
  const status = ch.status ? ` · ${esc(t("x.status", ch.status))}` : "";
  let out = throttleNote(P, m);
  if (ch.fault) out += `<p class="xauto hand" role="alert">${uiIcon("warn", 16)}<span><b>${esc(t("x.fault.head", ch.fault))}</b>${status}</span></p>`;
  if (ch.dry) {
    // Dry run: what the Home Energy Center would have the wallbox do against what it does, and how often both agreed.
    const d = ch.dry, say = (x, k) => (!x ? "–" : t(`x.dry.${k}${x.on ? "On" : "Off"}`, { a: x.amps != null ? Math.round(x.amps) : "–", ph: x.ph }));
    const tot = d.same_s + d.diff_s, pct = tot >= 600 ? Math.round(d.same_s / tot * 100) : null;
    const agree = pct != null && d.since ? ` ${t("x.dry.agree", { p: pct, since: m.tm(d.since) })}` : "";
    const btn = m.admin ? ` <button type="button" class="lnk" data-act="dryoff">${esc(t("x.dry.btn"))}</button>` : "";
    out += `<p class="xauto hand dry">${uiIcon("info", 16)}<span><b>${esc(t("x.dry.head"))}</b> ${esc(t("x.dry.text", { want: say(d.want, "want"), real: say(d.real, "real") }))}${esc(agree)}${btn}</span></p>`;
    return out;
  }
  if (ch.foreign) {
    const btn = m.admin ? `${P._v2 ? "<br>" : " "}<button type="button" class="${P._v2 ? "btn" : "lnk"}" data-act="takeover">${esc(t("x.foreign.btn"))}</button>` : "";
    out += `<p class="xauto hand">${uiIcon("info", 16)}<span><b>${esc(t("x.foreign.head"))}</b> ${esc(t("x.foreign.text", { what: t(`x.what.${ch.foreign.what}`), at: m.tm(ch.foreign.at) }))}${btn}</span></p>`;
  } else if (ch.stalled) {
    out += `<p class="xauto hand" id="xstall" tabindex="-1">${uiIcon("info", 16)}<span><b>${esc(t("x.stall.head"))}</b> ${esc(t("x.stall.text"))}${ch.fault ? "" : status}</span></p>`;
  }
  if (ch.limit && !ch.foreign && ch.limit.by !== "throttle") out += `<p class="xauto hand">${uiIcon("info", 16)}<span><b>${esc(t("x.limit.head"))}</b> ${esc(t(ch.limit.stopped ? "x.limit.stopped" : "x.limit.held", { a: ch.limit.amps }))}</span></p>`;
  if (ch.fail && !ch.foreign) out += `<p class="xauto hand">${uiIcon("info", 16)}<span><b>${esc(t(`x.fail.${ch.fail}.head`))}</b> ${esc(t(`x.fail.${ch.fail}.text`, { lo: ch.limits?.[0], hi: ch.limits?.[1] }))}</span></p>`;
  return out;
}

// Under the tiles, when the Home Energy Center is not in charge: by hand, paused, or not possible yet.
export function autoNote(P, m) {
  const sc = P._data?.ev?.schedule, ev = P._data?.ev;
  if (!sc) return "";
  let txt = "", link = "";
  const mode = ev?.mode ? P._modeName(ev.mode) : null;
  if (!sc.auto && !sc.can_auto) {
    txt = t("auto.need");
    if (m.admin) link = `<button type="button" class="lnk" data-act="goto" data-tab="einstellungen">${esc(t("auto.setup"))}</button>`;
  } else if (!sc.auto || sc.paused) {
    // Switched by hand, here before or in the wallbox's own app: what it does now and how to hand back.
    const until = sc.paused && sc.paused_until ? t("x.handUntil", { at: m.tm(sc.paused_until) }) : "";
    const cur = sc.settings?.choice || "smart";
    const btn = P._v2 && m.admin && m.canOff ? `<br><button type="button" class="btn" data-sched="st-${cur === "single" ? "smart" : cur}">${esc(t(sc.auto ? "x.foreign.btn" : "cv.take"))}</button>` : "";
    return `<p class="xauto hand">${uiIcon("info", 16)}<span><b>${esc(t("x.handNow", { m: mode || "–" }))}</b> ${esc(t(P._v2 ? "cv.handKeep" : "x.handKeep", { until }))}${btn}</span></p>`;
  }
  return txt ? `<p class="xauto">${uiIcon("info", 16)}<span>${esc(txt)} ${link}</span></p>` : "";
}

// The charge going on, or else the last one, as on the evcc card's session tab.
// The history tab: the latest charges, each with what the automation decided around it.
export function history(P, ev, sc, m, v2 = false) {
  const ss = ev.sessions || {}, lc = m.lc, timeZone = P._haTz();
  const ms = (iso) => new Date(iso).getTime(), now = Date.now();
  const hm = (iso) => clock(iso, timeZone);
  const hourOf = (iso) => Number(new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", hour12: false, timeZone }));
  const today = P._haNow().date, yday = P._haNow(-1).date;
  const list = [...(ss.current ? [{ ...ss.current, cur: true }] : []), ...(ss.recent || [])].slice(0, 5);
  const rows = P._schedLog(sc.log, "rows") || [];
  // Each decision goes to the charge it is nearest to: from six hours before it began to two after it ended.
  const own = list.map(() => []), loose = [];
  for (const r of rows) {
    const x = ms(r.at);
    let best = -1, dist = Infinity;
    list.forEach((s, i) => {
      const a = ms(s.start), z = s.cur ? now : ms(s.end || s.start);
      if (x < a - 6 * 3600e3 || x > z + 2 * 3600e3) return;
      const d = x < a ? a - x : x > z ? x - z : 0;
      if (d < dist) { dist = d; best = i; }
    });
    (best < 0 ? loose : own[best]).push(r);
  }
  // A night charge belongs to the morning it ends in, also one begun at 23:30; over before midnight, it stays with its day.
  const title = (s) => {
    if (s.cur) return esc(t((ev.w || 0) > 100 ? "x.h.now" : "x.h.paused"));
    const h = hourOf(s.start), night = h >= 22 || h < 5;
    const d = P._haDate(h >= 22 && P._haDate(s.end || s.start) !== P._haDate(s.start) ? new Date(ms(s.start) + 3 * 3600e3).toISOString() : s.start);
    const part = t(`x.h.p.${night ? "night" : h < 10 ? "morning" : h < 14 ? "midday" : h < 18 ? "afternoon" : "evening"}`);
    const day = new Date(`${d}T12:00:00Z`).toLocaleDateString(lc, { weekday: "short", day: "numeric", month: "numeric", timeZone: "UTC" });
    const sun = s.kwh ? ((s.pv_kwh || 0) + (s.bat_kwh || 0)) / s.kwh : 0;
    const src = !s.kwh ? "" : t(sun >= 0.8 ? "x.h.sun" : sun <= 0.2 ? "x.h.grid" : "x.h.mix");
    return esc(t("x.h.when", { rel: d === today ? "today" : d === yday ? "yday" : null, day, part }) + (src ? `, ${src}` : ""));
  };
  const evRows = (list) => list.length ? `<ol class="xlev">${list.map((r) => `<li style="--c:var(--${r.color})"><i aria-hidden="true"></i><time datetime="${esc(r.at)}">${esc(hm(r.at))}</time><span>${esc(r.main)}${r.n > 1 ? ` <b class="slogn">${esc(t("slog.times", { n: r.n }))}</b>` : ""}${r.sub ? ` <small>· ${esc(r.sub)}</small>` : ""}</span></li>`).join("")}</ol>` : "";
  // The log keeps only so many entries: once it is full, nothing is known about a charge older than the oldest one.
  const since = sc.log_full && sc.log?.length ? ms(sc.log[sc.log.length - 1].at) : -Infinity;
  // What to say about a charge in one line: a problem first, else what started it.
  const telling = (rs) => rs.find((r) => ["fail", "foreign", "phases_failed", "phases_nostop"].includes(r.k)) || [...rs].reverse().find((r) => r.k === "mode") || rs[rs.length - 1];
  const row = (s, i) => {
    // Energy, cost and solar share of each charge stand in the card Ladevorgänge; here mostly what the Home Energy Center did.
    const kwh = s.kwh || 0, to = s.cur ? m.soc ?? s.soc_to : s.soc_to, rs = own[i];
    const share = kwh ? ((s.pv_kwh || 0) + (s.bat_kwh || 0)) / kwh : 0;
    const src = !kwh ? "" : share >= 0.8 ? "sun" : share <= 0.2 ? "grid" : "mix";
    const what = rs.length ? esc(telling(rs).main) + (rs.length > 1 ? ` <small>${esc(t("x.h.plus", { n: rs.length - 1 }))}</small>` : "")
      : ms(s.start) >= since ? `<small>${esc(t("x.h.nothing"))}</small>` : `<small><span aria-hidden="true">–</span><span class="sr">${esc(t("x.h.unknown"))}</span></small>`;
    const soc = s.soc_from != null && to != null ? `${Math.round(s.soc_from)} → ${pct(to)}` : "–";
    const col = (k) => `<span class="sr">${esc(t(`x.h.c.${k}`))}: </span>`;
    const cells = `<span class="d">${src ? `<i class="xsrc ${src}" aria-hidden="true"></i><span class="sr">${esc(t(`x.h.${src}`))}: </span>` : ""}${title(s)}${s.other ? ` <span class="xlive oth">${esc(t("x.other.name"))}</span>` : ""}${s.throttled ? ` <span class="xlive oth" title="${esc(t("x.thr.sessionLong"))}">${esc(t("x.thr.session"))}</span>` : ""}</span>`
      + `<span class="z">${col("time")}${esc(s.cur ? t("x.h.since", { at: hm(s.start) }) : `${hm(s.start)}–${hm(s.end || s.start)}`)}</span>`
      + `<span class="k">${col("energy")}${kwh > 0.05 ? esc(P._kwh(kwh, kwh < 10 ? 1 : 0)) : "–"}</span><span class="s">${col("soc")}${esc(soc)}</span>`
      + `<span class="l">${col("loss")}${s.loss != null ? `${s.loss} %` : "–"}</span><span class="w">${col("control")}${what}${s.cur && ev.w > 0 ? ` <small>· ${esc(P._fmt(ev.w))}</small>` : ""}</span>`;
    const cls = `xlrow${s.cur ? " cur" : ""}`;
    if (!rs.length) return `<div class="${cls}">${cells}<span></span></div>`;
    const key = `s:${s.start}`;
    return `<details data-xopen="${esc(key)}"${P._xOpen?.[key] ?? !!s.cur ? " open" : ""}><summary class="${cls}">${cells}${uiIcon("chev", 16)}</summary>${evRows(rs)}</details>`;
  };
  // Decisions outside any charge, one thin line per day, folded until opened.
  const idle = [];
  for (const r of loose) {
    const d = P._haDate(r.at), g = idle[idle.length - 1];
    if (g && g.d === d) g.rows.push(r); else idle.push({ d, rows: [r] });
  }
  const idleRow = (g) => {
    const first = g.rows[g.rows.length - 1].at, last = g.rows[0].at;
    const day = g.d === today ? t("dayl.today") : g.d === yday ? t("dayl.yesterday") : new Date(`${g.d}T12:00:00Z`).toLocaleDateString(lc, { weekday: "short", day: "numeric", month: "numeric", timeZone: "UTC" });
    const count = (rs) => rs.reduce((a, r) => a + r.n, 0), restarts = count(g.rows.filter((r) => r.k === "restart"));
    const text = [`${day.charAt(0).toUpperCase()}${day.slice(1)} ${hm(first)}${first === last ? "" : `–${hm(last)}`}`, t("x.h.idle"),
      t("x.h.n", { n: count(g.rows) }), restarts > 1 ? t("x.h.restarts", { n: restarts }) : ""].filter(Boolean).join(" · ");
    return `<details class="xlidle" data-xopen="${esc(g.d)}"${P._xOpen?.[g.d] ? " open" : ""}><summary><span>${esc(text)}</span>${uiIcon("chev", 16)}</summary>${evRows(g.rows)}</details>`;
  };
  const hide = !!P._hideIdle;
  const blocks = [...list.map((s, i) => ({ at: s.cur ? now : ms(s.end || s.start), html: row(s, i) })), ...(hide ? [] : idle.map((g) => ({ at: ms(g.rows[0].at), html: idleRow(g) })))]
    .sort((a, b) => b.at - a.at).map((x) => x.html).join("");
  if (!list.length && !idle.length) return `<div class="xhist"><p class="xsub">${esc(t("x.sess.none"))}</p></div>`;
  const head = `<div class="xlrow xlth" aria-hidden="true">${["charge", "time", "energy", "soc", "loss", "control"].map((k, i) => `<span class="${"dzkslw"[i]}">${esc(t(`x.h.c.${k}`))}</span>`).join("")}<span></span></div>`;
  return `<div class="xhist"><div class="xlh"><p>${esc(t("x.h.intro"))}</p>${idle.length ? `<label><input type="checkbox" id="idlerows"${hide ? "" : " checked"}> ${esc(t("x.h.showIdle"))}</label>` : ""}</div>`
    + (blocks ? `<div class="xlt">${head}${blocks}</div>` : "")
    + (v2 ? "" : `<p class="rest xhmore">${esc(t("x.h.more"))} <button type="button" class="xlink" data-x="to-evlog">${esc(t("x.h.toLog"))}</button></p>`) + "</div>";
}

const TABS = [["plan", "x.tab.plan", "plan"], ["set", "x.tab.set", "sliders"], ["sess", "x.tab.log", "history"]];
// The tab shown: the plan unless settings or the history were chosen.
export const carTab = (P) => (P._xTab === "set" || P._xTab === "sess" ? P._xTab : "plan");
// The tab bar under the tiles; settings and dates come from the panel below the card's own part.
function tabBar(P, m) {
  // Folded, no tab is open: a click on the open tab or on the arrow folds and unfolds.
  const cur = carTab(P), fold = !!P._xFold;
  // Compact on a phone: the tabs and "another car" wait in one menu; a choice there always opens.
  const menu = P._carCompact ? `<button type="button" class="xmenu" popovertarget="xmenu" aria-label="${esc(t("x.menu"))}" title="${esc(t("x.menu"))}">${uiIcon("more", 20)}</button>`
    + `<div popover id="xmenu" class="pop xmpop">${TABS.map(([k, l, ic]) => `<button type="button" class="xmi" data-x="mtab-${k}" popovertarget="xmenu" popovertargetaction="hide"${!fold && cur === k ? ' aria-current="true"' : ""}>${uiIcon(ic, 18)}<span>${esc(t(l))}</span></button>`).join("")}${m?.swap ? m.swap.replace('class="xother"', 'class="xmi xother" popovertarget="xmenu" popovertargetaction="hide"') : ""}</div>` : "";
  return `<div class="xtabs${fold ? " fold" : ""}" role="tablist" aria-label="${esc(t("tab.car"))}">${menu}` + TABS.map(([k, l, ic]) => `<button type="button" role="tab" class="xtab" id="xt-${k}" data-x="tab-${k}" aria-selected="${!fold && cur === k}" aria-controls="${k === "set" ? "carset" : "xtp"}" tabindex="${cur === k ? 0 : -1}"${P._carCompact ? ` title="${esc(t(l))}"` : ""}>${uiIcon(ic, 20)}<span>${esc(t(l))}</span></button>`).join("")
    + `<button type="button" class="xfold" data-x="fold" aria-expanded="${!fold}" aria-controls="xtp carset" aria-label="${esc(t(fold ? "x.tab.open" : "x.tab.close"))}" title="${esc(t(fold ? "x.tab.open" : "x.tab.close"))}">${uiIcon("chev", 18)}</button></div>`;
}

// The next seven days, each with its departure: from the weekly plan, or of its own on that date.
// e: the departure, null when there is none; mem: the time and goal kept while it is switched off.
export function dayEntry(sc, date, wd) {
  const own = sc?.settings?.days?.[date], w = sc?.settings?.week?.[wd] || null, x = own || w;
  const mem = own?.t ? own : w;
  // Switched off on that date and in the week alike: that does not differ.
  return { e: x && !x.off ? x : null, own: !!own && !(own.off && (!w || w.off)), mem };
}
// The time a departure gets when it is switched on: the kept one. now ("HH:MM") is given for today
// only: a time already past gives way to the next usual one, late in the evening to one in an hour.
export function tripTime(mem, now = null) {
  const tm = mem?.t || "07:00";
  if (!now || tm > now) return tm;
  const h = Number(now.slice(0, 2)) + 1;
  return TIMES.find((x) => x > now) || (h < 24 ? `${String(h).padStart(2, "0")}${now.slice(2)}` : "23:59");
}

// The goal's slider per unit: from, to, step.
export const GOAL_UNITS = { "%": [20, 100, 5], km: [25, 800, 25], kWh: [5, 100, 5] };
export const unitTxt = (g, u, lc) => (u === "km" ? `${Math.round(g).toLocaleString(lc)} km` : u === "kWh" ? `${Number(g).toLocaleString(lc, { maximumFractionDigits: 1 })} kWh` : `${Math.round(g)} %`);
// A first goal in another unit: what the % goal means there, or a usual amount.
export function unitDefault(u, pctGoal, kmPer) {
  const [lo, hi, st] = GOAL_UNITS[u];
  const v = u === "%" ? pctGoal : u === "km" ? (kmPer ? pctGoal * kmPer : 200) : 15;
  return Math.max(lo, Math.min(hi, Math.round(v / st) * st));
}

// A goal in % for the slider: km goals are converted with the car's range per %.
const goalPct = (e, m, ev) => {
  if (e?.goal != null && e.unit === "kWh") return Math.round(ev?.target ?? 80);
  if (e?.goal != null && e.unit !== "km") return Math.round(e.goal);
  if (e?.goal != null && m.kmPer) return Math.min(100, Math.max(20, Math.round(e.goal / m.kmPer / 5) * 5));
  return Math.round(ev?.target ?? 80);
};

// v2: the switch for fixed times stands below the days. list: the days as rows, the editor under the
// chosen one. edit: whether the editor is drawn here (it is only once on the page).
export function departures(P, ev, sc, m, v2 = false, { list = false, edit = true } = {}) {
  const { lc, nx } = m, dis = m.admin ? "" : " disabled";
  const days = Array.from({ length: 7 }, (_, i) => P._haNow(i));
  const wdShort = (wd) => new Date(2024, 0, 1 + wd).toLocaleDateString(lc, { weekday: "short" });
  const wdLong = (wd) => new Date(2024, 0, 1 + wd).toLocaleDateString(lc, { weekday: "long" });
  const dm = (n) => t("x.dep.date", { d: Number(n.date.slice(8)) });
  const label = (n, i) => (i === 0 ? t("sched.today") : i === 1 ? t("sched.tomorrow") : `${wdShort(n.wd)} ${dm(n)}`);
  const nxDate = nx ? wall(P, nx.at).slice(0, 10) : "";
  const goalTxt = (e) => (e?.goal != null && (e.unit === "km" || e.unit === "kWh") ? unitTxt(e.goal, e.unit, lc) : pct(goalPct(e, m, ev)));
  const sel = days.find((n) => n.date === P._daySel) || null;
  // What the car gets on that day: "full" up to the car's limit, any goal at most that limit.
  const lim = ev?.car_limit != null && ev.car_limit > 0 ? ev.car_limit : 100, full = sc?.settings?.full || "off";
  const fullOn = (date) => !!sc?.auto && (full === "on" || (full === "once" && date === nxDate));
  const dayGoal = (e, date) => {
    if (fullOn(date)) return { txt: pct(lim), full: true };
    if (e?.goal != null && (e.unit === "km" || e.unit === "kWh")) return { txt: goalTxt(e), full: false };
    // A goal above the car's limit stays, when the Home Energy Center may raise the limit for it.
    const g = goalPct(e, m, ev), cap = ev?.car_limit_writable ? 100 : lim;
    return g > cap ? { txt: pct(cap), full: true } : { txt: pct(g), full: false };
  };
  // Departures from the calendar on that day. The tile shows the earliest; a later one stands under it.
  const calsOn = (date) => (sc?.calendar || []).filter((d) => wall(P, d.at).slice(0, 10) === date);
  // The goal, unless the title says it already ("Dienstreise 90 %").
  const calGoal = (d) => (d.goal == null || new RegExp(`\\b${d.goal}\\s*(%|km|kWh)`, "i").test(d.title || "") ? "" : ` · ${unitTxt(d.goal, d.unit, lc)}`);
  const calTxt = (d) => `${clock(d.at, P._haTz())} ${d.title || ""}${calGoal(d)}`.trim();
  let calTile = false;
  const dayRow = (n, i) => {
    let { e, own } = dayEntry(sc, n.date, n.wd), fromCal = false;
    const cals = calsOn(n.date), c = cals[0], ct_ = c ? wall(P, c.at).slice(11, 16) : null;
    const gone = i === 0 && e && `${n.date}T${e.t}` <= P._haNow().wall;
    if (c && (!e || gone || ct_ < e.t)) { e = { t: ct_, goal: c.goal, unit: c.unit }; fromCal = calTile = true; }
    const later = cals.filter((d) => wall(P, d.at).slice(11, 16) !== e?.t);
    const dg = e ? dayGoal(e, n.date) : null;
    const past = i === 0 && e && `${n.date}T${e.t}` <= P._haNow().wall;
    const cls = ["xday", i === 0 ? "today" : "", e ? "set" : "none", !m.free && n.date === nxDate ? "next" : "", past ? "past" : ""].filter(Boolean).join(" ");
    const name = `${label(n, i)}${i > 1 ? "" : ` ${wdShort(n.wd)}`}`;
    const aria = `${name}: ${e ? `${clockText(e.t)}, ${dg.txt}${dg.full ? ` (${t("x.dep.full")})` : ""}` : t("sched.freeShort")}${own ? `, ${t("x.dep.own")}` : ""}${cals.length ? `, ${t("x.cal.title")}: ${cals.map(calTxt).join(", ")}` : ""}`;
    if (list) {
      const mark = own ? '<i class="owndot" aria-hidden="true"></i>' : fromCal ? '<i class="calm" aria-hidden="true"></i>' : "";
      return `<button type="button" class="${cls.replace("xday", "xdl").replace(" set", "")}" data-x="day-${n.date}" aria-expanded="${sel?.date === n.date}" aria-label="${esc(aria)}"${dis}><b>${esc(i < 2 ? label(n, i) : `${wdShort(n.wd)} ${dm(n)}`)}</b>`
        + `<span>${esc(e ? clockText(e.t) : t("sched.freeShort"))}${later.length ? `<small><i class="calm" aria-hidden="true"></i>${esc(clock(later[0].at, P._haTz()))}</small>` : ""}</span>${mark}<em${dg?.full ? ' class="full"' : ""}>${e ? esc(dg.txt) : ""}</em>${uiIcon("chev", 16)}</button>`;
    }
    const nextTag = cls.includes(" next") ? ` data-next="${esc(t("x.dep.next"))}"` : "";
    return `<button type="button" class="${cls}" data-x="day-${n.date}" aria-pressed="${sel?.date === n.date}" aria-label="${esc(aria)}"${nextTag}${dis}>`
      + `<small><span>${esc(wdShort(n.wd))}</span> <span class="dt">${esc(dm(n))}</span>${own ? '<i class="owndot" aria-hidden="true"></i>' : ""}${fromCal ? '<i class="calm" aria-hidden="true"></i>' : ""}</small>`
      + `<b>${esc(e ? clockText(e.t) : t("sched.freeShort"))}</b><em${dg?.full ? ' class="full"' : ""}>${e ? esc(dg.txt) : `<span class="dt2">${esc(dm(n))}</span>`}</em>`
      + `${later.length ? `<em class="xcal2" aria-hidden="true"><i class="calm"></i>${esc(clock(later[0].at, P._haTz()))}${later.length > 1 ? " …" : ""}</em>` : ""}</button>`;
  };
  // One switch: fixed times (the day tiles) or none (the weekly plan rests, kept for later).
  const head = `<div class="qh"><h4 id="xdeph">${esc(t("x.dep.title"))}</h4>`
    + `<button type="button" class="xdsw" role="switch" aria-checked="${!m.free}" data-x="free-${m.free ? 0 : 1}"${dis}><span>${esc(t("x.dep.fixed"))}</span><i class="xtgk" aria-hidden="true"></i></button></div>`;
  // When and how full stand above the tiles; here only what is not said there.
  const capNote = !m.free && days.some((n) => { const { e } = dayEntry(sc, n.date, n.wd); return e && dayGoal(e, n.date).full; })
    ? t(full !== "off" && sc?.auto ? "x.dep.fullNote" : "x.dep.capNote", { p: pct(lim) }) : "";
  const note = [m.free ? t("x.q.freeNote") : nx ? "" : `${t("sched.noNext")}.`, capNote].filter(Boolean).join(" ");
  const anyOwn = days.some((n) => dayEntry(sc, n.date, n.wd).own);
  if (m.free) return `<div class="xq xdeps xsec">${head}<p class="xrestl">${esc(t("x.dep.rest"))}</p></div>`;
  const hint = note || !sel ? `<p class="rest">${esc([note, sel ? "" : t("x.dep.pick")].filter(Boolean).join(" "))}</p>` : "";
  let html = "";
  if (sel && edit) {
    const i = days.indexOf(sel), { e, own, mem } = dayEntry(sc, sel.date, sel.wd);
    const scope = P._dayScope || "once", w0 = sc?.settings?.week?.[sel.wd], week = w0 && !w0.off ? w0 : null;
    // The goal in %, km or kWh (an amount on top of what is in the car).
    const units = ["%"].concat(m.kmPer || (ev?.consumption && m.cap) ? ["km"] : [], ["kWh"]);
    const u0 = P._dayUnit || e?.unit || "%", u = units.includes(u0) ? u0 : "%", [ulo, uhi, ust] = GOAL_UNITS[u];
    const g = P._dayGoal ?? (e?.goal != null && (e.unit || "%") === u ? e.goal : unitDefault(u, goalPct(e, m, ev), m.kmPer));
    const pick = (x, label, on, mono) => `<button type="button" class="xpick${mono ? " mono" : ""}" data-x="${x}" aria-pressed="${on}"${dis}>${esc(label)}</button>`;
    const title = i < 2 ? `${label(sel, i)}, ${wdShort(sel.wd)} ${dm(sel)}` : `${wdLong(sel.wd)}, ${dm(sel)}`;
    const usual = week ? `${wdShort(sel.wd)} ${clockText(week.t)}` : t("sched.freeShort");
    html += `<div class="xed" role="group" aria-labelledby="xedh" style="--i:${i};--n:${days.length}"><div class="xedh"><h4 id="xedh">${esc(title)}</h4>`
      + `<button type="button" class="xtrip" role="switch" aria-checked="${!!e}" aria-describedby="xedh" data-x="trip"${dis}><span>${esc(t("x.ed.trip"))}</span><i class="xtgk" aria-hidden="true"></i></button>`
      + `<div class="seg" role="group" aria-label="${esc(t("x.dep.scope"))}">${["once", "week"].map((k) => `<button type="button" data-x="ds-${k}" aria-pressed="${scope === k}"${dis}>${esc(k === "once" ? t("x.ed.once") : t("x.ed.week", { d: wdLong(sel.wd) }))}</button>`).join("")}</div></div>`;
    // Switched off, only what is kept stands here.
    if (!e) html += `<p class="xmem">${esc(t("x.dep.off"))}.${mem ? ` ${esc(t("x.ed.kept"))} <b>${esc(`${clockText(mem.t)} · ${goalTxt(mem)}`)}</b>` : ""}</p>`;
    else html += `<div class="xrow"><span class="xrl" aria-hidden="true">${esc(t("x.ed.at"))}</span><span class="xpicks">${TIMES.map((x) => pick(`dt-${x}`, clockText(x), e.t === x, true)).join("")}`
      + `<input type="time" id="xtime" value="${esc(!TIMES.includes(e.t) ? e.t : "")}" aria-label="${esc(t("x.ed.time"))}"${dis}></span></div>`
      + `<div class="xrow xgoal"><label class="xrl" for="xedg">${esc(t("sched.goal"))}</label><input type="range" id="xedg" data-u="${u}" min="${ulo}" max="${uhi}" step="${ust}" value="${g}"${dis}><output id="xedgo" for="xedg">${esc(unitTxt(g, u, lc))}</output>`
      + `<span class="seg sm" role="group" aria-label="${esc(t("x.ed.unit"))}">${units.map((x) => `<button type="button" data-x="du-${x}" aria-pressed="${x === u}"${dis}>${esc(x)}</button>`).join("")}</span></div>`
      + (u === "kWh" ? `<p class="xedf">${esc(t("x.ed.kwhHint"))}</p>` : "")
    const acts = own && scope === "once" ? [] : [esc(scope === "once" ? t("sched.onceHint") : t("x.ed.weekHint"))];
    if (own && scope === "once") acts.push(`<span class="owndot" aria-hidden="true"></span>${esc(t("x.dep.differs", { usual }))} <button type="button" class="lnk" data-x="dreset"${dis}>${esc(t("x.dep.reset"))}</button>`);
    if (scope === "week" && week && sel.wd < 5) acts.push(`<button type="button" class="lnk" data-x="dcopy"${dis}>${esc(t("sched.copyWork"))}</button>`);
    if (acts.length) html += `<p class="xedf">${acts.join(" ")}</p>`;
    const selCals = calsOn(sel.date);
    if (selCals.length) html += `<p class="xedf"><i class="calm" aria-hidden="true"></i> ${esc(t("x.cal.inDay", { list: selCals.map(calTxt).join(", ") }))}</p>`;
    html += "</div>";
  }
  const rows = days.map(dayRow), strip = `role="group" aria-label="${esc(t("x.dep.title"))}"`;
  html = `<div class="xq xdeps xsec">${v2 ? "" : head}` + (list ? `<div class="xdlist" ${strip}>${rows.map((x, i) => x + (days[i] === sel ? html : "")).join("")}</div>${hint}`
    : `<div class="xdays" ${strip}>${rows.join("")}</div>${hint}${html}`);
  // What the marks on the tiles mean; the calendar's entries are named in the tile's label and its editor.
  const anyCal = days.some((n) => calsOn(n.date).length);
  const legend = [anyOwn ? `<span><i class="owndot" aria-hidden="true"></i>${esc(t("x.dep.own"))}</span>` : "", anyCal ? `<span class="xcl${calTile ? " on" : ""}"><i class="calm" aria-hidden="true"></i>${esc(t("x.cal.mark"))}</span>` : ""].filter(Boolean);
  if (legend.length && !m.free) html += `<p class="xlegend">${legend.join("")}</p>`;
  return `${html}${v2 ? head : ""}</div>`;
}

// Weekly plan, limits and the log, folded: the details live in the classic settings column.
// With the bar below, the level and range stand there in big numbers: here only the state, as a
// pill that glows while the car charges.
function head(P, ev, sc, m, bar) {
  const p = m.p;
  const st = ["charging", "plugged", "unplugged"].includes(p.state) ? t(`car.state.${p.state}`) : "";
  const si = ev.soc_info, est = !!si?.estimated;
  const on = p.state === "charging";
  let state = st ? st[0].toUpperCase() + st.slice(1) : "";
  if (on && sc?.now?.mode === "pv") state = t("bar.pill.sun");
  if (on) state += ` · ${P._fmt(ev.w)}`;
  const parts = [state, !bar && m.soc != null ? `${est ? "≈ " : ""}${pct(m.soc)}` : "", !bar && p.km_now != null ? `${p.km_now.toLocaleString(m.lc)} km` : "",
    !bar && m.soc == null && ev.amount ? t("x.amt.noSoc") : ""].filter(Boolean);
  // Where the level comes from, when it is estimated since a reading. A reading over an hour old is a notice in the bell.
  const src = est ? t("car.socFrom", { p: pct(si.measured), at: m.tm(si.at), name: si.name }) : "";
  // Another car at the wallbox (a guest's): the own car's level does not count, for this one charge.
  const other = !!sc?.settings?.other_car, plugged = p.state === "plugged" || p.state === "charging";
  const swap = m.admin && (other || (plugged && si)) ? `<button type="button" class="xother" data-sched="other-${other ? 0 : 1}" aria-pressed="${other}">${esc(other ? t("x.other.back", { name: ev.name }) : t("x.other.ask"))}</button>` : "";
  m.swap = swap;
  // On a phone the departure joins the state (".xdepl"); there it leaves the line above the bar.
  const dep = bar && m.depB ? `<span class="xdepl"> · ${esc(m.depB)}</span>` : "";
  return `<div class="chead carh"><span class="cico" style="--c:var(--ev)">${tileIcon("car")}</span><div class="carn"><h3>${esc(other ? t("x.other.name") : ev.name)}${swap}</h3>`
    + `<span class="cst${bar ? " pill" : ""}${on ? " on" : p.state === "plugged" ? " plug" : ""}">${bar ? "<i aria-hidden=\"true\"></i>" : ""}${esc(parts.join(" · "))}${dep}</span>${bar && m.chips ? `<span class="xfh">${m.chips}</span>` : !bar && ev.amount ? amtChip(P, ev) : ""}${src ? `<small class="csrc">${esc(src)}</small>` : ""}</div></div>`;
}

// What the goal handle on the bar changes: the goal of the next departure, else the Home Energy Center's own target.
export function barCtl(P, ev = P._data?.ev) {
  if (!P._hass?.user?.is_admin || !ev?.plan?.known) return null;
  if (ev.schedule?.next) return { kind: "dep", min: 20, max: 100, step: 5, draft: P._xGoal, cur: ev.schedule.next.soc };
  return { kind: "own", min: 20, max: 100, step: 5, draft: P._tgtDraft, cur: ev.target };
}

// "Now" for an amount: how much of it went in, and what is left.
function amtChip(P, ev) {
  const a = ev.amount, left = Math.max(0, a.kwh - a.done);
  const of = t("x.amt.of", { done: a.done.toLocaleString(P._lang, { maximumFractionDigits: 1 }), kwh: P._kwh(a.kwh, 0) });
  return `<span class="xf amt">${esc(t("x.amt.kwh"))} <b>${esc(of)}</b>${left >= 0.05 && a.done >= 0.05 ? ` <em>${esc(t("x.amt.left", { kwh: P._kwh(left, 1) }))}</em>` : ""}</span>`;
}

// The car's charge from now to the goal: the two levels in big numbers with the departure and
// when the car is ready, a bar that moves while it charges, and the figures that matter now.
export function carBar(P, ev, m) {
  const p = m.p, soc = m.soc, lc = m.lc, cap = m.cap;
  if (!p.known || soc == null) return "";
  const ctl = barCtl(P, ev), draft = ctl?.draft ?? null, drafting = draft != null && !P._goalSent;
  // The goal as wished, also above the car's limit: the bar shows the part the car will not take.
  const g = draft ?? m.nx?.want ?? m.goal ?? null, lim = ev.car_limit;
  const pos = (v) => `${Math.max(0, Math.min(100, v))}%`;
  const km = (v) => (m.kmPer != null ? `${Math.round(v * m.kmPer).toLocaleString(lc)} km` : "");
  const above = g != null && lim != null && lim < g - 0.5, over = above && !ev.car_limit_writable;
  const top = g != null && g > soc ? (over ? Math.max(soc, lim) : g) : soc;
  // The number says what the car will get: the car's limit when the wish is above it. The handle
  // stays at the wish, and while it is dragged the number follows the hand.
  const shown = g != null && over && draft == null ? Math.max(soc, lim) : g;
  const goalName = t(ctl?.kind === "dep" || (m.nx && !ctl) ? "bar.goalDep" : "bar.goalApp");
  const sc = ev.schedule, nx = m.nx, plan = m.plan;
  const charging = p.state === "charging" && ev.w > 50;
  // "Now" for an amount ends there, maybe before the goal.
  const amt = ev.amount, amtLeft = amt ? Math.max(0, amt.kwh - amt.done) : null;
  // What the wallbox has to give: the battery's part plus the losses.
  // Half a percent below counts as reached, as in the plan.
  const need0 = g != null && cap && top - soc > 0.5 ? Math.max(0, (top - soc) / 100 * cap / m.eta) : 0;
  const need = amtLeft != null ? Math.min(need0, amtLeft) : need0;
  // When the car is ready: at today's power while it charges, else as planned.
  const finish = need < 0.05 ? null : charging ? new Date(Date.now() + need / (ev.w / 1000) * 3.6e6).toISOString() : plan?.feasible ? plan.last_end : null;
  // The charge going on: where it started, and how much of it came from the sun.
  const ss = charging ? ev.sessions?.current : null;
  const from = ss?.soc_from != null && ss.soc_from < soc - 0.5 ? Math.max(0, ss.soc_from) : null;
  const sun = ss?.kwh ? ((ss.pv_kwh || 0) + (ss.bat_kwh || 0)) / ss.kwh : 0;
  const hm = (iso) => m.hm(iso);

  // The big numbers, and on the right the departure and whether it is reached in time.
  const num = (v, cls) => `<span class="xn${cls}">${Math.round(v)}<u>%</u></span>`;
  const showGoal = shown != null && Math.abs(shown - soc) >= 1;
  const gCls = (over && draft == null ? " warn" : "") + (drafting ? " draft" : "");
  const hv = `<p class="hv"><span class="sr">${esc(t("now"))}</span>${ev.soc_info?.estimated ? '<span class="apx" aria-hidden="true">≈</span>' : ""}${num(soc, "")}${p.km_now != null ? `<span class="km">${esc(`${p.km_now.toLocaleString(lc)} km`)}</span>` : ""}`
    + (showGoal ? `<span class="arr" aria-hidden="true">→</span><span class="sr">${esc(goalName)}</span>${num(shown, ` goal${gCls}`)}<span class="km">${esc([km(shown), over && draft == null ? t("bar.wanted", { p: pct(g) }) : ""].filter(Boolean).join(" · "))}</span>` : "")
    + (p.km_now != null ? `<span class="kms" aria-hidden="true">${esc(showGoal && km(shown) ? `${p.km_now.toLocaleString(lc)} → ${km(shown)}` : `${p.km_now.toLocaleString(lc)} km`)}</span>` : "")
    + "</p>";
  let depB = nx ? t("bar.dep", { when: P._schedWhen(nx.at) }) : t("bar.noDep"), depS = "";
  if (g != null && need < 0.05) depS = `<span class="ok">${esc(t("bar.done"))}</span>`;
  else if (nx && plan && !plan.feasible && !charging) depS = `<span class="bad">${esc(t("bar.late", { p: pct(m.reach(plan) ?? soc) }))}</span>`;
  else if (finish) {
    const lead = nx ? Math.round((Date.parse(nx.at) - Date.parse(finish)) / 60000) : null;
    depS = esc(t("bar.ready", { at: m.tm(finish) })) + (lead == null ? "" : lead >= 5 ? ` · <span class="ok">${esc(t("bar.buffer", { d: P._dur(lead) }))}</span>` : lead < 0 ? ` · <span class="bad">${esc(t("bar.tooLate"))}</span>` : "");
  }
  m.depB = depB;
  const heroOf = (f = "") => `<div class="xhero">${hv}<p class="xwhen"><b>${esc(depB)}</b>${depS ? `<span>${depS}</span>` : ""}${f}</p></div>`;

  // The bar.
  let seg = "";
  if (g != null && g > soc) {
    seg += `<div class="pl${charging ? " mv" : ""}" style="left:${pos(soc)};width:${pos(top - soc)}"></div>`;
    // V2: what the plan does not reach by the departure is hatched.
    const reach = P._v2 && nx && plan && !plan.feasible && !amt ? m.reach(plan) : null;
    if (reach != null && reach < top) seg += `<div class="pl over" style="left:${pos(Math.max(soc, reach))};width:${pos(top - Math.max(soc, reach))}"></div>`;
    if (over && g > top) seg += `<div class="pl over" style="left:${pos(top)};width:${pos(g - top)}"></div>`;
  }
  // What this charge has added, a lighter part of the fill: orange when it was mostly sun.
  const sesSeg = from != null ? `<div class="ses${sun >= 0.5 ? " sun" : ""}" style="left:${pos(from)};width:${pos(soc - from)}"></div>` : "";
  const sesLb = from != null && soc - from >= 2 ? `<span class="lb plus${sun >= 0.5 ? " sun" : ""}" style="left:${pos((from + soc) / 2)}">${esc(t("bar.since", { p: pct(soc - from), at: hm(ss.start) }))}</span>` : "";
  // Above the car's limit the car takes nothing: hatched, unless the Home Energy Center may raise the limit.
  const capped = lim != null && lim < 100 && !ev.car_limit_writable ? `<div class="cap" style="left:${pos(lim)}"></div>` : "";
  const side = (v) => (v >= 85 ? " e" : v <= 15 ? " s" : "");
  const handle = g == null ? "" : ctl
    ? `<span class="hd gh${drafting ? " draft" : ""}${over ? " warn" : ""}${P._goalHeld ? " held" : ""}" style="left:${pos(g)};--g:${Math.round(g)}" role="slider" tabindex="0" aria-label="${esc(goalName)}" aria-valuemin="${ctl.min}" aria-valuemax="${ctl.max}" aria-valuenow="${Math.round(g)}" aria-valuetext="${esc(pct(g) + (km(g) ? `, ${km(g)}` : ""))}"><span class="bub${side(g)}" aria-hidden="true">${esc([pct(g), km(g)].filter(Boolean).join(" · "))}</span></span>`
    : `<span class="hd ro${over ? " warn" : ""}" style="left:${pos(g)};--g:${Math.round(g)}"></span>`;
  // The minimum level of the automation and the car's limit: fine marks with a label below.
  const mn = sc?.settings?.min_soc || null, low = mn != null && soc < mn;
  // When both labels under the bar come close, the minimum moves to a second row.
  const two = mn != null && lim != null && Math.abs(lim - mn) < 30;
  const minMark = mn != null ? `<span class="tick min${low ? " warn" : ""}" style="left:${pos(mn)}" aria-hidden="true"></span><span class="lb tk${side(mn)}${two ? " l2" : ""}${low ? " warn" : ""}" style="left:${pos(mn)}">${esc(t("bar.min", { p: pct(mn) }))}</span>` : "";
  const limMark = lim != null ? `<span class="tick${over ? " warn" : ""}" style="left:${pos(lim)}" aria-hidden="true"></span><span class="lb tk${side(lim)}${over ? " warn" : ""}" style="left:${pos(lim)}">${tileIcon("car").replace("<svg", '<svg width="13" height="13"')}${esc(t("bar.carLimit", { p: pct(lim) }))}</span>` : "";
  const line = `<div class="cbar${ctl ? " drag" : ""}${charging ? " chg" : ""}${mn != null || lim != null ? " marks" : ""}${two ? " two" : ""}" data-min="${ctl?.min ?? 0}" data-max="${ctl?.max ?? 100}">`
    + `<div class="bg">${capped}<div class="fl" style="width:${pos(soc)}"></div>${sesSeg}${seg}</div>${minMark}${limMark}`
    + `<span class="edge" style="left:${pos(soc)}"></span>${sesLb}${handle}</div>`;

  // Four figures: before charging what is missing, how long, from when and at what cost; while
  // charging the power, what came in since the start, the time left and when it is done.
  // They sit on the right under the departure, one line of label and value each, side by side.
  const stat = (label, value, extra = "", cls = "") => `<span class="xf${cls ? ` ${cls}` : ""}">${esc(label)} <b>${esc(value)}</b>${extra ? ` <em>${esc(extra)}</em>` : ""}</span>`;
  const stats = [];
  if (amt) stats.push(amtChip(P, ev));
  if (charging) {
    if (ss) {
      const cons = ev.sessions?.consumption, addKm = cons && ss.kwh ? Math.round(ss.kwh * m.eta / cons * 100) : null;
      stats.push(stat(t("bar.s.since", { at: hm(ss.start) }), P._kwh(ss.kwh || 0, 1), addKm ? `+${addKm.toLocaleString(lc)} km` : "", ss.kwh > 0.05 && sun >= 0.5 ? "sun" : ""));
    }
    if (g != null) stats.push(stat(t("bar.s.left"), need < 0.05 ? t("bar.done") : `≈ ${P._dur(need / (ev.w / 1000) * 60)}`));
  } else if (g != null && need >= 0.05 && cap) {
    const rate = p.rate_kw || ev.max_kw;
    if (!amt) stats.push(stat(t("bar.s.need"), P._kwh(need, 1), km(top - soc) ? `+${km(top - soc)}` : ""));
    if (rate) stats.push(stat(t("bar.s.dur"), `≈ ${P._dur(need / rate * 60)}`));
    if (plan && !draft) {
      const kwh = (plan.pv_kwh || 0) + (plan.grid_kwh || 0);
      stats.push(stat(t("bar.s.cost"), P._money(plan.cost_eur || 0), kwh > 0.05 ? ct((plan.cost_eur || 0) / kwh, lc) : "", plan.cost_eur <= 0.005 ? "sun" : ""));
    }
  }
  // They go up into the card's head as chips beside the state; the power is already in the state.
  m.chips = stats.join("");

  // The goal is set when the handle is let go; meanwhile the line says what is being changed.
  const hint = ctl && draft != null ? `<p class="xbhint" role="status">${esc(t(P._goalSent ? "bar.set" : "bar.letGo", { p: pct(draft) }))}</p>` : "";
  const warn = over ? `<p class="xwarnb">${esc(t("bar.limitLow", { car: pct(lim), goal: pct(g) }))}</p>`
    : above && ev.car_limit_raised == null ? `<p class="xnote">${esc(t("bar.limitRaise", { car: pct(lim), goal: pct(g) }))}</p>` : "";
  // On a phone the figures leave the head and stand as one quiet line under the bar.
  const figs = m.chips ? `<p class="xfb">${m.chips}</p>` : "";
  // The same, in parts, for the V2 card.
  m.bar = { line, hint, warn, shown, top, over, need, charging, draft: drafting };
  return `<div class="xbar">${heroOf("")}${line}${figs}${hint}${warn}${coldNote(P, m)}</div>`;
}

// Cold at the departure: the car needs more per 100 km, the km goals and ranges count with it.
function coldNote(P, m) {
  const c = m.nx?.cold;
  if (!c || c.pct < 3) return "";
  const n = (v, d = 0) => v.toLocaleString(m.lc, { maximumFractionDigits: d });
  return `<p class="xnote xcold">${uiIcon("thermo", 13)}<span>${esc(t("bar.cold", { temp: n(c.temp).replace("-", "−"), cons: n(c.cons, 1), pct: n(c.pct) }))}</span></p>`;
}

// Without a charge level (another car, or the car's cloud away): the goal as an amount from
// plugging in, what went in so far, and when it is done.
export function blindBar(P, ev, m) {
  if (m.soc != null) return "";
  const nx = m.nx, set = ev.schedule?.settings || {}, other = !!set.other_car;
  // A goal in % stands for the amount set for this case: that one can be changed right here.
  const ownGoal = nx?.goal_kwh != null && nx.unit === "%", inKm = set.blind_unit === "km";
  const cons = nx?.cold?.cons ?? ev.consumption;
  const bkm = P._svVal("bkm", set.blind_km ?? 100);
  const goal = ownGoal ? (inKm && cons ? bkm * cons / 100 / m.eta : P._svVal("bkwh", set.blind_kwh ?? 20)) : nx?.goal_kwh ?? null;
  if (goal == null && !other) return "";
  const lc = m.lc, done = ev.plug_kwh || 0;
  const kmOf = (k) => (cons ? Math.round(k * m.eta / cons * 100) : null);
  const n = (v) => v.toLocaleString(lc, { maximumFractionDigits: v < 10 && v % 1 ? 1 : 0 });
  const num = (v, cls) => `<span class="xn${cls}">${n(v)}<u>kWh</u></span>`;
  const left = goal != null ? Math.max(0, goal - done) : null;
  const charging = m.p.state === "charging" && ev.w > 50;
  const hv = `<p class="hv"><span class="sr">${esc(t("bar.blind.done"))}</span>${num(done, "")}${kmOf(done) ? `<span class="km">+${kmOf(done).toLocaleString(lc)} km</span>` : ""}`
    + (goal != null ? `<span class="arr" aria-hidden="true">→</span><span class="sr">${esc(t("bar.goalDep"))}</span>${num(goal, " goal")}${kmOf(goal) ? `<span class="km">≈ ${kmOf(goal).toLocaleString(lc)} km</span>` : ""}` : "") + "</p>";
  const finish = left == null || left < 0.05 ? null : charging ? new Date(Date.now() + left / (ev.w / 1000) * 3.6e6).toISOString() : m.plan?.feasible ? m.plan.last_end : null;
  let depS = "";
  if (left != null && left < 0.05) depS = `<span class="ok">${esc(t("bar.done"))}</span>`;
  else if (finish) depS = esc(t("bar.ready", { at: m.tm(finish) }));
  const depB = nx ? t("bar.dep", { when: P._schedWhen(nx.at) }) : t("bar.noDep");
  const hero = `<div class="xhero">${hv}<p class="xwhen"><b>${esc(depB)}</b>${depS ? `<span>${depS}</span>` : ""}</p></div>`;
  const w = goal ? Math.max(0, Math.min(100, done / goal * 100)) : 0;
  const line = goal != null ? `<div class="cbar${charging ? " chg" : ""}"><div class="bg"><div class="fl" style="width:${w}%"></div>`
    + `<div class="pl${charging ? " mv" : ""}" style="left:${w}%;width:${100 - w}%"></div></div><span class="edge" style="left:${w}%"></span></div>` : "";
  const dis = m.admin ? "" : " disabled";
  // The goal without a level in kWh or in km, set right here.
  const k = inKm ? "bkm" : "bkwh", shown = inKm ? `${bkm.toLocaleString(lc)} km` : P._kwh(goal, 0);
  const units = `<span class="seg sm" role="group" aria-label="${esc(t("x.ed.unit"))}">${["kWh", "km"].map((u) => `<button type="button" data-sched="bu-${u}" aria-pressed="${(u === "km") === inKm}"${dis}>${u}</button>`).join("")}</span>`;
  const fine = ownGoal ? `<div class="xfine xbfine"><span>${esc(t("bar.blind.goal"))}</span><span class="xbf">${cons ? units : ""}<span class="xstep"><button type="button" data-sched="${k}--1" aria-label="${esc(t("x.amt.less"))}"${dis}>−</button>`
    + `<output aria-live="polite" aria-label="${esc(t("bar.blind.goal"))}">${esc(shown)}</output><button type="button" data-sched="${k}-1" aria-label="${esc(t("x.amt.more"))}"${dis}>+</button></span></span></div>` : "";
  const note = `<p class="xnote">${esc(other ? t("bar.blind.other", { name: ev.name }) : t("bar.blind.noSoc"))}</p>`;
  return `<div class="xbar">${hero}${line}${fine}${note}${coldNote(P, m)}</div>`;
}

// Whether the plan's head names its one window "from … to …" (planWhy below).
const namesSpan = (m) => !!m.plan?.feasible && m.wins.length === 1 && m.chosen !== "now" && !(m.plan.pv_kwh > 0.05 && m.plan.grid_kwh > 0.05);

// Why the car charges when it does, in one sentence, with the mean price and the saving.
function planWhy(P, m) {
  const { plan, nx, wins } = m;
  const end = plan.last_end ? m.tm(plan.last_end) : "";
  if (!plan.feasible) return { head: t("x.head.short", { when: P._schedWhen(nx.at), goal: pct(m.goal), reach: pct(m.reach(plan)) }) };
  const span = (w) => (w.start === 0 ? t("x.why.spanNow", { to: m.hm(w.to) }) : t("x.why.span", { from: m.tm(w.from), to: m.hm(w.to) }));
  const pv = plan.pv_kwh > 0.05, grid = plan.grid_kwh > 0.05, one = wins.length === 1;
  let head;
  if (!wins.length) head = t("x.res.cost", { at: end, goal: pct(m.goal), cost: P._money(plan.cost_eur) });
  else if (m.chosen === "now") head = t("x.why.now", { end });
  else if (pv && grid) head = t("x.why.mix", { end });
  else if (pv) head = one ? t("x.why.sun1", { span: span(wins[0]) }) : t("x.why.sun", { end });
  else if (m.fixed) head = one ? t("x.why.grid1", { span: span(wins[0]) }) : t("x.why.grid", { end });
  else head = one ? t("x.why.cheap1", { span: span(wins[0]) }) : t("x.why.cheap", { end });
  const parts = [];
  const g = plan.slots.reduce((a, x) => a + (x.grid_kwh || 0), 0);
  const avg = g > 0.05 ? plan.slots.reduce((a, x) => a + (x.grid_kwh || 0) * x.price, 0) / g : null;
  const now = P._data?.price;
  if (!m.fixed && avg != null) parts.push(now != null && now > avg + 0.005 ? t("x.why.avgVs", { avg: ctShort(avg, m.lc), now: ctShort(now, m.lc) }) : t("x.why.avg", { avg: ctShort(avg, m.lc) }));
  if (pv) parts.push(t("x.why.sunShare", { p: share(plan.pv_share) }));
  // Tight: the plan counts only on the sun a poor day brings.
  const cau = P._data?.ev?.schedule?.cautious;
  if (cau) parts.push(t("x.why.cautious", { p: share(cau.share) }));
  const alt = m.alts?.now;
  // "Off" charges nothing, so there is nothing it saves.
  const chip = m.chosen !== "now" && m.chosen !== "off" && alt && alt.cost_eur - plan.cost_eur >= 0.01 ? t("x.why.saves", { x: P._money(alt.cost_eur - plan.cost_eur) }) : "";
  return { head, sub: parts.join(" · "), chip };
}

// The charging right now. cmp: the short form; quiet: nothing where it only would say that it does not charge.
/** Where the car's power comes from right now: a bar, and below it each source with its power. */
export function srcBar(ev, kw) {
  const src = ev.src, w = ev.w || 0;
  if (!src) return "";
  const defs = [["pv", "p", "car.live.pv"], ["bat", "b", "car.live.bat"], ["grid", "g", "car.live.grid"]].filter(([k]) => src[k] > 0.005);
  return `<div class="xlsrc" role="img" aria-label="${esc(defs.map(([k, , l]) => `${t(l)} ${kw(w * src[k])}`).join(", "))}">${defs.map(([k, c]) => `<i class="${c}" style="width:${(src[k] * 100).toFixed(1)}%"></i>`).join("")}</div>`
    + `<div class="xlleg">${defs.map(([k, c, l]) => `<span><i class="${c}"></i>${esc(t(l))} ${esc(kw(w * src[k]))}</span>`).join("")}</div>`;
}

export function liveNow(P, ev, sc, m, cmp, quiet = false) {
  const p0 = m.p;
  // What happens right now, right under the sentence: charging with its power and where it comes from, or
  // waiting with the sun against its start threshold. The solar control's waits (before and after) as text.
  const sun = P._data.surplus_w, need = ev.min_pv_kw != null ? ev.min_pv_kw * 1000 : null;
  let live = "";
  if (p0.known && ev.connected !== false && sun != null && need != null && m.choice !== "off" && sc.auto && !sc.paused && !ev.charger?.foreign) {
    const cur = ev.sessions?.current, w = ev.w || 0, dl = ev.charger?.delays, solar = sc.now?.mode === "pv";
    const kw = (v) => `${(v / 1000).toLocaleString(m.lc, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kW`;
    const mmss = (sec) => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, "0")}`;
    const minTxt = (sec) => P._dur(Math.round(sec / 60));
    let wait = "", isRules = false;
    if (w > 100 && dl?.post != null) wait = t("car.live.post", { t: mmss(dl.post) });
    else if (w <= 100 && solar && dl?.pre != null) wait = t("car.live.pre", { t: mmss(dl.pre) });
    else if (w <= 100 && solar && dl && sun < need) wait = t("car.live.rules", { a: minTxt(dl.start), b: minTxt(dl.stop) }), isRules = true;
    const rules = isRules && cmp; // compact: the solar waits are explained behind the (i)
    const waitP = wait && !rules ? `<p class="xlmsg">${esc(wait)}</p>` : "";
    const cmpEnd = cmp ? `<span class="xlst">${esc(t("car.live.start", { need: kw(need) }))}${rules ? info(esc(wait), t("fc.car")) : ""}</span>` : "";
    if (w > 100) {
      const price = P._data.price, since = cur?.start ? m.hm(cur.start) : "";
      const sub = [cur?.kwh > 0 ? `${P._kwh(cur.kwh, 1)}${since ? ` ${t("car.live.since", { at: since })}` : ""}` : "", price != null ? ct(price, m.lc) : ""].filter(Boolean).join(" · ");
      const bar = srcBar(ev, kw);
      live = `<div class="xlv"><div class="xlbig"><b>${esc(kw(w))}</b><span>${esc(sub)}</span></div>${bar}${waitP}</div>`;
    } else {
      // The mark stands at the end of the bar: full means the surplus reaches where charging starts.
      const fill = Math.min(100, sun / need * 100), enough = solar && sun >= need;
      const from = !quiet && !enough && !wait && p0.pv_first ? `<p class="xlmsg">${esc(t("car.live.from", { when: whenText(p0.pv_first) }))}</p>` : "";
      // The wallbox lets it charge, the car takes nothing: said here, where "0 kW" stands, with a jump to the note under the tiles.
      const ch = ev.charger, stall = ch && !ch.dry && !ch.foreign && ch.stalled
        ? `<span class="xlwarn">${uiIcon("warn", 14)}<span>${esc(t("car.live.stalled"))}</span><button type="button" class="lnk" data-x="stallwhy" aria-controls="xstall">${esc(t("car.live.why"))}</button></span>` : "";
      // The threshold and the waits are those of "sun only": with another mode they would mislead.
      // Without any surplus the gauge would be an empty bar: the threshold then stands in the line itself.
      // The large "0 kW" only where it carries something: the stall warning next to it.
      const gauge = fill >= 1, start = esc(t("car.live.start", { need: kw(need) }));
      const state = stall ? `<b class="off">${esc(kw(0))}</b>${stall}` : gauge ? `<span>${esc(t(enough ? "car.live.starting" : "car.live.idle", { x: kw(sun) }))}</span>` : `<span>${esc(t("car.live.sun", { x: kw(sun) }))} · ${start}${rules ? " " + info(esc(wait), t("fc.car")) : ""}</span>`;
      live = !solar ? quiet && !stall ? "" : `<div class="xlv"><div class="xlbig"><b class="off">${esc(kw(0))}</b>${stall || `<span>${esc(t("car.live.none"))}</span>`}</div></div>`
        : `<div class="xlv"><div class="xlbig">${state}${gauge ? cmpEnd : ""}</div>`
        + (gauge ? `<div class="xlgauge"><i class="${enough ? "ok" : ""}" style="width:${fill.toFixed(1)}%"></i><u style="left:calc(100% - 2px)"></u></div>`
          + (cmp ? "" : `<div class="xlgl"><span>${esc(t("car.live.sun", { x: kw(sun) }))}</span><span>${start}</span></div>`) : "") + `${waitP}${from}</div>`;
    }
  }
  return live;
}

function viewB(P, ev, sc, m) {
  const { nx, plan, lc } = m;
  // 1. When: the next seven days, each with its departure.
  const q1 = departures(P, ev, sc, m);
  // 2. How full: a draft until applied, for this departure only.
  const g = P._xGoal ?? m.goal ?? 80;
  const km = (v) => (m.kmPer != null ? ` · ${Math.round(v * m.kmPer).toLocaleString(lc)} km` : "");
  const bar = carBar(P, ev, m) || blindBar(P, ev, m);
  const q2 = `<div class="xq"><div class="qh"><h4><label for="xq2">${esc(t("x.q2"))}</label></h4><output id="xq2o" for="xq2">${pct(g)}</output></div>`
    + `<input type="range" id="xq2" min="20" max="100" step="5" value="${g}"${nx && m.admin ? "" : " disabled"}>`
    + `<div class="xsl"><span>${esc(m.soc != null ? `${t("now")} ${pct(m.soc)}${km(m.soc)}` : "")}</span><span id="xq2k">${esc(km(g).replace(" · ", ""))}</span></div>`
    + `<button type="button" class="btn primary" data-x="goal" id="xq2b"${P._xGoal == null || bar ? " hidden" : ""}>${esc(t("x.q2apply"))}</button></div>`;
  // The goal slider only when the bar cannot be dragged (charge level unknown).
  // On top: the car and its charge with the goal, how to charge; then the tabs.
  // When it leaves stands in the plan tab. The goal slider only when the bar cannot be dragged.
  const how = `<div class="xsec xhow">${options(P, m)}</div>`;
  const st = statusParts(P, m, true);
  // The own car's level does not rise although the wallbox charges: maybe another car.
  const ohint = ev.other_hint && m.admin ? `<div class="xohint" role="status"><span>${esc(ev.other_hint === "plug" ? t("x.other.hintPlug", { name: ev.name }) : t("x.other.hint", { name: ev.name, kwh: P._kwh(ev.plug_kwh || 0, 1) }))}</span><button type="button" data-sched="other-1">${esc(t("x.other.yes"))}</button></div>` : "";
  const tab = carTab(P);

  // When it charges, right under the charge bar: the result in one line, what happens now, and the
  // coming hours as a chart or a strip (a choice of this device).
  let title = "", detail = "", chip = "", notes = "", data = null;
  const p0 = m.p;
  if (!p0.known) {
    // Charge level or battery size unknown: no line and no plan, only the way to fix it.
    detail = t("car.missing");
    if (m.admin) notes += `<div class="acts" style="margin-top:8px"><button type="button" class="btn" data-act="goto" data-tab="einstellungen">${uiIcon("gear", 18)}${esc(t("car.add"))}</button></div>`;
  } else if (plan) {
    const w = planWhy(P, m);
    title = esc(w.head); detail = w.sub || ""; chip = w.chip || ""; data = planRows(m);
    if (!st && ev.connected === false) notes += `<p class="xnote">${esc(t("sched.unplugged"))}</p>`;
    if (m.fixed && plan.pv_kwh > 0.05) notes += `<p class="xnote">${esc(t("x.feedNote"))}</p>`;
  } else if (!nx && m.chosen === "smart" && m.choice !== "single" && !p0.done && p0.pv_hours) {
    // No departure: when the sun is enough for the car, and the coming hours.
    const capEur = sc.settings?.price_cap;
    title = esc(p0.pv_covers ? t("x.free.sunFull", { when: whenText(p0.pv_first), goal: pct(m.goal ?? 80) }) : t("x.free.sun", { when: whenText(p0.pv_first), kwh: P._kwh(p0.pv_kwh, 1) }));
    const kmSun = m.kmPer && m.cap ? Math.round(Math.min(p0.pv_kwh, p0.need_kwh || p0.pv_kwh) * m.eta / m.cap * 100 * m.kmPer) : null;
    detail = [kmSun ? t("x.free.km", { km: kmSun.toLocaleString(lc) }) : "", capEur != null ? t("x.free.cap", { ct: ctShort(capEur, lc) }) : ""].filter(Boolean).join(" ");
    data = freeRows(P, m, ev);
  } else {
    const h = headline(P, m);
    // Compact: that no departure is planned stands above the bar already, so the box does not repeat it.
    title = P._carCompact && !nx ? "" : sentence(P, m, h.text, false); detail = P._carCompact ? "" : h.sub || ""; data = nx ? null : freeRows(P, m, ev);
    if (!nx && m.chosen === "smart" && m.choice !== "single" && p0.known && !p0.done && !p0.pv_hours) detail = [detail, noSunText(P, m, ev, data)].filter(Boolean).join(" ");
  }
  const live = liveNow(P, ev, sc, m, !!P._carCompact);
  let view = "", more = "";
  if (data) {
    const strip = P._fcStyle === "strip" || !!P._carCompact;
    planHover(P, m, data.rows, data.o);
    view = strip && !P._fcOpen ? planStrip(P, m, data.rows, data.o) : planChart(P, m, data.rows, data.o);
    if (strip) more = `<button type="button" class="xmore" data-x="fcmore" aria-expanded="${!!P._fcOpen}">${esc(t(P._fcOpen ? "fc.less" : "fc.more"))}${uiIcon("chev", 16)}</button>`;
  }
  // The status's head stays; what explains it is the detail, which a phone keeps behind the (i).
  const rest = [st?.sub ? esc(st.sub) : "", ...(st?.why || []).map(esc), detail ? esc(detail) : ""].filter(Boolean).join(" ");
  const lead = title || st;
  const now = [st ? `<b>${esc(st.head)}</b>` : "", rest ? (lead ? `<span class="xdet">${rest}</span>` : rest) : "", chip ? `<span class="xchipok">${esc(chip)}</span>` : ""].filter(Boolean).join(" ");
  const about = (lead && rest ? `<p class="xdetp">${rest}</p>` : "") + esc(t("sched.about"));
  // Nothing to say and nothing planned (the wallbox by hand, no departure): a phone leaves the box out, the note above explains.
  const bare = !now && !live && !notes;
  const fc = `<div class="xfc${bare ? " bare" : ""}"><div class="xfch">${title ? `<h2 class="xans">${title}</h2> ` : ""}<span role="status">${now}</span> ${info(about, t("fc.car"))}</div>`
    + live + view + notes + more + "</div>";
  const top = `<div class="xtop">${head(P, ev, sc, m, !!bar)}${bar}${ohint}${P._carCompact ? how : ""}${fc}${nx && !bar ? q2 : ""}${P._carCompact ? "" : how}${tabBar(P, m)}</div>`;
  let body;
  // The departures of the week are the plan tab.
  if (P._xFold) body = "";
  else if (tab === "plan") body = q1;
  else if (tab === "sess") body = history(P, ev, sc, m);
  else body = "";
  return `<div class="xbgrid">${top}<div id="xtp" role="tabpanel" aria-labelledby="xt-${tab}"${body ? "" : " hidden"}>${body}</div></div>`;
}

export const ctShort = (eur, lc) => `${((eur ?? 0) * 100).toLocaleString(lc, { maximumFractionDigits: 1 })} ct`;
export const ct = (eur, lc) => `${((eur ?? 0) * 100).toLocaleString(lc, { maximumFractionDigits: 1 })} ct/kWh`;

// Wall-clock time of a moment in Home Assistant's zone, "YYYY-MM-DDTHH:MM".
export function wall(P, iso) {
  const hm = new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: P._haTz() });
  return `${P._haDate(iso)}T${hm}`;
}


export function renderCarX(P, ev, sc) {
  const m = model(P, ev, sc);
  return viewB(P, ev, sc, m);
}

export const CARX_STYLE = `
.car.x .carcols>#sched{display:none}
.car.x .carcols{display:block;margin-top:4px}
.car.x .carcols>.carset{border-top:0}
.xans{margin:16px 0 0;font-size:clamp(19px,2.1vw,25px);line-height:1.3;font-weight:700;max-width:60ch}
.xans em{font-style:normal;white-space:nowrap}
.xsub{margin:6px 0 0;color:var(--mute);font-size:14px;max-width:80ch}
.xchip{display:inline-flex;align-items:center;gap:2px;margin:0 1px;padding:0 6px 0 9px;font:inherit;line-height:1.35;border-radius:8px;cursor:pointer;white-space:nowrap;vertical-align:baseline;
  color:color-mix(in srgb,var(--ev) 55%,var(--ink));background:color-mix(in srgb,var(--ev) 12%,var(--surface));border:1px solid color-mix(in srgb,var(--ev) 38%,transparent)}
.xchip svg{flex:none;opacity:.75}.xchip[aria-expanded=true] svg{transform:rotate(180deg)}
.xchip:hover{background:color-mix(in srgb,var(--ev) 20%,var(--surface))}
.xtl{margin-top:6px}
.xbar:has(+.xfc){padding-bottom:0}
.xfc{margin-top:8px;padding:7px 14px 6px;border-radius:12px;background:color-mix(in srgb,var(--ev) 6%,var(--surface));border:1px solid color-mix(in srgb,var(--ev) 22%,var(--rule))}
.xfch{font-size:14px;line-height:1.5;color:var(--mute)}.xfch .xans{display:inline;margin:0;font-size:inherit;color:var(--ink)}.xfch b{color:var(--ink);font-weight:600}
.xfch>.info{display:inline-block;margin-block:0;vertical-align:middle}
.xmore{display:inline-flex;align-items:center;gap:2px;float:right;margin-left:12px;padding:2px 0;border:0;background:none;font:600 13px var(--sans);color:var(--accent);cursor:pointer;white-space:nowrap}
.xmore[aria-expanded=true] svg{transform:rotate(180deg)}
.xwl,.xsax{position:relative;height:16px;font:600 11px/16px var(--sans);font-variant-numeric:tabular-nums}
.xwl span,.xsax span{position:absolute;top:0;white-space:nowrap}
.xwl .pv,.xsax .pv{color:color-mix(in srgb,var(--pv) 60%,var(--ink))}.xwl .grid,.xsax .grid{color:color-mix(in srgb,var(--grid) 70%,var(--ink))}
.xstrip{margin-top:8px}.xstrip.none{display:none}
.xsbar{position:relative;height:14px;border-radius:7px;background:var(--surface-alt);overflow:hidden}
.xsbar i{position:absolute;top:0;bottom:0}.xsbar i.pv{background:var(--pv)}.xsbar i.grid{background:var(--grid)}
.xsax{margin-top:2px}.xsax em,.xsax b{position:absolute;top:0;font-style:normal;font-weight:400;color:var(--mute)}.xsax em{left:0}.xsax b{right:0;font-weight:600;color:var(--ink)}
.xplot{position:relative;height:72px;border-bottom:1px solid var(--rule-strong)}
.xnight{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--ink) 4%,transparent)}
.xchgb{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--ev) 13%,transparent);box-shadow:inset 2px 0 0 color-mix(in srgb,var(--ev) 55%,transparent),inset -2px 0 0 color-mix(in srgb,var(--ev) 55%,transparent)}
.xsunf{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}.xsunf path{fill:color-mix(in srgb,var(--pv) 20%,transparent)}
.xsunf.strong path{fill:color-mix(in srgb,var(--pv) 36%,transparent);stroke:var(--pv);stroke-width:1.5;vector-effect:non-scaling-stroke}
.xcheap{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--ok) 14%,transparent)}
.xthr{position:absolute;left:0;right:0;border-top:1.5px dashed color-mix(in srgb,var(--ink) 70%,transparent);pointer-events:none}.xthr em{position:absolute;left:4px;bottom:3px;font:600 11px/1 var(--sans);font-style:normal;color:var(--mute)}
.xpv.pk{color:color-mix(in srgb,var(--pv) 55%,var(--ink))}
.xbars{position:absolute;inset:0;display:flex;align-items:flex-end;gap:2px}
.xb{position:relative;flex:1;min-width:0;height:100%}
.xb .ch{position:absolute;inset:0;display:flex;flex-direction:column-reverse}
.xb .ch i{display:block;flex:none;border-radius:0}.xb .ch i:last-child{border-radius:3px 3px 0 0}
.xprice{position:absolute;inset:0;width:100%;height:100%;overflow:visible;pointer-events:none}
.xprice path{fill:none;stroke:var(--ink);stroke-width:1.6;stroke-linejoin:round;opacity:.72}
.xprice path.cap{stroke:var(--warnc);stroke-width:1.5;stroke-dasharray:5 4;opacity:1}
.xpv{position:absolute;transform:translate(-50%,calc(-100% - 4px));font:600 11px/1 var(--sans);white-space:nowrap;pointer-events:none;color:var(--mute);background:color-mix(in srgb,var(--surface) 80%,transparent);padding:1px 2px;border-radius:3px;font-variant-numeric:tabular-nums}
.xpv.lo{color:var(--ok)}.xpv.cap{color:var(--warnc)}
.xpv.s{transform:translate(-4px,calc(-100% - 4px))}.xpv.e{transform:translate(calc(-100% + 4px),calc(-100% - 4px))}
.xsoc{position:absolute;inset:0;width:100%;height:100%;overflow:visible;pointer-events:none}
.xsoc polyline{fill:none;stroke:var(--ev);stroke-width:2;stroke-linejoin:round}
.xl{position:absolute;margin-bottom:6px;font:600 11px/1 var(--sans);color:var(--ink);background:var(--surface);border:1px solid var(--rule-strong);padding:2px 4px;border-radius:4px;pointer-events:none;white-space:nowrap;font-variant-numeric:tabular-nums}
.xl.m{transform:translateX(-50%)}.xl.e{transform:translateX(calc(-100% - 4px));background:color-mix(in srgb,var(--ev) 70%,#000);border-color:transparent;color:#fff}
.xdep{position:absolute;right:4px;top:2px;z-index:1;padding:2px 7px;border-radius:5px;background:var(--ink);color:var(--surface);font-size:12px;font-weight:600;white-space:nowrap}
.xplot.dep::after{content:"";position:absolute;right:0;top:-4px;bottom:0;border-right:2px dashed var(--ink)}
.xplot::before{content:"";position:absolute;left:0;top:-4px;bottom:0;width:2px;background:var(--ink);z-index:1}
.xax{position:relative;height:16px;margin-top:2px;font:12px var(--sans);color:var(--mute);font-variant-numeric:tabular-nums}
.xax span{position:absolute;white-space:nowrap}
.xwhy{margin:4px 0 0;font-size:14px;color:var(--mute)}
.xchipok{display:inline-block;margin-left:4px;padding:1px 9px;border-radius:99px;font-size:13px;font-weight:600;background:color-mix(in srgb,var(--ok) 12%,var(--surface));color:var(--ok);white-space:nowrap}
.xdeps .qh{display:flex;align-items:center;justify-content:space-between;gap:8px}
.xdeps .chip.sm{min-height:30px;padding:0 12px;font-size:13px}
.xdays{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px;margin-top:4px}
.xrestl{margin:2px 0 0;font-size:14px;color:var(--mute)}
.xdsw{display:inline-flex;align-items:center;gap:10px;min-height:36px;margin:-4px -8px -4px 0;padding:0 8px;border:0;border-radius:10px;background:none;color:var(--mute);font:inherit;font-size:14px;cursor:pointer;white-space:nowrap}
.xdsw:hover:not(:disabled){background:var(--surface-alt);color:var(--ink)}.xdsw:focus-visible{outline:2px solid var(--ev);outline-offset:-2px}.xdsw:disabled{cursor:default;opacity:.6}
.calm{display:inline-block;width:6px;height:6px;border-radius:50%;border:1.5px solid var(--accent);box-sizing:border-box;flex:none}
.xday em.xcal2{display:inline-flex;align-items:center;gap:3px;min-height:0;font:500 11px var(--sans);color:var(--mute);font-variant-numeric:tabular-nums}
.xlegend span{display:inline-flex;align-items:center;gap:6px}.xlegend{flex-wrap:wrap;column-gap:16px}
.xday{position:relative;display:flex;flex-direction:column;align-items:center;gap:1px;width:100%;min-width:0;padding:7px 2px 6px;border:1px solid var(--card-line,var(--rule));border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;cursor:pointer}
.xday small{font-size:12px;color:var(--mute);white-space:nowrap;display:inline-flex;align-items:center;gap:3px}
.xday small span:first-child{font-weight:600;color:var(--ink)}
.xday b{font:600 14px var(--sans);font-variant-numeric:tabular-nums}
.xday em{font-style:normal;font-size:12px;color:var(--mute);white-space:nowrap;min-height:1.45em}
.xday em.full{color:var(--ev-ink);font-weight:600}.xday em.full::after{content:"";display:inline-block;width:4px;height:4px;margin-left:2px;vertical-align:middle;border-radius:50%;background:currentColor}
.xday .dt2{display:none}
.xday.none{background:none;border-style:dashed}
.xday.none b{font:500 13px var(--sans);color:var(--faint,var(--mute))}
.xday.none:hover:not(:disabled){border-style:solid;border-color:var(--rule-strong)}
.xday.past{opacity:.6}
.xday[data-next]::after{content:attr(data-next);position:absolute;top:-8px;left:50%;transform:translateX(-50%);padding:0 6px;border-radius:99px;background:var(--ev);color:#fff;font-size:10px;font-weight:600;line-height:16px;white-space:nowrap}
.xday[aria-pressed=true]{border:2px solid var(--ev);background:color-mix(in srgb,var(--ev) 8%,var(--surface));padding:6px 1px 5px}
.xday:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.owndot{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--warnc);flex:none}
.xlegend{display:flex;align-items:center;gap:6px;margin:8px 0 0;font-size:12px;color:var(--mute)}
.xq .xed .xedh h4{display:block;margin:0;font-size:15px}
.xedh{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 14px;margin-bottom:10px}
.xedh .seg{margin:0 0 0 auto}
.xtrip{display:inline-flex;align-items:center;gap:9px;min-height:36px;padding:0 6px;margin-left:6px;border:0;border-radius:8px;background:none;color:var(--ink);font:600 14px var(--sans);cursor:pointer}.xtrip:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.xtrip:disabled{cursor:default;opacity:.6}
.xmem{flex-basis:100%;margin:0;font-size:14px;color:var(--mute)}.xmem b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
@media (max-width:600px){.xedh .xtrip{margin-left:auto;min-height:44px}.xedh .seg{display:flex;width:100%;margin:0}.xedh .seg button{flex:1;justify-content:center}}
.xedf{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:10px 0 0;padding-top:10px;border-top:1px solid var(--tline);font-size:13px;color:var(--mute)}
.xed .lnk{background:none;border:0;padding:0;font:inherit;color:var(--accent);font-weight:600;cursor:pointer;text-decoration:underline}
.xed{--tint:color-mix(in srgb,var(--ev) 8%,var(--surface));--tline:color-mix(in srgb,var(--ev) 28%,var(--rule));position:relative;display:flex;flex-wrap:wrap;align-items:center;gap:10px 28px;margin-top:12px;padding:12px 14px;border-radius:12px;border:1px solid var(--tline);background:var(--tint)}
.xed::before{content:"";position:absolute;top:-6px;left:calc((var(--i) + .5) / var(--n) * 100%);width:10px;height:10px;transform:translateX(-50%) rotate(45deg);background:var(--tint);border-left:1px solid var(--tline);border-top:1px solid var(--tline)}
.xed>.xedh,.xed>.xedf{flex-basis:100%}
.xed h4{margin:0 0 4px;font-size:15px}.xq .xed h4{display:none}
.xrow{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;align-items:center}
.xed .xrow{margin-top:0;gap:8px;flex-wrap:nowrap;align-items:flex-start;min-width:0}
.xrl{flex:none;min-width:52px;font-size:13px;font-weight:400;color:var(--mute);line-height:30px}
.xpicks{display:flex;flex-wrap:wrap;gap:4px;min-width:0}
.xpick{font:inherit;font-size:14px;min-height:34px;padding:0 12px;border-radius:9px;border:1px solid var(--rule-strong);background:var(--surface);color:var(--ink);cursor:pointer}
.xed .xpick{font-size:13px;min-height:30px;padding:0 9px;border-radius:8px}
.xpick.mono{font-family:var(--sans);font-weight:600;font-variant-numeric:tabular-nums}
.xpick:not(.mono){color:var(--mute)}
.xpick[aria-pressed=true]{border:2px solid var(--ev);padding:0 8px;color:var(--ok);font-weight:600}
.xrow input[type=time]{font:600 13px var(--sans);min-height:30px;padding:0 8px;border-radius:8px;border:1px solid var(--rule-strong);background:var(--surface);color:var(--ink);font-variant-numeric:tabular-nums}
.xgoal label{font-size:13px;font-weight:600;color:var(--mute);min-width:40px}
.xed .xgoal{align-items:center;flex-wrap:wrap;gap:8px 10px;width:420px;max-width:100%}
.xgoal output{min-width:8ch}
.xgoal input{flex:1;min-width:120px;accent-color:var(--ev);height:30px}
.xgoal output,.xq output{font:600 15px var(--sans);min-width:4.5ch;text-align:right;font-variant-numeric:tabular-nums}
.xed .acts{margin-top:12px}
.car.x.vb .xtop{padding-bottom:0}
.btn.sm{min-height:32px;padding:4px 12px;font-size:14px}
.xbar{padding:0 0 12px}
.carh .cst.pill{display:inline-flex;align-items:center;gap:7px;width:max-content;max-width:100%;margin-top:4px;padding:3px 11px;border-radius:99px;background:var(--surface-alt);font-size:13px;font-weight:600;color:var(--mute)}
.carh .cst.pill i{flex:none;width:7px;height:7px;border-radius:50%;background:currentColor;opacity:.7}
.carn:has(>.cst.pill){display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px}.carn:has(>.cst.pill) h3{margin-right:4px}.carn:has(>.cst.pill) h3{flex:0 1 auto}.carn:has(>.cst.pill) .csrc{flex-basis:100%;margin-top:0}.carh .cst.pill{margin-top:0}
.carh .cst.pill.plug{color:var(--ink)}.carh .cst.pill.plug i{background:var(--ev);opacity:1}
.carh .cst.pill.on{background:color-mix(in srgb,var(--ev) 14%,var(--surface));color:color-mix(in srgb,var(--ev) 72%,var(--ink))}
.carh .cst.pill.on i{opacity:1;animation:xpulse 1.6s ease-in-out infinite}
.xhero{display:flex;flex-wrap:wrap;align-items:last baseline;justify-content:space-between;gap:8px 24px;margin:6px 14px 12px}
.xhero p{margin:0}
.xhero .hv{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px}
.xhero .xn{font:600 29px/1 var(--sans);letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.xhero .xn u{text-decoration:none;font-size:17px;margin-left:2px;color:var(--mute)}
.xhero .xn.goal{color:color-mix(in srgb,var(--ev) 72%,var(--ink))}.xhero .xn.warn{color:var(--warnc)}
.xhero .xn.draft{text-decoration:underline dotted 2px;text-underline-offset:6px}
.xhero .apx{font:600 20px/1 var(--sans);color:var(--mute);margin-right:-6px;font-variant-numeric:tabular-nums}
.xhero .km{font-size:14px;color:var(--mute)}
.xhero .arr{margin:0 2px;font-size:19px;line-height:1;color:var(--faint);transform:translateY(-3px)}
.xwhen{display:flex;flex-direction:column;align-items:flex-end;text-align:right}
.xwhen b{font-size:15px;font-weight:600}.xwhen span{font-size:13px;color:var(--mute)}
.xwhen .ok{color:var(--ok);font-weight:600}.xwhen .bad{color:var(--warnc);font-weight:600}
.cbar{position:relative;height:18px;margin:8px 14px 12px}
.cbar.marks{margin-bottom:34px}.cbar.two{margin-bottom:52px}
.xbar:has(.lb.plus) .cbar{margin-top:30px}
.cbar.drag{touch-action:none;cursor:pointer}
.cbar .bg{position:absolute;inset:0;overflow:hidden;border-radius:9px;background:var(--surface-alt);box-shadow:inset 0 1px 2px rgba(0,0,0,.09)}
.cbar .cap{position:absolute;top:0;bottom:0;right:0;background:repeating-linear-gradient(135deg,transparent 0 5px,color-mix(in srgb,var(--ink) 9%,transparent) 5px 7px)}
.cbar .fl{position:absolute;left:0;top:0;bottom:0;background:linear-gradient(90deg,color-mix(in srgb,var(--ev) 78%,#0b3d17),var(--ev))}
.cbar .ses{position:absolute;top:0;bottom:0;background:linear-gradient(90deg,color-mix(in srgb,var(--ev) 62%,#fff),var(--ev));box-shadow:inset 0 0 0 1px rgba(255,255,255,.25)}
.cbar .ses.sun{background:linear-gradient(90deg,color-mix(in srgb,var(--pv) 55%,#fff),var(--pv))}
.cbar .pl{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--ev) 28%,var(--surface))}
.cbar .pl.mv{background:repeating-linear-gradient(110deg,color-mix(in srgb,var(--ev) 20%,var(--surface)) 0 10px,color-mix(in srgb,var(--ev) 42%,var(--surface)) 10px 20px);background-size:200% 100%;animation:xflow 1.2s linear infinite}
.cbar .pl.over{background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--warnc) 38%,var(--surface)) 0 4px,transparent 4px 7px);animation:none}
.cbar .edge{position:absolute;top:50%;width:4px;height:26px;margin:-13px 0 0 -2px;border-radius:2px;background:var(--ink);z-index:1}
.cbar.chg .edge{background:#fff;box-shadow:0 0 0 2px var(--ev),0 0 10px 2px color-mix(in srgb,var(--ev) 55%,transparent);animation:xglow 1.6s ease-in-out infinite}
.cbar .tick{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;border-radius:1px;background:var(--ink);opacity:.4;z-index:1}
.cbar .tick.min{background:none;border-left:2px dotted var(--ink);opacity:.45}
.cbar .tick.warn{background:var(--warnc);opacity:1}.cbar .tick.min.warn{background:none;border-left-color:var(--warnc)}
.cbar .lb{position:absolute;white-space:nowrap;font-size:12px;line-height:1.2;color:var(--mute);transform:translateX(-50%)}
.cbar .lb.tk{top:calc(100% + 9px);display:inline-flex;align-items:center;gap:4px}.cbar .lb.tk svg{flex:none}
.cbar .lb.l2{top:calc(100% + 28px)}
.cbar .lb.e{transform:translateX(-100%)}.cbar .lb.s{transform:none}
.cbar .lb.warn{color:var(--warnc);font-weight:600}
.cbar .lb.plus{bottom:calc(100% + 7px);font:600 12px var(--sans);color:color-mix(in srgb,var(--ev) 72%,var(--ink));font-variant-numeric:tabular-nums}
.cbar .lb.plus.sun{color:color-mix(in srgb,var(--pv) 65%,var(--ink))}
.cbar .hd{position:absolute;top:50%;width:28px;height:28px;margin:-14px 0 0 -14px;border-radius:50%;background:var(--surface);border:3px solid var(--ev);box-shadow:0 2px 6px rgba(0,0,0,.2);z-index:2;display:grid;place-items:center}
.cbar .hd::after{content:"";width:8px;height:10px;background:linear-gradient(90deg,var(--ev) 0 2px,transparent 2px 3px,var(--ev) 3px 5px,transparent 5px 6px,var(--ev) 6px 8px);opacity:.75}
.cbar .hd.ro{width:20px;height:20px;margin:-10px 0 0 -10px}.cbar .hd.ro::after{display:none}
.cbar .hd.warn{border-color:var(--warnc)}.cbar .hd.warn::after{background:linear-gradient(90deg,var(--warnc) 0 2px,transparent 2px 3px,var(--warnc) 3px 5px,transparent 5px 6px,var(--warnc) 6px 8px)}
.cbar .bub{display:none;position:absolute;bottom:calc(100% + 11px);left:50%;transform:translateX(-50%);padding:4px 9px;border-radius:8px;background:var(--ink);color:var(--surface);font:600 13px/1.3 var(--sans);white-space:nowrap;font-variant-numeric:tabular-nums;pointer-events:none;box-shadow:0 4px 12px rgba(0,0,0,.25)}
.cbar .bub.s{left:0;transform:none}.cbar .bub.e{left:auto;right:0;transform:none}
.cbar .gh.held .bub,.cbar .gh.draft:focus-visible .bub{display:block}
.cbar .gh{cursor:grab}.cbar .gh:active{cursor:grabbing}
.cbar .gh:focus-visible{outline:3px solid color-mix(in srgb,var(--ev) 50%,transparent);outline-offset:2px}
.cbar .gh.draft{background:var(--ev)}.cbar .gh.draft::after{background:linear-gradient(90deg,#fff 0 2px,transparent 2px 3px,#fff 3px 5px,transparent 5px 6px,#fff 6px 8px)}
.xf{display:inline-flex;align-items:baseline;gap:5px;padding:3px 11px;border:1px solid var(--rule);border-radius:99px;font-size:13px;color:var(--mute);white-space:nowrap}
.xf b{font:600 13px var(--sans);font-variant-numeric:tabular-nums;color:var(--ink)}.xf em{font-style:normal;font-size:12px}
.xf.sun b{color:color-mix(in srgb,var(--pv) 65%,var(--ink))}
.xfh{display:contents}.xfb{display:none}
@media (max-width:600px){.xfh{display:none}.xfb{display:flex;flex-wrap:wrap;gap:4px 14px;margin:10px 0 0}.xfb .xf{padding:0;border:0}}
.xbhint{margin:8px 14px 0;font-size:12px;color:var(--faint);text-align:right}
.xwarnb{margin:10px 0 0;padding:8px 12px;border-radius:10px;font-size:13px;background:color-mix(in srgb,var(--warnc) 10%,var(--surface));border:1px solid color-mix(in srgb,var(--warnc) 35%,var(--rule))}
@keyframes xflow{from{background-position:0 0}to{background-position:-40px 0}}
@keyframes xglow{0%,100%{box-shadow:0 0 0 2px var(--ev),0 0 6px 1px color-mix(in srgb,var(--ev) 40%,transparent)}50%{box-shadow:0 0 0 2px var(--ev),0 0 16px 5px color-mix(in srgb,var(--ev) 62%,transparent)}}
@keyframes xpulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(.7)}}
@media (prefers-reduced-motion:reduce){.cbar .pl.mv,.cbar.chg .edge,.carh .cst.pill.on i{animation:none}}
@media (max-width:600px){.carh{align-items:flex-start}.xhero .xn{font-size:21px}.xhero .xn u{font-size:13px}.xhero .km{font-size:12.5px}.xhero .arr{font-size:16px}.xwhen{align-items:flex-start;text-align:left;width:100%}.xbhint{text-align:left}}
.xlv{margin:10px 0 4px}
.xlbig{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}.xlbig span.xlwarn{display:inline-flex;align-items:center;gap:4px 6px;font-weight:600;color:var(--ink);white-space:nowrap}.xlbig .xlwarn span{color:inherit;font-size:inherit}.xlbig span .info{margin-block:-8px;vertical-align:middle}.xlwarn svg{color:var(--warnc);flex:none;align-self:center}.xlbig .lnk{background:none;border:0;padding:6px 2px;margin:-6px 0;font:inherit;font-size:13px;font-weight:600;color:var(--accent);cursor:pointer;text-decoration:underline}.xlbig b.off{color:var(--mute);font-weight:600}.xlbig b{font-size:24px;font-variant-numeric:tabular-nums}.xlbig span{font-size:13px;color:var(--mute)}
@media (max-width:600px){.xlbig b{font-size:20px}.xlbig span{font-size:12px}}
.xlsrc{display:flex;height:12px;margin-top:8px;border-radius:6px;overflow:hidden;background:var(--surface-alt)}
.xlsrc i,.xlleg i{display:block}.xlsrc i.p,.xlleg i.p{background:var(--pv)}.xlsrc i.b,.xlleg i.b{background:var(--bat)}.xlsrc i.g,.xlleg i.g{background:var(--grid)}
.xlleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:12px;color:var(--mute);font-variant-numeric:tabular-nums}
.xlleg span{display:inline-flex;align-items:center;gap:5px}.xlleg i{width:8px;height:8px;border-radius:2px}
.xlgauge{position:relative;height:12px;border-radius:6px;background:var(--surface-alt)}.xlgauge i{position:absolute;left:0;top:0;bottom:0;border-radius:6px;background:color-mix(in srgb,var(--mute) 45%,var(--surface-alt))}.xlgauge i.ok{background:var(--ev)}
.xlgauge u{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink);text-decoration:none}
.xlgl{display:flex;justify-content:space-between;gap:10px;margin-top:4px;font-size:12px;color:var(--mute);font-variant-numeric:tabular-nums}
.xlmsg{margin:6px 0 0;font-size:13px;color:var(--mute)}
.xnote.warn{color:var(--warnc);font-weight:600}
.xnote{display:flex;align-items:center;gap:6px;margin:8px 0 0;font-size:13px;color:var(--mute)}.xnote.sun svg{flex:none;color:var(--pv)}.xnote.sun.low svg{opacity:.45}
.xq{padding:14px 0;border-bottom:1px solid var(--rule)}.xq:last-child{border-bottom:0}
.xq .autob{margin:0}
.qh{display:flex;align-items:center;gap:10px;margin-bottom:10px}.qh h4{flex:1;margin:0;font-size:15px}
.qn{flex:none;width:24px;height:24px;border-radius:50%;background:var(--accent);color:var(--surface);display:grid;place-items:center;font-size:13px;font-weight:600}
.xq .chips{display:flex;flex-direction:row;flex-wrap:wrap;gap:6px}.xq .chips .chip{flex:none;width:auto}
.xq .chip[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:var(--surface)}
.xq input[type=range]{width:100%;accent-color:var(--ev);height:34px}
.xsl{display:flex;justify-content:space-between;font-size:13px;color:var(--mute)}
.xq #xq2b{margin-top:10px}
.xq .lnk{background:none;border:0;padding:0;font:inherit;color:var(--accent);font-weight:600;cursor:pointer;text-decoration:underline}
@media (pointer:coarse){.xpick,.xchip,.xmode,.xtab{min-height:44px}}
/* Mode tiles: icon in a rounded square, name, what it does (the chosen one: what happens now),
   a check at the top right, the options at the foot on the same height in every tile */
.xmodes{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:12px;margin:6px 0 0;align-items:stretch}
.xmode{--hue:var(--ev);position:relative;display:flex;flex-direction:column;min-width:0;border-radius:18px;border:1px solid var(--rule);background:var(--surface);box-shadow:0 1px 2px color-mix(in srgb,var(--ink) 5%,transparent);transition:border-color .15s,box-shadow .15s,background-color .15s}
.xmode.off{--hue:var(--ink)}
.xmb{display:flex;gap:12px;align-items:center;width:100%;min-height:74px;padding:16px 44px 14px 16px;border:0;border-radius:17px;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.xmode .ic{flex:none;display:grid;place-items:center;width:42px;height:42px;border-radius:13px;background:var(--surface-alt);color:var(--mute);transition:background-color .15s,color .15s}
.xnm{display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-width:0;flex:1}
.xmode b{max-width:100%;font-size:16px;font-weight:650;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xmode .ln{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 8px;min-width:0;line-height:1.35}
.xmode .v{font:600 14px var(--sans);font-variant-numeric:tabular-nums}
.xmode small{font-size:13px;color:var(--mute)}.xmode small.warn{color:var(--warnc)}.xmode small.good{color:var(--ok);font-weight:600}

.xrd{position:absolute;top:14px;right:14px;display:grid;place-items:center;width:20px;height:20px;border-radius:50%;border:1.5px solid var(--rule-strong);background:var(--surface);color:transparent;pointer-events:none}
.xrd svg{stroke-width:3}
.xmode:has(.xmb:hover:not(:disabled)):not(.on){border-color:var(--rule-strong);box-shadow:0 2px 10px color-mix(in srgb,var(--ink) 7%,transparent)}
.xmb:focus-visible{outline:3px solid color-mix(in srgb,var(--hue) 45%,transparent);outline-offset:2px}
.xmode.on{border-color:color-mix(in srgb,var(--hue) 70%,var(--surface));background:linear-gradient(160deg,color-mix(in srgb,var(--hue) 11%,var(--surface)),var(--surface) 70%);box-shadow:0 0 0 1px color-mix(in srgb,var(--hue) 70%,var(--surface)),0 8px 22px -10px color-mix(in srgb,var(--hue) 45%,transparent)}
.xmode.off.on{background:linear-gradient(160deg,color-mix(in srgb,var(--ink) 7%,var(--surface)),var(--surface) 70%)}
.xmode.on .ic{background:var(--hue);color:var(--surface);box-shadow:0 4px 10px -4px var(--hue)}
.xmode.on .xrd{border-color:var(--hue);background:var(--hue);color:var(--surface)}
.xmb:disabled{cursor:default}.xmode:has(.xmb:disabled):not(.on){opacity:.6}
.xdot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--ev);animation:xpulse 2s infinite}
.xdot.grid{background:var(--grid);animation-name:xpulseg}.xdot.wait{background:var(--pv);animation:none}.xdot.idle{background:var(--mute);animation:none}
@keyframes xpulse{0%{box-shadow:0 0 0 0 color-mix(in srgb,var(--ev) 45%,transparent)}70%,100%{box-shadow:0 0 0 6px transparent}}
@keyframes xpulseg{0%{box-shadow:0 0 0 0 color-mix(in srgb,var(--grid) 45%,transparent)}70%,100%{box-shadow:0 0 0 6px transparent}}
@media (prefers-reduced-motion:reduce){.xdot{animation:none}}
.xopts{--hue:var(--ev);display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px 10px;margin:10px 0 0;padding:10px;border-radius:14px;background:color-mix(in srgb,var(--hue) 6%,var(--surface));border:1px solid color-mix(in srgb,var(--hue) 18%,var(--rule))}
.xopg{flex:1 1 240px;min-width:0;border-radius:12px;background:color-mix(in srgb,var(--hue) 12%,var(--surface))}.xopg>.xsw{background:none}
.xopg>.xfine{flex-wrap:nowrap;padding:3px 3px 3px 12px;border:0;background:none}.xopg>.xfine>.xstep{flex:none}
.xsw{display:flex;padding:3px;border-radius:12px;background:color-mix(in srgb,var(--ink) 8%,var(--surface))}
.xsw button{flex:1 1 0;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:34px;padding:4px 8px;border:0;border-radius:9px;background:none;font:inherit;font-size:13px;line-height:1.25;color:var(--mute);text-align:center;cursor:pointer}
.xsw button>span{display:inline-flex;align-items:center;gap:5px;max-width:100%;white-space:nowrap}
.xsw button svg{flex:none}.xsw.n3{gap:2px}.xsw.n3 button{padding:4px 2px}.xsw.n3 button>span{overflow:hidden;text-overflow:ellipsis}.xsw.n3 button>span svg{display:none}.xsw button small{max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xsw button:hover:not(:disabled){color:var(--ink)}
.xsw button[aria-pressed=true]{background:var(--surface);color:var(--ink);font-weight:600;box-shadow:0 0 0 1px color-mix(in srgb,var(--ink) 16%,transparent),0 1px 3px color-mix(in srgb,var(--ink) 14%,transparent)}
.xsw button small{font:500 12px var(--sans);color:var(--mute);font-variant-numeric:tabular-nums}
.xsw button[aria-pressed=true] small{color:var(--ok)}
.xsw small .xmore{display:inline-flex;vertical-align:-1px;margin-left:3px;color:var(--faint)}.xsw small .xmore.up svg{transform:rotate(180deg)}
.xbfine{margin:0 14px 8px}.xbf{display:inline-flex;align-items:center;gap:8px}
.xohint{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:10px 0 0;padding:10px 12px;border-radius:12px;background:color-mix(in srgb,var(--warnc) 10%,var(--surface));border:1px solid color-mix(in srgb,var(--warnc) 35%,var(--rule));font-size:13px;line-height:1.4}
.xohint>span{flex:1 1 260px}.xohint button{padding:5px 12px;border-radius:9px;border:1px solid var(--rule-strong);background:var(--surface);font:inherit;font-weight:600;color:var(--ink);cursor:pointer}
.xcold{display:flex;align-items:flex-start;gap:6px}.xcold svg{flex:none;margin-top:2px;color:var(--accent)}
.xother{margin-left:10px;padding:2px 0;border:0;background:none;font-family:inherit;font-size:13px;font-weight:500;line-height:1.5;color:var(--mute);text-decoration:underline;text-decoration-color:color-mix(in srgb,var(--mute) 45%,transparent);text-underline-offset:3px;cursor:pointer;vertical-align:2px}
.xother:hover{color:var(--ink);text-decoration-color:currentColor}.xother[aria-pressed=true]{color:var(--accent)}.xother:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.xfine.fresh{animation:xfine .18s ease-out}@keyframes xfine{from{opacity:0;transform:translateY(-4px)}}@media (prefers-reduced-motion:reduce){.xfine.fresh{animation:none}}
.xfine{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 10px;padding:5px 6px 5px 10px;border-radius:10px;background:var(--surface);border:1px solid var(--rule)}
.xfine>span:first-child{font-size:12.5px;color:var(--mute)}
.xstep{display:inline-flex;align-items:center;border:1px solid var(--rule-strong);border-radius:9px;overflow:hidden;background:var(--surface)}
.xstep button{width:32px;height:32px;display:grid;place-items:center;border:0;background:none;font:inherit;font-size:17px;color:var(--mute);cursor:pointer}
.xstep button:hover:not(:disabled){background:color-mix(in srgb,var(--ink) 6%,transparent);color:var(--ink)}
.xstep output{min-width:58px;text-align:center;font:600 14px var(--sans);font-variant-numeric:tabular-nums}
.xsw button:disabled{cursor:default}
.xsw button:focus-visible{outline:2px solid var(--ev);outline-offset:1px}
@media (pointer:coarse){.xsw button{min-height:40px}}
/* On a phone the three ways stand side by side as compact buttons; only the chosen one's options open below them. */
@media (max-width:600px){.xmodes{gap:8px}.xmode{display:contents}
.xmb{flex-direction:column;justify-content:center;gap:6px;min-height:84px;padding:10px 4px;border:1px solid var(--rule);border-radius:14px;background:var(--surface);text-align:center}
.xnm{align-items:center;flex:none;max-width:100%}.xmode b{font-size:13px}.xmode .ln{justify-content:center}.xmode .ln small,.xrd{display:none}.xmode .v{font-size:12px;color:var(--mute)}
.xmode .ic{width:30px;height:30px;border-radius:10px}.xmode .ic svg{width:18px;height:18px}
.xmode.on .xmb{border-color:color-mix(in srgb,var(--hue) 70%,var(--surface));background:color-mix(in srgb,var(--hue) 10%,var(--surface));box-shadow:0 0 0 1px color-mix(in srgb,var(--hue) 70%,var(--surface))}
.xmode.on .v{color:var(--ink)}.xmb:disabled:not(:is(.on *)){opacity:.6}
.xopts{margin-top:8px;padding:8px}.xopg{flex-basis:100%}}
.xauto{display:flex;align-items:flex-start;gap:6px;margin:10px 0 0;font-size:13px;color:var(--mute)}.xauto svg{flex:none;margin-top:1px}
.xauto.hand.dry{background:color-mix(in srgb,var(--accent) 8%,var(--surface));border-color:color-mix(in srgb,var(--accent) 30%,var(--rule))}.xauto.hand.dry svg{color:var(--accent)}
.xauto.hand{align-items:flex-start;margin:12px 0 0;padding:10px 12px;border-radius:12px;background:color-mix(in srgb,var(--warnc) 10%,var(--surface));border:1px solid color-mix(in srgb,var(--warnc) 35%,var(--rule));color:var(--ink);line-height:1.4}.xauto.hand svg{color:var(--warnc)}.xauto.hand b{font-weight:650}
.xwb{margin:10px 0 0;font-size:13px;color:var(--mute)}
.xauto .lnk{background:none;border:0;padding:0;font:inherit;color:var(--accent);font-weight:600;cursor:pointer;text-decoration:underline}
/* Tabs: Control, Settings, Plan, History */
.xtabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) auto;margin:10px 0 0;border-bottom:1px solid var(--rule)}
.xtab{display:flex;justify-content:center;align-items:center;gap:7px;padding:6px 4px 7px;border:0;border-bottom:3px solid transparent;margin-bottom:-1px;background:none;color:var(--mute);font:inherit;font-size:14px;cursor:pointer;min-width:0}
.xtab span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xtab:hover{color:var(--ink)}.xtab[aria-selected=true]{color:color-mix(in srgb,var(--ev) 60%,var(--ink));border-bottom-color:var(--ev);font-weight:600}
.xtabs.fold{border-bottom-color:transparent;margin-bottom:-8px}
.xtab svg{flex:none}
.xfold{justify-self:end;align-self:center;display:grid;place-items:center;width:30px;height:30px;margin-left:8px;padding:0;border:1px solid var(--rule);border-radius:10px;background:var(--surface);color:var(--mute);cursor:pointer}
.xfold:hover{color:var(--ink);background:var(--surface-alt)}.xfold:focus-visible{outline:2px solid var(--ev);outline-offset:1px}
.xfold svg{transform:rotate(180deg);transition:transform .2s}.xtabs.fold .xfold svg{transform:none}
@media (prefers-reduced-motion:reduce){.xfold svg{transition:none}}

.xtab:focus-visible{outline:2px solid var(--ev);outline-offset:-2px;border-radius:8px 8px 0 0}
.xsec{margin-top:16px;padding-top:14px;border-top:1px solid var(--rule)}
.xtop .xq{padding-bottom:0;border-bottom:0}
.xtop .qh{flex-wrap:wrap}.xtop .qh h4{white-space:nowrap}.qsub{font-size:13px;color:var(--mute)}
.seg.sm button{min-height:30px;padding:0 12px;font-size:13px}

.xone .slogd{margin:14px 0 2px;font-size:13px;font-weight:600;color:var(--mute)}.slogn{font-weight:600;font-size:12px;color:var(--mute);margin-left:4px}
.xcols{display:grid;grid-template-columns:minmax(300px,5fr) minmax(0,6fr);gap:0 32px;align-items:start}

#xtp>.nev.slog{margin-top:10px}#xtp>.xsub{margin-top:14px}
.xhist{container-type:inline-size;padding-top:12px;font-variant-numeric:tabular-nums}
.xlh{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 16px;margin-bottom:8px;font-size:13px;color:var(--mute)}.xlh p{margin:0}
.xlh label{display:inline-flex;align-items:center;gap:6px;cursor:pointer}.xlh input{margin:0;accent-color:var(--ev)}
.xlt{border:1px solid var(--rule);border-radius:12px;overflow:hidden}.xlt>*+*{border-top:1px solid var(--rule)}
.xlrow{display:grid;grid-template-columns:minmax(150px,1.1fr) 108px 72px 92px 52px minmax(0,2fr) 16px;gap:0 12px;align-items:center;padding:8px 12px;font-size:14px}
.xlrow .k,.xlrow .l{text-align:right;white-space:nowrap}.xlrow .z,.xlrow .s{white-space:nowrap}.xlrow small{font-size:13px;color:var(--mute)}
.xlth{padding-block:6px;background:var(--surface-alt);color:var(--mute);font-size:12px}
.xlt summary{cursor:pointer;list-style:none}.xlt summary::-webkit-details-marker{display:none}.xlt summary:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.xlt summary>svg{color:var(--mute);transition:transform .15s}.xlt details[open]>summary>svg{transform:rotate(180deg)}
.xlrow.cur{background:color-mix(in srgb,var(--ev) 7%,transparent)}
.xsrc{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:7px}.xsrc.sun{background:var(--pv)}.xsrc.grid{background:var(--grid)}.xsrc.mix{background:linear-gradient(135deg,var(--pv) 50%,var(--grid) 50%)}
.xlidle>summary{display:flex;align-items:center;gap:10px;padding:6px 12px;font-size:13px;color:var(--mute);background:color-mix(in srgb,var(--surface-alt) 55%,transparent)}.xlidle>summary>svg{margin-left:auto;flex:none}
.xlev{list-style:none;margin:0;padding:6px 12px 10px;font-size:13px}
.xlev li{display:grid;grid-template-columns:10px 3.4em minmax(0,1fr);gap:8px;align-items:baseline;padding:2px 0}
.xlev li i{width:8px;height:8px;border-radius:50%;background:var(--c)}
.xlev time,.xlev small{color:var(--mute)}
@container (max-width:680px){
  .xlth{display:none}
  .xlrow{grid-template-columns:minmax(0,1fr) auto 16px;gap:2px 10px}
  .xlrow>.d{grid-area:1/1}.xlrow>.z{grid-area:2/1;color:var(--mute);font-size:13px}
  .xlrow>.k{grid-area:1/2}.xlrow>.s{grid-area:2/2;text-align:right;color:var(--mute);font-size:13px}
  .xlrow>.l{display:none}.xlrow>.w{grid-area:3/1/auto/3;font-size:13px}.xlrow>svg{grid-area:1/3}.xlrow>span:last-child:not(.w){display:none}
}
.xhmore{margin-top:12px}.xlink{appearance:none;border:0;background:none;padding:0;font:inherit;font-weight:600;color:var(--accent);cursor:pointer}.xlink:hover{text-decoration:underline}
.xlive{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:99px;background:color-mix(in srgb,var(--ev) 16%,transparent);color:var(--ev-ink);font-size:11px;letter-spacing:.04em}.xlive.oth{background:color-mix(in srgb,var(--ink) 8%,transparent);color:var(--mute)}
.car.x .carcols{margin-top:0}
.car.x .carset .cs{padding:16px 0}
.xset{container-type:inline-size}
.xsets{columns:2;column-gap:28px;padding-top:14px}
.xsets>section{break-inside:avoid;margin-bottom:14px}
.xsets>.w{--hue:var(--warnc)}.xsets>.e{--hue:var(--ev)}.xsets>.g{--hue:var(--grid)}.xsets>.p{--hue:var(--pv)}.xsets>.m{--hue:var(--mute)}
.carset .xsets h4{display:flex;align-items:center;gap:7px;margin:0 0 5px;font-size:13px;color:color-mix(in srgb,var(--hue) 60%,var(--ink))}
.xrules{list-style:none;margin:0;padding:0 12px;border:1px solid var(--rule);border-radius:12px}
.xrules>li{display:flex;flex-wrap:wrap;align-items:center;gap:5px 12px;min-height:50px;padding:8px 0;border-bottom:1px solid var(--rule)}
.xrules>li:last-child{border-bottom:0}
.xrules p{flex:1 1 150px;min-width:0;margin:0;font-size:14px}.xrules p small{display:block;font-size:12px;color:var(--mute)}
.xrules p label{cursor:pointer}
.xrules .ro{font:600 14px var(--sans);color:var(--mute);padding-right:6px;font-variant-numeric:tabular-nums}
.xrules .tgl{margin:0}
.xrules>li>.xcapc{margin-left:auto}
.xneed{flex-basis:100%;display:flex;height:6px;border-radius:3px;overflow:hidden;background:var(--surface-alt)}
.xneed i{display:block}.xneed .s{background:var(--pv)}.xneed .g{background:color-mix(in srgb,var(--grid) 55%,var(--surface))}
.xrules .xplug{flex-basis:100%;display:flex}.xrules .xplug button{flex:1 1 auto;min-width:0;padding-inline:6px;justify-content:center;text-align:center}
@container (max-width:680px){.xsets{columns:1}}
.xstep{display:inline-flex;align-items:center;border:1px solid var(--rule-strong);border-radius:10px;overflow:hidden;background:var(--surface)}
.xstep button{appearance:none;border:0;background:none;font:inherit;cursor:pointer;width:36px;height:36px;display:grid;place-items:center;font-size:18px;color:var(--mute)}
.xrules .xstep button{width:32px;height:32px}@media (pointer:coarse){.xrules .xstep button{width:40px;height:40px}}
.xstep button:hover:not(:disabled){background:var(--surface-alt);color:var(--ink)}.xstep button:disabled{cursor:default;opacity:.45}
.xstep output{min-width:72px;text-align:center;font:600 15px var(--sans);font-variant-numeric:tabular-nums}
.xrules .xstep output{min-width:58px;font-size:14px}
.xstep .pin{display:inline-flex;align-items:baseline;gap:3px;padding:0 2px}
.xstep .pin input{width:4.5ch;border:0;background:none;padding:0;min-height:0;text-align:right;font:600 15px var(--sans);color:var(--ink);-moz-appearance:textfield;font-variant-numeric:tabular-nums}
.xstep .pin input::-webkit-inner-spin-button,.xstep .pin input::-webkit-outer-spin-button{-webkit-appearance:none;margin:0}
.xstep .pin input::placeholder{color:var(--ink);opacity:1;font-weight:600}.xstep .pin input:placeholder-shown{width:6ch;text-align:center}.xstep .pin input:placeholder-shown+span{display:none}
.xstep .pin span{font-size:13px;color:var(--mute)}
.xcapc{display:inline-flex;align-items:center;gap:4px}
.xclr{appearance:none;border:0;background:none;cursor:pointer;width:30px;height:30px;border-radius:8px;display:grid;place-items:center;color:var(--mute)}.xclr:hover{background:var(--surface-alt);color:var(--ink)}
.xmini{flex-basis:100%;display:flex;align-items:flex-end;gap:1px;height:26px}
.xmini i{flex:1;align-self:stretch;position:relative}
.xmini i::before{content:"";position:absolute;left:0;right:0;bottom:0;height:var(--h);background:color-mix(in srgb,var(--grid) 30%,var(--surface));border-radius:1px}.xmini i.in::before{background:var(--ev)}
.xmini i:hover::before{box-shadow:inset 0 0 0 1px var(--ink)}
@media (max-width:960px){.xcols{grid-template-columns:minmax(0,1fr)}.xright{border-left:0;padding-left:0;border-top:1px solid var(--rule)}}
@media (max-width:600px){.xday .dt{display:none}.xday .dt2{display:inline}.xday em.xcal2,.xlegend .xcl:not(.on){display:none}.xdays{gap:4px}.xday b{font-size:12px}.xday em{font-size:11px}.xed .xrow,.xed .xgoal{width:100%}.xed{row-gap:10px}.xplot{height:96px}
  .xtab{font-size:13px}.xtab svg{display:none}}
/* Compact car card (a choice of this device): the same content in less height. The tiles become
   one switch, the tabs icon buttons at the top right, the live line and the chart get slimmer. */
.cmp .xtop{position:relative}
.cmp .carh .cico{width:34px;height:34px;border-radius:10px}.cmp .carh .cico svg{width:20px;height:20px}
.cmp .carn{padding-right:150px}.cmp .carn h3{font-size:19px}
.cmp .xhero{margin:2px 14px 8px}.cmp .xhero .xn{font-size:23px}.cmp .xhero .xn u{font-size:14px}.cmp .xhero .apx{font-size:16px}.cmp .xhero .km{font-size:13px}.cmp .xwhen b{font-size:14px}
.cmp .cbar{height:14px;margin-top:6px;margin-bottom:10px}.cmp .cbar.marks{margin-bottom:28px}.cmp .cbar.two{margin-bottom:44px}
.cmp .xfc{padding:6px 12px 6px}
.cmp .xlv{margin:4px 0 2px}.cmp .xlbig{gap:8px}.cmp .xlbig b{font-size:18px}
.cmp .xlst{margin-left:auto;display:inline-flex;align-items:center;gap:2px;font-size:12px}.cmp .xlst .info{margin-block:-8px}
.cmp .xlgauge{height:6px;margin-top:4px;border-radius:3px}.cmp .xlgauge i{border-radius:3px}.cmp .xlgauge u{top:-3px;bottom:-3px}
.cmp .xcrow{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px 10px}
.cmp .xmodes{grid-column:2;display:inline-grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));flex:none;gap:3px;margin:0;padding:3px;border:1px solid var(--rule);border-radius:12px;background:var(--surface-alt)}
.cmp .xmode{border:0;border-radius:9px;background:none;box-shadow:none}
.cmp .xmode.on{background:var(--surface);box-shadow:0 1px 3px color-mix(in srgb,var(--ink) 12%,transparent)}
.cmp .xmode:has(.xmb:hover:not(:disabled)):not(.on){background:color-mix(in srgb,var(--surface) 55%,transparent);box-shadow:none}
.cmp .xmb{flex:1;justify-content:center;min-height:32px;padding:4px 14px;gap:6px;border-radius:8px;color:var(--mute)}
.cmp .xmode.on .xmb{color:color-mix(in srgb,var(--ev) 72%,var(--ink))}
.cmp .xmode .ic,.cmp .xmode.on .ic{width:auto;height:auto;border-radius:0;background:none;box-shadow:none;color:inherit}.cmp .xmode .ic svg{width:16px;height:16px}
.cmp .xmode b{font-size:14px;font-weight:600}.cmp .xnm{flex:0 1 auto}
.cmp .xmode .ln,.cmp .xmode .xrd{display:none}
.cmp .xddw{grid-column:3;justify-self:end;position:relative}
.cmp .xdd{display:inline-flex;align-items:center;gap:7px;min-height:34px;padding:0 9px 0 11px;border:1px solid var(--rule);border-radius:10px;background:var(--surface);color:var(--ink);font:500 14px var(--sans);white-space:nowrap;cursor:pointer}
.cmp .xdd .pi{display:inline-flex;color:var(--mute)}.cmp .xdd .pi.sun{color:color-mix(in srgb,var(--pv) 80%,var(--ink))}.cmp .xdd .pi.green,.cmp .xdd .pi.slow{color:var(--ok)}
.cmp .xdd .cv{display:inline-flex;color:var(--mute);transition:transform .15s}.cmp .xdd[aria-expanded=true] .cv{transform:rotate(180deg)}
.cmp .xdd:hover:not(:disabled){border-color:color-mix(in srgb,var(--ink) 28%,var(--rule))}.cmp .xdd:disabled{cursor:default;opacity:.6}
.cmp .xdd:focus-visible{outline:2px solid var(--ev);outline-offset:2px}
.cmp .xpop{position:absolute;z-index:6;top:calc(100% + 6px);right:0;width:360px;max-width:calc(100vw - 40px);padding:6px;border:1px solid var(--rule);border-radius:14px;background:var(--surface);box-shadow:0 10px 28px rgba(0,0,0,.16)}
.cmp .xpop .xopts{flex:none;display:flex;flex-direction:column;flex-wrap:nowrap;align-items:stretch;gap:0;margin:0;padding:0;border:0;background:none}
.cmp .xpop .xopg{flex:none;background:none;border-radius:0}
.cmp .xpop .xopg+.xopg{margin-top:4px;padding-top:4px;border-top:1px solid var(--rule)}
.cmp .xpl{display:block;padding:6px 10px 4px;font-size:12px;font-weight:600;color:var(--mute)}
.cmp .xlist{display:flex;flex-direction:column;gap:2px}
.cmp .xli,.cmp .xtg{display:flex;align-items:center;gap:10px;width:100%;padding:7px 10px;border:0;border-radius:10px;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.cmp .xli:hover:not(:disabled),.cmp .xtg:hover:not(:disabled){background:var(--surface-alt)}
.cmp .xli[aria-pressed=true]{background:color-mix(in srgb,var(--ev) 12%,var(--surface))}
.cmp .xli-i{flex:none;display:grid;place-items:center;width:30px;height:30px;border-radius:8px;background:var(--surface-alt);color:var(--mute)}
.cmp .xli[aria-pressed=true] .xli-i{background:var(--surface);color:color-mix(in srgb,var(--ev) 72%,var(--ink))}
.cmp .xli-t{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}.cmp .xli-t b{font-size:14px;font-weight:600}.cmp .xli-t em{font-style:normal;font-size:12px;line-height:1.3;color:var(--mute)}
.cmp .xli>small{flex:none;font-size:13px;color:var(--mute);font-variant-numeric:tabular-nums}.cmp .xli[aria-pressed=true]>small{color:var(--ok);font-weight:600}
.xtgk{flex:none;position:relative;width:36px;height:20px;border-radius:10px;background:color-mix(in srgb,var(--ink) 22%,transparent);transition:background-color .15s}
.xtgk::after{content:"";position:absolute;left:2px;top:2px;width:16px;height:16px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);transition:transform .15s}
[aria-checked=true]>.xtgk{background:var(--ev)}[aria-checked=true]>.xtgk::after{transform:translateX(16px)}
.cmp .xli:focus-visible,.cmp .xtg:focus-visible{outline:2px solid var(--ev);outline-offset:-2px}
.cmp .xli:disabled,.cmp .xtg:disabled{cursor:default}
.cmp .xpop .xfine{margin:4px 10px 6px}
.cmp .xchint{margin:6px 2px 0;font-size:13px;color:var(--mute)}.cmp .xchint .ln{display:inline-flex;flex-wrap:wrap;gap:0 8px}.cmp .xchint .v{font-weight:600;color:var(--ink)}.cmp .xchint small{font-size:13px}.cmp .xchint small.warn{color:var(--warnc)}.cmp .xchint small.good{color:var(--ok);font-weight:600}
.cmp .xtabs{position:absolute;top:2px;right:0;display:flex;gap:4px;margin:0;border:0}
.cmp .xtab{width:34px;height:34px;min-height:0;padding:0;margin:0;border:1px solid var(--rule);border-radius:10px;background:var(--surface)}
.cmp .xtab svg{width:18px;height:18px}
.cmp .xtab span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.cmp .xtab[aria-selected=true]{border-color:color-mix(in srgb,var(--ev) 55%,var(--rule));background:color-mix(in srgb,var(--ev) 12%,var(--surface))}
.cmp .xfold{width:34px;height:34px;margin-left:0}
.cmp .xfc .xhow{margin:10px 0 4px;padding-top:10px;border-top:1px solid color-mix(in srgb,var(--ev) 22%,transparent)}.cmp .xhow .xcrow{margin-top:0}
/* Phone: the switch takes the full width; the tile form of the phone does not apply here. */
@media (max-width:600px){.cmp .carn{padding-right:146px}.cmp .xtabs{gap:3px}.cmp .xtab svg{display:block}
.cmp .xmodes{flex:1 1 100%}.cmp .xmode{display:flex}
.cmp .xmb,.cmp .xmode.on .xmb{flex-direction:row;justify-content:center;gap:5px;min-height:36px;padding:4px 6px;border:0;border-radius:9px;background:none;box-shadow:none}
.cmp .xmode .xnm{flex:0 1 auto}.cmp .xcrow{position:relative;display:flex;flex-wrap:wrap}.cmp .xddw{position:static;margin-left:0;flex:1 1 100%}.cmp .xdd{width:100%}.cmp .xdd .cv{margin-left:auto}.cmp .xpop{left:0;right:0;width:auto;max-width:none}.cmp .xmode b{font-size:13px}.cmp .xopts{padding:0}}
/* Phone, compact card: one left edge, one menu instead of the tab buttons, the departure in the state line,
   the mode before the status box, and the box only names what happens (the detail sits behind the (i)). */
.xmenu,.xdepl,.kms,.xdetp{display:none}
.xfc>.xmore{float:none;display:flex;width:max-content;margin:4px 0 2px auto}
.xmpop{padding:6px;min-width:210px}
.xmi{display:flex;align-items:center;gap:10px;width:100%;margin:0;padding:9px 10px;border:0;border-radius:9px;background:none;color:var(--ink);font:500 14px/1.3 var(--sans);text-align:left;text-decoration:none;cursor:pointer}
.xmi svg{flex:none;color:var(--mute)}.xmi:hover,.xmi:focus-visible{background:var(--surface-alt);outline:none}
.xmi[aria-current=true]{color:color-mix(in srgb,var(--ev) 72%,var(--ink));font-weight:600}.xmi[aria-current=true] svg{color:inherit}
.xmpop .xother{margin:0;padding-left:38px;text-decoration:none;vertical-align:0}
@media (max-width:600px){
  .cmp .xtab{display:none}.cmp .xtabs{gap:0;top:0}
  .cmp .xmenu,.cmp .xfold{display:grid;place-items:center;width:40px;height:40px;padding:0;margin:0;border:0;border-radius:10px;background:none;color:var(--mute);cursor:pointer}
  .cmp .xmenu:hover,.cmp .xfold:hover{background:var(--surface-alt);color:var(--ink)}.cmp .xmenu:focus-visible{outline:2px solid var(--ev);outline-offset:-2px}
  .cmp .carn{padding-right:84px}.cmp .carn h3 .xother{display:none}
  .cmp .carh .cst.pill,.cmp .carh .cst.pill.on{display:block;flex-basis:100%;padding:0;background:none;font-size:13px;font-weight:600;line-height:1.4}
  .cmp .carh .cst.pill i{display:inline-block;margin-right:6px;vertical-align:1px}
  .cmp .xdepl{display:inline;font-weight:400;color:var(--mute);white-space:normal}
  .cmp .xwhen b{display:none}.cmp .xwhen:not(:has(span)){display:none}
  .cmp .xhero{margin:12px 0 6px}.cmp .xhero .hv{flex:1 1 100%}
  .cmp .xhero .km{display:none}.cmp .kms{display:inline;margin-left:auto;font-size:12.5px;color:var(--mute);white-space:nowrap}
  .cmp .cbar{margin-left:0;margin-right:0}
  .cmp .xtop>.xhow{margin:14px 0 0}
  .cmp .xmb,.cmp .xmode.on .xmb{padding:4px 3px;gap:4px}
  .cmp .xdet{display:none}.cmp .xdetp{display:block;margin:0 0 8px;color:var(--ink)}
  .cmp .xstrip.idle{display:none}.cmp .xfc.bare:has(.xstrip.idle),.cmp .xfc.bare:not(:has(.xmore)){display:none}
  .cmp .xfc{margin-top:12px;padding:10px 12px}
}
/* Phones: a smaller, solid handle with a white ring, so it stands out on the filled and the empty part of the bar
   and off the charge mark beside it; an invisible 44 px area keeps it as easy to hit. It grows a little while a new goal is pending. */
@media (max-width:720px){
  .cbar .gh{width:22px;height:22px;margin:-11px 0 0 -11px;border:0;background:var(--ev);box-shadow:0 0 0 2px var(--surface),0 0 0 3px var(--ev),0 2px 5px 2px rgba(0,0,0,.18);transition:transform .12s}
  .cbar .bub{bottom:calc(100% + 22px)}
  .cbar .gh::before{content:"";position:absolute;inset:-11px;border-radius:50%}
  .cbar .gh::after,.cbar .gh.draft::after{width:6px;height:8px;opacity:1;background:linear-gradient(90deg,#fff 0 2px,transparent 2px 4px,#fff 4px 6px)}
  .cbar .gh.warn{background:var(--warnc);box-shadow:0 0 0 2px var(--surface),0 0 0 3px var(--warnc),0 2px 5px 2px rgba(0,0,0,.18)}
  .cbar .gh.warn::after{background:linear-gradient(90deg,#fff 0 2px,transparent 2px 4px,#fff 4px 6px)}
  .cbar .gh.draft{transform:scale(1.15)}
  .cbar .edge{width:2px;height:20px;margin:-10px 0 0 -1px}
}
@media (max-width:720px) and (prefers-reduced-motion:reduce){.cbar .gh{transition:none}}
`;
