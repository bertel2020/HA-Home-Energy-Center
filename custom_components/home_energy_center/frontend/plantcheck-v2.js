// The plant check in the V2 design: what the storages still hold and whether the roofs yield as much as a year ago.
// The first card answers whether a part stands out and shows its months beside those of the year before;
// beside it (below on a phone) every part has a row. A row opens the part's window.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon, guessPv }, { hold }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const RATED = ["ok", "watch", "high", "fine", "held"]; // compared with a year before
const EARLY = ["new", "few", "anew"];

export const plantIcon = (x) => (x.kind === "store" ? "bat" : x.sym || guessPv(x.name, x.id));
const color = (x) => (x.state === "high" ? "warnc" : x.kind === "store" ? "bat" : "pv");
const isStore = (x) => x.kind === "store";
// The modules at a balcony storage bear the plant's name, as the storage does.
const nameOf = (x) => (x.state === "show" && x.store ? t("pc.mods", { name: x.name }) : x.name);
const num = (P, v, d = 0) => v.toLocaleString(P._lang, { minimumFractionDigits: d, maximumFractionDigits: d });
// A small storage needs the second digit to show its age.
const kwh = (P, v, x) => `${num(P, v, isStore(x) && v < 5 ? 2 : 1)}\u00a0kWh`;
const at = (iso) => new Date(`${iso.length === 7 ? `${iso}-01` : iso}T12:00:00`);
const date = (P, d, o = { day: "numeric", month: "long" }) => d.toLocaleDateString(P._lang, d.getFullYear() === new Date().getFullYear() ? o : { ...o, year: "numeric" });
const month = (P, d) => d.toLocaleDateString(P._lang, { month: "long", year: "numeric" });
const plus = (iso, n) => { const d = at(iso); d.setDate(d.getDate() + n); return d; };
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const less = (x) => t(x.back > 1 ? "pc.lessGood" : "pc.less", { p: -x.pct });

/** How a part compares, in a few words. */
function words(x) {
  if (x.state === "show") return t("pc.w.show");
  if (x.state === "held") return t("pc.w.held");
  if (x.state === "few") return t(isStore(x) ? "pc.w.few" : "pc.w.gaps");
  if (x.state === "anew") return t("pc.w.anew");
  if (x.state === "watch") return t("pc.w.watch");
  if (x.pct == null) return t("dc.none");
  if (x.state === "high") return less(x);
  if (x.state === "fine") return t("dc.wordsOk", { x: less(x) });
  if (isStore(x)) return x.pct >= -5 ? t("pc.w.ages") : less(x);
  return x.pct >= 15 ? t("dc.more.year", { p: x.pct }) : x.pct > -10 ? t("dc.usual") : t("pc.w.range");
}

const worst = (list, state) => list.filter((x) => x.state === state).sort((a, b) => a.pct - b.pct)[0];
const parts = (P) => (P._plant?.available && P._plant.parts) || [];

/** What the balance's row says. */
export function plantWords(P) {
  const list = parts(P), high = list.filter((x) => x.state === "high"), watch = worst(list, "watch"), rated = list.filter((x) => RATED.includes(x.state));
  if (high.length > 1) return t("pc.rowMany", { n: high.length });
  if (high.length) return `${high[0].name}: ${words(high[0])}`;
  if (watch) return t("pc.headWatch", { name: watch.name });
  if (!list.length) return "";
  if (!rated.length) return list.every((x) => x.state === "show") ? up(t("pc.w.show")) : t("dc.rowNew");
  return t(calm(list) || "pc.headOk");
}

// "In order" is said only where every part that gets a verdict has a good one: the sentence for what there is.
function calm(list) {
  const own = list.filter((x) => x.state !== "show");
  if (!own.length || !own.every((x) => x.state === "ok" && (!isStore(x) || x.pct >= -5) && x.pct > -10)) return null;
  const s = own.some(isStore), r = own.some((x) => !isStore(x));
  return s && r ? "pc.headCalm" : s ? "pc.headCalmStore" : "pc.headCalmRoof";
}

