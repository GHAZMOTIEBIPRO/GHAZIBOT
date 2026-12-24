// COUPON INTELLIGENCE — discount codes that a store announces on its OWN public page.
// Rules (owner policy 2026-12-03):
//  - read only text a visitor can see on the store's own page (no scripts, no hidden data);
//  - a code is accepted only right after explicit code wording ("كود الخصم", "استخدم كود", "use code",
//    "promo code", "coupon"...) — never guessed, generated, tried, or applied to a cart/checkout;
//  - status is "official_announcement" (announced by the store itself), never "verified to work";
//  - value, minimum order, expiry and new-customer / payment conditions are kept only when stated next
//    to the code; nothing is inferred;
//  - a code disappears when the store no longer shows it (next scan) or after the TTL.
import { visibleText } from "./verify-store.mjs";
import {
  normalizeArabic,
  isExpiredCoupon,
  uniqueCoupons
} from "../omega110/intelligence.mjs";

const CUE = String.raw`(?:كود(?:\s+ال)?(?:خصم|كوبون)?|كوبون(?:\s+الخصم)?|الكود|استخدم(?:ي)?\s+(?:ال)?كود|استخدم(?:ي)?\s+كوبون|بكود|promo\s*code|discount\s*code|coupon(?:\s*code)?|voucher(?:\s*code)?|use\s+(?:the\s+)?code|with\s+(?:the\s+)?code)`;
// the code itself: 3–20 chars, letters/digits/-/_, at least one letter, written as a token
const CODE_RX = new RegExp(String.raw`${CUE}\s*[:：\-–«"'“]?\s*([A-Za-z0-9][A-Za-z0-9_-]{2,19})(?![A-Za-z0-9_-])`, "gi");
const STOP = new Set(["THE", "AND", "FOR", "YOUR", "HERE", "NOW", "THIS", "COPY", "APPLY", "BELOW", "ABOVE", "AT", "CHECKOUT", "TO", "GET", "OFF", "ON", "IN", "SAR", "SR", "USD", "HTTP", "HTTPS", "WWW", "PROMO", "CODE", "COUPON", "DISCOUNT", "VOUCHER", "SALE", "FREE", "SHIPPING", "NEW", "ALL", "ORDER", "ORDERS", "OFFER", "ONLY", "VALID", "WITH", "USE", "ENTER", "FIRST", "EXTRA"]);

const num = s => Number(String(s).replace(/,/g, ""));

// Conservative publication window for explicitly Saudi National Day campaign pages.
// September is a review window, not proof that any individual coupon works.
function outsideNationalDayWindow(pageUrl, evidence, now) {
  let path = "";
  try { path = decodeURIComponent(new URL(pageUrl).pathname).replace(/[-_]+/g, " "); } catch {}
  const cue = /(?:اليوم\s+الوطني|saudi\s+national\s+day|national\s+day)/iu;
  if (!cue.test(path) && !cue.test(String(evidence || ""))) return false;
  const month = new Intl.DateTimeFormat("en", { timeZone: "Asia/Riyadh", month: "numeric" }).format(now);
  return month !== "9";
}

