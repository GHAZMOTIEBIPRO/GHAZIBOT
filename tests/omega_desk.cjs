"use strict";
const assert = require("node:assert/strict");
const {monitorSnapshot} = require("../public/radar.js");
const now = Date.parse("2026-12-27T00:00:00Z");
const report = {generated_at:new Date(now).toISOString(),source_status:{active_stock_sources:0,active_option_sources:0},shared_price_blocker:"SPY_BARS_TERMS_BLOCKED"};
const health = {generated_at:report.generated_at, checks:{critical_pipeline_error_count:2}};
const info = monitorSnapshot(report,health,now);
assert.deepEqual([info.stocks,info.options,info.errors],[0,0,2]);
assert.match(info.issue,/SPY/);
assert.equal(monitorSnapshot(report,health,now+900001).label,"تقرير سابق");
assert.equal(monitorSnapshot(report,health,now-1000).label,"توقيت غير موثوق");
assert.equal(monitorSnapshot(null,null,now).stocks,null);
assert.equal(monitorSnapshot(report,{...health,generated_at:"other"},now).errors,null);
assert.equal(monitorSnapshot({...report,source_status:{active_stock_sources:-1}},health,now).stocks,null);
console.log("omega desk ok");
const line = require("../public/radar.js").funnelLine({bars_fetched:{count:0,daily_failures:{HTTP_429:1,untrusted:17},account_stop:"HTTP_429",not_attempted:34}});
assert.match(line,/بلوغ حد الطلبات/);
assert.match(line,/لم يُفحص 34/);
assert.doesNotMatch(line,/untrusted/);
const {eventRows,eventWeek,matchScan,contractEvidence} = require("../public/radar.js");
const events=eventRows({events:[{symbol:"ABC",kind:"FDA_APPROVAL",date:"2026-12-26"},
 {symbol:"XYZ",kind:"DILUTION_RISK",date:"2026-12-25"},{symbol:"XYZ",kind:"IR_GUIDANCE",date:"2026-12-28"}]});
const scan=matchScan("XYZ 10 4\nABC 19.99 2\nQ 20 4\nB 4 1.99\nJ 4 3\nJ 4 4",events,now);
assert.deepEqual(scan.rows.map(x=>x.symbol),["ABC","XYZ"]);
assert.ok(scan.rows[1].risk&&!scan.rows[1].event);
assert.equal(eventWeek(events,now).reduce((a,b)=>a+b.count,0),2);
assert.equal(contractEvidence("CALL",[2,400,100,1,1.1]).ratio,4);
assert.equal(contractEvidence("PUT",[2,400,100,1,1.1]).aligned,false);
assert.equal(contractEvidence("PUT",[-2,400,0,0,1.1]).spread,null);
assert.equal(contractEvidence("PUT",[-2,400,0,0,1.1]).ratio,null);
assert.equal(contractEvidence("PUT",[-2,400,0,3,1.1]),null);

const {selectCoverage} = require("../public/radar.js");
const latest = {...report, generated_at:new Date(now + 2000).toISOString()};
const latestHealth = {...health, generated_at:latest.generated_at};
const oldPair = [report,health], newPair = [latest,latestHealth];
for (const pairs of [[oldPair,newPair],[newPair,oldPair]]) {
  assert.equal(selectCoverage(pairs,null,now+3000).report,latest);
}
assert.equal(selectCoverage([newPair,oldPair],null,now).report,report);
assert.equal(selectCoverage([[null,null],oldPair],latest,now+3000),null);
assert.equal(selectCoverage([[null,null],oldPair],null,now).health,health);
assert.equal(selectCoverage([[latest,health]],report,now+3000).health,null);
assert.equal(selectCoverage([[latest,health],newPair],report,now+3000).health,latestHealth);
assert.equal(selectCoverage([[{...latest,source_status:{}},latestHealth]],null,now+3000),null);
console.log("coverage selection ok");
const {ownerFeedLine} = require("../public/radar.js");
const privateCheck = {checked_at: report.generated_at, benchmarks_with_both_frames:2,
  option_probes:2, recent_indicative:0, historical_only:2};
const statusFor = c => ownerFeedLine({owner_feed_checks:c},now);
assert.match(statusFor(privateCheck),/تاريخية 2/);
assert.equal(statusFor({...privateCheck,recent_indicative:1}),"");
assert.equal(statusFor({...privateCheck,checked_at:new Date(now+1).toISOString()}),"");
assert.match(statusFor({...privateCheck,historical_only:0,option_probes:0}),/لم تُفحص/);
assert.equal(statusFor(null),"");

const {ticketCost}=require("../public/radar.js");
const ticket=ticketCost(["٢٫٣٥","٢٫٥٠","250",".65",".02"]);
assert.deepEqual([ticket.entry,ticket.loss,ticket.remaining,ticket.flat,ticket.half,ticket.double],
                 [25265,2030,-265,256,382,508]);
assert.equal(ticket.lossPct.toFixed(2),"8.03");
assert.equal(ticketCost([0,2,300,0,0]).loss,null);
assert.equal(ticketCost([1,1,100,0,0]).remaining,0);
for (const v of [[3,2,300,0,0],[1,2,300,"",0],[1,2,300,0,-1],[1,2,0,0,0],[1,2.001,300,0,0]]) assert.equal(ticketCost(v),null);
