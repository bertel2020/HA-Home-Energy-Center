// The energy light in the V2 design: a row on the page "Now" says whether this is a good moment to switch
// something on; its window shows the cost of the coming hours and the next good time. A second page of the
// window tells how to put the light on a lamp or a display. The colour never stands alone: symbol and words go with it.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t }, { moment }, { hold }] = await Promise.all([mod("ui.js"), mod("i18n.js"), mod("plan-v2.js"), mod("balance-v2.js")]);

const SIGN = { green: "check", yellow: "minus", red: "clock" };
const up = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const ct = (P, v) => `${(Math.round(v * 100) || 0).toLocaleString(P._lang)} ct`;
const hourOf = (P, iso) => Number(new Date(iso).toLocaleString("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: P._haTz() }));
// Midnight goes by its name: "tomorrow from 0:00" is hard to read, and within 24 hours there is only one.
const at = (P, iso) => { const d = new Date(iso); return { ...moment(P, d.getTime()), mid: hourOf(P, iso) === 0 && d.getMinutes() === 0 }; };
const round = (color, px) => `<i class="ltl" data-c="${color || "none"}" style="width:${px}px;height:${px}px">${uiIcon(SIGN[color] || "help", Math.round(px * 0.6))}</i>`;

/** The row on "Now"; nothing while there is no light to show (no prices, or an older backend). */
export function lightRow(P) {
  const x = P._data?.light;
  if (!x) return "";
  const sub = !x.color ? t("lt.waiting") : x.flat ? t("lt.same") : x.color === "green" ? (x.until ? t("lt.until", at(P, x.until)) : "") : x.next ? t("lt.cheaper", at(P, x.next[0])) : "";
  return `<button type="button" class="nwx" data-act="ahead" data-k="light" aria-haspopup="dialog"><span class="l">${esc(t("lt.row"))}</span><span class="v"><span class="ltv">${round(x.color, 22)}${esc(t(`lt.${x.color || "none"}`))}</span>${sub ? `<small>${esc(up(sub))}</small>` : ""}</span>${uiIcon("chev", 18)}</button>`;
}

const readout = (P, x, i) => hold(t("lt.read", { m: i ? up([at(P, x.hours[i].t).day, at(P, x.hours[i].t).time].filter(Boolean).join(" ")) : t("lt.now"), c: ct(P, x.hours[i].cost), l: t(`lt.${x.hours[i].color}`) }));

function chart(P, x) {
  const n = x.hours.length, i = Math.min(P._lightI ?? 0, n - 1), top = Math.max(...x.hours.map((h) => h.cost), 0.001) * 1.05, low = Math.min(0, ...x.hours.map((h) => h.cost)), pct = (v) => (v / (top - low) * 100).toFixed(1); // below zero the bars hang from the zero line
  const label = (h, k) => { const o = hourOf(P, h.t); return k === 0 ? t("lt.nowl") : k < 3 || k > n - 2 || o % 6 ? "" : o ? t("hour", { h: o }) : t("dayl.tomorrow"); };
  return `<div class="ltc"><div class="t"><span>${esc(t("lt.chart", { n }))}</span><b class="ro">${esc(readout(P, x, i))}</b></div>`
    + `<div class="ltb${low < 0 ? " neg" : ""}" style="--n:${n};--z:${pct(-low)}%">${x.hours.map((h, k) => `<span class="${k === i ? "on" : ""}"><i data-c="${h.color}" style="height:${Math.max(1, pct(Math.abs(h.cost)))}%;bottom:${pct(Math.min(h.cost, 0) - low)}%"></i></span>`).join("")}`
    + `<input type="range" min="0" max="${n - 1}" step="1" value="${i}" data-lt="1" aria-label="${esc(t("lt.pick"))}" aria-valuetext="${esc(readout(P, x, i))}"></div>`
    + `<div class="ltx" style="--n:${n}" aria-hidden="true">${x.hours.map((h, k) => `<span>${esc(label(h, k))}</span>`).join("")}</div>`
    + `<div class="ltk">${Object.keys(SIGN).filter((c) => x.hours.some((h) => h.color === c)).map((c) => `<span><i data-c="${c}"></i>${esc(t(`lt.${c}`))}</span>`).join("")}</div></div>`;
}

/** Another hour was chosen: only the mark and the reading change. */
export function pickHour(P, box, i) {
  const x = P._data?.light;
  if (!x?.hours?.[i]) return;
  P._lightI = i;
  const text = readout(P, x, i), input = box.querySelector("input");
  box.querySelectorAll(":scope>span").forEach((s, k) => s.classList.toggle("on", k === i));
  box.previousElementSibling.querySelector(".ro").textContent = text;
  input.value = i;
  input.setAttribute("aria-valuetext", text);
}

/** The mouse over the chart chooses the hour under it. */
export function hoverHour(P, e) {
  const box = e.pointerType === "mouse" && e.target.closest?.(".ltb");
  if (!box) return;
  const r = box.getBoundingClientRect(), n = box.querySelectorAll(":scope>span").length, i = Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / r.width * n)));
  if (i !== (P._lightI ?? 0)) pickHour(P, box, i);
}

