"""Opportunity Intelligence Engine: 100-point score behind mandatory gates.

Gates (safety, originality/IP, rights) are evaluated first; a failed gate gives score 0 and
status BLOCKED regardless of how attractive the numbers look. Weights move only on real channel
results (>= MIN_RESULTS published videos), never on assumptions.
"""
from __future__ import annotations

import numpy as np

from engines.common import CONFIGS, DATA, load_json, save_json
from engines.safety import check_text

WEIGHTS_FILE = CONFIGS / "opportunity_weights.json"
SIGNALS = ("demand", "growth", "competition_gap", "channel_fit", "edu_value", "economics", "ease")
MIN_RESULTS = 10


def weights() -> dict:
    return load_json(WEIGHTS_FILE)["weights"]


def gates(idea: dict) -> list[str]:
    failed = []
    text = " ".join([idea.get("title_ar", ""), idea.get("title_en", ""), idea.get("angle", "")])
    hits = check_text(text)
    if any(h["category"] == "third_party_ip" for h in hits):
        failed.append("originality: references third-party characters/brands")
    if any(h["action"] == "BLOCK" and h["category"] != "third_party_ip" for h in hits):
        failed.append("child_safety: " + ", ".join(sorted({h["category"] for h in hits})))
    if idea.get("age_band") not in ("4-6", "7-9"):
        failed.append("age_band: must target one clear band (4-6 or 7-9)")
    if not idea.get("rights_ok", True):
        failed.append("rights: needs assets we do not own")
    return failed


def score(idea: dict, w: dict | None = None) -> dict:
    w = w or weights()
    failed = gates(idea)
    sig = idea.get("signals", {})
    parts = {k: round(w[k] * float(np.clip(sig.get(k, 0.0), 0, 1)), 2) for k in SIGNALS}
    total = 0.0 if failed else round(sum(parts.values()), 1)
    return {"id": idea["id"], "title_ar": idea.get("title_ar"), "score": total, "parts": parts,
            "status": "BLOCKED" if failed else "OK", "failed_gates": failed,
            "signals_are_estimates": idea.get("signals_are_estimates", True), "evidence": idea.get("evidence", [])}


def rank_idea_bank(path=None) -> list[dict]:
    bank = load_json(path or DATA / "idea_bank.json")
    ranked = sorted((score(i) for i in bank["ideas"]), key=lambda r: r["score"], reverse=True)
    save_json(DATA / "idea_ranking.json", ranked)
    return ranked


def update_weights(results: list[dict], lr: float = 0.3, save: bool = False) -> dict:
    """results: [{'signals': {...}, 'outcome': 0..1 (e.g. normalised engaged views)}] from OUR channel."""
    w = dict(weights())
    if len(results) < MIN_RESULTS:
        return {"updated": False, "reason": f"need >= {MIN_RESULTS} real results, have {len(results)}", "weights": w}
    y = np.array([r["outcome"] for r in results], dtype=float)
    for k in SIGNALS:
        x = np.array([r["signals"].get(k, 0.0) for r in results], dtype=float)
        if x.std() < 1e-9 or y.std() < 1e-9:
            continue
        corr = float(np.corrcoef(x, y)[0, 1])
        w[k] = float(np.clip(w[k] * (1 + lr * corr), 3, 35))
    s = sum(w.values())
    w = {k: round(v * 100 / s, 2) for k, v in w.items()}
    if save:
        cfg = load_json(WEIGHTS_FILE)
        cfg["weights"] = w
        save_json(WEIGHTS_FILE, cfg)
    return {"updated": True, "weights": w}
