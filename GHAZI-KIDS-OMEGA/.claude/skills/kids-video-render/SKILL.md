---
name: kids-video-render
description: "Produce real editable animated scenes and vertical MP4 with the best validated local renderer."
disable-model-invocation: true
---

# kids-video-render

## Preflight
Measure OS, CPU/GPU/VRAM, disk, installed Node/Python/Blender/FFmpeg and commercial licensing. Do not install or download huge models automatically. Choose one primary renderer for the first prototype (HyperFrames or Blender depending on scene), Remotion only if license/fit verified.
## Procedure
- Render a 3–5 second proof with actual movement and inspect frames, then a complete original story. Use timeline frames and deterministic seeds; avoid external runtime dependencies when possible.
- Separate scene assets, timeline, sound and rendering. Export actual MP4 H.264/AAC 1080×1920, typically 30fps, with compatible yuv420p; include captions if needed. Use ffprobe and full decode checks.
- Save original editable project, intermediate previews, logs, final hash and elapsed time. Test CPU fallback if GPU absent. Never report a renderer as working solely because a package installed.
## Output
output.mp4, timeline.json, editable project, render-report.json, frame contact sheet. If full animation fails, produce a clearly labeled limited proof and explain blocker instead of falsely claiming cinematic quality.
