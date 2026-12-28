// The settings in the V2 design: what is set up stands in rows (symbol, name, source, value), what could still be
// added in a card of its own. Data, dialogs and saving are those of settings.js; with the classic design every
// method here leaves the work to it.

const q = new URL(import.meta.url).search;
const { SECTIONS, STORES, STORE_OF, wbKey } = await import(new URL(`./settings.js${q}`, import.meta.url));
const { esc, info, uiIcon } = await import(new URL(`./ui.js${q}`, import.meta.url));

// Every rule carries the design, so it wins over the ones for narrow windows in settings.js and devices.js.
const V = ":host([design=v2])";
export const SETTINGSV2_STYLE = `
${V} .stc{container-type:inline-size}
.s2{display:grid;gap:16px}.s2c{display:grid;gap:16px;align-content:start;min-width:0}
@container(min-width:760px){.s2:has(>.s2c+.s2c){grid-template-columns:minmax(0,3fr) minmax(0,2fr);align-items:start}}
${V} .set section.st-sec{padding:16px 20px 6px}
${V} .set .st-sech:not(:last-child){margin-bottom:4px}
${V} .set .st-sech h3{font-size:19px}
.s2ed{margin-left:auto;min-height:44px;margin-block:-10px;padding:0 0 0 10px;border:0;background:none;color:var(--accent);font:600 14px var(--sans);cursor:pointer}
${V} .set .st-rows,${V} .set .st-ord{border:0;border-radius:0;background:none;overflow:visible}
${V} .set .st-row{grid-template-columns:36px minmax(0,1fr) auto 18px;gap:2px 12px;min-height:60px;padding:9px 0;background:none;color:var(--ink);text-decoration:none}
${V} .set .st-row:hover .n b{color:var(--accent)}
${V} .set .st-row.bad{box-shadow:none}
${V} .set .st-row>svg:first-child,.s2i svg,${V} .set .st-auto>svg{box-sizing:border-box;width:36px;height:36px;padding:8px;border-radius:11px;background:color-mix(in srgb,var(--c) 15%,var(--surface));color:color-mix(in srgb,var(--c) 74%,var(--ink));grid-row:1/3;grid-column:1}
${V} .set .st-row>.n{grid-column:2;grid-row:1/3}${V} .set .st-row:has(>.m)>.n{grid-row:1;align-self:end}
${V} .set .st-row>.m{grid-column:2;grid-row:2;align-self:start;font-size:13px;line-height:1.4;overflow-wrap:anywhere}
${V} .set .st-row>.v{grid-column:3;grid-row:1/3;font-size:15px}
${V} .set .st-row>svg:last-child{grid-column:4;grid-row:1/3}
.set .st-row .n b{font-size:15px;font-weight:500;line-height:1.3}.set .st-row .n small{font-size:13px;line-height:1.4}
${V} .set .st-row .st-tag{display:inline;margin:0;padding:0;background:none;color:inherit;font-size:inherit;font-weight:inherit}
${V} .set .st-row .st-tag+.st-tag::before{content:", "}${V} .set .st-row .st-tag+small:not(:empty)::before{content:" · "}
${V} .set .st-row.s2p{--c:var(--mute)}${V} .set .st-row.s2p>svg:last-child{color:var(--accent)}
${V} .set .st-row.s2p{grid-template-columns:36px minmax(0,1fr) 18px}${V} .set .s2p>svg:last-child{grid-column:-2}
${V} .set .st-auto{gap:12px;min-height:60px;margin:0;padding:9px 0;border:0;border-radius:0;background:none}
.set .st-auto>span{font-size:15px;font-weight:500}${V} .set .st-auto+:is(.st-rows,.st-auto){border-top:1px solid var(--rule)}
${V} .set .st-auto small{font-size:13px;line-height:1.4}
${V} .set .st-ord li{padding:4px 0;gap:12px}
${V} .set .st-rows+.st-auto{border-top:1px solid var(--rule)}
.set .s2n{margin:6px 0 14px;font-size:14px;color:var(--mute)}
.set .s2d{margin:0}.set .s2d:first-child{border-top:0}.set .s2d>summary{min-height:44px;padding:0}
.set .s2d>summary.st-row{display:grid;list-style:none;font-weight:400;cursor:pointer}${V} .set .s2d>summary.st-row>svg:last-child{transform:none}${V} .set .s2d[open]>summary.st-row>svg:last-child{transform:rotate(180deg)}
.set .st-row.s2f{cursor:default}${V} .set .st-row.s2f:hover .n b{color:inherit}
${V} .set .st-wbbar{margin:0;padding:12px 0;border-top:1px solid var(--rule)}
/* The list on a phone: a symbol per page. */
.s2i{display:none}
${V}:host([compact]) .s2i{display:block;flex:none}.s2i svg{display:block}
${V}:host([compact]) .stn a>span:not(.sr){flex:1;min-width:0}
${V}:host([compact]) .stn a,${V}:host([compact]) .stn.index a.first{gap:12px}
${V}:host([compact]) .stn h3+a{border-top:0}
/* Appearance: one switch of full width per choice, its explanation behind an "i". */
.look.s2>.card{padding:16px 20px 6px}.look.s2 h3{margin:0;font-size:19px;letter-spacing:-.02em}
${V} .look.s2 .lookb{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,360px);gap:8px 16px;padding:12px 0}
${V} .look.s2 .lookb+.lookb{border-top:1px solid var(--rule)}
.look.s2 .lookb>p{display:none}
.look.s2 .ll{display:flex;align-items:center;gap:4px;font-size:15px;font-weight:500}.look.s2 .ll .info{--hit:-8px}
.look.s2 .seg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(max-content,1fr)}.look.s2 .seg button{justify-content:center;padding-inline:8px}
@container(max-width:560px){${V} .look.s2 .lookb{grid-template-columns:minmax(0,1fr)}}
/* Zeitarchiv: what is recorded at the left, what can be done beside it. */
.s2za:not([hidden]){display:contents}
${V}:host(:not([compact])) .stc:has(>.s2za:not([hidden]) .s2c+.s2c){grid-template-columns:minmax(0,3fr) minmax(0,2fr);grid-template-rows:auto 1fr;align-items:start}
${V}:host(:not([compact])) .stc:has(>.s2za .s2c+.s2c)>#sec-source{grid-column:2}${V}:host(:not([compact])) .s2za>.s2c:first-child:not(:only-child){grid-row:1/3}
@media(max-width:600px){${V} .set section.st-sec,.look.s2>.card{padding-inline:14px}}
@media(max-width:360px){${V} .set .st-row{gap:2px 9px}}
`;

