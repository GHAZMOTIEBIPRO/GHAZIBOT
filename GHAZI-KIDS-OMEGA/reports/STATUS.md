# Owner brief 2026-12-07 (ULTIMATE CREATIVE STUDIO), status
- **Publishing:** `PUBLISH_MODE=manual_only` (`configs/publish_policy.json`).
  - No code path builds a YouTube client. The `studio.py upload` command refuses (tests: `tests/test_phase8_studio.py`).
- **Batch 2026-12-09:** 25 made, 24 `ready_for_owner_review`, 1 quarantined (duplicate).
  - Run: 27.2 min wall-clock on 4 CPUs.
  - Native render 720×1280, upscaled to 1080×1920.
  - Native 1080p measured on the same story: 638 s versus about 180 s per video, so it is not the default.
- **Mix per 30 videos:** dance 7, chain 6, hide-and-seek 5, build 5, race 4, experiments 3.
  - The mix is scaled to the batch size.
  - New freeze-dance story. Copycat now has a varied cast.
  - Minimum length 16 s.
- **Delivery:** each ZIP part holds the videos, `metadata.csv`/`metadata.json`, `SHA256SUMS.txt`, `upload_guide_ar.md`,
  `licenses_summary.md` and `manifest.json`.
  - Every part is reopened and verified before delivery.
- **Pages:**
  - New batches: https://claude.ai/artifact/WwU3mKdLWeFNfZwApU6Nb5
  - Archive for 6–8 Dec: https://claude.ai/artifact/YPNkxGiYvffRMZYFZBzx72
  - The archive page reached its 1 GB asset limit.
- **Market:** study of 2026-12-06 (2,334 Shorts, 482 made for kids).
  - Measured velocity: `studio.py trends-snapshot`, 20 quota units.
  - The prior expires after 30 days. Raw rows stay out of git.
- **Tools:** reviewed and recorded in `tools.lock.json`. No new dependency was installed.
- **Not done:**
  - English or Arabic narration. Batches stay silent.
  - The daily schedule. It needs a merge to main by the owner.
  - Paid cost: 0.

# Phase IV (2026-12-06): see `reports/PHASE4_REPORT.md`
- 4 rebuilt prototypes (story_v2 world renderer, director, sound director): all gates PASS, awaiting your review on the page.
- Voice: held-out v2 WER 1.5 % (target ≤ 5 %, met), 0 critical words missed. Human listening is still pending.
- Market study: **BLOCKED** (no API key). Publishing needs you. Paid cost 0 SAR.

# Phase III (2026-12-05) — see `reports/PHASE3_REPORT.md`, decisions in `docs/PHASE3_DECISIONS.md`
- «اثنان» fixed by removing the character pitch shift; 9/9 videos pass every automatic gate; final-MP4 WER 1.4 %.
- Held-out sample WER 5.5 % (> 5 % threshold): **not met**. English: not usable yet. Market sample: 0 (no key).
- Nothing approved, nothing uploaded. Human listening pending for 8 Arabic videos. Paid cost 0 SAR.

# GHAZI KIDS Ω — status (Phase II: Arabic voice, 2026-12-05)

| Item | State | Evidence |
|---|---|---|
| Arabic pronunciation (P0) | **DONE, VERIFIED by ASR; human listening pending** | `reports/ARABIC_VOICE_BENCHMARK.md`, `outputs/*/voice_qa.json` |
| ARABIC_VOICE_QA gate (fails by default, before APPROVAL) | DONE | `engines/voice/qa.py`, `engines/pipeline.py` |
| gk-001..003 re-produced (SILMA + HyperFrames) | 002, 003 PASS; **001 BLOCKED on one line** (l04 «اثنان»: raw take correct, ASR hears «إذنان» after the character pitch shift) → needs a human ear: `studio.py voice-accept gk-001-count-apples 4 --by <name>` | `outputs/gk-00[1-3]*` |
| 6 new Shorts gk-004..009 | all gates PASS (004 silent; 005–009 Arabic) | `outputs/gk-00[4-9]*` |
| Dashboard voice lab | DONE (per-line audio, 3 texts, ASR heard, human sign-off, line accept, word fix, blind A/B) | `apps/`, `tests/test_dashboard_voice.py` |
| English narration | **BLOCKED**: installing an English TTS package (Kokoro, Apache-2.0) was refused in this session; gk-008 was made in Arabic instead | — |
| Upload / publish | **NEEDS APPROVAL** (OAuth client, channel decision, per-video approval) | `docs/OAUTH_SETUP.md` |
| Hosting / worker | NEEDS APPROVAL (no account created) | `reports/OPERATIONS.md` |
| Animation tools review | DONE (no measurements of Lottie/Rive/Pixi/Three claimed) | `reports/DESIGN_TOOLS.md` |
| Market study | updated from public sources; our own measured sample = 0 | `reports/MARKET_STUDY.md` |

Nothing was uploaded, published, paid for or deleted. No human has listened to the new voice yet.

---

# Cycle 2 (skills upgrade, 2026-12-05)

Cycle 2: primary engine is now **HyperFrames** (vector rig + GSAP, raster fallback) → `reports/ENGINE_BENCHMARK.md`;
skills pack + 9 pinned external skills → `reports/SKILLS_UPGRADE.md`, `skills.lock.json`. Tests: 45 passed.

