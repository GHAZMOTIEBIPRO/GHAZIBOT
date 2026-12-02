// Multi-evidence model for reductions that last longer than 14 days.
// Duration alone is never proof of a fake discount: real end-of-line, last-sizes, seasonal clearance and
// official outlets often keep a cut for weeks while stock runs out. Equally, duration alone is never proof
// of a real one. A long-running cut is published only as "تصفية مستمرة" (ongoing clearance) when
// independent clearance evidence exists, and never after MAX_CLEARANCE_AGE_DAYS.
//
// Basis: EU Directive 98/6/EC Art. 6a (Omnibus) — the prior price is the lowest of the 30 days before the
// reduction, and for progressively increasing reductions it is the price before the FIRST reduction.
const DAY = 86_400_000;
export const MAX_CLEARANCE_AGE_DAYS = 120;
const CLEARANCE_TEXT_RX = /(final[\s-]?sale|clearance|last[\s-]?chance|last[\s-]?sizes?|end[\s-]?of[\s-]?(?:season|line)|discontinued|outlet|warehouse[\s-]?sale|تصفية|آخر\s*فرصة|المقاسات\s*الأخيرة|آخر\s*المقاسات|نهاية\s*الموسم|بيع\s*نهائي|أوتلت|اوتلت|تخفيضات\s*نهائية)/i;

/** Successive price cuts (in stock) since the unit last sold at the reference price. */
export function markdownSteps(entry, reference) {
  const seg = (entry?.seg || []).filter(s => s.a === 1);
  let lastAtRef = -1;
  seg.forEach((s, i) => { if (s.p >= reference * 0.98) lastAtRef = i; });
  if (lastAtRef < 0) return 0;
  let steps = 0, prev = seg[lastAtRef].p;
  for (const s of seg.slice(lastAtRef + 1)) { if (s.p < prev * 0.98) { steps++; prev = s.p; } else if (s.p > prev * 1.02) return 0; } // a re-raise breaks the cascade
  return steps;
}

/**
 * Independent clearance signals for one observation.
 * obs.discoveredVia ("sale_page"), obs.saleCollection, obs.tags, obs.siblingAvailableShare come from the adapters.
 */
export function clearanceSignals(obs, entry, reference, { sourceIsOutlet = false } = {}) {
  const sig = [];
  if (obs.discoveredVia === "sale_page" || obs.saleCollection) sig.push("listed_on_store_sale_page");
  if (CLEARANCE_TEXT_RX.test(`${obs.title || ""} ${(obs.tags || []).join(" ")} ${obs.saleCollection || ""}`)) sig.push("clearance_wording_by_store");
  if (sourceIsOutlet) sig.push("official_outlet");
  // cascade counted from the highest in-stock price of the last 120 days (the price before the first cut)
  const recent = (entry?.seg || []).filter(s => s.a === 1 && s.to >= (entry?.lastSeen || 0) - 120 * 86_400_000);
  const peak = recent.length ? Math.max(...recent.map(s => s.p)) : reference;
  if (Math.max(markdownSteps(entry, reference), markdownSteps(entry, peak)) >= 2) sig.push("progressive_markdowns");
  if (typeof obs.siblingAvailableShare === "number" && obs.siblingAvailableShare <= 0.5) sig.push("last_sizes_or_low_stock");
  return sig;
}

/** Strong = says something about the unit itself, not only where it is listed. */
const STRONG = new Set(["clearance_wording_by_store", "progressive_markdowns", "last_sizes_or_low_stock"]);

/** Decide an aged reduction. Returns { allow, signals, reasonIfNot }. */
export function judgeAgedReduction({ ageDays, signals }) {
  if (ageDays > MAX_CLEARANCE_AGE_DAYS) return { allow: false, signals, reasonIfNot: "stale_reduction" };
  const strong = signals.filter(s => STRONG.has(s)).length;
  if (signals.length >= 2 && strong >= 1) return { allow: true, signals };
  return { allow: false, signals, reasonIfNot: "stale_reduction" };
}

export const CLEARANCE_LABELS_AR = {
  listed_on_store_sale_page: "مدرج في صفحة التخفيضات لدى المتجر",
  clearance_wording_by_store: "المتجر يصفه بالتصفية/البيع النهائي",
  official_outlet: "متجر أوتلت رسمي",
  progressive_markdowns: "تخفيضات متتالية على المنتج نفسه",
  last_sizes_or_low_stock: "المقاسات/الخيارات المتوفرة تتناقص",
};

export const ageDaysOf = (dropAt, now) => (now - dropAt) / DAY;
