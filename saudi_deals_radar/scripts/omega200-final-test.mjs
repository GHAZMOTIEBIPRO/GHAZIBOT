import assert from "node:assert/strict";
import fs from "node:fs";

import {
  evaluate
} from "./v5/price-truth.mjs";

import {
  buildCatalogShards,
  verifyCatalogShards
} from "./v6/catalog-shards.mjs";

const ctx={
  now:Date.now(),
  shippingEvidence:"local_context"
};

const obs={
  title:"Test product",
  productUrl:"https://example.com/product",
  currentPrice:50,
  currency:"SAR",
  availability:"in_stock",
  declaredPrevious:100,
  declaredPreviousKind:"regular_price",
  imageUrl:"https://example.com/image.jpg"
};

for(const bad of [
  Infinity,
  -Infinity,
  NaN,
  0,
  -1,
  "50"
]){
  assert.equal(
    evaluate({
      ...obs,
      currentPrice:bad
    },ctx).publish,
    false
  );
}

assert.equal(
  evaluate({
    ...obs,
    declaredPrevious:Infinity
  },ctx).publish,
  false
);

assert.equal(
  evaluate({
    ...obs,
    currency:"EUR"
  },{
    ...ctx,
    fx:{rates:{EUR:-4}}
  }).publish,
  false
);

assert.equal(
  evaluate(obs,ctx).publish,
  true
);

const catalog={
  engine:"omega200",
  generatedAt:new Date().toISOString(),
  fields:["id","category"],
  items:[
    ["1","أطفال"],
    ["2","عطور"]
  ]
};

const result=buildCatalogShards(catalog);

assert.equal(
  verifyCatalogShards(
    catalog,
    result.manifest,
    name=>result.files.get(name)
  ).rows,
  2
);

assert.throws(()=>buildCatalogShards({
  ...catalog,
  fields:["id","category","category"]
}));

assert.throws(()=>buildCatalogShards({
  ...catalog,
  items:[["1"]]
}));

const app=fs.readFileSync(
  new URL("../public/app.js",import.meta.url),
  "utf8"
);

assert.ok(app.includes("omegaComparisonSearch"));
assert.ok(app.includes("omegaPriceRange"));

console.log("OMEGA200 FINAL TESTS PASSED");
