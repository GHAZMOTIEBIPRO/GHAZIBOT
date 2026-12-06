"""Build the owner's single mobile page (Phase IV): watch before/after, decide, calibrate, set up the channel.

python scripts/build_owner_page.py <out_dir> <old_mp4_dir> <data.json extra: rubric/asr per id>
Writes <out_dir>/index.html, data.json and the MP4s it plays. Decisions are saved by the page in the artifact's
own database (db capability), bound to each MP4's sha256; the studio applies them only when they are imported
with scripts/import_owner_decisions.py (a static page cannot run commands on the worker).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, load_json, sha256_file  # noqa: E402

PROTOS = ["gk-008-little-red-train", "gk-004-silent-rain-cloud", "gk-005-tota-little-bird", "gk-007-how-carrots-grow"]
PAGE = Path(__file__).with_name("owner_page.html")


def _video(vid: str, site: Path, src: Path | None = None) -> dict | None:
    mp4 = src or OUTPUTS / vid / f"{vid}.mp4"
    if not mp4.exists():
        return None
    dst = site / "v" / f"{vid}.mp4"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(mp4, dst)
    qc = (load_json(OUTPUTS / vid / "qc.json", {}) or {}).get("measured", {})
    gates = {g: (load_json(OUTPUTS / vid / f"{f}.json", {}) or {}).get(k) for g, f, k in
             (("safety", "safety", "verdict"), ("licences", "manifest", "licence_check"), ("duplicates", "duplicates", "verdict"),
              ("voice", "voice_qa", "verdict"), ("qc", "qc", "passed"))}
    if isinstance(gates["licences"], dict):
        gates["licences"] = gates["licences"].get("verdict")
    return {"id": vid, "file": f"v/{vid}.mp4", "sha256": sha256_file(mp4), "duration": qc.get("duration_s"),
            "lufs": qc.get("integrated_lufs"), "tp": qc.get("true_peak_dbfs"), "gates": gates}


def build(out: str, old_dir: str, extra_json: str) -> Path:
    site = Path(out)
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)
    extra = load_json(Path(extra_json), {}) or {}
    rows = []
    for base in PROTOS:
        new_id = f"{base}-v2"
        script = load_json(DATA / "scripts" / f"{new_id}.json", {}) or {}
        old = _video(base, site, Path(old_dir) / f"{base}.mp4" if (Path(old_dir) / f"{base}.mp4").exists() else None)
        new = _video(new_id, site)
        plan = load_json(OUTPUTS / new_id / "shot_plan.json", {}) or {}
        rows.append({"id": new_id, "title": script.get("title_ar"),
                     "goal": script.get("description_ar") or script.get("learning_goal"), "age": script.get("age_band"),
                     "before": old, "after": new, "extra": extra.get(new_id, {}), "extra_before": extra.get(base, {}),
                     "beats": [{k: s.get(k) for k in ("beat", "goal", "shot", "set", "time")} for s in plan.get("scenes", [])],
                     "issues": plan.get("issues", [])})
    data = {"built": extra.get("_built"), "videos": rows, "market": extra.get("_market", {}), "policy": load_json(
        Path(__file__).resolve().parents[1] / "configs" / "publish_policy.json", {})}
    (site / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    shutil.copy(PAGE, site / "index.html")
    return site


if __name__ == "__main__":
    print(build(*sys.argv[1:4]))
