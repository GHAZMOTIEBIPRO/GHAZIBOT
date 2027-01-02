const $ = s => document.querySelector(s);
const TZ = "Asia/Riyadh";
// The engine publishes to the deals-radar-data branch (raw GitHub serves it with CORS *, ~5 min cache).
const LIVE_DATA = "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/deals-radar-data/";
const DATA_BASES = [...new Set([globalThis.RADAR_DATA_BASE, LIVE_DATA, "./data/"].filter(Boolean))];
let all = [], offersAll = [], section = "all", mode = "all", store = "الكل", category = "الكل", seasonalOnly = false;

// price per kg / litre / piece (per 100 ml for perfume) computed by the engine for consumables only
const UNIT_PER = new Set(["كغ", "لتر", "100 مل", "حبة"]);
const unitBadge = x => { const u = x && x.unitPrice; const v = Number(u && u.value); return u && UNIT_PER.has(u.per) && Number.isFinite(v) && v > 0 ? `<span class="badge">${money(v, x.currency)} لكل ${esc(u.per)}</span>` : ""; };
const money = (n, c = "SAR") => { const cur = /^[A-Z]{3}$/.test(String(c || "")) ? c : "SAR"; try { return new Intl.NumberFormat("ar-SA", { style: "currency", currency: cur, maximumFractionDigits: 2 }).format(Number(n)); } catch { return `${Number(n)} ${cur}`; } };
const num = v => (Number.isFinite(Number(v)) ? Number(v) : "—"); // numbers from data files are never trusted as markup
const when = iso => { const t = new Date(iso); return Number.isFinite(t.getTime()) ? t.toLocaleString("ar-SA", { timeZone: TZ, dateStyle: "medium", timeStyle: "short" }) : "—"; };
const ago = iso => { const t = new Date(iso).getTime(); if (!Number.isFinite(t)) return "—"; const m = Math.max(0, Math.round((Date.now() - t) / 60000)); if (m < 60) return `منذ ${m} د`; if (m < 1440) return `منذ ${Math.round(m / 60)} س`; return `منذ ${Math.round(m / 1440)} يوم`; };
const esc = (s = "") => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const channel = x => x.marketChannel || "saudi";
// only http(s) links/images ever reach href/src (blocks javascript:, data: etc. from store data)
const safeUrl = u => { try { const p = new URL(String(u || "")); return /^https?:$/.test(p.protocol) && !p.username && !p.password ? p.toString() : null; } catch { return null; } };
const CONDITION_AR = { refurbished: "مجدَّد", used: "مستعمل", open_box: "مفتوح العلبة", damaged: "تالف التغليف" };
const isOutlet = x => /outlet|clearance|أوتلت|اوتلت|تصفية/i.test(`${x.store} ${x.sourceKey} ${x.title}`);
const qualified = x => Number(x.discountPercent) >= 50 && (x.evidenceGrade === "A" || x.evidenceGrade === "B") && !!safeUrl(x.productUrl);
// separate sections below 50% (offers.json): never shown inside the main 50%+ section
const offerOk = x => Number(x.discountPercent) >= 10 && Number(x.discountPercent) < 50 && (x.evidenceGrade === "A" || x.evidenceGrade === "B") && !!safeUrl(x.productUrl);
const sectionRows = () => (section === "all" || section === "saved" ? [...all,...offersAll] : section === "main" ? all : offersAll.filter(x => (x.tier || (x.discountPercent >= 30 ? "30-49" : "10-29")) === section));

function modeRows() {
  const src = sectionRows();
  if (section === "saved") return src.filter(x=>saved.has(watchKey(x)));
  if (mode === "all") return src;
  if (mode === "saudi") return src.filter(x => channel(x) === "saudi");
  if (mode === "global") return src.filter(x => channel(x) === "global");
  const rows = [...src].sort((a, b) => (b.score || 0) - (a.score || 0)); const sN = new Map(), cN = new Map(), out = [];
  for (const x of rows) { const s = sN.get(x.store) || 0, c = cN.get(omegaCategory(x.title, x.category)) || 0; if (s >= 4 || c >= 10) continue; out.push(x); sN.set(x.store, s + 1); cN.set(omegaCategory(x.title, x.category), c + 1); }
  return out;
}

function inBand(x) { if (section !== "main") return true; const b = $("#band").value; if (b === "all") return true; const lo = Number(b); const d = x.discountPercent || 0; return lo === 90 ? d >= 90 : d >= lo && d < lo + 10; }
function inView(x) {
  const v = $("#view").value;
  if (v === "coupon") return codesFor(x).length>0;
  if (v === "strong") return (x.discountPercent || 0) >= 70;
  if (v === "lowest") return !!x.lowestSinceMonitoring;
  if (v === "new") return Date.now() - new Date(x.verifiedAt).getTime() < 86400000 && (x.priceChecks || 1) <= 2;
  if (v === "outlet") return isOutlet(x);
  if (v === "gradeA") return x.evidenceGrade === "A";
  return true;
}

// Search normalization is for retrieval only, never used to identify identical products.
const searchNorm = value => String(value ?? "").normalize("NFKC").toLowerCase()
  .replace(/[\u064b-\u065f\u0670\u0640]/g,"").replace(/[أإآٱ]/g,"ا").replace(/ى/g,"ي").replace(/ة/g,"ه")
  .replace(/[٠-٩]/g,c=>String(c.charCodeAt(0)-0x660)).replace(/[۰-۹]/g,c=>String(c.charCodeAt(0)-0x6f0))
  .replace(/[٫]/g,".")
  .replace(/[^\p{L}\p{N}]+/gu," ").trim();
const searchCache = new WeakMap();
function searchText(x) {
  if (!searchCache.has(x)) searchCache.set(x,searchNorm([x.title,x.store,x.brand,x.sku,x.gtin,x.barcode,omegaCategory(x.title,x.category)].filter(Boolean).join(" ")));
  return searchCache.get(x);
}
const searchWords = q => searchNorm(q).split(/\s+/).filter(Boolean);
const matchesSearch = (x, words) => !words.length || words.every(w=>searchText(x).includes(w));
// Device-local watchlist. Never send personal preferences to the server.
const WATCH_KEY = "radar:watchlist:v1";
const watchKey = x => JSON.stringify([String(x.sourceKey||x.store||""),String(x.id||""),String(x.currency||"SAR")]);
const saved = new Map();
try {
  const rows = JSON.parse(localStorage.getItem(WATCH_KEY)||"[]");
  if(Array.isArray(rows)) for(const x of rows.slice(0,500)) if(x && typeof x.key==="string" && x.key.length<1000 && typeof x.title==="string" && Number.isFinite(x.price)&&x.price>0 && safeUrl(x.url)) saved.set(x.key,x);
} catch {}
function persistSaved(){try{localStorage.setItem(WATCH_KEY,JSON.stringify([...saved.values()]));return true;}catch{return false;}}
function updateWatchPanel(){
  const panel=$("#watchPanel");panel.hidden=section!=="saved";
  $("#savedCount").textContent=saved.size+" منتج محفوظ";
  if(section!=="saved")return;
  const latest=new Map([...all,...offersAll].map(x=>[watchKey(x),x]));
  $("#watchRows").innerHTML=[...saved.values()].map(x=>{
    const live=latest.get(x.key),p=live?Number(live.currentPrice):NaN;
    const change=Number.isFinite(p)&&p<x.price?"انخفض السعر "+money(x.price-p,x.currency):Number.isFinite(p)&&p>x.price?"ارتفع السعر "+money(p-x.price,x.currency):Number.isFinite(p)?"لم يتغير السعر المرصود":"لا يظهر في العروض الحالية — السعر الحالي غير معروف";
    return `<div class="cmp-row"><span><a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a> · ${esc(x.store)}<br>سعر الحفظ: ${money(x.price,x.currency)} • ${esc(change)}${live?" • آخر رصد: "+esc(when(live.verifiedAt)):""}</span><button type="button" class="chip" data-remove-watch="${esc(x.key)}">إزالة</button></div>`;
  }).join("")||'<p class="note">احفظ العروض التي تهمك من زر متابعة السعر.</p>';
}
$("#watchPanel").addEventListener("click",e=>{const b=e.target.closest("[data-remove-watch]");if(!b)return;saved.delete(b.dataset.removeWatch);if(!persistSaved())$("#watchNotice").textContent="تعذر حفظ التغيير على الجهاز";chips();render();});
function watchButton(x){const key=watchKey(x),active=saved.has(key);return `<button class="chip watch-button" type="button" data-watch="${esc(key)}" aria-pressed="${active}">${active?"محفوظ ✓":"متابعة السعر"}</button>`;}
$("#grid").addEventListener("click",e=>{
  const b=e.target.closest("[data-watch]");if(!b)return;
  const key=b.dataset.watch,x=visibleRows.find(row=>watchKey(row)===key);if(!x)return;
  if(saved.has(key))saved.delete(key);
  else {if(saved.size>=500){$("#watchNotice").textContent="وصلت إلى حد 500 منتج محفوظ";return;}saved.set(key,{key,title:String(x.title||"").slice(0,500),store:String(x.store||"").slice(0,200),url:safeUrl(x.productUrl),price:Number(x.currentPrice),currency:x.currency||"SAR"});}
  $("#watchNotice").textContent=persistSaved()?"تم تحديث قائمة المتابعة":"تعذر التخزين الدائم؛ التغيير متاح لهذه الجلسة فقط";
  if(section==="saved"){chips();render();}else{b.textContent=saved.has(key)?"محفوظ ✓":"متابعة السعر";b.setAttribute("aria-pressed",String(saved.has(key)));updateWatchPanel();}
});
const PAGE_SIZE = 60;
let visibleRows = [], renderedCount = 0;

