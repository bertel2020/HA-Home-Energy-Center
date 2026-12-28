// Shared building blocks of the panel and the settings page: escaping, icons, info popovers,
// a confirmation dialog and the base style every view uses.

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Stroke icons on a 24 grid, same weight as the energy icons in tile-map.js.
const UI_ICONS = {
  ext: '<path d="M14 5h5v5M19 5l-8 8M17 14v5H5V7h5"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.8 9.6a2.3 2.3 0 1 1 3.2 2.2c-.7.4-1 .8-1 1.6M12 16.4v.1"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.8-.8 1.8-1.8 0-.5-.2-.9-.5-1.2-.3-.3-.5-.8-.5-1.2 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4c0-4.4-4-8-9-8z"/><circle cx="7.5" cy="11.5" r="1.2"/><circle cx="10.5" cy="7.5" r="1.2"/><circle cx="15.5" cy="8.5" r="1.2"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  car: '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5v.5"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  // Menu icons in the drawing style of the Zeitarchiv app's top bar.
  now: '<path d="M13 2 4 14h7l-2 8 11-12h-8z"/>',
  plan: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>',
  balance: '<path d="M5 20v-8M12 20V6M19 20v-5"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  more: '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
  chev: '<path d="m6 9 6 6 6-6"/>',
  thermo: '<path d="M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0Z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  pen: '<path d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  minus: '<path d="M6 12h12"/>',
  bag: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M9 8V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V8M9 12v4M15 12v4"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  tiles: '<rect x="3" y="4" width="6" height="5" rx="1.5"/><rect x="3" y="15" width="6" height="5" rx="1.5"/><circle cx="17" cy="12" r="4"/><path d="M9 6.5c3 0 3 5.5 4 5.5M9 17.5c3 0 3-5.5 4-5.5"/>',
  ribbons: '<path d="M3 7h5c5 0 5 5 10 5M3 17h5c5 0 5-5 10-5M18 7v10"/>',
  list: '<path d="M4 6h10M4 12h16M4 18h7"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  motion: '<path d="M3 12h3l3-7 4 14 3-7h5"/>',
  tip: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2v.1h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  power: '<path d="M12 3v9"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  gauge: '<path d="M5 19a9 9 0 1 1 14 0"/><path d="m12 14 4-5"/><circle cx="12" cy="14" r="1"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  leaf: '<path d="M5 19c0-8 5-13 15-14-1 10-6 15-14 15"/><path d="M5 19c3-4 6-6 9-8"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 2h14v-4"/>',
  bug: '<rect x="8" y="8" width="8" height="12" rx="4"/><path d="M9.5 8a2.5 2.5 0 0 1 5 0M8 12H4M20 12h-4M8 16l-3 2M16 16l3 2M8 9.500 5 7M16 9.500 19 7"/>',
  star: '<path d="m12 3.500 2.600 5.400 5.900.800-4.300 4.100 1 5.900L12 16.900l-5.200 2.800 1-5.900L3.500 9.700l5.900-.800z"/>',
  cup: '<path d="M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 10h1.500a2.500 2.500 0 0 1 0 5H17M8 3v3M12.500 3v3"/>',
  heart: '<path d="M12 20s-8-4.800-8-10.500A4.500 4.500 0 0 1 12 6.700a4.500 4.500 0 0 1 8 2.800C20 15.200 12 20 12 20z"/>',
  card: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/>',
  road: '<path d="M8 3 4 21M16 3l4 18M12 4v3M12 10.5v3M12 17v3"/>',
  euro: '<path d="M17.5 6.5A7 7 0 1 0 17.5 17.5M4 10h9M4 14h9"/>',
  warn: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17v.5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  expand: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  shrink: '<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>',
  inf: '<path d="M7 9a3 3 0 1 0 0 6c3 0 7-6 10-6a3 3 0 1 1 0 6c-3 0-7-6-10-6z"/>',
  once: '<path d="M10.5 7.5 13 6v12"/><path d="M10.5 18h5"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  level: '<rect x="7" y="5" width="10" height="16" rx="2"/><path d="M10.5 2h3M10.5 17.5h3M10.5 13.5h3"/>',
  phases: '<path d="M3 6c3-3.5 6-3.5 9 0s6 3.5 9 0M3 12c3-3.5 6-3.5 9 0s6 3.5 9 0M3 18c3-3.5 6-3.5 9 0s6 3.5 9 0"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  battery: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 11v2M7 10v4M11 10v4"/>',
};
export const uiIcon = (k, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${UI_ICONS[k] || ""}</svg>`;

// Stable id from the content, so re-rendering the same text yields the same markup.
const hash = (t) => { let h = 5381; for (let i = 0; i < t.length; i++) h = (h * 33) ^ t.charCodeAt(i); return (h >>> 0).toString(36); };
// A small "i" button whose text only shows on demand (popover, closes on outside click or Esc).
export const info = (text, label = "i") => {
  const id = `pop-${hash(label + text)}`;
  return `<button type="button" class="info" popovertarget="${id}" aria-label="${esc(label)}">${uiIcon("info", 17)}</button><div popover id="${id}" class="pop" role="tooltip">${text}</div>`;
};

// Popovers live in the top layer: place them next to the button that opened them.
export function wirePopovers(root, signal) {
  root.addEventListener("click", (e) => {
    const b = e.target.closest("[popovertarget]");
    if (!b) return;
    const pop = root.getElementById(b.getAttribute("popovertarget"));
    if (!pop) return;
    requestAnimationFrame(() => {
      if (!pop.matches(":popover-open")) return;
      const r = b.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
      const left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2));
      const below = r.bottom + 8 + h < innerHeight;
      pop.style.left = `${left}px`;
      pop.style.top = `${below ? r.bottom + 8 : Math.max(8, r.top - h - 8)}px`;
    });
  }, { signal });
}

// Modal yes/no question with the platform <dialog>: focus trap, Esc and focus return come built in.
export function ask(root, title, text, { ok = "OK", cancel = "Cancel" } = {}) {
  return new Promise((resolve) => {
    const d = document.createElement("dialog");
    d.className = "ask";
    d.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ""}<div class="row"><button value="no" class="btn">${esc(cancel)}</button><button value="yes" class="btn primary" autofocus>${esc(ok)}</button></div></form>`;
    root.appendChild(d);
    // Answer on submit/cancel right away instead of waiting for the asynchronous close event.
    let fin = false;
    const done = (yes) => { if (fin) return; fin = true; resolve(yes); if (d.open) d.close(); d.remove(); };
    d.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); done(e.submitter?.value === "yes"); });
    d.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
    d.addEventListener("close", () => done(d.returnValue === "yes"));
    d.showModal();
  });
}

