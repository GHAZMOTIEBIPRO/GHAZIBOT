// Shopify adapter: public storefront JSON (/collections/<handle>/products.json, /products.json).
// One observation per variant, so size/volume never mixes. compare_at_price is a store-declared previous price.
import { toNumber, inferCondition, sizeToken, cleanText } from "../normalize.mjs";
import { rotatingCatalogPage, scanSalePages } from "../catalog-cursor.mjs";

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
    if (m) { try { handles.add(decodeURIComponent(m[1])); } catch { /* malformed URL */ } }
  }
  return [...handles];
}

export async function runShopify({ client, source, origin, currency, observedAt, homeHtml = "", state = {}, maxPages = 4, maxObservations = 800, log = () => {} }) {
  const handles = [...new Set([...shopifyHandlesFromPages(source.pages), ...shopifyHandlesFromHtml(homeHtml), ...DEFAULT_SALE_HANDLES])];
  const observations = [],trace=[];
  const start=Math.max(0,Math.floor(Number(state.shopifySaleHandle)||0))%Math.max(1,handles.length);
  const oldPages=state.shopifySalePages||{};
  const pages=Object.fromEntries(handles.map(h=>[h,Object.hasOwn(oldPages,h)?oldPages[h]:1]));
  const oldOffsets=state.shopifySaleOffsets||{};
  const offsets=Object.fromEntries(handles.map(h=>[h,Object.hasOwn(oldOffsets,h)?oldOffsets[h]:0]));
  let nextHandle=start,saleCollectionsFound=0;
  for(let i=0;i<handles.length&&observations.length<maxObservations;i++){
    const index=(start+i)%handles.length,h=handles[index];
    const result=await scanSalePages({client,startPage:pages[h],startOffset:offsets[h],pageSize:250,maxPages,maxObservations:maxObservations-observations.length,
      urlFor:page=>`${origin}/collections/${encodeURIComponent(h)}/products.json?limit=250&page=${page}`,
      read:j=>j?.products,convert:rows=>({observations:shopifyProductsToObservations(rows,{sourceKey:source.key,origin,currency,observedAt,saleCollection:h})})});
    pages[h]=result.nextPage; offsets[h]=result.nextOffset;
    observations.push(...result.observations);trace.push(...result.trace);
    if(result.observations.length)saleCollectionsFound++;
    if(result.trace.some(x=>["refused","challenge","rate_limited","host_backed_off","robots_disallowed","deadline"].includes(x.kind))){nextHandle=index;break;}
    nextHandle=(index+1)%handles.length;
  }
  const saleRows=observations.slice(0,maxObservations);
  let extra={observations:[],trace:[],statePatch:{}};
  if(!trace.some(x=>["refused","challenge","rate_limited","host_backed_off","robots_disallowed","deadline"].includes(x.kind))) extra=await rotatingCatalogPage({client,state,key:"shopifyCatalogPage",maxPages:/^VERIFIED_/.test(state.verification?.status||"")?3:1,pageSize:250,urlFor:page=>`${origin}/products.json?limit=250&page=${page}`,read:j=>j?.products,convert:rows=>shopifyProductsToObservations(rows,{sourceKey:source.key,origin,currency,observedAt})});
  const unique=new Map();
  for(const row of [...saleRows,...extra.observations]){const key=`${row.productId}:${row.variantId}`;if(!unique.has(key))unique.set(key,row);}
  log({adapter:"shopify_json",source:source.key,collections:saleCollectionsFound,observations:unique.size,catalogNextPage:extra.statePatch.shopifyCatalogPage??null});
  return {observations:[...unique.values()],trace:[...trace,...extra.trace],statePatch:{...extra.statePatch,shopifySaleHandle:nextHandle,shopifySalePages:pages,shopifySaleOffsets:offsets}};
}