export function extractCoupons(html, { sourceKey, store, pageUrl, now = Date.now() } = {}) {
  const text = visibleText(html)
    .replace(/[٠-٩]/g,c=>"٠١٢٣٤٥٦٧٨٩".indexOf(c))
    .replace(/[۰-۹]/g,c=>"۰۱۲۳۴۵۶۷۸۹".indexOf(c));
  const out = new Map();
  for (const m of text.matchAll(CODE_RX)) {
    const code = m[1];
    const up = code.toUpperCase();
    if (STOP.has(up) || !/[A-Za-z]/.test(code) || /^\d+$/.test(code)) continue;
    if (/^(https?|www)/i.test(code)) continue;
    // a real code is usually written in capitals or with digits; plain lowercase words are prose, not codes
    if (code === code.toLowerCase() && !/\d/.test(code)) continue;
    // A pipe separates independent banners/promotions; never borrow their terms.
    const left = text.lastIndexOf("|", m.index);
    const right = text.indexOf("|", m.index + m[0].length);
    const ctx = text.slice(Math.max(0, m.index - 160, left + 1),
      Math.min(text.length, m.index + 160, right < 0 ? text.length : right));
    if (outsideNationalDayWindow(pageUrl, ctx, now)) continue;
    const pct = ctx.match(/(?<![\d.])(\d{1,3}(?:\.\d{1,2})?)\s*(?:%|٪|في\s*المئة|percent)/i);
    const amt = ctx.match(/(?:خصم|discount|off|وفر)\D{0,12}(\d{1,4}(?:,\d{3})*)\s*(?:ريال|ر\.?س|SAR|SR)/i) || ctx.match(/(\d{1,4}(?:,\d{3})*)\s*(?:ريال|ر\.?س|SAR|SR)\s*(?:خصم|off|discount)/i);
    const minOrder = ctx.match(/(?:للطلبات|عند\s+الشراء|على\s+الطلبات|طلبات)\s*(?:فوق|أكثر\s+من|بقيمة|من)\s*(\d{2,5}(?:,\d{3})*)/i) || ctx.match(/(?:orders?|purchases?|spend)\s*(?:over|above|of|from)\s*(?:SAR|SR)?\s*(\d{2,5}(?:,\d{3})*)/i);
    const freeShip = /شحن\s+مجاني|توصيل\s+مجاني|free\s+(?:shipping|delivery)/i.test(ctx);
    const newCustomers = /أول\s+طلب|العملاء\s+الجدد|first\s+order|new\s+customers?/i.test(ctx);
    const expiry = ctx.match(/(?:ينتهي|حتى|لغاية|ساري\s+حتى|valid\s+(?:until|till|through)|ends?|expires?)\s*:?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[\/.-]\d{1,2}(?:[\/.-]\d{2,4})?)/i);
    const payment = ctx.match(/(تابي|تمارا|مدى|أبل\s?باي|Tabby|Tamara|mada|Apple\s?Pay|STC\s?Pay|Visa|Mastercard)/i);
    const discountType = pct ? "percent" : amt ? "amount" : freeShip ? "free_shipping" : "unspecified";
    const value = pct ? num(pct[1]) : amt ? num(amt[1]) : null;
    if (discountType === "percent" && !(value > 0 && value <= 90)) continue;
    const id = `${sourceKey}:${up}`;
    if (out.has(id)) continue;
    if (isExpiredCoupon({
      expiryText: expiry ? expiry[1] : null
    }, now)) continue;
    out.set(id, {
      id, code: up, sourceKey, store, sourceUrl: pageUrl,
      status: "official_announcement", statusAr: "معلن من المتجر على موقعه — لم يُجرَّب",
      discountType, discountValue: value, currency: discountType === "amount" ? "SAR" : null,
      minOrder: minOrder ? num(minOrder[1]) : null, freeShipping: freeShip || null,
      newCustomersOnly: newCustomers || null, paymentRestriction: payment ? payment[1] : null,
      expiryText: expiry ? expiry[1] : null,
      evidenceText: ctx.replace(/\s+/g, " ").trim().slice(0, 220),
      firstSeen: new Date(now).toISOString(), lastVerified: new Date(now).toISOString(),
    });
    if (out.size >= 5) break; // a homepage announcing more than a handful of codes is not a code banner
  }
  return [...out.values()];
}

// Merge this run's codes with the previous file: a store re-scanned this run is authoritative (codes it no
// longer shows are removed); codes from stores not scanned are kept until ttlHours after lastVerified.
export function mergeCoupons(previous, fresh, { scannedKeys, now = Date.now(), ttlHours = 48 }) {
  const allowed = c =>
    !isExpiredCoupon(c,now) &&
    (
      c.status !== "official_announcement" ||
      !outsideNationalDayWindow(
        c.sourceUrl,c.evidenceText,now
      )
    );
  const accepted = fresh.filter(allowed);
  const freshIds = new Set(accepted.map(c => c.id));
  let expired = fresh.length - accepted.length;
  const kept = (previous || []).filter(c => {
    if (freshIds.has(c.id)) return false;
    if (!allowed(c)) { expired++; return false; }
    if (scannedKeys.has(c.sourceKey)) { expired++; return false; }
    const t = Date.parse(c.lastVerified);
    if (!Number.isFinite(t) || now - t > ttlHours * 3_600_000) { expired++; return false; }
    return true;
  });
  const prevById = new Map((previous || []).map(c => [c.id, c]));
  const merged = [...accepted.map(c => ({ ...c, firstSeen: prevById.get(c.id)?.firstSeen || c.firstSeen })), ...kept];
  const deduplicated=uniqueCoupons(merged);
  return {
    coupons:deduplicated,
    expired
  };
}
