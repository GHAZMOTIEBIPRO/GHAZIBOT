"""Child Safety Firewall — text/metadata layer.

Independent of the production engine: it reads only the script/metadata and returns a verdict.
A BLOCK can never be overridden by an opportunity score. Any doubt -> HUMAN_REVIEW.
"""
from __future__ import annotations

import re

from engines.common import CONFIGS, load_json

PASS, REVIEW, BLOCK = "PASS", "HUMAN_REVIEW", "BLOCK"

_DIAC = re.compile(r"[ؗ-ًؚ-ْٰـ]")


def normalize_ar(text: str) -> str:
    t = _DIAC.sub("", text.lower())
    t = re.sub("[إأآا]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return t


def tokens(text: str) -> list[str]:
    toks = re.findall(r"[\w؀-ۿ]+", normalize_ar(text))
    out = []
    for tok in toks:
        out.append(tok)
        for pre in ("وال", "فال", "بال", "لل", "ال", "و", "ف", "ب", "ل"):
            if tok.startswith(pre) and len(tok) - len(pre) >= 3:
                out.append(tok[len(pre):])
                break
    return out


def _rules() -> dict:
    return load_json(CONFIGS / "safety_rules.json")


def check_text(text: str, rules: dict | None = None) -> list[dict]:
    rules = rules or _rules()
    toks = set(tokens(text))
    norm = " " + " ".join(tokens(text)) + " "
    findings = []
    for cat, spec in rules["categories"].items():
        for term in spec["terms"]:
            nt = normalize_ar(term)
            hit = (" " + nt + " " in norm) if " " in nt else (nt in toks)
            if hit:
                findings.append({"category": cat, "term": term, "action": spec["action"]})
    return findings


def check_script(script: dict) -> dict:
    """Verdict over every spoken line, caption, title, description and tag."""
    rules = _rules()
    findings = []
    texts = [script.get("title_ar", ""), script.get("title_en", ""), script.get("description_ar", ""),
             script.get("description_en", ""), " ".join(script.get("tags", []))]
    for sc in script.get("scenes", []):
        for ln in sc.get("lines", []):
            texts += [ln.get("say", ""), ln.get("caption", ""), ln.get("beat", "")]
    for t in texts:
        findings += check_text(t, rules)
    # structural rules
    if script.get("made_for_kids") is not True:
        findings.append({"category": "classification", "term": "made_for_kids must be true", "action": BLOCK})
    if script.get("age_band") not in rules["age_bands"]:
        findings.append({"category": "age_band", "term": str(script.get("age_band")), "action": BLOCK})
    words = sum(len(ln.get("say", "").split()) for sc in script.get("scenes", []) for ln in sc.get("lines", []))
    max_words = rules["age_bands"].get(script.get("age_band"), {}).get("max_words", 0)
    if max_words and words > max_words:
        findings.append({"category": "pacing", "term": f"{words} words > {max_words} for age band",
                         "action": REVIEW})
    if not script.get("learning_goal"):
        findings.append({"category": "value", "term": "no learning_goal / value stated", "action": REVIEW})
    verdict = BLOCK if any(f["action"] == BLOCK for f in findings) else (
        REVIEW if any(f["action"] == REVIEW for f in findings) else PASS)
    return {"verdict": verdict, "findings": findings, "word_count": words}
