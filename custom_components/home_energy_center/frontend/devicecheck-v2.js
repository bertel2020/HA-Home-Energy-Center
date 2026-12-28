// The device check in the V2 design: what every device costs in a year and which one slowly uses more.
// The first card answers whether a device stands out and shows its months beside those of the year before;
// beside it (below on a phone) every device has a row, the dearest first. A row opens the device's window.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon, guessIcon }, { hold }, { baseRow }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js"), mod("baseload-v2.js")]);

const NOTED = 5; // percent from which a row names the difference
// Symbols whose devices have common reasons for using more ("dc.why.…").
const WHY = { fridge: "fridge", washer: "washer", dryer: "dryer", dish: "dish", water: "water", pool: "pool", fan: "fan", server: "it", pc: "it", tv: "it", wifi: "it" };

export const deviceIcon = (x) => x.sym || guessIcon(x.icon, x.name, x.id);
const num = (P, v, d = 0) => v.toLocaleString(P._lang, { minimumFractionDigits: d, maximumFractionDigits: d });
const kwh = (P, v) => `${num(P, v, v < 100 ? 1 : 0)}\u00a0kWh`;
// Whole euros: over a year the cents say nothing, except where there is nothing else.
const eur = (P, v) => { const d = v > 0 && v < 1 ? 2 : 0; return v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: d, maximumFractionDigits: d }); };
const at = (iso) => new Date(`${iso.length === 7 ? `${iso}-01` : iso}T12:00:00`);
const date = (P, d, o = { day: "numeric", month: "long" }) => d.toLocaleDateString(P._lang, d.getFullYear() === new Date().getFullYear() ? o : { ...o, year: "numeric" });
const plus = (iso, n) => { const d = at(iso); d.setDate(d.getDate() + n); return d; };
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/** How a device compares, in a few words. */
function words(x) {
  if (x.weather) return t("dc.weather");
  if (x.pct == null) return t("dc.none");
  const text = Math.abs(x.pct) < NOTED ? t("dc.usual") : t(`dc.${x.pct > 0 ? "more" : "less"}.${x.vs}`, { p: Math.abs(x.pct) });
  return x.ok ? t("dc.wordsOk", { x: text }) : text;
}

const highest = (list) => list.filter((x) => x.high).sort((a, b) => b.more_eur - a.more_eur)[0];

// ---------- the months ----------

const nowMonth = (P, m) => m === P._dev?.day?.slice(0, 7);
const manyYears = (x) => x.months[0].m.slice(0, 4) !== x.months[11].m.slice(0, 4);

function readout(P, x, i) {
  const { m, kwh: v, prev } = x.months[i], y = Number(m.slice(0, 4));
  const name = at(m).toLocaleDateString(P._lang, { month: "long", ...(manyYears(x) ? { year: "numeric" } : {}) });
  return t("dc.read", { m: nowMonth(P, m) ? t("dc.soFar", { m: name }) : name, v: v == null ? t("noValues") : kwh(P, v), y: y - 1, p: prev == null ? "" : kwh(P, prev) });
}

// The months that stand out: the last ones in a row that really are higher. The running one goes by the 30 days.
function raised(P, x) {
  const out = new Set();
  if (!x.high) return out;
  for (let i = 11; i >= 0; i--) {
    const { m, kwh: v, prev } = x.months[i];
    if (!(nowMonth(P, m) || (v != null && prev > 0 && v >= prev * 1.2))) break;
    out.add(i);
  }
  return out;
}

function chart(P, x, key, title) {
  if (!x.months.some((m) => m.kwh != null || m.prev != null)) return "";
  const top = Math.max(...x.months.flatMap((m) => [m.kwh || 0, m.prev || 0]), 0.001) * 1.05, i = P._devM ?? 11, high = raised(P, x), before = x.months.some((m) => m.prev != null);
  const y = x.months[11].m.slice(0, 4), many = manyYears(x), now = many ? t("dc.last12") : y;
  const bar = (v, c) => `<i class="${c}" style="height:${((v || 0) / top * 100).toFixed(1)}%"></i>`;
  return `<div class="dcm"><div class="t"><span>${esc(title)}</span><b class="ro">${esc(readout(P, x, i))}</b></div>`
    + `<div class="dcp" data-dc="${esc(x.id)}">${x.months.map((m, n) => `<span class="${n === i ? "on" : ""}">${before ? bar(m.prev, "p") : ""}${bar(m.kwh, high.has(n) ? "w" : "")}</span>`).join("")}`
    + `<input type="range" min="0" max="11" step="1" value="${i}" data-dcm="${key}" aria-label="${esc(t("dc.pick"))}" aria-valuetext="${esc(readout(P, x, i))}"></div>`
    + `<div class="dcx" aria-hidden="true">${x.months.map((m) => `<span>${esc(at(m.m).toLocaleDateString(P._lang, { month: "narrow" }))}</span>`).join("")}</div>`
    + `<div class="dcl">${before ? `<span><i class="p"></i>${esc(many ? t("dc.yearBefore") : String(y - 1))}</span>` : ""}<span><i></i>${esc(now)}</span>${high.size ? `<span><i class="w"></i>${esc(t("dc.odd", { x: now }))}</span>` : ""}</div></div>`;
}

