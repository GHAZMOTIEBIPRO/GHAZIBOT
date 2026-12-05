"""Copyright / asset-licence gate: every asset in a video manifest must be in the registry with a
licence that allows commercial use; character and title names are screened for third-party IP."""
from __future__ import annotations

from engines.common import ASSETS, load_json
from engines.safety import check_text

REGISTRY = ASSETS / "licenses" / "registry.json"


def check_manifest(manifest: dict, registry: dict | None = None) -> dict:
    reg = registry or load_json(REGISTRY)
    known = {a["id"]: a for a in reg["assets"]}
    problems = []
    for aid in manifest.get("assets", []):
        a = known.get(aid)
        if a is None:
            problems.append({"asset": aid, "issue": "not in licence registry"})
        elif not a.get("commercial_use"):
            problems.append({"asset": aid, "issue": f"licence {a.get('license')} does not allow commercial use"})
        elif a.get("verified") is not True:
            problems.append({"asset": aid, "issue": "licence not verified"})
    ip = [f for f in check_text(" ".join(manifest.get("names", []))) if f["category"] == "third_party_ip"]
    problems += [{"asset": "names", "issue": f"third-party IP term: {f['term']}"} for f in ip]
    return {"verdict": "PASS" if not problems else "BLOCK", "problems": problems,
            "assets": [known.get(a, {"id": a}) for a in manifest.get("assets", [])]}
