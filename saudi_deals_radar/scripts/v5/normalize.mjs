// Shared normalisation helpers for product observations.
import crypto from "node:crypto";

export const sha = s => crypto.createHash("sha256").update(String(s)).digest("hex");

export function toNumber(v) {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "number") return Number.isFinite(v) && v > 0 ? v : null;
  if (typeof v !== "string") return null;
  let s = v.normalize("NFKC").trim()
    .replace(/[٠-٩]/g, d => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/[۰-۹]/g, d => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "")
    .replace(/ر\s*\.\s*س\.?/g, " ")
    .replace(/٬/g, ",").replace(/٫/g, ".").trim();
  // This parser receives one amount, never an entire listing or savings percentage.
  if (/[%٪−–—()\-]/.test(s)) return null;
  const amount=s.match(/^[^\d.,]*((?:\d[\d., ]*|\.\d+))[^\d.,]*$/u);
  if (!amount) return null;
  s=amount[1].trim();
  if (/^\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?$/.test(s)) s=s.replace(/ /g,"");
  if (/^\d{1,3}(?:,\d{3})+(?:\.\d+)?$/.test(s)) s=s.replace(/,/g,"");
  else if (/^\d{1,3}(?:\.\d{3})+,\d{1,2}$/.test(s)) s=s.replace(/\./g,"").replace(",",".");
  else if (/^\d{1,3}(?:\.\d{3}){2,}$/.test(s)) s=s.replace(/\./g,"");
  else if (/^\d+,\d{1,2}$/.test(s)) s=s.replace(",",".");
  if (!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(s)) return null;
  const n = Number(s);
  return Number.isFinite(n) && n > 0 ? n : null;
}

const CONDITION_RX = [
  ["refurbished", /\b(refurbished|renewed|reconditioned)\b|مجدد|مُجدد/i],
  ["used", /\b(pre-?owned|used|second[- ]hand)\b|مستعمل|مستخدم/i],
  ["open_box", /\bopen[- ]box\b|علبة مفتوحة/i],
];

export function inferCondition(...texts) {
  const t = texts.filter(Boolean).join(" ");
  for (const [c, rx] of CONDITION_RX) if (rx.test(t)) return c;
  return "new";
}

export function schemaCondition(itemCondition = "") {
  const c = String(itemCondition).toLowerCase();
  if (c.includes("refurbished")) return "refurbished";
  if (c.includes("used")) return "used";
  if (c.includes("damaged")) return "used";
  if (c.includes("new")) return "new";
  return null;
}

// Size / volume / capacity token used for identity and matching (50ml != 100ml).
export function sizeToken(...texts) {
  const t = texts.filter(Boolean).join(" ").toLowerCase();
  const m = t.match(/(\d+(?:[.,]\d+)?)\s?(ml|مل|l\b|لتر|g\b|gm|غرام|جم|kg|كجم|oz|fl\.? ?oz|gb|tb|جيجا|تيرا|inch|بوصة|"|cm|سم|mah)/i);
  if (!m) return null;
  const unitMap = { "مل": "ml", "لتر": "l", "غرام": "g", "جم": "g", "gm": "g", "كجم": "kg", "جيجا": "gb", "تيرا": "tb", "بوصة": "inch", '"': "inch", "سم": "cm" };
  let unit = m[2].toLowerCase().replace(/\s|\./g, "");
  unit = unitMap[unit] || unit;
  return `${Number(m[1].replace(",", "."))}${unit}`;
}

// Store APIs (e.g. WooCommerce) return titles with HTML entities ("&#8211;"): decode them to text once.
// The site always escapes text on output, so a decoded "<" can never become markup.
const NAMED = { nbsp: " ", amp: "&", quot: '"', apos: "'", lt: "<", gt: ">", ndash: "–", mdash: "—", lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”", hellip: "…", times: "×", reg: "®", trade: "™", copy: "©" };
export function cleanText(s = "") {
  return String(s).replace(/<[^>]*>/g, " ")
    .replace(/&#x([0-9a-f]{1,6});/gi, (m, h) => { const c = parseInt(h, 16); return c > 0 && c <= 0x10ffff ? String.fromCodePoint(c) : " "; })
    .replace(/&#(\d{1,7});/g, (m, d) => { const c = Number(d); return c > 0 && c <= 0x10ffff ? String.fromCodePoint(c) : " "; })
    .replace(/&([a-z]+);/gi, (m, n) => NAMED[n.toLowerCase()] ?? m)
    .replace(/\s+/g, " ").trim();
}

export function absoluteUrl(input, base) {
  try {
    const u = new URL(String(input || "").trim(), base);
    if (!["http:", "https:"].includes(u.protocol)) return null;
    // tracking and session parameters would make one product look new on every run
    for (const k of [...u.searchParams.keys()]) if (/^(utm_|gclid|fbclid|msclkid|aff|affiliate|ref$|sid$|_sid$|_pos$|_ss$|_psq$|_v$|_fid$|session|jsessionid|srsltid)/i.test(k)) u.searchParams.delete(k);
    u.searchParams.sort();
    u.hash = "";
    return u.toString();
  } catch { return null; }
}

/** http(s) URL on the store's own site (apex/www/subdomain), else null. Blocks javascript:, data:, foreign hosts. */
export function sameSiteUrl(input, origin) {
  const u = absoluteUrl(input, origin);
  if (!u) return null;
  const site = h => h.replace(/^www\./, "").split(".").slice(-2).join(".");
  try { return site(new URL(u).hostname) === site(new URL(origin).hostname) ? u : null; } catch { return null; }
}

/** Identity key of one sellable unit: same source, same product, same variant, same condition. */
export function identityKey(o) {
  // currency is part of the unit: the same item served in USD to a US runner is not a price drop from SAR
  const parts = [o.sourceKey, o.productId || o.sku || o.productUrl, o.variantId || o.size || "", o.condition || "new", o.currency || ""];
  if (o.seller) parts.push(`seller:${String(o.seller).toLowerCase().trim()}`); // marketplaces: each seller has its own price history
  return sha(parts.join("|")).slice(0, 32);
}

/** Cross-store matching key: only strong identifiers (GTIN / brand+MPN). Never title similarity alone. */
/** GTIN-8/12/13/14 with a valid mod-10 check digit and not a placeholder (all zeros / repeated digit). */
export function validGtin(raw) {
  const g = String(raw || "").replace(/\D/g, "");
  if (![8, 12, 13, 14].includes(g.length) || /^(\d)\1+$/.test(g)) return null;
  const digits = g.split("").map(Number);
  const check = digits.pop();
  const sum = digits.reverse().reduce((s, d, i) => s + d * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (sum % 10)) % 10 === check ? g.padStart(14, "0") : null;
}

export function matchKey(o) {
  const gtin = validGtin(o.gtin);
  // size is part of the key too: stores sometimes reuse one barcode across sizes
  if (gtin) return `gtin:${gtin}|${o.size || ""}|${o.condition || "new"}`;
  if (o.brand && o.mpn) return `mpn:${String(o.brand).toLowerCase().trim()}|${String(o.mpn).toLowerCase().trim()}|${o.size || ""}|${o.condition || "new"}`;
  return null;
}