// GHAZI_OMEGA_V1
function omegaUnique(rows) {
  const seen = new Set();
  return rows.filter(x => {
    if (!x.productUrl) return true;
    const key = JSON.stringify([
      x.store, x.productUrl,
      x.currentPrice, x.currency,
      x.size, x.condition,
      x.variantId, x.sku, x.seller,
      x.productId, x.sourceKey
    ]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function omegaDiversify(rows) {
  const queues = new Map();

  for (const x of rows) {
    const key = String(x.store || "").trim();
    if (!queues.has(key)) queues.set(key, []);
    queues.get(key).push(x);
  }

  let active = [...queues.values()].map(
    rows => ({rows, index: 0})
  );

  const result = [];

  while (active.length) {
    const next = [];

    for (const q of active) {
      if (q.index < q.rows.length) {
        result.push(q.rows[q.index++]);
      }

      if (q.index < q.rows.length) next.push(q);
    }

    active = next;
  }

  return result;
}


// GHAZI_OMEGA_V10
function omegaCategory(title, current) {
  const t = String(title || "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064b-\u065f\u0640]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ة/g, "ه");

  const rules = [
    ["ملابس", /^(?:فستان|فساتين|بنطلون|بنطال|قميص|عبايه|تنوره|تي شيرت|dress|trousers|shirt|skirt)(?:\s|$)/i],
    ["أحذية", /^(?:حذاء|احذيه|صندل|sneakers|shoes|sandals)(?:\s|$)/i],
    ["عطور", /^(?:عطر|عطور|perfume|eau de parfum)(?:\s|$)/i],
    ["أطفال", /^(?:حفاضات|عربه اطفال|سرير اطفال|baby stroller|diapers)(?:\s|$)/i],
    ["أجهزة منزلية", /^(?:غساله|ثلاجه|مكنسه كهربائيه|قلايه هوائيه|washing machine|refrigerator|air fryer)(?:\s|$)/i],
    ["سوبرماركت", /^(?:ارز|تمر|حليب|زيت زيتون|طحين|rice|olive oil)(?:\s|$)/i],
    ["أدوات ومعدات", /^(?:مثقاب|مفك براغي|ماكينه لحام|power drill|screwdriver)(?:\s|$)/i]
  ];

  if(!current || current==="منوع"){
    if(/^(?:مشبك شعر|طوق شعر|وشاح|شال|كاب بيسبول|قبعه)(?:\s|$)/.test(t))return "شنط وإكسسوارات";
    if(/^(?:شورتات|شورت|بناطيل|هودي|بليزر|سويتر|كنزه|كارديغان|كارديجان|سويت شيرت|ليقنز|فيست|توب)(?:\s|$)/.test(t))return "ملابس";
  }
  // Avoid overriding clear accessory titles.
  if (/حامل|غطاء|جراب|قطع غيار|لعبه|للاطفال|case for|cover for|spare part/i.test(t)) {
    return current || "منوع";
  }

  for (const [category, pattern] of rules) {
    if (pattern.test(t)) return category;
  }
  return current || "منوع";
}


// OMEGA811: exact-first Arabic search.
let omegaIndex=null, omegaRows=null;

// Multi-way query aliases (Typesense synonym semantics). No changes to product identity.
const wordAliases=new Map();
for(const group of [
 "بنطال بنطلون بناطيل trousers pants", "شورت شورتات shorts", "فستان فساتين dress dresses",
 "قميص قمصان shirt shirts","سويتر كنزة sweater","هودي hoodie hoodies","وشاح شال scarf",
 "حذاء احذية جزمة جزم shoes shoe", "عطر عطور perfume perfumes parfum",
 "ثلاجة ثلاجات refrigerator fridge","غسالة غسالات washer","مكيف مكيفات تكييف",
 "لابتوب لابتوبات laptop laptops","جوال جوالات موبايل smartphone smartphones",
 "ايفون iphone","سامسونج samsung","شاومي xiaomi","هواوي huawei","هونر honor",
 "سماعات سماعة headphones","تلفزيون تلفاز tv","شاشة شاشات monitor",
 "حفاضات حفائظ diapers","عربة stroller","ماسكارا mascara","شامبو shampoo",
 "مكنسة مكنسه vacuum","مثقاب دريل drill","مفك screwdriver","زيت oil","حليب milk"
]){
 const terms=[...new Set(group.split(" ").map(searchNorm))];
 for(const term of terms)wordAliases.set(term,terms);
}
function retailId(value){
 const v=String(value??"").trim();
 if(!/^(?:\d{8}|\d{12,14})$/.test(v)||/^0+$/.test(v))return "";
 const sum=[...v].reverse().reduce((n,c,i)=>n+Number(c)*(i%2?3:1),0);
 return sum%10?"":v.padStart(14,"0");
}
function sameId(x,id){
 return [x.gtin,x.barcode,/^gtin:(\d+)(?:\||$)/.exec(x.matchKey)?.[1]].some(v=>retailId(v)===id);
}
function productMatches(rows,words){
 const id=words.length===1&&retailId(words[0]);
 if(id)return rows.filter(x=>sameId(x,id));
 const groups=words.map(w=>wordAliases.get(w)||wordAliases.get(w.replace(/^ال/,"")));
 if(!groups.some(Boolean))return rows.filter(x=>matchesSearch(x,words));
 const found=[];
 for(const x of rows){
   if(matchesSearch(x,words)){found.push(x);continue;}
   const value=searchText(x), padded=" "+value+" ";
   if(words.every((w,i)=>value.includes(w)||groups[i]?.some(t=>padded.includes(" "+t+" ")||padded.includes(" ال"+t+" ")))){
     found.push(x);
   }
 }
 return found;
}

function omegaSearch(rows,words) {
  if (!words.length) return rows;

  const exact=productMatches(rows,words);

  if (exact.length || words.some(w=>/\d/.test(w))) return exact;

  if (typeof globalThis.MiniSearch!=="function")
    return exact;

  try {
    if (!omegaRows ||
        omegaRows.length!==rows.length ||
        !rows.every((x,i)=>x===omegaRows[i])) {

      const index=new globalThis.MiniSearch({
        fields:["text"]
      });

      index.addAll(rows.map((x,id)=>({
        id,text:searchText(x)
      })));

      omegaIndex=index;
      omegaRows=rows.slice();
    }

    const ids=new Set(
      omegaIndex.search(words.join(" "),{
        fuzzy:0.2,
        prefix:true,
        combineWith:"AND"
      }).map(x=>x.id)
    );

    return rows.filter((_,i)=>ids.has(i));

  } catch(error) {
    omegaIndex=null;
    omegaRows=null;
    return exact;
  }
}

function budgetLimit() {
  const raw = $("#cap").value.trim().replace(/[٠-٩]/g, n => String(n.charCodeAt(0)-1632)).replace("٫",".");
  if (!raw) return Infinity;
  return /^\d+(?:\.\d{1,2})?$/.test(raw) && Number(raw)>0 ? Number(raw) : NaN;
}
function filteredRows() {
  const cap = budgetLimit();
  $("#budgetNote").textContent = Number.isNaN(cap) ? "اكتب مبلغًا أكبر من صفر دون فواصل الآلاف" :
    Number.isFinite(cap) ? "سعر المنتج بالريال فقط قبل الشحن • حتى " + cap + " ر.س" : "الميزانية لسعر المنتج بالريال قبل الشحن";
  const words = searchWords($("#search").value);
  const rows = modeRows().filter(x => (cap === Infinity || (x.currency === "SAR" && Number(x.currentPrice)>0 && Number(x.currentPrice)<=cap)) && (store === "الكل" || x.store === store) && (category === "الكل" || omegaCategory(x.title, x.category) === category) && inBand(x) && inView(x) && (!seasonalOnly || x.seasonal));
  const sort = $("#sort").value;
  if (sort === "score") rows.sort((a, b) => (b.score || 0) - (a.score || 0));
  if (sort === "discount") rows.sort((a, b) => (b.discountPercent || 0) - (a.discountPercent || 0));
  if (sort === "priceAsc") rows.sort((a, b) => (a.sar?.current ?? a.currentPrice) - (b.sar?.current ?? b.currentPrice));
  if (sort === "fresh") rows.sort((a, b) => new Date(b.verifiedAt) - new Date(a.verifiedAt));
  const unique = omegaUnique($("#search").dataset?.strict === "yes" ? productMatches(rows,words) : omegaSearch(rows,words));
  if (sort === "score" && store === "الكل") {
    return omegaDiversify(unique);
  }
  return unique;
}

function imageMarkup(x) {
  const fallback = esc((x.store || "منتج").slice(0, 18));
  if (safeUrl(x.imageUrl)) return `<img loading="lazy" decoding="async" src="${esc(safeUrl(x.imageUrl))}" alt="${esc(x.title)}" referrerpolicy="no-referrer" data-fallback="${fallback}">`;
  return `<span>${fallback}</span>`;
}
// broken product images fall back to the store name (no inline handlers)
document.addEventListener("error", e => { const t = e.target; if (t?.tagName === "IMG" && t.dataset.fallback !== undefined) { const s = document.createElement("span"); s.textContent = t.dataset.fallback; t.replaceWith(s); } }, true);

function evidence(x) {
  const g = x.evidenceGrade === "A" ? `<span class="badge good">✓ مؤكد تاريخيًا</span>` : `<span class="badge">سعر سابق معلن من المتجر</span>`;
  const mon = Number(x.monitoredDays) >= 1 ? `مراقبة ${Math.floor(Number(x.monitoredDays))} يوم • ${num(x.priceChecks)} فحص` : `أول رصد — ${num(x.priceChecks || 1)} فحص`;
  const alt = (x.alternatives || []).length ? `<li>أسعار بديلة: ${x.alternatives.filter(a => safeUrl(a.productUrl)).map(a => `<a href="${esc(safeUrl(a.productUrl))}" target="_blank" rel="noopener noreferrer">${esc(a.store)} ${a.sarPrice ? money(a.sarPrice) : ""}</a>`).join(" • ")}</li>` : "";
  const fx = x.currency !== "SAR" && x.sar ? `<li>بالريال: ${money(x.sar.current)} (${esc(x.sar.fxSource || "")})</li>` : "";
  // lowest observed in-stock price per window, always with the days actually covered
  const win = ["d7", "d30", "d90"].map(k => x.priceStats?.[k]).filter(w => w && w.min != null).map(w => `${num(w.days)} يوم: ${money(w.min, x.currency)} (مغطى ${num(w.coveredDays)} يوم)`).join(" • ");
  return `${g}<details class="proof"><summary>دليل الخصم</summary><ul><li>${esc(x.referenceLabelAr || x.evidenceLabelAr || "")}</li><li>${mon}</li>${win ? `<li>أدنى سعر مرصود — ${win}</li>` : ""}${Array.isArray(x.sizes) && x.sizes.length > 1 ? `<li>المقاسات المتاحة بالسعر نفسه (${num(x.variantCount)}): ${x.sizes.slice(0, 12).map(esc).join("، ")}</li>` : x.size ? `<li>الحجم/المقاس: ${esc(x.size)}</li>` : ""}${x.condition && x.condition !== "new" ? `<li>الحالة: ${esc(x.condition)}</li>` : ""}<li>${esc(x.landedCost?.noteAr || "الشحن غير محسوب")}</li>${fx}${alt}<li>المتجر: ${x.storeIdentity === "IDENTITY_REGISTRY_BACKED" ? "نطاق سعودي (.sa) مسجل لدى المركز السعودي لمعلومات الشبكة، ويشترط التسجيل كيانًا سعوديًا" : x.storeIdentity === "IDENTITY_DOCUMENTED" ? "هويته التجارية منشورة على موقعه (رقم ضريبي/سجل + رابط المركز السعودي للأعمال)" : "ثبت أنه يبيع في السعودية — الهوية التجارية غير موثقة رسميًا"}</li><li>آخر تحقق: ${when(x.verifiedAt)}</li></ul></details>`;
}

function render() {
  visibleRows = filteredRows(); renderedCount = 0; $("#grid").replaceChildren(); $("#empty").hidden = visibleRows.length > 0;
  appendResults(); updateWatchPanel();
}
function appendResults() {
  const rows = visibleRows.slice(renderedCount,renderedCount+PAGE_SIZE);
  $("#grid").insertAdjacentHTML("beforeend", rows.map((x,i) => `<article class="card"><div class="img">${imageMarkup(x)}</div><div class="body"><div class="topline"><span class="store">${esc(x.store)}</span>${x.seasonal ? `<span class="season-tag">${esc(x.seasonalLabel || "عرض موسمي")}</span>` : ""}</div><div class="title">${esc(x.title)}</div><div class="category">${esc(omegaCategory(x.title, x.category))}${x.brand ? ` • ${esc(x.brand)}` : ""}</div><div class="price"><span class="now">${money(x.currentPrice, x.currency)}</span><span class="old">${money(x.previousPrice, x.currency)}</span><span class="discount">−${Number(x.discountPercent)}%</span></div><details class="facts"><summary>${x.evidenceGrade==="A"?"موثّق تاريخيًا":"سعر المتجر"}</summary><div class="meta"><span class="badge">توفير ${money(x.savings, x.currency)}</span>${unitBadge(x)}${x.lowestSinceMonitoring ? `<span class="badge good">أقل سعر مرصود</span>` : ""}${x.condition && x.condition !== "new" ? `<span class="badge">${esc(CONDITION_AR[x.condition] || x.condition)}</span>` : ""}<span class="badge">✓ متوفر</span><span class="badge">${ago(x.verifiedAt)}</span>${evidence(x)}</div>${insight(x,renderedCount+i)}</details><div data-code-slot="${renderedCount+i}">${codeHtml(x)}</div>${watchButton(x)}<a class="buy" href="${esc(safeUrl(x.productUrl))}" target="_blank" rel="noopener noreferrer">فتح العرض</a></div></article>`).join(""));
  renderedCount += rows.length;
  $("#resultsCount").textContent = "عرض "+renderedCount.toLocaleString("ar-SA")+" من "+visibleRows.length.toLocaleString("ar-SA")+" نتيجة";
  $("#moreDeals").hidden = renderedCount >= visibleRows.length;
}
$("#moreDeals").addEventListener("click",appendResults);

function chips() {
  const base = modeRows(); const cats = ["الكل", ...[...new Set(base.map(x => omegaCategory(x.title, x.category)))].sort((a, b) => a.localeCompare(b, "ar"))];
  $("#categoryChips").innerHTML = cats.map(s => `<button class="chip ${s === category ? "active" : ""}" data-category="${esc(s)}">${esc(s)}</button>`).join("");
  const stores = ["الكل", ...[...new Set(base.filter(x => category === "الكل" || omegaCategory(x.title, x.category) === category).map(x => x.store))].sort((a, b) => a.localeCompare(b, "ar"))];
  $("#storeChips").innerHTML = stores.map(s => `<button class="chip ${s === store ? "active" : ""}" data-store="${esc(s)}">${esc(s)}</button>`).join("");
}

// Only published counters from a single snapshot; missing fields are not zero.
function opsCount(v) { return Number.isSafeInteger(v) && v >= 0 ? v : null; }
function opsSummary(o, row) {
  const m = o.metrics, counts = [m.LIVE_VERIFIED_DEALS, m.OFFERS_30_49, m.OFFERS_10_29].map(opsCount);
  const sum = counts.every(v => v !== null) ? opsCount(counts.reduce((a,b)=>a+b,0)) : null;
  const coupons = opsCount(m.COUPONS_TOTAL);
  const targets = [
    ["النطاقات التجارية المسجلة", opsCount(m.MARKET_CENSUS?.merchantDomains), 10000],
    ["صفوف المنتجات في الكتالوج", opsCount(m.CATALOG_ITEMS), 1000000],
    ["إجمالي العروض المنشورة", sum, 100000],
    ["الأكواد المعلنة والمبلغ عن اختبارها", coupons, 10000]
  ];
  const progress = targets.map(([label,value,target]) => row(label, value === null ? "غير متاح" : value.toLocaleString("ar-SA") + " / " + target.toLocaleString("ar-SA") + " (" + (100*value/target).toFixed(2) + "%)")).join("");
  const history = (Array.isArray(o.runs) ? o.runs : []).filter(r=>r && Number.isFinite(Date.parse(r.at)) && opsCount(r.deals)!==null).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)).slice(0,6);
  return `<section aria-label="ملخص الرقابة"><h2>لوحة الرقابة — Ω40</h2><p class="note">وقت لقطة البيانات: ${esc(when(o.generatedAt))} بتوقيت الرياض. الأعداد ليست ضمانًا لتوافر العروض الآن.</p><dl class="opsgrid" id="opsOverview">${row("إجمالي العروض (10% فأكثر)",sum)}${row("50% فأكثر",counts[0])}${row("30–49%",counts[1])}${row("10–29%",counts[2])}${row("صفوف الكتالوج",opsCount(m.CATALOG_ITEMS))}${row("الكوبونات الإجمالية",coupons)}</dl><h3>التقدم نحو المستهدفات التجارية</h3><dl class="opsgrid" id="opsTargets">${progress}</dl><p class="note">هذه مستهدفات تجارية وليست نسبة اكتمال المشروع. صفوف الكتالوج قد تشمل متغيرات المنتج؛ النطاقات المسجلة ليست جميعها مصادر عاملة. الأكواد الخارجية ليست اختبار دفع مستقلًا.</p>${history.length ? '<h3>آخر الدورات المسجلة (خصومات 50% فأكثر)</h3><dl class="opsgrid">'+history.map(r=>row(esc(when(r.at)),opsCount(r.deals))).join("")+'</dl>' : ""}</section>`;
}
function renderProjectSources(report){
  if(!Array.isArray(report?.sources))return "";
  const hosts={gitlab:["GitLab","gitlab.com"],gitcode:["GitCode · AtomGit","atomgit.com"],gitee:["Gitee","gitee.com"],codeberg:["Codeberg","codeberg.org"]};
  const items=report.sources.slice(0,4).map(s=>{
    if(!s||!Object.hasOwn(hosts,s.id))return "";
    const [name,host]=hosts[s.id];
    const state=s.connected?"متصل":s.status===429?"محدود مؤقتًا":s.status===401||s.status===403?"الوصول مرفوض":"تعذر التحديث";
    const data=s.connected?s.projects:s.cached;
    const projects=Array.isArray(data)?data.slice(0,5):[];
    const note=!s.connected&&projects.length?" · قراءة محفوظة من "+esc(when(s.lastSuccess)):"";
    const links=projects.map(p=>{
      if(!/^[A-Za-z0-9_][A-Za-z0-9._-]*(\/[A-Za-z0-9_][A-Za-z0-9._-]*)+$/.test(p?.path||""))return "";
      return '<li><a dir="ltr" target="_blank" rel="noopener noreferrer nofollow" href="https://'+host+'/'+esc(p.path)+'">'+esc(p.path)+'</a></li>';
    }).join("");
    return '<details><summary><bdi>'+name+'</bdi> · '+state+note+' · '+(s.kind==="search"?"بحث عام":"مستودع محدد")+' ('+projects.length+')</summary><p><bdi>'+esc(s.query)+'</bdi> · فحص '+esc(when(s.checkedAt||report.checkedAt))+'</p><ul>'+links+'</ul></details>';
  }).join("");
  return '<section class="projectFeeds"><h3>منصات التطوير</h3><p>آخر فحص بتوقيت الرياض '+esc(when(report.checkedAt))+'</p><p>بيانات مشاريع عامة للقراءة فقط. منفصلة عن عروض المتاجر. لا يُشغّل الرادار أي كود منها.</p>'+items+'</section>';
}

function renderOps(o) {
  if (!o?.metrics) { $("#opsBody").textContent = "لا تتوفر بيانات تشغيل بعد."; return; }
  const m = o.metrics, row = (k, v) => `<div><dt>${k}</dt><dd>${esc(v ?? "—")}</dd></div>`; // every value escaped
  const reasons = (o.rejectionReasons || []).slice(0, 8).map(r => `<li>${esc(r.labelAr)}: ${num(r.count)}</li>`).join("");
  // never "running" unless the last successful scan is fresh and the engine reported itself operational
  const lastOkH = (Date.now() - Date.parse(m.LAST_SUCCESSFUL_SCAN)) / 3600000;
  const healthy = /^OPERATIONAL/.test(m.SYSTEM_STATUS || ""); // OPERATIONAL_IDLE = nothing was due this tick
  const engineState = Number.isFinite(lastOkH) && lastOkH >= 0 && lastOkH <= 3 && healthy ? "يعمل — آخر فحص ناجح حديث" : Number.isFinite(lastOkH) ? `غير متحقق — آخر فحص ناجح منذ ${Math.round(lastOkH)} ساعة` : "متوقف أو لم يعمل بعد";
  $("#opsBody").innerHTML = `${opsSummary(o, row)}${renderProjectSources(o.publicProjects)}<p class="engine-state ${lastOkH <= 3 && healthy ? "ok" : "warn"}">حالة المحرك: ${esc(engineState)}</p><dl class="opsgrid">${row("آخر فحص ناجح", when(m.LAST_SUCCESSFUL_SCAN))}${row("الفحص القادم", when(m.NEXT_SCHEDULED_SCAN))}${row("المصادر المسجلة", m.SOURCES_DISCOVERED)}${row("مصادر متصلة (7 أيام)", m.SOURCES_CONNECTED)}${row("مصادر تعمل", m.SOURCES_WORKING)}${row("مصادر تنتج عروضًا", m.SOURCES_PRODUCING_DEALS)}${row("مصادر محجوبة", m.SOURCES_BLOCKED)}${row("منتجات فُحصت في آخر دورة", m.PRODUCTS_EXTRACTED)}${row("منتجات مرفوضة", m.PRODUCTS_REJECTED)}${row("عروض مؤهلة منشورة", m.LIVE_VERIFIED_DEALS)}${row("وحدات في ذاكرة الأسعار", m.PRICE_HISTORY_UNITS)}${row("نسبة أخطاء الطلبات", m.ERROR_RATE != null ? m.ERROR_RATE + "%" : "—")}${row("متاجر متحققة محليًا", m.STORES_VERIFIED_LOCAL)}${row("متاجر عالمية بواجهة سعودية", m.STORES_VERIFIED_INTERNATIONAL)}${row("متاجر مكتشفة آليًا", m.AUTO_DISCOVERED_POOL)}${row("متاجر آلية متحققة", m.AUTO_VERIFIED_STORES)}${row("أكواد معلنة من المتاجر", m.COUPONS_ANNOUNCED)}${row("أكواد أفاد مصدر خارجي بنجاح اختبارها", m.COUPONS_EXTERNAL_TEST_REPORTED)}${row("نطاقات تجارية فريدة",m.MARKET_CENSUS?.merchantDomains)}${row("منتجات في قاعدة المقارنة", m.CATALOG_ITEMS)}${row("متاجر في قاعدة المقارنة", m.CATALOG_STORES)}${row("مجموعات مطابقة عبر المتاجر", m.CATALOG_EXACT_MULTI_STORE_GROUPS)}${row("عروض غير مصنفة", m.DEALS_UNCLASSIFIED)}${row("صفحات أدلة المتاجر في آخر دورة", m.DISCOVERY_THIS_RUN?.directoryPages)}${row("متاجر جديدة من الأدلة", m.DISCOVERY_THIS_RUN?.directoryNew)}${row("صفحات أدلة بانتظار الفحص", m.DISCOVERY_THIS_RUN?.directoryQueue)}${row("عينة المدقق (مؤكد/مُزال)", m.AUDIT ? `${m.AUDIT.confirmed}/${m.AUDIT.removed + m.AUDIT.expired}` : "—")}${row("مواسم نشطة", (Array.isArray(m.ACTIVE_SEASONS) ? m.ACTIVE_SEASONS.map(String) : []).join("، ") || "لا يوجد")}${row("عمر البيانات", Number.isFinite(lastOkH) ? (lastOkH < 1 ? `${Math.max(0, Math.round(lastOkH * 60))} دقيقة` : `${Math.round(lastOkH)} ساعة`) : "—")}${row("دورات ناجحة مسجلة (آخر 60)", m.SUCCESSFUL_RUNS_RECORDED)}${row("مدة آخر دورة", Number.isFinite(m.RUN_DURATION_MS) ? `${Math.round(m.RUN_DURATION_MS / 60000)} دقيقة` : "—")}${row("طلبات HTTP في آخر دورة", m.HTTP_REQUESTS)}${row("منتجات متاحة في آخر دورة", m.PRODUCTS_IN_STOCK)}${row("عروض الدرجة A / B", m.DEALS_GRADE_A != null ? `${num(m.DEALS_GRADE_A)} / ${num(m.DEALS_GRADE_B)}` : "—")}${row("نقاط التاريخ السعري", m.PRICE_HISTORY_POINTS)}</dl>${dist("توزيع العروض حسب الفئة", m.DEALS_BY_CATEGORY)}${dist("توزيع العروض حسب المتجر", m.DEALS_BY_STORE)}${reasons ? `<p>أسباب الرفض في آخر دورة:</p><ul class="reasons">${reasons}</ul>` : ""}<p class="note">كل الأرقام مأخوذة من نتيجة التشغيل الفعلية، دون أرقام تجميلية. الدورات الفاشلة وسجلاتها: <a href="https://github.com/GHAZMOTIEBIPRO/GHAZIBOT/actions/workflows/saudi-deals-radar.yml" rel="noopener" target="_blank">سجل التشغيل على GitHub</a>.</p>`;
}
function dist(title, obj) {
  if (!obj || typeof obj !== "object") return "";
  const items = Object.entries(obj).filter(([, v]) => Number.isFinite(Number(v))).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, v]) => `<li>${esc(k)}: ${num(v)}</li>`).join("");
  return items ? `<p>${title}:</p><ul class="reasons">${items}</ul>` : "";
}

