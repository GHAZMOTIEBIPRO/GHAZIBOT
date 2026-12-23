import assert from "node:assert/strict";

import {
  normalize,
  safeProductUrl,
  catalogQuality,
  balancedRows
} from "./omega100/quality.mjs";

import {
  buildCatalog,
  CATALOG_FIELDS
} from "./v6/catalog.mjs";

assert.equal(normalize("آيفون ١٦"),"ايفون 16");

assert.equal(
  safeProductUrl("https://example.com/p"),
  true
);

assert.equal(
  safeProductUrl("javascript:alert(1)"),
  false
);

assert.equal(
  safeProductUrl("https://user:pass@example.com"),
  false
);

assert.deepEqual(
  balancedRows([
    ["a",1],["a",2],["b",3]
  ],0,2),
  [["a",1],["b",3],["a",2]]
);

const now=Date.now();

const observations=Array.from(
  {length:3000},
  (_,i)=>({
    id:"p"+i,
    sourceKey:i<2900?"large":"small",
    store:i<2900?"Large":"Small",
    title:"Product "+i,
    category:"منوع",
    price:100+i%20,
    currency:"SAR",
    url:"https://example.com/p/"+i,
    matchKey:null
  })
);

observations[0].matchKey="same-model";
observations[2999].matchKey="same-model";

const catalog=buildCatalog({
  observations,
  verifiedKeys:new Set(["large","small"]),
  now,
  maxItems:1000
});

assert.equal(catalog.items.length,1000);

const report=catalogQuality(catalog,now);

assert.equal(report.invalid,0);
assert.equal(report.duplicate,0);
assert.equal(report.stores,2);
assert.equal(report.exactComparisonGroups,1);

const I=CATALOG_FIELDS.indexOf("sourceKey");

assert.ok(
  catalog.items.filter(x=>x[I]==="small").length>1
);

assert.equal(
  catalogQuality({
    ...catalog,
    items:[...catalog.items,catalog.items[0]]
  },now).duplicate,1
);

console.log("OMEGA100 PRODUCTION TESTS PASSED");
console.log(JSON.stringify(report,null,2));
