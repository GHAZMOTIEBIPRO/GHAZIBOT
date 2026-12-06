# Phase IV report — autonomous studio (2026-12-06)

Paid spend: **0 SAR**. Nothing uploaded, nothing approved on the owner's behalf, nothing deleted.
The owner's single page: https://claude.ai/artifact/ThRky4J9cRUhoBaCxd2HJk (private to the owner).

## Summary

| item | state | evidence |
|---|---|---|
| 4 prototypes rebuilt (gk-004 silent, gk-005 animal, gk-007 science, gk-008 train) | **DONE**: every gate PASS, `awaiting_approval` | `outputs/*-v2/`, `reports/creative/*_before_after.jpg` |
| Causes of weak quality fixed in code | **DONE** (see "What changed") | `engines/direction/`, `engines/rendering/world*.py`, `engines/audio` |
| Creative rubric /100 | **DONE as an automatic proxy**; threshold 85 **inactive** until you score the same videos | `reports/creative/rubric_phase4.md` |
| Voice: independent held-out set after freezing | **DONE**: WER 1.5 % normalised, 2.3 % raw, 0 critical missed | `reports/voice/heldout_v2.md`, `heldout_v2_frozen_config.sha256` |
| Voice on the final MP4s (3 spoken videos) | **DONE**: 0 substitutions or deletions; 0 critical missed | `reports/voice/final_metrics_phase4.md`, `raw_wer_phase4.json` |
| Human listening | **NEEDS OWNER**: nobody has listened yet | owner page |
| Market study (150 videos / 30+ channels / 5 segments) | **BLOCKED**: no YouTube Data API key reaches the worker | `reports/MARKET_STUDY.md` |
| Mobile owner page + setup wizard | **DONE**: before/after, approve/reject with reasons, calibration sliders, 6-step wizard. Decisions are stored bound to sha256 | owner page, `scripts/owner_page.html` |
| Autonomous run + crash recovery on the new pipeline | **DONE**: worker killed at 60 s; restart resumed the same video, 1 MP4, no duplicate | `reports/WORKER_TEST.json` (last record, `ok: true`) |
| Publishing | **NEEDS OWNER**: OAuth client, channel id, private test upload, signed policy | `configs/publish_policy.json`, `docs/OAUTH_SETUP.md` |
| Tests: CI vs real engine | **DONE**: 108 pass + 1 real-SILMA test (skipped in CI, **passed here** with the models) | `tests/test_silma_integration.py` |

## What changed (causes → fixes)

| cause seen in the Phase III MP4s | fix |
|---|---|
| One flat picture per scene, a single slow zoom | World renderer: 5 parallax layers, 6 places × 4 light states, a camera with keyframes per shot (wide / medium / close), hard cuts inside one place, fades between places |
| No story: a list of lines | story_v2 script format: beats setup → event/problem → resolution → ending. Each scene has a goal, a main character, staging and actions. The Creative Director (`engines/direction/director.py`) refuses a script with no arc, repeated backgrounds, three equal shots in a row, a floating hero, or a character covering a counted item |
| gk-008 train floating above the heads, wagons apart | Locomotive and wagons are coupled and sit on the rail line. The camera travels to each wagon as it is counted, and the counted wagon shows a badge |
| Robotic open/close mouths | One narrator (gk-005/007/008) or no speech (gk-004). Faces act instead: blinks, happy / sad / surprised, plus walk, jump, cheer, push |
| Speech masked by music (minimum speech-to-music ratio 8.9 dB in gk-008, which hid «وداعًا») | Sound director: music ducked under speech (-14 dB, 40/450 ms), with the ratio measured per line. New minimums: 21.1 / 22.0 / 20.1 dB (008 / 005 / 007) |
| Floating props (gk-007 carrot, recap icons) | Props are grounded; the recap carrot rests on the soil |

Final QC (all pass):

| video | duration (s) | LUFS | true peak (dBTP) |
|---|---|---|---|
| 004 | 36.4 | -15.7 | -1.3 |
| 005 | 34.4 | -15.8 | -1.7 |
| 007 | 30.1 | -16.6 | -2.3 |
| 008 | 42.6 | -16.3 | -3.0 |

Automatic rubric, before → after:

| video | before | after |
|---|---|---|
| 004 | 49 | 95 |
| 005 | 35 | 97.5 |
| 007 | 35.4 | 94.7 |
| 008 | 38 | 97.5 |

Caution: I wrote this rubric after seeing the Phase III defects, so it rewards exactly those fixes. It cannot see charm, humour or beauty. It is not a verdict until your scores on the page are compared with it.

## Voice: what failed on the way (full record)

**Gate failures**

| video | what failed | fix |
|---|---|---|
| gk-008 v2, attempt 1 | BLOCKED: «التعاون» heard as «تعاون», «وداعًا يا قطار» heard as «وداعني» (`reports/voice/gk-008-v2_attempt1_voice_qa.json`) | Lines rewritten |
| gk-005 v2, attempt 1 | BLOCKED by **my** annotation error: the critical word «بهدوء» is not in the text («ببطء وهدوء») | Annotation corrected; the audio was not changed |
| gk-007 v2, attempt 1 | BLOCKED: «زيزو» heard as «زيز» | Line reordered to «زيزو يحبّ الجزر كثيرًا» |