$("#opsJump")?.addEventListener("click", () => { $("#ops").open = true; });
$("#categoryChips").onclick = e => { const b = e.target.closest("[data-category]"); if (!b) return; category = b.dataset.category; store = "الكل"; chips(); render(); };
$("#storeChips").onclick = e => { const b = e.target.closest("[data-store]"); if (!b) return; store = b.dataset.store; render(); chips(); };
let searchTimer;
$("#search").addEventListener("input",()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{if (!PANEL_SECTIONS.has(section)) render();},120);});
for (const id of ["band","view","sort"]) $("#"+id).addEventListener("change",render);
document.querySelector(".mode-tabs").onclick = e => { const b = e.target.closest("[data-mode]"); if (!b) return; mode = b.dataset.mode; store = "الكل"; category = "الكل"; seasonalOnly = false; document.querySelectorAll(".mode").forEach(x => x.classList.toggle("active", x.dataset.mode === mode)); chips(); render(); };
// ---- discount codes (coupons.json) and price comparison (catalog.json): separate panels, loaded on demand ----
let catalog = null;
const couponEligible = (x, now = Date.now()) => {
  const t = Date.parse(x?.lastVerified);
  if (!(x && /^[A-Za-z0-9_-]{3,20}$/.test(x.code || "") && (x.status === "official_announcement" || (x.status==="third_party_tested" && x.provider==="Saudi Tawfeer" && /^https:\/\/sauditawfeer\.com\/(?:en\/)?(?:stores|c)\//.test(x.sourceUrl||""))) && safeUrl(x.sourceUrl) && Number.isFinite(t) && t <= now + 300000 && now - t <= 48 * 3600000)) return false;
  // Reject explicit, unambiguous expired full dates; ambiguous formats remain labelled as announced.
  const m = String(x.expiryText || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) { const end = Date.parse(m[0] + "T23:59:59+03:00"); if (Number.isFinite(end) && end < now) return false; }
  return true;
};
const PANEL_SECTIONS = new Set(["coupons", "compare"]);
function showPanels() {
  const panel = PANEL_SECTIONS.has(section);
  for (const sel of [".controls", "#categoryChips", "#storeChips", "#grid", "#browseFooter", ".mode-tabs"]) { const el = $(sel); if (el) el.hidden = panel; }
  document.querySelectorAll(".deal-filter-heading").forEach(el => { el.hidden = panel; });
  if (panel) $("#empty").hidden = true;
  $("#nationalDay").hidden = panel || !all.some(x => x.seasonal);
  $("#couponsPanel").hidden = section !== "coupons";
  $("#comparePanel").hidden = section !== "compare";
  $("#watchPanel").hidden = section !== "saved";
}
function couponLine(c) {
  const v = c.status==="third_party_tested"&&c.evidenceText?esc(c.evidenceText):c.discountType === "percent" ? `خصم ${num(c.discountValue)}%` : c.discountType === "amount" ? `خصم ${money(c.discountValue, c.currency || "SAR")}` : c.discountType === "free_shipping" ? "شحن مجاني" : "قيمة الخصم غير مذكورة بجانب الكود";
  const cond = [c.minOrder ? `للطلبات فوق ${money(c.minOrder)}` : "", c.newCustomersOnly ? "للعملاء الجدد/أول طلب" : "", c.paymentRestriction ? `بشرط الدفع عبر ${esc(c.paymentRestriction)}` : "", c.expiryText ? `ينتهي: ${esc(c.expiryText)}` : ""].filter(Boolean).join(" • ");
  const src = safeUrl(c.sourceUrl);
  return `<article class="coupon"><div class="row"><b>${esc(c.store)}</b><span class="badge">${esc(c.statusAr || "معلن من المتجر")}</span></div><div class="row"><span class="code">${esc(c.code)}</span><button class="copy" data-code="${esc(c.code)}">نسخ الكود</button><span>${v}</span></div>${cond ? `<div class="note">${cond}</div>` : ""}<details class="proof"><summary>${c.status==="third_party_tested"?"شروط ومصدر الاختبار الخارجي":"النص كما ظهر في المتجر"}</summary><p>${esc(c.evidenceText || "")}</p>${Array.isArray(c.terms)?c.terms.map(x=>`<p>${esc(x)}</p>`).join(""):""}${c.maxDiscount?`<p>الحد الأقصى للخصم: ${money(c.maxDiscount)}</p>`:""}${src ? `<a href="${esc(src)}" target="_blank" rel="noopener noreferrer">${c.status==="third_party_tested"?"المصدر: سعودي توفير (CC BY 4.0)":"صفحة المتجر"}</a>` : ""} • ${c.status==="third_party_tested"?"تاريخ اختبار المصدر "+esc(c.providerTestDate):"آخر تحقق "+when(c.lastVerified)}</details></article>`;
}
// Bind provider IDs to reviewed merchant feeds. Never match a store by a fuzzy name.
const providerMerchants = new Map([
  ["tawfeer:mybaby","tawfeer_c185ae0d1fe3a5a6c5d5"],
  ["tawfeer:gosport","tawfeer_005a7b98ece18280149a"],
  ["tawfeer:reefperfumes","reefperfumes_sa"],
  ["tawfeer:osma","tawfeer_c214af3a3cb6bf3c1760"],
  ["tawfeer:cardial","census_cardial_sa"],
  ["tawfeer:aya","tawfeer_cf368306b291f7a32a6c"]
]);
const codesByStore = new Map();
function indexCodes(list) {
  codesByStore.clear();
  for(const c of list){
    if(!couponEligible(c)) continue;
    const id=c.status==="official_announcement"?c.sourceKey:providerMerchants.get(c.sourceKey);
    if(!id) continue;
    if(!codesByStore.has(id)) codesByStore.set(id,new Map());
    const m=codesByStore.get(id);
    if(!m.has(c.code)||c.status==="official_announcement")m.set(c.code,c);
  }
}
function codesFor(x) {
  const m=codesByStore.get(x.sourceKey);
  return m ? [...m.values()].filter(c=>c.store===x.store && couponEligible(c)) : [];
}
function codeHtml(x) {
  const codes=codesFor(x);
  if(!codes.length) return "";
  return '<details class="linked-code"><summary>أكواد المتجر ('+codes.length+')</summary><p>جرّب الكود عند الدفع. قد لا يشمل هذا المنتج أو يتوافق مع التخفيض.</p>'+codes.map(couponLine).join("")+'</details>';
}
function syncCodes(list){
  indexCodes(list);
  if(PANEL_SECTIONS.has(section))return;
  if($("#view").value==="coupon"){render();return;}
  document.querySelectorAll("#grid [data-code-slot]").forEach(slot=>{
    const row=visibleRows[Number(slot.dataset.codeSlot)];
    if(row)slot.innerHTML=codeHtml(row);
  });
}

let couponRows=[];
function filterCoupons(){
 const query=searchWords($("#couponSearch")?.value||"");
 const results=couponRows.filter(x=>query.every(w=>searchNorm([x.store,x.code,x.evidenceText].join(" ")).includes(w)));
 $("#couponResults").innerHTML=results.length?results.map(couponLine).join(""):'<p class="empty">لا توجد أكواد مطابقة حاليًا.</p>';
 $("#couponSearchCount").textContent=results.length+" كود مطابق";
}
$("#couponsPanel").addEventListener("input",e=>{if(e.target.id==="couponSearch")filterCoupons();});
async function openCoupons() {
  // Recheck freshness whenever the panel is opened.
  try {
    const { json: c } = await loadData("coupons.json");
    const list = (Array.isArray(c.coupons) ? c.coupons : []).filter(x => couponEligible(x));
    couponRows=list;
    syncCodes(list);
    $("#couponsPanel").innerHTML = `<p class="note">${esc(c.policy?.noteAr || "أكواد يعلنها المتجر نفسه على صفحته — لم تُجرَّب.")}</p><input id="couponSearch" type="search" placeholder="ابحث باسم المتجر أو الكود" aria-label="بحث الأكواد"><p id="couponSearchCount" class="note" role="status"></p><div id="couponResults"></div>`;
    filterCoupons();
  } catch { $("#couponsPanel").innerHTML = `<p class="empty">قسم الأكواد غير متاح بعد.</p>`; }
}
for (const area of [$("#couponsPanel"),$("#grid")]) area.addEventListener("click", async e => {
  const b = e.target.closest("[data-code]"); if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.code); b.textContent = "تم النسخ ✓"; } catch { b.textContent = b.dataset.code; }
});
const normTitle = searchNorm;
let compareManifest = null, compareBase = null, compareEpoch = 0;
const CMP_ALL = "__all__";
function validCompareManifest(m) {
  const required = ["id","sourceKey","store","title","category","price","currency","url","seenAt","matchKey"];
  const stamp = Date.parse(m?.generatedAt);
  if(m?.version!==1 || m.engine!=="v6" || !Number.isFinite(stamp) || stamp>Date.now()+300000 || Date.now()-stamp>7*86400000 ||
     !Array.isArray(m.fields) || !required.every(f=>m.fields.includes(f)) || new Set(m.fields).size!==m.fields.length ||
     !Number.isInteger(m.totalRows) || m.totalRows<0 || !Array.isArray(m.shards) || m.shards.length>2500) return false;
  const seen=new Set(); let rows=0;
  for(const s of m.shards){
    if(typeof s?.category!=="string" || !s.category || s.category===CMP_ALL ||
       !/^[a-f0-9]{64}$/.test(s.sha256||"") || s.file!=="catalog-shard-"+s.sha256+".json" ||
       seen.has(s.file) || !Number.isInteger(s.rows)||s.rows<1||s.rows>2000||
       !Number.isInteger(s.bytes)||s.bytes<2||s.bytes>2*1024*1024) return false;
    seen.add(s.file);rows+=s.rows;
  }
  return rows===m.totalRows;
}
async function fetchCompareShard(base,s,m) {
  const ctl=new AbortController(), timer=setTimeout(()=>ctl.abort(),8000);
  try {
    const response=await fetch(base+s.file,{cache:"force-cache",signal:ctl.signal});
    if(!response.ok)throw Error("shard unavailable");
    const body=await response.arrayBuffer();
    if(body.byteLength!==s.bytes || !globalThis.crypto?.subtle)throw Error("shard size/integrity unavailable");
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",body)),n=>n.toString(16).padStart(2,"0")).join("");
    if(hash!==s.sha256)throw Error("shard digest mismatch");
    const rows=JSON.parse(new TextDecoder().decode(body));
    const ci=m.fields.indexOf("category");
    if(!Array.isArray(rows)||rows.length!==s.rows||!rows.every(e=>Array.isArray(e)&&e.length===2&&Number.isInteger(e[0])&&e[0]>=0&&e[0]<m.totalRows&&Array.isArray(e[1])&&e[1].length===m.fields.length&&e[1][ci]===s.category))throw Error("shard row mismatch");
    return rows;
  } finally {clearTimeout(timer);}
}
function compareRows(k,filter="") {
  const F=Object.fromEntries((k.fields||[]).map((f,i)=>[f,i])), nowMin=Date.now()/60000;
  return (Array.isArray(k.items)?k.items:[]).filter(r=>Array.isArray(r)&&(!filter||r[F.category]===filter)&&safeUrl(r[F.url])&&Number.isFinite(Number(r[F.price]))&&Number(r[F.price])>0&&/^[A-Z]{3}$/.test(r[F.currency]||"")&&Number.isFinite(Number(r[F.seenAt]))&&Number(r[F.seenAt])<=nowMin+5&&nowMin-Number(r[F.seenAt])<=1440).map(r=>({id:r[F.id],sourceKey:r[F.sourceKey],store:r[F.store],title:r[F.title],category:r[F.category],price:Number(r[F.price]),currency:r[F.currency],url:r[F.url],low30:r[F.low30],high30:r[F.high30],matchKey:r[F.matchKey],brand:r[F.brand],seenAt:r[F.seenAt]}));
}
async function loadCompareSelection(selection) {
  const epoch=++compareEpoch;
  catalog=null;
  $("#compareResults").innerHTML='<p class="note">جارٍ تحميل قاعدة المقارنة…</p>';
  const filter=selection===CMP_ALL?"":selection;
  let data=null, modeLabel="";
  try {
    if(compareManifest && filter){
      try{
        const manifest=compareManifest, base=compareBase;
        const shards=manifest.shards.filter(s=>s.category===filter), entries=[];
        if(!shards.length)throw Error("unknown category");
        // Limit parallel network requests and never use partial data for price comparisons.
        for(let i=0;i<shards.length;i+=4){
          const batch=await Promise.all(shards.slice(i,i+4).map(s=>fetchCompareShard(base,s,manifest)));
          for(const rows of batch)for(const row of rows)entries.push(row);
          if(epoch!==compareEpoch)return;
        }
        if(new Set(entries.map(e=>e[0])).size!==entries.length)throw Error("duplicate shard rows");
        data={fields:manifest.fields,items:entries.map(e=>e[1])};
        modeLabel="الفئة المحددة — ";
      } catch {modeLabel="نسخة الكتالوج الاحتياطية — ";}
    }
    if(!data){const {json:k}=await loadData("catalog.json");data=k; if(compareManifest&&!modeLabel)modeLabel="الكتالوج الكامل — ";}
    if(epoch!==compareEpoch)return;
    catalog=compareRows(data,filter);
    $("#compareNote").textContent=modeLabel+catalog.length+" منتجًا من "+new Set(catalog.map(x=>merchantKey(x.sourceKey || x.store))).size+" متجرًا خلال آخر 24 ساعة — آخر أسعار مرصودة (قد تتغير) — المقارنة داخل العملة نفسها، دون الشحن والرسوم.";
    $("#compareResults").innerHTML="";
    renderCompare();
  }catch{
    if(epoch!==compareEpoch)return;
    catalog=null;
    $("#compareResults").innerHTML='<p class="empty">قاعدة المقارنة غير متاحة بعد.</p>';
  }
}
async function openCompare() {
  const epoch=++compareEpoch;
  catalog=null;compareManifest=null;compareBase=null;
  const select=$("#compareCategory");
  select.hidden=true;select.replaceChildren();
  $("#compareResults").innerHTML='<p class="note">جارٍ تحميل فئات المقارنة…</p>';
  for(const base of DATA_BASES){
    try{const m=await fetchJsonWithTimeout(base+"catalog-manifest.json");if(validCompareManifest(m)){if(epoch!==compareEpoch)return;compareManifest=m;compareBase=base;break;}}catch{}
  }
  if(epoch!==compareEpoch)return;
  if(!compareManifest)return loadCompareSelection(CMP_ALL);
  select.add(new Option("اختر فئة للبحث السريع",""));
  for(const cat of [...new Set(compareManifest.shards.map(s=>s.category))].sort((a,b)=>a.localeCompare(b,"ar")))select.add(new Option(cat,cat));
  select.add(new Option("جميع الفئات — تحميل الكتالوج الكامل",CMP_ALL));
  select.hidden=false;
  $("#compareNote").textContent="اختر فئة لتحميل بياناتها فقط، أو جميع الفئات للبحث الشامل.";
  $("#compareResults").innerHTML="";
}
$("#compareCategory").addEventListener("change",()=>{
  const selection=$("#compareCategory").value;
  if(selection)loadCompareSelection(selection);
  else {++compareEpoch;catalog=null;$("#compareResults").innerHTML="";$("#compareNote").textContent="اختر فئة لتحميل بياناتها فقط، أو جميع الفئات للبحث الشامل.";}
});

// GHAZI_OMEGA_FINAL_V18
// Confirmed language storefronts of the same Saudi merchant. Keep source IDs for crawling.
function merchantKey(source) {
  return source === "cand_en_mamasandpapas_com_sa" ? "mamas_papas_sa" : source;
}

function omegaCompareGroups(rows, now = Date.now()) {
  const groups = new Map();

  for (const x of rows) {
    const price = Number(x.price);
    const seen = Number(x.seenAt) * 60000;

    if (!Number.isFinite(price) || price <= 0)
      continue;

    if (!Number.isFinite(seen) ||
        seen > now + 300000 ||
        now - seen > 86400000)
      continue;

    if (!/^[A-Z]{3}$/.test(String(x.currency || ""))) continue;

    const key = x.matchKey
      ? JSON.stringify([x.currency,x.matchKey])
      : JSON.stringify(["single",x.currency,x.id,x.store]);

    if (!groups.has(key))
      groups.set(key,new Map());

    const stores = groups.get(key);
    const store = merchantKey(String(x.sourceKey || x.store || ""));

    if (!store) continue;

    const previous = stores.get(store);

    if (!previous ||
        Number(x.seenAt) > Number(previous.seenAt) ||
        (Number(x.seenAt) === Number(previous.seenAt)
         && price < Number(previous.price))) {
      stores.set(store,x);
    }
  }

  return [...groups.values()]
    .map(g => [...g.values()]
      .sort((a,b)=>Number(a.price)-Number(b.price)))
    .sort((a,b)=>b.length-a.length ||
      String(a[0].currency).localeCompare(String(b[0].currency)) || Number(a[0].price)-Number(b[0].price));
}



// OMEGA200: catalog search acceleration.
// Search is retrieval only, never product identity.
let omegaCatalogRef=null;
let omegaCatalogIndex=null;

function omegaComparisonSearch(rows,words){
  const exact=productMatches(rows,words);

  if(exact.length || words.some(w=>/\d/.test(w)) || !globalThis.MiniSearch)
    return exact;

  // Keep mobile memory usage bounded.
  if(rows.length>40000)
    return exact;

  try{
    if(omegaCatalogRef!==rows){
      const index=new globalThis.MiniSearch({
        fields:["text"],
        idField:"index",
        searchOptions:{
          prefix:true,
          fuzzy:0.15,
          combineWith:"AND"
        }
      });

      index.addAll(rows.map((x,i)=>({
        index:i,
        text:searchText(x)
      })));

      omegaCatalogIndex=index;
      omegaCatalogRef=rows;
    }

    return omegaCatalogIndex
      .search(words.join(" "))
      .slice(0,1000)
      .map(hit=>rows[hit.id])
      .filter(Boolean);

  }catch{
    return exact;
  }
}



// Historical observed range, not an invented time series.
function omegaPriceRange(x){
  if(x.low30==null || x.high30==null)
    return "";

  const low=Number(x.low30);
  const high=Number(x.high30);
  const current=Number(x.price);

  if(![low,high,current].every(Number.isFinite) ||
     low<=0 || high<low || current<=0)
    return "";

  const min=Math.min(low,current);
  const max=Math.max(high,current);

  const position=max===min
    ? 50
    : Math.round(
        (current-min)/(max-min)*100
      );

  return `<div class="omega-price-range">
    <small>النطاق السعري المرصود خلال آخر 30 يومًا</small>
    <div class="omega-range-values">
      <span>الأدنى: ${money(low,x.currency)}</span>
      <span>الأعلى: ${money(high,x.currency)}</span>
    </div>
    <div class="omega-range-track"
      role="img"
      aria-label="موضع السعر الحالي ضمن النطاق المرصود">
      <span class="omega-range-marker"
        style="inset-inline-start:${position}%"></span>
    </div>
    <small>
      الحالي: ${money(current,x.currency)}
      — لا يعني اكتمال مراقبة 30 يومًا
    </small>
  </div>`;
}

function renderCompare() {
  const q = normTitle($("#compareSearch").value);
  if (!catalog) return;

  if (q.length < 2) {
    $("#compareResults").innerHTML = "";
    return;
  }

  const words = q.split(/\s+/).filter(Boolean);

  const hits =
    omegaComparisonSearch(catalog,words);

  const groups = omegaCompareGroups(hits);
  const list = groups.slice(0,40);

  $("#compareResults").innerHTML = list.length
    ? list.map(g => {
      const best = Number(g[0].price);
      const high = Number(g[g.length-1].price);
      const saving = high-best;

      const savings = g.length > 1 && saving > 0
        ? `<p class="omega-saving">
           فرق السعر المرصود:
           ${money(saving,g[0].currency)}
           (${(saving/high*100).toFixed(1)}%)
           </p>`
        : "";

      return `<div class="cmp-group omega-compare">
        <b>${esc(g[0].title)}</b>
        <p class="omega-meta">
          ${g.length} متجر أو مصدر بيع
        </p>
        ${savings}
        ${g.map((x,i)=>`
          <div class="cmp-row">
            <a href="${esc(safeUrl(x.url))}"
               target="_blank"
               rel="noopener noreferrer">
               ${esc(x.store)}
            </a>
            <span>
              ${i===0 && g.length>1
                ? '<span class="cheapest">الأرخص بين الأسعار المرصودة</span>'
                : ""}
              ${money(x.price,x.currency)}
              <small class="omega-seen">
                رُصد: ${when(Number(x.seenAt)*60000)}
              </small>
              ${omegaPriceRange(x)}
            </span>
          </div>
        `).join("")}
      </div>`;
    }).join("") +
    `<p class="note">
      ${groups.length} مجموعة نتائج.
      الأسعار المرصودة خلال آخر 24 ساعة.
      الشحن والرسوم غير محسوبة.
      تحقق من السعر النهائي لدى المتجر.
    </p>`
    : `<p class="empty">
      لا توجد أسعار حديثة مطابقة للبحث.
    </p>`;
}

let cmpTimer; $("#compareSearch").addEventListener("input", () => { clearTimeout(cmpTimer); cmpTimer = setTimeout(renderCompare, 200); });
document.querySelector(".section-tabs").onclick = async e => { const b = e.target.closest("[data-section]"); if (!b) return; section = b.dataset.section; store = "الكل"; category = "الكل"; seasonalOnly = false; $("#band").hidden = section !== "main"; document.querySelectorAll(".tier").forEach(x => x.classList.toggle("active", x.dataset.section === section)); showPanels(); if (section === "coupons") return openCoupons(); if (section === "compare") { await openCompare(); return renderCompare(); } chips(); render(); };
$("#showSeasonal").onclick = () => { seasonalOnly = true; chips(); render(); window.scrollTo({ top: document.querySelector(".controls").offsetTop - 20, behavior: "smooth" }); };

// ---- live data: engine data branch first, then the local copy, then the last good copy kept in this browser ----
async function fetchJsonWithTimeout(url, ms = 8000) {
  const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), ms);
  try { const r = await fetch(url, { cache: "no-store", signal: ctl.signal }); if (!r.ok) throw new Error(String(r.status)); return await r.json(); } finally { clearTimeout(tm); }
}
// The newest copy wins (by generatedAt): an old fallback copy never replaces newer data, and the
// browser cache is only ever overwritten by something newer.
const stamp = j => { const t = Date.parse(j?.generatedAt); return Number.isFinite(t) ? t : -1; };
async function loadData(file) {
  let cached = null;
  try { const c = localStorage.getItem("radar:" + file); if (c) cached = JSON.parse(c); } catch {}
  let best = null;
  for (const base of DATA_BASES) {
    try {
      const j = await fetchJsonWithTimeout(base + file);
      if (!best || stamp(j) > stamp(best.json)) best = { json: j, source: base };
      if (base === LIVE_DATA || base === globalThis.RADAR_DATA_BASE) break; // the live channel answered: no need for fallbacks
    } catch {}
  }
  if (cached && (!best || stamp(cached) > stamp(best.json))) return { json: cached, source: "cache" };
  if (!best) throw new Error("no data");
  try { localStorage.setItem("radar:" + file, JSON.stringify(best.json)); } catch {}
  return best;
}

