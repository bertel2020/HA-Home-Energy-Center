// Settings page "Forecast": which solar forecast belongs to which system, and their sum. Any integration that
// offers Home Assistant a solar forecast can be chosen. The sum counts every source once (forecast_sources);
// forecast_of only says which systems one covers (not listed: all on the roof). The balcony modules have
// a forecast of their own (balcony_forecast), which is in that sum already or comes on top of it.

const { esc, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

export const FORECAST_STYLE = `
.fc-l{margin:0}.fc-l>div{display:flex;justify-content:space-between;gap:16px;padding:10px 0;border-top:1px solid var(--rule);font-size:14px}
.fc-l dt{color:var(--mute)}.fc-l dd{margin:0;min-width:0;text-align:right;font-weight:600;overflow-wrap:anywhere}
.fc-l small{display:block;font-size:12.5px;font-weight:400;color:var(--mute)}
.fc-p .za-ck:first-child{border-top:0}.fc-p .za-ck em{color:var(--ink);font-size:14px;font-variant-numeric:tabular-nums}
.set.st-indlg>.fc-n{margin:0;font-size:13.5px;color:var(--mute)}.set.st-indlg>.fc-n.gap{color:var(--warnc);font-weight:500}
/* The day under the figure of a row. */
.st-row .v small{display:block;font-weight:400}
.fc-n a{color:var(--accent);font-weight:600}
`;

export class ForecastTile {
  // S: the settings view with the draft.
  constructor(ctx, S) { this.ctx = ctx; this.S = S; this.data = null; }

  async load() {
    try {
      this.data = await this.ctx.hass().callWS({ type: "home_energy_center/forecast" });
    } catch (err) {
      this.data = null;
      console.debug("Home Energy Center: solar forecasts unavailable", err);
    }
  }

  // After saving, the Home Energy Center reloads: ask until it can tell the new figure.
  async reload(done) {
    for (let i = 0; i < 8; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      await this.load();
      done();
      if (this.data?.ready) return;
    }
  }

  get d() { return this.S.draft || {}; } // seen through a further balcony plant while that one is in view
  // Every balcony plant in turn (null: the first one), each with fn seeing its settings.
  _plants(fn) { return [null, ...this.S._units("bk")].filter((id) => this.S._as(id, () => this.d.balcony_pv)).map((id) => this.S._as(id, () => fn(id))); }
  get _ids() { return this.d.forecast_sources || []; }
  get _picked() { return (this.data?.available || []).filter((s) => this._ids.includes(s.id)); }
  _kwh(v) { return v == null ? this.ctx.t("fc.noData") : this.ctx.kwh(v); }

  // The systems on the roof a source covers.
  covers(id) {
    const all = this.d.pv_power || [], some = (this.d.forecast_of?.[id] || []).filter((p) => all.includes(p));
    return some.length ? some : all;
  }

  of(pv) { return this._picked.filter((s) => !pv || this.covers(s.id).includes(pv)); }

  // What a system's tile says about its forecast.
  names(pv) { return this.of(pv).map((s) => s.name).filter((x, i, a) => a.indexOf(x) === i).join(", "); }

  // One system takes or leaves a source; one that covers nothing any more is no source. A chosen one that is
  // not listed right now (its integration does not load) is kept: no click here drops it.
  toggle(id, on, pv) {
    const all = this.d.pv_power || [], S = this.S, was = this._ids.includes(id) ? this.covers(id) : [];
    const now = !pv ? (on ? all : []) : on ? all.filter((p) => p === pv || was.includes(p)) : was.filter((p) => p !== pv);
    const used = pv ? now.length > 0 : on, map = { ...(this.d.forecast_of || {}) };
    if (used && now.length < all.length) map[id] = now; else delete map[id];
    S._set("forecast_of", Object.keys(map).length ? map : null);
    S._set("forecast_sources", used ? [...new Set([...this._ids, id])] : this._ids.filter((x) => x !== id));
  }

  // Several entries of one integration are usual (one per roof side). Two different ones, or two of
  // Noxcast, which holds every system in one entry, most likely describe the same sun.
  _doubled(picked) {
    const d = picked.map((s) => s.domain);
    return d.length > 1 && (new Set(d).size > 1 || d.includes("noxcast"));
  }

  // The setting is an entity; for most integrations any entity of the entry stands for the entry.
  _bankPick() {
    const id = this.d.balcony_pv ? this.d.balcony_forecast : null, list = this.data?.bank || [];
    return { id, hit: id ? list.find((o) => o.entity_id === id || o.also?.includes(id)) : null };
  }

  // How the modules' forecast stands to the sum: "in" (its source counts already), "own" (comes on top),
  // "total" (said to be part of it), "ask" (nobody said yet), "" (none, or nothing it could be part of).
  bankIn() {
    const { id, hit } = this._bankPick();
    if (!id) return "";
    if (hit && this._ids.includes(hit.entry)) return "in";
    // Without a roof the plants' own forecasts are the whole, as long as none of them is missing one.
    if (!this._ids.length) return this.d.pv_power?.length || this._plants(() => this.d.balcony_forecast).some((x) => !x) ? "" : "own";
    return this.d.balcony_forecast_in || "ask";
  }

  // Another forecast for the modules: one from an entry of its own comes on top, as long as nobody says otherwise.
  pickBank(id) {
    this.S._set("balcony_forecast", id);
    this.S._set("balcony_forecast_in", null);
    if (id && this.bankIn() === "ask") this.S._set("balcony_forecast_in", "own");
  }

  // {kwh: the sources together, plan: what the Home Energy Center plans with, once the choice is saved}.
  sum() {
    const known = this._picked.filter((s) => s.tomorrow_kwh != null).map((s) => s.tomorrow_kwh);
    known.push(...this._plants(() => (this.bankIn() === "own" ? this._bankPick().hit?.tomorrow_kwh : null)).filter((x) => x != null));
    const saved = this.S.saved || {}, now = this.S._draft || {}, of = (k) => k === "forecast_sources" || k === "bk_list" || /balcony_(pv|forecast(_in)?)$/.test(k);
    const same = [...new Set([...Object.keys(now), ...Object.keys(saved)])].filter(of).every((k) => JSON.stringify(now[k] ?? null) === JSON.stringify(saved[k] ?? null));
    return { kwh: known.length ? known.reduce((a, x) => a + x, 0) : null, plan: same && this.data?.ready ? this.data.tomorrow_kwh : null };
  }

  rows() {
    const t = this.ctx.t, S = this.S, d = this.d, all = d.pv_power || [];
    if (!this.data) return `<p class="st-gempty">${esc(t("set.loading"))}</p>`;
    const row = (key, icon, name, sub, how, kind, val, bad) => `<button type="button" class="st-row${bad ? " bad" : ""}" data-tile="${esc(key)}" aria-haspopup="dialog">${icon}<span class="n"><b>${esc(name)}</b><small>${esc(sub)}</small></span><span class="m ${kind}">${how}</span><span class="v">${val == null ? "–" : `${esc(this.ctx.kwh(val))}<small>${esc(t("fc.tomorrow"))}</small>`}</span>${uiIcon("chev", 18)}</button>`;
    const tag = (x, no) => `<span class="st-tag${no ? " no" : ""}">${esc(x)}</span>`;
    const src = (pv, name, icon) => {
      const list = this.of(pv), known = list.filter((s) => s.tomorrow_kwh != null), shared = pv && list.some((s) => this.covers(s.id).length > 1);
      const others = shared ? [...new Set(list.flatMap((s) => this.covers(s.id)))].filter((p) => p !== pv).map((p) => S._shown(p)).join(", ") : "";
      const lost = !list.length && this._ids.some((id) => !this.data.available.some((s) => s.id === id));
      const how = list.length ? list.map((s) => tag(s.title && s.title !== s.name ? `${s.name} · ${s.title}` : s.name)).join("") + (shared ? `<small>${esc(t("fc.shared", { n: others }))}</small>` : "") : `${tag(t("fc.none"), true)}<small>${esc(t(lost ? "set.tile.gone" : "fc.choose"))}</small>`;
      return row(`forecast|src:${pv}`, icon, name, t(pv ? "set.grp.sun" : "fc.allSub"), how, !list.length || (this._doubled(list) && !shared) ? "gap" : "", known.length ? known.reduce((a, s) => a + s.tomorrow_kwh, 0) : null);
    };
    let html = all.map((id) => src(id, S._shown(id), this.ctx.icon(d.icons?.[id] || this.ctx.sym("pv_power", id)))).join("");
    // A balcony plant without a roof beside it: sources chosen for the whole house stay in sight.
    if (!all.length && this._ids.length) html += src("", t("fc.all"), uiIcon("sun", 18));
    html += this._plants((unit) => {
      const d = this.d;
      const { id, hit } = this._bankPick(), how = this.bankIn(), err = S.errors.balcony_forecast || S.errors.balcony_forecast_in;
      const name = hit ? [hit.name, hit.title].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ") : id && S._name(id);
      const text = err ? S._err(S.errors.balcony_forecast ? "balcony_forecast" : "balcony_forecast_in") : id && !hit ? t("set.tile.gone") : how ? t(`fc.in.${how}`) : id ? "" : t(all.length || this._ids.length ? "fc.bankNone" : "fc.choose");
      return row(unit ? `forecast@${unit}|bank` : "forecast|bank", this.ctx.icon("balcony"), S._shown(d.balcony_pv), t("set.sec.balcony"), `${tag(name || t("fc.none"), !id)}<small>${esc(text)}</small>`, err ? "err" : how === "ask" || (id && !hit) ? "gap" : "", hit?.tomorrow_kwh, !!err);
    }).join("");
    if (!html) return `<p class="st-gempty">${esc(t("fc.noPlant"))}</p>`;
    const s = this.sum();
    return `<div class="st-rows">${html}<div class="st-row sum">${uiIcon("sun", 18)}<span class="n"><b>${esc(t("fc.sum"))}</b><small>${esc(t("fc.sumSub"))}</small></span><span class="m">${s.plan != null ? esc(t("fc.plan", { v: this.ctx.kwh(s.plan) })) : ""}</span><span class="v">${s.kwh == null ? "–" : `${esc(this.ctx.kwh(s.kwh))}<small>${esc(t("fc.tomorrow"))}</small>`}</span><span></span></div></div>`;
  }

  _more() { return `<a href="/config/integrations/dashboard">${esc(this.ctx.t("fc.integrations"))}</a>`; }
  _li(name, value, sub = "") { return `<div><dt>${esc(name)}</dt><dd>${esc(value)}${sub ? `<small>${esc(sub)}</small>` : ""}</dd></div>`; }

  bankBody() {
    if (!this.data) return "";
    const t = this.ctx.t, { id, hit } = this._bankPick(), how = this.bankIn(), taken = this.S._elsewhere("balcony_forecast");
    // A forecast stands for one plant only.
    const list = (this.data.bank || []).filter((o) => o === hit || !taken.some((x) => o.entity_id === x || o.also?.includes(x)));
    if (!list.length && !id) return `<p class="fc-n">${esc(t("fc.nothing"))} ${this._more()}</p>`;
    const radio = (value, name, sub, right, on) => `<label class="za-ck"><input type="radio" name="fcb" data-fcb="${esc(value)}"${on ? " checked" : ""}>`
      + `<span><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span><em>${esc(right)}</em></label>`;
    // A choice the list does not know (its integration is gone) stays visible, so it can be left deliberately.
    const lost = id && !hit ? radio(id, this.S._name(id), "", t("fc.noData"), true) : "";
    const lead = t("fc.bankLead") + (list.some((o) => o.domain === "noxcast") ? ` ${t("fc.bankMulti")}` : "");
    const ask = ["own", "total", "ask"].includes(how) && this._ids.length
      ? `<div class="f"><span class="fl" id="fl-fcin">${esc(t("fc.inTitle"))}</span><span class="seg" role="group" aria-labelledby="fl-fcin">${["own", "total"].map((v) => `<button type="button" data-seg="balcony_forecast_in" data-v="${v}" aria-pressed="${how === v}">${esc(t(`fc.inPick.${v}`))}</button>`).join("")}</span><span class="fnote${how === "ask" ? " warn" : ""}">${esc(t(`fc.inHelp.${how}`))}</span></div>`
      : how === "in" ? `<p class="fc-n">${esc(t("fc.inHelp.in"))}</p>` : "";
    return `<p class="fc-n">${esc(lead)}</p><div class="fc-p" role="radiogroup" aria-label="${esc(t("fc.title"))}">${radio("", t("fc.none"), "", "", !id)}${lost}`
      + list.map((o) => radio(o.entity_id, o.name, o.title && o.title !== o.name ? o.title : "", this._kwh(o.tomorrow_kwh), hit === o)).join("")
      + `</div>${ask}${hit?.today_left_kwh != null ? `<dl class="fc-l">${this._li(t("fc.rowLeft"), this.ctx.kwh(hit.today_left_kwh), t("fc.rowLeftSub"))}</dl>` : ""}<p class="fc-n">${esc(t("fc.bankNote"))} ${this._more()}</p>`;
  }

  // The sources of one system on the roof ("": of all of them together).
  body(pv) {
    if (!this.data) return "";
    const t = this.ctx.t, S = this.S, all = this.data.available, picked = this.of(pv), x = picked.length === 1 ? picked[0].noxcast : null;
    if (!all.length) return `<p class="fc-n">${esc(t("fc.nothing"))} ${this._more()}</p>`;
    const used = this._plants(() => [this._bankPick().hit?.entry, this.d.balcony_pv]);
    const sub = (s) => [s.title && s.title !== s.name ? s.title : "", this._ids.includes(s.id) && pv && this.covers(s.id).some((p) => p !== pv) ? t("fc.shared", { n: this.covers(s.id).filter((p) => p !== pv).map((p) => S._shown(p)).join(", ") }) : "",
      s.domain !== "noxcast" && used.some(([e]) => e === s.id) ? t("fc.usedBy", { n: used.filter(([e]) => e === s.id).map(([, pv]) => S._shown(pv)).join(", ") }) : ""].filter(Boolean).join(" · ");
    const facts = x ? [
      this._li(t("fc.range"), t(x.range ? "fc.there" : "fc.notYet"), x.range ? "" : t("fc.collects")),
      x.error != null ? this._li(t("fc.error"), t("fc.off", { p: x.error }), t("fc.days", { n: x.days })) : this._li(t("fc.error"), t("fc.fromDays", { n: x.need }), t("fc.soFar", { n: x.days })),
      this._li(t("fc.shade"), t(x.shade ? "fc.there" : "fc.notYet")),
    ].join("") : "";
    const warn = !picked.length ? t("fc.noneNote") : this._doubled(picked) ? t("fc.addedNote") : "";
    return `<p class="fc-n">${esc(t("fc.lead"))}</p><div class="fc-p" role="group" aria-label="${esc(t("fc.title"))}">${all.map((s) => { const m = sub(s); return `<label class="za-ck"><input type="checkbox" data-fcs="${esc(s.id)}"${picked.includes(s) ? " checked" : ""}>`
      + `<span><b>${esc(s.name)}</b>${m ? `<small>${esc(m)}</small>` : ""}</span><em>${esc(this._kwh(s.tomorrow_kwh))}</em></label>`; }).join("")}</div>`
      + `${warn ? `<p class="fc-n gap" role="status">${esc(warn)}</p>` : ""}${facts ? `<dl class="fc-l">${facts}</dl>` : ""}<p class="fc-n">${esc(t("fc.note"))} ${this._more()}</p>`;
  }
}
