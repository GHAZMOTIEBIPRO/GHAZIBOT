---
name: copyright-and-licences
description: Adding any asset (font, sound, model, voice) and before every approval. Covers: copyright-validation, asset-license-verification.
---

# copyright-and-licences

## When to use
Adding any asset (font, sound, model, voice) and before every approval.

## Tools
engines/copyright check_manifest, assets/licenses/registry.json

## Steps
1. Read the licence text; record id, licence, commercial_use, evidence path/URL, verified=true.
2. The COPYRIGHT_CHECK stage builds outputs/<id>/manifest.json and blocks unknown/unverified assets and third-party names.

## Inputs / outputs
In: manifest. Out: PASS/BLOCK + problems.

## Success criteria
Every asset in every video is registered and verified.

## Failure cases
Unknown asset → BLOCK until registered with evidence.

## Tests
test_09_unknown_or_ip_assets_blocked

## Free alternatives
OFL fonts, self-generated assets.

## References
- https://openfontlicense.org/
- https://support.google.com/youtube/answer/2797466

## Safety controls
Open-source code ≠ licensed model weights/voices: check each separately.
