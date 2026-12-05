---
name: kids-story-and-audio
description: Writing scripts, directing voices, composing music/SFX, mastering audio. Covers: children-storytelling, educational-scriptwriting, multilingual-storytelling, text-to-speech, voice-direction, sound-design, audio-mastering, original-music-production.
---

# kids-story-and-audio

## When to use
Writing scripts, directing voices, composing music/SFX, mastering audio.

## Tools
engines/voice (eSpeak NG ar), engines/audio (procedural pentatonic music, synthesised SFX, sidechain ducking), FFmpeg acompressor+alimiter+loudnorm

## Steps
1. Write data/scripts/<id>.json: one age band, learning_goal, sources for facts, `say` (with tashkeel for TTS) and `caption` (plain).
2. Voices come from the character bible (pitch/speed per character).
3. Music is seeded per video (music_seed) → reproducible and original.
4. Mastering target: -16 LUFS integrated, true peak <= -1.5 dBTP.

## Inputs / outputs
In: idea + bible. Out: script JSON; mix.wav.

## Success criteria
check_script PASS; QC loudness in range; no startle peaks.

## Failure cases
Mispronounced Arabic → add tashkeel to `say`; robotic voice → see TOOLING.md (Piper/other TTS when allowed).

## Tests
test_04_scripts_valid_and_safe, test_06_arabic_tts_produces_speech

## Free alternatives
eSpeak NG (GPL program, output owned by us); Piper voices once huggingface.co is reachable and each voice licence is checked.

## References
- https://github.com/espeak-ng/espeak-ng
- https://github.com/rhasspy/piper

## Safety controls
No cloned voices of real people; no fear/pressure language; no purchase prompts.
