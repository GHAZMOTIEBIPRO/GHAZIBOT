// Build one self-contained HTML page that reads the engine's live data from GitHub (CORS: *).
// Used to reconnect the original hosted page (saudi-deals-radar.ghazimotieb.chatgpt.site) to the engine.
// Usage: node scripts/build-standalone.mjs [outFile]
import fs from "node:fs/promises";
const DATA = "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/main/saudi_deals_radar/public/data/";
const out = process.argv[2] || "dist/saudi-deals-radar-live.html";
const [html, css, js] = await Promise.all(["index.html", "styles.css", "app.js"].map(f => fs.readFile(`public/${f}`, "utf8")));
const page = html
  .replace('<link rel="stylesheet" href="./styles.css" />', `<style>\n${css}\n</style>`)
  .replace('<script type="module" src="./app.js"></script>', `<script>globalThis.RADAR_DATA_BASE=${JSON.stringify(DATA)};</script>\n<script type="module">\n${js.replace(/<\/script/gi, "<\\/script")}\n</script>`);
if (page.includes('src="./app.js"') || page.includes('href="./styles.css"')) throw new Error("inline replacement failed");
await fs.mkdir(out.replace(/\/[^/]+$/, ""), { recursive: true });
await fs.writeFile(out, page, "utf8");
console.log("STANDALONE_OK", out, page.length);
