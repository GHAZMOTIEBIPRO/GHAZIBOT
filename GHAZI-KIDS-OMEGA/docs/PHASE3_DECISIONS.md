# Phase III decisions (2026-12-05) — short, each with its evidence

1. **Character voices: no signal processing.** `configs/voice_engines.json → character_voice: "none"`.
   A/B, 6 sentences × 3 characters, same seed and ASR (`reports/voice/character_ab.json`):
   none 6/6 lines WER 0 · native rate 13/18 · pitch-shift after synthesis 12/18 (اثنان → «إذن») ·
   shifted reference 10/18. Characters are told apart by look, name and lines until a second
   reference voice with a written commercial licence exists. No real person or child is cloned.
2. **Held-out set frozen**: `tests/fixtures/ar_voice_heldout_v1.jsonl` (32 sentences, sha256 in
   `reports/voice/heldout_v1.json`), written after tuning, never used to change text rules or engine.
   SILMA 5.5 % WER (threshold 5 %) → **gate not met on the independent sample**; not tuned on it.
3. **Evaluator v2**: digits with an attached «و» map back to the reference word. Both v1 and v2 scores are kept.
4. **English**: SILMA with the only commercially licensed reference (Arabic) gives WER 0.40 in English
   (`reports/voice/english_silma.json`) → English blocked until a licensed English reference voice exists.
   Piper: engine GPL-3.0-or-later; voices carry no licence from the project — each voice's MODEL_CARD
   dataset licence (and its base voice chain) decides; lessac-based voices exclude commercial synthesis.
   Not adopted now; a candidate only for a voice whose whole chain is permissive.
5. **Approvals bound to the file**: listening sign-off and approval store the MP4 sha256; upload refuses
   if the file, the recorded hash, approval or sign-off differ, and if the authorised channel ID is not
   `configs/youtube_channel.json → expected_channel_id`.
6. **Videos out of git** from now on (`outputs/*/*.mp4` ignored, `git rm --cached`; history not rewritten).
   Review copies live in the private review artifact.
7. **Worker**: single-instance lock, ≤ 1 new video/day (`GK_MAX_NEW_PER_DAY`), state saved before work so a
   restart resumes the same video. Production only; it never approves or publishes.
8. **Market**: 0 of 150 Shorts collected — no API key reached this environment (secure request declined).
   `python studio.py market-sample` is ready; nothing is estimated in its place.
