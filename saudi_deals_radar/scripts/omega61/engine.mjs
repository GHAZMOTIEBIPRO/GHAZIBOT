import { Parser } from "htmlparser2";
import MiniSearch from "minisearch";
import Fuse from "fuse.js";
import PQueue from "p-queue";
import pRetry from "p-retry";
import { XMLParser } from "fast-xml-parser";
import Ajv from "ajv";

export function normalizeArabic(value) {
  return String(value ?? "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0640]/g,"")
    .replace(/[أإآ]/g,"ا")
    .replace(/ة/g,"ه")
    .replace(/ى/g,"ي")
    .replace(/[^\p{L}\p{N}\s]/gu," ")
    .replace(/\s+/g," ")
    .trim();
}

export function extractProducts(html) {
  if (typeof html !== "string") return [];
  if (html.length > 5000000) return [];

  const products = [];
  let active = false;
  let buffer = "";

  function visit(root) {
    const stack = [root];
    let count = 0;

    while (stack.length && count++ < 20000) {
      const value = stack.pop();

      if (!value || typeof value !== "object")
        continue;

      if ([value["@type"]].flat().includes("Product"))
        products.push(value);

      for (const child of Object.values(value)) {
        if (child && typeof child === "object")
          stack.push(child);
      }
    }
  }

  const parser = new Parser({
    onopentag(name, attrs) {
      if (name === "script") {
        active = attrs.type === "application/ld+json";
        buffer = "";
      }
    },

    ontext(text) {
      if (active && buffer.length < 1000000)
        buffer += text;
    },

    onclosetag(name) {
      if (name === "script" && active) {
        try {
          visit(JSON.parse(buffer));
        } catch {}

        active = false;
        buffer = "";
      }
    }
  });

  parser.end(html);
  return products;
}

export function buildSearch(rows) {
  const index = new MiniSearch({
    fields: ["title","category","store"],
    storeFields: ["title","category","store"],
    processTerm: normalizeArabic
  });

  index.addAll(rows.map((r,i)=>({...r,id:i})));
  return index;
}

export function candidateMatches(title,rows) {
  return new Fuse(
    rows.map(r=>({
      ...r,
      normalized:normalizeArabic(r.title)
    })),
    {
      keys:["normalized"],
      threshold:0.18,
      includeScore:true
    }
  ).search(normalizeArabic(title));
}

export function sitemapLinks(xml) {
  if (typeof xml !== "string" ||
      xml.length > 5000000 ||
      /<!DOCTYPE|<!ENTITY/i.test(xml))
    return [];

  const doc = new XMLParser({
    processEntities:false
  }).parse(xml);

  return [doc.urlset?.url ??
    doc.sitemapindex?.sitemap ?? []]
    .flat()
    .map(x=>x.loc)
    .filter(x=>typeof x==="string")
    .filter(x=>/^https:\/\//i.test(x));
}

export const queue = new PQueue({
  concurrency:2,
  interval:1000,
  intervalCap:2
});

export async function retryTransient(task) {
  return pRetry(task,{
    retries:2,
    minTimeout:1000,
    maxTimeout:8000,
    randomize:true,
    shouldRetry:({error})=>
      [500,502,503,504].includes(error.status)
      || ["ETIMEDOUT","ECONNRESET"].includes(error.code)
  });
}

const ajv = new Ajv();

export const validateOffer = ajv.compile({
  type:"object",
  required:[
    "title","currentPrice",
    "previousPrice","currency"
  ],
  properties:{
    title:{type:"string",minLength:3},
    currentPrice:{
      type:"number",exclusiveMinimum:0
    },
    previousPrice:{
      type:"number",exclusiveMinimum:0
    },
    currency:{const:"SAR"}
  }
});

export function validDiscount(row) {
  return validateOffer(row)
    && row.previousPrice > row.currentPrice;
}
