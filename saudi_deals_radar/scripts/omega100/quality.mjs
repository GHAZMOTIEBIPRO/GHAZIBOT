const DAY=86400000;

export function normalize(value) {
  return String(value??"")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064b-\u065f\u0670\u0640]/g,"")
    .replace(/[أإآ]/g,"ا")
    .replace(/ى/g,"ي")
    .replace(/[٠-٩]/g,c=>"٠١٢٣٤٥٦٧٨٩".indexOf(c))
    .replace(/[۰-۹]/g,c=>"۰۱۲۳۴۵۶۷۸۹".indexOf(c))
    .replace(/[^\p{L}\p{N}]+/gu," ")
    .trim();
}

export function safeProductUrl(value) {
  try {
    const u=new URL(value);

    return (
      ["http:","https:"].includes(u.protocol) &&
      !u.username &&
      !u.password &&
      u.hostname.includes(".")
    );
  } catch {
    return false;
  }
}

export function catalogQuality(catalog,now=Date.now()) {
  if(!Array.isArray(catalog.fields) ||
     !Array.isArray(catalog.items))
    throw Error("Invalid catalog");

  const I=Object.fromEntries(
    catalog.fields.map((f,i)=>[f,i])
  );

  const required=[
    "id","sourceKey","title","price",
    "currency","url","seenAt","matchKey"
  ];

  for(const field of required)
    if(!(field in I))
      throw Error("Missing field: "+field);

  const ids=new Set();
  const stores=new Map();
  const categories=new Map();
  const groups=new Map();

  let invalid=0;
  let duplicate=0;
  let stale=0;
  let unknown=0;
  let matched=0;

  for(const r of catalog.items) {
    if(!Array.isArray(r)) {
      invalid++;
      continue;
    }

    const id=r[I.id];
    const source=r[I.sourceKey];
    const price=r[I.price];
    const currency=r[I.currency];
    const title=r[I.title];
    const seen=Number(r[I.seenAt])*60000;

    if(!id || !source || !title ||
       !Number.isFinite(price) ||
       price<=0 ||
       !/^[A-Z]{3}$/.test(currency||"") ||
       !safeProductUrl(r[I.url])) {
      invalid++;
      continue;
    }

    if(ids.has(id)) {
      duplicate++;
      continue;
    }

    ids.add(id);

    if(!Number.isFinite(seen) ||
       seen>now+300000 ||
       now-seen>7*DAY) {
      stale++;
      continue;
    }

    stores.set(source,(stores.get(source)||0)+1);

    const category=r[I.category]||"منوع";

    categories.set(
      category,
      (categories.get(category)||0)+1
    );

    if(category==="منوع") unknown++;

    if(r[I.matchKey]) {
      matched++;

      const key=JSON.stringify([
        currency,r[I.matchKey]
      ]);

      if(!groups.has(key))
        groups.set(key,new Map());

      const group=groups.get(key);
      const old=group.get(source);

      if(!old || price<old.price)
        group.set(source,{price,title});
    }
  }

  const exact=[...groups.values()]
    .filter(x=>x.size>1);

  const rankedStores=[...stores.entries()]
    .sort((a,b)=>b[1]-a[1]);

  const valid=[...stores.values()]
    .reduce((a,b)=>a+b,0);

  const pct=(n,d)=>d
    ?Math.round(n/d*10000)/100:0;

  return {
    generatedAt:new Date(now).toISOString(),
    products:catalog.items.length,
    validProducts:valid,
    invalid,
    duplicate,
    stale,
    stores:stores.size,
    categories:categories.size,
    unknownCategory:unknown,
    unknownCategoryPercent:pct(unknown,valid),
    productsWithMatchKey:matched,
    exactComparisonGroups:exact.length,
    topTwoStoreConcentration:pct(
      rankedStores.slice(0,2)
        .reduce((a,b)=>a+b[1],0),valid
    ),
    topStores:rankedStores.slice(0,20),
    categoryDistribution:Object.fromEntries(categories),
    comparisonExamples:exact.slice(0,20)
      .map(g=>{
        const values=[...g.values()]
          .sort((a,b)=>a.price-b.price);

        return {
          title:values[0].title,
          stores:g.size,
          lowest:values[0].price,
          highest:values.at(-1).price
        };
      })
  };
}

// Balanced ordering without discarding eligible products.
export function balancedRows(rows,sourceIndex,limit) {
  const buckets=new Map();

  for(const row of rows) {
    const source=row[sourceIndex];

    if(!buckets.has(source))
      buckets.set(source,[]);

    buckets.get(source).push(row);
  }

  const sources=[...buckets.values()];
  const result=[];

  for(let i=0;i<limit;i++) {
    let added=false;

    for(const bucket of sources) {
      if(i<bucket.length) {
        result.push(bucket[i]);
        added=true;
      }
    }

    if(!added) break;
  }

  return result;
}
