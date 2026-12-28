// Nobody at home, in the V2 design: a row on "Plan" (on "Now" around the time itself), a window that says how the
// empty house does and what changes meanwhile, a summary after the return, and the dialog with the two times.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t }, { moment }, { hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("plan-v2.js"), mod("balance-v2.js")]);

const HOUR = 36e5, DAY = 24 * HOUR, MAX_DAYS = 92;
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const admin = (P) => !!P._hass?.user?.is_admin;
const data = (P) => P._data?.away;
const ms = (iso) => Date.parse(iso);
const day = (P, at, o = { weekday: "short", day: "numeric", month: "long" }) => new Date(at).toLocaleDateString(P._lang, { ...o, timeZone: P._haTz() });
const time = (P, at) => moment(P, ms(at)).time;
const when = (P, at) => t("aw.when", { d: day(P, at), t: time(P, at) });
const long = (P, at) => t("aw.when", { d: day(P, at, { weekday: "long", day: "numeric", month: "long" }), t: time(P, at) });
const kwh = (P, v) => P._kwh(v, v < 10 ? 1 : 0);
// In hours up to a day and a half, else in days. dative: "in 4 Tagen".
const lasts = (h, dative = false) => { const d = h >= 36, n = Math.max(1, Math.round(d ? h / 24 : h)); return t(`${d ? "aw.days" : "aw.hours"}${dative ? "In" : ""}`, { n }); };
const span = (P, a, b) => t("aw.span", { a: day(P, a), b: day(P, b) });
const oddName = (x) => x.name || t("aw.something");
const since = (x) => t("aw.since", { n: Math.max(1, Math.floor((Date.now() - ms(x.from)) / HOUR)) });
const watt = (P, w) => P._fmt(w);
const from = (x) => (x.entity.kind === "cal" ? t("aw.fromCal", { n: x.entity.name }) : t("aw.seen", { n: x.entity.name }));

