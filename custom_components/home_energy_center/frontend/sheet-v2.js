// The window of a station in the V2 design: a sentence says what it does right now, below it the 12 hours
// before and after now as a line whose point can be moved, and every further figure as a row. Windows over a period (day totals,
// price, load course) keep their own content.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, isStore, storesOf }, { t, getLocale, clock }, { spark }, { hold }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const n0 = (v) => Math.max(0, v || 0);
const dot = (c) => `<i class="dt" style="--c:var(--${c})"></i>`;
const cents = (P, eur) => `${(Math.round(eur * 1000) / 10 || 0).toLocaleString(P._lang, { maximumFractionDigits: 1 })} ct`;

/** One figure: n name, s line below it, v value, u line below the value, act the attributes that make it a button. */
const row = ({ n, s = "", v = "", u = "", c = "", act = "" }) => {
  const tag = act ? "button" : "div";
  return `<li><${tag} class="swl"${act ? ` type="button" ${act}` : ""}><span class="n">${c ? dot(c) : ""}${esc(n)}${s ? `<small>${esc(hold(s))}</small>` : ""}</span><span class="v"><b>${esc(v)}</b>${u ? `<small>${esc(u)}</small>` : ""}</span>${act ? uiIcon("chev", 16) : ""}</${tag}></li>`;
};
const rows = (list) => { const h = list.filter(Boolean).join(""); return h ? `<ul class="swr">${h}</ul>` : ""; };
const to = (k) => (k ? `data-act="station" data-k="${esc(k)}"` : "");
const history = (id, n = t("sh.history")) => (id ? row({ n, act: `data-act="more-info" data-id="${esc(id)}"` }) : "");
const bar = (parts) => `<div class="swbar" aria-hidden="true">${parts.filter((p) => p.w > 0).map((p) => `<i style="flex:${p.w};background:var(--${p.c})"></i>`).join("")}</div>`;
const fault = (f) => (f ? `<p class="sub pvfault">${uiIcon("warn", 16)} ${esc(t("sh.pvFault", { s: f.state === "on" ? f.name : f.state }))}</p>` : "");

// Whole percents that add up to 100, without what rounds to nothing.
function shares(parts) {
  const tot = parts.reduce((a, p) => a + n0(p.w), 0);
  if (!(tot > 0)) return [];
  const list = parts.map((p) => ({ k: p.k, p: Math.round(n0(p.w) / tot * 100) })).filter((p) => p.p > 0).sort((a, b) => b.p - a.p);
  if (list.length) list[0].p += 100 - list.reduce((a, p) => a + p.p, 0);
  return list;
}

// ---------- 12 hours back and ahead as a line ----------

const LOW = 28, SPAN = 26, H = 30; // as spark() draws it

// The hour a point is in, and the time of a point.
const hourAt = (sr, i) => (sr.hourly ? Math.min(sr.at.length - 1, Math.floor((i + sr.off) / 12)) : i);
const msAt = (sr, i) => (sr.hourly ? sr.startMs + i * 300000 : Date.parse(sr.at[i].t));

function readout(P, x, i) {
  const { sr, unit } = x, v = sr.v[i], e = sr.at[hourAt(sr, i)], dk = P._dayKey(e.day);
  const hm = sr.hourly ? clock(new Date(msAt(sr, i)), P._haTz()) : t("hour", { h: e.hour });
  const time = i === sr.now ? up(t("now")) : dk === "today" ? hm : `${t(`day.${dk}`)} ${hm}`;
  const fc = sr.fc != null && i > sr.now && i >= sr.fc;
  const w = fc && sr.hourly ? sr.hourly[hourAt(sr, i)] ?? v : v; // a forecast is one value per hour
  const text = v == null ? t("noValues") : unit === "pct" ? `${Math.round(w)} %` : w < 0 ? t("s2.out", { x: P._fmt(-w) }) : P._fmt(w);
  return { text: hold(t("s2.at", { time, fc, x: text })), x: i / (sr.v.length - 1) * 100, y: (LOW - ((v ?? Math.max(x.lo, 0)) - x.lo) / (x.hi - x.lo || 1) * SPAN) / H * 100, none: v == null };
}