## Cycle 1 (below)

## Delivered and verified here
| Deliverable | Evidence |
|---|---|
| Three original Shorts (MP4) | `outputs/gk-001-count-apples` (28.2 s, numbers, 4–6), `gk-002-planets` (46.9 s, space, 7–9), `gk-003-tower-together` (34.0 s, teamwork, 4–6) |
| QC on every video (measured) | 1080×1920, 30 fps, H.264 High/yuv420p, AAC 44.1 kHz, −16.2/−16.3 LUFS, true peak ≤ −1.4 dBFS, 0 flashes/s, peak ≤ 4.5 dB above typical level → `outputs/*/qc.json` |
| Safety / licences / duplicates | all PASS → `outputs/*/{safety,manifest,duplicates}.json` |
| Three original characters + model sheets + bibles | `assets/characters/` (Nuri robot, Zizo inventor rabbit, Tota wise turtle) |
| Resumable pipeline with retries, controls, cost guard | `engines/pipeline.py`, `engines/control.py` |
| Dashboard (AR/EN, 20 sections, video player, approve/reject) | `apps/`; Playwright run: 20/20 sections, no JS errors; screenshots in `reports/screenshots/` |
| YouTube OAuth + resumable upload + verify + idempotency | `engines/publishing/` — tested with fakes only (see below) |
| Agents / skills / hook | 8 agents (32 roles), 9 skill files (54 named skills), Bash guard hook |
| Tests | `python -m pytest -q tests` → **41 passed**; `ruff check .` clean |

Render cost: 49–76 s wall time per video on 4 CPU cores, no GPU.

## Acceptance tests (section 21)
| # | Test | Result | How |
|---|---|---|---|
| 1 | Real topic research | **Partly** — code tested with a fake API; no real scan (no `YOUTUBE_API_KEY`) | test_01_* |
| 2 | Opportunity ranking | PASS (IP gate zeroes a "perfect" idea) | test_02_* |
| 3 | Character consistency | PASS (pixel-identical sprites, palette check) | test_03 |
| 4 | Script creation | PASS (3 scripts, safety PASS) | test_04 |
| 5 | Animated scenes | PASS | test_05_07, 3 MP4s |
| 6 | Arabic voice | **Partly** — speech is produced and lip-synced; eSpeak NG Arabic sounds robotic and was not judged by a human ear | test_06 |
| 7 | Audio+video mux | PASS | test_05_07 |
| 8 | Resolution / duration | PASS | test_08 + qc.json |
| 9 | Licence check | PASS | test_09 |
| 10 | Inappropriate content blocked | PASS (7 cases) | test_10 |
| 11 | Duplicate blocked | PASS | test_11 |
| 12 | Official authorisation | **Code PASS; live flow not run** (needs your Google Cloud client + browser) | test_12 |
| 13 | Private upload | **Fake API only** | test_13 |
| 14 | Public after approval | **Fake API only** | test_14 |
| 15 | Stats retrieval | **Fake API only** | test_15 |
| 16 | Error handling | PASS (5xx retried, 403 not) | test_16 |
| 17 | No duplicate publish | PASS (hash lock + crash check) | test_17 |
| 18 | Stop | PASS (EMERGENCY_STOP latched) | test_18 |
| 19 | Budget | PASS (paid spend refused at 0) | test_19 |
| 20 | Crash recovery | PASS (resumes after failed stage) | test_20 |

## Not done / not working
- **No real upload, no channel connection.** No OAuth client or token exists; youtube.com is blocked from this runner.
- **No real market data.** 0 channels / 0 videos studied via API (target was 200 / 2,000). See `MARKET_STUDY.md`.
- **Voice quality**: eSpeak NG is intelligible but synthetic. Piper (better, free) could not be downloaded: huggingface.co is blocked here.
- **No 3D / Blender / diffusion video**: no GPU; Blender not installed. 2D procedural engine chosen (see `TOOLING.md`).
- Docker image not built here (no Docker daemon in this container); Dockerfile + compose are untested.
- Captions are burned in + an SRT file; uploading captions through the API would need the broader `youtube.force-ssl` scope, which is deliberately not requested.

## Decisions that need you (Ghazi)
1. **Channel**: use the existing channel @uinquegm (needs review of its current videos and audience setting change — I did not touch it) **or** open a new dedicated kids channel (my recommendation: a new channel, so the old content's audience is not mixed with a made-for-kids channel).
2. **Google Cloud**: create a project, enable YouTube Data API v3 + YouTube Analytics API, create a *Desktop* OAuth client, put the JSON in `~/.config/ghazi-kids/client_secret.json`, then run `python studio.py auth` on your computer.
3. **API audit**: uploads from an unverified API project stay *private*; public uploads via API need Google's API compliance audit (form in Google Cloud). Until then, approve privately here and switch to public in YouTube Studio.
4. **YouTube API key** (free) for the market scan: `YOUTUBE_API_KEY` in `.env`.
5. Review the three videos (dashboard → مركز الموافقات) and record a decision.
6. Any paid service (e.g. a natural Arabic voice) needs your written budget approval; current budget is 0.
