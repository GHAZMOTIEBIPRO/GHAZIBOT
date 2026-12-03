// Display grouping: the same product sold in several sizes at the SAME price pair is one card on the
// site, listing the sizes. Price Truth still judges every unit on its own (identity keeps size); this
// only removes visual repetition. Different prices, conditions, currencies or stores never merge.

function productPath(url) {
  try { const u = new URL(url); return `${u.host}${u.pathname.replace(/\/+$/, "")}`; } catch { return null; }
}

// Bilingual stores (e.g. WooCommerce + WPML) publish the same product twice: an Arabic and an English
// page with different URLs and product ids. Two cards merge only when they are from the same store,
// show the same image, have identical prices/currency/condition/grade, and are a translation pair
// (one title in Arabic script, the other not). The Arabic card is kept. Placeholder images never merge.
const ARABIC = /[؀-ۿ]/;
export function collapseTranslations(deals) {
  const byKey = new Map();
  const out = [];
  for (const d of deals) {
    const img = String(d.imageUrl || "").split("?")[0];
    if (!img || /placeholder|no[-_]?image|default/i.test(img)) { out.push(d); continue; }
    const key = [d.sourceKey || d.store, img, d.currency, d.currentPrice, d.previousPrice, d.condition || "new", d.evidenceGrade].join("|");
    const other = byKey.get(key);
    if (!other) { byKey.set(key, d); out.push(d); continue; }
    const pair = ARABIC.test(other.title || "") !== ARABIC.test(d.title || "");
    if (!pair || other.altTitle) { out.push(d); continue; } // one translation partner per card, never more
    const keepArabic = ARABIC.test(d.title || "") ? d : other;
    const drop = keepArabic === d ? other : d;
    const merged = { ...keepArabic, altTitle: drop.title, altProductUrl: drop.productUrl, score: Math.max(keepArabic.score || 0, drop.score || 0) };
    out[out.indexOf(other)] = merged;
    byKey.set(key, merged);
  }
  return out;
}

export function collapseSizes(deals) {
  const groups = new Map();
  const out = [];
  for (const d of deals) {
    const path = productPath(d.productUrl);
    if (!path) { out.push(d); continue; }
    const key = [d.sourceKey || d.store, path, d.currency, d.currentPrice, d.previousPrice, d.condition || "new", d.evidenceGrade].join("|");
    const g = groups.get(key);
    if (!g) { const first = { ...d, sizes: d.size ? [d.size] : [], variantCount: 1 }; groups.set(key, first); out.push(first); continue; }
    g.variantCount++;
    if (d.size && !g.sizes.includes(d.size)) g.sizes.push(d.size);
    if ((d.score || 0) > (g.score || 0)) g.score = d.score;
  }
  for (const d of out) if (d.sizes && d.sizes.length <= 1 && d.variantCount === 1) { delete d.sizes; delete d.variantCount; }
  return out;
}