// na: there is no reading right now.
function curve(P, series, c, name, key = "main", na = false) {
  if (!series) return "";
  P._loadFine();
  let sr = P._fineSeries(series) || series;
  if (na) sr = { ...sr, v: sr.v.map((v, i) => (i === sr.now ? null : v)) };
  const svg = spark({ ...sr, sel: null }, c, false);
  if (!svg) return "";
  const vals = sr.v.filter((v) => v != null), n = sr.v.length, id = `${P._sheetK}|${key}`;
  const x = (P._curves ??= {})[key] = { id, sr, unit: sr.unit, lo: sr.lo ?? Math.min(0, ...vals), hi: sr.hi ?? Math.max(1, ...vals) };
  // A moved point stays at its time while the window moves on; once that has left it, the point is back on "now".
  let at = Math.max(0, sr.sel ?? sr.now);
  if (P._scrub?.id === id && P._scrub.ms >= msAt(sr, 0)) { const i = sr.v.findIndex((_, k) => msAt(sr, k) >= P._scrub.ms); if (i >= 0) at = i; }
  const r = readout(P, x, at);
  // The read-out under the mouse is the one of all charts; "now" stays marked wherever the point is, and leads back.
  P._hv[`sw:${key}`] = P._seriesHv(sr, c, name);
  const nx = sr.now >= 0 && sr.now < n ? (sr.now / (n - 1) * 100).toFixed(2) : null;
  const now = nx == null ? "" : `<i class="swnow" style="left:${nx}%"></i><button type="button" class="nw" data-act="scrubnow" data-k="${key}" style="--x:${nx}" aria-label="${esc(t("s2.toNow"))}">${esc(up(t("now")))}</button>`;
  // Every six hours; where a day begins its name stands instead, with a line through the chart.
  const ticks = sr.at.map((e, k) => ({ e, x: (sr.hourly ? k * 12 - sr.off : k) / (n - 1) * 100, day: k ? e.day !== sr.at[k - 1].day : e.hour === 0 })).filter((k) => k.x >= 0 && k.x <= 100 && (k.day || (k.e.hour % 6 === 0 && k.e.hour)));
  const axis = ticks.map((k) => `<span${k.day ? ' class="d"' : ""} style="left:${k.x.toFixed(2)}%;transform:translateX(${k.x < 8 ? 0 : k.x > 92 ? -100 : -50}%)">${esc(k.day ? t(`day.${P._dayKey(k.e.day)}`) : t("hour", { h: k.e.hour }))}</span>`).join("");
  const days = ticks.filter((k) => k.day && k.x > 0 && k.x < 100).map((k) => `<i class="swday" style="left:${k.x.toFixed(2)}%"></i>`).join("");
  return `<div class="swc${x.lo < 0 ? " neg" : ""}" style="--c:var(--${c})"><div class="t"><span>${esc(name)}</span><b class="ro">${esc(r.text)}</b></div>`
    + `<div class="swln${at === sr.now ? " atnow" : ""}" data-hv="sw:${key}">${days}${svg}${now}<span class="cu${r.none ? " off" : ""}" style="left:${r.x.toFixed(2)}%;--y:${r.y.toFixed(1)}%"></span><input type="range" min="0" max="${n - 1}" step="1" value="${at}" data-scrub="${key}" aria-label="${esc(t("s2.scrub"))}" aria-valuetext="${esc(r.text)}"></div>`
    + `<div class="swlx" aria-hidden="true">${axis}</div>`
    + (sr.fc != null ? `<div class="lk2" aria-hidden="true"><span><i></i>${esc(t("bat.measured"))}</span><span><i class="d"></i>${esc(t("bat.forecast"))}</span></div>` : "") + "</div>";
}

/** The point on a line was moved: only it and the reading change, the window stays as it is. */
export function scrubSheet(P, input) {
  const x = P._curves?.[input.dataset.scrub], box = input.closest(".swc");
  if (!x || !box) return;
  const i = Number(input.value), r = readout(P, x, i), cu = box.querySelector(".cu");
  // Back on "now" the point follows the time again.
  P._scrub = i === x.sr.now ? null : { id: x.id, ms: msAt(x.sr, i) };
  input.closest(".swln").classList.toggle("atnow", i === x.sr.now);
  cu.style.left = `${r.x.toFixed(2)}%`;
  cu.style.setProperty("--y", `${r.y.toFixed(1)}%`);
  box.querySelector(".ro").textContent = r.text;
  cu.classList.toggle("off", r.none);
  input.setAttribute("aria-valuetext", r.text);
}

