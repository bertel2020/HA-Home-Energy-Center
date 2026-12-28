// "Why did yesterday cost so much?" in the V2 design: a line under the day's chart and its window, with what
// made the difference to the other days of the same kind (daycost.py) and the costs by the hour.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, getCurrency }, { icon: tileIcon, guessIcon }, { hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const PEAK = 18; // the hour that is read out first
const date = (P, iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(P._lang, { day: "numeric", month: "long" });
const yesterday = (P, day) => day === P._haNow(-1).date;
// Always whole currency with two digits, never cents: the list is there to be added up.
const eur = (P, v) => v.toLocaleString(P._lang, { style: "currency", currency: getCurrency() }).replace("-", "−");
const signed = (P, v) => `${v < 0 ? "−" : "+"}${eur(P, Math.abs(v))}`;
const kwh = (P, v) => P._kwh(v);
const ct = (P, v) => `${(v * 100).toLocaleString(P._lang, { maximumFractionDigits: Math.abs(v) < 0.995 && (v * 100) % 1 ? 1 : 0 })}\u00a0ct`;
const tone = (x) => (x.kind === "more" ? "warnc" : "accent");
const stores = (P) => !!(P._data?.sources?.battery || P._data?.sources?.balcony);

const head = (P, x) => (x.kind === "same" ? t("why.same") : t(`why.${x.kind}`, { e: eur(P, Math.abs(x.diff)) }));

/** The sun's part by its direction; where amount and money pull apart it stays neutral. */
const sunny = (P, x) => (x.now > x.usual && x.eur < 0 ? "sunMore" : x.now < x.usual && x.eur > 0 ? "sunLess" : "sun") + (stores(P) ? "Bat" : "");
const name = (P, x) => (x.k === "dev" ? x.name : x.k === "sun" ? t(`why.${sunny(P, x)}`) : t(`why.${x.k}`));
const reason = (P, x) => (x.k === "dev" ? x.name : x.k === "sun" ? t(`why.r.${sunny(P, x)}`) : x.k === "price" ? t(x.now > x.usual ? "why.r.priceUp" : x.now < x.usual ? "why.r.priceDown" : "why.price") : t(`why.${x.k}`));

function because(P, x) {
  if (x.kind === "same") return t(x.work ? "why.sameWork" : "why.sameFree", { a: eur(P, x.cost), b: eur(P, x.usual) });
  if (x.others) return t("why.unmetered");
  const r = x.why.map((i) => reason(P, x.items[i]));
  return !r.length ? t("why.many") : r.length > 1 ? t("why.two", { a: r[0], b: r[1] }) : t("why.one", { a: r[0] });
}

/** The line under the day's chart; nothing while there is nothing to say. */
export function whyRow(P, day) {
  const x = P._why(day).data;
  if (!x?.available) return "";
  return `<button type="button" class="why" data-act="ahead" data-k="why:${esc(day)}" aria-haspopup="dialog" style="--c:var(--${tone(x)})"><span class="bi">${uiIcon("euro", 20)}</span><span><b>${esc(hold(head(P, x)))}</b><small>${esc(hold(because(P, x)))}</small></span>${uiIcon("chev", 16)}</button>`;
}

// ---------- the window ----------

const iconOf = (x) => (x.k === "dev" ? tileIcon(x.sym || guessIcon(x.icon, x.name, x.id)) : x.k === "price" ? uiIcon("euro", 20) : tileIcon({ car: "car", sun: "sun", rest: "dots" }[x.k]));
const COLOR = { dev: "use", car: "ev", sun: "pv", price: "accent", rest: "mute" };

function amount(P, x) {
  if (x.k === "price") return t("why.perKwh", { a: ct(P, x.now), b: ct(P, x.usual) });
  if (x.k === "sun" && (x.now < 0 || x.usual < 0)) return ""; // more went into the storage than came out
  if (x.k === "rest" && (x.more || x.now < 0 || x.usual < 0)) return t(x.more ? "why.restMore" : "why.restOnly");
  return t(x.k === "rest" ? "why.unm" : "why.vs", { a: kwh(P, x.now), b: kwh(P, x.usual) });
}

function parts(P, x, day) {
  const list = [...x.items, ...(Math.abs(x.rest.eur) >= 0.01 || !x.items.length ? [x.rest] : [])], v = list.map((i) => i.eur);
  const lo = Math.min(0, ...v), span = Math.max(0, ...v) - lo || 1, zero = -lo / span * 100;
  return `<ul class="whyl"><li class="sum"><span>${esc(t(x.work ? "why.usualWork" : "why.usualFree"))}</span><b>${esc(eur(P, x.usual))}</b></li>`
    + list.map((i) => { const sub = amount(P, i); return `<li style="--c:var(--${COLOR[i.k]});--z:${zero.toFixed(1)}%;--b:var(--${i.eur > 0 ? "warnc" : "accent"})"><span class="bi">${iconOf(i)}</span><span>${esc(name(P, i))}${sub ? `<small>${esc(hold(sub))}</small>` : ""}</span>`
      + `<span class="tr" aria-hidden="true"><i style="left:${(i.eur < 0 ? (i.eur - lo) / span * 100 : zero).toFixed(1)}%;width:${(Math.abs(i.eur) / span * 100).toFixed(1)}%"></i></span><span class="v">${esc(signed(P, i.eur))}</span></li>`; }).join("")
    + `<li class="sum end"><b>${esc(yesterday(P, day) ? t("day.yesterday") : date(P, day))}</b><b>${esc(eur(P, x.cost))}</b></li></ul>`;
}

const readout = (P, x, h) => t("why.read", { a: t("hour", { h }), b: t("hour", { h: h + 1 }), x: eur(P, x.hours[h].c), y: eur(P, x.hours[h].u) });

function hours(P, x, day) {
  const all = x.hours.flatMap((h) => [h.c, h.u]), hi = Math.max(0, ...all), lo = Math.min(0, ...all), span = (hi - lo) * 1.05 || 1, z = -lo / span * 100;
  const at = P._whyH ?? PEAK, bar = (v) => `bottom:${(v < 0 ? z + v / span * 100 : z).toFixed(1)}%;height:${(Math.abs(v) / span * 100).toFixed(1)}%`;
  return `<div class="dcm"><div class="t"><span>${esc(t("why.hours"))}</span><b class="ro">${esc(readout(P, x, at))}</b></div>`
    + `<div class="dcp whyp" data-day="${esc(day)}"${lo < 0 ? ` style="--z:${z.toFixed(1)}%" data-neg` : ""}>${x.hours.map((h, i) => `<span class="${i === at ? "on" : ""}"><i style="${bar(h.c)}"></i><u style="bottom:${(z + h.u / span * 100).toFixed(1)}%"></u></span>`).join("")}`
    + `<input type="range" min="0" max="23" step="1" value="${at}" data-why="1" aria-label="${esc(t("why.pick"))}" aria-valuetext="${esc(readout(P, x, at))}"></div>`
    + `<div class="whyx" aria-hidden="true">${[0, 12, 24].map((h) => `<span>${esc(t("hour", { h }))}</span>`).join("")}</div><div class="dcl"><span><i class="g"></i>${esc(yesterday(P, day) ? t("day.yesterday") : date(P, day))}</span><span><i class="l"></i>${esc(t("why.usual"))}</span></div></div>`;
}

export function pickWhy(P, box, h) {
  const x = P._whys?.[box.dataset.day]?.data;
  if (!x?.available) return;
  P._whyH = h;
  const text = readout(P, x, h), input = box.querySelector("input");
  box.querySelectorAll(":scope>span").forEach((s, n) => s.classList.toggle("on", n === h));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = h;
  input.setAttribute("aria-valuetext", text);
}

export function hoverWhy(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".whyp");
  if (!box) return;
  const r = box.getBoundingClientRect(), h = Math.max(0, Math.min(23, Math.floor((e.clientX - r.left) / r.width * 24)));
  if (h !== (P._whyH ?? PEAK)) pickWhy(P, box, h);
}

