// The page "Now" in the V2 design. A sentence on top says where the power comes from and what it costs.
// On a wide screen the tile map follows as before; on a phone a picture with the sun, the grid and the
// battery around the house, the consumers as rows of one card, and two rows for the day and for what comes next.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, isStore, storesOf }, { t, getLocale }, { icon: tileIcon, splitUnit }, { planAnswer, moment }, { lightRow }, { awayNow }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("plan-v2.js"), mod("light-v2.js"), mod("away-v2.js")]);

const n0 = (v) => Math.max(0, v || 0);
const isCar = (st) => st.k === "ev" || st.k.startsWith("ev~");
const isPv = (st) => /^pv\d/.test(st.k);

/** Too narrow for the tile map with a column on either side of the ring. */
export const nowNarrow = (P) => (P.shadowRoot.getElementById("ov")?.clientWidth || P.clientWidth) < 806;

// ---------- the sentence ----------

// What the cars draw and where it comes from. Measured is only the sum: what the surplus allows is
// solar by cause, the rest has the mix of the house.
function carSplit(P, d) {
  const s = d.snapshot;
  const w = n0(s.ev ?? d.ev?.w) + Object.values(s.ev_boxes || {}).reduce((a, x) => a + n0(x), 0);
  const house = n0(s.house), ph = n0(s.pv_to_house), bh = n0(s.battery_to_house), gh = n0(s.grid_to_house);
  if (!(w > 20) || !house) return { w: 0, sun: 0, bat: 0, grid: 0 };
  const spare = Math.min(w, ph, Math.max(0, n0(s.pv_total) - n0(s.bank_dc) - (house - w))), sun = spare >= 50 ? spare : 0;
  const k = house > sun ? Math.min(1, Math.max(0, w - sun) / (house - sun)) : 0;
  return { w, sun: sun + k * (ph - sun), bat: k * bh, grid: k * gh };
}

// The share of the house from sun and battery, and which of them to name.
function own(s) {
  const m = s.mix;
  if (!m || s.estimated || s.house == null) return null;
  const share = n0(m.sun) + n0(m.battery), all = share >= 0.995;
  const who = share < 0.01 ? "grid" : m.battery < 0.01 ? "sun" : m.sun < 0.01 ? "bat" : "both";
  return { who, all, p: all ? 100 : Math.min(99, Math.round(share * 100)) };
}

// In a sentence one decimal is enough: "3,2 kW", "11 kW".
const say = (P, w) => (w >= 1000 ? `${(w / 1000).toLocaleString(P._lang, { maximumFractionDigits: 1 })} kW` : P._fmt(w));

const carLeads = (s, car) => car.w >= 1000 && car.w >= n0(s.house) / 2;

/** The share the sentence names, so the ring does not repeat it. */
export function nowShare(P, s) {
  const o = own(s);
  return !o || carLeads(s, carSplit(P, { ...(P._shown || P._data), snapshot: s })) ? null : Math.round((s.mix.sun + s.mix.battery) * 100);
}