/** "Now" on a line was pressed: its point goes back there and follows the time again. */
export function scrubNow(P, btn) {
  const x = P._curves?.[btn.dataset.k], input = btn.parentElement.querySelector("input");
  if (!x || !input) return;
  input.value = x.sr.now;
  scrubSheet(P, input);
}

// ---------- rows that several windows share ----------

// The same hour yesterday, and the highest one of that day.
function yesterday(P, series) {
  const h = P._hist, get = series?.get;
  if (!h || !get || (P._hour() && P._dayKey(P._hour().day) !== "today")) return "";
  const hr = P._hour()?.hour ?? h.hours[h.now_index]?.hour, prev = h.hours.filter((e) => P._dayKey(e.day) === "yesterday" && e.snapshot);
  const then = get(prev.find((e) => e.hour === hr) || {}), all = prev.map(get).filter((v) => v != null);
  if (then == null || !all.length) return "";
  const fmt = (v) => (series.unit === "pct" ? `${Math.round(v)} %` : v < 0 ? t("s2.out", { x: P._fmt(-v) }) : P._fmt(v)), top = Math.max(...all);
  return row({ n: t("s2.yday"), s: top > 0 ? t("s2.ydayTop", { x: fmt(top) }) : "", v: fmt(then) });
}

// Where the parts of a flow lead; one part alone is already in the sentence.
const flows = (P, parts) => { const on = parts.filter((p) => p.w >= 0.5); return on.length > 1 ? on.map((p) => row({ n: p.n, c: p.c, v: P._fmt(p.w), s: p.s, act: to(p.to) })) : []; };

function pvRows(P, x, value) {
  const { p, live, counted, sofar, roofFc, strings } = x;
  return [
    sofar != null && row({ n: t("today.title"), s: roofFc != null ? t("s2.expect", { x: P._kwh(roofFc) }) : "", v: P._kwh(sofar) }),
    sofar == null && roofFc != null && row({ n: t("sh.fcToday"), v: P._kwh(roofFc) }),
    counted && row({ n: t("sh.month"), v: P._kwh(counted.month, 0) }),
    p.peak_kw && live && value != null && row({ n: t("sh.load"), s: t("sh.ofPeak", { v: p.peak_kw.toLocaleString(P._lang) }), v: `${Math.round(value / (p.peak_kw * 1000) * 100)} %` }),
    p.peak_kw && sofar != null && row({ n: t("sh.specific"), v: P._kwh(sofar / p.peak_kw, 2) }),
    live && p.status && row({ n: t("s2.status"), v: p.status }),
    ...strings.map((y) => row({ n: y.name, v: P._fmt(y.w) })),
  ];
}

// ---------- the windows ----------

function house(P, d) {
  const s = d.snapshot, mix = s.mix || {}, today = P._hist?.totals?.today, series = P._series((e) => e.snapshot?.house);
  const only = (test, k) => { const l = (P._model?.sources || []).filter(test); return l.length === 1 ? l[0].k : P._target(k); };
  const part = (k, share) => (s.house == null ? 0 : n0(share) * s.house);
  const gw = part("grid", mix.grid), cost = d.price != null && !s.estimated ? gw / 1000 * d.price : null;
  const src = [{ k: "sun", n: t("nw.sun"), c: "pv", w: part("sun", mix.sun), to: only((x) => x.k.startsWith("pv"), "pv") }, { k: "bat", n: t("n.bat"), c: "bat", w: part("bat", mix.battery), to: only((x) => isStore(x.k), "bat") },
    { k: "grid", n: t("n.grid"), c: s.estimated ? "idle" : "grid", w: gw, to: P._target("grid"), s: cost > 0 ? t("s2.costs", { x: P._money(cost) }) : "" }];
  const on = src.filter((x) => x.w >= 0.5), list = shares(src);
  // The totals end with the last full hour.
  const upTo = (P._hist?.hours || []).reduce((a, x) => (x.kind === "past" && P._dayKey(x.day) === "today" && x.snapshot ? x.hour + 1 : a), null);
  const users = [...(P._model?.consumers || [])].sort((a, b) => b.value - a.value);
  return {
    title: t("n.house"), ic: "house", col: "mute",
    head: s.house == null ? t("hl.na") : t("s2.uses", { n: t("s2.theHouse"), x: P._fmt(s.house) }),
    sub: s.house == null ? "" : s.estimated ? up(t("sh.estHouse")) : list.length ? t("s2.from", { list }) : t("sh.originUnknown"),
    body: (on.length ? bar(on) : "") + curve(P, series, "mute", t("s2.use"))
      + rows([...on.map((x) => row({ n: x.n, c: x.c, s: x.s, v: P._fmt(x.w), act: to(x.to) })),
        d.cost_rate < 0 && row({ n: t("kpi.feedEarns"), s: t("s2.anHour"), v: P._money(-d.cost_rate) }),
        today && row({ n: t("today.title"), s: upTo != null ? t("today.upTo", { h: t("hour", { h: upTo }) }) : "", v: P._kwh(today.house_kwh) }),
        today?.self_sufficiency != null && row({ n: t("v2.autarky"), s: t("v2.autWhat"), v: P._pc(today.self_sufficiency) }), yesterday(P, series)])
      + (users.length ? `<details class="swmore"><summary>${esc(t("s2.users"))}${uiIcon("chev", 18)}</summary>${rows(users.map((c) => row({ n: c.label, v: c.na ? "–" : P._fmt(c.value), act: to(c.k) })))}</details>` : ""),
  };
}

