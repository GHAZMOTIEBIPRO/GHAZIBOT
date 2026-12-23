import assert from "node:assert/strict";

import {
  normalize,
  validProduct,
  createSearch,
  readSitemap,
  schedule
} from "./engine.mjs";

const products=[
  {
    id:"1",
    title:"آيفون ١٦ برو",
    brand:"Apple",
    store:"Store A",
    category:"إلكترونيات",
    price:2999,
    currency:"SAR",
    url:"https://example.com/1"
  },
  {
    id:"2",
    title:"سامسونج جالكسي",
    price:1999,
    currency:"SAR",
    url:"https://example.com/2"
  }
];

assert.equal(normalize("آيفون ١٦"),"ايفون 16");

assert.equal(validProduct(products[0]),true);

assert.equal(
  validProduct({...products[0],price:-1}),
  false
);

const search=createSearch(products);

assert.equal(search.size,2);
assert.equal(search.search("ايفون")[0].id,"1");

assert.equal(
  search.suggestions("ايفون",[
    {searchText:"ايفون 16 برو"}
  ]).length,1
);

assert.deepEqual(
  readSitemap(
    "<urlset><url><loc>https://example.com/p</loc></url></urlset>"
  ),
  ["https://example.com/p"]
);

assert.throws(()=>readSitemap(
  '<!DOCTYPE x [<!ENTITY a "bad">]><x/>'
));

let attempts=0;

const result=await schedule(async()=>{
  attempts++;

  if(attempts===1) {
    const e=new Error("Temporary failure");
    e.status=503;
    throw e;
  }

  return "OK";
});

assert.equal(result,"OK");
assert.equal(attempts,2);

attempts=0;

await assert.rejects(schedule(async()=>{
  attempts++;
  const e=new Error("Forbidden");
  e.status=403;
  throw e;
}));

assert.equal(attempts,1);

console.log("ALL SIX LIBRARIES PASSED");
