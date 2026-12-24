// Settings tile "Solar forecast": which forecasts count. Any integration that offers Home Assistant a
// solar forecast can be chosen; several are added up. The choice is part of the settings that wait to
// be saved (forecast_sources), so settings.js opens the dialog and keeps the draft.

const { esc, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

export const FORECAST_STYLE = `
.fc-l{margin:0}.fc-l>div{display:flex;justify-content:space-between;gap:16px;padding:10px 0;border-top:1px solid var(--rule);font-size:14px}
.fc-l dt{color:var(--mute)}.fc-l dd{margin:0;min-width:0;text-align:right;font-weight:600;overflow-wrap:anywhere}
.fc-l small{display:block;font-size:12.5px;font-weight:400;color:var(--mute)}
.fc-p .za-ck:first-child{border-top:0}.fc-p .za-ck em{color:var(--ink);font-size:14px;font-variant-numeric:tabular-nums}
.set.st-indlg>.fc-n{margin:0;font-size:13.5px;color:var(--mute)}.set.st-indlg>.fc-n.gap{color:var(--warnc);font-weight:500}
.fc-n a{color:var(--accent);font-weight:600}
`;

export class ForecastTile {
  // chosen: the entry ids in the draft; modules: the entity with the forecast of the balcony modules.
  constructor(ctx, chosen, modules) {
    this.ctx = ctx;
    this.chosen = chosen;
    this.modules = modules;
    this.data = null;
  }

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

  get _picked() { const ids = this.chosen(); return this.data.available.filter((s) => ids.includes(s.id)); }

  // A chosen source that is not listed right now (its integration does not load) is kept: no click here drops it.
  toggle(id, on) {
    const known = this.data.available.map((s) => s.id), chosen = this.chosen();
    return [...chosen.filter((x) => !known.includes(x)), ...known.filter((x) => (x === id ? on : chosen.includes(x)))];
  }

  // Several entries of one integration are usual (one per roof side). Two different ones, or two of
  // Noxcast, which holds every system in one entry, most likely describe the same sun.
  _doubled(picked) {
    const d = picked.map((s) => s.domain);
    return d.length > 1 && (new Set(d).size > 1 || d.includes("noxcast"));
  }

  // What the Home Energy Center plans with, once the choice is saved; before that, what the forecasts say.
  _tomorrow(picked) {
    const ids = picked.map((s) => s.id), saved = this.data.ready && this.data.tomorrow_kwh != null && ids.length === this.data.sources.length && ids.every((id) => this.data.sources.includes(id));
    const known = picked.filter((s) => s.tomorrow_kwh != null);
    return { saved, kwh: saved ? this.data.tomorrow_kwh : known.length ? known.reduce((a, s) => a + s.tomorrow_kwh, 0) : null };
  }

  // balconyOnly: there is no PV system, the forecast is for the balcony modules.
  tile(balconyOnly = false) {
    if (!this.data) return "";
    const t = this.ctx.t, picked = this._picked, n = picked.length, { kwh } = n ? this._tomorrow(picked) : {};
    const val = !n ? esc(t("fc.none")) : `${esc(this.ctx.kwh(kwh))}${kwh != null ? ` <small>${esc(t("fc.tomorrow"))}</small>` : ""}`;
    const doubled = this._doubled(picked), meta = !n ? t("fc.choose") : doubled ? t("fc.added", { n }) : n > 1 ? t("fc.many", { n }) : picked[0].name;
    const note = balconyOnly && n ? `${meta} · ${t("fc.forBalcony")}` : meta;
    return `<button type="button" class="st-tile" data-tile="sun|fc" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${uiIcon("sun", 18)}<b>${esc(t("fc.title"))}</b></span>`
      + `<span class="st-foot"><span class="st-val st-wrap">${val}</span><span class="st-meta${!n || doubled ? " st-gap" : ""}">${esc(note)}</span></span></span></button>`;
  }

  // The storage's own modules take one forecast, told per system where an integration holds several.
  // The setting is an entity; for most integrations any entity of the entry stands for the entry.
  _bankPick() {
    const id = this.modules(), list = this.data?.bank || [];
    return { id, hit: id ? list.find((o) => o.entity_id === id || o.also?.includes(id)) : null };
  }

  bankTile(error) {
    if (!this.data) return "";
    const t = this.ctx.t, { id, hit } = this._bankPick();
    if (!id) return `<button type="button" class="st-tile" data-tile="balcony|fc" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${uiIcon("sun", 18)}<b>${esc(t("set.f.balcony_forecast"))}</b></span>`
      + `<span class="st-foot"><span class="st-val">${esc(t("fc.none"))}</span><span class="st-meta">${esc(t("set.tile.optional"))}</span></span></span></button>`;
    const name = hit ? [hit.name, hit.title].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ") : this.ctx.hass().states[id]?.attributes.friendly_name || id;
    const val = hit?.tomorrow_kwh != null ? `${esc(this.ctx.kwh(hit.tomorrow_kwh))} <small>${esc(t("fc.tomorrow"))}</small>` : esc(t("fc.noData"));
    return `<button type="button" class="st-tile${error ? " bad" : ""}" data-tile="balcony|fc" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${uiIcon("sun", 18)}<b>${esc(t("set.f.balcony_forecast"))}</b></span>`
      + `<span class="st-foot"><span class="st-val">${val}</span><span class="st-meta">${esc(name)}</span></span></span></button>`;
  }

  bankBody() {
    if (!this.data) return "";
    const t = this.ctx.t, list = this.data.bank || [], { id, hit } = this._bankPick();
    const more = `<a href="/config/integrations/dashboard">${esc(t("fc.integrations"))}</a>`;
    if (!list.length) return `<p class="fc-n">${esc(t("fc.nothing"))} ${more}</p>`;
    const row = (name, value, sub = "") => `<div><dt>${esc(name)}</dt><dd>${esc(value)}${sub ? `<small>${esc(sub)}</small>` : ""}</dd></div>`;
    const radio = (value, name, sub, right, on) => `<label class="za-ck"><input type="radio" name="fcb" data-fcb="${esc(value)}"${on ? " checked" : ""}>`
      + `<span><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span><em>${esc(right)}</em></label>`;
    // A choice the list does not know (its integration is gone) stays visible, so it can be left deliberately.
    const lost = id && !hit ? radio(id, this.ctx.hass().states[id]?.attributes.friendly_name || id, "", t("fc.noData"), true) : "";
    const rows = hit ? [
      row(t("fc.rowTomorrow"), hit.tomorrow_kwh == null ? t("fc.noData") : this.ctx.kwh(hit.tomorrow_kwh), t("fc.rowTomorrowSub")),
      row(t("fc.rowLeft"), hit.today_left_kwh == null ? t("fc.noData") : this.ctx.kwh(hit.today_left_kwh), t("fc.rowLeftSub")),
      row(t("fc.source"), hit.name, hit.domain === "noxcast" && hit.title ? t("fc.sourceNox", { s: hit.title }) : hit.title && hit.title !== hit.name ? hit.title : ""),
    ].join("") : "";
    const lead = t("fc.bankLead") + (list.some((o) => o.domain === "noxcast") ? ` ${t("fc.bankMulti")}` : "");
    return `<p class="fc-n">${esc(lead)}</p><div class="fc-p" role="radiogroup" aria-label="${esc(t("fc.title"))}">`
      + radio("", t("fc.none"), "", "", !id)
      + lost
      + list.map((o) => radio(o.entity_id, o.name, o.title && o.title !== o.name ? o.title : "", o.tomorrow_kwh == null ? t("fc.noData") : this.ctx.kwh(o.tomorrow_kwh), hit === o)).join("")
      + `</div>${rows ? `<dl class="fc-l">${rows}</dl>` : ""}<p class="fc-n">${esc(t("fc.bankNote"))} ${more}</p>`;
  }

  body() {
    if (!this.data) return "";
    const t = this.ctx.t, all = this.data.available, picked = this._picked, n = picked.length, x = n === 1 ? picked[0].noxcast : null;
    const more = `<a href="/config/integrations/dashboard">${esc(t("fc.integrations"))}</a>`;
    if (!all.length) return `<p class="fc-n">${esc(t("fc.nothing"))} ${more}</p>`;
    const row = (name, value, sub = "") => `<div><dt>${esc(name)}</dt><dd>${esc(value)}${sub ? `<small>${esc(sub)}</small>` : ""}</dd></div>`;
    const id = this.modules(), mod = id && (this.ctx.hass().states[id]?.attributes.friendly_name || id);
    const sum = n ? this._tomorrow(picked) : {};
    const rows = [
      sum.saved ? row(t("fc.fitted"), this.ctx.kwh(sum.kwh), t("fc.fittedSub")) : "",
      x ? row(t("fc.range"), t(x.range ? "fc.there" : "fc.notYet"), x.range ? "" : t("fc.collects")) : "",
      x ? (x.error != null ? row(t("fc.error"), t("fc.off", { p: x.error }), t("fc.days", { n: x.days })) : row(t("fc.error"), t("fc.fromDays", { n: x.need }), t("fc.soFar", { n: x.days }))) : "",
      x ? row(t("fc.shade"), t(x.shade ? "fc.there" : "fc.notYet")) : "",
      mod ? row(t("fc.modules"), mod, t("fc.modulesSub")) : "",
    ].join("");
    const warn = !n ? t("fc.noneNote") : this._doubled(picked) ? t("fc.addedNote") : "";
    return `<p class="fc-n">${esc(t("fc.lead"))}</p><div class="fc-p" role="group" aria-label="${esc(t("fc.title"))}">${all.map((s) => `<label class="za-ck"><input type="checkbox" data-fcs="${esc(s.id)}"${picked.includes(s) ? " checked" : ""}>`
      + `<span><b>${esc(s.name)}</b>${s.title && s.title !== s.name ? `<small>${esc(s.title)}</small>` : ""}</span><em>${esc(s.tomorrow_kwh == null ? t("fc.noData") : this.ctx.kwh(s.tomorrow_kwh))}</em></label>`).join("")}</div>`
      + `${warn ? `<p class="fc-n gap" role="status">${esc(warn)}</p>` : ""}${rows ? `<dl class="fc-l">${rows}</dl>` : ""}<p class="fc-n">${esc(t("fc.note"))} ${more}</p>`;
  }
}