function grid(P, d, st) {
  const s = d.snapshot, today = P._hist?.totals?.today, out = st.c === "ret", w = Math.abs(st.value || 0), rate = out ? d.feed_in : d.price;
  const eur = rate != null && w ? w / 1000 * rate * (out ? -1 : 1) : null, price = rate != null ? cents(P, rate) : "";
  const signed = st.series?.v.some((v) => v < 0);
  return {
    head: t("s2.grid", { dir: st.na ? "na" : !w ? "" : out ? "out" : "in", x: P._fmt(w) }),
    sub: st.na ? "" : eur != null ? t(eur < 0 ? "s2.gridEarn" : "s2.gridCost", { x: P._money(Math.abs(eur)), price }) : !w && d.price != null ? t("s2.price", { price }) : "",
    body: curve(P, st.series, "grid", t(signed ? "s2.both" : "s2.import"), "main", st.na)
      + rows([...(st.na ? [] : flows(P, out ? [{ n: t("s2.src.sun"), c: "pv", w: s.pv_to_grid, to: P._target("pv") }, { n: t("s2.src.bat"), c: "bat", w: s.battery_to_grid, to: P._target("bat") }]
        : [{ n: t("s2.dst.house"), c: "mute", w: s.grid_to_house, to: P._target("house") }, { n: t("s2.dst.bat"), c: "bat", w: s.grid_to_battery, to: P._target("bat") }])),
      today && row({ n: t("s2.imported"), v: today.grid_import_kwh < 0.05 ? t("s2.none") : P._kwh(today.grid_import_kwh), u: today.grid_import_kwh < 0.05 || today.cost_eur == null ? "" : P._money(today.cost_eur) }),
      today ? row({ n: t("s2.exported"), s: d.feed_in != null ? t("s2.rate", { x: cents(P, d.feed_in) }) : "", v: today.grid_export_kwh < 0.05 ? t("s2.none") : P._kwh(today.grid_export_kwh) })
        : d.feed_in != null && row({ n: t("sh.feedRate"), v: cents(P, d.feed_in) }),
      yesterday(P, st.series), history(st.id)]),
  };
}

