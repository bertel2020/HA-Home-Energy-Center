// The "Plan" page in the V2 design. The first card says in one sentence what runs next, with the plan
// as rows on one time axis above where the power comes from. Below it the storages and, beside them on
// a wide screen, the devices and the tips. What is worked out for the rows comes from the panel.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon, info, storesOf }, { t, clock, getLocale, tipShort }, { icon: tileIcon, guessIcon }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js")]);

const HOUR = 3600e3;
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const pct = (v) => `${Math.round(v)} %`;
const ctRound = (eur) => `${Math.round(eur * 100)} ct`;

// ---------- where the cards stand ----------

/** The order of the page: with V2 the storages come before the devices and the tips go last. */
export function planPlace(P) {
  const $ = (id) => P.shadowRoot.getElementById(id), stack = $("ahead")?.parentElement, grid = $("bat")?.parentElement;
  if (!stack || !grid) return;
  let box = stack.querySelector(".vpl");
  if (P._v2 === !!box) return;
  const next = $("next"), here = !!next?.closest("#pl"); // in the detail of the tiles it stands with the tips
  if (P._v2) {
    box = document.createElement("div");
    box.className = "vpl";
    const col = document.createElement("div");
    col.className = "vcol";
    stack.append(box);
    box.append(grid, col);
    col.append($("apl"), $("tips"));
  } else {
    $("ahead").after($("apl"), grid);
    stack.before($("tips"));
    box.remove();
  }
  if (here) $("tips").after(next);
}

const isWide = (P) => (P.shadowRoot.getElementById("pl")?.clientWidth || 0) >= 820;

/** Two columns on a wide screen, as long as both have something to show. */
export function planFit(P) {
  const box = P.shadowRoot.querySelector("#pl .vpl");
  if (!box) return;
  const shown = (s) => [...box.querySelectorAll(s)].some((el) => !el.hidden);
  const left = shown(".pgrid>section"), right = shown(".vcol>section");
  box.classList.toggle("two", isWide(P) && left && right);
  box.classList.toggle("row", isWide(P) && !left && right);
}

/** The width decides whether the curve is open and which buttons show: draw again when it crosses the line. */
export function planResize(P) {
  const w = isWide(P);
  if (w === P._planW) return;
  P._planW = w;
  if (P._v2 && P._tab === "planen" && P._data) P._update();
}

// ---------- the plan in one sentence ----------

const paused = (b) => !!(b?.bank?.foreign);
const pausedOf = (P, x) => paused(x.b) || (x.kind === "bat" && !!P._houseBat(x.id)?.foreign?.length);

