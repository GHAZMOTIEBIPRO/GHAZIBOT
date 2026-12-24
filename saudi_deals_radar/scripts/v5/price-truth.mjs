// PRICE TRUTH ENGINE — decides whether an observation is a real, publishable discount.
// Evidence grades:
//   A  previous price documented by our own monitoring of the same unit (same store, variant, condition)
//   B  previous price declared by the store for the same unit (compare-at / regular / strike-through),
//      not contradicted by our own history
//   C  reference price only (RRP / MSRP / list price / text scraped near the price)  -> never published
//   D  no verifiable previous price                                               -> never published
// The 50% threshold is applied to the exact ratio. Nothing is rounded up to pass it.
import { priorSegments, memorySummary } from "./price-memory.mjs";
import { clearanceSignals, judgeAgedReduction, CLEARANCE_LABELS_AR } from "../v6/clearance.mjs";

const DAY = 86_400_000;
export const MIN_DISCOUNT = 50;
export const MAX_PLAUSIBLE_DISCOUNT = 97; // above this the price is almost always an error / placeholder
export const SAR_PER_USD = 3.75;           // official SAMA peg

export const exactPercent = (current, previous) => ((previous - current) / previous) * 100;
export const displayPercent = raw => Math.floor(raw * 10) / 10; // floor: 49.96 is shown as 49.9, never 50

const near = (a, b, tol = 0.02) => Math.abs(a - b) <= b * tol;

/** A reference price that was itself a short spike after a long cheaper period is not a "regular" price. */
function inflatedReference(segs, ref, now) {
  const atRef = segs.filter(s => near(s.p, ref));
  if (!atRef.length) return false;
  const firstAtRef = atRef[0].from;
  const before = segs.filter(s => s.to < firstAtRef && s.to >= firstAtRef - 30 * DAY);
  const beforeDays = before.reduce((s, x) => s + (x.to - x.from), 0) / DAY;
  return now - firstAtRef <= 21 * DAY && beforeDays >= 14 && before.every(s => s.p < ref * 0.8);
}

/**
 * Grade A reference = the LOWEST in-stock price we observed in the 30 days before the current price run
 * began (the EU "Omnibus" rule for announced reductions). A temporary price spike can therefore never
 * inflate the discount; out-of-stock / unknown-stock prices never count.
 */
export const MAX_GAP_HOURS_FOR_COMPLETE = 48;
export const MAX_REDUCTION_AGE_DAYS = 14;

/**
 * Coverage of the reference window: how many days before the cut we actually observed, and the largest
 * hole in the observations. A "30-day low" is only claimed when ~30 days were observed without big holes.
 */
export function windowCoverage(prior, dropAt, windowDays = 30) {
  const start = dropAt - windowDays * DAY;
  if (!prior.length) return { requestedDays: windowDays, observedDays: 0, maxGapHours: null, complete: false };
  const firstObs = Math.max(prior[0].from, start);
  let maxGap = 0, cursor = firstObs;
  // gaps between segments, the gap up to the cut, and gaps between checks INSIDE each segment (s.g)
  for (const s of prior) { maxGap = Math.max(maxGap, Math.max(s.from, start) - cursor, s.g || 0); cursor = Math.max(cursor, s.to); }
  maxGap = Math.max(maxGap, dropAt - cursor);
  const observedDays = Math.round(((dropAt - firstObs) / DAY) * 10) / 10;
  const maxGapHours = Math.round(maxGap / 3_600_000);
  return { requestedDays: windowDays, observedDays, maxGapHours, complete: observedDays >= windowDays - 1 && maxGapHours <= MAX_GAP_HOURS_FOR_COMPLETE };
}

