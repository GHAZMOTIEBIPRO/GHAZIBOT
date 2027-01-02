import {checkProjects,normalize} from "./public-projects.mjs";
import assert from "node:assert/strict";
const time=Date.UTC(2027,0,2);
const mock=async(url,opts)=>{
  assert.equal(opts.redirect,"manual");
  assert(!opts.headers.Authorization);
  if(url.includes("atomgit"))return Response.json({content:[{path_with_namespace:"app/barcode"}]});
  if(url.includes("gitlab"))return Response.json([{path_with_namespace:"lib/app",visibility:"public"},{path_with_namespace:"test/private",visibility:"private"}]);
  return Response.json({full_name:url.split("/repos/")[1],private:false});
};
const first=await checkProjects(null,time,mock);
assert.equal(first.sources.length,4);
assert(first.sources.every(s=>s.connected&&s.projects.length===1));
assert.throws(()=>normalize("gitee",{full_name:"another/other",private:false}));
assert.throws(()=>normalize("gitlab",[{path_with_namespace:"a/../b"}]));
assert.throws(()=>normalize("gitcode",{content:[{path_with_namespace:"javascript:evil//test"}]}));
assert.equal(await checkProjects(first,time+60000,()=>{throw Error()}),first);
const next=await checkProjects(first,time+86400000,async()=>new Response("",{status:429}));
assert(next.sources.every(s=>s.status===429&&!s.connected&&!s.projects.length&&s.lastSuccess===first.checkedAt));
assert.notEqual(next.index,first.index);

assert(next.sources.every(s=>s.cached.length===1));
let tries=0;
const retry=await checkProjects({...first,version:1,sources:first.sources.filter(x=>x.id!=="gitee")},time+1000,async (url,opts)=>{
  if(++tries===1)throw Error("timeout");
  return mock(url,opts);
});
assert.equal(tries,2);
assert(retry.sources.every(x=>x.connected));
