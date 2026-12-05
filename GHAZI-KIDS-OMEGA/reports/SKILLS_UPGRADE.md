# Skills upgrade — 2026-12-05 (pack GHAZI_KIDS_OMEGA_SKILLS)

## Installed (copy only, no hooks/MCP/settings, nothing run at install)
- **14 pack skills** → `.claude/skills/kids-*`, `skill-supply-chain-review` (all `disable-model-invocation: true`).
  `kids-market-intelligence` clashed with ours → merged as `PACK_GUIDANCE.md`.
- **9 external skills**, pinned in `skills.lock.json` (repo, commit, licence, smoke result) via
  `scripts/install_vendor_skills.py`:
  hyperframes, hyperframes-cli (Apache-2.0) · remotion-license, remotion-best-practices (reference) ·
  blender-animation (MIT) · youtube-topic-researcher / trending-scanner / competitor-analyzer (MIT, read-only) ·
  using-n8n-skills-official (Apache-2.0, text only).
- Reviewed, **not installed**: 16 repos scanned by `scripts/skills_supply_chain.sh`. Excluded: hooks
  (n8n-io repo hooks, hyperframes `.claude/settings.json`/`.codex/hooks.json`), repos without a licence
  (vercel-labs), paid/cloud generators (elevenlabs, ComfyUI needs GPU + model downloads; huggingface blocked),
  write-capable YouTube skills (metadata-updater, comment-miner). Anthropic + superpowers skills are already
  provided by the environment.

## Real tests
| Skill / tool | Test | Result |
|---|---|---|
| hyperframes (npx hyperframes@0.10.15) | lint + render of 3 Shorts | 3 MP4s, QC pass (see ENGINE_BENCHMARK.md) |
| blender-animation (Blender 4.0.2) | Cycles CPU 1 s scene | works, ≈9 s/frame, not adopted; EEVEE crashes headless |
| remotion-license | read package LICENSE.md (npm pack 4.0.548) | free only ≤3 employees → not adopted |
| youtube-* skills | frontmatter/scripts review | need an API key; not run (no key, no OAuth by design) |
| n8n | licence/hosting review | Sustainable Use licence for n8n itself; no instance deployed |

## Quality / rights / safety of the new MP4s
- QC (spec, photosensitivity: 0 flashes/s, loudness −16 LUFS, no startle peaks): pass.
- Rights: GSAP and HyperFrames added to `assets/licenses/registry.json`; characters, music, SFX and voice are original
  or our own procedural output.
- Safety: the script firewall, copyright gate and duplicate gate run unchanged in `engines/pipeline.py`.

## Authorisation status
- YouTube OAuth: **not connected** (needs the owner's `client_secret.json`, then `python studio.py auth`).
- Spending: 0 SAR. Nothing published. Continuous operation: **not deployed** (scheduler only runs locally).
