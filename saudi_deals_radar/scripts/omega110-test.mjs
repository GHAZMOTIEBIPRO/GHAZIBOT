import assert from "node:assert/strict";

import {
  inferCategory,
  couponExpiry,
  isExpiredCoupon,
  uniqueCoupons
} from "./omega110/intelligence.mjs";

import {
  mergeCoupons
} from "./v6/coupons.mjs";

import {
  catalogRow,CATALOG_FIELDS
} from "./v6/catalog.mjs";

assert.equal(
  inferCategory("حفاضات أطفال"),
  "أطفال"
);

assert.equal(
  inferCategory("مثقاب كهربائي"),
  "أدوات ومعدات"
);

assert.equal(
  inferCategory("زيت زيتون"),
  "سوبرماركت"
);

assert.equal(
  inferCategory("عطر فاخر"),
  "عطور"
);

assert.equal(
  inferCategory("منتج غير معروف"),
  null
);

assert.equal(
  inferCategory("عطر مع حفاضات"),
  null
);

assert.equal(couponExpiry("31/02/2026"),null);
assert.equal(couponExpiry("12/10"),null);
assert.equal(couponExpiry("01/02/2026"),null);

const now=Date.parse(
  "2026-12-24T00:00:00Z"
);

assert.equal(isExpiredCoupon({
  expiryText:"2026-12-23"
},now),true);

assert.equal(isExpiredCoupon({
  expiryText:"2026-12-25"
},now),false);

const coupon={
  id:"store:SAVE20",
  code:"SAVE20",
  sourceKey:"store",
  status:"official_announcement",
  sourceUrl:"https://example.com",
  lastVerified:new Date(now).toISOString()
};

assert.equal(uniqueCoupons([
  coupon,{...coupon,code:"save20"}
]).length,1);

assert.equal(mergeCoupons([],[
  {...coupon,expiryText:"2026-12-23"}
],{
  scannedKeys:new Set(),
  now
}).coupons.length,0);

assert.equal(mergeCoupons([],[
  {...coupon,expiryText:"2026-12-25"}
],{
  scannedKeys:new Set(),
  now
}).coupons.length,1);

const row=catalogRow({
  id:"1",
  sourceKey:"store",
  title:"حفاضات أطفال",
  category:"منوع",
  price:50,
  currency:"SAR",
  url:"https://example.com/p"
},{},now);

assert.equal(
  row[CATALOG_FIELDS.indexOf("category")],
  "أطفال"
);

console.log("OMEGA110 ALL NEW TESTS PASSED");
