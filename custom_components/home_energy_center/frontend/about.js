// Settings page "Help and info": the version, where the help is and how to support the project.
// Nothing is loaded from outside; the links only lead there.

const { esc, uiIcon } = await import(new URL(`./ui.js${new URL(import.meta.url).search}`, import.meta.url));

const REPO = "https://github.com/bertel2020/HA-Home-Energy-Center";

export const ABOUT_STYLE = `
.ab{display:grid;gap:16px}.set .ab .card{padding:18px}
.ab h3{margin:0;font-size:16px}.ab p{margin:4px 0 0;font-size:14px;color:var(--mute)}
.ab-head{display:flex;align-items:center;gap:16px}.ab-head>svg{flex:none;width:56px;height:56px;border-radius:13px}.ab-head h3{font-size:19px}
.ab-head a{display:inline-flex;align-items:center;min-height:32px;font-size:14px;font-weight:600;color:var(--accent)}
.ab-cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.ab-links a,.ab-links button{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;padding:0;border:0;border-top:1px solid var(--rule);background:none;color:var(--ink);font:inherit;font-size:14.5px;text-align:left;text-decoration:none;cursor:pointer}.ab-links button[disabled]{opacity:.55;cursor:default}.ab-links .ab-note{margin:0 0 0 31px;font-size:13px;line-height:1.45}
.ab-links h3{margin-bottom:10px}.ab-links a:hover,.ab-links button:not([disabled]):hover{color:var(--accent)}.ab-links svg{flex:none;color:var(--mute)}
.ab-give{display:grid;gap:8px;width:min(100%,260px);margin-top:14px}
.ab-give .btn{justify-content:flex-start;gap:10px;min-height:44px;text-decoration:none}.ab-give svg{flex:none}
:host([compact]) .ab-cols{grid-template-columns:minmax(0,1fr)}
:host([compact]) .ab-give{width:auto}
@media(max-width:600px){.ab-give{width:auto}}
`;

const link = (href, icon, label, cls = "") => `<a${cls ? ` class="${cls}"` : ""} href="${esc(href)}" target="_blank" rel="noopener noreferrer">${uiIcon(icon, 19)}<span>${esc(label)}</span></a>`;

// facts: the line under the name, unknown parts left out. diag: offer the diagnostics file (admins).
export function aboutPage(t, logo, facts, diag) {
  return `<div class="ab"><section class="card ab-head">${logo}<div><h3 id="sh-help" tabindex="-1">Home Energy Center</h3><p>${esc(facts.filter(Boolean).join(" · "))}</p>`
    + `<a href="${REPO}" target="_blank" rel="noopener noreferrer">${esc(t("ab.source"))}</a></div></section>`
    + `<div class="ab-cols"><section class="card ab-links"><h3>${esc(t("ab.help"))}</h3>`
    + link(`${REPO}/blob/main/${t("ab.guideFile")}`, "book", t("ab.guide")) + link(`${REPO}/blob/main/${t("ab.newsFile")}`, "list", t("ab.news")) + link(`${REPO}/issues/new`, "bug", t("ab.report"))
    + (diag ? `<button type="button" data-act="diag" aria-describedby="ab-diagn">${uiIcon("download", 19)}<span>${esc(t("ab.diag"))}</span></button><p class="ab-note" id="ab-diagn">${esc(t("ab.diagNote"))}</p>` : "") + "</section>"
    + `<section class="card"><h3>${esc(t("ab.support"))}</h3><p>${esc(t("ab.hobby"))}</p><div class="ab-give">`
    + link(REPO, "star", t("ab.star"), "btn") + link("https://buymeacoffee.com/bertel2020", "cup", "Buy Me a Coffee", "btn")
    + link("https://ko-fi.com/bertel2020", "heart", "Ko-fi", "btn") + link("https://paypal.me/RobertoMartins", "card", "PayPal", "btn") + "</div></section></div></div>";
}
