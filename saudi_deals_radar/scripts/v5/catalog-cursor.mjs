// Incremental public catalogue exploration, using the existing polite client.
export async function rotatingCatalogPage({client,urlFor,state,key,pageSize,read,convert}) {
 const page=Math.max(1,Math.min(100000,Math.floor(Number(state?.[key])||1)));
 const url=urlFor(page),r=await client.getJson(url),trace=[{url,kind:r.kind,status:r.status}];
 const list=read(r.json);
 if(r.kind!=="ok"||!Array.isArray(list)) return {observations:[],trace,statePatch:{[key]:r.status===404&&page>1?1:page}};
 return {observations:convert(list),trace,statePatch:{[key]:list.length<pageSize?1:page+1}};
}

// Walk public sale pages incrementally rather than repeating the first pages forever.
// The caller supplies its existing per-run request and observation budgets.
export async function scanSalePages({client,startPage=1,startOffset=0,pageSize,maxPages=1,maxObservations=Infinity,urlFor,read,convert}) {
 let page=Math.max(1,Math.min(100000,Math.floor(Number(startPage)||1)));
 let offset=Math.max(0,Math.floor(Number(startOffset)||0));
 const observations=[],trace=[],rejected={};
 for(let i=0;i<maxPages&&observations.length<maxObservations;i++){
  const url=urlFor(page),r=await client.getJson(url);
  trace.push({url,kind:r.kind,status:r.status});
  if(r.kind!=="ok"){if(page>1&&(r.status===400||r.status===404)){page=1;offset=0;}break;}
  const list=read(r.json);
  if(!Array.isArray(list))break;
  if(list.length===0){page=1;offset=0;break;}
  const result=convert(list);
  // Preserve the unprocessed tail of a fetched page rather than advancing past it.
  const rows=result.observations;
  if(offset>=rows.length)offset=0;
  const end=Math.min(rows.length,offset+Math.max(0,maxObservations-observations.length));
  observations.push(...rows.slice(offset,end));
  for(const [k,v] of Object.entries(result.rejected||{}))rejected[k]=(rejected[k]||0)+v;
  if(end<rows.length){offset=end;break;}
  offset=0;
  if(list.length<pageSize||page>=100000){page=1;break;}
  page++;
 }
 return {observations,trace,rejected,nextPage:page,nextOffset:offset};
}
