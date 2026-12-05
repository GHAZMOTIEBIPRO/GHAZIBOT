---
name: arabic-tts-benchmark
description: "Compare Arabic TTS engines for GHAZI KIDS on the fixed 50-sentence corpus: licence check first, then generate, ASR WER/CER, critical-word misses, RTF/RAM, blind A/B samples for human scoring. Use before adding or switching a voice engine or model."
disable-model-invocation: true
---

# arabic-tts-benchmark

1. **Licence before download.** Read the model card and the reference-voice licence. Reject: non-commercial
   (CC-BY-NC*), no licence, reference audio from a third-party voice library, any cloned real voice.
   Record the result in the licence matrix of `reports/ARABIC_VOICE_BENCHMARK.md` and in
   `assets/licenses/registry.json`. Pin the checkpoint sha256 in `configs/voice_engines.json`.
2. **Corpus.** `tests/fixtures/ar_voice_benchmark.jsonl` (50 lines: the scripts, homographs, numbers,
   taa marbuta, questions, sun/moon letters, emphatics, dialogue). Do not edit it to make an engine pass.
3. **Run** (CPU, sequential so each engine gets all cores):
   ```
   python scripts/voice_benchmark.py gen <variant>   # espeak_base espeak_fixed silma_full silma_plain habibi_full
   python scripts/voice_benchmark.py asr <variant>
   python scripts/voice_benchmark.py report          # results.json, blind_key.json, samples/<A..E>/
   ```
   Models live outside git (`GK_TTS_MODELS`, default `/tmp/.../models`).
4. **Read** corpus WER/CER before and after normalisation, critical misses, per-category WER, RTF, RAM.
   WER above 5 % is an alert. ASR alone never makes an engine PASS.
5. **Human blind listening** of `samples/` with the 100-point rubric (pass ≥ 90). Only then set
   `approved_for_publishing` / clear `pending_human_listening_review`.