// What runs in the hours ahead: name, from, to (ms), and whether it charges or only takes spare sun.
function runs(P, rows, cars) {
  const out = [], at = (i) => (i < rows.length ? Date.parse(rows[i].e.t) : Date.parse(rows[rows.length - 1].e.t) + HOUR);
  const byHour = new Map(rows.map(({ e }, i) => [Math.floor(Date.parse(e.t) / HOUR), i]));
  const blocks = (list, x) => {
    const idx = [...new Set((list || []).map((v) => byHour.get(Math.floor(Date.parse(v) / HOUR))).filter((i) => i != null))].sort((a, b) => a - b);
    let w = null;
    for (const i of idx) { if (w && w[1] === i) w[1] = i + 1; else { w = [i, i + 1]; out.push({ ...x, w }); } }
  };
  for (const x of storesOf(P._data)) {
    const b = x.kind === "bat" && P._houseBat(x.id);
    if (b?.on && !b.foreign?.length) blocks((b.plan || []).filter((p) => p.wh > 0).map((p) => p.t), { n: P._storeName(x.k), load: true, grid: true });
  }
  for (const c of cars) for (const [a, z] of c.hrs) out.push({ n: c.name || c.ev.name || t("n.car"), load: true, w: [a, z] });
  for (const r of P._hist?.device_runs || []) if (r.id !== "heat_pump" && P._data.house?.devices?.on) blocks(r.hours, { n: r.name, sun: true });
  const hp = P._data.house?.heat_pump;
  if (hp?.on && !hp.foreign?.length) blocks([...(hp.force || []), ...(hp.cheap || [])], { n: t("house.hp.title") });
  const list = out.map(({ w, ...x }) => ({ ...x, a: at(w[0]), z: at(w[1]) }));
  for (const x of P._data.appliances || []) {
    const going = x.state === "running" || x.state === "starting", from = going ? x.since : ["planned", "due"].includes(x.state) ? x.start_at : null;
    if (!from) continue;
    const a = Date.parse(from);
    list.push({ n: x.name, a, z: x.plan?.end && !going ? Date.parse(x.plan.end) : a + (x.program?.minutes || 0) * 6e4, going, due: x.state === "due" });
  }
  // Running already without a planned end: the car on its charger and the devices on spare sun.
  const now = Date.now(), covered = (n) => list.some((x) => x.n === n && x.a <= now && x.z > now);
  const open = [...P._cars().filter((ev) => (ev.w || 0) > 100).map((ev) => ({ n: ev.name || t("n.car"), load: true })), ...(P._data.house?.devices?.items || []).filter((x) => x.on && x.ours && !x.foreign).map((x) => ({ n: x.name }))];
  for (const x of open) if (!covered(x.n)) list.push({ ...x, a: now, z: now, open: true });
  return list.sort((x, y) => x.a - y.a);
}

