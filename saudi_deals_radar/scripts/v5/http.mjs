// Polite HTTP client for the radar: robots.txt gate (on every redirect hop), per-host serialized pacing,
// precise block classification, bounded retries (5xx / network only). A refusal (401/403/429/451) or a
// challenge page is never retried or worked around: the host is backed off for the rest of the run.
import { parseRobots, isAllowed, crawlDelaySeconds, BOT_TOKEN } from "./robots.mjs";

export const USER_AGENT = `${BOT_TOKEN}/5.0 (+https://github.com/GHAZMOTIEBIPRO/GHAZIBOT/tree/main/saudi_deals_radar; public price check)`;

// Signatures of interstitial bot-challenge pages. A page that merely *mentions* Cloudflare, a CAPTCHA
// widget, a WAF script, or the word "forbidden" (common in normal storefront HTML) is NOT a block.
const CHALLENGE_TITLE_RX = /<title[^>]*>\s*(?:just a moment|attention required|access denied|pardon our interruption|robot or human|are you a (?:robot|human)|security check|verify you are human|one more step|please wait)[^<]{0,80}<\/title>/i;
const CHALLENGE_MARKERS_RX = /(cf_chl_opt|_cf_chl_tk|cf-chl-bypass|cf-browser-verification|px-captcha|_pxCaptcha|captcha-delivery\.com|geo\.captcha-delivery|<h1>Access Denied<\/h1>[\s\S]{0,600}Reference\s*#)/i;
const SMALL_PAGE_MARKERS_RX = /(_Incapsula_Resource|Request unsuccessful\. Incapsula incident)/i; // also injected into normal Imperva pages

export function isChallengePage(body = "") {
  const b = String(body || "");
  if (!b) return false;
  if (CHALLENGE_MARKERS_RX.test(b)) return true;
  // Title / WAF-script signals count only on small pages (real storefronts are large).
  return b.length < 60000 && (CHALLENGE_TITLE_RX.test(b) || (b.length < 12000 && SMALL_PAGE_MARKERS_RX.test(b)));
}

export function classifyResponse({ status = 0, body = "", error = null } = {}) {
  if (error || status === 0) return /abort|timeout/i.test(String(error || "")) ? "timeout" : "network";
  if (status === 401 || status === 403 || status === 451) return isChallengePage(body) ? "challenge" : "refused";
  if (status === 429) return "rate_limited";
  if (status === 404 || status === 410) return "not_found";
  if (status >= 500) return isChallengePage(body) ? "challenge" : "server_error";
  if (status >= 200 && status < 300) return isChallengePage(body) ? "challenge" : "ok";
  if (status >= 300 && status < 400) return "redirect_loop";
  return "http_error";
}

export const BLOCKING_KINDS = new Set(["refused", "challenge", "rate_limited"]);

const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---- SSRF guard: store data (links, redirects, sitemaps) must never make the runner call internal addresses ----
export function isPrivateAddress(ip = "") {
  const a = String(ip).toLowerCase().replace(/^\[|\]$/g, "");
  if (/^(127\.|10\.|0\.|169\.254\.|192\.168\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.)/.test(a)) return true; // loopback, private, link-local/metadata, CGNAT
  if (/^172\.(1[6-9]|2\d|3[01])\./.test(a)) return true;
  if (a === "::1" || a === "::" || /^(fc|fd|fe8|fe9|fea|feb)/.test(a) || /^::ffff:(127|10|192\.168|169\.254)\./.test(a)) return true;
  return false;
}
const IP_LITERAL_RX = /^(\d{1,3}(\.\d{1,3}){3}|\[[0-9a-f:.]+\]|[0-9a-f]*:[0-9a-f:.]+)$/i;
async function defaultLookup(host) {
  const dns = await import("node:dns/promises");
  try { return (await dns.lookup(host, { all: true })).map(r => r.address); } catch { return []; } // unresolvable: fetch fails on its own
}

function decoderFor(contentType = "") {
  const cs = (String(contentType).match(/charset=["']?([\w-]+)/i) || [])[1];
  if (cs) { try { return new TextDecoder(cs.toLowerCase()); } catch { /* unknown label */ } }
  return new TextDecoder("utf-8");
}

export class PoliteClient {
  constructor({ timeoutMs = 10000, minHostIntervalMs = 400, maxBytes = 2_500_000, maxJsonBytes = 12_000_000, retries = 1, maxRedirects = 5, fetchImpl = globalThis.fetch, now = () => Date.now(), lookup = defaultLookup } = {}) {
    Object.assign(this, { timeoutMs, minHostIntervalMs, maxBytes, maxJsonBytes, retries, maxRedirects, fetchImpl, now, lookup });
    this.hostSafe = new Map(); // host -> Promise<boolean>
    this.perScope = null;
    this.robots = new Map();      // origin -> Promise<parsed | "DISALLOW_ALL" | null>
    this.hostTail = new Map();    // host -> promise chain (serializes pacing per host)
    this.lastHit = new Map();     // host -> ms
    this.hostBlocked = new Map(); // host -> kind (in-run circuit breaker)
    this.hostTimeouts = new Map(); // host -> timeouts this run
    this.stats = { requests: 0, ok: 0, byKind: {}, robotsDisallowed: 0, bytes: 0, truncated: 0 };
  }

  async rawFetch(url, { accept = "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.5", maxBytes = this.maxBytes } = {}) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), this.timeoutMs);
    try {
      const res = await this.fetchImpl(url, { redirect: "manual", signal: ctl.signal, headers: { "user-agent": USER_AGENT, accept, "accept-language": "ar-SA,ar;q=0.9,en;q=0.8" } });
      const contentType = res.headers?.get?.("content-type") || "";
      const location = res.headers?.get?.("location") || null;
      let body = "", total = 0, truncated = false;
      if (res.body?.getReader) {
        const reader = res.body.getReader();
        const decoder = decoderFor(contentType);
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          total += value.byteLength;
          if (total > maxBytes) { truncated = true; try { await reader.cancel(); } catch {} break; }
          body += decoder.decode(value, { stream: true });
        }
        body += decoder.decode();
      } else if (typeof res.text === "function") { body = await res.text();
        total = Buffer.byteLength(body);
        if (total > maxBytes) {
          truncated = true;
          body = "";
        } }
      return { status: res.status, url, body, bytes: total, contentType, location, truncated };
    } catch (e) {
      return { status: 0, url, body: "", bytes: 0, error: String(e?.name === "AbortError" ? "timeout" : e?.message || e) };
    } finally { clearTimeout(timer); }
  }

  /** Serialize requests per host and keep at least `gap` ms between them (Crawl-delay aware). */
  pace(host, extraDelayMs = 0) {
    const gap = Math.max(this.minHostIntervalMs, extraDelayMs);
    const prev = this.hostTail.get(host) || Promise.resolve();
    const turn = prev.then(async () => {
      const wait = (this.lastHit.get(host) || 0) + gap - this.now();
      if (wait > 0) await sleep(wait);
      this.lastHit.set(host, this.now());
    });
    this.hostTail.set(host, turn.catch(() => {}));
    return turn;
  }

  /** True unless the host is (or resolves to) a private / loopback / link-local / metadata address. */
  isSafeHost(hostname) {
    const h = String(hostname).toLowerCase();
    if (h === "localhost" || h.endsWith(".localhost") || h.endsWith(".internal") || h.endsWith(".local")) return Promise.resolve(false);
    if (IP_LITERAL_RX.test(h)) return Promise.resolve(!isPrivateAddress(h));
    if (!this.hostSafe.has(h)) this.hostSafe.set(h, Promise.resolve(this.lookup(h)).then(addrs => !(addrs || []).some(isPrivateAddress)).catch(() => true));
    return this.hostSafe.get(h);
  }

  robotsFor(origin) {
    if (!this.robots.has(origin)) this.robots.set(origin, this.#loadRobots(origin));
    return this.robots.get(origin);
  }

  async #loadRobots(origin) {
    const host = new URL(origin).host;
    await this.pace(host);
    const r = await this.rawFetch(`${origin}/robots.txt`, { accept: "text/plain,*/*;q=0.5", maxBytes: 500_000 });
    this.stats.requests++;
    // A refusal or rate limit on robots.txt itself: do not proceed to the site in this run.
    if (r.status === 401 || r.status === 403 || r.status === 451) { this.hostBlocked.set(host, isChallengePage(r.body) ? "challenge" : "refused"); return "DISALLOW_ALL"; }
    if (r.status === 429) { this.hostBlocked.set(host, "rate_limited"); return "DISALLOW_ALL"; }
    if (r.status >= 300 && r.status < 400 && r.location) {
      // robots.txt redirect (commonly http->https or apex->www): follow one hop on the same site
      try {
        const loc = new URL(r.location, `${origin}/robots.txt`);
        if (["http:", "https:"].includes(loc.protocol) &&
            !loc.username && !loc.password &&
            loc.hostname.replace(/^www\./, "") ===
              new URL(origin).hostname.replace(/^www\./, "") &&
            await this.isSafeHost(loc.hostname)) {
          const r2 = await this.rawFetch(loc.toString(), { accept: "text/plain,*/*;q=0.5", maxBytes: 500_000 });
          this.stats.requests++;
          if (r2.status >= 200 && r2.status < 300 && !isChallengePage(r2.body)) return parseRobots(r2.body);
          if (r2.status === 404 || r2.status === 410) return null;
        }
      } catch {}
      return "DISALLOW_ALL";
    }
    if (r.status >= 200 && r.status < 300) return isChallengePage(r.body) ? (this.hostBlocked.set(host, "challenge"), "DISALLOW_ALL") : parseRobots(r.body);
    if (r.status >= 400 && r.status < 500) return null; // RFC 9309: robots unavailable -> no restrictions
    return "DISALLOW_ALL";                               // 5xx / unreachable -> assume complete disallow
  }

  /** A view of this client bound to a deadline (per source / per phase). Shares robots, pacing and breakers. */
  scoped(deadline) {
    const parent = this;
    const scope = { requests: 0, ok: 0, ms: 0, kinds: {} }; // per-source productivity counters
    const timed = async (fn, u, o) => {
      const t = Date.now();
      const r = await fn.call(parent, u, { ...o, deadline: Math.min(deadline, o.deadline ?? Infinity) });
      scope.requests++; scope.ms += Date.now() - t; scope.kinds[r.kind] = (scope.kinds[r.kind] || 0) + 1;
      if (r.kind === "ok") scope.ok++;
      return r;
    };
    return {
      robots: parent.robots, stats: parent.stats, hostBlocked: parent.hostBlocked, scope,
      robotsFor: o => parent.robotsFor(o),
      get: (u, o = {}) => timed(parent.get, u, o),
      getJson: (u, o = {}) => timed(parent.getJson, u, o),
    };
  }

  /** Fetch a URL politely, following redirects manually with a robots check per hop. Never throws. */
  async get(url, opts = {}) {
    if (opts.deadline != null && Date.now() >= opts.deadline) return { kind: "deadline", status: 0, url, body: "" };
    let current = url;
    for (let hop = 0; hop <= this.maxRedirects; hop++) {
      let u;
      try { u = new URL(current); } catch { return { kind: "bad_url", status: 0, url: current, body: "" }; }
      if (!["http:", "https:"].includes(u.protocol) ||
          u.username || u.password) return { kind: "bad_url", status: 0, url: current, body: "" };
      const host = u.host;
      if (this.hostBlocked.has(host)) return { kind: "host_backed_off", status: 0, url: current, body: "", reason: this.hostBlocked.get(host) };
      if (!(await this.isSafeHost(u.hostname))) { this.stats.byKind.blocked_private_address = (this.stats.byKind.blocked_private_address || 0) + 1; return { kind: "blocked_private_address", status: 0, url: current, body: "" }; }
      const robots = await this.robotsFor(u.origin);
      if (this.hostBlocked.has(host)) return { kind: "host_backed_off", status: 0, url: current, body: "", reason: this.hostBlocked.get(host) };
      if (robots === "DISALLOW_ALL" || (robots && !isAllowed(robots, current))) {
        this.stats.robotsDisallowed++;
        return { kind: "robots_disallowed", status: 0, url: current, body: "" };
      }
      const delayMs = Math.min(10_000, (crawlDelaySeconds(robots && robots !== "DISALLOW_ALL" ? robots : null) || 0) * 1000);
      let r, kind;
      for (let attempt = 0; ; attempt++) {
        await this.pace(host, delayMs);
        if (opts.deadline != null && Date.now() >= opts.deadline) return { kind: "deadline", status: 0, url: current, body: "" };
        r = await this.rawFetch(current, opts);
        this.stats.requests++;
        this.stats.bytes += r.bytes || 0;
        if (r.truncated) this.stats.truncated++;
        kind = classifyResponse(r);
        if (kind === "timeout") {
          // circuit breaker: a host that times out twice in a run is not asked again in this run
          const n = (this.hostTimeouts.get(host) || 0) + 1;
          this.hostTimeouts.set(host, n);
          if (n >= 2) { this.hostBlocked.set(host, "timeout"); break; }
        }
        const retryable = (kind === "server_error" || kind === "timeout" || kind === "network") && attempt < this.retries && !(opts.deadline != null && Date.now() + 2000 >= opts.deadline);
        if (!retryable) break;
        await sleep(800 * 2 ** (attempt + 1));
      }
      if (r.status >= 300 && r.status < 400 && r.location) {
        try { current = new URL(r.location, current).toString(); continue; } catch { return { ...r, kind: "bad_url" }; }
      }
      if (kind === "ok" && r.truncated) kind = "truncated";
      this.stats.byKind[kind] = (this.stats.byKind[kind] || 0) + 1;
      if (kind === "ok") this.stats.ok++;
      if (BLOCKING_KINDS.has(kind)) this.hostBlocked.set(host, kind);
      return { ...r, url: current, kind };
    }
    return { kind: "redirect_loop", status: 0, url: current, body: "" };
  }

  async getJson(url, opts = {}) {
    const r = await this.get(url, { maxBytes: this.maxJsonBytes, ...opts, accept: "application/json" });
    if (r.kind !== "ok") return { ...r, json: null };
    try { return { ...r, json: JSON.parse(r.body) }; } catch { return { ...r, kind: "bad_json", json: null }; }
  }
}
