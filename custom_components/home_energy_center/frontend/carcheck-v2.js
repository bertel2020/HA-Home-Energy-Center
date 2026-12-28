// The car check in the V2 design: what is lost while charging, what the car uses, and whether its battery
// holds less than a year ago. The first card says what stands out, or how much is lost at each charging
// power; beside it (below on a phone) loss, consumption and battery have a row each, which opens a window.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon }, { hold }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const NB = "\u00a0", SCALE = 20; // % of loss that fill the bar, more when a power loses more
const num = (P, v, d = 0) => v.toLocaleString(P._lang, { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
const eur = (P, v) => v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: 0, maximumFractionDigits: 0 });
const at = (iso) => new Date(`${iso.length === 7 ? `${iso}-01` : iso}T12:00:00`);
const date = (P, iso) => { const d = at(iso); return d.toLocaleDateString(P._lang, { day: "numeric", month: "long", ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: "numeric" }) }); };
const monthOf = (P, iso, year = true) => at(iso).toLocaleDateString(P._lang, { month: "long", ...(year ? { year: "numeric" } : {}) });
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const power = (i) => t(`cc.p${i}`), atPower = (i) => t(`cc.at${i}`);

const boxNow = (P) => P._data?.ev?.box || "";
const dataOf = (P, box) => P._cc?.[box]?.data;
const setBtn = (text) => `<button type="button" class="btn" data-act="dw-set" data-k="car">${esc(text)}</button>`;
const isAdmin = (P) => !!P._hass?.user?.is_admin;
// Neither an odometer nor a drive learned with one before.
const noKm = (x) => !x.odometer && !x.drive?.total;

// ---------- words ----------

/** How the consumption compares, in a few words. */
function driveWords(x) {
  const d = x.drive;
  if (!d) return t("cc.noCap");
  if (noKm(x)) return t("cc.noKm");
  if (d.state === "few") return t("cc.fewDrives");
  if (d.state === "watch") return t("pc.w.watch");
  if (d.pct == null) return t("dc.none");
  const more = t("dc.more.year", { p: d.pct });
  if (d.state === "high") return more;
  if (d.state === "fine") return t("dc.wordsOk", { x: more });
  return d.pct <= -10 ? t("dc.less.year", { p: -d.pct }) : t("cc.asYear");
}

function battWords(x) {
  const b = x.batt;
  if (b.health != null) return t("cc.byCar");
  if (b.state === "watch") return t("pc.w.watch");
  if (b.state === "few") return t("cc.fewCharges");
  if (b.pct == null) return t("dc.none");
  const less = t("cc.lessBatt", { p: -b.pct });
  if (b.state === "high") return less;
  if (b.state === "fine") return t("dc.wordsOk", { x: less });
  return b.pct >= -5 ? t("pc.w.ages") : t("cc.bitLess");
}

const slowWords = (P, l) => (l.since ? t("cc.rowSlowSince", { e: eur(P, l.eur), d: date(P, l.since) }) : t("cc.rowSlow", { e: eur(P, l.eur) }));
const missing = (x) => (!x.soc ? "soc" : !x.cap ? "cap" : "");

/** What the row on the car's page says. */
export function carCheckWords(P) {
  const x = dataOf(P, boxNow(P));
  if (!x?.available) return "";
  if (x.drive?.state === "high") return t("cc.rowDrive", { x: driveWords(x) });
  if (x.batt.state === "high") return t("cc.rowBatt", { x: battWords(x) });
  if (missing(x)) return t(`cc.miss.${missing(x)}`);
  if (tooEarly(x)) return t("cc.rowNew");
  return x.loss.slow ? slowWords(P, x.loss) : t("cc.rowCalm");
}

// One power measured within the first weeks says nothing about the others yet.
const tooEarly = ({ loss: l }) => l.all == null || (l.classes.filter((c) => c.loss != null).length < 2 && !!l.since && Date.now() - at(l.since) < 90 * 864e5);

// The fastest power with a loss measured: what the slower ones are compared with.
const fastest = (l) => l.classes.reduce((n, c, i) => (c.loss != null ? i : n), 0);

// ---------- the loss at each power ----------