// ---------- the months ----------

const nowMonth = (P, m) => m === P._plant?.day?.slice(0, 7);
const manyYears = (x) => x.months[0].m.slice(0, 4) !== x.months[11].m.slice(0, 4);

function readout(P, x, i) {
  const { m, v, prev, y } = x.months[i];
  const name = at(m).toLocaleDateString(P._lang, { month: "long", ...(manyYears(x) ? { year: "numeric" } : {}) });
  return t("dc.read", { m: nowMonth(P, m) ? t("dc.soFar", { m: name }) : name, v: v == null ? t("noValues") : kwh(P, v, x), y, p: prev == null ? "" : kwh(P, prev, x) });
}

const odd = (x, i) => x.state === "high" && !!x.since && x.months[i].m >= x.since.slice(0, 7);

// What a storage holds hardly changes: a line over a part of the scale, as bars from zero would all look the same.
function scale(x) {
  const all = x.months.flatMap((m) => [m.v, m.prev]).filter((v) => v != null);
  const lo = Math.max(0, Math.floor(Math.min(...all) - 0.7)), hi = Math.ceil(Math.max(x.set || 0, ...all) + 0.01);
  return { lo, hi, X: (i) => (i + 0.5) / 12 * 100, Y: (v) => (1 - (v - lo) / (hi - lo)) * 100 };
}

function marks(x, i) {
  const { X, Y } = scale(x), v = x.months[i].v;
  return `<span class="cur" style="left:${(i / 12 * 100).toFixed(2)}%"></span><span class="dot${odd(x, i) ? " w" : ""}" style="left:${X(i).toFixed(2)}%;top:${v == null ? 0 : Y(v).toFixed(2)}%"${v == null ? " hidden" : ""}></span>`;
}

function lines(P, x) {
  const { lo, hi, X, Y } = scale(x), thin = 'vector-effect="non-scaling-stroke"', from = x.months.findIndex((_, i) => odd(x, i));
  const level = (v, more) => `<line x1="0" x2="100" y1="${Y(v).toFixed(2)}" y2="${Y(v).toFixed(2)}" ${more} ${thin}/>`;
  // A month without a value interrupts the line.
  const line = (of, c, w) => {
    let d = "", on = false;
    x.months.forEach((m, i) => { const v = of(m, i); if (v == null) { on = false; return; } d += `${on ? "L" : "M"}${X(i).toFixed(2)} ${Y(v).toFixed(2)}`; on = true; });
    return d && `<path d="${d}" fill="none" stroke="var(--${c})" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${thin}/>`;
  };
  return `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${[lo, (lo + hi) / 2, hi].map((v) => level(v, 'stroke="var(--rule)"')).join("")}${x.set ? level(x.set, 'stroke="var(--mute)" stroke-dasharray="4 4"') : ""}`
    + `${line((m) => m.prev, "prev", 2)}${line((m) => m.v, "bat", 2.5)}${from >= 0 ? line((m, i) => (i >= from - 1 ? m.v : null), "odd", 2.5) : ""}</svg>`
    + `<span class="ax" style="top:2px">${esc(num(P, hi))} kWh</span><span class="ax" style="bottom:2px">${esc(num(P, lo))} kWh</span>`;
}

