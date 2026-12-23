import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const source = fs.readFileSync(
  new URL("../public/app.js",import.meta.url),
  "utf8"
);

const start = source.indexOf(
  "function omegaCompareGroups("
);

const end = source.indexOf(
  "function renderCompare()",start
);

assert.ok(start>=0 && end>start);

const ctx = vm.createContext({});

vm.runInContext(
  source.slice(start,end),ctx
);

const now = Date.now();
const seenAt = Math.floor(now/60000);

const row = {
  id:"p1",
  store:"A",
  sourceKey:"a",
  title:"Product",
  currency:"SAR",
  price:100,
  matchKey:"exact",
  seenAt
};

const result = ctx.omegaCompareGroups([
  row,
  {...row,price:120},
  {...row,store:"B",sourceKey:"b",price:150},
  {...row,store:"C",sourceKey:"c",price:1,
    seenAt:seenAt-2880},
  {...row,store:"D",sourceKey:"d",currency:"USD"},
  {...row,store:"E",sourceKey:"e",price:-1}
],now);

assert.equal(result.length,2);
assert.equal(result[0][0].currency,"SAR");
assert.equal(result[1][0].currency,"USD");
assert.equal(result[1].length,1);
assert.equal(result[0].length,2);
assert.equal(result[0][0].price,100);
assert.equal(result[0][1].price,150);

assert.equal(
  ctx.omegaCompareGroups([],now).length,0
);

console.log("OMEGA FINAL TESTS PASS");
