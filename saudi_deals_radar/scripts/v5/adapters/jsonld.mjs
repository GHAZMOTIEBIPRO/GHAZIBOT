// Generic adapter for any storefront that publishes schema.org Product data (Salla, Zid, Magento,
// SFCC, custom). Product URLs come from the store's own sale/listing pages and XML sitemaps
// (incremental: a cursor walks the sitemap across runs). Every product page is checked individually.
import { validGtin, toNumber, inferCondition, schemaCondition, sizeToken, cleanText, absoluteUrl, sameSiteUrl } from "../normalize.mjs";
import { extractPreviousPriceFromText } from "../../core.mjs";
import { extractGenericProduct, productEvidenceSlice } from "../../generic-product.mjs";

const DEAL_PAGE_RX = /(sale|outlet|clearance|deals?|offers?|promotion|last[\s_-]?chance|final[\s_-]?sale|end[\s_-]?of[\s_-]?season|flash[\s_-]?sale|white[\s_-]?friday|black[\s_-]?friday|national[\s_-]?day|founding[\s_-]?day|عروض|تخفيضات|خصومات|أوتلت|اوتلت|تصفية|آخر\s*فرصة|الجمعة\s*البيضاء|اليوم\s*الوطني|يوم\s*التأسيس)/i;
const PRODUCT_PATH_RX = /(\/p\/|\/product[s]?\/|\/item\/|-p-\d+|\/dp\/|\.html(?:\?|$)|\/p\d{3,})/i;

function jsonLdNodes(html) {
  const nodes = [];
  const walk = n => {
    if (!n) return;
    if (Array.isArray(n)) return n.forEach(walk);
    if (typeof n !== "object") return;
    nodes.push(n);
    if (n["@graph"]) walk(n["@graph"]);
    if (n.hasVariant) walk(n.hasVariant);
    if (n.itemListElement) walk(n.itemListElement);
    if (n.item && typeof n.item === "object") walk(n.item);
  };
  for (const m of String(html).matchAll(/<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)) {
    const raw = m[1].trim();
    try { walk(JSON.parse(raw)); }
    catch {
      // common real-world defect: raw newlines/tabs inside JSON strings. Control characters -> spaces, then retry once.
      try { walk(JSON.parse(raw.replace(/[\u0000-\u001f]+/g, " "))); } catch { /* still malformed: ignore */ }
    }
  }
  return nodes;
}

const typeOf = n => (Array.isArray(n["@type"]) ? n["@type"] : [n["@type"]]).map(t => String(t || "").toLowerCase());

function offerPrices(offer) {
  const specs = Array.isArray(offer.priceSpecification) ? offer.priceSpecification : offer.priceSpecification ? [offer.priceSpecification] : [];
  let previous = null, previousKind = null, listPrice = null;
  for (const s of specs) {
    const pt = String(s.priceType || "").toLowerCase();
    const v = toNumber(s.price);
    if (!v) continue;
    if (pt.includes("strikethroughprice")) { previous = v; previousKind = "strikethrough"; }
    else if (pt.includes("listprice") || pt.includes("msrp") || pt.includes("srp") || pt.includes("invoice")) listPrice = v;
  }
  return { previous, previousKind, listPrice };
}

// A ProductGroup is not proof that its variants share an identifier.
function offerIdentity(offer, product, multi) {
  const item=offer.itemOffered;
  const levels=multi?[offer,item]:[offer,item,product];
  const codes=new Set(), models=new Set();
  for(const entry of levels){
    if(!entry)continue;
    for(const field of ["gtin","gtin8","gtin12","gtin13","gtin14"]){
      const raw=entry[field];
      if(typeof raw!=="string" && typeof raw!=="number")continue;
      if(!/^[0-9 -]+$/.test(String(raw)))continue;
      const code=validGtin(raw);
      if(code)codes.add(code);
    }
    if(typeof entry.mpn==="string" && entry.mpn.trim())models.add(entry.mpn.trim());
  }
  if(codes.size>1 || models.size>1)return {gtin:null,mpn:null};
  return {gtin:[...codes][0]||null,mpn:[...models][0]||null};
}