/** Another month was chosen: only the mark and the reading change. */
export function pickMonth(P, box, i) {
  const x = P._dev?.devices?.find((d) => d.id === box.dataset.dc);
  if (!x) return;
  P._devM = i;
  const text = readout(P, x, i), input = box.querySelector("input");
  box.querySelectorAll(":scope>span").forEach((s, n) => s.classList.toggle("on", n === i));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The mouse over the chart chooses the month under it. */
export function hoverMonth(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".dcp");
  if (!box) return;
  const r = box.getBoundingClientRect(), i = Math.max(0, Math.min(11, Math.floor((e.clientX - r.left) / r.width * 12)));
  if (i !== (P._devM ?? 11)) pickMonth(P, box, i);
}

// ---------- the page ----------

const answer = (ic, c, title, sub, more = "") => `<div class="dcans" style="--c:var(--${c})"><span class="bi">${ic}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>${more}`;

function headline(P, list) {
  const f = highest(list);
  if (f) {
    return answer(tileIcon(deviceIcon(f)), "warnc", t("dc.headHigh", { name: f.name }), t("dc.subHigh", { x: words(f), e: eur(P, f.more_eur) }),
      chart(P, f, "page", t("dc.chart")) + `<div class="dcfoot"><button type="button" class="btn" data-act="ahead" data-k="dev:${esc(f.id)}" aria-haspopup="dialog">${esc(t("dc.details"))}</button></div>`);
  }
  const own = list.filter((x) => !x.weather), rated = own.filter((x) => x.pct != null);
  if (!rated.length && own.length) {
    const since = own.map((x) => x.since).filter(Boolean).sort()[0];
    if (own.every((x) => x.kwh == null)) return answer(uiIcon("clock", 24), "mute", t("dc.headNew"), t("dc.subNoData"));
    // A year earlier needs the year and the 30 days; until then the 90 days before the last 30 will do.
    return answer(uiIcon("clock", 24), "mute", t("dc.headNew"), !since || plus(since, 120) <= new Date() ? t("dc.subGaps") : t("dc.subNew", { s: date(P, at(since)), a: date(P, plus(since, 120)), y: date(P, plus(since, 395), { month: "long", year: "numeric" }) }));
  }
  const paid = list.filter((x) => x.eur > 0), [a, b] = paid, all = a && !a.since && (!b || !b.since);
  const sub = !a ? "" : b ? t(all ? "dc.top2" : "dc.top2So", { a: a.name, b: b.name, e: eur(P, a.eur + b.eur) }) : t(all ? "dc.top1" : "dc.top1So", { a: a.name, e: eur(P, a.eur) });
  const calm = rated.length && !rated.some((x) => x.ok || x.pct >= 10), shown = own.find((x) => x.kwh) || list.find((x) => x.kwh);
  return answer(uiIcon("check", 24), "ok", t(!rated.length ? "dc.headWeather" : calm ? "dc.headCalm" : "dc.headOk"), sub, shown ? chart(P, shown, "page", t("dc.chartOf", { name: shown.name })) : "");
}

// from: since when all of them are measured, as the heading says; a row says only what differs from it.
function row(P, x, from) {
  const short = x.since && x.since !== from && x.kwh != null ? t("dc.since", { d: date(P, at(x.since), { month: "short" }) }) : "";
  return `<li><button type="button" class="brow" data-act="ahead" data-k="dev:${esc(x.id)}" aria-haspopup="dialog" style="--c:var(--${x.high ? "warnc" : "use"})"><span class="bi">${tileIcon(deviceIcon(x))}</span>`
    + `<span class="n">${esc(x.name)}<small${x.high ? ' class="dcflag"' : ""}>${x.high ? uiIcon("warn", 14) : ""}<span>${esc(hold(words(x)))}</span></small></span>`
    + `<span class="v">${x.eur != null ? `<b>${esc(eur(P, x.eur))}</b>` : ""}<small>${esc(x.kwh == null ? t("noValues") : [short, kwh(P, x.kwh)].filter(Boolean).join(", "))}</small></span>${uiIcon("chev", 16)}</button></li>`;
}