export function whySheet(P, day) {
  const st = P._why(day), x = st.data, title = yesterday(P, day) ? t("why.title.yesterday") : t("why.title.day", { d: date(P, day) }), base = { title, ic: "grid", col: "grid" };
  if (!x) return { ...base, body: `<p class="rest" role="status">${esc(t(st.fail && !st.loading ? "why.failed" : "bal.computing"))}</p>` };
  if (!x.available) return { ...base, body: `<p class="swhead">${esc(x.cost != null ? eur(P, x.cost) : t("why.none"))}</p><p class="sws">${esc(t(["few", "away"].includes(x.reason) ? `why.no.${x.reason}` : "why.no.data"))}</p>` };
  const lead = x.items[x.why[0]], sub = [because(P, x) + (x.kind === "same" ? "" : ".")];
  if (x.colder != null) sub.push(t(x.colder > 0 ? "why.colder" : "why.warmer", { n: Math.abs(x.colder).toLocaleString(P._lang, { maximumFractionDigits: 0 }) }));
  if (lead?.k === "price") sub.push(t("why.priceText", { a: ct(P, lead.now), b: ct(P, lead.usual) }));
  return { ...base, body: `<p class="swhead">${esc(hold(head(P, x)))}</p><p class="sws">${esc(hold(sub.join(" ")))}</p>${parts(P, x, day)}${hours(P, x, day)}<p class="sws whyn">${esc(t(x.work ? "why.noteWork" : "why.noteFree", { n: x.n }))}</p>` };
}

