// One live subscription for every Home Energy Center card on the page, per connection to Home
// Assistant. Each card registers a listener; the subscription starts with the first and ends with
// the last. The hourly timeline (home_energy_center/history) is fetched only while a card needs it.

const HISTORY_REFRESH_MS = 5 * 60 * 1000;
const stores = new WeakMap();

class Store {
  constructor(conn) {
    this.conn = conn;
    this.listeners = new Map(); // listener -> needs the timeline
    this.data = null;
    this.hist = null;
    this.error = null;
    this._unsub = null;
    this._retry = 0;
    this._timer = null;
    this._histAt = 0;
    this._histTimer = null;
    this._histLoading = false;
    this._onVis = () => { if (!document.hidden && this._needsHist() && Date.now() - this._histAt > HISTORY_REFRESH_MS) this._loadHistory(); };
  }

  add(fn, history) {
    this.listeners.set(fn, !!history);
    if (this.listeners.size === 1) {
      document.addEventListener("visibilitychange", this._onVis);
      this._subscribe();
    } else if (this.data) fn(this);
    if (history && this.data?.loaded && !this._histLoading && Date.now() - this._histAt > HISTORY_REFRESH_MS) this._loadHistory();
  }

  remove(fn) {
    this.listeners.delete(fn);
    if (this.listeners.size) return;
    document.removeEventListener("visibilitychange", this._onVis);
    this._unsub?.then((u) => u()).catch(() => {});
    this._unsub = null;
    clearTimeout(this._timer);
    this._timer = null;
    clearInterval(this._histTimer);
    this._histTimer = null;
    // The live data comes anew with the next subscription; the timeline stays for its five minutes,
    // so a card shown again (back on the dashboard) has it at once.
    this.data = null;
  }

  _needsHist() {
    return [...this.listeners.values()].some(Boolean);
  }

  _emit() {
    for (const fn of this.listeners.keys()) fn(this);
  }

  _subscribe() {
    const sub = this.conn.subscribeMessage((msg) => {
      this.data = msg;
      this.error = null;
      this._retry = 0;
      if (msg?.loaded && msg.configured !== false && this._needsHist() && !document.hidden && Date.now() - this._histAt > HISTORY_REFRESH_MS) this._loadHistory();
      this._emit();
    }, { type: "home_energy_center/subscribe" });
    this._unsub = sub;
    sub.catch((err) => {
      if (this._unsub !== sub) return;
      this._unsub = null;
      this.error = err?.message || String(err);
      this._emit();
      // Retry with growing waits, as the panel does, while a card is still shown.
      const wait = Math.min(60, 5 * 2 ** this._retry++) * 1000;
      this._timer = setTimeout(() => { this._timer = null; if (this.listeners.size) this._subscribe(); }, wait);
    });
  }

  async _loadHistory() {
    if (this._histLoading) return;
    this._histLoading = true;
    this._histAt = Date.now();
    if (!this._histTimer) this._histTimer = setInterval(() => { if (!document.hidden && this._needsHist()) this._loadHistory(); }, HISTORY_REFRESH_MS);
    try {
      const h = await this.conn.sendMessagePromise({ type: "home_energy_center/history" });
      // With a fixed price the curve is the exchange price: no cheapest time to plan around.
      if (h?.price_curve?.key === "spot") h.price_curve.cheap = null;
      this.hist = h?.available ? h : null;
    } catch (err) {
      this.hist = null;
      console.debug("Home Energy Center card: history unavailable", err);
    } finally {
      this._histLoading = false;
    }
    if (this.listeners.size) this._emit();
  }
}

export function storeFor(hass) {
  const conn = hass.connection;
  let s = stores.get(conn);
  if (!s) { s = new Store(conn); stores.set(conn, s); }
  return s;
}
