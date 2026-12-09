// Shopify adapter: public storefront JSON (/collections/<handle>/products.json, /products.json).
// One observation per variant, so size/volume never mixes. compare_at_price is a store-declared previous price.
import { toNumber, inferCondition, sizeToken, cleanText } from "../normalize.mjs";
import { rotatingCatalogPage } from "../catalog-cursor.mjs";

const DEFAULT_SALE_HANDLES = ["sale", "outlet", "clearance"];
const SALE_HANDLE_RX = /(sale|outlet|clearance|offer|deal|promo|discount|last-chance|final|flash|black-friday|white-friday|national-day|founding|تخفيض|عروض|خصم|تصفية)/i;

/** Sale collection handles linked from the store's own home page. */
export function shopifyHandlesFromHtml(html = "") {
  const out = new Set();
  for (const m of String(html).matchAll(/href=["'][^"']*\/collections\/([^/?#"']+)/gi)) {
    let h; try { h = decodeURIComponent(m[1]); } catch { h = m[1]; }
    if (SALE_HANDLE_RX.test(h)) out.add(h);
  }
  return [...out].slice(0, 8);
}

export function shopifyProductsToObservations(products, { sourceKey, origin, currency, observedAt, saleCollection = null }) {
  const out = [];
  for (const p of products || []) {
    const image = p.images?.[0]?.src || p.image?.src || null;
    const variants = p.variants || [];
    const availableShare = variants.length > 1 ? variants.filter(v => v.available === true).length / variants.length : null;
    const tags = Array.isArray(p.tags) ? p.tags : typeof p.tags === "string" ? p.tags.split(",").map(t => t.trim()) : [];
    for (const v of p.variants || []) {
      const price = toNumber(v.price);
      if (!price) continue;
      const compare = toNumber(v.compare_at_price);
      const variantTitle = v.title && v.title !== "Default Title" ? cleanText(v.title) : "";
      out.push({
        sourceKey, platform: "shopify", adapter: "shopify_json",
        productId: String(p.id), variantId: String(v.id), sku: v.sku || null, gtin: v.barcode || null, mpn: null,
        brand: p.vendor || null,
        title: cleanText(p.title) + (variantTitle ? ` — ${variantTitle}` : ""),
        size: sizeToken(variantTitle, p.title),
        condition: inferCondition(p.title, (p.tags || []).join?.(" ") || p.tags, p.product_type),
        productUrl: `${origin}/products/${p.handle}${p.variants.length > 1 ? `?variant=${v.id}` : ""}`,
        imageUrl: image ? (image.startsWith("//") ? "https:" + image : image) : null,
        currency, currentPrice: price,
        declaredPrevious: compare && compare > price ? compare : null,
        declaredPreviousKind: compare && compare > price ? "compare_at" : null,
        availability: v.available === true ? "in_stock" : v.available === false ? "out_of_stock" : "unknown",
        category: p.product_type || null,
        // clearance evidence for long-running cuts (scripts/v6/clearance.mjs)
        saleCollection, tags: tags.slice(0, 20), siblingAvailableShare: availableShare,
        observedAt,
      });
    }
  }
  return out;
}

export function shopifyHandlesFromPages(pages = []) {
  const handles = new Set();
  for (const p of pages) {
    const m = String(p.url || p).match(/\/collections\/([^/?#]+)/);
    if (m) handles.add(decodeURIComponent(m[1]));
  }
  return [...handles];
}

export async function runShopify({ client, source, origin, currency, observedAt, homeHtml = "", state = {}, maxPages = 4, maxObservations = 800, log = () => {} }) {
  const handles = [...new Set([...shopifyHandlesFromPages(source.pages), ...shopifyHandlesFromHtml(homeHtml), ...DEFAULT_SALE_HANDLES])];
  const observations = [];
  const trace = [];
  let saleCollectionsFound = 0;
  for (const h of handles) {
    if (observations.length >= maxObservations) break;
    for (let page = 1; page <= maxPages; page++) {
      const url = `${origin}/collections/${encodeURIComponent(h)}/products.json?limit=250&page=${page}`;
      const r = await client.getJson(url);
      trace.push({ url, kind: r.kind, status: r.status });
      if (r.kind !== "ok" || !Array.isArray(r.json?.products)) break;
      if (!r.json.products.length) break;
      if (page === 1) saleCollectionsFound++;
      observations.push(...shopifyProductsToObservations(r.json.products, { sourceKey: source.key, origin, currency, observedAt, saleCollection: h }));
      if (r.json.products.length < 250) break;
    }
    if (trace.at(-1) && ["refused", "challenge", "rate_limited", "host_backed_off", "robots_disallowed"].includes(trace.at(-1).kind)) break;
  }
  const saleRows=observations.slice(0,maxObservations);
  let extra={observations:[],trace:[],statePatch:{}};
  if(!trace.some(x=>["refused","challenge","rate_limited","host_backed_off","robots_disallowed","deadline"].includes(x.kind))) extra=await rotatingCatalogPage({client,state,key:"shopifyCatalogPage",pageSize:250,urlFor:page=>`${origin}/products.json?limit=250&page=${page}`,read:j=>j?.products,convert:rows=>shopifyProductsToObservations(rows,{sourceKey:source.key,origin,currency,observedAt})});
  const unique=new Map();
  for(const row of [...saleRows,...extra.observations]){const key=`${row.productId}:${row.variantId}`;if(!unique.has(key))unique.set(key,row);}
  log({adapter:"shopify_json",source:source.key,collections:saleCollectionsFound,observations:unique.size,catalogNextPage:extra.statePatch.shopifyCatalogPage??null});
  return {observations:[...unique.values()],trace:[...trace,...extra.trace],statePatch:extra.statePatch};
}
