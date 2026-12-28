// Pieces the sidebar panel and the dashboard card share: number formats in Home Assistant's
// locale, the live headline, "Next up" and the tips. Both mix them in and keep the data in
// this._data (the live payload), this._hist (home_energy_center/history) and this._hass.

const q = new URL(import.meta.url).search;
const { t, clock, getCurrency, getLocale } = await import(new URL(`./i18n.js${q}`, import.meta.url));
const { esc, uiIcon, storesOf } = await import(new URL(`./ui.js${q}`, import.meta.url));

// Appliances with a start window: the colour of each state, and the "ready" dialog's look. The
// dialog takes the panel's tokens where it has them, else Home Assistant's (on a dashboard).
const AP_COLOR = { ready: "mute", planned: "dev", starting: "dev", due: "warnc", failed: "danger", running: "ev", done: "ok" };
export { AP_COLOR };

// Recommendations that report something unusual: they go to the notices, not to the tips.
export const ANOMALY = new Set(["long_run", "base_high", "usage_high", "device_more", "plant_less", "car_odd", "prepay"]);

// The wallbox's charge modes, by their name in the language of the page.
const MODES = ["off", "pv", "minpv", "smart", "now"];
export const modeName = (m) => (MODES.includes(m) ? t(`mode.${m}`) : m);

export const AP_STYLE = `
dialog.apd{width:min(440px,calc(100vw - 24px));max-width:none}
dialog.apd .sub{font-size:14px;margin:0 0 10px}dialog.apd .lab{margin:0 0 8px;font-weight:600;color:var(--ink,var(--primary-text-color));font-size:14px}
dialog.apd .apch{display:flex;flex-wrap:wrap;gap:8px}
dialog.apd .apchip{font:inherit;font-size:14px;min-height:36px;padding:0 14px;border-radius:18px;border:1px solid var(--rule-strong,var(--divider-color));background:var(--surface,var(--card-background-color,#fff));color:var(--ink,var(--primary-text-color));cursor:pointer}
dialog.apd .apchip[aria-checked=true]{background:var(--accent-soft,color-mix(in srgb,var(--primary-color) 14%,transparent));border-color:var(--accent,var(--primary-color));color:var(--accent,var(--primary-color));font-weight:600}
dialog.apd .apchip:focus-visible,dialog.apd input:focus-visible{outline:2px solid var(--accent,var(--primary-color));outline-offset:2px}
dialog.apd .time{margin-top:10px}dialog.apd input{font:inherit;padding:6px 10px;border-radius:8px;border:1px solid var(--rule-strong,var(--divider-color));background:var(--surface,var(--card-background-color,#fff));color:var(--ink,var(--primary-text-color))}
dialog.apd .apres{margin-top:16px;padding:14px;border-radius:12px;background:var(--surface-alt,var(--secondary-background-color,rgba(127,127,127,.12)));min-height:96px}dialog.apd .apres[aria-busy]{opacity:.6}
dialog.apd .apbig{font-size:22px;font-weight:600;margin-bottom:6px}
dialog.apd .kv{display:flex;justify-content:space-between;gap:12px;font-size:14px;padding:2px 0;color:var(--mute,var(--secondary-text-color))}dialog.apd .kv span:last-child{color:var(--ink,var(--primary-text-color));font-weight:600;font-variant-numeric:tabular-nums}
dialog.apd .kv .sun{color:color-mix(in srgb,var(--pv,var(--hec-pv)) 55%,var(--ink,var(--primary-text-color)))}
dialog.apd .apch2{position:relative;margin-top:12px}dialog.apd .apch2.pr{padding-right:52px}
dialog.apd .apbars{display:grid;grid-template-columns:repeat(var(--n),1fr);gap:1px;height:32px;align-items:end}dialog.apd .pr .apbars{height:56px}
dialog.apd .apprice{position:absolute;left:0;top:0;width:calc(100% - 52px);height:56px;overflow:visible}
dialog.apd .apprice path{fill:none;stroke:var(--ink,var(--primary-text-color));stroke-width:1.6;stroke-linejoin:round;opacity:.72}
dialog.apd .apct{position:absolute;right:0;font-size:11.5px;line-height:1;color:var(--faint,var(--secondary-text-color));font-variant-numeric:tabular-nums}dialog.apd .apct.hi{top:0}dialog.apd .apct.lo{top:46px}
dialog.apd .apkey{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--mute,var(--secondary-text-color));margin-top:8px}dialog.apd .apkey span{display:inline-flex;align-items:center;gap:6px}
dialog.apd .apkey i{display:inline-block;width:10px;height:10px;border-radius:2px;background:color-mix(in srgb,var(--pv,var(--hec-pv)) 45%,transparent)}dialog.apd .apkey i.p{background:var(--dev,var(--hec-dev))}dialog.apd .apkey i.l{height:0;width:14px;border-top:2px solid var(--ink,var(--primary-text-color));border-radius:0;background:none;opacity:.72}
dialog.apd .apbars i{display:block;border-radius:2px 2px 0 0;background:color-mix(in srgb,var(--pv,var(--hec-pv)) 45%,transparent)}dialog.apd .apbars i.p{background:var(--dev,var(--hec-dev))}
dialog.apd .ax{display:flex;justify-content:space-between;font-size:12px;color:var(--faint,var(--secondary-text-color));margin-top:4px}
dialog.apd .vs{margin:10px 0 0;font-size:13.5px;color:var(--mute,var(--secondary-text-color))}
dialog.apd .aph{display:flex;align-items:center;gap:4px}dialog.apd .aph h3{min-width:0}dialog.apd .apib{flex:none;display:grid;place-items:center;width:32px;height:32px;margin:-6px 0;padding:0;border:0;border-radius:50%;background:none;color:var(--mute,var(--secondary-text-color));cursor:pointer}dialog.apd .apib[aria-expanded=true]{color:var(--accent,var(--primary-color))}dialog.apd .apib:focus-visible{outline:2px solid var(--accent,var(--primary-color))}
dialog.apd .hint{margin:0 0 8px;font-size:13.5px;color:var(--mute,var(--secondary-text-color))}
dialog.apd .row{flex-wrap:wrap}
dialog.apd .apchip[hidden]{display:none}
dialog.apd .aplong{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin-top:12px;padding-top:12px;border-top:1px solid var(--rule,var(--divider-color))}dialog.apd .aplong .vs{flex:1 1 200px;margin:0}
/* A narrow phone: the three buttons share the row; where even that is too tight, the last one fills its own. */
@media(max-width:480px){dialog.apd .row .btn{flex:1 1 auto;justify-content:center;padding-inline:8px;white-space:nowrap}}
dialog.apd .late{display:block;color:var(--warnc,var(--warning-color));font-size:13px;margin-top:6px}
`;

