// Phase 1: content-addressed, bounded catalog shards alongside legacy catalog.json.
// Flat paths keep existing snapshot publisher and rollback semantics intact.
import { createHash } from "node:crypto";
export const SHARD_MAX_BYTES = 2 * 1024 * 1024;
export const SHARD_MAX_ROWS = 2000;
const digest = text => createHash("sha256").update(text,"utf8").digest("hex");
function barcodeKeys(batch,fields){
  const pos=fields.indexOf("matchKey"), keys=new Set();
  for(const [,row] of batch){
    const value=/^gtin:(\d{8}|\d{12,14})(?:\||$)/.exec(row[pos])?.[1];
    if(value) keys.add(value.padStart(14,"0"));
  }
  return [...keys].sort();
}
export function buildCatalogShards(catalog, {maxBytes=SHARD_MAX_BYTES,maxRows=SHARD_MAX_ROWS}={}) {
  if (!Array.isArray(catalog.items) || !Array.isArray(catalog.fields) || !catalog.fields.includes("category") || !Number.isInteger(maxRows) || maxRows<1 || !Number.isInteger(maxBytes) || maxBytes<128) throw Error("invalid catalog shard input");
  if (new Set(catalog.fields).size !== catalog.fields.length)
    throw Error("duplicate catalog fields");

  if (!catalog.items.every(row =>
    Array.isArray(row) &&
    row.length === catalog.fields.length
  )) throw Error("invalid catalog row shape");

  const byCategory=new Map(), files=new Map(), shards=[];
  const catIndex=catalog.fields.indexOf("category");
  for (const [index,row] of catalog.items.entries()) {
    const cat=String(row[catIndex] || "منوع");
    if (!byCategory.has(cat)) byCategory.set(cat,[]);
    byCategory.get(cat).push([index,row]);
  }
  for (const [category,entries] of byCategory) {
    let batch=[], bytes=2;
    const flush=()=>{
      if (!batch.length) return;
      const body=JSON.stringify(batch), hash=digest(body), name="catalog-shard-"+hash+".json";
      if(Buffer.byteLength(body)>maxBytes) throw Error("catalog shard exceeds byte limit");
      files.set(name,body);
      shards.push({category,file:name,sha256:hash,bytes:Buffer.byteLength(body),rows:batch.length,gtins:barcodeKeys(batch,catalog.fields)});
      batch=[];bytes=2;
    };
    for(const entry of entries){
      const size=Buffer.byteLength(JSON.stringify(entry));
      if(size+2>maxBytes) throw Error("catalog row exceeds shard byte limit");
      if(batch.length && (batch.length>=maxRows || bytes+size+1>maxBytes)) flush();
      bytes+=size+(batch.length?1:0);batch.push(entry);
    }
    flush();
  }
  return {files,manifest:{version:1,engine:catalog.engine,generatedAt:catalog.generatedAt,dataAsOf:catalog.dataAsOf,fields:catalog.fields,totalRows:catalog.items.length,shards}};
}
export function verifyCatalogShards(catalog, manifest, readFile) {
  if(manifest.version!==1 || manifest.engine!==catalog.engine || manifest.generatedAt!==catalog.generatedAt || manifest.dataAsOf!==catalog.dataAsOf || JSON.stringify(manifest.fields)!==JSON.stringify(catalog.fields) || manifest.totalRows!==catalog.items.length || !Array.isArray(manifest.shards)) throw Error("catalog manifest mismatch");
  const catIndex=catalog.fields.indexOf("category"), seen=new Set(), names=new Set();
  for(const s of manifest.shards){
    if(!/^catalog-shard-[a-f0-9]{64}\.json$/.test(s.file) || s.file!=="catalog-shard-"+s.sha256+".json" || names.has(s.file)) throw Error("invalid shard filename");
    names.add(s.file);
    const body=readFile(s.file);
    if(Buffer.byteLength(body)!==s.bytes || s.bytes>SHARD_MAX_BYTES || digest(body)!==s.sha256) throw Error("catalog shard digest/size mismatch");
    const rows=JSON.parse(body);
    if(!Array.isArray(rows)||!rows.length||rows.length!==s.rows||rows.length>SHARD_MAX_ROWS) throw Error("catalog shard row count mismatch");
    if(s.gtins!==undefined && JSON.stringify(s.gtins)!==JSON.stringify(barcodeKeys(rows,catalog.fields))) throw Error("catalog barcode index mismatch");
    for(const entry of rows){
      if(!Array.isArray(entry)||entry.length!==2) throw Error("invalid shard entry");
      const [i,row]=entry;
      if(!Number.isInteger(i)||i<0||i>=catalog.items.length||seen.has(i)||JSON.stringify(row)!==JSON.stringify(catalog.items[i])||String(row[catIndex]||"منوع")!==s.category) throw Error("catalog shard row mismatch");
      seen.add(i);
    }
  }
  if(seen.size!==catalog.items.length) throw Error("catalog shards incomplete");
  return {rows:seen.size,shards:names.size};
}