/** The row on "Now": two days ahead, while away, and until the day after the return. */
export function awayNow(P) {
  const x = data(P), p = x?.period;
  if (!x) return "";
  const row = (k, label, v, small, warn) => `<button type="button" class="nwx${warn ? " aww" : ""}" data-act="ahead" data-k="${k}" aria-haspopup="dialog"><span class="l">${esc(label)}</span><span class="v">${esc(v)}${small ? `<small>${esc(small)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
  if (x.active) {
    const to = p.to ? t("aw.until", { x: when(P, p.to) }) : t("aw.from", { x: when(P, p.from) });
    return x.odd ? row("away", t("aw.row"), t("aw.runs", { n: oddName(x.odd) }), t("aw.withW", { s: up(since(x.odd)), w: watt(P, x.odd.w) }), true) : row("away", t("aw.row"), t("aw.quiet"), up(to));
  }
  if (x.last) return row("away:sum", t("aw.back"), t("aw.gone", { x: lasts((ms(x.last.to) - ms(x.last.from)) / HOUR) }), used(P, x.last));
  return p && ms(p.from) - Date.now() <= 2 * DAY ? row("away", t("aw.row"), t("aw.starts", { x: when(P, p.from) }), p.to ? up(t("aw.until", { x: when(P, p.to) })) : "") : "";
}

const seen = (last) => last.odd.filter((o) => !o.fine);
const used = (P, last) => [last.sum ? t("nw.used", { x: kwh(P, last.sum.kwh) }) : "", seen(last).length ? t("aw.nOdd", { n: seen(last).length }) : ""].filter(Boolean).join(", ");

/** The row on "Plan": there all the time, for whoever may enter something. */
export function awayPlan(P) {
  const x = data(P), p = x?.period;
  if (!x || (!p && !admin(P))) return "";
  const row = (k, v, small) => `<button type="button" class="vrow" data-act="${k}" data-k="away" aria-haspopup="dialog"><span class="l">${esc(t("aw.row"))}</span><span class="v"><b>${esc(v)}</b>${small ? `<small>${esc(small)}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
  if (!p) return row("aw-form", x.entity ? t(x.entity.kind === "cal" ? "aw.noEvent" : "aw.home") : t("aw.nothing"), x.last ? t("aw.lastTo", { x: day(P, x.last.to) }) : x.entity ? from(x) : t("aw.for"));
  if (x.active) return row("ahead", up(p.to ? t("aw.until", { x: when(P, p.to) }) : t("aw.from", { x: when(P, p.from) })), x.odd ? t("aw.runs", { n: oddName(x.odd) }) : p.src ? from(x) : t("aw.fcEmpty"));
  return row("ahead", span(P, p.from, p.to), p.src ? [from(x), p.title].filter(Boolean).join(": ") : t("aw.empty", { x: lasts((ms(p.to) - ms(p.from)) / HOUR) }));
}

// ---------- the window ----------

const head = (icon, title, sub, warn) => `<div class="awh"><span class="ic${warn ? " wn" : ""}">${uiIcon(icon, 28)}</span><p class="swhead">${esc(hold(title))}</p>${sub ? `<p class="sws">${esc(hold(sub))}</p>` : ""}</div>`;
const line = (label, v, small, act) => `<${act ? 'button type="button" data-act="aw-form" aria-haspopup="dialog"' : "div"} class="awr"><span>${esc(label)}</span><span class="v"><b>${esc(v)}</b>${small ? `<small>${esc(small)}</small>` : ""}</span>${act ? uiIcon("chev", 18) : ""}</${act ? "button" : "div"}>`;

/** What is different meanwhile. rest: the cars' departures in the period, undefined while they are not known yet. */
function changes(P, x, rest, open) {
  const one = (icon, b, s) => `<div><span class="i">${uiIcon(icon, 20)}</span><span><b>${esc(b)}</b>${s ? `<small>${esc(hold(s))}</small>` : ""}</span></div>`;
  const car = !P._data.ev ? "" : open ? one("car", t("aw.tripsStay"), t("aw.tripsStayText")) : rest === undefined ? one("car", t("aw.trips"), t("aw.sunCar")) : !rest ? ""
    : one("car", rest.n ? t("aw.tripsRest", { n: rest.n }) : t("aw.tripsNone"), [rest.next ? t("aw.nextTrip", { x: long(P, rest.next) }) : "", t("aw.sunCar")].filter(Boolean).join(" "));
  return `<div class="awc"><h4>${esc(t("aw.changes"))}</h4>`
    + one("balance", t("aw.fc"), x.empty ? t("aw.fcText", { w: watt(P, x.empty.w) }) : t("aw.fcLater"))
    + (x.battery ? one("battery", t("aw.bat"), t("aw.batText")) : "") + car
    + one("bell", t("aw.tell"), t(x.tells ? "aw.tellText" : "aw.tellNone")) + `</div><p class="awn">${esc(t("aw.untouched"))}</p>`;
}

function main(P, x) {
  const p = x.period, may = admin(P), sum = x.sum, btn = (act, label, cls = "") => `<button type="button" class="btn ${cls}" data-act="${act}">${esc(label)}</button>`;
  if (!p) return null;
  const cost = P._data.light?.hours?.[0]?.cost ?? P._data.price;
  const top = !x.active ? head("bag", p.to ? t("aw.empty", { x: lasts((ms(p.to) - ms(p.from)) / HOUR) }) : t("aw.row"), t("aw.begins", { x: long(P, p.from) }))
    : x.odd ? head("power", t("aw.runsSince", { n: oddName(x.odd), s: since(x.odd) }), [t(cost > 0 ? "aw.draws" : "aw.drawsBare", { w: watt(P, x.odd.w), x: cost > 0 ? P._money(x.odd.w / 1000 * cost) : "" }), x.empty ? t("aw.elseOnly", { w: watt(P, x.empty.w) }) : ""].filter(Boolean).join(" "), true)
      : head("check", t("aw.allQuiet"), x.w != null ? t(x.empty && x.w < Math.max(x.empty.w * 2, x.empty.w + 150) ? "aw.asExpected" : "aw.needs", { w: watt(P, x.w) }) : "");
  const rows = (x.active && sum ? line(t("aw.soFar"), kwh(P, sum.kwh), [t("aw.inTime", { x: lasts(sum.hours, true) }), x.empty ? t("aw.wasExpected", { x: kwh(P, x.empty.day_kwh / 24 * sum.hours) }) : ""].filter(Boolean).join(", ")) : "")
    + (p.src ? line(t("aw.by"), x.entity?.name || "", p.title ? t("aw.event", { n: p.title }) : "") : "")
    + (p.to ? line(t("aw.return"), when(P, p.to), "", x.active && may) : line(t("aw.return"), t("aw.open"), may ? t("aw.tapReturn") : "", may));
  const how = `<details class="lthow"><summary>${esc(t("aw.how"))}${uiIcon("chev", 18)}</summary><p>${esc(hold(t("aw.how1")))}</p><p>${esc(hold(t("aw.how2")))}</p></details>`;
  const acts = !may ? [] : x.active ? [x.odd ? btn("aw-fine", t("dc.fine"), "awq") : "", btn("aw-end", t("aw.imBack"))] : [btn("aw-end", t(p.src ? "aw.notAway" : "aw.delete"), "awq"), btn("aw-form", t("aw.edit"))];
  return { body: top + rows + changes(P, x, p.rest, !p.to) + how, acts: acts.filter(Boolean) };
}

function summary(P, x) {
  const l = x.last, s = l?.sum;
  if (!l) return null;
  const h = (ms(l.to) - ms(l.from)) / HOUR, odd = seen(l);
  return { acts: [], body: head("check", s ? t("aw.goneUsed", { x: lasts(h), k: kwh(P, s.kwh) }) : t("aw.gone", { x: lasts(h) }), s && l.usual_kwh ? t("aw.elseKwh", { x: kwh(P, l.usual_kwh / 24 * s.hours) }) : s ? "" : t("aw.counting"))
    + line(t("aw.period"), span(P, l.from, l.to))
    + (s && P._data.sources?.pv?.length ? line(t("aw.sun"), kwh(P, s.pv), s.export > 0.05 ? t("aw.toGrid", { x: kwh(P, s.export) }) : "") : "")
    + (s?.cost != null ? line(t("aw.cost"), P._money(s.cost), s.feed > 0 ? t("aw.feed", { x: P._money(s.feed) }) : "") : "")
    + (odd.length ? odd.slice(0, 5).map((o, i) => line(i ? "" : t("aw.noticed"), t("aw.ran", { n: oddName(o), x: lasts((ms(o.to || l.to) - ms(o.from)) / HOUR) }), t("aw.fromAt", { x: long(P, o.from) }))).join("") : line(t("aw.noticed"), t("aw.noOdd")))
    + `<p class="awn">${esc(t("aw.normal"))}</p>` };
}

/** The window ("away") or the summary after the return ("away:sum"). */
export function awaySheet(P, page) {
  const x = data(P), r = x && (page === "sum" ? summary(P, x) || main(P, x) : main(P, x) || summary(P, x));
  return r && { title: t(x.last && !x.active && (page === "sum" || !x.period) ? "aw.back" : "aw.row"), ic: "house", col: "use", ...r };
}

// ---------- the two times ----------

/** Local date and hour in Home Assistant's time zone. */
function parts(P, at) {
  const s = new Date(at).toLocaleString("sv-SE", { timeZone: P._haTz(), hourCycle: "h23" });
  return { d: s.slice(0, 10), h: Number(s.slice(11, 13)) };
}
const plus = (d, n) => new Date(Date.parse(`${d}T12:00:00Z`) + n * DAY).toISOString().slice(0, 10);
const text = (x) => `${x.d}T${String(x.h).padStart(2, "0")}:00`;

/** Opens the dialog. save(from, to) throws where it fails; settings() leads to the entity; done(saved) comes after it closed. */
export function openAway(P, { save, settings, done }) {
  const root = P.shadowRoot, x = data(P);
  if (!x || root.querySelector("dialog.ppd")) return;
  const p = x.period, now = Date.now(), today = parts(P, now), sat = plus(today.d, (6 - new Date(`${today.d}T12:00:00Z`).getUTCDay() + 7) % 7 || 7);
  const F = p ? { a: parts(P, p.from), b: p.to ? parts(P, p.to) : { d: plus(today.d, 1), h: 18 } } : { a: { d: sat, h: 10 }, b: { d: plus(sat, 1), h: 18 } };
  const d = document.createElement("dialog"), $ = (s) => d.querySelector(s);
  let rest, asked = 0, timer = 0;
  d.className = "ppd awd";
  d.setAttribute("aria-labelledby", "awt");
  const hours = () => (Date.parse(`${text(F.b)}Z`) - Date.parse(`${text(F.a)}Z`)) / HOUR; // wall clock: an hour more or less does not matter here
  const wrong = () => { const h = hours(); return !(h > 0) ? t("aw.err.order") : h > MAX_DAYS * 24 ? t("aw.err.long") : text(F.b) <= text(today) ? t("aw.err.past") : ""; };
  const field = (k, label, fixed) => `<fieldset><legend>${esc(label)}</legend><div><input type="date" data-awd="${k}" value="${F[k].d}" min="${fixed ? "" : plus(today.d, -MAX_DAYS)}" aria-label="${esc(t("aw.dayOf", { x: label }))}"${fixed ? " disabled" : ""}><select data-awh="${k}" aria-label="${esc(t("aw.hourOf", { x: label }))}"${fixed ? " disabled" : ""}>${Array.from({ length: 24 }, (_, h) => `<option value="${h}"${h === F[k].h ? " selected" : ""}>${esc(t("hour", { h }))}</option>`).join("")}</select></div></fieldset>`;
  const below = () => {
    const bad = wrong(), h = hours(), e = x.empty;
    if (bad) return `<p class="pper" role="alert">${esc(bad)}</p>`;
    const bar = (label, cls, w, v) => `<span>${esc(label)}</span><i class="${cls}" style="width:${w}%"></i><span>${esc(t("aw.about", { x: kwh(P, v) }))}</span>`;
    return `<div class="aws"><b>${esc(t("aw.empty", { x: lasts(h) }))}</b>${e && e.usual_kwh > 0 ? `<div class="awb">${bar(t("aw.expected"), "a", Math.min(100, Math.max(3, e.day_kwh / e.usual_kwh * 100)), e.day_kwh / 24 * h)}${bar(t("aw.else"), "", 100, e.usual_kwh / 24 * h)}</div>` : ""}</div>`
      + changes(P, x, rest, false) + (x.entity ? "" : `<button type="button" class="ppadd" data-aw="settings">${esc(t("aw.byEntity"))}</button>`);
  };
  const look = () => {
    clearTimeout(timer);
    rest = undefined;
    const n = ++asked;
    if (!wrong() && P._data.ev) timer = setTimeout(async () => {
      const r = await P._hass.callWS({ type: "home_energy_center/away/look", from: text(F.a), to: text(F.b) }).catch(() => null);
      if (n === asked && r && d.isConnected) { rest = r.rest; draw(); }
    }, 250);
  };
  const draw = () => { $("#awb").innerHTML = below(); $("[type=submit]").disabled = !!wrong(); };
  const close = (saved) => { if (!d.isConnected) return; clearTimeout(timer); if (d.open) d.close(); d.remove(); done(saved); };
  d.innerHTML = `<form method="dialog" novalidate><div class="pphd"><span>${esc(t("aw.row"))}</span><button type="button" class="ib" data-aw="close" aria-label="${esc(t("close"))}">${uiIcon("close", 20)}</button></div><div class="ppbd"><h3 id="awt">${esc(t("aw.ask"))}</h3>`
    + `<div class="awf">${field("a", t("aw.off"), x.active)}${field("b", t("aw.onReturn"))}</div><div id="awb"></div></div><div class="ppft"><p class="pper" id="awe" role="alert" hidden></p><button type="button" class="btn" data-aw="close">${esc(t("set.dlg.cancel"))}</button><button type="submit" class="btn primary">${esc(t("pp.save"))}</button></div></form>`;
  d.addEventListener("change", (e) => {
    const { awd, awh } = e.target.dataset, k = awd || awh;
    if (!k) return;
    if (awd) F[k].d = e.target.value || F[k].d; else F[k].h = Number(e.target.value);
    // The return moves along when the begin passes it.
    if (k === "a" && awd && F.b.d < F.a.d) { F.b.d = plus(F.a.d, 1); $("[data-awd=b]").value = F.b.d; }
    if (awd) e.target.value = F[k].d;
    look();
    draw();
  });
  d.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (wrong()) return;
    const b = $("[type=submit]"), err = $("#awe");
    b.disabled = true; err.hidden = true;
    try { await save(text(F.a), text(F.b)); } catch (x2) { b.disabled = false; err.textContent = t("car.failed", { e: x2?.message || x2 }); err.hidden = false; return; }
    close(true);
  });
  d.addEventListener("cancel", (e) => { e.preventDefault(); close(false); });
  d.addEventListener("click", (e) => {
    if (e.target === d) { const r = d.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close(false); return; }
    const a = e.target.closest("[data-aw]")?.dataset.aw;
    if (a === "close") close(false);
    else if (a === "settings") { close(null); settings(); }
  });
  root.append(d);
  look();
  draw();
  d.showModal();
  $(x.active ? "[data-awd=b]" : "[data-awd=a]").focus();
}

