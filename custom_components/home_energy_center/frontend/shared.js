// Pieces the sidebar panel and the dashboard card share: number formats in Home Assistant's
// locale, the live headline, "Next up" and the tips. Both mix them in and keep the data in
// this._data (the live payload), this._hist (home_energy_center/history) and this._hass.

const q = new URL(import.meta.url).search;
const { t, getCurrency, getLocale } = await import(new URL(`./i18n.js${q}`, import.meta.url));

// Recommendations that report something unusual: they go to the notices, not to the tips.
export const ANOMALY = new Set(["long_run", "base_high", "usage_high"]);

// The wallbox's charge modes, by their name in the language of the page.
const MODES = ["off", "pv", "minpv", "smart", "now"];
export const modeName = (m) => (MODES.includes(m) ? t(`mode.${m}`) : m);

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
    for (const [b, soc, gives, name] of [[d.sources.battery, "battery_soc", live.battery_discharge - (live.bank_discharge ?? 0), "next."], [d.sources.balcony, "bank_soc", live.bank_discharge ?? 0, "next.bal."]]) {
    const o = b?.outlook;
    if (o?.reserve_at && gives >= 1) {
      const i = H.findIndex((e) => e.day === o.reserve_at.day && e.hour === o.reserve_at.hour);
      if (i >= ni && i <= end) add(i, "bat", t(`${name}reserve`), i + 1 < H.length ? lab(i + 1) : lab(i), ms(i) + 3600e3);
    }
    if (b?.soc != null && b.soc < 98) {
      for (let i = ni + 1; i <= end; i++) if (H[i][soc] >= 98) { add(i, "bat-in", t(`${name}full`), i + 1 < H.length ? lab(i + 1) : lab(i), ms(i) + 3600e3); break; }
    }
    }
    // Sun: the next surplus run, sunset and sunrise.
    const pv = (i) => snap(i)?.pv_total ?? 0, spare = (i) => pv(i) - (snap(i)?.house ?? 0);
    for (let i = ni; i <= end; i++) {
      if (spare(i) <= 200) continue;
      let z = i, top = 0;
      while (z <= end && spare(z) > 200) { top = Math.max(top, spare(z)); z++; }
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
    // Car: end of the charging plan.
    const sc = d.ev?.schedule, lastEnd = sc?.ready_by && sc.state === "ok" ? sc.plan?.last_end : null;
    if (lastEnd) {
      const at = new Date(lastEnd), k = at.getTime();
      if (k > Date.now() && k <= ms(end)) add(0, "ev", t("next.ev"), (this._sameDay(at, new Date()) ? "" : `${t("dayl.tomorrow")} `) + at.toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._haTz() }), k);
    }
    // Appliances with a start window: planned starts, ones to start by hand, the end of a run.
    const until = ms(end) + 3600e3, clock = (k) => {
      const at = new Date(k);
      return (this._sameDay(at, new Date()) ? "" : `${t("dayl.tomorrow")} `) + at.toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._haTz() });
    };
    for (const x of d.appliances || []) {
      const at = x.state === "running" && x.since ? Date.parse(x.since) + x.program.minutes * 6e4
        : (x.state === "planned" || x.state === "due") && x.start_at ? Math.max(Date.now(), Date.parse(x.start_at)) : null;
      if (at == null || at > until) continue;
      const key = x.state === "running" ? "next.apEnd" : x.start_how === "notify" || x.state === "due" ? "next.apYou" : "next.apStart";
      add(0, "dev", t(key, { n: x.name }), at - Date.now() < 6e4 ? t("now") : clock(at), at);
    }
    return out.sort((a, z) => a.key - z.key).slice(0, 4);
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
    const hm = new Date(iso).toLocaleTimeString(lc, { hour: "2-digit", minute: "2-digit", timeZone });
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
    const raw = this._tips(), dup = evs.some((x) => x.c === "bat" && x.text === t(this._data.sources.battery ? "next.reserve" : "next.bal.reserve"));
    return [...raw.filter((x) => !(dup && x.id === "bat_empty")), ...raw.filter((x) => dup && x.id === "bat_empty")];
  }

  _modeName(m) {
    return modeName(m);
  }
};
