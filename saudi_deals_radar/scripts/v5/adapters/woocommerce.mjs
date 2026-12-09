// WooCommerce adapter: public Store API (/wp-json/wc/store/v1/products?on_sale=true).
// Prices come in minor units; regular_price is the store-declared previous price.
import { inferCondition, sizeToken, cleanText, sameSiteUrl, absoluteUrl } from "../normalize.mjs";
import { rotatingCatalogPage } from "../catalog-cursor.mjs";

function minor(v, unit) {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return null;
  return Math.round((n / 10 ** (Number(unit) || 0)) * 100) / 100;
}

export function wooProductsToObservations(products, { sourceKey, observedAt, origin }) {
  const out = [];
  const rejected = { variable_price_range: 0, no_price: 0 };
  for (const p of products || []) {
    const pr = p.prices || {};
    // Variable products expose a min/max range: the "previous" price may belong to another variant. Skip.
    if (pr.price_range && pr.price_range.min_amount !== pr.price_range.max_amount) { rejected.variable_price_range++; continue; }
    const unit = pr.currency_minor_unit ?? 2;
    const price = minor(pr.price ?? pr.sale_price, unit);
    const regular = minor(pr.regular_price, unit);
    if (!price) { rejected.no_price++; continue; }
    const title = cleanText(p.name);
    out.push({
      sourceKey, platform: "woocommerce", adapter: "woo_store_api",
      productId: String(p.id), variantId: null, sku: p.sku || null, gtin: null, mpn: null, brand: p.brands?.[0]?.name || null,
      title, size: sizeToken(title), condition: inferCondition(title, cleanText(p.short_description || "")),
      productUrl: sameSiteUrl(p.permalink, origin), imageUrl: absoluteUrl(p.images?.[0]?.src || "", origin),
      currency: pr.currency_code || null, currentPrice: price,
      declaredPrevious: regular && regular > price ? regular : null,
      declaredPreviousKind: regular && regular > price ? "regular_price" : null,
      availability: p.is_in_stock === true ? "in_stock" : p.is_in_stock === false ? "out_of_stock" : "unknown",
      category: p.categories?.[0]?.name || null,
      observedAt,
    });
  }
  return { observations: out, rejected };
}

export async function runWoo({ client, source, origin, observedAt, state = {}, maxPages = 5, log = () => {} }) {
  const observations = [];
  const trace = [];
  const rejected = {};
  for (let page = 1; page <= maxPages; page++) {
    const url = `${origin}/wp-json/wc/store/v1/products?on_sale=true&per_page=100&page=${page}`;
    const r = await client.getJson(url);
    trace.push({ url, kind: r.kind, status: r.status });
    if (r.kind !== "ok" || !Array.isArray(r.json) || !r.json.length) break;
    const res = wooProductsToObservations(r.json, { sourceKey: source.key, observedAt, origin });
    observations.push(...res.observations);
    for (const [k, v] of Object.entries(res.rejected)) rejected[k] = (rejected[k] || 0) + v;
    if (r.json.length < 100) break;
  }
  let extra={observations:[],trace:[],statePatch:{}};
  if(!trace.some(x=>["refused","challenge","rate_limited","host_backed_off","robots_disallowed","deadline"].includes(x.kind))) extra=await rotatingCatalogPage({client,state,key:"wooCatalogPage",pageSize:100,urlFor:page=>`${origin}/wp-json/wc/store/v1/products?per_page=100&page=${page}`,read:j=>j,convert:rows=>wooProductsToObservations(rows,{sourceKey:source.key,origin,observedAt}).observations});
  const unique=new Map();for(const row of [...observations,...extra.observations])if(!unique.has(row.productId))unique.set(row.productId,row);
  log({adapter:"woo_store_api",source:source.key,observations:unique.size,catalogNextPage:extra.statePatch.wooCatalogPage??null});
  return {observations:[...unique.values()],trace:[...trace,...extra.trace],rejected,statePatch:extra.statePatch};
}
