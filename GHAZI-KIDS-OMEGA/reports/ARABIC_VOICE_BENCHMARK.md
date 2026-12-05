# Arabic voice benchmark (Phase II, P0) — 2026-12-05

**Decision: SILMA TTS v1 is the primary engine**, with the production text path (full tashkeel, pausal stop,
shadda-first order, slower one- and two-word lines). eSpeak NG stays as a technical fallback only and is not
approved for publishing. **No human has listened yet.** ASR is evidence, not a pass. Every video needs
`studio.py listen <id> pass --by <name>` before upload.

Machine-readable: `reports/voice/benchmark/results.json`. Blind samples: `reports/voice/benchmark/samples/A..F/`.
The key is in `blind_key.json`; do not open it before scoring. Before/after pairs: `reports/voice/before_after/`
(eSpeak clip from cycle 1 next to the same line in the new video, with what ASR heard). The cycle-1 diagnosis
of every line: `reports/voice/baseline/baseline.json` with clips.

## 1. What was wrong in cycle 1 (baseline)
eSpeak NG Arabic on the original script text. 27 lines, 125 words, 29 of them without diacritics.
- Faults found:
  - a vowel lost after shadda (NFC order: مَرَّةً → "marrtan");
  - taa marbuta read as -t at a pause;
  - an unvocalised hamza losing its vowel;
  - waw/yaa read as vowels (هواء → "hauʔun").
- ASR on eSpeak: corpus WER **0.98** (raw text) / **0.95** (with all text fixes); 54–58 critical words missed out of 50
  sentences. The text fixes help eSpeak's CER (0.59 → 0.49), but the voice is not intelligible enough for children.

## 2. Results (faster-whisper large-v3-turbo, int8, CPU; same normalisation for every variant)
WER and CER are computed after normalisation: diacritics removed, alef/yaa/taa-marbuta unified, digits read
back as the reference's number words. WER above 5 % is the alert level. "Critical" counts names, numbers and
lesson words not heard.

| Label | Variant | Sentences | Corpus WER | CER | Critical missed | WER on fixed 20 | Critical on 20 |
|---|---|---|---|---|---|---|---|
| A | eSpeak NG, raw text (cycle 1) | 50 | 0.983 | 0.593 | 58 | 1.000 | 29 |
| E | eSpeak NG + text pipeline | 50 | 0.953 | 0.491 | 54 | 0.921 | 26 |
| F | SILMA, full tashkeel as written | 50 | **0.069** | **0.018** | 3 | 0.135 | 3 |
| B | SILMA, no diacritics | 20 | 0.124 | 0.062 | 4 | 0.124 | 4 |
| D | SILMA, full tashkeel + pausal stop + shadda-first | 20 | **0.067** | 0.023 | **0** | **0.067** | **0** |
| C | Habibi-MSA (as integrated here) | 20 | 1.292 | 0.671 | 27 | 1.292 | 27 |

The fixed 20-sentence subset covers every category of `tests/fixtures/ar_voice_benchmark.jsonl` (ids in
`scripts/voice_benchmark.py::SUBSET`). The slow variants ran only on it, and all variants are compared on it in
the last two columns.

Diacritics test (full vs none): removing tashkeel roughly doubles SILMA's errors. أرنبة was heard as "النبات",
أقلام as "قناة", and مرحبًا was dropped. Partial tashkeel was not tested as a separate variant.

**Production result**, final rules, in the 8 Arabic videos (`outputs/*/voice_qa.json`):
- 60 spoken lines; 59 pass the gate.
- 6 videos at corpus WER 0.0. gk-009 at 0.0 after re-scoring; Whisper's "1-2-3" was read back as واحد، اثنان، ثلاثة.
- gk-001 has one flagged line: l04 «اثنان». See §4.