/** Observations from schema.org Product nodes on a product page (one per concrete Offer). */
export function extractJsonLdObservations(html, { sourceKey, pageUrl, observedAt }) {
  const out = [];
  const nodes = jsonLdNodes(html);
  const groups = nodes.filter(n => typeOf(n).includes("productgroup"));
  for (const n of nodes) {
    if (!typeOf(n).includes("product")) continue;
    const parent = groups.find(g => (g.hasVariant || []).includes?.(n));
    const offers = (Array.isArray(n.offers) ? n.offers : n.offers ? [n.offers] : []);
    const multi = offers.filter(o => !typeOf(o).includes("aggregateoffer")).length > 1;
    for (const offer of offers) {
      if (typeOf(offer).includes("aggregateoffer")) continue; // a range is not a price
      // Several offers on one product are usually sizes/variants: each needs its own identity, or it is skipped.
      const identity=offerIdentity(offer,n,multi);
      const offerId = offer.sku || offer.gtin13 || offer.gtin || offer.itemOffered?.sku || offer.itemOffered?.name || offer.name || (multi ? identity.gtin : null);
      if (multi && !offerId) continue;
      const price = toNumber(offer.price ?? offer.priceSpecification?.price);
      if (!price) continue;
      const { previous, previousKind, listPrice } = offerPrices(offer);
      const av = String(offer.availability || "").toLowerCase();
      const title = cleanText(n.name || parent?.name || "");
      if (!title) continue;
      const img = Array.isArray(n.image) ? n.image[0] : n.image?.url || n.image || parent?.image;
      out.push({
        sourceKey, platform: null, adapter: "jsonld",
        productId: String(parent?.productGroupID || n.productID || n.sku || n.url || pageUrl),
        // single-offer products: the offer's own sku/gtin/name still identifies the unit (default variant may change)
        variantId: offerId ? String(offerId) : n.sku && parent ? String(n.sku) : null,
        sku: (multi ? offer.sku : null) || n.sku || null, gtin: identity.gtin, mpn: identity.mpn,
        brand: typeof n.brand === "string" ? n.brand : n.brand?.name || offer.itemOffered?.brand?.name || (typeof parent?.brand==="string" ? parent.brand : parent?.brand?.name) || null,
        seller: typeof offer.seller === "string" ? offer.seller : offer.seller?.name || null,
        title: multi && (offer.name || offer.itemOffered?.name) && cleanText(offer.name || offer.itemOffered?.name) !== title ? `${title} — ${cleanText(offer.name || offer.itemOffered?.name)}` : title,
        size: sizeToken(offer.itemOffered?.size) || sizeToken(offer.name, offer.itemOffered?.name) || sizeToken(n.size) || (multi ? sizeToken(offer.sku) : sizeToken(title)),
        condition: schemaCondition(offer.itemCondition || n.itemCondition) || inferCondition(title),
        productUrl: sameSiteUrl(offer.url || n.url || pageUrl, pageUrl),
        imageUrl: img ? absoluteUrl(typeof img === "string" ? img : img.url, pageUrl) : null,
        currency: offer.priceCurrency || offer.priceSpecification?.priceCurrency || null,
        currentPrice: price,
        declaredPrevious: previous && previous > price ? previous : null,
        declaredPreviousKind: previous && previous > price ? previousKind : null,
        referencePrice: listPrice && listPrice > price ? listPrice : null, // RRP/MSRP-type: never a real discount on its own
        availability: av.includes("instock") || av.includes("limitedavailability") || av.includes("onlineonly") ? "in_stock" : av.includes("outofstock") || av.includes("soldout") || av.includes("discontinued") ? "out_of_stock" : "unknown",
        category: typeof n.category === "string" ? n.category : null,
        observedAt,
      });
    }
  }
  return out;
}

export const WATCH_MAX = 40;

/**
 * The platform's own STRUCTURED price block on a product page (not free text):
 *  - Magento:  data-price-type="oldPrice" data-price-amount="X"  with  data-price-type="finalPrice" amount = current
 *  - SFCC:     class="...strike-through list..." content="X"     with  class="...sales..." content = current
 * Only the FIRST price block is read (the main product; recommendations come later), and only when its
 * current price equals the structured-data price, so a carousel price can never be attached to this unit.
 */
