import assert from "node:assert/strict";
import {CATALOG_FIELDS} from "./v6/catalog.mjs";
import {compareCatalog} from "./v6/omega-compare.mjs";

const now = Date.now();

const make = (
  id,store,price,key,
  currency="SAR",age=0
)=>[
  id,store,store,"Test product",
  "أجهزة منزلية",price,currency,
  "https://example.com/"+id,
  null,
  Math.floor((now-age*3600000)/60000),
  null,null,key,"Test brand"
];

const catalog = {
  fields:CATALOG_FIELDS,
  items:[
    make("1","A",100,"exact-1"),
    make("2","B",150,"exact-1"),
    make("3","C",200,"exact-1"),
    make("4","D",50,"exact-1","SAR",48),
    make("5","E",1,"exact-1","USD"),
    make("6","F",80,"different-variant"),
    make("7","G",0,"exact-1"),
    make("8","H",20,null)
  ]
};

const result = compareCatalog(catalog,{now});

assert.equal(result.comparableProducts,1);

const item = result.comparisons[0];

assert.equal(item.storeCount,3);
assert.equal(item.best.price,100);
assert.equal(item.highest.price,200);
assert.equal(item.saving,100);
assert.equal(item.savingPercent,50);
assert.equal(item.shippingIncluded,false);

assert.equal(
  compareCatalog({
    fields:CATALOG_FIELDS,
    items:[]
  },{now}).comparableProducts,
  0
);

console.log("OMEGA V14 TESTS PASS");
