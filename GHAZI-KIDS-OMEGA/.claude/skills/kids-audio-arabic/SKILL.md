---
name: kids-audio-arabic
description: "Arabic narration for GHAZI KIDS: text normalisation (arabic-text-normalization), pronunciation lexicon and fixes, the ARABIC_VOICE_QA gate (arabic-pronunciation-qa), character voices, captions and the loudness-safe mix. Use for any Arabic TTS, diacritics, mispronounced word, voice gate failure or narration change."
disable-model-invocation: true
---

# kids-audio-arabic (merges arabic-text-normalization + arabic-pronunciation-qa)

Engine choice and evidence: `reports/ARABIC_VOICE_BENCHMARK.md` (run `arabic-tts-benchmark` to change it).
Config: `configs/voice_engines.json` (primary, fallback, character pitch, QA thresholds).

## 1. Three texts per line (never mix them)
| field | who reads it | source |
|---|---|---|
| `original_script` | writer/reviewer | script `say` |
| `display_text` | captions on screen | script `caption` or `say`, NFC, no hidden chars |
| `tts_text` | the TTS engine only | script `tts` (fully vocalised) → lexicon → numbers to words → pauses |

Code: `engines/voice/arabic_text.py::prepare`. Every spoken Arabic line in a script carries a fully
vocalised `tts` and a `critical` word list (names, numbers, the lesson fact).

## 2. Normalisation rules (arabic-text-normalization)
- NFC, remove ZWJ/ZWNJ/bidi marks and tatweel; digits (Arabic or Latin) → words with gender agreement
  (`counted="f"` for feminine nouns); numbers over 99 must be written by the writer.
- Lexicon `configs/pronunciation_lexicon.json` (versioned; `reviewed_by` must be a human).
- eSpeak-only fixes (fallback engine): shadda before the vowel, pausal form at punctuation (ة→هْ).
- `coverage()` lists bare words the lexicon does not cover: fix them in the script `tts` first.

## 3. Fix one word (no full re-render)
```
python studio.py voice-fix <video_id> <word> <vocalised> --by <human name>
python studio.py produce data/scripts/<video_id>.json   # only changed lines re-synthesise (cache)
```

## 4. ARABIC_VOICE_QA gate (arabic-pronunciation-qa) — fails by default
Runs before APPROVAL. FAIL if any of: engine not `approved_for_publishing`; bare unvocalised word; no ASR
evidence; line WER > 0.25 after normalisation; any critical word missing in ASR; corpus WER > 0.05.
ASR (faster-whisper large-v3-turbo) is evidence, never a PASS by itself: upload also needs
`python studio.py listen <id> pass --by <human>` (bot names refused). Rubric for the human (100):
correctness 40, clarity 25, naturalness 20, age fit 10, consistency 5; pass ≥ 90; any error in a number,
name or lesson fact = fail.

## 5. Voices and mix
- Characters = licensed SILMA commercial reference voice + pitch shift with formants preserved
  (nuri +3, zizo +5, tota −2 semitones). Never clone a real person or child.
- Scene timing comes from the real audio; visemes are rebuilt from the real wav.
- Mix −16 LUFS integrated, true peak ≤ −1 dBTP (measured by `studio.py qc`).
- If no approved engine is available the gate fails: publish nothing, or make the story silent.