export function structuredHtmlPrevious(html, currentPrice) {
  const b = String(html || "");
  const same = v => Math.abs(v - currentPrice) <= Math.max(0.01, currentPrice * 0.005);
  const box = b.match(/<div[^>]+class="[^"]*\bprice-box\b[^"]*"[\s\S]{0,4000}?<\/div>\s*<\/div>/i)?.[0];
  if (box) {
    const old = toNumber(box.match(/data-price-type="oldPrice"[^>]*data-price-amount="([\d.]+)"|data-price-amount="([\d.]+)"[^>]*data-price-type="oldPrice"/i)?.slice(1).find(Boolean));
    const fin = toNumber(box.match(/data-price-type="finalPrice"[^>]*data-price-amount="([\d.]+)"|data-price-amount="([\d.]+)"[^>]*data-price-type="finalPrice"/i)?.slice(1).find(Boolean));
    if (old && fin && same(fin) && old > fin) return { previous: old, source: "magento_oldPrice" };
  }
  const prices = b.match(/<div[^>]+class="[^"]*\bprice\b[^"]*"[^>]*>[\s\S]{0,2500}?class="[^"]*\bsales\b[^"]*"[\s\S]{0,400}?content="([\d.]+)"/i);
  if (prices) {
    const block = prices[0];
    const list = toNumber(block.match(/class="[^"]*strike-through[^"]*\blist\b[^"]*"[\s\S]{0,300}?content="([\d.]+)"/i)?.[1]);
    const sale = toNumber(prices[1]);
    if (list && sale && same(sale) && list > sale) return { previous: list, source: "sfcc_strike_through_list" };
  }
  return null;
}

/** Fallback when the page has no usable JSON-LD: meta/microdata current price; the HTML strike-through price is kept as weak evidence only. */
export function extractHtmlObservation(html, { sourceKey, pageUrl, observedAt, fallbackTitle }) {
  const g = extractGenericProduct(html, { sourceKey, pageUrl, fallbackTitle });
  if (!g.currentPrice || !g.title) return null;
  const prev = extractPreviousPriceFromText(productEvidenceSlice(html, g.title), g.currentPrice);
  return {
    sourceKey, platform: null, adapter: "html_meta",
    productId: g.sku || g.productUrl, variantId: null, sku: g.sku || null, gtin: null, mpn: null, brand: null,
    title: g.title, size: sizeToken(g.title), condition: inferCondition(g.title),
    productUrl: g.productUrl, imageUrl: g.imageUrl || null, currency: g.currency || null, currentPrice: g.currentPrice,
    declaredPrevious: null, declaredPreviousKind: null,
    htmlPrevious: prev && prev > g.currentPrice ? prev : null, // grade C unless history confirms
    availability: g.availability || "unknown", category: null, observedAt,
  };
}

// Bounded round-robin queue; no permanent starvation of later campaign pages.
export function listingWindow(urls, cursor = 0, limit = 6) {
  const unique = [...new Set(urls.filter(Boolean))];
  const start = unique.length ? Math.max(0, Math.floor(Number(cursor) || 0)) % unique.length : 0;
  const selected = Array.from({ length: Math.min(limit, unique.length) }, (_, i) => unique[(start + i) % unique.length]);
  return { selected, start, count: unique.length };
}

// Follow only merchant-provided, consecutive numeric pagination on the same listing.
const PAGE_PARAMS=new Set(["page","p","pg","pagenumber","product-page"]);
function listingPageInfo(candidate,base) {
  const resolved=absoluteUrl(String(candidate||"").replace(/&amp;|&#38;|&#x26;/gi,"&"),base);
  if(!resolved)return null;
  try {
    const u=new URL(resolved),b=new URL(base);
    if(u.username||u.password||u.protocol!==b.protocol||u.port!==b.port||u.hostname.replace(/^www\./,"")!==b.hostname.replace(/^www\./,"")||u.pathname.replace(/\/$/,"")!==b.pathname.replace(/\/$/,""))return null;
    const keys=[...u.searchParams.keys()].filter(k=>PAGE_PARAMS.has(k.toLowerCase()));
    if(keys.length!==1)return null;
    const key=keys[0],raw=u.searchParams.get(key);
    if(!/^\d{1,4}$/.test(raw)||Number(raw)<1||Number(raw)>1000)return null;
    const baseKeys=[...b.searchParams.keys()].filter(k=>PAGE_PARAMS.has(k.toLowerCase()));
    if(baseKeys.length>1||(baseKeys.length&&baseKeys[0]!==key))return null;
    const start=baseKeys.length?Number(b.searchParams.get(key)):1;
    if(!Number.isInteger(start)||start<1)return null;
    const p=new URL(u),q=new URL(b);p.searchParams.delete(key);q.searchParams.delete(key);p.searchParams.sort();q.searchParams.sort();
    if(p.searchParams.toString()!==q.searchParams.toString())return null;
    return {url:u.toString(),page:Number(raw),start,key};
  }catch{return null;}
}
export function nextListingPage(html,current,base=current) {
  for(const m of String(html).matchAll(/<(?:a|link)\b[^>]*\bhref\s*=\s*["']([^"']+)["'][^>]*>/gi)){
    const info=listingPageInfo(m[1],base);
    if(!info)continue;
    const cur=listingPageInfo(current,base);
    if(info.page===(cur?.page??info.start)+1 && (!cur||cur.key===info.key))return info.url;
  }
  return null;
}
export function discoverLinks(html, pageUrl, { maxProducts = 60, maxDealPages = 12 } = {}) {
  const products = [], dealPages = [];
  const seen = new Set();
  let host;
  try { host = new URL(pageUrl).hostname.replace(/^www\./, ""); } catch { return { products, dealPages }; }
  const local = u => { const h = new URL(u).hostname.replace(/^www\./, ""); return h === host || h.endsWith("." + host) || host.endsWith("." + h); };
  for (const n of jsonLdNodes(html)) {
    if (products.length >= maxProducts) break;
    if (typeOf(n).includes("listitem")) {
      const raw = n.url || n.item?.url || n.item?.["@id"] || (typeof n.item === "string" ? n.item : null);
      const u = typeof raw === "string" ? absoluteUrl(raw, pageUrl) : null;
      if (u && local(u) && !seen.has(u)) { seen.add(u); products.push(u); }
    }
  }
  for (const m of String(html).matchAll(/<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]{0,400}?)<\/a>/gi)) {
    const u = absoluteUrl(m[1], pageUrl);
    if (!u || seen.has(u)) continue;
    if (!local(u)) continue;
    seen.add(u);
    const path = new URL(u).pathname;
    if (PRODUCT_PATH_RX.test(path) && products.length < maxProducts) products.push(u);
    else { let decoded = path; try { decoded = decodeURIComponent(path); } catch {} if (DEAL_PAGE_RX.test(`${cleanText(m[2])} ${decoded}`) && dealPages.length < maxDealPages) dealPages.push(u); }
  }
  return { products, dealPages };
}

export function parseSitemap(xml = "") {
  const s = String(xml);
  const isIndex = /<sitemapindex/i.test(s);
  const locs = [...s.matchAll(/<(?:url|sitemap)>[\s\S]*?<loc>\s*([^<\s]+)\s*<\/loc>(?:[\s\S]*?<lastmod>\s*([^<\s]+)\s*<\/lastmod>)?[\s\S]*?<\/(?:url|sitemap)>/gi)]
    .map(m => ({ loc: m[1].replace(/&amp;/g, "&"), lastmod: m[2] || null }));
  return isIndex ? { sitemaps: locs, urls: [] } : { sitemaps: [], urls: locs };
}

export async function runJsonLd({ client, source, origin, observedAt, state, home: homeIn = null, maxProductPages = 30, maxSitemapUrls = 4000, log = () => {} }) {
  const trace = [];
  const observations = [];
  const queue = [];
  const queued = new Set();
  const enqueue = (u, from) => { if (u && !queued.has(u)) { queued.add(u); queue.push({ url: u, from }); } };
  const dealPages = [], saleCandidates=new Set(), couponsPages=[];
  const offerUrl=u=>{if(u)saleCandidates.add(u)};
  // 0) watchlist: up to half the page budget re-checks units we already track (builds own price history)
  for (const u of (state?.watch || []).slice(0, Math.floor(maxProductPages / 2))) enqueue(u, "watch");

  // 1) the store's own sale / outlet pages (configured + discovered from the home page)
  const listing = [...(source.pages || []).map(p => p.url || p)];
  const home = homeIn || await client.get(`${origin}/`);
  if (!homeIn) trace.push({ url: `${origin}/`, kind: home.kind, status: home.status });
  if(home.kind==="ok"){const found=discoverLinks(home.body,home.url);found.dealPages.forEach(d=>listing.push(d));found.products.forEach(offerUrl);}
  const listingBatch = listingWindow(listing, state?.listingCursor);
  let listingWalked = 0;
  const listingNext = Object.fromEntries(Object.entries(state?.listingNext||{}).filter(([base,next])=>listing.includes(base)&&listingPageInfo(next,base)).slice(0,100));
  for (const base of listingBatch.selected) {
    const url=Object.hasOwn(listingNext,base)?listingNext[base]:base;
    const r = await client.get(url);
    if (r.kind === "deadline") break;
    listingWalked++;
    trace.push({ url, kind: r.kind, status: r.status });
    if (r.kind !== "ok") { if(r.status===404||r.status===410)delete listingNext[base]; continue; }
    const next=nextListingPage(r.body,r.url||url,base);
    if(next)listingNext[base]=next;else delete listingNext[base];
    dealPages.push(url);
    if(couponsPages.length<3)couponsPages.push({url:r.url,html:r.body});
    const found=discoverLinks(r.body,r.url);found.products.forEach(offerUrl);
    for(const o of extractJsonLdObservations(r.body,{sourceKey:source.key,pageUrl:r.url,observedAt}))if(o.productUrl)offerUrl(o.productUrl);
  }

  // Rotate declared XML sitemap roots and children; never remain on the first three.
  const robots = await client.robotsFor(new URL(origin).origin);
  const maps = robots && robots !== "DISALLOW_ALL" && robots.sitemaps?.length ? robots.sitemaps : [`${origin}/sitemap.xml`];
  const storeHost=new URL(origin).hostname.replace(/^www\./,"");
  const localUrl=raw=>{const url=absoluteUrl(raw,origin);if(!url)return null;try{const u=new URL(url),h=u.hostname.replace(/^www\./,"");return !u.username&&!u.password&&(h===storeHost||h.endsWith("."+storeHost)||storeHost.endsWith("."+h))?url:null;}catch{return null;}};
  const roots=listingWindow(maps.map(localUrl).filter(u=>u&&!/\.gz(?:\?|$)/i.test(u)),state?.sitemapRootCursor,3);
  const oldChild=state?.sitemapChildCursors||{};
  const childCursors=Object.fromEntries(Object.entries(oldChild).filter(([k])=>maps.some(m=>localUrl(m)===k)).slice(0,100));
  const productUrls=[];
  const addProducts=xs=>{for(const x of xs){const url=localUrl(x.loc);if(url)productUrls.push(url);}};
  let rootsWalked=0;
  for(const sm of roots.selected){
    const r=await client.get(sm,{accept:"application/xml,text/xml",maxBytes:4_000_000});
    trace.push({url:sm,kind:r.kind,status:r.status});
    if(r.kind==="deadline")break;
    rootsWalked++;
    if(r.kind!=="ok")continue;
    const parsed=parseSitemap(r.body);
    addProducts(parsed.urls.filter(u=>PRODUCT_PATH_RX.test(u.loc)||/product/i.test(sm)));
    const children=listingWindow(parsed.sitemaps.filter(x=>/product|prod|item|p-\d|catalog/i.test(x.loc)).map(x=>localUrl(x.loc)).filter(u=>u&&!/\.gz(?:\?|$)/i.test(u)),Object.hasOwn(childCursors,sm)?childCursors[sm]:0,3);
    let childWalked=0;
    for(const url of children.selected){
      const cr=await client.get(url,{accept:"application/xml,text/xml",maxBytes:4_000_000});
      trace.push({url,kind:cr.kind,status:cr.status});
      if(cr.kind==="deadline")break;
      childWalked++;
      if(cr.kind==="ok")addProducts(parseSitemap(cr.body).urls);
      if(productUrls.length>=maxSitemapUrls)break;
    }
    childCursors[sm]=children.count?(children.start+childWalked)%children.count:0;
    if(productUrls.length>=maxSitemapUrls)break;
  }
  const sitemapRootCursor=roots.count?(roots.start+rootsWalked)%roots.count:0;
  // Watch, sale listings and new sitemap URLs each receive a bounded share.
  const urls=[...new Set(productUrls)],sales=[...saleCandidates]; // cursor walks all URLs in the bounded fetched XML batch
  const saleStart=Math.max(0,Math.floor(Number(state?.salePageCursor)||0))%Math.max(1,sales.length);
  const saleQuota=urls.length?Math.floor((maxProductPages-queue.length)/2):maxProductPages-queue.length;
  let saleWalk=0,saleAdded=0;
  for(;saleWalk<sales.length&&saleAdded<saleQuota;saleWalk++){const before=queue.length;enqueue(sales[(saleStart+saleWalk)%sales.length],"sale_page");saleAdded+=queue.length-before;}
  const cursor=Math.max(0,Math.floor(Number(state?.sitemapCursor)||0))%Math.max(1,urls.length);
  let walked=0;for(;walked<urls.length&&queue.length<maxProductPages;walked++)enqueue(urls[(cursor+walked)%urls.length],"sitemap");
  for(;saleWalk<sales.length&&queue.length<maxProductPages;saleWalk++)enqueue(sales[(saleStart+saleWalk)%sales.length],"sale_page");
  const nextCursor=urls.length?(cursor+walked)%urls.length:0,nextSaleCursor=sales.length?(saleStart+saleWalk)%sales.length:0;

  // 3) product pages (watchlist first — see top — so the same units are re-observed and grade-A history builds up)
  let pagesOk = 0, htmlPrevFound = 0;
  for (const item of queue.slice(0, maxProductPages)) {
    // Bounded larger product HTML for schema-heavy pages; same request count and robots rules.
    const r = await client.get(item.url,{maxBytes:3_500_000});
    trace.push({ url: item.url, kind: r.kind, status: r.status });
    if (["refused", "challenge", "rate_limited", "host_backed_off", "deadline"].includes(r.kind)) break;
    if (r.kind !== "ok") continue;
    pagesOk++;
    const ld = extractJsonLdObservations(r.body, { sourceKey: source.key, pageUrl: r.url, observedAt });
    // single-unit page without a structured "was" price: read the platform's own structured price block
    if (ld.length === 1 && !ld[0].declaredPrevious) {
      const prev = structuredHtmlPrevious(r.body, ld[0].currentPrice);
      if (prev) { ld[0].declaredPrevious = prev.previous; ld[0].declaredPreviousKind = "strikethrough"; ld[0].declaredSource = prev.source; htmlPrevFound++; }
    }
    if (ld.length) observations.push(...ld.map(o => ({ ...o, discoveredVia: item.from })));
    else { const h = extractHtmlObservation(r.body, { sourceKey: source.key, pageUrl: r.url, observedAt }); if (h) observations.push({ ...h, discoveredVia: item.from }); }
  }
  // watchlist: in-stock units seen before stay (stable re-observation); new in-stock units fill up to WATCH_MAX
  const inStockUrls = observations.filter(o => o.availability === "in_stock" && o.productUrl).map(o => o.productUrl);
  const watch = [...new Set([...(state?.watch || []).filter(u => inStockUrls.includes(u) || !queue.some(q => q.url === u)), ...inStockUrls])].slice(0, WATCH_MAX);
  log({ adapter: "jsonld_sitemap", source: source.key, dealPages: dealPages.length, sitemapUrls: productUrls.length, productPages: pagesOk, observations: observations.length, htmlPrevious: htmlPrevFound, watch: watch.length });
  return { observations, trace, statePatch: { sitemapRootCursor, sitemapChildCursors: Object.fromEntries(Object.entries(childCursors).slice(-100)), listingNext, listingCursor: listingBatch.count ? (listingBatch.start + listingWalked) % listingBatch.count : 0, sitemapCursor: nextCursor, salePageCursor: nextSaleCursor, sitemapSize: productUrls.length, dealPages, watch }, couponsPages, homeHtml: home.kind === "ok" ? home.body : null };
}
