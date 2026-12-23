import fs from "node:fs";
import assert from "node:assert/strict";

const source = fs.readFileSync(
  new URL("../public/app.js",import.meta.url),
  "utf8"
);

assert.ok(
  !source.includes("escomegaCategory")
);

assert.ok(
  !source.includes("getomegaCategory")
);

assert.ok(
  source.includes(
    "esc(omegaCategory(x.title, x.category))"
  )
);

assert.ok(
  source.includes(
    "cN.get(omegaCategory(x.title, x.category))"
  )
);

assert.ok(
  source.includes(
    "cN.set(omegaCategory(x.title, x.category), c + 1)"
  )
);

console.log("OMEGA REPAIR TEST PASS");
