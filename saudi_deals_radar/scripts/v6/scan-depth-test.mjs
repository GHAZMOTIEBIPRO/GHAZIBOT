import assert from "node:assert/strict";
import { productiveDepth } from "./scan-depth.mjs";
const now=Date.UTC(2027,0,2);
const base={status:"producing",lastKind:"ok",lastProducingAt:now-3600000,dealsLast:33,
  productivity:{runs:393,requests:2437,okRequests:2437,ms:2281537,failures:0}};
function check({st={},verification={},scope={requests:1,ok:1},ms=112000,published=true,probe=true}={}){
  return productiveDepth({...base,...st},{status:"VERIFIED_LOCAL",confidence:1,at:new Date(now-86400000).toISOString(),...verification},scope,now,ms,800,probe,published);
}
assert.equal(check(),2);
assert.equal(check({st:{dealsLast:0,offersLast:5}}),1);
assert.equal(check({probe:false,published:false}),2);
for(const o of [{published:false},{verification:{status:"SHIPPING_UNCERTAIN"}},
 {verification:{confidence:0.86}},{verification:{at:""}},{verification:{at:"2026-11-30"}},
 {scope:{requests:2,ok:1}},{ms:9000},{st:{cooldownUntil:now+1}},{st:{consecutiveFailures:1}},
 {st:{status:"blocked"}},{st:{lastKind:"refused"}},{st:{lastProducingAt:now+10}}]){
  assert.equal(check(o),0,JSON.stringify(o));
}
