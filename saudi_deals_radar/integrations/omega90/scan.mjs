import fs from "node:fs";

import {
  libraries,normalize,validProduct,
  exactComparisons,similarProducts
} from "./engine.mjs";

const catalog=JSON.parse(
  fs.readFileSync(process.argv[2],"utf8")
);

if(!Array.isArray(catalog.fields) ||
   !Array.isArray(catalog.items))
  throw Error("Invalid catalog format");

const rows=catalog.items.map(row=>
  Object.fromEntries(
    catalog.fields.map((key,i)=>[key,row[i]])
  )
);

const valid=rows.filter(validProduct);

if(rows.length && !valid.length)
  throw Error("Catalog mapping failed");

const groups=exactComparisons(valid);

const report={
  generatedAt:new Date().toISOString(),
  inputProducts:rows.length,
  validProducts:valid.length,
  rejectedProducts:rows.length-valid.length,
  stores:new Set(valid.map(x=>x.sourceKey)).size,
  exactComparisonGroups:groups.length,
  libraries:Object.fromEntries(
    Object.entries(libraries).map(([k,v])=>[
      k,Boolean(v)
    ])
  ),
  comparisonSample:groups.slice(0,20),
  approximateSearchSample:libraries.fuse
    ?similarProducts("ايفون",valid.map(x=>({
      ...x,
      normalizedTitle:normalize(x.title)
    })),10):[]
};

console.log(JSON.stringify(report,null,2));
