// The tariff comparison tab of the balance: fixed against dynamic, what the difference is made of,
// each part a tile that opens its working out, a calculator for the surcharge of an offer, and
// the months. The panel keeps the states without a result (setup, waiting) and the loading.

const q = new URL(import.meta.url).search;
const [{ esc, uiIcon }, { t }] = await Promise.all(["ui.js", "i18n.js"].map((f) => import(new URL(`./${f}${q}`, import.meta.url))));

export const TARIFF_STYLE = `
#tariff .cost{display:grid;grid-template-columns:minmax(0,190px) minmax(40px,1fr) auto;gap:12px;align-items:center;margin:16px 0}
#tariff .cost .row{display:contents}#tariff .cost small{display:block;font-size:12px;color:var(--faint)}
#tariff .cost .tarlk{all:unset;cursor:pointer;color:var(--faint);text-decoration:underline dotted;text-underline-offset:3px;border-radius:4px}#tariff .cost .tarlk::after{content:"\\00a0\\203A";}
#tariff .cost .tarlk:hover{color:var(--accent)}#tariff .cost .tarlk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#tariff .cost .val{text-align:right;min-width:76px}#tariff .cost .val b{font-variant-numeric:tabular-nums}
.tarbar{display:block;height:12px;border-radius:6px;background:color-mix(in srgb,var(--mute) 12%,transparent);overflow:hidden}.tarbar i{display:block;height:100%;border-radius:6px}
.tarbar .mute{background:var(--mute)}.tarbar .grid{background:var(--grid)}.tarbar .soft{opacity:.55}
.tarbar .hatch{background-image:repeating-linear-gradient(135deg,transparent 0 4px,var(--surface) 4px 7px)}
@media (max-width:520px){#tariff .cost .row{display:grid;grid-template-columns:1fr auto;gap:4px 12px;margin-bottom:12px}#tariff .cost{display:block}#tariff .cost .tarbar{grid-column:1/-1;order:3}}
#tariff .stats{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
#tariff button.stat{appearance:none;font:inherit;color:inherit;text-align:left;cursor:pointer;position:relative;width:100%;transition:border-color .15s,box-shadow .15s}
#tariff button.stat:hover{border-color:color-mix(in srgb,var(--c) 45%,var(--card-line,var(--rule)))}
#tariff button.stat:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#tariff button.stat[aria-expanded=true]{border-color:var(--c);box-shadow:0 0 0 1px var(--c);background:color-mix(in srgb,var(--c) 6%,var(--surface))}
#tariff button.stat small{padding-right:18px}
#tariff button.stat .go{position:absolute;right:10px;top:12px;color:var(--faint)}
#tariff button.stat[aria-expanded=true] .go{color:var(--c)}
.tarper{margin:2px 0 14px;font-size:13.5px;color:var(--mute)}.tarper b{color:var(--ink);font-weight:600}
.tarhint{margin:10px 0 0;font-size:12.5px;color:var(--faint)}
#tardet{grid-column:1/-1}
.tardet{--line:color-mix(in srgb,var(--c,var(--mute)) 60%,var(--rule-strong));position:relative;margin-top:6px;padding:16px 18px;border-radius:14px;border:1px solid var(--line);background:color-mix(in srgb,var(--c,var(--mute)) 6%,var(--surface))}
.tardet::before{content:"";position:absolute;top:-9px;left:var(--ax,40px);width:16px;height:16px;background:color-mix(in srgb,var(--c,var(--mute)) 6%,var(--surface));border-left:1px solid var(--line);border-top:1px solid var(--line);border-top-left-radius:3px;transform:rotate(45deg)}
.tardet h4{margin:0 34px 8px 0;font-size:15px;font-weight:650}
.tardet p{margin:0 0 10px;font-size:13.5px;color:var(--mute);max-width:760px}.tardet p b{color:var(--ink);font-weight:600}
.tardet .dx{position:absolute;right:8px;top:8px}
.tarcols{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:18px 26px;align-items:start}
@media (max-width:760px){.tarcols{grid-template-columns:1fr}}
.tarfacts{display:grid;margin:0;padding:0;list-style:none;font-size:13.5px}
.tarfacts li{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid var(--rule)}.tarfacts li:last-child{border:0}
.tarfacts span{color:var(--mute)}.tarfacts b{font-variant-numeric:tabular-nums;white-space:nowrap}
.tarup{color:color-mix(in srgb,var(--warnc) 80%,var(--ink))}.tardn{color:var(--ok)}
.tarhrs{width:100%;height:auto;display:block;overflow:visible}.tarhrs text{font-size:11px;fill:var(--faint)}
.tarhrs .own{fill:color-mix(in srgb,var(--grid) 75%,var(--surface))}.tarhrs .ln{fill:none;stroke:var(--warnc);stroke-width:2.2;stroke-linejoin:round}.tarhrs .gl{stroke:var(--rule);stroke-width:1}
.tarleg{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:12px;color:var(--mute)}.tarleg span{display:inline-flex;align-items:center;gap:6px}.tarleg i{width:12px;height:10px;border-radius:2px}
:host{--tarvat:color-mix(in srgb,var(--grid) 55%,var(--surface))}:host([dark]){--tarvat:color-mix(in srgb,var(--grid) 60%,#fff)}
.tarstk{display:grid;grid-template-columns:minmax(80px,max-content) 1fr;gap:10px 12px;align-items:center;margin:8px 0 2px}
.tarstk b{font-size:13px}.tarstk .row{display:flex;height:30px;border-radius:8px;overflow:hidden;background:color-mix(in srgb,var(--mute) 12%,transparent)}
.tarstk .row i{display:grid;place-items:center;font-style:normal;font-size:12px;font-weight:600;color:#fff;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden}
.tarstk .row .m{color:var(--ink)}:host([dark]) .tarstk .row .m{color:#12201a}
.tarsl{display:grid;gap:6px}.tarsl label{display:flex;justify-content:space-between;gap:10px;font-size:13px;color:var(--mute)}.tarsl label b{color:var(--ink);font-variant-numeric:tabular-nums;white-space:nowrap}
.tarsl input[type=range]{width:100%;accent-color:var(--accent);height:28px;margin:0}
.tarticks{position:relative;height:16px;font-size:11.5px;color:var(--faint)}.tarticks span{position:absolute;transform:translateX(-50%);white-space:nowrap}
.tarres{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-top:12px}.tarres b{font-size:30px;font-weight:650;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.tarres span{font-size:13.5px;color:var(--mute)}
.tarh{font-size:13px;font-weight:600;color:var(--faint);margin:20px 0 10px}
.tarmb{position:relative;display:grid;grid-template-columns:repeat(var(--n,12),minmax(0,1fr));gap:5px;height:170px}
.tarmb::after{content:"";position:absolute;left:0;right:0;top:var(--zero);height:1px;background:var(--rule-strong);pointer-events:none}
.tarmb button{appearance:none;border:0;background:transparent;padding:0;position:relative;cursor:pointer;border-radius:6px;font:inherit;color:inherit}
.tarmb button:hover{background:color-mix(in srgb,var(--ink) 5%,transparent)}
.tarmb button[aria-pressed=true]{background:color-mix(in srgb,var(--accent) 10%,transparent);box-shadow:inset 0 0 0 1.5px color-mix(in srgb,var(--accent) 55%,transparent)}
.tarmb button:focus-visible{outline:2px solid var(--accent)}
.tarmb i{position:absolute;left:18%;right:18%;display:block;min-height:1px}
.tarmb i.up{bottom:calc(100% - var(--zero));border-radius:4px 4px 0 0}.tarmb i.dn{top:var(--zero);border-radius:0 0 4px 4px}
.tarmb i.bad{background:var(--warnc)}.tarmb i.good{background:var(--ok)}
.tarmb i .hatch{display:block;left:0;right:0;width:100%;position:absolute;top:0;border-radius:4px 4px 0 0;background-image:repeating-linear-gradient(135deg,transparent 0 4px,var(--surface) 4px 7px)}
.tarmb .pk{position:absolute;left:0;right:0;text-align:center;font-size:11.5px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap;color:var(--ink)}
.tarmx{display:grid;grid-template-columns:repeat(var(--n,12),minmax(0,1fr));gap:5px;margin-top:6px;font-size:12px;color:var(--faint);text-align:center}
.tarnote{display:flex;flex-wrap:wrap;align-items:center;gap:6px 16px;margin-top:12px;padding:10px 14px;border-radius:12px;background:var(--surface-alt);font-size:13.5px;min-height:46px}.tarnote .sp{flex:1}.tarnote b{font-variant-numeric:tabular-nums}
.tarhow{margin-top:10px;font-size:13px;color:var(--faint)}.tarhow summary{cursor:pointer;font-weight:600}
@media (max-width:600px){#tariff .stats{grid-template-columns:repeat(2,minmax(0,1fr))}.tarmb{height:120px}.tarmb .pk{display:none}.tarmx{font-size:10.5px}.tardet{padding:14px}}
@media (max-width:600px){.tarticks.two{height:34px}.tarticks .lo{top:17px}}
`;