// Base look: Zeitarchiv palette (green-tinted neutrals, teal accent); energy colours follow HA.
export const BASE_STYLE = `
:host{display:block;min-height:100vh;
  --page:#F5F6F1;--surface:#FFFFFF;--surface-alt:#EEF1E9;--rule:#E1E6DB;--rule-strong:#CDD5C4;
  --ink:#131C17;--mute:#4B584E;--faint:#677064;--accent:#0C6B5D;--accent-ink:#fff;--accent-soft:#E1F1EC;
  --warnc:#84681D;--warn-soft:#F5EDD3;--ok:#2E7D46;--danger:#A23B36;--danger-soft:#F8E3E1;
  --shadow:0 1px 2px rgba(19,28,23,.06),0 1px 1px rgba(19,28,23,.04);--lift:0 6px 16px -6px rgba(19,28,23,.16),0 2px 6px rgba(19,28,23,.05);
  --sans:'IBM Plex Sans',system-ui,sans-serif;
  --pv:var(--ec-solar-color,#f2b705);--pv2:#C9702A;--pv3:#7A8F3A;--pvx:#9AA396;--grid:var(--energy-grid-consumption-color,#488fc2);--ret:var(--ec-return-color,#c2417a);
  --use:var(--ec-consumer-color,#D2604A);--gl:0%;--bkw:var(--ec-balcony-color,#f57c00);--bat:var(--ec-battery-color,#1fa89a);--bat-in:var(--bat);--bat-load:color-mix(in srgb,var(--bat) 45%,var(--surface));--ev:var(--ec-ev-color,#43a047);--dev:var(--ec-appliance-color,#7e57c2);
  --ev-ink:color-mix(in srgb,var(--ev) 62%,var(--ink));
  --bg:var(--page);--idle:color-mix(in srgb,var(--mute) 45%,var(--bg));--r:14px;--ln-dim:.2;
  background:var(--page);color:var(--ink);font-family:var(--sans);-webkit-font-smoothing:antialiased}
:host([dark]){
  --page:#0E1512;--surface:#171F1B;--surface-alt:#1E2822;--rule:#2A362F;--rule-strong:#3A483E;
  --ink:#E8ECE4;--mute:#9FAC9B;--faint:#8D998F;--accent:#4FC3AE;--accent-ink:#0E1512;--accent-soft:#173430;
  --warnc:#D4B65E;--warn-soft:#332B14;--ok:#6FCB88;--danger:#E28A85;--danger-soft:#3A1E1C;--ret:var(--ec-return-color,#e07aa8);
  --ln-dim:.34;--shadow:0 1px 2px rgba(0,0,0,.35);--lift:0 8px 20px -6px rgba(0,0,0,.6),0 2px 6px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.045);
  --use:var(--ec-consumer-color,#F08A73);--gl:22%;--dev:var(--ec-appliance-color,#a68ae0);color-scheme:dark}
/* The other two colour schemes of the Zeitarchiv app, so both read as one family whichever is picked.
   "home_assistant" follows HA's core tokens, "modern" is cool slate with cobalt. The energy colours stay. */
:host([scheme=home_assistant]:not([dark])){
  --page:#F3F3F3;--surface:#FFFFFF;--surface-alt:#F3F3F3;--rule:#E6E6E6;--rule-strong:#CCCCCC;
  --ink:#202020;--mute:#5E5E5E;--faint:#6F6F6F;--accent:#006787;--accent-ink:#fff;--accent-soft:#DFF3FC;
  --warnc:#946200;--warn-soft:#FFF4E0;--ok:#2E7D32;--danger:#B30532;--danger-soft:#FFF0EF;
  --shadow:0 1px 2px rgba(20,20,20,.08),0 1px 1px rgba(20,20,20,.04)}
:host([scheme=home_assistant][dark]){
  --page:#141414;--surface:#202020;--surface-alt:#363636;--rule:#4A4A4A;--rule-strong:#5E5E5E;
  --ink:#F3F3F3;--mute:#CCCCCC;--faint:#9E9E9E;--accent:#37C8FD;--accent-ink:#141414;--accent-soft:#002E3E;
  --warnc:#FFD166;--warn-soft:#4A2E00;--ok:#66BB6A;--danger:#FD8F90;--danger-soft:#3E0913;--shadow:0 1px 2px rgba(0,0,0,.4)}
:host([scheme=home_assistant][hamode]:not([dark])){
  --page:var(--primary-background-color,#F3F3F3);--surface:var(--card-background-color,var(--ha-card-background,#FFFFFF));
  --surface-alt:var(--secondary-background-color,#F3F3F3);--rule:var(--divider-color,#E6E6E6);
  --ink:var(--primary-text-color,#202020);--mute:var(--secondary-text-color,#5E5E5E);--accent:var(--primary-color,#006787);
  --accent-ink:var(--text-primary-color,#fff);--accent-soft:color-mix(in srgb,var(--accent) 14%,var(--surface));
  --ok:var(--success-color,#2E7D32);--danger:var(--error-color,#B30532);--r:var(--ha-card-border-radius,14px);
  --sans:var(--ha-font-family-body,var(--mdc-typography-font-family,Roboto,system-ui,sans-serif))}
:host([scheme=home_assistant][hamode][dark]){
  --page:var(--primary-background-color,#141414);--surface:var(--card-background-color,var(--ha-card-background,#202020));
  --surface-alt:var(--secondary-background-color,#363636);--rule:var(--divider-color,#4A4A4A);
  --ink:var(--primary-text-color,#F3F3F3);--mute:var(--secondary-text-color,#CCCCCC);--accent:var(--primary-color,#37C8FD);
  --accent-ink:var(--text-primary-color,#141414);--accent-soft:color-mix(in srgb,var(--accent) 18%,var(--surface));
  --ok:var(--success-color,#66BB6A);--danger:var(--error-color,#FD8F90);--r:var(--ha-card-border-radius,14px);
  --sans:var(--ha-font-family-body,var(--mdc-typography-font-family,Roboto,system-ui,sans-serif))}
:host([scheme=modern]:not([dark])){
  --page:#F6F7FB;--surface:#FFFFFF;--surface-alt:#EEF1F6;--rule:#D9DEE8;--rule-strong:#C4CBD8;
  --ink:#172033;--mute:#545F74;--faint:#656E81;--accent:#3157C8;--accent-ink:#fff;--accent-soft:#E9EEFF;
  --warnc:#A06200;--warn-soft:#FFF4D6;--ok:#1F8A54;--danger:#C83737;--danger-soft:#FCE8E8;
  --shadow:0 1px 2px rgba(23,32,51,.07),0 3px 10px rgba(23,32,51,.04);--lift:0 6px 16px -6px rgba(23,32,51,.16),0 2px 6px rgba(23,32,51,.05)}
:host([scheme=modern][dark]){
  --page:#0F1218;--surface:#171C25;--surface-alt:#222936;--rule:#303949;--rule-strong:#465166;
  --ink:#F3F6FB;--mute:#B3BDCC;--faint:#8590A2;--accent:#7EA1FF;--accent-ink:#0F1218;--accent-soft:#233463;
  --warnc:#E6A15A;--warn-soft:#3C2C18;--ok:#5FCB89;--danger:#F07A7A;--danger-soft:#401F25;--shadow:0 1px 2px rgba(0,0,0,.38)}
*{box-sizing:border-box}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
/* Cards: a visible edge and a tight shadow, so they stand off the page in every colour scheme */
:host{--card-line:color-mix(in srgb,var(--ink) 11%,var(--surface));--card-shadow:0 1px 2px color-mix(in srgb,var(--ink) 6%,transparent),0 3px 10px -4px color-mix(in srgb,var(--ink) 10%,transparent)}
:host([dark]){--card-line:color-mix(in srgb,var(--ink) 12%,var(--surface));--card-shadow:0 1px 2px rgba(0,0,0,.4),0 4px 12px -6px rgba(0,0,0,.5)}
.card{--bg:var(--surface);background:var(--bg);border:1px solid var(--card-line);border-radius:var(--r);box-shadow:var(--card-shadow);padding:16px 18px;min-width:0}
.chead{display:flex;align-items:center;gap:8px;min-height:36px;margin:0 0 8px}
.chead h3{flex:1;margin:0;font-size:16px;font-weight:600;min-width:0}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;font:inherit;font-size:14px;font-weight:600;min-height:36px;padding:0 14px;border-radius:10px;border:1px solid var(--rule-strong);background:var(--surface);color:var(--ink);cursor:pointer;white-space:nowrap}
.btn:hover{background:var(--surface-alt)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.btn.primary:hover{filter:brightness(1.08)}
.btn:disabled{opacity:.5;cursor:default}
.btn.ghost{border-color:transparent;background:transparent;color:var(--accent)}
.ib{flex:none;display:grid;place-items:center;width:36px;height:36px;border-radius:10px;border:0;background:transparent;color:var(--mute);cursor:pointer}
.ib:hover{background:var(--surface-alt);color:var(--ink)}
.ib[aria-pressed=true]{background:var(--accent-soft);color:var(--accent)}
.info{display:inline-grid;place-items:center;width:28px;height:28px;margin:-4px 0;padding:0;border:0;border-radius:50%;background:transparent;color:var(--faint);cursor:pointer;vertical-align:middle}
.info:hover{color:var(--accent);background:var(--surface-alt)}
.pop{position:fixed;inset:auto;margin:0;max-width:min(340px,calc(100vw - 16px));padding:10px 12px;border:1px solid var(--rule-strong);border-radius:10px;background:var(--surface);color:var(--mute);font:14px/1.5 var(--sans);box-shadow:var(--lift)}
.pop strong{color:var(--ink)}
.seg{display:inline-flex;gap:2px;padding:3px;background:var(--surface-alt);border:1px solid var(--rule);border-radius:11px;max-width:100%;overflow-x:auto;scrollbar-width:none}
.seg button{display:inline-flex;align-items:center;gap:6px;font:inherit;font-size:14px;min-height:32px;padding:0 12px;border:0;border-radius:8px;background:transparent;color:var(--mute);cursor:pointer;white-space:nowrap}
.seg button:hover{color:var(--ink)}
.seg button[aria-pressed=true],.seg button[aria-selected=true]{background:var(--surface);color:var(--ink);font-weight:600;box-shadow:var(--shadow)}
.seg button:disabled{cursor:default}
.seg.icons button{padding:0 9px}
dialog.ask{border:1px solid var(--rule-strong);border-radius:16px;background:var(--surface);color:var(--ink);padding:20px;max-width:min(420px,calc(100vw - 32px));box-shadow:var(--lift)}
dialog.ask::backdrop{background:rgba(0,0,0,.35)}
dialog.ask h3{margin:0 0 6px;font-size:18px}dialog.ask p{margin:0 0 4px;color:var(--mute)}
dialog.ask .row{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}
.toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);width:max-content;max-width:calc(100% - 24px);box-sizing:border-box;z-index:20;display:flex;align-items:center;gap:8px;padding:10px 16px;border-radius:12px;background:var(--ink);color:var(--page);font-size:14px;box-shadow:var(--lift);animation:toast .25s}
.toast.bad{background:var(--danger-soft);color:var(--danger);border:1px solid var(--danger)}
@keyframes toast{from{opacity:0;transform:translate(-50%,8px)}}
@media(prefers-reduced-motion:reduce){.toast{animation:none}}
`;