function store(P, d, st) {
  const now = P._store(st.k)?.b || {}, own = storesOf(d).find((x) => x.k === st.k), live = !d.hour;
  // An hour of the timeline has its own level; fault, temperature and what follows from the level belong to now.
  const soc = live ? now.soc : st.series?.get(d.hour);
  const b = live ? now : { soc, reserve: now.reserve, capacity_kwh: now.capacity_kwh, stored_kwh: soc != null && now.capacity_kwh ? soc / 100 * now.capacity_kwh : null };
  const lane = (c) => (st.dir === "out" ? (st.lanes || []).filter((l) => l.c === c).reduce((a, l) => a + n0(l.w), 0) : 0);
  const from = [{ n: t("s2.src.sun"), c: "pv", w: lane("pv") + (st.bank ? own?.dc || 0 : 0), to: P._target("pv") }, { n: t("s2.src.grid"), c: "grid", w: lane("grid"), to: P._target("grid") }];
  const charging = st.state === "charging", giving = st.state === "discharging";
  const top = b.outlook?.soc_peak_today, name = st.many || (st.k.startsWith("bal") && st.label !== t("n.bal")) ? st.label : t(st.k.startsWith("bal") ? "s2.theBal" : "s2.theBat");
  // The hour of the day's highest level: where the forecast first comes close to it.
  const v = st.series?.v || [], day = (i) => P._dayKey(st.series.at[i].day) === "today";
  const hr = top > (b.soc ?? 100) + 1 && st.series.fc != null ? v.findIndex((x, i) => i > st.series.now && day(i) && x >= Math.max(...v.filter((y, j) => y != null && j > st.series.now && day(j))) - 0.5) : -1;
  const bank = st.bank, bx = bank && P._pvNums(d, bank.id, bank.series);
  return {
    head: t("s2.store", { n: name, k: charging ? "in" : giving ? "out" : "", x: P._fmt(st.value), sun: charging && from[0].w >= 0.5 && from[1].w < 0.5 }),
    sub: [b.soc != null ? t("s2.level", { p: Math.round(b.soc), x: b.stored_kwh != null ? P._kwh(b.stored_kwh, 2) : "" }) : "", b.hours_left != null && giving ? t("s2.lasts", { d: P._dur(b.hours_left * 60).replace(/ /g, "\u00a0") }) : ""].filter(Boolean).join(" "),
    body: (live ? fault(b.fault) : "")
      + (b.soc != null ? `<div class="swlv" role="img" aria-label="${esc(t("sh.batAria", { p: `${Math.round(b.soc)} %` }))}"><i${b.soc > 98 ? ' class="all"' : ""} style="width:${Math.max(0, Math.min(100, b.soc)).toFixed(1)}%"></i>${b.reserve != null ? `<u style="left:${b.reserve}%"></u>` : ""}</div><p class="swlt"><span>${b.reserve != null ? esc(t("reserve", { p: `${Math.round(b.reserve)} %` })) : ""}</span><span>${b.capacity_kwh ? esc(t("s2.full", { x: `${b.capacity_kwh.toLocaleString(P._lang, { maximumFractionDigits: 1 })} kWh` })) : ""}</span></p>` : "")
      + curve(P, st.series, st.c, t("hv.soc"))
      + rows([...(charging ? flows(P, from) : giving ? flows(P, [{ n: t("s2.dst.house"), c: "mute", w: st.toHouse, to: P._target("house") }, { n: t("s2.dst.grid"), c: "ret", w: st.toGrid, to: P._target("feed") }]) : []),
        top > (b.soc ?? 100) + 1 && row({ n: t("s2.top"), s: hr >= 0 ? t("s2.topAt", { h: st.series.at[hr].hour }) : "", v: `${Math.round(top)} %` }),
        live && b.temp && row({ n: t("sh.temp"), v: `${b.temp.value.toLocaleString(P._lang, { maximumFractionDigits: 1 })} ${b.temp.unit}` }),
        yesterday(P, st.series), history(st.id)])
      + (bank ? `<h4 class="swt2">${esc(bank.title)}</h4>${bx.live ? fault(bx.p.fault) : ""}${curve(P, bank.series, "pv", t("s2.power"), "bank")}${rows([row({ n: up(t("now")), v: bank.na ? "–" : P._fmt(bank.w) }), ...pvRows(P, bx, bank.na ? null : bank.w), history(bank.id)])}` : ""),
    foot: `<button type="button" class="btn" data-act="goto" data-tab="planen" data-dk="${st.k}">${esc(t("s2.plan", { n: st.many || st.k.startsWith("bal") ? st.label : t("n.bat") }))}</button>`,
  };
}

function pv(P, d, st) {
  const s = d.snapshot, x = P._pvNums(d, st.id, st.series), one = d.sources.pv.length === 1;
  // The balcony modules charge their own storage (shown there), so they are not part of what this array does.
  const dc = s.bank_dc || 0, rest = (s.pv_total || 0) - dc, f = rest > 0 && st.value > 0 ? Math.min(1, st.value / rest) : 0, bal = !d.sources?.battery && d.sources?.balcony;
  const parts = [{ k: "house", n: t("s2.dst.house"), c: "mute", w: s.pv_to_house * f, to: P._target("house") }, { k: bal ? "bal" : "bat", n: t(bal ? "s2.dst.bal" : "s2.dst.bat"), c: "bat", w: n0(s.pv_to_battery - dc) * f, to: P._target("bat") },
    { k: "grid", n: t("s2.dst.grid"), c: "ret", w: s.pv_to_grid * f, to: P._target("feed") }];
  const list = shares(parts), td = d.hour ? null : P._hist?.totals?.today;
  const quota = td?.pv_kwh > 0.05 && td.self_consumption != null && row({ n: t("v2.quotaToday"), s: t(one ? "v2.quotaWhat" : "v2.quotaAll"), v: P._pc(td.self_consumption) });
  return {
    head: st.na ? t("s2.na", { n: st.label }) : t("s2.pv", { n: one ? t("s2.theSun") : st.label, x: st.value > 0 ? P._fmt(st.value) : "" }),
    sub: list.length ? t("s2.goes", { list }) : "",
    body: (x.live ? fault(x.p.fault) : "") + curve(P, st.series, "pv", t("s2.power")) + rows([...flows(P, parts), ...pvRows(P, x, st.na ? null : st.value), quota, yesterday(P, st.series), history(st.id)]),
  };
}

