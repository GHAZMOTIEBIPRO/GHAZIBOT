// PROJECT 11 — AUTONOMOUS STORE VERIFICATION
// Decides from public evidence on the store's own pages whether it sells in Saudi Arabia, so the owner does
// not verify stores by hand. Only VERIFIED_LOCAL / VERIFIED_INTERNATIONAL stores may publish deals;
// everything the engine cannot decide goes to a separate review queue.
//
// Hardened after review: signals are read from visible text only (scripts, styles and attributes stripped),
// phone / CR / VAT need their label, GCC-wide signals (tabby, tamara, "المملكة", the generic rial sign) are
// not Saudi evidence, and a store hosted under a platform path does not inherit the platform's .sa domain.
export const STORE_STATES = ["DISCOVERED", "PROBING", "VERIFIED_LOCAL", "VERIFIED_INTERNATIONAL", "SHIPPING_UNCERTAIN", "UNVERIFIED", "BLOCKED", "SUSPENDED"];

const FOREIGN_CURRENCIES = /\b(AED|KWD|QAR|BHD|OMR|EGP|USD|EUR|GBP|TRY|JOD|MAD)\b/g;
const AR_DIGITS = "٠١٢٣٤٥٦٧٨٩", FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
export const latinDigits = s => String(s).replace(/[٠-٩]/g, d => AR_DIGITS.indexOf(d)).replace(/[۰-۹]/g, d => FA_DIGITS.indexOf(d));