async function loadMainDeals() {
  try {
    const { json: d, source } = await loadData("deals.json");
    if (source === "cache") { $("#stale").hidden = false; $("#stale").textContent = "تعذر الاتصال بمحرك الرادار — تُعرض آخر نسخة محفوظة على جهازك."; }
    all = (Array.isArray(d.deals) ? d.deals : []).filter(qualified);
    const saudi = all.filter(x => channel(x) === "saudi").length, global = all.filter(x => channel(x) === "global").length, seasonal = all.filter(x => x.seasonal);
    $("#dealCount").textContent = `${all.length} عرض مؤهل`;
    $("#saudiCount").textContent = `${saudi} عرض • متاجر وشركات داخل السعودية`;
    $("#globalCount").textContent = `${global} عرض • واجهات سعودية لمتاجر عالمية`;
    $("#updatedAt").textContent = `آخر تحديث: ${d.generatedAt ? when(d.generatedAt) : "لم يعمل بعد"}`;
    const ageH = d.generatedAt ? (Date.now() - new Date(d.generatedAt).getTime()) / 3600000 : Infinity;
    if (ageH > 4 && source !== "cache") { $("#stale").hidden = false; $("#stale").textContent = `تنبيه: آخر تحديث للبيانات ${d.generatedAt ? ago(d.generatedAt) : "غير معروف"} — قد لا تعكس العروض الوضع الحالي.`; }
    if (seasonal.length) { $("#nationalDay").hidden = false; $("#seasonTitle").textContent = `${seasonal[0].seasonalLabel || "عروض موسمية"} — ${seasonal.length} عرض موثق`; }
    if (!PANEL_SECTIONS.has(section)) { chips(); render(); }
  } catch { $("#empty").hidden = false; $("#empty").textContent = "تعذر تحميل بيانات الرادار."; }
}