function chart(P, x, key, title) {
  if (!x.months.some((m) => m.v != null || m.prev != null)) return "";
  const i = P._plantM ?? 11, store = isStore(x), before = x.months.some((m) => m.prev != null), many = manyYears(x), y = x.months[11].m.slice(0, 4), now = many ? t("dc.last12") : y;
  const top = Math.max(...x.months.flatMap((m) => [m.v || 0, m.prev || 0]), 0.001) * 1.05, bar = (v, c) => `<i class="${c}" style="height:${((v || 0) / top * 100).toFixed(1)}%"></i>`;
  const good = x.months.some((m) => m.prev != null && Number(m.m.slice(0, 4)) - m.y > 1); // less for longer than a year: beside the last good one
  const key_ = (c, text) => `<span><i class="${c}"></i>${esc(text)}</span>`;
  return `<div class="dcm pcm"><div class="t"><span>${esc(title)}</span><b class="ro">${esc(readout(P, x, i))}</b></div>`
    + `<div class="dcp pcp${store ? " ln" : ""}" data-pc="${esc(x.id)}">${store ? lines(P, x) + marks(x, i) : x.months.map((m, n) => `<span class="${n === i ? "on" : ""}">${before ? bar(m.prev, "p") : ""}${bar(m.v, odd(x, n) ? "w" : "")}</span>`).join("")}`
    + `<input type="range" min="0" max="11" step="1" value="${i}" data-pcm="${key}" aria-label="${esc(t("dc.pick"))}" aria-valuetext="${esc(readout(P, x, i))}"></div>`
    + `<div class="dcx" aria-hidden="true">${x.months.map((m) => `<span>${esc(at(m.m).toLocaleDateString(P._lang, { month: "narrow" }))}</span>`).join("")}</div>`
    + `<div class="dcl">${before ? key_("p", good ? t("pc.goodYear") : many ? t("dc.yearBefore") : String(y - 1)) : ""}${key_(store ? "b" : "", now)}${x.months.some((_, n) => odd(x, n)) ? key_("w", t("dc.odd", { x: now })) : ""}${store && x.set ? key_("d", t("pc.entered")) : ""}</div></div>`;
}

/** Another month was chosen: only the mark and the reading change. */
export function pickPlant(P, box, i) {
  const x = parts(P).find((d) => d.id === box.dataset.pc);
  if (!x) return;
  P._plantM = i;
  const text = readout(P, x, i), input = box.querySelector("input");
  if (isStore(x)) {
    box.querySelectorAll(".cur,.dot").forEach((s) => s.remove());
    input.insertAdjacentHTML("beforebegin", marks(x, i));
  } else box.querySelectorAll(":scope>span").forEach((s, n) => s.classList.toggle("on", n === i));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The mouse over the chart chooses the month under it. */
export function hoverPlant(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".pcp");
  if (!box) return;
  const r = box.getBoundingClientRect(), i = Math.max(0, Math.min(11, Math.floor((e.clientX - r.left) / r.width * 12)));
  if (i !== (P._plantM ?? 11)) pickPlant(P, box, i);
}

// ---------- the page ----------

const answer = (ic, c, title, sub, more = "") => `<div class="dcans" style="--c:var(--${c})"><span class="bi">${ic}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>${more}`;
const chartName = (x) => t(isStore(x) ? "pc.holds" : "pc.yield");
const details = (x) => `<div class="dcfoot"><button type="button" class="btn" data-act="ahead" data-k="plant:${esc(x.id)}" aria-haspopup="dialog">${esc(t("dc.details"))}</button></div>`;
const daysOf = (x) => t(x.days === 1 ? "pc.day" : "pc.days", { n: x.days });

