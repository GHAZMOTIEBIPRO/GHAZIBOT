// PROJECT 01 — GLOBAL SOURCE RADAR  +  PROJECT 02 — SAUDI COMMERCE MAP
// Finds new stores automatically, probes them politely, verifies them (Project 11) and promotes verified
// stores into the scanning pool. Every number it reports comes from what it actually found.
//
// Discovery channels (all public, documented, low-rate):
//   1. Common Crawl URL index (index.commoncrawl.org CDX API): Zid-hosted stores (*.zid.store), Salla-hosted
//      stores (salla.sa/<store>), and Saudi domains (*.sa / *.com.sa), paged across runs with a cursor.
//   2. Outbound merchant links on deal-community / directory pages registered as discovery_only sources.
//   3. Links between stores (brand sites linking official stores) collected while scanning.
// The CC index asks clients not to overload it: at most CC_QUERIES_PER_RUN small queries per run.
import { detectPlatform } from "../v5/platform.mjs";
import { storeSignals, decideStatus } from "./verify-store.mjs";
import { classifyProductCategory } from "../core.mjs";

const DAY = 86_400_000;
export const CC_QUERIES_PER_RUN = 2;
export const MAX_POOL = 20_000;

// Whole CC index pages are read (no `limit`): a page is ~5 blocks / ~15k lines, sorted by host, so a limit
// would only ever see the first host of the page. Page counts come from showNumPages.
// (A salla.sa/<store> pattern was dropped after review: path-hosted stores inherit the platform's .sa
//  identity and the format could not be confirmed as current.)
export const CC_PATTERNS = [
  { id: "zid", url: "*.zid.store", kind: "subdomain" },
  { id: "com_sa", url: "*.com.sa", kind: "host" },
  { id: "sa", url: "*.sa", kind: "host" },
];

const NON_STORE_HOST_RX = /(^|\.)(gov|edu|med)\.sa$|(^|\.)(google|facebook|instagram|twitter|x|youtube|tiktok|snapchat|linkedin|whatsapp|apple|microsoft|wikipedia|github|tamara|tabby|wa|t|onelink|branch|bit|goo|maps)\.[a-z.]{2,}$/i;
const hostOf = u => { try { return new URL(u).hostname.toLowerCase().replace(/^www\./, ""); } catch { return null; } };

/** Store origins from CC index NDJSON lines, per pattern kind. */
export function storesFromCdx(ndjson, kind) {
  const out = new Set();
  for (const line of String(ndjson).split("\n")) {
    if (!line.trim()) continue;
    let rec; try { rec = JSON.parse(line); } catch { continue; }
    const url = rec.url || rec.original;
    if (!url) continue;
    let u; try { u = new URL(url); } catch { continue; }
    const host = u.hostname.toLowerCase().replace(/^www\./, "");
    if (NON_STORE_HOST_RX.test(host)) continue;
    if (kind === "first_path") {
      const rawSlug = u.pathname.split("/").filter(Boolean)[0];
      let slug;
      try { slug = decodeURIComponent(rawSlug || ""); }
      catch { continue; }
      if (slug && /^[\w؀-ۿ-]{2,60}$/.test(slug) && !/^(ar|en|api|assets|static|login|cart|blog|about|help|support|ecommerce|pricing)$/i.test(slug)) out.add(`https://${u.hostname}/${slug}`);
    } else {
      const reg = host.split(".");
      const base = kind === "subdomain" ? host : reg.slice(-(/\.(com|net|org)\.sa$/.test(host) ? 3 : 2)).join(".");
      out.add(`https://${kind === "subdomain" ? base : "www." + base}`);
    }
  }
  return [...out];
}

/** Merchant hosts linked from a community / directory page (external links only). */
export function merchantLinks(html, pageUrl) {
  const own = hostOf(pageUrl);
  const out = new Set();
  for (const m of String(html).matchAll(/href=["'](https?:\/\/[^"'#\s]+)["']/gi)) {
    const h = hostOf(m[1]);
    if (!h || h === own || h.endsWith("." + own) || NON_STORE_HOST_RX.test(h)) continue;
    if (/(cdn|static|assets|fonts|analytics|doubleclick|googletag|cloudflare|amazonaws|akamai)/i.test(h)) continue;
    out.add(`https://${h.split(".").length > 2 && !/\.(com|net)\.sa$/.test(h) ? h : "www." + h.replace(/^www\./, "")}`);
  }
  return [...out];
}