function bars(P, l) {
  const top = Math.max(SCALE, ...l.classes.map((c) => c.loss || 0));
  return `<div class="cclh"><span>${esc(t("cc.lossBy"))}</span><span>${esc(l.since ? t("dc.since", { d: date(P, l.since) }) : t("cc.months12"))}</span></div><ul class="ccl">${l.classes.map((c, i) => `<li><span class="n">${esc(power(i))}${i === 0 || i === 3 ? `<small>${esc(t(`cc.ph${i}`))}</small>` : ""}</span>`
    + `<span class="tr" aria-hidden="true">${c.loss == null ? "" : `<i class="${l.slow && c.high ? "w" : ""}" style="width:${(c.loss / top * 100).toFixed(1)}%"></i>`}</span>`
    + `<span class="v">${c.loss == null ? `<small>${esc(t("cc.fewCharges"))}</small>` : `<b>${c.loss}${NB}%</b><small>${esc(num(P, c.kwh))}${NB}kWh</small>`}</span></li>`).join("")}</ul>`;
}

// ---------- the months ----------

const isBatt = (part) => part === "batt";
const value = (P, part, v) => (isBatt(part) ? `${num(P, v, v < 10 ? 2 : 1)}${NB}kWh` : `${num(P, v, 1)}${NB}kWh/100${NB}km`);
const manyYears = (x) => x.months[0].m.slice(0, 4) !== x.months[11].m.slice(0, 4);

function readout(P, x, part, i) {
  const { m, v, prev } = x.months[i], name = monthOf(P, m, manyYears(x));
  return t("dc.read", { m: i === 11 ? t("dc.soFar", { m: name }) : name, v: v == null ? t("noValues") : value(P, part, v), y: Number(m.slice(0, 4)) - 1, p: prev == null ? "" : value(P, part, prev) });
}

const odd = (x, i) => x.state === "high" && !!x.since && x.months[i].m >= x.since;

// What the battery takes hardly changes: a line over a part of the scale, as bars from zero would all look the same.
function scale(x) {
  const all = x.months.flatMap((m) => [m.v, m.prev]).filter((v) => v != null);
  const lo = Math.max(0, Math.floor(Math.min(...all) - 0.7)), hi = Math.ceil(Math.max(...all) + 0.01);
  return { lo, hi, X: (i) => (i + 0.5) / 12 * 100, Y: (v) => (1 - (v - lo) / (hi - lo)) * 100 };
}

function marks(x, i) {
  const { X, Y } = scale(x), v = x.months[i].v;
  return `<span class="cur" style="left:${(i / 12 * 100).toFixed(2)}%"></span><span class="dot${odd(x, i) ? " w" : ""}" style="left:${X(i).toFixed(2)}%;top:${v == null ? 0 : Y(v).toFixed(2)}%"${v == null ? " hidden" : ""}></span>`;
}

function lines(P, x) {
  const { lo, hi, X, Y } = scale(x), thin = 'vector-effect="non-scaling-stroke"', from = x.months.findIndex((_, i) => odd(x, i));
  // Months without a charge are bridged: a car is not charged at full power every month.
  const line = (of, c, w) => {
    const pts = x.months.map((m, i) => [i, of(m, i)]).filter(([, v]) => v != null);
    const d = pts.map(([i, v], n) => `${n ? "L" : "M"}${X(i).toFixed(2)} ${Y(v).toFixed(2)}`).join("") + (pts.length === 1 ? "h.01" : "");
    return d && `<path d="${d}" fill="none" stroke="var(--${c})" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${thin}/>`;
  };
  return `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${[lo, (lo + hi) / 2, hi].map((v) => `<line x1="0" x2="100" y1="${Y(v).toFixed(2)}" y2="${Y(v).toFixed(2)}" stroke="var(--rule)" ${thin}/>`).join("")}`
    + `${line((m) => m.prev, "prev", 2)}${line((m) => m.v, "ev", 2.5)}${from >= 0 ? line((m, i) => (i >= from - 1 ? m.v : null), "odd", 2.5) : ""}</svg>`
    + `<span class="ax" style="top:2px">${esc(num(P, hi))} kWh</span><span class="ax" style="bottom:2px">${esc(num(P, lo))} kWh</span>`;
}