async function loadOfferTiers() {
  try {
    const { json: o } = await loadData("offers.json");
    offersAll = (Array.isArray(o.offers) ? o.offers : []).filter(offerOk);
    const n = t => offersAll.filter(x => (x.tier || (x.discountPercent >= 30 ? "30-49" : "10-29")) === t).length;
    $("#offers3049").textContent = `${n("30-49")} عرض • قسم منفصل`;
    $("#offers1029").textContent = `${n("10-29")} عرض • قسم منفصل`;

    if (section !== "main" && !PANEL_SECTIONS.has(section)) { chips(); render(); }
  } catch { $("#offers3049").textContent = "غير متاح بعد"; $("#offers1029").textContent = "غير متاح بعد"; }
}

async function loadCouponCount() {
  try { const { json: c } = await loadData("coupons.json"); const eligible = (Array.isArray(c.coupons) ? c.coupons : []).filter(x => couponEligible(x)); syncCodes(eligible); const n=eligible.length; $("#couponCount").textContent = n ? `${n} كود • مصادر معلنة ومؤرخة` : "لا أكواد معلنة حاليًا"; } catch { $("#couponCount").textContent = "غير متاح بعد"; }
}

async function loadRadarStatus() {
  try { renderOps((await loadData("ops-status.json")).json); } catch { $("#opsBody").textContent = "تعذر تحميل حالة الرادار."; }
}

function updateDealCounts() {
  if (typeof window !== "undefined") window.refreshRadar?.();
  $("#mainCount").textContent = `${all.length} عرض • القسم الأساسي`;
  const rows=omegaUnique([...all,...offersAll]);
  $("#allCount").textContent = rows.length+" عرض";
  $("#dealCount").textContent = rows.length.toLocaleString("ar-SA")+" عرض · "+new Set(rows.map(x=>x.store)).size.toLocaleString("ar-SA")+" متجر";
}

// Independent feeds must not block other tabs or watchlist controls.
void loadMainDeals().then(updateDealCounts);
void loadOfferTiers().then(updateDealCounts);
void loadCouponCount();
void loadRadarStatus();

// Install support only on the official /deals/ path, not standalone builds or test fixtures.
if(location.pathname==="/deals/" && "serviceWorker" in navigator && document.querySelector('link[rel="manifest"]')) navigator.serviceWorker.register("/deals/sw.js",{scope:"/deals/"}).catch(()=>{});


// OMEGA200 WATCHLIST BACKUP
function omegaExportWatchlist(){
  const data=JSON.stringify(
    [...saved.values()],null,2
  );

  const blob=new Blob(
    [data],
    {type:"application/json"}
  );

  const url=URL.createObjectURL(blob);
  const a=document.createElement("a");

  a.href=url;
  a.download="ghazi-watchlist.json";

  document.body.appendChild(a);
  a.click();
  a.remove();

  setTimeout(
    ()=>URL.revokeObjectURL(url),
    1000
  );
}

document.getElementById("omegaExportWatch")
  ?.addEventListener("click",omegaExportWatchlist);

document.getElementById("omegaImportWatch")
  ?.addEventListener("change",async e=>{
    const file=e.target.files?.[0];

    if(!file)return;

    try{
      if(file.size>2000000)
        throw Error("file too large");

      const rows=JSON.parse(await file.text());

      if(!Array.isArray(rows))
        throw Error("invalid format");

      let imported=0;

      for(const x of rows.slice(0,500)){
        if(saved.size>=500)break;

        if(!x ||
           typeof x.key!=="string" ||
           x.key.length>1000 ||
           typeof x.title!=="string" ||
           !Number.isFinite(x.price) ||
           x.price<=0 ||
           !safeUrl(x.url) ||
           !/^[A-Z]{3}$/.test(x.currency||""))
          continue;

        let parts;

        try{parts=JSON.parse(x.key);}
        catch{continue;}

        if(!Array.isArray(parts) ||
           parts.length!==3 ||
           parts.some(v=>typeof v!=="string") ||
           parts[2]!==x.currency)
          continue;

        if(saved.has(x.key))continue;

        saved.set(x.key,{
          key:x.key,
          title:x.title.slice(0,500),
          store:String(x.store||"").slice(0,200),
          url:safeUrl(x.url),
          price:x.price,
          currency:x.currency
        });

        imported++;
      }

      const ok=persistSaved();

      $("#watchNotice").textContent=
        ok
          ? "تم استيراد "+imported+" منتج"
          : "تعذر الحفظ الدائم على الجهاز";

      chips();
      render();

    }catch{
      $("#watchNotice").textContent=
        "تعذر استيراد الملف";
    }

    e.target.value="";
  });

