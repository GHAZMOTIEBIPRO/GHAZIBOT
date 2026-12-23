import assert from "node:assert/strict";

import {
  buildCatalog,
  CATALOG_MAX_ITEMS,
  CATALOG_MAX_BYTES
} from "./v6/catalog.mjs";

import {
  buildCatalogShards,
  verifyCatalogShards
} from "./v6/catalog-shards.mjs";

const now=Date.now();

const observations=Array.from(
  {length:160000},
  (_,i)=>({
    id:"product-"+i,
    sourceKey:"store-"+(i%100),
    store:"Store "+(i%100),
    title:"Product "+i,
    category:"منوع",
    price:100+i%100,
    currency:"SAR",
    url:"https://example.com/p/"+i
  })
);

const verifiedKeys=new Set(
  observations.map(x=>x.sourceKey)
);

const catalog=buildCatalog({
  observations,
  verifiedKeys,
  now
});

assert.equal(CATALOG_MAX_ITEMS,150000);

assert.equal(
  catalog.items.length,
  150000
);

assert.equal(
  catalog.counts.eligibleBeforeCap,
  160000
);

assert.equal(
  catalog.counts.droppedByCap,
  10000
);

assert.ok(
  Buffer.byteLength(JSON.stringify(catalog))
  <= CATALOG_MAX_BYTES
);

const snapshot={
  ...catalog,
  engine:"omega70-test",
  generatedAt:new Date(now).toISOString(),
  dataAsOf:new Date(now).toISOString()
};

const {files,manifest}=
  buildCatalogShards(snapshot);

const verified=verifyCatalogShards(
  snapshot,
  manifest,
  name=>files.get(name)
);

assert.equal(verified.rows,150000);

console.log(JSON.stringify({
  test:"OMEGA70",
  inputProducts:observations.length,
  retainedProducts:catalog.items.length,
  dropped:catalog.counts.droppedByCap,
  stores:catalog.counts.stores,
  bytes:Buffer.byteLength(
    JSON.stringify(catalog)
  ),
  shards:verified.shards,
  verifiedRows:verified.rows
},null,2));

console.log("OMEGA70 STORAGE TEST PASSED");