/** The whole page, in every state. */
export function devicePage(P) {
  const x = P._dev, admin = !!P._hass?.user?.is_admin;
  const say = (title, text, more = "") => `<div class="bgrid"><section class="card">${answer(tileIcon("plug"), "mute", title, text)}${more}</section>${P._base?.available ? `<div class="bcol">${baseRow(P)}</div>` : ""}</div>`;
  if (!P._data?.consumers?.length) return say(t("dc.noDevices"), t("dc.noDevicesText"), admin ? `<div class="dcfoot"><button type="button" class="btn" data-act="dw-set" data-k="loads">${esc(t("dc.setup"))}</button></div>` : "");
  if (!x) return P._devLoading || !P._devAt ? say(t("dc.title"), t("dc.computing")) : say(t("dc.title"), t("dc.failed"), `<div class="dcfoot"><button type="button" class="btn" data-act="dc-retry">${esc(t("retry"))}</button></div>`);
  if (!x.available || !x.devices?.length) return say(t("dc.title"), t("dc.unavailable"));
  const list = x.devices, sum = (k) => list.reduce((a, d) => a + (d[k] || 0), 0), money = list.some((d) => d.eur != null);
  const from = list.every((d) => d.since) ? list.map((d) => d.since).sort()[0] : null;
  return `<div class="bgrid"><section class="card bmain">${headline(P, list)}</section><div class="bcol">${baseRow(P)}<section class="card brows"><h4 class="dch">${esc(from ? t("dc.sinceUp", { d: date(P, at(from)) }) : t("dc.last12"))}</h4><ul>${list.map((d) => row(P, d, from)).join("")}</ul>`
    + `<p class="dcsum"><span>${esc(t("dc.sum"))}</span><span>${esc([money ? eur(P, sum("eur")) : "", kwh(P, sum("kwh"))].filter(Boolean).join(", "))}</span></p></section><p class="dcnote">${esc(hold(t("dc.note")))}</p></div></div>`;
}

// ---------- the window of one device ----------

const line = (n, v, s = "") => `<li><div class="swl"><span class="n">${esc(n)}</span><span class="v"><b>${esc(v)}</b>${s ? `<small>${esc(hold(s))}</small>` : ""}</span></div></li>`;

export function deviceSheet(P, id) {
  const c = (P._data?.consumers || []).find((x) => x.id === id), x = P._dev?.devices?.find((d) => d.id === id);
  if (!x) return c && !P._dev ? { title: c.name, ic: deviceIcon(c), col: "use", body: `<p class="rest">${esc(t(P._devLoading || !P._devAt ? "dc.computing" : "dc.failed"))}</p>` } : null;
  const y = x.months[11].m.slice(0, 4) - 1, since = x.since ? date(P, at(x.since)) : "";
  const sum = x.eur != null ? eur(P, x.eur) : x.kwh != null ? kwh(P, x.kwh) : null;
  const head = x.high ? t("dc.shHigh", { name: x.name, p: x.pct }) : sum == null ? t("dc.subNoData") : since ? t("dc.shSince", { x: sum, d: since }) : t("dc.shYear", { x: sum });
  const why = WHY[deviceIcon(x)];
  const sub = x.high ? [t(`dc.shSub.${x.vs}`, { e: eur(P, x.more_eur) }), why ? t("dc.why", { x: t(`dc.why.${why}`) }) : ""].filter(Boolean).join(" ")
    : x.weather ? t("dc.weatherText") : x.pct == null ? (x.kwh == null ? "" : t("dc.headNew")) + (x.kwh == null ? "" : ".") : `${up(words(x))}${Math.abs(x.pct) < NOTED ? t(`dc.vs.${x.vs}`) : ""}.`;
  const rows = [
    x.n30 != null && line(t("dc.n30"), kwh(P, x.n30)),
    x.v30 != null && line(x.vs === "year" ? t("dc.v30", { y }) : t("dc.v90"), kwh(P, x.v30)),
    x.kwh != null && line(since ? t("dc.sinceUp", { d: since }) : t("dc.last12"), kwh(P, x.kwh), x.eur != null ? eur(P, x.eur) : ""),
    x.grid != null && line(t("dc.grid"), `${Math.round(x.grid * 100)} %`),
    x.standby_w != null && line(t("dc.standby"), `${num(P, x.standby_w)} W`, x.standby_eur != null ? t("dc.standbyCost", { e: eur(P, x.standby_eur) }) : x.weather ? t("dc.standbyNow") : ""),
  ].filter(Boolean).join("");
  const admin = !!P._hass?.user?.is_admin, btn = (on, text) => `<button type="button" class="btn" data-act="dc-fine" data-k="${esc(x.id)}" data-on="${on ? 1 : 0}">${esc(t(text))}</button>`;
  return { title: x.name, ic: deviceIcon(x), col: x.high ? "warnc" : "use", acts: admin && x.high ? [btn(true, "dc.fine")] : admin && x.ok ? [btn(false, "dc.notFine")] : [],
    body: `<p class="swhead">${esc(hold(head))}</p>${sub ? `<p class="sws">${esc(hold(sub))}</p>` : ""}${chart(P, x, "sheet", t("dc.chart"))}${rows ? `<ul class="swr">${rows}</ul>` : ""}${x.away ? `<p class="sws">${esc(t("dc.awayNote"))}</p>` : ""}` };
}

