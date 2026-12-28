// Settings page "Voice assistant": what the house answers, with its answers of now, and the switch.
// It applies at once, so it is not part of the settings that wait to be saved.

const q = new URL(import.meta.url).search;
const [{ esc, uiIcon, morph }, { icon, guessIcon }, { getLang }] = await Promise.all(["ui", "tile-map", "i18n"].map((m) => import(new URL(`./${m}.js${q}`, import.meta.url))));

const ICONS = { now: "washer", power: "house", top: "plug", battery: "bat", car: "car", sun: "sun" };
// The symbol of a question; an appliance has its own.
export const askIcon = (x, size = 20) => (["cost", "why"].includes(x.key) ? uiIcon("euro", size) : icon(x.key === "start" ? guessIcon(x.icon, x.name) : ICONS[x.key]));
export const askList = (hass) => hass.callWS({ type: "home_energy_center/questions", lang: getLang() });

export const VOICE_STYLE = `
.vql{list-style:none;margin:6px 0 0;padding:0}.vql li{display:flex;gap:12px;align-items:flex-start;padding:11px 0;border-top:1px solid var(--rule)}.vql li:first-child{border-top:0}
.vql .i{flex:none;display:grid;place-items:center;width:36px;height:36px;border-radius:11px;background:color-mix(in srgb,var(--use) 15%,var(--surface));color:color-mix(in srgb,var(--use) 72%,var(--ink))}.vql .i svg{width:20px;height:20px}
.vql b,.vql small{display:block}.vql b{font-size:15px;font-weight:500;line-height:1.35}.vql small{margin-top:2px;font-size:13.5px;line-height:1.45;color:var(--mute);text-wrap:pretty}
.set .st-sec .vno{margin:0 0 12px;font-size:14px;line-height:1.5;color:var(--mute)}.set .st-sec .vno.foot{margin:0;padding:14px 0 12px;border-top:1px solid var(--rule)}
.vfa{display:flex;justify-content:space-between;gap:14px;padding:13px 0;border-top:1px solid var(--rule);font-size:15px}.vfa span{color:var(--mute)}.vfa b{font-weight:500;text-align:right}
`;

export class VoiceCard {
  constructor(ctx) {
    this.ctx = ctx;
    this.data = null; // null: not loaded; {error}: that failed
    this.el = document.createElement("div");
    this.el.className = "s2";
    this.el.addEventListener("click", (e) => { if (e.target.closest("[data-voice]")) this._switch(); else if (e.target.closest("[data-again]")) this.load(); });
  }

  // One line for the list of settings pages.
  get summary() {
    const d = this.data, t = this.ctx.t;
    return !d?.list ? "" : !d.on ? t("voice.off") : t("voice.sum", { n: d.list.length });
  }

  async load() {
    try {
      this.data = await askList(this.ctx.hass());
      this.at = this.ctx.time();
    } catch (err) {
      this.data = { error: err?.message || String(err) };
    }
    this.render();
  }

  async _switch() {
    if (this.busy) return;
    this.busy = true;
    const on = !this.data.on;
    try {
      await this.ctx.hass().callWS({ type: "home_energy_center/questions/set", on });
      this.data.on = on;
    } catch (err) {
      this.ctx.toast(this.ctx.t("voice.fail", { e: err?.message || err }), true);
    }
    this.busy = false;
    this.render();
    this.ctx.changed();
  }

  render() {
    const t = this.ctx.t, d = this.data;
    const card = (id, title, body) => `<section class="card st-sec" style="--c:var(--accent)" aria-labelledby="sh-${id}"><div class="st-sech"><h3 id="sh-${id}">${esc(title)}</h3></div>${body}</section>`;
    const p = (text, cls = "") => `<p class="vno${cls}">${esc(text)}</p>`;
    if (!d || d.error) {
      morph(this.el, card("vq", t("voice.can"), d ? p(t("voice.loadFail", { e: d.error })) + `<p class="vno"><button type="button" class="btn" data-again>${esc(t("voice.again"))}</button></p>` : p(t("voice.loading"))));
      return;
    }
    const few = !["start", "battery", "car", "sun"].some((k) => d.list.some((x) => x.key === k));
    const list = d.list.map((x) => `<li><span class="i" aria-hidden="true">${askIcon(x)}</span><span><b>${esc(t("voice.quote", { q: x.q }))}</b>${d.on ? `<small>${esc(x.a)}</small>` : ""}</span></li>`).join("");
    const admin = !!this.ctx.hass()?.user?.is_admin;
    const state = admin ? `<button type="button" class="sw" role="switch" aria-checked="${d.on}" data-voice aria-labelledby="vsw"><i></i></button>` : `<b>${esc(t(d.on ? "voice.on" : "voice.off"))}</b>`;
    morph(this.el, `<div class="s2c">${card("vq", t("voice.can"), p(!d.list.length ? t("voice.none") : d.on ? t("voice.asOf", { time: this.at }) : t("voice.isOff")) + (list && `<ul class="vql">${list}</ul>`) + (few ? p(t("voice.more"), " foot") : ""))}</div>`
      + `<div class="s2c">${card("vs", t("set.page.voice"), `<div class="st-auto"><span id="vsw">${esc(t("voice.answer"))}<small>${esc(t("voice.over"))}</small></span>${state}</div>`
        + (d.ready ? "" : p(t("voice.noAssist"), " foot"))
        + `<div class="vfa"><span>${esc(t("voice.lang"))}</span><b>${esc(t("voice.langs"))}</b></div>` + p(t("voice.note"), " foot"))}</div>`);
  }
}
