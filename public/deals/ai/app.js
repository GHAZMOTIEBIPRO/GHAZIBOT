"use strict";

const $=id=>document.getElementById(id);
const fmt=n=>Number(n||0).toLocaleString("ar-SA");
const endpoint="https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/deals-ai-data/intelligence.json";

function element(tag,value,className){
  const e=document.createElement(tag);
  if(value!==undefined)e.textContent=String(value);
  if(className)e.className=className;
  return e;
}

function metric(label,value){
  const card=element("div",undefined,"metric");
  card.append(
    element("strong",fmt(value)),
    element("span",label)
  );
  $("metrics").append(card);
}

function line(parent,title,description){
  const item=element("div",undefined,"item");
  item.append(
    element("strong",title),
    element("div",description,"muted")
  );
  parent.append(item);
  return item;
}

function money(value,currency){
  try{
    return new Intl.NumberFormat("ar-SA",{
      style:"currency",currency
    }).format(value);
  }catch{
    return fmt(value)+" "+currency;
  }
}

function render(d){
  $("metrics").replaceChildren();

  metric("المنتجات المرصودة",d.catalogRows);
  if(Number.isFinite(d.reclassifiedRows)){
    metric("تصنيف ذكي جديد",d.reclassifiedRows);
  }

  if(Number.isFinite(d.savingGroups)){
    metric("مقارنات تحقق توفيراً",d.savingGroups);
  }

  metric("منتجات تحتاج تحديثاً",d.staleRows);
  metric("غير مصنف بدقة",d.unknownCategory);

  metric("المنتجات الحديثة",d.freshValidRows);
  metric("المتاجر",d.stores);
  metric("مجموعات المقارنة",d.exactComparisonGroups);
  metric("مطابقات تحتاج مراجعة",d.candidateMatches);
  metric("إشارات سعرية للمراجعة",d.priceAnomalies);

  const categories=Object.entries(d.categories||{})
    .sort((a,b)=>b[1]-a[1]);

  $("categories").replaceChildren();

  for(const [name,count] of categories.slice(0,30)){
    const item=line(
      $("categories"),name,fmt(count)+" منتج"
    );

    const bar=element("div",undefined,"bar");
    const fill=element("div");

    fill.style.width=Math.min(
      100,100*count/Math.max(1,categories[0][1])
    )+"%";

    bar.append(fill);
    item.append(bar);
  }

  function comparisons(){
    const q=$("search").value.trim().toLowerCase();
    $("comparisons").replaceChildren();

    const rows=(d.comparisonSample||[])
      .filter(x=>String(x.matchKey).toLowerCase().includes(q))
      .slice(0,40);

    for(const x of rows){
      line(
        $("comparisons"),
        x.matchKey,
        "الأقل: "+money(x.lowest,x.currency)+
        " | الأعلى: "+money(x.highest,x.currency)+
        " | المتاجر: "+fmt(x.stores)
      );
    }

    if(!rows.length){
      line($("comparisons"),"لا توجد نتائج","");
    }
  }

  $("search").oninput=comparisons;
  comparisons();

  $("anomalies").replaceChildren();

  for(const x of (d.anomalyReview||[]).slice(0,30)){
    line(
      $("anomalies"),
      x.store+" — "+x.id,
      "السعر المرصود: "+fmt(x.price)+
      " | النطاق السابق: "+fmt(x.low30)+
      " – "+fmt(x.high30)
    );
  }

  if(!(d.anomalyReview||[]).length){
    line($("anomalies"),"لا توجد إشارات معروضة","");
  }

  $("engines").replaceChildren();

  line($("engines"),"مطابقة المنتجات",d.matchingEngine);
  line($("engines"),"تحليل البيانات",d.analyticsEngine);
  line($("engines"),"التنبؤ بالأسعار",
    "غير مفعّل — يحتاج تدريباً واختباراً");
  line($("engines"),"المطابقات التقريبية",
    "للمراجعة فقط، وليست مطابقة مؤكدة");

  const timestamp=Date.parse(d.generatedAt||"");

  if(Number.isFinite(timestamp)){
    const age=Date.now()-timestamp;

    $("status").textContent=
      "آخر تحليل: "+
      new Date(timestamp).toLocaleString("ar-SA",{
        timeZone:"Asia/Riyadh"
      })+
      (age>8*3600000?" — البيانات تحتاج تحديثاً":"");
  }else{
    $("status").textContent="تاريخ التحليل غير متاح";
  }
}

async function load(){
  try{
    const response=await fetch(endpoint,{
      cache:"no-store",
      signal:AbortSignal.timeout(15000)
    });

    if(!response.ok)throw Error("DATA_UNAVAILABLE");

    const d=await response.json();

    if(d.engine!=="OMEGA400"||
       !Number.isFinite(d.catalogRows)){
      throw Error("INVALID_REPORT");
    }

    render(d);
  }catch{
    $("status").textContent=
      "نتائج التحليل غير متاحة حالياً. "+
      "قد يكون أول تحديث قيد التنفيذ.";
  }
}

load();
