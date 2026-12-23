// GHAZI_OMEGA_V14
import { CATALOG_FIELDS } from "./catalog.mjs";

export function compareCatalog(
  catalog,
  {
    now = Date.now(),
    maxAgeHours = 24,
    maxGroups = 5000
  } = {}
) {
  const fields = catalog.fields || CATALOG_FIELDS;

  const I = Object.fromEntries(
    fields.map((f,i)=>[f,i])
  );

  for (const field of [
    "id","sourceKey","store","title",
    "price","currency","url","seenAt","matchKey"
  ]) {
    if (!(field in I)) {
      throw new Error("Missing field: "+field);
    }
  }

  const groups = new Map();

  for (const row of catalog.items || []) {
    if (!Array.isArray(row)) continue;

    const price = row[I.price];
    const currency = row[I.currency];
    const matchKey = row[I.matchKey];
    const source = row[I.sourceKey];
    const seenAt = Number(row[I.seenAt])*60000;

    if (!matchKey || !source) continue;
    if (currency !== "SAR") continue;

    if (!Number.isFinite(price) || price<=0)
      continue;

    if (!Number.isFinite(seenAt)) continue;
    if (seenAt>now+300000) continue;

    if (now-seenAt>maxAgeHours*3600000)
      continue;

    try {
      const url = new URL(row[I.url]);

      if (!["https:","http:"].includes(url.protocol))
        continue;

      if (url.username || url.password)
        continue;

    } catch {
      continue;
    }

    const key = JSON.stringify([
      currency,matchKey
    ]);

    if (!groups.has(key)) {
      groups.set(key,new Map());
    }

    const stores = groups.get(key);

    const product = {
      id:row[I.id],
      sourceKey:source,
      store:row[I.store],
      title:row[I.title],
      price,
      currency,
      url:row[I.url],
      seenAt:new Date(seenAt).toISOString()
    };

    const previous = stores.get(source);

    if (
      !previous ||
      Date.parse(product.seenAt)>
        Date.parse(previous.seenAt) ||
      (
        product.seenAt===previous.seenAt &&
        price<previous.price
      )
    ) {
      stores.set(source,product);
    }
  }

  const comparisons = [];

  for (const [key,stores] of groups) {
    if (stores.size<2) continue;

    const offers = [...stores.values()]
      .sort((a,b)=>a.price-b.price);

    const best = offers[0];
    const highest = offers[offers.length-1];

    const saving = Math.round(
      (highest.price-best.price)*100
    )/100;

    const savingPercent = Math.round(
      saving/highest.price*1000
    )/10;

    comparisons.push({
      key,
      title:best.title,
      storeCount:offers.length,
      best,
      highest,
      saving,
      savingPercent,
      offers,
      shippingIncluded:false,
      priceType:"observed_product_price"
    });
  }

  comparisons.sort(
    (a,b)=>b.saving-a.saving
  );

  return {
    generatedAt:new Date(now).toISOString(),
    maxAgeHours,
    comparableProducts:comparisons.length,
    returnedGroups:Math.min(
      comparisons.length,maxGroups
    ),
    comparisons:comparisons.slice(0,maxGroups)
  };
}