// The symbol and colour of a page in the list.
const PAGE_ICONS = { grid: ["#grid", "grid"], sun: ["#roof", "pv"], balcony: ["#balcony", "pv"], forecast: ["sun", "pv"], tariff: ["euro", "grid"], car: ["car", "ev"], loads: ["plug", "ret"], notify: ["bell", "accent"], look: ["palette", "accent"], voice: ["chat", "accent"], archive: ["history", "accent"], integration: ["ext", "mute"], help: ["help", "mute"] };
// Sections whose groups are a card each; the others stand in one.
const SPLIT = ["car", "tariff", "notify"];

export const plusRow = (attrs, icon, name, sub) => `<button type="button" class="st-row s2p" ${attrs}>${icon}<span class="n"><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span>${uiIcon("plus", 18)}</button>`;

/** Lays the choices of the page "Appearance" out for the design in use; the elements and their handlers stay. */
export function arrangeLook(look, v2, t) {
  const all = (look._s2 ||= [...look.children]), [head, ...rows] = all, by = (k) => rows.find((x) => x.querySelector(`[data-${k}]`));
  const start = by("layout")?.querySelector(".ll");
  if (start) start.firstChild.nodeValue = t(v2 ? "s2.start" : "layout.title");
  look.className = v2 ? "look s2" : "card look";
  if (!v2) { look.replaceChildren(head, ...rows.filter((x) => !x.matches(".lookbg"))); return; }
  const card = (title, keys) => {
    const el = Object.assign(document.createElement("section"), { className: "card" });
    el.innerHTML = `<h3>${esc(title)}</h3>`;
    el.append(...keys.map(by).filter(Boolean));
    return el;
  };
  look.replaceChildren(card(t("s2.looks"), ["mode-look", "scheme", "bg", "look", "motion"]), card(t("layout.title"), ["design", "layout", "tlp"]),
    ...rows.filter((x) => x.matches(".lookview,.lookcar"))); // Classic's own choices, hidden with V2
  look.children[1].insertAdjacentHTML("beforeend", `<p class="s2n">${esc(t("s2.device"))}</p>`);
}