// OMEGA200 QUICK NAVIGATION
document.querySelectorAll("[data-omega-nav]")
  .forEach(button=>{
    button.addEventListener("click",()=>{
      const target=button.dataset.omegaNav==="main"?"all":button.dataset.omegaNav;

      const tab=[...document.querySelectorAll(
        ".tier[data-section]"
      )].find(x=>x.dataset.section===target);

      if(tab)tab.click();

      document.querySelector(".section-tabs")
        ?.scrollIntoView({
          behavior:matchMedia(
            "(prefers-reduced-motion: reduce)"
          ).matches?"instant":"smooth",
          block:"start"
        });
    });
  });

function historyBars(x){
  const windows=[7,30,90].map(d=>x.priceStats?.["d"+d]).filter(w=>w?.min>0&&w.coveredDays>0);
  if(!windows.length)return "";
  const peak=Math.max(...windows.map(w=>Number(w.min)),Number(x.currentPrice));
  return '<div class="priceHistory">أدنى سعر حسب الفترة'+windows.map(w=>'<div>'+Number(w.days)+' يوم · '+money(w.min,x.currency)+'<meter min="0" max="'+peak+'" value="'+Number(w.min)+'"></meter><small>تغطية '+Number(w.coveredDays)+' يوم</small></div>').join("")+'</div>';
}
if (typeof window !== "undefined" && typeof document !== "undefined") {
$("#cap").addEventListener("input", () => { if (!PANEL_SECTIONS.has(section)) render(); });
$("#clearCap").onclick = () => { $("#cap").value=""; render(); };
function syncDock() {
  for (const button of document.querySelectorAll(".dock button")) {
    const current = section === "saved" || PANEL_SECTIONS.has(section) ? section : "main";
    button.setAttribute("aria-current",button.dataset.omegaNav===current ? "page" : "false");
  }
}
syncDock();
document.querySelector(".section-tabs").addEventListener("click",syncDock);
window.addEventListener("beforeinstallprompt", event => {
  event.preventDefault();
  const button = $("#installApp");
  button.hidden = false;
  button.onclick = async () => {
    button.hidden = true;
    await event.prompt();
  };
});

;window.setupBasket = function ({rows,esc,searchText,searchWords}) {
  const host = document.getElementById("basketBody");
  if (!host) return;
  const key="radar:basket:v1", fees=new Map();
  let items=[], log=[], stores=[], results=[], warning="";
  try {
    const data=JSON.parse(localStorage.getItem(key)||"{}");
    if(Array.isArray(data.items)) items=data.items.filter(x=>x&&typeof x.id==="string"&&typeof x.title==="string").slice(0,8);
    if(Array.isArray(data.log)) log=data.log.filter(x=>x&&Number.isSafeInteger(x.saved)&&typeof x.date==="string");
  } catch {}
  function save(){
    try {localStorage.setItem(key,JSON.stringify({items,log}));warning=""}
    catch {warning="تعذر الحفظ على الجهاز، التغييرات مؤقتة."}
  }
  const fmt=v=>(v/100).toLocaleString("ar-SA",{maximumFractionDigits:2})+" ريال";
  const day=()=>new Date(Date.now()+10800000).toISOString().slice(0,10);
  const merchant=x=>typeof merchantKey==="function"?merchantKey(x.sourceKey||x.store):x.sourceKey||x.store;
  function identity(x){
    const match=typeof x.matchKey==="string" && x.matchKey.trim() && !/^(null|undefined|unknown|0|-|n\/a)$/i.test(x.matchKey.trim());
    return JSON.stringify([match?["match",x.matchKey]:["single",merchant(x),x.id,x.productUrl],x.condition||"new",x.size||"",x.marketChannel||"saudi"]);
  }
  const eligible=x=>x.currency==="SAR" && merchant(x) && Number.isFinite(+x.currentPrice) && +x.currentPrice>0;
  const field='type="number" min="0" step="0.01" max="99999999" inputmode="decimal"';
  host.innerHTML=`<div class="basket-box"><h3>قارن سلّتي</h3>
    <p>اختر حتى ٨ منتجات بالريال، قطعة من كل منتج. نقارن العروض المتطابقة فقط، ونبقي المنتج بلا معرّف مطابقة في متجره.</p>
    <input type="search" aria-label="ابحث لإضافة منتج" placeholder="ابحث لإضافة منتج"><div data-results></div>
    <p role="status"></p><div data-list></div><div data-plan aria-live="polite"></div></div>
    <div class="basket-box"><h3>توفيري بالريال</h3><div data-total></div>
    <p>حسب مشترياتك المسجّلة على هذا الجهاز. أدخل المبلغين شاملين الشحن والرسوم.</p>
    <form><label>سعر البديل <input name="base" ${field} required></label>
    <label>دفعت فعليًا <input name="paid" ${field} required></label>
    <button class="chip">سجّل شراء اليوم</button></form><div data-history></div></div>`;
  const get=s=>host.querySelector(s);
  function report(msg){get('[role=status]').textContent=msg+" "+warning}
  function history(){
    const sum=n=>fmt(log.reduce((a,x)=>a+(x.date.startsWith(day().slice(0,n))?x.saved:0),0));
    get("[data-total]").innerHTML=`<strong>هذا الشهر · ${sum(7)}　 هذا العام · ${sum(4)}</strong>`;
    get("[data-history]").innerHTML=log.length?`<details><summary>سجل المشتريات (${log.length})</summary>${log.map((x,i)=>`<div class="cmp-row">${esc(x.date)} · دفعت ${fmt(x.paid)} · الفرق ${fmt(x.saved)}<button class="chip" data-delete="${i}">حذف</button></div>`).join("")}</details>`:"";
  }
  get("form").onsubmit=e=>{
    e.preventDefault();
    const f=e.target.elements,paid=Math.round(f.paid.valueAsNumber*100),base=Math.round(f.base.valueAsNumber*100);
    log.unshift({date:day(),paid,saved:base-paid}); save();history();e.target.reset();report("سُجّلت المشتريات.");
  };
  const input=get('input[type=search]');
  input.oninput=()=>{
    const words=searchWords(input.value);
    results=[];
    if(words.length) for(const x of rows()){
      if(eligible(x)&&words.every(w=>searchText(x).includes(w))) results.push(x);
      if(results.length===6) break;
    }
    get("[data-results]").innerHTML=results.map((x,i)=>`<button class="chip" data-add="${i}">+ ${esc(x.title)} · ${esc(x.store)} · ${fmt(Math.round(x.currentPrice*100))}</button>`).join("")||(words.length?"لا توجد نتائج حالية":"");
  };
  function render(){
    const catalog=new Map(), ids=items.map(x=>x.id);
    if(items.length) for(const x of rows()){
      if(!eligible(x))continue;
      const i=ids.indexOf(identity(x));
      if(i<0)continue;
      const k=merchant(x);
      if(!catalog.has(k))catalog.set(k,{key:k,name:x.store,mask:0,prices:[]});
      const s=catalog.get(k);
      s.mask|=1<<i;
      s.prices[i]=Math.min(s.prices[i]??Infinity,Math.round(x.currentPrice*100));
    }
    stores=[...catalog.values()];
    get("[data-list]").innerHTML=items.map((x,i)=>`<div class="cmp-row"><span>${i+1}. ${esc(x.title)} · ${stores.filter(s=>s.mask&(1<<i)).length} متاجر</span><button class="chip" data-remove="${i}">إزالة</button></div>`).join("")+
      (stores.length?"<p>أدخل شحن كل متجر بالريال، وصفر للشحن المجاني. نفترض رسمًا ثابتًا لكل متجر.</p>":"")+
      stores.map((s,i)=>`<label class="cmp-row">${esc(s.name)} <input ${field} data-fee="${i}" placeholder="الشحن" value="${fees.get(s.key)??""}"></label>`).join("");
    plan();history();
  }
  function plan(){
    const out=get("[data-plan]"),full=(1<<items.length)-1;
    if(!full){out.textContent="سلّتك فارغة";return}
    if(stores.reduce((m,s)=>m|s.mask,0)!==full){out.textContent="توجد منتجات غير متاحة ضمن العروض الحالية.";return}
    const complete=stores.every(s=>fees.has(s.key));
    // Each state covers a subset of products. Visit each merchant once to charge shipping once.
    const dp=new Map([[0,{cost:0,parts:[]}]]);let single=Infinity;
    for(const s of stores){
      const fee=complete?Math.round(fees.get(s.key)*100):0;
      const costs=[fee];
      for(let m=1;m<=s.mask;m++) if((m&s.mask)===m) costs[m]=costs[m&(m-1)]+s.prices[31-Math.clz32(m&-m)];
      if(s.mask===full) single=Math.min(single,costs[full]);
      for(const [mask,p] of [...dp]){
        const avail=s.mask&~mask;
        for(let m=avail;m;m=(m-1)&avail){
          const cost=p.cost+costs[m], old=dp.get(mask|m);
          if(!old||cost<old.cost||(cost===old.cost&&old.parts.length>p.parts.length+1))
            dp.set(mask|m,{cost,parts:[...p.parts,{s,m,cost:costs[m]}]});
        }
      }
    }
    const best=dp.get(full);
    out.innerHTML=`<h3>${complete?"الأقل مع الشحن المدخل":"تقدير قبل الشحن لجميع المتاجر"} · ${fmt(best.cost)}</h3>`+
      best.parts.map(({s,m,cost})=>`<div class="cmp-row">${esc(s.name)} · المنتجات رقم ${items.flatMap((_,i)=>m&(1<<i)?[i+1]:[]).join("، ")} · ${fmt(cost)}</div>`).join("")+
      (single===Infinity?"لا يتوفر كامل الطلب لدى متجر واحد.":`أرخص متجر واحد · ${fmt(single)} — فرق التوزيع ${fmt(single-best.cost)}`);
  }
  host.oninput=e=>{
    const el=e.target;
    if(el.dataset.fee===undefined)return;
    const k=stores[+el.dataset.fee].key;
    if(el.validity.valid&&el.value!=="")fees.set(k,el.valueAsNumber);else fees.delete(k);
    plan();
  };
  window.addBasket=x=>{
    if(!eligible(x)){report("تقبل السلّة العروض بالريال فقط.");return false}
    const id=identity(x);
    if(items.some(y=>y.id===id)){report("المنتج موجود في سلّتك.");return false}
    if(items.length>=8){report("اكتملت السلّة. أزل منتجًا لإضافة آخر.");return false}
    items.push({id,title:String(x.title)});fees.clear();save();render();report("أُضيف إلى سلّتك.");return true;
  };
  host.onclick=e=>{
    const d=e.target.dataset;
    if(d.add!==undefined&&window.addBasket(results[+d.add])){input.value="";input.oninput()}
    if(d.remove!==undefined){items.splice(+d.remove,1);fees.clear();save();render();report("تمت الإزالة.")}
    if(d.delete!==undefined){log.splice(+d.delete,1);save();history();report("حُذف السجل.")}
  };
  window.refreshBasket=render;
  render();
};

;(() => {
  'use strict';
  const base = new URL('./vendor/ocr/', document.currentScript?.src || document.baseURI).href;
  function loadEngine() {
    if (window.Tesseract) return Promise.resolve(window.Tesseract);
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = base + 'tesseract.min.js';
      script.onload = () => resolve(window.Tesseract);
      script.onerror = reject;
      document.head.append(script);
    });
  }

  let readerReady;
  async function detect(canvas) {
    if(window.BarcodeDetector)try{
      const formats=(await BarcodeDetector.getSupportedFormats()).filter(f=>["ean_13","ean_8","upc_a","itf","code_128"].includes(f));
      if(formats.length){
        const codes=await new BarcodeDetector({formats}).detect(canvas);
        const code=codes.find(c=>retailId(c.rawValue));
        if(code)return code.rawValue;
      }
    }catch{}
    try{
      readerReady ||= new Promise((resolve,reject)=>{
        const script=document.createElement("script");
        script.src=new URL("../zxing.min.js",base).href;
        script.onload=resolve;
        script.onerror=()=>{readerReady=null;reject(Error("reader unavailable"))};
        document.head.append(script);
      });
      await readerReady;
      const code=window.readRetailCode(canvas);
      return retailId(code)?code:"";
    }catch{return ""}
  }

  window.setupScan = ({search}) => {
    const root = document.getElementById('scanBody');
    if (!root || root.dataset.ready) return;
    root.dataset.ready = 'true';
    root.innerHTML = `
      <p>اختر صورة واضحة. تُقرأ على جهازك دون رفعها. قد تحتاج لتنزيل محرك القراءة أول مرة.</p>
      <label>نوع الصورة
        <select id="scanMode"><option value="item">منتج أو باركود</option><option value="bill">فاتورة متعددة الأصناف</option></select>
      </label>
      <div class="scan-actions">
        <button type="button" id="scanCamera">التقاط صورة</button>
        <button type="button" id="scanGallery">من الصور</button>
      </div>
      <input type="file" hidden accept="image/*" capture="environment" id="scanPhoto">
      <input type="file" hidden accept="image/*" id="scanFile">
      <p id="scanStatus" role="status"></p>
      <label>النص المستخرج أو المنسوخ
        <textarea id="scanText" dir="auto" rows="4" maxlength="30000" autocomplete="off" spellcheck="false" placeholder="يمكنك لصق نص الفاتورة هنا وتعديله"></textarea>
      </label>
      <label id="scanPick" hidden>اختر سطر المنتج<select id="scanLines" dir="auto"></select></label>
      <label>عدّل اسم المنتج واحذف السعر وأي بيانات شخصية
        <input id="scanQuery" type="text" dir="auto" autocomplete="off" maxlength="160" placeholder="اسم المنتج أو رقمه">
      </label>
      <div class="scan-actions">
        <button id="scanGo" type="button" disabled>ابحث عن المنتج</button>
        <button id="scanList" type="button">انقل النص لقائمتي</button><button id="scanClear" type="button">مسح الكل</button>
      </div>`;
    const el = name => root.querySelector('#scan' + name);
    const txt = el('Text'), lines = el('Lines'), query = el('Query'), status = el('Status');
    const update = () => { el('Go').disabled = !query.value.trim(); };
    const pick = () => { query.value = lines.value.slice(0, 160); update(); };
    function edit() {
      const values = txt.value.split(/\r?\n/).map(v => v.trim()).filter(Boolean);
      lines.replaceChildren(...values.map(v => new Option(v, v)));
      el('Pick').hidden = values.length < 2;
      pick();
    }
    for(const field of [txt,query,lines,el("File"),el("Clear")]){
      field.addEventListener(field===el("Clear")?"click":"input",()=>{lookupEpoch++;status.textContent=""});
    }
    txt.oninput = edit;
    lines.onchange = pick;
    query.oninput = update;
    el('Go').onclick = () => { if (query.value.trim()) search(query.value.trim()); };
    query.onkeydown = e => {
      if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); el('Go').click(); }
    };
    el('Clear').onclick = () => { txt.value = status.textContent = ''; edit(); };
    async function read(event) {
      const file = event.target.files[0];
      event.target.value = '';
      if (!file) return;
      if (file.size > 20 * 1024 * 1024 || !/^image\/(jpeg|png|webp|heic|heif|avif|bmp)$/i.test(file.type)) {
        status.textContent = 'اختر صورة بصيغة JPEG أو PNG بحجم لا يتجاوز ٢٠ ميجابايت.';
        return;
      }
      const controls = [...root.querySelectorAll('button,select,textarea,input')];
      controls.forEach(c => { c.disabled = true; });
      const canvas = document.createElement('canvas');
      let worker, timer, active = true;
      txt.value = query.value = '';
      lines.replaceChildren();
      el('Pick').hidden = true;
      status.textContent = 'جارٍ فحص الصورة…';
      try {
        const bitmap = await createImageBitmap(file);
        const scale = Math.min(1, 2600 / Math.max(bitmap.width, bitmap.height));
        canvas.width = Math.max(1, Math.round(bitmap.width * scale));
        canvas.height = Math.max(1, Math.round(bitmap.height * scale));
        const ctx = canvas.getContext('2d', {alpha:false});
        ctx.fillStyle = '#fff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        bitmap.close();
        if (el('Mode').value === 'item') {
          const code = await detect(canvas);
          if (code) {
            txt.value = code;
            status.textContent = 'تمت قراءة الباركود. إذا لم يظهر تطابق، ابحث باسم المنتج.';
            return;
          }
        }
        status.textContent = 'جارٍ تجهيز القراءة بالعربية والإنجليزية…';
        const recognize = async () => {
          const engine = await loadEngine();
          if (!active) return '';
          worker = await engine.createWorker('ara+eng', 1, {
            workerPath: base + 'worker.min.js', workerBlobURL: false,
            corePath: base + 'tesseract-core-lstm.wasm.js', langPath: base.slice(0, -1),
            logger: m => {
              if (active && m.status === 'recognizing text')
                status.textContent = 'قراءة النص على جهازك ' + Math.round(100 * m.progress) + '٪';
            }
          });
          if (!active) { worker.terminate(); return ''; }
          return (await worker.recognize(canvas)).data.text.trim();
        };
        const timeout = new Promise((_, reject) => { timer = setTimeout(reject, 90000); });
        txt.value = (await Promise.race([recognize(), timeout])).slice(0, 30000);
        status.textContent = txt.value ? 'راجع النص قبل البحث، فقد تخطئ القراءة في بعض الحروف والأرقام.' :
          'لم يظهر نص واضح. قرّب الكاميرا أو أدخل اسم المنتج يدويًا.';
      } catch {
        status.textContent = 'تعذرت القراءة. جرّب صورة أوضح وتحقق من الاتصال لتنزيل محرك القراءة، أو الصق النص يدويًا.';
      } finally {
        active = false;
        clearTimeout(timer);
        worker?.terminate();
        canvas.width = canvas.height = 0;
        controls.forEach(c => { c.disabled = false; });
        edit();
      }
    }
    el('Camera').onclick = () => el('Photo').click();
    el('Gallery').onclick = () => el('File').click();
    el('Photo').onchange = el('File').onchange = read;
  };
})();

