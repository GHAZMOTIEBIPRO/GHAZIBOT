import assert from "node:assert/strict";

import {
  buildCatalog,
  catalogRow,
  CATALOG_FIELDS
} from "./v6/catalog.mjs";

const now=Date.now();

const row=catalogRow({
  id:"item-1",
  sourceKey:"shop",
  title:"حفاضات أطفال",
  category:"منوع",
  price:50,
  currency:"SAR",
  url:"https://example.com/item"
},{},now);

const I=Object.fromEntries(
  CATALOG_FIELDS.map((f,i)=>[f,i])
);

row[I.category]="منوع";

const result=buildCatalog({
  previous:[row],
  keepVerified:new Set(["shop"]),
  now
});

assert.equal(result.items.length,1);
assert.equal(result.items[0][I.category],"أطفال");
assert.equal(row[I.category],"منوع");

console.log("RETAINED CATEGORY TEST PASSED");
