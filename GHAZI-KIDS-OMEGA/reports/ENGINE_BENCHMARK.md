# Engine benchmark — 2026-12-05 (4 vCPU, no GPU, cost 0 SAR)

Same scripts, same voice/mix (`mix.wav`), same character bible. Evidence: `outputs/<id>/engines/*.report.json`,
`reports/benchmarks/`.

| Engine | Licence | gk-001 (28 s) | gk-002 (47 s) | gk-003 (34 s) | QC | Visual quality |
|---|---|---|---|---|---|---|
| Raster Pillow→FFmpeg (cycle 1) | ours | 49 s | 76 s | 56 s | pass ×3 | sprite swaps, rigid limbs |
| **HyperFrames 0.10.15** (HTML+SVG+GSAP→Chrome) | Apache-2.0 (+GSAP std. no-charge) | 91 s | 154 s | 108 s | pass | continuous arm/blink/lip-sync, squash-stretch, smooth easing |
| Blender 4.0.2 Cycles CPU, 16 spp | GPL (tool) | 30 frames = 273 s (≈9 s/frame → ≈2 h per Short) | — | — | — | noisy (no OIDN in Ubuntu build), primitive 3D; EEVEE crashes headless (no EGL) |
| Remotion 4.0.548 | Free ≤3 employees, else Company License | not rendered | | | | same Chrome approach as HyperFrames; conditional licence → not adopted |

**Decision:** HyperFrames is the primary engine (`configs/engine.json`); raster is the automatic fallback
(also used in CI via `GK_ENGINE=raster`). Cost: ~3.3 s of CPU per second of video, 0 SAR. Characters stay
identical across engines (same palette/proportions from `engines/character_design`, SVG rig in `svg.py`).

Known limits: Nuri's raised left arm is partly behind the body; Blender path would need a proper rig and a
GPU before it is worth revisiting.