// The difference at another surcharge: the dynamic work is linear in it.
export const diffAt = (x, ct) => x.difference_eur + (ct - x.surcharge_ct) * x.import_kwh / 100;
export const calcRange = (x) => Math.max(30, Math.ceil(Math.max(x.surcharge_ct, x.threshold_ct) * 1.5 / 5) * 5);

// What the calculator says for a surcharge: the figure, its class and its words.
/** The answer in one sentence. */
export function tariffTitle(x, money) {
  const d = x.difference_eur, v = { x: money(Math.abs(d)) };
  return Math.abs(d) < 0.005 ? t("tar.even") : x.mode === "dynamic" ? t(d >= 0 ? "tar.dynWon" : "tar.fixWouldWin", v) : t(d >= 0 ? "tar.fixWon" : "tar.dynWouldWin", v);
}

export function calcWords(x, ct, money) {
  const v = diffAt(x, ct), r = Math.round(v * 100) / 100;
  return { text: `${r > 0 ? "+" : r < 0 ? "−" : ""}${money(Math.abs(r))}`, cls: r > 0 ? "tarup" : r < 0 ? "tardn" : "", words: t(r > 0 ? "tar.calcFix" : r < 0 ? "tar.calcDyn" : "tar.calcEven"), ct };
}

export function tariffResult(x, { lang, money, kwh, admin, open, month, sur, cols = 2, hv = null }) {
  const eur = money, signed = (v) => `${v > 0 ? "+" : "−"}${money(Math.abs(v))}`;
  const num = (v, d = 1) => v.toLocaleString(lang, { minimumFractionDigits: d, maximumFractionDigits: d });
  const ct = (v) => `${num(v)} ct`;
  const ym = (k, o = { month: "short", year: "numeric" }) => new Date(`${k}-15T12:00:00`).toLocaleDateString(lang, o);
  const dynOwn = x.mode === "dynamic", d = x.difference_eur;
  const title = tariffTitle(x, eur);
  const about = [t("tar.kwh", { x: Math.round(x.import_kwh).toLocaleString(lang) }),
    dynOwn ? t("tar.offer", { c: ct(x.offer_ct) }) : t(x.surcharge_guessed ? "tar.spotGuess" : "tar.spot", { c: ct(x.surcharge_ct) })].join(" · ");
  const badge = x.preliminary ? t(x.winter_missing ? "tar.noWinter" : "tar.prelim") : "";
  const head = `<div class="chead"><div class="cttl"><h3>${esc(title)}</h3><p class="rest">${esc(about)}</p></div>${badge ? `<span class="badge" style="--c:var(--warnc)">${esc(badge)}</span>` : ""}</div>`;
  // The period on its own line: the dates, and how much of the year they are.
  const day = (k) => new Date(`${k}T12:00:00`).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" });
  const period = `<p class="tarper"><b>${esc(t("tar.period"))}</b> ${esc(t("tar.periodDates", { a: day(x.first_day), b: day(x.last_day) }))}${x.days < x.window_days - 5 ? ` · ${esc(t("tar.periodDays", { n: x.days, of: x.window_days }))}` : ""}</p>`;
  const failed = period + (x.fetch_failed ? `<p class="warn">${esc(t("tar.fetchFailed"))}</p>` : "") + (x.base_missing ? `<p class="warn">${esc(t(x.base_missing === "own" ? "tar.baseOwn" : "tar.baseOffer"))}</p>` : "");

  const rows = dynOwn
    ? [["tar.paid", "grid", x.paid_eur, null, t("tar.avg", { c: ct(x.paid_ct) })],
      ...(x.shift_gain_eur >= 0.5 ? [["tar.unshifted", "grid soft", x.unshifted_eur, x.unshifted_eur - x.paid_eur, ""]] : []),
      ["tar.offerRow", "mute", x.offer_eur, x.offer_eur - x.paid_eur, ct(x.offer_ct)]]
    : [["tar.fixed", "mute", x.fixed_eur, null, ct(x.fix_ct)],
      ["tar.dynamic", "grid", x.dynamic_eur, x.dynamic_eur - x.fixed_eur, t("tar.avg", { c: ct(x.dynamic_ct) })],
      ...(x.car_kwh >= 1 ? [["tar.shifted", "grid hatch", x.shifted_eur, x.shifted_eur - x.fixed_eur, t("tar.carKwh", { x: kwh(x.car_kwh, 0) }), "auto"]] : [])];
  const top = Math.max(...rows.map((r) => r[2]), 0.01);
  const bars = `<div class="cost">${rows.map(([k, c, v, diff, sub, go]) => `<div class="row"><span><b>${esc(t(k))}</b>${go ? `<small><button type="button" class="tarlk" data-act="goto" data-tab="${go}">${esc(sub)}</button></small>` : `<small>${esc(sub)}</small>`}</span><span class="tarbar"><i class="${c}" style="width:${Math.max(0, v / top * 100).toFixed(1)}%"></i></span><span class="val"><b>${esc(eur(v))}</b>${diff != null ? `<small>${esc(signed(diff))}</small>` : ""}</span></div>`).join("")}</div>`;

  // A tile that opens its working out; the plain ones just state a figure.
  const tile = (id, ic, c, label, value, sub, cls = "") => {
    const m = String(value).match(/^([≥≈~Ø−+-]?\s?[\d.,]+)\s(\S+)$/), v = m ? `${esc(m[1])}<span class="u">${esc(m[2])}</span>` : esc(value);
    const body = `<small><span class="si">${uiIcon(ic, 15)}</span>${esc(label)}</small><b>${v}</b>${sub ? `<em>${esc(sub)}</em>` : ""}`;
    return id ? `<button type="button" class="stat ${cls}" data-act="tar-tile" data-k="${id}" aria-expanded="${open === id}"${open === id ? ' aria-controls="tardet"' : ""} style="--c:var(--${c})">${body}${uiIcon("chev", 16).replace("<svg", '<svg class="go"').replace(/<path[^>]*>/, open === id ? '<path d="m18 15-6-6-6 6"/>' : "$&")}</button>`
      : `<div class="stat ${cls}" style="--c:var(--${c})">${body}</div>`;
  };
  const cheap = x.months.filter((m) => m.delta_eur > 0).length;   // dynOwn: months that dynamic won
  const won = dynOwn ? cheap : x.months.filter((m) => m.delta_eur < 0).length;
  const tiles = dynOwn
    ? [tile(null, "car", "ev", t("tar.gain"), eur(x.shift_gain_eur), t("tar.gainSub")), tile(null, "euro", "accent", t("tar.fixBelow"), ct(x.threshold_ct), t("tar.perKwh"))]
    : [tile("time", "plan", "warnc", t("tar.timing"), signed(x.timing_eur), t("tar.timingSub", { a: ct(x.spot_ct), b: ct(x.spot_mean_ct) }))
      , tile("level", "euro", "grid", t("tar.level"), signed(x.level_eur), t("tar.levelSub"))
      , (x.base_dyn != null || x.base_fix != null ? tile(null, "balance", "mute", t("tar.base"), signed(x.base_eur), "") : "")
      , tile("below", "bolt", "accent", t("tar.below"), ct(x.threshold_ct), x.car_kwh >= 1 ? t("tar.belowCar", { c: ct(x.threshold_shifted_ct) }) : t("tar.belowSub"), "key")
      , tile("months", "spark", "ok", t("tar.tileMonths"), t("tar.nOf", { n: won, of: x.months.length }), t("tar.tileMonthsSub"))];
  const hint = dynOwn ? "" : `<p class="tarhint">${esc(t("tar.hint"))}</p>`;

  const detail = dynOwn ? "" : details(x, { lang, money, kwh, num, ct, signed, ym, admin, open, sur, won, hv });
  // The working out opens right under the row of its tile: the tiles are counted by row (cols), the
  // open tile's row ends where the detail goes. Static tiles take a place too, empty ones none.
  const shown = tiles.filter(Boolean), at = shown.findIndex((h) => h.includes(`data-k="${open}"`)), rowEnd = at < 0 ? -1 : Math.min(shown.length - 1, (Math.floor(at / cols) + 1) * cols - 1);
  const grid = shown.map((h, i) => (i === rowEnd ? `${h}<div id="tardet" role="region" aria-label="${esc((detail.match(/<h4>(.*?)<\/h4>/) || [])[1]?.replace(/<[^>]*>/g, "") || "")}">${detail}</div>` : h)).join("");
  return head + failed + bars + `<div class="stats">${grid}</div>${hint}` + monthsChart(x, { dynOwn, signed, ym, num, month, kwh, lang }) + worstWeek(x, { lang, eur })
    + `<details class="tarhow"><summary>${esc(t("tar.how"))}</summary><p>${esc(t(dynOwn ? "tar.howOwn" : "tar.howText"))}</p>${x.price_flat && !dynOwn ? `<p>${esc(t("tar.flat", { c: ct(x.fix_ct) }))}</p>` : ""}<p>${esc(t("tar.cover", { n: x.hours.toLocaleString(lang), of: x.total_hours.toLocaleString(lang) }))}</p></details>`
    + (x.source === "online" ? `<p class="tarhint">${esc(t("tar.source"))}</p>` : "");
}

