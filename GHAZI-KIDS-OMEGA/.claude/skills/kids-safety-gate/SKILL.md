---
name: kids-safety-gate
description: "Mandatory child safety and platform-policy review before publication of child-directed content."
disable-model-invocation: true
---

# kids-safety-gate

## Mandatory gate (fail closed)
- Verify current YouTube kids/family quality, Made for Kids, synthetic media and monetization rules. See https://support.google.com/youtube/answer/10774223 and https://support.google.com/youtube/answer/9528076.
- Review script, ALL scenes, captions, audio, title, description, thumbnail/frame and audience designation together. Ensure understandable, positive and age-appropriate story, no deception, bullying, sexualization, exploitation, graphic violence, scary or dangerous imitation, unsafe challenges, flashing, coercive engagement or hidden advertising.
- Do not collect personal information from children, target them with personalized marketing, pressure them to buy, or ask them to contact the channel privately. Avoid engagement features disabled for Made for Kids.
- Confirm originality, asset rights and no inappropriate use of known children's characters. Check educational facts, and AI disclosure when required.
- Any uncertain or failed item blocks publication. Require human review of exact final cut before public release, regardless of performance score. Automated checks are supportive, not a guarantee of child safety.
## Output
safety-review.json: final_sha256, age_band, policy_sources_checked_at, checks[], reviewer, PASS/HOLD/FAIL, reasons. PASS does not itself authorize publishing.
