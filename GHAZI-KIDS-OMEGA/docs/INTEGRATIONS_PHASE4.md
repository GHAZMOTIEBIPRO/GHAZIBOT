# Phase IV integration choice (licence + CPU fit)

Machine: 4 CPU cores, no GPU, paid budget 0. Repositories were read as data. Nothing external was installed or run.

| candidate | licence (read from the repo) | what it is | decision |
|---|---|---|---|
| HyperFrames + GSAP | existing; GSAP free incl. commercial (README; gsap.com unreachable from here) | HTML/SVG → Chrome frames | **primary renderer, kept** |
| OpenMontage (OpenMontageInc / calesthio) | AGPL-3.0; canonical repo unclear (two orgs, same content) | agentic montage orchestrator | **not integrated.** AGPL plus unclear origin. Only its idea of a planning stage before rendering was taken, as our own code: `engines/direction/` |
| Kinocut (KyaniteLabs/kinocut, Apache-2.0, v2.2.0) | Apache-2.0 | FFmpeg tools exposed as an MCP server | **not installed**: every operation we need already runs through our own FFmpeg calls |
| PixiJS | MIT | WebGL 2D | not needed: SVG layers suffice on CPU |
| ComfyUI / diffusion | n/a | image/video generation | needs GPU or paid API → out of scope at budget 0 |

The 2 integrations actually chosen are both CPU-only and already licensed in the project:
1. **HyperFrames/GSAP world renderer.**
   - New in `engines/rendering/world.py` and `world_scene.py`.
   - 5 parallax layers, a camera with keyframes, a coupled train on the ground, and character acting.
2. **FFmpeg + numpy sound direction.**
   - `engines/audio.mix_directed`: music ducked under speech, effects, and a speech-to-music report.
   - Loudness and true peak are measured by `studio.py qc`.

Paid tools seen in this session (fal.ai, vidIQ generation) were **not used**. Budget 0, no owner approval.