function headline(P, list) {
  const f = worst(list, "high"), w = worst(list, "watch");
  if (f) {
    const sub = isStore(f) ? t(f.back > 1 ? "pc.subStoreGood" : "pc.subStore", { x: kwh(P, f.now, f), y: kwh(P, f.ref, f) })
      : `${t("pc.clear", { x: less(f) })} ${f.other ? t("pc.notWeather", { name: f.other.name }) : t("pc.twoWeeks")}`;
    return answer(tileIcon(plantIcon(f)), "warnc", t(isStore(f) ? "pc.headStore" : "pc.headRoof", { name: f.name }), sub, chart(P, f, "page", chartName(f)) + details(f));
  }
  if (w) return answer(uiIcon("clock", 24), "mute", t("pc.headWatch", { name: w.name }), `${t(isStore(w) ? "pc.subWatchStore" : "pc.subWatch", { d: daysOf(w), p: -w.pct })} ${t("pc.untilTwo")}`, chart(P, w, "page", chartName(w)) + details(w));
  const first = list.find((x) => x.months.some((m) => m.v != null)), own = list.filter((x) => x.state !== "show");
  const pic = first ? chart(P, first, "page", t("pc.of", { name: nameOf(first), x: chartName(first) })) : "";
  if (!own.length) return answer(tileIcon(plantIcon(list[0])), "pv", t("pc.headShow"), t(list[0].store ? "pc.showStore" : "pc.show"), pic);
  if (own.every((x) => EARLY.includes(x.state))) {
    const store = own.find((x) => isStore(x) && x.now != null), since = own.filter((x) => x.state === "new" && x.first).map((x) => x.first).sort()[0];
    const when = since ? t("pc.subNew", { s: date(P, at(since)), y: month(P, plus(since, 395)) }) : own.some((x) => x.state === "anew") ? t("pc.subAnew") : own.every((x) => x.now == null) ? t("dc.subNoData") : t("dc.subGaps");
    return answer(uiIcon("clock", 24), "mute", store && own.some((x) => !isStore(x)) ? t("pc.headMeasured", { name: store.name }) : t("dc.headNew"), store ? `${t("pc.storeHolds", { x: kwh(P, store.now, store), name: store.name })} ${when}` : when, pic);
  }
  const store = own.find((x) => isStore(x) && x.now != null), roofs = own.some((x) => !isStore(x) && x.state === "ok"), all = calm(list);
  const sub = own.some((x) => x.state === "fine") ? t("pc.subFine") : store && roofs ? t("pc.subBoth", { name: store.name, x: kwh(P, store.now, store) }) : store ? t("pc.storeHolds", { name: store.name, x: kwh(P, store.now, store) }) : t("pc.subRoofs");
  return answer(uiIcon("check", 24), "ok", t(all || "pc.headOk"), sub, pic);
}

function row(P, x) {
  const high = x.state === "high";
  return `<li><button type="button" class="brow" data-act="ahead" data-k="plant:${esc(x.id)}" aria-haspopup="dialog" style="--c:var(--${color(x)})"><span class="bi">${tileIcon(plantIcon(x))}</span>`
    + `<span class="n">${esc(nameOf(x))}<small${high ? ' class="dcflag"' : ""}>${high ? uiIcon("warn", 14) : ""}<span>${esc(hold(words(x)))}</span></small></span>`
    + `<span class="v">${x.now != null ? `<b>${esc(kwh(P, x.now, x))}</b>` : ""}<small>${esc(x.now == null ? t("noValues") : isStore(x) ? (x.set ? t("pc.outOf", { x: kwh(P, x.set, x) }) : "") : t("pc.onClear"))}</small></span>${uiIcon("chev", 16)}</button></li>`;
}

/** The whole page, in every state. */
export function plantPage(P) {
  const x = P._plant, say = (title, text, more = "") => `<div class="bgrid"><section class="card">${answer(tileIcon("roof"), "mute", title, text)}${more}</section></div>`;
  if (!P._hasPlant()) return say(t("pc.none"), t("pc.noneText"), P._hass?.user?.is_admin ? `<div class="dcfoot"><button type="button" class="btn" data-act="dw-set" data-k="sun">${esc(t("pc.setup"))}</button></div>` : "");
  if (!x) return P._plantLoading || !P._plantAt ? say(t("pc.title"), t("pc.computing")) : say(t("pc.title"), t("pc.failed"), `<div class="dcfoot"><button type="button" class="btn" data-act="plant-retry">${esc(t("retry"))}</button></div>`);
  if (!x.available) return say(t("pc.title"), t("pc.unavailable"));
  const list = x.parts;
  if (!list.length) return say(t("pc.none"), t("pc.noneText"));
  const note = [list.some(isStore) && t("pc.noteStore"), list.some((d) => !isStore(d)) && t("pc.noteRoof"), list.some((d) => d.state !== "show") && t("pc.note")].filter(Boolean).join(" ");
  return `<div class="bgrid"><section class="card bmain">${headline(P, list)}</section><div class="bcol"><section class="card brows"><h4 class="dch">${esc(t("dc.n30"))}</h4><ul>${list.map((d) => row(P, d)).join("")}</ul></section><p class="dcnote">${esc(hold(note))}</p></div></div>`;
}