function worstWeek(x, { lang, eur }) {
  return x.worst_week ? `<p class="rest" style="margin-top:12px">${esc(t("tar.worst", { d: new Date(`${x.worst_week.from}T12:00:00`).toLocaleDateString(lang, { day: "numeric", month: "long" }), x: eur(x.worst_week.delta_eur) }))}</p>` : "";
}

function monthsChart(x, { dynOwn, signed, ym, num, month, kwh, lang }) {
  const ms = x.months, good = (v) => (dynOwn ? v >= 0 : v <= 0);
  const hi = Math.max(0, ...ms.map((m) => m.delta_eur)), lo = Math.min(0, ...ms.map((m) => m.delta_eur)), span = Math.max(0.01, hi - lo);
  const zero = hi / span * 72 + 14, h = (v) => Math.abs(v) / span * 72;
  const topN = new Set(ms.map((m, i) => [Math.abs(m.delta_eur), i]).sort((a, b) => b[0] - a[0]).slice(0, 3).map((a) => a[1]));
  const cols = ms.map((m, i) => {
    const up = m.delta_eur > 0, car = !dynOwn && up ? Math.min(m.car_eur || 0, m.delta_eur) / m.delta_eur * 100 : 0;
    return `<button type="button" data-act="tar-month" data-k="${esc(m.k)}" aria-pressed="${month === m.k}" aria-label="${esc(`${ym(m.k, { month: "long", year: "numeric" })}: ${signed(m.delta_eur)}`)}">`
      + `<i class="${up ? "up" : "dn"} ${good(m.delta_eur) ? "good" : "bad"}" style="height:${h(m.delta_eur).toFixed(1)}%">${car ? `<i class="hatch" style="height:${car.toFixed(1)}%"></i>` : ""}</i>`
      + (topN.has(i) && Math.abs(m.delta_eur) >= 1 ? `<span class="pk" style="${up ? `top:calc(var(--zero) - ${h(m.delta_eur).toFixed(1)}% - 20px)` : `top:calc(var(--zero) + ${h(m.delta_eur).toFixed(1)}% + 2px)`}">${esc(`${m.delta_eur > 0 ? "+" : "−"}${Math.round(Math.abs(m.delta_eur)).toLocaleString(lang)}`)}</span>` : "") + `</button>`;
  }).join("");
  const sel = ms.find((m) => m.k === month);
  const note = sel
    ? `<b>${esc(ym(sel.k, { month: "long", year: "numeric" }))}</b>${sel.kwh != null ? `<span>${esc(kwh(sel.kwh, 0))}</span>` : ""}${sel.fix_ct != null ? `<span>${esc(t("tar.fixedAt", { c: `${num(sel.fix_ct)} ct` }))}</span><span>${esc(t("tar.dynAt", { c: `${num(sel.dynamic_ct)} ct` }))}</span>` : ""}<span class="sp"></span><b class="${good(sel.delta_eur) ? "tardn" : "tarup"}">${esc(signed(sel.delta_eur))}</b>`
    : `<span>${esc(t("tar.monthHint"))}</span>`;
  return `<h4 class="tarh">${esc(t(dynOwn ? "tar.monthsOwn" : "tar.months"))}</h4><div class="tarmb" style="--n:${ms.length};--zero:${zero.toFixed(1)}%">${cols}</div>`
    + `<div class="tarmx" style="--n:${ms.length}">${ms.map((m) => `<span>${esc(ym(m.k, { month: ms.length > 8 && window.innerWidth < 600 ? "narrow" : "short" }))}</span>`).join("")}</div><div class="tarnote" id="tarnote" aria-live="polite">${note}</div>`;
}

