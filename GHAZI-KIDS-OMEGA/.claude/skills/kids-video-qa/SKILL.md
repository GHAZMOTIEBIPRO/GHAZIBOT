---
name: kids-video-qa
description: "Verify rendered Shorts technically and visually; report actual defects and reject low-quality or duplicate outputs."
disable-model-invocation: true
---

# kids-video-qa

## Technical checks
Use ffprobe JSON and full decode test: portrait 1080×1920 (or approved alternative), expected duration, playable MP4, video/audio codec, frame rate, no unexpected audio absence, no corrupt frames. Inspect beginning/end, every scene transition and sampled frames; compare with storyboard. Test playback and audio intelligibility.
## Editorial checks
- Check Arabic shaping, caption sync, legibility, safe zones, consistency of characters, intended movement, no abrupt cuts/blank frames, story resolution and accurate facts.
- Detect repeated episodes via script/scene hashes and visual similarity; flag for human review rather than relying on arbitrary threshold. Reusable character rigs are fine, cloned stories are not.
- Run child safety and rights gates on same hash. Require PASS for all mandatory checks; note tests not performed.
## Output
qa-report.json: actual measured metadata, checks, evidence, reviewer, pass/hold/fail. Never represent a sampled frame review as full human viewing.
