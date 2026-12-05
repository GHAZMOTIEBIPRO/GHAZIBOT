---
name: video-quality-control
description: After render, before approval. Covers: video-quality-control, semantic-duplicate-detection.
---

# video-quality-control

## When to use
After render, before approval.

## Tools
engines/safety/video_qc.py (ffprobe/ffmpeg), engines/safety/duplicates.py (shingles + frame aHash)

## Steps
1. `python studio.py qc <mp4>`.
2. Duplicate check compares script shingles (BLOCK >= 0.55 Jaccard) and frame hashes (visual-only similarity → review).

## Inputs / outputs
In: MP4 + script. Out: qc.json, duplicates.json, fingerprint.json.

## Success criteria
1080x1920, 30/60 fps, H.264/AAC, 20–60 s, yuv420p, loudness -19..-13 LUFS.

## Failure cases
Any failed check → video rejected; fix and re-render.

## Tests
test_08_*, test_11_duplicate_story_blocked

## Free alternatives
FFmpeg, NumPy.

## References
- https://support.google.com/youtube/answer/1722171
- https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html

## Safety controls
Protects against repetitive/inauthentic content and photosensitive harm.
