// Incremental public catalogue exploration, using the existing polite client.
export async function rotatingCatalogPage({client,urlFor,state,key,pageSize,read,convert}) {
 const page=Math.max(1,Math.min(100000,Math.floor(Number(state?.[key])||1)));
 const url=urlFor(page),r=await client.getJson(url),trace=[{url,kind:r.kind,status:r.status}];
 const list=read(r.json);
 if(r.kind!=="ok"||!Array.isArray(list)) return {observations:[],trace,statePatch:{[key]:r.status===404&&page>1?1:page}};
 return {observations:convert(list),trace,statePatch:{[key]:list.length<pageSize?1:page+1}};
}
