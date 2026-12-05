---
name: kids-visual-design
description: Creating or changing characters, backgrounds, layout, Arabic typography or thumbnails. Covers: professional-graphic-design, visual-brand-identity, typography-and-arabic-layout, color-theory, character-design, character-consistency, environment-design, cinematic-composition, visual-storytelling, thumbnail-design, mobile-first-design, illustration-generation.
---

# kids-visual-design

## When to use
Creating or changing characters, backgrounds, layout, Arabic typography or thumbnails.

## Tools
Pillow (+raqm/HarfBuzz for Arabic shaping), engines/character_design, engines/animation (background, text_card, SAFE)

## Steps
1. Add the character as a draw function built from primitives + a BIBLE entry (palette, proportions, voice, rules).
2. Export model sheets: `python studio.py sheets`; review every pose x expression.
3. Keep titles/captions in SAFE zones (top band 175-600 px); faces above y=1560.
4. Arabic text: NotoNaskhArabic Bold via raqm with direction=rtl; never reshape by hand.
5. Register every new asset in assets/licenses/registry.json.

## Inputs / outputs
In: design brief. Out: sprite code, bible JSON, model sheet PNG.

## Success criteria
Deterministic sprites (pixel-identical across runs), palette match, legible at phone size.

## Failure cases
Missing Arabic font → install fonts-noto-core; disconnected letters → raqm missing.

## Tests
test_03_character_sprites_are_deterministic_and_on_palette

## Free alternatives
Pillow, Inkscape/Krita for manual sketches; OFL fonts (Noto Naskh Arabic, Amiri).

## References
- https://pillow.readthedocs.io/
- https://fonts.google.com/noto/specimen/Noto+Naskh+Arabic

## Safety controls
No resemblance to franchise characters; friendly shapes; no scary faces.