// ---------- the window of one part ----------

const line = (n, v = "", s = "", more = "") => `<li${more ? ' class="wide"' : ""}><div class="swl"><span class="n">${esc(n)}</span><span class="v">${v ? `<b>${esc(v)}</b>` : ""}${s ? `<small>${esc(hold(s))}</small>` : ""}</span></div>${more ? `<div class="pctk">${more}</div>` : ""}</li>`;
const button = (act, x, text, more = "") => `<button type="button" class="btn" data-act="${act}" data-k="${esc(x.id)}"${more}>${esc(text)}</button>`;

function storeRows(P, x, admin) {
  const take = admin && x.take && x.state !== "high", since = x.first && x.first > `${Number(P._plant.day.slice(0, 4)) - 1}${P._plant.day.slice(4)}` ? date(P, at(x.first)) : "";
  const entered = x.set ? t("pc.isSet", { x: kwh(P, x.set, x) }) : t("pc.notSet");
  return [
    x.now != null && line(t("pc.holdsNow"), kwh(P, x.now, x), t("pc.n30")),
    x.avg != null ? line(t("pc.avg"), kwh(P, x.avg, x), entered, take ? `<p>${esc(t("pc.takeWhy"))}</p>${button("plant-take", x, t("pc.take", { x: kwh(P, x.take, x) }), ` data-v="${x.take}"`)}` : "") : x.set && line(t("pc.entered"), kwh(P, x.set, x), t("pc.later")),
    x.ref != null && line(up(t(x.back > 1 ? "pc.lastGood" : "pc.yearAgo")), kwh(P, x.ref, x)),
    x.eta != null && line(t("pc.eta"), `${x.eta} %`, x.eta_set ? t("pc.isSet", { x: `${num(P, x.eta_set)} %` }) : ""),
    x.out != null && line(since ? t("pc.outSince", { d: since }) : t("pc.out"), `${num(P, x.out)} kWh`, x.now ? t("pc.cycles", { n: num(P, x.out / x.now) }) : ""),
  ];
}

function roofRows(P, x) {
  const y = Number(P._plant.day.slice(0, 4)) - x.back, day = (v) => t("pc.perDay", { x: kwh(P, v, x) });
  return [
    x.now != null && line(t("pc.clearNow"), day(x.now), t("pc.best3")),
    x.ref != null && line(t("pc.sameTime", { y }), day(x.ref), x.back > 1 ? t("pc.lastGood") : ""),
    x.other && x.pct != null && line(t("pc.toCompare", { name: x.other.name }), `${x.other.pct > 0 ? "+" : x.other.pct < 0 ? "−" : ""}${Math.abs(x.other.pct)} %`, x.state === "high" ? t("pc.noWeather") : ""),
  ];
}

function sheetWords(P, x) {
  const store = isStore(x), down = x.state === "high" || x.state === "watch" || x.state === "fine";
  const head = x.now == null ? up(words(x)) : down ? t(store ? "pc.shStoreLess" : "pc.shRoofLess", { x: less(x) })
    : store ? t("pc.shStore", { x: kwh(P, x.now, x) }) : x.pct != null && x.state === "ok" && x.pct > -10 && x.pct < 15 ? t("pc.shRoofUsual") : t("pc.shRoof", { x: kwh(P, x.now, x) });
  if (x.state === "show") return [head, t(x.store ? "pc.showStore" : "pc.show")];
  if (x.state === "held") return [head, t("pc.held")];
  if (x.state === "few") return [head, t(store ? "pc.fewStore" : "dc.subGaps")];
  if (x.state === "anew") return [head, t("pc.subAnew")];
  if (x.state === "watch") return [head, `${t("pc.onlyFor", { d: daysOf(x) })} ${t(store ? "pc.maybeCold" : "pc.maybeWeather")} ${t("pc.untilTwo")}`];
  if (x.pct == null) return [head, x.first ? `${store ? `${t("pc.noAge")} ` : ""}${t("pc.from", { y: month(P, plus(x.first, 395)) })}` : ""];
  if (down) {
    const since = t("dc.sinceUp", { d: date(P, at(x.since), { month: "long" }) });
    if (store) return [head, `${since}. ${t("pc.whyStore")}`];
    const eur = x.lost?.eur != null ? x.lost.eur.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), maximumFractionDigits: 0, minimumFractionDigits: 0 }) : "";
    return [head, [`${since}.`, x.lost ? t(eur ? "pc.lostEur" : "pc.lost", { k: num(P, x.lost.kwh), e: eur }) : "", t("pc.whyRoof")].filter(Boolean).join(" ")];
  }
  if (store) return [head, `${x.pct < 0 ? t(x.pct >= -5 ? "pc.ages" : "pc.agesMore", { p: -x.pct }) : t("pc.asYear")} ${t("pc.cold")}`];
  const vs = t("pc.vsClear", { m: month(P, at(`${Number(P._plant.day.slice(0, 4)) - x.back}${P._plant.day.slice(4)}`)) });
  return [head, x.pct > -10 && x.pct < 15 ? up(vs) : `${up(words(x))}, ${vs}`];
}