/** The headline and the line below it, for now (kind "live") or an hour of the timeline. */
export function nowAnswer(P, d, kind) {
  const s = d.snapshot, live = kind === "live", tense = live ? "now" : kind === "past" ? "past" : "fc";
  if (s.house == null) return { head: t("hl.na"), sub: "" };
  const o = own(s), car = carSplit(P, d), lead = carLeads(s, car), w = (x) => say(P, x);
  const cars = (P._raw?.evs && (!d.hour || d.evs) ? (d.evs || P._raw.evs) : [d.ev]).filter((e) => e?.w > 20);
  const head = lead ? t("nw.car", { n: cars.length, x: w(car.w), k: tense })
    : o ? t("nw.say", { ...o, k: tense }) : t("hl.est", { x: w(s.house) });
  const exp = n0(s.grid_export), imp = n0(s.grid_import), rate = d.cost_rate;
  if (!live) {
    if (s.estimated) return { head, sub: "" };
    const cost = imp > 20 && rate > 0 ? P._money(rate) : "";
    return { head, sub: t("nw.hour", { fc: kind === "forecast", dir: exp > 20 ? "out" : imp > 20 ? "in" : "", w: w(exp > 20 ? exp : imp), cost }) };
  }
  if (lead) return { head, sub: carSub(P, d, car, cars), keep: true };
  if (!o) return { head, sub: "" };
  if (exp > 20) return { head, sub: t("nw.feed", { w: w(exp), x: rate < 0 ? P._money(-rate) : "" }) };
  const x = rate > 0 ? P._money(rate) : "";
  if (n0(s.grid_to_battery) > 50) return { head, sub: t("nw.batGrid", { x }) };
  if (!o.all) return { head, sub: t(o.who === "grid" ? "nw.cost" : "nw.rest", { x }) };
  if (n0(s.battery_charge) > 50) return { head, sub: t("nw.batSun", { w: w(s.battery_charge) }) };
  const left = o.who !== "sun" ? lasts(P, d) : "";
  return { head, sub: left ? t("nw.lasts", { d: left }) : t("nw.noGrid") };
}

/** How long the one storage that feeds the house still lasts, "" when nobody can say. */
function lasts(P, d) {
  const on = storesOf(d).filter((y) => y.discharge > 20), h = on.length === 1 ? on[0].b.hours_left : null;
  return h > 0 ? P._dur(h >= 2 ? Math.round(h) * 60 : Math.max(5, Math.round(h * 12) * 5)) : "";
}

/** What the grid costs or earns by the hour, "" without a price: on the phone it stands at the pylon. */
function gridMoney(P, d) {
  const s = d.snapshot, rate = d.cost_rate;
  if (s.estimated) return "";
  return n0(s.grid_export) > 20 ? (rate < 0 ? t("nw.earns", { x: P._money(-rate) }) : "") : n0(s.grid_import) > 20 && rate > 0 ? t("nw.anHour", { x: P._money(rate) }) : "";
}

function carSub(P, d, car, cars) {
  const parts = [["sun", car.sun], ["bat", car.bat], ["grid", car.grid]].filter(([, v]) => v >= car.w * 0.05).map(([k]) => k);
  const h = P._hist, ch = h?.price_curve?.cheap, cheap = ch && h.now_index >= ch.start && h.now_index < ch.end;
  const from = car.sun >= car.w * 0.95 ? t("nw.carSun")
    : car.grid >= car.w * 0.95 && d.price != null ? t("nw.carGrid", { x: P._ct(d.price), cheap })
      : parts.length ? t("nw.carFrom", { list: new Intl.ListFormat(getLocale(), { type: "conjunction" }).format(parts.map((k) => t(`nw.src.${k}`))) }) : "";
  const plan = cars.length === 1 && !cars[0].schedule?.paused ? cars[0].schedule?.plan : null, end = plan?.feasible && plan.last_end ? Date.parse(plan.last_end) : 0;
  return [from, end > Date.now() ? t("nw.done", moment(P, end)) : ""].filter(Boolean).join(" ");
}

// ---------- the picture on the phone ----------

// The lines run from middle to middle; the symbols and the ring lie on top of their ends.
const line = (d, c, w, still) => (w > 5 ? `<path class="tr" d="${d}" style="stroke:var(--${c});stroke-width:${Math.max(3, Math.min(11, 2 + Math.sqrt(w) / 11)).toFixed(1)}"/>${still ? "" : `<path class="go" d="${d}" style="stroke:var(--${c})"/>`}` : "");

