// Detect the e-commerce platform of a storefront from its HTML, so one adapter serves many stores.
const RULES = [
  ["shopify", /cdn\.shopify\.com|Shopify\.theme|shopify-section|window\.Shopify\b/i],
  ["salla", /cdn\.salla\.(?:sa|network)|window\.salla\b|salla-[a-z-]+=|s-salla|assets\.salla/i],
  ["zid", /zidcdn|cdn\.zid\.sa|media\.zid\.store|zid-theme|window\.zid\b/i], // asset hosts only: a link to a Zid store is not a Zid store
  ["woocommerce", /wp-content\/plugins\/woocommerce|class=["'][^"']*woocommerce|wc-block-/i],
  ["magento", /Magento_[A-Z]|data-mage-init|mage\/cookies|\/static\/version\d+\/frontend\//i],
  ["sfcc", /demandware\.static|\/on\/demandware\.store\/|dwvar_/i],
  ["bigcommerce", /cdn\d*\.bigcommerce\.com|stencil-utils/i],
  ["prestashop", /var prestashop\s*=|\/modules\/ps_[a-z]/i],
  ["opencart", /index\.php\?route=(?:product|common)\//i],
];

export function detectPlatform(html = "") {
  const b = String(html || "");
  for (const [name, rx] of RULES) if (rx.test(b)) return name;
  return "unknown";
}

/** Shopify exposes the visitor currency and conversion rate; products.json prices are in the shop base currency. */
export function shopifyCurrency(html = "") {
  const m = String(html).match(/Shopify\.currency\s*=\s*\{([^}]*)\}/);
  if (!m) return null;
  const active = (m[1].match(/"active"\s*:\s*"([A-Z]{3})"/) || [])[1] || null;
  const rate = Number((m[1].match(/"rate"\s*:\s*"?([\d.]+)"?/) || [])[1]);
  if (!active) return null;
  // Base currency equals the active one only when the presentment rate is 1.
  return Number.isFinite(rate) && Math.abs(rate - 1) < 1e-9 ? active : null;
}

export function adapterFor(platform) {
  if (platform === "shopify") return "shopify_json";
  if (platform === "woocommerce") return "woo_store_api";
  return "jsonld_sitemap";
}
