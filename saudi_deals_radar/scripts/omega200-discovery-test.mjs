import assert from "node:assert/strict";

import {
  addCandidates,
  storesFromCdx
} from "./v6/discovery.mjs";

const pool={};

assert.equal(addCandidates(pool,[
  "not-a-url",
  "javascript:alert(1)",
  "https://user:pass@example.com",
  "https://example.com/"
],"test",Date.now()),1);

assert.doesNotThrow(()=>storesFromCdx(
  JSON.stringify({
    url:"https://example.com/%ZZ"
  }),
  "first_path"
));

console.log("OMEGA200 DISCOVERY TEST PASSED");