/** What stands in the picture: the stations of one kind behind one symbol. */
function nodes(P, d) {
  const m = P._model, pv = d.sources.pv.length ? [...m.sources.filter((x) => isPv(x) || x.bank)] : [];
  return { pv, bat: m.sources.filter((x) => isStore(x.k)), grid: m.sources.find((x) => x.k === "grid"), cars: m.consumers.filter((x) => isCar(x) && x.value > 20) };
}
const keyOf = (list, all) => (list.length === 1 && !(all === "sun" && list[0].bank) ? list[0].k : `all:${all}`);

// The charge level of all storages together; unknown as soon as one of them does not tell its size.
function level(list) {
  if (list.length < 2) return list[0]?.soc ?? null;
  const cap = (x) => x.cap || 0;
  return list.every((x) => x.soc != null && cap(x)) ? list.reduce((a, x) => a + x.soc * cap(x), 0) / list.reduce((a, x) => a + cap(x), 0) : null;
}

function picture(P, d) {
  const s = d.snapshot, N = nodes(P, d), car = carSplit(P, d), hasCar = car.w > 20 && N.cars.length > 0, w = (x) => P._fmt(x);
  const y = N.pv.length ? 180 : 78, under = hasCar && car.bat > 5, H = (hasCar ? (under ? 384 : 344) : 266) - (180 - y), off = !!s.estimated;
  const f = Object.fromEntries(["pv_to_house", "pv_to_battery", "pv_to_grid", "battery_to_house", "battery_to_grid", "grid_to_house", "grid_to_battery"].map((k) => [k, n0(s[k])]));
  const c = hasCar ? car : { w: 0, sun: 0, bat: 0, grid: 0 };
  const lines = (N.pv.length ? line(`M50 53 L50 ${y}`, "pv", f.pv_to_house) + (N.bat.length ? line(`M52 54 C76 56 87 90 87 ${y - 32}`, "pv", f.pv_to_battery) : "")
      + (f.pv_to_grid > 5 ? line(`M48 54 C24 56 13 90 13 ${y - 32}`, "pv", f.pv_to_grid) : "") : "")
    + line(`M13 ${y} L50 ${y}`, off ? "idle" : "grid", f.grid_to_house - c.grid, off)
    + (N.bat.length ? line(`M87 ${y} L50 ${y}`, "bat", f.battery_to_house - c.bat)
      + line(`M80 ${y - 24} C70 ${y - 96} 30 ${y - 96} 20 ${y - 24}`, "bat", f.battery_to_grid) + line(`M20 ${y - 24} C30 ${y - 96} 70 ${y - 96} 80 ${y - 24}`, "grid", f.grid_to_battery) : "")
    + (hasCar ? line(`M13 ${y + 58} C13 ${y + 108} 26 ${y + 132} 50 ${y + 132}`, "grid", c.grid) + line(`M87 ${y + 62} C87 ${y + 108} 74 ${y + 132} 50 ${y + 132}`, "bat", c.bat) + line(`M50 ${y} L50 ${y + 132}`, "pv", c.sun) : "");
  // The ring: what the house itself gets, without the cars.
  const parts = s.house == null ? [] : off ? [["idle", 1]] : [["pv", f.pv_to_house - c.sun], ["bat", f.battery_to_house - c.bat], ["grid", f.grid_to_house - c.grid]].filter(([, v]) => v > 0.5);
  const all = parts.reduce((a, [, v]) => a + v, 0), C = 2 * Math.PI * 58;
  let o = 0;
  const arc = parts.map(([k, v]) => { const p = v / all, a = `<circle cx="63" cy="63" r="58" style="stroke:var(--${k})" stroke-dasharray="${Math.max(1, p * C - (parts.length > 1 ? 4 : 0)).toFixed(1)} ${C.toFixed(1)}" stroke-dashoffset="${(-o * C).toFixed(1)}"/>`; o += p; return a; }).join("");
  const house = s.house == null ? null : Math.max(0, s.house - c.w), [num, unit] = splitUnit(w(house));
  const node = (k, cls, at, col, ic, label, more = "") => `<button type="button" class="nwn${cls}" data-v2="open" data-arg="${esc(k)}" data-k="${esc(k)}" aria-haspopup="dialog" style="${at};--c:var(--${col})" aria-label="${esc(label)}">${more}${tileIcon(ic)}</button>`;
  const lab = (cls, at, html) => `<span class="nwl${cls}" style="${at}" aria-hidden="true">${html}</span>`;
  let out = "";
  if (N.pv.length) {
    const v = N.pv.every((x) => (x.bank ? x.bank.na : x.na)) && !(s.pv_total > 0) ? t("offline") : w(n0(s.pv_total));
    out += lab(" tp", "left:50%;top:0", `${esc(t("nw.sun"))} <b>${esc(v)}</b>`) + node(keyOf(N.pv, "sun"), s.pv_total > 0 ? "" : " off", "left:50%;top:53px", "pv", "sun", `${t("nw.sun")}, ${v}`);
  }
  if (N.grid) {
    const g = N.grid, v = g.na ? t("offline") : w(g.value), dir = g.dir === "out" && g.value > 0 ? t("nw.toGrid") : t("n.grid"), money = g.na ? "" : gridMoney(P, d);
    out += node("grid", g.value > 0 && !g.na ? "" : " off", `left:13%;top:${y}px`, g.c, "grid", [dir, v, money].filter(Boolean).join(", ")) + lab("", `left:13%;top:${y + 31}px`, `<b>${esc(v)}</b>${esc(money || dir)}`);
  }
  out += `<button type="button" class="nwr" data-v2="open" data-arg="house" data-k="house" aria-haspopup="dialog" style="top:${y}px" aria-label="${esc(`${t("n.house")}, ${w(house)}`)}"><svg viewBox="0 0 126 126" aria-hidden="true"><circle class="tk" cx="63" cy="63" r="58"/>${arc}</svg><span><b>${esc(num)}${unit ? ` <small>${esc(unit)}</small>` : ""}</b>${esc(t("n.house"))}</span></button>`;
  if (N.bat.length) {
    const soc = level(N.bat), C2 = 2 * Math.PI * 29, inW = n0(s.battery_charge), outW = n0(s.battery_discharge), way = inW > 0 ? "in" : outW > 0 ? "out" : "idle";
    const o = own(s), left = !d.hour && way === "out" && o?.all && o.who !== "sun" ? lasts(P, d) : "";
    const does = left ? t("nw.left", { d: left }) : t(`nw.bat.${way}`, { x: w(inW || outW) }), pct = soc == null ? "" : `${Math.round(soc)} %`;
    out += node(keyOf(N.bat, "bat"), way === "idle" && soc == null ? " off" : "", `left:87%;top:${y}px`, "bat", "bat", [t("n.bat"), pct, does].filter(Boolean).join(", "),
      soc == null ? "" : `<svg class="so" viewBox="0 0 62 62" aria-hidden="true"><circle class="tk" cx="31" cy="31" r="29"/><circle cx="31" cy="31" r="29" style="stroke:var(--bat)" stroke-dasharray="${(Math.min(100, soc) / 100 * C2).toFixed(1)} ${C2.toFixed(1)}"/></svg>`)
      + lab("", `left:87%;top:${y + 35}px`, `<b>${esc(pct || t("n.bat"))}</b>${esc(does)}`);
  }
  if (hasCar) {
    const one = N.cars.length === 1 ? N.cars[0] : null, e = one && (P._raw?.evs || [d.ev]).find((x) => x && (x.box ? `ev~${x.box}` : "ev") === one.k);
    const soc = (d.hour ? d.ev?.soc : e?.soc) ?? null, name = [t(one ? "n.car" : "nw.cars"), one && soc != null ? `${Math.round(soc)} %` : ""].filter(Boolean).join(", ");
    out += node(keyOf(N.cars, "ev"), "", `left:50%;top:${y + 132}px`, "ev", "car", `${name}, ${w(c.w)}`) + lab(under ? "" : " sd", under ? `left:50%;top:${y + 162}px` : `left:calc(50% + 38px);top:${y + 111}px`, `<b>${esc(w(c.w))}</b>${esc(name)}`);
  }
  return `<div class="nwp${P._paused ? " paused" : ""}" style="height:${H}px" role="group" aria-label="${esc(t("flow.title"))}"><svg class="ln" viewBox="0 0 100 ${H}" preserveAspectRatio="none" aria-hidden="true">${lines}</svg>${out}</div>`;
}

