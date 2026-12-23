import assert from "node:assert/strict";
import {comparisonPairs} from "./omega200/comparisons.mjs";

const I={
  matchKey:0,
  currency:1,
  sourceKey:2,
  price:3,
  seenAt:4
};

const rows=[
  ["A","SAR","shop1",100,1],
  ["A","SAR","shop2",80,1],
  ["A","SAR","shop3",120,1],
  ["A","USD","shop4",10,1],
  ["B","SAR","shop1",50,1],
  ["B","SAR","shop1",60,2]
];

const pairs=comparisonPairs(rows,I);

assert.equal(pairs.length,1);
assert.equal(pairs[0][0][3],80);
assert.equal(pairs[0][1][3],120);
assert.notEqual(pairs[0][0][2],pairs[0][1][2]);

console.log("COMPARISON ENGINE PASSED");
