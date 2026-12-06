"""Before/after automatic creative rubric for the Phase IV prototypes -> reports/creative/rubric_phase4.json + .md

python scripts/creative_scores.py
Old = Phase III output folder, new = the *-v2 folder. Final-MP4 ASR comes from reports/voice/final_metrics.json (old)
and final_metrics_phase4.json (new); a video missing from those files is scored "not measured" (0 on those items).
The score is an automatic proxy (see engines/direction/rubric.py); it is not a human quality verdict.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, ROOT, load_json  # noqa: E402
from engines.direction.rubric import score  # noqa: E402

PAIRS = ["gk-004-silent-rain-cloud", "gk-005-tota-little-bird", "gk-007-how-carrots-grow", "gk-008-little-red-train"]


def _asr(metrics: dict, vid: str) -> dict | None:
    f = (metrics.get("per_video_final") or {}).get(vid)
    if not f:
        return None
    return {"critical_missing": len(f["critical_missing"]), "wer_norm": f["wer"]}


def main() -> dict:
    old_m = load_json(ROOT / "reports/voice/final_metrics.json", {}) or {}
    new_m = load_json(ROOT / "reports/voice/final_metrics_phase4.json", {}) or {}
    out = {}
    for base in PAIRS:
        row = {}
        for tag, vid, m in (("before", base, old_m), ("after", f"{base}-v2", new_m)):
            sp = DATA / "scripts" / f"{vid}.json"
            if not sp.exists() or not (OUTPUTS / vid).exists():
                continue
            row[tag] = score(OUTPUTS / vid, load_json(sp), _asr(m, vid))
        out[base] = row
    rep = ROOT / "reports" / "creative"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "rubric_phase4.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    cats = ["story", "design", "animation", "sound", "clarity"]
    md = ["Automatic proxy score /100 (5 x 20). Not a quality verdict; threshold 85 inactive until owner calibration.", "",
          "| video | " + " | ".join(f"{c} before→after" for c in cats) + " | total before→after |",
          "|---|" + "---|" * (len(cats) + 1)]
    for base, row in out.items():
        b, a = row.get("before", {}), row.get("after", {})
        cells = [f"{b.get('by_category', {}).get(c, '-')}→{a.get('by_category', {}).get(c, '-')}" for c in cats]
        md.append(f"| {base} | " + " | ".join(cells) + f" | **{b.get('total', '-')}→{a.get('total', '-')}** |")
    (rep / "rubric_phase4.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return out


if __name__ == "__main__":
    main()