## 3. Fixes made from evidence (each A/B run on SILMA, then checked by ASR)
| Problem heard by ASR | Cause found | Fix (in `engines/voice/`) | Result |
|---|---|---|---|
| «اثْنَانِ.» → "اثناني"; «الأخيرَ!» → "الأخيرة" | final short vowel spoken at a stop | pausal stop (sukun) before punctuation | 4/4 lines fixed |
| «تُفَّاحَةً» → "تفقاحة" / "تفلاحة" | NFC puts the vowel before the shadda | shadda-first order for the TTS text | 3/3 lines WER 0 |
| «خَمْسَةٌ!» → "خمس سلاحة" | one-word lines get trailing noise at speed 1.0 | speed 0.8 for lines of ≤ 2 words | fixed (0.6 and 0.8 both work) |
| lone «ثَلَاثَهْ.» → "فلاذا" | full pausal on a one-word line | light pausal on short lines (keep ة and tanwin) | 5/5 number words correct |
| «قَلِيلَا.» / «عَالِيَا.» / «مُكَعَّبَا.» → "-ة" | SILMA shortens the pausal ā | keep a final -an as written | lines pass |
| «بالوني الأحمر» → "بالون الأحمر" | ī shortened before الـ (true in speech too) | script reworded: «بالوني أحمر، ويريد أن يطير!» | pass |
| «طق طق» → "تك تك" | onomatopoeia is not a lexical word | script: «اسمع صوت القطار!» | pass |
| «سلحفاة» → "سلحفات" counted as missing | correct connected-speech -t | evaluator accepts final ة heard as ت (only for ة) | false alarm removed |
| "1-2-3" for واحد، اثنان، ثلاثة | Whisper writes digits | evaluator maps digits to the reference's number words | false alarm removed |

Also tested and kept: the reference voice text is read correctly by ASR. The worker now fixes the random seed
per line (`seed` 7), so a re-render reproduces the same take.

## 4. Open item: character pitch shift vs ث
gk-001 line 4 «اثنان» (Zizo):
- The raw SILMA take is heard correctly ("اثنان").
- After the character's pitch shift, ASR hears "إذنان" or "إغنان". This happens with Nuri's +3 too.
- It happens with every method tried: rubberband with formants preserved, rubberband crisp, rubberband shifted, and resampling.
- Other lines with ث pass after the shift (ثلاثة from Nuri, ثلاثةٍ from Tota).

The fault is limited to this isolated word. ASR cannot tell whether a child would hear it correctly, so the line
needs a human: listen in the dashboard (Arabic voice lab) and either:
- `python studio.py voice-accept gk-001-count-apples 4 --by <name>`, which is bound to that exact audio file;
- or ask for another wording.

## 5. Licence and resource matrix (commercial use is required; budget 0)
| Engine | Licence of what we use | Commercial | Tested | CPU time (RTF*) | Peak RAM | Verdict |
|---|---|---|---|---|---|---|
| **SILMA TTS v1** (150M, F5-TTS) | weights Apache-2.0, code MIT; reference voice `silma-ref-voice-commercial.wav` (SILMA: commercial use permitted for this file) | ✓ | 50 + 20 sentences, 8 videos | 16–17× real time on 4 cores (~45–55 s per sentence) | 4.3 GB | **Adopted** |
| Habibi-TTS Specialized MSA | MSA model Apache-2.0; Unified/SAU/UAE models CC-BY-NC-SA (**rejected**); its sample reference voices come from a third-party voice library (**not used**) | MSA model only | 20 sentences, with SILMA's commercial reference voice | 55× | 3.8 GB | Not adopted: output unintelligible in this integration (likely a text-format or reference mismatch; a fair retest needs the project's own inference script) |
| Audar TTS Flash | "Open" licence for Flash only (commercial allowed); other Audar models differ | Flash only | **Not tested** (model listing failed from this runner) | — | — | Retest when reachable |
| Piper ar_JO-kareem | voice dataset has no licence; fine-tuned from lessac | ✗ | — | — | — | **Rejected** |
| eSpeak NG 1.51 | GPL-3.0 program; output not a derivative | ✓ | 50 sentences | < 0.01× | small | Fallback only (unintelligible to ASR) |
| Cloud TTS (Google, Azure, ElevenLabs …) | paid or account-bound | — | **Not tested**: budget 0 SAR, no accounts created | — | — | Needs owner approval |

\*RTF = CPU seconds per second of audio, measured on this 4-core container. Some runs overlapped with renders,
so the figures are upper bounds. Model downloads measured on disk: about 5.4 GB in total (SILMA folder 2.5 GB, Habibi 1.3 GB,
Whisper turbo 1.6 GB). They stay outside git (`GK_TTS_MODELS`).

Not done: voice cloning of any real person or child, and any non-commercial checkpoint in the pipeline.

## 6. Human listening (required before any upload)
Blind A/B/C: score `samples/A..F/*.ogg` (8 sentences each) without the key, using this rubric out of 100:
- correctness 40, clarity 25, naturalness 20, age fit 10, consistency 5;
- pass ≥ 90;
- any wrong number, name or lesson fact = fail.

Then per video, use the dashboard's Arabic voice lab or `python studio.py listen <id> pass|fail --by <name> --note "..."`.
