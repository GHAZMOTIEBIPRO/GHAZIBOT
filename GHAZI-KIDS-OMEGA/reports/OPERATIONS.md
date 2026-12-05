# Autonomous operation — options and decision (2026-12-05)

**Status: NOT deployed.** Nothing runs continuously today. All the pieces exist and are tested locally:
resumable state machine (`engines/pipeline.py`, per-stage records, 3 retries with backoff), idempotent upload lock,
dead-letter queue + heartbeat (`scripts/scheduler.py`), `/api/health`, emergency stop, budget guard.

## Workload
One Short = TTS (SILMA, CPU RTF ≈ 11 → ~6–10 min for 30–45 s of speech) + HyperFrames render (~1.5–2.5 min)
+ gates. Needs ≈ 4 vCPU, 6–8 GB RAM, Chrome, ~5 GB disk for models. Dashboard is light.

## Hosting comparison (free tiers; terms must be re-checked at sign-up — they change)
| Option | Fits heavy worker? | Fits dashboard? | Notes / blockers |
|---|---|---|---|
| GitHub Actions | technically (4 vCPU public runners) | no | ToS limits Actions to the repo's build/test/deploy; a permanent render farm is not allowed → CI only |
| Oracle Cloud Always Free (Ampere A1, up to 4 OCPU / 24 GB) | **yes** | yes | best free fit; owner must create the account (card verification, no charge) and keep it Always-Free only |
| Google Cloud free e2-micro | no (1 GB RAM) | yes | too small for TTS/render |
| Cloudflare Workers/Pages + R2 | no (no long CPU jobs) | **yes** | commercial use allowed on free plan; R2 free storage tier for MP4 previews |
| Vercel Hobby | no | no for us | Hobby plan is non-commercial; Pro is paid |
| Render free | no (sleeps, 512 MB) | weak | services sleep when idle |
| Railway / Fly.io | no free tier for new accounts | — | paid → needs approval |
| Supabase / Neon free | — | DB only | pause/limits on idle; SQLite file is enough today |
| n8n self-hosted | orchestration only | — | Sustainable Use Licence (internal business use OK); not needed: our scheduler covers it |
| Owner's own PC (always on) | yes | yes | zero cost besides electricity; simplest path |

## Recommendation (cost 0 SAR, needs owner action)
1. **Worker:** Oracle Always Free A1 VM (or the owner's always-on PC) running `scripts/scheduler.py` under systemd
   with `GK_TTS_MODELS` pointing to the SILMA venv; `docker-compose.yml` already defines the services.
2. **Dashboard:** same VM behind HTTPS with `GK_ADMIN_TOKEN`, or Cloudflare Pages reading a published status JSON.
3. Public auto-publishing stays **off**: the worker produces and queues; a human approves each video.
Electricity/hardware for a local PC is a real cost even if no money is paid to a provider.

## Needs owner approval
Create the Oracle (or other) account; choose PC vs cloud; add a YouTube Data API key for research.
