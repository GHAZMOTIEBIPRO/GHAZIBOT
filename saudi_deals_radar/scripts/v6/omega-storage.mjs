import {createHash} from "node:crypto";

export function shardOffers(rows,maxBytes=4*1024*1024){
  const shards=[],oversized=[];
  let batch=[],bytes=2;
  function flush(){
    if(!batch.length)return;
    const body=JSON.stringify(batch);
    shards.push({
      body,
      count:batch.length,
      bytes:Buffer.byteLength(body),
      sha256:createHash("sha256").update(body).digest("hex")
    });
    batch=[];bytes=2;
  }
  for(const row of rows){
    const n=Buffer.byteLength(JSON.stringify(row));
    if(n+2>maxBytes){
      oversized.push(row);
      continue;
    }
    if(bytes+n+(batch.length?1:0)>maxBytes)flush();
    bytes+=n+(batch.length?1:0);
    batch.push(row);
  }
  flush();
  return {shards,oversized,
    retained:shards.reduce((n,s)=>n+s.count,0)};
}
