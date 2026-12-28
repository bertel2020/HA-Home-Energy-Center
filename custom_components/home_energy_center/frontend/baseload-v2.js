// "Find the base load" in the V2 design: what the house draws day and night, and a guided search for where it
// goes. The user switches something off, the page notices the drop by itself (base-watch.js) and keeps it with a
// name. Nothing is switched from here. Beside it (below on a phone) stands what is known already.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon, guessIcon }, { hold }, { LEN, look, metered, median }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js"), mod("base-watch.js")]);

const BIG_W = 150; // a device this far above what it draws at rest disturbs the search
const SUN_W = 100;

const num = (P, v) => Math.round(v).toLocaleString(P._lang);
const W = (P, v) => `${num(P, v)}\u00a0W`;
const eur = (P, v) => { const d = v > 0 && v < 1 ? 2 : 0; return v.toLocaleString(P._lang, { style: "currency", currency: getCurrency(), minimumFractionDigits: d, maximumFractionDigits: d }); };
const date = (P, iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(P._lang, { day: "numeric", month: "long" });
const year = (P, v) => (v == null ? "" : t("bl.year", { e: eur(P, v) }));
const iconOf = (x) => x.sym || guessIcon(x.icon, x.name, x.id);
const admin = (P) => !!P._hass?.user?.is_admin;
const costOf = (P, w) => (P._base?.eur_w == null ? null : w * P._base.eur_w);

// ---------- the search ----------

const S = (P) => (P._bs ??= { state: "start", trace: [], cons: [], said: "wait", timer: null, hit: null });

/** What the house draws right now, without the car. */
function houseNow(P) {
  const s = P._data?.snapshot;
  return s?.house == null || s.estimated ? null : Math.max(0, s.house - (s.ev || 0));
}

const onPage = (P) => P.isConnected && P._tab === "bilanz" && P._bview === "baseload" && P._v2;

function tick(P) {
  const s = S(P);
  if (s.state !== "measure") return;
  if (!onPage(P)) { stopSearch(P); return; }
  if (document.hidden) { s.trace = []; s.cons = []; s.said = "wait"; return; } // timers stand still there: begin anew
  const w = houseNow(P);
  if (w == null) s.gone = (s.gone || 0) + 1;
  else {
    s.gone = 0;
    s.trace.push(w);
    s.cons.push(Object.fromEntries((P._data.consumers || []).filter((c) => c.w != null).map((c) => [c.id, c.w])));
    if (s.trace.length > LEN) { s.trace.shift(); s.cons.shift(); }
  }
  const x = s.trace.length ? look(s.trace, P._base?.pace?.s) : { state: "wait" };
  s.wide = x.wide;
  // "Settling" stays until it is found or clearly nothing: the headline must not flicker.
  s.said = s.gone > 10 ? "gone" : x.state;
  if (x.state === "found") {
    const id = metered(x.w, s.cons.at(-1 - x.ago) || s.cons[0], s.cons.at(-1));
    s.hit = { ...x, own: id ? P._data.consumers.find((c) => c.id === id)?.name || null : null, name: "", off: true };
    s.state = "found";
    halt(s);
  }
  P._showBase();
}

const halt = (s) => { clearInterval(s.timer); s.timer = null; };

export function startSearch(P) {
  const s = S(P);
  halt(s);
  Object.assign(s, { state: "measure", trace: [], cons: [], said: "wait", hit: null, gone: 0, err: "" });
  s.timer = setInterval(() => tick(P), 1000);
  tick(P);
}

export function stopSearch(P, state = "start") {
  const s = S(P);
  halt(s);
  Object.assign(s, { state, trace: [], cons: [], hit: null });
}

/** A press on one of the page's buttons. */
export async function baseAct(P, b) {
  const s = S(P), k = b.dataset.k;
  if (k === "start" || k === "skip") { startSearch(P); P._showBase(); }
  else if (k === "done") { stopSearch(P); P._showBase(); }
  else if (k === "chip") { s.hit.name = b.dataset.v; s.err = ""; P._showBase(); P.shadowRoot.getElementById("blname")?.focus({ preventScroll: true }); }
  else if (k === "off") { s.hit.off = b.dataset.v === "1"; P._showBase(); }
  else if (k === "open") { if (P._tiles()) P._dwOpen("baseload", b); else P._go("bilanz", "dauerverbrauch"); }
  else if (k === "edit") editFound(P, b.dataset.id);
  else if (k === "keep" && !s.busy) {
    const { w, off } = s.hit, name = s.hit.name.trim();
    if (!name) { s.err = t("bl.nameNeeded"); P._showBase(); P.shadowRoot.getElementById("blname")?.focus(); return; }
    s.busy = true;
    try { await P._setBase({ do: "add", name, w, off }); } catch (err) { P._toast(t("car.failed", { e: err?.message || err }), true); return; } finally { s.busy = false; }
    P._toast(t("bl.kept", { name, w: W(P, w) }));
    if (onPage(P) && s.state === "found") startSearch(P);
    P._showBase();
  }
}

/** What is typed as the name; the page keeps it over the next drawing. */
export function inputBase(P, el) {
  if (el.id !== "blname") return false;
  const s = S(P);
  if (s.hit) { s.hit.name = el.value; if (s.err) { s.err = ""; P._showBase(); } }
  return true;
}

// ---------- the page ----------

const answer = (ic, c, title, sub, more = "") => `<div class="dcans" role="status" style="--c:var(--${c})"><span class="bi">${ic}</span><h3>${esc(hold(title))}</h3>${sub ? `<p>${esc(hold(sub))}</p>` : ""}</div>${more}`;
const btn = (k, text, c = "", more = "") => `<button type="button" class="btn${c ? ` ${c}` : ""}" data-act="base" data-k="${k}"${more}>${esc(t(text))}</button>`;
const foot = (...b) => `<div class="dcfoot">${b.join("")}</div>`;

function share(P, x) {
  if (x.base_w == null || x.base_w <= 0) return "";
  const k = Math.min(x.known_w, x.base_w);
  return `<div class="blshr"><p><span>${esc(t("bl.known", { w: W(P, k) }))}</span><span>${esc(t("bl.open", { w: W(P, x.open_w) }))}</span></p><div aria-hidden="true">${k ? `<i style="flex:${k};background:var(--use)"></i>` : ""}${x.open_w ? `<i class="u" style="flex:${x.open_w}"></i>` : ""}</div></div>`;
}

const seconds = (P, s) => s.toLocaleString(P._lang, { maximumFractionDigits: 0 });

/** What a search needs, as a list: whether the meter is quick enough, whether something big runs, the sun. */
function checks(P, x) {
  const li = (ok, title, sub) => `<li class="${ok ? "" : "no"}">${uiIcon(ok === null ? "info" : ok ? "check" : "warn", 20)}<span>${esc(hold(title))}<small>${esc(hold(sub))}</small></span></li>`;
  const at = Object.fromEntries(x.meters.map((m) => [m.id, m.w])), d = P._data, s = d.snapshot;
  const big = (d.consumers || []).filter((c) => c.w != null && c.w >= (at[c.id] || 0) + BIG_W).sort((a, b) => b.w - a.w).map((c) => c.name);
  if ((s?.ev || 0) > BIG_W) big.unshift(t("n.car"));
  const pv = (s?.pv_total || 0) > SUN_W;
  return `<ul class="blpre">${li(x.pace.ok, t(x.pace.ok ? "bl.fast" : "bl.pace"), x.pace.ok ? t("bl.every", { n: seconds(P, x.pace.s) }) : t("bl.paceText"))}`
    + (big.length ? li(false, t("bl.big", { x: big.slice(0, 3).join(", ") }), t("bl.bigText")) : d.consumers?.length ? li(true, t("bl.noBig"), t("bl.noBigText")) : li(null, t("bl.look"), t("bl.lookText")))
    + (d.sources?.pv?.length ? li(pv ? false : true, t(pv ? "bl.sun" : "bl.noSun"), t(pv ? "bl.sunText" : "bl.noSunText")) : "") + "</ul>";
}

function trace(P) {
  const v = S(P).trace, w = v.at(-1);
  if (w == null) return "";
  // The range follows the values, but never so narrow that the meter's trembling looks like a storm.
  const mid = median(v), lo = Math.min(...v, mid - 25), hi = Math.max(...v, mid + 25), n = LEN - 1, off = LEN - v.length;
  const pts = v.map((y, i) => `${((i + off) / n * 100).toFixed(2)},${(4 + (hi - y) / (hi - lo) * 92).toFixed(2)}`).join(" "), s = P._base?.pace?.s;
  return `<div class="bllive"><div class="lnum"><b>${esc(num(P, w))}<small>W</small></b><span>${esc(t("bl.now"))}${s ? `<br>${esc(t("bl.every", { n: seconds(P, s) }))}` : ""}</span></div>`
    + `<div class="bltr"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="var(--use)" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg></div><div class="bltx" aria-hidden="true"><span>${esc(t("bl.ago"))}</span><span>${esc(t("lt.nowl"))}</span></div></div>`;
}

function measuring(P) {
  const s = S(P), end = trace(P) + foot(btn("done", "bl.enough"));
  const HEAD = { wait: ["clock", "use", "bl.wait", "bl.waitText"], gone: ["warn", "warnc", "bl.gone", "bl.goneText"], settling: ["clock", "use", "bl.settling", "bl.settlingText"], noisy: ["warn", "warnc", "bl.noisy", "bl.noisyText"] };
  const [ic, c, a, b] = HEAD[s.said] || ["", "use", "bl.do", "bl.doText"];
  return answer(ic ? uiIcon(ic, 24) : tileIcon("plug"), c, t(a), t(b, { w: W(P, Math.round((s.wide || 0) / 10) * 10) }), end);
}

function foundCard(P, x) {
  const s = S(P), h = s.hit, e = costOf(P, h.w), from = t("bl.fromTo", { a: num(P, h.before), b: W(P, h.after) });
  if (h.own) return answer(uiIcon("check", 24), "accent", t("bl.ownHead", { name: h.own, w: W(P, h.w) }), t("bl.ownText"), foot(btn("skip", "bl.goOn", "primary")));
  const chips = t("bl.names").split("|"), much = x.base_w != null && h.w > x.base_w;
  return answer(uiIcon("check", 24), "accent", e == null ? t("bl.hit", { w: W(P, h.w) }) : t("bl.hitEur", { w: W(P, h.w), e: eur(P, e) }), `${from} ${t(much ? "bl.much" : "bl.always")}`,
    `<div class="blfld"><label for="blname">${esc(t("bl.what"))}</label><input id="blname" type="text" maxlength="60" autocomplete="off" placeholder="${esc(t("bl.name"))}" value="${esc(h.name)}"${s.err ? ' aria-invalid="true" aria-describedby="blerr"' : ""}>${s.err ? `<p class="blerr" id="blerr" role="alert">${esc(s.err)}</p>` : ""}`
    + `<div class="blchips">${chips.map((n) => `<button type="button" data-act="base" data-k="chip" data-v="${esc(n)}">${esc(n)}</button>`).join("")}</div></div>`
    + `<div class="blfld"><span class="lb" id="bltw">${esc(t("bl.may"))}</span><div class="bltwo" role="group" aria-labelledby="bltw">${[[1, "bl.off"], [0, "bl.on"]].map(([v, k]) => `<button type="button" data-act="base" data-k="off" data-v="${v}" aria-pressed="${h.off === !!v}">${esc(t(k))}</button>`).join("")}</div></div>`
    + foot(btn("skip", "bl.drop"), btn("keep", "bl.keep", "primary")));
}

/** The quietest hour of the last 28 nights: those before the search and those since. */
function nightsChart(P, x) {
  const top = Math.max(...x.nights.map((n) => n.w || 0), 1) * 1.05, last = x.nights.findLast((n) => n.w != null), r = x.result;
  const say = t("bl.chartSay", { a: W(P, r.before), b: W(P, r.after) });
  return `<div class="dcm blng"><div class="t"><span>${esc(t("bl.nights"))}</span><b>${last ? esc(W(P, last.w)) : ""}</b></div><div class="dcp" role="img" aria-label="${esc(say)}">${x.nights.map((n) => `<span><i class="${n.d <= r.from ? "p" : ""}" style="height:${((n.w || 0) / top * 100).toFixed(1)}%"></i></span>`).join("")}</div>`
    + `<div class="bltx" aria-hidden="true"><span>${esc(date(P, x.nights[0].d))}</span><span>${esc(date(P, x.nights.at(-1).d))}</span></div><div class="dcl"><span><i class="p"></i>${esc(t("bl.before"))}</span><span><i></i>${esc(t("bl.after"))}</span></div></div>`;
}

function startCard(P, x) {
  const more = x.found.length > 0, slow = x.pace.ok === false, r = x.result;
  const go = !admin(P) ? `<p class="dcnote blad">${esc(t("bl.admin"))}</p>` : slow ? "" : foot(btn("start", more ? "bl.further" : "bl.start", more ? "" : "primary", x.pace.ok === null || houseNow(P) == null ? " disabled" : ""));
  const need = slow ? `<ul class="blpre"><li class="no">${uiIcon("warn", 20)}<span>${esc(hold(t("bl.slowNeed")))}<small>${esc(t("bl.slowHow"))}</small></span></li></ul>` : checks(P, x);
  if (r) {
    return (r.kind === "less"
      ? answer(uiIcon("check", 24), "accent", t("bl.lessHead", { w: W(P, r.w) }), `${t("bl.lessText", { a: W(P, r.after), b: W(P, r.before) })}${r.eur ? ` ${t("bl.lessEur", { e: eur(P, r.eur) })}` : ""}`)
      : answer(uiIcon("info", 24), "mute", t("bl.sameHead"), t("bl.sameText", { a: W(P, r.after), b: W(P, r.before) }))) + nightsChart(P, x) + go;
  }
  if (x.off_w) {
    const n = x.found.filter((f) => f.off && !f.gone && !f.meter).length;
    return answer(uiIcon("euro", 24), "accent", x.off_eur == null ? t("bl.saveW", { w: W(P, x.off_w) }) : t("bl.save", { e: eur(P, x.off_eur) }), `${t(n === 1 ? "bl.offOne" : "bl.offMany", { n, w: W(P, x.off_w) })} ${x.due ? t("bl.due", { d: date(P, x.due) }) : ""}`) + share(P, x) + go;
  }
  if (slow) return answer(uiIcon("clock", 24), "mute", t("bl.slow"), t(x.pace.s ? "bl.slowText" : "bl.slowNone", { n: seconds(P, x.pace.s || 0) })) + share(P, x) + need;
  if (x.base_w == null) return answer(uiIcon("clock", 24), "mute", t("bl.new"), t("bl.newText", { n: x.have, of: x.need })) + need + go;
  const open = x.open_w > 0 ? t("bl.openText", { w: W(P, x.open_w) }) : t("bl.allKnown");
  return answer(tileIcon("plug"), "use", t("bl.head", { w: W(P, x.base_w) }), `${x.base_eur == null ? t("bl.dayNight") : t("bl.dayNightEur", { e: eur(P, x.base_eur) })} ${open}`) + share(P, x) + need + go;
}

function list(P, x) {
  const all = [...x.meters.map((m) => ({ ...m, own: true })), ...x.found.filter((f) => !f.gone && !f.meter)].sort((a, b) => b.w - a.w);
  const row = (f) => {
    const tag = f.own || !admin(P) ? "div" : "button", c = f.own ? "" : f.off ? "bloff" : "";
    return `<li><${tag}${tag === "button" ? ` type="button" data-act="base" data-k="edit" data-id="${esc(f.id)}" aria-haspopup="dialog"` : ""} class="brow${tag === "div" ? " nochev" : ""}" style="--c:var(--use)"><span class="bi">${tileIcon(iconOf(f))}</span><span class="n">${esc(f.name)}<small class="${c}">${esc(t(f.own ? "bl.metered" : f.off ? "bl.canOff" : "bl.mustOn"))}</small></span>`
      + `<span class="v"><b>${esc(W(P, f.w))}</b><small>${esc(year(P, f.eur))}</small></span>${tag === "button" ? uiIcon("chev", 16) : ""}</${tag}></li>`;
  };
  if (!all.length) return `<section class="card brows"><h4 class="dch">${esc(t("bl.list"))}</h4><p class="blnone">${esc(t("bl.none"))}</p></section>`;
  return `<section class="card brows"><h4 class="dch">${esc(t("bl.list"))}</h4><ul>${all.map(row).join("")}</ul>${x.open_w == null ? "" : `<p class="dcsum"><span>${esc(t("bl.stillOpen"))}</span><span>${esc(W(P, x.open_w))}</span></p>`}</section>`;
}

/** The whole page, in every state. */
export function basePage(P) {
  const x = P._base, s = S(P);
  const say = (title, text, more = "") => `<div class="bgrid"><section class="card">${answer(tileIcon("plug"), "mute", title, text)}${more}</section></div>`;
  if (!x) return P._baseLoading || !P._baseAt ? say(t("bl.title"), t("dc.computing")) : say(t("bl.title"), t("bl.failed"), foot(`<button type="button" class="btn" data-act="base-retry">${esc(t("retry"))}</button>`));
  if (!x.available) return say(t("bl.title"), t("bl.unavailable"));
  const main = s.state === "measure" ? measuring(P) : s.state === "found" ? foundCard(P, x) : startCard(P, x);
  return `<div class="bgrid"><section class="card bmain">${main}</section><div class="bcol">${list(P, x)}<p class="dcnote">${esc(t("bl.note"))}</p></div></div>`;
}

/** The way here, on top of the device check. */
export function baseRow(P) {
  const x = P._base;
  if (x && !x.available) return "";
  const sub = !x ? "" : x.result?.kind === "less" ? t("bl.rowLess", { w: W(P, x.result.w) }) : x.base_w == null ? t("bl.rowNew") : x.open_w > 0 ? t("bl.rowOpen", { w: W(P, x.open_w) }) : t("bl.allKnownRow");
  return `<section class="card brows"><ul><li><button type="button" class="brow" data-act="bview" data-k="baseload" style="--c:var(--use)"><span class="bi">${tileIcon("plug")}</span><span class="n">${esc(t("bl.title"))}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span>`
    + `<span class="v">${x?.base_w != null ? `<b>${esc(W(P, x.base_w))}</b><small>${esc(year(P, x.base_eur))}</small>` : ""}</span>${uiIcon("chev", 16)}</button></li></ul></section>`;
}

/** Back to the device check. */
export const baseBack = () => `<button type="button" class="bback" data-act="bview" data-k="devices">${uiIcon("chev", 18)}${esc(t("dc.title"))}</button>`;

// ---------- the window of something found ----------

function editFound(P, id) {
  const x = P._base?.found?.find((f) => f.id === id), root = P.shadowRoot;
  if (!x || root.querySelector("dialog.ppd")) return;
  const d = document.createElement("dialog"), $ = (s) => d.querySelector(s);
  d.className = "ppd";
  d.setAttribute("aria-labelledby", "blh");
  const radio = (v, text) => `<label><input type="radio" name="bloff" value="${v}"${(x.off ? "1" : "0") === v ? " checked" : ""}><span>${esc(t(text))}</span></label>`;
  d.innerHTML = `<form method="dialog" novalidate><div class="pphd"><span>${esc(t("bl.title"))}</span><button type="button" class="ib" data-bl="close" aria-label="${esc(t("close"))}">${uiIcon("close", 20)}</button></div><div class="ppbd"><h3 id="blh">${esc([W(P, x.w), year(P, x.eur)].filter(Boolean).join(", "))}</h3>`
    + `<div class="ppf"><label for="bl-n">${esc(t("bl.name"))}</label><span class="ppin"><input id="bl-n" maxlength="60" autocomplete="off" value="${esc(x.name)}" aria-describedby="bl-e"></span></div>`
    + `<fieldset class="ppf"><legend>${esc(t("bl.may"))}</legend><div class="ppsg" style="--k:2">${radio("1", "bl.off")}${radio("0", "bl.on")}</div></fieldset></div>`
    + `<div class="ppft"><p class="pper" id="bl-e" role="alert" hidden></p><button type="button" class="btn" data-bl="remove">${esc(t("bl.remove"))}</button><button type="submit" class="btn primary">${esc(t("pp.save"))}</button></div></form>`;
  const close = () => { if (!d.isConnected) return; if (d.open) d.close(); d.remove(); (root.querySelector(`#baseload [data-id="${CSS.escape(id)}"]`) || root.querySelector("#per .bback"))?.focus({ preventScroll: true }); };
  const bad = (text) => { const p = $("#bl-e"); p.textContent = text; p.hidden = false; };
  const send = async (data) => {
    const all = [...d.querySelectorAll(".ppft .btn")];
    all.forEach((b) => { b.disabled = true; });
    try { await P._setBase({ item: id, ...data }); } catch (err) { all.forEach((b) => { b.disabled = false; }); bad(t("car.failed", { e: err?.message || err })); return; }
    P._showBase();
    close();
  };
  d.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = $("#bl-n").value.trim();
    if (!name) { bad(t("bl.nameNeeded")); $("#bl-n").setAttribute("aria-invalid", "true"); $("#bl-n").focus(); return; }
    send({ do: "edit", name, off: $("[name=bloff]:checked").value === "1" });
  });
  d.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  d.addEventListener("click", (e) => {
    if (e.target === d) { const r = d.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close(); return; }
    const a = e.target.closest("[data-bl]")?.dataset.bl;
    if (a === "close") close(); else if (a === "remove") send({ do: "remove" });
  });
  root.append(d);
  d.showModal();
}

