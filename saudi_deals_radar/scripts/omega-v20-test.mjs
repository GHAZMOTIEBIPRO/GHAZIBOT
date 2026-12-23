import assert from "node:assert/strict";
import {networkPolicy,sourceHealth} from "./v6/omega-network.mjs";
import {classifyProduct} from "./v6/omega-category.mjs";
import {auditCoupons} from "./v6/omega-coupon.mjs";
import {shardOffers} from "./v6/omega-storage.mjs";
import {marketCoverage} from "./v6/omega-market.mjs";

assert.equal(networkPolicy(403).retry,false);
assert.equal(networkPolicy(429).retry,false);
assert.equal(networkPolicy(503,0).retry,true);
assert.equal(networkPolicy(503,2).retry,false);
assert.equal(sourceHealth({requests:100,errors:40}).status,"critical");

assert.equal(classifyProduct("حفاضات أطفال").category,"الأطفال");
assert.equal(classifyProduct("سيروم الوجه").category,"الجمال");
assert.equal(classifyProduct("زيت زيتون").category,"السوبرماركت");
assert.equal(classifyProduct("مثقاب كهربائي").category,"المعدات والأدوات");
assert.equal(classifyProduct("unknown product").method,"manual_review");

const now=Date.now();
const coupon={
 code:"TEST20",store:"fixture",
 verified:true,
 testedAt:new Date(now-1000).toISOString(),
 expiresAt:new Date(now+86400000).toISOString()
};

assert.equal(auditCoupons([coupon,coupon],now).accepted.length,1);
assert.equal(auditCoupons([coupon,coupon],now).rejected.length,1);
assert.equal(auditCoupons([{...coupon,verified:false}],now).review.length,1);

const products=Array.from({length:1000},(_,id)=>({
 id,title:"اختبار",price:id
}));

const result=shardOffers(products,4096);
assert.equal(result.retained,products.length);
assert.ok(result.shards.every(s=>s.bytes<=4096));
assert.deepEqual(
 result.shards.flatMap(s=>JSON.parse(s.body)),products
);
assert.equal(marketCoverage([{store:"A",category:"الأطفال"}]).uniqueStores,1);

console.log("OMEGA V20 TESTS PASS");
