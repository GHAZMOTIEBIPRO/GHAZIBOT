# Phase III report (2026-12-05) — evidence only

Review page (private to the owner): https://claude.ai/artifact/ThRky4J9cRUhoBaCxd2HJk — 9 MP4s, duration,
language, gate states, sha256, the «اثنان» chain, before/after, blind A–F. **No video is approved or uploaded.**

## 1. «اثنان» and character voices (P0.2)
Chain for gk-001 line 4 (Zizo, «اثْنَانِ.»), same ASR and normalisation throughout:
| stage | heard |
|---|---|
| raw SILMA take (no character voice) | «إثنان» ✓ |
| + pitch shift after synthesis (Phase II method) | «إذن» / «إذنان» ✗ |
| final MP4 of Phase II | line failed (voice_qa FAIL) |
| new method (no transform), line take | «اثنان» ✓ (gk-001 voice_qa PASS 10/10, 31 words, S=D=I=0) |
| new final MP4, whole track with music | 31 words, 0 errors |
A/B of four methods on 6 sentences × 3 characters (`reports/voice/character_ab.json`): no transform 6/6 ·
native rate 13/18 · post-shift 12/18 · shifted reference 10/18. **Decision: no transform** (`character_voice: none`).
Cost: characters now share one voice; told apart by look and name until a second licensed voice exists.

## 2. Measurements (P0.4) — faster-whisper large-v3-turbo int8, beam 5
Normalisation: diacritics removed; alef forms → ا; ى → ي; ة → ه; punctuation removed; digits mapped back to the
reference number word (v2 also handles «و2»); ة heard as ت accepted for critical words only.
| set | texts | N words | S | D | I | WER | CER | critical missed |
|---|---|---|---|---|---|---|---|---|
| dev fixture (Phase II, raw takes) | 50 | — | — | — | — | 0.069 | — | — |
| **held-out v1** (new, untuned) SILMA | 32 | 127 | 6 | 1 | 0 | **0.055** (v1 eval: 0.063) | 0.018 | 1 (زيزو → «الزيز») |
| held-out v1 eSpeak (fixed text path) | 32 | 127 | 105 | 11 | 17 | 1.047 | 0.613 | 32 |
| 8 videos, each line alone (after voice step, before mix) | 60 lines | 277 | 1 | 1 | 0 | 0.007 | — | 0 |
| 8 videos, final MP4 track (voice + music) | 8 | 277 | 3 | 1 | 0 | 0.014 | 0.003 | 0 |
Per video: `reports/voice/final_metrics.md`. Held-out errors: `reports/voice/heldout_v1.md`.
- **Threshold "WER ≤ 5 % on an independent sample": NOT met (5.5 %).** Some of the 6 errors may be transcription
  spelling of correct speech («الفيلُ» → «الفيلو», ة in connection → ت); «تأكل» → «كل», «زيزو» → «الزيز» and a dropped
  «يا» look like real speech errors. A human ear decides; nothing was tuned on this set.
- Why "7 % overall" and "0 in seven videos" both held in Phase II: different texts (50 hard benchmark sentences incl.
  hamza/tanwin traps vs. each video's own 26–53 words), different stage (raw takes vs. character-shifted lines), and
  small denominators (one error in a 30-word video = 3.3 %). The final-MP4 measurement is new in this phase.
- Final-MP4 findings for the ear: gk-008 «وداعًا يا قطار» heard «وداعني» only under the music (line alone is fine) →
  dialogue may sit too close to the music there; gk-007 «وشمسٌ» heard «وشمساً» (case ending); gk-002 «يا نوري» written
  joined (spelling only). WER 0 never proves correct vowels, natural rhythm or meaning.

## 3. Engines (P0.6–7)
- SILMA real-model integration test: `tests/test_silma_integration.py` (opt-in `GK_REAL_TTS=1`): weights sha256
  f43256d0… verified, f5-tts 1.1.7, 2 lines in 88 s incl. model load on 4 CPU cores, WER 0, 0 SAR
  (`reports/voice/integration_silma.json`). CI keeps the eSpeak fail-closed tests; CI passing ≠ voice quality.
- SILMA English: only the Arabic reference has a written commercial permission → cross-lingual WER 0.396
  (D=15/48 words) → **English not usable yet** (`reports/voice/english_silma.json`).
- Piper (from its LICENSING.md): engine GPL-3.0-or-later; the project grants no licence over voices; each voice's
  MODEL_CARD dataset licence and its base-voice chain decide; lessac/Blizzard-based voices exclude commercial
  synthesis. Not adopted; a voice with a fully permissive chain could be tested later. Habibi/Audar: not pursued.

## 4. Creative review (P0.8) — from stills of the real MP4s, not a substitute for the owner's review
- Audio: −15.6…−16.4 LUFS, true peak ≤ −1.5 dBFS, no flashes. Dialogue/music balance to check on gk-008 ending.
- gk-008: the train (the hero) is small and drawn above the characters' heads; wagons appear without the engine while
  being counted; the background is identical in every frame. Same template background across most videos.
- Common: static full-body poses, mouth open/closed only (no phoneme lip sync), captions top-centre (inside the safe
  area). **Honest level: clean and safe, not yet competitive in animation richness.** Fix after the owner's notes,
  before any new batch.

## 5. YouTube (P1) — `docs/OAUTH_SETUP.md`
Ready in code: separate-channel check by exact ID (`configs/youtube_channel.json`), first upload private explicitly,
`selfDeclaredMadeForKids=true`, approval + listening bound to the MP4 sha256, duplicate check, `videos.list`
verification. Not done: channel creation, Cloud project, OAuth (owner only). The 2 Nov 2026 API revision could not
be read (developers.google.com does not resolve here) — not verified by me.

## 6. Operations (P1) — `reports/WORKER_TEST.json`
Sandbox, real engines (HyperFrames + SILMA), cap 1 new video/day: worker SIGKILLed at 45 s mid-render (no MP4) →
restart resumed the same video, finished in 109 s, peak RSS ≈ 713 MB (waited descendants), 0 errors, no duplicate MP4,
second script not started (cap). Idle cycle: 0.2 s, 46 MB. Second worker instance refused by lock (unit test).
Per Arabic video with SILMA on this 4-core container: 7.5–12.5 min (STORYBOARD/TTS ≈ 70 %).
Not done: hosting (no approved free host verified from here; no paid account), so no dashboard link and no 24/7 claim.

## 7. Market (P0) — `reports/MARKET_STUDY.md` (Phase III section)
0 / 150 Shorts collected: no API key reached this environment (secure request declined). Collector ready and tested.
3 launch candidates (gk-004, gk-005, gk-007) and a 14-day plan with 24 h / 72 h / 7 d reads are written there.

## Gates now (per video): QC, safety, licences, duplicates, ARABIC_VOICE_QA (ASR) = PASS for all 9.
Human listening = pending (8 Arabic); approval = none; upload = none. Paid cost this phase: 0 SAR.
