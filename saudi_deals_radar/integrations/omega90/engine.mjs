async function optional(name) {
  try {
    return await import(name);
  } catch {
    return null;
  }
}

export const libraries = {
  fuse:await optional("fuse.js"),
  xml:await optional("fast-xml-parser"),
  queue:await optional("p-queue"),
  retry:await optional("p-retry"),
  ajv:await optional("ajv"),
  dexie:await optional("dexie"),
  workbox:await optional("workbox-window"),
  chart:await optional("chart.js")
};

export function normalize(value) {
  return String(value??"")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064b-\u065f\u0670\u0640]/g,"")
    .replace(/[أإآ]/g,"ا")
    .replace(/ى/g,"ي")
    .replace(/ة/g,"ه")
    .replace(/[٠-٩]/g,c=>"٠١٢٣٤٥٦٧٨٩".indexOf(c))
    .replace(/[^\p{L}\p{N}]+/gu," ")
    .trim();
}

export function similarProducts(query,rows,limit=20) {
  if(!libraries.fuse)
    throw Error("Fuse unavailable");

  const Fuse=libraries.fuse.default;

  const index=new Fuse(rows,{
    keys:["normalizedTitle"],
    threshold:0.22,
    includeScore:true,
    ignoreLocation:true
  });

  return index.search(normalize(query),{
    limit:Math.min(100,limit)
  }).map(x=>({
    ...x.item,
    similarity:Math.round((1-x.score)*100),
    exactIdentity:false
  }));
}

export function parseSitemap(xml) {
  if(!libraries.xml)
    throw Error("XML parser unavailable");

  if(typeof xml!=="string" ||
     Buffer.byteLength(xml)>5000000 ||
     /<!DOCTYPE|<!ENTITY/i.test(xml))
    throw Error("Unsafe XML");

  const parser=new libraries.xml.XMLParser({
    processEntities:false,
    parseTagValue:false,
    ignoreAttributes:true
  });

  const doc=parser.parse(xml);

  const nodes=[
    doc.urlset?.url,
    doc.sitemapindex?.sitemap
  ].flatMap(x=>x?[x].flat():[]);

  return [...new Set(nodes.map(x=>x.loc)
    .filter(x=>typeof x==="string")
    .filter(x=>{
      try {
        const u=new URL(x);
        return u.protocol==="https:" &&
          !u.username && !u.password;
      } catch {
        return false;
      }
    }))].slice(0,50000);
}

export const queue=libraries.queue
  ?new libraries.queue.default({
    concurrency:3,
    interval:1000,
    intervalCap:5
  }):null;

export async function retry(task) {
  if(!libraries.retry)
    return task();

  return libraries.retry.default(task,{
    retries:2,
    minTimeout:500,
    maxTimeout:3000,
    randomize:true,
    shouldRetry:({error})=>
      [500,502,503,504].includes(error.status)
  });
}

const validator=libraries.ajv
  ?new libraries.ajv.default().compile({
    type:"object",
    required:["id","title","price","currency","url"],
    properties:{
      id:{type:"string",minLength:1},
      title:{type:"string",minLength:1},
      price:{type:"number",exclusiveMinimum:0},
      currency:{type:"string",pattern:"^[A-Z]{3}$"},
      url:{type:"string",pattern:"^https?://"}
    }
  }):null;

export function validProduct(row) {
  if(validator && !validator(row)) return false;

  return Boolean(
    row &&
    typeof row.id==="string" &&
    row.id &&
    typeof row.title==="string" &&
    row.title &&
    Number.isFinite(row.price) &&
    row.price>0 &&
    /^[A-Z]{3}$/.test(row.currency||"") &&
    /^https?:\/\//.test(row.url||"")
  );
}

export function exactComparisons(rows) {
  const groups=new Map();

  for(const row of rows) {
    if(!validProduct(row) ||
       !row.matchKey ||
       !row.sourceKey) continue;

    const key=JSON.stringify([
      row.currency,row.matchKey
    ]);

    if(!groups.has(key))
      groups.set(key,new Map());

    const stores=groups.get(key);
    const old=stores.get(row.sourceKey);

    if(!old || row.price<old.price)
      stores.set(row.sourceKey,row);
  }

  return [...groups.values()]
    .filter(x=>x.size>1)
    .map(x=>{
      const products=[...x.values()]
        .sort((a,b)=>a.price-b.price);

      return {
        title:products[0].title,
        currency:products[0].currency,
        stores:products.length,
        lowestProductPrice:products[0].price,
        highestProductPrice:products.at(-1).price,
        shippingIncluded:false,
        products
      };
    });
}