const head = (color, title, sub) => `<div class="lth">${round(color, 52)}<p class="swhead">${esc(hold(title))}</p><p class="sws">${esc(hold(sub))}</p></div>`;

function main(P, x) {
  if (!x.color) return { body: head("", t("lt.none"), t("lt.noneText")), acts: [] };
  const cost = x.hours[0].cost, other = x.color === "green" || x.best.t === x.hours[0].t ? x.worst : x.best;
  const sub = x.flat ? t("lt.whySame", { a: ct(P, cost), n: x.hours.length }) : t(other === x.worst ? "lt.whyGood" : "lt.whyWait", { a: ct(P, cost), b: ct(P, other.cost), ...at(P, other.t) });
  const title = x.flat ? t("lt.headSame") : [t(`lt.${x.color}`), x.color === "green" && x.until ? t("lt.until", at(P, x.until)) : ""].filter(Boolean).join(", ");
  // A good time that reaches the end of the view has no known end.
  const open = x.next && Date.parse(x.next[1]) >= Date.parse(x.hours[x.hours.length - 1].t) + 36e5;
  const [a, b] = (x.next || []).map((iso) => Date.parse(iso)), good = x.hours.filter((h) => Date.parse(h.t) >= a && Date.parse(h.t) < b);
  const from = x.next && at(P, x.next[0]), saved = cost - Math.min(...good.map((h) => h.cost)); // in that good time, not in a later one
  const row = from ? `<div class="ltn"><span>${esc(t(x.color === "green" ? "lt.after" : "lt.next"))}</span><span class="v"><b>${esc(up(t("lt.range", { day: from.day, a: from.time, b: open ? "" : at(P, x.next[1]).time })))}</b>${x.color !== "green" && saved >= 0.01 ? `<small>${esc(hold(t("lt.saved", { x: ct(P, saved) })))}</small>` : ""}</span></div>` : "";
  return { body: `${head(x.color, title, sub)}${chart(P, x)}${row}<details class="lthow"><summary>${esc(t("lt.how"))}${uiIcon("chev", 18)}</summary><p>${esc(hold(t("lt.how1")))}</p><p>${esc(hold(t("lt.how2")))}</p></details>`,
    acts: [`<button type="button" class="btn" data-act="station" data-k="light:show">${esc(t("lt.show"))}</button>`] };
}

function show(P, x) {
  const admin = !!P._hass?.user?.is_admin, name = x.entity ? P._hass?.states?.[x.entity]?.attributes?.friendly_name : "";
  return `<p class="swhead">${esc(t("lt.show"))}</p><p class="sws">${esc(t("lt.showText"))}</p><div class="ltw">`
    + `<section><div class="ltr" data-c="${x.color || "none"}"><i></i></div><h4>${esc(t("lt.lamp"))}</h4><p>${esc(t(admin ? "lt.lampText" : "lt.lampAdmin"))}</p>${admin ? `<button type="button" class="btn" data-act="lt-blueprint">${esc(t("lt.blueprint"))}</button>` : ""}</section>`
    + `<section><div class="ltd"><div>${round(x.color, 36)}<span><b>${esc(name || t("lt.title"))}</b><small>${esc(t(`lt.${x.color || "none"}`))}</small></span></div></div><h4>${esc(t("lt.display"))}</h4><p>${esc(t(x.entity ? "lt.displayText" : "lt.noSensor"))}</p>${x.entity ? `<p class="lte">${esc(x.entity).replace(/([._])/g, "$1<wbr>")}</p>` : ""}</section></div>`;
}

/** The window, or its second page ("light:show"). */
export function lightSheet(P, page) {
  const x = P._data?.light;
  if (!x) return null;
  const { body, acts } = page === "show" ? { body: show(P, x), acts: [] } : main(P, x);
  return { title: t("lt.title"), ic: "light", col: "use", body, acts };
}

/** Puts the blueprint for lamps into Home Assistant and opens its list. One that is there already stays as it is. */
export async function saveBlueprint(P) {
  const file = `energy_light_lamp_${t("lt.lang")}.yaml`, yaml = await fetch(new URL(`./blueprints/${file}${q}`, import.meta.url));
  if (!yaml.ok) throw new Error(String(yaml.status));
  try {
    await P._hass.callWS({ type: "blueprint/save", domain: "automation", path: `home_energy_center/${file}`, yaml: await yaml.text() });
  } catch (err) {
    if (err?.code !== "already_exists") throw err;
  }
}

