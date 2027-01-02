// Build one self-contained HTML page for an external host (the original saudi-deals-radar.ghazimotieb.chatgpt.site).
// It reads the engine's live data channel (deals-radar-data branch via raw GitHub, CORS *) built into app.js,
// falls back to the last good copy kept in the visitor's browser, and carries a CSP that allows only its own
// inline script/style (by hash), the live data host, https images and Google Fonts.
// Usage: node scripts/build-standalone.mjs [outFile]
import fs from "node:fs/promises";
import crypto from "node:crypto";
const out = process.argv[2] || "dist/saudi-deals-radar-live.html";
const [html, css, js] = await Promise.all(["index.html", "styles.css", "app.js"].map(f => fs.readFile(`public/${f}`, "utf8")));
const script = js.replace(/<\/script/gi, "<\\/script");
const hash = s => `'sha256-${crypto.createHash("sha256").update(s, "utf8").digest("base64")}'`;
const vendor = (
  await fs.readFile(
    "public/vendor/minisearch.js","utf8"
  )
).replace(/<\/script/gi,"<\\/script");
const fuse = await fs.readFile("public/vendor/fuse.min.js","utf8");
const csp = `default-src 'none'; script-src ${hash(script)} ${hash(vendor)} ${hash(fuse)}; style-src ${hash(css)} https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src https: data:; connect-src https://raw.githubusercontent.com; object-src 'none'; base-uri 'none'; form-action 'none'`;
let page = html
  .replace('<script src="./vendor/fuse.min.js"></script>',()=>`<script>${fuse}</script>`)
  .replace(/<link rel="(?:manifest|apple-touch-icon)"[^>]*>/g,"")
  .replace('<button data-tool="scanBody">','<button hidden data-tool="scanBody">')
  .replace(
    '<script src="./vendor/minisearch.js"></script>',
    () => `<script>${vendor}</script>`
  )
  .replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/, `<meta http-equiv="Content-Security-Policy" content="${csp}" />`)
  .replace('<link rel="stylesheet" href="./styles.css" />', () => `<style>${css}</style>`)
  .replace('<script type="module" src="./app.js"></script>', () => `<script type="module">${script}</script>`);
if (page.includes('src="./app.js"') || page.includes('href="./styles.css"') || !page.includes(hash(script))) throw new Error("inline replacement failed");
await fs.mkdir(out.replace(/\/[^/]+$/, "") || ".", { recursive: true });
await fs.writeFile(out, page, "utf8");
console.log("STANDALONE_OK", out, page.length);
