export function marketCoverage(rows=[]){
  const categories={},stores={};
  for(const row of rows){
    const c=String(row.category??"غير مصنف");
    const s=String(row.storeId??row.store??"unknown");
    categories[c]=(categories[c]??0)+1;
    stores[s]=(stores[s]??0)+1;
  }
  const priorities=[
    "الأطفال","الجمال","السوبرماركت","المعدات والأدوات"
  ].map(category=>({
    category,count:categories[category]??0
  })).sort((a,b)=>a.count-b.count);
  return {
    total:rows.length,
    categories,stores,priorities,
    uniqueStores:Object.keys(stores).length
  };
}