function chart(P, x, part, box) {
  if (!x.months.some((m) => m.v != null || m.prev != null)) return "";
  const i = P._ccM ?? 11, before = x.months.some((m) => m.prev != null), many = manyYears(x), y = x.months[11].m.slice(0, 4), now = many ? t("dc.last12") : y;
  const top = Math.max(...x.months.flatMap((m) => [m.v || 0, m.prev || 0]), 0.001) * 1.05, bar = (v, c) => `<i class="${c}" style="height:${((v || 0) / top * 100).toFixed(1)}%"></i>`;
  const key = (c, text) => `<span><i class="${c}"></i>${esc(text)}</span>`;
  return `<div class="dcm pcm ccm"><div class="t"><span>${esc(t(isBatt(part) ? "cc.per10" : "cc.per100"))}</span><b class="ro">${esc(readout(P, x, part, i))}</b></div>`
    + `<div class="dcp pcp ccp${isBatt(part) ? " ln" : ""}" data-cc="${part}" data-box="${esc(box)}">${isBatt(part) ? lines(P, x) + marks(x, i) : x.months.map((m, n) => `<span class="${n === i ? "on" : ""}">${before ? bar(m.prev, "p") : ""}${bar(m.v, odd(x, n) ? "w" : "")}</span>`).join("")}`
    + `<input type="range" min="0" max="11" step="1" value="${i}" data-ccm="1" aria-label="${esc(t("dc.pick"))}" aria-valuetext="${esc(readout(P, x, part, i))}"></div>`
    + `<div class="dcx" aria-hidden="true">${x.months.map((m) => `<span>${esc(at(m.m).toLocaleDateString(P._lang, { month: "narrow" }))}</span>`).join("")}</div>`
    + `<div class="dcl">${before ? key("p", many ? t("dc.yearBefore") : String(y - 1)) : ""}${key("", now)}${x.months.some((_, n) => odd(x, n)) ? key("w", t("dc.odd", { x: now })) : ""}</div></div>`;
}

/** Another month was chosen: only the mark and the reading change. */
export function pickCar(P, box, i) {
  const part = box.dataset.cc, x = dataOf(P, box.dataset.box)?.[part];
  if (!x) return;
  P._ccM = i;
  const text = readout(P, x, part, i), input = box.querySelector("input");
  if (isBatt(part)) {
    box.querySelectorAll(".cur,.dot").forEach((s) => s.remove());
    input.insertAdjacentHTML("beforebegin", marks(x, i));
  } else box.querySelectorAll(":scope>span").forEach((s, n) => s.classList.toggle("on", n === i));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The mouse over the chart chooses the month under it. */
export function hoverCar(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".ccp");
  if (!box) return;
  const r = box.getBoundingClientRect(), i = Math.max(0, Math.min(11, Math.floor((e.clientX - r.left) / r.width * 12)));
  if (i !== (P._ccM ?? 11)) pickCar(P, box, i);
}

// ---------- the page ----------

const answer = (ic, c, title, sub, more = "") => `<div class="dcans" style="--c:var(--${c})"><span class="bi">${ic}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>${more}`;
const details = (part, box) => `<div class="dcfoot"><button type="button" class="btn" data-act="ahead" data-k="cc:${part}:${esc(box)}" aria-haspopup="dialog">${esc(t("dc.details"))}</button></div>`;

const slowTitle = (P, l) => (l.since ? t("cc.headSlowSince", { e: eur(P, l.eur), d: date(P, l.since) }) : t("cc.headSlow", { e: eur(P, l.eur) }));

