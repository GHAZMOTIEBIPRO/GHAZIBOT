import {
  comparisonPairs, merchantKey
} from "../omega200/comparisons.mjs";

// PRICE COMPARISON base (catalog.json): every in-stock product observed at verified stores, at its CURRENT
// price — regular or discounted — kept apart from deals.json / offers.json. It never claims a discount:
// it answers "where is this sold, at what price now, what was its 30-day low/high, is it in stock".
// Compact rows (one array per product) keep the public file small; the site loads it only on demand.
import {
  balancedRows,
  safeProductUrl
} from "../omega100/quality.mjs";

import {
  inferCategory
} from "../omega110/intelligence.mjs";

const DAY = 86_400_000;
export const CATALOG_FIELDS = ["id", "sourceKey", "store", "title", "category", "price", "currency", "url", "image", "seenAt", "low30", "high30", "matchKey", "brand"];
export const CATALOG_MAX_ITEMS = 150_000;
// Retain a bounded compatibility file well below the publisher's 90 MiB guard.
export const CATALOG_MAX_BYTES = 64 * 1024 * 1024;
const CATALOG_METADATA_RESERVE = 64 * 1024;
const KEEP_DAYS = 7;

function window30(entry, now) {
  const segs = (entry?.seg || []).filter(s => s.a === 1 && s.to >= now - 30 * DAY);
  if (!segs.length) return [null, null];
  return [Math.min(...segs.map(s => s.p)), Math.max(...segs.map(s => s.p))];
}

export function catalogRow(o, memory, now) {
  const [low, high] = window30(memory?.[o.id], now);
  return [o.id, o.sourceKey, o.store, String(o.title || "").slice(0, 140), (o.category && o.category !== "منوع"
      ? o.category
      : inferCategory(o.title) || "منوع"), o.price, o.currency, o.url, o.image || null, Math.floor(now / 60000), low, high, o.matchKey || null, o.brand || null];
}

export function buildCatalog({ previous = [], observations = [], memory = {}, scannedKeys = new Set(), observedIds = new Set(), verifiedKeys = new Set(), keepVerified = new Set(), now = Date.now(), maxItems = CATALOG_MAX_ITEMS, maxBytes = CATALOG_MAX_BYTES }) {
  const I = Object.fromEntries(CATALOG_FIELDS.map((f, i) => [f, i]));
  if (!Number.isSafeInteger(maxItems) || maxItems < 1)
    throw Error("invalid catalog item budget");
  if (!Number.isSafeInteger(maxBytes) || maxBytes <= CATALOG_METADATA_RESERVE)
    throw Error("invalid catalog byte budget");

  const byId = new Map(), freshIds=new Set();
  // Partial scans are not evidence that unvisited units disappeared; preserve original observation timestamps.
  for (const r of previous || []) {
    if(!Array.isArray(r) ||
      !r[I.id] ||
      !r[I.title] ||
      !safeProductUrl(r[I.url]) ||
      !Number.isFinite(r[I.price]) ||
      r[I.price] <= 0 ||
      !/^[A-Z]{3}$/.test(r[I.currency] || "") ||
      observedIds.has(r[I.id])||!keepVerified.has(r[I.sourceKey])||(scannedKeys.has(r[I.sourceKey])&&!verifiedKeys.has(r[I.sourceKey])))continue;
    const ts=Number(r[I.seenAt])*60000;if(!Number.isFinite(ts)||ts>now+300000||now-ts>KEEP_DAYS*DAY)continue;
    let retained=r;

    if(!r[I.category] || r[I.category]==="منوع") {
      const inferred=inferCategory(r[I.title]);

      if(inferred) {
        retained=[...r];
        retained[I.category]=inferred;
      }
    }

    byId.set(retained[I.id],retained);
  }
  // fresh rows: in stock, priced, linked, from stores verified this run
  for (const o of observations) {
    if (!o.id || !o.title ||
      !safeProductUrl(o.url) ||
      !verifiedKeys.has(o.sourceKey) || !Number.isFinite(o.price) || !(o.price > 0) || !/^[A-Z]{3}$/.test(o.currency || "") || !/^https?:\/\//.test(o.url || "")) continue;
    byId.set(o.id, catalogRow(o, memory, now));freshIds.add(o.id);
  }
  const ranked = [...byId.values()].sort((a, b) => b[I.seenAt] - a[I.seenAt]);
  // Keep a bounded reserve for exact, same-currency comparisons. Reserve at most
  // 10% of slots, in complete pairs from distinct stores. All rows already passed
  // the normal freshness/store checks; the remaining slots retain recency order.
  const reserve = Math.floor(maxItems / 10);
  const selected = new Map();
  let usedBytes = 2, skippedForBytes = 0;
  const rowBytes = r => Buffer.byteLength(JSON.stringify(r)) + 1;
  const budget = maxBytes - CATALOG_METADATA_RESERVE;
  const add = (r,bytes=rowBytes(r)) => {
    if (selected.has(r[I.id])) return;
    selected.set(r[I.id],r);
    usedBytes+=bytes;
  };
  if (
    (ranked.length > maxItems ||
     ranked.reduce((n,r)=>n+rowBytes(r),0)>budget)
    && reserve >= 2
  ) {
    for(const [a,b] of comparisonPairs(ranked,I)) {
      if(selected.size+2>reserve) break;

      const aBytes=rowBytes(a);
      const bBytes=rowBytes(b);

      if(usedBytes+aBytes+bBytes>budget)
        continue;

      add(a,aBytes);
      add(b,bBytes);
    }
  }

  // Preserve a diversified sample before filling
  // remaining capacity by observation recency.
  const diversityBudget=Math.floor(maxItems*0.10);

  const diverse=balancedRows(
    ranked,I.sourceKey,100
  );

  let diverseAdded=0;

  for(const row of diverse) {
    if(diverseAdded>=diversityBudget ||
       selected.size>=maxItems) break;

    if(selected.has(row[I.id])) continue;

    const bytes=rowBytes(row);

    if(usedBytes+bytes>budget) continue;

    add(row,bytes);
    diverseAdded++;
  }

  for (const row of ranked) {
    if (selected.size >= maxItems) break;
    if(selected.has(row[I.id]))continue;
    const bytes=rowBytes(row);
    if(usedBytes+bytes>budget){skippedForBytes++;continue;}
    add(row,bytes);
  }
  const items = [...selected.values()].sort((a, b) => b[I.seenAt] - a[I.seenAt]);
  const stores = new Set(items.map(r => merchantKey(r[I.sourceKey])));
  const groups = new Map();
  for (const r of items) if (r[I.matchKey]) groups.set(r[I.currency]+":"+r[I.matchKey], (groups.get(r[I.currency]+":"+r[I.matchKey]) || new Set()).add(merchantKey(r[I.sourceKey])));
  const multiStore = [...groups.values()].filter(s => s.size > 1).length;
  return { items, fields: CATALOG_FIELDS, maxItems, counts: { items: items.length, stores: stores.size, fresh: items.filter(r=>freshIds.has(r[I.id])).length, retained:items.filter(r=>!freshIds.has(r[I.id])).length, eligibleBeforeCap:byId.size, droppedByCap:Math.max(0,byId.size-items.length), droppedByByteBudget:skippedForBytes, comparableAcrossStores: multiStore,
    estimatedItemBytes: usedBytes,
    byteBudget: budget,
    utilizationPercent: Math.round(items.length/maxItems*100),
    byteUtilizationPercent: Math.round(usedBytes/budget*100) } };
}
