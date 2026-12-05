# Animation tools for CPU-only rendering (Phase II §3) — 2026-12-05

Constraint: no GPU, renders run in headless Chromium (HyperFrames 0.10.15, `reports/ENGINE_BENCHMARK.md`).
WebGL in headless Chromium without a GPU falls back to the SwiftShader software rasteriser.

| Tool | Licence (runtime) | Fits our CPU render? | Decision |
|---|---|---|---|
| SVG + GSAP (current) | GSAP standard licence (free, commercial OK, registry entry) | Yes — vector DOM, measured ≈3.3 s CPU per video second | **Keep as the base** |
| Lottie (`lottie-web`) | MIT | Yes — SVG renderer, same path as ours | Use only for original animations we author; no marketplace files without a per-file licence |
| Rive (`@rive-app/canvas`) | MIT runtime; editor is a hosted service | Canvas2D renderer works without GPU; editor account needed to author | Not now: adds an authoring account; revisit if the owner wants state-machine rigs |
| PixiJS | MIT | WebGL → SwiftShader on CPU; usable for particles, slower than SVG for our scenes | Not needed: rain/sparkles are done in SVG props |
| Three.js | MIT | WebGL → SwiftShader; 3D scenes are CPU-heavy | Rejected for Shorts on this machine |
| Blender / Remotion | GPL tool / company licence | Rejected in cycle 2 (`reports/ENGINE_BENCHMARK.md`) | — |

Not measured in this cycle: the render speed of Lottie, Rive, PixiJS and Three.js on this machine. The table
states what each runtime needs, not a benchmark.

## What changed in the videos instead ("no slide-show")
- `engines/rendering/props.py`: 22 original SVG props with moving parts (wheels, smoke, wings, flames, gears).
- `engines/rendering/hyperframes.py::_props`: a motion vocabulary (drive in/across/out, fly, bob, flap, sway,
  spin, glow, wag, flicker, fall, smoke, pop, hide) anchored to dialogue lines, so action follows the audio.
- Camera moves, character poses, blinking and visemes from the real voice audio were kept from cycle 2.
- The layout of each new video was checked frame by frame from Playwright stills before rendering
  (`scripts/preview_frames.py`): fixed rain starting above the cloud, an umbrella handle over a face,
  detached train wheels, two captions overlapping, and an English caption shown right-to-left.
