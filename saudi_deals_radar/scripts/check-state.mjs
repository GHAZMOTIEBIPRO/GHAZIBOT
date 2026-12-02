// Verify that every engine state / data file parses (plain or gzip) and is under the size guard.
// Usage: node scripts/check-state.mjs <file>...   Exits non-zero on the first bad file.
import fs from "node:fs";
import { gunzipSync } from "node:zlib";
const MAX_BYTES = 90 * 1024 * 1024; // GitHub rejects files over 100 MB
let ok = 0;
for (const f of process.argv.slice(2)) {
  if (!fs.existsSync(f)) continue;
  const buf = fs.readFileSync(f);
  if (buf.length > MAX_BYTES) { console.error(`STATE_TOO_LARGE ${f} ${buf.length}`); process.exit(1); }
  try { JSON.parse((f.endsWith(".gz") ? gunzipSync(buf) : buf).toString("utf8")); ok++; }
  catch (e) { console.error(`STATE_UNREADABLE ${f}: ${String(e).slice(0, 120)}`); process.exit(1); }
}
console.log(`STATE_OK ${ok} file(s)`);