function details(x, c) {
  if (!c.open) return "";
  const close = `<button type="button" class="info dx" data-act="tar-tile" data-k="${c.open}" aria-label="${esc(t("tar.close"))}">${uiIcon("close", 18)}</button>`;
  const facts = (rows) => `<ul class="tarfacts">${rows.map(([l, v, cls]) => `<li><span>${esc(l)}</span><b${cls ? ` class="${cls}"` : ""}>${esc(v)}</b></li>`).join("")}</ul>`;
  const eur = c.money;
  let h = "";
  if (c.open === "time") {
    const own = x.timing_eur <= 0, prof = x.profile;
    const busiest = prof?.reduce((b, p, i) => (p.kwh > prof[b].kwh ? i : b), 0);
    h = `<h4>${esc(t(own ? "tar.dTimeGood" : "tar.dTimeBad"))}</h4><div class="tarcols"><div>${prof ? hoursSvg(prof, c) : ""}`
      + `<div class="tarleg"><span><i style="background:color-mix(in srgb,var(--grid) 75%,var(--surface))"></i>${esc(t("tar.legOwn"))}</span><span><i style="background:var(--warnc)"></i>${esc(t("tar.legSpot"))}</span></div></div>`
      + `<div>${prof && prof[busiest].spot_ct != null ? `<p>${t("tar.dTimeText", { h: `<b>${esc(t("hour", { h: busiest }))}</b>`, c: `<b>${esc(c.ct(prof[busiest].spot_ct))}</b>` })}</p>` : ""}`
      + facts([[t("tar.dYours"), c.ct(x.spot_ct)], [t("tar.dMean"), c.ct(x.spot_mean_ct)], [t("tar.dDiff"), c.signed(x.timing_eur), x.timing_eur <= 0 ? "tardn" : "tarup"]]) + `</div></div>`;
  } else if (c.open === "level") {
    const vat = x.vat_pct != null ? x.spot_ct * x.vat_pct / 100 : x.dynamic_ct - x.spot_ct - x.surcharge_ct, sur = x.surcharge_ct, top = Math.max(x.fix_ct, x.spot_ct + vat + sur) * 1.02;
    const w = (v) => `${Math.max(0, v / top * 100).toFixed(2)}%`;
    const atMean = x.import_kwh * ((x.spot_mean_ct * (1 + (x.vat_pct ?? 19) / 100) + sur) / 100);
    h = `<h4>${esc(t("tar.dLevel"))}</h4><div class="tarcols"><div><div class="tarstk"><b>${esc(t("tar.fixed"))}</b><div class="row"><i style="width:${w(x.fix_ct)};background:color-mix(in srgb,var(--mute) 70%,var(--surface))">${esc(c.ct(x.fix_ct))}</i></div>`
      + `<b>${esc(t("tar.stkDyn"))}</b><div class="row"><i style="width:${w(x.spot_ct)};background:var(--grid)">${esc(c.num(x.spot_ct))}</i><i class="m" style="width:${w(vat)};background:var(--tarvat)">${vat / top >= 0.08 ? esc(c.num(vat)) : ""}</i><i style="width:${w(sur)};background:color-mix(in srgb,var(--warnc) 75%,var(--surface))">${esc(c.num(sur))}</i></div></div>`
      + `<div class="tarleg"><span><i style="background:var(--grid)"></i>${esc(t("tar.legExchange"))}</span><span><i style="background:var(--tarvat)"></i>${esc(t("tar.legVat"))}</span><span><i style="background:color-mix(in srgb,var(--warnc) 75%,var(--surface))"></i>${esc(t(x.surcharge_guessed ? "tar.legSurGuess" : "tar.legSur"))}</span></div></div>`
      + `<div><p>${esc(t("tar.dLevelText", { a: c.ct(x.dynamic_ct), b: c.ct(x.fix_ct) }))}</p>`
      + facts([[t("tar.dAtMean"), eur(atMean)], [t("tar.fixed"), eur(x.import_kwh * x.fix_ct / 100)], [t("tar.level"), c.signed(x.level_eur), x.level_eur > 0 ? "tarup" : "tardn"]])
      + (c.admin ? `<button type="button" class="btn" data-act="goto" data-tab="einstellungen" style="margin-top:8px;max-width:100%;white-space:normal;height:auto;min-height:40px">${esc(t("tar.editSur"))}</button>` : "") + `</div></div>`;
  } else if (c.open === "below") {
    const max = calcRange(x), s = Math.min(max, c.sur ?? x.surcharge_ct), be = x.threshold_ct, w = calcWords(x, s, eur), pos = (v) => `${Math.min(100, Math.max(0, v / max * 100)).toFixed(1)}%`, near = be >= 0 && be <= max && Math.abs(be - x.surcharge_ct) / max < 0.3;
    h = `<h4>${esc(t("tar.dBelow"))}</h4><div class="tarcols"><div><div class="tarsl"><label for="tarsur">${esc(t("tar.dSlider"))}<b id="tarsurv">${esc(c.ct(s))}</b></label>`
      + `<input id="tarsur" type="range" min="0" max="${max}" step="0.1" value="${s}" data-act="tar-sur" aria-valuetext="${esc(`${c.ct(s)}: ${w.text}, ${w.words}`)}">`
      + `<div class="tarticks${near ? " two" : ""}"><span style="left:0">0</span>${be >= 0 && be <= max ? `<span${near ? ' class="lo"' : ""} style="left:${pos(be)};color:var(--accent);font-weight:600">${esc(c.num(be))}</span>` : ""}<span style="left:${pos(x.surcharge_ct)}">${esc(t(x.surcharge_guessed ? "tar.dEstimate" : "tar.dYours2", { c: c.num(x.surcharge_ct) }))}</span><span style="left:100%">${max}</span></div></div>`
      + `<div class="tarres"><b id="tarres" class="${w.cls}">${esc(w.text)}</b><span id="tarresw">${esc(w.words)}</span></div></div>`
      + `<div><p>${t("tar.dBelowText", { e: `<b>${esc(eur(x.import_kwh / 100))}</b>`, c: `<b>${esc(c.ct(be))}</b>` })}</p><p>${esc(t("tar.dBelowHint"))}</p></div></div>`;
  } else if (c.open === "months") {
    const ms = x.months, cheap = ms.filter((m) => m.delta_eur < 0).sort((a, b) => a.delta_eur - b.delta_eur), dear = [...ms].sort((a, b) => b.delta_eur - a.delta_eur).slice(0, 3);
    const name = (m) => c.ym(m.k, { month: "long" });
    h = `<h4>${esc(t("tar.dMonths", { n: cheap.length, of: ms.length }))}</h4><div class="tarcols"><div><p>${cheap.length ? t("tar.dMonthsText", { m: cheap.slice(0, 4).map((m) => `<b>${esc(name(m))}</b> (${esc(c.signed(m.delta_eur))})`).join(", ") }) : esc(t("tar.dMonthsNone"))}</p></div>`
      + facts(dear.filter((m) => m.delta_eur > 0).map((m) => [c.ym(m.k, { month: "long", year: "numeric" }), c.signed(m.delta_eur), "tarup"])) + `</div>`;
  }
  const col = { time: "warnc", level: "grid", below: "accent", months: "ok" }[c.open];
  return `<div class="tardet" role="region" style="--c:var(--${col})">${close}${h}</div>`;
}

