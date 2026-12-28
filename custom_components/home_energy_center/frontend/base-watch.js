// Watches the house's power while the user switches things off, and tells when something really went away.
// Pure functions over one value a second, so they can be tested without a panel.

export const LEN = 120; // seconds the chart shows and the search looks back
export const MIN_W = 3; // less than this no house meter tells apart
const NOISY = 40; // W up and down: small devices drown in it

const sorted = (list) => [...list].sort((a, b) => a - b);
export const median = (list) => { const s = sorted(list), n = s.length; return n ? (s[(n - 1) >> 1] + s[n >> 1]) / 2 : 0; };
/** How far the values lie apart, without the outermost tenth on each side. */
export const spread = (list) => { const s = sorted(list), at = (p) => s[Math.round((s.length - 1) * p)]; return s.length ? at(0.9) - at(0.1) : 0; };

/** trace: watts, one a second, the latest last; pace: seconds between two values of the meter.
 *  state: "wait" (too few values), "ready", "noisy", "settling" (something fell, not quiet yet) or "found" (w, before, after; ago: seconds back to the middle of the time before). */
export function look(trace, pace = 2) {
  const n = Math.max(10, Math.min(90, Math.ceil((pace || 2) * 3))), gap = Math.max(3, Math.min(20, Math.ceil((pace || 2) * 1.5))), len = trace.length;
  if (len < n) return { state: "wait" };
  const tail = trace.slice(-n), rest = trace.slice(Math.max(0, len - 3 * n - gap), Math.max(0, len - n - gap));
  const wide = spread(trace.slice(-Math.max(n, 30)));
  if (rest.length >= Math.min(n, 10)) {
    const before = median(rest), after = median(tail), w = before - after, noise = Math.max(spread(rest), spread(tail));
    // Clearly outside of what it did before, and quiet since. The very last value has to agree.
    if (w >= Math.max(MIN_W, 1.5 * noise) && before - trace[len - 1] >= w / 2) return { state: "found", w: Math.round(w), before: Math.round(before), after: Math.round(after), ago: n + gap + (rest.length >> 1) };
    if (spread(rest) <= NOISY && before - trace[len - 1] >= Math.max(MIN_W, 2 * spread(rest), 5)) return { state: "settling" };
    if (spread(rest) > NOISY && spread(tail) > NOISY) return { state: "noisy", wide: Math.round(wide) };
  } else if (wide > NOISY && spread(trace.slice(0, len >> 1)) > NOISY && spread(trace.slice(len >> 1)) > NOISY) return { state: "noisy", wide: Math.round(wide) };
  return { state: "ready" };
}

/** The device with a meter of its own that fell together with the house, or null. was, now: {id: W}. */
export function metered(w, was, now) {
  const [id, fell] = Object.keys(was || {}).map((k) => [k, (was[k] ?? 0) - (now?.[k] ?? was[k] ?? 0)]).sort((a, b) => b[1] - a[1])[0] || [];
  return id && fell >= MIN_W && fell >= w * 0.7 ? id : null;
}
