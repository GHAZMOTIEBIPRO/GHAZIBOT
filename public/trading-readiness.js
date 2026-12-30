"use strict";
/* External, dated, evidence-only trading readiness. Never treats a 100-pt
   dashboard score or historical hit rate as a probability or trading signal. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.GhaziTradingReadiness=api;
})(typeof window!=="undefined"?window:null,function(){
  const FEED="https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/bot-state/runtime/public/data/trading_readiness.json";
  const CHECKS={
    website_and_bot:"فتح الموقع ومصادقة البوت",
    independent_licensed_prices:"أسعار مستقلة مرخصة",
    market_operations:"صحة محركات السوق",
    options_execution_sources:"سعر وتنفيذ عقود الأوبشن",
    walk_forward_passed:"اختبار زمني خارج العينة",
    stock_edge_proven:"أفضلية قابلة للإثبات للأسهم",
    option_premium_outcomes_validated:"أداء عقود مؤهل ومتكرر"
  };
  const BLOCKERS={
    NO_LICENSED_INDEPENDENT_EXECUTION_PRICE:"لا توجد أسعار مستقلة مؤهلة وقابلة للتحقق.",
    NO_EXECUTION_GRADE_OPTION_CHAIN_AND_FLOW:"عروض العقود وتدفقها لم يتأهلا.",
    OUT_OF_SAMPLE_WALK_FORWARD_NOT_PASSED:"الاختبار الزمني لم يجتز شروطه.",
    NO_VERIFIED_STOCK_TRADABLE_EDGE:"لا توجد أفضلية تداول مثبتة للأسهم.",
    NO_QUALIFIED_OPTION_PREMIUM_OUTCOMES:"لا توجد عينة كافية من نتائج العقود المؤهلة.",
    MARKET_OPERATIONS_NOT_HEALTHY:"صحة مصادر السوق دون مستوى الجاهزية.",
    SITE_OR_BOT_ACCESS_NOT_FRESHLY_VERIFIED:"فحص وصول الموقع أو البوت مفقود أو قديم."
  };
  const fin=value=>typeof value==="number"&&Number.isFinite(value);
  function validate(value,now=Date.now()){
    if(!value||value.schema!=="ghazi.trading_readiness.v1"||
       !["NOT_TRADE_READY","RESEARCH_GATES_REPORTED_READY"].includes(value.status)||
       value.trade_recommendations_authorized!==false||
       value.automated_execution_allowed!==false||
       value.option_v11_execution_override!==false||
       !value.checks||typeof value.checks!=="object"||
       !Array.isArray(value.blockers)||value.blockers.length>16||
       !value.historical_evidence||typeof value.historical_evidence!=="object")
      return null;
    const t=Date.parse(value.generated_at);
    if(!Number.isFinite(t)||t>now+300000||now-t>36*3600000||t<now-36*3600000)return null;
    if(Object.keys(CHECKS).some(k=>typeof value.checks[k]!=="boolean"))return null;
    if(value.status==="RESEARCH_GATES_REPORTED_READY"&&
       (value.blockers.length>0||Object.keys(CHECKS).some(k=>value.checks[k]!==true)))return null;
    if(value.status==="NOT_TRADE_READY"&&value.blockers.length===0)return null;
    return value;
  }
  function assess(value,now=Date.now()){
    const report=validate(value,now);
    if(!report)return {
      ready:false,verified:false,title:"لا تتداول اعتمادًا على الرادار",
      reason:"تقرير الاعتمادية مفقود أو متأخر أو غير مطابق، لذلك لا توجد أهلية للتداول.",
      rows:Object.entries(CHECKS).map(([key,name])=>({key,name,pass:false})),
      blockers:["لا يوجد إثبات صالح للاعتماد حاليًا."],historical:null,generated:null
    };
    return {
      ready:false,verified:true,title:"غير مؤهل لاتخاذ قرارات تداول منفردة",
      reason:"للمتابعة والبحث فقط. مصادقة البوت لا تثبت وصول الرسائل أو دقة الأسعار.",
      rows:Object.entries(CHECKS).map(([key,name])=>({
        key,name,pass:report.checks[key]===true
      })),
      blockers:report.blockers.map(x=>BLOCKERS[x]||"مانع أهليّة غير معروف"),
      historical:report.historical_evidence,
      generated:report.generated_at
    };
  }
  function costLines(r){
    const missing=["لا توجد إعادة اختبار صالحة حتى الآن."];
    if(!r||!Number.isInteger(r.sessions)||r.sessions<1||![r.first,r.last].every(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)))return missing;
    const lines=[r.sessions+" جلسة من ⁦"+r.first+"⁩ إلى ⁦"+r.last+"⁩\nعتبة الربع الأعلى من الجلسات السابقة فقط."];
    const pct=x=>"⁦"+x.toFixed(3)+"%⁩";
    for(const [k,name] of [["baseline","الأصلي"],["adjusted","المعدّل"],["all","كل الإشارات قبل التصفية"]]){
      const row=r[k];
      if(!row||![row.selected,row.measured,row.verified_close].every(n=>Number.isSafeInteger(n)&&n>=0)
        ||row.selected<row.measured||row.measured<row.verified_close||row.selected>r.all?.selected)return missing;
      lines.push(name+" · "+(row.selected?row.measured+" مقاسة من "+row.selected+"، تعذّر قياس "+(row.selected-row.measured):"لم تتأهل أي إشارة"));
      for(const [n,g,label] of [[row.measured,row.gross_pct,"المقاسة"],[row.verified_close,row.strict_gross_pct,"بإغلاق متحقق"]]){
        if(!n)continue;
        if(!fin(g))return missing;
        lines.push(label+" ("+n+") · قبل التكلفة "+pct(g)+"\nبعدها بالترتيب "+[.06,.12,.22].map(c=>pct(g-c)).join("  /  "));
      }
    }
    return lines;
  }
  function minuteView(sheet,now=Date.now()){
    const m=sheet?.minute_audit, c=m?.counts;
    const unavailable=["الفحص غير متاح","لا يوجد تقرير صالح وحديث لهذه النافذة."];
    const stamp=Date.parse(sheet?.generated_at), end=Date.parse(m?.end);
    if(sheet?.schema!=="ghazi.daily_plan_sheet.v1"||sheet?.research_only!==true||
       sheet.execution_authority!==false||sheet.decision_authority!==false||
       m?.schema!=="ghazi.minute_audit.v1"||m.family!=="alpaca"||m.requested!==6||
       m.execution_eligible!==false||m.delay_minutes!==16||!fin(stamp)||!fin(end)||
       now<stamp||now-stamp>36*3600000||stamp-end<16*60000||now-end>4*86400000||
       ![c?.MATCH,c?.INCOMPLETE,c?.CONFLICT].every(x=>Number.isInteger(x)&&x>=0)||
       c.MATCH+c.INCOMPLETE+c.CONFLICT!==6)return unavailable;
    const date=new Intl.DateTimeFormat("ar-SA-u-ca-gregory-nu-latn",
      {dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(end));
    return ["تطابق "+c.MATCH+" من 6",
      "اختلاف "+c.CONFLICT+" · غير مكتمل "+c.INCOMPLETE+" · نهاية النافذة بتوقيت الرياض "+date];
  }
  function ownerView(data,now=Date.now()){
    const o=data?.owner_evidence, n=o?.requested, f=o?.counts;
    const unavailable=["لا يوجد فحص خاص حديث","يتوقف العرض عند نقص الدليل أو تقادمه."];
    const age=now-Date.parse(o?.generated_at);
    if(data?.schema!=="ghazi.evidence_strength.v1"||data.execution_authority!==false||
       data.research_only!==true||o?.scope!=="OWNER_RESEARCH_ONLY"||o.execution_eligible!==false||
       !fin(age)||age<0||age>36*3600000||!Number.isInteger(n)||n<1||n>100||
       !Number.isInteger(o.strength_score)||o.strength_score<0||o.strength_score>100||
       !/^\d{4}-\d{2}-\d{2}$/.test(o.last_closed_session)||!Number.isInteger(o.all_four)||o.all_four<0||
       !["5m","15m","1h","daily"].every(k=>Number.isInteger(f?.[k])&&f[k]>=o.all_four&&f[k]<=n))return unavailable;
    return [o.strength_score+" من 100 · للاستخدام الخاص",
      "اكتملت الأطر الأربعة لـ "+o.all_four+" من "+n+" رمزًا. آخر جلسة مغلقة ⁦"+o.last_closed_session+
      "⁩. عدد الرموز لكل إطار · 5 دقائق ("+f["5m"]+")، 15 دقيقة ("+f["15m"]+")، ساعة ("+f["1h"]+")، يومي ("+f.daily+")."];
  }
  function render(view){
    const heading=document.getElementById("trust-heading");
    if(!heading)return;
    heading.textContent=view.title;
    document.getElementById("trust-reason").textContent=view.reason;
    document.getElementById("trust-stamp").textContent=view.generated?
      "توقيت الرياض · "+new Intl.DateTimeFormat("ar-SA-u-ca-gregory-nu-latn",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(view.generated)):"لا يوجد تقرير تحقق حديث";
    const rows=document.getElementById("trust-checks");
    rows.replaceChildren();
    for(const item of view.rows){
      const li=document.createElement("li");
      const status=document.createElement("strong");
      status.textContent=item.pass?"متحقق بحثيًا":"غير متحقق";
      status.className=item.pass?"ok":"bad";
      li.append(document.createTextNode(item.name+" — "),status);
      rows.append(li);
    }
    const blockers=document.getElementById("trust-blockers");
    blockers.replaceChildren();
    for(const reason of view.blockers){
      const li=document.createElement("li");li.textContent=reason;blockers.append(li);
    }
    const h=view.historical||{};
    const cost=document.getElementById("trust-cost");
    cost.replaceChildren();
    for(const line of costLines(h.cost_replay)){
      const p=document.createElement("p");p.textContent=line;cost.append(p);
    }
    const sample=h.target_t1_intraday_matured,hits=h.target_t1_intraday_hits;
    document.getElementById("trust-t1").textContent=Number.isSafeInteger(sample)&&sample>0&&
      Number.isSafeInteger(hits)&&hits>=0&&hits<=sample ?
      hits+" من "+sample+" · "+(100*hits/sample).toFixed(2)+"%" : "بانتظار قياس مكتمل للجلسة";
    const legacy=h.target_t1_legacy_v1;
    const legacyNote=legacy&&legacy.valid_evidence===false&&Number.isInteger(legacy.matured)&&
      Number.isInteger(legacy.hits)?
      " القياس السابق ("+legacy.hits+" من "+legacy.matured+") أُبطل: كان يُغلق هدف الجلسة الواحدة قبل انتهاء الجلسة، فلا يُعرض دليلاً.":"";
    document.getElementById("trust-t1-note").textContent=
      "تحقق هدف T1 وفق قياس تاريخي لشموع السهم نفسه؛ لا يعني ربح صفقة أو احتمال نجاح مستقبلي."+legacyNote;
    const win=document.getElementById("trust-stock");
    const tracked=Number.isInteger(h.stock_audit_records)?h.stock_audit_records:"—";
    const proof=Number.isInteger(h.individually_close_time_verified_records)?
      h.individually_close_time_verified_records:"—";
    win.textContent=Number.isInteger(proof)&&Number.isInteger(tracked)&&proof>=0&&tracked>=proof?
      proof+" من "+tracked+" بإغلاق متحقق · "+(tracked-proof)+" دون تحقق فردي":"لا يوجد سجل صالح";
    const options=document.getElementById("trust-options");
    options.textContent=Number.isInteger(h.qualified_option_closed_samples)&&h.qualified_option_closed_samples>=0?
      String(h.qualified_option_closed_samples)+" حالة مؤهلة مغلقة":"غير متوفر";
    const score=document.getElementById("trust-score");
    score.textContent=fin(h.research_data_strength_score)?
      h.research_data_strength_score.toFixed(0)+" من 100 · اكتمال أدلة، ليس ثقة في التوصيات":"غير متاح";
    const stages=document.getElementById("trust-stages");
    stages.replaceChildren();
    for(const row of Array.isArray(h.stage_cost_model_expectancy)?
          h.stage_cost_model_expectancy:[]){
      if(!["PRESSURE_BUILDING","IGNITION","EXPLOSION"].includes(row.name))continue;
      const li=document.createElement("li");
      li.textContent=({PRESSURE_BUILDING:"تراكم الضغط",IGNITION:"بداية الحركة",EXPLOSION:"تسارع الحركة"})[row.name]+" · "+(fin(row.modelled_net_expectancy_pct)?
        row.modelled_net_expectancy_pct.toFixed(2)+"% صافي متوقع بنموذج تكاليف":
        "لا يوجد تقدير صالح")+" · ليست أرباحًا منفذة";
      stages.append(li);
    }
  }
  if(typeof document!=="undefined"){
    document.addEventListener("DOMContentLoaded",async()=>{
      let data=null;
      try{
        const response=await fetch(FEED,{cache:"no-store"});
        if(response.ok)data=await response.json();
      }catch(_error){ /* Fail closed and show the unavailable report. */ }
      render(assess(data));
      let sheet=null;
      try{
        const response=await fetch(FEED.replace("trading_readiness.json","daily_plan.json"),{cache:"no-store"});
        if(response.ok)sheet=await response.json();
      }catch(_error){ /* keep unavailable */ }
      const [result,note]=minuteView(sheet);
      document.getElementById("minute-result").textContent=result;
      document.getElementById("minute-detail").textContent=note;
      let proof=null;
      try{
        const response=await fetch(FEED.replace("trading_readiness.json","site_strength.json"),{cache:"no-store"});
        if(response.ok)proof=await response.json();
      }catch(_error){ /* private coverage may be unavailable */ }
      const [title,detail]=ownerView(proof);
      document.getElementById("own-score").textContent=title;
      document.getElementById("own-frames").textContent=detail;
    });
  }
  return {validate,assess,minuteView,ownerView,costLines,CHECKS,BLOCKERS,FEED};
});
