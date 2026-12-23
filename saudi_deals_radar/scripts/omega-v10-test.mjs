import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";
import { toNumber } from "./v5/normalize.mjs";

const source = fs.readFileSync(
  new URL("../public/app.js", import.meta.url),
  "utf8"
);

const start = source.indexOf("// GHAZI_OMEGA_V1");
const end = source.indexOf("function filteredRows()", start);

assert.ok(start >= 0 && end > start);

const ctx = vm.createContext({});
vm.runInContext(source.slice(start, end), ctx);

assert.equal(
  ctx.omegaCategory("فستان بحزام مطرز", "شنط وإكسسوارات"),
  "ملابس"
);

assert.equal(
  ctx.omegaCategory("بنطلون أساسي", "منوع"),
  "ملابس"
);

assert.equal(
  ctx.omegaCategory("حفاضات أطفال", "منوع"),
  "أطفال"
);

assert.equal(
  ctx.omegaCategory("غسالة سامسونج", "منوع"),
  "أجهزة منزلية"
);

assert.equal(
  ctx.omegaCategory("غطاء غسالة", "منزل وأثاث"),
  "منزل وأثاث"
);

assert.equal(toNumber("١٬٢٩٩٫٥٠"),1299.5);
assert.equal(toNumber("۱۲۹۹٫۵۰"),1299.5);
assert.equal(toNumber("39.00"),39);
assert.equal(toNumber("-100"),null);

const rows = Array.from({length:10000},(_,i)=>({
  store:i<9000?"A":i<9900?"B":"C",
  productUrl:"https://example.com/"+i
}));

const diversified = ctx.omegaDiversify(rows);

assert.equal(diversified.length,rows.length);
assert.equal(new Set(diversified).size,rows.length);
assert.equal(
  new Set(diversified.slice(0,6).map(x=>x.store)).size,
  3
);

assert.equal(
  ctx.omegaUnique([...rows,rows[0]]).length,
  rows.length
);

const variants = [
  {...rows[0],variantId:"1"},
  {...rows[0],variantId:"2"}
];

assert.equal(ctx.omegaUnique(variants).length,2);
assert.equal(ctx.omegaDiversify([]).length,0);

console.log("OMEGA V10 TESTS PASS");