// "13 Uhr" on the full hour, else "13:20"; `day`: "morgen" when it is not today.
export function moment(P, ms) {
  const iso = new Date(ms).toISOString(), d = new Date(ms);
  const days = Math.round((Date.parse(P._haDate(iso)) - Date.parse(P._haNow().date)) / 864e5);
  const hm = clock(iso, P._haTz());
  return { time: d.getMinutes() ? hm : t("hour", { h: Number(d.toLocaleString("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: P._haTz() })) }), day: days === 1 ? t("dayl.tomorrow") : "" };
}

function names(list) {
  const all = [...new Set(list.map((x) => x.n))], shown = all.length > 3 ? [...all.slice(0, 2), t("pl.more", { n: all.length - 2 })] : all;
  return new Intl.ListFormat(getLocale(), { type: "conjunction" }).format(shown);
}

const starts = (P, list) => {
  const m = moment(P, list[0].a), one = new Set(list.map((x) => x.n)).size === 1;
  return one ? t(list[0].load ? "pl.loadsAt" : "pl.startsAt", { n: list[0].n, ...m }) : t("pl.manyAt", { list: names(list), ...m });
};

/** The headline and the line below it. cw: the cheapest window, dear: the dearest hours (rows from, to, price). */
export function planAnswer(P, rows, { cars, cw, prices, left, tomorrow }) {
  const now = Date.now(), all = runs(P, rows, cars), live = all.filter((x) => x.open || ((x.a <= now || x.going) && x.z > now && !x.due)), later = all.filter((x) => !live.includes(x) && (x.a > now || x.due));
  const group = later.length ? later.filter((x) => x.a - later[0].a < 0.75 * HOUR) : [];
  // The hours from now on in which the sun carries the house (nearly) alone.
  let sun = 0;
  while (sun < rows.length && rows[sun].s?.house > 0 && (rows[sun].s.pv_to_house || 0) / rows[sun].s.house >= 0.8) sun++;
  const sunLine = left >= 0.05 ? t("pl.sunLeft", { x: P._kwh(left) }) : tomorrow != null ? t("pl.sunTomorrow", { x: P._kwh(tomorrow) }) : "";
  const stop = storesOf(P._data).filter((x) => pausedOf(P, x)).map((x) => ({ n: P._storeName(x.k) }));
  // When the next ones run in the cheap hours, what that is worth.
  const price = () => {
    if (!cw || !group.length) return "";
    const i = rows.findIndex(({ e }) => Date.parse(e.t) + HOUR > group[0].a);
    if (i < cw[0] || i >= cw[1]) return "";
    const known = prices.map((v, k) => [v, k]).filter(([v]) => v != null), hi = known.reduce((a, x) => (x[0] > a[0] ? x : a)), h = rows[hi[1]].e.hour;
    const part = prices.slice(cw[0], cw[1]).filter((v) => v != null), avg = part.reduce((a, v) => a + v, 0) / (part.length || 1);
    return part.length ? t(h >= 17 && h <= 22 ? "pl.priceEve" : "pl.price", { lo: ctRound(avg), hi: ctRound(hi[0]) }) : "";
  };
  let head, sub;
  if (live.length) {
    const one = new Set(live.map((x) => x.n)).size === 1, end = moment(P, Math.max(...live.map((x) => x.z)));
    head = one ? live[0].open ? t(live[0].load ? "pl.loadsNow" : "pl.runsNow", live[0]) : t(live[0].load ? "pl.loadsTo" : "pl.runsTo", { n: live[0].n, ...end }) : t("pl.manyNow", { list: names(live) });
    const after = !live.some((x) => x.open) && group.length && group[0].a >= Math.max(...live.map((x) => x.z));
    sub = group.length ? after ? t("pl.then", { what: starts(P, group) }) : `${up(starts(P, group))}.` : sunLine;
  } else if (sun > 1) {
    head = t("pl.sunTo", moment(P, Date.parse(rows[sun - 1].e.t) + HOUR));
    sub = group.length ? `${up(starts(P, group))}.` : sunLine;
  } else if (group.length) {
    head = starts(P, group);
    const rest = later.filter((x) => !group.includes(x));
    sub = price() || (group.every((x) => x.sun) ? t("pl.bySun") : rest.length ? t("pl.then", { what: starts(P, rest.filter((x) => x.a - rest[0].a < 0.75 * HOUR)) }) : sunLine);
  } else { head = t("pl.none"); sub = P._data.away?.active && P._data.ev ? t(P._data.away.period?.to ? "aw.nextRest" : "aw.nextStay") : sunLine; }
  if (stop.length) sub = t("pl.paused", { list: names(stop), n: stop.length });
  return { head: up(head), sub, live: live.length > 0 };
}

// ---------- the first card ----------

const row = (open, label, value, small) => `<button type="button" class="vrow" data-act="ahead" data-k="${open}" aria-haspopup="dialog"><span class="l">${esc(label)}</span><span class="v"><b>${esc(value)}</b>${small ? `<small>${esc(small)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;

/** head: the answer; lanes and price: rows on the axis; sun, money and course: what the lines below say. */
export function planCard(P, { answer, about, lanes, win, chart, sun, money, course, away }) {
  // The details of one line: today and tomorrow, or the cheapest and the dearest hours, one tap apart.
  P._ahTabs = [sun?.tabs, money?.tabs].filter((x) => x?.length > 1);
  const rows = [sun && row(sun.tabs[0][0], t("pl.sun"), sun.value, sun.small), money && row(money.tabs[0][0], t("pl.power"), money.value, money.small), course && row(...course), away].filter(Boolean);
  return `<div class="vah"><div><h3>${esc(answer.head)}</h3>${answer.sub ? `<p>${esc(answer.sub)}</p>` : ""}</div>${about}</div>`
    + (chart ? `<div class="vtl">${lanes ? `<div class="chart vln">${win ? `<i class="vwin" style="left:${win[0]}%;width:${win[1]}%"></i>` : ""}${lanes}</div>` : ""}<p class="vsrc">${esc(t("pl.source"))}</p>${chart}</div>` : "")
    + (rows.length ? `<div class="vrows${["", "", " two", " two three", " two"][rows.length]}">${rows.join("")}</div>` : "");
}

/** Above a detail opened from one of the lines: its sibling. */
export function sheetTabs(P, k) {
  const tabs = P._v2 && P._tab === "planen" && (P._ahTabs || []).find((x) => x.some(([id]) => id === k));
  return tabs ? `<div class="seg vsw" role="group">${tabs.map(([id, label]) => `<button type="button" data-act="ahswap" data-k="${id}" aria-pressed="${id === k}">${esc(label)}</button>`).join("")}</div>` : "";
}

// ---------- a storage ----------

// What becomes of the charge level today: until when it charges and how long it lasts.
function storageAnswer(P, x, o, { charging, atReserve, goal }) {
  const b = x.b, today = P._hist?.hours[P._hist.now_index]?.day;
  const r = o?.reserve_at, tom = r && r.day !== today, end = r ? r.hour + 1 + (tom ? 24 : 0) : null;
  const lasts = r && !atReserve && (goal == null || o.peak_hour == null || end > o.peak_hour) || (r && goal != null && o.peak_hour != null && end > o.peak_hour)
    ? { time: t("hour", { h: (r.hour + 1) % 24 }), day: tom || end >= 24 ? t("dayl.tomorrow") : "" } : null;
  const parts = [];
  if (goal != null && o?.peak_hour != null) parts.push(t(goal >= 99.5 ? "pl.b.full" : "pl.b.loads", { time: t("hour", { h: o.peak_hour % 24 }) }));
  if (lasts) parts.push(t("pl.b.lasts", lasts));
  if (parts.length) return up(parts.join(", "));
  if (atReserve && !charging) return t("pl.b.reserve");
  if (o && b.reserve != null && !charging) return t("pl.b.above");
  return "";
}

// From when it carries the house through the dear hours; only told of a single storage.
function dearFrom(P) {
  const d = P._planDear, h = P._hist;
  if (!d || !h || storesOf(P._data).length !== 1) return "";
  for (let i = d[0]; i < d[1]; i++) {
    const e = h.hours[h.now_index + i];
    if ((e?.snapshot?.battery_to_house || 0) > 100) return t("pl.b.dear", { time: t("hour", { h: e.hour }), day: e.day !== h.hours[h.now_index].day ? t("dayl.tomorrow") : "" });
  }
  return "";
}

/** The card of a storage: `line` draws its bar, `curve` and `ctl` are ready to go in. */
export function storageV2(P, x, { c, charging, discharging, badge, goal, chips, line, curve, ctl, icon }) {
  const b = x.b, o = b.outlook, admin = !!P._hass?.user?.is_admin, at = x.id ? ` data-store="${esc(x.id)}"` : "";
  const atReserve = b.reserve != null && b.soc <= b.reserve + 0.5;
  let top = "";
  if (pausedOf(P, x)) {
    const bank = paused(b), btn = !admin ? "" : bank ? (b.bank.can ? `data-act="bank-take"` : "") : `data-act="house-battery" data-on="1"`;
    top = `<div class="vstop">${uiIcon("warn", 20)}<p>${esc(bank ? t("bank.foreign", { what: t(`bank.fw.${b.bank.foreign.what}`) }) : t("house.bat.foreign"))}</p></div>`
      + (btn ? `<button type="button" class="btn primary vgo" ${btn}${at}>${esc(t("pl.resume"))}</button>` : "");
  } else {
    const head = storageAnswer(P, x, o, { charging, atReserve, goal });
    const last = discharging && b.hours_left != null ? t("pl.b.left", { d: P._dur(b.hours_left * 60) }) : "";
    const car = chips.map(([l, v]) => `${l} ${v}`).join(", ");
    const sub = [last || dearFrom(P), car, !last && !car && !dearFrom(P) && o?.soc_sunset > (b.reserve ?? 0) + 1 && goal == null ? `${t("bat.sunset")} ${pct(o.soc_sunset)}` : ""].filter(Boolean).join(" · ");
    if (head || sub) top = `<div class="vtell">${head ? `<h4>${esc(head)}</h4>` : ""}${sub ? `<p>${esc(sub)}</p>` : ""}</div>`;
  }
  const stored = b.stored_kwh == null ? "" : b.capacity_kwh ? t("pl.b.of", { x: P._kwh(b.stored_kwh, 2), y: P._kwh(b.capacity_kwh, 1) }) : P._kwh(b.stored_kwh, 2);
  const key = `curve~${x.k}`;
  return `<div class="vhd"><span class="cico" style="--c:var(--${c})">${tileIcon(icon)}</span><div class="n"><h3>${esc(b.name)}</h3><p>${esc(up(badge))}</p></div>${!b.capacity_kwh ? info(t("bat.capHint"), t("bat.capHintLabel")) : ""}</div>${top}`
    + `<div class="vbl"><span><b>${pct(b.soc)}</b>${stored ? ` ${esc(stored)}` : ""}</span>${goal != null ? `<span>${o?.peak_hour != null ? esc(t("bat.at", { h: o.peak_hour % 24 })) : esc(t("bat.today"))} <b class="g">${pct(goal)}</b></span>` : ""}</div>${line}`
    + (!curve ? "" : isWide(P) ? curve : `<details class="sctl" data-ctl="${esc(key)}"${P._ctlOpen[key] ? " open" : ""}><summary><h4>${esc(t("pl.b.curve"))}</h4>${uiIcon("chev", 18)}</summary>${curve}</details>`)
    + ctl;
}

// ---------- the devices ----------

const li = (ic, c, name, what, act = "", more = "") => `<li class="vdev"><span class="cico" style="--c:var(--${c})">${tileIcon(ic)}</span><div class="n"><b>${esc(name)}</b><p>${what}</p></div>${act ? `<span class="a">${act}</span>` : ""}${more}</li>`;

/** The appliances with a start window: one sentence each; what a plan costs and its buttons open below. */
export function appliancesV2(P, list) {
  const btn = ([act, k, main], id) => `<button type="button" class="btn${main ? " vmain" : ""}" data-act="${act}" data-id="${esc(id)}"${act === "ap-ready" ? ' aria-haspopup="dialog"' : ""}>${esc(t(k))}</button>`;
  return list.map((x) => {
    const r = P._apRow(x), p = x.plan || {}, planned = ["planned", "ready"].includes(x.state) && x.start_at;
    let what = r.what, act = "", more = "";
    if (planned) what = `<em>${esc(t(x.start_how === "notify" ? "ap.startYou" : "pl.ap.at", { at: P._hm(x.start_at) }))}</em>, ${esc(t("pl.ap.done", { at: P._hm(p.end) }))}${p.late ? `<span class="late">${esc(t("ap.late"))}</span>` : ""}`;
    else if (x.state === "off") what = esc(t("pl.ap.prog", { d: P._dur(x.program.minutes), x: P._kwh(x.program.kwh, 1) }));
    if (r.acts.length > 1) {
      const open = P._apMore === x.id, wide = isWide(P), [first, ...rest] = r.acts;
      act = (wide ? btn(first, x.id) : "") + `<button type="button" class="vib" data-act="ap-more" data-id="${esc(x.id)}" aria-expanded="${open}" aria-label="${esc(t("pl.ap.more", { n: x.name }))}">${uiIcon("more", 20)}</button>`;
      const facts = planned ? [t("pl.ap.by", { at: P._hm(x.finish) }), p.cost != null ? P._apCost(p, p.cost) : "", p.sun != null ? t("ap.sun", { p: pct(p.sun * 100) }) : ""].filter(Boolean).join(" · ") : "";
      if (open) more = `<div class="vdmore">${facts ? `<p>${esc(facts)}</p>` : ""}<div>${(wide ? rest : r.acts).map((a) => btn(a, x.id)).join("")}</div></div>`;
    } else act = r.acts.map((a) => btn(a, x.id)).join("");
    if (r.run != null) more += `<div class="prog" role="progressbar" aria-label="${esc(x.name)}" aria-valuenow="${Math.round(r.run * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${r.run * 100}%"></i></div>`;
    return li(guessIcon(x.icon, x.name), r.c === "mute" ? "dev" : r.c, x.name, what, act, more);
  }).join("");
}

/** The devices on solar surplus: what each one does or waits for. */
export function devicesV2(P, d) {
  const now = Date.now();
  return `<ul class="devs">${d.items.map((x) => {
    const next = (P._hist?.device_runs || []).find((r) => r.id === x.id)?.hours?.map((h) => Date.parse(h)).find((h) => h > now);
    const wait = !d.on ? t("pl.dev.off") : next ? t("pl.dev.at", moment(P, next)) : x.need_w ? t("pl.dev.wait", { w: P._fmt(x.need_w) }) : t("house.dev.noPower");
    const what = x.foreign ? t("house.dev.foreign") : x.ours ? t("pl.dev.ours") : x.on ? t("house.dev.manual") : wait;
    const order = isWide(P) && d.on && !x.foreign && x.need_w ? `, ${t(x.before_car ? "house.dev.before" : "house.dev.after")}` : "";
    return li(guessIcon(x.icon, x.name), "dev", x.name, esc(up(what) + order));
  }).join("")}</ul>`;
}

// ---------- the tips ----------

/** A card of its own at the end: the first tip open, the others behind one line. */
export function tipsV2(P, tips, icons) {
  const one = (x) => {
    const { title, text, value } = tipShort(x);
    return `<article class="vtip" style="--c:var(--${x.c === "ink" ? "mute" : x.c})"><span class="cico">${tileIcon(icons[x.id] || "dots")}</span><div><h4>${esc(title)}</h4><p>${esc([value && up(value), text].filter(Boolean).join(". "))}</p>${x.id === "base_load" ? `<button type="button" class="btn vgo" data-act="base" data-k="open">${esc(t("bl.title"))}</button>` : ""}</div></article>`;
  };
  const [first, ...rest] = tips;
  return `<h3>${esc(t(rest.length ? "tips" : "pl.tip"))}</h3>${one(first)}`
    + (rest.length ? `<details class="tmore"${P._tipsOpen ? " open" : ""}><summary><span>${esc(t("tips.more", { n: rest.length }))}</span>${uiIcon("chev", 18)}</summary>${rest.map(one).join("")}</details>` : "");
}

// Only with V2 on the page (look-v2.js adds it).
export const PLANV2_STYLE = `
#pl .stack,.vpl,.vcol{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;align-items:start}
.vpl.two,.vpl.row .vcol{grid-template-columns:repeat(2,minmax(0,1fr))}.vpl:not(:has(section:not([hidden]))),.vcol:not(:has(>section:not([hidden]))){display:none}
#pl .vpl .pgrid{grid-template-columns:minmax(0,1fr)!important;gap:12px}
.vpl>.pgrid:not(:has(>section:not([hidden],.dwoff))){display:none}
@media (min-width:880px){#pl .stack,.vpl,.vcol,#pl .vpl .pgrid{gap:16px}}
#pl .card{padding:16px}@media (min-width:880px){#pl .card{padding:20px}}
.vah{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}.vah h3{margin:0;font-size:clamp(19px,1.8vw,22px);line-height:1.22;font-weight:600;letter-spacing:-.015em;text-wrap:balance;overflow-wrap:anywhere}.vah p{margin:4px 0 0;font-size:14px;line-height:1.4;color:var(--mute);text-wrap:pretty}
.vtip .vgo{margin-top:10px;min-height:44px}
.vah>div:first-child{min-width:0}.vah .info{flex:none}
#ahead{container-type:inline-size}
.ahead .vtl{margin-top:18px}.ahead .vtl .chart{margin-top:0}
.vtl .vln{padding-bottom:8px}.vtl .vwin{position:absolute;top:0;bottom:-33px;border-radius:5px 5px 0 0;background:color-mix(in srgb,var(--ok) 13%,transparent);pointer-events:none}
.vtl .chart rect.bd.cheap{opacity:.13}
.vln :is(.dband,.cband,.pband){margin:0;border-bottom:1px solid var(--rule)}
.vln .dlanes{margin:0}.vln .dband{height:46px}.vln .dband>i{top:28px;height:10px;border-radius:5px}.vln .dband .cl{top:auto;bottom:4px;font-size:13px;margin-left:8px}.vln .dband .cl.e{margin:0 8px 0 0}
.vln :is(.dband,.cband,.pband) .pbl{top:3px;font-size:13px;font-weight:400;color:var(--mute)}
.vln .cband{height:60px;margin-top:0;border-top:24px solid transparent}.vln .cband .pbl{top:-21px}.vln .cband .cl{font-size:13px;z-index:1;text-shadow:0 0 3px var(--surface),0 0 3px var(--surface),0 0 3px var(--surface)}
.vln .pband{height:64px;border-top:24px solid transparent;border-bottom-width:0;margin-bottom:22px}.vln .pband .pbl{top:-21px}.vln .pband .pv{font-size:13px}.vln .pband .pv.lo{bottom:auto!important;top:calc(100% + 2px);margin:0}
.vln .pband rect.cw{display:none}
.vln .pband .pw{position:absolute;top:0;bottom:0;right:0;display:flex;align-items:center;justify-content:center;padding:0 4px 0 28px;font-size:13px;line-height:1.35;text-align:center;text-wrap:balance;color:var(--mute)}
.vsrc{margin:0 0 6px;padding-top:4px;border-top:1px solid var(--rule);font-size:13px;color:var(--mute)}.vln+.vsrc{position:relative}
#ahead .vtl .vsrc+.chart>.ymax{left:auto;right:0;top:-24px;transform:none}
#ahead .vtl .vsrc+.chart>svg{height:104px}@container (min-width:760px){#ahead .vtl .vsrc+.chart>svg{height:140px}}
.vtl .mixl .cw i{background:color-mix(in srgb,var(--ok) 20%,transparent);box-shadow:inset 0 0 0 1px var(--ok)}
.vrows{margin:12px 0 -8px}.vrows .vrow .l{flex:none}.vrow .v{flex:1;min-width:0;display:grid;text-align:right;text-wrap:balance}.vrow .v b{font-weight:600}.vrow .v small{font-size:13px;color:var(--mute)}
.vrow:is([data-act=ahead],[data-act=aw-form])>svg{transform:rotate(-90deg)}
@container (min-width:760px){.vrows.two{display:grid;grid-template-columns:1fr 1fr;gap:0 40px}.vrows.three>:last-child{grid-column:1/-1}}
@container (min-width:1040px){.vrows.three{grid-template-columns:repeat(3,auto)}.vrows.three>:last-child{grid-column:auto}}
.vsw{display:flex;margin:0 0 14px}.vsw button{flex:1;justify-content:center;min-height:40px}
/* A storage */
.vpl .vhd p{display:block;font-size:13px}.vpl .vtell{margin-top:14px}.vtell h4{margin:0;font-size:17px;line-height:1.25;font-weight:600;letter-spacing:-.01em;text-wrap:balance}.vtell p{margin:3px 0 0;font-size:14px;line-height:1.4;color:var(--mute)}
.vbl{display:flex;align-items:baseline;justify-content:space-between;gap:4px 12px;flex-wrap:wrap;margin:16px 0 9px;font-size:13px;color:var(--mute)}.vbl b{font-size:18px;font-weight:600;color:var(--ink)}.vbl b.g{color:color-mix(in srgb,var(--bat) 62%,var(--ink))}
.vpl .line{margin:0 0 40px}.vpl .line .lb.dn{top:calc(100% + 9px)}
.vstop{display:flex;gap:10px;margin-top:14px;padding:11px 12px;border-radius:12px;background:var(--warn-soft)}.vstop svg{flex:none;color:var(--warnc)}.vstop p{margin:0;font-size:14px;line-height:1.4}.vgo{width:100%;min-height:44px;margin-top:10px}
#pl .vpl details.sctl{margin-top:0}#pl .vpl .chart.soc+details.sctl{margin-top:14px}#pl .vpl details.sctl:last-child{margin-bottom:-10px}#pl .vpl details.sctl[open]:last-child{margin-bottom:0}
#pl .vpl details.sctl>summary{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:0 12px;min-height:52px}
#pl .vpl details.sctl>summary h4{font-size:14px;font-weight:400;color:var(--mute);grid-row:1/3}#pl .vpl details.sctl>summary>svg{grid-column:3;grid-row:1/3;color:var(--mute)}
#pl .vpl details.sctl>summary .badge{justify-self:end;padding:0;border:0;background:none;font-size:14px;font-weight:600;color:color-mix(in srgb,var(--c) 45%,var(--ink))}#pl .vpl details.sctl>summary .sv{grid-column:2;text-align:right}
#pl .vpl details.sctl[open]>summary .sv{visibility:visible}#pl .vpl details.sctl .chart.soc{margin:4px 0 16px}
/* The devices */
#pl .apl .chead{min-height:0;margin:0 0 6px}#pl .apl .chead h3,#tips h3{font-size:16px;line-height:1.3;letter-spacing:0}
.apl .devs{margin:0}.vdev{display:grid;grid-template-columns:40px minmax(0,1fr) auto;align-items:center;gap:0 12px;padding:12px 0;border-top:1px solid var(--rule)}.vdev:first-child{border-top:0;padding-top:6px}.vdev:last-child{padding-bottom:0}
.vdev .cico{width:40px;height:40px;border-radius:12px}.vdev .cico svg{width:22px;height:22px}.vdev .n{min-width:0}.vdev .n b{display:block;font-size:15px;line-height:1.3;font-weight:600;overflow-wrap:anywhere}
#pl .vdev p{margin:1px 0 0;font-size:14px;line-height:1.4;color:var(--mute)}.vdev p::first-letter{text-transform:uppercase}.vdev em{font-style:normal;font-weight:600;color:color-mix(in srgb,var(--dev) 72%,var(--ink))}.vdev .a{display:flex;align-items:center}.vdev .btn{min-height:44px}.vdev .a .vib{margin-block:0}
.vdev .vib svg{transform:rotate(90deg)}.vdev .vmain{color:var(--accent)}.vdev .vdmore{grid-column:2/4;margin-top:8px}.vdev .vdmore>div{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}.vdev .prog{grid-column:2/4}
#pl #house>.bank{padding:8px 0 0;margin-top:12px}#pl #aplin[hidden]+#house>.bank:first-child{margin-top:-8px;padding-top:0}#pl #house .swh{margin:0}#pl #house h4{font-size:14px;font-weight:400;letter-spacing:0;text-transform:none;color:var(--mute)}#pl #house>.bank>p:last-child{margin-bottom:0}
@media (max-width:360px){.vdev{gap:0 10px}.vdev .btn{padding-inline:10px}}
/* The tips */
#pl #tips{margin:0;padding:16px;border:1px solid var(--rule);border-radius:var(--r);background:var(--surface)}@media (min-width:880px){#pl #tips{padding:20px}}#tips h3{margin:0 0 10px;font-weight:600}
.vtip{display:flex;align-items:flex-start;gap:12px}.vtip .cico{width:40px;height:40px;border-radius:12px}.vtip .cico svg{width:22px;height:22px}.vtip h4{margin:0;font-size:15px;line-height:1.3;font-weight:600}.vtip p{margin:2px 0 0;font-size:14px;line-height:1.4;color:var(--mute)}
#tips details .vtip{padding:12px 0;border-top:1px solid var(--rule)}#tips details .vtip:last-child{padding-bottom:0}
#tips .tmore{margin-top:12px}#tips .tmore>summary{display:flex;align-items:center;justify-content:space-between;min-height:48px;margin-bottom:-10px;border-top:1px solid var(--rule);font-size:14px;color:var(--mute)}#tips .tmore[open]>summary{margin-bottom:0}
#tips .tmore>summary svg{transition:transform .15s}#tips .tmore[open]>summary svg{transform:rotate(180deg)}
@media (prefers-reduced-motion:reduce){#tips .tmore>summary svg{transition:none}}
`;
