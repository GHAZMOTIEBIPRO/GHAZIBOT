---
name: child-safety-firewall
description: Every script and every rendered video; whenever YouTube policy changes. Covers: child-safety-compliance, age-appropriate-content, youtube-policy-compliance, monetization-compliance.
---

# child-safety-firewall

## When to use
Every script and every rendered video; whenever YouTube policy changes.

## Tools
engines/safety (text rules), engines/safety/video_qc (flashes, loudness), configs/safety_rules.json

## Steps
1. check_script() before production (SCRIPT stage) and again after render (SAFETY_CHECK).
2. Measured video checks: <=3 flashes/s, no 50 ms window >12 dB above typical level.
3. made_for_kids must be true; upload sets selfDeclaredMadeForKids=true.
4. Review YouTube policy pages monthly (inauthentic content, made-for-kids, synthetic content).

## Inputs / outputs
In: script/video. Out: PASS / HUMAN_REVIEW / BLOCK + findings.

## Success criteria
All blocked categories caught by tests; no false PASS on test cases.

## Failure cases
False positive → human review, then adjust rules with a test; never bypass.

## Tests
test_10_safety_firewall, test_10_made_for_kids_must_be_true

## Free alternatives
All local.

## References
- https://support.google.com/youtube/answer/9528076
- https://support.google.com/youtube/answer/10774223
- https://support.google.com/youtube/answer/1311392
- https://www.ftc.gov/legal-library/browse/rules/childrens-online-privacy-protection-rule-coppa

## Safety controls
This skill is the safety control; changes need human review.
