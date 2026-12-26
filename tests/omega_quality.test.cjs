const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const src = fs.readFileSync("public/ghazi-radar-quality.js","utf8");
test("reject future report, avoid overlap, expire on resume and reject empty coverage",async()=>{
  let verified=true, now = Date.now(), calls=0, update, resume;
  const nodes = {};
  const getElementById = id => nodes[id] ??= {dataset:{},addEventListener(_,f){update=f;}};
  const coverage = {stock_primary_non_yahoo_families_reported:["A"],option_chain_source_families:["B"]};
  class Clock extends Date {static now(){return now;}}
  vm.runInNewContext(src,{Date:Clock,AbortController,setInterval(){},setTimeout,clearTimeout,
    document:{getElementById,addEventListener(_,f){resume=f;}},
    async fetch(url,{signal}){
      calls++;
      assert.ok(signal instanceof AbortSignal);
      return {ok:true,json:async()=>({generated_at:new Date(now+(url.includes("bot-state")?3600000:-1000)).toISOString(),
        coverage_diagnostics:coverage,status:"healthy",quality_counts:{critical_errors:0},
        option_provider_readiness:verified && {production_quote_ready:true,production_flow_ready:true}})};
    }});
  await update();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls,3);
  const badge=nodes["ghazi-quality-badge"];
  assert.match(badge.className,/ghazi-current/);
  now+=91*60000;
  resume();
  assert.match(badge.className,/ghazi-degraded/);
  verified=false;
  coverage.options_execution_quote_ready=true;
  coverage.options_trade_flow_ready=true;
  await update();
  assert.match(badge.className,/ghazi-degraded/);
  verified=true;
  coverage.option_chain_source_families=[];
  await update();
  assert.match(badge.className,/ghazi-degraded/);
  assert.equal(nodes["ghazi-option-readiness"].textContent,"غير مؤكد");
});