// The devices of a group or of "Further ones", each opening its own window.
const members = (P, st, d) => `<h4 class="swt2">${esc(t("sh.contains"))}</h4>${rows([...st.members].sort((a, b) => b.value - a.value).map((m) => {
  const n = d.hour ? null : P._hist?.consumer_energy?.[m.id];
  return row({ n: m.label, s: n ? `${t("set.cm.today", { v: P._kwh(n.today) })}, ${t("set.g.month", { v: P._kwh(n.month, 0) })}` : "", v: m.na ? "–" : P._fmt(m.value), act: to(m.k) });
}))}`;

function device(P, d, st) {
  const s = d.snapshot, k = st.k, kwh = P._todayKwh(st.series), wb = k.startsWith("ev~") ? k.slice(3) : k === "ev" ? "" : null;
  const energy = P._hist?.consumer_energy, own = k.startsWith("c") && !d.hour ? energy?.[st.id] : null;
  // A group's kWh are exact once every device has a counter.
  const have = st.gid && !d.hour ? st.members.map((m) => energy?.[m.id]).filter(Boolean) : [], sum = (key) => have.reduce((a, x) => a + (x[key] || 0), 0), all = have.length > 0 && have.length === st.members.length;
  const n = own || (all ? { today: sum("today"), today_eur: sum("today_eur"), month: sum("month"), month_eur: sum("month_eur") } : null);
  // A car: its own wallbox's, while live and with several; an hour of the timeline has the sum.
  const ev = wb == null ? null : (P._raw?.evs && !d.hour && P._raw.evs.find((e) => (e.box || "") === wb)) || P._data.ev, p = ev?.plan, mode = ev ? P._carHow(ev) : "";
  const home = !st.gid && st.group && P._station(`g:${st.group}`), share = s.house > 0 && st.value > 0 && st.value <= s.house * 1.02 ? Math.round(Math.min(1, st.value / s.house) * 100) : 0;
  return {
    head: st.na ? t("s2.na", { n: st.label }) : t(ev ? "s2.car" : k === "more" ? "s2.more" : k === "rest" ? "s2.rest" : "s2.uses", { c: st.members?.length, n: st.label, x: st.value > 0 ? P._fmt(st.value) : "" }),
    sub: share && !st.na ? t("s2.share", { p: share }) : "",
    body: curve(P, st.series, st.c === "ink" ? "mute" : st.c, t("s2.power"))
      + rows([n ? row({ n: t("today.title"), v: P._kwh(n.today, 2), u: n.today_eur != null ? P._money(n.today_eur) : "" }) : kwh != null && row({ n: t("today.title"), v: P._kwh(kwh, 2) }),
        n ? row({ n: t("sh.month"), v: P._kwh(n.month), u: n.month_eur != null ? P._money(n.month_eur) : "" })
          : have.length > 0 && row({ n: t("sh.month"), s: t("grp.counted", { a: have.length, b: st.members.length }), v: P._kwh(sum("month")) }),
        ev?.soc != null && row({ n: t("sh.soc"), s: p?.km_now != null ? `≈ ${p.km_now.toLocaleString(P._lang)} km` : "", v: `${Math.round(ev.soc)} %` }),
        ev?.target != null && row({ n: t("sh.target"), v: `${Math.round(ev.target)} %` }), mode && row({ n: t("sh.mode"), v: mode }),
        yesterday(P, st.series), home && row({ n: home.label, s: t("s2.group"), act: to(home.k) }), history(st.id)])
      + (st.members ? members(P, st, d) : ""),
    foot: ev ? `<button type="button" class="btn" data-act="goto" data-tab="auto"${P._raw?.evs ? ` data-wb="${esc(wb)}"` : ""}>${esc(t("s2.plan", { n: t("n.car") }))}</button>` : "",
    hint: k === "rest" ? t("sh.restExplain") : "", group: st.gid && P._hass?.user?.is_admin ? st.gid : null,
  };
}