// Update `el` to match `html` in place: nodes that stay keep focus, listeners, scroll and open
// popovers, so live values can tick every second without breaking clicks or keyboard use.
export function morph(el, html) {
  const t = document.createElement("template");
  t.innerHTML = html;
  syncChildren(el, t.content);
}

function syncChildren(from, to) {
  const a = [...from.childNodes], b = [...to.childNodes];
  b.forEach((nb, i) => {
    const na = a[i];
    if (!na) { from.appendChild(nb); return; }
    if (na.nodeType !== nb.nodeType || na.nodeName !== nb.nodeName) { from.replaceChild(nb, na); return; }
    if (na.nodeType === 3 || na.nodeType === 8) { if (na.nodeValue !== nb.nodeValue) na.nodeValue = nb.nodeValue; return; }
    syncAttrs(na, nb);
    syncChildren(na, nb);
  });
  for (let i = b.length; i < a.length; i++) a[i].remove();
}

function syncAttrs(a, b) {
  // Popovers are placed with inline styles; a <details> keeps the state the user gave it.
  const keep = (n) => (n === "style" && a.hasAttribute("popover")) || (n === "open" && a.tagName === "DETAILS");
  const form = FORM[a.tagName], was = form && form(a, true), next = form && form(b, true);
  for (const { name } of [...a.attributes]) if (!b.hasAttribute(name) && !keep(name)) a.removeAttribute(name);
  for (const { name, value } of [...b.attributes]) if (a.getAttribute(name) !== value && !keep(name)) a.setAttribute(name, value);
  // Once a field was used its attributes no longer move it: a new value is set as such, but never
  // over what is being typed.
  if (!form || was === next) return;
  if (a.tagName === "OPTION") { if (next) a.selected = true; return; }
  const now = form(a), typing = typeof now === "string" && now !== was && a.getRootNode().activeElement === a;
  if (typing || now === next) return;
  if (typeof next === "boolean") a.checked = next; else a.value = next;
}