export const BASELOAD_STYLE = `
.bllive{margin-top:18px;padding-top:16px;border-top:1px solid var(--rule)}.lnum{display:flex;align-items:baseline;justify-content:space-between;gap:12px}.lnum b{font-size:44px;line-height:1.05;font-weight:600;letter-spacing:-.03em;font-variant-numeric:tabular-nums}.lnum b small{margin-left:5px;font-size:20px;font-weight:500;letter-spacing:0}.lnum span{font-size:13px;color:var(--mute);text-align:right}
.bltr{position:relative;height:130px;margin-top:12px;border-bottom:1px solid var(--rule-strong);background:linear-gradient(var(--rule) 0 0) 0 0/100% 1px no-repeat,linear-gradient(var(--rule) 0 0) 0 50%/100% 1px no-repeat}.bltr svg{position:absolute;inset:0;width:100%;height:100%}.bltx{display:flex;justify-content:space-between;margin-top:4px;font-size:12px;color:var(--mute)}
.blfld{margin-top:18px}.blfld label,.blfld .lb{display:block;margin-bottom:6px;font-size:14px;font-weight:600}.blfld input{box-sizing:border-box;width:100%;min-height:46px;padding:0 13px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:16px var(--sans)}.blfld input[aria-invalid]{border-color:var(--danger)}.blerr{margin:6px 0 0;font-size:13px;color:var(--danger)}
.blchips{display:flex;flex-wrap:wrap;gap:8px;margin-top:9px}.blchips button{min-height:44px;padding:0 13px;border:1px solid var(--rule);border-radius:10px;background:var(--surface-alt);color:var(--ink);font:14px var(--sans);cursor:pointer}
.bltwo{display:grid;grid-template-columns:1fr 1fr;padding:3px;border-radius:11px;background:var(--surface-alt)}.bltwo button{min-height:44px;border:0;border-radius:9px;background:none;color:var(--mute);font:15px var(--sans);cursor:pointer}.bltwo button[aria-pressed=true]{background:var(--accent);color:var(--accent-ink);font-weight:600}
.blfld input:focus-visible,.blchips button:focus-visible,.bltwo button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}#baseload .dcfoot .btn{min-height:44px}
.blshr{margin-top:18px}.blshr p{display:flex;justify-content:space-between;gap:12px;margin:0 0 7px;font-size:14px;color:var(--mute)}.blshr div{display:flex;gap:2px;height:14px;border-radius:7px;overflow:hidden}.blshr i{display:block;min-width:3px}.blshr i.u{background:color-mix(in srgb,var(--mute) 45%,var(--surface))}
.blpre{list-style:none;margin:16px 0 0;padding:0}.blpre li{display:grid;grid-template-columns:22px minmax(0,1fr);gap:10px;padding:10px 0;border-top:1px solid var(--rule);font-size:15px;line-height:1.35}.blpre svg{margin-top:1px;color:var(--accent)}.blpre .no svg{color:var(--warnc)}.blpre small{display:block;font-size:13px;color:var(--mute)}.blpre+.dcfoot{margin-top:4px}
#baseload .brow small{white-space:normal}.brow small.bloff{color:var(--accent);font-weight:600}.blnone{margin:0;padding:4px 0 12px;font-size:14px;line-height:1.45;color:var(--mute)}.blad{margin:14px 0 0}
.blng .dcp{grid-template-columns:repeat(28,minmax(0,1fr))}.blng .dcp i{width:70%}
@media (max-width:760px){.bltr{height:104px}.lnum b{font-size:40px}}
`;
