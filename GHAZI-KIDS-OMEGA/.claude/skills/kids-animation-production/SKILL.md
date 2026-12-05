---
name: kids-animation-production
description: Producing or improving a Short from a script. Covers: professional-animation, 2d-character-animation, 3d-character-animation, procedural-animation, storyboard-generation, motion-graphics, cinematic-lighting, camera-animation, video-generation, automated-video-editing, video-rendering, lip-sync, subtitle-synchronization, vertical-video-production.
---

# kids-animation-production

## When to use
Producing or improving a Short from a script.

## Tools
engines/pipeline.py, engines/animation (Pillow frames → FFmpeg libx264/AAC), engines/voice mouth_track (amplitude lip-sync)

## Steps
1. `python studio.py produce data/scripts/<id>.json` — storyboard → sound → render → captions → gates.
2. Principles in code: squash/stretch (volume-kept), anticipation + easeOutBack overshoot, blink/breath secondary action, slow push-in camera, crossfades.
3. Lip-sync: mouth shape per frame from the speech envelope; SRT captions from line timings.
4. Inspect outputs/<id>/previews and the contact sheet before approval.

## Inputs / outputs
In: script JSON. Out: 1080x1920 30fps H.264/AAC MP4, thumbnail, captions.ar.srt, storyboard.json.

## Success criteria
QC passed (spec, flashes, loudness); 20–60 s; story readable without sound (captions).

## Failure cases
ffmpeg missing → install; crash → rerun same command (resumes); QC fail → fix content, never the threshold.

## Tests
test_05_07_render_short_scene_with_audio, test_08_delivered_video_meets_shorts_spec, test_20_resume_from_last_good_stage

## Free alternatives
FFmpeg, Pillow. 3D (Blender) and diffusion video (Wan/LTX/CogVideoX) evaluated in reports/TOOLING.md; not installed here (no GPU, blocked hosts).

## References
- https://ffmpeg.org/documentation.html
- https://docs.blender.org/api/current/
- https://www.remotion.dev/docs/

## Safety controls
No strobing, no sudden loud sounds, no scary scenes; calm pacing for 4–6.