function autarky(P) {
  const x = P._hist?.totals?.today || {};
  return share(x.self_sufficiency, "v2.autarky", "v2.autarkyAria") + (x.pv_kwh > 0.05 ? share(x.self_consumption, "v2.quotaNow", "v2.quotaAria") : "");
}
function share(v, label, aria) {
  if (v == null) return "";
  const p = `${Math.round(v * 100)} %`;
  return `<button type="button" class="nwx" data-act="goto" data-tab="bilanz" aria-label="${esc(t(aria, { p }))}"><span class="l">${esc(t(label))}</span><span class="v">${p}</span>${uiIcon("chev", 18)}</button>`;
}

// ---------- the consumers on the phone ----------

function consumers(P, d) {
  const inPicture = new Set(nodes(P, d).cars.map((x) => x.k)), last = (x) => (x.k === "rest" ? 2 : x.k === "more" ? 1 : 0);
  const list = P._model.consumers.filter((x) => !inPicture.has(x.k)).sort((a, b) => last(a) - last(b) || b.value - a.value);
  if (!list.length) return "";
  const top = Math.max(1, ...list.map((x) => x.value));
  return `<h3>${esc(t("n.consumers"))}</h3><ul class="nwu">${list.map((x) => {
    const c = x.c === "ink" ? "mute" : x.c, v = x.na ? t("offline") : P._fmt(x.value), say = isCar(x) ? x.caption : "";
    return `<li><button type="button" class="${x.value > 0 ? "" : "off"}" data-v2="open" data-arg="${esc(x.k)}" data-k="${esc(x.k)}" aria-haspopup="dialog" style="--c:var(--${c})"><span class="cico">${tileIcon(x.icon)}</span>`
      + `<span class="n"><span>${esc(x.label)}</span>${say ? `<small>${esc(say)}</small>` : `<i class="b"><i style="width:${(n0(x.value) / top * 100).toFixed(1)}%"></i></i>`}</span><b>${esc(v)}</b></button></li>`;
  }).join("")}</ul>`;
}