function headline(P, x, box) {
  const l = x.loss, d = x.drive, b = x.batt;
  if (d?.state === "high") return answer(uiIcon("road", 24), "warnc", t("cc.headDrive", { name: x.name }), `${t(d.since ? "cc.subDrive" : "cc.subDriveNow", { p: d.pct, m: d.since ? monthOf(P, d.since, manyYears(d)) : "" })} ${t("cc.notCold")}`, chart(P, d, "drive", box) + details("drive", box));
  if (b.state === "high") return answer(tileIcon("bat"), "warnc", t("cc.headBatt"), t("cc.subBatt", { a: value(P, "batt", b.now), b: value(P, "batt", b.ref) }), chart(P, b, "batt", box) + details("batt", box));
  const miss = missing(x);
  if (miss) return answer(tileIcon("car"), "mute", t(`cc.miss.${miss}`), t(`cc.missText.${miss}`), isAdmin(P) ? `<div class="dcfoot">${setBtn(t("cc.enter"))}</div>` : "");
  if (tooEarly(x)) return answer(uiIcon("clock", 24), "mute", t("cc.headNew"), t(!l.n ? "cc.newNone" : !l.measured ? "cc.newNot" : "cc.newSome", { n: l.measured }), l.n ? bars(P, l) : "");
  if (l.slow) {
    const slow = l.classes.findIndex((c) => c.high), fast = fastest(l);
    return answer(uiIcon("euro", 24), "accent", slowTitle(P, l), [t("cc.subSlow", { a: up(atPower(slow)), x: l.classes[slow].loss, b: atPower(fast), y: l.classes[fast].loss }), l.extra_grid >= l.extra_kwh / 2 ? t("cc.mostGrid") : ""].filter(Boolean).join(" "), bars(P, l) + details("loss", box));
  }
  const fine = d?.state === "fine" || b.state === "fine", all = d?.state === "ok" && (b.state === "ok");
  const head = l.all > 15 ? t("cc.arrives", { n: 100 - l.all }) : t(fine ? "cc.headFine" : all ? "cc.headCalm" : "cc.headLoss");
  const sub = fine ? t("cc.subFine") : [l.all > 15 ? "" : t("cc.of100", { n: 100 - l.all }), l.sunny ? t("cc.sunny") : ""].filter(Boolean).join(" ");
  return answer(uiIcon("check", 24), "ok", head, sub, bars(P, l) + details("loss", box));
}

const row = (part, box, ic, name, words, v, small, high) => `<li><button type="button" class="brow" data-act="ahead" data-k="cc:${part}:${esc(box)}" aria-haspopup="dialog" style="--c:var(--${high ? "warnc" : "ev"})"><span class="bi">${ic}</span>`
  + `<span class="n">${esc(name)}<small${high ? ' class="dcflag"' : ""}>${high ? uiIcon("warn", 14) : ""}<span>${esc(hold(words))}</span></small></span><span class="v">${v ? `<b>${esc(v)}</b><small>${esc(small)}</small>` : ""}</span>${uiIcon("chev", 16)}</button></li>`;

function rows(P, x, box) {
  const l = x.loss, d = x.drive, b = x.batt;
  const lossWords = missing(x) ? t(`cc.miss.${missing(x)}`) : l.all == null ? t("cc.fewCharges") : l.slow ? slowWords(P, l) : l.since ? t("dc.since", { d: date(P, l.since) }) : t("cc.months12");
  const age = b.pct == null ? "" : `${b.pct > 0 ? "+" : ""}${num(P, b.pct)}${NB}%`;
  return row("loss", box, uiIcon("bolt", 20), t("cc.loss"), lossWords, l?.all != null ? `${l.all}${NB}%` : "", t("cc.charging"))
    + row("drive", box, uiIcon("road", 20), t("cc.drive"), driveWords(x), d?.now != null ? `${num(P, d.now, 1)}${NB}kWh` : "", t("cc.each100"), d?.state === "high")
    + row("batt", box, tileIcon("bat"), t("cc.batt"), battWords(x), b.health != null ? `${num(P, b.health)}${NB}%` : age, t(b.health != null ? "cc.health" : "cc.inYear"), b.state === "high");
}

/** The whole page, in every state. */
export function carCheckPage(P) {
  const box = boxNow(P), c = P._cc?.[box], x = c?.data;
  const say = (text, more = "") => `<div class="bvw ccpg"><div class="bgrid"><section class="card bmain">${answer(tileIcon("car"), "mute", t("cc.title"), text)}${more}</section></div></div>`;
  if (!x) return c?.failed ? say(t("cc.failed"), `<div class="dcfoot"><button type="button" class="btn" data-act="cc-retry">${esc(t("retry"))}</button></div>`) : say(t("cc.computing"));
  if (!x.available) return say(t("cc.failed"));
  return `<div class="bvw ccpg"><div class="bgrid"><section class="card bmain">${headline(P, x, box)}</section><div class="bcol"><section class="card brows"><h4 class="dch">${esc(t("cc.glance"))}</h4><ul>${rows(P, x, box)}</ul></section><p class="dcnote">${esc(hold(t("cc.note")))}</p></div></div></div>`;
}

// ---------- the windows ----------

