import fs from "node:fs";

const path = process.env.HOME +
  "/radar-quality-report.json";

if (!fs.existsSync(path)) {
  throw new Error("Quality report missing");
}

const report = JSON.parse(
  fs.readFileSync(path,"utf8")
);

const q = report.combined;

if (!q || !Number.isFinite(q.total)) {
  throw new Error("Invalid quality report");
}

const metrics = [
  ["Total offers",q.total],
  ["Stores",q.storeCount],
  ["Categories",q.categoryCount],
  ["Unclassified %",q.unclassifiedRate],
  ["Duplicates %",q.duplicateRate],
  ["Stale %",q.staleRate],
  ["Grade A %",q.gradeARate],
  ["Invalid prices",q.invalidPrices],
  ["Invalid discounts",q.invalidDiscounts],
  ["Invalid links",q.invalidLinks],
  ["Missing images",q.missingImages],
  ["Unknown stock",q.unknownStock],
  ["Unknown verification date",q.unknownDate]
];

let summary = "# GHAZI RADAR — Quality Report\n\n";

summary += `Generated: ${report.generatedAt}\n\n`;
summary += `Source: ${report.sourceCommit}\n\n`;

summary += "| Metric | Value |\n";
summary += "|---|---:|\n";

for (const [name,value] of metrics) {
  summary += `| ${name} | ${value ?? "Unknown"} |\n`;
}

summary += "\n## Quality warnings\n\n";

const warnings = report.warnings || [];

if (!warnings.length) {
  summary += "No warnings detected.\n";
} else {
  for (const warning of warnings) {
    summary += `- ${warning}\n`;

    console.log(
      "::warning title=Radar quality::"+warning
    );
  }
}

summary += "\n## Store distribution\n\n";

for (const [store,count] of q.topStores || []) {
  const safe = String(store)
    .replace(/[|\r\n]/g," ");

  summary += `- ${safe}: ${count}\n`;
}

console.log(summary);

if (process.env.GITHUB_STEP_SUMMARY) {
  fs.appendFileSync(
    process.env.GITHUB_STEP_SUMMARY,
    summary
  );
}

if (q.total === 0) {
  throw new Error("Production dataset empty");
}

console.log("OMEGA SUMMARY COMPLETE");