export const AWAYV2_STYLE = `
.nwx.aww .v{color:var(--warnc)}.nwx.aww .v small{color:var(--mute)}
.awh{display:grid;grid-template-columns:52px minmax(0,1fr);gap:0 14px;align-items:center;margin-bottom:16px}.awh .ic{grid-row:1/3;display:grid;place-items:center;width:52px;height:52px;border-radius:50%;background:var(--accent-soft);color:var(--accent)}.awh .ic.wn{background:color-mix(in srgb,var(--warnc) 16%,var(--surface));color:var(--warnc)}.awh .swhead{margin:0;align-self:end}.awh .swhead:last-child{grid-row:1/3;align-self:center}.awh .sws{align-self:start;margin:2px 0 0;text-wrap:pretty}
.awr{box-sizing:border-box;display:flex;align-items:center;gap:12px;width:100%;min-height:56px;padding:8px 0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:inherit;text-align:left}button.awr{cursor:pointer}.awr>span:first-child{flex:none;color:var(--mute)}.awr .v{flex:1;min-width:0;display:grid;text-align:right;text-wrap:balance}.awr b{font-weight:600}.awr small{font-size:13px;color:var(--mute)}.awr>svg{flex:none;color:var(--mute);transform:rotate(-90deg)}
.awc{margin-top:18px}.awc h4{margin:0 0 4px;font-size:15px;font-weight:600;color:var(--ink)}.awc>div{display:grid;grid-template-columns:36px minmax(0,1fr);gap:12px;align-items:center;padding:11px 0;border-top:1px solid var(--rule);line-height:1.4}.awc>h4+div{border:0}.awc .i{display:grid;place-items:center;width:36px;height:36px;border-radius:11px;background:color-mix(in srgb,var(--accent) 13%,var(--surface));color:var(--accent)}.awc b{font-weight:500}.awc small{display:block;font-size:13.5px;color:var(--mute)}
.awn{margin:0;padding:12px 0;border-top:1px solid var(--rule);font-size:13.5px;line-height:1.5;color:var(--mute)}
.sheet:has(.swhead) .sft .btn.awq{background:var(--surface);border-color:var(--rule-strong);color:var(--ink)}
.awf{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}.awf fieldset{min-width:0;margin:0;padding:0;border:0}.awf legend{margin-bottom:8px;padding:0;font-size:15px;font-weight:600}.awf div{display:flex;gap:8px}.awf :is(input,select){min-width:0;height:48px;margin:0;padding:0 10px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:15px var(--sans);color-scheme:light}:host([dark]) .awf :is(input,select){color-scheme:dark}.awf input{flex:1}.awf :disabled{opacity:.55}.awf :focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.aws{margin-top:18px;padding:14px 16px;border-radius:14px;background:var(--surface-alt)}.aws b{display:block;font-size:17px;font-weight:600}.awb{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:7px 12px;align-items:center;margin-top:12px;font-size:13.5px}.awb i{height:12px;border-radius:6px;background:var(--rule-strong)}.awb i.a{background:var(--accent)}
.awd .pper{margin-top:10px}.awd .btn:disabled{opacity:.45;cursor:default}
@media(max-width:620px){.awf{grid-template-columns:1fr}}
`;