const line = (n, v = "", s = "", more = "") => `<li${more ? ' class="wide"' : ""}><div class="swl"><span class="n">${esc(n)}</span><span class="v">${v ? `<b>${esc(v)}</b>` : ""}${s ? `<small>${esc(hold(s))}</small>` : ""}</span></div>${more ? `<div class="pctk">${more}</div>` : ""}</li>`;
const win = (head, sub, body, list = []) => `<p class="swhead">${esc(hold(head))}</p>${sub ? `<p class="sws">${esc(hold(sub))}</p>` : ""}${body}${list.some(Boolean) ? `<ul class="swr ccr">${list.filter(Boolean).join("")}</ul>` : ""}`;

function lossWindow(P, x, admin) {
  const l = x.loss, miss = missing(x);
  if (miss) return win(t(`cc.miss.${miss}`), t(`cc.missText.${miss}`), "", [admin && line(t(`cc.set.${miss}`), "", t("cc.notSet"), setBtn(t("cc.enter")))]);
  if (l.all == null) return win(t("cc.headNew"), t(!l.n ? "cc.newNone" : !l.measured ? "cc.newNot" : "cc.newSome", { n: l.measured }), l.n ? bars(P, l) : "");
  const time = l.since ? t("dc.since", { d: date(P, l.since) }) : t("cc.in12"), fast = fastest(l), more = Math.round(l.extra_kwh), grid = Math.round(l.extra_grid);
  return win(l.slow ? slowTitle(P, l) : t("cc.arrives", { n: 100 - l.all }), t("cc.why"), bars(P, l), [
    more >= 1 && line(t("cc.extra", { p: atPower(fast) }), `${num(P, more)}${NB}kWh`, time),
    more >= 1 && l.eur != null && line(t("cc.extraCost"), eur(P, l.eur), t("cc.split", { g: num(P, grid), s: num(P, more - grid) })),
    x.min_amps != null && line(t("cc.minAmps"), `${x.min_amps}${NB}A`, "", `<p>${esc(hold(l.slow ? t("cc.ampsMore", { a: x.min_amps + 2 }) : t("cc.ampsOk")))}</p>${admin ? setBtn(t("cc.toSet")) : ""}`),
  ]);
}

function driveWindow(P, x, admin) {
  const d = x.drive;
  if (!d) return win(t("cc.miss.cap"), t("cc.missText.cap"), "", [admin && line(t("cc.set.cap"), "", t("cc.notSet"), setBtn(t("cc.enter")))]);
  if (noKm(x)) return win(t("cc.needKm"), t("cc.needKmText"), "", [line(t("cc.odometer"), "", t("cc.notSet"), `<p>${esc(t("cc.oftenSensor"))}</p>${admin ? setBtn(t("cc.enterSensor")) : ""}`)]);
  const down = ["high", "watch", "fine"].includes(d.state), last = d.months[11], first = d.first && at(d.first);
  const head = d.now == null && d.pct == null ? t("cc.noDrive") : d.pct == null ? t("cc.nowAt", { x: value(P, "drive", d.now ?? 0) }) : down ? t("dc.more.year", { p: d.pct }) : d.pct <= -10 ? t("dc.less.year", { p: -d.pct }) : t("cc.driveSame");
  let sub = t("cc.sameCold");
  if (d.state === "high") sub = t("cc.driveWhy");
  else if (d.state === "watch") sub = t("cc.driveWatch");
  else if (d.state === "few") sub = t("cc.driveFew");
  else if (d.state === "new") { if (first) first.setDate(first.getDate() + 365 + 42); sub = first ? t("cc.driveFrom", { m: first.toLocaleDateString(P._lang, { month: "long", year: "numeric" }) }) : t("cc.driveNone"); }
  return win(d.now == null && d.pct == null ? head : up(head), sub, chart(P, d, "drive", P._ccBox), [
    d.now != null && line(t("dc.n30"), value(P, "drive", d.now), t(d.n === 1 ? "cc.fromDrive" : "cc.fromDrives", { n: d.n })),
    last.prev != null && line(up(monthOf(P, `${Number(last.m.slice(0, 4)) - 1}${last.m.slice(4)}`)), value(P, "drive", last.prev)),
    d.summer != null && line(t("cc.summer"), `${num(P, d.summer, 1)}${NB}kWh`, t("cc.summerSub")),
    d.winter != null && line(t("cc.winter"), `${num(P, d.winter, 1)}${NB}kWh`, t("cc.winterSub")),
  ]);
}

