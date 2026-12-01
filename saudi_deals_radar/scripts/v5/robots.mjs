// robots.txt parsing and matching (RFC 9309 semantics: most specific match wins, Allow wins ties).
// The engine checks every URL against these rules before fetching it.

export const BOT_TOKEN = "RadarDealsSaudi";

// RFC 9309 §2.2.2: compare in percent-encoded form with uppercase hex. Raw UTF-8 in a rule (e.g. /منتجات)
// is encoded; existing %xx escapes are upper-cased; '*' and '$' keep their special meaning.
export function normalizeRulePath(p = "") {
  let out = "";
  for (const ch of String(p)) {
    if (ch.charCodeAt(0) > 0x7e || ch === " ") out += encodeURIComponent(ch);
    else out += ch;
  }
  return out.replace(/%[0-9a-f]{2}/gi, m => m.toUpperCase());
}

function patternToRegex(pattern) {
  let src = "";
  const anchored = pattern.endsWith("$");
  const body = normalizeRulePath(anchored ? pattern.slice(0, -1) : pattern);
  for (const ch of body) src += ch === "*" ? ".*" : ch.replace(/[.+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp("^" + src + (anchored ? "$" : ""));
}

export function parseRobots(text = "") {
  const groups = [];
  let current = null;
  let lastWasAgent = false;
  const sitemaps = [];
  for (const rawLine of String(text).split(/\r?\n/)) {
    const line = rawLine.replace(/#.*$/, "").trim();
    if (!line) continue;
    const idx = line.indexOf(":");
    if (idx < 0) continue;
    const key = line.slice(0, idx).trim().toLowerCase();
    const value = line.slice(idx + 1).trim();
    if (key === "user-agent") {
      if (!current || !lastWasAgent) { current = { agents: [], rules: [], crawlDelay: null }; groups.push(current); }
      const agent = value.toLowerCase().split("/")[0].trim();
      if (agent) current.agents.push(agent); // an empty User-agent line names no one
      lastWasAgent = true;
      continue;
    }
    lastWasAgent = false;
    if (key === "sitemap") { if (/^https?:\/\//i.test(value)) sitemaps.push(value); continue; }
    if (!current) continue;
    if (key === "allow" || key === "disallow") {
      if (key === "disallow" && value === "") continue; // empty disallow = allow all
      current.rules.push({ allow: key === "allow", path: normalizeRulePath(value), rx: patternToRegex(value) });
    } else if (key === "crawl-delay") {
      const n = Number(value);
      if (Number.isFinite(n) && n >= 0) current.crawlDelay = n;
    }
  }
  return { groups, sitemaps };
}

function groupFor(parsed, token = BOT_TOKEN) {
  const t = token.toLowerCase();
  const specific = parsed.groups.filter(g => g.agents.some(a => a !== "*" && a === t));
  if (specific.length) return { rules: specific.flatMap(g => g.rules), crawlDelay: specific.find(g => g.crawlDelay != null)?.crawlDelay ?? null };
  const star = parsed.groups.filter(g => g.agents.includes("*"));
  return { rules: star.flatMap(g => g.rules), crawlDelay: star.find(g => g.crawlDelay != null)?.crawlDelay ?? null };
}

export function isAllowed(parsed, url, token = BOT_TOKEN) {
  if (!parsed) return true;
  let path;
  try { const u = new URL(url); path = (u.pathname + u.search).replace(/%[0-9a-f]{2}/gi, m => m.toUpperCase()); } catch { return false; }
  if (path === "/robots.txt") return true;
  const { rules } = groupFor(parsed, token);
  let best = null;
  for (const r of rules) {
    if (!r.rx.test(path)) continue;
    const len = r.path.length;
    if (!best || len > best.len || (len === best.len && r.allow && !best.allow)) best = { len, allow: r.allow };
  }
  return best ? best.allow : true;
}

export function crawlDelaySeconds(parsed, token = BOT_TOKEN) {
  if (!parsed) return null;
  return groupFor(parsed, token).crawlDelay;
}
