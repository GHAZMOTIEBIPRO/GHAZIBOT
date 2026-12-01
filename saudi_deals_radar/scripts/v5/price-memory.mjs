// Price Memory: compact run-length price history per sellable unit.
// A segment {p, a, from, to, n} means price p (availability a) was observed from `from` to `to`
// (last confirmation) across n successful checks. Only changes create new segments.

const DAY = 86_400_000;

// Segment field g = the largest gap (ms) between two consecutive checks inside the segment, so a segment
// stretched over sparse checks is never mistaken for continuous monitoring.
export function recordObservation(memory, key, obs, now) {
  const meta = { t: obs.title?.slice(0, 140), s: obs.sourceKey, z: obs.size || undefined, c: obs.condition, cur: obs.currency, k: obs.sku || undefined };
  let e = memory[key];
  // Same key but a different unit (title / sku / size / condition / currency changed): start a new history.
  if (e && e.meta && (e.meta.t !== meta.t || e.meta.z !== meta.z || e.meta.c !== meta.c || e.meta.cur !== meta.cur || (e.meta.k && meta.k && e.meta.k !== meta.k))) {
    e = memory[key] = { firstSeen: now, lastSeen: now, checks: 0, seg: [], meta, identityResetAt: now };
  }
  e ||= memory[key] = { firstSeen: now, lastSeen: now, checks: 0, seg: [], meta };
  e.meta = meta;
  e.checks++;
  e.lastSeen = now;
  const a = obs.availability === "in_stock" ? 1 : obs.availability === "out_of_stock" ? 0 : -1;
  const last = e.seg.at(-1);
  if (last && last.p === obs.currentPrice && last.a === a) { last.g = Math.max(last.g || 0, now - last.to); last.to = now; last.n++; }
  else e.seg.push({ p: obs.currentPrice, a, from: now, to: now, n: 1 });
  return e;
}

// Caps sized from the capacity review: 25k units x <=60 segments stays well under ~10 MB gzip,
// and above the ~20k products/day the current schedule can observe. Raise only with sharded state.
export function prune(memory, now, keepDays = 120, maxSegments = 60, maxUnits = 25_000) {
  for (const [k, e] of Object.entries(memory)) {
    e.seg = e.seg.filter(s => s.to >= now - keepDays * DAY).slice(-maxSegments);
    if (!e.seg.length) delete memory[k];
  }
  const keys = Object.keys(memory);
  if (keys.length > maxUnits) {
    // drop the units we have not seen for the longest time
    keys.sort((a, b) => memory[a].lastSeen - memory[b].lastSeen).slice(0, keys.length - maxUnits).forEach(k => delete memory[k]);
  }
}

function weightedMedian(items) {
  const xs = items.filter(x => x.w > 0).sort((a, b) => a.v - b.v);
  const total = xs.reduce((s, x) => s + x.w, 0);
  if (!total) return null;
  let acc = 0;
  for (const x of xs) { acc += x.w; if (acc >= total / 2) return x.v; }
  return xs.at(-1).v;
}

/** Window statistics over the last `days`, time-weighted, with honest coverage. */
export function windowStats(entry, days, now, { inStockOnly = true } = {}) {
  const start = now - days * DAY;
  const segs = (entry?.seg || []).filter(s => s.to >= start && s.p > 0 && (!inStockOnly || s.a === 1));
  if (!segs.length) return { days, samples: 0, coveredDays: 0, min: null, max: null, mean: null, median: null };
  const items = segs.map(s => ({ v: s.p, w: Math.max(1, Math.min(s.to, now) - Math.max(s.from, start)) }));
  const total = items.reduce((s, x) => s + x.w, 0);
  const covered = Math.min(days, (now - Math.max(start, entry.firstSeen)) / DAY);
  return {
    days,
    samples: segs.reduce((s, x) => s + x.n, 0),
    coveredDays: Math.round(covered * 10) / 10,
    min: Math.min(...segs.map(s => s.p)),
    max: Math.max(...segs.map(s => s.p)),
    mean: Math.round((items.reduce((s, x) => s + x.v * x.w, 0) / total) * 100) / 100,
    median: weightedMedian(items),
  };
}

export function memorySummary(entry, now) {
  if (!entry) return null;
  const changes = Math.max(0, (entry.seg || []).filter((s, i, a) => i > 0 && s.p !== a[i - 1].p).length);
  const oos = [...(entry.seg || [])].reverse().find(s => s.a === 0);
  const all = (entry.seg || []).map(s => s.p);
  const inStock = (entry.seg || []).filter(s => s.a === 1).map(s => s.p);
  return {
    monitoredDays: Math.round(((now - entry.firstSeen) / DAY) * 10) / 10,
    checks: entry.checks,
    priceChanges: changes,
    allTimeLow: all.length ? Math.min(...all) : null,
    allTimeHigh: all.length ? Math.max(...all) : null,
    inStockLow: inStock.length ? Math.min(...inStock) : null, // "lowest since monitoring began" uses purchasable prices only
    lastOutOfStockAt: oos ? new Date(oos.to).toISOString() : null,
    d7: windowStats(entry, 7, now),
    d30: windowStats(entry, 30, now),
    d90: windowStats(entry, 90, now),
  };
}

/** Segments that ended before the current price run started (i.e. strictly prior evidence). */
export function priorSegments(entry, currentPrice) {
  const seg = entry?.seg || [];
  let i = seg.length - 1;
  while (i >= 0 && seg[i].p === currentPrice) i--;
  return seg.slice(0, i + 1);
}
