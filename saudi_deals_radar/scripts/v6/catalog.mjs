// PRICE COMPARISON base (catalog.json): every in-stock product observed at verified stores, at its CURRENT
// price — regular or discounted — kept apart from deals.json / offers.json. It never claims a discount:
// it answers "where is this sold, at what price now, what was its 30-day low/high, is it in stock".
// Compact rows (one array per product) keep the public file small; the site loads it only on demand.
const DAY = 86_400_000;
export const CATALOG_FIELDS = ["id", "sourceKey", "store", "title", "category", "price", "currency", "url", "image", "seenAt", "low30", "high30", "matchKey", "brand"];
export const CATALOG_MAX_ITEMS = 50_000;
const KEEP_DAYS = 7;

function window30(entry, now) {
  const segs = (entry?.seg || []).filter(s => s.a === 1 && s.to >= now - 30 * DAY);
  if (!segs.length) return [null, null];
  return [Math.min(...segs.map(s => s.p)), Math.max(...segs.map(s => s.p))];
}

export function catalogRow(o, memory, now) {
  const [low, high] = window30(memory?.[o.id], now);
  return [o.id, o.sourceKey, o.store, String(o.title || "").slice(0, 140), o.category || "منوع", o.price, o.currency, o.url, o.image || null, Math.floor(now / 60000), low, high, o.matchKey || null, o.brand || null];
}

export function buildCatalog({ previous = [], observations = [], memory = {}, scannedKeys = new Set(), observedIds = new Set(), verifiedKeys = new Set(), keepVerified = new Set(), now = Date.now(), maxItems = CATALOG_MAX_ITEMS }) {
  const I = Object.fromEntries(CATALOG_FIELDS.map((f, i) => [f, i]));
  const byId = new Map(), freshIds=new Set();
  // Partial scans are not evidence that unvisited units disappeared; preserve original observation timestamps.
  for (const r of previous || []) {
    if(!Array.isArray(r)||observedIds.has(r[I.id])||!keepVerified.has(r[I.sourceKey])||(scannedKeys.has(r[I.sourceKey])&&!verifiedKeys.has(r[I.sourceKey])))continue;
    const ts=Number(r[I.seenAt])*60000;if(!Number.isFinite(ts)||ts>now+300000||now-ts>KEEP_DAYS*DAY)continue;
    byId.set(r[I.id], r);
  }
  // fresh rows: in stock, priced, linked, from stores verified this run
  for (const o of observations) {
    if (!verifiedKeys.has(o.sourceKey) || !Number.isFinite(o.price) || !(o.price > 0) || !/^[A-Z]{3}$/.test(o.currency || "") || !/^https?:\/\//.test(o.url || "")) continue;
    byId.set(o.id, catalogRow(o, memory, now));freshIds.add(o.id);
  }
  const items = [...byId.values()].sort((a, b) => b[I.seenAt] - a[I.seenAt]).slice(0, maxItems);
  const stores = new Set(items.map(r => r[I.sourceKey]));
  const groups = new Map();
  for (const r of items) if (r[I.matchKey]) groups.set(r[I.currency]+":"+r[I.matchKey], (groups.get(r[I.currency]+":"+r[I.matchKey]) || new Set()).add(r[I.sourceKey]));
  const multiStore = [...groups.values()].filter(s => s.size > 1).length;
  return { items, fields: CATALOG_FIELDS, maxItems, counts: { items: items.length, stores: stores.size, fresh: items.filter(r=>freshIds.has(r[I.id])).length, retained:items.filter(r=>!freshIds.has(r[I.id])).length, eligibleBeforeCap:byId.size, droppedByCap:Math.max(0,byId.size-items.length), comparableAcrossStores: multiStore } };
}