const up = (x) => x.charAt(0).toLocaleUpperCase(getLocale()) + x.slice(1);

/** The window of one figure of the balance: the amount as a sentence, the chart, then a row per figure. */
export function periodBody(P, kind, sum, { chart, sub = "", mix = [], list = [], after = "" }) {
  const on = mix.filter((x) => x.w > 0.05), go = (k) => { const x = P._target(k); return x ? to(x) : ""; };
  return `<p class="swhead">${esc(hold(t(`v2.p.${kind}`, { x: sum })))}</p>${sub ? `<p class="sws">${esc(hold(sub))}</p>` : ""}${on.length ? bar(on) : ""}<div class="swpc">${chart}</div>`
    + rows([...on.map((x) => row({ n: x.n, c: x.c, v: x.v, act: go(x.to) })), ...list.map((x) => x && row({ ...x, act: x.k ? to(x.k) : "" }))]) + after;
}
export const deviceRows = (title, list) => (list.length ? `<h4 class="swt2">${esc(title)}</h4>${rows(list.map((x) => row({ ...x, act: x.k ? to(x.k) : "" })))}` : "");

/** The window of the station k, or null when there is none any more. */
export function stationSheet(P, k, d) {
  if (P._scrub && !P._scrub.id.startsWith(`${k}|`)) P._scrub = null;
  const st = k === "house" ? null : P._station(k);
  if (k !== "house" && !st) return null;
  const x = k === "house" ? house(P, d) : isStore(k) ? store(P, d, st) : k === "grid" ? grid(P, d, st) : k.startsWith("pv") ? pv(P, d, st) : device(P, d, st);
  // An hour of the timeline is named, so the sentence is not read as "now".
  const when = d.hour ? `<p class="sww">${esc(`${P._hourLabel(d.hour)}, ${t(d.hour.kind === "forecast" ? "bat.forecast" : "bat.measured")}`)}</p>` : "";
  return { title: x.title || st.label, ic: x.ic || st.icon, col: x.col || (st.c === "ink" ? "mute" : st.c), hint: x.hint, group: x.group, foot: x.foot || "",
    body: `${when}<p class="swhead">${esc(hold(x.head))}</p>${x.sub ? `<p class="sws">${esc(hold(x.sub))}</p>` : ""}${x.body}` };
}