// ---------- the two rows ----------

// What runs next, as the page "Plan" says it.
function nextSay(P) {
  const h = P._hist, rows = h ? P._aheadRows() : [];
  if (!rows.length) return null;
  const f = h.forecast || {}, ni = h.now_index, pk = h.price_curve?.key || "price", ch = h.price_curve?.cheap, many = !!P._raw?.evs;
  const cars = P._cars().map((ev) => ({ ev, hrs: P._carHours(rows, ev), name: many ? P._boxName(ev) : null })).filter((c) => c.hrs.length);
  const done = h.totals?.today?.pv_kwh, left = f.today_pv_kwh == null ? null : done == null ? f.today_pv_kwh : f.left_pv_kwh ?? Math.max(0, f.today_pv_kwh - done);
  return planAnswer(P, rows, { cars, cw: ch ? [ch.start - ni, ch.end - ni] : null, prices: rows.map(({ e }) => e[pk] ?? null), left, tomorrow: f.tomorrow_pv_kwh });
}

function rowsHtml(P) {
  const row = (tab, label, v, small) => `<button type="button" class="nwx" data-act="goto" data-tab="${tab}"><span class="l">${esc(label)}</span><span class="v">${esc(v)}${small ? `<small>${esc(small)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
  const tot = P._hist?.totals?.today, next = nextSay(P), out = [awayNow(P), P._data.away?.active ? "" : lightRow(P)];
  if (tot) out.push(row("bilanz", t("today.title"), t("nw.used", { x: P._kwh(tot.house_kwh) }), [tot.cost_eur != null ? P._money(tot.cost_eur) : "", P._data.sources.pv.length ? t("nw.sunKwh", { x: P._kwh(tot.pv_kwh) }) : ""].filter(Boolean).join(", ")));
  if (next) out.push(row("planen", t(next.live ? "nw.running" : "next.title"), next.head, next.sub));
  return out.join("");
}

// ---------- the parts together ----------

const el = (tag, cls) => Object.assign(document.createElement(tag), { className: cls });

export function nowSetup(P, x) {
  const $ = (id) => P.shadowRoot.getElementById(id);
  x.sub = el("p", "nwsub"); x.pic = el("div", "nwf"); x.use = el("section", "card nwc"); x.rows = el("section", "card nwb");
  x.pic.id = "nwf"; x.use.id = "nwu";
  for (const n of [x.sub, x.pic, x.use, x.rows]) n.dataset.v2n = "";
  $("head").after(x.sub);
  $("map").before(x.pic);
  const low = P.shadowRoot.querySelector("#ov .nowx");
  low.before(x.use);
  low.append(x.rows);
  // Across the width where the picture changes hands with the tile map, also when only Home Assistant's sidebar moves.
  x.nowRo = new ResizeObserver(() => { if (P._data?.snapshot && P._tab === "" && !P._tiles() && nowNarrow(P) !== x.narrow) P._update(); });
  x.nowRo.observe(P);
}

export function nowTeardown(P, x) {
  x.nowRo?.disconnect();
  P.shadowRoot.querySelector(".card.flow")?.classList.remove("nwn1");
}

/** Before the page is drawn: a narrow one hides the tile map, which then costs nothing. */
export function nowBefore(P, x) {
  x.narrow = nowNarrow(P);
  P.shadowRoot.querySelector(".card.flow").classList.toggle("nwn1", x.narrow);
}

/** After the page is drawn: the sentence, on a phone the picture and the consumers, and the rows. */
export function nowDraw(P, x, d, kind) {
  const head = P.shadowRoot.getElementById("head"), s = d.snapshot, pic = !!s && x.narrow && P._view === "tiles";
  head.classList.remove("hl"); // the classic phone page hides its sentence by this class
  if (s) {
    const a = nowAnswer(P, d, kind);
    // On the phone the picture says the rest: money at the grid, time left at the storage.
    if (pic && !a.keep) a.sub = "";
    if (head.textContent !== a.head || head.childElementCount) head.textContent = a.head;
    if (x.sub.textContent !== a.sub) x.sub.textContent = a.sub;
  }
  x.sub.hidden = !s || !x.sub.textContent;
  if (pic) P._model = P._stations(true, true);
  P._put(x.pic, (pic ? picture(P, d) : "") + (s && x.narrow ? autarky(P) : ""));
  x.pic.hidden = !x.pic.childElementCount;
  P._put(x.use, pic ? consumers(P, d) : "");
  x.use.hidden = !x.use.childElementCount;
  P._put(x.rows, rowsHtml(P));
  x.rows.hidden = !x.rows.childElementCount;
}

/** The sheet over several plants, storages or cars: their sum, and each of them one tap away. */
export function allSheet(P, kind) {
  const d = P._shown || P._data, s = d.snapshot, N = nodes(P, d), live = !d.hour;
  const list = { sun: N.pv, bat: N.bat, ev: N.cars }[kind];
  if (!list?.length) return null;
  const soFar = (id, series) => (live ? P._hist?.pv_yield?.[id]?.today ?? P._todayKwh(series) : null), today = (v) => (v == null ? "" : t("nw.today", { x: P._kwh(v) }));
  const rows = list.map((x) => {
    const b = kind === "sun" ? x.bank : null, na = b ? b.na : x.na, w = b ? b.w : x.value;
    const small = kind === "sun" ? today(soFar(b ? b.id : x.id, b ? b.series : x.series)) : kind === "bat" ? [x.soc != null ? `${Math.round(x.soc)} %` : "", x.pill].filter(Boolean).join(", ") : x.caption;
    return { x, na, w: na ? 0 : w, small, icon: b ? b.icon : x.icon, c: x.bank && kind === "sun" ? "bkw" : x.c };
  });
  const inW = n0(s.battery_charge), outW = n0(s.battery_discharge);
  const sum = kind === "sun" ? n0(s.pv_total) : kind === "bat" ? inW || outW : rows.reduce((a, r) => a + r.w, 0), [num, unit] = splitUnit(P._fmt(sum));
  const say = kind === "bat" ? t(inW > 0 ? "nw.allIn" : outW > 0 ? "nw.allOut" : "nw.allIdle") : t(kind === "sun" ? (rows.length > 1 ? "nw.allSun" : "sh.pvOn") : "nw.allCars");
  return {
    title: t(kind === "sun" ? "nw.sun" : kind === "bat" ? "nw.stores" : "nw.cars"), ic: { sun: "sun", bat: "bat", ev: "car" }[kind], col: { sun: "pv", bat: "bat", ev: "ev" }[kind],
    body: `<div class="big"><b>${esc(num)}</b><span>${esc(unit || "")}</span></div><p class="sub">${esc(say)}</p><ul class="nwu">${rows.map((r) => `<li><button type="button" class="${r.w > 0 ? "" : "off"}" data-act="station" data-k="${esc(r.x.k)}" style="--c:var(--${r.c})"><span class="cico">${tileIcon(r.icon)}</span><span class="n"><span>${esc(r.x.label)}</span>${r.small ? `<small>${esc(r.small)}</small>` : ""}</span><b>${esc(r.na ? t("offline") : P._fmt(r.w))}</b>${uiIcon("chev", 18)}</button></li>`).join("")}</ul>`,
  };
}

export const NOWV2_STYLE = `
.card.flow .kpis,.card.flow #fwhen,.card.flow.nwn1 #map,.nowx>:is(#today,#next){display:none}
.card.flow .fhead{align-items:flex-start;margin-bottom:14px}.card.flow .fhead>.info{margin-top:4px}.card.flow .ftitle{display:block;flex:1;min-width:0}
.card.flow .ftitle h2{font-size:22px;line-height:1.2;font-weight:600;letter-spacing:-.015em;text-wrap:balance}
.nwsub{margin:4px 0 0;font-size:14px;color:var(--mute);text-wrap:pretty}
.card.flow.nwn1{padding:16px}.card.flow.nwn1 .fhead{position:static;margin:0;min-height:0}.nwn1 .fhead>.info{display:none}.card.flow.nwn1 .ftitle h2{padding:0;font-size:19px;line-height:1.25}
.nwf{container-type:inline-size}
.nwp{position:relative;max-width:460px;margin:14px auto 4px}.nwp>.ln{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.nwp path{fill:none;vector-effect:non-scaling-stroke;stroke-linecap:round}.nwp .tr{stroke-opacity:.28}.nwp .go{stroke-width:3;stroke-dasharray:2 14;animation:nwgo 1.1s linear infinite}.nwp.paused .go{animation:none}
@keyframes nwgo{to{stroke-dashoffset:-16}}
.nwn{position:absolute;transform:translate(-50%,-50%);width:54px;height:54px;padding:0;border:0;border-radius:50%;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 17%,var(--surface));color:color-mix(in srgb,var(--c) 62%,var(--ink));cursor:pointer}
.nwn>svg:not(.so){width:25px;height:25px}.nwn.off{background:var(--surface-alt);color:var(--mute)}
.nwn .so{position:absolute;inset:-4px;width:calc(100% + 8px);height:calc(100% + 8px);transform:rotate(-90deg)}.nwp circle{fill:none}.nwn .so circle{stroke-width:3.5}.nwp .tk{stroke:var(--surface-alt)}
.nwl{position:absolute;transform:translateX(-50%);text-align:center;font-size:13px;line-height:1.3;color:var(--mute);white-space:nowrap;pointer-events:none;background:var(--surface)}
.nwl b{display:block;font-size:16px;font-weight:600;color:var(--ink)}.nwl.tp b{display:inline;margin-left:3px}.nwl.sd{transform:none;text-align:left}
.nwr{position:absolute;left:50%;width:126px;height:126px;transform:translate(-50%,-50%);border:0;padding:0;border-radius:50%;background:var(--surface);color:var(--mute);font:inherit;cursor:pointer}
.nwr svg{position:absolute;inset:0;width:100%;height:100%;transform:rotate(-90deg)}.nwr circle{stroke-width:9}
.nwr>span{position:absolute;inset:0;display:grid;place-content:center;justify-items:center;font-size:13px;line-height:1.25}.nwr b{font-size:25px;line-height:1.15;font-weight:600;letter-spacing:-.02em;color:var(--ink)}.nwr b small{font-size:14px;font-weight:500;letter-spacing:0;color:var(--mute)}
@container(max-width:290px){.nwr{width:100px;height:100px}.nwr b{font-size:20px}.nwn{width:46px;height:46px}.nwl{font-size:12px}.nwl b{font-size:14px}}
.nwx{display:flex;align-items:center;gap:12px;width:100%;min-height:52px;padding:6px 0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.nwx .l{flex:none;color:var(--mute)}.nwx .v{flex:1;min-width:0;text-align:right;font-weight:600;text-wrap:pretty}.nwx .v small{display:block;font-size:13px;font-weight:400;color:var(--mute);text-wrap:balance}
.nwx>svg,.nwu button>svg{flex:none;color:var(--mute);transform:rotate(-90deg)}
.nwn1 .tl{margin-top:0}
.nwc{margin-top:16px}.nwc h3{margin:0 0 6px;font-size:17px;font-weight:600}
.nwu{list-style:none;margin:0 0 -8px;padding:0}.nwu li+li{border-top:1px solid var(--rule)}
.nwu button{display:flex;align-items:center;gap:12px;width:100%;min-height:56px;padding:7px 0;border:0;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.nwu .cico{width:36px;height:36px}.nwu .cico svg{width:20px;height:20px}.nwu .n{flex:1;min-width:0;display:grid;font-weight:500;overflow-wrap:anywhere}.nwu .n small{font-size:13px;font-weight:400;color:var(--mute)}
.nwu .b{display:block;height:4px;margin-top:6px;border-radius:2px;background:var(--surface-alt)}.nwu .b i{display:block;height:100%;border-radius:2px;background:var(--c)}
.nwu b{white-space:nowrap;font-weight:600;font-variant-numeric:tabular-nums}.nwu .off :is(.n,b){color:var(--mute)}
.sheet .nwu{margin-top:10px}
.nowx .nwb{grid-column:1/-1;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:0 40px;padding-block:4px}
.nwb .nwx{border:0;min-height:60px}
@media(max-width:899px){.nwb .nwx+.nwx{border-top:1px solid var(--rule)}}
.nwx:hover .v,.nwu button:hover .n>span{color:var(--accent)}:is(.nwn,.nwr):hover{box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 40%,transparent)}
:is(.nwn,.nwr,.nwx,.nwu button):focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media(max-width:720px){.nowx,.nwc{margin-top:12px}.card:is(.nwc,.nwb){padding-inline:16px}}
@media(prefers-reduced-motion:reduce){.nwp .go{animation:none}}
`;
