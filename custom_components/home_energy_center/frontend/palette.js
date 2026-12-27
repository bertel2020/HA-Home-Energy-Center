// The search over the whole panel (Ctrl/⌘ K, or the magnifier in the header): devices, pages and
// actions in one list, all from what the panel already has. Built like the palette of the
// FRITZ!Box Cockpit: ↑↓ choose, Tab goes to the next group, Enter runs, Esc closes.

const q = new URL(import.meta.url).search;
const [{ esc, uiIcon }, { t }] = await Promise.all([import(new URL(`./ui.js${q}`, import.meta.url)), import(new URL(`./i18n.js${q}`, import.meta.url))]);

const GROUPS = ["devices", "pages", "questions", "actions"];
const LIMIT = 6; // results per group

// Lower case without accents: "Übersicht" is found by "uber".
const norm = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// How well one word fits one text: whole, its start, the start of a word, inside it.
function wordScore(word, raw) {
  const text = norm(raw), at = text.indexOf(word);
  if (at < 0) return 0;
  if (text === word) return 100;
  if (at === 0) return 60;
  return /[\s›.:\-/(]/.test(text[at - 1]) ? 40 : 20;
}

// null where one of the words fits nowhere; the label counts three times the other words.
function score(words, entry) {
  let total = 0;
  for (const w of words) {
    const best = Math.max(3 * wordScore(w, entry.label), wordScore(w, entry.sub), ...(entry.keys || []).map((k) => wordScore(w, k)));
    if (!best) return null;
    total += best;
  }
  return total;
}

// Without a search: what is not marked searchOnly, so the list starts with pages and actions.
export function search(query, entries) {
  const words = norm(query).split(/\s+/).filter(Boolean);
  return GROUPS.map((id) => {
    const own = entries.filter((e) => e.group === id);
    const items = words.length
      ? own.map((e) => ({ e, n: score(words, e) })).filter((x) => x.n !== null).sort((a, b) => b.n - a.n || a.e.label.length - b.e.label.length).map((x) => x.e)
      : own.filter((e) => !e.searchOnly);
    return { id, items: items.slice(0, LIMIT) };
  }).filter((g) => g.items.length);
}

export const PALETTE_STYLE = `
dialog.pal{box-sizing:border-box;width:min(560px,calc(100vw - 24px));max-width:none;max-height:min(560px,80vh);margin:10vh auto auto;padding:0;overflow:hidden;border:1px solid var(--rule);border-radius:16px;background:var(--surface);color:var(--ink);box-shadow:0 30px 80px -30px rgba(0,0,0,.5)}
dialog.pal[open]{display:flex;flex-direction:column}dialog.pal::backdrop{background:rgba(0,0,0,.4)}
.palin{display:flex;align-items:center;gap:10px;padding:8px 10px 8px 16px;border-bottom:1px solid var(--rule);color:var(--mute)}
.palin svg{flex:none}.palin input{flex:1;min-width:0;height:36px;border:0;background:none;font:inherit;font-size:16px;color:var(--ink);outline:none}
.palin:focus-within{box-shadow:inset 0 -2px 0 var(--accent)}
.pallist{overflow:auto;padding:0 0 8px;overscroll-behavior:contain}
.palgrp{padding:10px 16px 4px;font-size:12px;font-weight:600;color:var(--faint)}
.palopt{display:flex;align-items:center;gap:12px;min-height:44px;padding:4px 16px;cursor:pointer}
.palopt:hover{background:var(--surface-alt)}.palopt[aria-selected=true]{background:var(--accent-soft)}
.palopt .ic{flex:none;display:grid;place-items:center;width:28px;height:28px;border-radius:8px;background:var(--surface-alt);color:var(--mute)}
.palopt .ic svg{width:17px;height:17px}.palopt[aria-selected=true] .ic{background:var(--surface);color:var(--accent)}
.palopt b{min-width:0;font-weight:500;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.palopt small{min-width:0;margin-left:auto;padding-left:8px;font-size:12px;color:var(--mute);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.palnone{margin:0;padding:18px 16px 10px;color:var(--mute)}
.pans{display:flex;gap:12px;align-items:flex-start;padding:10px 16px 14px;cursor:pointer}.pans[aria-selected=true]{background:var(--accent-soft)}.pans svg{flex:none;margin-top:2px;color:var(--accent)}.pans span{line-height:1.45;text-wrap:pretty}
.palfoot{display:flex;flex-wrap:wrap;gap:4px 16px;padding:8px 16px;border-top:1px solid var(--rule);font-size:12px;color:var(--mute)}
.pal kbd{font:11px ui-monospace,Menlo,monospace;padding:0 5px;border:1px solid var(--rule);border-radius:5px;background:var(--surface-alt)}
@media (max-width:600px){dialog.pal{width:100%;height:100%;max-height:100%;margin:0;border:0;border-radius:0}.palfoot{display:none}}
`;

const ASK_AFTER = 300; // ms without a key

// entries: [{group, label, sub, keys, icon (svg), searchOnly, run()}]; one with "fill" puts that into the field.
// house: the questions the house answers. ask(text) → {key, a}, go(key): what Enter opens, list() → more entries.
export function openPalette(root, entries, house) {
  const d = document.createElement("dialog");
  d.className = "pal";
  d.setAttribute("aria-label", t("pal.title"));
  d.innerHTML = `<div class="palin">${uiIcon("search", 20)}<input type="text" role="combobox" aria-expanded="true" aria-controls="pal-list" aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="${esc(t("pal.placeholder"))}" aria-label="${esc(t("pal.title"))}"><button type="button" class="ib" data-close aria-label="${esc(t("close"))}">${uiIcon("close", 18)}</button></div>`
    + `<div class="pallist" id="pal-list" role="listbox" aria-label="${esc(t("pal.title"))}"></div><div class="sr" aria-live="polite"></div>`
    + `<div class="palfoot" aria-hidden="true"><span><kbd>↑</kbd> <kbd>↓</kbd> ${esc(t("pal.k.move"))}</span><span><kbd>↵</kbd> ${esc(t("pal.k.run"))}</span><span><kbd>Tab</kbd> ${esc(t("pal.k.group"))}</span><span><kbd>Esc</kbd> ${esc(t("close"))}</span></div>`;
  const input = d.querySelector("input"), list = d.querySelector(".pallist"), say = d.querySelector("[aria-live]");
  let groups = [], items = [], sel = 0, reply = null, wait = 0;
  const mark = () => {
    list.querySelectorAll("[data-i]").forEach((o) => o.setAttribute("aria-selected", String(Number(o.dataset.i) === sel)));
    if (items.length) input.setAttribute("aria-activedescendant", `pal-o-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    list.querySelector(`#pal-o-${sel}`)?.scrollIntoView({ block: "nearest" });
  };
  const draw = () => {
    groups = search(input.value, entries);
    if (reply) groups = groups.filter((g) => g.id !== "questions");
    if (reply) groups.unshift({ id: "answer", items: [{ answer: reply.a, run: () => house.go(reply.key) }] });
    items = groups.flatMap((g) => g.items);
    sel = 0;
    let n = 0;
    list.innerHTML = groups.map((g) => `<div role="group" aria-label="${esc(t(`pal.g.${g.id}`))}"><div class="palgrp" role="presentation">${esc(t(`pal.g.${g.id}`))}</div>${g.items.map((x) => {
      const i = n++;
      if (x.answer) return `<div class="pans" role="option" id="pal-o-${i}" data-i="${i}">${uiIcon("check", 18)}<span>${esc(x.answer)}</span></div>`;
      return `<div class="palopt" role="option" id="pal-o-${i}" data-i="${i}"><span class="ic" aria-hidden="true">${x.icon}</span><b>${esc(x.label)}</b>${x.sub ? `<small>${esc(x.sub)}</small>` : ""}</div>`;
    }).join("")}</div>`).join("") || `<p class="palnone">${esc(t("pal.none", { q: input.value.trim() }))}</p>`;
    say.textContent = reply ? reply.a : items.length ? t("pal.results", { n: items.length }) : t("pal.none", { q: input.value.trim() });
    mark();
  };
  const close = () => { d.close(); d.remove(); };
  const run = (i) => {
    const x = items[i];
    if (!x) return;
    if (x.fill) { input.value = x.fill; input.focus(); typed(0); return; }
    const go = x.run; // closing drops the answer
    close();
    go();
  };
  // From two words on it may be a question. An answer to what is no longer in the field is dropped.
  const typed = (after = ASK_AFTER) => {
    clearTimeout(wait);
    reply = null;
    draw();
    const text = input.value.trim();
    if (!house || !/\S\s+\S/.test(text)) return;
    wait = setTimeout(async () => {
      const r = await house.ask(text.slice(0, 200)).catch(() => null);
      if (!r?.key || !d.isConnected || input.value.trim() !== text) return;
      reply = r;
      draw();
    }, after);
  };
  input.addEventListener("input", () => typed());
  // The keys stay in here: the page behind has its own Esc and arrows.
  d.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Escape") { e.preventDefault(); close(); return; }
    if (e.key === "Enter" && e.target === input) { e.preventDefault(); run(sel); return; }
    if (!["ArrowDown", "ArrowUp", "Tab"].includes(e.key)) return;
    e.preventDefault();
    if (!items.length) return;
    if (e.key === "Tab") {
      const starts = groups.map((_, i) => groups.slice(0, i).reduce((a, g) => a + g.items.length, 0));
      const here = starts.filter((s) => s <= sel).length - 1;
      sel = starts[(here + (e.shiftKey ? -1 : 1) + starts.length) % starts.length];
    } else sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
    mark();
  });
  d.addEventListener("click", (e) => {
    const o = e.target.closest("[data-i]");
    if (o) run(Number(o.dataset.i));
    else if (e.target === d || e.target.closest("[data-close]")) close();
  });
  d.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  root.appendChild(d);
  draw();
  d.showModal();
  input.focus();
  house?.list().then((more) => {
    if (!d.isConnected || !more.length) return;
    const at = items[sel];
    entries = [...entries, ...more];
    draw();
    sel = Math.max(0, items.indexOf(at)); // what was chosen stays chosen
    mark();
  }).catch(() => {});
}
