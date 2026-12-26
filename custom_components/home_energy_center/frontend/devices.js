// The settings page "Devices": every device once, with the one thing the Home Energy Center does with it, and the
// order in which the surplus is handed out. What is saved stays as it always was: measured devices
// (consumers), switches on surplus (switched) and appliances with a start window (appliances) are lists of
// their own. They meet here by the power sensor, so nothing has to be converted.

const { esc, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

export const HP_KEYS = ["hp_boost", "hp_block", "hp_sun", "hp_power", "hp_cheap_h", "hp_dear_h", "hp_throttle", "hp_force_w", "hp_force_h"];
const TASKS = ["only", "sw", "ap", "hp"];

export const DEVICES_STYLE = `
.st-rows{display:grid;border:1px solid var(--card-line);border-radius:12px;background:var(--surface);overflow:hidden}
.st-row{display:grid;grid-template-columns:20px minmax(0,1.1fr) minmax(0,1.3fr) 96px 18px;align-items:center;gap:4px 12px;width:100%;min-height:56px;padding:8px 12px;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.st-row:first-child{border-top:0}.st-row:hover{background:var(--surface-alt)}.st-row:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.st-row.bad{box-shadow:inset 3px 0 0 var(--danger)}
.st-row>svg{width:18px;height:18px;color:var(--c)}.st-row>svg:last-child{transform:rotate(-90deg);color:var(--faint)}
.st-row b,.st-row small{display:block;overflow-wrap:anywhere}.st-row b{font-size:14.5px;font-weight:600}
.st-row small{margin-top:1px;font-size:12.5px;color:var(--mute)}
.st-row .m{font-size:12.5px;color:var(--mute)}.st-row .m small{display:inline}
.st-row .v{font-weight:600;font-size:14.5px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.st-row .gap,.st-row .gap small{color:var(--warnc);font-weight:500}.st-row .err{color:var(--danger);font-weight:500}
.st-tag{display:inline-block;margin:1px 5px 1px 0;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:600;color:var(--ink);background:color-mix(in srgb,var(--c) 18%,transparent)}
.st-tag.no{font-weight:500;color:var(--mute);background:var(--surface-alt)}
.st-row.sum{cursor:default;background:var(--surface-alt)}.st-row.sum:hover{background:var(--surface-alt)}
.st-bar{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.st-ord{list-style:none;margin:0;padding:0;border:1px solid var(--card-line);border-radius:12px;background:var(--surface);overflow:hidden}
.st-ord li{display:flex;align-items:center;gap:10px;min-height:52px;padding:4px 8px 4px 14px;border-top:1px solid var(--rule)}.st-ord li:first-child{border-top:0}
.st-ord li>em{flex:none;width:18px;font-style:normal;font-weight:600;color:var(--faint);font-variant-numeric:tabular-nums}
.st-ord li>svg{flex:none;width:18px;height:18px;color:var(--c)}.st-ord li.car>svg{color:var(--ev)}
.st-ord li>span{flex:1;min-width:0;font-size:14.5px;font-weight:600;overflow-wrap:anywhere}.st-ord small{display:block;font-size:12.5px;font-weight:400;color:var(--mute)}
.st-ord [data-omove="-1"] svg{transform:rotate(180deg)}.st-ord .ib:disabled{opacity:.3;cursor:default}
.st-auto{display:flex;align-items:center;gap:14px;margin-top:12px;padding:10px 14px;border:1px solid var(--card-line);border-radius:12px;background:var(--surface)}
.st-auto>span{flex:1;min-width:0;font-size:14.5px;font-weight:600}.st-auto small{display:block;font-size:12.5px;font-weight:400;color:var(--mute)}
.st-jobs{display:grid;gap:8px}
.st-job{display:flex;align-items:flex-start;gap:10px;width:100%;padding:10px 12px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.st-job:hover{border-color:var(--mute)}.st-job:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.st-job i{flex:none;width:18px;height:18px;margin-top:1px;box-sizing:border-box;border:1.5px solid var(--rule-strong);border-radius:50%}
.st-job[aria-checked=true]{border-color:var(--accent);background:var(--accent-soft)}.st-job[aria-checked=true] i{border:5px solid var(--accent)}
.st-job b{display:block;font-size:14px;font-weight:600}.st-job small{font-size:12.5px;color:var(--mute)}
.st-sub{display:grid;gap:12px;margin:2px 0 4px;padding-left:14px;border-left:2px solid var(--accent)}
:host([compact]) .st-row{grid-template-columns:20px minmax(0,1fr) auto 16px;padding:10px 12px}
:host([compact]) .st-row>svg:first-child{grid-row:1/3}:host([compact]) .st-row>.n{grid-column:2;grid-row:1}
:host([compact]) .st-row>.m{grid-column:2/4;grid-row:2}:host([compact]) .st-row>.v{grid-column:3;grid-row:1}
:host([compact]) .st-row>svg:last-child{grid-column:4;grid-row:1/3}
`;

export class DevicesPage {
  // S: the settings view, whose draft, fields and small helpers this page works with.
  // F: { sw(field, id), ap(field, id), cm(id), SWX, APX, FIELDS }, the fields kept per device.
  constructor(S, F) { this.S = S; this.F = F; }

  get d() { return this.S.draft; }
  get t() { return this.S.t; }

  get hasHp() { return !!(this.d.hp_boost || this.d.hp_block); }

  // Every device once: {id: its key, meter, sw, ap, hp}. A switch joins the device its power sensor
  // measures, the heat pump the one it was given; a device with a task already keeps that one.
  entries() {
    const d = this.d, out = [];
    for (const id of new Set([...(d.consumers || []), ...(d.appliances || [])])) out.push({ id, meter: id, ap: (d.appliances || []).includes(id) });
    const free = (id) => out.find((e) => e.meter === id && !e.ap && !e.sw && !e.hp);
    for (const sw of d.switched || []) {
      const e = free(d[`sw~sensor~${sw}`]);
      if (e) e.sw = sw; else out.push({ id: sw, sw });
    }
    if (this.hasHp) { const e = d.hp_device && free(d.hp_device); if (e) e.hp = true; else out.push({ id: "", hp: true }); }
    return out;
  }

  find(id) { const all = this.entries(); return id ? all.find((e) => e.id === id) || all.find((e) => e.sw === id) : all.find((e) => e.hp) || { id: "", hp: true }; }

  task(e) { return e.hp ? "hp" : e.sw ? "sw" : e.ap ? "ap" : "only"; }

  name(e) { return e.id ? this.S._shown(e.id) : this.t("set.tile.heatpump.heatpump"); }

  _icon(e) { return e.id ? this.S.ctx.icon(this.d.icons?.[e.id] || this.S.ctx.sym(e.meter ? "consumers" : "switched", e.id)) : this.S.ctx.icon("heatpump"); }

  num(v, unit) { return `${Number(v).toLocaleString(this.S._locale, { maximumFractionDigits: 2 })} ${unit}`; }

  green(e) { return e.ap && this.d[`ap~prefer~${e.meter}`] === "green" && !this.d.ev_co2; }

  // [text, kind] beside the task: how it is set, or what is missing.
  _how(e) {
    const { d, t, S } = this, task = this.task(e);
    const keys = [e.meter && `cm~${e.meter}`, ...(e.ap ? Object.keys(this.F.APX).map((f) => `ap~${f}~${e.meter}`) : []),
      ...(e.sw ? Object.keys(this.F.SWX).map((f) => `sw~${f}~${e.sw}`) : []), ...(e.hp ? [...HP_KEYS, "hp_device"] : [])].filter(Boolean);
    const bad = keys.find((k) => S.errors[k]) || (e.meter && ["consumers", "appliances"].find((k) => S.errors[k] && (d[k] || []).includes(e.meter))) || (e.sw && S.errors.switched && "switched");
    if (bad) return [S._err(bad), "err"];
    if ([e.meter, e.sw].some((id) => id && !S.hass.states[id]) || keys.some((k) => S._gone(k))) return [t("set.tile.gone"), "gap"];
    if (task === "sw") {
      const w = d[`sw~power~${e.sw}`];
      if (!w) return [t("set.tile.needPower"), "gap"];
      return [[d.ev_power && t(d[`sw~before_car~${e.sw}`] ? "house.dev.before" : "house.dev.after"), this.num(w, "W")].filter(Boolean).join(", "), ""];
    }
    if (task === "ap") {
      if (this.green(e)) return [t("set.dv.noCo2"), "gap"];
      const prefer = d[`ap~prefer~${e.meter}`] || "sun", h = d[`ap~finish~${e.meter}`] ?? 18;
      return [t("set.dv.apHow", { h, p: t(`set.seg.apx_prefer.${prefer}`), msg: !d[`ap~start~${e.meter}`] }), ""];
    }
    if (task === "hp") return [[d.hp_boost && d.hp_sun && t("set.dv.hpSun"), d.hp_boost && d.hp_cheap_h > 0 && t("set.dv.hpCheap", { n: d.hp_cheap_h }), d.hp_block && d.hp_dear_h > 0 && t("set.dv.hpDear", { n: d.hp_dear_h })].filter(Boolean).join(", "), ""];
    return ["", ""];
  }

  _row(e) {
    const { S, t, d } = this, task = this.task(e), [how, kind] = this._how(e), cm = e.meter && d[`cm~${e.meter}`];
    const counted = cm && cm === S.saved?.[`cm~${e.meter}`] ? S.ctx.energy(e.meter) : null;
    const power = e.meter || (e.sw && d[`sw~sensor~${e.sw}`]);
    const today = counted ? t("set.cm.today", { v: S.ctx.kwh(counted.today) }) : "";
    // V2 keeps to two lines: the day's amount goes beside the task, the sensor's name stays in the dialog.
    const sub = S.v2 ? "" : today || (e.meter ? S._name(e.meter) : e.sw ? S._name(e.sw) : S._name(d.hp_boost || d.hp_block));
    const name = this.name(e);
    return `<button type="button" class="st-row${kind === "err" ? " bad" : ""}" data-tile="${esc(e.id ? `loads|=${e.id}` : "loads|hp")}" aria-haspopup="dialog">${this._icon(e)}<span class="n"><b>${esc(name)}</b>${sub && sub !== name ? `<small>${esc(sub)}</small>` : ""}</span>`
      + `<span class="m ${kind}"><span class="st-tag${task === "only" ? " no" : ""}">${esc(t(`set.dv.tag.${task}`))}</span><small>${esc(S.v2 ? [how, today].filter(Boolean).join(" · ") : how)}</small></span><span class="v">${esc(power ? S._val(power) : "")}</span>${uiIcon("chev", 18)}</button>`;
  }

  // The list, in the user's groups; what is in none comes last.
  body() {
    const { S, t } = this, all = this.entries(), groups = S._groups(), ids = this.d.consumers || [];
    const rows = (list) => (list.length ? `<div class="st-rows">${list.map((e) => this._row(e)).join("")}</div>` : "");
    let html;
    if (!groups.length) html = (S.v2 ? "" : S._groupHint(ids)) + rows(all);
    else {
      const of = (e) => (e.meter && ids.includes(e.meter) ? S._groupOf(e.meter) : null), loose = all.filter((e) => !of(e));
      html = groups.map((g) => { const m = all.filter((e) => of(e) === g.id); return S._groupHead(g.name, m.map((e) => e.meter), g.icon || "plug", g.id) + (rows(m) || `<p class="st-gempty">${esc(t("set.g.empty"))}</p>`); }).join("")
        + (loose.length ? S._groupHead(t("grp.none"), loose.map((e) => e.meter).filter(Boolean), null, null, loose.length) + rows(loose) : "");
    }
    if (S.v2) {
      const sug = groups.length ? [] : S._suggestedGroups();
      S._addTile("loads|+", t("set.tile.add.consumers"), t("s2.devSub"), uiIcon("plug", 18));
      S._addTile("switched|+", t("set.dv.addSwitch"), t("s2.swSub"), uiIcon("power", 18));
      if (!this.hasHp) S._addTile("loads|hp", t("set.dv.addHp"), t("s2.hpSub"), S.ctx.icon("heatpump"));
      if (ids.length) S._addTile("loads|*", t("set.groups"), sug.length ? t("s2.grpSug", { l: sug.map((g) => g.name).join(", ") }) : t("s2.grpSub"), uiIcon("tiles", 18));
      return html;
    }
    const btn = (tile, icon, text, primary) => `<button type="button" class="btn${primary ? " primary" : ""}" data-tile="${tile}" aria-haspopup="dialog">${icon ? uiIcon(icon, 18) : ""}${esc(text)}</button>`;
    return `${html}<div class="st-bar">${btn("loads|+", "plus", t("set.tile.add.consumers"), !all.length)}${btn("switched|+", "", t("set.dv.addSwitch"))}${this.hasHp ? "" : btn("loads|hp", "", t("set.dv.addHp"))}${ids.length ? btn("loads|*", "", t("set.groups")) : ""}</div>`;
  }

  // ---------- the order of the surplus ----------

  // What counts before the car first, then the car, then the rest: the way the surplus is handed out.
  order() {
    const d = this.d, sw = d.switched || [], before = (id) => !!d[`sw~before_car~${id}`];
    return [...sw.filter(before), ...(d.ev_power ? [""] : []), ...sw.filter((id) => !before(id))];
  }

  move(id, by) {
    const list = this.order(), i = list.indexOf(id), j = i + by, S = this.S;
    if (i < 0 || j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j], list[i]];
    const car = list.indexOf("");
    for (const [k, x] of list.entries()) if (x) S._set(this.F.sw("before_car", x).k, k < car ? true : null);
    S._set("switched", list.filter(Boolean));
  }

  orderShown() { return !!(this.d.switched?.length || (this.d.hp_boost && this.d.hp_sun)); }

  orderBody() {
    const { d, t, S } = this, list = this.order(), all = this.entries(), hp = d.hp_boost && d.hp_sun;
    const cars = [d.names?.[d.ev_power] || S._carDevice() || t("n.car"), ...(d.wb_list || []).map((id) => S._wbName(id))];
    const li = (n, icon, name, sub, cls = "", acts = "") => `<li class="${cls}"><em>${n}</em>${icon}<span>${esc(name)}<small>${esc(sub)}</small></span>${acts}</li>`;
    const btn = (id, name, by, off) => `<button type="button" class="ib" data-omove="${by}" data-id="${esc(id)}" aria-label="${esc(t(by < 0 ? "set.g.up" : "set.g.down", { n: name }))}"${off ? " disabled" : ""}>${uiIcon("chev", 18)}</button>`;
    return `<ol class="st-ord">${list.map((id, i) => {
      const e = id && all.find((x) => x.sw === id), name = id ? this.name(e) : t("set.sec.car"), w = id && d[`sw~power~${id}`];
      return li(i + 1, id ? this._icon(e) : uiIcon("car", 18), name, id ? (w ? this.num(w, "W") : t("set.tile.needPower")) : cars.join(", "), id ? "" : "car", list.length > 1 ? btn(id, name, -1, !i) + btn(id, name, 1, i === list.length - 1) : "");
    }).join("")}${hp ? li(list.length + 1, S.ctx.icon("heatpump"), t("set.dv.hpRaise"), t("set.dv.hpLast", { w: this.num(d.hp_power ?? 1000, "W") })) : ""}</ol>`;
  }

  // ---------- the dialog of a device ----------

  dialog(dlg) {
    const { S, t, d, F } = this, e = this.find(dlg.id), now = dlg.want || this.task(e), list = (d.consumers || []).includes(e.meter) ? "consumers" : "appliances";
    const swap = (l, id, tk, kind) => { const k = `swap~${l}~${id}`; F.FIELDS[k] = { k, tk, kind, swap: { list: l, id }, req: true, section: "loads" }; return S._field(F.FIELDS[k], S.errors[l]); };
    const fields = (fs) => fs.filter((f) => S._visible(f)).map((f) => S._field(f)).join("");
    const more = {
      only: () => "",
      sw: () => (e.sw ? swap("switched", e.sw, "swx_switch", "onoff") + fields(["power", "min_on", "min_off"].map((f) => F.sw(f, e.sw)))
        : S._field(F.FIELDS.dv_switch) + (dlg.miss ? `<span class="fnote warn" role="alert">${esc(t("set.dv.needSwitch"))}</span>` : "")),
      ap: () => fields(Object.keys(F.APX).map((f) => F.ap(f, e.meter))) + (this.green(e) ? `<span class="fnote warn">${esc(t("set.dv.noCo2Long"))}</span>` : "")
        + `<div class="f"><span class="fl"><span id="fn-dvflow">${esc(t("set.dv.flow"))}</span><button type="button" class="sw" role="switch" aria-checked="${list === "consumers"}" data-act="dv-flow" aria-labelledby="fn-dvflow"><i></i></button></span></div>`,
      hp: () => fields(HP_KEYS.map((k) => F.FIELDS[k])) + (dlg.miss && !this.hasHp ? `<span class="fnote warn" role="alert">${esc(t("set.dv.needContact"))}</span>` : ""),
    };
    const sub = `<div class="st-sub">${more[now]()}</div>`;
    const jobs = TASKS.filter((x) => x !== "hp" || e.hp || !this.hasHp).map((x) => `<button type="button" class="st-job" role="radio" data-job="${x}" aria-checked="${x === now}"><i></i><span><b>${esc(t(`set.dv.job.${x}`))}</b><small>${esc(t(`set.dv.jobText.${x}`))}</small></span></button>${x === now && x !== "only" ? sub : ""}`).join("");
    const name = e.id ? `<div class="f"><span class="fl">${esc(t("set.nameLabel"))}</span><label class="num nm"><input data-nm="${esc(e.id)}" value="${esc(d.names?.[e.id] || "")}" placeholder="${esc(S._name(e.id))}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.nameFor", { n: S._name(e.id) }))}"></label></div>` : "";
    if (!e.meter) {
      // Without a sensor there is nothing to measure: its task is all it has.
      const link = e.hp ? S._field(F.FIELDS.hp_device) : S._field(F.sw("sensor", e.sw)) + `<span class="fnote">${esc(t("set.dv.link"))}</span>`;
      return `${name}<p class="fc-n">${esc(t(`set.dv.jobText.${now}`))}</p>${more[now]()}${link}${e.id ? S._symField(e.id, "switched") : ""}`;
    }
    return name + swap(list, e.meter, "sensor", "power") + (list === "consumers" ? S._field(F.cm(e.meter)) : "")
      + `<h4>${esc(t("set.dv.what"))}</h4><div class="st-jobs" role="radiogroup" aria-label="${esc(t("set.dv.what"))}">${jobs}</div>`
      + (list === "consumers" ? S._groupField(e.meter) : "") + S._symField(e.meter, "consumers");
  }

  // Another task: what the old one was set to waits in the dialog, so going back brings it back.
  setTask(dlg, task) {
    const { S, d } = this, e = this.find(dlg.id), id = e.meter, was = (dlg.was ||= {});
    if (task === (dlg.want || this.task(e))) return;
    const list = (k, on) => S._set(k, on ? [...new Set([...(d[k] || []), id])] : (d[k] || []).filter((x) => x !== id));
    if (e.sw) { was.sw = [e.sw, (d.switched || []).indexOf(e.sw)]; S._set("switched", d.switched.filter((x) => x !== e.sw)); }
    if (e.ap) { was.ap = d.appliances.indexOf(id); list("appliances", false); if (task !== "ap") list("consumers", true); }
    if (e.hp || d.hp_device === id) { was.hp = Object.fromEntries(HP_KEYS.filter((k) => d[k] != null).map((k) => [k, d[k]])); for (const k of [...HP_KEYS, "hp_device"]) S._set(k, null); }
    dlg.want = null; dlg.miss = false;
    if (task === "ap") { const l = [...(d.appliances || [])]; l.splice(was.ap ?? l.length, 0, id); S._set("appliances", l); }
    if (task === "sw") { if (was.sw) { const l = [...(d.switched || [])]; l.splice(was.sw[1], 0, was.sw[0]); S._set("switched", l); } else dlg.want = "sw"; }
    if (task === "hp") { list("consumers", true); for (const [k, v] of Object.entries(was.hp || {})) S._set(k, v); S._set("hp_device", id); if (!this.hasHp) dlg.want = "hp"; }
  }

  pickSwitch(dlg, sw) {
    this.S._set("switched", [...(this.d.switched || []), sw]);
    this.S._set(this.F.sw("sensor", sw).k, this.find(dlg.id).meter);
    dlg.want = null; dlg.miss = false;
  }

  // Shown in the energy flow as a tile of its own, beside its start window.
  toggleFlow(dlg) {
    const id = this.find(dlg.id).meter, list = this.d.consumers || [];
    this.S._set("consumers", list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  }

  // A task was chosen, but not what it works with: the dialog stays open and says so.
  incomplete(dlg) { return dlg.want === "sw" || (dlg.want === "hp" && !this.hasHp) || (!dlg.id && !this.hasHp && HP_KEYS.some((k) => this.d[k] != null)); }

  remove(dlg) {
    const { S, d, F } = this, e = this.find(dlg.id), out = (k, id) => S._set(k, (d[k] || []).filter((x) => x !== id));
    for (const m of ["icons", "names"]) for (const id of [e.meter, e.sw]) if (id && d[m]?.[id]) { const x = { ...d[m] }; delete x[id]; S._set(m, Object.keys(x).length ? x : null); }
    if (e.meter) { out("consumers", e.meter); out("appliances", e.meter); S._set(F.cm(e.meter).k, null); S._assign([e.meter], null); for (const f of Object.keys(F.APX)) S._set(F.ap(f, e.meter).k, null); }
    if (e.sw) { out("switched", e.sw); for (const f of Object.keys(F.SWX)) S._set(F.sw(f, e.sw).k, null); }
    if (e.hp || (e.meter && d.hp_device === e.meter)) for (const k of [...HP_KEYS, "hp_device"]) S._set(k, null);
  }

  sum() {
    const n = this.entries(), k = n.filter((e) => this.task(e) !== "only").length;
    return n.length ? this.t("set.dv.sum", { n: n.length, k }) : "";
  }
}
