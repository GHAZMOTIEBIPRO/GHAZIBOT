// Copy the public outputs to the Vercel-served /deals path. Missing optional files are skipped.
import fs from "node:fs/promises";
await fs.mkdir("../public/deals/data", { recursive: true });
for (const f of ["deals.json", "source-health.json", "ops-status.json"]) {
  try { await fs.copyFile(`public/data/${f}`, `../public/deals/data/${f}`); } catch (e) { if (f !== "ops-status.json") throw e; }
}
for (const f of ["index.html", "app.js", "styles.css","manifest.webmanifest","icon.svg","sw.js","radar192.png","radar512.png"]) await fs.copyFile(`public/${f}`, `../public/deals/${f}`);
await fs.cp(
  "public/vendor",
  "../public/deals/vendor",
  { recursive: true }
);
console.log("VERCEL_DEALS_SYNC_OK");
