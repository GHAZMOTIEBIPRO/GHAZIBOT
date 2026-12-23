import assert from "node:assert/strict";

import {
  libraries,normalize,similarProducts,
  parseSitemap,queue,retry,
  validProduct,exactComparisons
} from "./engine.mjs";

const a={
  id:"1",
  title:"آيفون ١٦ برو",
  price:3000,
  currency:"SAR",
  url:"https://example.com/1",
  sourceKey:"a",
  matchKey:"iphone16pro256"
};

const b={
  ...a,id:"2",price:2800,sourceKey:"b"
};

assert.equal(normalize("آيفون ١٦"),"ايفون 16");

assert.equal(validProduct(a),true);
assert.equal(validProduct({...a,price:-1}),false);

const groups=exactComparisons([a,b]);

assert.equal(groups.length,1);
assert.equal(groups[0].lowestProductPrice,2800);

assert.equal(exactComparisons([
  a,{...b,currency:"USD"}
]).length,0);

assert.equal(exactComparisons([
  a,{...b,matchKey:"different"}
]).length,0);

if(libraries.fuse) {
  assert.equal(similarProducts("ايفون",[
    {...a,normalizedTitle:normalize(a.title)}
  ]).length,1);
}

if(libraries.xml) {
  assert.equal(parseSitemap(
    "<urlset><url><loc>https://example.com/p</loc></url></urlset>"
  ).length,1);

  assert.throws(()=>parseSitemap(
    "<!DOCTYPE x><x/>"
  ));
}

if(queue) {
  assert.equal(await queue.add(async()=>42),42);
}

let attempts=0;

await assert.rejects(retry(async()=>{
  attempts++;
  throw Object.assign(new Error("Forbidden"),{
    status:403
  });
}));

assert.equal(attempts,1);

console.log("OMEGA90 ENGINE TESTS PASSED");

console.table(Object.fromEntries(
  Object.entries(libraries).map(([k,v])=>[
    k,v?"AVAILABLE":"NOT AVAILABLE"
  ])
));
