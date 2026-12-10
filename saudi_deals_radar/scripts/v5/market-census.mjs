// Separate census from verified retail output; licensed exports may be imported in bulk.
import fs from "node:fs/promises";
import { createHash } from "node:crypto";
const clean=s=>String(s||"").trim().slice(0,160);
export function safeMerchantUrl(raw){
 try{const u=new URL(raw);if(u.protocol!=="https:"||u.username||u.password||u.port||!u.hostname.includes(".")||/^(?:\d+\.|localhost)|\.(?:local|internal|test)$/.test(u.hostname)||/^(?:www\.)?(?:instagram|facebook|tiktok|youtube|x|twitter|linkedin|google)\./.test(u.hostname))return null;u.hash="";u.search="";return u.href;}catch{return null;}
}
export const domainKey=url=>{try{return new URL(url).hostname.toLowerCase().replace(/^www\./,"")}catch{return ""}};
export function importMerchantRows(data,knownDomains=new Set()){
 if(!data||data.authorization!=="licensed_or_owner_supplied"||!clean(data.provider)||!safeMerchantUrl(data.licenseUrl)||!Array.isArray(data.rows))throw Error("Missing licensed export provenance");
 const seen=new Set([...knownDomains].map(x=>String(x).toLowerCase().replace(/^www\./,""))),out=[],rejected={invalid:0,duplicate:0,missingShippingEvidence:0};
 const sorted=[...data.rows].sort((a,b)=>Number(b?.scope==="SA")-Number(a?.scope==="SA"));
 for(const row of sorted){
  const url=safeMerchantUrl(row?.url),name=clean(row?.name),scope=row?.scope,category=clean(row?.category)||"unknown";
  if(!url||!name||!["SA","GLOBAL"].includes(scope)){rejected.invalid++;continue;}
  const domain=domainKey(url);
  if(scope==="GLOBAL"&&(!safeMerchantUrl(row.shippingEvidenceUrl)||domainKey(row.shippingEvidenceUrl)!==domain)){rejected.missingShippingEvidence++;continue;}
  if(seen.has(domain)){rejected.duplicate++;continue;}
  seen.add(domain);
  out.push({key:"bulk_"+createHash("sha256").update(domain).digest("hex").slice(0,20),nameAr:name,domain,origin:new URL(url).origin,saudiFulfillment:scope==="SA"?"local":"international_to_sa",priority:scope==="SA"?70:50,sourceRole:"merchant_direct",publishAllowed:false,countryScope:scope==="SA"?"SA":null,marketChannel:scope==="SA"?"saudi":"global",pages:[{kind:"catalog",url}],category,bulkProvider:clean(data.provider),shippingEvidenceUrl:scope==="GLOBAL"?row.shippingEvidenceUrl:null});
 }
 return {sources:out,rejected};
}
export async function loadMarketCensus(dir="data/sources"){
 const read=async file=>{try{return JSON.parse(await fs.readFile(dir+"/"+file,"utf8"))}catch(e){if(e.code==="ENOENT")return null;throw e}};
 const inventory=await read("market-census.json");
 const imports=await read("authorized-merchant-export.json");
 return {inventory,imports};
}
export function censusMetrics(inventory,sources,state){
 const count=(xs,key)=>xs.reduce((m,x)=>{const k=key(x)||"unknown";m[k]=(m[k]||0)+1;return m},{});
 const merchants=sources.filter(s=>s.sourceRole==="merchant_direct");
 const unique=[...new Map(merchants.map(s=>[String(s.domain||s.key).toLowerCase().replace(/^www\./,""),s])).values()];
 const verified=unique.filter(s=>/^VERIFIED_/.test(state[s.key]?.verification?.status||""));
 return {merchantDomains:unique.length,byMarket:count(unique,s=>s.marketChannel),byCategory:count(unique,s=>s.category),verifiedDomains:verified.length,verifiedByMarket:count(verified,s=>s.marketChannel),researchChannels:inventory?.channels?.length||0,channelsByAccess:count(inventory?.channels||[],c=>c.access),appsListed:inventory?.apps?.length||0,unresolvedMerchantNames:inventory?.unresolved?.length||0,bulkCandidates:unique.filter(s=>s.bulkProvider).length};
}
