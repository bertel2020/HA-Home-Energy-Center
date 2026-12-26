// Settings card "Zeitarchiv": which values it records, the mapped entities and the counters of the
// Home Energy Center. Only there when the Zeitarchiv integration is set up. Choices apply at once (a label in Home Assistant), so they are
// not part of the settings that wait to be saved.

const { esc, info, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

// src: mapped entities, as the backend groups them; the others are the Home Energy Center's own.
// rec: suggested, because the balance reads it from there or nothing else keeps it.
const GROUPS = [
  { id: "meters", src: true, rec: true },
  { id: "devices", src: true, rec: true },
  { id: "price", src: true, rec: true },
  { id: "carstate", src: true, rec: true },
  { id: "soc", src: true },
  { id: "outside", src: true },
  { id: "powers", src: true },
  { id: "car", keys: ["ev_solar", "ev_battery", "ev_grid"], rec: true },
  { id: "house", keys: ["house_solar", "house_battery", "house_grid"], rec: true },
  { id: "own", keys: ["ev_cost", "savings"], rec: true },
  { id: "forecast", keys: [] },
  { id: "grid", keys: ["grid_cost", "feed_in_revenue"] },
  { id: "sums", keys: ["pv", "grid_import", "grid_export", "house", "ev", "battery_in", "battery_out"] },
];

export const ARCHIVE_STYLE = `
.za{list-style:none;margin:0;padding:0;border:1px solid var(--card-line);border-radius:12px;background:var(--surface);overflow:hidden}
.za li{display:flex;align-items:center;gap:12px;padding:10px 14px;border-top:1px solid var(--rule)}.za li:first-child{border-top:0}
.za li>span{flex:1;min-width:0}.za b{display:block;font-size:14.5px;font-weight:600}.za small{display:block;font-size:12.5px;color:var(--mute)}
.za li.za-h{padding:12px 14px 6px}.za-h,.st-indlg .za-h{margin:0;font-size:13px;font-weight:600;color:var(--mute)}.st-indlg .za-h{padding:16px 0 8px}.za li.za-h+li{border-top:0}
.za em{flex:none;font-style:normal;font-size:13px;color:var(--mute);font-variant-numeric:tabular-nums}
.za i{flex:none;box-sizing:border-box;width:10px;height:10px;border-radius:50%;border:2px solid var(--faint)}
.za i.on{border:0;background:var(--ok)}.za i.part{border-color:var(--ok);background:linear-gradient(90deg,var(--ok) 50%,transparent 50%)}
.za-acts{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin-top:14px}.za-acts a{font-size:14px;font-weight:600;color:var(--accent)}
.set .st-sec .za-note{margin:0;font-size:14px;color:var(--ink)}
.za-ck{display:flex;align-items:flex-start;gap:12px;padding:10px 0;border-top:1px solid var(--rule);cursor:pointer}.za-ck:has(:disabled){cursor:default}
.za-ck input{flex:none;width:20px;height:20px;margin:1px 0 0;accent-color:var(--accent)}.za-ck>span{flex:1;min-width:0}
.za-ck b{font-size:14.5px;font-weight:600}.za-ck small{display:block;font-size:12.5px;color:var(--mute)}.za-ck em{flex:none;font-style:normal;font-size:12.5px;color:var(--faint)}
.za-ck small+small{color:var(--faint)}
.za-ck .rec{margin-left:6px;font-size:12px;font-weight:600;color:var(--ok)}
.st-indlg>.za-lead{margin:0 0 4px;font-size:14px;color:var(--mute)}
`;

export class ArchiveCard {
  constructor(ctx, host) {
    this.ctx = ctx;
    this.data = null;
    this.el = document.createElement("section");
    this.el.className = "card st-sec";
    this.el.id = "sec-archive";
    this.el.style.setProperty("--c", "var(--accent)");
    this.el.setAttribute("aria-labelledby", "sh-archive");
    this.modal = document.createElement("dialog");
    this.modal.className = "set-dlg";
    this.modal.style.setProperty("--c", "var(--accent)");
    host.append(this.modal);
    for (const el of [this.el, this.modal]) el.addEventListener("click", (e) => this._click(e));
    this.modal.addEventListener("change", () => this._count());
  }

  get shown() { return !!this.data && this.data.state !== "none"; }

  // One line for the list of settings pages.
  get summary() {
    const t = this.ctx.t, groups = this.shown ? this._groups() : [], on = groups.reduce((a, g) => a + g.on, 0);
    return !this.shown || this.data.state === "offline" ? t("za.offline") : on ? t("za.sum", { n: on, of: groups.reduce((a, g) => a + g.have.length, 0) }) : t("za.sumNone");
  }

  async load() {
    try {
      this.data = await this.ctx.hass().callWS({ type: "home_energy_center/archive" });
    } catch (err) {
      this.data = null;
      console.debug("Home Energy Center: Zeitarchiv state unavailable", err);
    }
    this.render();
  }

  leave() { if (this.modal.open) this.modal.close(); }

  // The groups that have values with this mapping, and how far each is recorded. A mapped entity's key is its id.
  _groups() {
    const src = this.data?.sources || [], c = { ...this.data?.counters, ...Object.fromEntries(src.map((x) => [x.id, x])) };
    return GROUPS.map((g) => {
      const have = [...(g.keys || []).filter((k) => c[k]), ...src.filter((x) => x.group === g.id).map((x) => x.id)];
      return { ...g, have, miss: have.filter((k) => !c[k].on), noId: have.filter((k) => c[k].no_id && !c[k].on), state: c, on: have.filter((k) => c[k].on).length, out: have.filter((k) => c[k].excluded).length,
        fixed: have.filter((k) => c[k].fixed).length, free: have.filter((k) => !c[k].excluded && !c[k].fixed && !c[k].no_id) };
    }).map((g) => ({ ...g, freeOn: g.free.filter((k) => c[k].on).length })).filter((g) => g.have.length);
  }

  // A device and a battery go by their name; anything else by what it is, with the name where there are several of it.
  _name(g, k) {
    const t = this.ctx.t, x = g.state[k];
    if (!x.role) return t(`za.k.${k}`);
    if (x.role === "consumer" || x.role === "soc") return x.name;
    const many = x.name && g.have.filter((o) => g.state[o].role === x.role).length > 1;
    return many ? t("za.named", { r: t(`za.r.${x.role}`), n: x.name }) : t(`za.r.${x.role}`);
  }

  _names(g, keys = g.have) { return keys.map((k) => this._name(g, k)).join(", "); }

  // Recorded in part: what is missing says more than the whole list.
  _what(g) { return g.on && g.miss.length ? this.ctx.t("za.miss", { l: this._names(g, g.miss) }) : this._names(g); }

  // Mapped entities first, then what the Home Energy Center works out, each under its heading.
  _parts(groups, head, row) {
    return [true, false].map((src) => groups.filter((g) => !!g.src === src)).filter((l) => l.length)
      .map((l) => head(this.ctx.t(l[0].src ? "za.h.src" : "za.h.own")) + l.map(row).join("")).join("");
  }

  render() {
    const t = this.ctx.t, d = this.data;
    this.el.hidden = !this.shown;
    if (!this.shown) { this.leave(); return; }
    const v2 = this.ctx.v2Archive?.(this);
    this.el.className = v2 ? "s2za" : "card st-sec";
    if (v2) { this.el.innerHTML = v2; return; }
    const groups = this._groups(), on = groups.some((g) => g.on), sum = this.summary;
    const panel = Object.values(this.ctx.hass().panels || {}).find((p) => /(^|_)zeitarchiv$/.test(p.url_path || ""));
    const open = panel ? `<a href="/${esc(panel.url_path)}">${esc(t("za.open"))}</a>` : "";
    const conf = `<a href="/config/integrations/integration/zeitarchiv">${esc(t("za.conf"))}</a>`;
    const state = (g) => (g.on ? t("za.of", { n: g.on, of: g.have.length }) : t(g.out === g.have.length ? "za.out" : "za.off"));
    const list = groups.length ? `<ul class="za">${this._parts(groups, (h) => `<li class="za-h">${esc(h)}</li>`, (g) => `<li><i class="${g.on === g.have.length ? "on" : g.on ? "part" : ""}" aria-hidden="true"></i><span><b>${esc(t(`za.g.${g.id}`))}</b><small>${esc(this._what(g))}</small></span><em>${esc(state(g))}</em></li>`)}</ul>` : "";
    this.el.innerHTML = `<div class="st-sech"><div class="st-ht"><h3 id="sh-archive">Zeitarchiv</h3>${info(esc(t("za.text")), t("set.help", { l: "Zeitarchiv" }))}</div><small>${esc(sum)}</small></div>`
      + (d.state === "offline" ? `<p class="za-note">${esc(t("za.offlineNote"))}</p><div class="za-acts">${conf}</div>`
        : !groups.length ? `<p class="za-note">${esc(t("za.none"))}</p>`
          : d.state === "no_label" ? `${list}<p class="za-note" style="margin-top:12px">${esc(t("za.noLabel"))}</p><div class="za-acts">${conf}${open}</div>`
            : `${list}<div class="za-acts"><button type="button" class="btn${on ? "" : " primary"}" data-za="choose" aria-haspopup="dialog">${esc(t(on ? "za.change" : "za.choose"))}</button>${open}</div>`);
  }

  // at: the group asked for, which is brought into view.
  _dialog(at) {
    const t = this.ctx.t, groups = this._groups(), first = !groups.some((g) => !g.src && g.on);
    // As long as nothing of its own is recorded, the suggested groups come ticked. All others show what is.
    const pre = (g) => first && g.rec;
    this.modal.setAttribute("aria-label", t("za.title"));
    this.modal.innerHTML = `<div class="st-dh"><h3>${esc(t("za.title"))}</h3><button type="button" class="ib" data-za="close" aria-label="${esc(t("set.dlg.close"))}">${uiIcon("close", 18)}</button></div>`
      + `<div class="set st-indlg"><p class="za-lead">${esc(t("za.lead", { l: this.data.label }))}</p><div>${this._parts(groups, (h) => `<h4 class="za-h">${esc(h)}</h4>`, (g) => {
        // Nothing left to choose: its filter takes these in, or leaves them out, whatever the label says.
        const locked = !g.free.length, note = locked ? t(g.fixed ? "za.fixed" : g.noId.length ? "za.noId" : "za.outNote") : t(`za.n.${g.id}`);
        return `<label class="za-ck"><input type="checkbox" data-g="${g.id}"${(locked ? g.on > 0 : pre(g) || g.freeOn === g.free.length) ? " checked" : ""}${locked ? " disabled" : ""}>`
          + `<span><b>${esc(t(`za.g.${g.id}`))}</b>${g.rec && !locked ? `<span class="rec">${esc(t("za.rec"))}</span>` : ""}<small>${esc(note)}</small><small>${esc(this._what(g))}</small>${!locked && g.noId.length ? `<small>${esc(t("za.noIdOf", { l: this._names(g, g.noId) }))}</small>` : ""}</span></label>`;
      })}</div></div>`
      + `<div class="st-df"><button type="button" class="btn" data-za="close">${esc(t("set.dlg.cancel"))}</button><button type="button" class="btn primary" data-za="apply"></button></div>`;
    // Recorded only in part: stays as it is unless it is clicked.
    for (const g of groups) if (!pre(g) && g.freeOn && g.freeOn < g.free.length) this._box(g.id).indeterminate = true;
    this._count();
    this.modal.showModal();
    if (at) this._box(at)?.focus();
  }

  _box(id) { return this.modal.querySelector(`[data-g="${id}"]`); }

  _count() {
    const n = this._groups().reduce((a, g) => { const b = this._box(g.id); return a + (b.disabled || b.indeterminate ? g.on : b.checked ? g.fixed + g.free.length : g.fixed); }, 0);
    this.modal.querySelector("[data-za=apply]").textContent = this.ctx.t(n ? "za.apply" : "za.applyNone", { n });
  }

  async _apply(btn) {
    // Only what changes is sent, so a label set elsewhere is never touched by the way.
    const counters = {}, sources = {};
    for (const g of this._groups()) {
      const box = this._box(g.id);
      if (!box.disabled && !box.indeterminate) for (const k of g.free) if (g.state[k].on !== box.checked) (g.state[k].id ? sources : counters)[k] = box.checked;
    }
    btn.disabled = true;
    try {
      this.data = await this.ctx.hass().callWS({ type: "home_energy_center/archive/set", counters, sources });
      this.leave();
      this.render();
      this.el.querySelector("[data-za]")?.focus({ preventScroll: true });
      this.ctx.toast(this.ctx.t("za.done"));
    } catch (err) {
      btn.disabled = false;
      this.ctx.toast(this.ctx.t("za.failed", { e: err?.message || err }), true);
    }
  }

  _click(e) {
    const a = e.target.closest("[data-za]")?.dataset.za;
    if (!a) return;
    e.stopPropagation();
    if (a === "choose") this._dialog(e.target.closest("[data-za]").dataset.at);
    else if (a === "close") this.leave();
    else this._apply(e.target.closest("[data-za]"));
  }
}