**Found after the gate passed**

The final-MP4 measurement found two more problems in gk-008:
- «وزيزو» and then «ونوري» lost their last vowel after «و».
- «أنّ التعاون» was heard as «أننا التعاون».

Final lines:
- «دفع الصديقان القطار معًا.»
- «التعاون يجعلنا أقوى!»

Before/after numbers: `final_metrics_phase4_before_gk008_fix*.json`.

**Pattern to avoid in future scripts:** a name right after «و» loses its final long vowel in SILMA. The voice settings were not changed: still raw SILMA, no pitch or speed processing, frozen hashes verified.

**Known recogniser artefact:** at the end of gk-007 the recogniser "hears" «اشتركوا في القناة» over the closing music. Those words are in no script line, and the mix contains only our lines, music and effects. This alone gives gk-007 its final WER of 0.107.

**Held-out v2:** 30 new sentences, never used for tuning, run after the settings were frozen. 2 errors in 131 words:
- «سلمى» heard as «سلمة»
- «والدفء» heard as «وودف»

Your ear is still the judge.

## Integrations

HyperFrames stays the primary renderer. OpenMontage (AGPL-3.0, unclear canonical repo) was not integrated. Kinocut (Apache-2.0) was not installed because it duplicates our own FFmpeg tools. Paid generators were not used. Details: `docs/INTEGRATIONS_PHASE4.md`.

## Also fixed: a silent resume bug

The first crash test reported success with **no MP4**: the stage table said "done" and the pipeline trusted it.
- A restored backup (backups exclude MP4s) would have hit the same bug.
- `produce()` now re-runs from RENDER when the MP4 is missing, and from STORYBOARD when the storyboard is missing (unit test added).
- The worker test now requires an MP4 for every started video.
- The failing record is kept in `WORKER_TEST.json`.

## Needs you (all on the page, nothing to type in a terminal)

1. **Watch and decide** the 4 prototypes (approve for a private test, needs changes, or reject, with reasons) and move the 5 calibration sliders.
   - The approve box unlocks only after the video has played to the end.
   - Each decision is stored with the file's sha256.
   - Claude applies decisions when importing them in a session (`scripts/import_owner_decisions.py`). The page itself cannot run commands.
2. **YouTube Data API key**, which unblocks the market study.
   - Add it yourself, never in the chat: environment menu → Edit → Network secrets.
   - Host `www.googleapis.com`, header `X-Goog-Api-Key`.
3. **Publishing setup** (wizard on the page):
   - Google Cloud project and OAuth client. Set the consent screen to "In production": in Testing mode refresh tokens expire after 7 days. `scripts/ops.py health` reports expiry.
   - The channel id.
   - The first upload as `privacyStatus=private` with `selfDeclaredMadeForKids=true`.
4. **Where the worker runs** (no 24/7 claim yet).
   - Your always-on PC, or Oracle Always Free (`reports/OPERATIONS.md`).
   - Commands: `python scripts/ops.py health | pause | resume | backup | deploy-check`.

## 14-day test plan (after items 1–4)

| days | state | condition to move on |
|---|---|---|
| 1–3 | AUTO_PRODUCTION, at most 1 video a day, you review each one on the page | 0 safety or rights failures; your scores recorded |
| 4 | one private test upload | `selfDeclaredMadeForKids=true` read back via `videos.list` |
| 5–10 | AUTO_PRODUCTION continues; rubric compared with your scores | you have reviewed at least 5 samples; threshold set |
| 11 | you sign `configs/publish_policy.json` | only then can AUTO_PUBLISH be switched on |
| 12–14 | AUTO_PUBLISH, private or unlisted first | auto-stop on any failed gate, expired token or doubtful state |

Declared cost: 0 SAR (free tiers only). Any paid tool needs your written approval first.

## Not done

- English narration (postponed by the spec).
- Autonomous story *writing*: new stories still need you or a language model. The director only checks and stages them.
- The market study (no key).

## Files

**New**
- Code: `engines/direction/` (director, rubric), `engines/rendering/world.py`, `world_scene.py`, `engines/publishing/policy.py`, `configs/publish_policy.json`.
- Scripts: `ops.py`, `build_owner_page.py`, `owner_page.html`, `import_owner_decisions.py`, `creative_scores.py`, `raw_wer.py`, `sound_compare.py`, `story_outline.py`.
- Data and tests: `data/scripts/*-v2.json`, `tests/test_phase4_direction.py`, `tests/fixtures/ar_voice_heldout_v2.jsonl`.

**Changed**
- `engines/pipeline.py`, `engines/audio`, `hyperframes.py`, `props.py`, `svg.py`.
- `youtube_scan.py`, `oauth.py`, `docs/OAUTH_SETUP.md`.
- `scripts/worker_cycle_test.py`, `tests/test_acceptance.py` (prototypes share their original's topic; narrator allowed in story_v2).