export const shared = (Base) => class extends Base {
  _days() {
    const h = this._hist.hours, now = h[this._hist.now_index] || h[Math.floor(h.length / 2)];
    return { yesterday: h[0].day, today: now.day };
  }

  _dayKey(day) {
    const d = this._days();
    return day === d.today ? "today" : day === d.yesterday ? "yesterday" : "tomorrow";
  }

  // Locale for numbers and dates, as Home Assistant sends it.
  get _lang() {
    return getLocale();
  }

  _fmt(w, digits) {
    if (w == null) return "–";
    if (Math.abs(w) >= 1000) return `${(w / 1000).toLocaleString(this._lang, { minimumFractionDigits: digits ?? 2, maximumFractionDigits: digits ?? 2 })} kW`;
    return `${Math.round(w).toLocaleString(this._lang)} W`;
  }

  _kwh(v, d = 1) {
    return v == null ? "–" : `${v.toLocaleString(this._lang, { minimumFractionDigits: d, maximumFractionDigits: d })} kWh`;
  }

  _money(eur) {
    if (eur == null) return "–";
    if (Math.abs(eur) < 1) return `${(Math.round(eur * 100) || 0).toLocaleString(this._lang)} ct`;
    return eur.toLocaleString(this._lang, { style: "currency", currency: getCurrency() });
  }

  // The headline sentence plus the flow colour of its one figure; the figure sits between \u0001 and \u0002.
  _headline(s, kind = "live") {
    const pct = (v) => Math.round(v * 100);
    const mark = (x) => `\u0001${x}\u0002`;
    const f = (w) => mark(this._fmt(w));
    const mix = s.mix || { sun: 0, battery: 0, grid: 0 };
    const out = (text, c = "ink") => ({ text, c });
    if (kind === "past") {
      if (s.grid_export > 0) return out(t("hl.past.export", { x: f(s.grid_export) }), "ret");
      if (s.grid_import > 0) return out(t("hl.past.import", { x: f(s.grid_import), sun: mix.sun > 0.005 ? pct(mix.sun) : null }), "grid");
      return out(t("hl.past.self", { x: f(s.house) }), "ok");
    }
    if (kind === "forecast") {
      if (s.grid_export > 0) return out(t("hl.fc.export", { x: f(s.grid_export) }), "ret");
      if (mix.sun > 0.005) return out(t("hl.fc.sun", { p: mark(pct(mix.sun)) }), "pv");
      return out(t("hl.fc.grid", { x: f(s.grid_import) }), "grid");
    }
    if (s.house == null) return out(t("hl.na"));
    if (s.estimated) return out(t("hl.est", { x: f(s.house) }));
    if (s.grid_export > 0) return out(t("hl.export", { x: f(s.grid_export) }), "ret");
    if (s.grid_import > 0) {
      if (mix.battery > mix.sun) return out(t("hl.importBat", { x: f(s.grid_import), p: pct(mix.battery) }), "grid");
      if (mix.sun > 0) return out(t("hl.importSun", { x: f(s.grid_import), p: pct(mix.sun) }), "grid");
      return out(t("hl.import", { x: f(s.grid_import) }), "grid");
    }
    return out(t("hl.self", { x: f(s.house) }), "ok");
  }

  // The share the live headline names ("the sun covers 27 %"), in whole percent, or null.
  _headShare(s) {
    const m = s.mix;
    return m && s.grid_import > 0 && !s.estimated && !(s.grid_export > 0) ? Math.round((m.battery > m.sun ? m.battery : m.sun) * 100) : null;
  }

  // "Als Nächstes": what happens in the next 24 hours, from the timeline and the plans, then the
  // most important recommendation.
  _nextEvents() {
    const h = this._hist, d = this._data;
    if (!h) return [];
    const H = h.hours, ni = h.now_index, end = Math.min(H.length - 1, ni + 24), live = d.snapshot;
    const snap = (i) => (i === ni ? live : H[i].snapshot);
    const ms = (i) => new Date(H[i].t).getTime();
    const lab = (i) => (i === ni ? t("now") : `${this._dayKey(H[i].day) === "today" ? "" : `${t(`dayl.${this._dayKey(H[i].day)}`)} `}${t("hour", { h: H[i].hour })}`);
    const out = [], add = (i, c, text, at = lab(i), key = ms(i)) => out.push({ key, at, c, text });
    // Battery: reserve reached (shown at the end of that hour, as in the planning tab) or full.
    const stores = storesOf(d).sort((a, b) => (b.kind === "bat") - (a.kind === "bat"));
    for (const { b, soc, discharge: gives, kind, many } of stores) {
    const o = b?.outlook, say = (what) => (many ? t(`next.at.${what}`, { n: b.name }) : t(`${kind === "bat" ? "next." : "next.bal."}${what}`));
    if (o?.reserve_at && gives >= 1) {
      const i = H.findIndex((e) => e.day === o.reserve_at.day && e.hour === o.reserve_at.hour);
      if (i >= ni && i <= end) { add(i, "bat", say("reserve"), i + 1 < H.length ? lab(i + 1) : lab(i), ms(i) + 3600e3); if (b === stores[0].b) out[out.length - 1].empty = true; }
    }
    if (b?.soc != null && b.soc < 98) {
      for (let i = ni + 1; i <= end; i++) if (soc(H[i]) >= 98) { add(i, "bat-in", say("full"), i + 1 < H.length ? lab(i + 1) : lab(i), ms(i) + 3600e3); break; }
    }
    }
    // Sun: the next surplus run, sunset and sunrise.
    const pv = (i) => snap(i)?.pv_total ?? 0, spare = (i) => pv(i) - (snap(i)?.house ?? 0);
    for (let i = ni; i <= end; i++) {
      if (spare(i) <= 200) continue;
      // Starts within the 24 hours; its end may lie after them.
      let z = i, top = 0;
      while (z < H.length && spare(z) > 200) { top = Math.max(top, spare(z)); z++; }
      add(i, "pv", t("next.surplus", { b: t("hour", { h: (H[z - 1].hour + 1) % 24 }), x: this._fmt(top) }));
      break;
    }
    let set = false, rise = false;
    for (let i = ni + 1; i <= end; i++) {
      if (!set && pv(i - 1) >= 30 && pv(i) < 30) { add(i, "mute", t("next.sunset")); set = true; }
      else if (!rise && pv(i - 1) < 30 && pv(i) >= 30) { add(i, "pv", t("next.sunrise")); rise = true; }
    }
    // Cheapest hours of a dynamic tariff.
    const ch = h.price_curve?.cheap;
    if (ch && ch.end > ni && ch.start <= end) add(Math.max(ch.start, ni), "ok", t("next.cheap", { b: t("hour", { h: (H[ch.end - 1].hour + 1) % 24 }), x: this._ct(ch.avg) }));
    // Cars: end of each charging plan; with several wallboxes named by theirs.
    for (const ev of d.evs || (d.ev ? [d.ev] : [])) {
      const sc = ev.schedule, lastEnd = sc?.next && sc.state === "ok" ? sc.plan?.last_end : null; // planned towards a departure
      if (!lastEnd) continue;
      const at = new Date(lastEnd), k = at.getTime(), text = !d.evs ? t("next.ev") : t("next.evAt", { n: ev.box_name ? t("next.carAt", { b: ev.box_name }) : ev.name || t("n.car") });
      if (k > Date.now() && k <= ms(end)) add(0, "ev", text, (this._sameDay(at, new Date()) ? "" : `${t("dayl.tomorrow")} `) + clock(at, this._haTz()), k);
    }
    // The automations: the home battery's next charge from the grid, and the heat pump's next blocked hours.
    const auto = (list, c, text) => {
      const r = this._hourRuns(list).find((x) => x.to > Date.now());
      if (!r || r.from > ms(end)) return;
      const h = (k) => Number(clock(new Date(k), this._haTz()).split(":")[0]), from = new Date(r.from);
      const at = r.from <= Date.now() ? t("now") : `${this._sameDay(from, new Date()) ? "" : `${t("dayl.tomorrow")} `}${t("hour", { h: h(r.from) })}`;
      add(0, c, text(t("hour", { h: h(r.to) }), r), at, r.from);
    };
    const hp = d.house?.heat_pump;
    for (const x of stores.filter((y) => y.kind === "bat")) {
      const hb = x.id ? d.house?.batteries?.[x.id] : d.house?.battery, n = x.many ? x.b.name : "";
      if (hb?.on) auto((hb.plan || []).filter((x) => x.wh > 0).map((x) => x.t), "bat-in", (b, r) => t("next.batGrid", { b, n,
      x: this._kwh(hb.plan.filter((x) => { const k = new Date(x.t).getTime(); return k >= r.from && k < r.to; }).reduce((sum, x) => sum + x.wh, 0) / 1000, 1) }));
    }
    if (hp?.on) auto(hp.dear, "mute", (b) => t("next.hpBlock", { b }));
    // Appliances with a start window: planned starts, ones to start by hand, the end of a run.
    const until = ms(end) + 3600e3, whenAt = (k) => {
      const at = new Date(k);
      return (this._sameDay(at, new Date()) ? "" : `${t("dayl.tomorrow")} `) + clock(at, this._haTz());
    };
    for (const x of d.appliances || []) {
      const at = x.state === "running" && x.since ? Date.parse(x.since) + x.program.minutes * 6e4
        : (x.state === "planned" || x.state === "due") && x.start_at ? Math.max(Date.now(), Date.parse(x.start_at)) : null;
      if (at == null || at > until) continue;
      const key = x.state === "running" ? "next.apEnd" : x.start_how === "notify" || x.state === "due" ? "next.apYou" : "next.apStart";
      add(0, "dev", t(key, { n: x.name }), at - Date.now() < 6e4 ? t("now") : whenAt(at), at);
    }
    // What the automations are about to do comes before what merely happens: sunrise and sunset go first
    // when there is no room for all.
    const minor = [t("next.sunset"), t("next.sunrise")];
    out.sort((a, z) => a.key - z.key);
    while (out.length > 4) {
      const i = out.findLastIndex((x) => minor.includes(x.text));
      out.splice(i < 0 ? out.length - 1 : i, 1);
    }
    return out;
  }

  // Hours (ISO or ms) as runs in a row: [{ from, to }] in ms, `to` the end of the last hour.
  _hourRuns(list) {
    const runs = [];
    for (const ms of [...new Set((list || []).map((x) => Math.floor(new Date(x).getTime() / 3600e3) * 3600e3))].sort((a, z) => a - z)) {
      const last = runs[runs.length - 1];
      if (last?.to === ms) last.to = ms + 3600e3; else runs.push({ from: ms, to: ms + 3600e3 });
    }
    return runs;
  }

  // "18–20 Uhr" for each run of hours.
  _hourSpans(list) {
    const h = (ms) => Number(clock(new Date(ms), this._haTz()).split(":")[0]);
    return this._hourRuns(list).map((r) => t("ahead.hours", { a: h(r.from), b: h(r.to) })).join(", ");
  }

  _tips() {
    return (this._data?.tips || []).filter((x) => !ANOMALY.has(x.id));
  }

  // The tips as the plan page lists them: "Battery empty at 20:00" stands in the battery card there already.
  _planTips() {
    const src = this._data?.sources, shown = !!(src?.battery || src?.balcony)?.outlook?.reserve_at;
    return this._tips().filter((x) => !(shown && x.id === "bat_empty"));
  }

  // Whether two moments fall on the same day in the zone the panel shows times in.
  _sameDay(a, b) {
    const day = (x) => x.toLocaleDateString("en-CA", { timeZone: this._haTz() });
    return day(a) === day(b);
  }

  _ct(eur) {
    return `${(eur * 100).toLocaleString(this._lang, { maximumFractionDigits: 1, minimumFractionDigits: 1 })} ct`;
  }

  // Dates of the charging plan are wall-clock times in Home Assistant's time zone, like the
  // weekly plan on the server, also when the browser is somewhere else.
  _haTz() {
    // The profile can ask for the browser's time zone instead of the server's, as in the rest of HA.
    if (this._hass?.locale?.time_zone === "local") return undefined;
    const tz = this._hass?.config?.time_zone;
    try { if (tz) new Intl.DateTimeFormat("en", { timeZone: tz }); return tz || undefined; } catch { return undefined; }
  }

  _dur(min) {
    const h = Math.floor(min / 60), m = Math.round(min % 60);
    return t("dur", { h, m });
  }

  // A moment of the charging plan as "heute 07:00", "morgen 07:00" or "Fr. 07:00" in HA's zone.
  _schedWhen(iso) {
    const lc = this._lang, timeZone = this._haTz();
    const hm = clock(iso, timeZone);
    const d = new Date(iso), dd = Math.round((Date.parse(this._haDate(iso)) - Date.parse(this._haNow().date)) / 864e5);
    const day = dd === 0 ? t("sched.today") : dd === 1 ? t("sched.tomorrow") : d.toLocaleDateString(lc, { weekday: "short", day: dd > 6 ? "numeric" : undefined, month: dd > 6 ? "numeric" : undefined, timeZone });
    return `${day} ${hm}`;
  }

  // Now in that zone, `days` ahead: date "YYYY-MM-DD", weekday wd (0 = Monday), hour, wall "YYYY-MM-DDTHH:MM".
  _haNow(days = 0) {
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: this._haTz(), year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
      .formatToParts(new Date()).map((x) => [x.type, x.value]));
    const u = new Date(Date.UTC(+p.year, +p.month - 1, +p.day + days));
    return { date: u.toISOString().slice(0, 10), wd: (u.getUTCDay() + 6) % 7, h: +p.hour, wall: `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}` };
  }

  // The calendar day of a moment in that zone, "YYYY-MM-DD".
  _haDate(iso) {
    return new Date(iso).toLocaleDateString("en-CA", { timeZone: this._haTz() });
  }

  // The tips under "Next up": "Battery empty at 13:00" is already in the list, so the next one comes first then.
  _nextTips(evs) {
    const raw = this._tips(), dup = evs.some((x) => x.empty);
    return [...raw.filter((x) => !(dup && x.id === "bat_empty")), ...raw.filter((x) => dup && x.id === "bat_empty")];
  }

  _modeName(m) {
    return modeName(m);
  }

  // ---------- appliances with a start window ----------

  _apWS(id, action, extra = {}) {
    return this._hass.callWS({ type: "home_energy_center/appliance", appliance: id, action, ...extra })
      .catch((err) => { this._apFail(err); throw err; });
  }

  _hm(iso) {
    const d = new Date(iso), hm = clock(d, this._haTz());
    if (this._sameDay(d, new Date())) return hm;
    return this._sameDay(d, new Date(Date.now() + 864e5)) ? `${t("dayl.tomorrow")} ${hm}` : `${d.toLocaleDateString(this._lang, { weekday: "short", timeZone: this._haTz() })} ${hm}`;
  }

  // What a plan costs, in the unit of what the appliance favours: kWh from the grid, money or CO₂.
  // What a plan counts, by what it was made with; a green index in % is no amount to name.
  _apCost({ prefer, grams }, v) {
    if (v == null || (prefer === "green" && grams === false)) return "";
    if (prefer === "cheap") return this._money(v);
    if (prefer === "green") return t("ap.co2", { g: Math.round(v) });
    return t("ap.gridKwh", { x: this._kwh(v, v < 1 ? 2 : 1) });
  }

  // An appliance as a row says: its state in a word (pill colour), one sentence, its buttons, how far a run is.
  _apRow(x) {
    const pct = (v) => `${Math.round(v * 100)} %`, p = x.plan || {};
    const sun = p.sun != null ? `<span class="sun">${esc(t("ap.sun", { p: pct(p.sun) }))}</span>` : "";
    let what = "", acts = [];
    switch (x.state) {
      case "planned":
      case "ready": {
        acts = [["ap-start", "ap.startNow"], ["ap-cancel", "ap.cancel"]];
        if (!x.start_at) { what = esc(t("ap.waitFc", { f: this._hm(x.finish) })); break; }
        const parts = [esc(t(x.start_how === "notify" ? "ap.startYou" : "ap.startAt", { at: this._hm(x.start_at) })), esc(t("ap.endAt", { at: this._hm(p.end), f: this._hm(x.finish) }))];
        if (this._apCost(p, p.cost)) parts.push(`<b>${esc(this._apCost(p, p.cost))}</b>`);
        if (sun) parts.push(sun);
        what = parts.join(" · ") + (p.late ? `<span class="late">${esc(t("ap.late"))}</span>` : "");
        break;
      }
      case "starting": what = esc(t("ap.starting")); break;
      case "due": what = esc(t("ap.due", { end: this._hm(p.end || x.finish) })); acts = [["ap-cancel", "ap.cancel"]]; break;
      case "failed": what = esc(t("ap.failed")); acts = [["ap-cancel", "ap.cancel"]]; break;
      case "running": {
        const left = x.since ? Math.round(x.program.minutes - (Date.now() - Date.parse(x.since)) / 6e4) : null;
        what = [t("ap.since", { at: this._hm(x.since) }), left > 0 ? t("ap.left", { d: this._dur(left) }) : t("ap.soon"), x.kwh ? t("ap.sofar", { x: this._kwh(x.kwh, 1) }) : ""].filter(Boolean).map(esc).join(" · ");
        break;
      }
      case "done": what = esc(t("ap.done", { at: this._hm(x.since), x: this._kwh(x.kwh || 0, 1) })); acts = [["ap-cancel", "ap.emptied"]]; break;
      default:
        what = esc(t(x.program.runs ? "ap.progLearnt" : "ap.progHand", { d: this._dur(x.program.minutes), x: this._kwh(x.program.kwh, 1), n: x.program.runs }));
        acts = [["ap-ready", "ap.ready", true]];
    }
    const run = x.state === "running" && x.since ? Math.min(1, Math.max(0, (Date.now() - Date.parse(x.since)) / 6e4 / x.program.minutes)) : null;
    return { c: AP_COLOR[x.state] || "mute", what, acts, run };
  }

  _apAct(act, id) {
    if (act === "ap-ready") this._apDialog(id);
    else this._apWS(id, act.slice(3)).catch(() => {});
  }

  // "Ready": pick by when it must be done, see at once when it would start and what that saves.
  _apDialog(id) {
    const x = (this._data.appliances || []).find((a) => a.id === id);
    if (!x) return;
    const d = document.createElement("dialog"), def = x.default_finish ?? 18;
    d.className = "ask apd";
    d.setAttribute("aria-labelledby", "apdt");
    const hourOpt = (h) => ({ k: `h${h}`, label: t("hour", { h }), finish: `${String(h).padStart(2, "0")}:00` });
    // The hours the tip for big appliances names: the same ones can be chosen here.
    const tip = (this._data.tips || []).find((y) => y.id === "window")?.p;
    const sunny = tip ? `${t(`dayl.${tip.day}`)} ${t("ahead.hours", { a: tip.start, b: tip.end })}` : "";
    // Only once the tip "if it may take longer" is taken: the deadline that tip goes by.
    const long = { k: "long", label: "", within: 0, hidden: true };
    const opts = [hourOpt(def), ...(tip ? [{ k: "sun", label: t("ap.inSun", { s: sunny }), sun: true }] : []), ...(def !== 7 ? [{ ...hourOpt(7), label: t("ap.morning", { h: t("hour", { h: 7 }) }) }] : []), { k: "in4", label: t("ap.within", { d: this._dur(240) }), within: 240 }, long, { k: "t", label: t("ap.pickTime") }];
    const hint = x.start_how === "switch" ? t("ap.hintSwitch") : x.start_how === "notify" ? t("ap.hintNotify") : "";
    d.innerHTML = `<form method="dialog"><div class="aph"><h3 id="apdt">${esc(t("ap.dlgTitle", { n: x.name }))}</h3>${hint ? `<button type="button" class="apib" aria-expanded="false" aria-controls="aph" aria-label="${esc(t("sh.info"))}">${uiIcon("info", 17)}</button>` : ""}</div>${hint ? `<p class="hint" id="aph" hidden>${esc(hint)}</p>` : ""}<p class="sub">${esc(t(x.program.runs ? "ap.progLearnt" : "ap.progHand", { d: this._dur(x.program.minutes), x: this._kwh(x.program.kwh, 1), n: x.program.runs }))}</p>`
      + `<p class="lab" id="apdl">${esc(t("ap.doneBy"))}</p><div class="apch" role="radiogroup" aria-labelledby="apdl">${opts.map((o, i) => `<button type="button" class="apchip" role="radio" aria-checked="${i === 0}" tabindex="${i === 0 ? 0 : -1}" data-k="${o.k}"${o.hidden ? " hidden" : ""}>${esc(o.label)}</button>`).join("")}</div>`
      + `<div class="time" hidden><input type="time" value="${String((def + 2) % 24).padStart(2, "0")}:00" aria-label="${esc(t("ap.doneBy"))}"></div>`
      + `<div class="apres" aria-live="polite"></div>`
      + `<div class="row"><button value="no" class="btn">${esc(t("ap.dismiss"))}</button><button type="button" value="now" class="btn" data-now>${esc(t("ap.startNow"))}</button><button value="yes" class="btn primary">${esc(t("ap.plan"))}</button></div></form>`;
    this.shadowRoot.appendChild(d);
    d.querySelector(".apib")?.addEventListener("click", (e) => { const p = d.querySelector(".hint"); p.hidden = !p.hidden; e.currentTarget.setAttribute("aria-expanded", String(!p.hidden)); });
    const res = d.querySelector(".apres"), time = d.querySelector(".time"), input = time.querySelector("input");
    let sel = opts[0], seq = 0;
    const arg = () => (sel.sun ? { sun: true } : sel.k === "t" ? { finish: input.value } : sel.within ? { within: sel.within } : { finish: sel.finish });
    const show = async () => {
      const n = ++seq;
      res.setAttribute("aria-busy", "true");
      let v;
      try { v = await this._apWS(id, "preview", arg()); } catch { return; }
      if (n !== seq) return;
      res.removeAttribute("aria-busy");
      if (!v.start) { res.innerHTML = (`<p class="rest">${esc(t("ap.noFc", { f: this._hm(v.finish) }))}</p>`); return; }
      const nowStart = Date.parse(v.start) - Date.now() < 9e5, pct = (f) => `${Math.round(f * 100)} %`;
      const bars = (v.quarters || []).map((q) => `<i class="${q.run ? "p" : ""}" style="height:${Math.max(6, q.sun * 100)}%"></i>`).join("");
      // The grid price over the same quarters, as steps, where it changes at all.
      const qs = v.quarters || [], known = qs.map((q) => q.price).filter((p) => p != null);
      const lo = Math.min(...known), hi = Math.max(...known), priced = known.length > 1 && hi - lo >= 0.005;
      const y = (p) => (4 + (1 - (p - lo) / (hi - lo)) * 88).toFixed(1);
      const steps = priced ? qs.map((q, k) => (q.price == null ? "" : `${k === 0 || qs[k - 1].price == null ? "M" : "L"}${k} ${y(q.price)}H${k + 1}`)).join("") : "";
      const chart = bars ? `<div class="apch2${priced ? " pr" : ""}"><div class="apbars" style="--n:${qs.length}" aria-hidden="true">${bars}</div>`
        + (priced ? `<svg class="apprice" viewBox="0 0 ${qs.length} 100" preserveAspectRatio="none" aria-hidden="true"><path d="${steps}" vector-effect="non-scaling-stroke"/></svg>`
          + `<span class="apct hi">${esc(this._ct(hi))}</span><span class="apct lo">${esc(this._ct(lo))}</span>` : "")
        + `<div class="ax"><span>${esc(t("now"))}</span><span>${esc(this._hm(v.finish))}</span></div>`
        + `<div class="apkey"><span><i></i>${esc(t("ap.keySun"))}</span><span><i class="p"></i>${esc(t("ap.keyRun"))}</span>${priced ? `<span><i class="l"></i>${esc(t("ap.keyPrice"))}</span>` : ""}</div></div>` : "";
      const save = v.now_cost - v.cost;
      res.innerHTML = (`<div class="apbig">${esc(nowStart ? t("ap.startsNow") : t("ap.startAt", { at: this._hm(v.start) }))}</div>`
        + `<div class="kv"><span>${esc(t("ap.ends"))}</span><span>${esc(this._hm(v.end))}</span></div>`
        + (this._apCost(v, v.cost) ? `<div class="kv"><span>${esc(t(`ap.costLab.${v.prefer}`))}</span><span>${esc(this._apCost(v, v.cost))}</span></div>` : "")
        + `<div class="kv"><span>${esc(t("ap.fromSun"))}</span><span class="sun">${esc(pct(v.sun))}</span></div>`
        + (v.no_co2 ? `<p class="vs">${esc(t("ap.noCo2"))}</p>` : "")
        // Little sun by this deadline: say when there is more, in the words of the tip.
        + (sunny && !sel.sun && v.sun < 0.5 && !(v.longer && v.prefer === "sun") ? `<p class="vs">${esc(t("ap.moreSun", { s: sunny }))}</p>` : "")
        + chart
        + (v.late ? `<p class="late">${esc(t("ap.late"))}</p>` : !nowStart && this._apCost(v, v.now_cost) ? `<p class="vs">${esc(t("ap.vsNow", { c: this._apCost(v, v.now_cost), p: pct(v.now_sun) }))}${save > 0.0005 ? " " + esc(t("ap.saves", { c: this._apCost(v, save) })) : ""}</p>` : "")
        + (v.longer ? `<div class="aplong"><p class="vs">${esc(t(`ap.longer.${v.prefer}`, { at: this._hm(v.longer.start), c: this._apCost(v, v.longer.cost) }))}</p><button type="button" class="btn" data-long>${esc(t("ap.extend"))}</button></div>` : ""));
      res.querySelector("[data-long]")?.addEventListener("click", () => {
        const chip = d.querySelector('[data-k="long"]');
        long.within = v.longer.within;
        chip.textContent = t("ap.within", { d: this._dur(long.within) });
        chip.hidden = false;
        chip.focus();
        pick(chip);
      });
    };
    const pick = (b) => {
      d.querySelectorAll(".apchip").forEach((c) => { c.setAttribute("aria-checked", String(c === b)); c.tabIndex = c === b ? 0 : -1; });
      sel = opts.find((o) => o.k === b.dataset.k);
      time.hidden = sel.k !== "t";
      if (sel.k === "t") input.focus();
      show();
    };
    d.querySelector(".apch").addEventListener("click", (e) => { const b = e.target.closest(".apchip"); if (b) pick(b); });
    d.querySelector(".apch").addEventListener("keydown", (e) => {
      const all = [...d.querySelectorAll(".apchip:not([hidden])")], i = all.indexOf(e.target), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (i < 0 || !step) return;
      e.preventDefault();
      const b = all[(i + step + all.length) % all.length];
      b.focus(); pick(b);
    });
    input.addEventListener("change", show);
    let fin = false;
    const done = (what) => {
      if (fin) return; fin = true;
      if (d.open) d.close();
      d.remove();
      this.shadowRoot.querySelector(`[data-act="ap-ready"][data-id="${CSS.escape(id)}"]`)?.focus({ preventScroll: true });
      if (what === "yes") this._apWS(id, "ready", arg()).catch(() => {});
      else if (what === "now") this._apWS(id, "start").catch(() => {});
    };
    d.querySelector("[data-now]").addEventListener("click", () => done("now"));
    d.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); done(e.submitter?.value); });
    d.addEventListener("cancel", (e) => { e.preventDefault(); done("no"); });
    d.showModal();
    d.querySelector(".apchip").focus();
    show();
  }

};
