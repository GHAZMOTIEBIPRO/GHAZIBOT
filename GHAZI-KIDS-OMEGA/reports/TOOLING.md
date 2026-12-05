# Tooling decisions (tested here unless stated)

| Tool | Status | Decision / reason |
|---|---|---|
| FFmpeg 6 (libx264, AAC, loudnorm, ebur128) | installed, used | Encoding, mastering, QC measurement. |
| Pillow 13 + libraqm | installed, used | Frame renderer and correct Arabic shaping (HarfBuzz). |
| NumPy | used | Music/SFX synthesis, mixing, QC analysis. |
| eSpeak NG 1.51 (ar) | installed (apt), used | Free, local, commercial-safe output. Weak: robotic Arabic. |
| Noto Naskh Arabic (OFL-1.1) | installed (apt), used | Captions and titles. |
| Piper TTS | pip package installed; **voices not downloadable** | huggingface.co returns 403 through this runner's proxy. Each Piper voice has its own licence: check before use. Best free upgrade for voice. |
| Blender / Godot / OpenToonz / Synfig | not installed | No GPU here; 2D procedural rendering already meets Shorts spec at ~1 min/video. Blender is the 3D path for a machine with a GPU. |
| ComfyUI, SD/FLUX, AnimateDiff, Wan, CogVideoX, LTX-Video | not tested | Need GPU and model downloads (blocked). Model licences differ (some non-commercial); character consistency is harder than with code-drawn sprites. |
| Remotion | not used | Company licence required above a team size; FFmpeg path is free. |
| Manim, Lottie | not needed yet | Possible for maths/motion-graphics series. |
| Whisper | not installed | Would allow automatic intelligibility checks of the Arabic voice (next step, CPU-feasible with small model once model download is allowed). |
| Paid (Runway, Kling, Veo, ElevenLabs, MiniMax, Seedance, After Effects, DaVinci) | not used | Budget 0. ElevenLabs-class Arabic voice is the highest-value paid upgrade if you approve a budget. |
| google-api-python-client, google-auth-oauthlib | installed, used | Official upload/OAuth path. |
| FastAPI + uvicorn, Playwright | used | Dashboard + E2E tests. |
| Docker | Dockerfile/compose written | Not built here: no Docker daemon in this container. |
- 2026-12-05: HyperFrames 0.10.15 (pinned npx, Apache-2.0) + GSAP 3.15.0 vendored = primary engine; Blender 4.0.2 benchmarked only; Remotion not adopted (licence).
