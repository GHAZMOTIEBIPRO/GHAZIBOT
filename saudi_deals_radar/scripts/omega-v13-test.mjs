import assert from "node:assert/strict";

import {
  coverageGroup,
  diversifyExploration,
  selectSources
} from "./v5/registry.mjs";

const source = (key,category,extra={})=>({
  key,
  category,
  marketChannel:"saudi",
  priority:80,
  sourceRole:"merchant_direct",
  publishAllowed:false,
  ...extra
});

const rows = [
  source("a","grocery"),
  source("b","grocery"),
  source("c","أطفال"),
  source("d","مكياج وجمال"),
  source("e","أدوات ومعدات"),
  source("f","أجهزة منزلية")
];

assert.equal(coverageGroup(rows[2]),"children");
assert.equal(coverageGroup(rows[3]),"beauty");
assert.equal(coverageGroup(rows[4]),"tools");

const picked = diversifyExploration(rows,4);

assert.equal(picked.length,4);

assert.equal(
  new Set(picked.map(coverageGroup)).size,
  4
);

assert.equal(
  diversifyExploration(rows,0).length,
  0
);

assert.equal(
  diversifyExploration([],10).length,
  0
);

assert.equal(
  diversifyExploration(rows,20).length,
  rows.length
);

const now = Date.now();

const selected = selectSources([
  ...rows,
  source("blocked","grocery",{
    accessPolicy:"blocked"
  }),
  source("forbidden","beauty",{
    accessPolicy:"terms_forbid"
  }),
  source("cooldown","tools")
],{
  cooldown:{
    cooldownUntil:now+86400000
  }
},{
  now,
  max:6,
  explorationShare:0.5
});

assert.ok(selected.length<=6);

assert.ok(!selected.some(
  x=>["blocked","forbidden","cooldown"]
    .includes(x.key)
));

assert.ok(selected.every(
  x=>x.publishAllowed===false
));

console.log("OMEGA V13 TESTS PASS");