function gradeA(entry, current, now) {
  if (!entry) return null;
  const seg = entry.seg || [];
  let i = seg.length - 1;
  while (i >= 0 && seg[i].p === current) i--;
  if (i < 0) return null;
  const dropAt = seg[i + 1]?.from ?? now;
  const prior = priorSegments(entry, current).filter(s => s.a === 1 && s.to >= dropAt - 30 * DAY);
  if (!prior.length) return null;
  const confirmations = prior.reduce((s, x) => s + x.n, 0);
  const coverage = windowCoverage(prior, dropAt, 30);
  if (confirmations < 3 || coverage.observedDays < 7 || coverage.maxGapHours >= 7 * 24) return { reference: null, valid: false, why: "history_too_short", coverage };
  const ref = Math.min(...prior.map(s => s.p));
  // A reduction older than 14 days is not a "new" cut: it needs clearance evidence (decided in evaluate()).
  const aged = ref > current && now - dropAt > MAX_REDUCTION_AGE_DAYS * DAY;
  return { reference: ref, valid: ref > current, confirmations, coverage, dropAt, aged, ageDays: (now - dropAt) / DAY };
}

/** Arabic label that never claims more history than was observed. */
export function referenceLabelAr(grade, a) {
  if (grade === "B") return "السعر السابق معلن من المتجر — غير مثبت بتاريخ مستقل";
  const c = a?.coverage;
  if (!c) return "سعر سابق رصده الرادار";
  if (c.complete) return "أدنى سعر رصده الرادار خلال 30 يومًا قبل التخفيض (مراقبة مكتملة)";
  return `أدنى سعر رصده الرادار على امتداد ${Math.floor(c.observedDays)} يومًا قبل التخفيض (أطول فجوة بين الفحوص ${c.maxGapHours} ساعة) — المراقبة غير مكتملة لـ30 يومًا`;
}

function contradictsDeclared(entry, obs, now) {
  if (!entry) return null;
  const decl = obs.declaredPrevious;
  // only purchasable (in-stock) observations are evidence, whatever their age
  const seg = (entry.seg || []).filter(s => s.to >= now - 90 * DAY && s.a === 1);
  // Any history at all: if we saw the unit in stock at (or below) half the claimed "was" price, or at the
  // current price, during the 30 days before this price run, the claimed reduction is not real.
  const prior30 = priorSegments(entry, obs.currentPrice).filter(s => s.a === 1 && s.to >= now - 30 * DAY);
  if (prior30.some(s => s.p <= Math.max(obs.currentPrice, decl * 0.5))) return "recently_cheaper";
  const monitoredDays = (now - entry.firstSeen) / DAY;
  if (monitoredDays < 14) return null;
  const w = s => Math.max(1, s.to - Math.max(s.from, now - 30 * DAY));
  const win30 = seg.filter(s => s.to >= now - 30 * DAY);
  const tot = win30.reduce((a, s) => a + w(s), 0);
  const atCurrent = win30.filter(s => s.p <= obs.currentPrice * 1.02).reduce((a, s) => a + w(s), 0);
  const atDeclared = win30.filter(s => s.p >= decl * 0.98).reduce((a, s) => a + w(s), 0);
  // the "was" price must have been a real selling price for a meaningful share of the last 30 days
  if (tot && atCurrent / tot >= 0.6 && atDeclared / tot < 0.2) return "perpetual_markdown";
  // price raised to the "previous" level shortly before the cut, after a long cheaper period
  if (inflatedReference(seg, decl, now)) return "inflated_before_discount";
  return null;
}

/**
 * Evaluate one observation.
 * ctx: { entry (price memory, already updated with this observation), now, channel: "saudi"|"global",
 *        shippingEvidence: "local_context"|"sa_storefront"|"confirmed"|"unknown", fx: {rates:{CUR: sarPerUnit}, source, date} }
 */
