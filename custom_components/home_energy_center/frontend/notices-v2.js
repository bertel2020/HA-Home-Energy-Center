// The notices in the V2 design: what needs a look first, then what happened, today and yesterday. Every
// notice is one row with the symbol of what it is about, a short headline and the details below it. On a
// phone they come up from below like every other window, on a wide screen they hang on the bell.
const q = new URL(import.meta.url).search;
const mod = (f) => import(new URL(`./${f}${q}`, import.meta.url));
const [{ esc, uiIcon }, { t, clock, checkText, tipText }, { icon: tileIcon, guessIcon, guessPv }, { hold }] =
  await Promise.all([mod("ui.js"), mod("i18n.js"), mod("tile-map.js"), mod("balance-v2.js")]);

const CHECK = { error: ["danger", "warn"], warn: ["warnc", "warn"], info: ["mute", "info"], ok: ["ok", "check"] };
const what = (e) => (e.id.startsWith("base_") ? tileIcon("plug") : e.id === "price_negative" ? uiIcon("euro", 20) : tileIcon(/^ba/.test(e.id) ? "bat" : "car"));

// Headline and details of an event. A further wallbox says which one it is, a storage has its own name.
function words(P, e) {
  const p = e.p || {}, car = /^(ev_|sched_)/.test(e.id), box = p.wb && e.id !== "ev_fault" ? p.wb : "";
  const base = p.name || (car ? t("n.car") : e.id.startsWith("bat") ? t("n.bat") : t("nt.bal"));
  const x = { ...p, name: box ? `${base} · ${box}` : base };
  return [t(`nt.${e.id}`, x), t(`nd.${e.id}`, { ...x, at: p.by ? clock(new Date(p.by), P._haTz()) : "" })];
}

function row(k, [title, text], { ic, c, at = "", iso = "", fresh = false }) {
  const tag = k ? "button" : "div";
  return `<li><${tag} class="nrow${fresh ? " new" : ""}"${k ? ` type="button" data-act="nopen" data-k="${esc(k)}"` : ""}><span class="ni" style="--c:var(--${c})">${ic}</span><span class="nt"><b>${esc(title)}</b>${text ? `<small>${esc(hold(text))}</small>` : ""}</span>`
    + `<span class="nw">${at ? `<time datetime="${esc(iso)}">${esc(at)}</time>` : ""}${fresh ? `<i aria-hidden="true"></i><span class="sr">${esc(t("ntc.new"))}</span>` : ""}</span></${tag}></li>`;
}
const part = (title, list) => (list.length ? `<h4>${esc(title)}</h4><ul>${list.join("")}</ul>` : "");

/** checks: findings of the data check; an: unusual today; fresh: what was not seen yet; tipIcon, color: the panel's. */
export function noticesV2(P, { checks, events, an, fresh, tipIcon, color }) {
  const check = (c) => { const { title, text } = checkText(c), [col, ic] = CHECK[c.level] || CHECK.info; return row(P._noticeKey("check", c), [title, text], { ic: uiIcon(ic, 20), c: col }); };
  const bad = checks.filter((c) => c.level === "error" || c.level === "warn"), quiet = checks.filter((c) => !bad.includes(c));
  const odd = an.map((x) => { const { title, text } = tipText(x); return row(P._noticeKey("tip", x), [title, text], { ic: x.id === "prepay" ? uiIcon("card", 20) : tileIcon(x.id === "long_run" ? guessIcon(x.p?.icon, x.p?.name) : x.id === "device_more" ? x.p.sym || guessIcon(x.p.icon, x.p.name, x.p.id) : x.id === "plant_less" ? (x.p.kind === "store" ? "bat" : x.p.sym || guessPv(x.p.name, x.p.id)) : x.id === "car_odd" && x.p.kind === "batt" ? "bat" : tipIcon[x.id] || "dots"), c: "warnc", fresh: fresh.an.includes(x) }); });
  const now = new Date(), sorted = [...events].sort((a, b) => (a.at < b.at ? 1 : -1));
  const of = (today) => sorted.filter((e) => P._sameDay(new Date(e.at), now) === today).map((e) => row(P._noticeKey("event", e), words(P, e), { ic: what(e), c: color(e), at: clock(new Date(e.at), P._haTz()), iso: e.at, fresh: fresh.evs.includes(e) }));
  return `<div class="nhd"><h3>${esc(t("notices"))}</h3><button type="button" class="ib" data-act="nclose" aria-label="${esc(t("close"))}">${uiIcon("close")}</button></div>`
    + part(t("chk.title"), bad.map(check)) + part(t("nt.odd"), odd) + part(t("nt.today"), of(true)) + part(t("nt.yday"), of(false))
    + (events.length ? "" : `<p class="rest">${esc(t("ntc.noEvents"))}</p>`)
    + (quiet.length ? `<details class="nset"><summary>${esc(t("ntc.setup", { n: quiet.length }))}${uiIcon("chev", 18)}</summary><ul>${quiet.map(check).join("")}</ul><p class="rest">${esc(t("chk.about"))}</p></details>` : "");
}