function hoursSvg(prof, c) {
  const W = 560, H = 190, L = 6, R = 6, T = 14, B = 24, iw = W - L - R, ih = H - T - B, bw = iw / 24;
  const mx = Math.max(...prof.map((p) => p.kwh), 0.001), spots = prof.map((p) => p.spot_ct).filter((v) => v != null);
  if (!spots.length) return "";
  const lo = Math.min(...spots), hi = Math.max(...spots), pad = (hi - lo) * 0.1 || 1, y1 = (v) => T + ih - v / mx * ih * 0.9, y2 = (v) => T + ih - (v - (lo - pad)) / (hi - lo + 2 * pad) * ih;
  const bars = prof.map((p, h) => `<rect class="own" x="${(L + h * bw + 1.5).toFixed(1)}" y="${y1(p.kwh).toFixed(1)}" width="${(bw - 3).toFixed(1)}" height="${(T + ih - y1(p.kwh)).toFixed(1)}" rx="2"/>`).join("");
  let d = "";
  prof.forEach((p, h) => { if (p.spot_ct != null) d += `${d ? "L" : "M"}${(L + h * bw + bw / 2).toFixed(1)},${y2(p.spot_ct).toFixed(1)}`; });
  const xs = [0, 6, 12, 18, 23].map((h) => `<text x="${(L + h * bw + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle">${esc(t("hour", { h }))}</text>`).join("");
  const gl = [lo, (lo + hi) / 2, hi].map((v) => `<line class="gl" x1="${L}" x2="${W - R}" y1="${y2(v).toFixed(1)}" y2="${y2(v).toFixed(1)}"/>`).join("");
  // The read-out of the panel: one column per hour of the day, over the whole drawing.
  const total = prof.reduce((s, p) => s + p.kwh, 0);
  if (c.hv) c.hv.reg("tarhours", {
    n: 24, c: "warnc",
    at: (h) => ({ html: c.hv.tip(t("hour", { h }), [["grid", t("tar.tipBought"), c.kwh(prof[h].kwh, 0)], ...(prof[h].spot_ct != null ? [["warnc", t("tar.tipSpot"), c.ct(prof[h].spot_ct)]] : [])],
      total > 0 ? t("tar.tipShare", { p: Math.round(prof[h].kwh / total * 100) }) : "") }),
  });
  const hit = c.hv ? `<rect data-hv="tarhours" x="${L}" y="0" width="${iw}" height="${H}" fill="transparent"/>` : "";
  return `<svg class="tarhrs" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t("tar.legOwn"))}">${gl}${bars}<path class="ln" d="${d}"/>${xs}${hit}</svg>`;
}
