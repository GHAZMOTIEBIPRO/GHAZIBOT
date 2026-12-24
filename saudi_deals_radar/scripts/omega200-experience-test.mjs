import assert from "node:assert/strict";
import fs from "node:fs";

import {
  extractCoupons
} from "./v6/coupons.mjs";

const opts={
  sourceKey:"shop",
  store:"Test shop",
  pageUrl:"https://example.com/",
  now:Date.parse("2026-12-24T00:00:00Z")
};

const decimal=extractCoupons(
  "<p>Use code SAVE15 for 15.5% off</p>",
  opts
);

assert.equal(decimal[0]?.discountValue,15.5);

const excessive=extractCoupons(
  "<p>Use code SAVE100 for 100% off</p>",
  opts
);

assert.equal(excessive.length,0);

const expired=extractCoupons(
  "<p>Use code OLD20 for 20% off expires 2026-12-23</p>",
  opts
);

assert.equal(expired.length,0);

const html=fs.readFileSync(
  new URL("../public/index.html",import.meta.url),
  "utf8"
);

assert.ok(html.includes("omegaExportWatch"));
assert.ok(html.includes("omegaImportWatch"));
assert.ok(html.includes("data-omega-nav"));

console.log("OMEGA200 EXPERIENCE TEST PASSED");