export const v2Settings = (Base) => class extends Base {
  get v2() { return this.ctx.v2(); }

  constructor(...a) {
    super(...a);
    this._plus = [];
    this._folds = new Set(); // which "Could be added" of one of several is open
    this.page.addEventListener("toggle", (e) => { const u = e.target.dataset?.u; if (u) this._folds[e.target.open ? "add" : "delete"](u); }, true);
  }

  // The design was switched: the same page in the other look.
  restyle() {
    this.archive.render();
    if (this.dlg) this.leave();
    this._renderPage();
  }

  _several(s) { return s.id === "car" ? !!this._draft.wb_list?.length : !!STORE_OF[s.id] && this._units(STORE_OF[s.id]).length > 0; }

  // ---------- a page ----------

  _cards(s) {
    if (!this.v2) return super._cards(s);
    this._plus = [];
    const t = this.t, html = super._cards(s), plus = this._plusHtml();
    this._plus = [];
    const rows = plus && `<div class="st-rows">${plus}</div>`;
    // Nothing set up yet: the page says so, and what can be added stands right there.
    if (!html) return `<div class="s2" id="s2-page"><div class="s2c"><section class="card st-sec s2m" style="--c:var(--${s.color})"><div class="st-sech">${this._headInfo(`<h3>${esc(t(`set.sec.${s.id}`))}</h3>`, t(`set.text.${s.id}`), t(`set.sec.${s.id}`))}</div><p class="s2n">${esc(t("s2.empty"))}</p>${rows}</section></div></div>`;
    return `<div class="s2" id="s2-page"><div class="s2c">${html}</div>${rows ? `<div class="s2c"><section class="card st-sec s2m" id="sec-more"><div class="st-sech"><h3>${esc(t("set.add"))}</h3></div>${rows}</section></div>` : ""}</div>`;
  }

  // What could be added: another PV system first, another storage or wallbox last.
  _plusHtml() { const at = (x) => (x.includes('data-tile="sun|+"') ? 0 : x.includes("data-act=") ? 2 : 1); return [...this._plus].sort((a, b) => at(a) - at(b)).join(""); }

  _withStores(s) {
    if (!this.v2) return super._withStores(s);
    const kind = STORE_OF[s.id], list = kind ? this._units(kind) : [], x = STORES[kind];
    if (!kind || (!list.length && !this._draft[x.main])) return this._section(s);
    const html = (!list.length || this._draft[x.main] ? this._section(s) : "") + list.map((id) => this._storeSection(s, id)).join("");
    if (list.length < x.max) this._plus.push(plusRow(`data-act="un-add" data-id="${kind}"`, kind === "bk" ? this.ctx.icon("balcony") : uiIcon("battery", 18), this.t(`set.${kind}.add`), this.t(`s2.${kind}Sub`)));
    return html;
  }

  _boxSections() {
    if (!this.v2) return super._boxSections();
    const list = this._draft.wb_list || [], html = list.map((id) => this._boxSection(id)).join("");
    if (this._draft.ev_power && list.length < 3) this._plus.push(plusRow('data-act="wb-add"', uiIcon("bolt", 18), this.t("s2.wbAdd"), this.t("s2.wbSub")));
    return html;
  }

  _rename(key, name) { return `<button type="button" class="s2ed" data-tile="${esc(key)}|name" aria-haspopup="dialog" aria-label="${esc(this.t("s2.renameOf", { n: name }))}">${esc(this.t("s2.rename"))}</button>`; }

  _section(s) {
    if (!this.v2 || this._several(s)) return super._section(s);
    const t = this.t, d = this.draft, kind = STORE_OF[s.id], main = kind ? d[STORES[kind].main] : "";
    const name = (main && d.names?.[main]) || t(s.id === "sun" ? "set.grp.sun" : `set.sec.${s.id}`);
    const card = (id, title, help, body, edit = "") => `<section class="card st-sec" id="${id}" style="--c:var(--${s.color})" aria-labelledby="sh-${id.slice(4)}"><div class="st-sech">${this._headInfo(`<h3 id="sh-${id.slice(4)}">${esc(title)}</h3>`, help, title)}${edit}</div>${body}</section>`;
    if (!SPLIT.includes(s.id)) {
      const body = this._sectionBody(s);
      return body && card(`sec-${s.id}`, name, t(`set.text.${s.id}`), body, main ? this._rename(s.id, name) : "");
    }
    const car = d.names?.[d.ev_power] || this._carDevice() || t("set.grp.car");
    return s.groups.map((g) => [g, this._groupRows(s, g)]).filter(([, x]) => x).map(([g, x], i) => {
      const title = g === "car" ? car : g === "own" ? name : t(`set.grp.${g}`);
      return card(i ? `sec-${s.id}-g-${g}` : `sec-${s.id}`, title, i ? this._maybe(`set.gtext.${s.id}.${g}`) || "" : s.id === "notify" ? "" : t(`set.text.${s.id}`), x, g === "car" ? this._rename("car", car) : "");
    }).join("");
  }

  _groupRows(s, g) {
    if (g === "fcsun") return this.forecast.rows();
    const html = s.tiles.filter((x) => !g || x.grp === g).map((x) => this._tile(s, x)).join("");
    if (g === "push") {
      const topics = this._pushTopics();
      return `<p class="s2n">${esc(this.t("set.text.notify"))}</p><div class="st-rows">${html}</div>${topics}${topics && `<p class="s2n">${esc(this.t("set.push.rest"))}</p>`}`;
    }
    return html && `<div class="st-rows">${html}${s.id === "tariff" && g === "own" ? this._prepayRow() : ""}</div>`;
  }

  // The payment to the supplier: entered in the window of the prepayment check, kept at once.
  _prepayRow() {
    const sub = this.ctx.prepay.words();
    return sub == null ? "" : `<button type="button" class="st-row" data-act="prepay" aria-haspopup="dialog">${uiIcon("card", 18)}<span class="n"><b>${esc(this.t("pp.title"))}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span><span class="v"></span>${uiIcon("chev", 18)}</button>`;
  }

  // The rows of a section, the automation first. One of several keeps what could be added inside its own card.
  _sectionBody(s) {
    if (!this.v2) return super._sectionBody(s);
    const t = this.t, own = this._several(s), page = this._plus;
    if (own) this._plus = [];
    let html = "";
    if (s.id === "loads") html = this._autos("devices", "heat_pump") + this.devices.body();
    else if (s.list) {
      html = (this.draft[s.list] || []).map((id) => this._deviceTile(s, id)).join("");
      if (html) html = `<div class="st-rows">${html}</div>`;
      this._addTile(`${s.id}|+`, t(html ? "s2.morePv" : `set.tile.add.${s.list}`), t("set.tile.pick"), this.ctx.icon("roof"));
    } else {
      const rows = (s.groups || [null]).map((g) => this._groupRows(s, g)).join("").replaceAll('</div><div class="st-rows">', "");
      html = rows && (s.id === "battery" ? this._autos("battery") : s.id === "balcony" ? this._autos("bank") : "") + rows;
    }
    if (own) {
      const u = this._wbCtx || s.id;
      // A new one starts with its first sensor, in plain sight.
      if (!html && this._plus.length) html = `<div class="st-rows">${this._plusHtml()}</div>`;
      else if (this._plus.length) html += `<details class="more s2d" data-u="${esc(u)}"${this._folds.has(u) ? " open" : ""}><summary>${esc(t("set.add"))} (${this._plus.length}) ${uiIcon("chev", 16)}</summary><div class="st-rows">${this._plusHtml()}</div></details>`;
      this._plus = page;
    }
    return html;
  }

  _orderCard() {
    if (!this.v2) return super._orderCard();
    if (!this.devices.orderShown()) return "";
    const t = this.t;
    return `<section class="card st-sec" id="sec-order" style="--c:var(--ret)" aria-labelledby="sh-order"><div class="st-sech">${this._headInfo(`<h3 id="sh-order">${esc(t("set.dv.order"))}</h3>`, t("set.dv.orderText"), t("set.dv.order"))}</div>${this.devices.orderBody()}</section>`;
  }

  _autos(...keys) {
    const html = super._autos(...keys);
    return this.v2 ? html.replaceAll('<div class="st-auto">', `<div class="st-auto" style="--c:var(--accent)">${uiIcon("power", 18)}`) : html;
  }

  _addTile(key, name, sub, icon) {
    if (!this.v2) return super._addTile(key, name, sub, icon);
    // Messages stay in their place, switched off or on.
    if (key.startsWith("notify|")) return this._row(key, icon, key === "notify|push" ? this.t("set.push.choose") : name, this.t("set.push.off"), "");
    this._plus.push(plusRow(`data-tile="${esc(key)}" aria-haspopup="dialog"`, icon || uiIcon("plus", 18), name, sub));
    return "";
  }

  _tileHtml(x) {
    if (!this.v2) return super._tileHtml(x);
    if (x.key === "notify|push" && !x.meta[0].match(/err|gap/)) return this._row(x.key, x.icon, x.r.val, x.meta[1], "");
    const { r, meta: [cls, meta] } = x, kind = { "st-err": "err", "st-gap": "gap" }[cls] || "";
    // The car's card carries its name already.
    const name = x.key === "car|car_soc" ? this.t("set.tile.car.car_soc") : x.name;
    // An id says nothing to a reader, and a text as value goes under the name; where something is wrong, only that counts.
    const sub = [r?.long && !kind ? r.val : "", meta === r?.id || (x.key === "source|source" && !kind) ? "" : meta].filter(Boolean).join(" · ");
    return this._row(x.key, x.icon, name, sub, r && !r.long && !(kind && r.id && !this.hass.states[r.id]) ? esc(r.val) : "", kind, r?.id);
  }

  _row(key, icon, name, sub, val, kind = "", id = "") {
    return `<button type="button" class="st-row${kind === "err" ? " bad" : ""}" data-tile="${esc(key)}" aria-haspopup="dialog">${icon}<span class="n"${id ? ` title="${esc(id)}"` : ""}><b>${esc(name)}</b>${sub ? `<small${kind ? ` class="${kind}"` : ""}>${esc(sub)}</small>` : ""}</span><span class="v">${val}</span>${uiIcon("chev", 18)}</button>`;
  }

  _deviceHtml(x) {
    return this.v2 ? this._row(x.key, x.icon, x.name, x.msg === x.id ? "" : x.msg, esc(x.val), x.bad ? "err" : x.gone ? "gap" : "", x.id) : super._deviceHtml(x);
  }

  // Of several: renaming is a button beside the others.
  _storeBody(s, id) {
    if (!this.v2) return super._storeBody(s, id);
    const kind = STORE_OF[s.id], main = this.draft[STORES[kind].main];
    return `${this._sectionBody(s)}<div class="st-wbbar">${main ? `<button type="button" class="btn" data-tile="${s.id}|name" aria-haspopup="dialog">${esc(this.t("s2.rename"))}</button>` : ""}<button type="button" class="btn st-rm" data-act="un-rm" data-id="${id}">${esc(this.t(`set.${kind}.remove`))}</button></div>`;
  }

  _nameInput(key, html) {
    return this.v2 ? `<button type="button" class="btn" data-tile="${esc(key)}|name" aria-haspopup="dialog">${esc(this.t("s2.rename"))}</button>` : super._nameInput(key, html);
  }

  // The suggested groups are offered where groups are made.
  _groupList() { return (this.v2 ? this._groupHint(this.draft.consumers || []) : "") + super._groupList(); }

  // ---------- the list of pages ----------

  _pageIcon(id) {
    if (!this.v2) return "";
    const [icon, c] = PAGE_ICONS[id];
    return `<em class="s2i" style="--c:var(--${c})" aria-hidden="true">${icon[0] === "#" ? this.ctx.icon(icon.slice(1)) : uiIcon(icon, 18)}</em>`;
  }

  // "Everything is set up" needs no line; what is missing does.
  _intro() { return this.v2 && this._admin ? super._intro().replace(/<p>.*<\/p>$/, "") : super._intro(); }

  // ---------- renaming ----------

  _target(key) { const r = super._target(key); return key.endsWith("|name") ? { ...r, rename: true } : r; }

  _renameBody({ s, wb }) {
    const t = this.t, d = this.draft;
    if (s.id === "car" && wb) return `<label class="num nm"><input data-wbname="${wb}" value="${esc(this._draft[wbKey(wb, "name")] || "")}" placeholder="${esc(t("set.wb.default", { n: this._draft.wb_list.indexOf(wb) + 2 }))}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t("set.wb.name"))}"></label>`;
    const id = s.id === "car" ? d.ev_power : d[STORES[STORE_OF[s.id]].main], ph = s.id === "car" ? this._carPh() : this._name((s.id === "balcony" && d.balcony_power) || id);
    return `<label class="num nm"><input data-nm="${esc(id)}" value="${esc(d.names?.[id] || "")}" placeholder="${esc(ph)}" maxlength="40" spellcheck="false" autocomplete="off" aria-label="${esc(t(s.id === "car" ? "set.f.ev_name" : "set.nameLabel"))}"></label><span class="fnote">${esc(t("s2.renameHint"))}</span>`;
  }

  _show(key) { super._show(key); if (this.dlg?.rename) this.modal.querySelector("input")?.focus(); }

  _key(e) {
    if (e.key === "Enter" && this.dlg?.rename && e.target.tagName === "INPUT" && !e.isComposing) { e.preventDefault(); this._shut(true); return; }
    super._key(e);
  }
};

