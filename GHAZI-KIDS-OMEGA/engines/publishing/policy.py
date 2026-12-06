"""Publishing policy: AUTO_PRODUCTION now, AUTO_PUBLISH only when every precondition is met and the owner signed.

auto_publish_allowed() is the single question the worker asks before uploading without a per-video human decision.
It answers no (with reasons) unless the policy file says AUTO_PUBLISH, auto_publish is true, every precondition is
recorded as met, and an owner signature is present. Code never writes those fields.
"""
from __future__ import annotations

from engines.common import ROOT, load_json

POLICY = ROOT / "configs" / "publish_policy.json"


def load_policy() -> dict:
    return load_json(POLICY, {}) or {}


def auto_publish_allowed(policy: dict | None = None) -> tuple[bool, list[str]]:
    p = policy if policy is not None else load_policy()
    why = []
    if p.get("state") != "AUTO_PUBLISH":
        why.append(f"state is {p.get('state')}")
    if p.get("auto_publish") is not True:
        why.append("auto_publish is false")
    pre = p.get("auto_publish_preconditions", {})
    for k in ("private_upload_test_passed", "creative_rubric_calibrated_with_owner", "channel_id_verified",
              "made_for_kids_verified_after_upload"):
        if pre.get(k) is not True:
            why.append(f"{k} not met")
    if int(pre.get("owner_reviewed_sample_count", 0)) < int(pre.get("owner_reviewed_sample_required", 5)):
        why.append("not enough owner-reviewed samples")
    if not pre.get("owner_signed_policy"):
        why.append("owner has not signed the policy")
    if (p.get("always") or {}).get("selfDeclaredMadeForKids") is not True:
        why.append("made-for-kids flag missing from policy")
    return (not why), why
