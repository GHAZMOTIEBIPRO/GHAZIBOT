import {execFileSync} from "node:child_process";
import {writeFileSync} from "node:fs";
import {normalizeArabic} from "./engine.mjs";

const ref="origin/deals-radar-data";

function git(...args){
  return execFileSync("git",args,{
    encoding:"utf8",
    maxBuffer:128*1024*1024
  });
}

const paths=git(
  "ls-tree","-r","--name-only",ref
).trim().split("\n");

const selected=paths.filter(p=>
  /(^|\/)(deals|offers|coupons|ops-status)\.json$/.test(p)
);

const report={
  version:"OMEGA61",
  generatedAt:new Date().toISOString(),
  dataCommit:git("rev-parse",ref).trim(),
  files:[],
  warnings:[]
};

function inspect(value){
  if(Array.isArray(value)) return value.length;
  if(value && typeof value==="object"){
    return Object.fromEntries(
      Object.entries(value)
        .filter(([,v])=>Array.isArray(v))
        .map(([k,v])=>[k,v.length])
    );
  }
  return null;
}

for(const path of selected){
  try{
    const raw=git("show",`${ref}:${path}`);
    const data=JSON.parse(raw);

    report.files.push({
      path,
      bytes:Buffer.byteLength(raw),
      counts:inspect(data)
    });

    if(/ops-status\.json$/.test(path)){
      const metrics=data.metrics ??
        data.summary ?? data;

      report.metrics=metrics;
    }
  }catch(error){
    report.warnings.push({
      path,error:error.message
    });
  }
}

if(!selected.length){
  report.warnings.push("DATA_FILES_NOT_FOUND");
}

report.normalizationTest=
  normalizeArabic("أحذية الأطفال");

const output=process.env.OMEGA_REPORT
  || "omega61-report.json";

writeFileSync(
  output,
  JSON.stringify(report,null,2)
);

console.log(JSON.stringify(report,null,2));

if(!report.files.length) process.exitCode=1;