/** The page "Zeitarchiv": first where something is missing, then what is recorded; the rest is folded away. */
export function archiveCards(A) {
  const t = A.ctx.t, d = A.data, groups = A._groups(), on = groups.some((g) => g.on), can = !["offline", "no_label"].includes(d.state);
  const panel = Object.values(A.ctx.hass().panels || {}).find((p) => /(^|_)zeitarchiv$/.test(p.url_path || ""));
  const card = (id, title, body, help = "") => `<section class="card st-sec" id="sec-za-${id}" aria-labelledby="sh-za-${id}"><div class="st-sech">${help ? `<div class="st-ht"><h3 id="sh-za-${id}">${esc(title)}</h3>${info(esc(help), t("set.help", { l: title }))}</div>` : `<h3 id="sh-za-${id}">${esc(title)}</h3>`}</div>${body}</section>`;
  const inner = (icon, name, sub, val, end) => `${uiIcon(icon, 18)}<span class="n"><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span><span class="v">${esc(val)}</span>${end}`;
  // Without a label there is nothing to choose here: the rows only tell.
  const row = (icon, c, g, val) => { const x = inner(icon, t(`za.g.${g.id}`), A._what(g).replace(/^./, (ch) => ch.toUpperCase()), val, can ? uiIcon("chev", 18) : ""); return can ? `<button type="button" class="st-row" style="--c:var(--${c})" data-za="choose" data-at="${g.id}" aria-haspopup="dialog">${x}</button>` : `<div class="st-row s2f" style="--c:var(--${c})">${x}</div>`; };
  const link = (href, icon, text) => `<a class="st-row" style="--c:var(--mute)" href="${esc(href)}">${inner(icon, text, "", "", uiIcon("chev", 18))}</a>`;
  const part = groups.filter((g) => g.on && g.miss.length), full = groups.filter((g) => g.on && !g.miss.length), off = groups.filter((g) => !g.on);
  const rows = (list) => `<div class="st-rows">${list.join("")}</div>`, names = off.map((g) => t(`za.g.${g.id}`));
  const left = d.state === "offline" ? "" : (part.length ? card("part", t("s2.zaPart"), rows(part.map((g) => row("warn", "warnc", g, t("za.of", { n: g.on, of: g.have.length }))))) : "")
    + (full.length ? card("on", t("s2.zaOn"), rows(full.map((g) => row("check", "ok", g, "")))) : "")
    + (off.length ? `<section class="card st-sec" id="sec-za-off"><details class="s2d"${on ? "" : " open"}><summary class="st-row" style="--c:var(--mute)">${inner("history", t("s2.zaOff"), names.length > 3 ? t("s2.andMore", { l: names.slice(0, 2).join(", "), n: names.length - 2 }) : names.join(", "), String(off.length), uiIcon("chev", 18))}</summary>${rows(off.map((g) => row("history", "mute", g, g.out === g.have.length ? t("za.out") : "")))}</details></section>` : "");
  const note = d.state === "offline" ? "za.offlineNote" : !groups.length ? "za.none" : d.state === "no_label" ? "za.noLabel" : "";
  const acts = [can && groups.length ? `<button type="button" class="st-row" style="--c:var(--accent)" data-za="choose" aria-haspopup="dialog">${inner("sliders", t(on ? "za.change" : "za.choose"), "", "", uiIcon("chev", 18))}</button>` : "",
    panel && d.state !== "offline" ? link(`/${panel.url_path}`, "ext", t("za.open")) : "", can ? "" : link("/config/integrations/integration/zeitarchiv", "gear", t("za.conf"))].join("");
  return `${left ? `<div class="s2c">${left}</div>` : ""}<div class="s2c">${card("acts", "Zeitarchiv", (note ? `<p class="s2n">${esc(t(note))}</p>` : "") + rows([acts]), t("za.text"))}</div>`;
}