export const SHEETV2_STYLE = `
.sheet .shd{border-bottom:0}.sheet:has(.swhead) :is(.sbd,.sft){padding-inline:16px}
.sww{margin:4px 0 0;font-size:14px;color:var(--mute)}.swhead{margin:4px 0 0;font-size:clamp(19px,1.8vw,22px);line-height:1.22;letter-spacing:-.02em;font-weight:600;text-wrap:balance;overflow-wrap:anywhere}.sws{margin:4px 0 0;font-size:14px;line-height:1.45;color:var(--mute)}
.swbar{display:flex;gap:2px;height:14px;margin-top:16px;border-radius:7px;overflow:hidden}.swbar i{display:block;min-width:3px}
.swlv{position:relative;height:14px;margin:16px 0 5px;border-radius:7px;background:var(--surface-alt)}.swlv i{display:block;height:100%;border-radius:7px 0 0 7px;background:var(--bat)}.swlv i.all{border-radius:7px}.swlv u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink)}
.swlt{display:flex;justify-content:space-between;gap:12px;margin:0;font-size:13px;color:var(--mute)}
.swc{margin:18px 0 14px}.swc .t{display:flex;justify-content:space-between;align-items:baseline;gap:12px;min-height:20px;font-size:13px;color:var(--mute)}.swc .t b{font-size:14px;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.swc .swln{position:relative;height:120px;margin-top:28px;border-bottom:1px solid var(--rule-strong);background:linear-gradient(var(--rule) 0 0) 0 33%/100% 1px no-repeat,linear-gradient(var(--rule) 0 0) 0 66%/100% 1px no-repeat}
.sheet .swc .sp{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;background:none}
.swc:not(.neg) .sp>line{display:none}
.swc .cu{position:absolute;top:0;bottom:0;width:0;margin-left:-.75px;border-left:1.5px solid var(--accent);pointer-events:none}.swc .cu::after{content:"";position:absolute;left:-8.75px;top:var(--y);box-sizing:border-box;width:16px;height:16px;margin-top:-8px;border-radius:50%;background:var(--c);border:2px solid var(--surface);box-shadow:0 0 0 1.5px var(--accent)}
.swc .atnow .swnow{display:none}.swc .swday{position:absolute;top:0;bottom:0;margin-left:-.5px;border-left:1px solid var(--rule-strong);pointer-events:none}
.swc .swnow{position:absolute;top:0;bottom:0;margin-left:-.5px;border-left:1px dashed var(--mute);pointer-events:none}
.swc .nw{position:absolute;z-index:1;bottom:100%;left:calc(var(--x)*1%);transform:translateX(calc(var(--x)*-1%));padding:2px 6px;border:0;background:none;color:var(--ink);font:600 12px/18px var(--sans);cursor:pointer}.swc .nw::after{content:"";position:absolute;inset:-14px -10px 0}.swc .nw:hover{color:var(--accent)}
.swc .cu.off::after{display:none}.swc .t b{white-space:nowrap}
.swc input{position:absolute;inset:0 -8px;width:calc(100% + 16px);height:100%;margin:0;padding:0;opacity:0;cursor:ew-resize;touch-action:pan-y}.swc .swln:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}
.swc .swlx{position:relative;height:18px;margin-top:4px;font-size:12px;line-height:18px;color:var(--mute)}.swc .swlx span{position:absolute;white-space:nowrap}.swc .swlx .d{font-weight:600;color:var(--ink)}
.swc .lk2{display:flex;gap:18px;margin-top:8px;font-size:13px;color:var(--mute)}.lk2 span{display:inline-flex;align-items:center;gap:7px}.lk2 i{width:20px;height:2.5px;border-radius:2px;background:var(--c)}.lk2 i.d{background:repeating-linear-gradient(90deg,var(--c) 0 5px,transparent 5px 8px)}
.swr{list-style:none;margin:0;padding:0}.swr li{border-top:1px solid var(--rule)}
.swl{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:0 12px;box-sizing:border-box;width:100%;min-height:50px;margin:0;padding:6px 0;border:0;background:none;color:inherit;font:inherit;font-size:15px;line-height:1.35;text-align:left}button.swl{grid-template-columns:minmax(0,1fr) auto 16px;cursor:pointer}button.swl:hover .n{color:var(--accent)}
.swl .n{min-width:0;overflow-wrap:anywhere}.swl .v{text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.swl b{font-weight:600}.swl small{display:block;font-size:13px;font-weight:400;color:var(--mute)}.swl>svg{color:var(--faint);transform:rotate(-90deg)}.swl .dt{display:inline-block;width:10px;height:10px;margin-right:9px;border-radius:3px;background:var(--c)}
.swpc{margin:34px 0 14px}.swpc .chart{margin:0}.swpc .chart :is(.axis,.mixl){font-size:13px;color:var(--mute)}.swpc .axis.pos{height:18px}.swpc .axis.pos span:not(:only-child):first-child{left:0!important;transform:none}.swpc .axis.pos span:not(:only-child):last-child{left:auto!important;right:0;transform:none}
.sheet h4.swt2{margin:22px 0 8px;font-size:15px;font-weight:600;color:var(--ink)}
.swmore summary{display:flex;align-items:center;justify-content:space-between;min-height:50px;border-top:1px solid var(--rule);font-size:15px;cursor:pointer;list-style:none}.swmore summary::-webkit-details-marker{display:none}.swmore summary svg{color:var(--faint)}.swmore[open] summary svg{transform:rotate(180deg)}
.swl:focus-visible,.swmore summary:focus-visible{outline:2px solid var(--accent);outline-offset:1px;border-radius:8px}
.sheet:has(.swhead) .sft{border-top:1px solid var(--rule)}.sheet:has(.swhead) .sft .btn{background:var(--accent);border-color:var(--accent);color:var(--on-accent,var(--surface));font-weight:600}
@media (max-width:1000px){.sheet:has(.swhead) .shd{padding-left:16px}}
@media (min-width:1001px){.sheet:has(.swhead) .sbd{padding-inline:20px}.swr{display:grid;grid-template-columns:1fr 1fr;gap:0 32px}.swc .swln{height:150px}.sheet:has(.swhead) .sft{justify-content:flex-end;padding-inline:20px}.sheet:has(.swhead) .sft .btn{flex:0 1 auto;padding-inline:24px}}
`;