export const NOTICESV2_STYLE = `
.npanel{padding:0 16px 10px;border-radius:18px;overscroll-behavior:contain}
.nhd{position:sticky;top:0;z-index:2;display:flex;align-items:center;justify-content:space-between;margin-right:-8px;padding:8px 0 4px;background:var(--surface)}.nhd h3{margin:0;font-size:18px;font-weight:600}.nhd .ib{display:grid;place-items:center;width:44px;height:44px}
.npanel h4{margin:14px 0 2px;font-size:14px;font-weight:600;color:var(--mute)}.nhd+h4{margin-top:4px}.npanel ul{list-style:none;margin:0;padding:0}.npanel li+li{border-top:1px solid var(--rule)}
.nrow{display:grid;grid-template-columns:36px minmax(0,1fr) auto;gap:12px;align-items:center;box-sizing:border-box;width:100%;min-height:60px;margin:0;padding:8px 0;border:0;background:none;color:inherit;font:inherit;font-size:15px;line-height:1.35;text-align:left}button.nrow{cursor:pointer}button.nrow:hover b{color:var(--accent)}
.nrow .ni{display:grid;place-items:center;width:36px;height:36px;border-radius:11px;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 72%,var(--ink))}.nrow .ni svg{width:20px;height:20px}
.nrow .nt{min-width:0;overflow-wrap:anywhere}.nrow b{font-weight:500}.nrow.new b{font-weight:600}.nrow small{display:block;font-size:13px;line-height:1.4;color:var(--mute)}
.nrow .nw{display:flex;align-items:center;gap:6px;align-self:start;min-height:20px;padding-top:1px;font-size:13px;color:var(--mute);font-variant-numeric:tabular-nums}.nrow .nw i{width:8px;height:8px;border-radius:50%;background:var(--accent)}
.nset{margin-top:10px;border-top:1px solid var(--rule)}.nset summary{display:flex;align-items:center;justify-content:space-between;min-height:50px;font-size:15px;cursor:pointer;list-style:none}.nset summary::-webkit-details-marker{display:none}.nset summary svg{color:var(--faint)}.nset[open] summary svg{transform:rotate(180deg)}.npanel .nset .rest{padding:8px 0}
.nrow:focus-visible,.nset summary:focus-visible{outline:2px solid var(--accent);outline-offset:1px;border-radius:8px}
@media (min-width:1001px){.npanel{max-height:min(80vh,720px)}}
@media (max-width:1000px){header:has(.npanel:not([hidden])){z-index:9}.ntc:has(.npanel:not([hidden]))::before{content:"";position:fixed;inset:0;z-index:19;background:#03141770;backdrop-filter:blur(2px)}
.npanel,:host([compact]) .npanel{position:fixed;inset:auto 0 0;width:auto;max-width:none;max-height:86vh;padding-bottom:calc(10px + var(--hec-bottom,var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px))));border-radius:24px 24px 0 0;animation:rise .28s cubic-bezier(.2,.8,.2,1)}
.nhd{padding-top:14px}.nhd::before{content:"";position:absolute;top:8px;left:calc(50% - 22px);width:36px;height:4px;border-radius:2px;background:var(--rule-strong)}}
@media (prefers-reduced-motion:reduce){.npanel{animation:none!important}}
`;
