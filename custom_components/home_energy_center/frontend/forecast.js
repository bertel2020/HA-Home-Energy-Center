// Settings tile "Solar forecast": which forecast counts. It is chosen in Home Assistant's energy
// dashboard, so the tile only tells, warns about a doubled forecast and leads there.

const { esc, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

export const FORECAST_STYLE = `
.fc-l{margin:0}.fc-l>div{display:flex;justify-content:space-between;gap:16px;padding:10px 0;border-bottom:1px solid var(--rule);font-size:14px}
.fc-l dt{color:var(--mute)}.fc-l dd{margin:0;min-width:0;text-align:right;font-weight:600;overflow-wrap:anywhere}
.fc-l small{display:block;font-size:12.5px;font-weight:400;color:var(--mute)}
.set.st-indlg>.fc-n{margin:0;font-size:13.5px;color:var(--mute)}.set.st-indlg>.fc-n.gap{color:var(--warnc);font-weight:500}
.st-df a.btn{display:inline-flex;align-items:center;text-decoration:none}
`;

export class ForecastTile {
  constructor(ctx, host, modules) {
    this.ctx = ctx;
    this.host = host;
    this.modules = modules; // the entity with the forecast of the balcony modules, as chosen right now
    this.data = null;
    this.modal = document.createElement("dialog");
    this.modal.className = "set-dlg";
    this.modal.style.setProperty("--c", "var(--pv)");
    host.append(this.modal);
    host.addEventListener("click", (e) => {
      const a = e.target.closest("[data-fc]")?.dataset.fc;
      if (a === "open") this._open();
      else if (a) this.leave();
    });
    this.modal.addEventListener("close", () => this.host.querySelector("[data-fc=open]")?.focus({ preventScroll: true }));
  }

  async load() {
    try {
      this.data = await this.ctx.hass().callWS({ type: "home_energy_center/forecast" });
    } catch (err) {
      this.data = null;
      console.debug("Home Energy Center: forecast source unavailable", err);
    }
  }

  leave() { if (this.modal.open) this.modal.close(); }

  // Several entries of one integration are usual (one per roof side). Two different ones, or two of
  // Noxcast, which holds every system in one entry, most likely describe the same sun.
  get _doubled() {
    const d = this.data.sources.map((s) => s.domain);
    return d.length > 1 && (new Set(d).size > 1 || d.includes("noxcast"));
  }

  // The names, with the entry's title where one integration is there more than once.
  _names() {
    const all = this.data.sources, twice = (s) => all.filter((x) => x.domain === s.domain).length > 1;
    return all.map((s) => (twice(s) && s.title !== s.name ? `${s.name} (${s.title})` : s.name));
  }

  tile() {
    if (!this.data) return "";
    const t = this.ctx.t, n = this.data.sources.length, kwh = this.data.tomorrow_kwh;
    const val = !n ? esc(t("fc.none")) : `${esc(this.ctx.kwh(kwh))}${kwh != null ? ` <small>${esc(t("fc.tomorrow"))}</small>` : ""}`;
    const gap = !n || this._doubled, meta = !n ? t("fc.choose") : this._doubled ? t("fc.added", { n }) : n > 1 ? t("fc.many", { n }) : this._names()[0];
    return `<button type="button" class="st-tile" data-fc="open" aria-haspopup="dialog"><i></i><span class="st-body"><span class="st-head">${uiIcon("sun", 18)}<b>${esc(t("fc.title"))}</b></span>`
      + `<span class="st-foot"><span class="st-val">${val}</span><span class="st-meta${gap ? " st-gap" : ""}">${esc(meta)}</span></span></span></button>`;
  }

  _open() {
    const t = this.ctx.t, d = this.data, x = d.noxcast, n = d.sources.length;
    const row = (name, value, more = "") => `<div><dt>${esc(name)}</dt><dd>${esc(value)}${more ? `<small>${esc(more)}</small>` : ""}</dd></div>`;
    const id = this.modules(), mod = id && (this.ctx.hass().states[id]?.attributes.friendly_name || id);
    const rows = [
      row(t(n > 1 ? "fc.sources" : "fc.source"), n ? this._names().join(", ") : t("fc.none"), n ? t("fc.from") : ""),
      n ? row(t("fc.tomorrowL"), this.ctx.kwh(d.tomorrow_kwh)) : "",
      mod ? row(t("fc.modules"), mod) : "",
      x ? row(t("fc.range"), t(x.range ? "fc.there" : "fc.notYet"), x.range ? "" : t("fc.collects")) : "",
      x ? (x.error != null ? row(t("fc.error"), t("fc.off", { p: x.error }), t("fc.days", { n: x.days })) : row(t("fc.error"), t("fc.fromDays", { n: x.need }), t("fc.soFar", { n: x.days }))) : "",
      x ? row(t("fc.shade"), t(x.shade ? "fc.there" : "fc.notYet")) : "",
    ];
    const warn = !n ? t("fc.noneNote") : this._doubled ? t("fc.addedNote") : "";
    this.modal.setAttribute("aria-label", t("fc.title"));
    this.modal.innerHTML = `<div class="st-dh"><h3>${esc(t("fc.title"))}</h3><button type="button" class="ib" data-fc="close" aria-label="${esc(t("set.dlg.close"))}">${uiIcon("close", 18)}</button></div>`
      + `<div class="set st-indlg"><dl class="fc-l">${rows.join("")}</dl>${warn ? `<p class="fc-n gap">${esc(warn)}</p>` : ""}<p class="fc-n">${esc(t("fc.note"))}</p></div>`
      + `<div class="st-df"><a class="btn primary" href="/config/energy" data-fc="go">${esc(t(n ? "fc.change" : "fc.pick"))}</a></div>`;
    this.modal.showModal();
  }
}
