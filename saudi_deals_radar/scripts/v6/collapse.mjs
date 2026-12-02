// Display grouping: the same product sold in several sizes at the SAME price pair is one card on the
// site, listing the sizes. Price Truth still judges every unit on its own (identity keeps size); this
// only removes visual repetition. Different prices, conditions, currencies or stores never merge.

function productPath(url) {
  try { const u = new URL(url); return `${u.host}${u.pathname.replace(/\/+$/, "")}`; } catch { return null; }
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