export function plantSheet(P, id) {
  const x = parts(P).find((d) => d.id === id);
  if (!x) return P._plant ? null : { title: t("pc.title"), ic: "roof", col: "pv", body: `<p class="rest">${esc(t(P._plantLoading || !P._plantAt ? "pc.computing" : "pc.failed"))}</p>` };
  const admin = !!P._hass?.user?.is_admin, [head, sub] = sheetWords(P, x);
  const rows = [...(isStore(x) ? storeRows(P, x, admin) : roofRows(P, x)),
    admin && RATED.includes(x.state) && line(t("pc.changed"), "", "", `<p>${esc(t("pc.changedText"))}</p>${button("plant-new", x, t("pc.anew"))}`)].filter(Boolean).join("");
  const fine = (on, text) => button("plant-fine", x, t(text), ` data-on="${on}"`);
  return { title: nameOf(x), ic: plantIcon(x), col: color(x), acts: admin && x.state === "high" ? [fine(1, "dc.fine")] : admin && x.state === "fine" ? [fine(0, "dc.notFine")] : [],
    body: `<p class="swhead">${esc(hold(head))}</p>${sub ? `<p class="sws">${esc(hold(sub))}</p>` : ""}${chart(P, x, "sheet", chartName(x))}${rows ? `<ul class="swr">${rows}</ul>` : ""}` };
}

export const PLANTCHECK_STYLE = `
.pcm{--odd:#b8431a;--prev:color-mix(in srgb,var(--mute) 45%,var(--surface))}:host([dark]) .pcm{--odd:#ff8f66}
.pcp i,.pcm .dcl i{background:var(--pv)}.pcp i.p,.pcm .dcl i.p{background:var(--prev)}.pcp i.w,.pcm .dcl i.w{background:var(--odd)}.pcm .dcl i.b{background:var(--bat)}.pcm .dcl i.d{width:14px;height:0;border-radius:0;border-top:2px dashed var(--mute);background:none}
.pcp.ln{display:block;background:none}.pcp.ln svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.pcp.ln .cur{position:absolute;top:0;bottom:0;width:8.333%;border-radius:6px 6px 0 0;background:color-mix(in srgb,var(--accent) 10%,transparent)}
.pcp.ln .dot{position:absolute;box-sizing:border-box;width:12px;height:12px;margin:-6px;border:2px solid var(--surface);border-radius:50%;background:var(--bat)}.pcp.ln .dot.w{background:var(--odd)}.pcp.ln .dot[hidden]{display:none}
.pcp.ln .ax{position:absolute;left:0;padding-right:4px;font-size:12px;line-height:16px;color:var(--mute);background:var(--surface)}
.swr li.wide{grid-column:1/-1}.pctk{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 16px;padding-bottom:10px}.pctk p{flex:1 1 220px;margin:0;font-size:13px;line-height:1.45;color:var(--mute)}.pctk .btn{min-height:44px;margin:0;font-size:14px}
`;
