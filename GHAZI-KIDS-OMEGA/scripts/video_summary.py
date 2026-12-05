"""One row per produced video: measured QC + every gate verdict (reads outputs/<id>/*.json, nothing invented)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, load_json  # noqa: E402


def main() -> None:
    print("| video | lang | s | LUFS | TP dBFS | QC | safety | licences | dup | voice (ASR) | lines | human listening |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p in sorted((DATA / "scripts").glob("gk-*.json")):
        sc, d = load_json(p), OUTPUTS / p.stem
        qc = load_json(d / "qc.json", {}) or {}
        m = qc.get("measured", {})
        v = load_json(d / "voice_qa.json", {}) or {}
        gate = lambda n: (load_json(d / f"{n}.json", {}) or {}).get("verdict", "-")  # noqa: E731
        lic = ((load_json(d / "manifest.json", {}) or {}).get("licence_check") or {}).get("verdict", "-")
        n_ok = sum(1 for r in v.get("lines", []) if r.get("ok"))
        print(f"| {p.stem} | {sc.get('language')} | {m.get('duration_s')} | {m.get('integrated_lufs')} | {m.get('true_peak_dbfs')} | "
              f"{'PASS' if qc.get('passed') else 'FAIL'} | {gate('safety')} | {lic} | {gate('duplicates')} | {v.get('verdict', '-')} | "
              f"{n_ok}/{len(v.get('lines', []))} | {(v.get('human_listening') or {}).get('status', '-')} |")


if __name__ == "__main__":
    main()