export const DAYCOST_STYLE = `
.why{display:grid;grid-template-columns:36px minmax(0,1fr) 16px;align-items:center;gap:0 12px;width:100%;margin:16px 0 0;padding:14px 0 0;border:0;border-top:1px solid var(--rule);background:none;color:inherit;font:15px/1.35 var(--sans);text-align:left;cursor:pointer}.why>svg{color:var(--faint);transform:rotate(-90deg)}.why b,.why small{display:block}.why b{font-weight:600}.why small{font-size:14px;color:var(--mute)}.why:hover b{color:var(--accent)}.why:focus-visible{outline:2px solid var(--accent);outline-offset:4px;border-radius:8px}
:is(.why,.whyl) .bi{display:grid;place-items:center;width:36px;height:36px;border-radius:11px;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 72%,var(--ink))}:is(.why,.whyl) .bi svg{width:20px;height:20px}
.whyl{list-style:none;margin:14px 0 0;padding:0}.whyl li{display:grid;grid-template-columns:36px minmax(0,1.15fr) minmax(0,1fr) 78px;align-items:center;gap:0 12px;min-height:56px;border-top:1px solid var(--rule);font-size:15px;line-height:1.3}.whyl li>span:nth-child(2){overflow-wrap:anywhere}.whyl small{display:block;font-size:13px;color:var(--mute)}.whyl .v{text-align:right;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.whyl .tr{position:relative;height:14px}.whyl .tr::before{content:"";position:absolute;top:-6px;bottom:-6px;left:var(--z);border-left:1px solid var(--rule-strong)}.whyl .tr i{position:absolute;top:0;height:100%;min-width:3px;border-radius:3px;background:var(--b)}
.whyl li.sum{grid-template-columns:minmax(0,1fr) auto;min-height:48px}.whyl li.sum:first-child{border-top:0}.whyl li.sum b{font-weight:600}.whyl li.end{border-color:var(--rule-strong)}
.dcp.whyp{grid-template-columns:repeat(24,minmax(0,1fr))}.whyp>span{position:relative}.whyp i{position:absolute;left:18%;width:64%;border-radius:3px 3px 0 0}.whyp i,.dcl i.g{background:var(--grid)}.whyp u{position:absolute;left:4%;right:4%;height:2px;margin-bottom:-1px;border-radius:1px;background:var(--ink)}.dcl i.l{width:14px;height:2px;border-radius:1px;background:var(--ink)}
.whyp[data-neg]{border-bottom:0}.whyp[data-neg]::after{content:"";position:absolute;left:0;right:0;bottom:var(--z);border-top:1px solid var(--rule-strong);pointer-events:none}.whyx{display:flex;justify-content:space-between;margin-top:4px;font-size:12px;color:var(--mute)}.whyn{margin-bottom:8px}
@media (max-width:760px){.whyl li:not(.sum){grid-template-columns:36px minmax(0,1fr) auto;padding:9px 0}.whyl .tr{grid-column:2/4;grid-row:2;margin-top:9px;height:10px}}
`;
