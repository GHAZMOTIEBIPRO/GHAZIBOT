// Saudi Tawfeer public CC-BY 4.0 JSON feeds. Provider claims are not our checkout tests.
import { createHash } from "node:crypto";
import { safeMerchantUrl,domainKey } from "./market-census.mjs";
const HOST="sauditawfeer.com", BASE="https://sauditawfeer.com/feeds/", HOUR=3600000;
const text=(v,n=220)=>String(v||"").trim().slice(0,n);
const sourcePage=(v)=>{try{const u=new URL(v);return u.protocol==="https:"&&u.hostname===HOST&&!u.username&&!u.password&&!u.port&&/^\/(?:en\/)?(?:stores|c)\//.test(u.pathname)?u.href:null}catch{return null}};
const day=(v)=>{if(typeof v!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(v))return NaN;const d=Date.parse(v+"T00:00:00+03:00");return Number.isFinite(d)&&new Date(d+3*HOUR).toISOString().slice(0,10)===v?d:NaN};
const freshFeed=(data,now)=>data?.licence==="CC-BY-4.0"&&Number.isFinite(Date.parse(data.built))&&Date.parse(data.built)<=now+300000&&now-Date.parse(data.built)<=7*24*HOUR;
export function tawfeerStores(data,knownDomains,now){
 if(!freshFeed(data,now)||data.country!=="SA"||!Array.isArray(data.stores))return [];
 const seen=new Set([...knownDomains].map(x=>String(x).toLowerCase().replace(/^www\./,""))),out=[];
 for(const r of data.stores.slice(0,2000)){
  const url=safeMerchantUrl(r.official_site),domain=domainKey(url),name=text(r.name?.ar||r.name?.en,120),sourceUrl=sourcePage(r.page?.ar||r.page?.en);
  if(!url||!domain||!name||!sourceUrl||seen.has(domain))continue;seen.add(domain);
  out.push({key:"tawfeer_"+createHash("sha256").update(domain).digest("hex").slice(0,20),nameAr:name,domain,origin:new URL(url).origin,saudiFulfillment:"unknown",priority:65,sourceRole:"merchant_direct",publishAllowed:false,countryScope:null,marketChannel:"saudi",pages:[{kind:"catalog",url}],category:text(r.section?.name?.ar||r.section?.id,80)||"unknown",bulkProvider:"Saudi Tawfeer",sourceUrl,sourceLicense:"CC-BY-4.0"});
 }
 return out;
}
export function tawfeerCoupons(data,now){
 if(!freshFeed(data,now)||!Array.isArray(data.coupons))return [];
 const out=new Map();
 for(const r of data.coupons.slice(0,5000)){
  const code=r.code,store=text(r.store_name?.ar||r.store_name?.en,120),sourceUrl=sourcePage(r.page?.ar||r.page?.en),t=day(r.test?.last_tested),end=r.ends==null?null:day(r.ends);
  if(typeof code!=="string"||!/^[A-Za-z0-9][A-Za-z0-9_-]{2,19}$/.test(code)||!store||!sourceUrl||r.currency!=="SAR"||r.test?.result!=="discount_applied"||r.test?.needs_retest!==false||!Number.isFinite(t)||t>now||now-t>48*HOUR||end!==null&&(!Number.isFinite(end)||now>=end+24*HOUR))continue;
  const pct=typeof r.percent==="number"&&r.percent>0&&r.percent<=90?r.percent:null,amt=typeof r.amount==="number"&&r.amount>0?r.amount:null;
  const id="tawfeer:"+text(r.store,80)+":"+code.toUpperCase();if(out.has(id))continue;
  out.set(id,{id,code,sourceKey:"tawfeer:"+text(r.store,80),store,sourceUrl,provider:"Saudi Tawfeer",sourceLicense:"CC-BY-4.0",status:"third_party_tested",statusAr:"سعودي توفير: أفاد بنجاح اختبار الكود — لم نختبره نحن",discountType:pct!==null?"percent":amt!==null?"amount":"unspecified",discountValue:pct??amt,currency:"SAR",minOrder:typeof r.min_order==="number"&&r.min_order>0?r.min_order:null,maxDiscount:typeof r.max_discount==="number"&&r.max_discount>0?r.max_discount:null,newCustomersOnly:r.fits==="first_order"||null,expiryText:r.ends||null,evidenceText:text(r.offer?.ar||r.offer?.en,180),terms:Array.isArray(r.terms)?r.terms.map(x=>text(x?.ar||x?.en,180)).filter(Boolean).slice(0,5):[],firstSeen:new Date(t).toISOString(),lastVerified:new Date(t).toISOString(),providerTestDate:r.test.last_tested});
 }
 return [...out.values()];
}
export function validExternalCoupon(c,now){
 const t=day(c?.providerTestDate),end=c?.expiryText==null?null:day(c.expiryText);
 return c?.status==="third_party_tested"&&c.provider==="Saudi Tawfeer"&&c.sourceLicense==="CC-BY-4.0"&&!!sourcePage(c.sourceUrl)&&Number.isFinite(t)&&Date.parse(c.lastVerified)===t&&t<=now&&now-t<=48*HOUR&&(end===null||Number.isFinite(end)&&now<end+24*HOUR);
}
export async function fetchTawfeer(client,state,now){
 const errors=[];
 for(const key of ["stores","coupons"]){
  try{const r=await client.getJson(BASE+key+".json");if(r.kind==="ok"&&freshFeed(r.json,now)&&Array.isArray(r.json[key]))state[key]=r.json;else errors.push(key+":"+r.kind);}
  catch(e){errors.push(key+":"+String(e).slice(0,100))}
 }
 return {stores:state.stores,coupons:state.coupons,errors};
}