/** Visible text only: no scripts, styles, comments or attribute values (IDs, colours, timestamps live there). */
export function visibleText(html = "") {
  return latinDigits(String(html)
    .replace(/<script\b[\s\S]*?<\/script>/gi, " ")
    .replace(/<style\b[\s\S]*?<\/style>/gi, " ")
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&"))
    .replace(/\s+/g, " ");
}

const PHONE_LABEL = "(?:هاتف|جوال|الجوال|واتساب|واتس|اتصل|تواصل|الهاتف|رقم التواصل|خدمة العملاء|Tel|Phone|Mobile|WhatsApp|Call)";
const SAUDI_CITY = "(?:الرياض|جدة|جده|الدمام|مكة|المدينة المنورة|الخبر|الطائف|بريدة|تبوك|أبها|حائل|نجران|جازان|الأحساء|ينبع|Riyadh|Jeddah|Dammam|Makkah|Mecca|Madinah|Khobar)";

/** Extract verification signals from a store's home page (and optionally its shipping/terms page). */
export function storeSignals({ origin, html = "", policyText = "", storefrontUrl = null }) {
  let host = "", path = "";
  try { const u = new URL(origin); host = u.hostname.toLowerCase(); path = u.pathname.toLowerCase().replace(/\/$/, ""); } catch {}
  const b = String(html);
  const text = `${visibleText(b)} ${visibleText(policyText)}`;
  const s = {};
  // A store hosted under a path of a platform domain (e.g. platform.sa/<store>) does not own that domain.
  s.tld_sa = /\.(sa|com\.sa|net\.sa|org\.sa)$/.test(host) && !path;
  // a Saudi storefront: sa./ksa. host, or a /en-sa/ path — on the origin itself or on the store page we actually loaded
  const sfPath = (() => { try { return storefrontUrl ? new URL(storefrontUrl).pathname.toLowerCase() : ""; } catch { return ""; } })();
  s.storefront_sa = /(^|\.)(sa|ksa|saudi|en-saudi|ar-saudi)\./.test(host) || /^\/(en|ar)[-_]sa(\/|$)/.test(path) || /^\/(en|ar)[-_]sa(\/|$)/.test(sfPath);
  const shopCur = (b.match(/Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"([A-Z]{3})"/) || [])[1];
  const ogCur = (b.match(/(?:og:price:currency|product:price:currency)["'][^>]*content=["']([A-Z]{3})/i) || [])[1];
  const ldCur = [...b.matchAll(/"priceCurrency"\s*:\s*"([A-Z]{3})"/g)].map(m => m[1]);
  // SAR next to a price, Salla's riyal icon, or the new Saudi riyal sign (U+20C1). The generic rial sign ﷼ is not Saudi-specific.
  const sarPrices = (text.match(/(?:\bSAR|ر\.س|ريال\s*سعودي|⃁)\s?\d|\d[\d.,]*\s?(?:SAR\b|ر\.س|ريال\s*سعودي|⃁)/g) || []).length + (b.match(/sicon-sar\b/g) || []).length;
  const currencies = new Set([shopCur, ogCur, ...ldCur].filter(Boolean));
  s.currency_sar = currencies.has("SAR") || (currencies.size === 0 && sarPrices >= 2);
  s.currency_foreign_only = currencies.size > 0 && !currencies.has("SAR");
  s.foreign_currency_mentions = (text.match(FOREIGN_CURRENCIES) || []).length;
  s.country_sa = /"addressCountry"\s*:\s*"(?:SA|SAU|Saudi Arabia)"/i.test(b);
  s.shopify_visitor_sa = /Shopify\.country\s*=\s*"SA"/.test(b); // the visitor's country, not the merchant's: supporting only
  s.hreflang_sa = /hreflang=["'](?:ar|en)-sa["']/i.test(b);    // a Saudi variant exists somewhere: supporting only
  // Only unambiguous Saudi numbers: +966 / 00966, or the Saudi 920 unified number. A local "05x" number is
  // also a UAE mobile format and a Moroccan landline prefix, so it is never identity evidence.
  s.phone_966 = /(?<![\d\w#])(?:\+|00)\s?966[\s-]?(?:5\d|1\d)(?:[\s-]?\d){7}(?!\d)|(?<![\d\w#])920\s?\d{3}\s?\d{3}(?!\d)/.test(text);
  s.phone_labelled = new RegExp(`${PHONE_LABEL}`, "i").test(text);
  const VAT_RX = /(?:الرقم\s*الضريبي|الرقم\s*الضريبى|رقم\s*ضريبي|ضريبة\s*القيمة\s*المضافة|VAT\s*(?:No\.?|Number|Reg(?:istration)?\.?(?:\s*No\.?)?|ID)?\s*[:#]?)[^\d]{0,30}(3\d{13}3)(?!\d)/gi;
  const CR_RX = /(?:السجل\s*التجاري|رقم\s*السجل|س\.\s?ت|(?:Commercial\s+Registration|\bC\.R\.|\bCR\b)(?:\s*(?:No\.?|Number))?)[^\d]{0,25}([1-7]\d{9})(?!\d)/g;
  // public business identifiers printed by the store itself (used to detect the same identity on several domains)
  s.vat_ids = [...new Set([...text.matchAll(VAT_RX)].map(m => m[1]))].slice(0, 3);
  s.cr_ids = [...new Set([...text.matchAll(CR_RX)].map(m => m[1]))].slice(0, 3);
  s.vat_sa = s.vat_ids.length > 0;
  s.cr_sa = s.cr_ids.length > 0;
  s.sbc_or_maroof = /(?:maroof\.sa|business\.sa|eauthenticate\.sa|المركز\s*السعودي\s*للأعمال|منصة\s*الأعمال|موثق\s*(?:في|من)\s*(?:معروف|المركز))/i.test(`${text} ${b.match(/href=["'][^"']*(?:maroof\.sa|business\.sa)[^"']*["']/i)?.[0] || ""}`);
  s.arabic_ui = /<html[^>]+(?:lang=["']ar|dir=["']rtl)/i.test(b);
  s.local_payments = /\bmada\b|مدى|\bSTC\s?Pay\b|اس\s*تي\s*سي\s*باي/i.test(text); // tabby/tamara are GCC-wide: not counted
  s.ships_saudi_text = new RegExp(`(?:ship(?:ping|s)?\\s+(?:to|across|within)\\s+(?:all\\s+(?:cities|regions)\\s+of\\s+)?(?:the\\s+)?(?:Kingdom\\s+of\\s+)?Saudi(?:\\s+Arabia)?|delivery\\s+(?:across|within|in|to)\\s+(?:the\\s+)?(?:KSA|Saudi(?:\\s+Arabia)?)|(?:الشحن|التوصيل)[^.]{0,40}(?:السعودية|المملكة\\s+العربية\\s+السعودية|${SAUDI_CITY}))`, "i").test(text);
  s.saudi_cities = (text.match(new RegExp(SAUDI_CITY, "g")) || []).length;
  return s;
}

/**
 * Status from signals. Strong identity = own .sa domain, Saudi phone, Saudi VAT, Saudi CR, SBC/Maroof, Saudi address.
 * registryHint: "local" | "sa_storefront" | null (curated V4 sources) — may confirm, never overrides contrary evidence.
 */
export function decideStatus(sig, { registryHint = null } = {}) {
  const identity = ["tld_sa", "phone_966", "vat_sa", "cr_sa", "sbc_or_maroof", "country_sa"].filter(k => sig[k]);
  const supporting = ["arabic_ui", "local_payments", "ships_saudi_text", "hreflang_sa", "shopify_visitor_sa"].filter(k => sig[k]).concat(sig.saudi_cities >= 2 ? ["saudi_cities"] : []);
  const reasons = [...identity, ...supporting];
  if (sig.currency_foreign_only && !sig.storefront_sa) return { status: "SHIPPING_UNCERTAIN", reasons: ["foreign_currency_only", ...reasons], confidence: 0.3 };
  // Hard identity: VAT / CR / SBC-Maroof / Saudi address, and an OWN .sa or .com.sa domain — SaudiNIC only
  // registers .com.sa for entities with a valid Saudi CR and .sa for Saudi-registered entities or trademarks
  // (https://nic.sa/en/help/regulation §4-3). A phone alone is never enough.
  const hard = identity.filter(k => ["vat_sa", "cr_sa", "sbc_or_maroof", "country_sa", "tld_sa"].includes(k)).length;
  if (sig.currency_sar && sig.tld_sa && !sig.currency_foreign_only) return { status: "VERIFIED_LOCAL", reasons: ["currency_sar", "saudinic_registered_domain", ...reasons], confidence: Math.min(1, 0.75 + 0.05 * (identity.length + supporting.length)) };
  if (sig.currency_sar && identity.length >= 2 && (hard >= 1 || supporting.length >= 1)) return { status: "VERIFIED_LOCAL", reasons: ["currency_sar", ...reasons], confidence: Math.min(1, 0.6 + 0.1 * (identity.length + supporting.length)) };
  if (sig.currency_sar && hard >= 1 && supporting.length >= 2) return { status: "VERIFIED_LOCAL", reasons: ["currency_sar", ...reasons], confidence: 0.75 };
  if (sig.currency_sar && sig.storefront_sa) return { status: "VERIFIED_INTERNATIONAL", reasons: ["currency_sar", "storefront_sa", ...reasons], confidence: 0.8 };
  if (registryHint === "local" && sig.currency_sar && identity.length + supporting.length >= 1) return { status: "VERIFIED_LOCAL", reasons: ["registry_local", "currency_sar", ...reasons], confidence: 0.7 };
  if (registryHint === "sa_storefront" && sig.currency_sar) return { status: "VERIFIED_INTERNATIONAL", reasons: ["registry_sa_storefront", "currency_sar", ...reasons], confidence: 0.7 };
  if (sig.ships_saudi_text || sig.currency_sar || identity.length) return { status: "SHIPPING_UNCERTAIN", reasons: [sig.currency_sar ? "currency_sar" : "no_sar_currency", ...reasons], confidence: 0.4 };
  return { status: "UNVERIFIED", reasons: reasons.length ? reasons : ["no_saudi_signals"], confidence: 0.1 };
}

/**
 * Three distinct levels — never treated as the same thing:
 *  IDENTITY_DOCUMENTED : the store's own site prints a Saudi VAT or CR number AND links to the official
 *                        SBC/Maroof page. (The official registers themselves are not queried automatically:
 *                        no public, terms-cleared API was found; see docs.) This is documentation, not proof.
 *  SERVES_SAUDI        : evidence that it sells to Saudi Arabia (SAR prices + Saudi signals / Saudi storefront).
 *  UNVERIFIED          : neither.
 * A cloned identity (the same VAT/CR on another domain) cancels both.
 */
export function identityLevel(sig, status, { identityConflict = false } = {}) {
  if (identityConflict) return "IDENTITY_CONFLICT";
  if (sig.tld_sa) return "IDENTITY_REGISTRY_BACKED"; // own .sa/.com.sa: the registry checked the entity at registration
  if ((sig.vat_sa || sig.cr_sa) && sig.sbc_or_maroof) return "IDENTITY_DOCUMENTED";
  if (/^VERIFIED_/.test(status)) return "SERVES_SAUDI";
  return "UNVERIFIED";
}

const registrable = host => { const p = String(host || "").toLowerCase().replace(/^www\./, "").split("."); return p.slice(-(/\.(com|net|org)\.sa$/.test(host) ? 3 : 2)).join("."); };

/** Business identifiers seen on more than one registrable domain -> the domains involved. */
export function identityConflicts(entries) {
  const byId = new Map();
  for (const { key, origin, signals } of entries) {
    for (const id of [...(signals?.vat_ids || []).map(v => `vat:${v}`), ...(signals?.cr_ids || []).map(c => `cr:${c}`)]) {
      let d; try { d = registrable(new URL(origin).hostname); } catch { continue; }
      if (!byId.has(id)) byId.set(id, new Map());
      const keys = byId.get(id).get(d) || new Set();
      keys.add(key);
      byId.get(id).set(d, keys);
    }
  }
  const conflicted = new Set();
  for (const [, domains] of byId) if (domains.size > 1) for (const keys of domains.values()) for (const k of keys) conflicted.add(k);
  return conflicted;
}

/** Evidence level consumed by Price Truth. */
export function shippingEvidenceForStatus(status) {
  if (status === "VERIFIED_LOCAL") return "local_context";
  if (status === "VERIFIED_INTERNATIONAL") return "sa_storefront";
  return "unknown";
}

/** Same-site link to a shipping / delivery / terms page, for stores the home page alone cannot decide. */
export function policyLink(html = "", origin = "") {
  for (const m of String(html).matchAll(/<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]{0,200}?)<\/a>/gi)) {
    const text = `${m[1]} ${m[2].replace(/<[^>]*>/g, " ")}`;
    if (!/(shipping|delivery|الشحن|التوصيل|سياسة|policies\/shipping|terms|الشروط|about|من نحن)/i.test(text)) continue;
    try { const u = new URL(m[1], origin); if (u.hostname.replace(/^www\./, "") === new URL(origin).hostname.replace(/^www\./, "")) return u.toString(); } catch {}
  }
  return null;
}
