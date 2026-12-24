import MiniSearch from "minisearch";
import Fuse from "fuse.js";
import { XMLParser } from "fast-xml-parser";
import PQueue from "p-queue";
import pRetry from "p-retry";
import Ajv from "ajv";

export function normalize(value) {
  return String(value ?? "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0670\u0640]/g,"")
    .replace(/[أإآ]/g,"ا")
    .replace(/ى/g,"ي")
    .replace(/ة/g,"ه")
    .replace(/[٠-٩]/g,c=>"٠١٢٣٤٥٦٧٨٩".indexOf(c))
    .replace(/[^\p{L}\p{N}]+/gu," ")
    .trim();
}

const ajv = new Ajv({allErrors:true});

export const validProduct=ajv.compile({
  type:"object",
  required:["id","title","price","currency","url"],
  properties:{
    id:{type:"string",minLength:1},
    title:{type:"string",minLength:1},
    price:{type:"number",exclusiveMinimum:0},
    currency:{type:"string",pattern:"^[A-Z]{3}$"},
    url:{type:"string",pattern:"^https?://"}
  }
});

export function createSearch(products) {
  const unique=new Map();

  for(const p of products) {
    if(validProduct(p)) unique.set(p.id,p);
  }

  const rows=[...unique.values()].map(p=>({
    ...p,
    searchText:normalize([
      p.title,p.brand,p.store,p.category
    ].join(" "))
  }));

  const index=new MiniSearch({
    fields:["searchText"],
    storeFields:[
      "title","price","currency","store",
      "url","brand","category"
    ],
    searchOptions:{prefix:true,fuzzy:0.2}
  });

  index.addAll(rows);

  return {
    size:rows.length,

    search(query,limit=30) {
      const q=normalize(query);
      if(!q) return [];
      return index.search(q)
        .slice(0,Math.min(100,limit));
    },

    suggestions(query,candidates) {
      const safe=candidates.slice(0,2000);
      const fuse=new Fuse(safe,{
        keys:["searchText"],
        threshold:0.25,
        includeScore:true
      });

      return fuse.search(normalize(query),{
        limit:10
      });
    }
  };
}

export function readSitemap(xml) {
  if(typeof xml!=="string")
    throw Error("XML required");

  if(Buffer.byteLength(xml)>5*1024*1024)
    throw Error("XML size limit");

  if(/<!DOCTYPE|<!ENTITY/i.test(xml))
    throw Error("Unsafe XML");

  const parser=new XMLParser({
    ignoreAttributes:true,
    processEntities:false,
    parseTagValue:false
  });

  const data=parser.parse(xml);

  const items=[
    data.urlset?.url,
    data.sitemapindex?.sitemap
  ].flatMap(v=>v ? [v].flat() : []);

  return [...new Set(
    items.map(x=>String(x.loc??"").trim())
      .filter(x=>/^https?:\/\//i.test(x))
  )].slice(0,50000);
}

export const queue=new PQueue({
  concurrency:3,
  intervalCap:6,
  interval:1000
});

export function schedule(task) {
  return queue.add(()=>pRetry(task,{
    retries:2,
    minTimeout:500,
    maxTimeout:3000,
    randomize:true,
    shouldRetry:({error})=>
      [500,502,503,504].includes(error.status)
  }));
}