;const products=()=>[...all,...offersAll];
window.setupBasket({rows:products,esc,searchText,searchWords});
const panels=[...document.querySelectorAll("[data-tool]")];
function panel(id){
  for(const b of panels){
    const active=b.dataset.tool===id;
    b.setAttribute("aria-expanded",String(active));
    $("#"+b.dataset.tool).hidden=!active;
  }
  if(id==="basketBody")window.refreshBasket();
}
panels.forEach(b=>b.onclick=()=>panel(b.getAttribute("aria-expanded")==="true"?"":b.dataset.tool));
$("#grid").addEventListener("click",e=>{
 const b=e.target.closest("[data-basket]");
 if(!b)return;
 window.addBasket(visibleRows[Number(b.dataset.basket)]);
 panel("basketBody"); $(".studio").scrollIntoView();
});
function parseAsk(input){
 const raw=input.replace(/[٠-٩]/g,c=>String(c.charCodeAt(0)-1632)).replace(/٫/g,".").replace(/(\d)[٬,](?=\d{3}(?!\d))/g,"$1");
 const m=raw.match(/(?:تحت|أقل من|اقل من|حتى|بحدود|ميزانيتي|بـ?|لا يتجاوز)\s*(\d+(?:\.\d{1,2})?)(?![\d.])/u)||raw.match(/(\d+(?:\.\d{1,2})?)\s*ريال/);
 const constraints=[];
 let q=raw.replace(m?.[0]||""," ").replace(/(?:ب?ضمان محلي|و?ب?تقسيط|و?توصيل مجاني|و?شحن مجاني|للرياض|الرياض|جدة|الدمام)/g,t=>{constraints.push(t);return " "});
 q=q.replace(/(?:^|\s)(?:أبي|ابي|أبغى|ابغى|ابغا|أريد|اريد|دور|ابحث|لي|عن|ريال|راقبه|إذا|ما|حصلته|وإذا|و)(?=\s|$)/g," ").replace(/[،,؟]/g," ").replace(/\s+/g," ").trim();
 return {q,cap:m?Number(m[1]):null,constraints};
}
$("#search").addEventListener("input",()=>{delete $("#search").dataset.strict});
function showQuery(a){
 $("#search").dataset.strict="yes";
 $("#view").value="all";syncQuick();$("#sort").value="priceAsc";
 $("#search").value=a.q; $("#cap").value=a.cap??"";
 $('[data-mode="all"]').click(); $('[data-section="all"]').click();
 $("#answer").textContent=visibleRows.length+" نتيجة لسعر المنتج قبل الشحن. "+(a.constraints.length?"شروط لم تُتحقق منها: "+a.constraints.join("، "):"");
}
$("#micGo").onclick=()=>{panel("assistantBox");$("#voice").click()};
$("#camGo").onclick=()=>{panel("scanBody");$(".studio").scrollIntoView()};
$("#refineButton").onclick=()=>{
 const closed=$(".controls").classList.toggle("folded");
 $("#refineButton").setAttribute("aria-expanded",String(!closed));
};
function syncQuick(){
 $("#bestPrice").setAttribute("aria-pressed",String($("#view").value==="gradeA"));
 $("#freshOnly").setAttribute("aria-pressed",String($("#view").value==="new"));
}
for(const [id,v] of [["bestPrice","gradeA"],["freshOnly","new"]]){
 $("#"+id).onclick=()=>{$("#view").value=$("#view").value===v?"all":v;syncQuick();render()};
}
$("#view").addEventListener("change",syncQuick);
$("#search").addEventListener("input",()=>{if(PANEL_SECTIONS.has(section)||section==="saved")$('[data-section="all"]').click()});
let lookupEpoch=0;
async function findRetail(id){
 const epoch=++lookupEpoch,out=$("#scanStatus");
 out.textContent="جارٍ البحث برقم المنتج في العروض والكتالوج…";
 const found=new Map();
 function add(x){
   const url=safeUrl(x.productUrl||x.url), price=Number(x.currentPrice??x.price);
   if(url&&price>0&&Number.isFinite(price)&&x.currency==="SAR"&&sameId(x,id))
     found.set(url,{url,price,title:x.title,store:x.store});
 }
 for(const x of products()){
   const age=Date.now()-Date.parse(x.verifiedAt);
   if(age>=-300000&&age<=86400000)add(x);
 }
 let complete=false;
 for(const base of DATA_BASES){
   try{
     const m=await fetchJsonWithTimeout(base+"catalog-manifest.json");
     if(!validCompareManifest(m)||!m.shards.every(s=>Array.isArray(s.gtins)&&s.gtins.length<=s.rows))continue;
     const shards=m.shards.filter(s=>s.gtins.includes(id));
     for(let i=0;i<shards.length;i+=3){
       if(epoch!==lookupEpoch)return;
       const groups=await Promise.all(shards.slice(i,i+3).map(s=>fetchCompareShard(base,s,m)));
       for(const entries of groups)compareRows({fields:m.fields,items:entries.map(e=>e[1])}).forEach(add);
     }
     complete=true;break;
   }catch{}
 }
 if(epoch!==lookupEpoch)return;
 const rows=[...found.values()].sort((a,b)=>a.price-b.price);
 out.textContent=(complete?"":"البحث جزئي لتعذّر تحميل الفهرس. ")+(rows.length?
   "أسعار مطابقة خلال آخر ٢٤ ساعة قبل الشحن، وقد تشمل أسعارًا عادية.":"لا توجد مطابقة حديثة في البيانات المتاحة. جرّب اسم المنتج.");
 for(const x of rows.slice(0,20)){
   const link=document.createElement("a");
   link.href=x.url;link.target="_blank";link.rel="noopener noreferrer";
   link.textContent=x.title+" · "+x.store+" · "+money(x.price)+" ↗";
   out.append(document.createElement("br"),link);
 }
}
window.setupScan({search:q=>{const id=retailId(searchNorm(q));if(id)return findRetail(id);showQuery({q,cap:null,constraints:[]});$(".controls").scrollIntoView()}});
const ask=$("#askRadar"),answer=$("#answer");
$("#runAsk").onclick=()=>showQuery(parseAsk(ask.value));
ask.onkeydown=e=>{if(e.key==="Enter")$("#runAsk").click()};
$("#voice").onclick=()=>{
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Speech){answer.textContent="استخدم ميكروفون لوحة المفاتيح للإملاء.";ask.focus();return}
 if(!confirm("قد يرسل المتصفح الصوت إلى خدمة الإملاء. هل تريد المتابعة؟"))return;
 const rec=new Speech();rec.lang="ar-SA";
 rec.onresult=e=>{ask.value=e.results[0][0].transcript;$("#runAsk").click()};
 rec.onerror=()=>answer.textContent="تعذر الإملاء. استخدم لوحة المفاتيح.";rec.start();
};
// Saudi shopping list. Exact terms and optional approximate suggestions stay separate.
function setupSaudiMarket(){
 const box=$("#market"), result=$("#matchReport"), wanted=$("#wanted"), zone=$("#myZone");
 const tabs=box.querySelectorAll("[aria-controls]");
 function openTab(id){
  for(const tab of tabs){
   const key=tab.getAttribute("aria-controls");
   tab.setAttribute("aria-expanded",String(key===id));
   $("#"+key).hidden=key!==id;
  }
 }
 for(const tab of tabs)tab.onclick=()=>openTab(tab.getAttribute("aria-expanded")==="true"?"":tab.getAttribute("aria-controls"));
 const editions={central:[165,6],west:[163,2],east:[162,4],south:[164,7],tabuk:[166,139]};
 function renderLinks(){
  const region=editions[zone.value];
  const links=[
   ...(region?region.map((n,i)=>["الدانوب",i?"عروض الأسبوعين":"النشرة الأسبوعية","https://danube.sa/brochures/"+n]):[["الدانوب","دليل المناطق","https://danube.sa/brochures"]]),
   ["العثيم","الأسبوعية وعروض الأركان","https://www.othaimmarkets.com/offers"],
   ["التميمي","اختر الفرع من المتجر","https://corp.tamimimarkets.com/Offers"],
   ["الوفاء","نشرات الهايبرماركت","https://alwafahyper.com/offers"],
   ["الدانوب","عروض الأونلاين","https://danube.sa/ar/departments/online-deals-2024"]];
  $("#flyers").innerHTML=links.map(([name,label,url])=>'<a href="'+url+'" target="_blank" rel="noopener noreferrer"><b>'+name+'</b><span>'+label+' ↗</span></a>').join("");
 }
 try{const last=localStorage.getItem("radar:region");if(last && Object.hasOwn(editions,last)||last==="other")zone.value=last}catch{}
 zone.onchange=()=>{try{localStorage.setItem("radar:region",zone.value)}catch{}renderLinks()};
 renderLinks();
 $("#moreShops").onclick=()=>{
  const el=$("#officialStoreOffers");el.parentElement.open=true;el.open=true;el.scrollIntoView();
 };
 const listKey="radar:shopping:v1";
 const doneKey=listKey+":done";
 let done=new Set(),remaining=false;
 try{const saved=JSON.parse(localStorage.getItem(doneKey));if(Array.isArray(saved))done=new Set(saved)}catch{}
 function saveDone(){try{localStorage.setItem(doneKey,JSON.stringify([...done]))}catch{}}
 let ran=false;
 function compare(){
  const lines=[...new Set(wanted.value.split(/[\n،,]+/).map(searchNorm).filter(Boolean))];
  if(!lines.length||lines.length>12||lines.some(q=>q.length>90)){
   result.textContent="أدخل من صنف واحد إلى ١٢ صنفًا، بحد أقصى ٩٠ حرفًا للصنف.";return;
  }
  done=new Set(lines.filter(q=>done.has(q)));saveDone();
  ran=true;
  const now=Date.now(), rows=products().filter(x=>channel(x)==="saudi"&&x.currency==="SAR"&&Number(x.currentPrice)>0&&
    Date.parse(x.verifiedAt)<=now+300000&&now-Date.parse(x.verifiedAt)<=43200000);
  const byStore=new Map(), picks=[];
  let index,covered=0;
  const cards=lines.map((q,i)=>{
   const words=searchWords(q), numbers=words.filter(w=>/\d/.test(w));
   const matches=productMatches(rows,words).filter(x=>{
    const tokens=searchWords(searchText(x));
    return (words.length===1&&retailId(q))||numbers.every(v=>tokens.includes(v));
   }).sort((a,b)=>a.currentPrice-b.currentPrice);
   const shops=new Set();
   for(const x of matches){
    const sk=merchantKey(x.sourceKey||x.store);
    if(shops.has(sk))continue;
    shops.add(sk);
    if(!byStore.has(sk))byStore.set(sk,{name:x.store,lines:[]});
    byStore.get(sk).lines.push(q);
   }
   if(matches.length)covered++;
   let suggest=false,shown=matches;
   if(!matches.length&&q.length>=4&&!numbers.length&&window.Fuse){
    index ||= new window.Fuse(rows.map(x=>({x,t:searchNorm(x.title)})),{keys:["t"],threshold:0.23,ignoreLocation:true});
    shown=index.search(q,{limit:2}).map(o=>o.item.x);suggest=!!shown.length;
   }
   const entries=shown.slice(0,3).map(x=>{
    const j=picks.push(x)-1;
    return '<div class="offerLine"><a href="'+esc(safeUrl(x.productUrl))+'" target="_blank" rel="noopener noreferrer">'+esc(x.title)+' ↗<small>'+esc(x.store)+' · '+money(x.currentPrice)+' · '+ago(x.verifiedAt)+'</small></a>'+
      (suggest?'':'<button data-pick="'+j+'">للسلّة</button>')+'</div>';
   }).join("");
   return '<section data-line="'+i+'"><label><input type="checkbox" data-done="'+i+'" '+(done.has(q)?'checked':'')+'> اشتريت '+esc(q)+'</label><details '+(i===0?'open':'')+'><summary>'+esc(q)+' · '+(matches.length?matches.length+' عرض من '+shops.size+' متجر':'لا تطابق حديث')+'</summary>'+
    (suggest?'<p>اقتراحات متشابهة في الكتابة فقط، لم تدخل في المقارنة.</p>':'')+entries+
    (!matches.length?'<button data-missing="'+i+'">راجع نشرات المنطقة</button>':'')+'</details></section>';
  });
  const lead=[...byStore.values()].sort((a,b)=>b.lines.length-a.lines.length)[0];
  result.innerHTML='<div class="coverage"><b>وجدنا '+covered+' من '+lines.length+' أصناف</b>'+
   (lead?'<p>الأكثر تغطية · '+esc(lead.name)+' ('+lead.lines.length+')<br>'+esc(lead.lines.join("، "))+'</p>':'')+'</div><div id="pickNote" role="status"></div>'+cards.join("");
  const toggle=document.createElement("button");
  result.querySelector(".coverage").append(toggle);
  function progress(){
    toggle.textContent=(remaining?"عرض الكل":"عرض المتبقي")+" · باقي "+(lines.length-done.size)+" من "+lines.length;
    result.querySelectorAll("[data-line]").forEach(el=>el.hidden=remaining&&done.has(lines[+el.dataset.line]));
  }
  toggle.onclick=()=>{remaining=!remaining;progress()};
  result.onchange=e=>{
    if(!e.target.hasAttribute("data-done"))return;
    const q=lines[+e.target.dataset.done];
    if(e.target.checked)done.add(q);else done.delete(q);
    saveDone();progress();
  };
  progress();
  result.onclick=e=>{
   if(e.target.hasAttribute("data-missing"))openTab("circulars");
   if(e.target.hasAttribute("data-pick")){
    const ok=window.addBasket(picks[Number(e.target.dataset.pick)]);
    e.target.textContent=ok?"أضيف ✓":"راجع السلّة";
    $("#pickNote").textContent=$("#basketBody [role=status]").textContent;
   }
  };
 }
 $("#matchList").onclick=()=>{try{if(wanted.value.length<=840)localStorage.setItem(listKey,wanted.value)}catch{}compare()};
 try{wanted.value=(localStorage.getItem(listKey)||"").slice(0,840)}catch{}
 wanted.oninput=()=>{ran=false;result.replaceChildren()};
 $("#clearList").onclick=()=>{done.clear();saveDone();remaining=false;wanted.value="";wanted.oninput();try{localStorage.removeItem(listKey)}catch{}};
 $("#scanList").onclick=()=>{
  wanted.value=$("#scanText").value.slice(0,840);wanted.oninput();panel("");openTab("radarList");box.scrollIntoView();wanted.focus();
 };
 return ()=>{if(ran&&!$("#radarList").hidden)compare()};
}
const refreshSaudiMarket=setupSaudiMarket();

