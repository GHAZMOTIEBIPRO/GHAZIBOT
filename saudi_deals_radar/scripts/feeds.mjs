import {comparisonPairs} from './omega200/comparisons.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {setImmediate as tick} from 'node:timers/promises';

const source=fs.readFileSync(new URL('../public/app.js',import.meta.url),'utf8');
const item={title:'عطر فاخر',category:'منوع',currentPrice:40,previousPrice:100,store:'متجر',currency:'SAR',discountPercent:60,evidenceGrade:'B',productUrl:'https://example.org/a'};
const deals=process.argv[2]?JSON.parse(fs.readFileSync(process.argv[2])).deals:[item];
for(const slow of ['deals.json','offers.json']){
 const nodes=new Map();
 function find(id){
   if(!nodes.has(id)) nodes.set(id,{value:id==='#band'?'all':'',addEventListener(){},replaceChildren(){this.html=''},insertAdjacentHTML(_,html){this.html+=html},classList:{toggle(){}}});
   return nodes.get(id);
 }
 const document={querySelector:find,getElementById:find,querySelectorAll:()=>[],addEventListener(){}};
 const calls=[];
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 async function fetch(url){
   const file=url.split('/').pop();
   calls.push(file);
   if(file===slow) await gate;
   return {ok:true,json:async()=>({generatedAt:new Date().toISOString(),deals,offers:[{...item,discountPercent:25,productUrl:'https://example.org/b'}],coupons:[]})};
 }
 const ctx=vm.createContext({document,fetch,URL,AbortController,setTimeout,clearTimeout,location:{pathname:'/'},console});
 const run=vm.runInContext('(async()=>{'+source+'\nreturn {productMatches,indexCodes,codeHtml,codesFor,group:omegaCompareGroups,rows:()=>modeRows(),cat:x=>omegaCategory(x.title,x.category),filter:c=>{category=c;return filteredRows()}}})()',ctx);
 await tick();
 const early=calls.slice().sort();
 release();
 const app=await run;
 await tick();
 console.log(slow,early,find('#allCount').textContent);
 assert.deepEqual(early,['coupons.json','deals.json','offers.json','ops-status.json']);
 assert.equal(find('#allCount').textContent,(deals.length+1)+' عرض');
 assert.ok(find('#grid').html.includes('<article'));
 const seenAt=Math.floor(Date.now()/60000);
 const offers=['mamas_papas_sa','cand_en_mamasandpapas_com_sa','independent'].map((sourceKey,i)=>({
   sourceKey,seenAt,matchKey:'same-model',price:100-i,currency:'SAR'
 }));
 const fields=Object.keys(offers[0]);
 const index=Object.fromEntries(fields.map((f,i)=>[f,i]));
 for(const n of [2,3]){
   const sample=offers.slice(0,n);
   assert.equal(app.group(sample)[0].length,n-1);
   assert.equal(comparisonPairs(sample.map(o=>fields.map(f=>o[f])),index).length,n-2);
 }
 const now=new Date().toISOString();
 const storeItem={...item,sourceKey:"tawfeer_005a7b98ece18280149a",store:"جو سبورت"};
 const coupon={code:"DEMO",sourceKey:"tawfeer:gosport",store:storeItem.store,provider:"Saudi Tawfeer",sourceUrl:"https://sauditawfeer.com/stores/gosport/",status:"third_party_tested",lastVerified:now};
 app.indexCodes([coupon,coupon,{...coupon,code:"OLD",lastVerified:"2000-01-01"}]);
 assert.equal(app.codesFor(storeItem).length,1);
 assert.equal(app.codesFor({...storeItem,sourceKey:"other"}).length,0);
 assert.equal(app.codesFor({...storeItem,store:"other"}).length,0);
 assert.ok(app.codeHtml(storeItem).includes("DEMO"));
 assert.ok(app.codeHtml(storeItem).includes("sauditawfeer.com"));
 assert.equal(app.productMatches([item],["perfume"]).length,1);
 assert.equal(app.productMatches([{title:"iPhone 16"}],["ايفون","15"]).length,0);
 assert.equal(app.productMatches([{title:"iPhone 16"}],["ايفون","16"]).length,1);
 assert.equal(app.cat({title:"مشبك شعر",category:"منوع"}),"شنط وإكسسوارات");
 const cats=new Set(app.rows().map(app.cat));
 for(const cat of cats){
   assert.ok(find('#categoryChips').innerHTML.includes('data-category="'+cat+'"'),cat);
   assert.ok(app.filter(cat).length,cat);
 }
 console.log('categories',cats.size,'reclassified',app.rows().filter(x=>app.cat(x)!==x.category).length);
}
