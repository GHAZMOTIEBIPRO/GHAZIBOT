// Confirmed language storefronts of the same Saudi merchant. Keep source IDs for crawling.
export function merchantKey(source) {
  return source === "cand_en_mamasandpapas_com_sa" ? "mamas_papas_sa" : source;
}
export function comparisonPairs(rows,I) {
  const groups=new Map();

  for(const row of rows) {
    if(!row[I.matchKey] ||
       !row[I.sourceKey] ||
       !Number.isFinite(row[I.price]) ||
       row[I.price]<=0) continue;

    const key=JSON.stringify([
      row[I.currency],
      row[I.matchKey]
    ]);

    if(!groups.has(key))
      groups.set(key,new Map());

    const stores=groups.get(key);
    const merchant=merchantKey(row[I.sourceKey]);
    const old=stores.get(merchant);

    if(!old ||
       row[I.seenAt]>old[I.seenAt] ||
       (
         row[I.seenAt]===old[I.seenAt] &&
         row[I.price]<old[I.price]
       )) {
      stores.set(merchant,row);
    }
  }

  const pairs=[];

  for(const stores of groups.values()) {
    if(stores.size<2) continue;

    const rows=[...stores.values()].sort(
      (a,b)=>a[I.price]-b[I.price]
    );

    pairs.push([
      rows[0],
      rows[rows.length-1]
    ]);
  }

  return pairs.sort(
    (a,b)=>
      Math.min(b[0][I.seenAt],b[1][I.seenAt])-
      Math.min(a[0][I.seenAt],a[1][I.seenAt])
  );
}
