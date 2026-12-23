import fs from "node:fs";
import {createSearch,validProduct} from "./engine.mjs";

const path=process.argv[2];

if(!path) throw Error("Catalog path required");

const catalog=JSON.parse(fs.readFileSync(path,"utf8"));

if(!Array.isArray(catalog.fields) ||
   !Array.isArray(catalog.items))
  throw Error("Invalid catalog");

const products=catalog.items.map(row=>
  Object.fromEntries(
    catalog.fields.map((field,i)=>[field,row[i]])
  )
);

const valid=products.filter(validProduct);
const index=createSearch(valid);

console.log(JSON.stringify({
  input:products.length,
  valid:valid.length,
  rejected:products.length-valid.length,
  indexed:index.size,
  query:process.argv[3]||"ايفون",
  results:index.search(process.argv[3]||"ايفون",10)
},null,2));