// The value a field was rendered with (attr), or has now.
const FORM = {
  INPUT: (n, attr) => (n.type === "checkbox" || n.type === "radio" ? (attr ? n.defaultChecked : n.checked) : attr ? n.defaultValue : n.value),
  OPTION: (n, attr) => (attr ? n.defaultSelected : n.selected),
};

// The home batteries ("bat") and balcony storages ("bal"), the first one of each under that key, a further
// one with its id behind it: "bal~bk2".
export const isStore = (k) => /^ba[tl](~|$)/.test(k || "");

// Every storage of a payload (or of an hour of the timeline in its shape): {k, kind, id, b: its source,
// charge, discharge, dc: from its own modules, soc: its level in an hour, many: one of several of its kind}.
export function storesOf(d) {
  const s = d?.snapshot || {}, src = d?.sources || {}, out = [];
  const net = (a, b) => (a - b < 0.5 ? 0 : a - b); // both together minus one: no leftovers of rounding
  const bc = s.bank_charge ?? 0, bd = s.bank_discharge ?? 0;
  for (const [kind, list, one, key, flow] of [
    ["bal", src.balconies, src.balcony, "bank_soc", { charge: bc, discharge: bd, dc: s.bank_dc || 0 }],
    ["bat", src.batteries, src.battery, "battery_soc", { charge: net(s.battery_charge ?? 0, bc), discharge: net(s.battery_discharge ?? 0, bd), dc: 0 }],
  ]) {
    const all = list || (one ? [one] : []);
    for (const b of all) {
      const id = b.store || "", f = s.flows ? s.flows[id || (kind === "bal" ? "balcony" : "battery")] || { charge: 0, discharge: 0, dc: 0 } : id ? { charge: 0, discharge: 0, dc: 0 } : flow;
      out.push({ k: id ? `${kind}~${id}` : kind, kind, id, b, ...f, soc: id ? (e) => e.store_socs?.[id] ?? null : (e) => e[key], many: all.length > 1 });
    }
  }
  return out;
}

// Where only further ones are left, they stand in for the first: whether there is any is asked of these.
export function firstStores(msg) {
  const src = msg?.sources;
  if (src) { src.balcony ||= src.balconies?.[0] ?? null; src.battery ||= src.batteries?.[0] ?? null; }
}