function battWindow(P, x, admin) {
  const b = x.batt, down = ["high", "watch", "fine"].includes(b.state);
  const head = b.health != null ? t("cc.healthIs", { x: num(P, b.health) }) : b.pct == null ? t("cc.noAge") : down ? t("cc.battLess", { p: -b.pct }) : b.pct >= -5 ? t("cc.battAges") : t("cc.battBit", { p: -b.pct });
  const sub = b.health != null ? t("cc.healthText") : b.state === "high" ? t("cc.battWhy") : b.state === "watch" ? t("cc.battWatch") : b.state === "few" ? t("cc.battFew") : b.pct == null ? t("cc.battFrom") : t("cc.trend");
  return win(head, sub, chart(P, b, "batt", P._ccBox), [
    b.now != null && line(t("cc.for10"), value(P, "batt", b.now), t("cc.only", { p: atPower(b.cls) })),
    b.ref != null && line(t("cc.yearAgo"), value(P, "batt", b.ref)),
    x.health ? b.health == null && line(t("cc.healthCar"), "", t("noValues")) : line(t("cc.healthCar"), "", t("cc.notSet"), `<p>${esc(t("cc.healthWhy"))}</p>${admin ? setBtn(t("cc.enterSensor")) : ""}`),
  ]);
}

/** key: "loss", "drive" or "batt", a colon, and the wallbox. */
export function carCheckSheet(P, key) {
  const [part, box] = key.split(":"), c = P._cc?.[box], x = c?.data;
  const title = t(`cc.${part}`), base = { title: P._raw?.evs && x?.name ? `${title}, ${x.name}` : title, ic: isBatt(part) ? "bat" : "car" };
  if (!x?.available) return { ...base, col: "ev", body: `<p class="rest">${esc(t(c?.failed ? "cc.failed" : "cc.computing"))}</p>` };
  const admin = isAdmin(P), state = x[part]?.state;
  P._ccBox = box;
  const fine = (on, text) => `<button type="button" class="btn" data-act="cc-fine" data-k="${part}" data-box="${esc(box)}" data-on="${on}">${esc(t(text))}</button>`;
  return { ...base, col: state === "high" ? "warnc" : "ev", body: (part === "loss" ? lossWindow : isBatt(part) ? battWindow : driveWindow)(P, x, admin),
    acts: admin && state === "high" ? [fine(1, "dc.fine")] : admin && state === "fine" ? [fine(0, "dc.notFine")] : [] };
}

export const CARCHECK_STYLE = `
.ccm .pcp i,.ccm .dcl i{background:var(--ev)}.ccm .pcp i.p,.ccm .dcl i.p{background:var(--prev)}.ccm .pcp i.w,.ccm .dcl i.w{background:var(--odd)}.ccm .pcp.ln .dot{background:var(--ev)}.ccm .pcp.ln .dot.w{background:var(--odd)}
.cclh{display:flex;justify-content:space-between;gap:12px;margin-top:20px;font-size:13px;color:var(--mute)}.sheet .cclh{margin-top:16px}
.ccl{--odd:#b8431a;list-style:none;margin:4px 0 0;padding:0}:host([dark]) .ccl{--odd:#ff8f66}.ccl li{display:grid;grid-template-columns:112px minmax(0,1fr) 84px;align-items:center;gap:14px;min-height:54px;font-size:15px;line-height:1.35}.ccl li+li{border-top:1px solid var(--rule)}
.ccl small{display:block;font-size:13px;color:var(--mute)}.ccl .v{text-align:right;font-variant-numeric:tabular-nums}.ccl .v b{font-weight:600}.ccl .tr{height:14px;border-radius:4px;background:var(--surface-alt)}.ccl .tr i{display:block;height:100%;border-radius:4px;background:var(--ev)}.ccl .tr i.w{background:var(--odd)}
.ccr{margin-top:16px}.ccpg .dch{margin:0;padding:10px 0 4px;font-size:15px;font-weight:600;color:var(--ink)}.ccpg .card.brows{padding-block:6px}.vsubh.cc{margin:-6px 0 0}
@media (max-width:760px){.ccl li{grid-template-columns:104px minmax(0,1fr) 74px;gap:10px}}
`;