export const LIGHTV2_STYLE = `
:host{--lt-g:#23854b;--lt-y:#d99a00;--lt-r:#c43d2b;--lt-on:#fff}:host([dark]){--lt-g:#5fd08a;--lt-y:#ffc94d;--lt-r:#ff8571;--lt-on:#10262b}
[data-c=green]{--c:var(--lt-g)}[data-c=yellow]{--c:var(--lt-y)}[data-c=red]{--c:var(--lt-r)}[data-c=none]{--c:var(--faint)}
.ltl{flex:none;display:grid;place-items:center;border-radius:50%;background:var(--c);color:var(--lt-on)}.ltl[data-c=yellow]{color:#10262b}.ltv{display:inline-flex;align-items:center;justify-content:flex-end;gap:8px}
.lth{display:grid;grid-template-columns:52px minmax(0,1fr);gap:0 14px;align-items:center}.lth .ltl{grid-row:1/3}.lth .swhead{margin:0;align-self:end}.lth .sws{align-self:start;margin:2px 0 0;text-wrap:pretty}
.ltc{margin-top:20px}.ltc .t{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:13px;color:var(--mute)}.ltc .t b{font-size:14px;font-weight:600;color:var(--ink);text-align:right;font-variant-numeric:tabular-nums}
.ltb{position:relative;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));height:132px;margin-top:10px;border-bottom:1px solid var(--rule-strong)}.ltb>span{display:flex;align-items:flex-end;justify-content:center;border-radius:5px 5px 0 0}.ltb>span.on{background:color-mix(in srgb,var(--accent) 14%,transparent)}
.ltb.neg{border-bottom:0}.ltb.neg::after{content:"";position:absolute;left:0;right:0;bottom:var(--z);border-top:1px solid var(--rule-strong);pointer-events:none}
.ltb i{position:relative;display:block;width:calc(100% - 3px);max-width:20px;border-radius:4px 4px 0 0;background:var(--c)}
.ltb input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer;touch-action:pan-y}.ltb:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:4px;border-radius:4px}
.ltx{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));margin-top:4px;font-size:12px;line-height:18px;color:var(--mute)}.ltx span{min-width:0;white-space:nowrap}
.ltk{display:flex;flex-wrap:wrap;gap:4px 18px;margin-top:8px;font-size:13px;color:var(--mute)}.ltk span{display:inline-flex;align-items:center;gap:7px}.ltk i{width:10px;height:10px;border-radius:50%;background:var(--c)}
.ltn{display:flex;align-items:center;gap:12px;min-height:56px;margin-top:14px;padding:8px 0;border-top:1px solid var(--rule)}.ltn>span:first-child{color:var(--mute)}.ltn .v{flex:1;display:grid;text-align:right}.ltn b{font-weight:600}.ltn small{font-size:13px;color:var(--mute)}
.lthow{border-top:1px solid var(--rule)}.ltc+.lthow{margin-top:14px}.lthow summary{display:flex;align-items:center;justify-content:space-between;min-height:52px;cursor:pointer;list-style:none;color:var(--mute)}.lthow summary::-webkit-details-marker{display:none}.lthow[open] summary svg{transform:rotate(180deg)}.lthow summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:6px}.lthow p{margin:0 0 12px;max-width:66ch;font-size:14px;line-height:1.55;color:var(--mute)}
.ltw{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;margin:16px 0 8px}.ltw section{display:flex;flex-direction:column;gap:6px;padding:16px;border:1px solid var(--rule);border-radius:14px}.ltw h4{margin:0;font-size:16px;font-weight:600;color:var(--ink)}.ltw p{margin:0;font-size:14px;line-height:1.45;color:var(--mute)}.ltw .btn{align-self:flex-start;margin-top:auto}
.ltr,.ltd{display:grid;place-items:center;height:120px;margin-bottom:6px;border-radius:10px}.ltr{background:radial-gradient(circle at 50% 50%,color-mix(in srgb,var(--c) 75%,transparent) 0,transparent 62%),#1b2a30}.ltr i{width:46px;height:46px;border-radius:50%;background:var(--c);box-shadow:0 0 34px 8px var(--c)}.ltr[data-c=none]{background:#1b2a30}.ltr[data-c=none] i{box-shadow:none;opacity:.4}
.ltd{background:var(--surface-alt)}.ltd>div{display:flex;align-items:center;gap:12px;max-width:92%;padding:12px 16px;border:1px solid var(--rule);border-radius:12px;background:var(--surface)}.ltd b,.ltd small{display:block}.ltd b{font-size:14px;font-weight:600}.ltd small{font-size:13px;color:var(--mute)}
.ltw .lte{font:13px ui-monospace,Menlo,monospace;color:var(--ink);overflow-wrap:anywhere;user-select:all}
@media(max-width:559px){.ltc .t{flex-direction:column;gap:2px}.ltc .t b{text-align:left}}
@media(min-width:900px){.nowx .nwb:has(>:nth-child(3)){grid-template-columns:repeat(3,minmax(0,1fr))}}
`;
