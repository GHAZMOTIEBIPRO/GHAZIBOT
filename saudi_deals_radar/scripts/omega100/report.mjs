import fs from "node:fs";

import {catalogQuality} from "./quality.mjs";

const file=process.argv[2];

if(!file) throw Error("Catalog required");

const data=JSON.parse(
  fs.readFileSync(file,"utf8")
);

const report=catalogQuality(data);

console.log(JSON.stringify(report,null,2));
