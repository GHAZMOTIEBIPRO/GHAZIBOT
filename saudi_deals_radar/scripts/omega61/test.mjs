import assert from "node:assert/strict";

import {
  extractProducts,
  normalizeArabic,
  buildSearch,
  candidateMatches,
  sitemapLinks,
  validDiscount,
  retryTransient,
  queue
} from "./engine.mjs";

assert.equal(
  normalizeArabic("أَحْذِيَة"),
  "احذيه"
);

assert.equal(
  extractProducts(
    '<script type="application/ld+json">'+
    '{"@type":"Product","name":"Phone"}'+
    '</script>'
  ).length,1
);

const rows=[
  {title:"حذاء رياضي",category:"أحذية",store:"A"}
];

assert.ok(buildSearch(rows).search("حذاء").length);
assert.ok(candidateMatches("حذاء رياضي",rows).length);

assert.equal(sitemapLinks(
  "<urlset><url><loc>https://example.com/p</loc></url></urlset>"
).length,1);

assert.equal(validDiscount({
  title:"Phone",
  currentPrice:100,
  previousPrice:200,
  currency:"SAR"
}),true);

assert.equal(validDiscount({
  title:"Phone",
  currentPrice:300,
  previousPrice:200,
  currency:"SAR"
}),false);

let attempts=0;

await assert.rejects(retryTransient(async()=>{
  attempts++;
  throw Object.assign(
    new Error("Forbidden"),{status:403}
  );
}));

assert.equal(attempts,1);
assert.equal(await queue.add(async()=>42),42);

console.log("OMEGA 60.1 ALL TESTS PASSED");
