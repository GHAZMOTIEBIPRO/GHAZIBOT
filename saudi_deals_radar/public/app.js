const $ = s => document.querySelector(s);
const TZ = "Asia/Riyadh";
// The engine publishes to the deals-radar-data branch (raw GitHub serves it with CORS *, ~5 min cache).
const LIVE_DATA = "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/deals-radar-data/";
const DATA_BASES = [...new Set([globalThis.RADAR_DATA_BASE, LIVE_DATA, "./data/"].filter(Boolean))];
let all = [], offersAll = [], section = "main", mode = "saudi", store = "الكل", category = "الكل", seasonalOnly = false;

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
  if (!searchCache.has(x)) searchCache.set(x,searchNorm([x.title,x.store,x.brand,omegaCategory(x.title,x.category)].filter(Boolean).join(" ")));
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
      for (let i = 0; i < 2 && q.index < q.rows.length; i++) {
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
function productMatches(rows,words){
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
  const unique = omegaUnique(omegaSearch(rows,words));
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
  $("#grid").insertAdjacentHTML("beforeend", rows.map((x,i) => `<article class="card"><div class="img">${imageMarkup(x)}</div><div class="body"><div class="topline"><span class="store">${esc(x.store)}</span>${x.seasonal ? `<span class="season-tag">${esc(x.seasonalLabel || "عرض موسمي")}</span>` : ""}</div><div class="title">${esc(x.title)}</div><div class="category">${esc(omegaCategory(x.title, x.category))}${x.brand ? ` • ${esc(x.brand)}` : ""}</div><div class="price"><span class="now">${money(x.currentPrice, x.currency)}</span><span class="old">${money(x.previousPrice, x.currency)}</span><span class="discount">−${Number(x.discountPercent)}%</span></div><div class="meta"><span class="badge">توفير ${money(x.savings, x.currency)}</span>${unitBadge(x)}${x.lowestSinceMonitoring ? `<span class="badge good">أقل سعر مرصود</span>` : ""}${x.condition && x.condition !== "new" ? `<span class="badge">${esc(CONDITION_AR[x.condition] || x.condition)}</span>` : ""}<span class="badge">✓ متوفر</span><span class="badge">${ago(x.verifiedAt)}</span>${evidence(x)}</div><div data-code-slot="${renderedCount+i}">${codeHtml(x)}</div>${watchButton(x)}<a class="buy" href="${esc(safeUrl(x.productUrl))}" target="_blank" rel="noopener noreferrer">فتح العرض في المتجر</a></div></article>`).join(""));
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
function renderOps(o) {
  if (!o?.metrics) { $("#opsBody").textContent = "لا تتوفر بيانات تشغيل بعد."; return; }
  const m = o.metrics, row = (k, v) => `<div><dt>${k}</dt><dd>${esc(v ?? "—")}</dd></div>`; // every value escaped
  const reasons = (o.rejectionReasons || []).slice(0, 8).map(r => `<li>${esc(r.labelAr)}: ${num(r.count)}</li>`).join("");
  // never "running" unless the last successful scan is fresh and the engine reported itself operational
  const lastOkH = (Date.now() - Date.parse(m.LAST_SUCCESSFUL_SCAN)) / 3600000;
  const healthy = /^OPERATIONAL/.test(m.SYSTEM_STATUS || ""); // OPERATIONAL_IDLE = nothing was due this tick
  const engineState = Number.isFinite(lastOkH) && lastOkH >= 0 && lastOkH <= 3 && healthy ? "يعمل — آخر فحص ناجح حديث" : Number.isFinite(lastOkH) ? `غير متحقق — آخر فحص ناجح منذ ${Math.round(lastOkH)} ساعة` : "متوقف أو لم يعمل بعد";
  $("#opsBody").innerHTML = `${opsSummary(o, row)}<p class="engine-state ${lastOkH <= 3 && healthy ? "ok" : "warn"}">حالة المحرك: ${esc(engineState)}</p><dl class="opsgrid">${row("آخر فحص ناجح", when(m.LAST_SUCCESSFUL_SCAN))}${row("الفحص القادم", when(m.NEXT_SCHEDULED_SCAN))}${row("المصادر المسجلة", m.SOURCES_DISCOVERED)}${row("مصادر متصلة (7 أيام)", m.SOURCES_CONNECTED)}${row("مصادر تعمل", m.SOURCES_WORKING)}${row("مصادر تنتج عروضًا", m.SOURCES_PRODUCING_DEALS)}${row("مصادر محجوبة", m.SOURCES_BLOCKED)}${row("منتجات فُحصت في آخر دورة", m.PRODUCTS_EXTRACTED)}${row("منتجات مرفوضة", m.PRODUCTS_REJECTED)}${row("عروض مؤهلة منشورة", m.LIVE_VERIFIED_DEALS)}${row("وحدات في ذاكرة الأسعار", m.PRICE_HISTORY_UNITS)}${row("نسبة أخطاء الطلبات", m.ERROR_RATE != null ? m.ERROR_RATE + "%" : "—")}${row("متاجر متحققة محليًا", m.STORES_VERIFIED_LOCAL)}${row("متاجر عالمية بواجهة سعودية", m.STORES_VERIFIED_INTERNATIONAL)}${row("متاجر مكتشفة آليًا", m.AUTO_DISCOVERED_POOL)}${row("متاجر آلية متحققة", m.AUTO_VERIFIED_STORES)}${row("أكواد معلنة من المتاجر", m.COUPONS_ANNOUNCED)}${row("أكواد أفاد مصدر خارجي بنجاح اختبارها", m.COUPONS_EXTERNAL_TEST_REPORTED)}${row("نطاقات تجارية فريدة",m.MARKET_CENSUS?.merchantDomains)}${row("منتجات في قاعدة المقارنة", m.CATALOG_ITEMS)}${row("متاجر في قاعدة المقارنة", m.CATALOG_STORES)}${row("مجموعات مطابقة عبر المتاجر", m.CATALOG_EXACT_MULTI_STORE_GROUPS)}${row("عروض غير مصنفة", m.DEALS_UNCLASSIFIED)}${row("صفحات أدلة المتاجر في آخر دورة", m.DISCOVERY_THIS_RUN?.directoryPages)}${row("متاجر جديدة من الأدلة", m.DISCOVERY_THIS_RUN?.directoryNew)}${row("صفحات أدلة بانتظار الفحص", m.DISCOVERY_THIS_RUN?.directoryQueue)}${row("عينة المدقق (مؤكد/مُزال)", m.AUDIT ? `${m.AUDIT.confirmed}/${m.AUDIT.removed + m.AUDIT.expired}` : "—")}${row("مواسم نشطة", (Array.isArray(m.ACTIVE_SEASONS) ? m.ACTIVE_SEASONS.map(String) : []).join("، ") || "لا يوجد")}${row("عمر البيانات", Number.isFinite(lastOkH) ? (lastOkH < 1 ? `${Math.max(0, Math.round(lastOkH * 60))} دقيقة` : `${Math.round(lastOkH)} ساعة`) : "—")}${row("دورات ناجحة مسجلة (آخر 60)", m.SUCCESSFUL_RUNS_RECORDED)}${row("مدة آخر دورة", Number.isFinite(m.RUN_DURATION_MS) ? `${Math.round(m.RUN_DURATION_MS / 60000)} دقيقة` : "—")}${row("طلبات HTTP في آخر دورة", m.HTTP_REQUESTS)}${row("منتجات متاحة في آخر دورة", m.PRODUCTS_IN_STOCK)}${row("عروض الدرجة A / B", m.DEALS_GRADE_A != null ? `${num(m.DEALS_GRADE_A)} / ${num(m.DEALS_GRADE_B)}` : "—")}${row("نقاط التاريخ السعري", m.PRICE_HISTORY_POINTS)}</dl>${dist("توزيع العروض حسب الفئة", m.DEALS_BY_CATEGORY)}${dist("توزيع العروض حسب المتجر", m.DEALS_BY_STORE)}${reasons ? `<p>أسباب الرفض في آخر دورة:</p><ul class="reasons">${reasons}</ul>` : ""}<p class="note">كل الأرقام مأخوذة من نتيجة التشغيل الفعلية، دون أرقام تجميلية. الدورات الفاشلة وسجلاتها: <a href="https://github.com/GHAZMOTIEBIPRO/GHAZIBOT/actions/workflows/saudi-deals-radar.yml" rel="noopener" target="_blank">سجل التشغيل على GitHub</a>.</p>`;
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
  $("#mainCount").textContent = `${all.length} عرض • القسم الأساسي`;
  $("#allCount").textContent = `${all.length + offersAll.length} عرض`;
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
      const target=button.dataset.omegaNav;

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