const keyH="deals:hunts:1";
let goals=[];
try{goals=JSON.parse(localStorage.getItem(keyH)||"[]").filter(g=>typeof g.q==="string"&&Number.isFinite(g.cap)&&g.cap>0).slice(0,20)}catch{}
function persistGoals(){
 try{localStorage.setItem(keyH,JSON.stringify(goals));return true}catch{return false}
}
let alerts=false;
$("#notifyMe").onclick=async()=>{
 try{
  alerts="Notification" in window && await Notification.requestPermission()==="granted";
  if(alerts)localStorage.setItem(keyH+":push","yes");
 }catch{}
 $("#notifyNote").textContent=alerts?"مفعّلة عند ظهور تطابق جديد أثناء الاستخدام.":"إشعارات الجهاز غير متاحة. تابع النتائج هنا.";
};
try{alerts=localStorage.getItem(keyH+":push")==="yes"&&window.Notification?.permission==="granted"}catch{}
function checkGoals(){
 let count=0;
 $("#huntList").innerHTML=goals.map((g,i)=>{
  const words=searchWords(g.q);
  const hit=productMatches(products(),words).filter(x=>x.currency==="SAR"&&x.currentPrice>0&&x.currentPrice<=g.cap&&
   words.every(w=>!/[0-9]/.test(w)||searchWords(searchText(x)).includes(w))&&
   Date.now()-Date.parse(x.verifiedAt)>=0&&Date.now()-Date.parse(x.verifiedAt)<12*3600000).sort((a,b)=>a.currentPrice-b.currentPrice)[0];
  if(hit){
    count++;
    const tag=watchKey(hit)+":"+hit.currentPrice;
    if(alerts&&g.last!==tag&&navigator.serviceWorker){
      g.last=tag;persistGoals();
      navigator.serviceWorker.getRegistration().then(reg=>reg?.showNotification("عرض يطابق كلمات البحث",{body:hit.title+" • "+hit.currentPrice+" ر.س قبل الشحن",tag:g.q})).catch(()=>{g.last=null;persistGoals()});
    }
  }
  return '<div class="goal"><b>'+esc(g.q)+' • '+g.cap+' ر.س</b><p>'+(hit?'<a target="_blank" rel="noopener noreferrer" href="'+esc(safeUrl(hit.productUrl))+'">'+esc(hit.title)+' • '+money(hit.currentPrice)+'</a> قبل الشحن':'لا تطابق حديث خلال ١٢ ساعة')+'</p><button data-show="'+i+'">بحث</button> <button data-drop="'+i+'">حذف</button></div>';
 }).join("")||"أضف منتجًا وسعرًا من المساعد.";
 $("#hits").textContent=count?"("+count+")":"";
}
$("#hunt").onclick=()=>{
 const a=parseAsk(ask.value);
 if(!searchWords(a.q).length||!(a.cap>0)){answer.textContent="اكتب منتجًا وسعرًا مثل سماعة حتى ٢٠٠ ريال";return}
 if(a.constraints.length){answer.textContent="لا تتوفر بيانات مؤكدة لهذه الشروط: "+a.constraints.join("، ")+" . احذفها لحفظ هدف للسعر فقط.";return}
 if(goals.length>=20){answer.textContent="احذف هدفًا لإضافة آخر.";return}
 if(!goals.some(g=>g.q===a.q&&g.cap===a.cap))goals.push(a);
 if(!persistGoals()){answer.textContent="تعذّر حفظ الهدف على هذا الجهاز.";return}
 checkGoals();panel("hunts");
};
$("#huntList").onclick=e=>{
 const {show,drop}=e.target.dataset;
 if(show!==undefined){showQuery(goals[+show]);$(".controls").scrollIntoView()}
 if(drop!==undefined){goals.splice(+drop,1);persistGoals();checkGoals()}
};
$("#near").onclick=()=>{
 const msg=$("#nearResult");
 const branches=products().filter(x=>Number.isFinite(x.branch?.lat)&&Number.isFinite(x.branch?.lon)&&x.branch.inStock===true);
 if(!branches.length){msg.textContent="لا توجد إحداثيات فروع مرتبطة بمخزون هذه العروض. لم نطلب موقعك.";return}
 if(!navigator.geolocation){msg.textContent="تحديد الموقع غير متاح";return}
 navigator.geolocation.getCurrentPosition(({coords:c})=>{
 const rad=Math.PI/180;
 const near=branches.map(x=>[x,6371*Math.acos(Math.min(1,Math.max(-1,Math.sin(c.latitude*rad)*Math.sin(x.branch.lat*rad)+Math.cos(c.latitude*rad)*Math.cos(x.branch.lat*rad)*Math.cos((c.longitude-x.branch.lon)*rad))))]).filter(v=>v[1]<=10).sort((a,b)=>a[1]-b[1]);
 msg.innerHTML=near.slice(0,20).map(([x,d])=>'<a href="'+esc(safeUrl(x.productUrl))+'">'+esc(x.title)+' • '+d.toFixed(1)+' كم</a>').join("<br>")||"لا يوجد فرع ضمن ١٠ كم";
 },()=>msg.textContent="تعذّر تحديد الموقع.",{timeout:10000});
};
window.refreshRadar=()=>{refreshSaudiMarket();checkGoals();if(!$("#basketBody").hidden)window.refreshBasket()};
checkGoals();
setInterval(async()=>{
 if(document.hidden||!goals.length)return;
 await Promise.all([loadMainDeals(),loadOfferTiers()]);updateDealCounts();
},900000);

}
function insight(x,i){
  const a=x.priceStats?.d7,b=x.priceStats?.d30,p=Number(x.currentPrice);
  let report="لا تكفي القراءات لتقدير الاتجاه";
  if(a?.coveredDays>=5 && b?.coveredDays>=14 && b.mean>0 && a.mean>0 && b.samples>a.samples){
    const earlier=(b.mean*b.samples-a.mean*a.samples)/(b.samples-a.samples);
    if(earlier>0){
      const diff=Math.round(100*(a.mean/earlier-1));
      report="متوسط آخر أسبوع "+(Math.abs(diff)<2?"مستقر":(diff<0?"أقل":"أعلى")+" بـ "+Math.abs(diff)+"٪")+" مقارنة بالقراءات الأقدم ضمن ٣٠ يومًا. "+(diff<=-5?"قد يستمر الانخفاض، دون ضمان.":"لا توجد إشارة واضحة لهبوط قريب.");
    }
  }
  const caution=b?.median>0 && p>=b.median ? "السعر ليس أقل من وسيط الأسعار المرصودة." :
    x.evidenceGrade==="B"?"السعر السابق معلن فقط.":"راجع أيام التغطية في دليل الخصم.";
  return historyBars(x)+'<details class="trend"><summary>هل السعر مناسب؟</summary><p>'+caution+'</p><p>'+report+'</p></details>'+
   (x.currency==="SAR"?'<button class="chip" data-basket="'+i+'">＋ أضف لسلّتي</button>':"");
}
