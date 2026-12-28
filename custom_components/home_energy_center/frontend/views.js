// Addresses within the panel. /planen, /auto and /bilanz are the pages' own; the other addresses name a
// part of one of them (a part of planning, the car check, a page of the balance), so that a link, a
// reload, Back and Forward come out there.

// What an address names: the page, and the part of planning to scroll to, the page of the balance or the car's page.
const VIEWS = {
  car: { seg: "auto", tab: "auto" },
  carcheck: { seg: "auto-check", tab: "auto", xtab: "check" },
  plan: { seg: "planen", tab: "planen" },
  apl: { seg: "geraete", tab: "planen", part: "apl" },
  bat: { seg: "akku", tab: "planen", part: "bat" },
  bal: { seg: "solarbank", tab: "planen", part: "bal" },
  bilanz: { seg: "bilanz", tab: "bilanz", bview: "balance" },
  tariff: { seg: "tarif", tab: "bilanz", bview: "tariff" },
  devices: { seg: "geraetecheck", tab: "bilanz", bview: "devices" },
  baseload: { seg: "dauerverbrauch", tab: "bilanz", bview: "baseload" },
  plant: { seg: "anlagencheck", tab: "bilanz", bview: "plant" },
  review: { seg: "jahresrueckblick", tab: "bilanz", bview: "review" },
  whatif: { seg: "was-waere-wenn", tab: "bilanz", bview: "whatif" },
  prepay: { seg: "abschlag", tab: "bilanz", bview: "prepay" },
};
const BY_SEG = Object.fromEntries(Object.values(VIEWS).map((v) => [v.seg, v]));
// A further storage has an address of its own, e.g. /solarbank-bk2.
const view = (seg) => {
  const m = /^(akku|solarbank)-((?:bat|bk)\d+)$/.exec(seg || "");
  return m ? { ...BY_SEG[m[1]], part: `${BY_SEG[m[1]].part}~${m[2]}` } : BY_SEG[seg];
};
const pathOf = (key) => VIEWS[key].seg;

export const pageViews = (Base) => class extends Base {
  // The page behind an address: /akku shows planning, an unknown one nothing of its own.
  _segTab(seg) { return view(seg)?.tab ?? seg; }

  // Takes on what an address names. Every page of the balance keeps its own address, so /bilanz is the
  // balance itself; the car check is a page within the car's.
  _readSeg(seg) {
    this._seg = seg;
    const v = view(seg);
    if (v?.xtab) this._xTab = v.xtab;
    else if (this._xTab === "check") this._xTab = "plan";
    if (seg === "bilanz") this._bview = "balance";
    if (!v) return;
    if (v.bview) this._bview = v.bview;
    if (v.bview || v.xtab) return;
    // A part of planning: the page's own address, scrolled to the part once it is drawn.
    this._segScroll = v.part || null;
    this._setAddr(v.tab);
  }

  // Swaps the address of the current history entry.
  _setAddr(seg) {
    this._seg = seg;
    const prefix = this._route?.prefix, url = `${prefix}/${seg}`;
    if (!prefix || location.pathname === url) return;
    history.replaceState(history.state, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
  }

  // Once the timeline is in too: the charts above the part would push it down again.
  _scrollToPart() {
    if (this._tab !== "planen") { this._segScroll = null; return; }
    const to = this._segScroll && this.shadowRoot.getElementById(this._segScroll);
    if (!to || to.hidden || !to.offsetParent || !this._histAt || this._histLoading) return;
    this._segScroll = null;
    requestAnimationFrame(() => to.scrollIntoView({ block: "start" }));
  }

  // A page of the balance ("balance": back to the balance itself) with an address and a history entry
  // of its own, so Back and a reload come out where one was. Focus goes to the way back, and on the way
  // back to the row that was opened.
  _openView(k) {
    const from = this._bview;
    if (k === "balance" && history.state?.ecView) {
      this._bvFrom = from; // drawn once the browser is back at the balance
      history.back();
      return;
    }
    if (k === "devices" && from === "baseload" && history.state?.ecBase) { history.back(); return; } // where it was opened from
    this._go("bilanz", k === "balance" ? "bilanz" : pathOf(k));
    if (from === "balance" && k !== from && this._route?.prefix) history.replaceState({ ...history.state, ecView: true }, "");
    if (from === "devices" && k === "baseload" && this._route?.prefix) history.replaceState({ ...history.state, ecBase: true }, "");
    this._bvFocus(k === "balance" ? from : null);
  }

  // Runs after the page is drawn: to its top, and the focus to the way back or to the row `from`.
  _bvFocus(from) {
    const root = this.shadowRoot;
    root.getElementById("bi").scrollIntoView({ block: "start" });
    root.querySelector(`#bi [data-act=bview]${from ? `[data-k="${from}"]` : ""}`)?.focus({ preventScroll: true });
  }
};
