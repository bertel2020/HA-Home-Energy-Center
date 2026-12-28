// The background of the V2 design. The energy flow stands on the page itself, without a card around the
// cards; the page is a shade darker, so the cards stand off. On this device the page "Now" can also take
// the colour of the source that feeds the house most.
export const BACKDROP_KEY = "home-energy-center-backdrop"; // "plain" (also when nothing is stored) or "source"
export const BACKDROPS = ["plain", "source"];

// @property does not work inside a shadow root, so the colour that fades is registered for the document.
try { CSS.registerProperty({ name: "--ec-tint", syntax: "<color>", inherits: true, initialValue: "transparent" }); } catch { /* already registered or unsupported */ }

export const backdrop = () => (localStorage.getItem(BACKDROP_KEY) === "source" ? "source" : "plain");

/** What feeds the house most: "pv", "bat" or "grid", "" when nobody can say. Two that are about equal do not take turns. */
export function mainSource(s, was = "") {
  if (!s || s.house == null || s.estimated) return "";
  const w = { pv: s.pv_to_house || 0, bat: s.battery_to_house || 0, grid: s.grid_to_house || 0 };
  const all = w.pv + w.bat + w.grid, top = Object.keys(w).reduce((a, k) => (w[k] > w[a] ? k : a));
  if (all <= 0) return "";
  return was && w[was] > 0 && w[top] - w[was] < all * 0.1 ? was : top;
}

/** Puts the colour on the page "Now", or takes it away; s is the moment shown, left out when only the page changed. */
export function applyBackdrop(P, s) {
  if (s !== undefined) P._bdSource = mainSource(s, P._bdSource);
  const on = P._vx && backdrop() === "source" && P._tab === "" && !P._tiles() ? P._bdSource : "";
  if (on) P.setAttribute("source", on);
  else P.removeAttribute("source");
}

const F = ":host([design]) .card.flow";
export const BACKDROP_STYLE = `
:host(:not([scheme])){--page:#e9efef}:host([dark]:not([scheme])){--page:#0a1216}
:host([scheme=modern]:not([dark])){--page:#eef1f7;--faint:#5e677a}:host([scheme=modern][dark]){--page:#0c0f15}
:host([scheme=home_assistant]:not([dark],[hamode])){--page:#eee;--faint:#666}:host([scheme=home_assistant][dark]:not([hamode])){--page:#101010}
${F}{--px:22px;--bg:var(--page);background:none;border-color:transparent;padding:14px var(--px) 0}
${F}.nwn1{--px:16px;padding-top:12px}
${F}:not(.nwn1) .fhead{margin-inline:calc(2px - var(--px))}
${F} #tl{margin:22px calc(-1px - var(--px)) 0;padding:16px var(--px) 14px;border:1px solid var(--rule);border-radius:var(--r);background:var(--surface)}
${F} #tlinfo{left:var(--px);bottom:14px}${F} .tl.vlow #tlinfo{bottom:8px}
${F} .nwl{background:none}${F} .nwn.off{background:var(--surface);box-shadow:inset 0 0 0 1px var(--rule)}
${F} .nwp .tk{stroke:color-mix(in srgb,var(--ink) 10%,transparent)}${F} .tm .hub .track{border-color:color-mix(in srgb,var(--ink) 10%,transparent)}
${F} .tm .chip{background:var(--surface)}
/* A switch that stands on the page, not in a card: white, with the chosen part in the soft accent. */
.per :is(.view,.seg){background:var(--surface)}.per :is(.view,.seg) button[aria-pressed=true]{background:var(--accent-soft);box-shadow:none}
/* The colour of the source: from the top of the page down to the timeline. */
:host{transition:--ec-tint .8s}
:host([source]){--tint-a:15%;background:linear-gradient(to bottom,color-mix(in srgb,var(--ec-tint) var(--tint-a),#fff),var(--page) 640px) no-repeat,var(--page)}
:host([source][dark]){background:linear-gradient(to bottom,color-mix(in srgb,var(--ec-tint) var(--tint-a),var(--page)),var(--page) 640px) no-repeat,var(--page)}
:host([source=pv]){--ec-tint:var(--pv)}:host([source=bat]){--ec-tint:var(--bat)}:host([source=grid]){--ec-tint:var(--grid)}
:host([source]) .card.flow{--faint:var(--mute)}
@media(prefers-reduced-motion:reduce){:host{transition:none}}
`;