export function evaluate(obs, ctx) {
  const { entry, now, channel = "saudi", shippingEvidence = "unknown", fx = null, minDiscount = MIN_DISCOUNT } = ctx;
  const reject = (reason, extra = {}) => ({ publish: false, reason, ...extra });
  if (!obs.title) return reject("no_title");
  if (!obs.productUrl) return reject("no_product_url");
  if (!Number.isFinite(obs.currentPrice) ||
      !(obs.currentPrice > 0))
    return reject("no_price");
  if (!obs.currency || !/^[A-Z]{3}$/.test(obs.currency)) return reject("unknown_currency");
  if (obs.availability === "out_of_stock") return reject("out_of_stock");
  if (obs.availability !== "in_stock") return reject("availability_unknown");

  // ---- evidence ----
  const a = gradeA(entry, obs.currentPrice, now);
  // Enough history and the price is NOT below its own 30-day low: there is no real reduction, whatever the store claims.
  if (a && a.reference != null && !a.valid) return reject("not_below_30d_low", { grade: "D", reference: a.reference });
  let clearance = null;
  if (a?.valid && a.aged) {
    if (exactPercent(obs.currentPrice, a.reference) < minDiscount) return reject("below_threshold", { grade: "A", rawPercent: exactPercent(obs.currentPrice, a.reference) });
    const signals = clearanceSignals(obs, entry, a.reference, { sourceIsOutlet: !!ctx.sourceIsOutlet });
    const j = judgeAgedReduction({ ageDays: a.ageDays, signals });
    if (!j.allow) return reject("stale_reduction", { grade: "D", reference: a.reference, clearanceSignals: signals });
    clearance = { ageDays: Math.floor(a.ageDays), signals };
  }
  const declaredOk =
    Number.isFinite(obs.declaredPrevious) &&
    obs.declaredPrevious > obs.currentPrice && ["compare_at", "regular_price", "strikethrough"].includes(obs.declaredPreviousKind);
  let grade = "D", reference = null, note = null;
  if (a?.valid) { grade = "A"; reference = a.reference; }
  if (declaredOk) {
    let contradiction = contradictsDeclared(entry, obs, now);
    // A long-running store cut is not automatically fake: if we saw the unit actually SELL at the declared
    // price (in stock, within 120 days) and the store shows independent clearance evidence, it is an ongoing
    // clearance. Inflation and "recently cheaper" are never overridden.
    if (contradiction === "perpetual_markdown" && grade !== "A") {
      const lastAtDecl = [...(entry?.seg || [])].reverse().find(s => s.a === 1 && s.p >= obs.declaredPrevious * 0.98);
      if (lastAtDecl) {
        const signals = clearanceSignals(obs, entry, obs.declaredPrevious, { sourceIsOutlet: !!ctx.sourceIsOutlet });
        const j = judgeAgedReduction({ ageDays: (now - lastAtDecl.to) / DAY, signals });
        if (j.allow) { contradiction = null; clearance = { ageDays: Math.floor((now - lastAtDecl.to) / DAY), signals }; }
      }
    }
    if (contradiction) {
      if (grade !== "A") return reject(contradiction, { grade: "B", reference: obs.declaredPrevious });
      note = contradiction;
    } else if (grade !== "A") { grade = "B"; reference = obs.declaredPrevious; }
    else if (a && obs.declaredPrevious > a.reference * 1.1) note = "store_previous_above_observed_regular";
  }
  if (grade === "D") {
    if (obs.referencePrice > obs.currentPrice || obs.htmlPrevious > obs.currentPrice) return reject("reference_price_only", { grade: "C" });
    return reject("no_verifiable_previous_price", { grade: "D" });
  }

  const raw = exactPercent(obs.currentPrice, reference);
  if (!Number.isFinite(raw)) return reject("no_price", { grade });
  if (raw > MAX_PLAUSIBLE_DISCOUNT) return reject("suspected_price_error", { grade, rawPercent: raw });
  if (raw < minDiscount) return reject("below_threshold", { grade, rawPercent: raw });
  // A store-declared 90%+ cut seen for the first time is isolated for review instead of published.
  // A store-declared 90%+ cut is isolated until the same price was seen in stock across at least 24 hours.
  if (grade === "B" && raw >= 90) {
    const run = (entry?.seg || []).filter(s => s.p === obs.currentPrice && s.a === 1);
    const span = run.length ? run.at(-1).to - run[0].from : 0;
    if (run.reduce((x, s) => x + s.n, 0) < 2 || span < DAY) return reject("extreme_needs_review", { grade, rawPercent: raw, review: true });
  }

  // ---- shipping / market ----
  if (channel === "global" && !["confirmed", "sa_storefront"].includes(shippingEvidence)) return reject("shipping_to_saudi_unverified", { grade, rawPercent: raw });
  if (channel === "saudi" && !["local_context", "sa_storefront", "confirmed"].includes(shippingEvidence)) return reject("saudi_availability_unverified", { grade, rawPercent: raw });

  // ---- currency to SAR (display only; the discount ratio is currency-free) ----
  let sarRate = null, fxSource = null;
  if (obs.currency === "SAR") sarRate = 1;
  else if (obs.currency === "USD") { sarRate = SAR_PER_USD; fxSource = "SAMA USD/SAR peg 3.75"; }
  else if (
    Number.isFinite(fx?.rates?.[obs.currency]) &&
    fx.rates[obs.currency] > 0
  ) { sarRate = fx.rates[obs.currency]; fxSource = `${fx.source} ${fx.date}`; }
  else return reject("fx_unavailable", { grade, rawPercent: raw });

  if (!obs.imageUrl) return reject("no_image", { grade, rawPercent: raw });

  const summary = memorySummary(entry, now);
  return {
    publish: true, reason: "qualified", grade, note,
    referenceLabelAr: referenceLabelAr(grade, a) + (clearance ? ` — تصفية مستمرة منذ ${clearance.ageDays} يومًا: ${clearance.signals.map(s => CLEARANCE_LABELS_AR[s]).join("، ")}` : ""),
    referenceWindow: grade === "A" ? a.coverage : null,
    clearance,
    reference, rawPercent: raw, discountPercent: displayPercent(raw),
    savings: Math.round((reference - obs.currentPrice) * 100) / 100,
    sar: { rate: sarRate, fxSource, current: Math.round(obs.currentPrice * sarRate * 100) / 100, previous: Math.round(reference * sarRate * 100) / 100 },
    landedCost: { knownSAR: Math.round(obs.currentPrice * sarRate * 100) / 100, shippingSAR: null, complete: false, noteAr: "سعر المنتج فقط؛ الشحن والرسوم غير محسوبة" },
    lowestSinceMonitoring: summary?.inStockLow != null ? obs.currentPrice <= summary.inStockLow : false,
    memory: summary,
  };
}

