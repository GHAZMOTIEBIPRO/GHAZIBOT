"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {assess,validate,CHECKS}=require("../public/trading-readiness.js");
const now=Date.parse("2026-10-22T08:00:00Z");
function base(){
  return {
    schema:"ghazi.trading_readiness.v1",generated_at:new Date(now).toISOString(),
    status:"NOT_TRADE_READY",trade_recommendations_authorized:false,
    automated_execution_allowed:false,option_v11_execution_override:false,
    checks:Object.fromEntries(Object.keys(CHECKS).map(k=>[k,false])),
    blockers:["NO_QUALIFIED_OPTION_PREMIUM_OUTCOMES"],
    historical_evidence:{target_t1_intraday_matured:412,
      target_t1_intraday_hits:8,target_t1_historical_hit_rate_pct:1.94,
      qualified_option_closed_samples:0,stock_audit_records:714}
  };
}
assert.equal(validate(base(),now)?.status,"NOT_TRADE_READY");
const v=assess(base(),now);
assert.equal(v.ready,false);
assert.equal(v.verified,true);
assert.equal(v.historical.target_t1_intraday_hits,8);
assert.equal(v.rows.length,7);
assert.match(v.blockers[0],/عينة/);
assert.equal(assess(null,now).verified,false);
assert.equal(assess(base(),now+37*3600000).verified,false);
let invalid=base();invalid.trade_recommendations_authorized=true;
assert.equal(validate(invalid,now),null);
invalid=base();invalid.option_v11_execution_override=true;
assert.equal(validate(invalid,now),null);
invalid=base();invalid.generated_at=new Date(now+10*60000).toISOString();
assert.equal(validate(invalid,now),null);
invalid=base();invalid.status="RESEARCH_GATES_REPORTED_READY";
assert.equal(validate(invalid,now),null);
invalid=base();invalid.checks.website_and_bot="yes";
assert.equal(validate(invalid,now),null);
invalid=base();invalid.blockers=[];
assert.equal(validate(invalid,now),null);
const page=fs.readFileSync(require("node:path").join(__dirname,"../public/trading-readiness.html"),"utf8");
assert.match(page,/id="trust-heading"/);
assert.match(page,/id="trust-stages"/);
assert.match(page,/id="trust-t1"/);
assert.match(page,/trading-readiness\.js/);
assert.ok(!page.includes("100% success"));
console.log("Trading-readiness UI: fail-closed, dated and no execution/probability upgrade.");

const {costLines}=require("../public/trading-readiness.js");
const empty={selected:0,measured:0,verified_close:0};
const example={sessions:1,first:"2026-10-01",last:"2026-10-01",baseline:empty,adjusted:empty,
  all:{selected:9,measured:4,verified_close:2,gross_pct:.1,strict_gross_pct:-1}};
assert.match(costLines(example).join(" "),/-1\.220%/);
assert.match(costLines(example).join(" "),/لم تتأهل/);
assert.deepEqual(costLines({...example,all:{...empty,measured:1}}),costLines(null));

const {ownerView}=require("../public/trading-readiness.js");
const proof={schema:"ghazi.evidence_strength.v1",execution_authority:false,research_only:true,
  owner_evidence:{generated_at:base().generated_at,scope:"OWNER_RESEARCH_ONLY",execution_eligible:false,
    requested:35,all_four:29,strength_score:51,last_closed_session:"2026-10-21",counts:{"5m":34,"15m":29,"1h":30,daily:35}}};
assert.match(ownerView(proof,now)[0],/51/);
assert.deepEqual(ownerView(proof,now+37*3600000),ownerView(null));
proof.owner_evidence.counts.daily=36;
assert.deepEqual(ownerView(proof,now),ownerView(null));

const {minuteView}=require("../public/trading-readiness.js");
const sheet={schema:"ghazi.daily_plan_sheet.v1",research_only:true,execution_authority:false,
  decision_authority:false,generated_at:new Date(now).toISOString(),
  minute_audit:{schema:"ghazi.minute_audit.v1",requested:6,family:"alpaca",delay_minutes:16,
  end:new Date(now-16*60000).toISOString(),execution_eligible:false,counts:{MATCH:4,CONFLICT:1,INCOMPLETE:1}}};
assert.match(minuteView(sheet,now)[0],/4/);
assert.deepEqual(minuteView(sheet,now+37*3600000),minuteView(null));
sheet.minute_audit.counts.MATCH=6;
assert.deepEqual(minuteView(sheet,now),minuteView(null));
