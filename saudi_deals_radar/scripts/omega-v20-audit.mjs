import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import {classifyProduct} from "./v6/omega-category.mjs";
import {auditCoupons} from "./v6/omega-coupon.mjs";
import {shardOffers} from "./v6/omega-storage.mjs";
import {marketCoverage} from "./v6/omega-market.mjs";

const roots=[
 "public/deals/data",
 "saudi_deals_radar/public/data"
];

const root=roots.find(p=>fs.existsSync(path.join(p,"deals.json")));
if(!root)throw Error("No radar data directory");

function read(name){
  const p=path.join(root,name);
  return fs.existsSync(p)?
    JSON.parse(fs.readFileSync(p,"utf8")):null;
}

function rows(x,keys){
  if(Array.isArray(x))return x;
  for(const k of keys)
    if(Array.isArray(x?.[k]))return x[k];
  return [];
}

const raw=read("deals.json");
const offers=read("offers.json");
const coupons=read("coupons.json");
const ops=read("ops-status.json");

const deals=rows(raw,["deals","items","rows","products"]);
const extra=rows(offers,["offers","items","rows","products"]);
const codes=rows(coupons,["coupons","codes","items","rows"]);

const classified=deals.map(row=>({
 ...row,
 classification:classifyProduct(row.title??row.name,row.category)
}));

const candidates=classified.filter(
 r=>r.classification.method==="candidate"
);

const pending=classified.filter(
 r=>r.classification.method==="manual_review"
);

const couponAudit=auditCoupons(codes);
const storage=shardOffers([...deals,...extra]);

const files=fs.readdirSync(root)
 .filter(n=>n.endsWith(".json"))
 .map(name=>({
   name,
   bytes:fs.statSync(path.join(root,name)).size
 }))
 .sort((a,b)=>b.bytes-a.bytes);

const report={
 generatedAt:new Date().toISOString(),
 source:root,
 mode:"audit_only",
 coverage:marketCoverage(deals),
 classification:{
   total:deals.length,
   candidates:candidates.length,
   manualReview:pending.length,
   samples:candidates.slice(0,30).map(r=>({
     title:r.title,
     category:r.classification.category
   }))
 },
 coupons:{
   total:codes.length,
   accepted:couponAudit.accepted.length,
   review:couponAudit.review.length,
   rejected:couponAudit.rejected.length
 },
 storage:{
   input:deals.length+extra.length,
   retained:storage.retained,
   oversized:storage.oversized.length,
   shards:storage.shards.map(({body,...s})=>s),
   largestFiles:files.slice(0,20)
 },
 operations:ops
};

const output=path.join(os.homedir(),"omega-v20-report.json");
fs.writeFileSync(output,JSON.stringify(report,null,2));
console.log(JSON.stringify({
 coverage:report.coverage,
 classification:report.classification,
 coupons:report.coupons,
 storage:report.storage
},null,2));
console.log("REPORT:",output);