export const REJECTION_LABELS_AR = {
  no_title: "بلا اسم منتج", no_product_url: "بلا رابط منتج", no_price: "بلا سعر", unknown_currency: "عملة غير معروفة",
  out_of_stock: "نفد المخزون", availability_unknown: "المخزون غير مؤكد", reference_price_only: "سعر مرجعي فقط (RRP/MSRP)",
  no_verifiable_previous_price: "لا يوجد سعر سابق قابل للتحقق", not_below_30d_low: "السعر ليس أقل من أدنى سعر مرصود في نافذة المراقبة",
  extreme_needs_review: "خصم معلن 90%+ لأول مرة — معزول للمراجعة",
  stale_reduction: "التخفيض قديم (أكثر من 14 يومًا) فأصبح السعر المعتاد", recently_cheaper: "رُصد المنتج مؤخرًا بسعر أقل من «السعر السابق» المعلن بكثير",
  perpetual_markdown: "خصم دائم (السعر المخفض هو السعر المعتاد)", inflated_before_discount: "رفع السعر قبل التخفيض",
  suspected_price_error: "خطأ سعري محتمل", below_threshold: "خصم أقل من 50%", shipping_to_saudi_unverified: "الشحن للسعودية غير مثبت",
  saudi_availability_unverified: "التوفر في السعودية غير مثبت", fx_unavailable: "سعر الصرف غير متاح", no_image: "بلا صورة",
};