export const DEVICECHECK_STYLE = `
.dcans{display:grid;grid-template-columns:44px minmax(0,1fr);gap:2px 14px;align-items:start}.dcans .bi{grid-row:1/3;display:grid;place-items:center;width:44px;height:44px;border-radius:13px;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 72%,var(--ink))}.dcans .bi svg{width:24px;height:24px}
.dcans h3{margin:0;font-size:clamp(19px,1.8vw,22px);line-height:1.22;letter-spacing:-.02em;font-weight:600;text-wrap:balance;overflow-wrap:anywhere}.dcans h3:only-of-type:last-child{align-self:center}.dcans p{margin:2px 0 0;font-size:15px;line-height:1.4;color:var(--mute)}
.dcfoot{display:flex;justify-content:flex-end;gap:8px;margin-top:16px;padding-top:14px;border-top:1px solid var(--rule)}
.brow small.dcflag{display:flex;align-items:flex-start;gap:4px;font-weight:600;color:color-mix(in srgb,var(--warnc) 80%,var(--ink))}.dcflag svg{flex:none;margin-top:2px}
#bi .dch{margin:0;padding:10px 0 4px;font-size:15px;font-weight:600;color:var(--ink)}.dcsum{display:flex;justify-content:space-between;gap:12px;margin:0;padding:13px 0 11px;border-top:1px solid var(--rule);font-weight:600;font-variant-numeric:tabular-nums}.dcnote{margin:0 4px;font-size:13px;line-height:1.5;color:var(--mute)}
.dcm{margin:20px 0 0}.sheet .dcm{margin-bottom:16px}.dcm .t{display:flex;justify-content:space-between;align-items:baseline;gap:12px;min-height:20px;font-size:13px;color:var(--mute)}.dcm .t b{font-size:14px;font-weight:600;color:var(--ink);white-space:nowrap;font-variant-numeric:tabular-nums}
.dcp{position:relative;display:grid;grid-template-columns:repeat(12,minmax(0,1fr));height:150px;margin-top:10px;border-bottom:1px solid var(--rule-strong);background:linear-gradient(var(--rule) 0 0) 0 0/100% 1px no-repeat,linear-gradient(var(--rule) 0 0) 0 50%/100% 1px no-repeat}
.dcp>span{display:flex;align-items:flex-end;justify-content:center;gap:2px;border-radius:6px 6px 0 0}.dcp>span.on{background:color-mix(in srgb,var(--accent) 10%,transparent)}
.dcp i{display:block;width:min(16px,38%);border-radius:4px 4px 0 0}.dcp i,.dcl i{background:var(--use)}.dcp i.p,.dcl i.p{background:color-mix(in srgb,var(--mute) 45%,var(--surface))}.dcp i.w,.dcl i.w{background:var(--warnc)}
.dcp input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer;touch-action:pan-y}.dcp:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:4px;border-radius:4px}
.dcx{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));margin-top:4px;font-size:12px;line-height:18px;text-align:center;color:var(--mute)}
.dcl{display:flex;flex-wrap:wrap;gap:4px 18px;margin-top:8px;font-size:13px;color:var(--mute)}.dcl span{display:inline-flex;align-items:center;gap:7px}.dcl i{width:10px;height:10px;border-radius:3px}
@media (max-width:760px){.dcfoot .btn{flex:1}.dcp{height:120px}.dcm .t{display:block}.dcm .t b{display:block;margin-top:2px;white-space:normal}}
`;