/** Does this page look like an online store at all? */
export function looksLikeStore(html, platform) {
  if (platform && platform !== "unknown") return true;
  const b = String(html);
  return /"@type"\s*:\s*"(?:Product|Offer|ItemList)"/i.test(b) || /(add[\s-]to[\s-]cart|أضف\s*(?:إلى|الى|ل)\s*السلة|اضافة\s*للسلة|سلة\s*التسوق|checkout)/i.test(b);
}

export function siteName(html, origin) {
  const b = String(html);
  const og = (b.match(/property=["']og:site_name["'][^>]*content=["']([^"']{2,80})/i) || [])[1];
  const title = (b.match(/<title[^>]*>([^<]{2,120})<\/title>/i) || [])[1];
  return (og || title || hostOf(origin) || "").replace(/\s+/g, " ").split(/\s[|\-–—]\s/)[0].trim().slice(0, 60);
}

/** Free room in the pool: drop dead ends (not a store, long suspended, long blocked) — never live candidates. */
export function evictPool(pool, now) {
  let removed = 0;
  for (const [id, r] of Object.entries(pool)) {
    const age = now - (r.last_probe || r.discovered_at || now);
    if (r.not_a_store || (r.status === "SUSPENDED" && age > 30 * DAY) || (r.status === "BLOCKED" && age > 90 * DAY)) { delete pool[id]; removed++; }
  }
  return removed;
}

export function addCandidates(pool, origins, via, now) {
  let added = 0;
  let size = Object.keys(pool).length; // counted once, not per candidate
  if (size >= MAX_POOL) { evictPool(pool, now); size = Object.keys(pool).length; }
  for (const origin of origins) {
    let parsed;
    try { parsed = new URL(origin); }
    catch { continue; }
    if (!["https:", "http:"].includes(parsed.protocol) ||
        parsed.username || parsed.password ||
        !hostOf(origin)) continue;
    const id = hostOf(origin) +
      (parsed.pathname.replace(/\/$/, "") || "");
    if (!id || pool[id]) continue;
    if (size >= MAX_POOL) break;
    size++;
    pool[id] = { source_id: `auto_${id.replace(/[^\w]+/g, "_").slice(0, 60)}`, origin, domain: hostOf(origin), discovered_via: via, discovered_at: now, status: "DISCOVERED" };
    added++;
  }
  return added;
}

/** Probe one candidate: robots -> home -> platform -> store? -> verification. Mutates the record. */
export async function probeCandidate(client, rec, now) {
  rec.status = "PROBING";
  rec.last_probe = now;
  const home = await client.get(rec.origin.endsWith("/") ? rec.origin : rec.origin + "/");
  if (home.kind !== "ok") {
    rec.last_failure = now; rec.last_kind = home.kind === "host_backed_off" ? home.reason : home.kind;
    rec.failures = (rec.failures || 0) + 1;
    rec.status = ["refused", "challenge", "rate_limited", "robots_disallowed"].includes(rec.last_kind) ? "BLOCKED" : rec.failures >= 3 ? "SUSPENDED" : "DISCOVERED";
    return rec;
  }
  rec.last_success = now;
  const platform = detectPlatform(home.body);
  rec.platform = platform;
  rec.storeLike = looksLikeStore(home.body, platform);
  if (!rec.storeLike) { rec.status = "SUSPENDED"; rec.not_a_store = true; return rec; }
  const sig = storeSignals({ origin: home.url || rec.origin, html: home.body });
  const d = decideStatus(sig);
  rec.status = d.status;
  rec.verification = { status: d.status, confidence: d.confidence, reasons: d.reasons, at: new Date(now).toISOString() };
  rec.merchant_name = siteName(home.body, rec.origin);
  rec.category = classifyProductCategory({ title: `${rec.merchant_name} ${(home.body.match(/<meta[^>]+name=["']description["'][^>]*content=["']([^"']{0,200})/i) || [])[1] || ""}` });
  rec.country = d.status === "VERIFIED_LOCAL" ? "SA" : null;
  rec.adapter_type = platform === "shopify" ? "shopify_json" : platform === "woocommerce" ? "woo_store_api" : "jsonld_sitemap";
  return rec;
}

/** Pick candidates to probe this run: never-probed first, then stale undecided ones; blocked/suspended rest. */
export function probeQueue(pool, now, max) {
  return Object.values(pool)
    .filter(r => r.status === "DISCOVERED" || (["SHIPPING_UNCERTAIN", "UNVERIFIED"].includes(r.status) && now - (r.last_probe || 0) > 14 * DAY) || (r.status === "BLOCKED" && now - (r.last_probe || 0) > 30 * DAY))
    .sort((a, b) => (a.last_probe || 0) - (b.last_probe || 0))
    .slice(0, max);
}

/** Verified, store-like candidates become scanning sources (same shape as registry sources). */
export function promotedSources(pool, knownDomains) {
  return Object.values(pool)
    .filter(r => /^VERIFIED_/.test(r.status) && !knownDomains.has(r.domain))
    .map(r => ({ key: r.source_id, nameAr: r.merchant_name || r.domain, domain: r.domain, origin: r.origin, saudiFulfillment: r.status === "VERIFIED_LOCAL" ? "local" : "sa_storefront", priority: 55, sourceRole: "merchant_direct", publishAllowed: true, countryScope: r.status === "VERIFIED_LOCAL" ? "SA" : "SA_storefront", marketChannel: r.status === "VERIFIED_LOCAL" ? "saudi" : "global", pages: [], autoDiscovered: true }));
}


// Home-page verification is not the last word: promising candidates get one full engine scan,
// where price, shipping and identity gates still decide. Never treat a directory as shipping evidence.
export function provisionalSources(pool,knownDomains,state,limit=30){
 const used=new Set(knownDomains);
 const candidates=Object.values(pool).filter(r=>r.storeLike===true&&["SHIPPING_UNCERTAIN","UNVERIFIED"].includes(r.status)).sort((a,b)=>(b.last_success||0)-(a.last_success||0));
 const verified=candidates.filter(r=>/^VERIFIED_/.test(state[r.source_id]?.verification?.status||""));
 const pending=candidates.filter(r=>!state[r.source_id]?.lastAttemptAt&&!verified.includes(r)).slice(0,limit);
 return [...verified,...pending].filter(r=>{if(!r.domain||used.has(r.domain))return false;used.add(r.domain);return true;}).map(r=>({key:r.source_id,nameAr:r.merchant_name||r.domain,domain:r.domain,origin:r.origin,saudiFulfillment:"unknown",priority:48,sourceRole:"merchant_direct",publishAllowed:false,countryScope:null,marketChannel:/\.sa$/.test(r.domain)?"saudi":"global",pages:[],autoDiscovered:true,provisional:true}));
}

/** One discovery cycle. state = { pool, cc: { collection, collectionAt, cursor: {patternIdx, page} } } */
/**
 * Public merchant directory (e.g. a payment provider's "stores" listing): the listing pages link to one
 * internal page per merchant, which links to the merchant's own website. Only merchant hostnames are
 * kept (no directory content). robots.txt and refusals are enforced by the client; a refusal stops the
 * directory for 7 days. A few pages per run, each merchant page visited once (re-listed weekly).
 * dir = { key, listings: [url], follow: RegExp source matching merchant-page paths }
 */
export const DIR_PAGES_PER_RUN = 20, DIR_SEEN_MAX = 30_000;
export async function crawlDirectory({ client, state, dir, now = Date.now(), deadline = Infinity }) {
  state.dirs ||= {};
  const d = state.dirs[dir.key] ||= { queue: [], seen: {}, listedAt: 0 };
  const out = { pages: 0, added: 0, error: null };
  if (d.pausedUntil > now || d.retryAfter > now) return out;
  let follow; try { follow = new RegExp(dir.follow, "i"); } catch { out.error = "bad_follow"; return out; }
  if (!d.queue.length && (!d.listedAt || now - d.listedAt > 7 * DAY)) {
    let allListed = true;
    for (const listing of dir.listings || []) {
      if (Date.now() >= deadline) { allListed = false; break; }
      const r = await client.get(listing);
      out.pages++;
      if (r.kind !== "ok") { if (["refused", "challenge", "rate_limited", "robots_disallowed"].includes(r.kind)) { d.pausedUntil = now + 7 * DAY; out.error = r.kind; return out; } allListed = false; out.error = r.kind; continue; }
      const origin = new URL(r.url || listing).origin;
      for (const m of String(r.body).matchAll(/href=["']([^"'#\s]+)["']/gi)) {
        let u; try { u = new URL(m[1], origin); } catch { continue; }
        if (u.origin !== origin || !follow.test(u.pathname)) continue;
        const k = u.origin + u.pathname.replace(/\/$/, "");
        if (!d.seen[k] && !d.queue.includes(k)) d.queue.push(k);
      }
    }
    if (allListed) d.listedAt = now;
    else d.retryAfter = now + 3_600_000;
  }
  let n = 0;
  while (d.queue.length && n < DIR_PAGES_PER_RUN && Date.now() < deadline) {
    const page = d.queue.shift();
    n++;
    const r = await client.get(page);
    out.pages++;
    if (r.kind !== "ok") {
      out.error = r.kind;
      if (r.status === 404 || r.status === 410 || r.kind === "not_found") { d.seen[page] = now; continue; }
      // Transient or blocked pages are not successful visits. Preserve queue and respect backoff.
      d.queue.unshift(page);
      if (["refused", "challenge", "rate_limited", "robots_disallowed"].includes(r.kind)) d.pausedUntil = now + 7 * DAY;
      else d.retryAfter = now + 3_600_000;
      break;
    }
    d.seen[page] = now;
    out.added += addCandidates(state.pool, merchantLinks(r.body, page).slice(0, 5), `directory:${dir.key}`, now);
  }
  const seenKeys = Object.keys(d.seen);
  if (seenKeys.length > DIR_SEEN_MAX) seenKeys.sort((a, b) => d.seen[a] - d.seen[b]).slice(0, seenKeys.length - DIR_SEEN_MAX).forEach(k => delete d.seen[k]);
  return out;
}

export async function runDiscovery({ client, state, communityPages = [], directories = [], now = Date.now(), probeBudget = 40, deadline = Infinity, log = () => {} }) {
  state.pool ||= {}; state.cc ||= { cursor: { patternIdx: 0, page: 0 } };
  const report = { ccQueries: 0, ccNew: 0, communityPages: 0, communityNew: 0, probed: 0, byStatus: {}, errors: [] };
  // -- Common Crawl collection id (refreshed weekly) --
  state.cc.cursor = { pages: null, ...state.cc.cursor };
  if (!state.cc.collection || now - (state.cc.collectionAt || 0) > 7 * DAY) {
    const r = await client.getJson("https://index.commoncrawl.org/collinfo.json");
    if (r.kind === "ok" && Array.isArray(r.json) && r.json[0]?.id) { state.cc.collection = r.json[0].id; state.cc.collectionAt = now; }
    else report.errors.push(`collinfo:${r.kind}`);
  }
  // -- Common Crawl queries (whole pages, paged across runs; polite back-off) --
  const ccBase = () => `https://index.commoncrawl.org/${state.cc.collection}-index?url=${encodeURIComponent(CC_PATTERNS[state.cc.cursor.patternIdx % CC_PATTERNS.length].url)}`;
  const nextPattern = () => { state.cc.cursor = { patternIdx: state.cc.cursor.patternIdx + 1, page: 0, pages: null }; };
  for (let q = 0; q < CC_QUERIES_PER_RUN && state.cc.collection && !(state.cc.backoffUntil > now) && Date.now() < deadline; q++) {
    const pat = CC_PATTERNS[state.cc.cursor.patternIdx % CC_PATTERNS.length];
    if (state.cc.cursor.pages == null) { // number of pages for this pattern, asked once
      const n = await client.get(`${ccBase()}&showNumPages=true`, { accept: "application/json,text/plain" });
      report.ccQueries++;
      let pages = null; try { pages = JSON.parse(n.body).pages; } catch {}
      if (n.kind === "ok" && Number.isInteger(pages)) { state.cc.cursor.pages = pages; continue; }
      // The CC index's robots.txt forbids automated queries: respected, channel paused for 30 days, then re-checked.
      if (n.kind === "robots_disallowed") { state.cc.backoffUntil = now + 30 * DAY; state.cc.pausedReason = "robots_disallowed"; report.errors.push("cc:robots_disallowed:paused_30d"); break; }
      if (n.status === 400 || n.status === 404) { nextPattern(); continue; }
      state.cc.backoffUntil = now + 3_600_000; report.errors.push(`cc_pages:${pat.id}:${n.kind}:${n.status}`); break; // 403/5xx: back off, keep cursor
    }
    if (state.cc.cursor.page >= state.cc.cursor.pages) { nextPattern(); continue; }
    const r = await client.get(`${ccBase()}&output=json&fl=url&page=${state.cc.cursor.page}`, { accept: "application/json,text/plain", maxBytes: 8_000_000 });
    report.ccQueries++;
    if (r.kind === "ok" || r.kind === "truncated") {
      report.ccNew += addCandidates(state.pool, storesFromCdx(r.body, pat.kind), `commoncrawl:${pat.id}`, now);
      state.cc.cursor.page++; // an empty page (e.g. all gov/edu) is just a page: keep walking
    } else if (r.status === 400) { nextPattern(); }
    else { state.cc.backoffUntil = now + 3_600_000; report.errors.push(`cc:${pat.id}:${r.kind}:${r.status}`); break; } // keep the cursor
  }
  // -- community / directory pages --
  const uniqueCommunity=[...new Set(communityPages)];
  const start=Math.max(0,Number(state.communityCursor)||0)%Math.max(1,uniqueCommunity.length);
  const selected=Array.from({length:Math.min(6,uniqueCommunity.length)},(_,i)=>uniqueCommunity[(start+i)%uniqueCommunity.length]);
  report.communityAttempts=0;
  for (const pageUrl of selected) {
    if (Date.now() >= deadline) break;
    const r = await client.get(pageUrl);
    report.communityAttempts++;
    if (r.kind !== "ok") {report.errors.push("community:"+r.kind);continue;}
    report.communityPages++;
    report.communityNew += addCandidates(state.pool, merchantLinks(r.body, pageUrl), "community", now);
  }
  state.communityCursor=uniqueCommunity.length?(start+report.communityAttempts)%uniqueCommunity.length:0;
  // -- public merchant directories (two levels: listing -> merchant page -> merchant's own site) --
  report.directoryPages = 0; report.directoryNew = 0;
  for (const dir of directories) {
    if (Date.now() >= deadline) break;
    const r = await crawlDirectory({ client, state, dir, now, deadline });
    report.directoryPages += r.pages; report.directoryNew += r.added;
    if (r.error) report.errors.push(`directory:${dir.key}:${r.error}`);
  }
  // -- probe --
  for (const rec of probeQueue(state.pool, now, probeBudget)) {
    if (Date.now() >= deadline) { report.stoppedAtDeadline = true; break; }
    try { await probeCandidate(client, rec, now); } catch (e) { rec.status = "DISCOVERED"; report.errors.push(`probe:${rec.domain}:${String(e).slice(0, 80)}`); }
    report.probed++;
  }
  report.ccPausedUntil = state.cc.backoffUntil || null;
  report.ccPausedReason = state.cc.pausedReason || null;
  report.directoryQueue = Object.values(state.dirs || {}).reduce((sum, d) => sum + (d.queue || []).length, 0);
  for (const r of Object.values(state.pool)) report.byStatus[r.status] = (report.byStatus[r.status] || 0) + 1;
  report.poolSize = Object.keys(state.pool).length;
  log({ discovery: report });
  return report;
}

/** Public Saudi Commerce Map: only verified stores are listed by name; others are counted. */
export function commerceMap(pool, registryState, now) {
  const all = Object.values(pool);
  const count = (arr, f) => arr.reduce((m, x) => { const k = f(x) || "unknown"; m[k] = (m[k] || 0) + 1; return m; }, {});
  const verified = all.filter(r => /^VERIFIED_/.test(r.status));
  return {
    generatedAt: new Date(now).toISOString(),
    totals: { discovered: all.length, probed: all.filter(r => r.last_probe).length, verified: verified.length, registrySources: Object.keys(registryState || {}).length },
    byStatus: count(all, r => r.status), byPlatform: count(all.filter(r => r.platform), r => r.platform), byChannel: count(all, r => r.discovered_via?.split(":")[0]),
    byCategory: count(verified, r => r.category),
    stores: verified.slice(0, 3000).map(r => ({ name: r.merchant_name, domain: r.domain, platform: r.platform, status: r.status, category: r.category, confidence: r.verification?.confidence, checkedAt: r.verification?.at })),
  };
}
