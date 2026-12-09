// Independent hourly trigger for the Saudi Deals Radar (Cloudflare Workers Cron Trigger, free plan).
// It does not depend on GitHub schedules, on any runner staying alive, or on other projects' activity.
//
// Every run (cron in wrangler.toml):
//   1. reads the radar's recent runs on main (GitHub REST, fine-grained token: this repo only, Actions read/write);
//   2. if a radar run is queued/running, or one started less than MIN_GAP_MIN minutes ago -> does nothing;
//   3. otherwise dispatches saudi-deals-radar.yml on main (one retry on a network/5xx error).
// The workflow's own concurrency group still prevents any overlap, so duplicate triggers are harmless.
// Secret: GITHUB_TOKEN (set with `npx wrangler secret put GITHUB_TOKEN`; never stored in the repository).

const REPO = "GHAZMOTIEBIPRO/GHAZIBOT";
const WORKFLOW = "saudi-deals-radar.yml";
const MIN_GAP_MIN = 50;
const API = "https://api.github.com";

async function gh(env, path, init = {}) {
  return fetch(`${API}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "saudi-deals-radar-trigger",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });
}

export async function tick(env, now = Date.now()) {
  if (!env.GITHUB_TOKEN) return { action: "not_configured" };
  const r = await gh(env, `/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?branch=main&per_page=5`);
  if (!r.ok) return { action: "error", step: "list", status: r.status };
  const runs = (await r.json()).workflow_runs || [];
  if (runs.some(x => x.status !== "completed")) return { action: "skip", reason: "run_active" };
  const last = runs[0] ? Date.parse(runs[0].created_at) : 0;
  const gapMin = (now - last) / 60000;
  if (gapMin < MIN_GAP_MIN) return { action: "skip", reason: "recent_run", gapMin: Math.round(gapMin) };
  for (let attempt = 1; attempt <= 2; attempt++) {
    const d = await gh(env, `/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main" }) });
    if (d.ok) return { action: "dispatched", gapMin: Math.round(gapMin), attempt };
    if (d.status < 500) return { action: "error", step: "dispatch", status: d.status }; // 401/403/404/422: no retry
  }
  return { action: "error", step: "dispatch", status: "5xx_twice" };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env).then(r => console.log(JSON.stringify(r))));
  },
};
